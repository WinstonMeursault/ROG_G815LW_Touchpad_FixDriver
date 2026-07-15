# C++ Touchpad Userspace Driver Design

**Date:** 2026-07-15
**Target:** ASUS ROG Strix G18 G815LW — Intel Arrow Lake-HX I2C HID touchpad
**Language:** C++17
**Build system:** CMake 3.16+

---

## Problem Summary

The kernel's I2C HID subsystem cannot bind to the touchpad (ASUF1209) because Intel LPSS
creates a platform device from the ACPI child, which blocks I2C client enumeration.
A userspace driver bypasses this by talking to `/dev/i2c-1` directly and injecting
events via uinput.

This driver is a C++ rewrite of the working Python prototype.

---

## Architecture

```
┌─────────────┐     ┌──────────────┐     ┌──────────────┐
│  main.cpp   │────▶│ I2CHIDDevice │────▶│ /dev/i2c-1   │
│  main loop  │     │ I2C transport│     │ addr 0x15    │
│  signal     │     └──────────────┘     └──────────────┘
│  dispatch   │
│             │     ┌──────────────┐     ┌──────────────┐
│             │────▶│ UInputDevice │────▶│ /dev/uinput  │
│             │     │ event inject │     │              │
└─────────────┘     └──────────────┘     └──────────────┘
```

Three source files, each with one responsibility:

| File | Responsibility |
|------|---------------|
| `src/i2c_hid_device.h/cpp` | I2C device open/close, HID command encoding, input register read |
| `src/uinput_device.h/cpp` | uinput creation (ioctl chain), event emission, cleanup on destroy |
| `src/main.cpp` | Signal handling, main poll loop, HID report parsing, touch/mouse dispatch |

---

## Key Design Decisions

### 1. RAII for Device Cleanup
Both `I2CHIDDevice` and `UInputDevice` close their file descriptors in destructors.
Signal handler sets an `std::atomic<bool>` flag; main loop exits cleanly, destructors
run during stack unwind. No resource leaks on SIGINT/SIGTERM.

### 2. Multi-Touch Slot Tracking Fix
The Python prototype assigned slots sequentially (0, 1, 2, ...) based on iteration
order, which causes finger-swap artifacts when a finger lifts and a different one
reappears. The C++ version uses `contact_id` (bits 4-7 of the per-finger flags byte)
as the stable slot identifier, matching how the hardware tracks individual contacts.

### 3. Zero External Dependencies
Only Linux kernel headers (`<linux/i2c-dev.h>`, `<linux/uinput.h>`, `<linux/input.h>`)
and the C++17 standard library. No libusb, no hidapi, no Boost.

### 4. Correct uinput_setup Layout
The Python prototype packed `uinput_setup` with name before `input_id`, which is
incorrect per the kernel struct definition. The C++ version uses the correct layout:
`struct input_id` first, then `name[80]`, then `ff_effects_max`.

---

## Data Flow

```
poll loop (~120 Hz, 8ms interval):
  1. write INPUT_REG (0x0003) to I2C fd
  2. read 52 bytes from I2C fd
  3. parse LE16 length prefix → extract HID report body
  4. switch on report[0]:
     - 0x01 (Mouse):     parse 5-byte mouse report → EV_REL + EV_KEY events
     - 0x04 (Touch):     parse per-finger 5-byte blocks → ABS_MT events
  5. write input_event structs to uinput fd
```

---

## HID Report Formats (from hardware verification)

**Report ID 0x01 (Mouse)** — 5 bytes:
```
[0x01] [buttons|pad:1B] [X:s8] [Y:s8] [Wheel:s8]
```

**Report ID 0x04 (Multi-Touch)** — 5 bytes per finger, max 5 fingers:
```
[0x04] [tip:1|in_range:1|pad:2|contact_id:4] [X:u16 LE] [Y:u16 LE]
```

Touch resolution: X=0-4762, Y=0-3099

---

## Error Handling

- I2C open failure → exit with error message (likely missing `i2c-dev` module)
- I2C read/write failure → log warning, continue (non-fatal transient)
- uinput creation failure → exit with error message (likely missing `uinput` module)
- HID report parse failure → log warning, skip malformed report

---

## Build & Install

```bash
mkdir build && cd build
cmake .. -DCMAKE_BUILD_TYPE=Release
make
sudo make install    # installs to /usr/local/bin + systemd unit
```

### CMake Targets
- `touchpad_driver` — the executable
- `install` — install binary + systemd unit
- `uninstall` — remove installed files

---

## systemd Integration

```ini
[Unit]
Description=ASUS ROG Strix G18 Touchpad Userspace Driver
After=multi-user.target

[Service]
Type=simple
ExecStart=/usr/local/bin/touchpad_driver
Restart=on-failure
RestartSec=5
Nice=-10

[Install]
WantedBy=multi-user.target
```

---

## Open Issues (not in scope for this version)

- Gesture recognition (pinch, scroll, 3-finger swipe)
- Power management (suspend/resume)
- Configuration file for sensitivity/acceleration
- DKMS kernel module as permanent fix (see diagnosis report section "已知但未尝试的方案")
