#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-only
"""Run extracted production PCIe probe/enumeration C with RAM-only APIs.

The OF, devres, IRQ, PCI-core and provider APIs inject failures and record
ownership. The lifecycle, resource parsers, rollback, DRV setup and connection
gates are production C, not a Python/C reimplementation. Power/link training
and CESTA instruction execution are boundaries, covered by separate tests;
these tests neither access hardware nor assert real MSI/LPASS operation.
"""
import re
import unittest

from qseecom_test_support import KERNEL, NativeTest, production_function

SOURCE = KERNEL / "drivers/pci/controller/pci-msm.c"
LIVE_DT = KERNEL / "dist/host-radio-qca6490-review-20261123-01/live-radio-tree.dts"

BASE = r'''
#include <assert.h>
#include <arpa/inet.h>
#include <errno.h>
#include <stdbool.h>
#include <stdint.h>
#include <stddef.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <stdarg.h>
typedef uint8_t u8;
typedef uint16_t u16;
typedef uint32_t u32;
typedef uint64_t u64;
typedef uint32_t __be32;
typedef unsigned long ulong;
typedef unsigned long resource_size_t;
#define __iomem
#define __packed __attribute__((packed))
#define __maybe_unused
#define GFP_KERNEL 0
#define EPROBE_DEFER 517
#define ARRAY_SIZE(a) (sizeof(a) / sizeof((a)[0]))
#define BIT(n) (1U << (n))
#define IS_ENABLED(x) (x)
#define CONFIG_I2C 1
#define CONFIG_IPC_LOGGING 1
#define ERR_PTR(e) ((void *)(intptr_t)(e))
#define PTR_ERR(p) ((long)(intptr_t)(p))
#define IS_ERR(p) ((uintptr_t)(p) >= (uintptr_t)-4095)
#define IS_ERR_OR_NULL(p) (!(p) || IS_ERR(p))
#define container_of(p,t,m) ((t *)((char *)(p) - offsetof(t,m)))
#define READ_ONCE(x) (x)
#define WRITE_ONCE(x,v) write_bool(&(x), (v))
#define PCIE_DBG(...) ((void)0)
#define PCIE_DBG2(...) ((void)0)
#define PCIE_ERR(...) ((void)0)
#define PCIE_INFO(...) ((void)0)
#define PCIE_DUMP(...) ((void)0)
#define dev_info(...) ((void)0)
#define dev_err(...) ((void)0)
#define pr_err(...) ((void)0)
#define pr_warn_once(...) ((void)0)
#define IORESOURCE_TYPE_BITS 0x00001f00
#define IORESOURCE_IO 0x00000100
#define IORESOURCE_MEM 0x00000200
#define IORESOURCE_BUS 0x00001000
#define IORESOURCE_PREFETCH 0x00002000
#define IORESOURCE_SIZEALIGN 0x00040000
#define IORESOURCE_STARTALIGN 0x00080000
#define IORESOURCE_MEM_64 0x00100000
#define IORESOURCE_PCI_FIXED 0x00000010
#define IORESOURCE_UNSET 0x20000000
#define PAGE_SIZE 4096UL
#define IO_SPACE_LIMIT 0xffffffUL
#define OF_BAD_ADDR UINT64_MAX
#define upper_32_bits(n) ((u32)((u64)(n) >> 32))
#define IS_ALIGNED(v,a) (!((v) & ((a)-1)))
#define ALIGN(v,a) (((v) + ((a)-1)) & ~((a)-1))
#define check_add_overflow(a,b,p) __builtin_add_overflow((a),(b),(p))
#define IRQF_TRIGGER_RISING 1
#define IRQF_ONESHOT 2
#define IRQF_TRIGGER_FALLING 4
#define PCI_DEVFN(s,f) (((s) << 3) | (f))
#define PCI_DEVID(b,f) (((b) << 8) | (f))
#define PCI_EXP_TYPE_ENDPOINT 0
#define PCI_EXP_TYPE_ROOT_PORT 4
#define PCI_EXP_TYPE_UPSTREAM 5
#define PCIE20_COMMAND_STATUS 4
#define PCIE20_DEVICE_CONTROL2_STATUS2 8
#define PCIE20_PARF_PHY_CTRL 12
#define PCIE20_PARF_CFG_BITS_3 16
#define D3COLD_STATE 0
#define PCIE_BUS_PRIV_DATA(bus) ((struct msm_pcie_dev_t *)((bus)->sysdata))
#define AER_ERROR_SOURCES_MAX 128
#define MAX_RC_NUM 5
#define MSM_PCIE_MAX_VREG 6
#define MSM_PCIE_MAX_RESET 5
#define MSM_PCIE_MAX_PIPE_RESET 1
#define MSM_PCIE_MAX_LINKDOWN_RESET 2
#define MAX_PROP_SIZE 32
#define MAX_RC_NAME_LEN 32
#define PCIE_LOG_PAGES 50
#define MSM_PCIE_NO_PROBE_ENUMERATION 1
#define MSM_PCIE_NO_WAKE_ENUMERATION 2
#define L1SS_TIMEOUT_US 100000
#define IPC_TIMEOUT_MS 250
#define MSM_PCIE_DRV_MAJOR_VERSION 1
#define MSM_PCIE_DRV_MINOR_VERSION 0
#define LINK_UP_CHECK_MAX_COUNT 20
#define PCIE_GEN3_PRESET_DEFAULT 0x55555555
#define PERST_PROPAGATION_DELAY_US_MIN 1000
#define PERST_PROPAGATION_DELAY_US_MAX 1005
#define PCIE_TLP_RD_SIZE 5
#define MSM_PCIE_EVENT_DRV_CONNECT 1
#define INIT_LIST_HEAD(h) do { (h)->next = (h); (h)->prev = (h); } while (0)
struct list_head { struct list_head *next, *prev; };
static void list_add_tail(struct list_head *n, struct list_head *h)
{ n->prev=h->prev; n->next=h; h->prev->next=n; h->prev=n; }
static void list_del(struct list_head *n)
{ n->prev->next=n->next; n->next->prev=n->prev; n->next=n->prev=NULL; }
static bool list_empty(struct list_head *h) { return h->next == h; }
#define list_for_each_entry(p,h,m) \
    for (p=container_of((h)->next, __typeof__(*p), m); &p->m!=(h); \
         p=container_of(p->m.next, __typeof__(*p), m))
#define list_for_each_entry_safe(p,n,h,m) \
    for (p=container_of((h)->next, __typeof__(*p), m), \
         n=container_of(p->m.next, __typeof__(*p), m); &p->m!=(h); \
         p=n, n=container_of(n->m.next, __typeof__(*n), m))
struct mutex { bool initialized, held; };
typedef struct { bool held; } spinlock_t;
struct work_struct { void (*fn)(struct work_struct *); bool pending; };
struct completion { bool initialized; };
struct aer_err_source { unsigned status, id; };
struct test_fifo { bool initialized; unsigned count; };
#define DECLARE_KFIFO(n,t,s) struct test_fifo n
#define INIT_KFIFO(f) do { (f).initialized=true; (f).count=0; } while (0)
static void kfifo_reset(struct test_fifo *f) { assert(f->initialized); f->count=0; }
#define INIT_WORK(w,f) do { assert(!(w)->pending); (w)->fn=(f); } while (0)
struct property { const char *name; int length; u32 value[512]; int gpio; };
struct fwnode_handle { int unused; };
struct device_node { struct property props[64]; unsigned count; const char *name,*full_name; int pna; struct fwnode_handle fwnode; };
enum dr_kind { DR_MEM, DR_CLOCK, DR_RAIL, DR_ICC, DR_IRQ, DR_ACTION, DR_GROUP };
struct dr_entry { enum dr_kind kind; void *ptr; void (*action)(void *); bool active; };
struct device {
    struct device_node *of_node; struct device *parent; void *pm_domain, *drvdata;
    struct dr_entry dr[256]; unsigned count; bool runtime_enabled;
    void *msi_domain; int refs;
};
struct resource { const char *name; resource_size_t start, end; bool present; unsigned long flags; struct resource *parent,*sibling,*child; };
struct resource_entry { struct list_head node; struct resource *res; resource_size_t offset; struct resource __res; };
struct of_pci_range { u64 pci_addr,cpu_addr,size; u32 flags; };
struct platform_device { struct device dev; const char *name; struct resource mem[10]; int irqs[5]; };
struct regulator { int id, refs; };
struct clk { int id, refs; };
struct reset_control { int id, refs; };
struct clk_bulk_data { const char *id; struct clk *clk; };
struct pinctrl { int refs; };
struct pinctrl_state { int id; };
struct icc_path { int refs; };
struct wakeup_source { bool live; };
struct irq_domain { struct irq_domain *parent; void *host_data; };
struct aer_stats { int value; };
struct pci_saved_state { int value; };
struct pci_bus { void *sysdata; struct pci_bus *parent; unsigned number; bool live, stopped; struct resource *resource[32]; struct pci_dev *self; };
struct pci_dev {
    struct device dev; struct pci_bus *bus; u16 vendor, device; unsigned devfn;
    int type, refs; struct aer_stats *aer_stats; struct resource resource[7]; bool transparent; unsigned class;
};
struct pci_host_bridge { struct device dev; void *sysdata, *ops; struct pci_bus *bus; bool native_aer;
    struct list_head windows,dma_ranges; u8 (*swizzle_irq)(struct pci_dev *,u8 *); int (*map_irq)(const struct pci_dev *,u8,u8); };
struct i2c_client { struct device dev; int sentinel; };
struct notifier_block { int unused; };
struct rpmsg_device { struct device dev; };
struct rpmsg_driver { int unused; };
struct workqueue_struct { int unused; };
'''

