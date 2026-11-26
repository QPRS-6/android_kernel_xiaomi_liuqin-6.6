#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0
"""Add temporary debug records to the known liuqin Android generic boot ramdisk.

Only the standard 20-member generic-boot layout is accepted. Original newc
records, including their metadata, hardlinks, padding and trailer, are copied
verbatim; init and build.prop are never rewritten. Four regular files are
inserted before the trailer, covering root and first_stage_ramdisk layouts.
With --sepolicy, one genuine caller-selected matching platform policy is also
added as userdebug_plat_sepolicy.cil, preserving all of its original bytes.

These AOSP debug flags are requests, not evidence that this particular init
honors them or that ADB will work. Verify separately with a normal Android boot.
They do not change ro.secure, fstab, AVB or storage-encryption settings. Remove
this intentionally insecure debug ramdisk after temporary liuqin bring-up.

The source is never written. The output must be distinct and is published
atomically only after validating both the edited archive and compression round
trip. Raw newc, gzip, legacy LZ4 and normal LZ4 retain their compression kind,
not necessarily their original compressor headers/options. LZ4 requires an
already-installed host lz4 command; this tool does not install anything.
"""
import argparse
import gzip
import os
from pathlib import Path
import re
import stat
import subprocess
import tempfile
from typing import NamedTuple
import zlib


GENERIC_DIRECTORIES = (
    "debug_ramdisk", "dev", "first_stage_ramdisk",
    "first_stage_ramdisk/debug_ramdisk", "first_stage_ramdisk/dev",
    "first_stage_ramdisk/metadata", "first_stage_ramdisk/mnt",
    "first_stage_ramdisk/proc", "first_stage_ramdisk/second_stage_resources",
    "first_stage_ramdisk/sys", "metadata", "mnt", "proc",
    "second_stage_resources", "sys", "system", "system/etc",
    "system/etc/ramdisk",
)
GENERIC_FILES = ("init", "system/etc/ramdisk/build.prop")
DEBUG_PATHS = (
    "force_debuggable", "adb_debug.prop",
    "first_stage_ramdisk/force_debuggable", "first_stage_ramdisk/adb_debug.prop",
)
DEBUG_PROPERTIES = (
    b"# TEMPORARY liuqin bring-up debug ramdisk; remove for production.\n"
    b"# Init support and ADB availability must be verified by normal boot.\n"
    b"# No changes to fstab, AVB or storage-encryption settings.\n"
    b"ro.adb.secure=0\n"
    b"ro.debuggable=1\n"
    b"ro.force.debuggable=1\n"
    b"persist.sys.usb.config=adb\n"
)
POLICY_PATH = "userdebug_plat_sepolicy.cil"
EARLY_ADB_PROPERTIES = (
    b"# TEMPORARY early normal-boot USB diagnostics for liuqin.\n"
    b"sys.usb.config=adb\n"
    b"sys.usb.configfs=1\n"
    b"sys.usb.controller=a600000.dwc3\n"
)
LEGACY_LZ4_MAGIC = b"\x02\x21\x4c\x18"
LZ4_MAGIC = b"\x04\x22\x4d\x18"


class Header(NamedTuple):
    ino: int
    mode: int
    uid: int
    gid: int
    nlink: int
    mtime: int
    filesize: int
    devmajor: int
    devminor: int
    rdevmajor: int
    rdevminor: int
    namesize: int
    check: int


class Record(NamedTuple):
    name: str
    path: str
    magic: bytes
    header: Header
    data: bytes
    raw: bytes
    offset: int
    data_offset: int
    end: int


class Archive(NamedTuple):
    members: tuple
    trailer: Record
    padding: bytes


def canonical_path(name):
    """Allow one conventional ./ prefix, but never normalize unsafe components."""
    path = name[2:] if name.startswith("./") else name
    if (not path or path.startswith("/") or "\\" in path or
            any(part in ("", ".", "..") for part in path.split("/")) or
            any(ord(char) < 32 or ord(char) >= 127 for char in path)):
        raise ValueError(f"unsafe ramdisk path: {name!r}")
    return path


