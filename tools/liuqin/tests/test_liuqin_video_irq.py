#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-only
"""Real OF/platform/video resource C regression for lazy 6.6 IRQ mapping."""
import hashlib
import unittest

from qseecom_test_support import KERNEL, NativeTest, production_function

VIDEO = KERNEL.parent / "android_kernel_xiaomi_sm8450-modules-6.6/qcom/opensource/video-driver"
FROZEN = "/tmp/opencode/v59-video-build06/video-driver/driver/vidc/src/msm_vidc_dt.c"
PROVENANCE = {}

SHIM = r'''
#include <assert.h>
#include <errno.h>
#include <stdbool.h>
#include <stdint.h>
#include <stddef.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
typedef uint32_t u32;typedef uint64_t phys_addr_t;
#define U32_MAX UINT32_MAX
#define EPROBE_DEFER 517
#define GFP_KERNEL 0
#define PLATFORM_DEVID_NONE (-1)
#define CONFIG_OF_IRQ 1
#define IS_ENABLED(x) (x)
#define IORESOURCE_MEM 0x200
#define IORESOURCE_IRQ 0x400
#define IORESOURCE_DISABLED 0x10000000
#define IORESOURCE_BITS 0xff
#define resource_type(r) ((r)->flags&0x1f00)
#define d_vpr_h(...) ((void)0)
#define d_vpr_e(...) ((void)0)
static int warned;
#define WARN(x,...) ((x)?(warned++,true):false)
#define WARN_ON(x) WARN(x)
struct list_head {struct list_head *next,*prev;};
static void INIT_LIST_HEAD(struct list_head*h){h->next=h->prev=h;}
struct resource {uint64_t start,end;unsigned flags;};
static uint64_t resource_size(struct resource*r){return r->end-r->start+1;}
struct device_node {int unused;};
struct device {void *data;struct device_node *of_node;struct device *parent;};
struct platform_device {struct device dev;unsigned num_resources;struct resource *resource;};
struct msm_vidc_dt {phys_addr_t register_base;u32 register_size,irq;struct list_head context_banks;};
struct msm_vidc_core {struct msm_vidc_dt *dt;};
static struct device platform_bus;
static struct device_node node;
static int irq_value=431,irq_calls,load_calls,error_calls,num_regs=1;
static uint64_t reg_start=0xaa00000,reg_size=0xf0000;
static struct platform_device*platform_device_alloc(const char*n,int id){assert(!*n&&id==-1);return calloc(1,sizeof(struct platform_device));}
static void platform_device_put(struct platform_device*p){free(p->resource);free(p);}
static int of_address_count(struct device_node*n){assert(n==&node);return num_regs;}
static void*kcalloc(size_t n,size_t s,int f){assert(f==GFP_KERNEL);return calloc(n,s);}
static int of_address_to_resource(struct device_node*n,int idx,struct resource*r){assert(n==&node&&idx==0);*r=(struct resource){reg_start,reg_start+reg_size-1,IORESOURCE_MEM};return 0;}
static struct device_node*of_node_get(struct device_node*n){return n;}
static struct device_node*of_fwnode_handle(struct device_node*n){return n;}
static void device_set_node(struct device*d,struct device_node*n){d->of_node=n;}
static int dev_set_name(struct device*d,const char*f,...){(void)d;(void)f;return 0;}
static void of_device_make_bus_id(struct device*d){assert(d->of_node==&node);}
static void*dev_get_drvdata(struct device*d){return d->data;}
static int of_irq_get(struct device_node*n,unsigned idx){assert(n==&node&&!idx);irq_calls++;return irq_value;}
static bool has_acpi_companion(struct device*d){(void)d;return false;}
#define ACPI_HANDLE(d) (d)
#define ACPI_COMPANION(d) (d)
static int acpi_irq_get(struct device*d,unsigned n,struct resource*r){(void)d;(void)n;(void)r;assert(0);return -ENXIO;}
static int acpi_dev_gpio_irq_get(struct device*d,unsigned n){(void)d;(void)n;assert(0);return -ENXIO;}
struct irq_data{int unused;};
static struct irq_data*irq_get_irq_data(unsigned n){(void)n;return NULL;}
static void irqd_set_trigger_type(struct irq_data*d,unsigned n){(void)d;(void)n;assert(0);}
static int dev_err_probe(struct device*d,int error,const char*f,...){(void)d;(void)f;error_calls++;return error;}
static int msm_vidc_load_fw_name(struct msm_vidc_core*c){assert(c);load_calls++;return 0;}
static int msm_vidc_load_subcache_info(struct msm_vidc_core*c){assert(c);load_calls++;return 0;}
static int msm_vidc_load_qdss_table(struct msm_vidc_core*c){assert(c);load_calls++;return 0;}
static int msm_vidc_load_reg_table(struct msm_vidc_core*c){assert(c);load_calls++;return 0;}
static int msm_vidc_load_buffer_usage_table(struct msm_vidc_core*c){assert(c);load_calls++;return 0;}
static int msm_vidc_load_regulator_table(struct msm_vidc_core*c){assert(c);load_calls++;return 0;}
static int msm_vidc_load_bus_table(struct msm_vidc_core*c){assert(c);load_calls++;return 0;}
static int msm_vidc_load_clock_table(struct msm_vidc_core*c){assert(c);load_calls++;return 0;}
static int msm_vidc_load_allowed_clocks_table(struct msm_vidc_core*c){assert(c);load_calls++;return 0;}
static int msm_vidc_load_reset_table(struct msm_vidc_core*c){assert(c);load_calls++;return 0;}
#define DEFINE_CLEAR(name) static void name(struct msm_vidc_dt*d){(void)d;assert(0);}
DEFINE_CLEAR(msm_vidc_free_allowed_clocks_table)
DEFINE_CLEAR(msm_vidc_free_clock_table)
DEFINE_CLEAR(msm_vidc_free_bus_table)
DEFINE_CLEAR(msm_vidc_free_regulator_table)
DEFINE_CLEAR(msm_vidc_free_buffer_usage_table)
DEFINE_CLEAR(msm_vidc_free_reg_table)
'''

