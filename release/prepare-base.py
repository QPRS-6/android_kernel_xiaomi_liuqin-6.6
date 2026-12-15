#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0
"""Turn a freshly built vendor ramdisk into the base used by rebuild-ramdisk.

`build-vendor.sh ramdisk` produces a normal ramdisk with lib/modules and the
stock fstab/AVB assets. The release ramdisk additionally needs the small
`liuqin_module_handoff/` directory that the preserve module copies into RAM.
This script adds only those metadata records plus the host adb public key; the
actual modules are rebuilt and verified by rebuild-ramdisk.py.

No image is written and no old kernel module is imported.
"""
import argparse
import lzma
from pathlib import Path
import stat
import sys

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "tools/liuqin"))

from prepare_module_handoff import (  # noqa: E402
    PREFIX, raw_record, read_vendor_newc, rewrite_dep,
)

RESOURCES = ("modules.load", "modules.blocklist", "modules.dep",
             "modules.alias", "modules.softdep", "modules.options")


def decompress(path):
    data = path.read_bytes()
    if data.startswith((b"070701", b"070702")):
        return data
    if data.startswith((b"\x04\x22\x4d\x18", b"\x02\x21\x4c\x18")):
        import subprocess
        return subprocess.run(["lz4", "-d", "-c", str(path)],
                              check=True, capture_output=True).stdout
    if data.startswith(b"\x1f\x8b"):
        import gzip
        return gzip.decompress(data)
    if data.startswith(b"\xfd7zXZ\x00"):
        return lzma.decompress(data)
    raise ValueError(f"{path}: unsupported compressor (want cpio, lz4, gzip or xz)")


def main():
    here = Path(__file__).resolve().parent
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--ramdisk", type=Path,
                        default=here.parent / "dist/vendor_ramdisk.lz4",
                        help="output of build-vendor.sh ramdisk")
    parser.add_argument("--output", type=Path,
                        default=here / "inputs/reference-vendor.cpio")
    parser.add_argument("--adb-key", type=Path,
                        default=Path.home() / ".android/adbkey.pub")
    args = parser.parse_args()

    source = decompress(args.ramdisk)
    archive = read_vendor_newc(source)
    records = {record.path: record for record in archive.members}
    for needed in ("lib/modules/modules.load", "first_stage_ramdisk/fstab.qcom"):
        if needed not in records:
            raise SystemExit(f"{args.ramdisk}: missing {needed}; "
                             "run build-vendor.sh ramdisk, not a stock module fragment")

    if args.adb_key.is_file():
        adb_keys = args.adb_key.read_bytes()
        if adb_keys and not adb_keys.endswith(b"\n"):
            adb_keys += b"\n"
    else:
        adb_keys = b""
        print(f"warning: {args.adb_key} not found; release adb will not authenticate")

    # PREFIX/... files are records the preserve module's fixed manifest expects.
    payloads = {f"{PREFIX}/{name}": records[f"lib/modules/{name}"].data
                if f"lib/modules/{name}" in records else b""
                for name in RESOURCES}
    # First-stage loads everything from lib/modules; the preserved second-stage
    # view only requests the modules that are actually needed after /vendor.
    payloads[f"{PREFIX}/modules.load"] = (here / "second-stage.load").read_bytes()
    options = (here / "modules.options").read_bytes()
    if not options.endswith(b"\n"):
        options += b"\n"
    options += b"options liuqin_ramdisk_preserve enabled=1\n"
    # Both the first-stage view and the preserved vendor view need the same
    # options; in particular enabled=1 is required by the preserve module.
    payloads[f"{PREFIX}/modules.options"] = options
    payloads["lib/modules/modules.options"] = options
    # Keep the known-good vendor blocklist available in the preserved view and
    # retain an empty lib/modules/modules.blocklist record like the release.
    payloads[f"{PREFIX}/modules.blocklist"] = (here / "modules.blocklist").read_bytes()
    payloads.setdefault("lib/modules/modules.blocklist", b"")
    # The stock vendor loader resolves dependencies with absolute paths under
    # /vendor_dlkm/lib/modules; rewrite the flat 6.6 depmap for that view.
    module_names = {Path(path).name for path in records
                    if path.startswith("lib/modules/") and path.endswith(".ko")}
    payloads[f"{PREFIX}/modules.dep"] = rewrite_dep(
        records["lib/modules/modules.dep"].data, module_names, None)
    payloads[f"{PREFIX}/init.rc"] = (here / "boot-final.rc").read_bytes()
    payloads[f"{PREFIX}/fstab.qcom"] = records["first_stage_ramdisk/fstab.qcom"].data
    payloads[f"{PREFIX}/adb_keys"] = adb_keys

    # Reuse an existing record when re-running, otherwise append a new one.
    rebuilt = bytearray()
    for record in archive.members:
        if record.path in payloads:
            rebuilt.extend(raw_record(record.name, payloads.pop(record.path),
                                      record.header.ino, record.header.mode,
                                      record.magic, record.header))
        elif record.path == PREFIX:
            rebuilt.extend(raw_record(record.name, b"", record.header.ino,
                                      stat.S_IFDIR | 0o755, record.magic,
                                      record.header))
        else:
            rebuilt.extend(record.raw)
    next_ino = max(record.header.ino for record in archive.members) + 1
    if PREFIX not in records:
        rebuilt.extend(raw_record(PREFIX, b"", next_ino, stat.S_IFDIR | 0o755))
        next_ino += 1
    for offset, (path, data) in enumerate(sorted(payloads.items()), next_ino):
        rebuilt.extend(raw_record(path, data, offset, stat.S_IFREG | 0o644))
    rebuilt.extend(source[archive.trailer.offset:])

    out = args.output
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_bytes(bytes(rebuilt))
    check = read_vendor_newc(out.read_bytes())
    got = {record.path for record in check.members}
    missing = ({f"{PREFIX}/{name}" for name in RESOURCES}
               | {f"{PREFIX}/init.rc", f"{PREFIX}/fstab.qcom", f"{PREFIX}/adb_keys"}) - got
    if missing:
        raise SystemExit(f"incomplete base ramdisk: {sorted(missing)}")
    print(f"{out}: {len(check.members)} records, {len(payloads)} handoff records added")


if __name__ == "__main__":
    main()
