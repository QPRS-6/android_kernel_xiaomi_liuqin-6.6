#!/usr/bin/env python3
"""Extract one entry of a dtbo image (or a bare dtb) to a file."""
import struct
import sys

MAGIC = 0xD7B7AB1E


def main(src, index, dst):
    data = open(src, "rb").read()
    (magic, _total, _hdr, esize, count, eoff) = struct.unpack_from(">6I", data, 0)
    if magic != MAGIC:
        raise SystemExit("not a dtbo image")
    if index >= count:
        raise SystemExit("index %d >= %d" % (index, count))
    e = eoff + index * esize
    size, offset = struct.unpack_from(">II", data, e)
    blob = data[offset:offset + size]
    open(dst, "wb").write(blob)
    print("%s[%d] -> %s (%d bytes, magic 0x%x)" % (src, index, dst, size,
          struct.unpack_from(">I", blob, 0)[0]))


if __name__ == "__main__":
    main(sys.argv[1], int(sys.argv[2]), sys.argv[3])
