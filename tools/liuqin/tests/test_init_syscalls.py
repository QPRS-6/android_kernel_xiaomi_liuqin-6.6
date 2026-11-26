#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0
"""Test PID 1 diagnostics with the actual arm64 syscall entry function.

The dispatcher is mocked, including a non-returning exit, so these tests do not
execute any host syscall or need a device. The production entry code is compiled
unchanged with AddressSanitizer and UndefinedBehaviorSanitizer.
"""
import os
from pathlib import Path
import shlex
import subprocess
import tempfile
import unittest


KERNEL = Path(__file__).resolve().parents[3]

SHIM = r"""
#include <assert.h>
#include <errno.h>
#include <setjmp.h>
#include <stdarg.h>
#include <stdbool.h>
#include <stdio.h>
#include <string.h>

#define unlikely(x) (x)
#define IS_ENABLED(option) (option)
#define CONFIG_DEBUG_RSEQ 0
#define _TIF_SYSCALL_WORK 1
#define _TIF_MTE_ASYNC_FAULT 2
#define _TIF_SINGLESTEP 4
#define NO_SYSCALL (-1)
#define MAX_ERRNO 4095
#define ERESTARTNOINTR 513
#define __NR_exit 93
#define __NR_exit_group 94
#define __NR_execve 221
#define __NR_finit_module 273
#define __NR_execveat 281
#define __NR_newfstatat 79
#define __NR_recvmsg 212

struct pt_regs {
    unsigned long regs[31];
    unsigned long orig_x0;
    int syscallno;
};
typedef void (*syscall_fn_t)(void);
static struct { int tgid; } task = { 1 };
#define current (&task)
static bool compat;
static bool is_compat_task(void) { return compat; }
static unsigned long flags;
static unsigned long read_thread_flags(void) { return flags; }
static int trace_scno = -2;
static unsigned long trace_arg;
static int syscall_trace_enter(struct pt_regs *regs)
{
    if (trace_scno != -2) {
        regs->regs[0] = trace_arg;
        return trace_scno;
    }
    return regs->syscallno;
}
static void syscall_trace_exit(struct pt_regs *regs) { (void)regs; }
#define syscall_set_return_value(task, regs, error, value) \
    ((regs)->regs[0] = (error) ? (error) : (value))

static char captured[1024];
static void capture(const char *format, ...)
{
    va_list args;
    size_t len = strlen(captured);
    va_start(args, format);
    vsnprintf(captured + len, sizeof(captured) - len, format, args);
    va_end(args);
}
#define pr_info(...) capture(__VA_ARGS__)
static int notes, last_scno;
static long last_ret;
static void liuqin_fb_note_syscall(int scno, long ret)
{
    notes++;
    last_scno = scno;
    last_ret = ret;
}

static long mock_ret;
static bool no_return;
static int dispatched;
static jmp_buf exit_target;
static void invoke_syscall(struct pt_regs *regs, int scno, int sc_nr,
                           const syscall_fn_t table[])
{
    (void)scno;
    (void)sc_nr;
    (void)table;
    dispatched++;
    if (no_return)
        longjmp(exit_target, 1);
    regs->regs[0] = mock_ret;
}
"""