APIS = r'''
static struct clk clocks[32];
static struct regulator rails[16];
static struct reset_control resets[32];
static struct icc_path path_handle;
static struct pinctrl pins;
static struct pinctrl_state pin_states[2]={{0},{1}};
static struct device domains[2];
static const char *fault;
static int fault_errno=-EPROBE_DEFER, fault_index=-1;
static unsigned lock_calls, raw_live, managed_live, ipc_live, ws_live;
static unsigned irq_live, wake_refs, gpio_live, get_irq_calls, gpio_to_irq_calls;
static unsigned host_calls, host_alloc_calls, root_stops, root_removes, root_puts;
static unsigned generic_alloc_calls, legacy_alloc_calls;
static unsigned power_enables, link_pm_calls, bridge_frees;
static unsigned msi_calls, msi_access_calls, group_opens, group_closes, group_releases;
static unsigned register_calls, unregister_calls, registration_refs, notification_calls;
static unsigned notifier_calls, queue_calls, debug_read_calls;
static unsigned completion_calls;
static unsigned managed_alloc_calls,entry_alloc_calls;
static int fail_managed_alloc=-1;
static unsigned pending_works, ready_writes, not_ready_observations;
static bool observe_probe, immediate_irqs, client_notified, host_failure_dangling;
static bool host_failure_orphan_windows;
static bool reenter_root_remove;
static unsigned remove_reentries;
static bool gpio_irq_zero;
static int host_error, enable_error, enable_upstream_error, save_error;
static int root_mismatch, missing_root, host_missing_bus;
static bool fail_bridge, fail_bridge_windows, fail_group, fail_saved_state;
static struct msm_pcie_dev_t *observed_dev;
static struct pci_dev pci_devices[4];
static struct pci_bus foreign_bus;
static struct aer_stats stats;
static struct rpmsg_device channel;
static char events[1024]; static unsigned event_count;
static void event(char c) { assert(event_count < sizeof(events)-1); events[event_count++]=c; events[event_count]=0; }
struct memory { void *ptr; bool managed; };
static struct memory memory[512];
static int api_error(const char *name,int index)
{ return fault && !strcmp(fault,name) && (fault_index<0 || fault_index==index) ? fault_errno : 0; }
static void mutex_init(struct mutex *m) { m->initialized=true; m->held=false; }
static void mutex_lock(struct mutex *m) { assert(m->initialized && !m->held); m->held=true; lock_calls++; }
static void mutex_unlock(struct mutex *m) { assert(m->held); m->held=false; }
static void init_completion(struct completion *c) { c->initialized=true; }
static void complete(struct completion *c) { assert(c->initialized);completion_calls++; }
static void spin_lock_irq(spinlock_t *l) { assert(!l->held);l->held=true; }
static void spin_unlock_irq(spinlock_t *l) { assert(l->held);l->held=false; }
#define spin_lock_irqsave(l,f) do { (f)=0;spin_lock_irq(l); } while (0)
#define spin_unlock_irqrestore(l,f) do { (void)(f);spin_unlock_irq(l); } while (0)
static bool schedule_work(struct work_struct *w)
{ assert(w->fn); if(w->pending)return false; w->pending=true; pending_works++; return true; }
static bool cancel_work_sync(struct work_struct *w)
{
    assert(w->fn);
    for(unsigned i=0;i<MAX_RC_NUM;i++)
        if(w==&msm_pcie_dev[i].handle_wake_work) assert(!msm_pcie_dev[i].enumerate_lock.held);
    if(w->pending) { assert(pending_works); pending_works--; w->pending=false; }
    event('c'); return true;
}
static void run_work(struct work_struct *w)
{ assert(w->pending && pending_works); w->pending=false; pending_works--; w->fn(w); }
static void queue_work(struct workqueue_struct *q,struct work_struct *w)
{ assert(q); queue_calls++; schedule_work(w); }
static void write_bool(bool *ptr,bool val)
{
    for(unsigned i=0;i<MAX_RC_NUM;i++) if(ptr==&msm_pcie_dev[i].driver_probed) {
        struct msm_pcie_dev_t *d=&msm_pcie_dev[i]; assert(d->enumerate_lock.held);
        if(val) {
            assert(d->pdev && d->gpio_initialized && d->irq_work_initialized);
            assert(d->ws && d->global_irq_requested && d->irq[MSM_PCIE_INT_GLOBAL_INT].num>0);
            if(d->wake_n) assert(d->wake_irq_requested && d->wake_irq_enabled);
            ready_writes++;
        }
    }
    *ptr=val;
}
int msm_pcie_enumerate(u32);
static void observe(void)
{
    if(observe_probe && observed_dev && !observed_dev->driver_probed) {
        assert(msm_pcie_enumerate(observed_dev->rc_idx)==-EPROBE_DEFER);
        not_ready_observations++;
    }
}
static void *allocate(size_t size,bool managed)
{
    void *p=calloc(1,size ? size : 1); assert(p);
    for(unsigned i=0;i<ARRAY_SIZE(memory);i++) if(!memory[i].ptr) {
        memory[i]=(struct memory){p,managed}; if(managed)managed_live++;else raw_live++;return p;
    }
    assert(0);return NULL;
}
static void kfree(void *p)
{
    if(!p)return;
    assert(!IS_ERR(p));
    for(unsigned i=0;i<ARRAY_SIZE(memory);i++) if(memory[i].ptr==p) {
        if(memory[i].managed) {assert(managed_live);managed_live--;}
        else {assert(raw_live);raw_live--;}
        memory[i].ptr=NULL;free(p);return;
    }
    assert(!"double/unowned free");
}
static struct dr_entry *own(struct device *d,enum dr_kind kind,void *p,void (*action)(void *))
{
    assert(d->count<ARRAY_SIZE(d->dr));
    struct dr_entry *e=&d->dr[d->count++]; *e=(struct dr_entry){kind,p,action,true}; return e;
}
static void *devm_kzalloc(struct device *d,size_t n,int flags)
{ (void)flags;observe();unsigned index=managed_alloc_calls++; if((int)index==fail_managed_alloc||api_error("devm-alloc",-1)||(n==sizeof(struct msm_pcie_drv_info)&&api_error("drv-alloc",-1)))return NULL; void *p=allocate(n,true);own(d,DR_MEM,p,NULL);return p; }
static void *devm_kcalloc(struct device *d,size_t n,size_t size,int flags)
{ return devm_kzalloc(d,n*size,flags); }
static const char *last_property;
static void *kmalloc(size_t n,int flags)
{
    (void)flags;observe();
    if(last_property && api_error(last_property,0))return NULL;
    return allocate(n,false);
}
static void *kzalloc(size_t n,int flags)
{ (void)flags; if(api_error("device-info",(int)raw_live)||(n==sizeof(struct resource_entry)&&api_error("window-entry",entry_alloc_calls++)))return NULL; return allocate(n,false); }
static struct property *find_property(const struct device_node *node,const char *name)
{
    if(!node)return NULL;
    for(unsigned i=0;i<node->count;i++)if(!strcmp(node->props[i].name,name))return (struct property *)&node->props[i];
    return NULL;
}
static bool of_property_present(const struct device_node *node,const char *name)
{ return find_property(node,name)!=NULL; }
static bool of_device_is_compatible(const struct device_node *node,const char *name)
{ struct property *p=find_property(node,"compatible");return p&&p->length>0&&!strcmp((char *)p->value,name); }
static bool of_node_name_eq(const struct device_node *node,const char *name)
{ return node&&node->name&&!strcmp(node->name,name); }
static bool of_node_is_type(const struct device_node *node,const char *name)
{ struct property *p=find_property(node,"device_type");return p&&p->length>0&&!strcmp((char *)p->value,name); }
static int of_bus_n_addr_cells(const struct device_node *node)
{struct property *p=find_property(node,"#address-cells");return p?ntohl(p->value[0]):2;}
static int of_n_addr_cells(const struct device_node *node) { return node->pna?node->pna:1; }
static u64 of_read_number(const __be32 *p,int count)
{ u64 value=0;for(int i=0;i<count;i++)value=(value<<32)|ntohl(p[i]);return value; }
static u64 of_translate_address(struct device_node *node,const __be32 *p)
{ assert(node&&find_property(node,"ranges"));if(api_error("translate",-1))return OF_BAD_ADDR;return of_read_number(p,of_n_addr_cells(node)); }
static bool of_property_read_bool(const struct device_node *node,const char *name)
{ return of_property_present(node,name); }
static const void *of_get_property(const struct device_node *node,const char *name,int *len)
{
    struct property *p=find_property(node,name); last_property=name;
    if(len)*len=p?p->length:0;
    return p?p->value:NULL;
}
static u32 be32_to_cpup(const __be32 *p) { return ntohl(*p); }
static int of_property_count_elems_of_size(const struct device_node *node,const char *name,size_t size)
{ struct property *p=find_property(node,name);if(!p)return -EINVAL;return p->length % size ? -EINVAL : p->length/(int)size; }
static int of_property_read_u32_array(const struct device_node *node,const char *name,u32 *out,size_t count)
{
    struct property *p=find_property(node,name); int ret=api_error(name,1);observe();
    if(strstr(name,"debug-reg"))debug_read_calls++;
    if(ret)return ret;
    if(!p)return -EINVAL;
    if((size_t)p->length<count*sizeof(u32))return -EOVERFLOW;
    for(size_t i=0;i<count;i++)out[i]=ntohl(p->value[i]);
    return 0;
}
static int of_property_read_u32(const struct device_node *node,const char *name,u32 *out)
{ return of_property_read_u32_array(node,name,out,1); }
static int of_property_read_string_index(const struct device_node *node,const char *name,int idx,const char **out)
{
    struct property *p=find_property(node,name);if(!p)return -EINVAL;
    const char *s=(const char *)p->value;size_t left=p->length;
    while(left) {
        size_t n=strnlen(s,left); if(n==left)return -EILSEQ;
        if(idx--==0){*out=s;return 0;} left-=n+1;s+=n+1;
    }
    return -ENODATA;
}
static int of_property_read_string(const struct device_node *node,const char *name,const char **out)
{ return of_property_read_string_index(node,name,0,out); }
static int of_property_count_strings(const struct device_node *node,const char *name)
{ const char *s;int i=0,ret;while(!(ret=of_property_read_string_index(node,name,i,&s)))i++;return ret==-ENODATA?i:ret; }
static int of_property_match_string(const struct device_node *node,const char *name,const char *value)
{
    const char *s;int ret,i=0;
    while(!(ret=of_property_read_string_index(node,name,i++,&s)))if(!strcmp(s,value))return i-1;
    return ret;
}
static int of_count_phandle_with_args(const struct device_node *node,const char *name,const char *cells)
{ assert(!strcmp(name,"clocks")&&!strcmp(cells,"#clock-cells"));return of_property_count_elems_of_size(node,name,2*sizeof(u32)); }
static struct device_node *of_parse_phandle(const struct device_node *node,const char *name,int index)
{ (void)node;assert(!strcmp(name,"pcie-i2c-phandle")&&index==0);return NULL; }
static void of_node_put(struct device_node *node) { (void)node; }
static int scnprintf(char *buf,size_t n,const char *fmt,...)
{ va_list a;va_start(a,fmt);int ret=vsnprintf(buf,n,fmt,a);va_end(a);return ret<(int)n?ret:(int)n-1; }
static long strscpy(char *out,const char *in,size_t n)
{ assert(strlen(in)<n);strcpy(out,in);return strlen(in); }
static struct clk *devm_clk_get(struct device *d,const char *name)
{
    int idx=of_property_match_string(d->of_node,"clock-names",name);assert(idx>=0&&idx<32);observe();
    int ret=api_error("clock",idx);if(ret)return ERR_PTR(ret);
    clocks[idx].refs++;clocks[idx].id=idx;own(d,DR_CLOCK,&clocks[idx],NULL);return &clocks[idx];
}
static int devm_clk_bulk_get_all(struct device *d,struct clk_bulk_data **out)
{
    static struct clk_bulk_data bulk[32];
    int n=of_property_count_strings(d->of_node,"clock-names");if(n<0)return n;
    for(int i=0;i<n;i++){assert(!of_property_read_string_index(d->of_node,"clock-names",i,&bulk[i].id));
        bulk[i].clk=devm_clk_get(d,bulk[i].id);if(IS_ERR(bulk[i].clk))return PTR_ERR(bulk[i].clk);}
    *out=bulk;return n;
}
static struct regulator *devm_regulator_get_optional(struct device *d,const char *name)
{
    static const char *names[]={"vreg-3p3","vreg-1p8","vreg-0p9","vreg-cx","vreg-mx","vreg-qref","gdsc-vdd","gdsc-core-vdd","gdsc-phy-vdd","vreg-1p2"};
    unsigned i;for(i=0;i<ARRAY_SIZE(names);i++)if(!strcmp(name,names[i]))break;assert(i<ARRAY_SIZE(names));observe();
    int ret=api_error("regulator",i);if(ret)return ERR_PTR(ret);
    rails[i].id=i;rails[i].refs++;own(d,DR_RAIL,&rails[i],NULL);return &rails[i];
}
static struct reset_control *devm_reset_control_get(struct device *d,const char *name)
{
    int i=of_property_match_string(d->of_node,"reset-names",name);observe();
    if(i<0)return ERR_PTR(-ENOENT);
    int ret=api_error("reset",i);if(ret)return ERR_PTR(ret);
    resets[i].refs++;resets[i].id=i;
    /* Reset handles are counted by their own action, not regulator storage. */
    own(d,DR_ACTION,&resets[i],NULL);
    return &resets[i];
}
static struct device *dev_pm_domain_attach_by_name(struct device *d,const char *name)
{
    assert(d);int i=!strcmp(name,"gdsc-phy-vdd");int ret=api_error("domain",i);observe();
    if(ret)return ERR_PTR(ret);
    domains[i].refs++;return &domains[i];
}
static void dev_pm_domain_detach(struct device *d,bool power_off)
{ assert(d && !IS_ERR(d) && !power_off && (d==&domains[0]||d==&domains[1]) && d->refs>0);d->refs--; }
static void pm_runtime_enable(struct device *d) { assert(!d->runtime_enabled);d->runtime_enabled=true; }
static void pm_runtime_disable(struct device *d) { assert(d->runtime_enabled);d->runtime_enabled=false; }
static struct icc_path *devm_of_icc_get(struct device *d,const char *name)
{ assert(!strcmp(name,"icc_path"));observe();int ret=api_error("icc",-1);if(ret)return ERR_PTR(ret);path_handle.refs++;own(d,DR_ICC,&path_handle,NULL);return &path_handle; }
static resource_size_t resource_size(struct resource *r) { return r->end-r->start+1; }
static unsigned long resource_type(const struct resource *r) { return r->flags & IORESOURCE_TYPE_BITS; }
static struct resource *platform_get_resource_byname(struct platform_device *p,int type,const char *name)
{ assert(type==IORESOURCE_MEM);for(unsigned i=0;i<10;i++)if(p->mem[i].present&&!strcmp(p->mem[i].name,name))return &p->mem[i];return NULL; }
static void *devm_ioremap(struct device *d,resource_size_t start,resource_size_t size)
{
    observe();int index=(int)start-1;assert(index>=0&&index<10);if(api_error("ioremap",index))return NULL;
    void *ram=devm_kzalloc(d,size,GFP_KERNEL);if(ram&&index==MSM_PCIE_RES_DM_CORE)*(u32 *)ram=0x010117cb;return ram;
}
static int platform_get_irq_byname(struct platform_device *p,const char *name)
{
    int i;for(i=0;i<MSM_PCIE_MAX_IRQ;i++)if(!strcmp(name,msm_pcie_irq_info[i].name))break;assert(i<MSM_PCIE_MAX_IRQ);
    get_irq_calls++;observe();int ret=api_error("irq-lookup",i);if(ret)return ret;return p->irqs[i];
}
static int of_get_named_gpio(const struct device_node *n,const char *name,int index)
{ assert(!index);struct property *p=find_property(n,name);int ret=api_error(name,-1);observe();return ret?ret:p?p->gpio:-ENOENT; }
static int gpio_to_irq(int gpio)
{ assert(gpio>=0);gpio_to_irq_calls++;int ret=api_error("gpio-to-irq",-1);return ret?ret:gpio_irq_zero?0:gpio+100; }
static bool gpios[512];
static int gpio_request(int gpio,const char *name)
{ assert(gpio>=0&&gpio<512&&name);observe();int ret=api_error("gpio-request",gpio);if(ret)return ret;assert(!gpios[gpio]);gpios[gpio]=true;gpio_live++;return 0; }
static int gpio_direction_output(int gpio,int value)
{ assert(gpios[gpio]);(void)value;return api_error("gpio-direction",gpio); }
static int gpio_direction_input(int gpio) { return gpio_direction_output(gpio,0); }
static void gpio_free(int gpio) { assert(gpio>=0&&gpios[gpio]&&gpio_live);gpios[gpio]=false;gpio_live--; }
static void gpio_set_value(int gpio,int value) { (void)gpio;(void)value; }
static struct pinctrl *devm_pinctrl_get(struct device *d)
{ observe();int ret=api_error("pinctrl",-1);if(ret)return ERR_PTR(ret);pins.refs++;own(d,DR_MEM,NULL,NULL);return &pins; }
static struct pinctrl_state *pinctrl_lookup_state(struct pinctrl *p,const char *name)
{ assert(p==&pins);int i=strcmp(name,"default")!=0;int ret=api_error("pin-state",i);return ret?ERR_PTR(ret):&pin_states[i]; }
static const char *dev_name(struct device *d) { assert(d);return "pcie-probe-test"; }
static void dev_set_drvdata(struct device *d,void *ptr) { d->drvdata=ptr; }
static void *dev_get_drvdata(struct device *d) { return d->drvdata; }
static void *ipc_log_context_create(int pages,const char *name,int flags)
{ assert(pages==50&&name&&!flags);int ret=api_error("ipc",(int)ipc_live);if(ret)return NULL;ipc_live++;return allocate(1,false); }
static void ipc_log_context_destroy(void *ctx) { assert(ctx&&ipc_live);ipc_live--;kfree(ctx); }
static struct wakeup_source *wakeup_source_register(struct device *d,const char *name)
{ assert(d&&name);observe();if(api_error("wakeup-source",-1))return NULL;struct wakeup_source *ws=allocate(sizeof(*ws),false);ws->live=true;ws_live++;event('s');return ws; }
static void wakeup_source_unregister(struct wakeup_source *ws)
{ assert(ws&&ws->live&&ws_live);assert(!irq_live&&!pending_works);ws_live--;event('u');kfree(ws); }
typedef int irqreturn_t;
static void handle_wake_func(struct work_struct *w) { assert(w); }
static void handle_sbr_func(struct work_struct *w) { assert(w); }
static void handle_link_recover(struct work_struct *w) { assert(w); }
static void msm_pcie_drv_disable_pc(struct work_struct *w) { assert(w); }
static void msm_pcie_drv_enable_pc(struct work_struct *w) { assert(w); }
static irqreturn_t handle_global_irq(int irq,void *data) { assert(irq>0&&data);return 0; }
static irqreturn_t handle_aer_irq(int irq,void *data) { assert(irq>0&&data);return 0; }
static irqreturn_t handle_wake_irq(int irq,void *data) { assert(irq>0&&data);return 0; }
struct irq_owner { unsigned irq; void *owner; bool wake, enabled; };
static struct irq_owner irq_owners[16];
static int request_irq_api(struct device *d,unsigned irq,void *owner,bool wake)
{
    struct msm_pcie_dev_t *dev=owner;assert(irq>0);
    assert(dev->handle_wake_work.fn&&dev->handle_sbr_work.fn&&dev->aer_fifo.initialized&&dev->ws);
    observe();int ret=api_error(wake?"wake-request":"global-request",-1);if(ret)return ret;
    for(unsigned i=0;i<ARRAY_SIZE(irq_owners);i++)if(!irq_owners[i].irq) {
        irq_owners[i]=(struct irq_owner){irq,owner,wake,false};irq_live++;own(d,DR_IRQ,&irq_owners[i],NULL);
        if(immediate_irqs) {schedule_work(wake?&dev->handle_wake_work:&dev->handle_sbr_work);dev->aer_fifo.count++;}
        event(wake?'W':'G');return 0;
    }
    assert(0);return -ENOMEM;
}
static int devm_request_threaded_irq(struct device *d,unsigned irq,irqreturn_t (*a)(int,void *),irqreturn_t (*b)(int,void *),int flags,const char *name,void *owner)
{ assert(a&&b&&name&&flags==(IRQF_TRIGGER_RISING|IRQF_ONESHOT));return request_irq_api(d,irq,owner,false); }
static int devm_request_irq(struct device *d,unsigned irq,irqreturn_t (*fn)(int,void *),int flags,const char *name,void *owner)
{ assert(fn&&name&&flags==IRQF_TRIGGER_FALLING);return request_irq_api(d,irq,owner,true); }
static struct irq_owner *irq_owner(unsigned irq)
{ for(unsigned i=0;i<ARRAY_SIZE(irq_owners);i++)if(irq_owners[i].irq==irq)return &irq_owners[i];assert(!"unrequested IRQ touched");return NULL; }
static int enable_irq_wake(unsigned irq)
{ struct irq_owner *o=irq_owner(irq);assert(o->wake&&!o->enabled);int ret=api_error("wake-enable",-1);if(ret)return ret;o->enabled=true;wake_refs++;event('e');return 0; }
static int disable_irq_wake(unsigned irq)
{ struct irq_owner *o=irq_owner(irq);assert(o->enabled&&wake_refs);o->enabled=false;wake_refs--;event('d');return 0; }
static void disable_irq(unsigned irq) { assert(irq_owner(irq));event('D'); }
static void enable_irq(unsigned irq) { assert(irq_owner(irq));event('E'); }
static void free_irq_record(struct irq_owner *o)
{ assert(o&&o->irq&&!o->enabled&&irq_live);event(o->wake?'w':'g');o->irq=0;o->owner=NULL;irq_live--; }
static void devm_free_irq(struct device *d,unsigned irq,void *owner)
{
    struct irq_owner *o=irq_owner(irq);assert(o->owner==owner);bool found=false;
    for(unsigned i=0;i<d->count;i++)if(d->dr[i].active&&d->dr[i].kind==DR_IRQ&&d->dr[i].ptr==o){d->dr[i].active=false;found=true;break;}
    assert(found);free_irq_record(o);
}
static int devm_add_action_or_reset(struct device *d,void (*action)(void *),void *data)
{ int ret=api_error("cleanup-action",-1);if(ret){action(data);return ret;}own(d,DR_ACTION,data,action);return 0; }
static void devm_release_action(struct device *d,void (*action)(void *),void *data)
{
    for(unsigned i=d->count;i;i--)if(d->dr[i-1].active&&d->dr[i-1].kind==DR_ACTION&&d->dr[i-1].action==action&&d->dr[i-1].ptr==data){d->dr[i-1].active=false;action(data);return;}
    assert(!"unowned cleanup action");
}
struct dr_group { unsigned begin,end; bool closed; };
static void release_entry(struct dr_entry *e)
{
    if(!e->active)return;
    e->active=false;
    switch(e->kind) {
    case DR_MEM: if(e->ptr)kfree(e->ptr);else {assert(pins.refs>0);pins.refs--;} break;
    case DR_CLOCK: assert(((struct clk *)e->ptr)->refs>0);((struct clk *)e->ptr)->refs--;break;
    case DR_RAIL: assert(((struct regulator *)e->ptr)->refs>0);((struct regulator *)e->ptr)->refs--;break;
    case DR_ICC: assert(path_handle.refs>0);path_handle.refs--;break;
    case DR_IRQ: free_irq_record(e->ptr);break;
    case DR_ACTION: if(e->action)e->action(e->ptr);else {assert(((struct reset_control *)e->ptr)->refs>0);((struct reset_control *)e->ptr)->refs--;} break;
    case DR_GROUP: kfree(e->ptr);break;
    }
}
static void devres_release_all(struct device *d)
{ for(unsigned i=d->count;i;i--)release_entry(&d->dr[i-1]);d->count=0; }
static void *devres_open_group(struct device *d,void *id,int flags)
{ assert(!id&&!flags);group_opens++;if(fail_group)return NULL;struct dr_group *g=allocate(sizeof(*g),true);g->begin=d->count;own(d,DR_GROUP,g,NULL);return g; }
static void devres_close_group(struct device *d,void *id)
{ struct dr_group *g=id;assert(g&&!g->closed);g->end=d->count;g->closed=true;group_closes++; }
static int devres_release_group(struct device *d,void *id)
{
    struct dr_group *g=id;assert(g);unsigned begin=g->begin,end=g->closed?g->end:d->count;assert(end>begin);group_releases++;
    for(unsigned i=end;i>begin;i--)release_entry(&d->dr[i-1]);
    return 0;
}
static void resource_list_free(struct list_head *head);
static void host_bridge_free(void *ptr)
{ struct pci_host_bridge *b=ptr;assert(!b->bus);resource_list_free(&b->windows);resource_list_free(&b->dma_ranges);bridge_frees++;event('F');kfree(b); }
static void pci_free_host_bridge(struct pci_host_bridge *b) { host_bridge_free(b); }
static struct pci_host_bridge *pci_alloc_host_bridge(size_t size)
{
    assert(size==sizeof(struct msm_pcie_dev_t));host_alloc_calls++;legacy_alloc_calls++;if(fail_bridge)return NULL;
    struct pci_host_bridge *b=allocate(sizeof(*b),false);b->native_aer=true;INIT_LIST_HEAD(&b->windows);INIT_LIST_HEAD(&b->dma_ranges);return b;
}
static struct pci_host_bridge *devm_pci_alloc_host_bridge(struct device *d,size_t size)
{
    generic_alloc_calls++;struct pci_host_bridge *b=pci_alloc_host_bridge(size);legacy_alloc_calls--;if(!b)return NULL;
    b->dev.parent=d;own(d,DR_ACTION,b,host_bridge_free);
    assert(devm_kzalloc(d,64,GFP_KERNEL));if(fail_bridge_windows)return NULL;
    assert(devm_kzalloc(d,64,GFP_KERNEL));return b;
}
static int pci_host_probe(struct pci_host_bridge *b)
{
    struct msm_pcie_dev_t *d=b->sysdata;assert(d&&!d->enumerated&&!d->dev&&d->driver_probed&&d->bridge==b&&b->ops==&msm_pcie_ops);host_calls++;
    if(host_error) {
        if(host_failure_orphan_windows) {
            struct list_head resources;INIT_LIST_HEAD(&resources);
            while(!list_empty(&b->windows)) {struct list_head *node=b->windows.next;list_del(node);list_add_tail(node,&resources);}
        }
        if(host_failure_dangling){struct pci_bus *dangling=malloc(sizeof(*dangling));assert(dangling);b->bus=dangling;free(dangling);}return host_error;
    }
    if(host_missing_bus)return 0;
    b->bus=allocate(sizeof(*b->bus),false);b->bus->sysdata=d;b->bus->live=true;
    for(unsigned i=0;i<4;i++)pci_devices[i]=(struct pci_dev){.bus=b->bus,.vendor=0x17cb,.device=0x0101,.devfn=i,.type=i?PCI_EXP_TYPE_ENDPOINT:PCI_EXP_TYPE_ROOT_PORT,.aer_stats=&stats};
    if(root_mismatch==1)pci_devices[0].vendor++;
    if(root_mismatch==2)pci_devices[0].type=PCI_EXP_TYPE_ENDPOINT;
    if(root_mismatch==3){foreign_bus.sysdata=&msm_pcie_dev[1];pci_devices[0].bus=&foreign_bus;}
    if(root_mismatch==4)b->bus->sysdata=&msm_pcie_dev[1];
    if(root_mismatch==5)pci_devices[2].type=PCI_EXP_TYPE_UPSTREAM;
    return 0;
}
static struct pci_dev *pci_get_slot(struct pci_bus *bus,unsigned slot)
{ assert(bus&&bus->live&&slot==0);if(missing_root)return NULL;pci_devices[0].refs++;return &pci_devices[0]; }
static void pci_dev_put(struct pci_dev *p) { if(!p)return;assert(p->refs>0);p->refs--;root_puts++; }
static int pci_pcie_type(struct pci_dev *p) { return p->type; }
static int pci_enable_device(struct pci_dev *p) { assert(p);return enable_upstream_error; }
static void pci_set_master(struct pci_dev *p) { assert(p); }
static int msm_pcie_enable_pcie_error_reporting(struct pci_dev *p) { assert(p);return 0; }
static void pci_walk_bus(struct pci_bus *bus,int (*callback)(struct pci_dev *,void *),void *data)
{ assert(bus&&bus->live);for(unsigned i=0;i<4;i++)if(callback(&pci_devices[i],data))break; }
static void msm_pcie_check_l1ss_support_all(struct msm_pcie_dev_t *d) { assert(d->dev&&!d->enumerated); }
static void msm_pcie_config_link_pm(struct msm_pcie_dev_t *d,bool enable) { assert(enable&&d->dev&&!d->enumerated);link_pm_calls++; }
static int pci_save_state(struct pci_dev *p) { assert(p&&p->refs);return save_error; }
static struct pci_saved_state *pci_store_saved_state(struct pci_dev *p)
{ assert(p&&p->refs);return fail_saved_state?NULL:allocate(sizeof(struct pci_saved_state),false); }
static void dev_pm_syscore_device(struct device *d,bool on) { assert(d&&on); }
static void pci_lock_rescan_remove(void) { event('L'); }
static void pci_unlock_rescan_remove(void) { event('U'); }
static void pci_stop_root_bus(struct pci_bus *bus)
{
    assert(bus&&bus->live&&!bus->stopped);
    if(reenter_root_remove){struct msm_pcie_dev_t *d=bus->sysdata;assert(msm_pcie_enumerate(d->rc_idx)==-EPROBE_DEFER);remove_reentries++;}
    bus->stopped=true;root_stops++;event('t');
}
static void pci_remove_root_bus(struct pci_bus *bus)
{ assert(bus&&bus->live&&bus->stopped);root_removes++;for(unsigned i=0;i<MAX_RC_NUM;i++)if(msm_pcie_dev[i].bridge&&msm_pcie_dev[i].bridge->bus==bus)msm_pcie_dev[i].bridge->bus=NULL;kfree(bus);event('r'); }
static u32 readl_relaxed(void *ptr) { assert(ptr);return *(u32 *)ptr; }
static void msm_pcie_write_mask(void *ptr,u32 clear,u32 set) { assert(ptr);(void)clear;(void)set; }
static void msm_pcie_write_reg(void *ptr,u32 offset,u32 value) { assert(ptr);(void)offset;(void)value; }
static void msm_pcie_write_reg_field(void *ptr,u32 offset,u32 mask,u32 value) { assert(ptr);(void)offset;(void)mask;(void)value; }
static void msm_pcie_config_perst(struct msm_pcie_dev_t *d,bool asserted) { assert(d&&asserted); }
static void msm_pcie_clk_deinit(struct msm_pcie_dev_t *d) { assert(d); }
static void msm_pcie_pipe_clk_deinit(struct msm_pcie_dev_t *d) { assert(d); }
static int msm_pcie_gdsc_deinit(struct msm_pcie_dev_t *d) { assert(d);return 0; }
static void msm_pcie_vreg_deinit(struct msm_pcie_dev_t *d) { assert(d); }
static int msm_pcie_cesta_map_apply(struct msm_pcie_dev_t *d,int state) { assert(d&&state==D3COLD_STATE);return 0; }
static struct irq_domain *dev_get_msi_domain(struct device *d) { assert(d);return d->msi_domain; }
static void msm_msi_config_access(struct irq_domain *domain,bool allow)
{ assert(domain&&domain->parent&&domain->parent->host_data&&!allow);msi_access_calls++; }
static int msm_msi_init(struct device *d) { assert(d);msi_calls++;return api_error("msi",-1); }
static int msm_pcie_enable(struct msm_pcie_dev_t *d)
{ assert(d->driver_probed&&d->gpio_initialized&&d->global_irq_requested&&!d->enumerated);power_enables++;if(enable_error)return enable_error;d->power_on=true;d->link_status=MSM_PCIE_LINK_ENABLED;return 0; }
static void msm_pcie_rumi_init(struct msm_pcie_dev_t *d) { assert(d); }
static void msm_pcie_sysfs_init(struct msm_pcie_dev_t *d) { assert(d&&!d->driver_probed&&d->gpio_initialized&&d->global_irq_requested); }
static void msm_pcie_sysfs_exit(struct msm_pcie_dev_t *d) { assert(d&&!d->driver_probed); }
static bool msm_pcie_notify_client(struct msm_pcie_dev_t *d,int event_id)
{ assert(d&&event_id==MSM_PCIE_EVENT_DRV_CONNECT);notification_calls++;return client_notified; }
static void *qcom_register_early_ssr_notifier(const char *name,struct notifier_block *nb)
{ assert(name&&nb);notifier_calls++;return &stats; }
static int register_rpmsg_driver(struct rpmsg_driver *driver)
{ assert(driver==&msm_pcie_drv_rpmsg_driver&&!registration_refs);register_calls++;int ret=api_error("rpmsg-register",-1);if(ret)return ret;registration_refs++;return 0; }
static void unregister_rpmsg_driver(struct rpmsg_driver *driver)
{ assert(driver==&msm_pcie_drv_rpmsg_driver&&registration_refs==1);unregister_calls++;registration_refs--;pcie_drv.rpdev=NULL;pcie_drv.notifier=NULL; }
static int msm_pcie_cesta_get_sm_seq(struct msm_pcie_dev_t *d) { assert(d);return 0; }
static void msm_pcie_cesta_load_sm_seq(struct msm_pcie_dev_t *d) { assert(d); }
static struct device *crm_get_device(const char *name) { assert(!strcmp(name,"pcie_crm"));int ret=api_error("crm",-1);return ret?ERR_PTR(ret):&domains[0]; }
static void msm_pcie_cesta_map_save(u32 gen) { (void)gen; }
static void msm_pcie_drv_cesta_connect_worker(struct work_struct *w) { assert(w); }
'''

