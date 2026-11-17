#!/usr/bin/env python3
"""Add a simple-framebuffer node for the bootloader's continuous splash.

liuqin's bootloader keeps the panel on with the splash image in

    splash_region: reg = <0x0 0xb8000000 0x0 0x2b00000>   (cont_splash_region)

so the framebuffer is live and stays live as long as nothing else takes the
display over. Describing it as a simple-framebuffer makes SimpleDRM bind to it,
and with CONFIG_FRAMEBUFFER_CONSOLE + console=tty0 the kernel prints on the LCD.
That is the only log channel available here: the DDR is reinitialised on every
boot (ramoops never survives), /dev/mem is blocked, and pstore/blk only appears
once UFS is up, which is too late for an early panic.

The node is inserted into /chosen of the platform dtb, so the bootloader's
overlay still applies - every label it references is preserved and verified.

    tools/liuqin/add_simplefb.py in.dtb out.dtb [--dtbo dtbo.img] [--miboard 0x10]
"""
import argparse
import os
import re
import struct
import subprocess
import sys
import tempfile

DTBO_MAGIC = 0xD7B7AB1E

# 2880x1800 at 32bpp, matching the panel the bootloader drives.
FB_ADDR = 0xB8000000
FB_WIDTH = 2880
FB_HEIGHT = 1800
FB_STRIDE = FB_WIDTH * 4
FB_SIZE = FB_STRIDE * FB_HEIGHT

FB_NODE = """
\t\tframebuffer@%(addr)x {
\t\t\tcompatible = "simple-framebuffer";
\t\t\treg = <0x0 0x%(addr)x 0x0 0x%(size)x>;
\t\t\twidth = <%(w)d>;
\t\t\theight = <%(h)d>;
\t\t\tstride = <%(stride)d>;
\t\t\tformat = "a8r8g8b8";
\t\t};""" % {"addr": FB_ADDR, "size": FB_SIZE, "w": FB_WIDTH,
                 "h": FB_HEIGHT, "stride": FB_STRIDE}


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
    for cand in candidates():
        out = subprocess.run([cand, "-I", "dtb", "-O", "dts", sample_dtb],
                             capture_output=True, text=True).stdout
        if "ramoops_mem: ramoops_region" in out:
            return cand
    raise SystemExit("no dtc that preserves labels found; install dtc >= 1.7")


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
    ap.add_argument("input")
    ap.add_argument("output")
    ap.add_argument("--dtbo", help="stock dtbo.img, to verify label coverage")
    ap.add_argument("--miboard", default="0x10")
    args = ap.parse_args()

    dtc = pick_dtc(args.input)
    dts = subprocess.run([dtc, "-I", "dtb", "-O", "dts", args.input],
                         capture_output=True, text=True).stdout
    if "simple-framebuffer" in dts:
        raise SystemExit("input dtb already describes a framebuffer")

    m = re.search(r"\n\tchosen: chosen \{\n(.*?)\n\t\};", dts, re.S)
    if not m:
        raise SystemExit("/chosen not found in %s" % args.input)
    # dtc requires properties before subnodes, so append after the last
    # property of /chosen rather than at the start of the node.
    dts = dts[:m.end(1)] + FB_NODE.rstrip("\n") + dts[m.end(1):]

    with tempfile.NamedTemporaryFile("w", suffix=".dts", delete=False) as tmp:
        tmp.write(dts)
        path = tmp.name
    try:
        subprocess.run([dtc, "-@", "-I", "dts", "-O", "dtb", "-o", args.output,
                        path], check=True, capture_output=True)
    finally:
        os.unlink(path)

    check = subprocess.run([dtc, "-I", "dtb", "-O", "dts", args.output],
                           capture_output=True, text=True).stdout
    ok = "simple-framebuffer" in check and ("framebuffer@%x" % FB_ADDR) in check
    print("%s: framebuffer@%x %dx%d %s" % (args.output, FB_ADDR, FB_WIDTH,
                                           FB_HEIGHT,
                                           "present" if ok else "MISSING"))
    if not ok:
        raise SystemExit("the framebuffer node did not survive")

    if args.dtbo:
        idx, needed = overlay_labels(args.dtbo, int(args.miboard, 16), dtc)
        have = labels_from_dts(check, "__symbols__")
        missing = sorted(needed - have)
        print("dtbo entry %d needs %d labels, missing %d" % (idx, len(needed),
                                                             len(missing)))
        if missing:
            print("  missing: %s" % missing)
            raise SystemExit("the overlay would no longer apply")


if __name__ == "__main__":
    main()
