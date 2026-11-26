#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-only
"""Host bootstrap-schedule and real-metadata concurrency regression tests."""
from pathlib import Path
import sys
import unittest

KERNEL = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(KERNEL / "tools/liuqin"))
import init_rc_contract as contract
import v54_startup as startup


class V54StartupTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.original = (KERNEL / "dist/bringup-normal-qseecom-fs-release-v53-20261124-native-startup/provenance/handoff-plan/init.rc").read_bytes()

    def test_wrapper_does_not_wait_or_exec_before_system_bootstrap(self):
        text = startup.repaired_init(self.original).decode()
        report = startup.check_wrapper_schedule(text)
        self.assertEqual(report["actions"], ["early-init", "property:vendor.all.modules.ready=1",
                         "init", "early-fs", "fs", "property:sys.boot_completed=1"])
        self.assertEqual(report["services"], ["vendor.liuqin_wlan_load"])
        self.assertEqual(report["shell_commands"], [])
        self.assertNotIn("wait_for_prop vendor.all.modules.ready", text)
        self.assertNotIn("start vendor.modprobe", text)
        self.assertIn("remount bind ro nosuid nodev noexec", text)

    def test_both_stock_module_search_directories_have_same_readonly_source(self):
        text = startup.repaired_init(self.original).decode()
        self.assertIn("/dev/liuqin-module-handoff/modules /vendor_dlkm/lib/modules bind", text)
        self.assertIn("/dev/liuqin-module-handoff/modules /vendor/lib/modules bind", text)
        with self.assertRaises(ValueError):
            startup.check_wrapper_schedule(text.replace(
                "    mount none /dev/liuqin-module-handoff/modules /vendor/lib/modules bind\n", ""))

    def test_v53_premature_exec_and_wait_are_explicitly_rejected(self):
        with self.assertRaises(ValueError):
            startup.check_wrapper_schedule(self.original.decode())
        good = startup.repaired_init(self.original).decode()
        for command in ("wait_for_prop vendor.all.modules.ready 1", "exec_start premature",
                        "start premature", "wait /vendor/not-yet-ready"):
            text = good.replace("on early-init\n", "on early-init\n    " + command + "\n", 1)
            with self.subTest(command=command), self.assertRaises(ValueError):
                startup.check_wrapper_schedule(text)

    def test_saved_system_bootstrap_precedes_kernel_loader_and_its_gate(self):
        base = KERNEL / "dist/bringup-normal-policy-20261119/system-init-static-evidence/source-init.rc"
        vendor = KERNEL / "dist/bringup-normal-readonly-rec-20261119/normal-vendor-files-20261119-230428/init.qti.kernel.rc"
        report = startup.stock_bootstrap_contract(base.read_text(), vendor.read_text())
        self.assertEqual(report["stock_loader_wait_event"], "init")
        with self.assertRaises(ValueError):
            startup.stock_bootstrap_contract(base.read_text().replace("start ueventd", "# removed"), vendor.read_text())

    def test_only_original_stock_loader_owns_completion(self):
        text = startup.repaired_init(self.original).decode()
        self.assertNotIn("vendor_modprobe.sh", text)
        self.assertNotIn("service vendor.modprobe", text)
        self.assertNotIn("setprop vendor.all.modules.ready", text)
        self.assertNotIn("screen_brightness", text)
        self.assertIn("on property:sys.boot_completed=1", text)
        self.assertIn("start vendor.liuqin_wlan_load", text)

    def test_disjoint_suffix_after_real_shared_prefix(self):
        graph = {"base.ko": set(), "shared.ko": {"base.ko"}, "prefix.ko": {"shared.ko"},
                 "left.ko": {"shared.ko"}, "right.ko": {"shared.ko"},
                 "wlan.ko": {"left.ko", "right.ko"}}
        report = startup.stock_parallel_audit(graph, ["base.ko"],
                                            ("prefix.ko", "left.ko", "right.ko"))
        self.assertEqual(report["new_provider_overlap"], [])
        self.assertEqual(report["parallel_jobs"]["left.ko"]["new_modules"], ["left.ko"])
        with self.assertRaisesRegex(ValueError, "concurrent new provider"):
            startup.stock_parallel_audit(graph, ["base.ko"],
                                         ("base.ko", "left.ko", "right.ko"))

    def test_exact_roots_have_no_duplicate_deferred_wlan_or_bt_softdep_jobs(self):
        self.assertEqual(startup.STOCK_ROOTS[0], "qrtr-mhi.ko")
        self.assertEqual(len(startup.STOCK_ROOTS), len(set(startup.STOCK_ROOTS)))
        self.assertNotIn("btpower.ko", startup.STOCK_ROOTS)
        self.assertNotIn("bt_fm_slim.ko", startup.STOCK_ROOTS)
        self.assertNotIn("wlan.ko", startup.STOCK_ROOTS)
        self.assertIn("machine_dlkm.ko", startup.STOCK_ROOTS)
        self.assertIn("cnss2.ko", startup.STOCK_ROOTS)


if __name__ == "__main__":
    unittest.main()
