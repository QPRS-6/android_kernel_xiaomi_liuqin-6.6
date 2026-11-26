#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-only
"""Real KGSL/devfreq registration/start/close C with fault-injected resources.

Do not swallow duplicate registration or mix the standalone 6.6 profile ABI.
Secure execution is mocked only in host tests; shipped secure call code is
compared against its saved production source and remains in the kernel module.
"""
import os
from pathlib import Path
import re
import shlex
import subprocess
import tempfile
import unittest

KERNEL = Path(__file__).resolve().parents[3]
GPU = KERNEL / "drivers/gpu/msm"
REVIEW = KERNEL / "dist/host-gpu-governor-review-20261122-174538"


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
#include <stddef.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
typedef uint32_t u32;
typedef uint64_t u64;
typedef int64_t s64;
typedef int32_t s32;
typedef int64_t ktime_t;
#define __init
#define __exit
#define BIT(n) (1U << (n))
#define GFP_KERNEL 0
#define PAGE_SIZE 4096
#define ARRAY_SIZE(x) (sizeof(x) / sizeof((x)[0]))
#define container_of(p, t, m) ((t *)((char *)(p) - offsetof(t,m)))
#define ERR_PTR(e) ((void *)(intptr_t)(e))
#define PTR_ERR(p) ((int)(intptr_t)(p))
#define IS_ERR(p) ((uintptr_t)(p) >= (uintptr_t)-4095)
#define IS_ERR_OR_NULL(p) (!(p) || IS_ERR(p))
#define WARN_ON(x) (!!(x))
#define pr_err(...) ((void)0)
#define dev_err(...) ((void)0)
#define dev_warn(...) ((void)0)
#define dev_info(...) ((void)0)
#define EXPORT_SYMBOL(x)
#define TAG "test: "
#define MAX_TZ_VERSION 0
#define DEVFREQ_NAME_LEN 16
#define DEVFREQ_GOV_FLAG_IMMUTABLE BIT(0)
#define DEVFREQ_GOV_START 1
#define DEVFREQ_GOV_STOP 2
#define DEVFREQ_GOV_UPDATE_INTERVAL 3
#define DEVFREQ_GOV_SUSPEND 4
#define DEVFREQ_GOV_RESUME 5
#define DEV_PM_QOS_MAX_FREQUENCY 1
#define KGSL_MAX_PWRLEVELS 16
#define MIN_BUSY 1000
#define LONG_FLOOR 50000
#define HIST 5
#define TARGET 80
#define CAP 75
#define WAIT_THRESHOLD 10
#define BW_STEP 50
#define roundup(x,n) ((((x)+(n)-1)/(n))*(n))
struct list_head { struct list_head *next, *prev; };
#define LIST_HEAD(name) struct list_head name = { &name, &name }
#define INIT_LIST_HEAD(p) do { (p)->next=(p); (p)->prev=(p); } while (0)
static void list_add(struct list_head *n, struct list_head *h)
{ n->next=h->next; n->prev=h; h->next->prev=n; h->next=n; }
static void list_del(struct list_head *n)
{ n->prev->next=n->next; n->next->prev=n->prev; INIT_LIST_HEAD(n); }
#define list_for_each_entry(p,h,m) \
    for (p=container_of((h)->next,__typeof__(*p),m); &(p)->m!=(h); p=container_of((p)->m.next,__typeof__(*p),m))
struct mutex { bool held; };
static void mutex_lock(struct mutex *m) { assert(!m->held); m->held=true; }
static void mutex_unlock(struct mutex *m) { assert(m->held); m->held=false; }
static int suspend_lock;
#define spin_lock(p) ((void)(p))
#define spin_unlock(p) ((void)(p))
static u64 suspend_start, suspend_time;
static ktime_t ktime_get(void) { return 1000000; }
static ktime_t ktime_add_us(ktime_t t, unsigned us) { return t+us; }
static ktime_t ktime_to_ms(ktime_t t) { return t/1000; }
static u64 suspend_time_ms(void) { return 0; }
struct kobject { int unused; };
struct device_node { int unused; };
struct device { struct device *parent; struct device_node *of_node; struct kobject kobj;
    void *drvdata; const char *name; void (*release)(struct device *); bool registered; int refs; };
