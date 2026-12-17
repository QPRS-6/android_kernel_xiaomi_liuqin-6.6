#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0
"""Reproduce the release platform DTB carrier from stock OS3.0.7.0 images.

The 14-member platform DTB carrier shipped in vendor_boot is not taken from
our 6.6 source DTS build.  It starts from the stock OS3.0.7.0.VMYCNXM carrier
and applies only the two board fixes required by the 6.6 port:

  * provider-relative shared camera GPIO binding on the three Cape members,
  * Waipio ICC bindings on the two EVA bus children of those members.

The stock input, intermediate and final hashes are pinned so a clean build
cannot silently fall back to a stale pre-patched DTB or mix OS4 firmware.
"""
import argparse
import hashlib
from pathlib import Path
import struct
import sys

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "tools/liuqin"))

from add_camera_gpio_binding import add_single_camera_gpio_binding, dtb_members  # noqa: E402
from add_eva_interconnects import add_eva_interconnects  # noqa: E402
from add_simplefb import select_overlay, tree_snapshot  # noqa: E402

STOCK_VENDOR_BOOT_SHA = "752b75972f50a71b58ea0da2f227525f4eb16982fba1ea60449c5f63a8bc1b40"
STOCK_DTBO_SHA = "21376daf2630560a1b791b639703b4c9614b19ead265a3ab2e6866858dd5e2c0"
STOCK_DTB_SHA = "285dcdb063268666e55ec7cdb608ce7341ca0ce0a71cd8814ad619d32978ef63"
STOCK_DTB_BYTES = 6443739
CAMERA_DTB_SHA = "95b0c4d391c464467f5dc5f79621eb36e1b476ec333084d47acce203a3ac00fa"
CAMERA_DTB_BYTES = 6443994
RELEASE_DTB_SHA = "ce0b99d0a588e4505a6f0185b5dcc49275600059dbc68a472441b15670c82419"
RELEASE_DTB_BYTES = 6444162
CAPES = {b"qcom,cape-v2\0", b"qcom,cape\0", b"qcom,capep\0"}


def sha256(data):
    return hashlib.sha256(data).hexdigest()


def align(value, page):
    return (value + page - 1) // page * page


def vendor_boot_dtb(image):
    """Return the platform DTB carrier from a vendor_boot v4 image."""
    if len(image) < 4096 or image[:8] != b"VNDRBOOT":
        raise ValueError("stock vendor_boot image has no VNDRBOOT header")
    version, page = struct.unpack_from("<II", image, 8)
    if version != 4 or page == 0 or page & (page - 1):
        raise ValueError(f"unsupported vendor_boot version/page: {version}/{page}")
    ramdisk_size = struct.unpack_from("<I", image, 24)[0]
    header_size, dtb_size = struct.unpack_from("<II", image, 2096)
    if header_size < 2128 or dtb_size == 0:
        raise ValueError("malformed vendor_boot v4 header")
    table_size, count, stride, config_size = struct.unpack_from("<4I", image, 2112)
    if (table_size, count, stride) != (108, 1, 108):
        raise ValueError("unexpected vendor_boot ramdisk table layout")
    ramdisk_off = align(header_size, page)
    dtb_off = ramdisk_off + align(ramdisk_size, page)
    table_off = dtb_off + align(dtb_size, page)
    config_off = table_off + align(table_size, page)
    end = config_off + align(config_size, page)
    if end > len(image):
        raise ValueError("truncated vendor_boot image")
    if struct.unpack_from("<III", image, table_off) != (ramdisk_size, 0, 1):
        raise ValueError("unexpected PLATFORM vendor ramdisk table entry")
    return image[dtb_off:dtb_off + dtb_size]


