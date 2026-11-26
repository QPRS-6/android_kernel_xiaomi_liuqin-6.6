# SPDX-License-Identifier: GPL-2.0-only
"""Common host shims for production QSEECom C tests; never access a device."""
import os
from pathlib import Path
import re
import shlex
import subprocess
import tempfile

KERNEL = Path(__file__).resolve().parents[3]
DRIVER = KERNEL / "drivers/misc/qseecom"


def production_function(text, signature):
    """Extract a function definition, never the first later body of a prototype."""
    start = 0
    while True:
        start = text.index(signature, start)
        body = text.index("{", start)
        semicolon = text.find(";", start, body)
        if semicolon >= 0:
            start = semicolon + 1
            continue
        depth, end = 1, body + 1
        while depth:
            depth += (text[end] == "{") - (text[end] == "}")
            end += 1
        return text[start:end] + "\n"


def without_includes(text):
    return re.sub(r"^\s*#include[^\n]*\n", "", text, flags=re.M)


def wire_headers():
    prefix = r"""
#include <stdint.h>
#include <stddef.h>
#include <stdbool.h>
#include <sys/ioctl.h>
#include <string.h>
#include <errno.h>
typedef uint8_t __u8;
typedef uint32_t __u32;
typedef int32_t __s32;
typedef uint64_t __u64;
typedef uint32_t compat_ulong_t;
typedef int32_t compat_long_t;
typedef uint32_t compat_uptr_t;
typedef uint32_t compat_uint_t;
typedef int32_t compat_int_t;
#define IS_ENABLED(x) (x)
#define CONFIG_COMPAT 1
#define __user
#define ENOIOCTLCMD 515
"""
    return (prefix + without_includes((KERNEL / "include/uapi/linux/qseecom.h").read_text())
            + without_includes((DRIVER / "qseecom_compat.h").read_text()))


class NativeTest:
    @classmethod
    def compile(cls, source, prefix, extra_flags=()):
        cls.tmp = tempfile.TemporaryDirectory(prefix=prefix, dir="/tmp/opencode")
        cls.addClassCleanup(cls.tmp.cleanup)
        path = Path(cls.tmp.name) / "production.c"
        path.write_text(source)
        cls.binary = Path(cls.tmp.name) / "production"
        command = shlex.split(os.environ.get("HOSTCC", "cc")) + [
            "-std=gnu11", "-g", "-O1", "-Wall", "-Wextra",
            "-fsanitize=address,undefined", "-fno-omit-frame-pointer",
            *extra_flags, str(path), "-o", str(cls.binary)]
        result = subprocess.run(command, capture_output=True, text=True, timeout=30)
        if result.returncode:
            raise AssertionError("production functions failed to compile:\n" + result.stderr)

    def check(self, case):
        result = subprocess.run([str(self.binary), case], capture_output=True,
                                text=True, timeout=10)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(result.stdout.strip(), "ok")
