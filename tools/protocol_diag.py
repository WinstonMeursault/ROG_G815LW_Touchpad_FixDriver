#!/usr/bin/env python3
"""Diagnostic: test HID protocol switching on ASUS touchpad."""
import fcntl, os, struct, sys, time

I2C_SLAVE = 0x0703
REG_INPUT = 0x0003
REG_CMD   = 0x0005

def write16(fd, val):
    os.write(fd, struct.pack("<H", val))

def send_cmd(fd, opcode, data=b""):
    enc = REG_CMD | (opcode << 8)
    os.write(fd, struct.pack("<H", enc) + data)

def read_cmd_response(fd, opcode, length=1):
    enc = REG_CMD | (opcode << 8)
    os.write(fd, struct.pack("<H", enc))
    return os.read(fd, length)

def read_input(fd):
    write16(fd, REG_INPUT)
    return os.read(fd, 52)

def hexstr(data, maxlen=32):
    return ' '.join(f'{b:02x}' for b in data[:maxlen])

fd = os.open("/dev/i2c-1", os.O_RDWR)
fcntl.ioctl(fd, I2C_SLAVE, 0x15)

# --- 1. Check current protocol ---
print("=== 1. GET_PROTOCOL (check current state) ===")
resp = read_cmd_response(fd, 0x06, 1)
print(f"  Response: {hexstr(resp)}")
if resp:
    proto = resp[0]
    print(f"  Protocol: {'boot (0)' if proto == 0 else 'report (1)' if proto == 1 else f'unknown ({proto})'}")
else:
    print("  No response (command not supported?)")

# --- 2. Try SET_PROTOCOL(report) directly ---
print("\n=== 2. SET_PROTOCOL(0x01) and poll ===")
send_cmd(fd, 0x07, b"\x01")
time.sleep(0.05)

# Check if it took effect
resp = read_cmd_response(fd, 0x06, 1)
proto = resp[0] if resp else -1
print(f"  GET_PROTOCOL after: {proto} ({'boot' if proto==0 else 'report' if proto==1 else 'fail'})")

# Poll input for 1 second
print("  Polling input for 1s...")
seen_rids = set()
for i in range(100):
    data = read_input(fd)
    if len(data) >= 2:
        dlen = data[0] | (data[1] << 8)
        if dlen > 0 and len(data) >= 2 + dlen:
            rid = data[2]
            seen_rids.add(rid)
    time.sleep(0.01)
print(f"  Report IDs seen: {seen_rids}")

# --- 3. Try SET_PROTOCOL before SET_POWER ---
print("\n=== 3. RESET + SET_PROTOCOL + SET_POWER ===")
send_cmd(fd, 0x01)       # RESET
time.sleep(0.3)
send_cmd(fd, 0x07, b"\x01")  # SET_PROTOCOL (report) before power
time.sleep(0.1)
send_cmd(fd, 0x08, b"\x00")  # SET_POWER ON
time.sleep(0.3)

resp = read_cmd_response(fd, 0x06, 1)
proto = resp[0] if resp else -1
print(f"  GET_PROTOCOL: {proto} ({'boot' if proto==0 else 'report' if proto==1 else 'fail'})")

print("  Polling input for 1s...")
seen_rids = set()
for i in range(100):
    data = read_input(fd)
    if len(data) >= 2:
        dlen = data[0] | (data[1] << 8)
        if dlen > 0 and len(data) >= 2 + dlen:
            rid = data[2]
            seen_rids.add(rid)
    time.sleep(0.01)
print(f"  Report IDs seen: {seen_rids}")

# --- 4. Try SET_PROTOCOL after SET_POWER with longer wait ---
print("\n=== 4. RESET + SET_POWER + delay + SET_PROTOCOL ===")
send_cmd(fd, 0x01)       # RESET
time.sleep(0.3)
send_cmd(fd, 0x08, b"\x00")  # SET_POWER ON
time.sleep(0.5)
send_cmd(fd, 0x07, b"\x01")  # SET_PROTOCOL (report) after longer wait
time.sleep(0.2)

resp = read_cmd_response(fd, 0x06, 1)
proto = resp[0] if resp else -1
print(f"  GET_PROTOCOL: {proto} ({'boot' if proto==0 else 'report' if proto==1 else 'fail'})")

print("  Polling input for 1s...")
seen_rids = set()
for i in range(100):
    data = read_input(fd)
    if len(data) >= 2:
        dlen = data[0] | (data[1] << 8)
        if dlen > 0 and len(data) >= 2 + dlen:
            rid = data[2]
            seen_rids.add(rid)
    time.sleep(0.01)
print(f"  Report IDs seen: {seen_rids}")

# --- 5. Try SET_PROTOCOL(boot) then SET_PROTOCOL(report) ---
print("\n=== 5. Toggle: SET_PROTOCOL(0)->SET_PROTOCOL(1) ===")
send_cmd(fd, 0x07, b"\x00")  # Boot first
time.sleep(0.1)
send_cmd(fd, 0x07, b"\x01")  # Then report
time.sleep(0.1)

resp = read_cmd_response(fd, 0x06, 1)
proto = resp[0] if resp else -1
print(f"  GET_PROTOCOL: {proto} ({'boot' if proto==0 else 'report' if proto==1 else 'fail'})")

print("  Polling input for 1s...")
seen_rids = set()
for i in range(100):
    data = read_input(fd)
    if len(data) >= 2:
        dlen = data[0] | (data[1] << 8)
        if dlen > 0 and len(data) >= 2 + dlen:
            rid = data[2]
            seen_rids.add(rid)
    time.sleep(0.01)
print(f"  Report IDs seen: {seen_rids}")

os.close(fd)
print("\n=== Done ===")