struct platform_device { struct device dev; };
struct notifier_block { int (*notifier_call)(struct notifier_block *, unsigned long, void *); };
struct devfreq_dev_status { unsigned long total_time, busy_time, current_frequency; void *private_data; };
struct devfreq_dev_profile { unsigned long initial_freq; unsigned polling_ms, max_state; unsigned long *freq_table;
    int (*target)(struct device *, unsigned long *, u32);
    int (*get_dev_status)(struct device *, struct devfreq_dev_status *);
    int (*get_cur_freq)(struct device *, unsigned long *); };
struct devfreq;
struct kgsl_device;
struct devfreq_governor { struct list_head node; const char name[DEVFREQ_NAME_LEN]; const u64 attrs, flags;
    int (*get_target_freq)(struct devfreq *, unsigned long *);
    int (*event_handler)(struct devfreq *, unsigned, void *); };
struct devfreq { struct list_head node; struct device dev; struct mutex lock;
    struct devfreq_dev_profile *profile; struct devfreq_governor *governor; void *data;
    struct devfreq_dev_status last_status; unsigned long previous_freq; unsigned suspend_count; };
struct work_struct { void (*fn)(struct work_struct *); bool initialized; };
struct workqueue_struct { struct work_struct *pending[16]; int count; bool live; };
struct thermal_cooling_device { bool live; };
struct kgsl_pwrlevel { unsigned long gpu_freq; unsigned bus_freq, bus_min, bus_max; };
struct kgsl_pwrctrl { struct kgsl_pwrlevel pwrlevels[16]; unsigned num_pwrlevels, default_pwrlevel,
    ddr_table_count, bus_width, active_pwrlevel, thermal_pwrlevel, ddr_stall_percent;
    bool bus_control; u32 *ddr_table; int bus_mod; unsigned long bus_ab_mbytes, bus_percent_ab;
    struct notifier_block nb_max; };
"""

MORE_SHIM = r"""
struct kgsl_device { struct device *dev; struct platform_device *pdev; struct mutex mutex;
    struct kgsl_pwrctrl pwrctrl; struct kgsl_pwrscale pwrscale; };
static struct devfreq_msm_adreno_tz_data adreno_tz_data;
static struct xstats last_xstats;
static struct devfreq_dev_status last_status = {.private_data = &last_xstats};
static LIST_HEAD(devfreq_list);
static LIST_HEAD(devfreq_governor_list);
static struct mutex devfreq_list_lock;
static unsigned allocation_count, fail_allocation;
static void *ptrs[512];
static bool ptr_live[512];
static unsigned n_live;
static void *alloc(size_t size)
{
    allocation_count++;
    if (allocation_count == fail_allocation) return NULL;
    void *p=calloc(1,size ? size:1); assert(p);
    ptrs[allocation_count]=p;ptr_live[allocation_count]=true;n_live++;return p;
}
static void kfree(void *p)
{
    if (!p) return;
    for(unsigned i=1;i<=allocation_count;i++) if(ptrs[i]==p && ptr_live[i]){
        ptr_live[i]=false;n_live--;free(p);return;
    }
    assert(!"unowned/double free");
}
#define kcalloc(n,s,f) alloc((n)*(s))
static unsigned live_files, create_calls, fail_file;
struct device_attribute { unsigned slot; };
static struct device_attribute tz_attr[]={ {0},{1},{2} }, bus_attr[]={ {3},{4} };
static const struct device_attribute *adreno_tz_attr_list[]={&tz_attr[0],&tz_attr[1],&tz_attr[2],NULL};
static const struct device_attribute *gpubw_attr_list[]={&bus_attr[0],&bus_attr[1],NULL};
static int device_create_file(struct device *d,const struct device_attribute *a)
{ (void)d;create_calls++;if(create_calls==fail_file)return -EACCES;live_files|=1U<<a->slot;return 0; }
static void device_remove_file(struct device *d,const struct device_attribute *a)
{ (void)d;live_files &= ~(1U<<a->slot); }
static int tz_error, tz_version, secure_calls, qos_error, name_error, register_error,
    opp_error_at, opp_calls, opp_live, notifier_live, devices_live, core_error, gmu_error, platform_error;