def read_newc(data):
    """Validate a single newc/CRC archive while retaining every raw record byte.

    Alignment bytes inside original records are opaque and retained, not
    regenerated. All alignment bytes must exist. Only NUL padding may follow
    the original trailer; concatenated archives/nonzero payload are rejected.
    """
    members = []
    paths = set()
    offset = 0
    while True:
        if offset + 110 > len(data):
            raise ValueError("truncated newc header or missing trailer")
        magic = data[offset:offset + 6]
        digits = data[offset + 6:offset + 110]
        if magic not in (b"070701", b"070702"):
            raise ValueError(f"invalid newc header at {offset}")
        if re.fullmatch(rb"[0-9a-fA-F]{104}", digits) is None:
            raise ValueError(f"invalid hexadecimal newc fields at {offset}")
        header = Header(*(int(digits[index:index + 8], 16)
                          for index in range(0, 104, 8)))
        name_end = offset + 110 + header.namesize
        if (header.namesize < 2 or name_end > len(data) or
                data[name_end - 1] != 0):
            raise ValueError("invalid or truncated newc filename")
        name_bytes = data[offset + 110:name_end - 1]
        if b"\0" in name_bytes:
            raise ValueError("embedded NUL in newc filename")
        try:
            name = name_bytes.decode("ascii")
        except UnicodeDecodeError as exc:
            raise ValueError("unfamiliar non-ASCII ramdisk path") from exc
        start = (name_end + 3) & ~3
        end = start + header.filesize
        next_offset = (end + 3) & ~3
        if start > len(data) or end > len(data) or next_offset > len(data):
            raise ValueError(f"truncated newc data or alignment for {name!r}")
        content = data[start:end]
        checksum = sum(content) & 0xffffffff if magic == b"070702" else 0
        if header.check != checksum:
            raise ValueError(f"newc checksum mismatch for {name!r}")
        path = name if name == "TRAILER!!!" else canonical_path(name)
        record = Record(name, path, magic, header, content,
                        data[offset:next_offset], offset, start, next_offset)
        if name == "TRAILER!!!":
            if header.filesize:
                raise ValueError("newc trailer must not contain data")
            padding = data[next_offset:]
            if any(padding):
                raise ValueError("nonzero extra archive payload after newc trailer")
            return Archive(tuple(members), record, padding)
        if path in paths:
            raise ValueError(f"duplicate ramdisk path: {path}")
        paths.add(path)
        members.append(record)
        offset = next_offset


def validate_generic_layout(archive):
    """Refuse existing debug content, insertion conflicts and unknown layouts."""
    members = {record.path: record for record in archive.members}
    for path in members:
        if (any(path == debug or path.startswith(debug + "/")
                for debug in (*DEBUG_PATHS, POLICY_PATH)) or
                path.startswith("debug_ramdisk/") or
                path.startswith("first_stage_ramdisk/debug_ramdisk/")):
            raise ValueError(f"existing debug entry or insertion conflict: {path}")
    for debug in DEBUG_PATHS:
        parts = debug.split("/")
        for index in range(1, len(parts)):
            parent = "/".join(parts[:index])
            record = members.get(parent)
            if record is None:
                raise ValueError(f"missing insertion parent: {parent}")
            if stat.S_ISLNK(record.header.mode):
                raise ValueError(f"symlink parent for debug insertion: {parent}")
            if not stat.S_ISDIR(record.header.mode):
                raise ValueError(f"non-directory parent for debug insertion: {parent}")
    expected = {path: stat.S_IFDIR for path in GENERIC_DIRECTORIES}
    expected.update((path, stat.S_IFREG) for path in GENERIC_FILES)
    for path, record in members.items():
        if path not in expected:
            raise ValueError(f"unfamiliar generic boot ramdisk path: {path}")
        if stat.S_IFMT(record.header.mode) != expected[path]:
            raise ValueError(f"unfamiliar generic boot file type: {path}")
        if record.header.nlink == 0:
            raise ValueError(f"invalid zero link count: {path}")
        if expected[path] == stat.S_IFDIR and record.data:
            raise ValueError(f"invalid directory payload: {path}")
    missing = expected.keys() - members.keys()
    if missing:
        raise ValueError("unfamiliar/incomplete generic boot layout; missing " +
                         ", ".join(sorted(missing)))