CASES = r'''
static struct property *property(struct device_node *node,const char *name)
{
    struct property *p=find_property(node,name);if(p)return p;
    assert(node->count<ARRAY_SIZE(node->props));p=&node->props[node->count++];p->name=name;return p;
}
static void words(struct device_node *n,const char *name,const u32 *values,unsigned count)
{ struct property *p=property(n,name);p->length=count*sizeof(u32);for(unsigned i=0;i<count;i++)p->value[i]=htonl(values[i]); }
static void number(struct device_node *n,const char *name,u32 v) { words(n,name,&v,1); }
static void strings(struct device_node *n,const char *name,const char **values,unsigned count)
{ struct property *p=property(n,name);p->length=0;for(unsigned i=0;i<count;i++){size_t len=strlen(values[i])+1;assert(p->length+len<=sizeof(p->value));memcpy((char *)p->value+p->length,values[i],len);p->length+=len;} }
static void absent(struct device_node *n,const char *name)
{ for(unsigned i=0;i<n->count;i++)if(!strcmp(n->props[i].name,name)){n->props[i]=n->props[--n->count];return;} }
static void fixture(struct device_node *n,struct platform_device *p,u32 rc)
{
    *n=(struct device_node){0};*p=(struct platform_device){.dev={.of_node=n},.name="pcie-probe"};
    number(n,"cell-index",rc);number(n,"qcom,boot-option",MSM_PCIE_NO_PROBE_ENUMERATION);
    property(n,"msi-map");property(n,"qcom,config-recovery");
    property(n,"perst-gpio")->gpio=94;property(n,"wake-gpio")->gpio=96;
    const char *pin_names[]={"default","sleep"};strings(n,"pinctrl-names",pin_names,2);number(n,"pinctrl-0",1);number(n,"pinctrl-1",2);
    const char *irq_names[]={"int_global_int","int_a","int_b","int_c","int_d"};strings(n,"interrupt-names",irq_names,5);
    for(unsigned i=0;i<MSM_PCIE_MAX_IRQ;i++)p->irqs[i]=200+i+rc*10;
    for(unsigned i=0;i<MSM_PCIE_MAX_RES;i++)p->mem[i]=(struct resource){.name=msm_pcie_res_info[i].name,.start=i+1,.end=i+4096,.present=i<=MSM_PCIE_RES_CONF};
    const char *clock_names[]={"pcie_0_pipe_clk","pcie_0_ref_clk_src","pcie_0_aux_clk","pcie_0_cfg_ahb_clk",
        "pcie_0_mstr_axi_clk","pcie_0_slv_axi_clk","pcie_0_ldo","pcie_0_slv_q2a_axi_clk",
        "pcie_phy_refgen_clk","pcie_ddrss_sf_tbu_clk","pcie_aggre_noc_0_axi_clk",
        "pcie_aggre_noc_1_axi_clk","pcie_pipe_clk_mux","pcie_pipe_clk_ext_src"};
    strings(n,"clock-names",clock_names,14);u32 phandles[28]={0};words(n,"clocks",phandles,28);
    u32 freq[15]={0};freq[2]=19200000;freq[10]=100000000;words(n,"max-clock-frequency-hz",freq,15);
    property(n,"gdsc-vdd-supply");property(n,"vreg-1p8-supply");property(n,"vreg-0p9-supply");property(n,"vreg-cx-supply");property(n,"vreg-mx-supply");
    u32 voltage[]={1800000,1800000,18000};words(n,"qcom,vreg-1p8-voltage-level",voltage,3);
    const char *reset_names[]={"pcie_0_core_reset","pcie_0_phy_reset"};strings(n,"reset-names",reset_names,2);
    u32 sequence[]={0,1,0};words(n,"qcom,phy-sequence",sequence,3);
    u32 bw[]={64,64,19200000};words(n,"qcom,bw-scale",bw,3);
    u32 iommu[]={0,1,0x1c00,1,0x100,1,0x1c01,1};words(n,"iommu-map",iommu,8);
    u32 debug[]={0,4,8};words(n,"qcom,parf-debug-reg",debug,3);words(n,"qcom,dbi-debug-reg",debug,3);words(n,"qcom,phy-debug-reg",debug,3);
}
static void initialize(void)
{
    mutex_init(&pcie_drv.drv_lock);mutex_init(&pcie_drv.rpmsg_lock);
    INIT_WORK(&pcie_drv.drv_connect,msm_pcie_drv_connect_worker);
    pcie_drv.msm_pcie_dev=msm_pcie_dev;
    for(unsigned i=0;i<MAX_RC_NUM;i++) {
        struct msm_pcie_dev_t *d=&msm_pcie_dev[i];d->rc_idx=i;d->cfg_access=true;
        mutex_init(&d->enumerate_lock);mutex_init(&d->setup_lock);mutex_init(&d->recovery_lock);mutex_init(&d->drv_pc_lock);
        INIT_WORK(&d->drv_disable_pc_work,msm_pcie_drv_disable_pc);INIT_WORK(&d->drv_enable_pc_work,msm_pcie_drv_enable_pc);
        INIT_LIST_HEAD(&d->enum_ep_list);INIT_LIST_HEAD(&d->susp_ep_list);INIT_LIST_HEAD(&d->event_reg_list);
    }
}
static unsigned active_devres(struct device *d) { unsigned count=0;for(unsigned i=0;i<d->count;i++)count+=d->dr[i].active;return count; }
static void no_refs(void)
{
    for(unsigned i=0;i<ARRAY_SIZE(clocks);i++)assert(!clocks[i].refs);
    for(unsigned i=0;i<ARRAY_SIZE(rails);i++)assert(!rails[i].refs);
    for(unsigned i=0;i<ARRAY_SIZE(resets);i++)assert(!resets[i].refs);
    assert(!path_handle.refs&&!pins.refs&&!domains[0].refs&&!domains[1].refs);
    assert(!raw_live&&!managed_live&&!ipc_live&&!ws_live&&!irq_live&&!wake_refs&&!gpio_live&&!pending_works&&!registration_refs);
}
static void failed_probe_is_clean(struct platform_device *p)
{
    struct msm_pcie_dev_t *d=&msm_pcie_dev[0];
    assert(!d->driver_probed&&!d->enumerated&&!d->pdev&&!p->dev.drvdata&&!pcie_drv.rc_num);
    assert(!d->parf&&!d->phy&&!d->dm_core&&!d->conf&&!d->clk&&!d->pipe_clk&&!d->icc_path);
    assert(!d->num_clk&&!d->num_pipe_clk&&!d->vreg_n&&!d->wake_n);
    assert(!d->cx_vreg&&!d->mx_vreg&&!d->gdsc_core&&!d->gdsc_pd_core&&!d->gdsc_pd_phy);
    assert(!d->parf_debug_reg&&!d->dbi_debug_reg&&!d->phy_debug_reg&&!d->parf_debug_reg_len&&!d->phy_debug_reg_len&&!d->dbi_debug_reg_len);
    assert(!d->ws&&!d->irq_work_initialized&&!d->global_irq_requested&&!d->wake_irq_requested&&!d->wake_irq_enabled&&!d->gpio_initialized);
    assert(!d->drv_info&&!d->drv_name&&!d->drv_supported&&!d->sw_drv_registered&&!d->lpi_enable&&!d->config_recovery);
    assert(!ipc_live&&!ws_live&&!irq_live&&!wake_refs&&!gpio_live&&!pending_works);
    assert(list_empty(&d->enum_ep_list)&&list_empty(&d->susp_ep_list));
    assert(d->enumerate_lock.initialized&&d->setup_lock.initialized&&!d->enumerate_lock.held);
    devres_release_all(&p->dev);no_refs();
}
static void successful_probe(struct platform_device *p)
{
    assert(!msm_pcie_probe(p));struct msm_pcie_dev_t *d=p->dev.drvdata;
    assert(d&&d->driver_probed&&pcie_drv.rc_num==1&&d->gpio_initialized&&d->global_irq_requested);
    assert(!d->wake_n || (d->wake_irq_requested && d->wake_irq_enabled));
    assert(!d->enumerated&&!host_calls&&!msi_calls);
}
static void finish(struct platform_device *p)
{ assert(!msm_pcie_remove(p));assert(!msm_pcie_remove(p));devres_release_all(&p->dev);assert(!pcie_drv.rc_num);no_refs(); }
static void repeat_fault(struct platform_device *p,const char *name,int error,int index)
{
    fault=name;fault_errno=error;fault_index=index;observe_probe=true;immediate_irqs=true;observed_dev=&msm_pcie_dev[0];
    struct i2c_client client={.sentinel=0x66176};msm_pcie_dev[0].i2c_ctrl.client=&client;
    for(unsigned attempt=0;attempt<3;attempt++) {
        assert(msm_pcie_probe(p)==error);failed_probe_is_clean(p);
        assert(msm_pcie_dev[0].i2c_ctrl.client==&client&&client.sentinel==0x66176);
    }
    fault=NULL;immediate_irqs=false;successful_probe(p);assert(not_ready_observations&&ready_writes==1);finish(p);
}
static void enum_clean(struct msm_pcie_dev_t *d,unsigned before)
{
    assert(d->driver_probed&&!d->enumerated&&!d->bridge&&!d->dev&&!d->default_state&&!d->saved_state);
    assert(!d->root_bus_scanned&&!d->enumeration_group&&!d->power_on&&!d->aer_stats);
    assert(list_empty(&d->enum_ep_list)&&list_empty(&d->susp_ep_list));
    assert(active_devres(&d->pdev->dev)==before&&d->global_irq_requested&&d->wake_irq_requested);
    for(unsigned i=0;i<4;i++)assert(!pci_devices[i].refs);
}
int main(int argc,char **argv)
{
    assert(argc==2);const char *test=argv[1];initialize();
    static struct device_node node;struct platform_device p;fixture(&node,&p,0);struct msm_pcie_dev_t *d=&msm_pcie_dev[0];int n;
    if(!strcmp(test,"probe-index-max")) {number(&node,"cell-index",MAX_RC_NUM);assert(msm_pcie_probe(&p)==-EINVAL&&!pcie_drv.rc_num&&!ipc_live);}
    else if(!strcmp(test,"probe-index-u32-max")) {number(&node,"cell-index",UINT32_MAX);assert(msm_pcie_probe(&p)==-EINVAL&&!pcie_drv.rc_num&&!ipc_live);}
    else if(!strcmp(test,"probe-index-high-bit")) {number(&node,"cell-index",0x80000000);assert(msm_pcie_probe(&p)==-EINVAL&&!pcie_drv.rc_num&&!ipc_live);}
    else if(!strcmp(test,"probe-index-missing")) {absent(&node,"cell-index");assert(msm_pcie_probe(&p)==-EINVAL&&!ipc_live);}
    else if(!strcmp(test,"probe-index-malformed")) {property(&node,"cell-index")->length=1;assert(msm_pcie_probe(&p)==-EOVERFLOW&&!ipc_live);}
    else if(!strcmp(test,"enumerate-bounds")) {unsigned before=lock_calls;assert(msm_pcie_enumerate(MAX_RC_NUM)==-EINVAL&&msm_pcie_enumerate(UINT32_MAX)==-EINVAL&&msm_pcie_enumerate(0x80000000)==-EINVAL&&lock_calls==before);}
    else if(!strcmp(test,"not-ready")) {assert(msm_pcie_enumerate(0)==-EPROBE_DEFER&&!host_calls&&!power_enables&&!d->pdev);}
    else if(!strcmp(test,"probe-cycle")) {successful_probe(&p);assert(d->lpi_enable);finish(&p);successful_probe(&p);finish(&p);}
    else if(!strcmp(test,"probe-duplicate")) {successful_probe(&p);unsigned raw=raw_live;assert(msm_pcie_probe(&p)==-EBUSY&&pcie_drv.rc_num==1&&raw_live==raw);finish(&p);}
    else if(!strcmp(test,"probe-icc-defer"))repeat_fault(&p,"icc",-EPROBE_DEFER,-1);
    else if(!strcmp(test,"probe-clock-defer"))repeat_fault(&p,"clock",-EPROBE_DEFER,5);
    else if(!strcmp(test,"probe-regulator-defer"))repeat_fault(&p,"regulator",-EPROBE_DEFER,4);
    else if(!strcmp(test,"probe-reset-defer"))repeat_fault(&p,"reset",-EPROBE_DEFER,1);
    else if(!strcmp(test,"probe-wake-gpio-defer"))repeat_fault(&p,"wake-gpio",-EPROBE_DEFER,-1);
    else if(!strcmp(test,"probe-pinctrl-defer"))repeat_fault(&p,"pinctrl",-EPROBE_DEFER,-1);
    else if(!strcmp(test,"probe-default-state-defer"))repeat_fault(&p,"pin-state",-EPROBE_DEFER,0);
    else if(!strcmp(test,"probe-sleep-state-error"))repeat_fault(&p,"pin-state",-EIO,1);
    else if(!strcmp(test,"probe-gpio-request-error"))repeat_fault(&p,"gpio-request",-EBUSY,96);
    else if(!strcmp(test,"probe-gpio-direction-error"))repeat_fault(&p,"gpio-direction",-EIO,96);
    else if(!strcmp(test,"probe-wakeup-source-error"))repeat_fault(&p,"wakeup-source",-ENOMEM,-1);
    else if(!strcmp(test,"probe-global-request-error"))repeat_fault(&p,"global-request",-EBUSY,-1);
    else if(!strcmp(test,"probe-wake-request-error"))repeat_fault(&p,"wake-request",-EINVAL,-1);
    else if(!strcmp(test,"probe-wake-enable-error"))repeat_fault(&p,"wake-enable",-ENXIO,-1);
    else if(!strcmp(test,"probe-cleanup-action-error"))repeat_fault(&p,"cleanup-action",-ENOMEM,-1);
    else if(!strcmp(test,"probe-gpio-to-irq-defer"))repeat_fault(&p,"gpio-to-irq",-EPROBE_DEFER,-1);
    else if(!strcmp(test,"probe-rpmsg-register-error")) {property(&node,"qcom,drv-supported");repeat_fault(&p,"rpmsg-register",-EPROBE_DEFER,-1);}
    else if(!strcmp(test,"probe-drv-allocation-error")) {property(&node,"qcom,drv-supported");repeat_fault(&p,"drv-alloc",-ENOMEM,-1);}
    else if(sscanf(test,"probe-debug-read-%d",&n)==1) {const char *names[]={"qcom,parf-debug-reg","qcom,dbi-debug-reg","qcom,phy-debug-reg"};assert(n>=0&&n<3);repeat_fault(&p,names[n],-EINVAL,1);}
    else if(sscanf(test,"probe-debug-alloc-%d",&n)==1) {const char *names[]={"qcom,parf-debug-reg","qcom,dbi-debug-reg","qcom,phy-debug-reg"};assert(n>=0&&n<3);repeat_fault(&p,names[n],-ENOMEM,0);}
    else if(sscanf(test,"probe-mmio-missing-%d",&n)==1) {assert(n>=0&&n<6);p.mem[n].present=false;for(unsigned i=0;i<3;i++){assert(msm_pcie_probe(&p)==-ENODEV);failed_probe_is_clean(&p);}p.mem[n].present=true;successful_probe(&p);finish(&p);}
    else if(sscanf(test,"probe-mmio-map-%d",&n)==1) {assert(n>=0&&n<6);repeat_fault(&p,"ioremap",-ENOMEM,n);}
    else if(!strcmp(test,"global-irq-required")) {p.irqs[MSM_PCIE_INT_GLOBAL_INT]=-ENXIO;assert(msm_pcie_probe(&p)==-ENXIO);failed_probe_is_clean(&p);}
    else if(!strcmp(test,"global-irq-zero")) {p.irqs[MSM_PCIE_INT_GLOBAL_INT]=0;assert(msm_pcie_probe(&p)==-EINVAL);failed_probe_is_clean(&p);}
    else if(!strcmp(test,"legacy-mmio-invalid-size")) {p.mem[MSM_PCIE_RES_DM_CORE].end=0;assert(msm_pcie_probe(&p)==-EINVAL);failed_probe_is_clean(&p);}
    else if(!strcmp(test,"optional-irq-declared-error"))repeat_fault(&p,"irq-lookup",-EINVAL,MSM_PCIE_INT_B);
    else if(!strcmp(test,"optional-irq-declared-defer"))repeat_fault(&p,"irq-lookup",-EPROBE_DEFER,MSM_PCIE_INT_C);
    else if(!strcmp(test,"optional-irq-absent")) {const char *names[]={"int_global_int"};strings(&node,"interrupt-names",names,1);p.irqs[MSM_PCIE_INT_A]=-ENXIO;successful_probe(&p);assert(!d->irq[MSM_PCIE_INT_A].num);finish(&p);}
    else if(!strcmp(test,"irq-names-malformed")) {property(&node,"interrupt-names")->length=1;((char *)property(&node,"interrupt-names")->value)[0]='x';assert(msm_pcie_probe(&p)==-EILSEQ);failed_probe_is_clean(&p);}
    else if(!strcmp(test,"wake-gpio-zero")) {property(&node,"wake-gpio")->gpio=0;successful_probe(&p);assert(d->wake_n==100&&gpio_to_irq_calls==1);finish(&p);}
    else if(!strcmp(test,"wake-absent-no-irq")) {absent(&node,"wake-gpio");successful_probe(&p);assert(!d->wake_n&&!d->wake_irq_requested&&!gpio_to_irq_calls);finish(&p);}
    else if(!strcmp(test,"wake-irq-zero")) {property(&node,"wake-gpio")->gpio=0;gpio_irq_zero=true;assert(msm_pcie_probe(&p)==-EINVAL);failed_probe_is_clean(&p);}
    else if(!strcmp(test,"wake-declared-malformed"))repeat_fault(&p,"wake-gpio",-EOVERFLOW,-1);
    else if(!strcmp(test,"pinctrl-absent")) {absent(&node,"pinctrl-names");absent(&node,"pinctrl-0");absent(&node,"pinctrl-1");successful_probe(&p);assert(!d->use_pinctrl&&!d->pinctrl);finish(&p);}
    else if(!strcmp(test,"retry-pinctrl-and-lpi-absent")) {assert(!msm_pcie_probe(&p));finish(&p);absent(&node,"pinctrl-names");absent(&node,"pinctrl-0");absent(&node,"pinctrl-1");absent(&node,"msi-map");successful_probe(&p);assert(!d->use_pinctrl&&!d->lpi_enable&&!d->drv_supported);finish(&p);}
    else if(!strcmp(test,"ipc-partial-cleanup")) {fault="ipc";fault_index=1;fault_errno=-ENOMEM;successful_probe(&p);assert(ipc_live==1);finish(&p);}
    else if(!strcmp(test,"ipc-create-destroy-idempotent")) {
        msm_pcie_create_ipc_logs(0);assert(ipc_live==3);msm_pcie_create_ipc_logs(0);assert(ipc_live==3);
        msm_pcie_create_ipc_logs(UINT32_MAX);assert(ipc_live==3);
        msm_pcie_destroy_ipc_logs(0);msm_pcie_destroy_ipc_logs(0);msm_pcie_destroy_ipc_logs(UINT32_MAX);assert(!ipc_live);
    }
    else if(!strcmp(test,"irq-immediate-and-remove-order")) {immediate_irqs=true;successful_probe(&p);assert(pending_works==2);finish(&p);assert(strstr(events,"dwg")&&strchr(events,'g')<strchr(events,'u'));}
    else if(!strcmp(test,"irq-sbr-without-wake-gpio")) {absent(&node,"wake-gpio");immediate_irqs=true;successful_probe(&p);assert(pending_works==1&&d->handle_sbr_work.fn);finish(&p);}
    else if(!strcmp(test,"genpd-single-virtual")) {d->pdev=&p;domains[0].refs=1;d->gdsc_pd_core=&domains[0];msm_pcie_release_genpd(d);msm_pcie_release_genpd(d);assert(!domains[0].refs&&!p.dev.runtime_enabled&&!d->gdsc_pd_core);d->pdev=NULL;}
    else if(!strcmp(test,"genpd-single-platform")) {d->pdev=&p;p.dev.runtime_enabled=true;d->gdsc_pd_phy=&p.dev;msm_pcie_release_genpd(d);msm_pcie_release_genpd(d);assert(!p.dev.runtime_enabled&&!d->gdsc_pd_phy);d->pdev=NULL;}
    else if(!strcmp(test,"genpd-error-pointer")) {d->pdev=&p;d->gdsc_pd_core=ERR_PTR(-EPROBE_DEFER);d->gdsc_pd_phy=ERR_PTR(-EIO);msm_pcie_release_genpd(d);assert(!d->gdsc_pd_core&&!d->gdsc_pd_phy);d->pdev=NULL;}
    else if(!strcmp(test,"genpd-second-defer-repeat")) {absent(&node,"max-clock-frequency-hz");absent(&node,"gdsc-vdd-supply");property(&node,"vreg-1p2-supply");property(&node,"power-domains");const char *names[]={"pcie_pipe_clk","pcie_ref_clk_src"};strings(&node,"clock-names",names,2);u32 vals[]={0,0};words(&node,"qcom,pcie-clock-frequency",vals,2);words(&node,"clock-suppressible",vals,2);repeat_fault(&p,"domain",-EPROBE_DEFER,1);}
    else if(!strcmp(test,"boot-enumeration-error-is-host-success")) {number(&node,"qcom,boot-option",0);host_error=-EIO;host_failure_dangling=true;assert(!msm_pcie_probe(&p));assert(d->driver_probed&&!d->enumerated&&!d->bridge&&!d->power_on&&pcie_drv.rc_num==1&&host_calls==1&&!root_removes);finish(&p);}
    else if(!strcmp(test,"enum-host-failure")) {successful_probe(&p);unsigned before=active_devres(&p.dev);host_error=-EIO;host_failure_dangling=true;for(unsigned i=0;i<3;i++){assert(msm_pcie_enumerate(0)==-EIO);enum_clean(d,before);assert(!root_stops&&!root_removes);}host_error=0;assert(!msm_pcie_enumerate(0)&&d->enumerated);finish(&p);}
    else if(!strcmp(test,"enum-rollback-remove-callback-deferred")) {
        successful_probe(&p);unsigned before=active_devres(&p.dev);reenter_root_remove=true;missing_root=1;
        assert(msm_pcie_enumerate(0)==-ENODEV&&remove_reentries==1);enum_clean(d,before);
        missing_root=0;assert(!msm_pcie_enumerate(0)&&d->driver_probed&&d->enumerated);finish(&p);assert(remove_reentries==2);
    }
    else if(!strcmp(test,"enum-bridge-alloc-failure")) {successful_probe(&p);unsigned before=active_devres(&p.dev);fail_bridge=true;assert(msm_pcie_enumerate(0)==-ENOMEM);enum_clean(d,before);assert(!host_calls);finish(&p);}
    else if(!strcmp(test,"enum-partial-windows-failure")) {successful_probe(&p);unsigned before=active_devres(&p.dev);fail_bridge_windows=true;assert(msm_pcie_enumerate(0)==-ENOMEM);enum_clean(d,before);assert(bridge_frees==1&&!host_calls);finish(&p);}
    else if(!strcmp(test,"enum-group-failure")) {successful_probe(&p);unsigned before=active_devres(&p.dev);fail_group=true;assert(msm_pcie_enumerate(0)==-ENOMEM);enum_clean(d,before);assert(!host_alloc_calls);finish(&p);}
    else if(!strcmp(test,"enum-enable-error-no-host-ready")) {successful_probe(&p);unsigned before=active_devres(&p.dev);enable_error=-ETIMEDOUT;assert(msm_pcie_enumerate(0)==-ETIMEDOUT);enum_clean(d,before);assert(!host_calls&&!host_alloc_calls&&!group_opens);finish(&p);}
    else if(!strcmp(test,"enum-root-missing")) {successful_probe(&p);unsigned before=active_devres(&p.dev);missing_root=1;assert(msm_pcie_enumerate(0)==-ENODEV);enum_clean(d,before);assert(root_removes==1&&!root_puts);finish(&p);}
    else if(!strcmp(test,"enum-host-no-bus")) {successful_probe(&p);unsigned before=active_devres(&p.dev);host_missing_bus=1;assert(msm_pcie_enumerate(0)==-ENODEV);enum_clean(d,before);assert(!root_removes);finish(&p);}
    else if(sscanf(test,"enum-root-mismatch-%d",&n)==1) {assert(n>=1&&n<=4);successful_probe(&p);unsigned before=active_devres(&p.dev);root_mismatch=n;assert(msm_pcie_enumerate(0)==-ENODEV);enum_clean(d,before);assert(root_removes==1&&root_puts==1);finish(&p);}
    else if(!strcmp(test,"enum-partial-device-info-error")) {successful_probe(&p);unsigned before=active_devres(&p.dev);root_mismatch=5;enable_upstream_error=-EIO;assert(msm_pcie_enumerate(0)==-EIO);enum_clean(d,before);assert(root_removes==1&&root_puts==1);finish(&p);}
    else if(!strcmp(test,"enum-device-info-allocation-error")) {successful_probe(&p);unsigned before=active_devres(&p.dev);fault="device-info";fault_errno=-ENOMEM;fault_index=(int)raw_live+3;assert(msm_pcie_enumerate(0)==-ENOMEM);enum_clean(d,before);fault=NULL;finish(&p);}
    else if(!strcmp(test,"enum-save-error")) {successful_probe(&p);unsigned before=active_devres(&p.dev);save_error=-ENOMEM;assert(msm_pcie_enumerate(0)==-ENOMEM);enum_clean(d,before);assert(root_removes==1);finish(&p);}
    else if(!strcmp(test,"enum-store-error")) {successful_probe(&p);unsigned before=active_devres(&p.dev);fail_saved_state=true;assert(msm_pcie_enumerate(0)==-ENOMEM);enum_clean(d,before);assert(root_removes==1);finish(&p);}
    else if(!strcmp(test,"enum-success-remove")) {successful_probe(&p);assert(!msm_pcie_enumerate(0)&&d->enumerated&&d->dev&&d->dev->refs==1&&d->default_state&&d->root_bus_scanned);unsigned calls=host_calls;assert(!msm_pcie_enumerate(0)&&host_calls==calls);finish(&p);assert(root_removes==1&&root_puts==1&&group_closes==1);assert(msm_pcie_enumerate(0)==-EPROBE_DEFER);}
    else if(!strcmp(test,"enum-legacy-msi-failed-no-repeat")) {absent(&node,"msi-map");successful_probe(&p);unsigned before=active_devres(&p.dev);fault="msi";fault_errno=-EPROBE_DEFER;assert(msm_pcie_enumerate(0)==-EPROBE_DEFER);enum_clean(d,before);fault=NULL;assert(msm_pcie_enumerate(0)==-EPROBE_DEFER&&msi_calls==1&&!host_calls&&!msi_access_calls);finish(&p);}
    else if(!strcmp(test,"enum-legacy-msi-init-once")) {absent(&node,"msi-map");successful_probe(&p);host_error=-EIO;assert(msm_pcie_enumerate(0)==-EIO&&!d->dev&&!msi_access_calls);assert(msm_pcie_enumerate(0)==-EIO&&msi_calls==1);finish(&p);}
    else if(!strcmp(test,"disable-legacy-msi-null-domains")) {
        successful_probe(&p);d->lpi_enable=false;d->power_on=true;msm_pcie_disable(d);assert(!msi_access_calls&&!d->power_on);
        struct pci_dev root={0};struct irq_domain inner={0},outer={.parent=&inner};d->dev=&root;
        d->power_on=true;msm_pcie_disable(d);assert(!msi_access_calls);
        root.dev.msi_domain=&outer;d->power_on=true;msm_pcie_disable(d);assert(!msi_access_calls);
        inner.host_data=&stats;d->power_on=true;msm_pcie_disable(d);assert(msi_access_calls==1);
        d->dev=NULL;d->lpi_enable=true;finish(&p);
    }
    else if(!strcmp(test,"drv-boolean-capability-only")) {property(&node,"qcom,drv-supported");successful_probe(&p);assert(d->drv_supported&&d->drv_info&&!strcmp(d->drv_name,"lpass")&&!d->drv_info->ep_connected&&!pcie_drv.rpdev);assert(d->drv_info->drv_enable.hdr.dev_id==0&&d->drv_info->drv_enable.pkt.dword[0]==MSM_PCIE_DRV_CMD_ENABLE&&d->drv_info->drv_enable_l1ss_sleep.pkt.dword[2]==100);msm_pcie_drv_connect_worker(&pcie_drv.drv_connect);assert(!d->drv_info->ep_connected&&!notification_calls);finish(&p);}
    else if(!strcmp(test,"drv-name-precedence")) {property(&node,"qcom,drv-supported");const char *name[]={"custom-service"};strings(&node,"qcom,drv-name",name,1);successful_probe(&p);assert(!strcmp(d->drv_name,"custom-service")&&!d->drv_info->ep_connected);finish(&p);}
    else if(!strcmp(test,"drv-malformed-name-no-boolean-fallback")) {property(&node,"qcom,drv-supported");property(&node,"qcom,drv-name")->length=1;((char *)property(&node,"qcom,drv-name")->value)[0]='x';assert(msm_pcie_probe(&p)==-EILSEQ);failed_probe_is_clean(&p);}
    else if(!strcmp(test,"drv-empty-name-error")) {const char *name[]={""};strings(&node,"qcom,drv-name",name,1);assert(msm_pcie_probe(&p)==-EINVAL);failed_probe_is_clean(&p);}
    else if(!strcmp(test,"drv-cesta-without-sm-error")) {const char *name[]={"cesta"};strings(&node,"qcom,drv-name",name,1);assert(msm_pcie_probe(&p)==-EINVAL);failed_probe_is_clean(&p);}
    else if(!strcmp(test,"drv-no-rpmsg-no-connect")) {property(&node,"qcom,drv-supported");successful_probe(&p);assert(!msm_pcie_enumerate(0));run_work(&pcie_drv.drv_connect);assert(!d->drv_info->ep_connected&&!notification_calls&&!queue_calls);finish(&p);}
    else if(!strcmp(test,"drv-rpmsg-without-client-not-connected")) {property(&node,"qcom,drv-supported");successful_probe(&p);pcie_drv.rpdev=&channel;assert(!msm_pcie_enumerate(0));run_work(&pcie_drv.drv_connect);assert(!d->drv_info->ep_connected&&notification_calls==1&&!queue_calls);finish(&p);}
    else if(!strcmp(test,"drv-real-channel-and-client")) {property(&node,"qcom,drv-supported");successful_probe(&p);pcie_drv.rpdev=&channel;client_notified=true;assert(!msm_pcie_enumerate(0));run_work(&pcie_drv.drv_connect);assert(d->drv_info->ep_connected&&notification_calls==1);finish(&p);}
    else if(!strcmp(test,"drv-unready-not-notified")) {property(&node,"qcom,drv-supported");successful_probe(&p);pcie_drv.rpdev=&channel;client_notified=true;msm_pcie_drv_connect_worker(&pcie_drv.drv_connect);assert(!d->drv_info->ep_connected&&!notification_calls);finish(&p);}
    else if(!strcmp(test,"drv-ack-honest-and-withdrawn")) {
        property(&node,"qcom,drv-supported");successful_probe(&p);d->drv_info->reply_seq=7;
        assert(msm_pcie_drv_complete_ack(d,6,0)==-EINVAL&&!completion_calls);
        assert(msm_pcie_drv_complete_ack(d,7,1)==-EINVAL&&!completion_calls);
        assert(!msm_pcie_drv_complete_ack(d,7,0)&&completion_calls==1);
        finish(&p);assert(msm_pcie_drv_complete_ack(d,7,0)==-ENODEV&&completion_calls==1);
    }
    else if(!strcmp(test,"drv-ack-callback-framing")) {
        property(&node,"qcom,drv-supported");successful_probe(&p);channel.dev.drvdata=&pcie_drv;d->drv_info->reply_seq=7;
        struct {struct msm_pcie_drv_header hdr;u32 status;} message={.hdr={.msg_id=MSM_PCIE_DRV_MSG_ID_ACK,.reply_seq=7,.dev_id=0,.payload_size=sizeof(u32)}};
        assert(!msm_pcie_drv_rpmsg_cb(&channel,&message,sizeof(message),NULL,0)&&completion_calls==1);
        message.hdr.reply_seq=8;assert(msm_pcie_drv_rpmsg_cb(&channel,&message,sizeof(message),NULL,0)==-EINVAL&&completion_calls==1);
        message.hdr.reply_seq=7;message.hdr.dev_id=MAX_RC_NUM;assert(msm_pcie_drv_rpmsg_cb(&channel,&message,sizeof(message),NULL,0)==-EINVAL);
        message.hdr.dev_id=0;assert(msm_pcie_drv_rpmsg_cb(&channel,&message,sizeof(message.hdr)-1,NULL,0)==-EINVAL);
        assert(msm_pcie_drv_rpmsg_cb(&channel,&message,sizeof(message.hdr),NULL,0)==-EINVAL);
        finish(&p);assert(msm_pcie_drv_rpmsg_cb(&channel,&message,sizeof(message),NULL,0)==-ENODEV&&completion_calls==1);
    }
    else if(!strcmp(test,"retry-dt-scalars-and-flags")) {
        property(&node,"qcom,drv-supported");number(&node,"qcom,aux-clk-freq",42);number(&node,"qcom,target-link-speed",3);
        fault="rpmsg-register";fault_errno=-EIO;assert(msm_pcie_probe(&p)==-EIO);failed_probe_is_clean(&p);
        absent(&node,"qcom,drv-supported");absent(&node,"msi-map");absent(&node,"qcom,config-recovery");
        absent(&node,"qcom,aux-clk-freq");absent(&node,"qcom,target-link-speed");absent(&node,"qcom,boot-option");
        absent(&node,"pinctrl-names");absent(&node,"pinctrl-0");absent(&node,"pinctrl-1");
        fault=NULL;enable_error=-EIO;assert(!msm_pcie_probe(&p));
        assert(d->driver_probed&&!d->enumerated&&!d->drv_supported&&!d->lpi_enable&&!d->config_recovery&&!d->use_pinctrl);
        assert(!d->boot_option&&!d->aux_clk_freq&&!d->dt_target_link_speed&&ready_writes==2&&!msi_calls);
        finish(&p);
    }
    else if(!strcmp(test,"drv-rpmsg-owner-shared")) {
        static struct device_node n1;struct platform_device p1;fixture(&n1,&p1,1);
        struct msm_pcie_dev_t *d1=&msm_pcie_dev[1];d->pdev=&p;d1->pdev=&p1;
        property(&node,"qcom,drv-supported");property(&n1,"qcom,drv-supported");
        assert(!msm_pcie_get_drv_config(d,&node)&&!msm_pcie_get_drv_config(d1,&n1));
        assert(!msm_pcie_start_sw_drv(d)&&!msm_pcie_start_sw_drv(d1)&&register_calls==1&&registration_refs==1);
        msm_pcie_stop_sw_drv(d);assert(!unregister_calls&&registration_refs==1);
        msm_pcie_stop_sw_drv(d1);assert(unregister_calls==1&&!registration_refs);
        devres_release_all(&p.dev);devres_release_all(&p1.dev);d->pdev=NULL;d1->pdev=NULL;
    }
    else if(!strcmp(test,"remove-validates-owned-data")) {struct msm_pcie_dev_t foreign={.pdev=&p,.rc_idx=0};p.dev.drvdata=&foreign;assert(msm_pcie_remove(&p)==-EINVAL&&!pcie_drv.rc_num);p.dev.drvdata=NULL;}
    else {fprintf(stderr,"unknown %s\n",test);assert(0);}
    no_refs();puts("ok");return 0;
}
'''