CASES = r'''
int main(int argc,char**argv){assert(argc==2);const char*t=argv[1];
 if(!strcmp(t,"mmio-missing"))num_regs=0;
 if(!strcmp(t,"mmio-oversize"))reg_size=(1ULL<<32);
 struct platform_device*p=of_device_alloc(&node,NULL,NULL);assert(p);
 struct msm_vidc_dt dt={.irq=77};struct msm_vidc_core core={&dt};p->dev.data=&core;
 if(!strcmp(t,"v59-old-lazy-irq-bug")){assert(p->num_resources==1&&resource_type(&p->resource[0])==IORESOURCE_MEM);assert(!platform_get_resource(p,IORESOURCE_IRQ,0));assert(!v59_read_resources(p)&&dt.irq==U32_MAX&&!irq_calls&&load_calls==10);}
 else if(!strcmp(t,"lazy-irq-mapped")){assert(!platform_get_resource(p,IORESOURCE_IRQ,0));assert(!msm_vidc_read_resources_from_dt(p)&&dt.irq==431&&irq_calls==1&&load_calls==10);}
 else if(!strcmp(t,"irq-number-not-hardcoded")){irq_value=271;assert(!msm_vidc_read_resources_from_dt(p)&&dt.irq==271&&irq_calls==1);}
 else if(!strcmp(t,"irq-defer-preserved")){irq_value=-EPROBE_DEFER;assert(msm_vidc_read_resources_from_dt(p)==-EPROBE_DEFER&&dt.irq==77&&!load_calls&&irq_calls==1&&error_calls==1);}
 else if(!strcmp(t,"irq-missing-no-invalid-cache")){irq_value=-ENXIO;assert(msm_vidc_read_resources_from_dt(p)==-ENXIO&&dt.irq==77&&!load_calls&&irq_calls==1);}
 else if(!strcmp(t,"irq-zero-rejected")){irq_value=0;assert(msm_vidc_read_resources_from_dt(p)==-ENXIO&&dt.irq==77&&!load_calls&&irq_calls==1);}
 else if(!strcmp(t,"mmio-missing")||!strcmp(t,"mmio-oversize")){assert(msm_vidc_read_resources_from_dt(p)==-EINVAL&&dt.irq==77&&!load_calls&&!irq_calls);}
 else if(!strcmp(t,"non-of-resource-fallback")){p->dev.of_node=NULL;struct resource*r=realloc(p->resource,2*sizeof(*r));assert(r);p->resource=r;p->num_resources=2;r[1]=(struct resource){381,381,IORESOURCE_IRQ};assert(!msm_vidc_read_resources_from_dt(p)&&dt.irq==381&&!irq_calls&&load_calls==10);}
 else assert(0);
 assert(!warned);platform_device_put(p);puts("ok");return 0;
}
'''


