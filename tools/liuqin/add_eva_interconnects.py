#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-only
"""Add standard ICC bindings to only the two existing Cape EVA bus children.

The old qcom,bus-master/slave ids remain untouched and must match the same
provider nodes used by the native Waipio interconnect driver. No clocks, reset,
firmware, SMMU, reservation, status, label or unrelated property is changed.
"""
import struct

import libfdt

from add_camera_gpio_binding import cells, dtb_members
from add_simplefb import apply_overlay, tree_snapshot

ROOT = "/soc/qcom,cvp@ab00000"
BUSES = {
    ROOT + "/cvp_cnoc": (2, 555, b"qcom,waipio-gem_noc\0", b"qcom,waipio-config_noc\0"),
    ROOT + "/cvp_bus_ddr": (38, 512, b"qcom,waipio-mmss_noc\0", b"qcom,waipio-mc_virt\0"),
}
CAPES = {b"qcom,cape-v2\0", b"qcom,cape\0", b"qcom,capep\0"}


def provider(nodes, compatible):
    found = [properties for properties in nodes.values()
             if compatible.rstrip(b"\0") in properties.get("compatible", b"").split(b"\0")]
    if len(found) != 1:
        raise ValueError("unique ICC provider required: " + repr(compatible))
    props = found[0]
    phandle = cells(props.get("phandle", b""))
    if len(phandle) != 1 or phandle[0] in (0, 0xffffffff) or cells(props.get("#interconnect-cells", b"")) != (1,):
        raise ValueError("invalid provider phandle/cells")
    return phandle[0]


def expected_bindings(nodes):
    cvp = nodes.get(ROOT, {})
    if (b"qcom,waipio-cvp" not in cvp.get("compatible", b"").split(b"\0") or
            cvp.get("status") not in (None, b"ok\0", b"okay\0")):
        raise ValueError("existing enabled Waipio EVA node required")
    result = {}
    for path, (master, slave, src, dst) in BUSES.items():
        props = nodes.get(path, {})
        if (props.get("compatible") != b"qcom,msm-cvp,bus\0" or
                cells(props.get("qcom,bus-master", b"")) != (master,) or
                cells(props.get("qcom,bus-slave", b"")) != (slave,)):
            raise ValueError("unexpected legacy EVA route: " + path)
        result[path] = struct.pack(">4I", provider(nodes, src), master, provider(nodes, dst), slave)
    return result


def verify_only_eva_icc_changed(before, after):
    prior, reserve = tree_snapshot(before)
    current, final_reserve = tree_snapshot(after)
    if set(prior) != set(current) or reserve != final_reserve:
        raise ValueError("DT inventory/reservation changed")
    expected = expected_bindings(prior)
    for path in prior:
        a, b = prior[path].copy(), current[path].copy()
        if path in expected:
            if "interconnects" in a or "interconnect-names" in a:
                raise ValueError("EVA route already declared; do not replace/replay")
            if b.pop("interconnects", None) != expected[path]:
                raise ValueError("EVA binding does not preserve legacy endpoint ids")
        if a != b:
            raise ValueError("unrelated DT property changed: " + path)
    return expected


def add_single_eva_icc(platform, overlay=None):
    nodes, _ = tree_snapshot(platform)
    expected = expected_bindings(nodes)
    if any("interconnects" in nodes[p] or "interconnect-names" in nodes[p] for p in expected):
        raise ValueError("EVA route already declared; do not overwrite")
    dt = libfdt.Fdt(platform)
    dt.resize(dt.totalsize() + 1024)
    for path, raw in expected.items():
        dt.setprop(dt.path_offset(path), "interconnects", raw)
    dt.pack()
    result = bytes(dt.as_bytearray())
    verify_only_eva_icc_changed(platform, result)
    if overlay is not None:
        verify_only_eva_icc_changed(apply_overlay(platform, overlay), apply_overlay(result, overlay))
    return result


def add_eva_interconnects(carrier, overlay):
    rows = dtb_members(carrier)
    if len(rows) != 14:
        raise ValueError("fixed 14-member platform carrier required")
    changed, output = [], []
    for index, raw in enumerate(rows):
        nodes, _ = tree_snapshot(raw)
        if nodes["/"].get("compatible") in CAPES:
            output.append(add_single_eva_icc(raw, overlay))
            changed.append(index)
        else:
            output.append(raw)
    if changed != [0, 1, 2]:
        raise ValueError("only the three existing Cape members may be changed")
    return b"".join(output)


def replace_vendor_eva_icc(image, carrier, overlay):
    """Check exact allowed semantics independently before rebuilding v4 layout."""
    from audit_boot_chain import aligned, slice_checked
    if image[:8] != b"VNDRBOOT" or len(image) < 4096:
        raise ValueError("vendor_boot v4 required")
    version, page = struct.unpack_from("<II", image, 8)
    header, dtb_size = struct.unpack_from("<II", image, 2096)
    table_size, count, stride, config_size = struct.unpack_from("<4I", image, 2112)
    size = struct.unpack_from("<I", image, 24)[0]
    if (version, page, header, table_size, count, stride) != (4, 4096, 2128, 108, 1, 108):
        raise ValueError("fixed single PLATFORM layout required")
    rs = aligned(header, page)
    ds = rs + aligned(size, page)
    ts = ds + aligned(dtb_size, page)
    cs = ts + aligned(table_size, page)
    end = cs + aligned(config_size, page)
    if len(image) != end or struct.unpack_from("<III", image, ts) != (size, 0, 1):
        raise ValueError("vendor_boot table/footer changed")
    old = slice_checked(image, ds, dtb_size)
    old_rows, rows = dtb_members(old), dtb_members(carrier)
    if len(rows) != len(old_rows) or len(rows) != 14:
        raise ValueError("DTB member inventory changed")
    for i, (a, b) in enumerate(zip(old_rows, rows)):
        if i in (0, 1, 2):
            verify_only_eva_icc_changed(a, b)
            verify_only_eva_icc_changed(apply_overlay(a, overlay), apply_overlay(b, overlay))
        elif a != b:
            raise ValueError("unrelated platform member changed")
    for start, length in ((header, rs - header), (rs + size, ds - rs - size),
                          (ds + dtb_size, ts - ds - dtb_size),
                          (ts + table_size, cs - ts - table_size),
                          (cs + config_size, end - cs - config_size)):
        if any(slice_checked(image, start, length)):
            raise ValueError("opaque nonzero padding must be preserved")
    prefix = bytearray(image[:ds])
    struct.pack_into("<I", prefix, 2100, len(carrier))
    result = bytes(prefix) + carrier + b"\0" * (-len(carrier) % page) + image[ts:]
    if len(result) > 0x6000000:
        raise ValueError("candidate exceeds vendor_boot_a")
    return result
