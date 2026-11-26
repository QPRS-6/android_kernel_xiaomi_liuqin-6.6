#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0
"""Host configuration guards, not evidence of USB enumeration or boot success."""
from pathlib import Path
import sys
import unittest

KERNEL = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(KERNEL / "tools/liuqin"))
from usb_console_cmdline import enable_usb_console


# Independent expected configuration/parameters, not generated from the helper.
CONFIG = """CONFIG_USB_GADGET=y
CONFIG_USB_LIBCOMPOSITE=y
CONFIG_USB_U_SERIAL=y
CONFIG_USB_F_ACM=y
CONFIG_U_SERIAL_CONSOLE=y
CONFIG_USB_G_SERIAL=y
CONFIG_U_SERIAL_CONSOLE_BUF_SIZE=1048576
CONFIG_LOG_BUF_SHIFT=20
"""
SUFFIX = ("console=ttyGS0 g_serial.use_acm=1 g_serial.n_ports=1 "
          "g_serial.iSerialNumber=2e5e4cfd ignore_loglevel")


class UsbConsoleTests(unittest.TestCase):
    def test_existing_cmdline_and_preferred_console_preserved(self):
        before = "console=ttynull console=ttyMSM0,115200n8 enforcing=0 console=tty0"
        self.assertEqual(enable_usb_console(CONFIG, before), before + " " + SUFFIX)

    def test_empty_cmdline(self):
        self.assertEqual(enable_usb_console(CONFIG, ""), SUFFIX)

    def test_ignore_loglevel_not_duplicated(self):
        result = enable_usb_console(CONFIG, "ignore_loglevel console=tty0")
        self.assertEqual(result.split().count("ignore_loglevel"), 1)

    def test_missing_disabled_or_modular_requirements_refused(self):
        keys = ("USB_GADGET", "USB_LIBCOMPOSITE", "USB_U_SERIAL", "USB_F_ACM",
                "U_SERIAL_CONSOLE", "USB_G_SERIAL")
        for key in keys:
            line = f"CONFIG_{key}=y\n"
            for replacement in ("", f"CONFIG_{key}=m\n", f"# CONFIG_{key} is not set\n"):
                with self.subTest(key=key, replacement=replacement), self.assertRaises(ValueError):
                    enable_usb_console(CONFIG.replace(line, replacement), "console=tty0")

    def test_duplicate_config_values_refused(self):
        for extra in ("CONFIG_USB_G_SERIAL=y\n", "# CONFIG_USB_G_SERIAL is not set\n"):
            with self.subTest(extra=extra), self.assertRaisesRegex(ValueError, "duplicate"):
                enable_usb_console(CONFIG + extra, "")

    def test_small_invalid_or_missing_buffers_refused(self):
        for replacement in ("8192", "0", "-1", "invalid", "2097152"):
            with self.subTest(fifo=replacement), self.assertRaises(ValueError):
                enable_usb_console(CONFIG.replace("=1048576", "=" + replacement), "")
        for replacement in ("17", "26", "invalid"):
            with self.subTest(log=replacement), self.assertRaises(ValueError):
                enable_usb_console(CONFIG.replace("=20", "=" + replacement), "")
        with self.assertRaises(ValueError):
            enable_usb_console(CONFIG.replace("CONFIG_LOG_BUF_SHIFT=20\n", ""), "")

    def test_conflicting_gadget_or_console_parameters_refused(self):
        for argument in ("console=ttyGS0", "console=ttyGS1,115200", "g_serial.enable=0",
                         "g_serial.use_acm=0", "g_serial.iSerialNumber=other"):
            with self.subTest(argument=argument), self.assertRaisesRegex(ValueError, "existing"):
                enable_usb_console(CONFIG, "console=tty0 " + argument)

    def test_invalid_or_oversize_cmdline_refused(self):
        for before in ("cmd\0line", "cmd\nline", "cmd\rline", "x" * 2048):
            with self.subTest(before=before[:20]), self.assertRaises(ValueError):
                enable_usb_console(CONFIG, before)

    def test_no_androidboot_or_insecure_cpu_options_added(self):
        result = enable_usb_console(CONFIG, "fw_devlink=permissive")
        self.assertNotIn("androidboot", result)
        for token in ("nokaslr", "arm64.nopauth", "arm64.nobti", "best_effort"):
            self.assertNotIn(token, result)

    def test_console_buffer_default_does_not_enable_gadget(self):
        kconfig = (KERNEL / "drivers/usb/gadget/Kconfig").read_text()
        block = kconfig.split("config U_SERIAL_CONSOLE_BUF_SIZE\n", 1)[1].split("\nsource ", 1)[0]
        self.assertIn("depends on U_SERIAL_CONSOLE", block)
        self.assertIn("range 8192 1048576", block)
        self.assertIn("default 8192", block)
        self.assertNotIn("select USB_G_SERIAL", block)
        source = (KERNEL / "drivers/usb/gadget/function/u_serial.c").read_text()
        self.assertIn("#define GS_CONSOLE_BUF_SIZE\tCONFIG_U_SERIAL_CONSOLE_BUF_SIZE", source)
        self.assertIn("kfifo_alloc(&cons->buf, GS_CONSOLE_BUF_SIZE, GFP_KERNEL)", source)
        self.assertIn("cons->console.flags = CON_PRINTBUFFER;", source)
        self.assertRegex(source, r"if \(!ret && !\*line_num\)\s+gs_console_init\(")

    def test_packing_is_opt_in_and_uses_checked_config(self):
        source = (KERNEL / "pack-liuqin.sh").read_text()
        self.assertIn('"${USB_SERIAL_CONSOLE:-0}" = 1', source)
        self.assertIn('"${TOOLS}/usb_console_cmdline.py"', source)
        self.assertIn('"${DIST_DIR}/kernel.config" "${VB_CMDLINE}"', source)
        self.assertLess(source.index('"${CONSOLE_TTY0:-1}"'), source.index('"${USB_SERIAL_CONSOLE:-0}"'))


if __name__ == "__main__":
    unittest.main()
