#!/usr/bin/env python3
"""
CamShutter Companion App (Windows 11)
A GUI + system tray application to control the CamShutter device over serial.
Features:
  - Auto-detect Arduino COM ports
  - System tray icon with quick controls
  - Windows shutdown hook (auto-close shutter on PC shutdown)
  - Always minimize to tray (never fully closes from X button)
  - Double-click tray icon to restore window
  - Start with Windows option (registry-based)
  - State file to guarantee closed state on startup
"""

import ctypes
import json
import os
import sys
import threading
import time
import tkinter as tk
from tkinter import ttk, messagebox, scrolledtext
from typing import Optional

import serial
import serial.tools.list_ports

# Optional: system tray support
try:
    import pystray
    from PIL import Image, ImageDraw
    HAS_TRAY = True
except ImportError:
    HAS_TRAY = False

# App data directory for settings and state
if sys.platform == "win32":
    APP_DATA_DIR = os.path.join(os.environ.get("APPDATA", os.path.expanduser("~")), "CamShutter")
else:
    APP_DATA_DIR = os.path.join(os.path.expanduser("~"), ".camshutter")

STATE_FILE = os.path.join(APP_DATA_DIR, "state.json")
SETTINGS_FILE = os.path.join(APP_DATA_DIR, "settings.json")

# Ensure app data directory exists
os.makedirs(APP_DATA_DIR, exist_ok=True)


# =============================================================================
# Persistent State & Settings
# =============================================================================
def save_state(is_open: bool):
    """Save shutter state to a file for crash recovery."""
    try:
        with open(STATE_FILE, "w") as f:
            json.dump({"is_open": is_open}, f)
    except Exception:
        pass


def load_state() -> bool:
    """Load last known shutter state. Returns True if was open."""
    try:
        with open(STATE_FILE, "r") as f:
            data = json.load(f)
            return data.get("is_open", False)
    except Exception:
        return False


def save_settings(settings: dict):
    """Save app settings (autostart, last port, etc.)."""
    try:
        with open(SETTINGS_FILE, "w") as f:
            json.dump(settings, f, indent=2)
    except Exception:
        pass


def load_settings() -> dict:
    """Load app settings."""
    try:
        with open(SETTINGS_FILE, "r") as f:
            return json.load(f)
    except Exception:
        return {}


# =============================================================================
# Windows Autostart (Registry)
# =============================================================================
def get_exe_path() -> str:
    """Get the path to the current executable (works for both .py and .exe)."""
    if getattr(sys, "frozen", False):
        return sys.executable
    return os.path.abspath(sys.argv[0])


def is_autostart_enabled() -> bool:
    """Check if CamShutter is set to start with Windows."""
    if sys.platform != "win32":
        return False
    try:
        import winreg
        key = winreg.OpenKey(
            winreg.HKEY_CURRENT_USER,
            r"Software\Microsoft\Windows\CurrentVersion\Run",
            0, winreg.KEY_READ,
        )
        try:
            winreg.QueryValueEx(key, "CamShutter")
            return True
        except FileNotFoundError:
            return False
        finally:
            winreg.CloseKey(key)
    except Exception:
        return False


def set_autostart(enable: bool):
    """Enable or disable starting with Windows via registry."""
    if sys.platform != "win32":
        return
    try:
        import winreg
        key = winreg.OpenKey(
            winreg.HKEY_CURRENT_USER,
            r"Software\Microsoft\Windows\CurrentVersion\Run",
            0, winreg.KEY_SET_VALUE,
        )
        if enable:
            exe = get_exe_path()
            winreg.SetValueEx(key, "CamShutter", 0, winreg.REG_SZ, f'"{exe}" --minimized')
        else:
            try:
                winreg.DeleteValue(key, "CamShutter")
            except FileNotFoundError:
                pass
        winreg.CloseKey(key)
    except Exception:
        pass


