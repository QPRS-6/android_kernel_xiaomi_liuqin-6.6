#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-only
"""HOST-ONLY witnesses for the production camera GPIO/pinctrl C functions.

Function definitions and resource declarations are extracted unchanged. Only
allocation, OF, GPIO, pinctrl, lists and mutex OS boundaries are host doubles.
The old suspend-check witness is compiled separately, not renamed or rewritten.
No camera, ADB, device node, live bind, register, or hardware is accessed.

Run this file alone with -B; the standalone result prints SHA-256 provenance.
Successful SOC metadata is released by test teardown, not by the untested outer
platform-resource destructor. Failure cleanup belongs to the real C functions.
"""
import hashlib
import json
import os
from pathlib import Path
import re
import resource
import sys
import unittest

from qseecom_test_support import (
    KERNEL, NativeTest, production_function, without_includes,
)

CAMERA = KERNEL.parent / "android_kernel_xiaomi_sm8450-modules-6.6/qcom/opensource/camera-kernel"
RES = CAMERA / "drivers/cam_sensor_module/cam_res_mgr/cam_res_mgr.c"
PRIVATE = RES.with_name("cam_res_mgr_private.h")
SOC = CAMERA / "drivers/cam_utils/cam_soc_util.c"
SOC_HEADER = SOC.with_suffix(".h")
SENSOR = CAMERA / "drivers/cam_sensor_module/cam_sensor_utils/cam_sensor_util.c"
CONTEXT = CAMERA / "drivers/cam_core/cam_context.h"
GPIO_HEADER = KERNEL / "include/linux/gpio.h"
IOPORT_HEADER = KERNEL / "include/linux/ioport.h"
SUPPORT = Path(__file__).with_name("qseecom_test_support.py")
REVIEW = KERNEL / "dist/host-v63-fingerprint-camera-review-20261125-01"
BEFORE = REVIEW / "before/cam_res_mgr.c"
INVENTORY = REVIEW / "before-camera-source-inventory.json"
PROVENANCE = {}
SNAPSHOTS = {}


def snapshot(path):
    """Hash the exact bytes used, even if the parent edits sources concurrently."""
    if path not in SNAPSHOTS:
        try:
            SNAPSHOTS[path] = path.read_bytes()
        except OSError as error:
            raise AssertionError(f"production source mismatch: cannot read {path}: {error}") from error
    return SNAPSHOTS[path].decode("utf-8")


def declaration(text, signature, path):
    try:
        start = text.index(signature)
        body = text.index("{", start)
        depth, end = 1, body + 1
        while depth:
            depth += (text[end] == "{") - (text[end] == "}")
            end += 1
        end = text.index(";", end) + 1
        return text[start:end] + "\n"
    except (ValueError, IndexError) as error:
        raise AssertionError(f"production source mismatch in {path}: {signature}") from error


def function(path, signature, records):
    text = snapshot(path)
    try:
        body = production_function(text, signature)
    except (ValueError, IndexError) as error:
        raise AssertionError(f"production source mismatch in {path}: {signature}") from error
    records[f"{path}::{signature}"] = hashlib.sha256(body.encode()).hexdigest()
    line = text[:text.index(body.rstrip("\n"))].count("\n") + 1
    return f"#line {line} {json.dumps(str(path), ensure_ascii=False)}\n" + body


def host_section(body):
    """Keep host assertions distinct from production source locations in logs."""
    path = Path(__file__).resolve()
    text = path.read_text()
    line = text[:text.index(body)].count("\n") + 1
    return f"#line {line} {json.dumps(str(path), ensure_ascii=False)}\n" + body


PRIMITIVES = r'''
#include <assert.h>
#include <errno.h>
#include <limits.h>
#include <stdbool.h>
#include <stddef.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
typedef unsigned int uint;
typedef uint32_t u32;
typedef uint64_t resource_size_t;
/* Host layout padding only; no kernel ABI or IRQ-mapping claim. */
#define ANDROID_KABI_RESERVE(n) uint64_t android_kabi_reserved##n
#define __iomem
#define U8_MAX UINT8_MAX
#define U16_MAX UINT16_MAX
#define GFP_KERNEL 0
#define EPROBE_DEFER 517
#define IS_ENABLED(x) 0
#define ARRAY_SIZE(a) (sizeof(a) / sizeof((a)[0]))
#define ERR_PTR(e) ((void *)(intptr_t)(e))
#define PTR_ERR(p) ((long)(intptr_t)(p))
#define IS_ERR(p) ((uintptr_t)(p) >= (uintptr_t)-4095)
#define IS_ERR_OR_NULL(p) (!(p) || IS_ERR(p))
#define container_of(p, t, m) ((t *)((char *)(p) - offsetof(t, m)))
#define CAM_RES 0
#define CAM_UTIL 1
#define CAM_SENSOR 2
static unsigned diagnostics;
#define CAM_ERR(...) ((void)diagnostics++)
#define CAM_WARN(...) ((void)diagnostics++)
#define CAM_DBG(...) ((void)0)
#define CAM_INFO(...) ((void)0)
struct mutex { bool initialized, held; };
struct list_head { struct list_head *next, *prev; };
struct pinctrl { unsigned refs; };
struct pinctrl_state { unsigned index; bool active; };
struct led_trigger;
struct clk;
struct regulator;
struct resource;
struct dentry;
enum property_kind { PROP_U32, PROP_GPIO, PROP_STRING };
#define DT_MAX (UINT8_MAX + 1)
struct property {
    const char *name;
    enum property_kind kind;
    int count, bytes, count_error, read_error, read_fail_index;
    uint32_t values[DT_MAX * 3];
    int gpios[DT_MAX];
    const char *strings[DT_MAX];
    unsigned raw_counts, phandle_counts, raw_reads, gpio_reads, string_reads;
};
struct device_node { struct property properties[12]; unsigned used; };
struct device { struct device_node *of_node; };
struct platform_device { struct device dev; };
#define to_platform_device(d) container_of(d, struct platform_device, dev)
'''


