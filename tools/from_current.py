#!/usr/bin/env python3
"""Test from device's current running state (no power cycle)."""
import fcntl, os, struct, time

I2C_SLAVE = 0x0703
REG_INPUT = 0x0003
REG_CMD   = 0x0005

def write16(fd, val):
    os.write(fd, struct.pack("<H", val))

def send_cmd(fd, opcode, data=b""):
    enc = REG_CMD | (opcode << 8)
    os.write(fd, struct.pack("<H", enc) + data)

def set_feature(fd, report_id, report_data=b""):
    data = bytes([0x03, report_id]) + report_data
    send_cmd(fd, 0x03, data)

def read_input(fd):
    write16(fd, REG_INPUT)
    return os.read(fd, 52)

def poll_rids(fd, duration=1.0):
    seen = set()
    for i in range(int(duration * 100)):
        data = read_input(fd)
        if len(data) >= 2:
            dlen = data[0] | (data[1] << 8)
            if dlen > 0 and len(data) >= 2 + dlen:
                seen.add(data[2])
        time.sleep(0.01)
    return seen

fd = os.open("/dev/i2c-1", os.O_RDWR)
fcntl.ioctl(fd, I2C_SLAVE, 0x15)

# Test 1: Check current state (should be sending reports)
print("=== 1. Current state ===")
print(f"  Reports: {poll_rids(fd, 0.5)}")

# Test 2: SET_PROTOCOL(report) from current state - NO RESET FIRST
print("\n=== 2. SET_PROTOCOL(report) from current state ===")
send_cmd(fd, 0x07, b"\x01")
time.sleep(0.3)
print(f"  Reports: {poll_rids(fd)}")

# Test 3: Set Input Mode = 2 (multi-touch) from current state
print("\n=== 3. SET_FEATURE Input Mode=2 ===")
set_feature(fd, 0x03, b"\x02")
time.sleep(0.3)
print(f"  Reports: {poll_rids(fd)}")

os.close(fd)
print("\n=== Done ===")
