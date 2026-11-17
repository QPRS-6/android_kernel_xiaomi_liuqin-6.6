#!/usr/bin/env python3
"""Print the boot image header fields that matter for bring-up.

mkbootimg derived load addresses (kernel_addr/ramdisk_addr/tags_addr) come from
--base/--kernel_offset/--ramdisk_offset/--tags_offset. If they differ from the
stock image the bootloader may place the kernel somewhere it cannot run, which
shows up as an instant reset with no console output at all.
"""
import struct
import sys


def show(path):
    with open(path, "rb") as fh:
        d = fh.read(4096)
    u32 = lambda o: struct.unpack_from("<I", d, o)[0]
    u64 = lambda o: struct.unpack_from("<Q", d, o)[0]
    print("%s" % path)
    print("  magic           %s" % d[0:8])
    print("  kernel_size     0x%x" % u32(0x08))
    print("  kernel_addr     0x%x" % u32(0x0C))
    print("  ramdisk_size    0x%x" % u32(0x10))
    print("  ramdisk_addr    0x%x" % u32(0x14))
    print("  second_size     0x%x" % u32(0x18))
    print("  second_addr     0x%x" % u32(0x1C))
    print("  tags_addr       0x%x" % u32(0x20))
    print("  page_size       0x%x" % u32(0x24))
    print("  header_version  %d" % u32(0x28))
    print("  os_version      0x%x" % u32(0x2C))
    print("  name            %s" % d[0x30:0x40].split(b"\0")[0])
    print("  dtb_size        0x%x" % u32(0xA60))
    print("  dtb_addr        0x%x" % u64(0xA64))


if __name__ == "__main__":
    for p in sys.argv[1:]:
        show(p)
