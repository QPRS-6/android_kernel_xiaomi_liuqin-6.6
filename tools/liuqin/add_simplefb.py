#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0
"""Describe or repair liuqin's firmware framebuffer without recompiling its DT.

The calibrated native scanout is 1800x2880, 32 bpp, stride 7200, starting at
0xb8000000. The stock overlay reserves 0x2b00000 bytes there, with no no-map.
Never add a second reservation or change its mapping attributes here.

libfdt edits only the allowlisted /chosen properties. All other property bytes,
including phandles, __symbols__, bootargs and memory reservations, are compared.
With --dtbo the real overlay fragments are applied before and after the edit,
not merely checked for label coverage. A host-only copy normalizes the four
known stock multi-path symbol exports (PORTING.md section 10); no device overlay
is rewritten. The resulting splash reservation is mandatory.

    tools/liuqin/add_simplefb.py in.dtb out.dtb --dtbo dtbo.img [--repair]

Requires Python libfdt; --dtbo also requires fdtoverlay. The output remains the
platform DTB, not a premerged tree: ABL still applies the unchanged stock DTBO.
"""
import argparse
import os
from pathlib import Path
import struct
import subprocess
import tempfile

import libfdt

DTBO_MAGIC = 0xD7B7AB1E
FB_ADDR = 0xB8000000
FB_WIDTH = 1800
FB_HEIGHT = 2880
FB_STRIDE = FB_WIDTH * 4
FB_SIZE = FB_STRIDE * FB_HEIGHT
SPLASH_SIZE = 0x2B00000
FB_PATH = f"/chosen/framebuffer@{FB_ADDR:x}"
QUIET = (libfdt.NOTFOUND,)
FB_PROPERTIES = {
    "compatible": b"simple-framebuffer\0",
    "reg": struct.pack(">4I", 0, FB_ADDR, 0, FB_SIZE),
    "width": struct.pack(">I", FB_WIDTH),
    "height": struct.pack(">I", FB_HEIGHT),
    "stride": struct.pack(">I", FB_STRIDE),
    "format": b"a8r8g8b8\0",
}
CHOSEN_PROPERTIES = {
    "#address-cells": struct.pack(">I", 2),
    "#size-cells": struct.pack(">I", 2),
    "ranges": b"",
}
HOST_MULTI_PATH_SYMBOLS = {
    f"cirrus_{kind}_default_{index}": b"\0".join(
        (f"/fragment@{fragment}/__overlay__/cirrus_{kind}_default"
         f"{'/cirrus_irq_default' if kind == 'irq' else ''}_{index}").encode()
        for fragment in (0, 59)) + b"\0"
    for kind in ("reset", "irq") for index in (0, 3)
}


def optional_property(fdt, node, name):
    value = fdt.getprop(node, name, quiet=QUIET)
    return None if isinstance(value, int) else bytes(value)


def tree_snapshot(blob):
    """Include every node/property, even empty nodes, and the FDT reserve map."""
    fdt = libfdt.Fdt(blob)
    nodes = {}

    def visit(node, path):
        properties = {}
        offset = fdt.first_property_offset(node, quiet=QUIET)
        while offset >= 0:
            prop = fdt.get_property_by_offset(offset)
            properties[prop.name] = bytes(prop)
            offset = fdt.next_property_offset(offset, quiet=QUIET)
        nodes[path] = properties
        child = fdt.first_subnode(node, quiet=QUIET)
        while child >= 0:
            visit(child, path.rstrip("/") + "/" + fdt.get_name(child))
            child = fdt.next_subnode(child, quiet=QUIET)

    visit(0, "/")
    reservations = tuple(tuple(fdt.get_mem_rsv(i)) for i in range(fdt.num_mem_rsv()))
    return nodes, reservations


def verify_only_framebuffer_changed(before, after):
    old, old_reservations = tree_snapshot(before)
    new, new_reservations = tree_snapshot(after)
    if old_reservations != new_reservations:
        raise ValueError("FDT memory reserve map changed")
    if set(old) - {FB_PATH} != set(new) - {FB_PATH}:
        raise ValueError("an unrelated DT node changed")
    for path in set(old) | set(new):
        previous = old.get(path, {}).copy()
        current = new.get(path, {}).copy()
        allowed = (CHOSEN_PROPERTIES if path == "/chosen" else
                   FB_PROPERTIES if path == FB_PATH else {})
        for name in allowed:
            previous.pop(name, None)
            current.pop(name, None)
        if previous != current:
            raise ValueError(f"unrelated properties changed in {path}")


