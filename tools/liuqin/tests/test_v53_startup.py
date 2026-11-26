#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-only
"""Static startup/loader policy checks, not firmware or live radio acceptance."""
from pathlib import Path
import sys
import unittest

KERNEL = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(KERNEL / "tools/liuqin"))
import init_rc_contract as contract
import v53_startup as startup


class V53StartupTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.original = (KERNEL / "dist/host-v45-fastrpc-review-20261124-01/v52-handoff-plan/init.rc").read_bytes()

    def test_all_required_actions_register_without_swallowed_tail(self):
        text = startup.repaired_init(self.original).decode()
        report = contract.validate(text)
        self.assertEqual(report["actions"], ["early-init", "property:vendor.all.modules.ready=1",
                         "early-fs", "fs", "property:sys.boot_completed=1"])
        self.assertEqual(report["services"], ["vendor.liuqin_preload", "vendor.liuqin_wlan_load"])
        self.assertEqual(len(report["imports"]), 6)
        self.assertIn("remount bind ro nosuid nodev noexec", text)

    def test_checked_prefix_has_no_expandable_shell_variables_or_background_races(self):
        report = contract.validate(startup.repaired_init(self.original).decode())
        scripts = report["shell_commands"]
        self.assertEqual(len(scripts), 1)
        shell = scripts[0]["script"]
        self.assertTrue(shell.startswith("set -eu; "))
        self.assertTrue(shell.endswith("exec /vendor/bin/vendor_modprobe.sh"))
        self.assertNotIn("$", shell)
        self.assertNotIn("; ;", shell)
        self.assertNotIn(" & ", shell)
        for module in startup.PRELOAD:
            self.assertIn(startup.modprobe(module), shell)
        self.assertNotIn("-a wlan.ko", shell)

    def test_cnss_platform_prerequisites_and_late_wlan_request_are_distinct(self):
        text = startup.repaired_init(self.original).decode()
        for name in ("cnss2.ko", "cnss_nl.ko", "cnss_plat_ipc_qmi_svc.ko"):
            self.assertIn(name, startup.PRELOAD)
        self.assertNotIn("wlan.ko", startup.PRELOAD)
        self.assertIn("on property:sys.boot_completed=1", text)
        self.assertEqual(text.count("start vendor.liuqin_wlan_load"), 1)
        self.assertNotIn("/vendor/lib/modules", text)

    def test_no_brightness_bridge_root_persist_hack_or_fake_ready(self):
        text = startup.repaired_init(self.original).decode()
        for forbidden in ("screen_brightness", "brightness.sh", "awk", "state start",
                          "remoteproc1", "symlink /mnt/vendor/persist /persist",
                          "setprop vendor.all.modules.ready", "setenforce", "override"):
            # Inherited comment contains the words 'not an override service'.
            self.assertNotIn(forbidden, text.replace("not an override service", ""))
        self.assertIn("exec /vendor/bin/vendor_modprobe.sh", text)

    def test_unrelated_blocklist_entries_are_byte_unchanged(self):
        old = b"# original\nblocklist q5drv_linux\nblocklist wlan.ko\n"
        self.assertEqual(startup.remove_artificial_wlan_blocklist(old),
                         b"# original\nblocklist q5drv_linux\n")
        with self.assertRaises(ValueError):
            startup.remove_artificial_wlan_blocklist(b"blocklist q5drv_linux\n")

    def test_only_known_missing_fastrpc_dependency_is_completed(self):
        first = b"frpc-adsprpc.ko: qcom-scm.ko\nqcom-scm.ko:\nliuqin_ramdisk_preserve.ko:\n"
        second = b"/vendor_dlkm/lib/modules/qcom-scm.ko:\n"
        names = {"frpc-adsprpc.ko", "qcom-scm.ko", "liuqin_ramdisk_preserve.ko"}
        repaired = startup.complete_fastrpc_dependency(first, second, names)
        self.assertEqual(repaired, second + b"/vendor_dlkm/lib/modules/frpc-adsprpc.ko: /vendor_dlkm/lib/modules/qcom-scm.ko\n")
        with self.assertRaises(ValueError):
            startup.complete_fastrpc_dependency(first, repaired, names)
        with self.assertRaises(ValueError):
            startup.complete_fastrpc_dependency(first, second, names | {"absent.ko"})


if __name__ == "__main__":
    unittest.main()
