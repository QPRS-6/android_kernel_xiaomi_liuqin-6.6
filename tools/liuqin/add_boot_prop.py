#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-only
"""Append or replace one ordinary property in the generic boot ramdisk.

The 6.6 first boot spends longer than the framework's default 60 s watchdog
window in ART's first-boot dexopt.  Scaling the framework timeouts with
ro.hw_timeout_multiplier keeps system_server from being killed and restarted
before dexopt can finish.  Only system/etc/ramdisk/build.prop is edited; every
other newc record, its metadata, padding and compression kind are preserved.
"""
import argparse
import os
import re
import stat
from pathlib import Path
import tempfile

from add_debug_ramdisk import decode_ramdisk, encode_ramdisk, read_newc
from prepare_module_handoff import raw_record

PROP_PATH = "system/etc/ramdisk/build.prop"
KEY_RE = re.compile(r"[A-Za-z0-9_.-]+")


def parse_assignment(text):
    if "=" not in text:
        raise ValueError("property must be KEY=VALUE")
    key, value = text.split("=", 1)
    if KEY_RE.fullmatch(key) is None or not key:
        raise ValueError(f"invalid property key: {key!r}")
    if not value or any(ord(ch) < 0x20 or ord(ch) == 0x7f for ch in value):
        raise ValueError("property value must be nonempty printable text")
    return key, value


def rewrite_build_prop(data, key, value):
    line = f"{key}={value}".encode()
    rows = data.splitlines(keepends=True)
    found = False
    result = []
    for row in rows:
        stripped = row.split(b"=", 1)[0].strip()
        if stripped == key.encode():
            result.append(line + b"\n")
            found = True
        else:
            result.append(row)
    if not found:
        if result and not result[-1].endswith(b"\n"):
            result[-1] += b"\n"
        result.append(line + b"\n")
    return b"".join(result), found


def add_property(source, destination, key, value):
    source, destination = Path(source), Path(destination)
    if not source.is_file() or destination.is_symlink():
        raise ValueError("input must be a regular file and output must not be a symlink")
    if source.resolve() == destination.resolve():
        raise ValueError("input and output must be distinct files")
    original = source.read_bytes()
    archive_data, kind = decode_ramdisk(original)
    archive = read_newc(archive_data)
    members = []
    changed = 0
    for member in archive.members:
        data = member.data
        if member.path == PROP_PATH:
            data, replaced = rewrite_build_prop(data, key, value)
            changed += 1
        elif member.path.startswith("first_stage_ramdisk/"):
            # The generic ramdisk only has the normal build.prop; reject a
            # surprise second property file rather than editing both silently.
            if member.path.endswith("/build.prop"):
                raise ValueError(f"unexpected second property file: {member.path}")
        if data is member.data:
            members.append(member.raw)
        else:
            members.append(raw_record(member.name, data, member.header.ino,
                                      member.header.mode, member.magic, member.header))
    if changed != 1:
        raise ValueError(f"expected exactly one {PROP_PATH}, found {changed}")
    members.extend((archive.trailer.raw, archive.padding))
    edited = b"".join(members)
    output = encode_ramdisk(edited, kind)
    round_trip, output_kind = decode_ramdisk(output)
    if output_kind != kind or round_trip != edited:
        raise ValueError("edited ramdisk failed the compression round trip")
    destination.parent.mkdir(parents=True, exist_ok=True)
    staging = None
    try:
        with tempfile.NamedTemporaryFile(prefix=".liuqin-boot-prop-",
                                         dir=destination.parent, delete=False) as handle:
            staging = Path(handle.name)
            handle.write(output)
            handle.flush()
            os.fsync(handle.fileno())
        if staging.read_bytes() != output:
            raise ValueError("staged ramdisk differs from the edited bytes")
        if source.read_bytes() != original:
            raise ValueError("input ramdisk changed during editing")
        os.replace(staging, destination)
    finally:
        if staging is not None:
            staging.unlink(missing_ok=True)
    return kind, not changed  # changed is always 1 here; keep the return simple


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("input_ramdisk", type=Path)
    parser.add_argument("output_ramdisk", type=Path)
    parser.add_argument("assignment", help="KEY=VALUE, for example ro.hw_timeout_multiplier=10")
    args = parser.parse_args()
    try:
        key, value = parse_assignment(args.assignment)
        kind, _ = add_property(args.input_ramdisk, args.output_ramdisk, key, value)
    except (OSError, ValueError) as error:
        raise SystemExit(f"cannot set boot ramdisk property: {error}") from error
    print(f"Set {key}={value} in {PROP_PATH} ({kind})")


if __name__ == "__main__":
    main()