def _debug_record(name, content, ino, magic):
    filename = name.encode("ascii") + b"\0"
    checksum = sum(content) & 0xffffffff if magic == b"070702" else 0
    header = Header(ino, stat.S_IFREG | 0o644, 0, 0, 1, 0, len(content),
                    0, 0, 0, 0, len(filename), checksum)
    data = bytearray(magic + "".join(f"{value:08x}" for value in header).encode("ascii"))
    data.extend(filename)
    data.extend(b"\0" * (-len(data) % 4))
    data.extend(content)
    data.extend(b"\0" * (-len(data) % 4))
    return bytes(data)


def debug_contents(policy=None, early_adb=False):
    if early_adb and policy is None:
        raise ValueError("early ADB requires the genuine matching policy copy input")
    properties = DEBUG_PROPERTIES + (EARLY_ADB_PROPERTIES if early_adb else b"")
    contents = {name: properties if name.endswith("adb_debug.prop") else b""
                for name in DEBUG_PATHS}
    if policy is not None:
        if not isinstance(policy, bytes) or not policy.strip() or b"\0" in policy:
            raise ValueError("policy must be genuine nonempty CIL text, not an empty placeholder")
        try:
            text = policy.decode("utf-8")
        except UnicodeDecodeError as exc:
            raise ValueError("policy is not CIL text") from exc
        if not any(line.lstrip().startswith("(") for line in text.splitlines()):
            raise ValueError("policy has no CIL expression; semantic compatibility must be verified separately")
        contents[POLICY_PATH] = policy
    return contents


def verify_only_debug_entries_added(original, edited, policy=None, early_adb=False):
    """Validate exact originals, requested additions and the original suffix."""
    before, after = read_newc(original), read_newc(edited)
    validate_generic_layout(before)
    count = len(before.members)
    contents = debug_contents(policy, early_adb)
    if len(after.members) != count + len(contents):
        raise ValueError(f"edited archive must have exactly {len(contents)} additional records")
    if any(old.raw != new.raw for old, new in zip(before.members, after.members)):
        raise ValueError("an original ramdisk record was changed or reordered")
    additions = after.members[count:]
    used_inodes = {record.header.ino for record in before.members + (before.trailer,)}
    for (name, content), record in zip(contents.items(), additions):
        if (record.name != name or record.header.ino in used_inodes or
                record.raw != _debug_record(name, content, record.header.ino,
                                            before.trailer.magic)):
            raise ValueError(f"incorrect debug record: {name}")
        used_inodes.add(record.header.ino)
    prefix = original[:before.trailer.offset]
    suffix = original[before.trailer.offset:]
    if edited != prefix + b"".join(record.raw for record in additions) + suffix:
        raise ValueError("original newc trailer, padding or archive bytes changed")


def build_debug_ramdisk(data, policy=None, early_adb=False):
    """Insert debug records into uncompressed newc without rebuilding originals."""
    archive = read_newc(data)
    validate_generic_layout(archive)
    used_inodes = {record.header.ino for record in archive.members + (archive.trailer,)}
    records = []
    ino = 1
    for name, content in debug_contents(policy, early_adb).items():
        while ino in used_inodes:
            ino += 1
        if ino > 0xffffffff:
            raise ValueError("no unused newc inode for debug insertion")
        records.append(_debug_record(name, content, ino, archive.trailer.magic))
        used_inodes.add(ino)
        ino += 1
    edited = (data[:archive.trailer.offset] + b"".join(records) +
              data[archive.trailer.offset:])
    verify_only_debug_entries_added(data, edited, policy, early_adb)
    return edited


