#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-only
"""Extracted production PCIe resource C; ASan/UBSan, RAM-only OF/provider shims.

Checks the shipped cape sparse two-PIPE-slot binding, modern binding, exact
defer/errors and devm ownership. No target IO, real clocks/voltage or firmware.
"""
import unittest

from qseecom_test_support import KERNEL, NativeTest, production_function

SOURCE = KERNEL / "drivers/pci/controller/pci-msm.c"

SHIM = r'''
#include <assert.h>
#include <errno.h>
#include <stdbool.h>
#include <stdint.h>
#include <stddef.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <stdarg.h>
typedef uint32_t u32;
#define EPROBE_DEFER 517
#define MAX_PROP_SIZE 32
#define ARRAY_SIZE(a) (sizeof(a) / sizeof((a)[0]))
#define GFP_KERNEL 0
#define ERR_PTR(e) ((void *)(intptr_t)(e))
#define PTR_ERR(p) ((long)(intptr_t)(p))
#define IS_ERR(p) ((uintptr_t)(p) >= (uintptr_t)-4095)
#define IS_ERR_OR_NULL(p) (!(p) || IS_ERR(p))
#define PCIE_ERR(...) ((void)0)
#define PCIE_DBG(...) ((void)0)
struct device_node {
    bool legacy, modern, suppressible, clocks, gdsc, core, phy, domains;
    const char *names[32];
    int name_count, phandle_count, freq_count, sup_count, read_error;
    u32 freq[32], sup[32];
};
struct clk { int index, refs; };
struct regulator { int refs; };
struct device {
    struct device_node *of_node;
    void *allocations[64];
    int alloc_count;
    struct clk *owned[64];
    int own_count;
};
struct platform_device { struct device dev; const char *name; };
struct clk_bulk_data { const char *id; struct clk *clk; };
struct msm_pcie_clk_info_t {
    struct clk *hdl;
    const char *name;
    u32 freq;
    bool suppressible;
    bool enabled;
};
struct msm_pcie_dev_t {
    struct platform_device *pdev;
    u32 rc_idx;
    void *pcie_sm;
    struct msm_pcie_clk_info_t *clk, *pipe_clk;
    unsigned num_clk, num_pipe_clk;
    struct clk *rate_change_clk, *ref_clk_src;
    struct clk *pipe_clk_mux, *pipe_clk_ext_src;
    struct clk *phy_aux_clk_mux, *phy_aux_clk_ext_src;
    struct regulator *gdsc_core, *gdsc_phy;
    struct device *gdsc_pd_core, *gdsc_pd_phy;
};
static struct clk handles[32];
static struct regulator rails[2];
static struct clk_bulk_data bulk[32];
static int fail_alloc = -1, alloc_calls;
static int fail_clock = -1, clock_error = -EPROBE_DEFER, clock_calls;
static int get_order[64], bulk_error, regulator_error, regulator_calls;
static const char *requested_rail;

static bool of_property_present(const struct device_node *n, const char *s)
{
    if (!strcmp(s, "max-clock-frequency-hz")) return n->legacy;
    if (!strcmp(s, "qcom,pcie-clock-frequency")) return n->modern;
    if (!strcmp(s, "clock-suppressible")) return n->suppressible;
    if (!strcmp(s, "clocks")) return n->clocks;
    if (!strcmp(s, "gdsc-vdd-supply")) return n->gdsc;
    if (!strcmp(s, "gdsc-core-vdd-supply")) return n->core;
    if (!strcmp(s, "gdsc-phy-vdd-supply")) return n->phy;
    if (!strcmp(s, "power-domains")) return n->domains;
    assert(0); return false;
}
static int of_property_count_elems_of_size(const struct device_node *n, const char *s, size_t size)
{
    assert(size == sizeof(u32));
    if (!strcmp(s, "max-clock-frequency-hz")) return n->legacy ? n->freq_count : -EINVAL;
    if (!strcmp(s, "qcom,pcie-clock-frequency")) return n->modern ? n->freq_count : -EINVAL;
    assert(!strcmp(s, "clock-suppressible")); return n->suppressible ? n->sup_count : -EINVAL;
}
static int of_property_read_u32_array(const struct device_node *n, const char *s, u32 *dest, size_t count)
{
    if (n->read_error) return n->read_error;
    bool sup = !strcmp(s, "clock-suppressible");
    assert(count <= 32 && count <= (size_t)(sup ? n->sup_count : n->freq_count));
    memcpy(dest, sup ? n->sup : n->freq, count * sizeof(u32)); return 0;
}
static int of_property_count_strings(const struct device_node *n, const char *s)
{ assert(!strcmp(s, "clock-names")); return n->name_count; }
static int of_count_phandle_with_args(const struct device_node *n, const char *s, const char *cells)
{ assert(!strcmp(s, "clocks") && !strcmp(cells, "#clock-cells")); return n->phandle_count; }
static int of_property_read_string_index(const struct device_node *n, const char *s, int i, const char **v)
{ assert(!strcmp(s, "clock-names") && i >= 0 && i < n->name_count); *v = n->names[i]; return 0; }
static int of_property_match_string(const struct device_node *n, const char *s, const char *v)
{
    assert(!strcmp(s, "clock-names"));
    for (int i = 0; i < n->name_count; i++) if (!strcmp(n->names[i], v)) return i;
    return -ENODATA;
}
static void *devm_kcalloc(struct device *d, size_t n, size_t size, int flags)
{
    (void)flags;
    if (alloc_calls++ == fail_alloc) return NULL;
    assert(d->alloc_count < 64 && n <= 32);
    void *p = calloc(n, size); assert(p); d->allocations[d->alloc_count++] = p; return p;
}
static int scnprintf(char *buf, size_t size, const char *fmt, ...)
{
    va_list args; va_start(args, fmt); int n = vsnprintf(buf, size, fmt, args); va_end(args);
    return n < (int)size ? n : (int)size - 1;
}
static long strscpy(char *d, const char *s, size_t n)
{ size_t len = strlen(s); assert(len < n); memcpy(d, s, len + 1); return (long)len; }
static struct clk *devm_clk_get(struct device *d, const char *name)
{
    int i = of_property_match_string(d->of_node, "clock-names", name);
    assert(i >= 0 && clock_calls < 64); get_order[clock_calls++] = i;
    if (i == fail_clock) return ERR_PTR(clock_error);
    assert(d->own_count < 64); handles[i].refs++; d->owned[d->own_count++] = &handles[i]; return &handles[i];
}
static int devm_clk_bulk_get_all(struct device *d, struct clk_bulk_data **out)
{
    if (bulk_error) return bulk_error;
    if (!d->of_node->clocks) return 0;
    for (int i = 0; i < d->of_node->name_count; i++) {
        bulk[i].id = d->of_node->names[i]; bulk[i].clk = devm_clk_get(d, bulk[i].id);
        if (IS_ERR(bulk[i].clk)) return (int)PTR_ERR(bulk[i].clk);
    }
    *out = bulk; return d->of_node->name_count;
}
static struct regulator *devm_regulator_get_optional(struct device *d, const char *name)
{
    assert(d); requested_rail = name; regulator_calls++;
    if (regulator_error) return ERR_PTR(regulator_error);
    return &rails[!strcmp(name, "gdsc-phy-vdd")];
}
static void devres_release(struct device *d)
{
    for (int i = 0; i < d->own_count; i++) { assert(d->owned[i]->refs > 0); d->owned[i]->refs--; }
    d->own_count = 0;
    for (int i = 0; i < d->alloc_count; i++) free(d->allocations[i]);
    d->alloc_count = 0;
}
'''

