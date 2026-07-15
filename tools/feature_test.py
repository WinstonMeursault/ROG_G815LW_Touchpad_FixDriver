#!/usr/bin/env python3
"""Test enabling multi-touch via Input Mode feature report (Report ID 3)."""
import fcntl, os, struct, sys, time

I2C_SLAVE = 0x0703
REG_INPUT = 0x0003
REG_CMD   = 0x0005
REG_OUTPUT = 0x0004

def write16(fd, val):
    os.write(fd, struct.pack("<H", val))

def send_cmd(fd, opcode, data=b""):
    enc = REG_CMD | (opcode << 8)
    os.write(fd, struct.pack("<H", enc) + data)

def set_report(fd, report_type, report_id, report_data=b""):
    """SET_REPORT opcode 0x03."""
    data = bytes([report_type, report_id]) + report_data
    send_cmd(fd, 0x03, data)

def set_feature(fd, report_id, report_data=b""):
    """Shorthand for SET_REPORT with type=Feature(3)."""
    set_report(fd, 0x03, report_id, report_data)

def get_report(fd, report_type, report_id, length):
    """GET_REPORT opcode 0x02."""
    data = bytes([report_type, report_id])
    enc = REG_CMD | (0x02 << 8)
    os.write(fd, struct.pack("<H", enc) + data)
    return os.read(fd, length)

def read_input(fd):
    write16(fd, REG_INPUT)
    return os.read(fd, 52)

def hexstr(data, maxlen=32):
    return ' '.join(f'{b:02x}' for b in data[:maxlen])

fd = os.open("/dev/i2c-1", os.O_RDWR)
fcntl.ioctl(fd, I2C_SLAVE, 0x15)

# Reset to clean state
print("=== Reset + SET_POWER ON ===")
send_cmd(fd, 0x01)       # RESET
time.sleep(0.3)
send_cmd(fd, 0x08, b"\x00")  # SET_POWER ON
time.sleep(0.3)

# 1. Try setting Input Mode (Report ID 3) - values 0, 1, 2
for mode in range(3):
    print(f"\n=== Test Input Mode = {mode} ===")
    set_feature(fd, 0x03, bytes([mode]))
    time.sleep(0.1)
    
    # Poll input register
    seen_rids = set()
    for i in range(80):
        data = read_input(fd)
        if len(data) >= 2:
            dlen = data[0] | (data[1] << 8)
            if dlen > 0 and len(data) >= 2 + dlen:
                rid = data[2]
                seen_rids.add(rid)
        time.sleep(0.01)
    print(f"  Reports seen: {seen_rids}")

# 2. Try Report ID 7 (1-bit digitizer control)
print("\n=== Test Report ID 7 (Feature, 1bit) ===")
send_cmd(fd, 0x01)       # RESET
time.sleep(0.3)
send_cmd(fd, 0x08, b"\x00")
time.sleep(0.2)

for val in range(2):
    print(f"\n  Value = {val}:")
    set_feature(fd, 0x07, bytes([val]))
    time.sleep(0.1)
    seen_rids = set()
    for i in range(80):
        data = read_input(fd)
        if len(data) >= 2:
            dlen = data[0] | (data[1] << 8)
            if dlen > 0 and len(data) >= 2 + dlen:
                rid = data[2]
                seen_rids.add(rid)
        time.sleep(0.01)
    print(f"    Reports seen: {seen_rids}")

# 3. Try combining: Input Mode=2 + Report ID 7=1
print("\n=== Test combo: Input Mode=2, RID7=1 ===")
send_cmd(fd, 0x01)       # RESET
time.sleep(0.3)
send_cmd(fd, 0x08, b"\x00")
time.sleep(0.2)
set_feature(fd, 0x03, b"\x02")  # Input Mode = 2
time.sleep(0.1)
set_feature(fd, 0x07, b"\x01")  # Enable
time.sleep(0.1)

seen_rids = set()
for i in range(80):
    data = read_input(fd)
    if len(data) >= 2:
        dlen = data[0] | (data[1] << 8)
        if dlen > 0 and len(data) >= 2 + dlen:
            rid = data[2]
            seen_rids.add(rid)
    time.sleep(0.01)
print(f"  Reports seen: {seen_rids}")

# 4. Try different feature report values
# Report ID 2: Contact Count Max (set to 5) + Button Count
print("\n=== Test Report ID 2 (Contact Count Max) ===")
send_cmd(fd, 0x01)
time.sleep(0.3)
send_cmd(fd, 0x08, b"\x00")
time.sleep(0.2)

# First try SET_PROTOCOL(report) before any feature
send_cmd(fd, 0x07, b"\x01")
time.sleep(0.1)
set_feature(fd, 0x03, b"\x02")  # Input Mode = multi-touch
time.sleep(0.1)

seen_rids = set()
for i in range(80):
    data = read_input(fd)
    if len(data) >= 2:
        dlen = data[0] | (data[1] << 8)
        if dlen > 0 and len(data) >= 2 + dlen:
            rid = data[2]
            seen_rids.add(rid)
    time.sleep(0.01)
print(f"  Reports seen: {seen_rids}")

os.close(fd)
print("\n=== Done ===")