static bool tz_write_version=true;
static unsigned long gpu_current;
static int tz_init(struct device *d,struct devfreq_msm_adreno_tz_data *p,unsigned *levels,u32 size,unsigned *v,u32 vsize)
{
    (void)d; assert(p);secure_calls++;assert(size==(MSM_ADRENO_MAX_PWRLEVELS+1)*sizeof(unsigned));assert(vsize==sizeof(*v));
    assert(levels[0] <= MSM_ADRENO_MAX_PWRLEVELS);
    for(unsigned i=levels[0]+1;i<=MSM_ADRENO_MAX_PWRLEVELS;i++)assert(levels[i]==0);
    if(tz_write_version)*v=tz_version;
    return tz_error;
}
static void __secure_tz_reset_entry2(unsigned *d,size_t size,bool is64)
{ (void)d;(void)size;(void)is64; }
static int tz_get_target_freq(struct devfreq *d,unsigned long *f) { *f=gpu_current;return 0; }
static bool of_device_is_compatible(struct device_node *n,const char *s)
{ (void)n;return !strcmp(s,"qcom,kgsl-3d0"); }
static bool of_property_read_bool(struct device_node *n,const char *s){(void)n;(void)s;return false;}
static int kgsl_of_property_read_ddrtype(struct device_node *n,const char *s,u32 *v){(void)n;(void)s;(void)v;return -ENOENT;}
static void pwrscale_of_ca_aware(struct kgsl_device *d){(void)d;}
static int thermal_max_notifier_call(struct notifier_block *n,unsigned long v,void *d){(void)n;(void)v;(void)d;return 0;}
static void *dev_get_drvdata(struct device *d){return d->drvdata;}
static void dev_set_drvdata(struct device *d,void *p){d->drvdata=p;}
static const char *dev_name(struct device *d){return d->name;}
static int dev_set_name(struct device *d,const char *name){if(name_error)return name_error;d->name=name;return 0;}
static int device_register(struct device *d)
{ assert(!d->registered);d->refs=1;if(register_error)return register_error;d->registered=true;devices_live++;return 0; }
static void put_device(struct device *d){assert(d->refs>0);if(--d->refs==0 && d->release)d->release(d);}
static void device_unregister(struct device *d){assert(d->registered);d->registered=false;devices_live--;put_device(d);}
static int dev_pm_opp_add(struct device *d,unsigned long f,unsigned volt)
{ (void)d;(void)f;(void)volt;opp_calls++;if(opp_calls==opp_error_at)return -EIO;opp_live++;return 0; }
static void dev_pm_opp_remove_all_dynamic(struct device *d){(void)d;opp_live=0;}
static int dev_pm_qos_add_notifier(struct device *d,struct notifier_block *n,int v)
{ (void)d;(void)n;(void)v;if(qos_error)return qos_error;assert(!notifier_live);notifier_live++;return 0; }
static int dev_pm_qos_remove_notifier(struct device *d,struct notifier_block *n,int v)
{ (void)d;(void)n;(void)v;assert(notifier_live==1);notifier_live--;return 0; }
static struct thermal_cooling_device cooling;
static struct thermal_cooling_device *of_devfreq_cooling_register(struct device_node *n,struct devfreq *d)
{(void)n;(void)d;cooling.live=true;return &cooling;}
static void devfreq_cooling_unregister(struct thermal_cooling_device *c){assert(c->live);c->live=false;}
static int sysfs_create_link(struct kobject *a,struct kobject *b,const char *name){(void)a;(void)b;(void)name;return 0;}
static void sysfs_remove_link(struct kobject *a,const char *name){(void)a;(void)name;}
static struct workqueue_struct *create_freezable_workqueue(const char *n)
{(void)n;struct workqueue_struct*w=alloc(sizeof(*w));if(w)w->live=true;return w;}
#define INIT_WORK(w,func) do{(w)->fn=(func);(w)->initialized=true;}while(0)
static struct kgsl_device *current_device;
static bool queue_at_flush;
static void flush_workqueue(struct workqueue_struct *w)
{
    assert(w && w->live);
    if(queue_at_flush){
        assert(current_device->pwrscale.devfreqptr);
        assert(current_device->pwrscale.bus_devfreq);
        current_device->pwrscale.devfreq_notify_ws.fn(&current_device->pwrscale.devfreq_notify_ws);
        queue_at_flush=false;
    }
}
static void destroy_workqueue(struct workqueue_struct *w){assert(w&&w->live);w->live=false;kfree(w);}
int kgsl_devfreq_target(struct device *d,unsigned long*f,u32 flags){(void)d;(void)flags;gpu_current=*f;return 0;}
int kgsl_devfreq_get_dev_status(struct device*d,struct devfreq_dev_status*s)
{(void)d;s->current_frequency=gpu_current;s->total_time=50000;s->busy_time=30000;return 0;}
int kgsl_busmon_target(struct device*d,unsigned long*f,u32 flags){(void)d;(void)f;(void)flags;return 0;}
int kgsl_busmon_get_dev_status(struct device*d,struct devfreq_dev_status*s)
{(void)d;void*scratch=s->private_data;*s=last_status;s->private_data=scratch;if(scratch)*(struct xstats*)scratch=last_xstats;return 0;}
int kgsl_devfreq_get_cur_freq(struct device*d,unsigned long*f)
{(void)d;if(!f)return -EINVAL;*f=gpu_current;return 0;}
static int devfreq_update_stats(struct devfreq*d){return d->profile->get_dev_status(d->dev.parent,&d->last_status);}
static struct devfreq_governor *find_devfreq_governor(const char *name)
{struct devfreq_governor*g;list_for_each_entry(g,&devfreq_governor_list,node)if(!strcmp(g->name,name))return g;return ERR_PTR(-ENODEV);}
"""

DEVICE_SHIM = r"""
static struct devfreq *devfreq_add_device(struct device *d,struct devfreq_dev_profile*p,const char*name,void*data)
{
    struct devfreq_governor*g=find_devfreq_governor(name);
    if(IS_ERR(g))return (void*)g;
    struct devfreq*f=alloc(sizeof(*f));if(!f)return ERR_PTR(-ENOMEM);
    f->dev.parent=d;f->profile=p;f->governor=g;f->data=data;f->previous_freq=p->initial_freq;INIT_LIST_HEAD(&f->node);
    int ret=g->event_handler(f,DEVFREQ_GOV_START,NULL);
    if(ret){g->event_handler(f,DEVFREQ_GOV_STOP,NULL);kfree(f);return ERR_PTR(ret);}
    list_add(&f->node,&devfreq_list);return f;
}
static int devfreq_remove_device(struct devfreq*f)
{assert(f&&!IS_ERR(f));f->governor->event_handler(f,DEVFREQ_GOV_STOP,NULL);list_del(&f->node);kfree(f);return 0;}
static int devfreq_suspend_device(struct devfreq*f)
{assert(f);f->suspend_count++;return f->governor->event_handler(f,DEVFREQ_GOV_SUSPEND,NULL);}
static int devfreq_resume_device(struct devfreq*f)
{assert(f&&f->suspend_count);f->suspend_count--;return f->governor->event_handler(f,DEVFREQ_GOV_RESUME,NULL);}
static int update_devfreq(struct devfreq*f)
{assert(f->lock.held);unsigned long freq=f->previous_freq;return f->governor->get_target_freq(f,&freq);}
static int core_live,gmu_live,platform_live;
struct platform_driver{int unused;};
static struct platform_driver adreno_platform_driver;
static int kgsl_core_init(void){if(core_error)return core_error;core_live=1;return 0;}
static void kgsl_core_exit(void){assert(core_live);core_live=0;}
static int gmu_core_register(void){if(gmu_error)return gmu_error;gmu_live=1;return 0;}
static void gmu_core_unregister(void){assert(gmu_live);gmu_live=0;}
static int platform_driver_register(struct platform_driver*p){(void)p;if(platform_error)return platform_error;platform_live=1;return 0;}
static void platform_driver_unregister(struct platform_driver*p){(void)p;assert(platform_live);platform_live=0;}
static void do_devfreq_suspend(struct work_struct *);
static void do_devfreq_resume(struct work_struct *);
static void do_devfreq_notify(struct work_struct *);
"""

CASES = r"""
static struct devfreq_governor standalone_gpu={.name="msm-adreno-tz"},standalone_bus={.name="gpubw_mon"};
static u32 ddr[]={0,1000,2000,3000};
static struct kgsl_device gpu;
static struct device gpudev;
static struct platform_device pdev;
static void setup(void)
{
    INIT_LIST_HEAD(&standalone_gpu.node);INIT_LIST_HEAD(&standalone_bus.node);
    assert(!devfreq_add_governor(&standalone_gpu));assert(!devfreq_add_governor(&standalone_bus));
    gpu.dev=&gpudev;gpu.pdev=&pdev;gpu.dev->drvdata=&gpu;pdev.dev.drvdata=&gpu;current_device=&gpu;
    gpu.pwrctrl.num_pwrlevels=3;gpu.pwrctrl.default_pwrlevel=1;gpu.pwrctrl.ddr_table_count=4;
    gpu.pwrctrl.ddr_table=ddr;gpu.pwrctrl.bus_control=true;gpu.pwrctrl.bus_width=16;
    for(int i=0;i<3;i++)gpu.pwrctrl.pwrlevels[i].gpu_freq=(3-i)*100000000UL;
    gpu_current=200000000;
}
static int registry_count(void){int n=0;struct devfreq_governor*g;list_for_each_entry(g,&devfreq_governor_list,node)n++;return n;}
static void clean(void)
{
    assert(!gpu.pwrscale.devfreqptr&&!gpu.pwrscale.bus_devfreq&&!gpu.pwrscale.devfreq_wq&&!gpu.pwrscale.enabled);
    assert(!n_live&&!live_files&&!notifier_live&&!devices_live&&!opp_live&&!cooling.live);
    assert(devfreq_list.next==&devfreq_list);
}
int main(int argc,char**argv)
{
    assert(argc>=2);setup();
    if(!strcmp(argv[1],"module_registration_failure")){
        assert(argc==3);int point=atoi(argv[2]);
        if(point==1)core_error=-ENOMEM;
        if(point==2)assert(!devfreq_add_governor(&msm_adreno_tz));
        if(point==3)assert(!devfreq_add_governor(&devfreq_gpubw));
        if(point==4)gmu_error=-EIO;
        if(point==5)platform_error=-EIO;
        int expected=point==1?-ENOMEM:point<=3?-EINVAL:-EIO;
        assert(kgsl_3d_init()==expected);assert(!core_live&&!gmu_live&&!platform_live);
        assert(registry_count()==(point==2||point==3?3:2));clean();return 0;
    }
    assert(!kgsl_3d_init());assert(registry_count()==4);
    if(!strcmp(argv[1],"all_allocation_failures")){
        assert(argc==3);fail_allocation=atoi(argv[2]);
    }else if(!strcmp(argv[1],"init_error")){
        assert(argc==3);int p=atoi(argv[2]);
        if(p==1)qos_error=-EACCES;
        if(p==2)tz_error=-EIO;
        if(p==3)tz_version=1;
        if(p==4)name_error=-ENOMEM;
        if(p==5)register_error=-EIO;
        if(p==6)opp_error_at=2;
        if(p>=7)fail_file=p-6;
    }else if(!strcmp(argv[1],"supported_version_not_written")){
        tz_write_version=false;
    }else if(!strcmp(argv[1],"no_bus_required")){
        gpu.pwrctrl.bus_control=false;
    }else if(!strcmp(argv[1],"zero_ram_sample")){
    }else if(!strcmp(argv[1],"success_close_drain_and_reprobe")){
    }else if(!strcmp(argv[1],"bus_current_freq_is_initialized")){
    }else if(!strcmp(argv[1],"bad_power_table")){
        gpu.pwrctrl.default_pwrlevel=4;
    }else assert(!"unknown case");
    int ret=kgsl_pwrscale_init(&gpu,&pdev,"msm-adreno-tz");
    if(!strcmp(argv[1],"init_error")){
        int point=atoi(argv[2]);
        int expected=point==1||point>=7?-EACCES:point==3?-EPROTONOSUPPORT:point==4?-ENOMEM:-EIO;
        assert(ret==expected);
    }
    if(!strcmp(argv[1],"bad_power_table"))assert(ret==-EINVAL);
    if(!strcmp(argv[1],"all_allocation_failures") && fail_allocation<=allocation_count)assert(ret==-ENOMEM);
    if(ret){
        assert(!gpu.pwrscale.enabled);clean();
        assert(registry_count()==4);kgsl_3d_exit();assert(registry_count()==2);return 0;
    }
    assert(gpu.pwrscale.enabled&&gpu.pwrscale.devfreqptr);
    assert(!strcmp(gpu.pwrscale.devfreqptr->governor->name,KGSL_ADRENO_GOVERNOR_NAME));
    assert(gpu.pwrscale.devfreqptr->data==&adreno_tz_data);
    assert(gpu.pwrscale.devfreq_suspend_ws.initialized&&gpu.pwrscale.devfreq_resume_ws.initialized&&gpu.pwrscale.devfreq_notify_ws.initialized);
    if(strcmp(argv[1],"no_bus_required")){
        assert(gpu.pwrscale.bus_devfreq);
        assert(gpu.pwrscale.bus_devfreq->data==&adreno_tz_data);
        assert(!strcmp(gpu.pwrscale.bus_devfreq->governor->name,KGSL_BUS_GOVERNOR_NAME));
    }
    if(!strcmp(argv[1],"all_allocation_failures")){
        assert(fail_allocation>allocation_count);printf("%u\n",allocation_count);
    }
    if(!strcmp(argv[1],"bus_current_freq_is_initialized")){
        unsigned long f=0xdeadbeef;assert(!kgsl_busmon_get_cur_freq(&gpudev,&f)&&f==gpu_current);
        assert(gpu.pwrscale.bus_profile.profile.initial_freq==gpu_current);
    }
    if(!strcmp(argv[1],"zero_ram_sample")){
        last_status.total_time=50000;last_status.busy_time=10000;last_status.current_frequency=gpu_current;
        struct devfreq*f=gpu.pwrscale.bus_devfreq;unsigned long freq=0;
        assert(!devfreq_gpubw_get_target(f,&freq));assert(freq==gpu_current);assert(!f->last_status.private_data);
        assert(gpu.pwrscale.bus_profile.wait_active_percent==0);
        gpu.pwrscale.bus_profile.sampling_ms=0;last_status.total_time=0;
        assert(!devfreq_gpubw_get_target(f,&freq));assert(!f->last_status.private_data);
    }
    do_devfreq_suspend(&gpu.pwrscale.devfreq_suspend_ws);
    do_devfreq_resume(&gpu.pwrscale.devfreq_resume_ws);
    if(!strcmp(argv[1],"success_close_drain_and_reprobe")){
        queue_at_flush=true;
    }
    kgsl_pwrscale_close(&gpu);clean();assert(registry_count()==4);
    kgsl_pwrscale_close(&gpu);clean();
    if(!strcmp(argv[1],"success_close_drain_and_reprobe")){
        assert(!kgsl_pwrscale_init(&gpu,&pdev,"msm-adreno-tz"));kgsl_pwrscale_close(&gpu);clean();
    }
    kgsl_3d_exit();assert(registry_count()==2);assert(!core_live&&!gmu_live&&!platform_live);
    return 0;
}
"""


class KgslGovernorTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory(prefix="liuqin-kgsl-governor-c-", dir="/tmp/opencode")
        cls.addClassCleanup(cls.tmp.cleanup)
        header = (GPU / "msm_adreno_devfreq.h").read_text()
        header = re.sub(r"^#include .*\n", "", header, flags=re.M)
        pwrheader = (GPU / "kgsl_pwrscale.h").read_text()
        pwrheader = re.sub(r"^#include .*\n", "", pwrheader, flags=re.M)
        tz = (GPU / "governor_msm_adreno_tz.c").read_text()
        bus = (GPU / "governor_gpubw_mon.c").read_text()
        devfreq = (KERNEL / "drivers/devfreq/devfreq.c").read_text()
        body = ""
        for signature in ("static int tz_start(", "static int tz_stop(", "static int tz_suspend(", "static int tz_handler("):
            body += function_source(tz, signature)
        for signature in ("static void _update_cutoff(", "static int devfreq_gpubw_get_target(",
                          "static int gpubw_start(", "static int gpubw_stop(", "static int devfreq_gpubw_event_handler("):
            body += function_source(bus, signature)
        for text, name in ((tz, "msm_adreno_tz"), (bus, "devfreq_gpubw")):
            start = text.index("static struct devfreq_governor " + name + " = {")
            body += text[start:text.index("};", start) + 2] + "\n"
        body += function_source(devfreq, "int devfreq_add_governor(")
        body += function_source(devfreq, "int devfreq_remove_governor(")
        for text, signature in ((tz, "int msm_adreno_tz_init("), (tz, "void msm_adreno_tz_exit("),
                                (bus, "int devfreq_gpubw_init("), (bus, "void devfreq_gpubw_exit(")):
            body += function_source(text, signature)
        pwr = (GPU / "kgsl_pwrscale.c").read_text()
        for signature in ("int kgsl_busmon_get_cur_freq(", "static void kgsl_busmon_device_release(",
                          "static int pwrscale_busmon_create(", "int kgsl_pwrscale_init(",
                          "void kgsl_pwrscale_close(", "static void do_devfreq_suspend(struct work_struct *work)\n{",
                          "static void do_devfreq_resume(struct work_struct *work)\n{",
                          "static void do_devfreq_notify(struct work_struct *work)\n{"):
            body += function_source(pwr, signature)
        adreno = (GPU / "adreno.c").read_text()
        body += function_source(adreno, "static int __init kgsl_3d_init(")
        body += function_source(adreno, "static void __exit kgsl_3d_exit(")
        # Device shim requires real callback declarations produced above. Split
        # before the power driver while leaving actual governor start code intact.
        split = body.index("int kgsl_busmon_get_cur_freq(")
        source = Path(cls.tmp.name) / "governor.c"
        source.write_text(SHIM + "struct devfreq;\n" + header + pwrheader + MORE_SHIM +
                          body[:split] + DEVICE_SHIM + body[split:] + CASES)
        cls.binary = Path(cls.tmp.name) / "governor-tests"
        result = subprocess.run(shlex.split(os.environ.get("HOSTCC", "cc")) + ["-std=gnu11", "-O1", "-g",
            "-Wall", "-Wextra", "-fsanitize=address,undefined", "-fno-omit-frame-pointer", str(source),
            "-o", str(cls.binary)], capture_output=True, text=True, timeout=30)
        if result.returncode:
            raise RuntimeError(result.stderr)

    def check(self, case, *args):
        result = subprocess.run([str(self.binary), case, *map(str, args)], capture_output=True, text=True, timeout=10)
        self.assertEqual(result.returncode, 0, result.stderr)
        return result.stdout

    def test_every_allocation_failure_unwinds_without_unregistering_other_governors(self):
        count = int(self.check("all_allocation_failures", 999))
        for i in range(1, count + 1):
            with self.subTest(allocation=i):
                self.check("all_allocation_failures", i)

    def test_every_init_stage_error_is_preserved(self):
        for i in range(1, 12):
            with self.subTest(stage=i):
                self.check("init_error", i)

    def test_module_registration_rolls_back_only_acquired_governors(self):
        for i in range(1, 6):
            with self.subTest(stage=i):
                self.check("module_registration_failure", i)

    def test_actual_secure_call_functions_and_private_data_layout_unchanged(self):
        name = "drivers/gpu/msm/governor_msm_adreno_tz.c"
        before = (REVIEW / "source-before" / name).read_text()
        after = (KERNEL / name).read_text()
        self.assertEqual(function_source(before, "static int tz_init("), function_source(after, "static int tz_init("))
        self.assertEqual((GPU / "msm_adreno_devfreq.h").read_bytes(),
                         (REVIEW / "source-before/drivers/gpu/msm/msm_adreno_devfreq.h").read_bytes())
        for name in ("drivers/devfreq/governor_msm_adreno_tz.c", "drivers/devfreq/governor_gpubw_mon.c",
                     "include/linux/soc/qcom/msm_adreno_devfreq.h"):
            self.assertEqual((KERNEL / name).read_bytes(), (REVIEW / "source-before" / name).read_bytes())

    def test_registration_not_attempted_by_each_device_probe_or_close(self):
        pwr = (GPU / "kgsl_pwrscale.c").read_text()
        for signature in ("int kgsl_pwrscale_init(", "void kgsl_pwrscale_close(", "static int pwrscale_busmon_create("):
            function = function_source(pwr, signature)
            for forbidden in ("msm_adreno_tz_init(", "msm_adreno_tz_exit(", "devfreq_gpubw_init(", "devfreq_gpubw_exit("):
                self.assertNotIn(forbidden, function)

    def test_gpu_probe_propagates_actual_power_scaling_failure_before_snapshot(self):
        function = function_source((GPU / "adreno.c").read_text(), "int adreno_device_probe(")
        self.assertRegex(function, r"status = kgsl_pwrscale_init\([^;]+;\s*if \(status\) \{\s*kgsl_device_platform_remove\(device\);\s*goto err;")
        self.assertLess(function.index("status = kgsl_pwrscale_init("), function.index("kgsl_device_snapshot_probe("))


def case_test(name):
    def test(self):
        self.check(name)
    return test


for _case in ("success_close_drain_and_reprobe", "supported_version_not_written", "no_bus_required",
              "zero_ram_sample", "bus_current_freq_is_initialized", "bad_power_table"):
    setattr(KgslGovernorTests, "test_" + _case, case_test(_case))


if __name__ == "__main__":
    unittest.main()
