#!/usr/bin/env python3
"""Walk the bare FDT sequence that lives in the vendor_boot dtb section.

The stock liuqin vendor_boot stores its platform devicetrees as a plain
concatenation of FDT blobs (the *dtbo* partition uses the d7b7ab1e table of
contents format instead). This prints the offset/size of every blob so a
rebuilt section can mimic the original padding exactly.
"""
import struct
import sys


def walk(path):
    data = open(path, "rb").read()
    off = 0
    n = 0
    print("section %s size %d" % (path, len(data)))
    while off + 8 <= len(data):
        magic, total = struct.unpack_from(">II", data, off)
        if magic != 0xD00DFEED:
            break
        print("  [%2d] off=%8d size=%8d end=%8d" % (n, off, total, off + total))
        n += 1
        nxt = off + total
        off = nxt if nxt % 4 == 0 else (nxt + 3) // 4 * 4
    print("fdt count %d" % n)


if __name__ == "__main__":
    for p in sys.argv[1:]:
        walk(p)
