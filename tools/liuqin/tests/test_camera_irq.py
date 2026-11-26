#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-only
"""HOST-ONLY production-C witnesses for camera's lazy, named Linux 6.6 IRQ.

Execute unchanged camera helper/caller bodies and the real OF, fwnode and
platform lookup bodies. The supplied original caller executes separately,
without renaming it. Provider parsing/domain/mapping, device allocation and
IRQ request/enable/disable are explicit OS-boundary doubles. No IRQ is actually
requested, enabled, delivered or handled; no device, ADB or hardware is accessed.

The full DT caller's unrelated regulator/clock/GPIO loaders are fixture doubles,
not evidence about those subsystems. Standalone -B runs print snapshot SHA-256
provenance and fail on source drift, rather than silently testing a stale body.
"""
import hashlib
import json
import os
from pathlib import Path
import re
import resource
import sys
import unittest

from qseecom_test_support import KERNEL, NativeTest, production_function

CAMERA = KERNEL.parent / "android_kernel_xiaomi_sm8450-modules-6.6/qcom/opensource/camera-kernel"
SOC = CAMERA / "drivers/cam_utils/cam_soc_util.c"
HEADER = SOC.with_suffix(".h")
CONTEXT = CAMERA / "drivers/cam_core/cam_context.h"
FROZEN = Path("/tmp/opencode/v63-camera-build01/camera")
BEFORE = FROZEN / "drivers/cam_utils/cam_soc_util.c"
BEFORE_HEADER = BEFORE.with_suffix(".h")
IOPORT = KERNEL / "include/linux/ioport.h"
PROVENANCE = {}
SNAPSHOTS = {}
EXTRA_FLAGS = ("-fno-pie", "-no-pie", "-fno-sanitize-recover=all",
               "-Wno-unused-function", "-Wno-unused-parameter")


def snapshot(path):
    if path not in SNAPSHOTS:
        try:
            SNAPSHOTS[path] = path.read_bytes()
        except OSError as error:
            raise AssertionError(f"source incompatibility: cannot read {path}: {error}") from error
    return SNAPSHOTS[path].decode("utf-8")


def declaration(path, signature):
    text = snapshot(path)
    try:
        start = text.index(signature)
        body = text.index("{", start)
        depth, end = 1, body + 1
        while depth:
            depth += (text[end] == "{") - (text[end] == "}")
            end += 1
        return text[start:text.index(";", end) + 1] + "\n"
    except (ValueError, IndexError) as error:
        raise AssertionError(f"source incompatibility: {path}: {signature}") from error


def macro(path, name):
    lines = snapshot(path).splitlines(keepends=True)
    pattern = re.compile(r"^#define\s+" + re.escape(name) + r"(?:\(|\s)")
    try:
        start = next(i for i, line in enumerate(lines) if pattern.match(line))
        end = start
        while lines[end].rstrip().endswith("\\"):
            end += 1
        return "".join(lines[start:end + 1])
    except (StopIteration, IndexError) as error:
        raise AssertionError(f"source incompatibility: {path}: macro {name}") from error


def function(path, signature, records):
    text = snapshot(path)
    try:
        body = production_function(text, signature)
    except (ValueError, IndexError) as error:
        raise AssertionError(f"source incompatibility: {path}: {signature}") from error
    records[f"{path}::{signature}"] = hashlib.sha256(body.encode()).hexdigest()
    line = text[:text.index(body.rstrip("\n"))].count("\n") + 1
    return f"#line {line} {json.dumps(str(path), ensure_ascii=False)}\n" + body


