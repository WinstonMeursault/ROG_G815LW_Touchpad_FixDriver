#!/usr/bin/env python3
"""Comprehensive multi-touch activation test."""
import fcntl, os, struct, time

I2C_SLAVE = 0x0703
REG_INPUT = 0x0003
REG_CMD   = 0x0005
REG_OUTPUT = 0x0004

def write16(fd, val):
    os.write(fd, struct.pack("<H", val))

def send_cmd(fd, opcode, data=b""):
    enc = REG_CMD | (opcode << 8)
    os.write(fd, struct.pack("<H", enc) + data)

def set_feature(fd, report_id, report_data=b""):
    data = bytes([0x03, report_id]) + report_data
    send_cmd(fd, 0x03, data)

def write_output(fd, rid, data=b""):
    """Write to output register with report ID."""
    write16(fd, REG_OUTPUT)
    os.write(fd, bytes([rid]) + data)

def read_input(fd):
    write16(fd, REG_INPUT)
    return os.read(fd, 52)

def poll_rids(fd, duration=1.5):
    seen = set()
    for i in range(int(duration * 125)):
        data = read_input(fd)
        if len(data) >= 2:
            dlen = data[0] | (data[1] << 8)
            if dlen > 0 and len(data) >= 2 + dlen:
                seen.add(data[2])
        time.sleep(0.008)
    return seen

def do_init(fd):
    send_cmd(fd, 0x01); time.sleep(0.3)        # RESET
    send_cmd(fd, 0x08, b"\x00"); time.sleep(0.2)  # SET_POWER ON

fd = os.open("/dev/i2c-1", os.O_RDWR)
fcntl.ioctl(fd, I2C_SLAVE, 0x15)

# Test 1: RID 0x02 (Gesture/Multi-touch Config) — 1 byte feature
print("=== RID 0x02 Feature (Gesture Config) ===")
for val in range(4):
    do_init(fd)
    set_feature(fd, 0x02, bytes([val]))
    time.sleep(0.1)
    send_cmd(fd, 0x07, b"\x01")  # SET_PROTOCOL(report)
    time.sleep(0.1)
    rids = poll_rids(fd)
    print(f"  val={val}: {rids}")

# Test 2: RID 0x05 (Surface/Button Switch) — 1 byte feature
print("\n=== RID 0x05 Feature (Surface/Button Switch) ===")
for val in range(4):
    do_init(fd)
    set_feature(fd, 0x05, bytes([val]))
    time.sleep(0.1)
    send_cmd(fd, 0x07, b"\x01")
    time.sleep(0.1)
    rids = poll_rids(fd)
    print(f"  val={val}: {rids}")

# Test 3: RID 0x07 (unknown feature, 1 byte)
print("\n=== RID 0x07 Feature ===")
for val in range(4):
    do_init(fd)
    set_feature(fd, 0x07, bytes([val]))
    time.sleep(0.1)
    send_cmd(fd, 0x07, b"\x01")
    time.sleep(0.1)
    rids = poll_rids(fd)
    print(f"  val={val}: {rids}")

# Test 4: Full Input Mode range (0-10)
print("\n=== RID 0x03 Feature (Input Mode) full range ===")
for val in range(11):
    do_init(fd)
    set_feature(fd, 0x03, bytes([val]))
    time.sleep(0.1)
    send_cmd(fd, 0x07, b"\x01")
    time.sleep(0.1)
    rids = poll_rids(fd)
    print(f"  val={val}: {rids}")

# Test 5: Output register write with RID 0x06
print("\n=== Output register RID 0x06 ===")
for val in range(4):
    do_init(fd)
    send_cmd(fd, 0x07, b"\x01"); time.sleep(0.05)
    write_output(fd, 0x06, bytes([val]))
    time.sleep(0.1)
    rids = poll_rids(fd)
    print(f"  val={val}: {rids}")

# Test 6: Combo: RID 0x02=1 + RID 0x05=1 + RID 0x03=2
print("\n=== Combo: RID2=1, RID5=1, RID3=2 ===")
do_init(fd)
set_feature(fd, 0x02, b"\x01"); time.sleep(0.05)
set_feature(fd, 0x05, b"\x01"); time.sleep(0.05)
set_feature(fd, 0x03, b"\x02"); time.sleep(0.05)
send_cmd(fd, 0x07, b"\x01"); time.sleep(0.1)
rids = poll_rids(fd, 2.0)
print(f"  {rids}")

# Test 7: Try output register BEFORE power-on (deep config)
print("\n=== Output reg before power-on ===")
send_cmd(fd, 0x01); time.sleep(0.3)
write_output(fd, 0x06, bytes([1]))
time.sleep(0.1)
send_cmd(fd, 0x08, b"\x00"); time.sleep(0.2)
set_feature(fd, 0x03, b"\x02"); time.sleep(0.05)
send_cmd(fd, 0x07, b"\x01"); time.sleep(0.1)
rids = poll_rids(fd, 2.0)
print(f"  {rids}")

os.close(fd)
print("\n=== Done ===")
