#!/usr/bin/env python3
"""Force the DWC3 controller into peripheral mode in the platform devicetree.

The vendor stack describes the controller as dr_mode = "otg" and relies on an
extcon provider (or userspace) to move it to device mode. On this kernel the
extcon providers stay deferred, nothing ever switches the role, the gadget is
never initialised and therefore no UDC appears - which is exactly what adb
needs. Peripheral mode makes the core initialise the gadget at probe time; the
role switch stays registered, so `echo host > .../role` still works later.

Usage: tools/liuqin/force_usb_peripheral.py <platform.dtb> [<platform2.dtb> ...]
The dtb is rewritten in place; the number of patched nodes is printed.
"""
import argparse
import os
import re
import subprocess
import tempfile


def dtc_decompile(dtb):
    return subprocess.run(["dtc", "-I", "dtb", "-O", "dts", dtb],
                          capture_output=True, text=True, check=True).stdout


def dtc_compile(dts_text):
    with tempfile.NamedTemporaryFile("w", suffix=".dts", delete=False) as tmp:
        tmp.write(dts_text)
        path = tmp.name
    out = path[:-4] + ".dtb"
    try:
        subprocess.run(["dtc", "-@", "-I", "dts", "-O", "dtb", "-o", out, path],
                       check=True, capture_output=True)
        with open(out, "rb") as fh:
            return fh.read()
    finally:
        os.unlink(path)
        if os.path.exists(out):
            os.unlink(out)


def force_peripheral(dts):
    """Rewrite dr_mode on the dwc3 node; returns (new_dts, patched_nodes)."""
    patched = 0

    def repl(match):
        nonlocal patched
        patched += 1
        return 'dr_mode = "peripheral";'

    dts, patched = re.subn(r'dr_mode = "otg";', 'dr_mode = "peripheral";', dts)

    # The liuqin platform dtb leaves dr_mode out of the snps,dwc3 child
    # entirely, in which case the property has to be inserted.
    if not re.search(r'dr_mode = "peripheral";\s*\n\s*maximum-speed', dts):
        m = re.search(r'\n(\t+)compatible = "snps,dwc3";\n', dts)
        if m:
            indent = m.group(1)
            dts = (dts[:m.end()] +
                   '%sdr_mode = "peripheral";\n' % indent + dts[m.end():])
            patched += 1

    return dts, patched


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("dtb", nargs="+", help="platform dtb(s) to patch in place")
    args = ap.parse_args()

    for path in args.dtb:
        dts, patched = force_peripheral(dtc_decompile(path))
        if not patched:
            raise SystemExit("%s: no snps,dwc3 node found" % path)

        blob = dtc_compile(dts)
        with open(path, "wb") as fh:
            fh.write(blob)

        check = dtc_decompile(path)
        ok = bool(re.search(r'dr_mode = "peripheral";', check))
        print("%s: patched %d node(s), dr_mode %s" %
              (path, patched, "peripheral" if ok else "MISSING"))
        if not ok:
            raise SystemExit("%s: dr_mode fixup did not survive" % path)


if __name__ == "__main__":
    main()
