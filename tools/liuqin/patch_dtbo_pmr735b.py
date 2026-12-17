#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-only
"""Disable the absent PMR735B PMIC node in the liuqin DTBO entry.

The stock OS3/OS4 liuqin DTBO entry (xiaomi,miboard-id = 0x10) describes
qcom,pmr735b@5 even though this board does not respond on SPMI USID 5.  Keeping
the node enabled makes the 6.6 SPMI/PMIC probe fail on every boot and prints an
error for the missing hardware.  The node is still kept in the overlay (other
labels reference it) but gets status = "disabled" so SPMI does not instantiate
the device.

The overlay image is rebuilt structurally: the patched entry keeps its position
and all later entries are shifted while the header, entry table, IDs, revisions
and trailing partition padding are preserved.
"""

import argparse
from pathlib import Path
import re
import shutil
import struct
import subprocess
import tempfile

DTBO_MAGIC = 0xD7B7AB1E
HEADER_FORMAT = ">8I"
ENTRY_FORMAT = ">2I"
MIBOARD_RE = re.compile(r"xiaomi,miboard-id = <0x([0-9a-fA-F]+)(?:\s+0x[0-9a-fA-F]+)*>")
PMR_PATH_RE = re.compile(r"qcom,pmr735b@5 \{")
NODE_PATH = "/fragment@%d/__overlay__/qcom,pmr735b@5"


def decompile(blob: bytes, dtc: str) -> str:
    proc = subprocess.run([dtc, "-I", "dtb", "-O", "dts"], input=blob,
                          capture_output=True, check=True)
    return proc.stdout.decode("utf-8", "replace")


def find_pmr_path(dts: str):
    # The node lives in a fragment whose target is the SPMI bus.  Locate its
    # fragment number instead of hard-coding the stock overlay numbering.
    for m in PMR_PATH_RE.finditer(dts):
        path = dts[:m.start()]
        frag = re.findall(r"fragment@(\d+) \{", path)
        if not frag:
            continue
        # Check that the node is below __overlay__ in this fragment.
        tail = path.rsplit("fragment@%s {" % frag[-1], 1)[-1]
        if "__overlay__" in tail:
            return NODE_PATH % int(frag[-1])
    return None


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("input", type=Path, help="stock dtbo.img")
    ap.add_argument("output", type=Path, help="patched dtbo.img")
    ap.add_argument("--miboard", default="0x10", type=lambda v: int(v, 0))
    args = ap.parse_args()

    fdtput = shutil.which("fdtput")
    dtc = shutil.which("dtc")
    if not fdtput or not dtc:
        raise SystemExit("fdtput and dtc are required (install device-tree-compiler)")

    raw = bytearray(args.input.read_bytes())
    hdr = struct.unpack_from(HEADER_FORMAT, raw, 0)
    magic, total, header_size, entry_size, count, entries_off, page_size, version = hdr
    if magic != DTBO_MAGIC:
        raise SystemExit(f"{args.input}: not a dtbo image (magic {magic:#x})")
    if entry_size < 8 or entries_off + count * entry_size > len(raw):
        raise SystemExit(f"{args.input}: malformed dtbo entry table")

    entries = []
    for i in range(count):
        size, off = struct.unpack_from(ENTRY_FORMAT, raw, entries_off + i * entry_size)
        if off + size > total or off < entries_off + count * entry_size:
            raise SystemExit(f"{args.input}: entry {i} out of range")
        entries.append([size, off])

    target = None
    path = None
    for i, (size, off) in enumerate(entries):
        dts = decompile(bytes(raw[off:off + size]), dtc)
        m = MIBOARD_RE.search(dts)
        if not m or int(m.group(1), 16) != args.miboard:
            continue
        path = find_pmr_path(dts)
        if path:
            target = i
            break

    if target is None:
        raise SystemExit(f"{args.input}: no PMR735B node found for miboard {args.miboard:#x}")

    old_size, old_off = entries[target]
    blob = bytearray(raw[old_off:old_off + old_size])
    with tempfile.TemporaryDirectory(prefix="liuqin-dtbo-") as td:
        tmp = Path(td) / "entry.dtb"
        tmp.write_bytes(blob)
        subprocess.run([fdtput, "-t", "s", str(tmp), path, "status", "disabled"],
                       check=True)
        new_blob = tmp.read_bytes()

    delta = len(new_blob) - old_size
    if delta == 0:
        new = bytearray(raw)
        new[old_off:old_off + old_size] = new_blob
    else:
        new = bytearray(raw)
        new[old_off:old_off + old_size] = new_blob
        # Keep the original partition image size (padding after total_size).
        if len(new) > len(raw):
            new = new[:len(raw)]
        elif len(new) < len(raw):
            new += b"\0" * (len(raw) - len(new))

    # Update entry sizes/offsets and the dtbo header total_size.
    for i, (size, off) in enumerate(entries):
        if i == target:
            entries[i] = [len(new_blob), off]
        elif off > old_off:
            entries[i] = [size, off + delta]
        else:
            entries[i] = [size, off]
        struct.pack_into(ENTRY_FORMAT, new, entries_off + i * entry_size,
                         entries[i][0], entries[i][1])
    struct.pack_into(">I", new, 4, total + delta)

    # Validate the round trip before writing the result.
    check_size, check_off = struct.unpack_from(ENTRY_FORMAT, new, entries_off + target * entry_size)
    check_dts = decompile(bytes(new[check_off:check_off + check_size]), dtc)
    check_path = find_pmr_path(check_dts)
    node_start = check_dts.find('qcom,pmr735b@5 {')
    if check_path != path or node_start < 0 or not re.match(
            r'\s*\n\s*status = "disabled";', check_dts[node_start + len('qcom,pmr735b@5 {'):]):
        raise SystemExit("patched overlay validation failed")
    if len(new) != len(raw):
        raise SystemExit("patched dtbo image size changed")

    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_bytes(new)
    print(f"{args.output}: patched entry {target} ({path}), delta {delta:+d} bytes, "
          f"total_size={total + delta}")


if __name__ == "__main__":
    main()
