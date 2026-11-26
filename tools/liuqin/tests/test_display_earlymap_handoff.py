#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-only
"""Run actual SDE handoff, QCOM API and ARM SMMU enable code with host shims."""
import os
from pathlib import Path
import shlex
import subprocess
import tempfile
import unittest

KERNEL = Path(__file__).resolve().parents[3]
DISPLAY = KERNEL.parent / "android_kernel_xiaomi_sm8450-modules-6.6/qcom/opensource/display-drivers/msm"


def function_source(text, signature):
    start = text.index(signature)
    body = text.index("{", start)
    depth, end = 1, body + 1
    while depth:
        depth += (text[end] == "{") - (text[end] == "}")
        end += 1
    return text[start:end] + "\n"


SHIM = r"""
#include <assert.h>
#include <errno.h>
#include <stdbool.h>
#include <stdint.h>
#include <stdio.h>
#include <string.h>
#define ERR_PTR(e) ((void *)(intptr_t)(e))
#define PTR_ERR(p) ((int)(intptr_t)(p))
#define IS_ERR(p) ((uintptr_t)(p) >= (uintptr_t)-4095)
#define unlikely(x) (x)
#define SDE_DEBUG(...) ((void)0)
#define SDE_ERROR(...) ((void)0)
#define dev_err(...) ((void)0)
#define dev_info(...) ((void)0)
#define ARM_SMMU_CB_SCTLR 0
enum msm_mmu_domain_type { MSM_SMMU_DOMAIN_UNSECURE, MSM_SMMU_DOMAIN_NRT_UNSECURE,
    MSM_SMMU_DOMAIN_SECURE, MSM_SMMU_DOMAIN_NRT_SECURE, MSM_SMMU_DOMAIN_MAX };
struct mutex { bool locked; };
static void mutex_lock(struct mutex *m) { assert(!m->locked); m->locked = true; }
static void mutex_unlock(struct mutex *m) { assert(m->locked); m->locked = false; }
struct iommu_domain_ops { int unused; };
struct iommu_domain { const struct iommu_domain_ops *ops; };
struct qcom_iommu_ops { int (*enable_s1_translation)(struct iommu_domain *);
    struct iommu_domain_ops domain_ops; };
#define to_qcom_iommu_ops(p) ((struct qcom_iommu_ops *)((char *)(p) - offsetof(struct qcom_iommu_ops, domain_ops)))
#include <stddef.h>
struct arm_smmu_cfg { unsigned cbndx; struct { unsigned m; } sctlr; };
struct arm_smmu_cb { unsigned sctlr; };
struct arm_smmu_device { struct arm_smmu_cb cbs[4]; unsigned hardware_sctlr[4]; bool rpm_active; };
struct arm_smmu_domain { struct iommu_domain domain; struct arm_smmu_cfg cfg;
    struct arm_smmu_device *smmu; bool delayed_s1_trans_enable; struct mutex init_mutex; };
#define to_smmu_domain(p) ((struct arm_smmu_domain *)(p))
struct device { int unused; };
struct drm_device { struct device *dev; };
struct msm_mmu { int unused; };
struct msm_smmu_client { struct device *dev; struct iommu_domain *domain; };
struct msm_smmu { struct msm_mmu base; struct msm_smmu_client *client; };
#define to_msm_smmu(p) ((struct msm_smmu *)(p))
#define msm_smmu_to_client(p) ((p)->client)
struct msm_gem_address_space { struct msm_mmu *mmu; bool domain_attached; };
struct sde_kms { struct drm_device *dev; struct msm_gem_address_space *aspace[4];
    struct { unsigned num_splash_regions; } splash_data;
    struct { struct msm_gem_address_space *aspace; } base; };
static struct arm_smmu_device hardware;
static struct arm_smmu_domain domains[4];
static struct msm_smmu_client clients[4];
static struct msm_smmu smmus[4];
static struct msm_gem_address_space aspaces[4];
static struct qcom_iommu_ops qcom_ops;
static struct device device;
static int new_errors[4], aspace_error, map_error, rpm_error, rpm_gets, rpm_puts;
static int map_calls, unmap_calls, destroy_calls, translate_writes;
static bool splash_required, splash_mapped;
static char events[32];
static unsigned nevents;
static void event(char c) { assert(nevents + 1 < sizeof(events)); events[nevents++] = c; events[nevents] = 0; }
static int arm_smmu_rpm_get(struct arm_smmu_device *s)
{ rpm_gets++; if (rpm_error) return rpm_error; assert(!s->rpm_active); s->rpm_active = true; return 0; }
static void arm_smmu_rpm_put(struct arm_smmu_device *s)
{ assert(s->rpm_active); s->rpm_active = false; rpm_puts++; }
static unsigned arm_smmu_lpae_sctlr(struct arm_smmu_cfg *cfg) { return 0x100 | cfg->sctlr.m; }
static void arm_smmu_cb_write(struct arm_smmu_device *s, unsigned idx, unsigned reg, unsigned val)
{
    assert(reg == ARM_SMMU_CB_SCTLR && s->rpm_active && domains[idx].init_mutex.locked);
    if (idx == 0 && splash_required) assert(splash_mapped);
    s->hardware_sctlr[idx] = val; translate_writes++; event('T');
}
static struct msm_mmu *msm_smmu_new(struct device *d, unsigned index)
{ assert(d && index < 4); return new_errors[index] ? ERR_PTR(new_errors[index]) : &smmus[index].base; }
static struct msm_gem_address_space *msm_gem_smmu_address_space_create(struct drm_device *d,
    struct msm_mmu *m, const char *name)
{
    assert(d && !strcmp(name, "sde"));
    unsigned index = (struct msm_smmu *)m - smmus;
    if (aspace_error) return ERR_PTR(aspace_error);
    aspaces[index].mmu = m; return &aspaces[index];
}
static void mmu_destroy(struct msm_mmu *m) { (void)m; destroy_calls++; }
struct mmu_funcs { void (*destroy)(struct msm_mmu *); };
/* A macro supplies only the unchanged .funcs access needed by the real loop. */
"""

