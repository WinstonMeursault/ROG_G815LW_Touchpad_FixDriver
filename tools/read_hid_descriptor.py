#!/usr/bin/env python3
"""Read and parse the HID report descriptor from I2C register 0x0002."""
import fcntl, os, struct, sys

I2C_SLAVE = 0x0703

def read_register(fd, reg_addr, length):
    os.write(fd, struct.pack("<H", reg_addr))
    data = os.read(fd, length)
    return data

def main():
    fd = os.open("/dev/i2c-1", os.O_RDWR)
    fcntl.ioctl(fd, I2C_SLAVE, 0x15)

    # First read HID descriptor (register 0x0001, 30 bytes)
    print("=== HID Descriptor (reg 0x0001) ===")
    hid_desc = read_register(fd, 0x0001, 30)
    if len(hid_desc) < 30:
        print("ERROR: Failed to read HID descriptor")
        os.close(fd)
        return

    fields = struct.unpack_from("<HHHHHHHHHHHHHHH", hid_desc, 0)
    labels = [
        "wHIDDescLength", "bcdVersion", "wReportDescLength",
        "wReportDescRegister", "wInputRegister", "wMaxInputLength",
        "wOutputRegister", "wMaxOutputLength", "wCommandRegister",
        "wDataRegister", "wVendorID", "wProductID",
        "wVersionID", "reserved", "reserved"
    ]
    for i, label in enumerate(labels[:10]):
        print(f"  {label:22s}: 0x{fields[i]:04x} ({fields[i]})")

    report_desc_len = fields[2]
    report_desc_reg = fields[3]

    # Read the full report descriptor
    print(f"\n=== Report Descriptor (reg 0x{report_desc_reg:04x}, {report_desc_len} bytes) ===")
    report_desc = read_register(fd, report_desc_reg, report_desc_len)
    actual = len(report_desc)
    if actual < report_desc_len:
        print(f"WARNING: Only got {actual} of {report_desc_len} bytes")
    else:
        print(f"Read {actual} bytes successfully")

    # Print raw hex
    print()
    for i in range(0, min(actual, 256), 16):
        hex_str = ' '.join(f'{b:02x}' for b in report_desc[i:i+16])
        ascii_str = ''.join(chr(b) if 32 <= b < 127 else '.' for b in report_desc[i:i+16])
        print(f"  {i:04x}: {hex_str:<48s} {ascii_str}")
    if actual > 256:
        print(f"  ... ({actual - 256} more bytes)")

    # Save raw bytes
    with open("/tmp/report_descriptor.bin", "wb") as f:
        f.write(report_desc)
    print(f"\nSaved to /tmp/report_descriptor.bin ({actual} bytes)")

    os.close(fd)

if __name__ == "__main__":
    main()
