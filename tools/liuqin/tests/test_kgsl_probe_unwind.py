#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-only
"""Execute the real adreno probe and LLCC unwind for the new failure paths."""
import os
from pathlib import Path
import shlex
import subprocess
import tempfile
import unittest

KERNEL = Path(__file__).resolve().parents[3]
GPU = KERNEL / "drivers/gpu/msm"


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
#include <stdlib.h>
typedef uint32_t u32;
#define EPROBE_DEFER 517
#define KGSL_MEMSTORE_SIZE 4096
#define KGSL_MEMDESC_PRIVILEGED 1
#define SZ_1M 1048576
#define CONFIG_QCOM_ADRENO_DEFAULT_GOVERNOR "msm-adreno-tz"
#define IS_ENABLED(x) 0
#define ADRENO_GPUREV(x) 730
#define ADRENO_FEATURE(a,b) 0
#define KGSL_MMU_64BIT 1
#define KGSL_MMU_SMMU_APERTURE 2
#define KGSL_MMU_IO_COHERENT 3
#define LLCC_GPU 12
#define LLCC_GPUHTW 11
#define KGSL_MMU_LLCC_ENABLE 4
#define ERR_PTR(x) ((void *)(intptr_t)(x))
#define IS_ERR(p) ((uintptr_t)(p) >= (uintptr_t)-4095)
#define IS_ERR_OR_NULL(p) (!(p) || IS_ERR(p))
#define PTR_ERR_OR_ZERO(p) (IS_ERR(p) ? (int)(intptr_t)(p) : 0)
#define KGSL_DEVICE(a) (&(a)->dev)
#define dev_err(...) ((void)0)
#define dev_warn(...) ((void)0)
#define WARN(x,...) (!!(x))
struct device_node { int unused; };
struct device { struct device_node *of_node; void *drvdata; };
struct platform_device { struct device dev; };
struct kgsl_device { struct device *dev; struct platform_device *pdev; int speed_bin,regmap;
    struct { int interrupt_num; unsigned bus_width; } pwrctrl;
    struct { bool secured; } mmu; void *fence_trace_array, *memstore; bool l3_vote; };
struct core { unsigned bus_width,snapshot_size; };
struct adreno_device { struct kgsl_device dev; struct core *gpucore;
    void *gpu_llc_slice,*gpuhtw_llc_slice;
    bool gpu_llc_slice_enable,gpuhtw_llc_slice_enable,perfcounter; };