CASES = r'''
static void legacy(struct device_node *n)
{
    *n = (struct device_node){.legacy=true,.clocks=true,.name_count=14,.phandle_count=14,.freq_count=15};
    const char *names[] = {"pcie_0_pipe_clk","pcie_0_ref_clk_src","pcie_0_aux_clk","pcie_0_cfg_ahb_clk",
        "pcie_0_mstr_axi_clk","pcie_0_slv_axi_clk","pcie_0_ldo","pcie_0_slv_q2a_axi_clk",
        "pcie_phy_refgen_clk","pcie_ddrss_sf_tbu_clk","pcie_aggre_noc_0_axi_clk",
        "pcie_aggre_noc_1_axi_clk","pcie_pipe_clk_mux","pcie_pipe_clk_ext_src"};
    for (int i=0;i<14;i++) {n->names[i]=names[i];handles[i].index=i;}
    n->freq[2]=19200000; n->freq[10]=100000000;
}
static void modern(struct device_node *n)
{
    *n=(struct device_node){.modern=true,.suppressible=true,.clocks=true,.name_count=3,
        .phandle_count=3,.freq_count=3,.sup_count=3,
        .names={"pcie_pipe_clk","pcie_rate_change_clk","pcie_ref_clk_src"},
        .freq={125000000,19200000,0},.sup={0,1,0}};
}
static void assert_no_refs(void)
{for (int i=0;i<32;i++) assert(!handles[i].refs);}
int main(int argc,char **argv)
{
    assert(argc==2); const char *test=argv[1];
    struct device_node n; legacy(&n);
    struct platform_device p={.dev={.of_node=&n},.name="pci-resource-test"};
    struct msm_pcie_dev_t d={.pdev=&p};
    int ret, index;
    if (!strcmp(test,"stock-sparse-index")) {
        assert(!msm_pcie_get_clk(&d)); assert(d.num_clk==23 && d.num_pipe_clk==2);
        assert(d.pipe_clk[0].hdl==&handles[0] && !d.pipe_clk[1].hdl);
        assert(d.clk[0].freq==19200000 && d.clk[0].hdl==&handles[1]);
        assert(d.clk[1].freq==0 && d.clk[1].hdl==&handles[2]);
        assert(d.clk[8].freq==100000000 && !d.clk[8].hdl);
        assert(d.rate_change_clk==&handles[8] && d.clk[9].freq==0);
        assert(d.clk[5].suppressible && !d.clk[1].suppressible);
        assert(d.pipe_clk_mux==&handles[12] && d.pipe_clk_ext_src==&handles[13]);
        assert(p.dev.own_count==14 && get_order[0]==1 && get_order[13]==0);
    } else if (!strcmp(test,"reordered-clock-names")) {
        const char *x=n.names[0];n.names[0]=n.names[13];n.names[13]=x;
        assert(!msm_pcie_get_clk(&d) && d.pipe_clk[0].hdl==&handles[13] && d.clk[0].freq==19200000);
    } else if (!strcmp(test,"optional-div2-slot-present")) {
        n.names[14]="pcie_0_pipe_div2_clk";n.name_count=n.phandle_count=15;
        n.freq[1]=62500000;assert(!msm_pcie_get_clk(&d));
        assert(d.pipe_clk[1].hdl==&handles[14]&&d.pipe_clk[1].freq==62500000&&d.clk[0].freq==19200000);
    } else if (!strcmp(test,"absent-optional-sparse-tail")) {
        n.freq_count=3;assert(!msm_pcie_get_clk(&d));
        for(unsigned k=1;k<d.num_clk;k++)assert(d.clk[k].freq==0);
    } else if (!strcmp(test,"full-legacy-schema-tail-accepted")) {
        n.freq_count=25;n.freq[24]=19200000;assert(!msm_pcie_get_clk(&d));
        assert(d.clk[22].freq==19200000&&!d.clk[22].hdl);
    } else if (sscanf(test,"defer-clock-%d",&index)==1) {
        assert(index>=0 && index<14); fail_clock=index;
        assert(msm_pcie_get_clk(&d)==-EPROBE_DEFER && !d.num_clk && !d.num_pipe_clk);
        devres_release(&p.dev);assert_no_refs();fail_clock=-1;
        assert(!msm_pcie_get_clk(&d) && d.num_clk==23 && p.dev.own_count==14);
    } else if (!strcmp(test,"optional-declared-error")) {
        fail_clock=12;clock_error=-EIO;assert(msm_pcie_get_clk(&d)==-EIO);
    } else if (sscanf(test,"allocation-%d",&index)==1) {
        fail_alloc=index;assert(msm_pcie_get_clk(&d)==-ENOMEM);
    } else if (!strcmp(test,"oversize-frequency")) {n.freq_count=26;assert(msm_pcie_get_clk(&d)==-EINVAL && !alloc_calls);}
    else if (!strcmp(test,"malformed-frequency")) {n.freq_count=-EINVAL;assert(msm_pcie_get_clk(&d)==-EINVAL);}
    else if (!strcmp(test,"read-frequency-error")) {n.read_error=-EOVERFLOW;assert(msm_pcie_get_clk(&d)==-EOVERFLOW && !clock_calls);}
    else if (!strcmp(test,"mixed-frequency-binding")) {n.modern=true;assert(msm_pcie_get_clk(&d)==-EINVAL && !alloc_calls);}
    else if (!strcmp(test,"mixed-suppressible-binding")) {n.suppressible=true;assert(msm_pcie_get_clk(&d)==-EINVAL);}
    else if (!strcmp(test,"clock-count-mismatch")) {n.phandle_count=13;assert(msm_pcie_get_clk(&d)==-EINVAL && !clock_calls);}
    else if (!strcmp(test,"unknown-declared-clock")) {n.names[13]="unverified_clock";assert(msm_pcie_get_clk(&d)==-EINVAL && !clock_calls);}
    else if (!strcmp(test,"duplicate-clock")) {n.names[13]=n.names[12];assert(msm_pcie_get_clk(&d)==-EINVAL && !clock_calls);}
    else if (!strcmp(test,"required-ldo-absent")) {n.names[6]="pcie_0_sleep_clk";assert(msm_pcie_get_clk(&d)==-ENOENT);}
    else if (!strcmp(test,"required-pipe-absent")) {n.names[0]="pcie_0_pipe_div2_clk";assert(msm_pcie_get_clk(&d)==-ENOENT);}
    else if (!strcmp(test,"unverified-legacy-rc")) {d.rc_idx=3;assert(msm_pcie_get_clk(&d)==-EINVAL && !alloc_calls);}
    else if (!strcmp(test,"modern-valid")) {
        modern(&n);assert(!msm_pcie_get_clk(&d) && d.num_pipe_clk==1 && d.num_clk==2);
        assert(d.clk[0].freq==19200000 && d.clk[0].suppressible && d.rate_change_clk==&handles[1]);
    } else if (!strcmp(test,"modern-defer-index0")) {modern(&n);fail_clock=0;assert(msm_pcie_get_clk(&d)==-EPROBE_DEFER);}
    else if (!strcmp(test,"modern-count-error")) {modern(&n);n.sup_count=2;assert(msm_pcie_get_clk(&d)==-EINVAL);}
    else if (!strcmp(test,"modern-bad-boolean")) {modern(&n);n.sup[2]=2;assert(msm_pcie_get_clk(&d)==-EINVAL);}
    else if (!strcmp(test,"modern-duplicate-clock")) {modern(&n);n.names[2]=n.names[1];assert(msm_pcie_get_clk(&d)==-EINVAL);}
    else if (!strcmp(test,"modern-pipe-not-first")) {modern(&n);n.names[0]="pcie_ref_clk_src";n.names[2]="pcie_pipe_clk";assert(msm_pcie_get_clk(&d)==-EINVAL);}
    else if (!strcmp(test,"modern-no-pipe")) {modern(&n);n.names[0]="pcie_cfg_clk";assert(msm_pcie_get_clk(&d)==-EINVAL);}
    else if (!strcmp(test,"cesta-defer-not-masked")) {modern(&n);d.pcie_sm=&n;bulk_error=-EPROBE_DEFER;assert(msm_pcie_get_clk(&d)==-EPROBE_DEFER);}
    else if (!strcmp(test,"cesta-no-clock-valid")) {n=(struct device_node){0};d.pcie_sm=&n;assert(!msm_pcie_get_clk(&d) && !d.num_clk);}
    else if (!strcmp(test,"cesta-malformed-not-masked")) {modern(&n);n.clocks=false;d.pcie_sm=&n;assert(msm_pcie_get_clk(&d)==-ENODEV);}
    else if (!strcmp(test,"single-stock-gdsc")) {
        n.gdsc=true;assert(!msm_pcie_get_gdsc_reg(&d));
        assert(d.gdsc_core==&rails[0] && !d.gdsc_phy && !strcmp(requested_rail,"gdsc-vdd") && regulator_calls==1);
    } else if (!strcmp(test,"gdsc-defer")) {n.gdsc=true;regulator_error=-EPROBE_DEFER;assert(msm_pcie_get_gdsc_reg(&d)==-EPROBE_DEFER && !d.gdsc_core);}
    else if (!strcmp(test,"gdsc-provider-error")) {n.gdsc=true;regulator_error=-EIO;assert(msm_pcie_get_gdsc_reg(&d)==-EIO && !d.gdsc_core);}
    else if (!strcmp(test,"gdsc-ambiguous-core")) {n.gdsc=n.core=true;assert(msm_pcie_get_gdsc_reg(&d)==-EINVAL && !regulator_calls);}
    else if (!strcmp(test,"gdsc-ambiguous-domain")) {n.gdsc=n.domains=true;assert(msm_pcie_get_gdsc_reg(&d)==-EINVAL && !regulator_calls);}
    else if (!strcmp(test,"legacy-missing-gdsc")) {assert(msm_pcie_get_gdsc_reg(&d)==-ENOENT && !regulator_calls);}
    else if (!strcmp(test,"modern-dual-gdsc")) {n.legacy=false;n.core=n.phy=true;assert(!msm_pcie_get_gdsc_reg(&d) && d.gdsc_core==&rails[0] && d.gdsc_phy==&rails[1] && regulator_calls==2);}
    else if (!strcmp(test,"absent-gdsc-no-dummy")) {n.legacy=false;assert(!msm_pcie_get_gdsc_reg(&d) && !d.gdsc_core && !d.gdsc_phy && !regulator_calls);}
    else {ret=-1;(void)ret;assert(0);}
    devres_release(&p.dev);assert_no_refs();puts("ok");return 0;
}
'''