# =============================================================================
# Serial Connection
# =============================================================================
class SerialConnection:
    """Manages serial communication with the CamShutter device."""

    def __init__(self):
        self.port: Optional[serial.Serial] = None
        self.lock = threading.Lock()

    @staticmethod
    def list_ports() -> list[str]:
        """Return available serial port names, sorted by COM number."""
        ports = sorted(
            serial.tools.list_ports.comports(),
            key=lambda p: p.device,
        )
        return [p.device for p in ports]

    @staticmethod
    def list_ports_detailed() -> list[tuple[str, str]]:
        """Return (device, description) for each port."""
        ports = sorted(
            serial.tools.list_ports.comports(),
            key=lambda p: p.device,
        )
        return [(p.device, p.description) for p in ports]

    @staticmethod
    def auto_detect() -> Optional[str]:
        """Try to auto-detect an Arduino COM port on Windows."""
        for port in serial.tools.list_ports.comports():
            desc = (port.description or "").lower()
            if any(kw in desc for kw in ("arduino", "ch340", "cp210", "ftdi", "usb serial", "usb-serial")):
                return port.device
        return None

    def connect(self, port_name: str, baud: int = 9600, timeout: float = 1.0) -> str:
        """Open a serial connection. Returns the firmware greeting or raises."""
        with self.lock:
            if self.port and self.port.is_open:
                self.port.close()
            self.port = serial.Serial(port_name, baud, timeout=timeout)
            time.sleep(2)  # Wait for Arduino reset after serial open
            greeting = ""
            while self.port.in_waiting:
                greeting += self.port.readline().decode("utf-8", errors="replace")
            return greeting.strip()

    def disconnect(self):
        """Close the serial connection."""
        with self.lock:
            if self.port and self.port.is_open:
                self.port.close()
            self.port = None

    @property
    def is_connected(self) -> bool:
        return self.port is not None and self.port.is_open

    def send(self, command: str) -> str:
        """Send a command and return the response."""
        with self.lock:
            if not self.is_connected:
                raise ConnectionError("Not connected")
            self.port.write(f"{command}\n".encode("utf-8"))
            time.sleep(0.1)
            response = ""
            while self.port.in_waiting:
                response += self.port.readline().decode("utf-8", errors="replace")
            return response.strip()

    def read_available(self) -> str:
        """Read any available data without sending a command."""
        with self.lock:
            if not self.is_connected or not self.port.in_waiting:
                return ""
            data = ""
            while self.port.in_waiting:
                data += self.port.readline().decode("utf-8", errors="replace")
            return data.strip()


# =============================================================================
# Tray Icon Helper
# =============================================================================
def create_tray_image(color: str = "red") -> "Image.Image":
    """Generate a simple circle icon for the system tray."""
    size = 64
    img = Image.new("RGBA", (size, size), (0, 0, 0, 0))
    draw = ImageDraw.Draw(img)
    fill = (46, 204, 113) if color == "green" else (231, 76, 60)
    draw.ellipse([4, 4, size - 4, size - 4], fill=fill)
    return img


