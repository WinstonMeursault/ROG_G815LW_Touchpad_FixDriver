#!/usr/bin/env python3
"""Test: SET_FEATURE then re-initialize to apply configuration."""
import fcntl, os, struct, sys, time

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

# Test: Input Mode=2, then re-init
print("=== 1. SET_FEATURE InputMode=2, then RESET+SET_POWER ===")
send_cmd(fd, 0x01); time.sleep(0.3)       # RESET (clean start)
send_cmd(fd, 0x08, b"\x00"); time.sleep(0.2)  # SET_POWER ON
set_feature(fd, 0x03, b"\x02")            # Input Mode = 2
time.sleep(0.3)
send_cmd(fd, 0x01); time.sleep(0.3)       # RESET again to apply?
send_cmd(fd, 0x08, b"\x00"); time.sleep(0.2)  # SET_POWER ON
print(f"  Reports: {poll_rids(fd)}")

# Test: set feature after power-on, wait longer
print("\n=== 2. SET_FEATURE InputMode=2, wait 1s, no re-reset ===")
send_cmd(fd, 0x01); time.sleep(0.3)
send_cmd(fd, 0x08, b"\x00"); time.sleep(0.2)
set_feature(fd, 0x03, b"\x02")
time.sleep(1.0)  # longer wait
print(f"  Reports: {poll_rids(fd)}")

# Test: try Input Mode = 0x20 (some devices use higher bits)
print("\n=== 3. Try high-bit modes ===")
for mode in [0x00, 0x02, 0x22, 0x82]:
    send_cmd(fd, 0x01); time.sleep(0.2)
    send_cmd(fd, 0x08, b"\x00"); time.sleep(0.2)
    set_feature(fd, 0x03, bytes([mode]))
    time.sleep(0.5)
    rids = poll_rids(fd)
    print(f"  Mode 0x{mode:02x}: {rids}")

# Test: try writing to Output register instead
print("\n=== 4. Write via Output register (0x0004) ===")
send_cmd(fd, 0x01); time.sleep(0.3)
send_cmd(fd, 0x08, b"\x00"); time.sleep(0.2)

# Look for Output report IDs in the descriptor. Write Report ID 6 output?
# Output register write: write reg(0x0004) + data
write16(fd, 0x0004)
os.write(fd, bytes([0x06] + [0]*63))  # Report ID 6, 63 bytes of zeros
time.sleep(0.5)
print(f"  Output RID6 reports: {poll_rids(fd)}")

# Test: try without SET_REPORT at all, just SET_PROTOCOL
print("\n=== 5. Just SET_PROTOCOL(report), no feature ===")
send_cmd(fd, 0x01); time.sleep(0.3)
send_cmd(fd, 0x07, b"\x01")           # SET_PROTOCOL first
time.sleep(0.1)
send_cmd(fd, 0x08, b"\x00"); time.sleep(0.2)  # Then SET_POWER
print(f"  Reports: {poll_rids(fd, 2.0)}")

# Test: different SET_PROTOCOL timing
print("\n=== 6. SET_POWER first, then SET_PROTOCOL, then RESET ===")
send_cmd(fd, 0x01); time.sleep(0.3)
send_cmd(fd, 0x08, b"\x00"); time.sleep(0.2)
send_cmd(fd, 0x07, b"\x01"); time.sleep(0.1)
# Don't re-reset, just poll
print(f"  Reports: {poll_rids(fd, 2.0)}")

os.close(fd)
print("\n=== Done ===")