BOUNDARIES = r'''
static struct device_node node;
static struct platform_device platform = { .dev = { .of_node = &node } };
static struct device second_client = { .of_node = &node };
static char names[MAX_SHARED_PCTRL_GPIO_SIZE][32];
static struct pinctrl controller;
static struct pinctrl_state states[MAX_SHARED_PCTRL_GPIO_SIZE][2];
static unsigned selected[MAX_SHARED_PCTRL_GPIO_SIZE];
static int pinctrl_error, lookup_error, lookup_fail_call = -1;
static int select_error, select_fail_call = -1;
static bool pinctrl_null;
static unsigned pinctrl_gets, pinctrl_puts, devres_puts, lookups, selects;
static unsigned lock_inits, locks, unlocks;
static bool gpio_owned[UINT16_MAX + 1];
static int gpio_request_error, gpio_request_fail_pin = -1;
static unsigned gpio_requests, gpio_frees, gpio_successes;
static unsigned allocation_calls, allocation_successes, allocation_frees, allocation_live;
static int allocation_fail_call = -1;
static struct { void *ptr; bool live; } allocations[1024];

static void *kcalloc(size_t count, size_t size, int flags)
{
    assert(flags == GFP_KERNEL);
    unsigned call = allocation_calls++;
    if ((int)call == allocation_fail_call || (size && count > SIZE_MAX / size))
        return NULL;
    assert(count && size && allocation_successes < ARRAY_SIZE(allocations));
    void *ptr = calloc(count, size);
    assert(ptr);
    allocations[allocation_successes].ptr = ptr;
    allocations[allocation_successes++].live = true;
    allocation_live++;
    return ptr;
}
static void *kzalloc(size_t size, int flags) { return kcalloc(1, size, flags); }
static void kfree(void *ptr)
{
    if (!ptr) return;
    for (unsigned i = allocation_successes; i; i--) {
        if (allocations[i - 1].ptr == ptr && allocations[i - 1].live) {
            allocations[i - 1].live = false;
            allocation_live--;
            allocation_frees++;
            free(ptr);
            return;
        }
    }
    assert(!"production double-free or free of unowned allocation");
}
static void mutex_init(struct mutex *m)
{
    assert(!m->initialized && !m->held);
    m->initialized = true;
    lock_inits++;
}
static void mutex_lock(struct mutex *m)
{
    assert(m && m->initialized && !m->held);
    m->held = true;
    locks++;
}
static void mutex_unlock(struct mutex *m)
{
    assert(m && m->initialized && m->held);
    m->held = false;
    unlocks++;
}
static void INIT_LIST_HEAD(struct list_head *h) { h->next = h->prev = h; }
static bool list_empty(const struct list_head *h) { return h->next == h; }
static void list_add_tail(struct list_head *entry, struct list_head *head)
{
    assert(entry->next == entry && entry->prev == entry);
    entry->prev = head->prev;
    entry->next = head;
    head->prev->next = entry;
    head->prev = entry;
}
static void list_del_init(struct list_head *entry)
{
    assert(entry->next->prev == entry && entry->prev->next == entry);
    entry->prev->next = entry->next;
    entry->next->prev = entry->prev;
    INIT_LIST_HEAD(entry);
}
#define list_entry(p, t, m) container_of(p, t, m)
#define list_first_entry(p, t, m) list_entry((p)->next, t, m)
#define list_for_each(p, h) for ((p) = (h)->next; (p) != (h); (p) = (p)->next)
#define list_for_each_entry(p, h, m) \
    for ((p) = list_entry((h)->next, __typeof__(*(p)), m); \
         &(p)->m != (h); (p) = list_entry((p)->m.next, __typeof__(*(p)), m))
#define list_for_each_entry_safe(p, n, h, m) \
    for ((p) = list_entry((h)->next, __typeof__(*(p)), m), \
         (n) = list_entry((p)->m.next, __typeof__(*(p)), m); \
         &(p)->m != (h); (p) = (n), \
         (n) = list_entry((n)->m.next, __typeof__(*(n)), m))

static struct property *property(const char *name)
{
    for (unsigned i = 0; i < node.used; i++)
        if (node.properties[i].name && !strcmp(node.properties[i].name, name))
            return &node.properties[i];
    return NULL;
}
static struct property *add_property(const char *name, enum property_kind kind, int count)
{
    assert(!property(name) && node.used < ARRAY_SIZE(node.properties));
    assert(count >= 0 && count <= DT_MAX);
    struct property *p = &node.properties[node.used++];
    p->name = name;
    p->kind = kind;
    p->count = count;
    p->bytes = count * sizeof(uint32_t) * (kind == PROP_GPIO ? 3 : 1);
    p->read_fail_index = -1;
    for (int i = 0; i < count; i++) {
        p->values[i] = i;
        p->gpios[i] = i ? 481 + i : 0;
        p->strings[i] = "camera-host-fixture";
    }
    return p;
}
static void remove_property(const char *name)
{
    struct property *p = property(name);
    assert(p);
    p->name = NULL;
}
static struct property *of_find_property(struct device_node *n, const char *name, int *length)
{
    assert(n == &node);
    struct property *p = property(name);
    if (p && length) *length = p->bytes;
    return p;
}
static const void *of_get_property(struct device_node *n, const char *name, int *length)
{
    struct property *p = of_find_property(n, name, length);
    return p ? p->values : NULL;
}
static int of_count_phandle_with_args(struct device_node *n, const char *name, const char *cells)
{
    assert(n == &node && cells && !strcmp(cells, "#gpio-cells"));
    struct property *p = property(name);
    if (!p) return -ENOENT;
    assert(p->kind == PROP_GPIO);
    p->phandle_counts++;
    return p->count_error ? p->count_error : p->count;
}
static int of_property_count_u32_elems(struct device_node *n, const char *name)
{
    assert(n == &node);
    struct property *p = property(name);
    if (!p) return -EINVAL;
    p->raw_counts++;
    if (p->count_error) return p->count_error;
    if (p->bytes % sizeof(uint32_t)) return -EINVAL;
    return p->bytes / sizeof(uint32_t);
}
static int of_property_count_strings(struct device_node *n, const char *name)
{
    assert(n == &node);
    struct property *p = property(name);
    if (!p) return -EINVAL;
    assert(p->kind == PROP_STRING);
    return p->count_error ? p->count_error : p->count;
}
static int of_property_read_u32_array(struct device_node *n, const char *name,
                                     uint32_t *out, size_t count)
{
    assert(n == &node && out);
    struct property *p = property(name);
    if (!p) return -EINVAL;
    p->raw_reads++;
    if (p->read_error) return p->read_error;
    if (count > (size_t)p->bytes / sizeof(uint32_t)) return -EOVERFLOW;
    assert(count <= ARRAY_SIZE(p->values));
    memcpy(out, p->values, count * sizeof(uint32_t));
    return 0;
}
static int of_property_read_string_index(struct device_node *n, const char *name,
                                        int index, const char **out)
{
    assert(n == &node && out);
    struct property *p = property(name);
    if (!p) return -EINVAL;
    p->string_reads++;
    if (p->read_error && (p->read_fail_index < 0 || p->read_fail_index == index))
        return p->read_error;
    if (index < 0 || index >= p->count) return -ENODATA;
    assert(p->kind == PROP_STRING);
    *out = p->strings[index];
    return 0;
}
static int of_get_named_gpio(struct device_node *n, const char *name, int index)
{
    assert(n == &node);
    struct property *p = property(name);
    if (!p) return -ENOENT;
    assert(p->kind == PROP_GPIO && index >= 0 && index < p->count);
    p->gpio_reads++;
    return p->gpios[index];
}
static struct pinctrl *devm_pinctrl_get(struct device *d)
{
    assert(d == &platform.dev);
    pinctrl_gets++;
    if (pinctrl_error) return ERR_PTR(pinctrl_error);
    if (pinctrl_null) return NULL;
    controller.refs++;
    return &controller;
}
static void devm_pinctrl_put(struct pinctrl *p)
{
    assert(p == &controller && p->refs && !IS_ERR(p));
    assert(!cam_res || (!cam_res->gpio_res_lock.held && !cam_res->flash_res_lock.held));
    p->refs--;
    pinctrl_puts++;
}
static void release_device_devres(void)
{
    /* Framework-owned devres can outlive an unsuccessful component bind. */
    while (controller.refs) {
        devm_pinctrl_put(&controller);
        devres_puts++;
    }
}
static struct pinctrl_state *pinctrl_lookup_state(struct pinctrl *p, const char *name)
{
    assert(p == &controller && p->refs && cam_res && name);
    unsigned call = lookups++;
    if ((int)call == lookup_fail_call) return ERR_PTR(lookup_error);
    for (int i = 0; i < cam_res->dt.num_shared_pctrl_gpio; i++) {
        for (int active = 0; active < 2; active++) {
            char expected[128];
            snprintf(expected, sizeof(expected), "%s_%s", cam_res->dt.pctrl_name[i],
                     active ? "active" : "suspend");
            if (!strcmp(expected, name)) return &states[i][active];
        }
    }
    return ERR_PTR(-ENOENT);
}
static int pinctrl_select_state(struct pinctrl *p, struct pinctrl_state *state)
{
    assert(p == &controller && p->refs && state && !IS_ERR(state));
    unsigned call = selects++;
    for (unsigned i = 0; i < MAX_SHARED_PCTRL_GPIO_SIZE; i++) {
        for (unsigned active = 0; active < 2; active++) {
            if (state == &states[i][active]) {
                if ((int)call == select_fail_call) return select_error;
                selected[i] = active ? 1 : 2;
                return 0;
            }
        }
    }
    assert(!"selection used a handle not returned by pinctrl");
    return -EINVAL;
}
static int gpio_request_one(unsigned gpio, unsigned long flags, const char *label)
{
    assert(gpio <= UINT16_MAX && label);
    (void)flags;
    gpio_requests++;
    if ((int)gpio == gpio_request_fail_pin) return gpio_request_error;
    assert(!gpio_owned[gpio]);
    gpio_owned[gpio] = true;
    gpio_successes++;
    return 0;
}
static void gpio_free(unsigned gpio)
{
    assert(gpio <= UINT16_MAX && gpio_owned[gpio]);
    gpio_owned[gpio] = false;
    gpio_frees++;
}
static void gpio_free_array(const struct gpio *array, size_t count)
{
    while (count--) gpio_free(array[count].gpio);
}
static void finish(void)
{
    assert(!cam_res && !controller.refs && !allocation_live);
    assert(allocation_successes == allocation_frees && locks == unlocks);
    for (unsigned i = 0; i < ARRAY_SIZE(gpio_owned); i++) assert(!gpio_owned[i]);
}
static void initialize(void)
{
    for (unsigned i = 0; i < MAX_SHARED_PCTRL_GPIO_SIZE; i++) {
        snprintf(names[i], sizeof(names[i]), "cam_host_%u", i);
        for (unsigned active = 0; active < 2; active++) {
            states[i][active].index = i;
            states[i][active].active = active;
        }
    }
}
static void modern_fixture(unsigned count)
{
    struct property *gpios = add_property("shared-pinctrl-gpios", PROP_GPIO, count);
    struct property *labels = add_property("shared-pctrl-gpio-names", PROP_STRING, count);
    assert(count <= MAX_SHARED_PCTRL_GPIO_SIZE);
    for (unsigned i = 0; i < count; i++) {
        gpios->gpios[i] = i ? 552 : 481;
        /* A phandle/provider pin/flags tuple is not a global GPIO number. */
        gpios->values[i * 3] = 0x1234;
        gpios->values[i * 3 + 1] = i ? 71 : 0;
        gpios->values[i * 3 + 2] = 0;
        labels->strings[i] = names[i];
    }
}
static void soc_fixture(unsigned count, bool request_table)
{
    struct property *gpios = add_property("gpios", PROP_GPIO, count);
    for (unsigned i = 0; i < count; i++) gpios->gpios[i] = i ? 480 + i : 0;
    if (request_table) {
        struct property *nums = add_property("gpio-req-tbl-num", PROP_U32, 2);
        struct property *flags = add_property("gpio-req-tbl-flags", PROP_U32, 2);
        struct property *labels = add_property("gpio-req-tbl-label", PROP_STRING, 2);
        nums->values[0] = 1; nums->values[1] = 0;
        flags->values[0] = 2; flags->values[1] = 1;
        labels->strings[0] = "camera-mipi"; labels->strings[1] = "camera-reset";
    }
}
'''


