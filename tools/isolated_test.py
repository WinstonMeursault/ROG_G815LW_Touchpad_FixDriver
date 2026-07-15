#!/usr/bin/env python3
"""Quick isolated tests with power-cycle between each."""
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

def power_cycle(fd):
    """Soft power cycle to reset device state."""
    send_cmd(fd, 0x08, b"\x01")  # SLEEP
    time.sleep(0.3)
    send_cmd(fd, 0x08, b"\x00")  # ON
    time.sleep(0.3)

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

# Test 1: Baseline - just RESET + SET_POWER, no SET_PROTOCOL
print("=== 1. Baseline (no SET_PROTOCOL) ===")
power_cycle(fd)
send_cmd(fd, 0x01); time.sleep(0.3)       # RESET
send_cmd(fd, 0x08, b"\x00"); time.sleep(0.2)  # SET_POWER ON
print(f"  Reports: {poll_rids(fd)}")

# Test 2: SET_PROTOCOL(report) after SET_POWER
print("\n=== 2. SET_PROTOCOL after SET_POWER ===")
power_cycle(fd)
send_cmd(fd, 0x01); time.sleep(0.3)       # RESET
send_cmd(fd, 0x08, b"\x00"); time.sleep(0.2)  # SET_POWER ON
send_cmd(fd, 0x07, b"\x01")               # SET_PROTOCOL(report)
time.sleep(0.2)
print(f"  Reports: {poll_rids(fd)}")

# Test 3: SET_PROTOCOL(boot) after SET_POWER
print("\n=== 3. SET_PROTOCOL(boot) after SET_POWER ===")
power_cycle(fd)
send_cmd(fd, 0x01); time.sleep(0.3)
send_cmd(fd, 0x08, b"\x00"); time.sleep(0.2)
send_cmd(fd, 0x07, b"\x00")               # SET_PROTOCOL(boot)
time.sleep(0.2)
print(f"  Reports: {poll_rids(fd)}")

# Test 4: No RESET, just SET_POWER from power-cycled state
print("\n=== 4. No RESET, just SET_POWER ===")
power_cycle(fd)
# Skip RESET, just SET_POWER
send_cmd(fd, 0x08, b"\x00"); time.sleep(0.3)
print(f"  Reports: {poll_rids(fd)}")

os.close(fd)
print("\n=== Done ===")
