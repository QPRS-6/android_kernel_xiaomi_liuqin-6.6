#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-only
"""Replace only an explicitly checked camera-binding platform DTB carrier."""
import struct

from add_camera_gpio_binding import verify_camera_carrier
from audit_boot_chain import aligned, slice_checked


def replace_vendor_camera_dtb(image, dtb, overlay):
    if len(image) < 4096 or image[:8] != b"VNDRBOOT":
        raise ValueError("vendor_boot v4 required")
    version, page = struct.unpack_from("<II", image, 8)
    header, old_dtb_size = struct.unpack_from("<II", image, 2096)
    table_size, count, stride, config_size = struct.unpack_from("<4I", image, 2112)
    ramdisk_size = struct.unpack_from("<I", image, 24)[0]
    if (version, page, header, table_size, count, stride) != (4, 4096, 2128, 108, 1, 108):
        raise ValueError("single PLATFORM vendor v4 layout required")
    if not ramdisk_size or not old_dtb_size or not dtb or len(dtb) > 0xffffffff:
        raise ValueError("invalid fixed carrier size")
    rs = aligned(header, page)
    ds = rs + aligned(ramdisk_size, page)
    ts = ds + aligned(old_dtb_size, page)
    cs = ts + aligned(table_size, page)
    end = cs + aligned(config_size, page)
    if len(image) != end:
        raise ValueError("extra footer or truncated vendor image")
    old_dtb = slice_checked(image, ds, old_dtb_size)
    if struct.unpack_from("<III", image, ts) != (ramdisk_size, 0, 1):
        raise ValueError("invalid PLATFORM entry")
    for offset, length in ((header, rs-header), (rs+ramdisk_size, ds-rs-ramdisk_size),
                           (ds+old_dtb_size, ts-ds-old_dtb_size), (ts+table_size, cs-ts-table_size),
                           (cs+config_size, end-cs-config_size)):
        if any(slice_checked(image, offset, length)):
            raise ValueError("nonzero padding must not be discarded")
    verify_camera_carrier(old_dtb, dtb, overlay)
    prefix = bytearray(image[:ds])
    struct.pack_into("<I", prefix, 2100, len(dtb))
    result = bytes(prefix) + dtb + b"\0" * (-len(dtb) % page) + image[ts:end]
    if len(result) > 0x6000000:
        raise ValueError("candidate exceeds vendor_boot_a")
    return result