CURRENT_CASES = r'''
static void unbind(void)
{
    cam_res_mgr_component_unbind(&platform.dev, NULL, NULL);
    assert(!cam_res);
    unsigned puts_before = pinctrl_puts, frees_before = allocation_frees;
    cam_res_mgr_component_unbind(&platform.dev, NULL, NULL);
    assert(puts_before == pinctrl_puts && frees_before == allocation_frees);
    release_device_devres();
}
static void bind_success(void)
{
    assert(!cam_res_mgr_component_bind(&platform.dev, NULL, NULL));
    assert(cam_res && cam_res->dev == &platform.dev && allocation_live == 1);
    assert(cam_res->gpio_res_lock.initialized && cam_res->flash_res_lock.initialized);
    assert(!cam_res->gpio_res_lock.held && !cam_res->flash_res_lock.held);
    assert(list_empty(&cam_res->gpio_res_list) && list_empty(&cam_res->flash_res_list));
    /* Handle discovery is not a GPIO request or a hardware-ready assertion. */
    assert(!gpio_requests && !selects);
}
static void bind_error(int expected)
{
    int rc = cam_res_mgr_component_bind(&platform.dev, NULL, NULL);
    if (rc != expected) {
        fprintf(stderr, "observed bind rc=%d expected=%d singleton=%s shared_enabled=%d counts=%d/%d\n",
                rc, expected, cam_res ? "published" : "NULL",
                cam_res ? cam_res->shared_gpio_enabled : 0,
                cam_res ? cam_res->dt.num_shared_gpio : 0,
                cam_res ? cam_res->dt.num_shared_pctrl_gpio : 0);
        if (!rc && cam_res) unbind();
        assert(rc == expected && "provider failure must not be mistaken for an absent optional binding");
    }
    assert(!cam_res && !allocation_live && !lock_inits && !gpio_requests && !selects);
    struct gpio pin = { .gpio = 481 };
    assert(!cam_res_mgr_util_check_if_gpio_is_shared(&pin, 1));
    unbind();
}
static void run_bind(const char *test)
{
    if (!strcmp(test, "bind-no-properties-disable-sharing") ||
        !strcmp(test, "bind-names-only-disable-sharing") ||
        !strcmp(test, "bind-zero-counts-disable-sharing") ||
        !strcmp(test, "bind-modern-empty-disable-sharing")) {
        if (!strcmp(test, "bind-names-only-disable-sharing"))
            add_property("shared-pctrl-gpio-names", PROP_STRING, 1)->strings[0] = names[0];
        if (!strcmp(test, "bind-zero-counts-disable-sharing")) {
            add_property("gpios-shared", PROP_U32, 0);
            add_property("gpios-shared-pinctrl", PROP_U32, 0);
        }
        if (!strcmp(test, "bind-modern-empty-disable-sharing")) modern_fixture(0);
        bind_success();
        bool enabled = cam_res->shared_gpio_enabled;
        if (enabled)
            fprintf(stderr, "observed no-resource bind enabled=%d counts=%d/%d pinctrl_gets=%u\n",
                    enabled, cam_res->dt.num_shared_gpio, cam_res->dt.num_shared_pctrl_gpio, pinctrl_gets);
        assert(cam_res->dt.num_shared_gpio == 0 && cam_res->dt.num_shared_pctrl_gpio == 0);
        assert(!pinctrl_gets && !lookups && !cam_res->pinctrl);
        unbind();
        assert(!enabled && "absent/empty bindings must not enable sharing from negative counts");
        return;
    }
    modern_fixture(2);
    int expected = 0;
    if (!strcmp(test, "bind-alloc-fail")) { allocation_fail_call = 0; expected = -ENOMEM; }
    else if (!strcmp(test, "bind-phandle-count-invalid")) { property("shared-pinctrl-gpios")->count_error = -EINVAL; expected = -EINVAL; }
    else if (!strcmp(test, "bind-phandle-count-defer")) { property("shared-pinctrl-gpios")->count_error = -EPROBE_DEFER; expected = -EPROBE_DEFER; }
    else if (!strcmp(test, "bind-phandle-count-overflow")) { property("shared-pinctrl-gpios")->count_error = -EOVERFLOW; expected = -EOVERFLOW; }
    else if (!strcmp(test, "bind-phandle-count-no-device-must-fail")) { property("shared-pinctrl-gpios")->count_error = -ENODEV; expected = -ENODEV; }
    else if (!strcmp(test, "bind-provider-defer-first")) { property("shared-pinctrl-gpios")->gpios[0] = -EPROBE_DEFER; expected = -EPROBE_DEFER; }
    else if (!strcmp(test, "bind-provider-defer-last")) { property("shared-pinctrl-gpios")->gpios[1] = -EPROBE_DEFER; expected = -EPROBE_DEFER; }
    else if (!strcmp(test, "bind-provider-invalid")) { property("shared-pinctrl-gpios")->gpios[0] = -EINVAL; expected = -EINVAL; }
    else if (!strcmp(test, "bind-provider-no-device-must-fail")) { property("shared-pinctrl-gpios")->gpios[0] = -ENODEV; expected = -ENODEV; }
    else if (!strcmp(test, "bind-names-too-few")) property("shared-pctrl-gpio-names")->count = 1, expected = -EINVAL;
    else if (!strcmp(test, "bind-names-too-many")) property("shared-pctrl-gpio-names")->count = 3, expected = -EINVAL;
    else if (!strcmp(test, "bind-names-missing")) { remove_property("shared-pctrl-gpio-names"); expected = -EINVAL; }
    else if (!strcmp(test, "bind-names-read-failure")) { property("shared-pctrl-gpio-names")->read_error = -EILSEQ; property("shared-pctrl-gpio-names")->read_fail_index = 1; expected = -EILSEQ; }
    else if (!strcmp(test, "bind-pctrl-count-limit") || !strcmp(test, "bind-pctrl-count-above-limit")) {
        property("shared-pinctrl-gpios")->count = MAX_SHARED_PCTRL_GPIO_SIZE + !strcmp(test, "bind-pctrl-count-above-limit");
        expected = -EINVAL;
    }
    else if (!strcmp(test, "bind-pctrl-last-supported-count")) {
        memset(&node, 0, sizeof(node)); modern_fixture(MAX_SHARED_PCTRL_GPIO_SIZE - 1);
    }
    else if (!strcmp(test, "bind-shared-gpio-count-limit") || !strcmp(test, "bind-shared-gpio-count-above-limit")) {
        add_property("gpios-shared", PROP_U32, MAX_SHARED_GPIO_SIZE + !strcmp(test, "bind-shared-gpio-count-above-limit"));
        expected = -EINVAL;
    }
    else if (!strcmp(test, "bind-pinctrl-get-defer")) pinctrl_error = expected = -EPROBE_DEFER;
    else if (!strcmp(test, "bind-pinctrl-get-error")) pinctrl_error = expected = -EACCES;
    else if (!strcmp(test, "bind-pinctrl-get-null")) pinctrl_null = true, expected = -ENODEV;
    else if (!strcmp(test, "bind-active-lookup-error")) lookup_fail_call = 0, lookup_error = expected = -ENOENT;
    else if (!strcmp(test, "bind-active-lookup-defer-last")) lookup_fail_call = 2, lookup_error = expected = -EPROBE_DEFER;
    else if (!strcmp(test, "bind-suspend-lookup-invalid")) lookup_fail_call = 1, lookup_error = expected = -EINVAL;
    else if (!strcmp(test, "bind-suspend-lookup-defer")) lookup_fail_call = 1, lookup_error = expected = -EPROBE_DEFER;
    else if (!strcmp(test, "bind-suspend-lookup-error-last")) lookup_fail_call = 3, lookup_error = expected = -ENOENT;
    else if (!strncmp(test, "bind-legacy-", 12)) {
        remove_property("shared-pinctrl-gpios");
        struct property *legacy = add_property("gpios-shared-pinctrl", PROP_U32, 2);
        legacy->values[0] = 301; legacy->values[1] = 481;
        if (!strcmp(test, "bind-legacy-count-limit")) legacy->count = MAX_SHARED_PCTRL_GPIO_SIZE, legacy->bytes = MAX_SHARED_PCTRL_GPIO_SIZE * sizeof(uint32_t), expected = -EINVAL;
        else if (!strcmp(test, "bind-legacy-read-failure")) legacy->read_error = expected = -EOVERFLOW;
        else assert(!strcmp(test, "bind-legacy-preserves-numbers"));
    }
    else if (!strcmp(test, "bind-modern-preferred-over-legacy"))
        add_property("gpios-shared-pinctrl", PROP_U32, 2)->read_error = -EIO;
    else if (!strcmp(test, "bind-gpio-zero")) property("shared-pinctrl-gpios")->gpios[0] = 0;
    else assert(!strcmp(test, "bind-modern-only") || !strcmp(test, "bind-full-lifecycle-rebind") || !strcmp(test, "bind-unbind-cleans-metadata-lists"));
    if (expected) {
        bind_error(expected);
        if (lookup_fail_call >= 0) assert(lookups == (unsigned)lookup_fail_call + 1);
        return;
    }
    bind_success();
    assert(cam_res->shared_gpio_enabled && cam_res->pinctrl == &controller);
    assert(cam_res->pstatus == PINCTRL_STATUS_GOT);
    assert(lookups == (unsigned)cam_res->dt.num_shared_pctrl_gpio * 2);
    for (int i = 0; i < cam_res->dt.num_shared_pctrl_gpio; i++) {
        assert(cam_res->pctrl_res[i].active == &states[i][1]);
        assert(cam_res->pctrl_res[i].suspend == &states[i][0]);
        assert(cam_res->pctrl_res[i].pstatus == PINCTRL_STATUS_GOT);
    }
    struct property *modern = property("shared-pinctrl-gpios");
    struct property *legacy = property("gpios-shared-pinctrl");
    if (modern) {
        assert(modern->phandle_counts == 1 && !modern->raw_counts && !modern->raw_reads);
        assert(modern->gpio_reads == (unsigned)modern->count);
        for (int i = 0; i < modern->count; i++) assert(cam_res->dt.shared_pctrl_gpio[i] == (unsigned)modern->gpios[i]);
        if (legacy) assert(!legacy->raw_counts && !legacy->raw_reads);
    } else {
        assert(legacy && legacy->raw_counts == 1 && legacy->raw_reads == 1 && !legacy->gpio_reads);
        assert(cam_res->dt.shared_pctrl_gpio[0] == 301 && cam_res->dt.shared_pctrl_gpio[1] == 481);
    }
    if (!strcmp(test, "bind-unbind-cleans-metadata-lists")) {
        for (unsigned i = 0; i < 2; i++) {
            struct cam_gpio_res *g = kzalloc(sizeof(*g), GFP_KERNEL);
            INIT_LIST_HEAD(&g->list); INIT_LIST_HEAD(&g->dev_list);
            for (unsigned j = 0; j < 2; j++) assert(!cam_res_mgr_add_device(&second_client, g));
            list_add_tail(&g->list, &cam_res->gpio_res_list);
            struct cam_flash_res *f = kzalloc(sizeof(*f), GFP_KERNEL);
            INIT_LIST_HEAD(&f->list); list_add_tail(&f->list, &cam_res->flash_res_list);
        }
    }
    unbind();
    assert(!allocation_live && pinctrl_puts == 1 && !devres_puts && locks == unlocks);
    if (!strcmp(test, "bind-full-lifecycle-rebind")) {
        bind_success(); unbind(); assert(pinctrl_puts == 2 && lock_inits == 4);
    }
}
static void run_shared(const char *test)
{
    if (!strcmp(test, "shared-null-manager-request-success") ||
        !strcmp(test, "shared-null-manager-request-error") ||
        !strcmp(test, "shared-null-manager-release-lifecycle")) {
        struct gpio array = { .gpio = 481, .flags = 1, .label = "camera-no-manager" };
        assert(!cam_res);
        if (!strcmp(test, "shared-null-manager-request-error")) {
            gpio_request_fail_pin = array.gpio; gpio_request_error = -EBUSY;
            assert(cam_res_mgr_gpio_request(&platform.dev, array.gpio, array.flags, array.label) == -EBUSY);
            assert(!gpio_owned[array.gpio] && !gpio_successes && !gpio_frees);
        } else {
            assert(!cam_res_mgr_gpio_request(&platform.dev, array.gpio, array.flags, array.label));
            assert(gpio_owned[array.gpio] && gpio_successes == 1);
            if (!strcmp(test, "shared-null-manager-release-lifecycle"))
                cam_res_mgr_gpio_free_arry(&platform.dev, &array, 1);
            else
                gpio_free(array.gpio); /* Request-only witness; paired API is a separate test. */
            assert(!gpio_owned[array.gpio] && gpio_frees == 1);
        }
        assert(gpio_requests == 1 && !allocation_calls && !locks && !lock_inits && !pinctrl_gets);
        return;
    }
    modern_fixture(2);
    if (!strcmp(test, "shared-gpio-zero-reference-lifecycle")) property("shared-pinctrl-gpios")->gpios[0] = 0;
    bind_success();
    unsigned pin = cam_res->dt.shared_pctrl_gpio[0];
    struct gpio array = { .gpio = pin, .flags = 1, .label = "camera-shared" };
    if (!strcmp(test, "shared-select-active-error-no-status-change") ||
        !strcmp(test, "shared-select-suspend-error-no-status-change")) {
        enum pinctrl_status before = PINCTRL_STATUS_GOT;
        bool active = true;
        if (!strcmp(test, "shared-select-suspend-error-no-status-change")) {
            assert(!cam_res_mgr_shared_pinctrl_select_state(0, true));
            before = PINCTRL_STATUS_ACTIVE; active = false;
        }
        unsigned selected_before = selected[0];
        select_fail_call = selects; select_error = -EIO;
        assert(cam_res_mgr_shared_pinctrl_select_state(0, active) == -EIO);
        bool unchanged = cam_res->pctrl_res[0].pstatus == before;
        assert(selected[0] == selected_before);
        if (!unchanged)
            fprintf(stderr, "observed pinctrl rc=%d active=%d status_before=%d status_after=%d selected=%u\n",
                    select_error, active, before, cam_res->pctrl_res[0].pstatus, selected[0]);
        unbind();
        assert(unchanged && "failed pinctrl selection must not advance resource status");
        return;
    }
    if (!strcmp(test, "shared-os-gpio-request-error")) {
        gpio_request_fail_pin = pin; gpio_request_error = -EBUSY;
        assert(cam_res_mgr_gpio_request(&platform.dev, pin, 1, array.label) == -EBUSY);
        assert(!gpio_owned[pin] && allocation_live == 1 && !selects && list_empty(&cam_res->gpio_res_list));
        unbind(); return;
    }
    if (!strcmp(test, "shared-alloc-fail-node") || !strcmp(test, "shared-alloc-fail-device")) {
        allocation_fail_call = allocation_calls + !strcmp(test, "shared-alloc-fail-device");
        assert(cam_res_mgr_gpio_request(&platform.dev, pin, 1, array.label) == -ENOMEM);
        bool retained = gpio_owned[pin];
        if (retained)
            fprintf(stderr, "observed shared allocation failure GPIO=%u owned=%d request_calls=%u frees=%u live_allocations=%u\n",
                    pin, retained, gpio_requests, gpio_frees, allocation_live);
        assert(allocation_live == 1 && list_empty(&cam_res->gpio_res_list) && !cam_res->gpio_res_lock.held);
        assert(gpio_requests == 1 && gpio_successes == 1 && !selects);
        if (!retained) assert(gpio_frees == 1);
        /* Release a witnessed residual only for host cleanup, never hide it. */
        if (retained) cam_res_mgr_gpio_free_arry(&platform.dev, &array, 1);
        unbind();
        assert(!retained && "failed shared-GPIO bookkeeping must unwind its OS GPIO request");
        return;
    }
    if (!strcmp(test, "shared-request-select-error-propagates")) {
        select_fail_call = selects; select_error = -EACCES;
        int rc = cam_res_mgr_gpio_request(&platform.dev, pin, 1, array.label);
        bool retained = gpio_owned[pin];
        if (rc != -EACCES || retained)
            fprintf(stderr, "observed shared GPIO request rc=%d pinctrl_error=%d owned=%d status=%d\n",
                    rc, select_error, retained, cam_res->pctrl_res[0].pstatus);
        assert(cam_res->pctrl_res[0].pstatus == PINCTRL_STATUS_GOT && !selected[0]);
        assert(allocation_live == 1 && list_empty(&cam_res->gpio_res_list));
        assert(!cam_res->gpio_res_lock.held && gpio_requests == 1 && gpio_successes == 1);
        if (!retained) assert(gpio_frees == 1);
        if (retained) cam_res_mgr_gpio_free_arry(&platform.dev, &array, 1);
        unbind();
        assert(rc == -EACCES && "shared GPIO request must return the real pinctrl error");
        assert(!retained && "a rejected GPIO request must not retain ownership");
        return;
    }
    if (!strcmp(test, "shared-unshared-gpio-passthrough")) {
        array.gpio = 700;
        assert(!cam_res_mgr_gpio_request(&platform.dev, array.gpio, 1, array.label));
        assert(allocation_live == 1 && !selects && list_empty(&cam_res->gpio_res_list));
        cam_res_mgr_gpio_free_arry(&platform.dev, &array, 1); unbind(); return;
    }
    assert(!strcmp(test, "shared-gpio-reference-lifecycle") || !strcmp(test, "shared-gpio-zero-reference-lifecycle"));
    assert(!cam_res_mgr_gpio_request(&platform.dev, pin, 1, array.label));
    assert(gpio_owned[pin] && gpio_requests == 1 && selects == 1 && selected[0] == 1);
    assert(cam_res->pctrl_res[0].pstatus == PINCTRL_STATUS_ACTIVE);
    assert(!cam_res_mgr_gpio_request(&second_client, pin, 1, array.label));
    unsigned allocated = allocation_calls;
    assert(!cam_res_mgr_gpio_request(&platform.dev, pin, 1, array.label));
    assert(allocated == allocation_calls && gpio_requests == 1 && selects == 1);
    assert(cam_res_mgr_util_check_if_gpio_is_shared(&array, 1));
    cam_res_mgr_gpio_free_arry(&second_client, &array, 1);
    assert(gpio_owned[pin] && !gpio_frees && selects == 1);
    cam_res_mgr_gpio_free_arry(&platform.dev, &array, 1);
    assert(!gpio_owned[pin] && gpio_frees == 1 && selects == 2 && selected[0] == 2);
    assert(cam_res->pctrl_res[0].pstatus == PINCTRL_STATUS_SUSPEND);
    assert(list_empty(&cam_res->gpio_res_list) && allocation_live == 1);
    unbind();
}
static void release_soc_metadata(struct cam_hw_soc_info *soc)
{
    assert(soc->gpio_data);
    kfree(soc->gpio_data->cam_gpio_req_tbl);
    kfree(soc->gpio_data->cam_gpio_common_tbl);
    kfree(soc->gpio_data);
    soc->gpio_data = NULL;
}
static void run_req(const char *test)
{
    soc_fixture(3, true);
    uint16_t pins[] = { 0, 481, 482 };
    struct cam_soc_gpio_data conf = {0};
    unsigned pin_count = ARRAY_SIZE(pins);
    int expected = 0;
    struct property *nums = property("gpio-req-tbl-num");
    if (!strcmp(test, "req-invalid-index-equal")) nums->values[0] = pin_count, expected = -EINVAL;
    else if (!strcmp(test, "req-invalid-index-large")) nums->values[0] = UINT32_MAX, expected = -EINVAL;
    else if (!strcmp(test, "req-invalid-index-second")) nums->values[1] = pin_count, expected = -EINVAL;
    else if (!strcmp(test, "req-zero-array-invalid-index")) pin_count = 0, expected = -EINVAL;
    else if (!strcmp(test, "req-count-above-u8")) nums->count = DT_MAX, nums->bytes = DT_MAX * sizeof(uint32_t), expected = -EOVERFLOW;
    else if (!strcmp(test, "req-count-at-u8")) {
        nums->count = U8_MAX; nums->bytes = U8_MAX * sizeof(uint32_t);
        struct property *flags = property("gpio-req-tbl-flags"), *labels = property("gpio-req-tbl-label");
        flags->count = labels->count = U8_MAX; flags->bytes = U8_MAX * sizeof(uint32_t);
        for (unsigned i = 0; i < U8_MAX; i++) { nums->values[i] = i % pin_count; flags->values[i] = i & 3; labels->strings[i] = "camera-limit"; }
    }
    else if (!strcmp(test, "req-property-absent")) remove_property("gpio-req-tbl-num");
    else if (!strcmp(test, "req-property-empty")) nums->count = nums->bytes = 0;
    else if (!strcmp(test, "req-num-read-error")) nums->read_error = expected = -EOVERFLOW;
    else if (!strcmp(test, "req-flags-missing")) { remove_property("gpio-req-tbl-flags"); expected = -EINVAL; }
    else if (!strcmp(test, "req-flags-short")) property("gpio-req-tbl-flags")->bytes = sizeof(uint32_t), expected = -EOVERFLOW;
    else if (!strcmp(test, "req-labels-missing")) { remove_property("gpio-req-tbl-label"); expected = -EINVAL; }
    else if (!strcmp(test, "req-labels-short")) property("gpio-req-tbl-label")->count = 1, expected = -ENODATA;
    else if (!strcmp(test, "req-label-read-error")) property("gpio-req-tbl-label")->read_error = expected = -EILSEQ, property("gpio-req-tbl-label")->read_fail_index = 1;
    else if (!strcmp(test, "req-alloc-fail-values")) allocation_fail_call = 0, expected = -ENOMEM;
    else if (!strcmp(test, "req-alloc-fail-table")) allocation_fail_call = 1, expected = -ENOMEM;
    else if (!strcmp(test, "req-error-then-retry")) {
        nums->values[1] = pin_count;
        assert(cam_soc_util_get_dt_gpio_req_tbl(&node, &conf, pins, pin_count) == -EINVAL);
        assert(!conf.cam_gpio_req_tbl && !conf.cam_gpio_req_tbl_size && !allocation_live);
        nums->values[1] = 0;
    }
    else assert(!strcmp(test, "req-full-table"));
    assert(cam_soc_util_get_dt_gpio_req_tbl(&node, &conf, pins, pin_count) == expected);
    if (expected || !strcmp(test, "req-property-absent") || !strcmp(test, "req-property-empty")) {
        assert(!conf.cam_gpio_req_tbl && !conf.cam_gpio_req_tbl_size && !allocation_live);
        return;
    }
    assert(conf.cam_gpio_req_tbl && conf.cam_gpio_req_tbl_size == nums->count && allocation_live == 1);
    for (int i = 0; i < nums->count; i++) {
        assert(conf.cam_gpio_req_tbl[i].gpio == pins[nums->values[i]]);
        assert(conf.cam_gpio_req_tbl[i].flags == property("gpio-req-tbl-flags")->values[i]);
        assert(!strcmp(conf.cam_gpio_req_tbl[i].label, property("gpio-req-tbl-label")->strings[i]));
    }
    kfree(conf.cam_gpio_req_tbl);
}
static void run_soc(const char *test)
{
    soc_fixture(3, true);
    struct cam_hw_soc_info soc = { .dev = &platform.dev };
    struct cam_hw_soc_info *argument = &soc;
    struct property *gpios = property("gpios");
    int expected = 0;
    if (!strcmp(test, "soc-null-info")) argument = NULL, expected = -EINVAL;
    else if (!strcmp(test, "soc-null-device")) soc.dev = NULL, expected = -EINVAL;
    else if (!strcmp(test, "soc-null-node")) platform.dev.of_node = NULL, expected = -EINVAL;
    else if (!strcmp(test, "soc-missing-gpio-property")) remove_property("gpios");
    else if (!strcmp(test, "soc-zero-gpio-count")) gpios->count = 0;
    else if (!strcmp(test, "soc-count-invalid")) gpios->count_error = expected = -EINVAL;
    else if (!strcmp(test, "soc-count-defer")) gpios->count_error = expected = -EPROBE_DEFER;
    else if (!strcmp(test, "soc-count-above-u8")) gpios->count = DT_MAX, expected = -EOVERFLOW;
    else if (!strcmp(test, "soc-count-at-u8")) {
        memset(&node, 0, sizeof(node)); soc_fixture(U8_MAX, false); gpios = property("gpios");
    }
    else if (!strcmp(test, "soc-provider-defer-first")) gpios->gpios[0] = expected = -EPROBE_DEFER;
    else if (!strcmp(test, "soc-provider-defer-last")) gpios->gpios[2] = expected = -EPROBE_DEFER;
    else if (!strcmp(test, "soc-provider-invalid")) gpios->gpios[1] = expected = -EINVAL;
    else if (!strcmp(test, "soc-provider-io-error")) gpios->gpios[1] = expected = -EIO;
    else if (!strcmp(test, "soc-gpio-zero-and-u16-max")) gpios->gpios[2] = U16_MAX;
    else if (!strcmp(test, "soc-gpio-above-u16")) gpios->gpios[1] = U16_MAX + 1, expected = -EINVAL;
    else if (!strcmp(test, "soc-gpio-int-max")) gpios->gpios[1] = INT_MAX, expected = -EINVAL;
    else if (!strncmp(test, "soc-alloc-fail-", 15)) {
        allocation_fail_call = atoi(test + 15); assert(allocation_fail_call >= 0 && allocation_fail_call < 5); expected = -ENOMEM;
    }
    else if (!strcmp(test, "soc-bad-req-index-equal")) property("gpio-req-tbl-num")->values[0] = gpios->count, expected = -EINVAL;
    else if (!strcmp(test, "soc-bad-req-index-large")) property("gpio-req-tbl-num")->values[1] = UINT32_MAX, expected = -EINVAL;
    else if (!strcmp(test, "soc-bad-req-flags")) property("gpio-req-tbl-flags")->bytes = sizeof(uint32_t), expected = -EOVERFLOW;
    else if (!strcmp(test, "soc-bad-req-label")) property("gpio-req-tbl-label")->count = 1, expected = -ENODATA;
    else if (!strcmp(test, "soc-req-count-above-u8")) property("gpio-req-tbl-num")->bytes = DT_MAX * sizeof(uint32_t), expected = -EOVERFLOW;
    else if (!strcmp(test, "soc-request-missing-table-rejected")) remove_property("gpio-req-tbl-num");
    else assert(!strcmp(test, "soc-full-gpio-and-request-tables") || !strcmp(test, "soc-request-success-release") || !strcmp(test, "soc-request-first-error-not-hidden") || !strcmp(test, "soc-request-last-error-propagates"));
    assert(cam_soc_util_get_gpio_info(argument) == expected);
    if (expected || !strcmp(test, "soc-missing-gpio-property") || !strcmp(test, "soc-zero-gpio-count")) {
        assert(!soc.gpio_data && !allocation_live && !gpio_requests && !pinctrl_gets);
        return;
    }
    assert(soc.gpio_data && soc.gpio_data->cam_gpio_common_tbl_size == gpios->count);
    assert(gpios->phandle_counts == 1 && !gpios->raw_counts && !gpios->raw_reads);
    assert(gpios->gpio_reads == (unsigned)gpios->count);
    for (int i = 0; i < gpios->count; i++) assert(soc.gpio_data->cam_gpio_common_tbl[i].gpio == (unsigned)gpios->gpios[i]);
    struct property *nums = property("gpio-req-tbl-num");
    if (nums) {
        assert(soc.gpio_data->cam_gpio_req_tbl_size == nums->count && allocation_live == 3);
        for (int i = 0; i < nums->count; i++) {
            struct gpio *entry = &soc.gpio_data->cam_gpio_req_tbl[i];
            assert(entry->gpio == (unsigned)gpios->gpios[nums->values[i]]);
            assert(entry->flags == property("gpio-req-tbl-flags")->values[i]);
            assert(!strcmp(entry->label, property("gpio-req-tbl-label")->strings[i]));
        }
    } else assert(!soc.gpio_data->cam_gpio_req_tbl && !soc.gpio_data->cam_gpio_req_tbl_size && allocation_live == 2);
    if (!strcmp(test, "soc-request-success-release")) {
        assert(!cam_soc_util_request_gpio_table(&soc, true));
        assert(gpio_requests == 2 && gpio_successes == 2);
        assert(!cam_soc_util_request_gpio_table(&soc, false) && gpio_frees == 2);
    } else if (!strcmp(test, "soc-request-missing-table-rejected")) {
        assert(cam_soc_util_request_gpio_table(&soc, true) == -EINVAL && !gpio_requests);
    } else if (!strcmp(test, "soc-request-first-error-not-hidden") || !strcmp(test, "soc-request-last-error-propagates")) {
        unsigned failed_index = !strcmp(test, "soc-request-last-error-propagates");
        gpio_request_fail_pin = soc.gpio_data->cam_gpio_req_tbl[failed_index].gpio;
        gpio_request_error = -EBUSY;
        gpio_owned[700] = true; /* Another caller's GPIO must survive rollback. */
        int rc = cam_soc_util_request_gpio_table(&soc, true);
        if (rc != -EBUSY)
            fprintf(stderr, "observed SOC GPIO table request rc=%d expected=%d requests=%u successes=%u failed_pin=%d\n",
                    rc, gpio_request_error, gpio_requests, gpio_successes, gpio_request_fail_pin);
        assert(rc == -EBUSY && "a later successful GPIO request must not erase an earlier failure");
        assert(gpio_requests == failed_index + 1 && gpio_successes == failed_index);
        assert(gpio_frees == failed_index && gpio_owned[700]);
        for (unsigned i = 0; i < ARRAY_SIZE(gpio_owned); i++)
            if (i != 700) assert(!gpio_owned[i] && "production must release preceding requests before returning an error");
        gpio_free(700);
        release_soc_metadata(&soc);
        return;
    }
    release_soc_metadata(&soc);
}
static void run_parser(const char *test);
static void run_sensor(const char *test);
int main(int argc, char **argv)
{
    assert(argc == 2);
    initialize();
    const char *test = argv[1];
    if (!strncmp(test, "bind-", 5)) run_bind(test);
    else if (!strncmp(test, "shared-", 7)) run_shared(test);
    else if (!strncmp(test, "req-", 4)) run_req(test);
    else if (!strncmp(test, "soc-", 4)) run_soc(test);
    else if (!strncmp(test, "parse-", 6)) run_parser(test);
    else if (!strncmp(test, "sensor-", 7)) run_sensor(test);
    else abort();
    finish();
    puts("ok");
    return 0;
}
'''