static struct device_node node;
static int adreno_regmap_ops,adreno_irq_handler;
static int adreno_gmu_match[1];
static int failure,bus_live,gmu_live,base_live,power_live,fence_live,snapshot_calls,gpu_ref,htw_ref;
static int gpu_descriptor,htw_descriptor,fence,mem;
static void adreno_setup_device(struct adreno_device*a){(void)a;}
static void dev_set_drvdata(struct device*d,void*p){d->drvdata=p;}
static void adreno_update_soc_hw_revision_quirks(struct adreno_device*a,struct platform_device*p){(void)a;(void)p;}
static int adreno_read_speed_bin(struct platform_device*p){(void)p;return 0;}
static int adreno_of_get_power(struct adreno_device*a,struct platform_device*p){(void)a;(void)p;return 0;}
static int kgsl_bus_init(struct kgsl_device*d,struct platform_device*p){(void)d;(void)p;bus_live=1;return 0;}
static int kgsl_regmap_init(struct platform_device*p,int*r,const char*n,void*o,struct kgsl_device*d)
{(void)p;(void)r;(void)n;(void)o;(void)d;return 0;}
static struct device_node *of_find_matching_node(struct device_node*n,void*m){(void)n;(void)m;return &node;}
static int component_bind_all(struct device*d,void*p){(void)d;(void)p;gmu_live=1;return 0;}
static void component_unbind_all(struct device*d,void*p)
{(void)p;assert(gmu_live);struct kgsl_device*k=d->drvdata;assert(k->pdev);gmu_live=0;}
static bool adreno_support_64bit(struct adreno_device*a){(void)a;return true;}
static void kgsl_mmu_set_feature(struct kgsl_device*d,int f){(void)d;(void)f;}
static void *llcc_slice_getd(int sid)
{
    if(sid==LLCC_GPU){gpu_ref=1;return &gpu_descriptor;}
    if(failure==3)return ERR_PTR(-EPROBE_DEFER);
    htw_ref=1;return &htw_descriptor;
}
static void llcc_slice_putd(void*p)
{
    if(IS_ERR_OR_NULL(p))return;
    if(p==&gpu_descriptor){assert(gpu_ref==1);gpu_ref=0;return;}
    assert(p==&htw_descriptor&&htw_ref==1);htw_ref=0;
}
static int kgsl_request_irq(struct platform_device*p,const char*n,int h,struct kgsl_device*d)
{(void)p;(void)n;(void)h;(void)d;return 236;}
static int kgsl_device_platform_probe(struct kgsl_device*d){d->dev=&d->pdev->dev;base_live=1;return 0;}
static void kgsl_device_platform_remove(struct kgsl_device*d)
{assert(d->pdev&&base_live&&!power_live);base_live=0;}
static int kgsl_pwrscale_init(struct kgsl_device*d,struct platform_device*p,const char*n)
{(void)d;(void)p;(void)n;if(failure==1)return -EIO;power_live=1;return 0;}
static void kgsl_pwrscale_close(struct kgsl_device*d){assert(d->pdev&&power_live);power_live=0;}
static void adreno_fence_trace_array_init(struct kgsl_device*d){fence_live=1;d->fence_trace_array=&fence;}
static void trace_array_put(void*p){assert(p==&fence&&fence_live);fence_live=0;}
static void adreno_cx_dbgc_probe(struct kgsl_device*d){(void)d;}
static void adreno_cx_misc_probe(struct kgsl_device*d){(void)d;}
static void adreno_isense_probe(struct kgsl_device*d){(void)d;}
static void *kgsl_allocate_global(struct kgsl_device*d,unsigned s,int a,int b,unsigned p,const char*n)
{(void)d;(void)s;(void)a;(void)b;(void)p;(void)n;return failure==2?ERR_PTR(-ENOMEM):&mem;}
static void kgsl_device_snapshot_probe(struct kgsl_device*d,u32 s){(void)d;(void)s;snapshot_calls++;}
static void adreno_debugfs_init(struct adreno_device*a){(void)a;}
static void adreno_profile_init(struct adreno_device*a){(void)a;}
static void adreno_sysfs_init(struct adreno_device*a){(void)a;}
static void adreno_coresight_init(struct adreno_device*a){(void)a;}
static void kgsl_qcom_va_md_register(struct kgsl_device*d){(void)d;}
static void kgsl_bus_close(struct kgsl_device*d){assert(bus_live&&d->pdev);bus_live=0;}
"""

CASES = r"""
int main(int argc,char**argv)
{
    assert(argc==2);failure=atoi(argv[1]);
    struct platform_device pdev={.dev.of_node=&node};
    struct core core={.bus_width=16,.snapshot_size=1048576};
    struct adreno_device adreno={.gpucore=&core};
    int ret=adreno_device_probe(&pdev,&adreno);
    assert(ret==(failure==1?-EIO:failure==2?-ENOMEM:-EPROBE_DEFER));
    assert(!bus_live&&!gmu_live&&!base_live&&!power_live&&!fence_live&&!snapshot_calls);
    assert(!gpu_ref&&!htw_ref&&!adreno.dev.pdev);
    assert(!adreno.gpu_llc_slice&&!adreno.gpu_llc_slice_enable);
    assert(IS_ERR_OR_NULL(adreno.gpuhtw_llc_slice)&&!adreno.gpuhtw_llc_slice_enable);
    return 0;
}
"""


class KgslProbeTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory(prefix="liuqin-kgsl-probe-c-", dir="/tmp/opencode")
        cls.addClassCleanup(cls.tmp.cleanup)
        text = (GPU / "adreno.c").read_text()
        source = Path(cls.tmp.name) / "probe.c"
        source.write_text(SHIM + function_source(text, "static int adreno_probe_llcc(") +
                          function_source(text, "int adreno_device_probe(") + CASES)
        cls.binary = Path(cls.tmp.name) / "probe-tests"
        result = subprocess.run(shlex.split(os.environ.get("HOSTCC", "cc")) + ["-std=gnu11", "-O1", "-g",
            "-Wall", "-Wextra", "-fsanitize=address,undefined", "-fno-omit-frame-pointer", str(source),
            "-o", str(cls.binary)], capture_output=True, text=True, timeout=30)
        if result.returncode:
            raise RuntimeError(result.stderr)

    def check(self, point):
        result = subprocess.run([str(self.binary), str(point)], capture_output=True, text=True, timeout=10)
        self.assertEqual(result.returncode, 0, result.stderr)

    def test_power_scaling_error_never_publishes_gpu_or_snapshot(self):
        self.check(1)

    def test_memstore_failure_closes_initialized_power_and_trace(self):
        self.check(2)

    def test_second_llcc_defer_does_not_double_free_first_descriptor(self):
        self.check(3)


if __name__ == "__main__":
    unittest.main()
