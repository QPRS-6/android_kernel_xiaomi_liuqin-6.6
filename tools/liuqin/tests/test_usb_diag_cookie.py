#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0
"""Run production DWC3 diag-cookie guards and unchanged pullup probe callbacks."""
import os
from pathlib import Path
import re
import shlex
import subprocess
import tempfile
import unittest

from test_geni_binding import function_source

KERNEL = Path(__file__).resolve().parents[3]

SHIM = r"""
#include <assert.h>
#include <stdbool.h>
#include <stddef.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
typedef uint8_t u8;
typedef uint32_t u32;
#define __iomem
#define pr_debug(...) ((void)0)
#define pr_err(...) ((void)0)
#define dev_info_ratelimited(...) ((void)0)
#define le16_to_cpu(value) (value)
PRODUCTION_DLOAD_DEFINITIONS
struct list_head { struct list_head *next, *prev; };
#define container_of(pointer, type, member) ((type *)((char *)(pointer) - offsetof(type, member)))
#define list_for_each_entry(pos, head, member) \
    for (struct list_head *_cursor = (head)->next; \
         _cursor != (head) && ((pos) = container_of(_cursor, __typeof__(*(pos)), member), 1); \
         _cursor = _cursor->next)
static void list_init(struct list_head *head) { head->next = head->prev = head; }
static void list_add_tail(struct list_head *node, struct list_head *head)
{
    node->prev = head->prev; node->next = head;
    head->prev->next = node; head->prev = node;
}
struct config_item { const char *ci_name; };
struct usb_function_instance { struct { struct config_item cg_item; } group; };
struct usb_function {
    struct list_head list;
    const struct usb_function_instance *fi;
};
struct usb_configuration {
    struct list_head list, functions;
    struct usb_function *interface[16];
};
struct usb_string { u8 id; const char *s; };
struct usb_gadget_strings { struct usb_string *strings; };
struct usb_gadget_string_container {
    struct list_head list;
    struct usb_gadget_strings *stash[2];
};
struct usb_composite_dev {
    struct { uint16_t idVendor, idProduct; u8 iSerialNumber; } desc;
    struct list_head configs, gstrings;
};
struct usb_ep { void *driver_data; };
struct device { void *driver_data; };
struct dwc3;
struct usb_gadget { struct device dev; struct usb_ep *ep0; struct dwc3 *dwc; };
struct dwc3 { struct device *dev; struct usb_gadget *gadget; };
static void *get_gadget_data(struct usb_gadget *g) { return g->dev.driver_data; }
static struct dwc3 *gadget_to_dwc(struct usb_gadget *g) { return g->dwc; }
static struct dload_struct imem;
static void __iomem *diag_dload = &imem;
static unsigned writes;
static void memcpy_toio(void *destination, const void *source, size_t size)
{
    assert(destination == &imem && size == sizeof(imem));
    memcpy(destination, source, size); writes++;
}
static long strscpy(char *destination, const char *source, size_t capacity)
{
    size_t size = strlen(source);
    size_t copied = size < capacity - 1 ? size : capacity - 1;
    memcpy(destination, source, copied); destination[copied] = '\0';
    return size < capacity ? (long)size : -1;
}
union kprobe_data { struct { struct dwc3 *dwc; int xi0; }; };
struct kretprobe_instance { void *data; };
struct pt_regs { unsigned long regs[32]; };
enum dwc3_notify_event {
    DWC3_CONTROLLER_PULLUP_ENTER,
    DWC3_CONTROLLER_PULLUP_EXIT,
    DWC3_IMEM_UPDATE_PID
};
static void dwc3_msm_update_imem_pid(struct dwc3 *dwc);
static enum dwc3_notify_event events[8];
static unsigned event_count;
static void dwc3_msm_notify_event(struct dwc3 *dwc, enum dwc3_notify_event event, unsigned value)
{
    (void)value; assert(event_count < 8); events[event_count++] = event;
    if (event == DWC3_IMEM_UPDATE_PID) dwc3_msm_update_imem_pid(dwc);
}
"""