PARSER_CASES = r'''
static void run_parser(const char *test)
{
    if (!strcmp(test, "parse-optional-no-properties-zero-counts") ||
        !strcmp(test, "parse-optional-names-only-zero-counts") ||
        !strcmp(test, "parse-optional-modern-empty-zero-counts") ||
        !strcmp(test, "parse-optional-legacy-empty-zero-counts") ||
        !strcmp(test, "parse-optional-shared-empty-zero-counts") ||
        !strcmp(test, "parse-optional-modern-empty-no-legacy-fallback")) {
        if (!strcmp(test, "parse-optional-names-only-zero-counts"))
            add_property("shared-pctrl-gpio-names", PROP_STRING, 1)->strings[0] = names[0];
        if (!strcmp(test, "parse-optional-modern-empty-zero-counts") ||
            !strcmp(test, "parse-optional-modern-empty-no-legacy-fallback")) modern_fixture(0);
        if (!strcmp(test, "parse-optional-legacy-empty-zero-counts"))
            add_property("gpios-shared-pinctrl", PROP_U32, 0);
        if (!strcmp(test, "parse-optional-shared-empty-zero-counts"))
            add_property("gpios-shared", PROP_U32, 0);
        if (!strcmp(test, "parse-optional-modern-empty-no-legacy-fallback"))
            add_property("gpios-shared-pinctrl", PROP_U32, 2);
        struct cam_res_mgr conf = { .pstatus = PINCTRL_STATUS_PUT };
        conf.dt.num_shared_gpio = conf.dt.num_shared_pctrl_gpio = 77;
        cam_res = &conf;
        /* Absent/empty optional properties now succeed, with both counts reset. */
        assert(!cam_res_mgr_parse_dt_shared_gpio(&platform.dev) && conf.dt.num_shared_gpio == 0);
        assert(!cam_res_mgr_parse_dt_shared_pinctrl_gpio(&platform.dev) && conf.dt.num_shared_pctrl_gpio == 0);
        assert(!cam_res_mgr_parse_dt(&platform.dev));
        assert(!conf.shared_gpio_enabled && conf.pstatus == PINCTRL_STATUS_PUT && !conf.pinctrl);
        assert(!pinctrl_gets && !lookups && !selects && !gpio_requests && !allocation_calls);
        struct property *legacy = property("gpios-shared-pinctrl");
        if (legacy && legacy->count) assert(!legacy->raw_counts && !legacy->raw_reads);
        cam_res = NULL;
        return;
    }
    modern_fixture(2);
    struct cam_res_mgr conf = { .pstatus = PINCTRL_STATUS_PUT };
    cam_res = &conf;
    int expected = -ENODEV;
    if (!strcmp(test, "parse-provider-no-device-preserved"))
        property("shared-pinctrl-gpios")->gpios[0] = expected;
    else if (!strcmp(test, "parse-count-no-device-preserved"))
        property("shared-pinctrl-gpios")->count_error = expected;
    else if (!strcmp(test, "parse-provider-error-no-legacy-fallback")) {
        property("shared-pinctrl-gpios")->gpios[0] = expected = -EPROBE_DEFER;
        add_property("gpios-shared-pinctrl", PROP_U32, 2);
    } else abort();
    assert(cam_res_mgr_parse_dt_shared_pinctrl_gpio(&platform.dev) == expected);
    struct property *legacy = property("gpios-shared-pinctrl");
    if (legacy) assert(!legacy->raw_counts && !legacy->raw_reads);
    assert(!pinctrl_gets && !gpio_requests && !allocation_live);
    assert(conf.pstatus == PINCTRL_STATUS_PUT);
    cam_res = NULL;
}
'''