def host_section(body):
    path = Path(__file__).resolve()
    text = snapshot(path)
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
typedef uint32_t u32;
typedef uint64_t u64;
typedef uint64_t resource_size_t;
typedef int (*irq_handler_t)(int, void *);
#define __iomem
#define GFP_KERNEL 0
#define EPROBE_DEFER 517
#define PLATFORM_DEVID_NONE (-1)
#define unlikely(x) (x)
#define IS_ERR(p) ((uintptr_t)(p) >= (uintptr_t)-4095)
#define IS_ERR_OR_NULL(p) (!(p) || IS_ERR(p))
#define ARRAY_SIZE(a) (sizeof(a) / sizeof((a)[0]))
static unsigned warnings, diagnostics;
#define WARN(x, ...) ((x) ? (warnings++, true) : false)
#define WARN_ON(x) WARN(x)
#define pr_debug(...) ((void)0)
#define CAM_ERR(...) ((void)diagnostics++)
#define CAM_DBG(...) ((void)0)
#define CAM_INFO(...) ((void)0)
/* Minimal device-model carriers are doubles, not kernel ABI declarations. */
struct device_node;
struct fwnode_handle;
struct fwnode_operations {
    int (*irq_get)(const struct fwnode_handle *, unsigned);
    int (*property_read_string_array)(const struct fwnode_handle *,
                                      const char *, const char **, size_t);
};
struct fwnode_handle {
    const struct fwnode_operations *ops;
    struct fwnode_handle *secondary;
    struct device_node *node;
};
struct property { const char *name; const void *value; int length; };
struct device_node {
    struct fwnode_handle fwnode;
    struct property *properties;
    size_t num_properties;
    unsigned refs;
};
struct device {
    struct device_node *of_node, *host_node_ref;
    struct fwnode_handle *fwnode;
    struct device *parent;
};
struct platform_device {
    struct device dev;
    unsigned num_resources;
    struct resource *resource;
};
struct of_phandle_args { struct device_node *np; int args_count; u32 args[3]; };
struct irq_domain { int unused; };
'''

COMMON = r'''
static struct resource sentinel;
static struct cam_hw_soc_info fixture(struct platform_device *p, const char *name)
{
    return (struct cam_hw_soc_info) {
        .pdev = p, .dev = &p->dev, .dev_name = "camera-host-only", .irq_name = name,
    };
}
static void poison_cache(struct cam_hw_soc_info *s)
{
    s->mapped_irq_resource = (struct resource) {
        .start = 77, .end = 88, .flags = IORESOURCE_MEM,
        .name = "not-an-irq", .desc = 0xbeef, .parent = &sentinel,
        .sibling = &sentinel, .child = &sentinel,
    };
}
static void mapped(const struct cam_hw_soc_info *s, unsigned irq)
{
    assert(s->irq_line == &s->mapped_irq_resource);
    assert(s->irq_line->start == irq && s->irq_line->end == irq && irq > 0);
    assert(s->irq_line->flags == IORESOURCE_IRQ && s->irq_line->name == s->irq_name);
    assert(!s->irq_line->desc && !s->irq_line->parent && !s->irq_line->sibling && !s->irq_line->child);
}
'''

OF_BOUNDARIES = r'''
static const char irq_names[] = "cam0_irq\0cam1_irq";
static const char reg_names[] = "cam-registers";
static const char label[] = "host-camera-fixture";
static const char compatible[] = "qcom,host-camera-fixture";
static struct property props[] = {
    { "interrupt-names", irq_names, sizeof(irq_names) },
    { "reg-names", reg_names, sizeof(reg_names) },
    { "label", label, sizeof(label) },
    { "compatible", compatible, sizeof(compatible) },
};
static struct device_node node, provider;
static struct device platform_bus;
static struct irq_domain domain;
static bool domain_present = true;
static int parse_error;
static unsigned provider_irq[] = { 431, 271 };
static const u32 raw_hwirq[] = { 75, 76 };
static unsigned parse_calls, domain_calls, mapping_calls, provider_puts, last_index;
static unsigned allocation_live, allocations, frees, loader_calls, error_calls;
static unsigned request_calls, disable_calls, enable_calls, last_irq;
static int request_error, owner;
static char events[16];
static size_t event_count;
static void event(char c) { assert(event_count < sizeof(events) - 1); events[event_count++] = c; }
static void *kcalloc(size_t count, size_t size, int flags)
{
    assert(flags == GFP_KERNEL && count && size && count <= SIZE_MAX / size);
    void *p = calloc(count, size);
    assert(p); allocation_live++; allocations++; return p;
}
static void kfree(void *p) { if (p) { assert(allocation_live); allocation_live--; frees++; free(p); } }
static struct device_node *of_node_get(struct device_node *n) { assert(n); n->refs++; return n; }
static void of_node_put(struct device_node *n)
{
    assert(n && n->refs); n->refs--; if (n == &provider) provider_puts++;
}
static struct platform_device *platform_device_alloc(const char *name, int id)
{
    assert(!*name && id == PLATFORM_DEVID_NONE);
    return calloc(1, sizeof(struct platform_device));
}
static void platform_device_put(struct platform_device *p)
{
    if (p->dev.host_node_ref) of_node_put(p->dev.host_node_ref);
    kfree(p->resource); free(p);
}
static int of_address_count(struct device_node *n) { assert(n == &node); return 1; }
static int of_address_to_resource(struct device_node *n, int index, struct resource *r)
{
    assert(n == &node && index == 0);
    *r = (struct resource) { .start = 0xac00000, .end = 0xac00fff,
                            .flags = IORESOURCE_MEM, .name = reg_names };
    return 0;
}
static struct fwnode_handle *of_fwnode_handle(struct device_node *n) { return &n->fwnode; }
static struct device_node *to_of_node(const struct fwnode_handle *f) { return f->node; }
static struct fwnode_handle *dev_fwnode(struct device *d) { return d->fwnode; }
static void device_set_node(struct device *d, struct fwnode_handle *f)
{
    d->fwnode = f; d->of_node = d->host_node_ref = f->node;
}
static int dev_set_name(struct device *d, const char *fmt, ...) { (void)d; (void)fmt; return 0; }
static void of_device_make_bus_id(struct device *d) { assert(d->of_node == &node); }
static struct property *of_find_property(const struct device_node *n, const char *name, int *len)
{
    assert(n == &node);
    for (size_t i = 0; i < n->num_properties; i++) {
        struct property *p = &n->properties[i];
        if (p->name && !strcmp(p->name, name)) { if (len) *len = p->length; return p; }
    }
    return NULL;
}
/* The parser supplies a provider tuple, deliberately unlike the Linux virq. */
static int of_irq_parse_one(struct device_node *n, int index, struct of_phandle_args *args)
{
    assert(n == &node && index >= 0 && (unsigned)index < ARRAY_SIZE(raw_hwirq));
    parse_calls++; last_index = index;
    if (parse_error) return parse_error;
    *args = (struct of_phandle_args) { .np = of_node_get(&provider), .args_count = 3,
                                     .args = { 0, raw_hwirq[index], 4 } };
    return 0;
}
static struct irq_domain *irq_find_host(struct device_node *n)
{
    assert(n == &provider && n->refs == 1); domain_calls++;
    return domain_present ? &domain : NULL;
}
static unsigned irq_create_of_mapping(struct of_phandle_args *args)
{
    assert(domain_present && args->np == &provider && args->args_count == 3);
    assert(args->args[0] == 0 && args->args[1] == raw_hwirq[last_index] && args->args[2] == 4);
    mapping_calls++; return provider_irq[last_index];
}
static int dev_err_probe(struct device *d, int error, const char *fmt, ...)
{
    assert(d && error < 0); (void)fmt; error_calls++; return error;
}
/* Non-IRQ caller dependencies: deliberately not exercising their real bodies. */
static int of_property_read_u32(const struct device_node *n, const char *name, u32 *out)
{
    assert(n == &node && !strcmp(name, "cell-index")); *out = 0; return 0;
}
static int of_property_read_u32_array(const struct device_node *n, const char *name, u32 *out, size_t count)
{
    assert(n == &node && !strcmp(name, "reg-cam-base") && count == 1); *out = 0; return 0;
}
#define LOADER(name) static int name(struct cam_hw_soc_info *s) { assert(s && s->pdev); loader_calls++; return 0; }
LOADER(cam_soc_util_get_dt_regulator_info)
LOADER(cam_soc_util_get_dt_clk_info)
LOADER(cam_soc_util_get_gpio_info)
static int cam_cx_ipeak_register_cx_ipeak(struct cam_hw_soc_info *s) { (void)s; assert(0); return -EINVAL; }
/* Record OS handoffs only. Never invoke a handler or create a real IRQ. */
static int handler(int irq, void *data) { (void)irq; (void)data; assert(0); return 0; }
static int devm_request_irq(struct device *d, unsigned irq, irq_handler_t fn,
                            unsigned long flags, const char *name, void *data)
{
    assert(d && irq == provider_irq[last_index] && fn == handler && data == &owner);
    assert(flags == IRQF_TRIGGER_RISING && !strcmp(name, "cam1_irq"));
    request_calls++; last_irq = irq; event('r'); return request_error;
}
static void disable_irq(unsigned irq) { assert(irq == last_irq); disable_calls++; event('d'); }
static void enable_irq(unsigned irq) { assert(irq == last_irq); enable_calls++; event('e'); }
'''

INTEGRATED_CASES = r'''
static const struct fwnode_operations of_ops = {
    .irq_get = of_fwnode_irq_get,
    .property_read_string_array = of_fwnode_property_read_string_array,
};
static struct platform_device *initialize(void)
{
    node = (struct device_node) { .properties = props, .num_properties = ARRAY_SIZE(props) };
    node.fwnode = (struct fwnode_handle) { .ops = &of_ops, .node = &node };
    struct platform_device *p = of_device_alloc(&node, NULL, NULL);
    assert(p && p->num_resources == 1 && resource_type(&p->resource[0]) == IORESOURCE_MEM);
    assert(!platform_get_resource_byname(p, IORESOURCE_IRQ, "cam0_irq"));
    assert(!parse_calls && !mapping_calls && node.refs == 1);
    return p;
}
static void finish(struct platform_device *p)
{
    assert(!provider.refs && (!request_error || !disable_calls));
    assert(warnings == 0 || warnings == 1);
    platform_device_put(p);
    assert(!node.refs && !allocation_live && allocations == frees);
}
static void add_resource(struct platform_device *p, unsigned irq, bool no_of)
{
    struct resource *r = realloc(p->resource, 2 * sizeof(*r)); assert(r);
    p->resource = r; p->num_resources = 2;
    r[1] = (struct resource) { .start = irq, .end = irq, .flags = IORESOURCE_IRQ, .name = "cam0_irq" };
    if (no_of) { p->dev.of_node = NULL; p->dev.fwnode = NULL; }
}
#ifndef ORIGINAL_CALLER
static void failed(struct cam_hw_soc_info *s, int expected)
{
    struct resource before = s->mapped_irq_resource;
    assert(cam_soc_util_resolve_irq(s) == expected && !s->irq_line);
    assert(!memcmp(&before, &s->mapped_irq_resource, sizeof(before)));
}
int main(int argc, char **argv)
{
    assert(argc == 2); const char *t = argv[1];
    struct platform_device *p = initialize();
    struct cam_hw_soc_info s = fixture(p, "cam0_irq"); poison_cache(&s);
    if (!strcmp(t, "platform-zero-resource-einval")) add_resource(p, 0, true);
    if (!strcmp(t, "non-of-named-resource-fallback")) add_resource(p, 381, true);
    if (!strcmp(t, "defer-never-uses-resource-fallback")) add_resource(p, 999, false);
    unsigned count = p->num_resources;
    struct resource saved[2]; memcpy(saved, p->resource, count * sizeof(*saved));
    struct resource *resource_table = p->resource;
    if (!strcmp(t, "of-alloc-mmio-only-old-lookup-absent")) {
        assert(!s.irq_line && !parse_calls && !mapping_calls && !loader_calls);
    } else if (!strcmp(t, "named-lazy-irq-mapped") || !strcmp(t, "provider-number-not-hardcoded")) {
        if (!strcmp(t, "provider-number-not-hardcoded")) provider_irq[0] = 907;
        assert(!cam_soc_util_resolve_irq(&s)); mapped(&s, provider_irq[0]);
        assert(last_index == 0 && parse_calls == 1 && mapping_calls == 1 && provider_puts == 1);
        assert(s.irq_line->start != raw_hwirq[0]);
    } else if (!strcmp(t, "exact-second-name-not-first-index")) {
        char selected[] = "cam1_irq"; s.irq_name = selected;
        assert(!cam_soc_util_resolve_irq(&s)); mapped(&s, 271);
        assert(last_index == 1 && parse_calls == 1 && mapping_calls == 1 && provider_puts == 1);
    } else if (!strcmp(t, "wrong-name-no-index-fallback")) {
        s.irq_name = "CAM0_IRQ"; failed(&s, -ENXIO);
        assert(!parse_calls && !mapping_calls && error_calls == 1);
    } else if (!strcmp(t, "domain-defer-no-cache") || !strcmp(t, "defer-never-uses-resource-fallback")) {
        domain_present = false; failed(&s, -EPROBE_DEFER);
        assert(parse_calls == 1 && domain_calls == 1 && !mapping_calls && provider_puts == 1 && error_calls == 1);
    } else if (!strcmp(t, "of-map-zero-normalized-no-cache")) {
        provider_irq[0] = 0; failed(&s, -ENXIO);
        assert(mapping_calls == 1 && provider_puts == 1 && error_calls == 1);
    } else if (!strcmp(t, "of-parse-einval-normalized-no-cache")) {
        parse_error = -EINVAL; failed(&s, -ENXIO);
        assert(parse_calls == 1 && !domain_calls && !mapping_calls && !provider_puts && error_calls == 1);
    } else if (!strcmp(t, "domain-defer-then-retry")) {
        domain_present = false; failed(&s, -EPROBE_DEFER); domain_present = true;
        provider_irq[0] = 683; assert(!cam_soc_util_resolve_irq(&s)); mapped(&s, 683);
        assert(parse_calls == 2 && mapping_calls == 1 && provider_puts == 2 && error_calls == 1);
    } else if (!strcmp(t, "per-soc-owned-cache-not-shared")) {
        struct cam_hw_soc_info second = fixture(p, "cam1_irq");
        assert(!cam_soc_util_resolve_irq(&s) && !cam_soc_util_resolve_irq(&second));
        mapped(&s, 431); mapped(&second, 271); assert(s.irq_line != second.irq_line && mapping_calls == 2);
    } else if (!strcmp(t, "platform-zero-resource-einval")) {
        failed(&s, -EINVAL); assert(warnings == 1 && error_calls == 1 && !parse_calls && !mapping_calls);
    } else if (!strcmp(t, "non-of-named-resource-fallback")) {
        assert(!cam_soc_util_resolve_irq(&s)); mapped(&s, 381); assert(!parse_calls && !mapping_calls);
    } else if (!strncmp(t, "dt-", 3)) {
        s.irq_name = NULL; int expected = 0;
        struct resource before = s.mapped_irq_resource;
        if (!strcmp(t, "dt-defer-stops-other-loaders")) domain_present = false, expected = -EPROBE_DEFER;
        else if (!strcmp(t, "dt-zero-stops-other-loaders")) provider_irq[0] = 0, expected = -ENXIO;
        else if (!strcmp(t, "dt-no-interrupt-name-optional")) props[0].name = NULL;
        else assert(!strcmp(t, "dt-production-caller-maps-irq"));
        assert(cam_soc_util_get_dt_properties(&s) == expected);
        assert(s.num_mem_block == 1 && s.mem_block[0] == &p->resource[0]);
        if (expected || !props[0].name) {
            assert(!s.irq_line && !memcmp(&before, &s.mapped_irq_resource, sizeof(before)));
            assert(loader_calls == (expected ? 0U : 3U));
            if (!props[0].name) assert(!parse_calls && !mapping_calls);
        } else { mapped(&s, 431); assert(mapping_calls == 1 && loader_calls == 3); }
    } else if (!strncmp(t, "request-", 8)) {
        s.irq_name = "cam1_irq"; assert(!cam_soc_util_resolve_irq(&s)); mapped(&s, 271);
        if (!strcmp(t, "request-error-does-not-disable")) request_error = -EINVAL;
        else assert(!strcmp(t, "request-mapped-number-enable-disable"));
        assert(cam_soc_util_request_irq(s.dev, s.irq_line->start, handler, 0x80,
                                        s.irq_name, &owner, 0xac00000) == (request_error ? -EBUSY : 0));
        assert(request_calls == 1 && last_irq == 271);
        if (request_error) assert(!disable_calls && !enable_calls && !strcmp(events, "r"));
        else {
            assert(disable_calls == 1 && !cam_soc_util_irq_enable(&s) && !cam_soc_util_irq_disable(&s));
            assert(enable_calls == 1 && disable_calls == 2 && !strcmp(events, "rded"));
        }
    } else if (!strcmp(t, "irq-toggle-null-soc")) {
        assert(cam_soc_util_irq_enable(NULL) == -EINVAL && cam_soc_util_irq_disable(NULL) == -EINVAL);
    } else if (!strcmp(t, "irq-toggle-no-line")) {
        assert(cam_soc_util_irq_enable(&s) == -ENODEV && cam_soc_util_irq_disable(&s) == -ENODEV);
    } else assert(0);
    assert(p->resource == resource_table && p->num_resources == count);
    assert(!memcmp(saved, p->resource, count * sizeof(*saved)));
    if (strcmp(t, "platform-zero-resource-einval")) assert(!warnings);
    finish(p); puts("ok"); return 0;
}
#else
int main(int argc, char **argv)
{
    assert(argc == 2 && !strcmp(argv[1], "original-lazy-of-irq-resource-bug"));
    struct platform_device *p = initialize();
    struct cam_hw_soc_info s = fixture(p, NULL);
    assert(cam_soc_util_get_dt_properties(&s) == -ENODEV);
    assert(s.irq_name && !strcmp(s.irq_name, "cam0_irq") && !s.irq_line);
    assert(s.num_mem_block == 1 && s.mem_block[0] == &p->resource[0]);
    assert(!parse_calls && !mapping_calls && !error_calls && !loader_calls);
    assert(p->num_resources == 1 && resource_type(&p->resource[0]) == IORESOURCE_MEM);
    finish(p); puts("ok"); return 0;
}
#endif
'''

DIRECT_BOUNDARY = r'''
/* Artificial public-API boundary, only for the helper's own return contract.
 * Real 6.6 platform_get_irq_byname cannot return zero on its OF path. */
