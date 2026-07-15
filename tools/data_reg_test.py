#!/usr/bin/env python3
"""After SET_REPORT, read DATA register (0x0006) instead of INPUT register."""
import fcntl, os, struct, time

I2C_SLAVE = 0x0703
REG_INPUT = 0x0003
REG_CMD   = 0x0005
REG_DATA  = 0x0006

def write16(fd, val):
    os.write(fd, struct.pack("<H", val))

def send_cmd(fd, opcode, data=b""):
    enc = REG_CMD | (opcode << 8)
    os.write(fd, struct.pack("<H", enc) + data)

def read_reg(fd, reg, length):
    write16(fd, reg)
    return os.read(fd, length)

fd = os.open("/dev/i2c-1", os.O_RDWR)
fcntl.ioctl(fd, I2C_SLAVE, 0x15)

# Clean start: only RESET + SET_POWER (no SET_REPORT yet)
send_cmd(fd, 0x01); time.sleep(0.3)
send_cmd(fd, 0x08, b"\x00"); time.sleep(0.2)

# Poll from both registers
print("=== Before SET_REPORT: INPUT vs DATA register ===")
for i in range(5):
    inp = read_reg(fd, REG_INPUT, 52)
    dat = read_reg(fd, REG_DATA, 52)
    inp_len = inp[0] | (inp[1] << 8) if len(inp) >= 2 else 0
    dat_len = dat[0] | (dat[1] << 8) if len(dat) >= 2 else 0
    ihex = ' '.join(f'{b:02x}' for b in inp[:8])
    dhex = ' '.join(f'{b:02x}' for b in dat[:8])
    print(f"  poll {i}: INPUT(len={inp_len})={ihex}  DATA(len={dat_len})={dhex}")
    time.sleep(0.01)

# Now send SET_REPORT to enable multi-touch
print("\n=== Sending SET_REPORT Feature RID3 val=2 ===")
os.write(fd, struct.pack("<H", REG_CMD | (0x03 << 8)) + bytes([0x03, 0x03, 0x02]))
time.sleep(0.3)

# Poll from both registers again
print("=== After SET_REPORT: INPUT vs DATA register ===")
for i in range(10):
    inp = read_reg(fd, REG_INPUT, 52)
    dat = read_reg(fd, REG_DATA, 52)
    inp_len = inp[0] | (inp[1] << 8) if len(inp) >= 2 else 0
    dat_len = dat[0] | (dat[1] << 8) if len(dat) >= 2 else 0
    ihex = ' '.join(f'{b:02x}' for b in inp[:8])
    dhex = ' '.join(f'{b:02x}' for b in dat[:8])
    
    # Check if there's touch data in DATA register
    if dat_len > 0 and len(dat) > 2:
        rid = dat[2]
        if rid == 0x04:
            print(f"  *** FOUND RID 0x04 in DATA reg! ***")
            print(f"  poll {i}: INPUT(len={inp_len})={ihex}")
            print(f"           DATA(len={dat_len})  ={' '.join(f'{b:02x}' for b in dat[:30])}")
            break
    
    if i < 3:
        print(f"  poll {i}: INPUT(len={inp_len})={ihex}  DATA(len={dat_len})={dhex}")
    time.sleep(0.1)

# Also try reading from both simultaneously over a longer period
print("\n=== Extended poll: DATA register for 2s (touch the pad!) ===")
seen_rids = set()
for i in range(250):
    inp = read_reg(fd, REG_INPUT, 52)
    dat = read_reg(fd, REG_DATA, 52)
    
    for name, data in [("IN", inp), ("DT", dat)]:
        if len(data) >= 2:
            dlen = data[0] | (data[1] << 8)
            if dlen > 0 and len(data) >= 2 + dlen:
                rid = data[2]
                if rid not in seen_rids:
                    seen_rids.add(rid)
                    hexstr = ' '.join(f'{b:02x}' for b in data[2:2+min(dlen,16)])
                    print(f"  [{name}] RID 0x{rid:02x} len={dlen}: {hexstr}")
    time.sleep(0.008)
    
print(f"\nAll RIDs seen: {seen_rids}")

os.close(fd)
print("=== Done ===")
