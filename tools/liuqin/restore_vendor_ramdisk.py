#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0
"""Restore stock vendor-ramdisk assets, never its old kernel modules.

The liuqin vendor ramdisk carries first_stage_ramdisk/fstab.qcom and AVB keys
as well as modules. Dropping those files prevents first-stage mount. Extraction
is deliberately limited to one normal vendor fragment and ordinary files,
directories and symlinks; no archive path or symlink parent may escape the stage.
"""
import argparse
import gzip
import os
from pathlib import Path, PurePosixPath
import re
import stat
import subprocess
import tempfile
from typing import NamedTuple

from unpack_bootimg import unpack_bootimg


class Member(NamedTuple):
    name: str
    mode: int
    nlink: int
    data: bytes


def read_newc(data):
    members = []
    offset = 0
    while offset + 110 <= len(data):
        magic = data[offset:offset + 6]
        if magic not in (b"070701", b"070702"):
            raise ValueError(f"invalid newc header at {offset}")
        fields = [int(data[offset + 6 + i * 8:offset + 14 + i * 8], 16)
                  for i in range(13)]
        size, namesize = fields[6], fields[11]
        name_end = offset + 110 + namesize
        if namesize < 1 or name_end > len(data) or data[name_end - 1] != 0:
            raise ValueError("invalid or truncated newc filename")
        name = data[offset + 110:name_end - 1].decode()
        if "\0" in name:
            raise ValueError("embedded NUL in newc filename")
        start = (name_end + 3) & ~3
        end = start + size
        if end > len(data):
            raise ValueError(f"truncated newc data for {name}")
        content = data[start:end]
        if magic == b"070702" and sum(content) & 0xffffffff != fields[12]:
            raise ValueError(f"newc checksum mismatch for {name}")
        if name == "TRAILER!!!":
            return members
        members.append(Member(name, fields[1], fields[4], content))
        offset = (end + 3) & ~3
    raise ValueError("missing newc trailer")


def is_module_path(path):
    parts = path.parts
    return (parts[:2] == ("lib", "modules") or
            parts[:3] == ("first_stage_ramdisk", "lib", "modules"))


def restore_members(members, destination):
    root = Path(destination).resolve()
    root.mkdir(parents=True, exist_ok=True)
    count = 0
    for member in members:
        path = PurePosixPath(member.name)
        if path.is_absolute() or ".." in path.parts:
            raise ValueError(f"unsafe ramdisk path: {member.name}")
        if not path.parts or is_module_path(path):
            continue
        kind = stat.S_IFMT(member.mode)
        if kind not in (stat.S_IFDIR, stat.S_IFREG, stat.S_IFLNK):
            raise ValueError(f"unsupported ramdisk file type: {member.name}")
        if kind == stat.S_IFREG and member.nlink > 1:
            raise ValueError(f"hard-linked ramdisk asset needs explicit handling: {member.name}")
        parent = root
        for part in path.parts[:-1]:
            parent = parent / part
            if parent.is_symlink():
                raise ValueError(f"symlink parent in ramdisk path: {member.name}")
            parent.mkdir(exist_ok=True)
        target = parent / path.name
        if target.is_symlink():
            raise ValueError(f"existing symlink in ramdisk stage: {member.name}")
        if kind == stat.S_IFDIR:
            target.mkdir(exist_ok=True)
            target.chmod(stat.S_IMODE(member.mode))
        elif kind == stat.S_IFREG:
            # Never overwrite an unrelated file in a caller-selected stage.
            with target.open("xb") as fh:
                fh.write(member.data)
            target.chmod(stat.S_IMODE(member.mode))
            count += 1
        else:
            os.symlink(os.fsdecode(member.data), target)
            count += 1
    return count


def decompress_ramdisk(path):
    data = Path(path).read_bytes()
    if data.startswith((b"070701", b"070702")):
        return data
    if data.startswith(b"\x1f\x8b"):
        return gzip.decompress(data)
    if data.startswith((b"\x02\x21\x4c\x18", b"\x04\x22\x4d\x18")):
        return subprocess.run(["lz4", "-d", "-c", str(path)],
                              capture_output=True, check=True).stdout
    raise ValueError("unsupported stock vendor-ramdisk compression")


def disable_format_flags(data):
    """Remove only fs_mgr's formattable token, retaining all other bytes."""
    lines = []
    changed = 0
    for line in data.decode().splitlines(keepends=True):
        fields = list(re.finditer(r"\S+", line))
        if len(fields) >= 5 and not line.lstrip().startswith("#"):
            field = fields[4]
            flags = field.group().split(",")
            if "formattable" in flags:
                flags = [flag for flag in flags if flag != "formattable"]
                if not flags:
                    raise ValueError("refusing to create an empty fstab fs_mgr field")
                line = line[:field.start()] + ",".join(flags) + line[field.end():]
                changed += 1
        lines.append(line)
    return "".join(lines).encode(), changed


def restore_vendor_boot(stock_image, destination, no_format=False):
    with tempfile.TemporaryDirectory(prefix="liuqin-stock-ramdisk-") as tmp:
        info = unpack_bootimg(str(stock_image), tmp)
        if info.boot_magic != "VNDRBOOT":
            raise ValueError("stock image must be vendor_boot, not boot")
        if info.header_version > 3:
            if len(info.vendor_ramdisk_table) != 1:
                raise ValueError("liuqin restoration requires exactly one vendor fragment")
            entry = info.vendor_ramdisk_table[0]
            if entry[3] not in (0, 1):
                raise ValueError("refusing to merge a recovery/DLKM-only vendor fragment")
            ramdisk = Path(tmp) / entry[0]
        else:
            ramdisk = Path(tmp) / "vendor_ramdisk"
        members = read_newc(decompress_ramdisk(ramdisk))
        if no_format:
            for index, member in enumerate(members):
                if (stat.S_ISREG(member.mode) and
                        PurePosixPath(member.name).name.startswith("fstab")):
                    data, changed = disable_format_flags(member.data)
                    members[index] = member._replace(data=data)
                    if changed:
                        print(f"Blocked automatic formatting in {changed} entries of {member.name}")
        return restore_members(members, destination)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("stock_vendor_boot", type=Path)
    parser.add_argument("stage", type=Path)
    parser.add_argument("--no-format", action="store_true",
                        help="remove automatic-format flags from copied fstab files")
    args = parser.parse_args()
    try:
        count = restore_vendor_boot(args.stock_vendor_boot, args.stage, args.no_format)
    except (OSError, ValueError, subprocess.CalledProcessError) as exc:
        raise SystemExit(f"cannot restore stock vendor ramdisk: {exc}") from exc
    print(f"Restored {count} stock non-module files (fstab/AVB assets retained)")


if __name__ == "__main__":
    main()