static int boundary_result = 431;
static unsigned boundary_calls;
static struct platform_device *expected_pdev;
static const char *expected_name = "direct-camera-irq";
static int platform_get_irq_byname(struct platform_device *p, const char *name)
{
    assert(p == expected_pdev && name && !strcmp(name, expected_name));
    boundary_calls++; return boundary_result;
}
'''

DIRECT_CASES = r'''
int main(int argc, char **argv)
{
    assert(argc == 2); const char *t = argv[1];
    struct platform_device p = {0}; expected_pdev = &p;
    struct cam_hw_soc_info s = fixture(&p, expected_name); poison_cache(&s);
    struct resource before = s.mapped_irq_resource;
    int expected = 0;
    if (!strcmp(t, "helper-defer-preserved")) boundary_result = expected = -EPROBE_DEFER;
    else if (!strcmp(t, "helper-einval-preserved")) boundary_result = expected = -EINVAL;
    else if (!strcmp(t, "helper-enxio-preserved")) boundary_result = expected = -ENXIO;
    else if (!strcmp(t, "helper-eio-preserved")) boundary_result = expected = -EIO;
    else if (!strcmp(t, "helper-zero-rejected-no-cache")) boundary_result = 0, expected = -EINVAL;
    else if (!strcmp(t, "helper-positive-int-max")) boundary_result = INT_MAX;
    else if (!strcmp(t, "helper-error-leaves-existing-pointer")) {
        s.irq_line = &sentinel; boundary_result = expected = -EINVAL;
    } else assert(!strcmp(t, "helper-provider-number-not-synthesized"));
    struct resource *prior_pointer = s.irq_line;
    assert(cam_soc_util_resolve_irq(&s) == expected && boundary_calls == 1);
    if (expected) {
        assert(s.irq_line == prior_pointer && !memcmp(&before, &s.mapped_irq_resource, sizeof(before)));
    } else {
        mapped(&s, boundary_result);
        if (!strcmp(t, "helper-provider-number-not-synthesized")) {
            boundary_result = 927; assert(!cam_soc_util_resolve_irq(&s)); mapped(&s, 927);
            assert(boundary_calls == 2);
        }
    }
    assert(!warnings); puts("ok"); return 0;
}
'''

KERNEL_FUNCTIONS = (
    (IOPORT, "static inline unsigned long resource_type("),
    (KERNEL / "drivers/of/platform.c", "struct platform_device *of_device_alloc("),
    (KERNEL / "drivers/of/property.c", "int of_property_read_string_helper("),
    (KERNEL / "include/linux/of.h", "static inline int of_property_read_string_array("),
    (KERNEL / "include/linux/of.h", "static inline int of_property_count_strings("),
    (KERNEL / "include/linux/of.h", "static inline int of_property_read_string_index("),
    (KERNEL / "include/linux/of.h", "static inline bool of_property_read_bool("),
    (KERNEL / "drivers/of/property.c", "int of_property_read_string("),
    (KERNEL / "drivers/of/property.c", "static int\nof_fwnode_property_read_string_array("),
    (KERNEL / "lib/string_helpers.c", "int match_string("),
    (KERNEL / "drivers/base/property.c", "int fwnode_property_read_string_array("),
    (KERNEL / "drivers/base/property.c", "int fwnode_property_match_string("),
    (KERNEL / "drivers/of/irq.c", "int of_irq_get("),
    (KERNEL / "drivers/of/property.c", "static int of_fwnode_irq_get("),
    (KERNEL / "drivers/base/property.c", "int fwnode_irq_get("),
    (KERNEL / "drivers/base/property.c", "int fwnode_irq_get_byname("),
    (KERNEL / "drivers/base/platform.c", "struct resource *platform_get_resource_byname("),
    (KERNEL / "drivers/base/platform.c", "static int __platform_get_irq_byname("),
    (KERNEL / "drivers/base/platform.c", "int platform_get_irq_byname("),
)


def translation_unit(mode):
    records = {}
    header = BEFORE_HEADER if mode == "original" else HEADER
    context = FROZEN / "drivers/cam_core/cam_context.h" if mode == "original" else CONTEXT
    source = host_section(PRIMITIVES)
    # Select the real reserve-enabled macro branch; this is a host layout profile,
    # not a claim about a particular running kernel's ABI/configuration.
    kabi = KERNEL / "include/linux/android_kabi.h"
    for path, name in ((kabi, "_ANDROID_KABI_RESERVE"), (kabi, "ANDROID_KABI_RESERVE"),
                       (IOPORT, "IORESOURCE_TYPE_BITS"), (IOPORT, "IORESOURCE_MEM"),
                       (IOPORT, "IORESOURCE_IRQ"), (context, "CAM_PHY_MAX_CTRL_NO")):
        source += macro(path, name)
    source += declaration(IOPORT, "struct resource {")
    for name in ("CAM_SOC_MAX_BLOCK", "CAM_SOC_MAX_BASE", "CAM_SOC_MAX_REGULATOR",
                 "CAM_SOC_MAX_CLK", "CAM_SOC_MAX_OPT_CLK", "CAM_SOC_MAX_PINCTRL_MAP"):
        source += macro(header, name)
    for signature in ("enum cam_vote_level {", "struct cam_soc_reg_map {",
                      "struct cam_soc_pinctrl_state {", "struct cam_soc_pinctrl_info {",
                      "struct cam_soc_gpio_data {", "struct cam_hw_soc_info {"):
        source += declaration(header, signature)
    if mode == "direct":
        source += host_section(COMMON) + host_section(DIRECT_BOUNDARY)
        source += function(SOC, "static int cam_soc_util_resolve_irq(", records)
        return source + host_section(DIRECT_CASES), records
    if mode == "original":
        source += "\n#define ORIGINAL_CALLER 1\n"
        # The original layout predates the embedded cache; its caller is unchanged.
        source += host_section(COMMON.split("static void poison_cache", 1)[0])
    else:
        source += host_section(COMMON)
    source += macro(KERNEL / "include/linux/interrupt.h", "IRQF_TRIGGER_RISING")
    for name in ("fwnode_has_op", "fwnode_call_int_op"):
        source += macro(KERNEL / "include/linux/fwnode.h", name)
    source += host_section(OF_BOUNDARIES)
    for path, signature in KERNEL_FUNCTIONS:
        source += function(path, signature, records)
    if mode != "original":
        for signature in ("static int cam_soc_util_resolve_irq(", "int cam_soc_util_irq_enable(",
                          "int cam_soc_util_irq_disable(", "int cam_soc_util_request_irq("):
            source += function(SOC, signature, records)
    source += function(BEFORE if mode == "original" else SOC, "int cam_soc_util_get_dt_properties(", records)
    return source + host_section(INTEGRATED_CASES), records


LIMITATIONS = [
    "HOST-ONLY: no device/ADB, live IRQ, handler invocation, register access or hardware execution",
    "Unchanged extracted production C bodies, not a full kernel/module build or camera probe",
    "OF property storage/device model/allocation and provider parse/domain/map returns are explicit host doubles",
    "The actual 6.6 fwnode/platform path normalizes OF zero/EINVAL to ENXIO without an IRQ resource; defer survives",
    "Direct-helper zero/errno cases replace only the public platform lookup boundary, not Linux's real semantics",
    "DT caller regulator/clock/GPIO loaders are untested fixture doubles; no streaming/HAL/firmware/readiness claim",
    "IRQ request/enable/disable only record OS call arguments/order; no IRQ delivery, concurrency or devres lifetime proof",
    "Production resource/SOC declarations use a host reserve-enabled layout, not a target ABI/configuration witness",
]


def compile_and_record(cls, mode):
    snapshot(Path(__file__).with_name("qseecom_test_support.py"))
    source, records = translation_unit(mode)
    entry = {
        "source_sha256": {str(path): hashlib.sha256(data).hexdigest() for path, data in SNAPSHOTS.items()},
        "production_function_sha256": records,
        "translation_unit_sha256": hashlib.sha256(source.encode()).hexdigest(),
        "production_function_bodies_rewritten": False,
        "production_functions_executed": True,
        "original_bug_reproduced": mode == "original",
        "lookup_boundary": "artificial public-API double" if mode == "direct" else "actual Linux OF/fwnode/platform C",
        "configuration": "CONFIG_CAM_PRESIL unset; host resource KABI reserves enabled",
        "compiler": os.environ.get("HOSTCC", "cc"),
        "sanitizers": ["address", "undefined"],
        "extra_compiler_flags": list(EXTRA_FLAGS),
        "hardware_executed": False,
        "limitations": LIMITATIONS,
    }
    PROVENANCE[cls.__name__] = entry
    cls.compile(source, "camera-irq-" + mode + "-", extra_flags=EXTRA_FLAGS)
    entry["compiled_binary_sha256"] = hashlib.sha256(cls.binary.read_bytes()).hexdigest()


class CameraNamedIrqProductionTests(NativeTest, unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        compile_and_record(cls, "integrated")


class CameraIrqHelperContractTests(NativeTest, unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        compile_and_record(cls, "direct")


class CameraOriginalIrqRegressionTests(NativeTest, unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        compile_and_record(cls, "original")


class CameraIrqSourceContractTests(unittest.TestCase):
    def test_real_caller_uses_named_helper_not_old_resource_lookup(self):
        current = production_function(snapshot(SOC), "int cam_soc_util_get_dt_properties(")
        helper = production_function(snapshot(SOC), "static int cam_soc_util_resolve_irq(")
        original = production_function(snapshot(BEFORE), "int cam_soc_util_get_dt_properties(")
        self.assertIn("rc = cam_soc_util_resolve_irq(soc_info);", current)
        self.assertNotRegex(current, r"platform_get_resource_byname\s*\([^;]*IORESOURCE_IRQ")
        self.assertIn("platform_get_irq_byname(soc_info->pdev, soc_info->irq_name)", helper)
        self.assertNotIn("dummy_irq_line", helper)
        self.assertRegex(original, r"platform_get_resource_byname\s*\([^;]*IORESOURCE_IRQ")


INTEGRATED_NAMES = (
    "of-alloc-mmio-only-old-lookup-absent", "named-lazy-irq-mapped", "provider-number-not-hardcoded",
    "exact-second-name-not-first-index", "wrong-name-no-index-fallback", "domain-defer-no-cache",
    "of-map-zero-normalized-no-cache", "of-parse-einval-normalized-no-cache", "domain-defer-then-retry",
    "per-soc-owned-cache-not-shared", "platform-zero-resource-einval", "non-of-named-resource-fallback",
    "defer-never-uses-resource-fallback", "dt-production-caller-maps-irq", "dt-defer-stops-other-loaders",
    "dt-zero-stops-other-loaders", "dt-no-interrupt-name-optional", "request-mapped-number-enable-disable",
    "request-error-does-not-disable", "irq-toggle-null-soc", "irq-toggle-no-line",
)
DIRECT_NAMES = (
    "helper-provider-number-not-synthesized", "helper-defer-preserved", "helper-einval-preserved",
    "helper-enxio-preserved", "helper-eio-preserved", "helper-zero-rejected-no-cache",
    "helper-positive-int-max", "helper-error-leaves-existing-pointer",
)
for cls, cases in ((CameraNamedIrqProductionTests, INTEGRATED_NAMES),
                   (CameraIrqHelperContractTests, DIRECT_NAMES),
                   (CameraOriginalIrqRegressionTests, ("original-lazy-of-irq-resource-bug",))):
    for case in cases:
        setattr(cls, "test_" + case.replace("-", "_"), lambda self, c=case: self.check(c))
del cls, cases, case


if __name__ == "__main__":
    _, hard_core_limit = resource.getrlimit(resource.RLIMIT_CORE)
    resource.setrlimit(resource.RLIMIT_CORE, (0, hard_core_limit))
    program = unittest.main(exit=False, verbosity=2)
    changed = {}
    for path, before in SNAPSHOTS.items():
        try:
            after = path.read_bytes()
            if after != before:
                changed[str(path)] = hashlib.sha256(after).hexdigest()
        except OSError as error:
            changed[str(path)] = str(error)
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
        print("SOURCE INCOMPATIBILITY: sources changed during this run; evidence binds to snapshots", file=sys.stderr)
    sys.exit(0 if program.result.wasSuccessful() and not changed else 1)
