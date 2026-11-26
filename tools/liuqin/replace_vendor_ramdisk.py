#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-only
"""Replace one verified v4 platform vendor ramdisk, retaining all other bytes.

Host-only image reconstruction. Accept the liuqin single PLATFORM fragment,
fixed v4 layout and zero padding; no recovery/DLKM merge, DTB/bootconfig/cmdline
edit, device operation, or in-place overwrite is allowed.
"""
import argparse
from pathlib import Path
import struct

from audit_boot_chain import MAX_IMAGE_BYTES, ordinary_input, aligned, slice_checked


def replace_vendor_ramdisk(image, ramdisk):
    if len(image) < 2128 or image[:8] != b"VNDRBOOT":
        raise ValueError("expected vendor_boot v4 image")
    version, page = struct.unpack_from("<II", image, 8)
    header_size, dtb_size = struct.unpack_from("<II", image, 2096)
    table_size, count, entry_size, config_size = struct.unpack_from("<4I", image, 2112)
    old_size = struct.unpack_from("<I", image, 24)[0]
    if (version, page, header_size, table_size, count, entry_size) != (4, 4096, 2128, 108, 1, 108):
        raise ValueError("requires single liuqin v4 PLATFORM fragment")
    if not ramdisk or len(ramdisk) > 0xffffffff or not old_size or not dtb_size:
        raise ValueError("invalid ramdisk or DTB size")
    start = aligned(header_size, page)
    dtb_start = start + aligned(old_size, page)
    table_start = dtb_start + aligned(dtb_size, page)
    config_start = table_start + aligned(table_size, page)
    end = config_start + aligned(config_size, page)
    if len(image) != end:
        raise ValueError("unsupported extra data/footer or truncated image")
    slice_checked(image, start, old_size)
    table = slice_checked(image, table_start, table_size)
    if struct.unpack_from("<III", table) != (old_size, 0, 1):
        raise ValueError("requires complete single PLATFORM fragment at offset zero")
    for offset, size in ((header_size, start - header_size),
                         (start + old_size, dtb_start - start - old_size),
                         (dtb_start + dtb_size, table_start - dtb_start - dtb_size),
                         (table_start + table_size, config_start - table_start - table_size),
                         (config_start + config_size, end - config_start - config_size)):
        if any(slice_checked(image, offset, size)):
            raise ValueError("nonzero image padding cannot be silently discarded")
    header = bytearray(image[:start])
    struct.pack_into("<I", header, 24, len(ramdisk))
    new_table = bytearray(image[table_start:config_start])
    struct.pack_into("<I", new_table, 0, len(ramdisk))
    return (bytes(header) + ramdisk + b"\0" * (-len(ramdisk) % page) +
            image[dtb_start:table_start] + bytes(new_table) + image[config_start:end])


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--image", type=Path, required=True)
    parser.add_argument("--ramdisk", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    if args.output.exists() or args.output.is_symlink():
        parser.error("output already exists; never edit the source image in place")
    image = ordinary_input(args.image, MAX_IMAGE_BYTES)
    ramdisk = ordinary_input(args.ramdisk, 96 * 1024 * 1024)
    result = replace_vendor_ramdisk(image, ramdisk)
    with args.output.open("xb") as stream:
        stream.write(result)
    print(f"Host-only vendor ramdisk replacement: {len(result)} bytes; no device operation")


if __name__ == "__main__":
    main()
