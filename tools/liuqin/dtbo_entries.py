#!/usr/bin/env python3
"""List the entries of a dtbo image with the properties ABL matches on.

The bootloader picks the overlay entry whose qcom,msm-id / qcom,board-id /
xiaomi,miboard-id match the running board, then applies it on top of the
platform dtb from vendor_boot. Knowing which entry belongs to liuqin (and which
labels it needs via __fixups__) is required before touching the platform dtb.
"""
import struct
import sys

MAGIC = 0xD7B7AB1E
FDT_MAGIC = 0xD00DFEED


def strtab_of(blob):
    (off_strings,) = struct.unpack_from(">I", blob, 12)
    (size_strings,) = struct.unpack_from(">I", blob, 32)
    return blob[off_strings:off_strings + size_strings]


def node_props(blob, want):
    """Return {prop: [cells]} for root-level props listed in `want`."""
    (off_struct,) = struct.unpack_from(">I", blob, 8)
    strings = strtab_of(blob)
    out = {}
    off = off_struct
    depth = 0
    while True:
        (tok,) = struct.unpack_from(">I", blob, off)
        off += 4
        if tok == 1:  # FDT_BEGIN_NODE
            end = blob.index(b"\0", off)
            name = blob[off:end].decode("latin-1")
            off = (end + 4) & ~3
            depth += 1
            if depth > 1:
                continue
        elif tok == 2:  # FDT_END_NODE
            depth -= 1
        elif tok == 3:  # FDT_PROP
            (length, nameoff) = struct.unpack_from(">II", blob, off)
            off += 8
            name = strings[nameoff:strings.index(b"\0", nameoff)].decode("latin-1")
            val = blob[off:off + length]
            off = (off + length + 3) & ~3
            if depth == 1 and name in want:
                out[name] = list(struct.unpack(">%dI" % (length // 4), val)) if length % 4 == 0 else val
        elif tok == 4:  # FDT_NOP
            continue
        elif tok == 9:  # FDT_END
            break
    return out


def fixups(blob):
    """Labels the overlay needs from the base dtb (__fixups__ keys)."""
    labels = set()
    (off_struct,) = struct.unpack_from(">I", blob, 8)
    strings = strtab_of(blob)
    off = off_struct
    depth = 0
    while True:
        (tok,) = struct.unpack_from(">I", blob, off)
        off += 4
        if tok == 1:
            end = blob.index(b"\0", off)
            off = (end + 4) & ~3
            depth += 1
        elif tok == 2:
            depth -= 1
        elif tok == 3:
            (length, nameoff) = struct.unpack_from(">II", blob, off)
            off += 8
            name = strings[nameoff:strings.index(b"\0", nameoff)].decode("latin-1")
            val = blob[off:off + length]
            off = (off + length + 3) & ~3
            if depth == 1 and name == "__fixups__":
                for item in val.split(b"\0"):
                    if b":" in item:
                        labels.add(item.split(b":")[0].decode("latin-1"))
        elif tok == 4:
            continue
        elif tok == 9:
            break
    return labels


def main(path, show_fixups=False):
    data = open(path, "rb").read()
    (magic, total, hdr, esize, count, eoff) = struct.unpack_from(">6I", data, 0)
    if magic != MAGIC:
        raise SystemExit("not a dtbo image: 0x%x" % magic)
    print("%s: %d entries, %d bytes" % (path, count, total))
    for i in range(count):
        e = eoff + i * esize
        size, offset, _id, _rev, c0, c1, c2, c3 = struct.unpack_from(">8I", data, e)
        blob = data[offset:offset + size]
        if struct.unpack_from(">I", blob, 0)[0] != FDT_MAGIC:
            print("  [%2d] not an fdt (0x%x)" % (i, struct.unpack_from(">I", blob, 0)[0]))
            continue
        props = node_props(blob, {"qcom,msm-id", "qcom,board-id",
                                  "xiaomi,miboard-id", "model"})
        line = "  [%2d] size=%7d msm-id=%s board-id=%s miboard=%s" % (
            i, size, props.get("qcom,msm-id"), props.get("qcom,board-id"),
            props.get("xiaomi,miboard-id"))
        print(line)
        if show_fixups:
            print("       fixups: %s" % sorted(fixups(blob)))


if __name__ == "__main__":
    args = [a for a in sys.argv[1:] if not a.startswith("-")]
    main(args[0], "-f" in sys.argv)
