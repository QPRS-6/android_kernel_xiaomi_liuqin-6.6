#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0
"""Byte-preserving generic boot edits and strict host-side validation/refusals."""
import gzip
import os
from pathlib import Path
import shutil
import stat
import subprocess
import sys
import tempfile
import unittest
from unittest import mock


KERNEL = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(KERNEL / "tools/liuqin"))
import add_debug_ramdisk as editor


# Independent expectations: do not construct the expected layout/properties
# from the implementation's constants or use its serializer for fixtures.
DIRECTORIES = (
    "debug_ramdisk", "dev", "first_stage_ramdisk",
    "first_stage_ramdisk/debug_ramdisk", "first_stage_ramdisk/dev",
    "first_stage_ramdisk/metadata", "first_stage_ramdisk/mnt",
    "first_stage_ramdisk/proc", "first_stage_ramdisk/second_stage_resources",
    "first_stage_ramdisk/sys", "metadata", "mnt", "proc",
    "second_stage_resources", "sys", "system", "system/etc",
    "system/etc/ramdisk",
)
ADDITIONS = (
    "force_debuggable", "adb_debug.prop", "first_stage_ramdisk/force_debuggable",
    "first_stage_ramdisk/adb_debug.prop",
)
PROPERTIES = {
    b"ro.adb.secure": b"0", b"ro.debuggable": b"1",
    b"ro.force.debuggable": b"1", b"persist.sys.usb.config": b"adb",
}
INIT = bytes(range(256)) * 7 + b"\0unaltered-init\xff"
BUILD_PROP = (b"ro.product.bootimage.device=generic_arm64\n"
              b"ro.bootimage.build.type=user\n"
              b"persist.sys.usb.config=none\n")


def entry(name, mode=stat.S_IFREG | 0o640, data=b"", **metadata):
    result = {"name": name, "mode": mode, "data": data}
    result.update(metadata)
    return result


def standard_entries():
    entries = [entry(name, stat.S_IFDIR | 0o755) for name in DIRECTORIES]
    entries.insert(10, entry("init", stat.S_IFREG | 0o750, INIT))
    entries.append(entry("system/etc/ramdisk/build.prop", stat.S_IFREG | 0o644,
                         BUILD_PROP))
    # Deliberately non-default metadata, with arbitrary unused alignment bytes.
    # A repack through the older lossy Member helper cannot pass these tests.
    for index, item in enumerate(entries):
        item.update(ino=300000 + index, uid=17 + index, gid=39 + index,
                    mtime=1700000000 + index, devmajor=8, devminor=3,
                    rdevmajor=index, rdevminor=2 * index,
                    nlink=2 if stat.S_ISDIR(item["mode"]) else 1)
    return entries


def newc(entries=None, magic=b"070701", padding=b"\0" * 248,
         trailer_data=b"", opaque_alignment=True):
    entries = standard_entries() if entries is None else entries
    data = bytearray()
    trailer = entry("TRAILER!!!", 0o755, trailer_data, ino=300020, uid=123,
                    gid=456, mtime=1590000000)
    for index, item in enumerate([*entries, trailer]):
        filename = item["name"].encode("ascii") + b"\0"
        content = item["data"]
        record_magic = item.get("magic", magic)
        fields = [item.get("ino", index + 1), item["mode"], item.get("uid", 0),
                  item.get("gid", 0), item.get("nlink", 1), item.get("mtime", 0),
                  len(content), item.get("devmajor", 0), item.get("devminor", 0),
                  item.get("rdevmajor", 0), item.get("rdevminor", 0), len(filename),
                  sum(content) & 0xffffffff if record_magic == b"070702" else 0]
        data.extend(record_magic + b"".join(format(value, "08x").encode()
                                          for value in fields))
        data.extend(filename)
        fill = bytes([0xa0 + index]) if opaque_alignment else b"\0"
        data.extend(fill * (-len(data) % 4))
        data.extend(content)
        data.extend(fill * (-len(data) % 4))
    return bytes(data) + padding


def change_field(data, offset, field, value):
    result = bytearray(data)
    start = offset + 6 + 8 * field
    result[start:start + 8] = format(value, "08x").encode()
    return bytes(result)


class DebugRamdiskTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(prefix="liuqin-debug-ramdisk-test-",
                                               dir="/tmp/opencode")
        self.addCleanup(self.tmp.cleanup)
        self.directory = Path(self.tmp.name)
        self.source = self.directory / "input.ramdisk"
        self.output = self.directory / "output.ramdisk"

    def assert_rejected(self, data, error=ValueError):
        self.source.write_bytes(data)
        with self.assertRaises(error):
            editor.add_debug_ramdisk(self.source, self.output)
        self.assertEqual(self.source.read_bytes(), data)
        self.assertFalse(self.output.exists())
        self.assertEqual({path.name for path in self.directory.iterdir()},
                         {self.source.name})

    def assert_valid_edit(self, original, result):
        before, after = editor.read_newc(original), editor.read_newc(result)
        self.assertEqual(len(before.members), 20)
        self.assertEqual(len(after.members), 24)
        self.assertEqual([record.raw for record in before.members],
                         [record.raw for record in after.members[:20]])
        self.assertEqual(result[:before.trailer.offset], original[:before.trailer.offset])
        self.assertEqual(after.trailer.raw, before.trailer.raw)
        self.assertEqual(result[after.trailer.offset:], original[before.trailer.offset:])
        self.assertEqual(after.padding, before.padding)
        originals = {record.path: record for record in before.members}
        edited = {record.path: record for record in after.members}
        self.assertEqual(edited["init"].raw, originals["init"].raw)
        self.assertEqual(edited["init"].data, originals["init"].data)
        self.assertEqual(edited["system/etc/ramdisk/build.prop"].raw,
                         originals["system/etc/ramdisk/build.prop"].raw)
        self.assertEqual(tuple(record.name for record in after.members[20:]), ADDITIONS)
        self.assertEqual(set(edited) - set(originals), set(ADDITIONS))
        inodes = {record.header.ino for record in before.members + (before.trailer,)}
        properties = []
        for record in after.members[20:]:
            self.assertEqual(record.magic, before.trailer.magic)
            self.assertEqual(record.header.mode, stat.S_IFREG | 0o644)
            self.assertEqual((record.header.uid, record.header.gid,
                              record.header.nlink, record.header.mtime), (0, 0, 1, 0))
            self.assertEqual((record.header.devmajor, record.header.devminor,
                              record.header.rdevmajor, record.header.rdevminor), (0, 0, 0, 0))
            self.assertNotIn(record.header.ino, inodes)
            inodes.add(record.header.ino)
            name_end = record.offset + 110 + record.header.namesize
            data_end = record.data_offset + record.header.filesize
            self.assertEqual(result[name_end:record.data_offset],
                             b"\0" * (record.data_offset - name_end))
            self.assertEqual(result[data_end:record.end], b"\0" * (record.end - data_end))
            if record.name.endswith("force_debuggable"):
                self.assertEqual(record.data, b"")
            else:
                self.assertIn(b"TEMPORARY liuqin bring-up", record.data)
                self.assertIn(b"verified by normal boot", record.data)
                props = dict(line.split(b"=", 1) for line in record.data.splitlines()
                             if line and not line.startswith(b"#"))
                self.assertEqual(props, PROPERTIES)
                self.assertNotIn(b"ro.secure=0", record.data)
                self.assertNotIn(b"encryption is disabled", record.data.lower())
                self.assertTrue(record.data.endswith(b"\n"))
                properties.append(record.data)
        self.assertEqual(properties[0], properties[1])
        # Independently check record boundaries, fields and checksums in bytes.
        offset = 0
        for record in after.members + (after.trailer,):
            self.assertEqual(record.offset, offset)
            self.assertEqual(offset % 4, 0)
            fields = [int(result[offset + 6 + 8 * index:offset + 14 + 8 * index], 16)
                      for index in range(13)]
            name_end = offset + 110 + fields[11]
            self.assertEqual(result[name_end - 1], 0)
            start = (name_end + 3) & ~3
            end = start + fields[6]
            next_offset = (end + 3) & ~3
            self.assertEqual(record.data_offset, start)
            self.assertEqual(record.end, next_offset)
            self.assertEqual(result[start:end], record.data)
            checksum = sum(result[start:end]) & 0xffffffff
            self.assertEqual(fields[12], checksum if record.magic == b"070702" else 0)
            self.assertEqual(next_offset % 4, 0)
            offset = next_offset
        self.assertEqual(after.trailer.name, "TRAILER!!!")
        self.assertEqual(after.trailer.header.filesize, 0)
        self.assertFalse(any(result[offset:]))
        editor.verify_only_debug_entries_added(original, result)

    def test_exact_four_additions_and_every_original_byte_retained(self):
        original = newc()
        result = editor.build_debug_ramdisk(original)
        self.assert_valid_edit(original, result)
        self.assertEqual({record.path: record.data for record in editor.read_newc(result).members}
                         ["init"], INIT)

    def test_crc_archive_and_generated_checksums(self):
        original = newc(magic=b"070702")
        self.assert_valid_edit(original, editor.build_debug_ramdisk(original))

    def test_mixed_original_newc_and_crc_records_retained(self):
        entries = standard_entries()
        entries[10]["magic"] = b"070702"
        entries[-1]["magic"] = b"070702"
        original = newc(entries)
        self.assert_valid_edit(original, editor.build_debug_ramdisk(original))

    def test_safe_dot_prefix_is_retained_without_duplicate_aliases(self):
        entries = standard_entries()
        for item in entries:
            item["name"] = "./" + item["name"]
        original = newc(entries)
        self.assert_valid_edit(original, editor.build_debug_ramdisk(original))

    def test_hardlinked_original_records_and_inode_identity_retained(self):
        for data_on_init in (False, True):
            with self.subTest(data_on_init=data_on_init):
                entries = standard_entries()
                for item in (entries[10], entries[-1]):
                    item.update(ino=1, nlink=2, devmajor=7, devminor=11)
                entries[10]["data"] = INIT if data_on_init else b""
                entries[-1]["data"] = b"" if data_on_init else INIT
                original = newc(entries, magic=b"070702")
                result = editor.build_debug_ramdisk(original)
                self.assert_valid_edit(original, result)
                members = {record.path: record for record in editor.read_newc(result).members}
                self.assertEqual(members["init"].header.ino,
                                 members["system/etc/ramdisk/build.prop"].header.ino)
                self.assertTrue(all(record.header.ino != 1
                                    for record in editor.read_newc(result).members[20:]))

    def test_maximum_original_inode_does_not_overflow_new_inode(self):
        entries = standard_entries()
        entries[10]["ino"] = 0xffffffff
        original = newc(entries)
        self.assert_valid_edit(original, editor.build_debug_ramdisk(original))

    def test_raw_file_source_and_metadata_unchanged(self):
        original = newc()
        self.source.write_bytes(original)
        self.source.chmod(0o440)
        os.utime(self.source, ns=(1600000000000000000, 1610000000000000000))
        before = self.source.stat()
        self.assertEqual(editor.add_debug_ramdisk(self.source, self.output), "newc")
        after = self.source.stat()
        self.assertEqual(self.source.read_bytes(), original)
        self.assertEqual((before.st_ino, before.st_mode, before.st_mtime_ns, before.st_ctime_ns),
                         (after.st_ino, after.st_mode, after.st_mtime_ns, after.st_ctime_ns))
        self.assert_valid_edit(original, self.output.read_bytes())
        self.assertEqual({path.name for path in self.directory.iterdir()},
                         {self.source.name, self.output.name})

    def test_gzip_kind_and_source_bytes_preserved(self):
        original = newc(magic=b"070702")
        compressed = gzip.compress(original, mtime=1712345678)
        self.source.write_bytes(compressed)
        self.assertEqual(editor.add_debug_ramdisk(self.source, self.output), "gzip")
        result = self.output.read_bytes()
        self.assertEqual(result[:2], b"\x1f\x8b")
        self.assertEqual(self.source.read_bytes(), compressed)
        decoded, kind = editor.decode_ramdisk(result)
        self.assertEqual(kind, "gzip")
        self.assert_valid_edit(original, decoded)
        self.assertEqual(gzip.decompress(result), decoded)

    @unittest.skipUnless(shutil.which("lz4"), "host lz4 command not available")
    def test_legacy_and_normal_lz4_round_trips(self):
        original = newc(magic=b"070702")
        for kind, magic in (("lz4-legacy", b"\x02\x21\x4c\x18"),
                            ("lz4", b"\x04\x22\x4d\x18")):
            with self.subTest(kind=kind):
                compressed = editor.encode_ramdisk(original, kind)
                self.assertEqual(compressed[:4], magic)
                self.source.write_bytes(compressed)
                self.assertEqual(editor.add_debug_ramdisk(self.source, self.output), kind)
                self.assertEqual(self.source.read_bytes(), compressed)
                result = self.output.read_bytes()
                self.assertEqual(result[:4], magic)
                decoded, output_kind = editor.decode_ramdisk(result)
                self.assertEqual(output_kind, kind)
                independent = subprocess.run(["lz4", "-d", "-c", "-q"], input=result,
                                             capture_output=True, check=True).stdout
                self.assertEqual(independent, decoded)
                self.assert_valid_edit(original, decoded)

    @unittest.skipUnless(shutil.which("lz4"), "host lz4 command not available")
    def test_lz4_optional_header_and_block_checksums(self):
        original = newc()
        self.source.write_bytes(original)
        compressed = subprocess.run(["lz4", "-z", "-c", "-q", "-BX", "-BD",
                                     "--content-size", str(self.source)],
                                    capture_output=True, check=True).stdout
        self.assertTrue(compressed[4] & 8)
        self.assertTrue(compressed[4] & 16)
        self.source.write_bytes(compressed)
        self.assertEqual(editor.add_debug_ramdisk(self.source, self.output), "lz4")
        self.assert_valid_edit(original, editor.decode_ramdisk(self.output.read_bytes())[0])
        self.output.unlink()
        header_end = 7 + 8 + (4 if compressed[4] & 1 else 0)
        block_size = int.from_bytes(compressed[header_end:header_end + 4], "little")
        checksum_at = header_end + 4 + (block_size & 0x7fffffff)
        bad = bytearray(compressed)
        bad[checksum_at] ^= 1
        self.assert_rejected(bytes(bad))

    @unittest.skipUnless(shutil.which("cpio"), "host cpio command not available")
    def test_newc_interoperability_without_extracting(self):
        for magic in (b"070701", b"070702"):
            with self.subTest(magic=magic):
                result = editor.build_debug_ramdisk(newc(magic=magic, opaque_alignment=False))
                listing = subprocess.run(["cpio", "-it", "--quiet"], input=result,
                                         capture_output=True, check=True).stdout.decode().splitlines()
                self.assertEqual(listing, [record.name for record in editor.read_newc(result).members])

    def test_duplicate_and_normalized_duplicate_paths_rejected(self):
        for name in ("init", "./init", "first_stage_ramdisk", "./first_stage_ramdisk"):
            with self.subTest(name=name):
                self.assert_rejected(newc([*standard_entries(), entry(name)]))

    def test_unsafe_paths_rejected_without_output(self):
        for name in ("../escape", "/init", "first_stage_ramdisk/../../escape",
                     "first_stage_ramdisk/../adb_debug.prop", "./../escape", "././init",
                     "first_stage_ramdisk//file", "first_stage_ramdisk/./file",
                     "first_stage_ramdisk/", "./", ".", "", "init\\alias", "bad\nname"):
            with self.subTest(name=name):
                self.assert_rejected(newc([*standard_entries(), entry(name)]))

    def test_unfamiliar_generic_boot_paths_rejected(self):
        for name in ("recovery", "orangefox/init.rc", "init.rc", "fstab.qcom",
                     "avb/key", "system/etc/ramdisk/other.prop", "INIT"):
            with self.subTest(name=name):
                self.assert_rejected(newc([*standard_entries(), entry(name)]))

    def test_existing_debug_entries_and_descendant_conflicts_rejected(self):
        names = (*ADDITIONS, *(name + "/child" for name in ADDITIONS),
                 "debug_ramdisk/adb_debug.prop",
                 "first_stage_ramdisk/debug_ramdisk/force_debuggable", "./adb_debug.prop")
        for name in names:
            with self.subTest(name=name):
                self.assert_rejected(newc([*standard_entries(), entry(name)]))

    def test_existing_debug_directory_and_symlink_conflicts_rejected(self):
        for mode, content in ((stat.S_IFDIR | 0o755, b""),
                              (stat.S_IFLNK | 0o777, b"/outside")):
            with self.subTest(mode=mode):
                self.assert_rejected(newc([*standard_entries(),
                                          entry("force_debuggable", mode, content)]))

    def test_symlink_and_non_directory_insertion_parents_rejected(self):
        for mode, content in ((stat.S_IFLNK | 0o777, b"/outside"),
                              (stat.S_IFREG | 0o644, b"file")):
            with self.subTest(mode=mode):
                entries = standard_entries()
                entries[2].update(mode=mode, data=content)
                self.assert_rejected(newc(entries))

    def test_missing_expected_paths_and_insertion_parent_rejected(self):
        for path in ("first_stage_ramdisk", "init", "system/etc/ramdisk/build.prop", "dev"):
            with self.subTest(path=path):
                self.assert_rejected(newc([item for item in standard_entries()
                                          if item["name"] != path]))

    def test_unfamiliar_original_types_and_invalid_directory_data_rejected(self):
        for path, mode, content in (("init", stat.S_IFLNK | 0o777, b"system/bin/init"),
                                    ("dev", stat.S_IFCHR | 0o600, b""),
                                    ("dev", stat.S_IFDIR | 0o755, b"payload")):
            with self.subTest(path=path, mode=mode):
                entries = standard_entries()
                next(item for item in entries if item["name"] == path).update(mode=mode, data=content)
                self.assert_rejected(newc(entries))

    def test_zero_member_link_count_rejected(self):
        self.assert_rejected(change_field(newc(), 0, 4, 0))

    def test_repeated_edit_is_refused(self):
        self.assert_rejected(editor.build_debug_ramdisk(newc()))

    def test_truncated_archive_headers_names_data_and_alignment_rejected(self):
        data = newc()
        archive = editor.read_newc(data)
        init = next(record for record in archive.members if record.path == "init")
        sizes = (0, 1, 5, 6, 109, 110, 111, archive.members[1].data_offset - 1,
                 init.data_offset - 1, init.data_offset, init.data_offset + len(init.data) - 1,
                 init.end - 1, archive.trailer.offset, archive.trailer.offset + 109,
                 archive.trailer.end - 1)
        for size in sizes:
            with self.subTest(size=size):
                self.assert_rejected(data[:size])

    def test_bad_magic_and_non_hex_headers_rejected(self):
        data = newc()
        for replacement in (b"070703", b"07070x", b"\0" * 6):
            with self.subTest(replacement=replacement):
                self.assert_rejected(replacement + data[6:])
        for field in (b"000000+1", b" 0000001", b"0000000g", b"-0000001"):
            with self.subTest(field=field):
                self.assert_rejected(data[:6] + field + data[14:])

    def test_invalid_filename_sizes_terminator_and_embedded_nul_rejected(self):
        data = newc()
        for size in (0, 1, 0xffffffff):
            with self.subTest(size=size):
                self.assert_rejected(change_field(data, 0, 11, size))
        for offset, value in ((110, 0), (110, 0xff), (110 + len("debug_ramdisk"), ord("x"))):
            with self.subTest(offset=offset, value=value):
                bad = bytearray(data)
                bad[offset] = value
                self.assert_rejected(bytes(bad))

    def test_invalid_file_sizes_and_missing_trailer_rejected(self):
        data = newc()
        archive = editor.read_newc(data)
        init = next(record for record in archive.members if record.path == "init")
        self.assert_rejected(change_field(data, init.offset, 6, 0xffffffff))
        self.assert_rejected(data[:archive.trailer.offset])

    def test_crc_mismatches_and_nonzero_newc_checksum_rejected(self):
        self.assert_rejected(change_field(newc(), 0, 12, 1))
        data = newc(magic=b"070702")
        init = next(record for record in editor.read_newc(data).members if record.path == "init")
        self.assert_rejected(change_field(data, init.offset, 12, 0))
        bad = bytearray(data)
        bad[init.data_offset + 1] ^= 1
        self.assert_rejected(bytes(bad))

    def test_trailer_data_and_nonzero_extra_archive_payload_rejected(self):
        self.assert_rejected(newc(trailer_data=b"bad"))
        for extra in (b"x", b"\0" * 100 + b"x", newc()):
            with self.subTest(extra_size=len(extra)):
                self.assert_rejected(newc() + extra)

    def test_arbitrary_zero_only_trailer_padding_retained(self):
        for padding in (b"", b"\0", b"\0" * 513):
            with self.subTest(padding_size=len(padding)):
                original = newc(padding=padding)
                self.assert_valid_edit(original, editor.build_debug_ramdisk(original))

    def test_invalid_and_damaged_gzip_streams_rejected(self):
        data = gzip.compress(newc())
        bad_crc = bytearray(data)
        bad_crc[-8] ^= 1
        for damaged in (data[:2], data[:-1], bytes(bad_crc), data + b"junk",
                        gzip.compress(newc() + b"extra"), gzip.compress(b"not newc")):
            with self.subTest(size=len(damaged)):
                self.assert_rejected(damaged)

    def test_gzip_concatenated_stream_nonzero_archive_payload_rejected(self):
        self.assert_rejected(gzip.compress(newc()) + gzip.compress(newc()))

    @unittest.skipUnless(shutil.which("lz4"), "host lz4 command not available")
    def test_lz4_truncation_corruption_and_compressed_suffix_rejected(self):
        for kind in ("lz4-legacy", "lz4"):
            data = editor.encode_ramdisk(newc(), kind)
            bad = bytearray(data)
            bad[8 if kind == "lz4-legacy" else 6] ^= 0xff
            for damaged in (data[:4], data[:6], data[:-1], bytes(bad),
                            data + b"junk", data + b"\0" * 4,
                            editor.encode_ramdisk(newc() + b"extra", kind)):
                with self.subTest(kind=kind, size=len(damaged)):
                    self.assert_rejected(damaged)
        data = editor.encode_ramdisk(newc(), "lz4")
        self.assertTrue(data[4] & 4)
        bad = bytearray(data)
        bad[-1] ^= 1
        self.assert_rejected(bytes(bad))

    @unittest.skipUnless(shutil.which("lz4"), "host lz4 command not available")
    def test_lz4_concatenated_stream_nonzero_archive_payload_rejected(self):
        for kind in ("lz4-legacy", "lz4"):
            with self.subTest(kind=kind):
                data = editor.encode_ramdisk(newc(), kind)
                self.assert_rejected(data + data)

    def test_invalid_lz4_descriptors_and_block_lengths_rejected(self):
        for data in (b"\x02\x21\x4c\x18" + b"\0" * 4,
                     b"\x02\x21\x4c\x18" + b"\xff" * 4,
                     b"\x04\x22\x4d\x18" + bytes([0, 0x70, 0]),
                     b"\x04\x22\x4d\x18" + bytes([0x42, 0x70, 0]),
                     b"\x04\x22\x4d\x18" + bytes([0x40, 0x30, 0]),
                     b"\x04\x22\x4d\x18" + bytes([0x40, 0x71, 0])):
            with self.subTest(data=data):
                self.assert_rejected(data)

    def test_missing_lz4_command_is_an_error_not_an_install_attempt(self):
        minimal_legacy = b"\x02\x21\x4c\x18\x01\0\0\0\0"
        with mock.patch.object(editor.subprocess, "run", side_effect=FileNotFoundError("lz4")):
            self.assert_rejected(minimal_legacy)

    def test_unsupported_input_compression_and_output_kind_rejected(self):
        self.assert_rejected(b"unsupported")
        with self.assertRaises(ValueError):
            editor.encode_ramdisk(newc(), "xz")

    def test_same_input_output_path_and_aliases_rejected(self):
        data = newc()
        self.source.write_bytes(data)
        for destination in (self.source, self.directory / "." / self.source.name):
            with self.subTest(destination=destination), self.assertRaises(ValueError):
                editor.add_debug_ramdisk(self.source, destination)
            self.assertEqual(self.source.read_bytes(), data)
        self.output.symlink_to(self.source)
        with self.assertRaises(ValueError):
            editor.add_debug_ramdisk(self.source, self.output)
        self.assertTrue(self.output.is_symlink())
        self.output.unlink()
        os.link(self.source, self.output)
        with self.assertRaises(ValueError):
            editor.add_debug_ramdisk(self.source, self.output)
        self.assertEqual(self.output.stat().st_ino, self.source.stat().st_ino)
        self.assertEqual(self.source.read_bytes(), data)

    def test_other_output_symlink_is_not_replaced(self):
        self.source.write_bytes(newc())
        unrelated = self.directory / "unrelated"
        unrelated.write_bytes(b"user data")
        self.output.symlink_to(unrelated)
        with self.assertRaises(ValueError):
            editor.add_debug_ramdisk(self.source, self.output)
        self.assertTrue(self.output.is_symlink())
        self.assertEqual(unrelated.read_bytes(), b"user data")

    def test_input_and_output_must_be_ordinary_host_files(self):
        for source in (self.directory / "missing", self.directory):
            with self.subTest(source=source), self.assertRaises(ValueError):
                editor.add_debug_ramdisk(source, self.output)
            self.assertFalse(self.output.exists())
        original = newc()
        self.source.write_bytes(original)
        self.output.mkdir()
        with self.assertRaises(ValueError):
            editor.add_debug_ramdisk(self.source, self.output)
        self.assertTrue(self.output.is_dir())
        self.assertEqual(list(self.output.iterdir()), [])
        self.assertEqual(self.source.read_bytes(), original)

    def test_existing_output_retained_on_validation_failure(self):
        self.source.write_bytes(newc()[:-300])
        self.output.write_bytes(b"previous user output")
        before = self.source.read_bytes()
        with self.assertRaises(ValueError):
            editor.add_debug_ramdisk(self.source, self.output)
        self.assertEqual(self.source.read_bytes(), before)
        self.assertEqual(self.output.read_bytes(), b"previous user output")

    def test_existing_output_replaced_atomically_after_validation(self):
        original = newc()
        self.source.write_bytes(original)
        self.output.write_bytes(b"previous output")
        old_inode = self.output.stat().st_ino
        real_replace = os.replace

        def observe_replace(staging, destination):
            self.assertEqual(self.output.read_bytes(), b"previous output")
            self.assertEqual(Path(staging).parent, self.output.parent)
            self.assert_valid_edit(original, Path(staging).read_bytes())
            return real_replace(staging, destination)

        with mock.patch.object(editor.os, "replace", side_effect=observe_replace) as replace:
            editor.add_debug_ramdisk(self.source, self.output)
        replace.assert_called_once()
        self.assertNotEqual(self.output.stat().st_ino, old_inode)
        self.assert_valid_edit(original, self.output.read_bytes())

    def test_compression_round_trip_failure_does_not_publish(self):
        self.source.write_bytes(gzip.compress(newc()))
        before = self.source.read_bytes()
        with mock.patch.object(editor, "encode_ramdisk", return_value=gzip.compress(newc())):
            with self.assertRaisesRegex(ValueError, "round trip"):
                editor.add_debug_ramdisk(self.source, self.output)
        self.assertEqual(self.source.read_bytes(), before)
        self.assertFalse(self.output.exists())

    def test_failed_atomic_publish_removes_only_own_staging_file(self):
        self.source.write_bytes(newc())
        self.output.write_bytes(b"previous user output")
        with mock.patch.object(editor.os, "replace", side_effect=OSError("publish failed")):
            with self.assertRaises(OSError):
                editor.add_debug_ramdisk(self.source, self.output)
        self.assertEqual(self.output.read_bytes(), b"previous user output")
        self.assertEqual({path.name for path in self.directory.iterdir()},
                         {self.source.name, self.output.name})

    def test_staged_byte_corruption_is_rejected_before_publication(self):
        original = newc()
        self.source.write_bytes(original)
        self.output.write_bytes(b"previous user output")
        real_fsync = os.fsync

        def corrupt_staging(fd):
            real_fsync(fd)
            os.pwrite(fd, b"corrupt", 0)

        with mock.patch.object(editor.os, "fsync", side_effect=corrupt_staging):
            with self.assertRaisesRegex(ValueError, "staged ramdisk"):
                editor.add_debug_ramdisk(self.source, self.output)
        self.assertEqual(self.source.read_bytes(), original)
        self.assertEqual(self.output.read_bytes(), b"previous user output")
        self.assertEqual({path.name for path in self.directory.iterdir()},
                         {self.source.name, self.output.name})

    def test_detected_external_source_change_prevents_publication(self):
        original = newc()
        self.source.write_bytes(original)
        real_read_bytes = Path.read_bytes
        source_reads = 0

        def simulate_external_change(path):
            nonlocal source_reads
            data = real_read_bytes(path)
            if path == self.source:
                source_reads += 1
                if source_reads > 1:
                    return data + b"simulated external change"
            return data

        with mock.patch.object(editor.Path, "read_bytes", simulate_external_change):
            with self.assertRaisesRegex(ValueError, "input ramdisk changed"):
                editor.add_debug_ramdisk(self.source, self.output)
        self.assertEqual(self.source.read_bytes(), original)
        self.assertFalse(self.output.exists())
        self.assertEqual({path.name for path in self.directory.iterdir()},
                         {self.source.name})

    def test_verifier_detects_original_and_added_record_changes(self):
        original = newc()
        edited = editor.build_debug_ramdisk(original)
        archive = editor.read_newc(edited)
        init = next(record for record in archive.members if record.path == "init")
        variants = [change_field(edited, init.offset, 2, 0),
                    change_field(edited, archive.members[20].offset, 1, stat.S_IFREG | 0o600),
                    change_field(edited, archive.members[20].offset, 0, init.header.ino),
                    edited + b"\0"]
        changed_init = bytearray(edited)
        changed_init[init.data_offset] ^= 1
        variants.append(bytes(changed_init))
        for variant in variants:
            with self.subTest(size=len(variant)), self.assertRaises(ValueError):
                editor.verify_only_debug_entries_added(original, variant)

    def test_cli_failure_has_no_output_and_no_traceback(self):
        self.source.write_bytes(b"not a ramdisk")
        result = subprocess.run([sys.executable, str(KERNEL / "tools/liuqin/add_debug_ramdisk.py"),
                                 str(self.source), str(self.output)], capture_output=True,
                                text=True, check=False)
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("cannot add temporary debug ramdisk", result.stderr)
        self.assertNotIn("Traceback", result.stderr)
        self.assertFalse(self.output.exists())

    def test_cli_success_reports_unverified_runtime_support(self):
        original = newc()
        self.source.write_bytes(original)
        result = subprocess.run([sys.executable, str(KERNEL / "tools/liuqin/add_debug_ramdisk.py"),
                                 str(self.source), str(self.output)], capture_output=True,
                                text=True, check=True)
        self.assertIn("four temporary debug records", result.stdout)
        self.assertIn("unverified until normal Android boot", result.stdout)
        self.assert_valid_edit(original, self.output.read_bytes())

    def test_actual_original_twenty_member_generic_boot_ramdisk(self):
        source = KERNEL / "out/pack-simpledrm-xbgr-20261119/boot/ramdisk"
        if not source.is_file():
            stock_boot = KERNEL.parent / "incoming/liuqin/boot.img"
            if not stock_boot.is_file():
                self.skipTest("local original generic boot ramdisk reference not available")
            from unpack_bootimg import unpack_bootimg
            unpacked = self.directory / "original-unpack"
            unpacked.mkdir()
            info = unpack_bootimg(str(stock_boot), str(unpacked))
            self.assertEqual(info.boot_magic, "ANDROID!")
            source = unpacked / "ramdisk"
        original_file = source.read_bytes()
        original, kind = editor.decode_ramdisk(original_file)
        archive = editor.read_newc(original)
        self.assertEqual(len(archive.members), 20)
        members = {record.path: record for record in archive.members}
        self.assertEqual(members["init"].header.filesize, 2523864)
        self.assertIn(b"persist.sys.usb.config=none", members["system/etc/ramdisk/build.prop"].data)
        before = source.stat()
        self.assertEqual(editor.add_debug_ramdisk(source, self.output), kind)
        self.assertEqual(source.read_bytes(), original_file)
        self.assertEqual(source.stat().st_mtime_ns, before.st_mtime_ns)
        self.assert_valid_edit(original, editor.decode_ramdisk(self.output.read_bytes())[0])


if __name__ == "__main__":
    unittest.main()
