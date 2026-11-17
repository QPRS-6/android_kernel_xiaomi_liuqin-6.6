#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0
"""Extract and decompile the device trees shipped inside an Android image.

Handles dtbo.img (dt_table, magic 0xd7b7ab1e), boot.img / vendor_boot.img
(header v3/v4) and raw .dtb files: every FDT blob is cut out, decompiled with
dtc, and each overlay is applied on the base dtb with fdtoverlay so the merged
tree (= what the stock kernel boots with) can be read as plain dts.

Usage:
  dump_dt.py <image> [<image> ...] [-o OUTDIR] [--dtc PATH] [--fdtoverlay PATH]
"""

import argparse
import os
import shutil
import struct
import subprocess
import sys

FDT_MAGIC = b"\xd0\x0d\xfe\xed"
DT_TABLE_MAGIC = 0xD7B7AB1E


def u32(data, off):
    return struct.unpack_from("<I", data, off)[0]


def fdt_size(blob):
    """Size of a validated flattened device tree, 0 when it is not one."""
    if len(blob) < 40 or blob[:4] != FDT_MAGIC:
        return 0
    total, off_struct, off_strings = struct.unpack_from(">III", blob, 4)
    if not 40 <= total <= len(blob):
        return 0
    if off_struct >= total or off_strings >= total:
        return 0
    return total


def scan_fdt(data):
    pos = 0
    while True:
        pos = data.find(FDT_MAGIC, pos)
        if pos < 0:
            return
        size = fdt_size(data[pos:])
        if size:
            yield pos, data[pos:pos + size]
            pos += size
        else:
            pos += 4


def to_dts(dtc, blob, path=None):
    cmd = [dtc, "-I", "dtb", "-O", "dts"]
    if path:
        cmd += ["-o", path]
    cmd.append("-")
    return subprocess.run(cmd, input=blob, capture_output=True)


def split_dtbo(data):
    """Return the entries of a dtbo.img, or None when it is not one."""
    # the whole dt_table (header and entries) is stored big endian
    if len(data) < 32 or data[:4] != b"\xd7\xb7\xab\x1e":
        return None
    total, header, entry, count, offset = struct.unpack_from(">IIIII", data, 4)
    if header < 32 or entry < 16 or count > 4096:
        return None
    entries = []
    for i in range(count):
        off = offset + i * entry
        if off + 16 > total:
            break
        size, dt_off, dt_id, dt_rev = struct.unpack_from(">IIII", data, off)
        custom = struct.unpack_from(">IIII", data, off + 16) if entry >= 32 \
            else (0, 0, 0, 0)
        entries.append({
            "blob": data[dt_off:dt_off + size],
            "name": "entry%02d_id%d_rev%d" % (i, dt_id, dt_rev),
            "custom": custom,
        })
    return entries


def is_overlay(dtc, blob):
    res = to_dts(dtc, blob)
    text = res.stdout.decode("utf-8", "replace")
    return "fragment@" in text or "__fixups__" in text



def main():
    ap = argparse.ArgumentParser(
        description=__doc__,
        formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("images", nargs="+")
    ap.add_argument("-o", "--outdir", default="dt-dump")
    ap.add_argument("--dtc", default=os.environ.get("DTC", "dtc"))
    ap.add_argument("--fdtoverlay",
                    default=os.environ.get("FDTOVERLAY", "fdtoverlay"))
    args = ap.parse_args()

    for tool in (args.dtc, args.fdtoverlay):
        if not shutil.which(tool):
            sys.exit("%s not found (build it with 'make scripts_dtc' in the "
                     "kernel tree, then export PATH=$PWD/out/scripts/dtc:$PATH)"
                     % tool)

    os.makedirs(args.outdir, exist_ok=True)
    bases, overlays = [], []

    for image in args.images:
        with open(image, "rb") as f:
            data = f.read()
        stem = os.path.splitext(os.path.basename(image))[0]

        entries = split_dtbo(data)
        if entries is None:
            entries = [{"blob": blob, "name": "fdt_%08x" % off}
                       for off, blob in scan_fdt(data)]
        if not entries:
            print("!! %s: no device tree found" % image)
            continue

        print("== %s: %d blob(s)" % (image, len(entries)))
        for e in entries:
            path = os.path.join(args.outdir, "%s_%s.dtb" % (stem, e["name"]))
            with open(path, "wb") as f:
                f.write(e["blob"])
            (overlays if is_overlay(args.dtc, e["blob"]) else bases).append(path)
            print("   %-46s %6d bytes%s" % (
                "%s_%s.dtb" % (stem, e["name"]), len(e["blob"]),
                "  custom=%s" % (e["custom"],) if e.get("custom") else ""))

    def decompile(dtb, suffix="", blob=None):
        out = dtb[:-4] + suffix + ".dts"
        if blob is None:
            res = subprocess.run([args.dtc, "-I", "dtb", "-O", "dts",
                                  "-o", out, dtb], capture_output=True)
        else:
            res = to_dts(args.dtc, blob, out)
        if res.returncode:
            print("   !! dtc failed on %s" % dtb)
        return out

    for dtb in bases:
        print("-> %s" % decompile(dtb))
    for dtb in overlays:
        print("-> %s" % decompile(dtb))

    # base + overlay = the tree the device really boots with
    for base in bases:
        for ov in overlays:
            merged = "%s+%s.dtb" % (base[:-4], os.path.basename(ov)[:-4])
            res = subprocess.run([args.fdtoverlay, "-i", base, "-o", merged, ov],
                                 capture_output=True)
            if res.returncode == 0:
                print("-> %s" % decompile(merged, ".merged"))
            else:
                err = res.stderr.decode("utf-8", "replace").strip().splitlines()
                print("   (merge %s + %s failed: %s)" % (
                    os.path.basename(base), os.path.basename(ov),
                    err[0] if err else "?"))


if __name__ == "__main__":
    main()
