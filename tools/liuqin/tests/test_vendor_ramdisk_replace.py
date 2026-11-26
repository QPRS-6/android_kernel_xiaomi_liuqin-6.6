#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-only
"""Synthetic single-fragment image preservation tests; no device or target code."""
from pathlib import Path
import struct
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from replace_vendor_ramdisk import replace_vendor_ramdisk


def image_fixture():
    header = bytearray(4096)
    header[:8] = b"VNDRBOOT"
    struct.pack_into("<II", header, 8, 4, 4096)
    struct.pack_into("<I", header, 24, 13)
    struct.pack_into("<II", header, 2096, 2128, 19)
    struct.pack_into("<4I", header, 2112, 108, 1, 108, 17)
    header[28:47] = b"console=ttyGS0\0test"
    table = bytearray(4096)
    struct.pack_into("<III", table, 0, 13, 0, 1)
    table[12:15] = b"abc"
    return (bytes(header) + b"R" * 13 + b"\0" * (4096 - 13) +
            b"D" * 19 + b"\0" * (4096 - 19) + bytes(table) +
            b"B" * 17 + b"\0" * (4096 - 17))


class VendorRamdiskReplacementTests(unittest.TestCase):
    def test_identical_payload_reconstructs_original_bytes(self):
        original = image_fixture()
        self.assertEqual(replace_vendor_ramdisk(original, b"R" * 13), original)

    def test_only_sizes_and_ramdisk_change_across_alignment_boundary(self):
        original = image_fixture()
        payload = b"N" * 8193
        result = replace_vendor_ramdisk(original, payload)
        self.assertEqual(struct.unpack_from("<I", result, 24)[0], len(payload))
        self.assertEqual(result[4096:4096 + len(payload)], payload)
        before, after = bytearray(original[:4096]), bytearray(result[:4096])
        struct.pack_into("<I", before, 24, 0)
        struct.pack_into("<I", after, 24, 0)
        self.assertEqual(before, after)
        new_dtb = 4096 + 12288
        self.assertEqual(result[new_dtb:new_dtb + 4096], original[8192:12288])
        before, after = bytearray(original[12288:16384]), bytearray(result[new_dtb + 4096:new_dtb + 8192])
        struct.pack_into("<I", before, 0, 0)
        struct.pack_into("<I", after, 0, 0)
        self.assertEqual(before, after)
        self.assertEqual(result[new_dtb + 8192:], original[16384:])

    def test_recovery_fragment_or_offset_mismatch_is_refused(self):
        for offset, value in ((12296, 2), (12292, 1), (12288, 12)):
            image = bytearray(image_fixture())
            struct.pack_into("<I", image, offset, value)
            with self.subTest(offset=offset), self.assertRaises(ValueError):
                replace_vendor_ramdisk(bytes(image), b"replacement")

    def test_nonzero_padding_is_not_discarded(self):
        for offset in (2128, 4109, 8211, 12396, 16401):
            image = bytearray(image_fixture())
            image[offset] = 1
            with self.subTest(offset=offset), self.assertRaises(ValueError):
                replace_vendor_ramdisk(bytes(image), b"replacement")

    def test_empty_payload_extra_footer_and_truncated_image_are_refused(self):
        for image, payload in ((image_fixture(), b""), (image_fixture() + b"footer", b"ramdisk"),
                               (image_fixture()[:-1], b"ramdisk")):
            with self.subTest(bytes=len(image)), self.assertRaises(ValueError):
                replace_vendor_ramdisk(image, payload)

    def test_header_and_table_variants_are_not_guessed(self):
        for offset, value in ((8, 3), (12, 8192), (2096, 2127), (2112, 107), (2116, 2), (2120, 109)):
            image = bytearray(image_fixture())
            struct.pack_into("<I", image, offset, value)
            with self.subTest(offset=offset), self.assertRaises(ValueError):
                replace_vendor_ramdisk(bytes(image), b"ramdisk")


if __name__ == "__main__":
    unittest.main()
