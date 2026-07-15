#!/usr/bin/env python3
"""Exact C++ driver init sequence replica."""
import fcntl, os, struct, time

I2C_SLAVE = 0x0703
REG_INPUT = 0x0003
REG_CMD   = 0x0005

def write16(fd, val):
    os.write(fd, struct.pack("<H", val))

def send_cmd(fd, opcode, data=b""):
    enc = REG_CMD | (opcode << 8)
    os.write(fd, struct.pack("<H", enc) + data)

def read_input(fd):
    write16(fd, REG_INPUT)
    return os.read(fd, 52)

def poll(fd, dur=2.0, step=0.008):
    seen_rids = set()
    mouse_count = 0
    touch_count = 0
    iterations = int(dur / step)
    for i in range(iterations):
        data = read_input(fd)
        if len(data) >= 2:
            dlen = data[0] | (data[1] << 8)
            if dlen > 0 and len(data) >= 2 + dlen:
                rid = data[2]
                seen_rids.add(rid)
                if rid == 0x01: mouse_count += 1
                elif rid == 0x04: touch_count += 1
        time.sleep(step)
    return seen_rids, mouse_count, touch_count

fd = os.open("/dev/i2c-1", os.O_RDWR)
fcntl.ioctl(fd, I2C_SLAVE, 0x15)

# Exact same init as C++ driver: RESET + SET_POWER ON
print("=== Init: RESET + SET_POWER ON (C++ driver replica) ===")
send_cmd(fd, 0x01)           # RESET
time.sleep(0.3)
send_cmd(fd, 0x08, b"\x00")  # SET_POWER ON
time.sleep(0.2)

print("Polling 3 seconds (touch the touchpad)...")
rids, mc, tc = poll(fd, 3.0)
print(f"Reports: {rids}  mouse={mc}  touch={tc}")

if 0x04 not in rids:
    print("\nNo touch reports. Trying SET_PROTOCOL(report)...")
    send_cmd(fd, 0x07, b"\x01")
    time.sleep(0.3)
    rids, mc, tc = poll(fd, 2.0)
    print(f"After SET_PROTOCOL: {rids}  mouse={mc}  touch={tc}")

    if 0x04 not in rids:
        print("\nStill no touch. Trying SET_FEATURE(InputMode=2)...")
        set_feat = bytes([0x03, 0x03, 0x02])
        enc = REG_CMD | (0x03 << 8)
        os.write(fd, struct.pack("<H", enc) + set_feat)
        time.sleep(0.3)
        rids, mc, tc = poll(fd, 2.0)
        print(f"After SET_FEATURE: {rids}  mouse={mc}  touch={tc}")

os.close(fd)
print("Done")
