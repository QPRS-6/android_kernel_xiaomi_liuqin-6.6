#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-only
"""Restore the stock Android bootstrap/loader schedule after v53's early wait.

Only the RAM wrapper and RAM modules.load change. The original vendor loader
and system init scripts are retained; the loader alone publishes its property.
"""
from init_rc_contract import RcContractError, tokenize, validate


MODULE_DIR = "/vendor_dlkm/lib/modules"
# The stock loader loads its first root synchronously, then launches its suffix
# in parallel. qrtr-mhi has the real common PCI/MHI prerequisites; putting each
# prerequisite in the suffix would introduce simultaneous new-provider loads.
STOCK_ROOTS = (
    "qrtr-mhi.ko", "msm_sysstats.ko", "mhi_dev_uci.ko", "machine_dlkm.ko",
    "cnss2.ko", "cnss_utils.ko", "cnss_nl.ko",
)


def repaired_init(original):
    if not isinstance(original, bytes) or not original.endswith(b"\n"):
        raise RcContractError("terminated literal v53 init required")
    text = original.decode("utf-8")
    marker = "    # Required preloads run in one checked sequence, with no shell variables.\n"
    if text.count(marker) != 1:
        raise RcContractError("unique v53 synchronous-preload boundary required")
    prefix = text[:text.index(marker)]
    bind = "    mount none /dev/liuqin-module-handoff/modules /vendor_dlkm/lib/modules bind\n"
    if prefix.count(bind) != 1:
        raise RcContractError("unique verified module RAM bind required")
    # Both stock fallback directories must expose the genuine 6.6 inventory.
    # If vendor/lib/modules is a symlink to vendor_dlkm this is an idempotent
    # additional bind of the same read-only RAM source, not a partition write.
    prefix = prefix.replace(bind, bind +
             "    mount none /dev/liuqin-module-handoff/modules /vendor/lib/modules bind\n", 1)
    suffix = '''    # No exec or module-ready wait here: system early-init must create
    # bootstrap linker/cgroup paths, start ueventd and finish APEX bootstrap.
    # The original init.qti.kernel.rc then starts its own vendor.modprobe.
    write /dev/kmsg "liuqin-v54: memory handoff complete; continuing to stock system early-init"

on property:vendor.all.modules.ready=1
    write /dev/kmsg "liuqin-v54: stock loader attempt completion observed; not device readiness proof"

on init
    write /dev/kmsg "liuqin-v54: init trigger reached; original stock module-completion gate follows"

on early-fs
    write /dev/kmsg "liuqin-v54: genuine early-fs reached after stock loader gate"

on fs
    write /dev/kmsg "liuqin-module-handoff: INTENTIONAL fs safety stop before installed mount_all; no userdata mount"
    wait_for_prop sys.liuqin.fs_guard_release 1
    write /dev/kmsg "liuqin-module-handoff: fs gate passed; installed mount_all allowed"

# Native CNSS platform/QMI/netlink are handled by the unchanged stock loader.
# The real wlan request occurs later, without holding Android's action queue.
on property:sys.boot_completed=1
    write /dev/kmsg "liuqin-v54: boot_completed; requesting genuine wlan.ko once"
    start vendor.liuqin_wlan_load

service vendor.liuqin_wlan_load /vendor/bin/modprobe -b -s -d /vendor_dlkm/lib/modules -a wlan.ko
    class main
    user root
    group root system
    disabled
    oneshot
    stdio_to_kmsg
    seclabel u:r:vendor_modprobe:s0
'''
    repaired = prefix + suffix
    check_wrapper_schedule(repaired)
    return repaired.encode("utf-8")