def declaration(text, name):
    start = text.index(name)
    end = text.index("\n};", start) + 3
    return text[start:end] + "\n"


def production_source(text):
    types = (
        'enum msm_pcie_res {', 'enum msm_pcie_irq {', 'enum msm_pcie_gpio {',
        'enum msm_pcie_link_status {', 'enum msm_pcie_drv_cmds {',
        'enum msm_pcie_drv_msg_id {',
        'struct msm_pcie_gpio_info_t {', 'struct msm_pcie_vreg_info_t {',
        'struct msm_pcie_reset_info_t {', 'struct msm_pcie_clk_info_t {',
        'struct msm_pcie_res_info_t {', 'struct msm_pcie_irq_info_t {',
        'struct msm_pcie_phy_info_t {', 'struct msm_pcie_device_info {',
        'struct msm_pcie_bw_scale_info_t {', 'struct msm_pcie_sid_info_t {',
        'struct msm_pcie_tcsr_info_t {',
        'struct __packed msm_pcie_drv_header {', 'struct __packed msm_pcie_drv_tre {',
        'struct __packed msm_pcie_drv_msg {', 'struct msm_pcie_drv_info {',
        'struct pcie_i2c_reg_update {', 'struct pcie_i2c_ctrl {',
        'struct msm_pcie_dev_t {',
    )
    data = text[text.index('static struct msm_pcie_vreg_info_t msm_pcie_vreg_info['):
                text.index('enum msm_pcie_reg_dump_type_t {')]
    pcie_drv = text[text.index('static struct pcie_drv_sta {'):
                    text.index('} pcie_drv;') + len('} pcie_drv;')]
    preamble = (BASE + ''.join(declaration(text, name) for name in types) + pcie_drv
                + '\nstatic struct msm_pcie_dev_t msm_pcie_dev[MAX_RC_NUM];\n'
                + 'static struct rpmsg_driver msm_pcie_drv_rpmsg_driver;\n'
                + 'static struct workqueue_struct queue; static struct workqueue_struct *mpcie_wq=&queue;\n'
                 + 'static int msm_pcie_ops;\n' + data + APIS)
    from liuqin_pci_window_host_support import window_boundaries
    preamble += window_boundaries()
    clock_code = text[text.index('#define MSM_PCIE_LEGACY_PIPE_CLKS'):
                      text.index('static int msm_pcie_genpd_get_dev(')]
    functions = (
        'static int msm_pcie_genpd_get_dev(', 'static void msm_pcie_gdsc_genpd_detach(',
        'static int msm_pcie_get_gdsc_genpd(', 'static int msm_pcie_get_vreg(',
        'static int msm_pcie_get_reset(', 'static int msm_pcie_get_bw_scale(',
        'static int msm_pcie_get_phy(', 'static int msm_pcie_get_phy_status_reg(',
        'static int msm_pcie_get_parf_status_reg(', 'static int msm_pcie_get_dbi_status_reg(',
        'static int msm_pcie_get_iommu_map(', 'static int msm_pcie_get_gpio(',
        'static int msm_pcie_get_reg(', 'static int msm_pcie_get_tcsr_values(',
        'static int msm_pcie_get_resources(', 'static void msm_pcie_release_genpd(',
        'static void msm_pcie_release_resources(', 'static int msm_pcie_gpio_init(',
        'static void msm_pcie_gpio_deinit(', 'static void msm_pcie_set_ep_enable(', 'static void msm_pcie_disable(',
        'static int msm_pcie_config_device_info(',
    )
    bodies = ''.join(production_function(text, name) for name in functions)
    lifecycle = text[text.index('struct msm_pcie_device_info_result {'):
                     text.index('EXPORT_SYMBOL(msm_pcie_enumerate);')]
    other = (
        'static void msm_pcie_irq_deinit(', 'static void msm_pcie_irq_cleanup(',
        'static int32_t msm_pcie_irq_init(', 'static void msm_pcie_setup_drv_msg(',
        'static void msm_pcie_setup_sw_drv(', 'static void msm_pcie_create_ipc_logs(',
        'static void msm_pcie_destroy_ipc_logs(', 'static int msm_pcie_i2c_ctrl_init(',
        'static int msm_pcie_get_drv_config(', 'static void msm_pcie_read_dt(',
        'static int msm_pcie_cesta_init(', 'static int msm_pcie_get_pinctrl(',
        'static int msm_pcie_start_sw_drv(', 'static void msm_pcie_stop_sw_drv(',
        'static int msm_pcie_probe(', 'static int msm_pcie_remove(',
        'static void msm_pcie_drv_connect_worker(',
        'static int msm_pcie_drv_complete_ack(',
        'static int msm_pcie_drv_rpmsg_cb(',
    )
    return preamble + clock_code + bodies + lifecycle + ''.join(
        production_function(text, name) for name in other) + CASES


