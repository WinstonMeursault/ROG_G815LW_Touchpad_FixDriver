#!/usr/bin/env python3
"""Monitor ALL report IDs during multi-finger touch. Run and use 2+ fingers."""
import fcntl, os, struct, time, signal

I2C_SLAVE = 0x0703
REG_INPUT = 0x0003
REG_CMD = 0x0005

def write16(fd, val):
    os.write(fd, struct.pack("<H", val))

def read_input(fd):
    write16(fd, REG_INPUT)
    return os.read(fd, 52)

fd = os.open("/dev/i2c-1", os.O_RDWR)
fcntl.ioctl(fd, I2C_SLAVE, 0x15)

# Init
os.write(fd, struct.pack("<H", REG_CMD | (0x01 << 8)))  # RESET
time.sleep(0.3)
os.write(fd, struct.pack("<H", REG_CMD | (0x08 << 8)) + b"\x00")  # SET_POWER
time.sleep(0.2)

print("=== TOUCHPAD MONITOR ===")
print("Use 1 finger, then 2 fingers, then 3+ fingers.")
print("Press Ctrl+C to stop.\n")

rids_seen = {}
report_count = 0
running = True

def handler(sig, frame):
    global running
    running = False
signal.signal(signal.SIGINT, handler)

try:
    while running:
        data = read_input(fd)
        if len(data) >= 2:
            dlen = data[0] | (data[1] << 8)
            if dlen > 0 and len(data) >= 2 + dlen:
                rid = data[2]
                if rid not in rids_seen:
                    rids_seen[rid] = 0
                    hexstr = ' '.join(f'{b:02x}' for b in data[2:2+min(dlen, 30)])
                    print(f"  NEW RID 0x{rid:02x}! len={dlen} data={hexstr}")
                rids_seen[rid] += 1
                report_count += 1
                if report_count % 100 == 0:
                    print(f"  [{report_count} reports] RIDs seen: {dict(rids_seen)}")
        time.sleep(0.008)
finally:
    os.close(fd)
    print(f"\nFinal report count: {report_count}")
    for rid, count in sorted(rids_seen.items()):
        print(f"  RID 0x{rid:02x}: {count}")
