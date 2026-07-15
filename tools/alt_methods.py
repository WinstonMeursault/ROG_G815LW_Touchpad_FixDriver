#!/usr/bin/env python3
"""Try SET_REPORT via DATA register (0x0006) instead of appending to command."""
import fcntl, os, struct, time

I2C_SLAVE = 0x0703
REG_INPUT = 0x0003
REG_CMD   = 0x0005
REG_DATA  = 0x0006
REG_OUTPUT = 0x0004

def write16(fd, val):
    os.write(fd, struct.pack("<H", val))

def send_cmd(fd, opcode, data=b""):
    enc = REG_CMD | (opcode << 8)
    os.write(fd, struct.pack("<H", enc) + data)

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
    send_cmd(fd, 0x01); time.sleep(0.3)
    send_cmd(fd, 0x08, b"\x00"); time.sleep(0.2)

fd = os.open("/dev/i2c-1", os.O_RDWR)
fcntl.ioctl(fd, I2C_SLAVE, 0x15)

# Method 1: SET_REPORT cmd to CMD reg, then data to DATA reg
print("=== Method 1: CMD(0x05) for header, DATA(0x06) for payload ===")
do_init(fd)

# Write SET_REPORT header to command register
enc = REG_CMD | (0x03 << 8)  # 0x0305 = CMD + SET_REPORT opcode
os.write(fd, struct.pack("<H", enc) + bytes([0x03, 0x03]))  # Feature, RID 3
time.sleep(0.05)
# Write payload to data register
os.write(fd, struct.pack("<H", REG_DATA) + b"\x02")  # Input Mode = 2
time.sleep(0.1)

send_cmd(fd, 0x07, b"\x01")  # SET_PROTOCOL(report)
time.sleep(0.1)
print(f"  Reports: {poll_rids(fd)}")

# Method 2: Use GET_REPORT first to see if Feature RID 3 is readable
print("\n=== Method 2: GET_REPORT Feature RID 3 ===")
do_init(fd)
# GET_REPORT: opcode 0x02, then Report Type + Report ID
enc = REG_CMD | (0x02 << 8)
os.write(fd, struct.pack("<H", enc) + bytes([0x03, 0x03]))  # GET_REPORT, Feature, RID 3
time.sleep(0.05)
# Read response from data register
os.write(fd, struct.pack("<H", REG_DATA))
resp = os.read(fd, 10)
print(f"  GET_REPORT RID3 response: {' '.join(f'{b:02x}' for b in resp)}")

# Method 3: Write feature report to OUTPUT register
print("\n=== Method 3: Feature via OUTPUT register ===")
do_init(fd)
# Write Report ID + data to output register
os.write(fd, struct.pack("<H", REG_OUTPUT) + bytes([0x03, 0x02]))  # RID 3, Input Mode=2
time.sleep(0.1)
send_cmd(fd, 0x07, b"\x01")
time.sleep(0.1)
print(f"  Reports: {poll_rids(fd)}")

# Method 4: No SET_PROTOCOL, just output register with RID 0x04 header
print("\n=== Method 4: Output reg as touch report trigger ===")
do_init(fd)
os.write(fd, struct.pack("<H", REG_OUTPUT) + bytes([0x04] + [0]*50))
time.sleep(0.1)
print(f"  Reports: {poll_rids(fd)}")

# Method 5: ACPI _DSM call to enable touch
print("\n=== Method 5: Try ACPI _DSM functions 2-10 ===")
# First check which functions are supported
with open("/proc/acpi/call", "w") as f:
    f.write(r"\_SB_.PC02.I2C4.TPD0._DSM" + " " +
            "bf7f6df3c67425545ad05b30a3d8938de" + " " +
            "2 0")  # func=2, query support
time.sleep(0.1)
with open("/proc/acpi/call") as f:
    result = f.read().strip()
print(f"  _DSM func 2 support query: {result}")

# Check if there's a 2nd _DSM UUID (ASUS specific)
# The ASUS WMI _DSM UUID is usually: 0x5f, 0x0f, 0xff, ...
# Let's try ASUS-specific UUIDs
asus_uuids = [
    "978b90a0a8fb442db2488e2980f8ee46",  # common ASUS UUID
]
for uuid in asus_uuids:
    try:
        with open("/proc/acpi/call", "w") as f:
            f.write(r"\_SB_.PC02.I2C4.TPD0._DSM" + " " + uuid + " 1 0")
        time.sleep(0.05)
        with open("/proc/acpi/call") as f:
            r = f.read().strip()
        if r and r != "0x0":
            print(f"  ASUS _DSM query: UUID={uuid[:16]}... result={r}")
    except:
        pass

# Method 6: Check if there's a SET_POWER sleep that resets the feature state
print("\n=== Method 6: SET_POWER(SLEEP) then SET_POWER(ON) recovery ===")
do_init(fd)
# Write a benign SET_REPORT, then sleep+on to see if it recovers
set_cmd_data = bytes([0x03, 0x03, 0x02])  # Feature RID3 val=2
enc = REG_CMD | (0x03 << 8)
os.write(fd, struct.pack("<H", enc) + set_cmd_data)
time.sleep(0.1)
# Now sleep + on to recover
send_cmd(fd, 0x08, b"\x01"); time.sleep(0.3)  # SLEEP
send_cmd(fd, 0x08, b"\x00"); time.sleep(0.2)  # ON
send_cmd(fd, 0x07, b"\x01"); time.sleep(0.1)   # SET_PROTOCOL(report)
print(f"  Reports after sleep/on recovery: {poll_rids(fd)}")

os.close(fd)
print("\n=== Done ===")
