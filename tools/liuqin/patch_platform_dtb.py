#!/usr/bin/env python3
"""Patch the stock platform devicetree with a fixed ramoops region.

Why this exists
---------------
The stock liuqin platform dtb (the "capep" entry of the vendor_boot dtb
section) only carries Qualcomm's *dynamic* ramoops node:

    ramoops_mem: ramoops_region {
        compatible = "ramoops";
        alloc-ranges = <0 0 0xffffffff 0xffffffff>;
        mem-type = <2>;
    };

That relies on the downstream Qualcomm pstore driver, which remembers the
physical address across reboots (the 5.10 vendor kernel prints
"ramoops: using 0x400000@0xa7000000"). Upstream ramoops in 6.6 needs a plain
"reg" and ignores mem-type/alloc-ranges, so the node never probes and
/sys/fs/pstore stays empty - which is why a crashing 6.6 kernel leaves no trace.

This tool decompiles the stock dtb, disables the dynamic node, appends a fixed
region at the address the vendor overlay uses, and recompiles with -@ so the
__symbols__ table that the bootloader's overlay application depends on
survives.

    tools/liuqin/patch_platform_dtb.py in.dtb out.dtb [--overlay dtbo.img]
"""
import argparse
import os
import re
import struct
import subprocess
import sys
import tempfile

DTBO_MAGIC = 0xD7B7AB1E
RAMOOPS_ADDR = 0xA7000000
RAMOOPS_SIZE = 0x400000
CONSOLE_SIZE = 0x200000
PMSG_SIZE = 0x200000

RAMOOPS_NODE = (
    "\n\t\tramoops: ramoops@%(addr)x {\n"
    "\t\t\tcompatible = \"ramoops\";\n"
    "\t\t\treg = <0x00 0x%(addr)x 0x00 0x%(size)x>;\n"
    "\t\t\tconsole-size = <0x%(console)x>;\n"
    "\t\t\tpmsg-size = <0x%(pmsg)x>;\n"
    "\t\t};\n"
) % {"addr": RAMOOPS_ADDR, "size": RAMOOPS_SIZE,
     "console": CONSOLE_SIZE, "pmsg": PMSG_SIZE}


def candidates():
    for cand in (os.environ.get("DTC"), "dtc", "out/scripts/dtc/dtc"):
        if not cand:
            continue
        if os.path.sep in cand:
            if os.path.isfile(cand):
                yield cand
        elif subprocess.call(["which", cand], stdout=subprocess.DEVNULL) == 0:
            yield cand


def pick_dtc(sample_dtb):
    """Find a dtc that reconstructs node labels when decompiling a dtb.

    The dtc bundled with the kernel (1.6.x) drops the labels that live in
    __symbols__ when it prints a decompiled tree, and recompiling such a tree
    would produce an empty __symbols__ - the bootloader could then no longer
    apply the vendor overlay. Newer dtc versions keep the labels, so probe for
    one instead of hard-coding a path.
    """
    for cand in candidates():
        out = subprocess.run([cand, "-I", "dtb", "-O", "dts", sample_dtb],
                             capture_output=True, text=True).stdout
        if "ramoops_mem: ramoops_region" in out:
            return cand
    raise SystemExit("no dtc that preserves labels found; install dtc >= 1.7 "
                     "or point DTC= at one")


def labels_from_dts(text, node):
    m = re.search(r"\n\t%s \{\n(.*?)\n\t\};" % re.escape(node), text, re.S)
    if not m:
        return set()
    return set(re.findall(r"^\s+([A-Za-z0-9_]+) =", m.group(1), re.M))


def overlay_labels(dtbo, miboard, dtc):
    data = open(dtbo, "rb").read()
    (magic, _t, _h, esize, count, eoff) = struct.unpack_from(">6I", data, 0)
    if magic != DTBO_MAGIC:
        raise SystemExit("%s is not a dtbo image" % dtbo)
    for i in range(count):
        size, offset = struct.unpack_from(">II", data, eoff + i * esize)
        blob = data[offset:offset + size]
        with tempfile.NamedTemporaryFile(suffix=".dtb", delete=False) as tmp:
            tmp.write(blob)
            name = tmp.name
        try:
            dts = subprocess.run([dtc, "-I", "dtb", "-O", "dts", name],
                                 capture_output=True, text=True).stdout
        finally:
            os.unlink(name)
        m = re.search(r"xiaomi,miboard-id = <0x([0-9a-f]+)", dts)
        if m and int(m.group(1), 16) == miboard:
            return i, labels_from_dts(dts, "__fixups__")
    raise SystemExit("no dtbo entry with xiaomi,miboard-id=0x%x" % miboard)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("input", help="stock platform dtb")
    ap.add_argument("output", help="patched dtb")
    ap.add_argument("--overlay", help="stock dtbo.img, to verify label coverage")
    ap.add_argument("--miboard", default="0x10",
                    help="xiaomi,miboard-id of the device (0x10 = liuqin)")
    args = ap.parse_args()

    dtc = pick_dtc(args.input)
    dts = subprocess.run([dtc, "-I", "dtb", "-O", "dts", args.input],
                         capture_output=True, text=True).stdout
    if "ramoops@%x" % RAMOOPS_ADDR in dts:
        raise SystemExit("input dtb already has a fixed ramoops node")

    m = re.search(r"\n\t\tramoops_mem: ramoops_region \{\n", dts)
    if not m:
        raise SystemExit("ramoops_region not found in %s" % args.input)
    end = dts.index("\n\t\t};", m.end()) + len("\n\t\t};")
    block = dts[m.start():end]
    patched = block.replace("\n\t\t};",
                            "\n\t\t\tstatus = \"disabled\";\n\t\t};")
    dts = dts[:m.start()] + patched + RAMOOPS_NODE.rstrip("\n") + dts[end:]

    with tempfile.NamedTemporaryFile("w", suffix=".dts", delete=False) as tmp:
        tmp.write(dts)
        dts_path = tmp.name
    try:
        subprocess.run([dtc, "-@", "-I", "dts", "-O", "dtb", "-o", args.output,
                        dts_path], check=True, capture_output=True)
    finally:
        os.unlink(dts_path)

    check = subprocess.run([dtc, "-I", "dtb", "-O", "dts", args.output],
                           capture_output=True, text=True).stdout
    symbols = labels_from_dts(check, "__symbols__")
    ok = "ramoops@%x" % RAMOOPS_ADDR in check
    print("%s: %d symbols, fixed ramoops %s" % (args.output, len(symbols),
                                                "present" if ok else "MISSING"))
    if not ok:
        raise SystemExit("ramoops node did not survive the round trip")

    if args.overlay:
        idx, needed = overlay_labels(args.overlay, int(args.miboard, 16), dtc)
        missing = sorted(needed - symbols)
        print("dtbo entry %d needs %d labels, missing %d" % (idx, len(needed), len(missing)))
        if missing:
            print("  missing: %s" % missing)
            raise SystemExit("the overlay would no longer apply")


if __name__ == "__main__":
    main()

