#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0
"""Disabled setup_arch white-bar probes must not even map splash memory."""
import os
from pathlib import Path
import re
import shlex
import subprocess
import tempfile
import unittest

from test_geni_binding import function_source

KERNEL = Path(__file__).resolve().parents[3]


class EarlyBarsTests(unittest.TestCase):
    def test_disabled_before_any_memory_mapping(self):
        source = (KERNEL / "arch/arm64/kernel/setup.c").read_text()
        header = (KERNEL / "include/linux/liuqin_fbtext.h").read_text()
        flag = re.search(r"^#define\s+LIUQIN_FB_BOOT_BARS\s+[^\n]+", header, re.M).group()
        defines = "\n".join(re.findall(r"^#define\s+LIUQIN_FB_[A-Z_]+\s+[^\n]+", source, re.M))
        body = function_source(source, "static void __init liuqin_mark_line(")
        body += function_source(source, "static void __init liuqin_mark(")
        shim = r"""
#include <assert.h>
#include <stdint.h>
#include <stdlib.h>
#include <string.h>
typedef uint32_t u32;
#define __init
static void *early_memremap(unsigned long address, unsigned long size)
{ (void)address; (void)size; abort(); }
static void early_memunmap(void *address, unsigned long size)
{ (void)address; (void)size; abort(); }
"""
        cases = "int main(void) { liuqin_mark(8); liuqin_mark(9); liuqin_mark(10); liuqin_mark_line(); return 0; }\n"
        with tempfile.TemporaryDirectory(prefix="liuqin-early-bars-") as temp:
            temp = Path(temp)
            path, binary = temp / "bars.c", temp / "bars-test"
            path.write_text(shim + flag + "\n" + defines + "\n" + body + cases)
            result = subprocess.run(shlex.split(os.environ.get("HOSTCC", "cc")) +
                                    ["-std=gnu11", "-O1", "-g", "-fsanitize=address,undefined",
                                     str(path), "-o", str(binary)], capture_output=True, text=True)
            self.assertEqual(result.returncode, 0, result.stderr)
            result = subprocess.run([str(binary)], capture_output=True, text=True)
            self.assertEqual(result.returncode, 0, result.stderr)