def patch_simplefb(blob, repair=False):
    fdt = libfdt.Fdt(blob)
    nodes, _ = tree_snapshot(blob)
    if "/chosen" not in nodes:
        raise ValueError("/chosen not found")
    for name in ("#address-cells", "#size-cells"):
        if nodes["/"].get(name) != struct.pack(">I", 2):
            raise ValueError(f"unsupported root {name}: expected 2 cells")
    for name, desired in CHOSEN_PROPERTIES.items():
        if nodes["/chosen"].get(name) not in (None, desired):
            raise ValueError(f"refusing to replace non-identity /chosen {name}")
    if any(path.startswith("/chosen/") and path != FB_PATH and "reg" in props
           for path, props in nodes.items()):
        raise ValueError("another /chosen child has addresses; cannot change its bus")

    framebuffers = [path for path, props in nodes.items()
                    if b"simple-framebuffer" in props.get("compatible", b"").split(b"\0")]
    if framebuffers:
        if not repair:
            raise ValueError("input already describes a framebuffer; use --repair")
        if framebuffers != [FB_PATH]:
            raise ValueError("unexpected framebuffer location or multiple framebuffers")
        old = nodes[FB_PATH]
        if (old.get("compatible") != FB_PROPERTIES["compatible"] or
                old.get("reg") != FB_PROPERTIES["reg"] or
                old.get("format") != FB_PROPERTIES["format"] or
                "memory-region" in old or
                old.get("status") not in (None, b"okay\0", b"ok\0")):
            raise ValueError("refusing to repair an unfamiliar framebuffer mapping")
    elif repair:
        raise ValueError("--repair requested but the framebuffer is absent")
    elif FB_PATH in nodes:
        raise ValueError("framebuffer path is already occupied by another device")

    fdt.resize(fdt.totalsize() + 4096)
    for name, value in CHOSEN_PROPERTIES.items():
        fdt.setprop(fdt.path_offset("/chosen"), name, value)
    if not framebuffers:
        fdt.add_subnode(fdt.path_offset("/chosen"), FB_PATH.rsplit("/", 1)[1])
    for name, value in FB_PROPERTIES.items():
        fdt.setprop(fdt.path_offset(FB_PATH), name, value)
    fdt.pack()
    result = bytes(fdt.as_bytearray())
    verify_only_framebuffer_changed(blob, result)
    return result


def select_overlay(data, miboard=0x10):
    if len(data) < 32:
        raise ValueError("truncated DTBO header")
    magic, total, header, entry_size, count, entries, _, _ = struct.unpack_from(">8I", data)
    if (magic != DTBO_MAGIC or header < 32 or total > len(data) or
            total < header or entry_size < 32 or entries < header or
            entries + count * entry_size > total):
        raise ValueError("invalid DTBO header or entry table")
    matches = []
    for index in range(count):
        size, offset = struct.unpack_from(">2I", data, entries + index * entry_size)
        if size < 40 or offset < entries + count * entry_size or offset + size > total:
            raise ValueError(f"invalid DTBO entry {index}")
        overlay = data[offset:offset + size]
        fdt = libfdt.Fdt(overlay)
        if fdt.totalsize() > size:
            raise ValueError(f"truncated DTBO entry {index}")
        board = optional_property(fdt, 0, "xiaomi,miboard-id")
        if board is not None and len(board) not in (4, 8):
            raise ValueError(f"invalid miboard cells in DTBO entry {index}")
        # Stock uses (board ID, revision); select only an unambiguous board ID.
        if board is not None and board[:4] == struct.pack(">I", miboard):
            matches.append((index, overlay))
    if len(matches) != 1:
        raise ValueError(f"expected one DTBO entry for miboard {miboard:#x}, got {len(matches)}")
    return matches[0]


def normalize_overlay_for_host(overlay):
    """Work around only the four previously verified stock symbol exports.

    Upstream libfdt rejects multi-string __symbols__ values. These exports are
    metadata for later overlays, not fragment data or phandle fixups. Select
    the first path in a temporary copy for the before/after comparison only.
    """
    nodes, reservations = tree_snapshot(overlay)
    changed = {}
    for name, value in nodes.get("/__symbols__", {}).items():
        if value.count(b"\0") != 1:
            if value != HOST_MULTI_PATH_SYMBOLS.get(name):
                raise ValueError(f"unfamiliar multi-path overlay symbol: {name}")
            changed[name] = value.split(b"\0", 1)[0] + b"\0"
    if not changed:
        return overlay
    fdt = libfdt.Fdt(overlay)
    fdt.resize(fdt.totalsize() + 4096)
    for name, value in changed.items():
        fdt.setprop(fdt.path_offset("/__symbols__"), name, value)
    fdt.pack()
    result = bytes(fdt.as_bytearray())
    new, new_reservations = tree_snapshot(result)
    expected = {path: props.copy() for path, props in nodes.items()}
    expected["/__symbols__"].update(changed)
    if new != expected or reservations != new_reservations:
        raise ValueError("host overlay normalization changed non-symbol data")
    return result