# =============================================================================
# Main Application
# =============================================================================
class CamShutterApp:
    """CamShutter GUI with system tray and Windows shutdown hook."""

    WINDOW_TITLE = "CamShutter Controller"
    WINDOW_SIZE = "540x780"
    POLL_INTERVAL_MS = 200

    def __init__(self, start_minimized: bool = False):
        self.serial = SerialConnection()
        self.shutter_open = False
        self.tray_icon: Optional["pystray.Icon"] = None
        self.settings = load_settings()
        self.start_minimized = start_minimized

        # --- Root Window --------------------------------------------------
        self.root = tk.Tk()
        self.root.title(self.WINDOW_TITLE)
        self.root.geometry(self.WINDOW_SIZE)
        self.root.resizable(False, False)

        # Windows 11: set DPI awareness for crisp rendering
        try:
            ctypes.windll.shcore.SetProcessDpiAwareness(1)
        except Exception:
            pass

        style = ttk.Style()
        style.theme_use("clam")

        self._build_ui()
        self._update_port_list()
        self._poll_serial()

        # Closing the window always minimizes to tray (never quits)
        self.root.protocol("WM_DELETE_WINDOW", self._minimize_to_tray)
        self._register_shutdown_hook()

        # Auto-connect to last known port
        last_port = self.settings.get("last_port")
        if last_port:
            self.root.after(500, lambda: self._auto_connect(last_port))

        # Start minimized to tray if launched with --minimized
        if start_minimized and HAS_TRAY:
            self.root.after(100, self._minimize_to_tray)

    # -----------------------------------------------------------------
    # UI Construction
    # -----------------------------------------------------------------
    def _build_ui(self):
        # --- Connection Frame ---
        conn_frame = ttk.LabelFrame(self.root, text="Connection", padding=10)
        conn_frame.pack(fill="x", padx=10, pady=(10, 5))

        ttk.Label(conn_frame, text="COM Port:").grid(row=0, column=0, sticky="w")
        self.port_var = tk.StringVar()
        self.port_combo = ttk.Combobox(
            conn_frame, textvariable=self.port_var, state="readonly", width=22
        )
        self.port_combo.grid(row=0, column=1, padx=5)

        self.refresh_btn = ttk.Button(conn_frame, text="Refresh", command=self._update_port_list)
        self.refresh_btn.grid(row=0, column=2, padx=5)

        self.auto_btn = ttk.Button(conn_frame, text="Auto-Detect", command=self._auto_detect)
        self.auto_btn.grid(row=0, column=3, padx=5)

        self.connect_btn = ttk.Button(conn_frame, text="Connect", command=self._toggle_connection)
        self.connect_btn.grid(row=1, column=1, pady=(8, 0))

        self.status_label = ttk.Label(conn_frame, text="Disconnected", foreground="red")
        self.status_label.grid(row=1, column=2, columnspan=2, pady=(8, 0), sticky="w")

        # --- Control Frame ---
        ctrl_frame = ttk.LabelFrame(self.root, text="Shutter Control", padding=10)
        ctrl_frame.pack(fill="x", padx=10, pady=5)

        indicator_frame = ttk.Frame(ctrl_frame)
        indicator_frame.pack(side="left", padx=(0, 15))

        self.shutter_indicator = tk.Canvas(indicator_frame, width=36, height=36)
        self.shutter_indicator.pack()
        self._draw_indicator(False)

        self.shutter_label = ttk.Label(
            indicator_frame, text="CLOSED", font=("Segoe UI", 14, "bold"), foreground="red"
        )
        self.shutter_label.pack(pady=(4, 0))

        btn_frame = ttk.Frame(ctrl_frame)
        btn_frame.pack(side="left", padx=10)

        self.open_btn = ttk.Button(btn_frame, text="Open", width=10, command=self._open, state="disabled")
        self.open_btn.pack(pady=2)

        self.close_btn = ttk.Button(btn_frame, text="Close", width=10, command=self._close, state="disabled")
        self.close_btn.pack(pady=2)

        self.toggle_btn = ttk.Button(btn_frame, text="Toggle", width=10, command=self._toggle, state="disabled")
        self.toggle_btn.pack(pady=2)

        # --- Options Frame (Servo Parameters) ---
        options_frame = ttk.LabelFrame(self.root, text="Options", padding=10)
        options_frame.pack(fill="x", padx=10, pady=5)

        # Row 0: Left (open)
        ttk.Label(options_frame, text="Left (open):").grid(row=0, column=0, sticky="w", padx=(0, 5))
        self.servo_left_var = tk.IntVar(value=self.settings.get("servo_left", 0))
        self.servo_left_spin = ttk.Spinbox(
            options_frame, from_=0, to=180, width=6,
            textvariable=self.servo_left_var,
        )
        self.servo_left_spin.grid(row=0, column=1, padx=2)
        ttk.Label(options_frame, text="\u00b0").grid(row=0, column=2, sticky="w")

        # Row 0: Stop
        ttk.Label(options_frame, text="Stop:").grid(row=0, column=3, sticky="w", padx=(15, 5))
        self.servo_stop_var = tk.IntVar(value=self.settings.get("servo_stop", 90))
        self.servo_stop_spin = ttk.Spinbox(
            options_frame, from_=0, to=180, width=6,
            textvariable=self.servo_stop_var,
        )
        self.servo_stop_spin.grid(row=0, column=4, padx=2)
        ttk.Label(options_frame, text="\u00b0").grid(row=0, column=5, sticky="w")

        # Row 1: Right (close)
        ttk.Label(options_frame, text="Right (close):").grid(row=1, column=0, sticky="w", padx=(0, 5), pady=(5, 0))
        self.servo_right_var = tk.IntVar(value=self.settings.get("servo_right", 180))
        self.servo_right_spin = ttk.Spinbox(
            options_frame, from_=0, to=180, width=6,
            textvariable=self.servo_right_var,
        )
        self.servo_right_spin.grid(row=1, column=1, padx=2, pady=(5, 0))
        ttk.Label(options_frame, text="\u00b0").grid(row=1, column=2, sticky="w", pady=(5, 0))

        # Row 1: Time
        ttk.Label(options_frame, text="Time:").grid(row=1, column=3, sticky="w", padx=(15, 5), pady=(5, 0))
        self.servo_time_var = tk.IntVar(value=self.settings.get("servo_time", 1000))
        self.servo_time_spin = ttk.Spinbox(
            options_frame, from_=100, to=10000, increment=100, width=6,
            textvariable=self.servo_time_var,
        )
        self.servo_time_spin.grid(row=1, column=4, padx=2, pady=(5, 0))
        ttk.Label(options_frame, text="ms").grid(row=1, column=5, sticky="w", pady=(5, 0))

        # Row 2: Buttons
        opt_btn_frame = ttk.Frame(options_frame)
        opt_btn_frame.grid(row=2, column=0, columnspan=6, pady=(8, 0), sticky="w")

        self.apply_btn = ttk.Button(
            opt_btn_frame, text="Apply", width=10,
            command=self._apply_servo_config, state="disabled",
        )
        self.apply_btn.pack(side="left", padx=(0, 5))

        self.setzero_btn = ttk.Button(
            opt_btn_frame, text="Set Zero", width=10,
            command=self._set_zero, state="disabled",
        )
        self.setzero_btn.pack(side="left", padx=(0, 5))

        self.getconfig_btn = ttk.Button(
            opt_btn_frame, text="Read from device", width=16,
            command=self._read_config_from_device, state="disabled",
        )
        self.getconfig_btn.pack(side="left")

        # --- Settings Frame ---
        settings_frame = ttk.LabelFrame(self.root, text="Settings", padding=10)
        settings_frame.pack(fill="x", padx=10, pady=5)

        self.autostart_var = tk.BooleanVar(value=is_autostart_enabled())
        self.autostart_check = ttk.Checkbutton(
            settings_frame,
            text="Start with Windows (minimized to tray)",
            variable=self.autostart_var,
            command=self._toggle_autostart,
        )
        self.autostart_check.pack(anchor="w")

        ttk.Label(
            settings_frame,
            text="Closing the window minimizes to tray. Right-click tray icon to quit.",
            foreground="gray",
            font=("Segoe UI", 8),
        ).pack(anchor="w", pady=(4, 0))

        # --- Manual Command Frame ---
        cmd_frame = ttk.LabelFrame(self.root, text="Send Command", padding=10)
        cmd_frame.pack(fill="x", padx=10, pady=5)

        self.cmd_entry = ttk.Entry(cmd_frame, width=42)
        self.cmd_entry.pack(side="left", padx=(0, 5))
        self.cmd_entry.bind("<Return>", lambda _: self._send_manual())

        self.send_btn = ttk.Button(cmd_frame, text="Send", command=self._send_manual, state="disabled")
        self.send_btn.pack(side="left")

        # --- Log Frame ---
        log_frame = ttk.LabelFrame(self.root, text="Log", padding=10)
        log_frame.pack(fill="both", expand=True, padx=10, pady=(5, 10))

        self.log_text = scrolledtext.ScrolledText(log_frame, height=10, state="disabled", font=("Consolas", 9))
        self.log_text.pack(fill="both", expand=True)

        bottom_bar = ttk.Frame(log_frame)
        bottom_bar.pack(fill="x", pady=(5, 0))

        ttk.Button(bottom_bar, text="Clear Log", command=self._clear_log).pack(side="right")

    # -----------------------------------------------------------------
    # Connection
    # -----------------------------------------------------------------
    def _update_port_list(self):
        ports_detailed = self.serial.list_ports_detailed()
        display = [f"{dev}  ({desc})" for dev, desc in ports_detailed]
        devices = [dev for dev, _ in ports_detailed]
        self.port_combo["values"] = display
        self._port_devices = devices
        if devices and not self.port_var.get():
            self.port_combo.current(0)

    def _auto_detect(self):
        port = self.serial.auto_detect()
        if port:
            if hasattr(self, "_port_devices") and port in self._port_devices:
                idx = self._port_devices.index(port)
                self.port_combo.current(idx)
            self._log(f"Auto-detected: {port}")
        else:
            self._log("Auto-detect: no Arduino found. Select a port manually.")

    def _get_selected_port(self) -> Optional[str]:
        idx = self.port_combo.current()
        if idx >= 0 and hasattr(self, "_port_devices"):
            return self._port_devices[idx]
        return None

    def _auto_connect(self, port_name: str):
        """Try to auto-connect to a previously used port."""
        if hasattr(self, "_port_devices") and port_name in self._port_devices:
            idx = self._port_devices.index(port_name)
            self.port_combo.current(idx)
            self._connect()

    def _toggle_connection(self):
        if self.serial.is_connected:
            self._disconnect()
        else:
            self._connect()

    def _connect(self):
        port = self._get_selected_port()
        if not port:
            messagebox.showwarning("No Port", "Select a COM port first.")
            return
        try:
            greeting = self.serial.connect(port)
            self._log(f"Connected to {port}")
            if greeting:
                self._log(greeting)
            self._set_connected(True)

            # Save last used port
            self.settings["last_port"] = port
            save_settings(self.settings)

            # Read config from device and sync UI
            self._read_config_from_device()

            # Check if shutter was left open (from state file)
            if load_state():
                self._log("INFO: Shutter was open at last exit, ensuring closed...")
                self._send_command("CLOSE")
            else:
                self._send_command("STATUS")
        except Exception as e:
            messagebox.showerror("Connection Error", str(e))

    def _disconnect(self):
        self.serial.disconnect()
        self._log("Disconnected")
        self._set_connected(False)

    def _set_connected(self, connected: bool):
        state = "normal" if connected else "disabled"
        self.open_btn.config(state=state)
        self.close_btn.config(state=state)
        self.toggle_btn.config(state=state)
        self.send_btn.config(state=state)
        self.apply_btn.config(state=state)
        self.setzero_btn.config(state=state)
        self.getconfig_btn.config(state=state)

        if connected:
            self.connect_btn.config(text="Disconnect")
            self.status_label.config(text="Connected", foreground="green")
            self.port_combo.config(state="disabled")
        else:
            self.connect_btn.config(text="Connect")
            self.status_label.config(text="Disconnected", foreground="red")
            self.port_combo.config(state="readonly")
            self._update_shutter_state(False)
        self._update_tray_icon()

    # -----------------------------------------------------------------
    # Commands
    # -----------------------------------------------------------------
    def _send_command(self, cmd: str):
        try:
            response = self.serial.send(cmd)
            if response:
                self._log(response)
                self._parse_status(response)
        except ConnectionError:
            self._log("ERROR: Connection lost")
            self._set_connected(False)

    def _open(self):
        self._send_command("OPEN")

    def _close(self):
        self._send_command("CLOSE")

    def _toggle(self):
        self._send_command("TOGGLE")

    def _send_manual(self):
        cmd = self.cmd_entry.get().strip()
        if cmd:
            self._log(f"> {cmd}")
            self._send_command(cmd)
            self.cmd_entry.delete(0, "end")

    # -----------------------------------------------------------------
    # Servo Options
    # -----------------------------------------------------------------
    def _apply_servo_config(self):
        """Send current servo parameters to the Arduino and save locally."""
        left = self.servo_left_var.get()
        right = self.servo_right_var.get()
        stop = self.servo_stop_var.get()
        t = self.servo_time_var.get()
        self._send_command(f"SET LEFT {left}")
        self._send_command(f"SET RIGHT {right}")
        self._send_command(f"SET STOP {stop}")
        self._send_command(f"SET TIME {t}")
        # Save to local settings
        self.settings["servo_left"] = left
        self.settings["servo_right"] = right
        self.settings["servo_stop"] = stop
        self.settings["servo_time"] = t
        save_settings(self.settings)
        self._log("Servo config applied and saved.")

    def _set_zero(self):
        """Send SETZERO command to move servo to 0 degrees for calibration."""
        self._send_command("SETZERO")

    def _read_config_from_device(self):
        """Read current servo config from the Arduino and update UI."""
        try:
            response = self.serial.send("GETCONFIG")
            if response:
                self._log(response)
                self._parse_config(response)
        except ConnectionError:
            self._log("ERROR: Connection lost")
            self._set_connected(False)

    def _parse_config(self, text: str):
        """Parse CONFIG: LEFT=x RIGHT=y STOP=z TIME=t response."""
        for line in text.splitlines():
            if line.startswith("CONFIG:") and "=" in line:
                parts = line.split(":", 1)[1].strip().split()
                for part in parts:
                    if "=" in part:
                        key, val = part.split("=", 1)
                        try:
                            v = int(val)
                            if key == "LEFT":
                                self.servo_left_var.set(v)
                            elif key == "RIGHT":
                                self.servo_right_var.set(v)
                            elif key == "STOP":
                                self.servo_stop_var.set(v)
                            elif key == "TIME":
                                self.servo_time_var.set(v)
                        except ValueError:
                            pass
                # Save locally
                self.settings["servo_left"] = self.servo_left_var.get()
                self.settings["servo_right"] = self.servo_right_var.get()
                self.settings["servo_stop"] = self.servo_stop_var.get()
                self.settings["servo_time"] = self.servo_time_var.get()
                save_settings(self.settings)
                self._log("Config synced from device.")

    # -----------------------------------------------------------------
    # Settings
    # -----------------------------------------------------------------
    def _toggle_autostart(self):
        enabled = self.autostart_var.get()
        set_autostart(enabled)
        self._log(f"Start with Windows: {'enabled' if enabled else 'disabled'}")

    # -----------------------------------------------------------------
    # Status
    # -----------------------------------------------------------------
    def _parse_status(self, text: str):
        for line in text.splitlines():
            if line.startswith("STATUS:"):
                state = line.split(":", 1)[1].strip()
                self._update_shutter_state(state == "OPEN")

    def _update_shutter_state(self, is_open: bool):
        self.shutter_open = is_open
        self._draw_indicator(is_open)
        self.shutter_label.config(
            text="OPEN" if is_open else "CLOSED",
            foreground="#2ecc71" if is_open else "#e74c3c",
        )
        save_state(is_open)
        self._update_tray_icon()

    def _draw_indicator(self, is_open: bool):
        self.shutter_indicator.delete("all")
        color = "#2ecc71" if is_open else "#e74c3c"
        self.shutter_indicator.create_oval(4, 4, 32, 32, fill=color, outline="")

    # -----------------------------------------------------------------
    # Serial Polling
    # -----------------------------------------------------------------
    def _poll_serial(self):
        if self.serial.is_connected:
            try:
                data = self.serial.read_available()
                if data:
                    self._log(data)
                    self._parse_status(data)
            except Exception:
                pass
        self.root.after(self.POLL_INTERVAL_MS, self._poll_serial)

    # -----------------------------------------------------------------
    # System Tray (Windows 11)
    # -----------------------------------------------------------------
    def _minimize_to_tray(self):
        if not HAS_TRAY:
            self.root.iconify()
            return
        self.root.withdraw()
        self._create_tray_icon()

    def _create_tray_icon(self):
        if self.tray_icon:
            return
        color = "green" if self.shutter_open else "red"
        menu = pystray.Menu(
            pystray.MenuItem("Open Shutter", lambda: self._tray_command("OPEN")),
            pystray.MenuItem("Close Shutter", lambda: self._tray_command("CLOSE")),
            pystray.MenuItem("Toggle", lambda: self._tray_command("TOGGLE")),
            pystray.Menu.SEPARATOR,
            pystray.MenuItem("Show Window", self._restore_from_tray),
            pystray.MenuItem("Quit", self._quit_from_tray),
        )
        self.tray_icon = pystray.Icon(
            "CamShutter", create_tray_image(color), "CamShutter", menu
        )
        # Double-click on tray icon restores the window
        self.tray_icon.on_double_click = lambda icon, item: self._restore_from_tray()
        threading.Thread(target=self.tray_icon.run, daemon=True).start()

    def _update_tray_icon(self):
        if self.tray_icon:
            color = "green" if self.shutter_open else "red"
            self.tray_icon.icon = create_tray_image(color)
            self.tray_icon.title = f"CamShutter - {'OPEN' if self.shutter_open else 'CLOSED'}"

    def _tray_command(self, cmd: str):
        if self.serial.is_connected:
            self._send_command(cmd)

    def _restore_from_tray(self, icon=None, item=None):
        if self.tray_icon:
            self.tray_icon.stop()
            self.tray_icon = None
        self.root.after(0, self.root.deiconify)

    def _quit_from_tray(self, icon=None, item=None):
        if self.tray_icon:
            self.tray_icon.stop()
            self.tray_icon = None
        self.root.after(0, self._quit)

    # -----------------------------------------------------------------
    # Windows Shutdown Hook
    # -----------------------------------------------------------------
    def _register_shutdown_hook(self):
        """Register a handler so the shutter closes when Windows shuts down."""
        if sys.platform == "win32":
            try:
                import win32api
                win32api.SetConsoleCtrlHandler(self._win32_shutdown_handler, True)
            except ImportError:
                import atexit
                atexit.register(self._shutdown_shutter)
        else:
            import atexit
            atexit.register(self._shutdown_shutter)

    def _win32_shutdown_handler(self, event: int) -> bool:
        """Handle Windows shutdown/logoff events."""
        if event in (2, 5, 6):
            self._shutdown_shutter()
        return False

    def _shutdown_shutter(self):
        """Send SHUTDOWN command to ensure the shutter closes."""
        if self.serial.is_connected:
            try:
                self.serial.send("SHUTDOWN")
                save_state(False)
            except Exception:
                pass

    # -----------------------------------------------------------------
    # Logging
    # -----------------------------------------------------------------
    def _log(self, text: str):
        timestamp = time.strftime("%H:%M:%S")
        self.log_text.config(state="normal")
        self.log_text.insert("end", f"[{timestamp}] {text}\n")
        self.log_text.see("end")
        self.log_text.config(state="disabled")

    def _clear_log(self):
        self.log_text.config(state="normal")
        self.log_text.delete("1.0", "end")
        self.log_text.config(state="disabled")

    # -----------------------------------------------------------------
    # Lifecycle
    # -----------------------------------------------------------------
    def _quit(self):
        """Fully quit the application (from tray menu only)."""
        self._shutdown_shutter()
        self.serial.disconnect()
        if self.tray_icon:
            self.tray_icon.stop()
        self.root.destroy()

    def run(self):
        self.root.mainloop()


def main():
    start_minimized = "--minimized" in sys.argv
    app = CamShutterApp(start_minimized=start_minimized)
    app.run()


if __name__ == "__main__":
    main()
