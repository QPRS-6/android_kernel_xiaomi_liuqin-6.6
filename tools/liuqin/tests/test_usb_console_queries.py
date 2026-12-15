#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0
"""Read-only command list, completion framing and independent identity guards."""
from pathlib import Path
import errno
import json
import re
import sys
import tempfile
import unittest
from unittest.mock import patch

KERNEL = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(KERNEL / "tools/liuqin"))
import query_usb_console as query
from capture_usb_console import Console


class UsbConsoleQueryTests(unittest.TestCase):
    def identity(self, device="liuqin", slot="_a", uid="2000", build=164):
        return (f"uid={uid}\ndevice={device}\nslot={slot}\n"
                f"kernel=Linux localhost 6.6.144-android15-QPRS-4k #{build} SMP PREEMPT timestamp aarch64\n")

    def test_expected_product_slot_build_and_shell_user(self):
        fields = query.validate_identity(self.identity(), 164)
        self.assertEqual(fields["device"], "liuqin")
        self.assertEqual(fields["slot"], "_a")
        query.validate_identity(self.identity(uid="0"), 164)

    def test_wrong_or_incomplete_identity_refused(self):
        for text in (self.identity(device="other"), self.identity(slot="_b"),
                     self.identity(uid="12345"), self.identity(build=163),
                     self.identity().replace("6.6.144-android15-QPRS-4k", "5.10.0"), ""):
            with self.subTest(text=text), self.assertRaises(ValueError):
                query.validate_identity(text, 164)

    def test_duplicate_identity_field_refused(self):
        with self.assertRaisesRegex(ValueError, "duplicate"):
            query.validate_identity(self.identity() + "slot=_a\n", 164)

    def test_partial_send_count_is_retained_on_error(self):
        report = {"bytes_sent": 0}
        with patch.object(query.select, "select", return_value=([], [42], [])), \
                patch.object(query.os, "write", side_effect=[3, OSError("disconnected")]), \
                self.assertRaises(OSError):
            query.write_all(42, b"readonly", report)
        self.assertEqual(report["bytes_sent"], 3)

    def test_query_cleanup_termios_error_does_not_hide_primary_error_or_log(self):
        console = Console("ttyACM0", "6-1", "2e5e4cfd", "0525", "a4a7")
        with tempfile.TemporaryDirectory(prefix="liuqin-query-cleanup-", dir="/tmp/opencode") as temporary:
            output = Path(temporary)
            with patch.object(query, "find_consoles", return_value=[console]), \
                    patch.object(query.os, "open", return_value=42), \
                    patch.object(query, "make_raw", return_value=[]), \
                    patch.object(query.os, "close") as closer, \
                    patch.object(query.select, "select", return_value=([], [42], [])), \
                    patch.object(query.os, "write", return_value=2) as write, \
                    patch.object(query, "read_until", side_effect=TimeoutError("no prompt")), \
                    patch.object(query, "restore_without_echo", side_effect=query.termios.error(errno.EIO, "removed tty")):
                report = query.run(output, "6-1", 167, "handoff")
            closer.assert_called_once_with(42)
            write.assert_called_once_with(42, b"\x15\n")
            self.assertEqual(report["status"], "query_error")
            self.assertEqual(report["error"], "no prompt")
            self.assertEqual(report["bytes_sent"], 2)
            self.assertIn("removed tty", report["host_tty_restore_error"])
            self.assertEqual(json.loads((output / "query.json").read_text()), report)
            self.assertEqual((output / "session.log").read_bytes(), b"")

    def test_query_termios_setup_failure_closes_fd_and_publishes_report(self):
        console = Console("ttyACM0", "6-1", "2e5e4cfd", "0525", "a4a7")
        with tempfile.TemporaryDirectory(prefix="liuqin-query-setup-", dir="/tmp/opencode") as temporary:
            output = Path(temporary)
            with patch.object(query, "find_consoles", return_value=[console]), \
                    patch.object(query.os, "open", return_value=42), \
                    patch.object(query, "make_raw", side_effect=query.termios.error(errno.EIO, "setup failed")), \
                    patch.object(query.os, "close") as closer, \
                    patch.object(query.os, "write") as write:
                report = query.run(output, "6-1", 167)
            closer.assert_called_once_with(42)
            write.assert_not_called()
            self.assertEqual(report["status"], "query_error")
            self.assertEqual(report["bytes_sent"], 0)
            self.assertIn("setup failed", report["error"])
            self.assertEqual(json.loads((output / "query.json").read_text()), report)

    def test_android_console_status_prefixes_are_recognized(self):
        for text in ("console:/ $ ", "2|console:/ $ ", "130|console:/ # ",
                     "[kernel message]\r\n2|console:/ $ "):
            with self.subTest(text=text):
                self.assertTrue(query.console_prompt(text))

    def test_unrelated_prompt_or_inline_kernel_text_is_not_accepted(self):
        for text in ("other:/ $ ", "console:/data $ ", "kernel text console:/ $ ",
                     "2console:/ $ ", "login: "):
            with self.subTest(text=text):
                self.assertFalse(query.console_prompt(text))

    def test_exact_executed_markers_extract_section(self):
        text = "console:/ $ echo command\r\n__LIUQIN_RO_nonce_guard_BEGIN__\r\n" + self.identity() + "__LIUQIN_RO_nonce_guard_END__\r\nconsole:/ $ "
        self.assertEqual(query.section(text, "nonce", "guard"), self.identity().rstrip("\n"))

    def test_marker_in_command_echo_is_not_completion(self):
        text = "printf '__LIUQIN_RO_nonce_guard_BEGIN__\\n'\nprintf '__LIUQIN_RO_nonce_guard_END__\\n'\n"
        self.assertIsNone(query.section(text, "nonce", "guard"))

    def test_wrong_nonce_or_missing_end_refused(self):
        text = "__LIUQIN_RO_other_guard_BEGIN__\ndata\n__LIUQIN_RO_other_guard_END__\n"
        self.assertIsNone(query.section(text, "nonce", "guard"))
        self.assertIsNone(query.section("__LIUQIN_RO_nonce_guard_BEGIN__\ndata\n", "nonce", "guard"))

    def test_query_list_contains_no_mutating_or_escalating_command(self):
        text = "\n".join(commands for entries in query.PROFILES.values() for _, commands in entries)
        for command in ("setprop", "setenforce", "mount ", "umount", "insmod", "modprobe",
                        "reboot", "su ", "dd ", "rm ", "chmod", "chown", "erase", ">"):
            with self.subTest(command=command):
                if command == ">":
                    self.assertNotIn(command, text)
                else:
                    self.assertIsNone(re.search(r"(?:^|\n|\||;)\s*" + re.escape(command.strip()) + r"\b", text))
        self.assertIn("sys.boot_completed", text)
        self.assertIn("cat /proc/mounts", text)
        self.assertIn("ps -A", text)
        self.assertIn("logcat -b all -d -t 800", text)
        self.assertEqual(len(query.QUERIES), 9)

    def test_startup_profile_is_read_only_and_bounds_config_output(self):
        text = "\n".join(commands for _, commands in query.STARTUP_QUERIES)
        self.assertIn("ro.cold_boot_done", text)
        self.assertIn("/dev/.coldboot_done", text)
        self.assertIn("head -n 220", text)
        self.assertIn("logcat -b kernel -d -t 2000", text)
        self.assertEqual(len(query.STARTUP_QUERIES), 7)

    def test_module_profile_observes_readiness_without_setting_it(self):
        text = "\n".join(commands for _, commands in query.MODULE_QUERIES)
        self.assertIn("getprop vendor.all.modules.ready", text)
        self.assertIn("cat /proc/modules", text)
        self.assertIn("cat /vendor/etc/init/hw/init.qti.kernel.rc", text)
        self.assertIn("grep '^vermagic='", text)
        self.assertNotIn("setprop vendor.all.modules.ready", text)
        self.assertEqual(set(query.PROFILES), {"basic", "startup", "modules", "handoff", "stability", "vendor_access", "boot_route"})

    def test_handoff_profile_observes_guard_and_fstab_without_release_or_mount(self):
        text = "\n".join(commands for _, commands in query.HANDOFF_QUERIES)
        self.assertIn("getprop sys.liuqin.fs_guard_release", text)
        self.assertIn("cat /vendor/etc/fstab.qcom", text)
        self.assertIn("cat /proc/1/mountinfo", text)
        self.assertIn("logcat -b kernel -d -t 5000", text)
        self.assertNotIn("setprop", text)
        self.assertNotIn("setenforce", text)
        self.assertNotIn("nsenter", text)
        self.assertEqual(len(query.HANDOFF_QUERIES), 9)

    def test_stability_profile_measures_boot_id_and_uptime_without_reboot(self):
        text = "\n".join(commands for _, commands in query.STABILITY_QUERIES)
        self.assertIn("cat /proc/sys/kernel/random/boot_id", text)
        self.assertIn("cat /proc/uptime", text)
        self.assertIn("ls -la /sys/fs/pstore", text)
        self.assertIn("logcat -b kernel -d -t 1200", text)
        self.assertNotIn("reboot", text)
        self.assertNotIn("setprop", text)
        self.assertEqual(len(query.STABILITY_QUERIES), 4)

    def test_vendor_access_profile_reads_exact_failed_paths_labels_and_mounts(self):
        text = "\n".join(commands for _, commands in query.VENDOR_ACCESS_QUERIES)
        for path in ("/vendor/apex", "/vendor/etc/ueventd.rc", "/vendor/etc/fstab.qcom",
                     "/vendor/bin/vendor_modprobe.sh", "/proc/1/mountinfo"):
            with self.subTest(path=path):
                self.assertIn(path, text)
        self.assertIn("ls -ldZ", text)
        self.assertIn("sha256sum", text)
        self.assertIn("getenforce", text)
        self.assertIn("logcat -b kernel -d -t 1500", text)
        self.assertNotIn("nsenter", text)
        self.assertNotIn("/proc/1/root", text)
        self.assertEqual(len(query.VENDOR_ACCESS_QUERIES), 6)

    def test_vendor_bootstrap_contract_reads_original_service_rc_without_starting_it(self):
        commands = dict(query.VENDOR_ACCESS_QUERIES)["vendor_access_bootstrap_rc"]
        self.assertEqual(commands, "cat /system/etc/init/apexd.rc\nhead -n 150 /system/etc/init/hw/init.rc")
        self.assertNotIn("start ", commands)
        self.assertNotIn("setprop", commands)
        self.assertNotIn("/system/bin/apexd", commands)

    def test_boot_route_profile_observes_current_namespace_not_bcb_or_keys(self):
        commands = "\n".join(command for _, command in query.BOOT_ROUTE_QUERIES)
        self.assertIn("sha256sum /init /system/bin/init /system/bin/logd", commands)
        self.assertIn("readlink /proc/1/exe", commands)
        self.assertIn("cat /proc/1/mountinfo", commands)
        self.assertIn("getprop ro.build.version.sdk", commands)
        self.assertIn("getprop sys.liuqin.fs_guard_release", commands)
        self.assertIn("interface .*IKeymaster", commands)
        self.assertIn("head -n 120", commands)
        for forbidden in ("setprop", "nsenter", "/proc/1/root", "/dev/block/by-name/misc",
                          "/data", "/metadata", "start ", "mount ", "reboot"):
            self.assertNotIn(forbidden, commands)
        self.assertEqual(len(query.BOOT_ROUTE_QUERIES), 8)

    def test_wrapping_only_adds_output_markers(self):
        data = query.wrapped("nonce", "identity", "id\nuname -a").decode()
        self.assertEqual(data, "printf '__LIUQIN_RO_nonce_identity_BEGIN__\\n'\nid\nuname -a\nprintf '__LIUQIN_RO_nonce_identity_END__\\n'\n")


if __name__ == "__main__":
    unittest.main()