def compression_kind(data):
    if data.startswith((b"070701", b"070702")):
        return "newc"
    if data.startswith(b"\x1f\x8b"):
        return "gzip"
    if data.startswith(LEGACY_LZ4_MAGIC):
        return "lz4-legacy"
    if data.startswith(LZ4_MAGIC):
        return "lz4"
    raise ValueError("unsupported generic boot ramdisk compression")


def _validate_lz4_container(data, kind):
    """Check complete framing; lz4 itself verifies block/header/content checksums.

    In particular, do not let a decoder silently ignore an undecodable suffix.
    Same-kind concatenated frames are permitted, but mixed/skippable frames or
    trailing junk are not. Decompressed nonzero content after TRAILER!!! is
    separately rejected by read_newc.
    """
    offset = 0
    while offset < len(data):
        magic = LEGACY_LZ4_MAGIC if kind == "lz4-legacy" else LZ4_MAGIC
        if data[offset:offset + 4] != magic:
            raise ValueError("invalid LZ4 frame or extra compressed payload")
        offset += 4
        if kind == "lz4-legacy":
            blocks = 0
            bound = 8 * 1024 * 1024
            bound += bound // 255 + 16
            while offset < len(data) and data[offset:offset + 4] != magic:
                if offset + 4 > len(data):
                    raise ValueError("truncated legacy LZ4 block length")
                size = int.from_bytes(data[offset:offset + 4], "little")
                offset += 4
                if size == 0 or size > bound or offset + size > len(data):
                    raise ValueError("invalid or truncated legacy LZ4 block")
                offset += size
                blocks += 1
            if not blocks:
                raise ValueError("missing legacy LZ4 blocks")
            continue
        if offset + 3 > len(data):
            raise ValueError("truncated LZ4 frame header")
        flags, descriptor = data[offset:offset + 2]
        block_id = (descriptor >> 4) & 7
        if flags >> 6 != 1 or flags & 2 or descriptor & 0x8f or block_id < 4:
            raise ValueError("invalid LZ4 frame descriptor")
        offset += 3 + (8 if flags & 8 else 0) + (4 if flags & 1 else 0)
        if offset > len(data):
            raise ValueError("truncated LZ4 optional header")
        while True:
            if offset + 4 > len(data):
                raise ValueError("truncated LZ4 block length or end marker")
            size = int.from_bytes(data[offset:offset + 4], "little")
            offset += 4
            if size == 0:
                break
            size &= 0x7fffffff
            if size == 0 or size > 1 << (8 + 2 * block_id):
                raise ValueError("invalid LZ4 block size")
            offset += size + (4 if flags & 16 else 0)
            if offset > len(data):
                raise ValueError("truncated LZ4 block or checksum")
        offset += 4 if flags & 4 else 0
        if offset > len(data):
            raise ValueError("truncated LZ4 content checksum")


def _run_lz4(arguments, data):
    try:
        return subprocess.run(["lz4", *arguments], input=data,
                              capture_output=True, check=True).stdout
    except OSError as exc:
        raise ValueError(f"LZ4 requires an available host lz4 command: {exc}") from exc
    except subprocess.CalledProcessError as exc:
        detail = exc.stderr.decode("utf-8", errors="replace").strip()
        raise ValueError(f"invalid LZ4 ramdisk: {detail or exc}") from exc


