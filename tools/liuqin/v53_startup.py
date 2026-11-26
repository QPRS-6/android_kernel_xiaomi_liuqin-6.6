#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-only
"""v53 startup repair, using real modprobe/stock loader and native CDSP entry.

No brightness bridge, persistent helper, ready publication or runtime polling.
The stock vendor loader remains the sole owner of vendor.all.modules.ready.
"""
from init_rc_contract import RcContractError, init_word, validate


MODULE_DIR = "/vendor_dlkm/lib/modules"
PRELOAD = (
    "msm_sysstats.ko", "qrtr-mhi.ko", "mhi_dev_uci.ko", "btpower.ko",
    "bt_fm_slim.ko", "cnss_plat_ipc_qmi_svc.ko", "cnss_nl.ko",
    "cnss_utils.ko", "wlan_firmware_service.ko", "cnss2.ko", "machine_dlkm.ko",
)


def modprobe(module):
    return f"/vendor/bin/modprobe -b -s -d {MODULE_DIR} -a {module}"


def repaired_init(original):
    if not isinstance(original, bytes) or not original.endswith(b"\n"):
        raise RcContractError("terminated literal v52 init required")
    text = original.decode("utf-8")
    marker = "    # v44 checked actual loads before imported stock early-init; no new ready producer.\n"
    boundary = text.find(marker)
    if boundary < 0 or text.count(marker) != 1:
        raise RcContractError("unique inherited preload boundary required")
    # Retain the verified read-only overlay, module bind and fs-release request.
    # /persist is not needed by this loader: use the real mounted vendor persist.
    prefix = text[:boundary].replace("    symlink /mnt/vendor/persist /persist\n", "")
    shell = "; ".join(("set -eu", *(modprobe(name) for name in PRELOAD),
                       "exec /vendor/bin/vendor_modprobe.sh"))
    suffix = '''    # Required preloads run in one checked sequence, with no shell variables.
    # exec_start uses the named service's stdio_to_kmsg and one-pass argv expansion.
    exec_start vendor.liuqin_preload
    wait_for_prop vendor.all.modules.ready 1

# The byte-unchanged vendor_modprobe.sh is the only existing ready producer.
on property:vendor.all.modules.ready=1
    write /dev/kmsg "liuqin-v53: stock module-attempt completion observed; device probes still need validation"

on early-fs
    write /dev/kmsg "liuqin-v53: genuine early-fs reached"

on fs
    write /dev/kmsg "liuqin-module-handoff: INTENTIONAL fs safety stop before installed mount_all; no userdata mount"
    wait_for_prop sys.liuqin.fs_guard_release 1
    write /dev/kmsg "liuqin-module-handoff: fs gate passed; installed mount_all allowed"

# Platform CNSS/QMI/netlink providers are loaded BEFORE stock fs_ready and the
# cnss-daemon start. This is only a late driver request, not calibration proof.
on property:sys.boot_completed=1
    write /dev/kmsg "liuqin-v53: boot_completed; requesting genuine wlan.ko once"
    start vendor.liuqin_wlan_load

service vendor.liuqin_preload /vendor/bin/sh -c ''' + init_word(shell) + '''
    class main
    user root
    group root system
    disabled
    oneshot
    stdio_to_kmsg
    seclabel u:r:vendor_modprobe:s0

service vendor.liuqin_wlan_load ''' + modprobe("wlan.ko") + '''
    class main
    user root
    group root system
    disabled
    oneshot
    stdio_to_kmsg
    seclabel u:r:vendor_modprobe:s0
'''
    repaired = prefix + suffix
    report = validate(repaired)
    if len(report["imports"]) != 6 or len(report["actions"]) != 5:
        raise RcContractError("normal imports or required wrapper actions lost")
    if "setprop vendor.all.modules.ready" in repaired or "debug.tracing.screen_brightness" in repaired:
        raise RcContractError("fabricated readiness or brightness bridge is forbidden")
    return repaired.encode("utf-8")


def remove_artificial_wlan_blocklist(raw):
    """Remove only our v48 wlan block, retaining every unrelated original byte."""
    rows = raw.splitlines(keepends=True)
    target = b"blocklist wlan.ko\n"
    if rows.count(target) != 1:
        raise RcContractError("exact single v48 artificial wlan block required")
    return b"".join(row for row in rows if row != target)


def complete_fastrpc_dependency(first_dep, second_dep, module_names):
    """Restore v45's missing second-stage fastrpc row, not an absent provider.

    The actual 6.6 module is already present in the manifest and first stage.
    Copy only its checked first-stage provider names into the RAM-only path.
    All other inventory gaps remain fatal; the preserve module cannot re-load.
    """
    from prepare_module_handoff import dependency_rows

    prefix = (MODULE_DIR + "/").encode("ascii")
    first = dependency_rows(first_dep)
    second = dependency_rows(second_dep.replace(prefix, b""))
    expected = set(module_names) - {"liuqin_ramdisk_preserve.ko"}
    missing, extra = expected - set(second), set(second) - expected
    if set(first) != set(module_names) or extra or missing != {"frpc-adsprpc.ko"}:
        raise RcContractError(f"unexpected metadata inventory gap: missing={sorted(missing)} extra={sorted(extra)}")
    dependencies = first["frpc-adsprpc.ko"]
    if any(name not in expected for name in dependencies):
        raise RcContractError("fastrpc provider absent from second stage")
    row = prefix + b"frpc-adsprpc.ko:" + b"".join(b" " + prefix + name.encode("ascii")
            for name in dependencies) + b"\n"
    result = second_dep + row
    if set(dependency_rows(result.replace(prefix, b""))) != expected:
        raise RcContractError("second-stage inventory still incomplete")
    return result