MORE_SHIM = r"""
static int _sde_kms_map_all_splash_regions(struct sde_kms *k)
{
    assert(k && k->aspace[0] && !domains[0].cfg.sctlr.m);
    map_calls++; event('M');
    if (map_error) return map_error;
    splash_mapped = true; return 0;
}
static int _sde_kms_unmap_all_splash_regions(struct sde_kms *k)
{ assert(k); unmap_calls++; event('U'); splash_mapped = false; return 0; }
static int _sde_kms_mmu_destroy(struct sde_kms *k)
{ assert(k); destroy_calls++; for (int i = 0; i < 4; ++i) k->aspace[i] = NULL; return 0; }
"""

CASES = r"""
static void setup(void)
{
    qcom_ops.enable_s1_translation = arm_smmu_enable_s1_translation;
    for (unsigned i = 0; i < 4; ++i) {
        domains[i].domain.ops = &qcom_ops.domain_ops;
        domains[i].cfg.cbndx = i;
        domains[i].smmu = &hardware;
        domains[i].delayed_s1_trans_enable = i == 0;
        domains[i].cfg.sctlr.m = i != 0;
        hardware.hardware_sctlr[i] = 0x100 | domains[i].cfg.sctlr.m;
        clients[i].dev = &device; clients[i].domain = &domains[i].domain;
        smmus[i].client = &clients[i]; smmus[i].base.funcs = &mmu_ops;
    }
}
int main(int argc, char **argv)
{
    assert(argc == 2); setup();
    struct drm_device drm = {.dev = &device};
    struct sde_kms kms = {.dev = &drm, .splash_data.num_splash_regions = 1};
    splash_required = true;
    if (!strcmp(argv[1], "identity_splash_before_translation")) {
        assert(_sde_kms_mmu_init(&kms) == 0);
        assert(!strcmp(events, "MT") && kms.base.aspace == &aspaces[0]);
        assert(domains[0].cfg.sctlr.m && !domains[0].delayed_s1_trans_enable);
        assert(hardware.hardware_sctlr[0] == 0x101 && translate_writes == 1);
    } else if (!strcmp(argv[1], "no_splash_still_finishes_earlymap")) {
        kms.splash_data.num_splash_regions = 0; splash_required = false;
        assert(!_sde_kms_mmu_init(&kms));
        assert(!map_calls && !strcmp(events, "T") && translate_writes == 1);
    } else if (!strcmp(argv[1], "map_failure_never_enables_translation")) {
        map_error = -ENOMEM;
        assert(_sde_kms_mmu_init(&kms) == -ENOMEM);
        assert(!translate_writes && !rpm_gets && unmap_calls == 1 && destroy_calls == 1);
        assert(domains[0].delayed_s1_trans_enable && !domains[0].cfg.sctlr.m);
    } else if (!strcmp(argv[1], "pm_failure_propagates_without_m_bit")) {
        rpm_error = -EIO;
        assert(_sde_kms_mmu_init(&kms) == -EIO);
        assert(!translate_writes && rpm_gets == 1 && !rpm_puts && !domains[0].cfg.sctlr.m);
        assert(domains[0].delayed_s1_trans_enable && unmap_calls == 1 && destroy_calls == 1);
        assert(!kms.base.aspace);
    } else if (!strcmp(argv[1], "unsupported_api_stops_initialization")) {
        qcom_ops.enable_s1_translation = NULL;
        assert(_sde_kms_mmu_init(&kms) == -EINVAL);
        assert(!translate_writes && unmap_calls == 1 && destroy_calls == 1 && !kms.base.aspace);
    } else if (!strcmp(argv[1], "unattached_domain_stops_initialization")) {
        domains[0].smmu = NULL;
        assert(_sde_kms_mmu_init(&kms) == -EPERM);
        assert(!translate_writes && !rpm_gets && unmap_calls == 1 && !kms.base.aspace);
    } else if (!strcmp(argv[1], "already_enabled_domain_is_idempotent")) {
        splash_required = false;
        assert(!msm_smmu_enable_s1_translation(&smmus[0].base));
        assert(!msm_smmu_enable_s1_translation(&smmus[0].base));
        assert(translate_writes == 1 && rpm_gets == 1 && rpm_puts == 1);
    } else if (!strcmp(argv[1], "missing_optional_nrt_domains_are_not_enabled")) {
        new_errors[1] = -ENODEV; new_errors[3] = -ENODEV;
        assert(!_sde_kms_mmu_init(&kms));
        assert(!kms.aspace[1] && !kms.aspace[3] && kms.base.aspace == &aspaces[0]);
        assert(translate_writes == 1);
    } else if (!strcmp(argv[1], "helper_rejects_missing_client_and_domain")) {
        assert(msm_smmu_enable_s1_translation(NULL) == -EINVAL);
        smmus[0].client = NULL;
        assert(msm_smmu_enable_s1_translation(&smmus[0].base) == -ENODEV);
        smmus[0].client = &clients[0]; clients[0].domain = NULL;
        assert(msm_smmu_enable_s1_translation(&smmus[0].base) == -ENODEV);
        assert(!translate_writes && !rpm_gets);
    } else if (!strcmp(argv[1], "later_domain_failure_is_not_swallowed")) {
        domains[2].smmu = NULL;
        assert(_sde_kms_mmu_init(&kms) == -EPERM);
        assert(translate_writes == 1 && unmap_calls == 1 && destroy_calls == 1 && !kms.base.aspace);
    } else assert(false);
    for (int i = 0; i < 4; ++i) assert(!domains[i].init_mutex.locked);
    assert(!hardware.rpm_active);
    return 0;
}
"""


class EarlyMapHandoffTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory(prefix="liuqin-earlymap-handoff-c-", dir="/tmp/opencode")
        cls.addClassCleanup(cls.tmp.cleanup)
        shim = SHIM.replace("struct msm_mmu { int unused; };", "struct mmu_funcs; struct msm_mmu { const struct mmu_funcs *funcs; };")
        shim += "static const struct mmu_funcs mmu_ops = {.destroy = mmu_destroy};\n"
        body = function_source((KERNEL / "drivers/iommu/arm/arm-smmu/arm-smmu.c").read_text(),
                               "static int arm_smmu_enable_s1_translation(")
        body += function_source((KERNEL / "drivers/iommu/qcom-iommu-util.c").read_text(),
                                "int qcom_iommu_enable_s1_translation(")
        body += function_source((DISPLAY / "msm_smmu.c").read_text(), "int msm_smmu_enable_s1_translation(")
        body += function_source((DISPLAY / "sde/sde_kms.c").read_text(),
                                "static int _sde_kms_mmu_init(struct sde_kms *sde_kms)\n{")
        source = Path(cls.tmp.name) / "handoff.c"
        source.write_text(shim + MORE_SHIM + body + CASES)
        cls.binary = Path(cls.tmp.name) / "handoff-tests"
        result = subprocess.run(shlex.split(os.environ.get("HOSTCC", "cc")) + [
            "-std=gnu11", "-g", "-O1", "-Wall", "-Wextra", "-fsanitize=address,undefined",
            "-fno-omit-frame-pointer", str(source), "-o", str(cls.binary)], capture_output=True, text=True, timeout=30)
        if result.returncode:
            raise RuntimeError(result.stderr)

    def check(self, name):
        result = subprocess.run([str(self.binary), name], capture_output=True, text=True, timeout=10)
        self.assertEqual(result.returncode, 0, result.stderr)

    def test_stock_dt_earlymap_and_real_kernel_export_remain(self):
        dt = (KERNEL / "dist/host-llcc-reboot-review-20261122/installed-cape.dts").read_text()
        self.assertRegex(dt, r'qcom,smmu_sde_unsec_cb\s*\{[^}]*qcom,iommu-earlymap;')
        core = (KERNEL / "drivers/iommu/qcom-iommu-util.c").read_text()
        self.assertIn("EXPORT_SYMBOL(qcom_iommu_enable_s1_translation);", core)

    def test_no_mmu_ops_or_public_abi_extension(self):
        header = (DISPLAY / "msm_mmu.h").read_text()
        ops = header[header.index("struct msm_mmu_funcs {"):header.index("struct msm_mmu {")]
        self.assertNotIn("enable_s1_translation", ops)
        source = (DISPLAY / "msm_smmu.c").read_text()
        self.assertNotIn("EXPORT_SYMBOL(msm_smmu_enable_s1_translation)", source)


def case_test(name):
    def test(self):
        self.check(name)
    return test


for _case in ("identity_splash_before_translation", "no_splash_still_finishes_earlymap",
              "map_failure_never_enables_translation", "pm_failure_propagates_without_m_bit",
              "unsupported_api_stops_initialization", "unattached_domain_stops_initialization",
              "already_enabled_domain_is_idempotent", "missing_optional_nrt_domains_are_not_enabled",
              "helper_rejects_missing_client_and_domain", "later_domain_failure_is_not_swallowed"):
    setattr(EarlyMapHandoffTests, "test_" + _case, case_test(_case))


if __name__ == "__main__":
    unittest.main()