class VideoLazyIrqTests(NativeTest, unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        from pathlib import Path
        files = [KERNEL / "drivers/of/platform.c", KERNEL / "drivers/base/platform.c",
                 VIDEO / "driver/vidc/src/msm_vidc_dt.c", Path(FROZEN)]
        of, platform, current, before = [p.read_text() for p in files]
        source = SHIM
        source += production_function(of, "struct platform_device *of_device_alloc(")
        source += production_function(platform, "struct resource *platform_get_resource(")
        source += production_function(platform, "int platform_get_irq_optional(")
        source += production_function(platform, "int platform_get_irq(")
        source += production_function(before, "static int msm_vidc_read_resources_from_dt(").replace(
            "static int msm_vidc_read_resources_from_dt(", "static int v59_read_resources(", 1)
        source += production_function(current, "static int msm_vidc_read_resources_from_dt(")
        cls.compile(source + CASES, "video-lazy-irq-", extra_flags=("-fno-pie", "-no-pie"))
        PROVENANCE[cls.__name__] = {"source_sha256": {str(p): hashlib.sha256(p.read_bytes()).hexdigest() for p in files},
                                   "production_functions_executed": True, "v59_bug_reproduced": True,
                                   "hardware_executed": False}


for case in ("v59-old-lazy-irq-bug", "lazy-irq-mapped", "irq-number-not-hardcoded", "irq-defer-preserved",
             "irq-missing-no-invalid-cache", "irq-zero-rejected", "mmio-missing", "mmio-oversize", "non-of-resource-fallback"):
    setattr(VideoLazyIrqTests, "test_" + case.replace("-", "_"), lambda self, c=case: self.check(c))


class VideoIrqOwnershipTests(NativeTest, unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        p = VIDEO / "driver/vidc/src/msm_vidc_probe.c"
        shim = r'''
#include <assert.h>
#include <errno.h>
#include <stdbool.h>
#include <stdint.h>
#include <stdio.h>
#include <string.h>
struct device{int unused;};struct platform_device{struct device dev;};
struct msm_vidc_dt{uint64_t register_base;unsigned register_size,irq;};
struct msm_vidc_core{struct platform_device*pdev;struct msm_vidc_dt*dt;void*register_base_addr;bool irq_requested;};
#define IRQF_TRIGGER_HIGH 4
#define d_vpr_h(...) ((void)0)
#define d_vpr_e(...) ((void)0)
static int mapped,requested,freed,disabled,request_error;static bool map_error;static char mmio;
static int venus_hfi_isr(int n,void*p){(void)n;(void)p;return 0;}
static int venus_hfi_isr_handler(int n,void*p){(void)n;(void)p;return 0;}
static void*devm_ioremap(struct device*d,uint64_t base,unsigned size){assert(d&&base==0xaa00000&&size==0xf0000);if(map_error)return NULL;mapped++;return &mmio;}
static void devm_iounmap(struct device*d,void*p){assert(d&&p==&mmio&&mapped==1);mapped--;}
static int request_threaded_irq(unsigned irq,int(*top)(int,void*),int(*thread)(int,void*),unsigned flags,const char*name,void*owner){assert(irq==431&&top==venus_hfi_isr&&thread==venus_hfi_isr_handler&&flags==IRQF_TRIGGER_HIGH&&!strcmp(name,"msm-vidc")&&owner);requested++;return request_error;}
static void disable_irq_nosync(unsigned irq){assert(irq==431&&!request_error);disabled++;}
static void free_irq(unsigned irq,void*owner){assert(irq==431&&owner&&!request_error);freed++;}
'''
        source = shim + production_function(p.read_text(), "static int msm_vidc_deinit_irq(")
        source += production_function(p.read_text(), "static int msm_vidc_init_irq(")
        cases = r'''
int main(int argc,char**argv){assert(argc==2);const char*t=argv[1];struct platform_device p={0};struct msm_vidc_dt dt={0xaa00000,0xf0000,431};struct msm_vidc_core c={.pdev=&p,.dt=&dt};
 if(!strcmp(t,"irq-request-success")){assert(!msm_vidc_init_irq(&c)&&c.irq_requested&&mapped==1&&requested==1&&disabled==1);assert(!msm_vidc_deinit_irq(&c)&&!mapped&&!c.irq_requested&&!c.register_base_addr&&freed==1);assert(!msm_vidc_deinit_irq(&c)&&freed==1&&dt.irq==431);}
 else if(!strcmp(t,"irq-request-failure-no-free")){request_error=-EBUSY;assert(msm_vidc_init_irq(&c)==-EBUSY&&requested==1&&!disabled&&!mapped&&!freed&&!c.irq_requested&&!c.register_base_addr);}
 else if(!strcmp(t,"irq-mmio-map-failure")){map_error=true;assert(msm_vidc_init_irq(&c)==-EINVAL&&!requested&&!disabled&&!freed&&!c.irq_requested);}
 else if(!strcmp(t,"irq-invalid-core")){assert(msm_vidc_init_irq(NULL)==-EINVAL&&msm_vidc_deinit_irq(NULL)==-EINVAL&&!requested);}
 else assert(0);puts("ok");return 0;}
'''
        cls.compile(source + cases, "video-irq-owner-", extra_flags=("-fno-pie", "-no-pie"))
        PROVENANCE[cls.__name__] = {"source_sha256": {str(p): hashlib.sha256(p.read_bytes()).hexdigest()},
                                   "production_functions_executed": True, "hardware_executed": False}


for case in ("irq-request-success", "irq-request-failure-no-free", "irq-mmio-map-failure", "irq-invalid-core"):
    setattr(VideoIrqOwnershipTests, "test_" + case.replace("-", "_"), lambda self, c=case: self.check(c))


class VideoIrqSourceContractTests(unittest.TestCase):
    def test_no_old_irq_resource_lookup_or_fixed_virq(self):
        body = production_function((VIDEO / "driver/vidc/src/msm_vidc_dt.c").read_text(),
                                   "static int msm_vidc_read_resources_from_dt(")
        self.assertIn("platform_get_irq(pdev, 0)", body)
        self.assertNotIn("IORESOURCE_IRQ", body)
        self.assertIn("if (rc < 0)\n\t\treturn rc;", body)


if __name__ == "__main__":
    unittest.main()