def apply_overlay(base, overlay):
    with tempfile.TemporaryDirectory(prefix="liuqin-simplefb-overlay-") as temp:
        temp = Path(temp)
        (temp / "base.dtb").write_bytes(base)
        (temp / "overlay.dtbo").write_bytes(normalize_overlay_for_host(overlay))
        result = subprocess.run(
            [os.environ.get("FDTOVERLAY", "fdtoverlay"), "-i", str(temp / "base.dtb"),
             "-o", str(temp / "merged.dtb"), str(temp / "overlay.dtbo")],
            capture_output=True, text=True, check=False)
        if result.returncode:
            raise ValueError("stock overlay did not apply: " + result.stderr.strip())
        return (temp / "merged.dtb").read_bytes()


def validate_framebuffer_and_reservation(blob):
    nodes, _ = tree_snapshot(blob)
    for path, properties in (("/chosen", CHOSEN_PROPERTIES), (FB_PATH, FB_PROPERTIES)):
        for name, value in properties.items():
            if nodes.get(path, {}).get(name) != value:
                raise ValueError(f"{path} {name} changed or missing after overlay")

    reserved = nodes.get("/reserved-memory", {})
    if (reserved.get("#address-cells") != struct.pack(">I", 2) or
            reserved.get("#size-cells") != struct.pack(">I", 2) or
            reserved.get("ranges") != b""):
        raise ValueError("unsupported /reserved-memory addressing")
    splash = []
    for path, props in nodes.items():
        if not path.startswith("/reserved-memory/") or path.count("/") != 2:
            continue
        raw = props.get("reg", b"")
        if len(raw) % 16:
            raise ValueError(f"malformed reserved-memory reg in {path}")
        for start, size in struct.iter_unpack(">QQ", raw):
            if size and start < FB_ADDR + FB_SIZE and start + size > FB_ADDR:
                if (start != FB_ADDR or size != SPLASH_SIZE or
                        "no-map" in props or "reusable" in props or
                        props.get("status") not in (None, b"okay\0", b"ok\0")):
                    raise ValueError(f"unexpected/overlapping splash reservation: {path}")
                splash.append(path)
    if len(splash) != 1:
        raise ValueError(f"expected one existing mapped splash reservation, got {len(splash)}")


def build_simplefb(base, repair=False, overlay=None):
    result = patch_simplefb(base, repair=repair)
    if overlay is not None:
        merged_before = apply_overlay(base, overlay)
        merged_after = apply_overlay(result, overlay)
        verify_only_framebuffer_changed(merged_before, merged_after)
    else:
        merged_after = result
    validate_framebuffer_and_reservation(merged_after)
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("input", type=Path)
    parser.add_argument("output", type=Path)
    parser.add_argument("--repair", action="store_true",
                        help="repair only the known existing liuqin framebuffer")
    parser.add_argument("--dtbo", type=Path, help="apply and validate the stock overlay")
    parser.add_argument("--miboard", type=lambda value: int(value, 0), default=0x10)
    args = parser.parse_args()
    if args.input.resolve() == args.output.resolve():
        parser.error("input and output must differ; preserve the original DTB")
    try:
        overlay = None
        if args.dtbo:
            index, overlay = select_overlay(args.dtbo.read_bytes(), args.miboard)
            print(f"Validating stock DTBO entry {index}")
        result = build_simplefb(args.input.read_bytes(), repair=args.repair, overlay=overlay)
        # Publish nothing until every base/overlay comparison has passed.
        with tempfile.NamedTemporaryFile(dir=args.output.parent, delete=False) as temp:
            temp.write(result)
            name = temp.name
        try:
            os.replace(name, args.output)
        finally:
            if os.path.exists(name):
                os.unlink(name)
    except (ValueError, libfdt.FdtException, OSError) as error:
        parser.exit(1, f"simplefb: {error}\n")
    symbols = tree_snapshot(result)[0].get("/__symbols__", {})
    print(f"{args.output}: framebuffer@{FB_ADDR:x} {FB_WIDTH}x{FB_HEIGHT}, "
          f"stride {FB_STRIDE}, /chosen ranges = <identity>")
    print(f"Verified {len(symbols)} unchanged symbols and one existing mapped splash reservation")


if __name__ == "__main__":
    main()
