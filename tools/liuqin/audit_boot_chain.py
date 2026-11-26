#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-only
"""Audit saved boot/vendor_boot images and console text, without a device.

This distinguishes packaged inputs, direct log observations and route
inferences. A missing DM name is not corrupt super metadata; second-stage init
and a closed fs gate are not proof of the installed Android userspace. Inputs
must be ordinary local files. No target code or rc is executed, and no device,
mount, property, key, service, flash or reboot interface is used.
"""
import argparse
import hashlib
import json
from pathlib import Path
import re
import stat
import struct

from add_debug_ramdisk import decode_ramdisk, read_newc
from prepare_module_handoff import read_vendor_newc

MAX_IMAGE_BYTES = 256 * 1024 * 1024
MAX_ARCHIVE_BYTES = 96 * 1024 * 1024
MAX_LOG_BYTES = 32 * 1024 * 1024
GENERIC_INIT_SHA256 = "a4400f3de64c620d542425c57767a679d73f12b7b6b6111529fe5926fe6d7120"
INSTALLED_INIT_SHA256 = "9bb24ead728c13c50a5c734e6b3f951c83c7a81d86e2f973b1a1bd4fa9cab020"


def sha256(data):
    return hashlib.sha256(data).hexdigest()


def ordinary_input(path, maximum):
    path = Path(path)
    before = path.lstat()
    if not stat.S_ISREG(before.st_mode) or before.st_size > maximum:
        raise ValueError(f"expected bounded ordinary local file: {path}")
    data = path.read_bytes()
    after = path.lstat()
    if ((before.st_dev, before.st_ino, before.st_size, before.st_mtime_ns) !=
            (after.st_dev, after.st_ino, after.st_size, after.st_mtime_ns) or
            len(data) != before.st_size):
        raise ValueError(f"input changed during read: {path}")
    return data


def aligned(value, page):
    return (value + page - 1) // page * page


def slice_checked(data, offset, size):
    if offset < 0 or size < 0 or offset + size > len(data):
        raise ValueError("image section outside supplied file")
    return data[offset:offset + size]


def archive_records(blob, vendor=False, max_archive_bytes=MAX_ARCHIVE_BYTES):
    if type(max_archive_bytes) is not int or not 1 <= max_archive_bytes <= MAX_IMAGE_BYTES:
        raise ValueError("invalid explicit decoded-archive audit budget")
    raw, codec = decode_ramdisk(blob)
    if len(raw) > max_archive_bytes:
        raise ValueError("decoded ramdisk exceeds audit bound")
    archive = read_vendor_newc(raw) if vendor else read_newc(raw)
    return {record.path: record for record in archive.members}, codec


def record_identity(record):
    return {"bytes": len(record.data), "sha256": sha256(record.data),
            "mode": oct(record.header.mode), "uid": record.header.uid,
            "regular": stat.S_ISREG(record.header.mode)}


def fstab_first_stage_entries(data):
    entries = []
    for number, line in enumerate(data.decode("utf-8").splitlines(), 1):
        if not line.strip() or line.lstrip().startswith("#"):
            continue
        fields = line.split()
        if len(fields) < 5:
            raise ValueError(f"malformed fstab line {number}")
        flags = fields[4].split(",")
        if "first_stage_mount" in flags:
            entries.append({"line": number, "source": fields[0], "mount": fields[1],
                            "filesystem": fields[2], "logical": "logical" in flags,
                            "slotselect": "slotselect" in flags,
                            "formattable": "formattable" in flags})
    return entries


def inspect_boot_image(data):
    if len(data) < 4096 or data[:8] != b"ANDROID!":
        raise ValueError("expected Android boot image")
    if struct.unpack_from("<I", data, 40)[0] != 4:
        raise ValueError("this audit accepts liuqin boot header v4 only")
    kernel_bytes, ramdisk_bytes = struct.unpack_from("<II", data, 8)
    header_bytes = struct.unpack_from("<I", data, 20)[0]
    if header_bytes != 1584 or not kernel_bytes or not ramdisk_bytes:
        raise ValueError("invalid v4 boot header sizes")
    slice_checked(data, 4096, kernel_bytes)
    offset = 4096 + aligned(kernel_bytes, 4096)
    blob = slice_checked(data, offset, ramdisk_bytes)
    records, codec = archive_records(blob)
    init = records.get("init")
    if init is None or not stat.S_ISREG(init.header.mode):
        raise ValueError("boot ramdisk has no regular /init")
    selected = {name: record_identity(rec) for name, rec in records.items()
                if name in ("init", "system/bin/init", "system/bin/recovery",
                            "etc/recovery.fstab", "system/etc/ramdisk/build.prop")}
    return {"header_version": 4, "kernel_bytes": kernel_bytes,
            "ramdisk_bytes": ramdisk_bytes, "ramdisk_sha256": sha256(blob),
            "ramdisk_codec": codec, "ramdisk_members": len(records),
            "cmdline": data[44:44 + 1536].split(b"\0", 1)[0].decode("utf-8"),
            "selected_records": selected,
            "init_matches_collected_generic": sha256(init.data) == GENERIC_INIT_SHA256,
            "recovery_executable_packaged": "system/bin/recovery" in records,
            "does_not_identify_bootloader_appended_resources": True}


