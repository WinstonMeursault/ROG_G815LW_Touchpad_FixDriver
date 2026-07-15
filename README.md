# ASUS ROG Strix G18 Touchpad Driver

Userspace I2C HID driver for the ASUS ROG Strix G18 (G815LW) touchpad
(ASUF1209) on Linux. Works around an Intel LPSS ACPI enumeration conflict
that prevents the kernel I2C HID subsystem from binding.

## Current Status

| Feature | Status |
|---------|--------|
| Cursor movement | Working (virtual touchpad via boot-protocol relative-to-absolute conversion) |
| Sensitivity control | Working (`-s` flag, default 4.0x) |
| Left/right/middle click (physical) | Working |
| System recognition as touchpad | Working (ABS_MT axes + INPUT_PROP_BUTTONPAD) |
| Tap-to-click suppression | Partial (click-at-touch-down gate; firmware tap-to-click may still leak through) |
| Multi-touch / gestures | Impossible (firmware locked to boot protocol, Report ID 0x01 only) |

See `ASUS_ROG_G18_DIAGNOSIS.md` for the full hardware analysis and
`tools/` for the protocol investigation scripts.

## Quick Start

```bash
cmake -S . -B build -DCMAKE_BUILD_TYPE=Release
cmake --build build
sudo ./build/touchpad_driver
```

## Usage

```
touchpad_driver [-v] [-s SENSITIVITY]

  -v, --verbose       Print diagnostic output (I2C hex dumps, event tracing)
  -s, --sensitivity   Cursor speed multiplier (default 4.0, range 0.5–10.0)
```

```bash
sudo ./build/touchpad_driver              # default 4.0x
sudo ./build/touchpad_driver -s 6.0       # faster
sudo ./build/touchpad_driver -v -s 3.0    # verbose + slower
```

### systemd auto-start

```bash
sudo cmake --install build
# Edit /usr/local/lib/systemd/system/touchpad-driver.service to set -s
sudo systemctl enable --now touchpad-driver
```

## How It Works

The touchpad firmware only emits boot protocol reports (Report ID 0x01):
`[buttons 1B] [X delta: s8] [Y delta: s8] [wheel: s8]`.

The driver accumulates these relative deltas into an absolute virtual finger
position and injects ABS_MT events via uinput, simulating a standard touchpad.
Finger presence is detected via poll timeout (~48ms of zero data).

The click gate requires BTN_LEFT to be either:
1. Present at finger-down (physical press on touch), or
2. Held for ≥6 consecutive reports (~48ms, covers press after moving).

This filters most firmware tap-to-click glitches that fire BTN_LEFT only at
finger lift.

## Architecture

```
src/
├── i2c_hid_device.h/cpp  — I2C HID transport (RAII, commands, register read)
├── uinput_device.h/cpp   — uinput abstraction (create, events, axis setup)
└── main.cpp              — signal handling, poll loop, relative-to-absolute conversion

tools/                     — Python diagnostic scripts for protocol analysis
docs/specs/                — Design documentation
```

## Dependencies

- Linux kernel headers (`linux/i2c-dev.h`, `linux/uinput.h`)
- C++17 compiler (GCC 11+ or Clang 14+)
- CMake 3.16+
- No external libraries

## License

MIT