CASES = r"""
int main(int argc, char **argv)
{
    assert(argc == 2);
    const char *test = argv[1];
    struct usb_composite_dev cdev = { .desc = {0x05c6, 0x901d, 7} };
    struct usb_configuration config = { 0 }, second_config = { 0 };
    struct usb_function_instance instance = { .group = {{"ffs.diag"}} };
    struct usb_function function = { .fi = &instance }, adb_function = { 0 };
    struct usb_string strings[] = { {7, "2e5e4cfd"}, {0, NULL} };
    struct usb_gadget_strings language = { strings };
    struct usb_gadget_string_container string_container = { .stash = {&language, NULL} };
    struct device device = { 0 };
    struct usb_ep ep0 = { &cdev };
    struct usb_gadget gadget = { .dev = {&cdev}, .ep0 = &ep0 };
    struct dwc3 dwc = { &device, &gadget };
    gadget.dwc = &dwc;
    list_init(&cdev.configs); list_init(&cdev.gstrings);
    list_init(&config.functions); list_init(&second_config.functions);
    list_add_tail(&config.list, &cdev.configs);
    list_add_tail(&function.list, &config.functions);
    list_add_tail(&string_container.list, &cdev.gstrings);
    memset(&imem, 0xa5, sizeof(imem));

    if (!strcmp(test, "no_imem")) diag_dload = NULL;
    else if (!strcmp(test, "no_gadget")) dwc.gadget = NULL;
    else if (!strcmp(test, "no_ep0")) gadget.ep0 = NULL;
    else if (!strcmp(test, "unbound")) gadget.dev.driver_data = ep0.driver_data = NULL;
    else if (!strcmp(test, "stale_ep0")) { gadget.dev.driver_data = NULL; ep0.driver_data = (void *)1; }
    else if (!strcmp(test, "partial_bind")) ep0.driver_data = NULL;
    else if (!strcmp(test, "context_mismatch")) ep0.driver_data = (void *)1;
    else if (!strcmp(test, "empty_configs")) list_init(&cdev.configs);
    else if (!strcmp(test, "empty_functions")) list_init(&config.functions);
    else if (!strcmp(test, "no_instance")) function.fi = NULL;
    else if (!strcmp(test, "no_name")) instance.group.cg_item.ci_name = NULL;
    else if (!strcmp(test, "adb_only")) instance.group.cg_item.ci_name = "ffs.adb";
    else if (!strcmp(test, "not_diag_namespace")) instance.group.cg_item.ci_name = "ffs.diag2";
    else if (!strcmp(test, "other_vendor")) cdev.desc.idVendor = 0x18d1;
    else if (!strcmp(test, "null_string_table")) string_container.stash[0] = NULL;
    else if (!strcmp(test, "diag_second_function")) {
        list_init(&config.functions);
        list_add_tail(&adb_function.list, &config.functions);
        list_add_tail(&function.list, &config.functions);
    } else if (!strcmp(test, "diag_second_config")) {
        list_init(&config.functions);
        list_add_tail(&function.list, &second_config.functions);
        list_add_tail(&second_config.list, &cdev.configs);
    } else if (!strcmp(test, "empty_strings")) language.strings = NULL;
    else if (!strcmp(test, "long_serial")) {
        static char serial[SERIAL_NUMBER_LENGTH + 32];
        memset(serial, 'S', sizeof(serial) - 1); strings[0].s = serial;
    } else if (!strcmp(test, "normal_pullup") || !strcmp(test, "unbound_pullup") ||
               !strcmp(test, "disconnect_no_pid")) {
        union kprobe_data data = { 0 };
        struct kretprobe_instance ri = { &data };
        struct pt_regs regs = { .regs = {(unsigned long)&gadget, 1} };
        if (!strcmp(test, "unbound_pullup")) gadget.dev.driver_data = ep0.driver_data = NULL;
        if (!strcmp(test, "disconnect_no_pid")) regs.regs[1] = 0;
        assert(!entry_dwc3_gadget_pullup(&ri, &regs));
        assert(!exit_dwc3_gadget_pullup(&ri, &regs));
        assert(events[0] == DWC3_CONTROLLER_PULLUP_ENTER);
        assert(events[event_count - 1] == DWC3_CONTROLLER_PULLUP_EXIT);
        if (!strcmp(test, "disconnect_no_pid")) assert(event_count == 2 && !writes);
        else {
            assert(event_count == 3 && events[1] == DWC3_IMEM_UPDATE_PID);
            assert(writes == (!strcmp(test, "normal_pullup") ? 1U : 0U));
        }
        return 0;
    } else if (!strcmp(test, "unbind_rebind")) {
        dwc3_msm_update_imem_pid(&dwc);
        assert(writes == 1);
        gadget.dev.driver_data = NULL; ep0.driver_data = (void *)1;
        dwc3_msm_update_imem_pid(&dwc);
        assert(writes == 1);
        gadget.dev.driver_data = ep0.driver_data = &cdev;
        dwc3_msm_update_imem_pid(&dwc);
        assert(writes == 2);
        return 0;
    } else if (strcmp(test, "valid_diag") && strcmp(test, "no_dwc")) {
        assert(!"unknown case");
    }

    dwc3_msm_update_imem_pid(!strcmp(test, "no_dwc") ? NULL : &dwc);
    bool valid = !strcmp(test, "valid_diag") || !strcmp(test, "long_serial") ||
                 !strcmp(test, "empty_strings") || !strcmp(test, "diag_second_function") ||
                 !strcmp(test, "diag_second_config");
    assert(writes == (valid ? 1U : 0U));
    if (valid) {
        assert(imem.pid == 0x901d && imem.pid_magic == PID_MAGIC_ID &&
               imem.serial_magic == SERIAL_NUM_MAGIC_ID);
        if (!strcmp(test, "long_serial")) assert(strlen(imem.serial_number) == SERIAL_NUMBER_LENGTH - 1);
        else if (!strcmp(test, "empty_strings")) assert(!imem.serial_number[0]);
        else assert(!strcmp(imem.serial_number, "2e5e4cfd"));
    } else {
        for (size_t i = 0; i < sizeof(imem); i++) assert(((unsigned char *)&imem)[i] == 0xa5);
    }
    return 0;
}
"""


class UsbDiagCookieTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory(prefix="liuqin-usb-diag-test-")
        cls.addClassCleanup(cls.tmp.cleanup)
        cls.core = (KERNEL / "drivers/usb/dwc3/dwc3-msm-core.c").read_text()
        cls.ops = (KERNEL / "drivers/usb/dwc3/dwc3-msm-ops.c").read_text()
        constants = "\n".join(re.findall(
            r"^#define\s+(?:PID_MAGIC_ID|SERIAL_NUM_MAGIC_ID|SERIAL_NUMBER_LENGTH)\s+[^\n]+",
            cls.core, re.M))
        definition = re.search(r"struct dload_struct\s*\{.*?\};", cls.core, re.S).group()
        body = "".join(function_source(cls.core, name) for name in (
            "static struct usb_composite_dev *dwc3_msm_get_composite_dev(",
            "static int is_diag_enabled(", "static void dwc3_msm_update_imem_pid("))
        body += "".join(function_source(cls.ops, name) for name in (
            "static int entry_dwc3_gadget_pullup(", "static int exit_dwc3_gadget_pullup("))
        path = Path(cls.tmp.name) / "usb-diag.c"
        path.write_text(SHIM.replace("PRODUCTION_DLOAD_DEFINITIONS", constants + "\n" + definition)
                        + body + CASES)
        cls.binary = Path(cls.tmp.name) / "usb-diag-test"
        result = subprocess.run(
            shlex.split(os.environ.get("HOSTCC", "cc")) +
            ["-std=gnu11", "-g", "-O1", "-Wall", "-Wextra", "-Wno-unused-parameter",
             "-fsanitize=address,undefined", "-fno-omit-frame-pointer",
             str(path), "-o", str(cls.binary)], capture_output=True, text=True, check=False)
        if result.returncode:
            raise RuntimeError(result.stderr)

    def check_case(self, case):
        result = subprocess.run([str(self.binary), case], capture_output=True, text=True, check=False)
        self.assertEqual(result.returncode, 0, result.stderr)

    def test_timed_replug_and_direct_pullup_are_removed(self):
        self.assertNotIn("liuqin_replug", self.core)
        self.assertNotIn("->ops->pullup(", self.core)
        self.assertIn("ENTRY_EXIT(dwc3_gadget_pullup)", self.ops)
        gadget = (KERNEL / "drivers/usb/dwc3/gadget.c").read_text()
        self.assertIn(".pullup\t\t\t= dwc3_gadget_pullup", gadget)


def case_test(case):
    def test(self):
        self.check_case(case)
    return test


for _case in ("no_imem", "no_dwc", "no_gadget", "no_ep0", "unbound", "stale_ep0",
              "partial_bind", "context_mismatch", "empty_configs", "empty_functions",
              "no_instance", "no_name", "adb_only", "not_diag_namespace", "other_vendor",
              "null_string_table", "diag_second_function", "diag_second_config", "empty_strings",
              "long_serial", "valid_diag", "normal_pullup", "unbound_pullup",
              "disconnect_no_pid", "unbind_rebind"):
    setattr(UsbDiagCookieTests, "test_" + _case, case_test(_case))


if __name__ == "__main__":
    unittest.main()