def inspect_vendor_image(data, max_archive_bytes=MAX_ARCHIVE_BYTES):
    if len(data) < 2128 or data[:8] != b"VNDRBOOT":
        raise ValueError("expected vendor_boot image")
    if struct.unpack_from("<I", data, 8)[0] != 4:
        raise ValueError("this audit accepts vendor_boot header v4 only")
    page = struct.unpack_from("<I", data, 12)[0]
    ramdisk_bytes = struct.unpack_from("<I", data, 24)[0]
    header_bytes, dtb_bytes = struct.unpack_from("<II", data, 2096)
    table_bytes, count, entry_bytes, config_bytes = struct.unpack_from("<4I", data, 2112)
    if page != 4096 or header_bytes != 2128 or entry_bytes != 108 or not count:
        raise ValueError("invalid liuqin vendor_boot header")
    if table_bytes != count * entry_bytes:
        raise ValueError("invalid vendor ramdisk table bounds")
    ramdisk_offset = aligned(header_bytes, page)
    ramdisk = slice_checked(data, ramdisk_offset, ramdisk_bytes)
    dtb_offset = ramdisk_offset + aligned(ramdisk_bytes, page)
    dtb = slice_checked(data, dtb_offset, dtb_bytes)
    table_offset = dtb_offset + aligned(dtb_bytes, page)
    table = slice_checked(data, table_offset, table_bytes)
    config_offset = table_offset + aligned(table_bytes, page)
    config = slice_checked(data, config_offset, config_bytes)
    fragments = []
    selected = {}
    for index in range(count):
        entry = table[index * entry_bytes:(index + 1) * entry_bytes]
        size, offset, kind = struct.unpack_from("<III", entry)
        name = entry[12:44].split(b"\0", 1)[0].decode("utf-8")
        blob = slice_checked(ramdisk, offset, size)
        records, codec = archive_records(blob, vendor=True, max_archive_bytes=max_archive_bytes)
        fragment = {"index": index, "type": kind, "name": name, "offset": offset,
                    "bytes": size, "sha256": sha256(blob), "codec": codec,
                    "members": len(records),
                    "recovery_executable_packaged": "system/bin/recovery" in records,
                    "fstabs": {}, "qsee_named_module_paths": []}
        for path, record in records.items():
            if path in ("init", "system/bin/init", "system/bin/recovery",
                        "etc/recovery.fstab", "first_stage_ramdisk/fstab.qcom"):
                if path in selected:
                    raise ValueError("selected route path duplicated across vendor fragments")
                selected[path] = record_identity(record)
            if path.endswith("fstab.qcom") and stat.S_ISREG(record.header.mode):
                fragment["fstabs"][path] = {"identity": record_identity(record),
                                           "first_stage_entries": fstab_first_stage_entries(record.data)}
            if path.startswith("lib/modules/") and path.endswith(".ko") and "qsee" in path:
                fragment["qsee_named_module_paths"].append(path)
        fragments.append(fragment)
    return {"header_version": 4, "ramdisk_bytes": ramdisk_bytes,
            "dtb_bytes": dtb_bytes, "dtb_sha256": sha256(dtb),
            "cmdline": data[28:2076].split(b"\0", 1)[0].decode("utf-8"),
            "bootconfig": config.decode("utf-8"), "fragments": fragments,
            "selected_records": selected,
            "recovery_fragment_packaged": any(f["type"] == 2 for f in fragments),
            "does_not_identify_bootloader_appended_resources": True}


