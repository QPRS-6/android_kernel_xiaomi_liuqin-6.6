#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-only
"""No target I/O: corrupted/interrupted console data never becomes evidence."""
import base64
import hashlib
from pathlib import Path
import subprocess
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import display_console_frames as frames

NONCE = "0123456789abcdef0123456789abcdef"
BOOT = "12345678-1234-4234-8234-123456789abc"


def encoded(payload, name="guard", nonce=NONCE, boot=BOOT, status=0):
    value = base64.b64encode(payload)
    chunks = [value[i:i + frames.CHUNK_BYTES] for i in range(0, len(value), frames.CHUNK_BYTES)] or [b""]
    checksum = hashlib.sha256(payload).hexdigest()
    return [frames.RS + f"LQF1|{nonce}|{name}|{boot}|{i}|{len(chunks)}|{status}|{checksum}|".encode() +
            chunk + frames.US + b"\n" for i, chunk in enumerate(chunks)]


class DisplayConsoleFramesTests(unittest.TestCase):
    def test_one_frame_decodes_exact_bytes(self):
        payload = b"uid=2000\ndevice=liuqin\nslot=_a\n"
        result = frames.decode(b"".join(encoded(payload)), NONCE, "guard", BOOT)
        self.assertEqual(result["payload"], payload)
        self.assertEqual(result["returncode"], 0)
        self.assertEqual(result["sha256"], hashlib.sha256(payload).hexdigest())

    def test_noise_only_outside_records_is_allowed(self):
        payload = bytes(range(256)) * 12
        parts = encoded(payload)
        data = b"[    1.000][ T1] printk\n".join(parts)
        self.assertEqual(frames.decode(data, NONCE, "guard")["payload"], payload)

    def test_actual_echo_is_not_a_record(self):
        command = frames.command(NONCE, "guard", "id -u")
        self.assertNotIn(frames.RS, command)
        self.assertIsNone(frames.decode(b"console:/ $ " + command, NONCE, "guard"))

    def test_incomplete_record_is_not_returned(self):
        data = encoded(b"uid=2000")[0]
        self.assertIsNone(frames.decode(data[:data.index(frames.US)], NONCE, "guard"))

    def test_incomplete_multiframe_is_not_returned(self):
        parts = encoded(b"x" * 1200)
        self.assertIsNone(frames.decode(parts[0], NONCE, "guard"))

    def test_missing_first_record_rejected(self):
        parts = encoded(b"x" * 1200)
        with self.assertRaisesRegex(ValueError, "missing/duplicate/out-of-order"):
            frames.decode(b"".join(parts[1:]), NONCE, "guard")

    def test_duplicate_record_rejected(self):
        parts = encoded(b"x" * 1200)
        with self.assertRaisesRegex(ValueError, "missing/duplicate/out-of-order"):
            frames.decode(parts[0] + b"".join(parts), NONCE, "guard")

    def test_out_of_order_record_rejected(self):
        parts = encoded(b"x" * 1200)
        with self.assertRaises(ValueError):
            frames.decode(parts[1] + parts[0], NONCE, "guard")

    def test_wrong_nonce_does_not_accept_old_result(self):
        self.assertIsNone(frames.decode(b"".join(encoded(b"old", nonce="f" * 32)), NONCE, "guard"))

    def test_wrong_section_does_not_accept_guard_for_query(self):
        self.assertIsNone(frames.decode(b"".join(encoded(b"old")), NONCE, "display_power"))

    def test_boot_change_rejected(self):
        with self.assertRaisesRegex(ValueError, "boot changed"):
            frames.decode(b"".join(encoded(b"ok")), NONCE, "guard", "aaaaaaaa-aaaa-4aaa-8aaa-aaaaaaaaaaaa")

    def test_boot_change_between_chunks_rejected(self):
        parts = encoded(b"x" * 1200)
        parts[1] = parts[1].replace(BOOT.encode(), b"aaaaaaaa-aaaa-4aaa-8aaa-aaaaaaaaaaaa")
        with self.assertRaisesRegex(ValueError, "identity/status/checksum changed"):
            frames.decode(b"".join(parts), NONCE, "guard")

    def test_valid_base64_corruption_is_caught_by_digest(self):
        data = encoded(b"abcd")[0].replace(b"YWJjZA==", b"ZWJjZA==")
        with self.assertRaisesRegex(ValueError, "checksum mismatch"):
            frames.decode(data, NONCE, "guard")

    def test_printk_inside_record_not_removed(self):
        data = encoded(b"abcd")[0].replace(b"YWJjZA==", b"YWJj[ 12.3] printk\nZA==")
        with self.assertRaisesRegex(ValueError, "invalid base64"):
            frames.decode(data, NONCE, "guard")

    def test_printk_inside_prefix_cannot_be_reconstructed(self):
        data = encoded(b"abcd")[0].replace(b"LQF1", b"LQ[ 12.3] printk\nF1")
        self.assertIsNone(frames.decode(data, NONCE, "guard"))

    def test_nonzero_query_status_preserved(self):
        result = frames.decode(b"".join(encoded(b"Permission denied", status=1)), NONCE, "guard")
        self.assertEqual(result["returncode"], 1)
        self.assertEqual(result["payload"], b"Permission denied")

    def test_status_change_between_chunks_rejected(self):
        parts = encoded(b"x" * 1200)
        parts[1] = parts[1].replace(b"|1|4|0|", b"|1|4|1|")
        with self.assertRaises(ValueError):
            frames.decode(b"".join(parts), NONCE, "guard")

    def test_noncanonical_or_invalid_integer_rejected(self):
        for replacement in (b"|00|1|0|", b"|-1|1|0|", b"|999999|1|0|"):
            with self.subTest(replacement=replacement), self.assertRaises(ValueError):
                frames.decode(encoded(b"abcd")[0].replace(b"|0|1|0|", replacement), NONCE, "guard")

    def test_transport_error_is_not_success(self):
        data = frames.RS + f"LQE1|{NONCE}|guard|checksum|127".encode() + frames.US
        with self.assertRaisesRegex(ValueError, "checksum failed: 127"):
            frames.decode(data, NONCE, "guard")

    def test_empty_payload_supported(self):
        result = frames.decode(b"".join(encoded(b"")), NONCE, "guard")
        self.assertEqual(result["payload"], b"")
        self.assertEqual(result["frame_count"], 1)

    def test_actual_host_shell_generates_valid_record_and_status(self):
        command = frames.command(NONCE, "guard", "printf 'read-only text'; (exit 7)")
        result = subprocess.run(["bash"], input=command, capture_output=True, timeout=5)
        self.assertEqual(result.returncode, 0, result.stderr)
        decoded = frames.decode(result.stdout, NONCE, "guard")
        self.assertEqual(decoded["payload"], b"read-only text")
        self.assertEqual(decoded["returncode"], 7)

    def test_actual_host_shell_long_utf8_payload(self):
        query = "for i in {1..200}; do printf '\\344\\270\\255\\346\\226\\207\\n'; done"
        result = subprocess.run(["bash"], input=frames.command(NONCE, "guard", query),
                                capture_output=True, timeout=5)
        self.assertEqual(result.returncode, 0, result.stderr)
        decoded = frames.decode(result.stdout, NONCE, "guard")
        self.assertGreater(decoded["frame_count"], 1)
        self.assertEqual(decoded["payload"], ("中文\n" * 200).rstrip("\n").encode())

    def test_external_printf_large_payload_never_exceeds_single_argument_limit(self):
        # Android mksh invokes toybox printf, unlike bash's usual builtin.
        query = "head -c 262144 /dev/zero | tr '\\000' x"
        command = b"enable -n printf\n" + frames.command(NONCE, "guard", query)
        result = subprocess.run(["bash"], input=command, capture_output=True, timeout=15)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertNotIn(b"Argument list too long", result.stderr)
        decoded = frames.decode(result.stdout, NONCE, "guard")
        self.assertEqual(decoded["payload"], b"x" * 262144)
        self.assertGreater(decoded["frame_count"], 1)

    def test_emitter_pipeline_failure_is_transport_error_not_empty_success(self):
        # Force only the payload-emitter printf to fail; record printf still works.
        prefix = b"printf() { if [ \"$1\" = '%s' ]; then return 7; fi; builtin printf \"$@\"; }\n"
        result = subprocess.run(["bash"], input=prefix + frames.command(NONCE, "guard", "echo text"),
                                capture_output=True, timeout=5)
        with self.assertRaisesRegex(ValueError, "checksum failed: 7"):
            frames.decode(result.stdout, NONCE, "guard")

    def test_names_cannot_inject_shell_code(self):
        for nonce, name in (("wrong", "guard"), (NONCE, "guard; reboot"), (NONCE, "a\n")):
            with self.subTest(nonce=nonce, name=name), self.assertRaises(ValueError):
                frames.command(nonce, name, "id")


if __name__ == "__main__":
    unittest.main()