class PcieProbeNativeTests(NativeTest, unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.compile(production_source(SOURCE.read_text()), 'liuqin-pcie-probe-',
                    extra_flags=('-fno-pie', '-no-pie'))


class PcieProbeSourceGuards(unittest.TestCase):
    def test_live_rc0_msi_map_not_legacy_msi_parent(self):
        text = LIVE_DT.read_text()
        start = text.index('pcie0: qcom,pcie@1c00000 {')
        end = text.index('\n\t\tpcie0_msi:', start)
        rc0 = text[start:end]
        self.assertIn('msi-map =', rc0)
        self.assertNotIn('msi-parent =', rc0)
        self.assertIn('qcom,drv-supported;', rc0)
        self.assertIn('reg-names = "parf", "phy", "dm_core", "elbi", "iatu", "conf";', rc0)

    def test_no_public_msi_export_or_new_platform_alias(self):
        text = SOURCE.read_text()
        self.assertEqual(re.findall(r'MODULE_DEVICE_TABLE\([^\n]+', text),
                         ['MODULE_DEVICE_TABLE(of, of_i2c_id_table);'])
        self.assertIn('EXPORT_SYMBOL(msm_pcie_enumerate);', text)
        self.assertNotRegex(text, r'EXPORT_SYMBOL\w*\(msm_pcie_(?:release_|get_drv_config|irq_cleanup)')

    def test_no_whole_device_lock_list_i2c_zeroing(self):
        text = SOURCE.read_text()
        for signature in ('static int msm_pcie_probe(', 'static void msm_pcie_release_resources(',
                          'static void msm_pcie_read_dt(', 'static int msm_pcie_remove('):
            body = production_function(text, signature)
            self.assertNotIn('memset(', body)
            self.assertNotIn('mutex_init(', body)
            self.assertNotIn('INIT_LIST_HEAD(', body)
        self.assertIn('bool enabled;', declaration(text, 'struct msm_pcie_clk_info_t {'))

    def test_irq_action_after_requests_and_before_io_release(self):
        text = SOURCE.read_text()
        init = production_function(text, 'static int32_t msm_pcie_irq_init(')
        self.assertLess(init.index('INIT_KFIFO'), init.index('devm_request_threaded_irq'))
        self.assertLess(init.index('INIT_WORK(&dev->handle_sbr_work'), init.index('devm_request_threaded_irq'))
        self.assertGreater(init.index('devm_add_action_or_reset'), init.index('enable_irq_wake'))
        deinit = production_function(text, 'static void msm_pcie_irq_deinit(')
        self.assertLess(deinit.index('devm_free_irq'), deinit.index('cancel_work_sync'))
        self.assertLess(deinit.index('cancel_work_sync'), deinit.index('wakeup_source_unregister'))

    def test_probe_success_ready_under_lock_not_early_or_blanket(self):
        body = production_function(SOURCE.read_text(), 'static int msm_pcie_probe(')
        self.assertEqual(body.count('WRITE_ONCE(pcie_dev->driver_probed, true)'), 1)
        self.assertLess(body.index('msm_pcie_get_resources('), body.index('WRITE_ONCE'))
        self.assertLess(body.index('msm_pcie_irq_init('), body.index('WRITE_ONCE'))
        self.assertIn('mutex_lock(&pcie_dev->enumerate_lock);\n\tpcie_drv.rc_num++;\n\tWRITE_ONCE', body)


NAMES = (
    'probe-index-max', 'probe-index-u32-max', 'probe-index-high-bit',
    'probe-index-missing', 'probe-index-malformed', 'enumerate-bounds', 'not-ready',
    'probe-cycle', 'probe-duplicate', 'probe-icc-defer', 'probe-clock-defer',
    'probe-regulator-defer', 'probe-reset-defer', 'probe-wake-gpio-defer',
    'probe-pinctrl-defer', 'probe-default-state-defer', 'probe-sleep-state-error',
    'probe-gpio-request-error', 'probe-gpio-direction-error', 'probe-wakeup-source-error',
    'probe-global-request-error', 'probe-wake-request-error', 'probe-wake-enable-error',
    'probe-cleanup-action-error', 'probe-gpio-to-irq-defer', 'probe-rpmsg-register-error',
    'probe-drv-allocation-error',
    'global-irq-required', 'global-irq-zero', 'legacy-mmio-invalid-size', 'optional-irq-declared-error',
    'optional-irq-declared-defer', 'optional-irq-absent', 'irq-names-malformed',
    'wake-gpio-zero', 'wake-absent-no-irq', 'wake-irq-zero', 'wake-declared-malformed',
    'pinctrl-absent', 'retry-pinctrl-and-lpi-absent', 'ipc-partial-cleanup',
    'ipc-create-destroy-idempotent', 'irq-immediate-and-remove-order',
    'irq-sbr-without-wake-gpio', 'genpd-single-virtual', 'genpd-single-platform',
    'genpd-error-pointer', 'genpd-second-defer-repeat',
    'boot-enumeration-error-is-host-success', 'enum-host-failure',
    'enum-rollback-remove-callback-deferred',
    'enum-bridge-alloc-failure', 'enum-partial-windows-failure', 'enum-group-failure',
    'enum-enable-error-no-host-ready',
    'enum-root-missing', 'enum-host-no-bus', 'enum-partial-device-info-error',
    'enum-device-info-allocation-error', 'enum-save-error', 'enum-store-error',
    'enum-success-remove', 'enum-legacy-msi-failed-no-repeat', 'enum-legacy-msi-init-once',
    'disable-legacy-msi-null-domains',
    'drv-boolean-capability-only', 'drv-name-precedence', 'drv-malformed-name-no-boolean-fallback',
    'drv-empty-name-error', 'drv-cesta-without-sm-error', 'drv-no-rpmsg-no-connect',
    'drv-rpmsg-without-client-not-connected', 'drv-real-channel-and-client',
    'drv-unready-not-notified', 'drv-ack-honest-and-withdrawn',
    'drv-ack-callback-framing', 'retry-dt-scalars-and-flags',
    'drv-rpmsg-owner-shared', 'remove-validates-owned-data',
) + tuple(f'{prefix}-{n}' for prefix in ('probe-debug-read', 'probe-debug-alloc') for n in range(3)) \
  + tuple(f'{prefix}-{n}' for prefix in ('probe-mmio-missing', 'probe-mmio-map') for n in range(6)) \
  + tuple(f'enum-root-mismatch-{n}' for n in range(1, 5))

for _case in NAMES:
    setattr(PcieProbeNativeTests, 'test_' + _case.replace('-', '_'),
            lambda self, case=_case: self.check(case))

if __name__ == '__main__':
    unittest.main()
