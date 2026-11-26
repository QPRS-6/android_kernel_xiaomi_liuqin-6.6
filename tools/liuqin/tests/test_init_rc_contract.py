#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-only
"""Host-only regression tests; native AOSP tokenizer is an independent oracle."""
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

KERNEL = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(KERNEL / "tools/liuqin"))
import init_rc_contract as contract


class InitRcContractTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory(prefix="liuqin-init-tokenizer-", dir="/tmp/opencode")
        cls.addClassCleanup(cls.tmp.cleanup)
        cls.root = Path(cls.tmp.name)
        cls.binary = cls.root / "tokenizer"
        subprocess.run(["g++", "-std=c++17", "-Wall", "-Wextra", "-Werror",
                        str(Path(__file__).with_name("init_rc_tokenizer_witness.cpp")),
                        "-o", str(cls.binary)], capture_output=True, text=True,
                       timeout=30, check=True)

    def native(self, text):
        path = self.root / "fixture.rc"
        path.write_text(text)
        result = subprocess.run([str(self.binary), str(path)], capture_output=True,
                                text=True, timeout=10, check=True)
        return result.stdout

    def test_literal_quote_encoding_matches_native_tokenizer(self):
        script = 'set -eu; p0=$!; wait "$p0"; printf \'%s\\n\' "$p0"'
        word = contract.exec_shell_word(script)
        line = "    exec u:r:vendor_modprobe:s0 root root system -- /vendor/bin/sh -c " + word
        text = "on early-init\n" + line + "\non property:sys.boot_completed=1\n    write /dev/kmsg checked\n"
        report = contract.validate(text)
        self.assertEqual(report["shell_commands"][0]["script"], script)
        native = self.native(text)
        self.assertIn("EOF pending_arguments=0 actions=2 imports=0", native)
        encoded = contract.tokenize(line)[0].args[-1]
        self.assertIn("  [8] " + encoded.replace("\\", "\\\\"), native)

    def test_backslashes_inside_quotes_are_not_shell_or_json_escapes(self):
        with self.assertRaisesRegex(contract.RcContractError, "unterminated quoted"):
            contract.tokenize('on boot\n    exec /vendor/bin/sh -c "wait \\"$p0\\""\n')

    def test_two_pass_expansion_requires_four_dollars_for_exec(self):
        value = "p0=$$$$!; wait $$$$p0"
        self.assertEqual(contract.expand_props(contract.expand_props(value)), "p0=$!; wait $p0")
        with self.assertRaises(contract.RcContractError):
            contract.expand_props(contract.expand_props("p0=$$!"))

    def test_missing_property_and_unescaped_shell_variable_are_errors(self):
        for text in ("$v", "$(cat /sys/something)", "${missing}", "${missing:-}", "${}"):
            with self.subTest(text=text), self.assertRaises(contract.RcContractError):
                contract.expand_props(text)
        self.assertEqual(contract.expand_props("${level}", {"level": "307"}), "307")
        self.assertEqual(contract.expand_props("${level:-307}"), "307")

    def test_extra_shell_argument_is_not_silently_accepted(self):
        with self.assertRaisesRegex(contract.RcContractError, "ONE argument"):
            contract.validate('on boot\n    exec -- /vendor/bin/sh -c "echo test" extra\n')

    def test_shell_syntax_check_never_executes_script(self):
        target = self.root / "must-not-exist"
        script = "touch " + str(target)
        contract.validate("on boot\n    exec -- /vendor/bin/sh -c " + contract.exec_shell_word(script) + "\n")
        self.assertFalse(target.exists())

    def test_double_semicolon_cannot_be_packaged(self):
        with self.assertRaisesRegex(contract.RcContractError, "shell syntax"):
            contract.validate('on boot\n    exec -- /vendor/bin/sh -c "true; ; true"\n')

    def test_comments_and_line_continuations_match_native(self):
        text = ('# retained\non boot\n    exec -- /vendor/bin/modprobe ' +
                '\\\n' + '            -d /vendor_dlkm/lib/modules -a cnss2.ko\n')
        rows = contract.tokenize(text)
        self.assertEqual(rows[1].args, ("exec", "--", "/vendor/bin/modprobe", "-d",
                                       "/vendor_dlkm/lib/modules", "-a", "cnss2.ko"))
        native = self.native(text)
        self.assertIn("EOF pending_arguments=0 actions=1 imports=0", native)

    def test_real_v52_is_rejected_and_native_witnesses_swallowed_tail(self):
        path = KERNEL / "dist/host-v45-fastrpc-review-20261124-01/v52-handoff-plan/init.rc"
        text = path.read_text()
        with self.assertRaisesRegex(contract.RcContractError, "unterminated quoted"):
            contract.validate(text)
        self.assertIn("EOF pending_arguments=212 actions=1 imports=6", self.native(text))


if __name__ == "__main__":
    unittest.main()
