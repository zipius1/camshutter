#!/usr/bin/env python3
"""
CamShutter CLI
A command-line interface to control the CamShutter device over serial.

Usage:
    python camshutter_cli.py                  # Interactive mode (auto-detect port)
    python camshutter_cli.py --port /dev/ttyUSB0
    python camshutter_cli.py --port COM3 --command OPEN
"""

import argparse
import sys
import time

import serial
import serial.tools.list_ports


def find_arduino_port() -> str | None:
    """Try to auto-detect an Arduino serial port."""
    for port in serial.tools.list_ports.comports():
        desc = (port.description or "").lower()
        if any(kw in desc for kw in ("arduino", "ch340", "cp210", "ftdi", "usb serial")):
            return port.device
    ports = serial.tools.list_ports.comports()
    if len(ports) == 1:
        return ports[0].device
    return None


def connect(port: str, baud: int = 9600) -> serial.Serial:
    """Open a serial connection and wait for the Arduino to reset."""
    ser = serial.Serial(port, baud, timeout=1)
    time.sleep(2)
    # Drain startup messages
    while ser.in_waiting:
        print(ser.readline().decode("utf-8", errors="replace").strip())
    return ser


def send_command(ser: serial.Serial, cmd: str) -> str:
    """Send a command and return the response."""
    ser.write(f"{cmd}\n".encode("utf-8"))
    time.sleep(0.15)
    lines: list[str] = []
    while ser.in_waiting:
        line = ser.readline().decode("utf-8", errors="replace").strip()
        if line:
            lines.append(line)
    return "\n".join(lines)


def interactive_mode(ser: serial.Serial):
    """Run an interactive REPL."""
    print("CamShutter CLI  (type 'help' for commands, 'quit' to exit)\n")
    while True:
        try:
            cmd = input("camshutter> ").strip()
        except (EOFError, KeyboardInterrupt):
            print()
            break

        if not cmd:
            continue
        if cmd.lower() in ("quit", "exit", "q"):
            break
        if cmd.lower() == "help":
            print("  OPEN      Open the shutter")
            print("  CLOSE     Close the shutter")
            print("  TOGGLE    Toggle the shutter")
            print("  STATUS    Show current state")
            print("  PING      Check connection")
            print("  VERSION   Firmware version")
            print("  SHUTDOWN  Close shutter (PC shutdown)")
            print("  quit      Exit this CLI")
            continue

        response = send_command(ser, cmd)
        if response:
            print(response)


def main():
    parser = argparse.ArgumentParser(description="CamShutter CLI Controller")
    parser.add_argument("--port", "-p", help="Serial port (auto-detect if omitted)")
    parser.add_argument("--baud", "-b", type=int, default=9600, help="Baud rate (default: 9600)")
    parser.add_argument("--command", "-c", help="Send a single command and exit")
    args = parser.parse_args()

    port = args.port or find_arduino_port()
    if not port:
        print("ERROR: No serial port found. Use --port to specify one.")
        print("Available ports:")
        for p in serial.tools.list_ports.comports():
            print(f"  {p.device}  ({p.description})")
        sys.exit(1)

    print(f"Connecting to {port}...")
    try:
        ser = connect(port, args.baud)
    except serial.SerialException as e:
        print(f"ERROR: {e}")
        sys.exit(1)

    try:
        if args.command:
            response = send_command(ser, args.command)
            if response:
                print(response)
        else:
            interactive_mode(ser)
    finally:
        # Close shutter on exit
        send_command(ser, "SHUTDOWN")
        ser.close()
        print("Disconnected.")


if __name__ == "__main__":
    main()
