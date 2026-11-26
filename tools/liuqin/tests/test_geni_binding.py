#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0
"""Test real GENI binding helpers with mocked OF, clocks and devres (no MMIO)."""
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
#include <stdbool.h>
#include <stdint.h>
#include <stdio.h>
#include <string.h>
#define EPROBE_DEFER 517
#define __iomem
#define MAX_CLKS 2
#define ARRAY_SIZE(a) (sizeof(a) / sizeof((a)[0]))
#define ERR_PTR(e) ((void *)(intptr_t)(e))
#define PTR_ERR(p) ((long)(intptr_t)(p))
#define IS_ERR(p) ((uintptr_t)(p) >= (uintptr_t)-4095)
#define IS_ERR_OR_NULL(p) (!(p) || IS_ERR(p))
#define DL_FLAG_AUTOREMOVE_CONSUMER 1
#define dev_err(...) ((void)0)
#define dev_err_ratelimited(...) ((void)0)
struct clk { int refs, error; };
struct clk_bulk_data { const char *id; struct clk *clk; };
struct device_node {
    const char *compatible;
    bool phandle_present, interconnects, clock_names;
    int refs;
    struct device_node *owner;
    struct clk *m, *s;
};
struct action { void (*fn)(void *); void *data; };
struct device {
    struct device_node *of_node;
    struct device *parent;
    void *drvdata;
    int refs;
    bool acpi;
    struct action actions[16];
    int action_count;
};
struct platform_device { struct device dev; };
struct device_link { int unused; };
static struct platform_device wrapper_pdev;
static struct device_node *nodes[4];
static int node_count;
static bool missing_device, link_failure;
static int links, action_calls, fail_action = -1;
static struct device *get_device(struct device *dev) { if (dev) dev->refs++; return dev; }
static void put_device(void *p) { struct device *d = p; assert(d->refs > 0); d->refs--; }
static void *dev_get_drvdata(struct device *d) { return d->drvdata; }
static bool of_property_read_bool(struct device_node *n, const char *name)
{
    if (!n) return false;
    return !strcmp(name, "qcom,wrapper-core") ? n->phandle_present : n->interconnects;
}
static struct device_node *of_parse_phandle(struct device_node *n, const char *name, int i)
{
    (void)name; (void)i;
    if (n->owner) n->owner->refs++;
    return n->owner;
}
static void of_node_put(struct device_node *n) { if (n) { assert(n->refs > 0); n->refs--; } }
static bool of_device_is_compatible(struct device_node *n, const char *s)
{ return n && n->compatible && !strcmp(n->compatible, s); }
static struct platform_device *of_find_device_by_node(struct device_node *n)
{
    assert(n == wrapper_pdev.dev.of_node);
    if (missing_device) return NULL;
    get_device(&wrapper_pdev.dev);
    return &wrapper_pdev;
}
static struct device_link *device_link_add(struct device *a, struct device *b, int flags)
{
    static struct device_link link;
    assert(a != b && flags == DL_FLAG_AUTOREMOVE_CONSUMER);
    links++;
    return link_failure ? NULL : &link;
}
static int devm_add_action_or_reset(struct device *d, void (*fn)(void *), void *p)
{
    if (action_calls++ == fail_action) { fn(p); return -ENOMEM; }
    assert(d->action_count < (int)ARRAY_SIZE(d->actions));
    d->actions[d->action_count++] = (struct action){ fn, p };
    return 0;
}
static void cleanup(struct device *d)
{
    while (d->action_count) { struct action a = d->actions[--d->action_count]; a.fn(a.data); }
}
static struct device_node *next_node(struct device_node *previous)
{
    int index = 0;
    if (previous) {
        while (index < node_count && nodes[index] != previous) index++;
        of_node_put(previous); index++;
    }
    if (index == node_count) return NULL;
    nodes[index]->refs++;
    return nodes[index];
}
#define for_each_node_with_property(n, p) for ((n) = next_node(NULL); (n); (n) = next_node(n))
static int of_property_match_string(struct device_node *n, const char *p, const char *s)
{ (void)p; (void)s; return n->clock_names ? 0 : -EINVAL; }
static struct clk *of_clk_get_by_name(struct device_node *n, const char *s)
{
    struct clk *c = !strcmp(s, "m-ahb") ? n->m : n->s;
    if (!c) return ERR_PTR(-ENOENT);
    if (c->error) return ERR_PTR(c->error);
    c->refs++; return c;
}
static void clk_put(void *p) { struct clk *c = p; assert(c->refs > 0); c->refs--; }
struct icc_path { int refs; };
static struct icc_path paths[3];
static struct device *icc_owners[3];
static const char *icc_names_seen[3];
static int icc_calls, fail_icc = -1;
static struct icc_path *of_icc_get(struct device *d, const char *name)
{
    int i = icc_calls++;
    assert(i < 3);
    icc_owners[i] = d; icc_names_seen[i] = name;
    if (i == fail_icc) return ERR_PTR(-EPROBE_DEFER);
    paths[i].refs++; return &paths[i];
}
static void icc_put(void *p) { struct icc_path *x = p; assert(x->refs > 0); x->refs--; }
static void mock_icc_put(void *p) { icc_put(p); }
static struct icc_path *devm_of_icc_get(struct device *d, const char *name)
{
    struct icc_path *p = of_icc_get(d, name);
    if (!IS_ERR(p)) {
        int ret = devm_add_action_or_reset(d, mock_icc_put, p);
        if (ret) return ERR_PTR(ret);
    }
    return p;
}
static bool has_acpi_companion(struct device *d) { return d->acpi; }
#define GENI_TO_CORE 0
#define CPU_TO_GENI 1
#define GENI_TO_DDR 2
struct geni_icc_path { struct icc_path *path; unsigned avg_bw; };
struct geni_wrapper;
struct geni_se { struct device *dev; struct geni_wrapper *wrapper; struct geni_icc_path icc_paths[3]; };
"""

CASES = r"""
int main(int argc, char **argv)
{
    assert(argc == 2);
    struct clk m = { 0 }, s = { 0 };
    struct device_node wrapper_node = { .compatible = "qcom,qupv3-geni-se" };
    struct device_node engine_node = { .phandle_present = true, .owner = &wrapper_node,
                                       .clock_names = true, .m = &m, .s = &s };
    struct device soc = { .refs = 1 };
    struct device engine = { .of_node = &engine_node, .parent = &soc, .refs = 1 };
    struct geni_wrapper wrapper = { .dev = &wrapper_pdev.dev, .num_clks = 2,
        .clks = { { .id = "m-ahb" }, { .id = "s-ahb" } } };
    wrapper_pdev.dev = (struct device){ .of_node = &wrapper_node, .drvdata = &wrapper, .refs = 1 };
    nodes[0] = &engine_node; node_count = 1;
    struct geni_se se = { .dev = &engine, .wrapper = &wrapper };
    if (!strcmp(argv[1], "flat_owner")) {
        assert(geni_se_get_wrapper_dev(&engine) == &wrapper_pdev.dev);
        assert(links == 1 && wrapper_pdev.dev.refs == 2 && soc.refs == 1);
    } else if (!strcmp(argv[1], "nested_owner")) {
        engine_node.phandle_present = false; engine.parent = &wrapper_pdev.dev;
        assert(geni_se_get_wrapper_dev(&engine) == engine.parent && links == 0);
    } else if (!strcmp(argv[1], "missing_wrapper")) {
        missing_device = true;
        assert(PTR_ERR(geni_se_get_wrapper_dev(&engine)) == -EPROBE_DEFER);
    } else if (!strcmp(argv[1], "unbound_wrapper")) {
        wrapper_pdev.dev.drvdata = NULL;
        assert(PTR_ERR(geni_se_get_wrapper_dev(&engine)) == -EPROBE_DEFER);
    } else if (!strcmp(argv[1], "invalid_phandle")) {
        engine_node.owner = NULL;
        assert(PTR_ERR(geni_se_get_wrapper_dev(&engine)) == -EINVAL);
    } else if (!strcmp(argv[1], "wrong_target")) {
        wrapper_node.compatible = "qcom,unrelated-driver";
        assert(PTR_ERR(geni_se_get_wrapper_dev(&engine)) == -EINVAL);
    } else if (!strcmp(argv[1], "link_failure")) {
        link_failure = true;
        assert(PTR_ERR(geni_se_get_wrapper_dev(&engine)) == -ENOMEM);
    } else if (!strcmp(argv[1], "wrapper_action_failure")) {
        fail_action = 0;
        assert(PTR_ERR(geni_se_get_wrapper_dev(&engine)) == -ENOMEM);
    } else if (!strcmp(argv[1], "shared_clocks")) {
        assert(!geni_se_get_legacy_clks(&wrapper_pdev.dev, &wrapper));
        assert(wrapper.clks[0].clk == &m && wrapper.clks[1].clk == &s);
        assert(m.refs == 1 && s.refs == 1);
    } else if (!strcmp(argv[1], "clock_defer")) {
        s.error = -EPROBE_DEFER;
        assert(geni_se_get_legacy_clks(&wrapper_pdev.dev, &wrapper) == -EPROBE_DEFER);
    } else if (!strcmp(argv[1], "clock_action_failure")) {
        fail_action = 1;
        assert(geni_se_get_legacy_clks(&wrapper_pdev.dev, &wrapper) == -ENOMEM);
    } else if (!strcmp(argv[1], "missing_clock_source")) {
        engine_node.clock_names = false;
        assert(geni_se_get_legacy_clks(&wrapper_pdev.dev, &wrapper) == -EINVAL);
    } else if (!strcmp(argv[1], "legacy_icc")) {
        assert(!geni_icc_get(&se, "qup-memory"));
        assert(icc_calls == 3 && icc_owners[0] == &wrapper_pdev.dev);
        assert(!strcmp(icc_names_seen[1], "snoc-llcc") && !strcmp(icc_names_seen[2], "qup-ddr"));
        assert(engine.action_count == 3 && wrapper_pdev.dev.action_count == 0);
    } else if (!strcmp(argv[1], "own_icc")) {
        engine_node.interconnects = true;
        assert(!geni_icc_get(&se, "qup-memory"));
        assert(icc_owners[0] == &engine && !strcmp(icc_names_seen[1], "qup-config"));
    } else if (!strcmp(argv[1], "optional_ddr")) {
        assert(!geni_icc_get(&se, NULL) && icc_calls == 2);
    } else if (!strcmp(argv[1], "icc_defer")) {
        fail_icc = 1;
        assert(geni_icc_get(&se, "qup-memory") == -EPROBE_DEFER);
    } else if (!strcmp(argv[1], "icc_action_failure")) {
        fail_action = 1;
        assert(geni_icc_get(&se, "qup-memory") == -ENOMEM);
    } else { assert(!"unknown case"); }
    cleanup(&engine); cleanup(&wrapper_pdev.dev);
    assert(wrapper_pdev.dev.refs == 1 && wrapper_node.refs == 0 && engine_node.refs == 0);
    assert(m.refs == 0 && s.refs == 0);
    for (unsigned i = 0; i < ARRAY_SIZE(paths); i++) assert(paths[i].refs == 0);
    return 0;
}
"""


def function_source(text, signature):
    start = text.index(signature)
    body = text.index("{", start)
    depth = 1
    end = body + 1
    while depth:
        depth += (text[end] == "{") - (text[end] == "}")
        end += 1
    return text[start:end] + "\n"


class GeniBindingTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory(prefix="liuqin-geni-binding-test-")
        cls.addClassCleanup(cls.tmp.cleanup)
        source = (KERNEL / "drivers/soc/qcom/qcom-geni-se.c").read_text()
        start = source.index("struct geni_wrapper {")
        end = source.index("};", start) + 2
        body = source[start:end] + "\n"
        for signature in ("static void geni_se_put_wrapper_dev(", "struct device *geni_se_get_wrapper_dev(",
                          "static void geni_se_put_legacy_clk(", "static int geni_se_get_legacy_clks(",
                          "static void geni_se_put_legacy_icc(", "int geni_icc_get("):
            body += function_source(source, signature)
        path = Path(cls.tmp.name) / "geni.c"
        path.write_text(SHIM + body + CASES)
        cls.binary = Path(cls.tmp.name) / "geni-test"
        result = subprocess.run(shlex.split(os.environ.get("HOSTCC", "cc")) +
                                ["-std=gnu11", "-g", "-O1", "-Wall", "-Wextra",
                                 "-fsanitize=address,undefined", "-fno-omit-frame-pointer",
                                 str(path), "-o", str(cls.binary)],
                                capture_output=True, text=True, check=False)
        if result.returncode:
            raise RuntimeError(result.stderr)

    def check_case(self, name):
        result = subprocess.run([str(self.binary), name], capture_output=True, text=True, check=False)
        self.assertEqual(result.returncode, 0, result.stderr)


def case_test(name):
    def test(self):
        self.check_case(name)
    return test


for _case in ("flat_owner", "nested_owner", "missing_wrapper", "unbound_wrapper", "invalid_phandle",
              "wrong_target", "link_failure", "wrapper_action_failure", "shared_clocks", "clock_defer",
              "clock_action_failure", "missing_clock_source", "legacy_icc", "own_icc", "optional_ddr",
              "icc_defer", "icc_action_failure"):
    setattr(GeniBindingTests, "test_" + _case, case_test(_case))


if __name__ == "__main__":
    unittest.main()