SENSOR_CASES = r'''
static void assert_sensor_shared_refs(unsigned gpio, unsigned table_refs, unsigned previous_refs)
{
    struct cam_gpio_res *res = cam_res_mgr_find_if_gpio_in_list(gpio);
    assert(res);
    unsigned current = 0, previous = 0, total = 0;
    struct cam_dev_res *dev;
    list_for_each_entry(dev, &res->dev_list, list) {
        total++;
        if (dev->dev == &platform.dev) current++;
        if (dev->dev == &second_client) previous++;
    }
    assert(current == table_refs && previous == previous_refs);
    assert(total == table_refs + previous_refs);
}
static void run_sensor(const char *test)
{
    modern_fixture(2);
    bind_success();
    unsigned shared = cam_res->dt.shared_pctrl_gpio[0];
    unsigned new_shared = cam_res->dt.shared_pctrl_gpio[1];
    struct gpio previous = { .gpio = shared, .flags = 1, .label = "earlier-camera-consumer" };
    assert(!cam_res_mgr_gpio_request(&second_client, shared, previous.flags, previous.label));
    assert_sensor_shared_refs(shared, 0, 1);
    assert(allocation_live == 3 && gpio_requests == 1 && gpio_successes == 1 && selects == 1);

    struct gpio table[] = {
        { .gpio = shared, .flags = 1, .label = "sensor-shared-parent" },
        { .gpio = 700, .flags = 2, .label = "sensor-unshared-reset" },
        { .gpio = new_shared, .flags = 1, .label = "sensor-new-shared" },
    };
    struct cam_soc_gpio_data conf = {
        .cam_gpio_common_tbl = table, .cam_gpio_common_tbl_size = ARRAY_SIZE(table),
        .cam_gpio_req_tbl = table, .cam_gpio_req_tbl_size = ARRAY_SIZE(table),
    };
    struct cam_hw_soc_info soc = { .dev = &platform.dev, .gpio_data = &conf };
    unsigned calls_before = allocation_calls;
    unsigned expected_requests = 3, expected_successes = 3, expected_frees = 2, expected_selects = 1;
    int expected = 0;
    if (!strcmp(test, "sensor-table-first-gpio-error")) {
        struct gpio swap = table[0]; table[0] = table[1]; table[1] = swap;
        gpio_request_fail_pin = table[0].gpio; gpio_request_error = expected = -EBUSY;
        expected_requests = 2; expected_successes = 1; expected_frees = 0;
    } else if (!strcmp(test, "sensor-table-first-shared-ref-alloc-error")) {
        allocation_fail_call = calls_before; expected = -ENOMEM;
        expected_requests = expected_successes = 1; expected_frees = 0;
    } else if (!strcmp(test, "sensor-table-last-gpio-error")) {
        gpio_request_fail_pin = new_shared; gpio_request_error = expected = -EBUSY;
        expected_successes = 2; expected_frees = 1;
    } else if (!strcmp(test, "sensor-table-last-pinctrl-error")) {
        select_fail_call = selects; select_error = expected = -EACCES;
        expected_selects = 2;
    } else if (!strcmp(test, "sensor-table-last-shared-node-alloc-error") ||
               !strcmp(test, "sensor-table-last-shared-device-alloc-error")) {
        /* One preceding allocation adds this table's reference to shared. */
        allocation_fail_call = calls_before + 1 + !strcmp(test, "sensor-table-last-shared-device-alloc-error");
        expected = -ENOMEM;
    } else assert(!strcmp(test, "sensor-table-success-shared-owner-release"));

    int rc = cam_sensor_util_request_gpio_table(&soc, 1);
    assert(rc == expected && "sensor wrapper must return the original first request errno");
    if (!expected) {
        assert_sensor_shared_refs(shared, 1, 1);
        assert_sensor_shared_refs(new_shared, 1, 0);
        assert(gpio_owned[shared] && gpio_owned[700] && gpio_owned[new_shared]);
        assert(allocation_live == 6 && gpio_requests == 3 && gpio_successes == 3 && !gpio_frees);
        assert(cam_res->pctrl_res[0].pstatus == PINCTRL_STATUS_ACTIVE && selected[0] == 1);
        assert(cam_res->pctrl_res[1].pstatus == PINCTRL_STATUS_ACTIVE && selected[1] == 1);
        assert(!cam_sensor_util_request_gpio_table(&soc, 0));
        expected_selects = 3;
    }

    /* Assert the real wrapper's rollback/release BEFORE any host cleanup. */
    assert_sensor_shared_refs(shared, 0, 1);
    struct cam_gpio_res *prior = cam_res_mgr_find_if_gpio_in_list(shared);
    assert(prior && cam_res->gpio_res_list.next == &prior->list && cam_res->gpio_res_list.prev == &prior->list);
    assert(!cam_res_mgr_find_if_gpio_in_list(new_shared));
    assert(allocation_live == 3 && gpio_requests == expected_requests && gpio_successes == expected_successes);
    assert(gpio_frees == expected_frees && selects == expected_selects);
    assert(!cam_res->gpio_res_lock.held && locks == unlocks);
    assert(cam_res->pctrl_res[0].pstatus == PINCTRL_STATUS_ACTIVE && selected[0] == 1);
    assert(cam_res->pctrl_res[1].pstatus == (expected ? PINCTRL_STATUS_GOT : PINCTRL_STATUS_SUSPEND));
    assert(selected[1] == (expected ? 0 : 2));
    for (unsigned i = 0; i < ARRAY_SIZE(gpio_owned); i++)
        assert(gpio_owned[i] == (i == shared) && "only the earlier consumer's shared GPIO may remain owned");
    if (!strcmp(test, "sensor-table-first-gpio-error")) assert(allocation_calls == calls_before);
    if (!strcmp(test, "sensor-table-first-shared-ref-alloc-error")) assert(allocation_calls == calls_before + 1);

    allocation_fail_call = select_fail_call = gpio_request_fail_pin = -1;
    /* Release the earlier consumer through the real API, not blanket cleanup. */
    cam_res_mgr_gpio_free_arry(&second_client, &previous, 1);
    assert(!gpio_owned[shared] && allocation_live == 1 && list_empty(&cam_res->gpio_res_list));
    assert(gpio_frees == gpio_successes);
    unbind();
}
'''