class PcieResourceTests(NativeTest, unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        text = SOURCE.read_text()
        start = text.index("#define MSM_PCIE_LEGACY_PIPE_CLKS")
        end = text.index("static int msm_pcie_genpd_get_dev(", start)
        cls.compile(SHIM + text[start:end] + CASES, "liuqin-pcie-resources-",
                    extra_flags=("-fno-pie", "-no-pie"))


class PcieFixtureSourceGuards(unittest.TestCase):
    def test_fixture_clock_state_matches_production_layout(self):
        text = SOURCE.read_text()
        start = text.index('struct msm_pcie_clk_info_t {')
        body = text[start:text.index('};', start)]
        for field in ('struct clk *hdl;', 'const char *name;', 'u32 freq;',
                      'bool suppressible;', 'bool enabled;'):
            self.assertIn(field, body)

    def test_shipping_two_pipe_slot_not_older_oss_one_slot(self):
        self.assertIn('#define MSM_PCIE_LEGACY_PIPE_CLKS 2', SOURCE.read_text())
        text = SOURCE.read_text()
        self.assertLess(text.index('"pcie_%u_pipe_div2_clk"'), text.index('"pcie_%u_ref_clk_src"'))


class OriginalDeferNegativeControl(NativeTest, unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        before = KERNEL / 'dist/host-radio-qca6490-review-20261123-01/panic-v41-stock-order-review01/0-pci-msm.c'
        text = before.read_text()
        body = production_function(text, 'static int msm_pcie_get_clk(')
        api = r'''
static struct clk *clk_get(struct device *dev,const char *name)
{(void)dev;(void)name;return ERR_PTR(-ENOENT);}
'''
        case = r'''
int main(int argc,char **argv)
{
 assert(argc==2&&!strcmp(argv[1],"old-defer-converted-to-eio"));
 struct device_node node={.clocks=true,.modern=true,.suppressible=true};
 struct platform_device p={.dev={.of_node=&node}};
 struct msm_pcie_dev_t d={.pdev=&p};bulk_error=-EPROBE_DEFER;
 assert(msm_pcie_get_clk(&d)==-EIO);puts("ok");return 0;
}
'''
        cls.compile(SHIM + api + body + case,
                    'liuqin-pcie-original-defer-', extra_flags=('-fno-pie', '-no-pie'))

    def test_original_failure_is_real_eio_not_claimed_defer(self):
        self.check('old-defer-converted-to-eio')


CASES_NAMES = (
    "stock-sparse-index", "reordered-clock-names", "optional-div2-slot-present", "absent-optional-sparse-tail",
    "full-legacy-schema-tail-accepted", "optional-declared-error",
    "oversize-frequency", "malformed-frequency", "read-frequency-error",
    "mixed-frequency-binding", "mixed-suppressible-binding", "clock-count-mismatch",
    "unknown-declared-clock", "duplicate-clock", "required-ldo-absent",
    "required-pipe-absent", "unverified-legacy-rc", "modern-valid",
    "modern-defer-index0", "modern-count-error", "modern-bad-boolean", "modern-duplicate-clock",
    "modern-pipe-not-first", "modern-no-pipe", "cesta-defer-not-masked",
    "cesta-no-clock-valid", "cesta-malformed-not-masked", "single-stock-gdsc",
    "gdsc-defer", "gdsc-provider-error", "gdsc-ambiguous-core", "gdsc-ambiguous-domain",
    "modern-dual-gdsc", "absent-gdsc-no-dummy", "legacy-missing-gdsc",
) + tuple(f"defer-clock-{n}" for n in range(14)) + tuple(f"allocation-{n}" for n in range(3))

for _case in CASES_NAMES:
    setattr(PcieResourceTests, "test_" + _case.replace("-", "_"),
            lambda self, case=_case: self.check(case))

if __name__ == "__main__":
    unittest.main()