def rebuild(stock_dtb, dtbo, *, allow_prepared=False):
    stock_sha = sha256(stock_dtb)
    if allow_prepared and stock_sha == RELEASE_DTB_SHA and len(stock_dtb) == RELEASE_DTB_BYTES:
        return stock_dtb, "prepared"
    if stock_sha != STOCK_DTB_SHA or len(stock_dtb) != STOCK_DTB_BYTES:
        raise ValueError(
            "input DTB is not the stock OS3.0.7.0 carrier: "
            f"{len(stock_dtb)} bytes sha256 {stock_sha}; expected {STOCK_DTB_BYTES} "
            f"bytes sha256 {STOCK_DTB_SHA} (use --allow-prepared only for a prior "
            "release vendor_boot that already carries the release DTB)")

    dtbo_sha = sha256(dtbo)
    if dtbo_sha != STOCK_DTBO_SHA:
        raise ValueError(
            f"stock dtbo hash {dtbo_sha} does not match OS3.0.7.0 {STOCK_DTBO_SHA}")
    index, overlay = select_overlay(dtbo, 0x10)
    if index != 15:
        raise ValueError(f"unexpected liuqin DTBO entry {index}, expected 15")

    rows = dtb_members(stock_dtb)
    if len(rows) != 14:
        raise ValueError(f"stock carrier has {len(rows)} members, expected 14")
    camera_rows = []
    for raw in rows:
        nodes, _ = tree_snapshot(raw)
        if nodes["/"].get("compatible") in CAPES:
            camera_rows.append(add_single_camera_gpio_binding(raw))
        else:
            camera_rows.append(raw)
    camera_carrier = b"".join(camera_rows)
    if len(camera_carrier) != CAMERA_DTB_BYTES or sha256(camera_carrier) != CAMERA_DTB_SHA:
        raise ValueError(
            "camera-binding DTB has unexpected identity: "
            f"{len(camera_carrier)} bytes sha256 {sha256(camera_carrier)}")
    release_carrier = add_eva_interconnects(camera_carrier, None)
    if len(release_carrier) != RELEASE_DTB_BYTES or sha256(release_carrier) != RELEASE_DTB_SHA:
        raise ValueError(
            "reconstructed release DTB has unexpected identity: "
            f"{len(release_carrier)} bytes sha256 {sha256(release_carrier)}")
    return release_carrier, f"{STOCK_DTB_SHA} + camera + EVA => {RELEASE_DTB_SHA}"


def write_atomic(path, data):
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_name(path.name + ".tmp")
    temporary.write_bytes(data)
    temporary.replace(path)


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--stock-vendor-boot", type=Path)
    ap.add_argument("--stock-dtbo", type=Path)
    ap.add_argument("--output", type=Path)
    ap.add_argument("--allow-prepared", action="store_true",
                    help="accept a prior release vendor_boot already carrying the release DTB")
    ap.add_argument("--verify-vendor-boot", type=Path,
                    help="verify an output vendor_boot image carries the release DTB")
    args = ap.parse_args()

    if args.verify_vendor_boot is not None:
        image = args.verify_vendor_boot.read_bytes()
        got = vendor_boot_dtb(image)
        if len(got) != RELEASE_DTB_BYTES or sha256(got) != RELEASE_DTB_SHA:
            raise SystemExit(
                f"{args.verify_vendor_boot}: DTB {len(got)} bytes sha256 {sha256(got)}, "
                f"expected {RELEASE_DTB_BYTES} bytes {RELEASE_DTB_SHA}")
        if args.output is not None and args.output.is_file() and got != args.output.read_bytes():
            raise SystemExit(f"{args.verify_vendor_boot}: DTB differs from {args.output}")
        print(f"{args.verify_vendor_boot}: DTB verified {RELEASE_DTB_BYTES} bytes "
              f"sha256 {RELEASE_DTB_SHA}")
        return

    if args.stock_vendor_boot is None or args.stock_dtbo is None or args.output is None:
        ap.error("--stock-vendor-boot, --stock-dtbo and --output are required")
    vb = args.stock_vendor_boot.read_bytes()
    vb_sha = sha256(vb)
    stock_dtb = vendor_boot_dtb(vb)
    if vb_sha != STOCK_VENDOR_BOOT_SHA:
        if not args.allow_prepared:
            raise SystemExit(
                f"{args.stock_vendor_boot}: vendor_boot sha256 {vb_sha} does not match "
                f"stock OS3.0.7.0 {STOCK_VENDOR_BOOT_SHA}")
    dtbo = args.stock_dtbo.read_bytes()
    try:
        carrier, detail = rebuild(stock_dtb, dtbo, allow_prepared=args.allow_prepared)
    except ValueError as exc:
        raise SystemExit(f"cannot reproduce platform DTB: {exc}") from exc
    write_atomic(args.output, carrier)
    print(f"{args.output}: {len(carrier)} bytes sha256 {sha256(carrier)} ({detail})")


if __name__ == "__main__":
    main()