def decode_ramdisk(data):
    """Return (uncompressed bytes, compression kind), rejecting damaged streams."""
    kind = compression_kind(data)
    if kind == "newc":
        return data, kind
    if kind == "gzip":
        try:
            return gzip.decompress(data), kind
        except (OSError, EOFError, zlib.error) as exc:
            raise ValueError(f"invalid gzip ramdisk: {exc}") from exc
    _validate_lz4_container(data, kind)
    return _run_lz4(["-d", "-c", "-q"], data), kind


def encode_ramdisk(data, kind):
    if kind == "newc":
        return data
    if kind == "gzip":
        return gzip.compress(data, mtime=0)
    if kind in ("lz4-legacy", "lz4"):
        flags = ["-l"] if kind == "lz4-legacy" else []
        return _run_lz4(["-z", "-c", "-q", "-9", *flags], data)
    raise ValueError(f"unsupported output ramdisk compression: {kind}")


def _check_distinct_paths(source, destination):
    if not source.is_file():
        raise ValueError("input ramdisk must be an existing ordinary host file")
    if (source.resolve() == destination.resolve() or
            (source.exists() and destination.exists() and
             os.path.samefile(source, destination))):
        raise ValueError("input and output ramdisks must be distinct files")
    if destination.is_symlink():
        raise ValueError("output ramdisk must not be a symlink")
    if destination.exists() and not destination.is_file():
        raise ValueError("output ramdisk must be an ordinary file")


def add_debug_ramdisk(source, destination, sepolicy=None, early_adb=False):
    """Edit a ramdisk file and atomically publish a fully validated distinct output."""
    source, destination = Path(source), Path(destination)
    _check_distinct_paths(source, destination)
    original_file = source.read_bytes()
    policy_source = Path(sepolicy) if sepolicy is not None else None
    policy = policy_source.read_bytes() if policy_source is not None else None
    original, kind = decode_ramdisk(original_file)
    edited = build_debug_ramdisk(original, policy, early_adb)
    result = encode_ramdisk(edited, kind)
    round_trip, output_kind = decode_ramdisk(result)
    if output_kind != kind or round_trip != edited:
        raise ValueError("edited ramdisk compression round trip changed bytes or kind")
    verify_only_debug_entries_added(original, round_trip, policy, early_adb)
    staging = None
    try:
        # Adjacent staging guarantees a same-filesystem atomic rename. Callers
        # running tests/experiments should select outputs under /tmp/opencode.
        with tempfile.NamedTemporaryFile(prefix=".liuqin-debug-ramdisk-",
                                         dir=destination.parent, delete=False) as fh:
            staging = Path(fh.name)
            fh.write(result)
            fh.flush()
            os.fsync(fh.fileno())
        if staging.read_bytes() != result:
            raise ValueError("staged ramdisk does not match the validated output")
        if source.read_bytes() != original_file:
            raise ValueError("input ramdisk changed during editing; refusing publication")
        if policy_source is not None and policy_source.read_bytes() != policy:
            raise ValueError("input policy changed during editing; refusing publication")
        _check_distinct_paths(source, destination)
        os.replace(staging, destination)
    finally:
        if staging is not None:
            staging.unlink(missing_ok=True)
    return kind


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("input_ramdisk", type=Path)
    parser.add_argument("output_ramdisk", type=Path)
    parser.add_argument("--sepolicy", type=Path,
                        help="genuine matching system CIL; never use empty/recovery/different-version policy")
    parser.add_argument("--early-adb", action="store_true",
                        help="temporary sys.usb configfs/controller requests, requires --sepolicy")
    args = parser.parse_args()
    try:
        kind = add_debug_ramdisk(args.input_ramdisk, args.output_ramdisk, args.sepolicy, args.early_adb)
    except (OSError, ValueError) as exc:
        raise SystemExit(f"cannot add temporary debug ramdisk: {exc}") from exc
    count = "five" if args.sepolicy is not None else "four"
    print(f"Added {count} temporary debug records ({kind}); "
          "init/ADB support remains unverified until normal Android boot")


if __name__ == "__main__":
    main()
