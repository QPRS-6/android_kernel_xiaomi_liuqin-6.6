#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-only
"""Test the display-only profile using the proven guarded transport fixtures."""
import subprocess
import unittest
from unittest.mock import patch

import test_fs_preflight_query as fixtures
import query_display_state as display


class DisplayStateQueryTests(fixtures.FsPreflightQueryTests):
    def setUp(self):
        self.original_query = fixtures.query
        fixtures.query = display.transport
        self.addCleanup(setattr, fixtures, "query", self.original_query)
        super().setUp()

    def test_denied_fstab_stops_before_wrapper_and_labels(self):
        # This profile never requests the fstab; use its first section instead.
        self.codes["display_identity"] = 1
        with self.fixtures():
            result = display.run(self.output)
        self.assertEqual(result["status"], "query_error")
        self.assertEqual(result["attempted_sections"], ["display_identity"])

    def test_deadline_and_missing_executed_status_stop_without_next_query(self):
        from unittest.mock import patch
        with self.fixtures(), patch.object(display.transport.registry, "command_status", side_effect=ValueError("missing status")):
            result = display.run(self.output)
        self.assertEqual(result["attempted_sections"], ["display_identity"])
        self.assertEqual(result["status"], "query_error")

    def test_commands_are_readonly_no_firmware_properties_key_or_hal_calls(self):
        for name, command in display.QUERIES:
            with self.subTest(name=name):
                for forbidden in ("setprop", "setenforce", "nsenter", "su ", "reboot", "erase", "format",
                                  "/metadata", "/data/", "firmware", "lshal", "service call", "modprobe", " >"):
                    self.assertNotIn(forbidden, command)
                checked = subprocess.run(["bash", "-n"], input=command, text=True, capture_output=True, timeout=5)
                self.assertEqual(checked.returncode, 0, checked.stderr)
        self.assertEqual(display.PROPERTIES, ("sys.boot_completed", "init.svc.surfaceflinger", "init.svc.bootanim",
                          "init.svc.zygote", "init.svc.zygote_secondary", "init.svc.adbd",
                          "init.svc.hwservicemanager", "init.svc.servicemanager"))
        self.assertEqual(dict(display.QUERIES)["display_registry_list"], "/system/bin/timeout -s TERM -k 2 8 /system/bin/dumpsys -l")

    def test_power_read_failure_has_no_write_or_fallback(self):
        self.codes["display_power_status"] = 1
        with self.fixtures():
            result = display.run(self.output)
        self.assertEqual(result["status"], "query_error")
        self.assertFalse(result["privilege_escalation"])
        self.assertEqual(result["section_returncodes"]["display_power_status"], 1)

    def test_original_fs_profile_is_not_mutated(self):
        import query_fs_preflight
        self.assertEqual(query_fs_preflight.QUERIES[0][0], "fs_enforcing")
        self.assertNotEqual(query_fs_preflight.QUERIES, display.QUERIES)

    def test_interleaved_prompt_after_CR_is_preserved(self):
        text = '[  272.173478] avc: den\rconsole:/ $ ied { search }\n'
        self.assertTrue(display.console_prompt(text))
        self.assertFalse(display.console_prompt(text.replace("\r", "")))

    def test_inline_unrelated_prompt_is_not_accepted(self):
        for text in ("kernel text console:/ $ ", "login: ", "other:/ $ ", "console:/data $ "):
            self.assertFalse(display.console_prompt(text))

    def test_read_until_does_not_strip_CR_before_prompt(self):
        raw = bytearray()
        payload = b"[  272.1] avc: den\rconsole:/ $ ied\n"
        with patch.object(display.select, "select", return_value=([42], [], [])), \
                patch.object(display.os, "read", return_value=payload):
            content = display.read_until(42, display.console_prompt, raw, 1)
        self.assertEqual(bytes(raw), payload)
        self.assertIn("\rconsole:/ $ ", content)

    def test_nonce_guard_still_requires_exact_device_build_and_uid(self):
        with self.assertRaises(ValueError):
            display.framing.validate_identity("uid=0\ndevice=liuqin\nslot=_b\nkernel=6.6.144-android15-QPRS-4k #176", 176)

    def test_original_query_prompt_parser_is_not_mutated(self):
        import query_usb_console
        self.assertIsNot(query_usb_console.console_prompt, display.framing.console_prompt)


if __name__ == "__main__":
    unittest.main()