OLD_CASES = r'''
int main(int argc, char **argv)
{
    assert(argc == 2);
    initialize();
    int error = !strcmp(argv[1], "old-suspend-defer-falsely-got") ? -EPROBE_DEFER : -EINVAL;
    assert(!strcmp(argv[1], "old-suspend-defer-falsely-got") || !strcmp(argv[1], "old-suspend-invalid-falsely-got"));
    struct cam_res_mgr old = { .pstatus = PINCTRL_STATUS_PUT };
    cam_res = &old;
    old.dt.num_shared_pctrl_gpio = 1;
    old.dt.pctrl_name[0] = names[0];
    old.pctrl_res[0].pstatus = PINCTRL_STATUS_PUT;
    lookup_fail_call = 1; lookup_error = error;
    /* Execute the exact old repeated-active check, with no body substitutions. */
    assert(!cam_res_mgr_shared_pinctrl_init(&platform.dev));
    assert(old.pctrl_res[0].active == &states[0][1]);
    assert(IS_ERR(old.pctrl_res[0].suspend) && PTR_ERR(old.pctrl_res[0].suspend) == error);
    assert(old.pctrl_res[0].pstatus == PINCTRL_STATUS_GOT && old.pstatus == PINCTRL_STATUS_GOT);
    assert(lookups == 2 && !selects && !gpio_requests && !allocation_calls);
    devm_pinctrl_put(old.pinctrl);
    cam_res = NULL;
    finish();
    puts("ok");
    return 0;
}
'''