def check_wrapper_schedule(text):
    report = validate(text)
    if len(report["imports"]) != 6 or len(report["actions"]) != 6:
        raise RcContractError("required wrapper imports/actions lost")
    if report["services"] != ["vendor.liuqin_wlan_load"] or report["shell_commands"]:
        raise RcContractError("premature preload/shell service remains")
    for target in ("/vendor_dlkm/lib/modules", "/vendor/lib/modules"):
        bind = ("mount", "none", "/dev/liuqin-module-handoff/modules", target, "bind")
        if sum(row.args == bind for row in tokenize(text)) != 1:
            raise RcContractError("stock fallback module path is not bound exactly once: " + target)
    trigger = None
    for row in tokenize(text):
        args = row.args
        if args[0] == "on":
            trigger = " ".join(args[1:])
        elif args[0] in ("import", "service"):
            trigger = None
        elif trigger == "early-init":
            if args[0] not in ("mount", "write", "setprop"):
                raise RcContractError("blocking/process command before stock bootstrap: " + args[0])
            if args[0] == "setprop" and args[1:] != ("sys.liuqin.fs_guard_release", "1"):
                raise RcContractError("new early readiness producer")
    for forbidden in ("setprop vendor.all.modules.ready", "vendor.liuqin_preload",
                      "exec_start", "exec_background", "screen_brightness", "brightness.sh"):
        if forbidden in text:
            raise RcContractError("forbidden early workaround: " + forbidden)
    return report


def stock_bootstrap_contract(system_rc, kernel_rc):
    """Check the saved stock trigger relationship, not live execution success."""
    def actions(text, event):
        rows, selected, commands = tokenize(text), False, []
        for row in rows:
            if row.args[0] == "on":
                selected = row.args[1:] == (event,)
            elif row.args[0] in ("service", "import"):
                selected = False
            elif selected:
                commands.append(row.args)
        return commands

    system_early = actions(system_rc, "early-init")
    expected = [
        ("mkdir", "/dev/memcg/apps/", "0755", "system", "system"),
        ("write", "/linkerconfig/bootstrap/ld.config.txt", "#"),
        ("start", "ueventd"),
        ("exec_start", "apexd-bootstrap"),
    ]
    positions = []
    for command in expected:
        if command not in system_early:
            raise RcContractError("saved system bootstrap prerequisite not found: " + repr(command))
        positions.append(system_early.index(command))
    if positions != sorted(positions):
        raise RcContractError("saved system bootstrap ordering changed")
    kernel_early, kernel_init = actions(kernel_rc, "early-init"), actions(kernel_rc, "init")
    if ("start", "vendor.modprobe") not in kernel_early:
        raise RcContractError("saved stock loader start omitted")
    if ("wait_for_prop", "vendor.all.modules.ready", "1") not in kernel_init:
        raise RcContractError("saved stock loader completion gate omitted")
    return {"system_early_prerequisites": expected, "positions": positions,
            "stock_loader_start_event": "early-init-after-system-import",
            "stock_loader_wait_event": "init", "runtime_validated": False}


def stock_parallel_audit(graph, first_stage, roots=STOCK_ROOTS):
    """Prove new-provider disjointness under the real unchanged stock algorithm."""
    from prepare_module_handoff import dependency_closure

    if not roots or len(roots) != len(set(roots)) or "wlan.ko" in roots:
        raise RcContractError("invalid explicit stock roots")
    first = set(first_stage)
    if dependency_closure(graph, first) != first:
        raise RcContractError("first stage lacks a metadata/softdep prerequisite")
    prefix = dependency_closure(graph, roots[:1])
    completed = first | prefix
    introduced, jobs = set(), {}
    for root in roots[1:]:
        closure = dependency_closure(graph, [root])
        new = closure - completed
        if new & introduced:
            raise RcContractError("stock suffix introduces concurrent new provider: " +
                                  root + " -> " + ",".join(sorted(new & introduced)))
        introduced |= new
        jobs[root] = {"closure": sorted(closure), "new_modules": sorted(new)}
    covered = completed | introduced | dependency_closure(graph, ["wlan.ko"])
    if covered != set(graph):
        raise RcContractError("actual physical module inventory not covered")
    return {"stock_roots": list(roots), "prefix_new_modules": sorted(prefix - first),
            "parallel_jobs": jobs, "new_provider_overlap": [],
            "covered_module_count": len(covered), "runtime_validated": False}