def analyze_console(data):
    text = data.decode("utf-8", errors="replace")
    lines = text.splitlines()
    selected = {}
    needles = {"second_stage": "init second stage started!",
               "rootfs_logd": 'path="/system/bin/logd" dev="rootfs"',
               "fs_stop": "INTENTIONAL fs safety stop",
               "fs_passed": "fs gate passed", "hwkm_bist": "hwkm-bist status=",
               "ice_ready": "ice-ready use_hwkm=", "enforcing": "enforcing=1 old_enforcing=0"}
    dm_failures = []
    mounts = []
    runtime_paths = []
    recovery_context = None
    suppressed = []
    initrd = []
    for number, line in enumerate(lines, 1):
        event = {"line": number, "text": line}
        for name, needle in needles.items():
            if name not in selected and needle in line:
                selected[name] = event
        if "scontext=u:r:recovery:s0" in line and "hwservicemanage" in line and recovery_context is None:
            recovery_context = event
        match = re.search(r"DM_DEV_STATUS failed for ([A-Za-z0-9_.-]+): (.*)$", line)
        if match:
            dm_failures.append({**event, "name": match[1], "message": match[2]})
        match = re.search(r"__mount\(source=([^,]+),target=([^,]+),type=([^\)]+)\)=0(?:,during time: \d+ ms)?: Success", line)
        if match:
            mounts.append({**event, "source": match[1], "target": match[2], "filesystem": match[3]})
        match = re.search(r"liuqin-boot-route: stage=(\S+) path=(\S+) (.*)$", line)
        if match:
            runtime_paths.append({**event, "stage": match[1], "path": match[2], "observation": match[3]})
        if "output lines suppressed due to ratelimiting" in line:
            suppressed.append(event)
        match = re.search(r"Freeing initrd memory: (\d+)K", line)
        if match:
            initrd.append({**event, "kib": int(match[1])})
    if recovery_context is not None:
        selected["recovery_hwservicemanager"] = recovery_context
    mounted_targets = {entry["target"] for entry in mounts}
    recovery_observed = "rootfs_logd" in selected and recovery_context is not None
    if recovery_observed:
        route = "recovery_userspace_observed"
    elif {"/system_ext", "/product"} <= mounted_targets and "enforcing" in selected:
        route = "normal_mount_path_observed"
    else:
        route = "unresolved"
    hashes = {item["stage"] + ":" + item["path"]: match[1] for item in runtime_paths
              if (match := re.match(r"sha256=([a-f0-9]{64}) bytes=\d+$", item["observation"]))}
    policy_exe_match = any(item["stage"] == "policy-stage" and item["path"] == "/system/bin/init" and
                           item["observation"].startswith("state=present ") and
                           item["observation"].endswith(" exe_match=1") for item in runtime_paths)
    headers = [line for line in lines if "Linux version " in line]
    if len(headers) > 1:
        route = "multiple_boots_unresolved"
        hashes = {}
        policy_exe_match = False
    return {"bytes": len(data), "sha256": sha256(data), "lines": len(lines),
            "boot_headers": headers, "initrd_freed": initrd, "landmarks": selected,
            "successful_mounts_observed": mounts, "dm_status_failures": dm_failures,
            "runtime_path_observations": runtime_paths, "runtime_hashes": hashes,
            "runtime_init_matches_packaged_generic": hashes.get("first-stage:/init") == GENERIC_INIT_SHA256 if "first-stage:/init" in hashes else None,
            "runtime_policy_init_matches_collected_installed": hashes.get("policy-stage:/system/bin/init") == INSTALLED_INIT_SHA256 if "policy-stage:/system/bin/init" in hashes else None,
            "runtime_policy_init_path_matches_exe_inode": policy_exe_match,
            "policy_stage_path_hash_is_not_second_stage_exec_proof": True,
            "route_assessment": route, "route_assessment_is_not_runtime_exe_hash": True,
            "userspace_logs_ratelimited": bool(suppressed), "suppressed_records": suppressed,
            "fs_guard_closed_observed": "fs_stop" in selected and "fs_passed" not in selected,
            "full_android_boot_confirmed": False, "data_decryption_confirmed": False,
            "limitations": ["Absence of a mount log does not establish absent mappings or failed mounts.",
                            "DM_DEV_STATUS ENXIO establishes no matching live DM object at that lookup, not corrupt super metadata.",
                            "Second-stage init alone does not identify the installed system or its service inventory.",
                            "Recovery-domain and rootfs-logd observations do not identify the bootloader decision or the current BCB."]}


def audit(boot_image, vendor_image, console):
    boot = ordinary_input(boot_image, MAX_IMAGE_BYTES)
    vendor = ordinary_input(vendor_image, MAX_IMAGE_BYTES)
    log = ordinary_input(console, MAX_LOG_BYTES)
    return {"inputs": {"boot": {"path": str(boot_image), "bytes": len(boot), "sha256": sha256(boot)},
                       "vendor_boot": {"path": str(vendor_image), "bytes": len(vendor), "sha256": sha256(vendor)},
                       "console": {"path": str(console), "bytes": len(log), "sha256": sha256(log)}},
            "packaged_boot": inspect_boot_image(boot),
            "packaged_vendor_boot": inspect_vendor_image(vendor),
            "console": analyze_console(log), "host_only": True,
            "no_device_operations": True, "no_mode_selection_or_fs_release": True}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--boot-image", type=Path, required=True)
    parser.add_argument("--vendor-image", type=Path, required=True)
    parser.add_argument("--console", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True, help="new host JSON file; never overwrite")
    args = parser.parse_args()
    if args.output.exists() or args.output.is_symlink():
        parser.error("output already exists; refusing to replace saved evidence")
    result = audit(args.boot_image, args.vendor_image, args.console)
    with args.output.open("x") as stream:
        json.dump(result, stream, indent=2, ensure_ascii=False)
        stream.write("\n")
    print(json.dumps({"report": str(args.output), "route": result["console"]["route_assessment"],
                      "policy_init_matches_installed": result["console"]["runtime_policy_init_matches_collected_installed"],
                      "no_device_operations": True}, indent=2))


if __name__ == "__main__":
    main()
