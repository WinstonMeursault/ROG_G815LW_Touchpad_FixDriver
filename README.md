# ASUS ROG Strix G18 Touchpad Driver

Userspace I2C HID driver for the ASUS ROG Strix G18 (G815LW) touchpad (ASUF1209)
on Linux, where the kernel I2C HID subsystem cannot bind due to an Intel LPSS
ACPI enumeration conflict (see `ASUS_ROG_G18_DIAGNOSIS.md`).

## Current Status

**Working:** Single-finger cursor movement and left/right/middle click via
virtual touchpad emulation (boot protocol relative-to-absolute conversion).  
**Not working:** Multi-touch — device firmware is locked to boot protocol
(Report ID 0x01 only). See `ASUS_ROG_G18_DIAGNOSIS.md` and `tools/` for
full investigation results.

## Build

```bash
cmake -S . -B build -DCMAKE_BUILD_TYPE=Release
cmake --build build
```

## Usage

```bash
# Run manually (default 4.0x sensitivity)
sudo ./build/touchpad_driver

# Adjust cursor speed (-s FLOAT, higher = faster)
sudo ./build/touchpad_driver -s 3.0
sudo ./build/touchpad_driver -s 6.0

# Verbose mode (diagnostic output)
sudo ./build/touchpad_driver -v

# Install system-wide + systemd service
sudo cmake --install build
sudo systemctl enable --now touchpad-driver
```

If installed as a systemd service, add sensitivity to the service file:

```ini
ExecStart=/usr/local/bin/touchpad_driver -s 4.0
```

## Architecture

```
src/
├── i2c_hid_device.h/cpp  — I2C HID transport layer (commands, input register read)
├── uinput_device.h/cpp   — uinput device abstraction (create, events, destroy)
└── main.cpp              — signal handling, main poll loop, HID report parsing

tools/                     — Python diagnostic scripts
docs/specs/                 — Design documentation
```

## Dependencies

- Linux kernel headers (`linux/i2c-dev.h`, `linux/uinput.h`)
- C++17 compiler (GCC 11+ or Clang 14+)
- CMake 3.16+
- No external libraries

## License

MIT
