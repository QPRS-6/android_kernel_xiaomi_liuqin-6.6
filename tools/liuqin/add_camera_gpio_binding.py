#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-only
"""Add only a provider-relative shared camera GPIO binding to the platform DT.

The untouched stock DTBO still supplies the sensor voltages, pin states,
RESET/MCLK grouping and all other camera/display/touch resources. No overlay
is installed or modified. Check the actual merged trees, not label names alone.
"""
import struct

import libfdt

from add_simplefb import apply_overlay, tree_snapshot

RESOURCE = "/soc/qcom,cam-res-mgr"
PROPERTY = "shared-pinctrl-gpios"
TLMM = "/soc/pinctrl@f000000"
PINS = (126, 102)


def cells(raw):
    if len(raw) % 4:
        raise ValueError("malformed DT cells")
    return struct.unpack(">" + "I" * (len(raw)//4), raw)


def shared_binding(nodes):
    tlmm = nodes.get(TLMM, {})
    if "gpio-controller" not in tlmm or cells(tlmm.get("#gpio-cells", b"")) != (2,):
        raise ValueError("original Cape TLMM GPIO provider required")
    phandle = cells(tlmm.get("phandle", b""))
    if len(phandle) != 1 or phandle[0] in (0, 0xffffffff):
        raise ValueError("original unique TLMM phandle required")
    return struct.pack(">6I", phandle[0], PINS[0], 0, phandle[0], PINS[1], 0)


def validate_merged_camera(nodes, expected):
    resource = nodes.get(RESOURCE, {})
    if resource.get("compatible") != b"qcom,cam-res-mgr\0" or resource.get("status") not in (b"ok\0", b"okay\0"):
        raise ValueError("stock camera resource manager binding missing")
    if resource.get("shared-pctrl-gpio-names") != b"cam_wide\0cam_wide\0" or resource.get("pinctrl-names") != b"cam_wide_active\0cam_wide_suspend\0":
        raise ValueError("stock grouped RESET/MCLK pin states changed")
    sensors = [p for p, v in nodes.items() if v.get("compatible") == b"qcom,cam-sensor\0" and cells(v.get("cell-index", b"")) == (0,)]
    if len(sensors) != 1:
        raise ValueError("unique stock wide sensor required")
    sensor = nodes[sensors[0]]
    binding = cells(expected)
    if cells(sensor.get("gpios", b"")) != (binding[0], PINS[1], 0, binding[0], PINS[0], 0):
        raise ValueError("shared pins differ from stock sensor RESET/MCLK")
    if sensor.get("gpio-req-tbl-label") != b"CAMIF_MCLK2\0CAM_RESET0\0":
        raise ValueError("stock sensor pin roles changed")


def verify_only_binding_changed(before, after, merged=False):
    old, old_reserve = tree_snapshot(before)
    new, new_reserve = tree_snapshot(after)
    if old_reserve != new_reserve or set(old)-{RESOURCE} != set(new)-{RESOURCE}:
        raise ValueError("unrelated nodes or reservations changed")
    for path in set(old) | set(new):
        a, b = old.get(path, {}).copy(), new.get(path, {}).copy()
        if path == RESOURCE:
            a.pop(PROPERTY, None)
            b.pop(PROPERTY, None)
        if a != b:
            raise ValueError("unrelated DT property changed: " + path)
    expected = shared_binding(new)
    if new.get(RESOURCE, {}).get(PROPERTY) != expected:
        raise ValueError("provider-relative camera GPIO binding mismatch")
    if merged:
        validate_merged_camera(new, expected)


def add_single_camera_gpio_binding(platform, overlay=None):
    old, _ = tree_snapshot(platform)
    if PROPERTY in old.get(RESOURCE, {}):
        raise ValueError("camera binding already present; do not replay or override")
    binding = shared_binding(old)
    if overlay is not None:
        original_merged = apply_overlay(platform, overlay)
        merged, _ = tree_snapshot(original_merged)
        validate_merged_camera(merged, shared_binding(merged))
    dt = libfdt.Fdt(platform)
    dt.resize(dt.totalsize() + 1024)
    resource = dt.path_offset(RESOURCE, quiet=(libfdt.NOTFOUND,))
    if resource < 0:
        resource = dt.add_subnode(dt.path_offset("/soc"), "qcom,cam-res-mgr")
    dt.setprop(resource, PROPERTY, binding)
    dt.pack()
    result = bytes(dt.as_bytearray())
    verify_only_binding_changed(platform, result)
    if overlay is not None:
        verify_only_binding_changed(original_merged, apply_overlay(result, overlay), merged=True)
    return result


def dtb_members(carrier):
    """Walk the entire concatenated platform DTB carrier without dropping tails."""
    rows, offset = [], 0
    while offset < len(carrier):
        if offset + 40 > len(carrier) or carrier[offset:offset+4] != b"\xd0\x0d\xfe\xed":
            raise ValueError("unexpected padding/footer in concatenated DTB carrier")
        length = struct.unpack_from(">I", carrier, offset + 4)[0]
        if length < 40 or offset + length > len(carrier):
            raise ValueError("truncated concatenated platform DTB")
        blob = carrier[offset:offset+length]
        tree_snapshot(blob)
        rows.append(blob)
        offset += length
    if not rows:
        raise ValueError("empty platform DTB carrier")
    return rows


def verify_camera_carrier(before, after, overlay):
    prior, current = dtb_members(before), dtb_members(after)
    if len(prior) != len(current):
        raise ValueError("platform DTB member count changed")
    changed = []
    for index, (a, b) in enumerate(zip(prior, current)):
        nodes, _ = tree_snapshot(a)
        cape = nodes["/"].get("compatible") in (b"qcom,cape-v2\0", b"qcom,cape\0", b"qcom,capep\0")
        if cape:
            verify_only_binding_changed(a, b)
            verify_only_binding_changed(apply_overlay(a, overlay), apply_overlay(b, overlay), merged=True)
            if a == b:
                raise ValueError("eligible Cape member did not acquire binding")
            changed.append(index)
        elif a != b:
            raise ValueError("unrelated platform DTB member changed")
    if changed != [0, 1, 2] or len(prior) != 14:
        raise ValueError("unexpected liuqin platform DTB inventory")
    return changed


def add_camera_gpio_binding(platform, overlay):
    rows = dtb_members(platform)
    result = []
    for raw in rows:
        nodes, _ = tree_snapshot(raw)
        if nodes["/"].get("compatible") in (b"qcom,cape-v2\0", b"qcom,cape\0", b"qcom,capep\0"):
            result.append(add_single_camera_gpio_binding(raw, overlay))
        else:
            result.append(raw)
    carrier = b"".join(result)
    verify_camera_carrier(platform, carrier, overlay)
    return carrier