RES_FUNCTIONS = (
    "static void cam_res_mgr_free_res(",
    "int cam_res_mgr_util_get_idx_from_shared_pctrl_gpio(",
    "static bool cam_res_mgr_gpio_is_in_shared_pctrl_gpio(",
    "static bool cam_res_mgr_gpio_is_in_shared_gpio(",
    "static int cam_res_mgr_shared_pinctrl_select_state(",
    "static int cam_res_mgr_add_device(",
    "static struct cam_gpio_res *cam_res_mgr_find_if_gpio_in_list(",
    "static bool __cam_res_mgr_find_if_gpio_is_shared(",
    "int cam_res_mgr_gpio_request(",
    "bool cam_res_mgr_util_check_if_gpio_is_shared(",
    "static void cam_res_mgr_gpio_free(",
    "void cam_res_mgr_gpio_free_arry(",
    "static int cam_res_mgr_shared_pinctrl_init(",
    "static int cam_res_mgr_parse_dt_shared_gpio(",
    "static int cam_res_mgr_parse_dt_shared_pinctrl_gpio(",
    "static int cam_res_mgr_parse_dt(",
    "static int cam_res_mgr_component_bind(",
    "static void cam_res_mgr_component_unbind(",
)
SOC_FUNCTIONS = (
    "static int cam_soc_util_get_dt_gpio_req_tbl(",
    "static int cam_soc_util_get_gpio_info(",
    "static int cam_soc_util_request_gpio_table(",
)


def translation_unit(old=False):
    records = {}
    header = snapshot(SOC_HEADER)
    macros = re.findall(
        r"^#define\s+CAM_SOC_MAX_(?:BLOCK|BASE|REGULATOR|CLK|OPT_CLK|PINCTRL_MAP)\s+[^\n]+",
        header, re.M,
    )
    if len(macros) != 6:
        raise AssertionError(f"production source mismatch in {SOC_HEADER}: SOC dimension constants")
    phy = re.search(r"^#define\s+CAM_PHY_MAX_CTRL_NO\s+[^\n]+", snapshot(CONTEXT), re.M)
    if not phy:
        raise AssertionError(f"production source mismatch in {CONTEXT}: CAM_PHY_MAX_CTRL_NO")
    text = PRIMITIVES + "\n".join(macros) + "\n" + phy.group() + "\n"
    text += declaration(snapshot(GPIO_HEADER), "struct gpio {", GPIO_HEADER)
    text += declaration(snapshot(IOPORT_HEADER), "struct resource {", IOPORT_HEADER)
    text += declaration(header, "enum cam_vote_level {", SOC_HEADER)
    for signature in (
        "struct cam_soc_reg_map {", "struct cam_soc_pinctrl_state {",
        "struct cam_soc_pinctrl_info {", "struct cam_soc_gpio_data {",
        "struct cam_hw_soc_info {",
    ):
        text += declaration(header, signature, SOC_HEADER)
    text += without_includes(snapshot(PRIVATE))
    text += "\nstatic struct cam_res_mgr *cam_res;\n"
    # This kernel's gpio_is_valid() is >= 0, not an invented fixed GPIO range.
    text += function(GPIO_HEADER, "static inline bool gpio_is_valid(", records)
    text += host_section(BOUNDARIES)
    if old:
        text += function(BEFORE, "static int cam_res_mgr_shared_pinctrl_init(", records)
        text += host_section(OLD_CASES)
    else:
        text += "".join(function(RES, signature, records) for signature in RES_FUNCTIONS)
        text += "".join(function(SOC, signature, records) for signature in SOC_FUNCTIONS)
        text += function(SENSOR, "int cam_sensor_util_request_gpio_table(", records)
        text += host_section(CURRENT_CASES) + host_section(PARSER_CASES) + host_section(SENSOR_CASES)
    return text, records


