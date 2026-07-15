#!/usr/bin/env python3
"""Final attempt: different order, longer waits, different init sequences."""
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

def poll_rids(fd, duration=2.0):
    seen = set()
    for i in range(int(duration * 125)):
        data = read_input(fd)
        if len(data) >= 2:
            dlen = data[0] | (data[1] << 8)
            if dlen > 0 and len(data) >= 2 + dlen:
                seen.add(data[2])
        time.sleep(0.008)
    return seen

fd = os.open("/dev/i2c-1", os.O_RDWR)
fcntl.ioctl(fd, I2C_SLAVE, 0x15)

# Test A: SET_PROTOCOL first, THEN SET_REPORT - longer wait
print("=== A: SET_PROTOCOL → SET_REPORT, wait 5s ===")
send_cmd(fd, 0x01); time.sleep(0.3)        # RESET
send_cmd(fd, 0x08, b"\x00"); time.sleep(0.2)  # SET_POWER ON
send_cmd(fd, 0x07, b"\x01"); time.sleep(0.1)  # SET_PROTOCOL(report) FIRST
# Now SET_REPORT without SET_PROTOCOL after
enc = REG_CMD | (0x03 << 8)
os.write(fd, struct.pack("<H", enc) + bytes([0x03, 0x03, 0x02]))  # Feature RID3 val=2
# Wait longer - maybe device needs time
time.sleep(5.0)
print(f"  After 5s: {poll_rids(fd)}")

# Test B: No RESET at all - start from current state, just SET_PROTOCOL + SET_REPORT
print("\n=== B: No RESET, just SET_PROTOCOL → SET_REPORT (from last state) ===")
send_cmd(fd, 0x07, b"\x01"); time.sleep(0.1)
enc = REG_CMD | (0x03 << 8)
os.write(fd, struct.pack("<H", enc) + bytes([0x03, 0x03, 0x02]))
time.sleep(2.0)
print(f"  Reports: {poll_rids(fd)}")

# Reset for next test
send_cmd(fd, 0x01); time.sleep(0.3)
send_cmd(fd, 0x08, b"\x00"); time.sleep(0.2)

# Test C: Try RID 0x06 Output report via OUTPUT register (0x0004)
print("\n=== C: Output report RID 0x06 - 63 bytes via OUTPUT reg ===")
# Write Report ID + 63 bytes of zeros to output register
os.write(fd, struct.pack("<H", 0x0004) + bytes([0x06]) + bytes(63))
time.sleep(1.0)
send_cmd(fd, 0x07, b"\x01"); time.sleep(0.1)
print(f"  Reports: {poll_rids(fd)}")

# Test D: Read from DATA register after SET_REPORT to see if there's a response
print("\n=== D: Read DATA reg after SET_REPORT Feature RID3 ===")
send_cmd(fd, 0x01); time.sleep(0.3)
send_cmd(fd, 0x08, b"\x00"); time.sleep(0.2)
# SET_REPORT
os.write(fd, struct.pack("<H", REG_CMD | (0x03 << 8)) + bytes([0x03, 0x03, 0x02]))
time.sleep(0.5)
# Read from data register (0x0006) - any acknowledgment?
os.write(fd, struct.pack("<H", 0x0006))
resp = os.read(fd, 66)
print(f"  DATA reg (first 20 bytes): {' '.join(f'{b:02x}' for b in resp[:20])}")
print(f"  Reports: {poll_rids(fd)}")

# Test E: Try different I2C address? Maybe the touchpad has multiple addresses
print("\n=== E: Scan I2C bus for other devices ===")
# The i2cdetect already showed only 0x15. Let's check again
# Also check the SMBus (different bus)
for bus in ['/dev/i2c-0', '/dev/i2c-1', '/dev/i2c-2']:
    try:
        fd2 = os.open(bus, os.O_RDWR)
        fcntl.ioctl(fd2, I2C_SLAVE, 0x15)
        write16(fd2, REG_INPUT)
        data = os.read(fd2, 10)
        os.close(fd2)
        if any(b != 0 for b in data[:2]):
            print(f"  {bus}: addr 0x15 responds: {' '.join(f'{b:02x}' for b in data[:6])}")
    except:
        pass

# Test F: Read POWER state after SET_REPORT - maybe device is asleep
print("\n=== F: Check device alive after SET_REPORT ===")
send_cmd(fd, 0x01); time.sleep(0.3)
send_cmd(fd, 0x08, b"\x00"); time.sleep(0.2)
print(f"  After init reports: {poll_rids(fd, 0.5)}")
os.write(fd, struct.pack("<H", REG_CMD | (0x03 << 8)) + bytes([0x03, 0x03, 0x02]))
time.sleep(0.5)
# Try reading Input register - should at least get SOMETHING
write16(fd, 0x0001)  # Try reading HID descriptor
desc = os.read(fd, 30)
print(f"  HID desc after SET_REPORT: len={len(desc)} first={desc[0]:02x}")

os.close(fd)
print("\n=== Done ===")