CASES = r"""
static void returning_call(int scno, long ret)
{
    struct pt_regs regs = { 0 };
    mock_ret = ret;
    el0_svc_common(&regs, scno, 512, NULL);
    assert(dispatched == 1);
}

static void exiting_call(int scno)
{
    struct pt_regs regs = { 0 };
    regs.regs[0] = 127;
    no_return = true;
    if (!setjmp(exit_target)) {
        el0_svc_common(&regs, scno, 512, NULL);
        assert(!"exit unexpectedly returned");
    }
    assert(dispatched == 1);
}

static void exec_failure(int scno, const char *name)
{
    char expected[96];
    returning_call(scno, -ENOENT);
    assert(notes == 1 && last_scno == scno && last_ret == -ENOENT);
    snprintf(expected, sizeof(expected), "init: %s failed (-2)\n", name);
    assert(strstr(captured, expected));
}

int main(int argc, char **argv)
{
    assert(argc == 2);
    if (!strcmp(argv[1], "exit")) {
        exiting_call(__NR_exit);
        assert(!strcmp(captured, "init: exit(127)\n"));
    } else if (!strcmp(argv[1], "exit_group")) {
        exiting_call(__NR_exit_group);
        assert(!strcmp(captured, "init: exit_group(127)\n"));
    } else if (!strcmp(argv[1], "traced_exit")) {
        flags = _TIF_SYSCALL_WORK;
        trace_scno = __NR_exit_group;
        trace_arg = 7;
        exiting_call(__NR_newfstatat);
        assert(!strcmp(captured, "init: exit_group(7)\n"));
    } else if (!strcmp(argv[1], "execve_enoent")) {
        exec_failure(__NR_execve, "execve");
    } else if (!strcmp(argv[1], "execveat_enoent")) {
        exec_failure(__NR_execveat, "execveat");
    } else if (!strcmp(argv[1], "module_enoent")) {
        returning_call(__NR_finit_module, -ENOENT);
        assert(notes == 1 && last_scno == __NR_finit_module);
        assert(strstr(captured, "syscall 273 failed (-2)"));
    } else if (!strcmp(argv[1], "probe_enoent")) {
        returning_call(__NR_newfstatat, -ENOENT);
        assert(!notes && !captured[0]);
    } else if (!strcmp(argv[1], "uevent_eagain")) {
        returning_call(__NR_recvmsg, -EAGAIN);
        assert(!notes && !captured[0]);
    } else if (!strcmp(argv[1], "non_init")) {
        task.tgid = 42;
        returning_call(__NR_execve, -EINVAL);
        assert(!notes && !captured[0]);
    } else if (!strcmp(argv[1], "compat_numbers")) {
        compat = true;
        returning_call(__NR_execve, -ENOENT);
        assert(!notes && !captured[0]);
    } else if (!strcmp(argv[1], "normal_error")) {
        returning_call(__NR_newfstatat, -EINVAL);
        assert(notes == 1 && last_ret == -EINVAL);
        assert(strstr(captured, "syscall 79 failed (-22)"));
    } else {
        assert(!"unknown test case");
    }
    return 0;
}
"""


class InitSyscallTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory(prefix="liuqin-syscall-test-")
        cls.addClassCleanup(cls.tmp.cleanup)
        source = (KERNEL / "arch/arm64/kernel/syscall.c").read_text()
        start = source.index("static inline bool has_syscall_work")
        end = source.index("void do_el0_svc(", start)
        path = Path(cls.tmp.name) / "syscalls.c"
        path.write_text(SHIM + source[start:end] + CASES)
        cls.binary = Path(cls.tmp.name) / "syscall-test"
        compiler = shlex.split(os.environ.get("HOSTCC", "cc"))
        result = subprocess.run(
            compiler + ["-std=gnu11", "-g", "-O1", "-Wall", "-Wextra",
                        "-fsanitize=address,undefined", "-fno-omit-frame-pointer",
                        str(path), "-o", str(cls.binary)],
            capture_output=True, text=True, check=False)
        if result.returncode:
            raise RuntimeError(result.stderr)

    def test_init_diagnostics(self):
        for case in ("exit", "exit_group", "traced_exit", "execve_enoent",
                     "execveat_enoent", "module_enoent", "probe_enoent",
                     "uevent_eagain", "non_init", "compat_numbers", "normal_error"):
            with self.subTest(case=case):
                result = subprocess.run([str(self.binary), case],
                                        capture_output=True, text=True, check=False)
                self.assertEqual(result.returncode, 0, result.stderr)


if __name__ == "__main__":
    unittest.main()