LIMITATIONS = [
    "HOST-ONLY: no ADB, device access, live bind, writes, restart, or hardware execution",
    "OF phandle counts/provider GPIO returns, GPIO ownership, pinctrl and mutex/list boundaries are tracked doubles",
    "ASAN/UBSAN execute unchanged extracted production C bodies, not the complete kernel/module",
    "No sensor streaming, imaging, CamX/HAL, firmware, flash operation, calibration, or physical-ready claim",
    "Failed component-bind devres is released by the simulated framework; successful SOC metadata by host teardown",
    "Original cam_soc_util.c and cam_sensor_util.c identities are inventory-only; only the supplied original cam_res_mgr.c suspend initializer executes",
    "The current full SOC struct includes mapped_irq_resource; IRQ mapping and target KABI layout are not exercised",
]
EXTRA_FLAGS = ("-fno-pie", "-no-pie", "-fno-sanitize-recover=all", "-Wno-unused-function")


def compile_and_record(cls, old=False):
    snapshot(SUPPORT)
    source, records = translation_unit(old)
    inventory = json.loads(snapshot(INVENTORY))
    original_paths = (
        "drivers/cam_sensor_module/cam_res_mgr/cam_res_mgr.c",
        "drivers/cam_sensor_module/cam_res_mgr/cam_res_mgr_private.h",
        "drivers/cam_utils/cam_soc_util.c",
        "drivers/cam_utils/cam_soc_util.h",
        "drivers/cam_sensor_module/cam_sensor_utils/cam_sensor_util.c",
    )
    original_hashes = {name: inventory[name]["sha256"] for name in original_paths}
    if BEFORE in SNAPSHOTS and hashlib.sha256(SNAPSHOTS[BEFORE]).hexdigest() != original_hashes[original_paths[0]]:
        raise AssertionError(f"production source mismatch: {BEFORE} differs from the original source inventory")
    if old and hashlib.sha256(SNAPSHOTS[PRIVATE]).hexdigest() != original_hashes[original_paths[1]]:
        raise AssertionError(f"production source mismatch: original regression requires unchanged layout in {PRIVATE}")
    entry = {
        "source_sha256": {str(path): hashlib.sha256(data).hexdigest() for path, data in SNAPSHOTS.items()},
        "original_source_sha256_from_inventory": original_hashes,
        "production_function_sha256": records,
        "translation_unit_sha256": hashlib.sha256(source.encode()).hexdigest(),
        "production_function_bodies_rewritten": False,
        "original_suspend_regression": old,
        "compiler": os.environ.get("HOSTCC", "cc"),
        "sanitizers": ["address", "undefined"],
        "extra_compiler_flags": list(EXTRA_FLAGS),
        "hardware_executed": False,
        "limitations": LIMITATIONS,
    }
    PROVENANCE[cls.__name__] = entry
    cls.compile(source, "camera-resources-old-" if old else "camera-resources-current-", extra_flags=EXTRA_FLAGS)
    entry["compiled_binary_sha256"] = hashlib.sha256(cls.binary.read_bytes()).hexdigest()


class CameraResourceProductionTests(NativeTest, unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        compile_and_record(cls)


class CameraOriginalSuspendRegressionTests(NativeTest, unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        compile_and_record(cls, old=True)


CASE_NAMES = (
    "bind-modern-only", "bind-modern-preferred-over-legacy", "bind-legacy-preserves-numbers",
    "bind-full-lifecycle-rebind", "bind-unbind-cleans-metadata-lists",
    "bind-no-properties-disable-sharing", "bind-names-only-disable-sharing",
    "bind-zero-counts-disable-sharing", "bind-modern-empty-disable-sharing", "bind-alloc-fail",
    "bind-phandle-count-invalid", "bind-phandle-count-defer", "bind-phandle-count-overflow",
    "bind-phandle-count-no-device-must-fail",
    "bind-provider-defer-first", "bind-provider-defer-last", "bind-provider-invalid",
    "bind-provider-no-device-must-fail", "bind-gpio-zero",
    "bind-names-too-few", "bind-names-too-many", "bind-names-missing", "bind-names-read-failure",
    "bind-pctrl-count-limit", "bind-pctrl-count-above-limit", "bind-pctrl-last-supported-count",
    "bind-legacy-count-limit", "bind-shared-gpio-count-limit", "bind-shared-gpio-count-above-limit",
    "bind-legacy-read-failure", "bind-pinctrl-get-defer", "bind-pinctrl-get-error", "bind-pinctrl-get-null",
    "bind-active-lookup-error", "bind-active-lookup-defer-last",
    "bind-suspend-lookup-invalid", "bind-suspend-lookup-defer", "bind-suspend-lookup-error-last",
    "shared-gpio-reference-lifecycle", "shared-gpio-zero-reference-lifecycle",
    "shared-null-manager-request-success", "shared-null-manager-request-error",
    "shared-null-manager-release-lifecycle",
    "shared-os-gpio-request-error", "shared-alloc-fail-node", "shared-alloc-fail-device",
    "shared-select-active-error-no-status-change", "shared-select-suspend-error-no-status-change",
    "shared-request-select-error-propagates", "shared-unshared-gpio-passthrough",
    "req-full-table", "req-invalid-index-equal", "req-invalid-index-large", "req-invalid-index-second",
    "req-zero-array-invalid-index", "req-count-at-u8", "req-count-above-u8",
    "req-property-absent", "req-property-empty", "req-num-read-error",
    "req-flags-missing", "req-flags-short", "req-labels-missing", "req-labels-short", "req-label-read-error",
    "req-alloc-fail-values", "req-alloc-fail-table", "req-error-then-retry",
    "soc-full-gpio-and-request-tables", "soc-missing-gpio-property", "soc-zero-gpio-count",
    "soc-null-info", "soc-null-device", "soc-null-node", "soc-count-invalid", "soc-count-defer",
    "soc-count-above-u8", "soc-count-at-u8", "soc-provider-defer-first", "soc-provider-defer-last",
    "soc-provider-invalid", "soc-provider-io-error", "soc-gpio-zero-and-u16-max",
    "soc-gpio-above-u16", "soc-gpio-int-max",
    *(f"soc-alloc-fail-{i}" for i in range(5)),
    "soc-bad-req-index-equal", "soc-bad-req-index-large", "soc-bad-req-flags", "soc-bad-req-label",
    "soc-req-count-above-u8", "soc-request-success-release", "soc-request-missing-table-rejected",
    "soc-request-first-error-not-hidden", "soc-request-last-error-propagates",
    "parse-provider-no-device-preserved", "parse-count-no-device-preserved",
    "parse-provider-error-no-legacy-fallback",
    "parse-optional-no-properties-zero-counts", "parse-optional-names-only-zero-counts",
    "parse-optional-modern-empty-zero-counts", "parse-optional-legacy-empty-zero-counts",
    "parse-optional-shared-empty-zero-counts", "parse-optional-modern-empty-no-legacy-fallback",
    "sensor-table-success-shared-owner-release", "sensor-table-first-gpio-error",
    "sensor-table-first-shared-ref-alloc-error", "sensor-table-last-gpio-error",
    "sensor-table-last-pinctrl-error", "sensor-table-last-shared-node-alloc-error",
    "sensor-table-last-shared-device-alloc-error",
)
for case in CASE_NAMES:
    setattr(CameraResourceProductionTests, "test_" + case.replace("-", "_"), lambda self, c=case: self.check(c))
for case in ("old-suspend-invalid-falsely-got", "old-suspend-defer-falsely-got"):
    setattr(CameraOriginalSuspendRegressionTests, "test_" + case.replace("-", "_"), lambda self, c=case: self.check(c))


if __name__ == "__main__":
    # Assertion witnesses must not create a core file in the production tree.
    _, hard_core_limit = resource.getrlimit(resource.RLIMIT_CORE)
    resource.setrlimit(resource.RLIMIT_CORE, (0, hard_core_limit))
    program = unittest.main(exit=False, verbosity=2)
    changed = {}
    for path, before in SNAPSHOTS.items():
        after = path.read_bytes()
        if after != before:
            changed[str(path)] = hashlib.sha256(after).hexdigest()
    PROVENANCE["standalone_result"] = {
        "tests_run": program.result.testsRun,
        "failures": [test.id() for test, _ in program.result.failures],
        "errors": [test.id() for test, _ in program.result.errors],
        "skips": [test.id() for test, _ in program.result.skipped],
        "successful": program.result.wasSuccessful() and not changed,
        "sources_changed_during_run_sha256": changed,
        "test_file_sha256": hashlib.sha256(Path(__file__).read_bytes()).hexdigest(),
        "asan_options": os.environ.get("ASAN_OPTIONS"),
        "ubsan_options": os.environ.get("UBSAN_OPTIONS"),
    }
    print("PROVENANCE " + json.dumps(PROVENANCE, sort_keys=True, ensure_ascii=False), flush=True)
    if changed:
        print("SOURCE MISMATCH: production sources changed during this run; results bind to recorded snapshots", file=sys.stderr)
    sys.exit(0 if program.result.wasSuccessful() and not changed else 1)
