# CamShutter

A servo-driven physical camera shutter for your webcam, controlled via Arduino + a Windows 11 companion app.

> Privacy made tangible: physically cover your webcam lens with the press of a button or a click in the app.

## Features

- **Physical button** to toggle the shutter open/closed
- **Windows 11 companion app** (GUI) with system tray support
- **Start with Windows** — launches minimized to tray on boot
- **Always-on tray icon** — closing the window minimizes to tray; double-click to restore
- **EEPROM state memory** — firmware remembers shutter state across power cycles
- **Servo options panel** — tune left/stop/right angles and move duration from the app
- **Set Zero** — move servo to 0° for calibration without reopening the IDE
- **Auto-close on startup** — guarantees shutter is closed when the app connects
- **Auto-close on shutdown** — shutter closes when your PC powers off
- **Build as .exe** — package with PyInstaller, no Python required on target PC
- **CLI tool** for scripting and automation
- **Serial protocol** — easy to integrate with any language or tool
- **Status LED** — built-in LED shows shutter state at a glance

## Hardware

### Components

| Part              | Qty | Notes                        |
|-------------------|-----|------------------------------|
| Arduino Uno/Nano  | 1   | Any ATmega328P board works   |
| SG90 Micro Servo  | 1   | Continuous rotation or standard |
| Momentary button  | 1   | Normally open, push-to-close |
| Jumper wires      | ~5  |                              |
| USB cable         | 1   | For power + serial comms     |

### Wiring Diagram

```
Arduino             Component
────────            ─────────
Pin 2  ──────────── Button (one leg)
GND    ──────────── Button (other leg)

Pin 9  ──────────── Servo signal (orange/yellow)
5V     ──────────── Servo power  (red)
GND    ──────────── Servo ground (brown/black)
```

> The button uses `INPUT_PULLUP`, so no external resistor is needed.

## Firmware Setup

### Using PlatformIO (recommended)

```bash
cd firmware
pio run -e uno          # Build for Arduino Uno
pio run -e uno -t upload  # Upload to board
pio device monitor      # Open serial monitor
```

### Using Arduino IDE

1. Open `firmware/src/main.cpp`
2. Install the `Servo` library (built-in)
3. Select your board and port
4. Upload

## Companion App (Windows 11)

### Quick Start

```bash
cd companion-app
install.bat          # Install Python dependencies
run.bat              # Launch the GUI
```

### Build as .exe (no Python needed)

```bash
cd companion-app
build.bat            # Creates dist/CamShutter.exe
```

The resulting `CamShutter.exe` is a single portable file you can place anywhere.

### Manual Install

```bash
cd companion-app
pip install -r requirements.txt
python camshutter.py
```

### Features

- **Auto-detect** Arduino COM port
- **Open / Close / Toggle** buttons
- **System tray** icon — closing the window minimizes to tray
- **Double-click tray icon** to restore the window
- **Right-click tray icon** for quick shutter controls or Quit
- **Start with Windows** checkbox — auto-launches minimized to tray on boot
- **Options panel** — adjust servo left/stop/right angles and move duration live
- **Set Zero** button — moves servo to 0° for physical calibration
- **Read from device** — syncs the app with the current Arduino config
- **State persistence** — remembers last port and servo config, ensures shutter is closed on connect
- **Shutdown hook** — auto-closes shutter when Windows shuts down
- **Manual command** input for direct serial commands
- **Live log** of all serial communication

### CLI Mode

```bash
# Interactive REPL
python camshutter_cli.py

# Single command
python camshutter_cli.py --command OPEN
python camshutter_cli.py --command CLOSE

# Specify port
python camshutter_cli.py --port COM3
```

## Serial Protocol

All commands are sent as newline-terminated strings at 9600 baud.

| Command    | Response               | Description                      |
|------------|------------------------|----------------------------------|
| `OPEN`     | `STATUS: OPEN`         | Open the shutter                 |
| `CLOSE`    | `STATUS: CLOSED`       | Close the shutter                |
| `TOGGLE`   | `STATUS: OPEN/CLOSED`  | Toggle current state             |
| `STATUS`   | `STATUS: OPEN/CLOSED`  | Query current state              |
| `SHUTDOWN` | `STATUS: CLOSED`       | Close shutter (PC shutdown)      |
| `SETZERO`  | `INFO: Servo at zero`  | Move servo to 0° (calibration)   |
| `SET LEFT n`  | `CONFIG: LEFT = n`  | Set open direction angle (0-180) |
| `SET RIGHT n` | `CONFIG: RIGHT = n` | Set close direction angle (0-180)|
| `SET STOP n`  | `CONFIG: STOP = n`  | Set stop angle (0-180)           |
| `SET TIME n`  | `CONFIG: TIME = n`  | Set move duration in ms (100-10000)|
| `GETCONFIG`| `CONFIG: LEFT=.. RIGHT=.. STOP=.. TIME=..` | Query current servo config |
| `PING`     | `PONG`                 | Connection check                 |
| `VERSION`  | `VERSION: x.y.z`      | Firmware version                 |

## Configuration

Edit `firmware/include/config.h` to customize:

```cpp
#define PIN_BUTTON        2     // Button pin
#define PIN_SERVO         9     // Servo pin
#define SERVO_STOP        90    // Stop signal (no movement)
#define SERVO_LEFT        0     // Full speed left  (open direction)
#define SERVO_RIGHT       180   // Full speed right (close direction)
#define MOVE_DURATION_MS  1000  // Spin duration per direction (ms)
#define DEBOUNCE_DELAY_MS 50    // Button debounce (ms)
```

> These are the **default** values. You can also change them at runtime from the
> companion app's **Options** panel or via the `SET` serial commands.
> Values are saved to Arduino EEPROM and persist across power cycles.

## Project Structure

```
camshutter/
├── firmware/
│   ├── include/
│   │   └── config.h          # Pin & servo configuration
│   ├── src/
│   │   └── main.cpp          # Arduino firmware (EEPROM state)
│   └── platformio.ini        # PlatformIO build config
├── companion-app/
│   ├── camshutter.py         # GUI app (Windows 11)
│   ├── camshutter_cli.py     # CLI tool
│   ├── requirements.txt      # Python dependencies
│   ├── build.bat             # Build .exe with PyInstaller
│   ├── install.bat           # Install dependencies
│   └── run.bat               # Launch the GUI
├── LICENSE
└── README.md
```

## License

MIT
