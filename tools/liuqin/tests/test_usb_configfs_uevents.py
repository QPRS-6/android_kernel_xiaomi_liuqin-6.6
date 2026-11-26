#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-only
"""Run actual configfs connection functions with uninitialized legacy options.

Only fake devices/workqueues are used. Native ASan/UBSan tests do not send USB
packets, create host devices, execute gadget callbacks or establish boot health.
"""
import os
from pathlib import Path
import shlex
import shutil
import subprocess
import tempfile
import unittest

from test_geni_binding import function_source

KERNEL = Path(__file__).resolve().parents[3]

SHIM = r"""
#include <assert.h>
#include <stdbool.h>
#include <stddef.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
struct device { int id; };
struct work_struct { bool initialized; unsigned queued; };
struct android_uevent_opts {
    struct device *dev;
    int device_id;
    bool connected, configured, sw_connected;
    struct work_struct work;
};
static unsigned opts_lock, schedules;
#define spin_lock_irqsave(lock, flags) do { assert(!*(lock)); *(lock) = 1; (flags) = 0; } while (0)
#define spin_unlock_irqrestore(lock, flags) do { (void)(flags); assert(*(lock)); *(lock) = 0; } while (0)
static bool schedule_work(struct work_struct *work)
{
    assert(opts_lock == 1);
    /* Queuing a zero/uninitialized work item would crash in production. */
    assert(work->initialized);
    work->queued++; schedules++;
    return true;
}
"""

MAIN = r"""
int main(int argc, char **argv)
{
    assert(argc == 2);
    struct device dev = {1};
    struct android_uevent_opts legacy = {0}, configured = {
        .dev = &dev, .device_id = 0, .work = {.initialized = true}
    };
    const char *test = argv[1];
    if (!strcmp(test, "legacy")) {
        android_set_connected(&legacy);
        android_set_configured(&legacy);
        android_set_unconfigured(&legacy);
        android_set_disconnected(&legacy);
        assert(!schedules && !legacy.connected && !legacy.configured && !legacy.work.queued);
    } else if (!strcmp(test, "connected")) {
        android_set_connected(&configured);
        assert(schedules == 1 && configured.connected);
        android_set_connected(&configured);
        assert(schedules == 1);
        android_set_disconnected(&configured);
        assert(schedules == 2 && !configured.connected);
        android_set_disconnected(&configured);
        assert(schedules == 2);
    } else if (!strcmp(test, "configured")) {
        android_set_configured(&configured);
        assert(schedules == 1 && configured.configured);
        android_set_configured(&configured);
        assert(schedules == 1);
        android_set_unconfigured(&configured);
        assert(schedules == 2 && !configured.configured);
        android_set_unconfigured(&configured);
        assert(schedules == 2);
    } else if (!strcmp(test, "teardown")) {
        android_set_connected(&configured);
        android_set_configured(&configured);
        assert(schedules == 2);
        /* Same lock/state transition used by android_device_destroy(). */
        unsigned long flags;
        spin_lock_irqsave(&opts_lock, flags);
        configured.dev = NULL;
        spin_unlock_irqrestore(&opts_lock, flags);
        android_set_disconnected(&configured);
        android_set_unconfigured(&configured);
        assert(schedules == 2 && configured.connected && configured.configured);
    } else if (!strcmp(test, "two-gadgets")) {
        android_set_connected(&legacy);
        android_set_connected(&configured);
        android_set_configured(&legacy);
        android_set_configured(&configured);
        assert(schedules == 2 && !legacy.connected && !legacy.configured);
        assert(configured.connected && configured.configured);
    } else if (!strcmp(test, "pre-create")) {
        struct android_uevent_opts partial = {.work = {.initialized = true}, .device_id = -1};
        android_set_connected(&partial);
        android_set_configured(&partial);
        assert(!schedules && !partial.connected && !partial.configured);
        partial.dev = &dev;
        android_set_connected(&partial);
        android_set_configured(&partial);
        assert(schedules == 2 && partial.connected && partial.configured);
    } else if (!strcmp(test, "independent-states")) {
        android_set_connected(&configured);
        android_set_configured(&configured);
        assert(schedules == 2 && configured.connected && configured.configured);
        android_set_unconfigured(&configured);
        assert(schedules == 3 && configured.connected && !configured.configured);
        android_set_disconnected(&configured);
        assert(schedules == 4 && !configured.connected && !configured.configured);
    } else {
        assert(!"unknown test");
    }
    assert(!opts_lock);
    puts("ok");
    return 0;
}
"""


class UsbConfigfsUeventTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        if not shutil.which("cc"):
            raise unittest.SkipTest("native C compiler unavailable")
        cls.tmp = tempfile.TemporaryDirectory(prefix="liuqin-configfs-events-", dir="/tmp/opencode")
        cls.addClassCleanup(cls.tmp.cleanup)
        cls.source = (KERNEL / "drivers/usb/gadget/android_configfs_uevent.c").read_text()
        body = "\n".join(function_source(cls.source, name) for name in (
            "void __android_set_connected(", "void __android_set_configured(",
            "void android_set_connected(", "void android_set_disconnected(",
            "void android_set_configured(", "void android_set_unconfigured("))
        path = Path(cls.tmp.name) / "uevents.c"
        path.write_text(SHIM + body + MAIN)
        cls.binary = Path(cls.tmp.name) / "uevents"
        result = subprocess.run(shlex.split(os.environ.get("HOSTCC", "cc")) +
                    ["-std=gnu11", "-g", "-O1", "-Wall", "-Wextra", "-fsanitize=address,undefined",
                     "-fno-omit-frame-pointer", str(path), "-o", str(cls.binary)],
                    capture_output=True, text=True)
        if result.returncode:
            raise AssertionError("production configfs event functions failed to compile:\n" + result.stderr)

    def check(self, name):
        result = subprocess.run([str(self.binary), name], capture_output=True, text=True, timeout=10)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(result.stdout.strip(), "ok")

    def test_legacy_serial_never_queues_uninitialized_work(self): self.check("legacy")
    def test_real_configfs_connect_disconnect_events_retained(self): self.check("connected")
    def test_real_configfs_configuration_events_retained(self): self.check("configured")
    def test_callbacks_after_teardown_do_not_requeue(self): self.check("teardown")
    def test_legacy_and_configfs_options_are_independent(self): self.check("two-gadgets")
    def test_work_initialized_before_device_publication_still_does_not_queue(self): self.check("pre-create")
    def test_connection_and_configuration_states_are_independent(self): self.check("independent-states")

    def test_guard_is_inside_the_same_creation_teardown_lock(self):
        for name in ("void __android_set_connected(", "void __android_set_configured("):
            with self.subTest(name=name):
                body = function_source(self.source, name)
                self.assertLess(body.index("spin_lock_irqsave"), body.index("if (!opts->dev)"))
                self.assertLess(body.index("if (!opts->dev)"), body.index("schedule_work"))
                self.assertNotIn("INIT_WORK", body)
        creation = function_source(self.source, "int android_device_create(")
        destruction = function_source(self.source, "void android_device_destroy(")
        self.assertLess(creation.index("INIT_WORK"), creation.index("opts->dev = dev"))
        self.assertLess(destruction.index("opts->dev = NULL"), destruction.index("flush_work(&opts->work)"))
        self.assertNotIn("liuqin_replug", self.source)


if __name__ == "__main__":
    unittest.main()
