#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-only
"""Bounded ASan/UBSan execution of actual btpower.c power/lifetime functions.

Only the Linux consumer API boundary is shimmed. Production function bodies,
the QCA6490/WCN3990 tables, ioctl numbers and data structures are extracted from
the current sources, not rewritten as a Python/C model of the driver. Each case
is a fresh local process (10-second limit); compilation has a 30-second limit.
No module is built/loaded and there are no device, UART or network operations.
"""
import hashlib
import os
from pathlib import Path
import re
import shutil
import unittest

from qseecom_test_support import KERNEL, NativeTest, production_function, without_includes


DRIVER = KERNEL / "drivers/bluetooth/btpower.c"
HEADER = KERNEL / "drivers/bluetooth/btpower.h"

PREFIX = r"""
#include <assert.h>
#include <errno.h>
#include <stdbool.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <stdarg.h>
#include <sys/types.h>
#include <pthread.h>
#include <stdatomic.h>
typedef uint32_t u32;
typedef int32_t s32;
typedef uint32_t __be32;
#define EPROBE_DEFER 517
#define ENOIOCTLCMD 515
#define GFP_KERNEL 0
#define __user
#define ARRAY_SIZE(a) (sizeof(a)/sizeof((a)[0]))
#define ERR_PTR(e) ((void *)(intptr_t)(e))
#define PTR_ERR(p) ((long)(intptr_t)(p))
#define IS_ERR(p) ((uintptr_t)(p)>=(uintptr_t)-4095)
#define IS_ERR_OR_NULL(p) (!(p)||IS_ERR(p))
struct mutex {bool held;};
#define DEFINE_MUTEX(n) struct mutex n
static void mutex_lock(struct mutex *m) {assert(!m->held);m->held=true;}
static void mutex_unlock(struct mutex *m) {assert(m->held);m->held=false;}
#define WARN_ON(c) ((bool)(c))
#define READ_ONCE(x) (x)
#define PF_EXITING 4
typedef struct {pthread_mutex_t mutex;} spinlock_t;
static void spin_lock_init(spinlock_t *lock) {assert(!pthread_mutex_init(&lock->mutex,NULL));}
static _Thread_local int spin_depth;
#define spin_lock_irqsave(lock,flags) do {flags=0;assert(!pthread_mutex_lock(&(lock)->mutex));spin_depth++;} while(0)
#define spin_unlock_irqrestore(lock,flags) do {(void)(flags);assert(spin_depth>0);spin_depth--;assert(!pthread_mutex_unlock(&(lock)->mutex));} while(0)
struct module {int refs;bool going;};
static struct module host_module;
#define THIS_MODULE (&host_module)
static bool try_module_get(struct module *module)
{if(module->going) return false;module->refs++;return true;}
static void module_put(struct module *module) {assert(module->refs>0);module->refs--;}
static int power_calls;
static void host_log(const char *fmt, ...)
{
    if(!strcmp(fmt,"%s: on: %d\n")) {
        va_list ap;va_start(ap,fmt);const char *name=va_arg(ap,const char *);
        if(!strcmp(name,"bluetooth_power")) power_calls++;
        va_end(ap);
    }
}
#define pr_info(...) host_log(__VA_ARGS__)
#define pr_debug(...) host_log(__VA_ARGS__)
#define pr_warn(...) host_log(__VA_ARGS__)
#define pr_err(...) host_log(__VA_ARGS__)
#define dev_dbg(d,...) ((void)(d),host_log(__VA_ARGS__))
#define dev_err(d,...) ((void)(d),host_log(__VA_ARGS__))
struct host_property {
    char name[64]; bool present; int gpio, len, count;
    __be32 cells[4]; const char *string; const char *strings[3];
};
struct device_node {
    struct host_property properties[40]; int count;
    bool converged; const char *name; struct device_node *child;
};
struct device {struct device_node *of_node;void *platform_data;int refs;};
static struct device *get_device(struct device *dev) {assert(dev);dev->refs++;return dev;}
static void put_device(struct device *dev) {assert(dev && dev->refs>0);dev->refs--;}
struct platform_device {struct device dev;void *drvdata;};
struct regulator {
    const char *name; int id, refs, enable_count, voltage, max_voltage, load;
    int enables, disables, voltage_calls, load_calls, puts;
};
struct clk {int prepare_count, enables, disables;};
struct class {int unused;};
struct file {int unused;bool closed;};
struct inode {int unused;};
struct mbox_chan {int refs;};
struct mbox_client {struct device *dev;bool tx_block;unsigned tx_tout;bool knows_txdone;};
struct qmp_pkt {size_t size;void *data;};
struct rfkill_ops {int (*set_block)(void *,bool);};
struct rfkill {const struct rfkill_ops *ops;void *data;bool registered,blocked;};
struct device_attribute {
    ssize_t (*show)(struct device *,struct device_attribute *,char *);
};
#define DEVICE_ATTR_RO(n) struct device_attribute dev_attr_##n={n##_show}
struct of_device_id {const char *compatible;const void *data;};
#define RFKILL_TYPE_BLUETOOTH 2
#define SIGIO 29
#define SI_QUEUE (-1)
#define IRQ_HANDLED 1
#define IRQF_TRIGGER_FALLING 1
#define IRQF_TRIGGER_RISING 2
typedef int irqreturn_t;
struct task_struct {int pid;_Atomic int refs;bool alive;unsigned long flags;int exit_state;};
struct kernel_siginfo {int si_signo,si_code,si_int;};
static struct task_struct host_task={.pid=123,.refs=1,.alive=true};
static struct task_struct replacement_task={.pid=456,.refs=1,.alive=true};
static struct task_struct *current_task=&host_task;
#define current current_task
static struct task_struct *get_task_struct(struct task_struct *task)
{assert(atomic_fetch_add(&task->refs,1)>0);return task;}
static int task_puts;
static void put_task_struct(struct task_struct *task)
{assert(!spin_depth && atomic_fetch_sub(&task->refs,1)>1);task_puts++;}
static bool pid_alive(struct task_struct *task) {assert(atomic_load(&task->refs)>0);return task->alive;}
"""

SHIM = r"""
enum op {
    VOLTAGE, LOAD, ENABLE, DISABLE, GET, READ_VOLTAGE, READ_ENABLED,
    ALLOC, CLK_GET, CLK_ENABLE, GPIO_GET, GPIO_REQUEST, GPIO_OUTPUT, GPIO_INPUT,
    IRQ_MAP, IRQ_REQUEST, MBOX_GET, MBOX_SEND, RFKILL_ALLOC, FILE_CREATE,
    RFKILL_REGISTER, CLOCK_NAME, PDC_READ, IPA_NAME, PDC_COUNT, SIGNAL_SEND
};
struct event {enum op op;int id,value,ret;};
struct failure {enum op op;int id,value,nth,repeat,error,seen,hits;};
static struct event events[4096];static int event_count;
static struct failure failures[8];static int failure_count;
static struct regulator regs[9];
static struct clk chip_clk;
static struct mbox_chan channel;
static struct device_node node;
static struct platform_device device;
static const struct bt_power *matched_data;
static int gpio_values[256],gpio_owned[256],gpio_requests[256],gpio_frees[256];
static int gpio_outputs[256],gpio_inputs[256],wl_sequence[8],wl_count,wl_pos;
static int irq_owned,irq_requests,irq_frees,signal_calls,signal_value;
static int file_owned,rfkill_owned,rfkill_registered,rfkill_destroys,file_removes;
static int mbox_gets,mbox_frees,mbox_sends,mailbox_token=7;
static char last_message[64];
static int sleeps_ms[64],sleep_count,usleep_count;
static int copy_error,copy_calls;
static char caller_platform_data;
struct allocation {void *p;bool managed;struct device *dev;};
static struct allocation allocations[64];static int allocation_count;
static int nonmanaged_live,managed_live,alloc_calls;
static struct file host_file;
static bool disable_consumes_ref[9];
static bool quarantine_expected;
static int quarantine_rail=-1;
static bool irq_delivery_on_free;
static irqreturn_t (*irq_handler)(int,void *);
static void *irq_data;
static int irq_delivery,signal_pid;
static bool send_blocked,send_entered,send_continue;
static pthread_mutex_t send_mutex=PTHREAD_MUTEX_INITIALIZER;
static pthread_cond_t send_condition=PTHREAD_COND_INITIALIZER;

static void inject(enum op op,int id,int value,int nth,int repeat,int error)
{
    assert(error<0 && nth>0 && repeat>0 && failure_count<8);
    failures[failure_count++]=(struct failure){op,id,value,nth,repeat,error,0,0};
}
static void clear_failures(void) {memset(failures,0,sizeof(failures));failure_count=0;}
static int call(enum op op,int id,int value)
{
    int ret=0;
    for(int i=0;i<failure_count;i++) {
        struct failure *f=&failures[i];
        if(f->op!=op || (f->id!=-1 && f->id!=id) ||
           (f->value!=-1 && f->value!=value)) continue;
        f->seen++;
        if(f->seen>=f->nth && f->seen<f->nth+f->repeat) {f->hits++;ret=f->error;break;}
    }
    assert(event_count<4096);events[event_count++]=(struct event){op,id,value,ret};
    return ret;
}
static void failures_observed(void)
{for(int i=0;i<failure_count;i++) assert(failures[i].hits==failures[i].repeat);}
static void *allocate(size_t n,bool managed,struct device *dev)
{
    alloc_calls++;if(call(ALLOC,managed?1:0,-1)) return NULL;
    void *p=calloc(1,n?n:1);assert(p && allocation_count<64);
    allocations[allocation_count++]=(struct allocation){p,managed,dev};
    if(managed) managed_live++;else nonmanaged_live++;return p;
}
static void *kzalloc(size_t n,int flags) {assert(flags==GFP_KERNEL);return allocate(n,false,NULL);}
static void *kcalloc(size_t n,size_t size,int flags)
{assert(!size || n<=SIZE_MAX/size);return kzalloc(n*size,flags);}
static void *kmemdup(const void *src,size_t n,int flags)
{assert(src || !n);void *p=kzalloc(n,flags);if(p && n) memcpy(p,src,n);return p;}
static void *devm_kzalloc(struct device *dev,size_t n,int flags)
{assert(dev && flags==GFP_KERNEL);return allocate(n,true,dev);}
static void kfree(void *p)
{
    if(!p) return;
    for(int i=0;i<allocation_count;i++) if(allocations[i].p==p) {
        assert(!allocations[i].managed && nonmanaged_live>0);
        free(p);allocations[i].p=NULL;nonmanaged_live--;return;
    }
    assert(!"free of caller-owned or already freed storage");
}
static void release_devm(struct device *dev)
{
    for(int i=0;i<allocation_count;i++) if(allocations[i].p && allocations[i].managed && allocations[i].dev==dev) {
        assert(managed_live>0);free(allocations[i].p);allocations[i].p=NULL;managed_live--;
    }
}
static struct host_property *property(struct device_node *np,const char *name)
{
    if(!np) return NULL;
    for(int i=0;i<np->count;i++) if(np->properties[i].present && !strcmp(np->properties[i].name,name))
        return &np->properties[i];
    return NULL;
}
static struct host_property *add_property(const char *name)
{
    assert(node.count<40);struct host_property *p=&node.properties[node.count++];
    assert(strlen(name)<sizeof(p->name));strcpy(p->name,name);p->present=true;return p;
}
static struct host_property *of_find_property(struct device_node *np,const char *name,int *len)
{struct host_property *p=property(np,name);if(p && len) *len=p->len;return p;}
static const void *of_get_property(struct device_node *np,const char *name,int *len)
{struct host_property *p=property(np,name);if(!p) return NULL;*len=p->len;return p->cells;}
static u32 be32_to_cpup(const __be32 *p) {return __builtin_bswap32(*p);}
static const void *of_device_get_match_data(struct device *dev)
{assert(dev);return matched_data;}
static bool of_property_read_bool(struct device_node *np,const char *name)
{assert(!strcmp(name,"qcom,converged-dt"));return np && np->converged;}
#define for_each_available_child_of_node(np,child) for(child=(np)->child;child;child=NULL)
static int gpio_index(const char *name)
{
    const char *names[]={"qcom,bt-reset-gpio","qcom,wl-reset-gpio","qcom,bt-sw-ctrl-gpio",
        "qcom,bt-debug-gpio","qcom,xo-clk-gpio","qcom,btwake_gpio","qcom,bthostwake_gpio"};
    for(int i=0;i<7;i++) if(!strcmp(name,names[i])) return i;
    assert(!"unexpected GPIO property");return -1;
}
static int of_get_named_gpio(struct device_node *np,const char *name,int index)
{
    assert(index==0);int ret=call(GPIO_GET,gpio_index(name),-1);if(ret) return ret;
    struct host_property *p=property(np,name);return p?p->gpio:-ENOENT;
}
static int of_property_read_string_index(struct device_node *np,const char *name,int index,const char **out)
{
    assert(!strcmp(name,"clock-names") && index==0);int ret=call(CLOCK_NAME,0,-1);if(ret) return ret;
    struct host_property *p=property(np,name);if(!p || !p->string) return -EINVAL;*out=p->string;return 0;
}
static int of_property_read_string(struct device_node *np,const char *name,const char **out)
{
    assert(!strcmp(name,"qcom,vreg_ipa"));int ret=call(IPA_NAME,0,-1);if(ret) return ret;
    struct host_property *p=property(np,name);if(!p) return -EINVAL;if(!p->string) return -EILSEQ;
    *out=p->string;return 0;
}
static int of_property_count_strings(struct device_node *np,const char *name)
{
    assert(!strcmp(name,"qcom,pdc_init_table"));int ret=call(PDC_COUNT,0,-1);if(ret) return ret;
    struct host_property *p=property(np,name);return p?p->count:-EINVAL;
}
static int of_property_read_string_array(struct device_node *np,const char *name,const char **out,size_t count)
{
    assert(!strcmp(name,"qcom,pdc_init_table"));int ret=call(PDC_READ,0,-1);if(ret) return ret;
    struct host_property *p=property(np,name);assert(p && count<4);
    int actual=p->len<0?p->count-1:p->count;
    for(int i=0;i<actual;i++) out[i]=p->strings[i];
    return actual;
}
static struct regulator *regulator_get(struct device *dev,const char *name)
{
    assert(dev);for(int i=0;i<9;i++) if(!strcmp(name,regs[i].name)) {
        int ret=call(GET,i,-1);if(ret) return ERR_PTR(ret);regs[i].refs++;return &regs[i];
    }
    assert(!"unexpected supply");return NULL;
}
static void regulator_put(struct regulator *r)
{assert(r && !IS_ERR(r) && r->refs>0 && !r->enable_count);r->refs--;r->puts++;}
static int regulator_set_voltage(struct regulator *r,int min,int max)
{
    assert(r && !IS_ERR(r) && r->refs>0 && min>=0 && max>=min);r->voltage_calls++;
    int ret=call(VOLTAGE,r->id,min);if(!ret) {r->voltage=min;r->max_voltage=max;}return ret;
}
static int regulator_set_load(struct regulator *r,int load)
{
    assert(r && !IS_ERR(r) && r->refs>0 && load>=0);r->load_calls++;
    int ret=call(LOAD,r->id,load);if(!ret) r->load=load;return ret;
}
static int regulator_enable(struct regulator *r)
{
    assert(r && r->refs>0);int ret=call(ENABLE,r->id,-1);
    if(!ret) {r->enable_count++;r->enables++;}return ret;
}
static int regulator_disable(struct regulator *r)
{
    assert(r && r->refs>0 && r->enable_count>0);int ret=call(DISABLE,r->id,-1);
    if(!ret || disable_consumes_ref[r->id]) {r->enable_count--;r->disables++;}return ret;
}
static int regulator_get_voltage(struct regulator *r)
{assert(r && r->refs>0);int ret=call(READ_VOLTAGE,r->id,-1);return ret?ret:r->voltage;}
static int regulator_is_enabled(struct regulator *r)
{assert(r && r->refs>0);int ret=call(READ_ENABLED,r->id,-1);return ret?ret:(r->enable_count>0);}
static struct clk *devm_clk_get(struct device *dev,const char *name)
{assert(dev && name);int ret=call(CLK_GET,0,-1);return ret?ERR_PTR(ret):&chip_clk;}
static int clk_prepare_enable(struct clk *clk)
{
    assert(clk==&chip_clk);int ret=call(CLK_ENABLE,0,-1);
    if(!ret) {clk->prepare_count++;clk->enables++;}return ret;
}
static void clk_disable_unprepare(struct clk *clk)
{assert(clk==&chip_clk && clk->prepare_count>0);clk->prepare_count--;clk->disables++;}
static bool gpio_is_valid(int gpio) {return gpio>=0 && gpio<256;}
static int gpio_request(int gpio,const char *name)
{
    assert(gpio_is_valid(gpio) && name);gpio_requests[gpio]++;
    int ret=call(GPIO_REQUEST,gpio,-1);if(ret) return ret;
    if(gpio_owned[gpio]) return -EBUSY;
    gpio_owned[gpio]=1;return 0;
}
static void gpio_free(int gpio)
{assert(gpio_is_valid(gpio) && gpio_owned[gpio]);gpio_owned[gpio]=0;gpio_frees[gpio]++;}
static int gpio_direction_output(int gpio,int value)
{
    assert(gpio_is_valid(gpio) && (value==0 || value==1));gpio_outputs[gpio]++;
    int ret=call(GPIO_OUTPUT,gpio,value);if(!ret) gpio_values[gpio]=value;return ret;
}
static int gpio_direction_input(int gpio)
{assert(gpio_is_valid(gpio));gpio_inputs[gpio]++;return call(GPIO_INPUT,gpio,-1);}
static int gpio_get_value(int gpio)
{
    assert(gpio_is_valid(gpio));
    if(gpio==11 && wl_pos<wl_count) return wl_sequence[wl_pos++];
    return gpio_values[gpio];
}
static void gpio_set_value(int gpio,int value)
{assert(gpio_is_valid(gpio));gpio_outputs[gpio]++;gpio_values[gpio]=value;}
static int gpio_to_irq(int gpio)
{assert(gpio_is_valid(gpio));int ret=call(IRQ_MAP,gpio,-1);return ret?ret:gpio+256;}
static int request_irq(int irq,irqreturn_t (*handler)(int,void *),unsigned flags,const char *name,void *data)
{
    assert(irq>=256 && handler && flags==3 && name && data);irq_requests++;
    int ret=call(IRQ_REQUEST,irq,-1);if(!ret) {assert(!irq_owned);irq_owned=1;irq_handler=handler;irq_data=data;}return ret;
}
static void free_irq(int irq,void *data)
{
    assert(irq>=256 && irq_owned && data && irq_data==data);
    if(irq_delivery_on_free) {assert(irq_handler(irq,data)==IRQ_HANDLED);irq_delivery++;}
    irq_owned=0;irq_frees++;irq_handler=NULL;irq_data=NULL;
}
static int send_sig_info(int signo,struct kernel_siginfo *info,struct task_struct *task)
{
    assert(signo==SIGIO && info->si_code==SI_QUEUE && (task==&host_task || task==&replacement_task));
    assert(spin_depth>0 && atomic_load(&task->refs)>1 && task->alive && !task->exit_state && !(task->flags&PF_EXITING));
    pthread_mutex_lock(&send_mutex);
    if(send_blocked) {
        send_entered=true;pthread_cond_broadcast(&send_condition);
        while(!send_continue) pthread_cond_wait(&send_condition,&send_mutex);
    }
    pthread_mutex_unlock(&send_mutex);
    signal_pid=task->pid;
    signal_calls++;signal_value=info->si_int;return call(SIGNAL_SEND,0,-1);
}
static void msleep(unsigned ms) {assert(sleep_count<64);sleeps_ms[sleep_count++]=(int)ms;}
static void usleep_range(unsigned min,unsigned max)
{assert(min<=max && max<=20000);usleep_count++;}
static int scnprintf(char *out,size_t size,const char *format,...)
{va_list ap;va_start(ap,format);int ret=vsnprintf(out,size,format,ap);va_end(ap);return ret<(int)size?ret:(int)size-1;}
static struct rfkill *rfkill_alloc(const char *name,struct device *dev,int type,const struct rfkill_ops *ops,void *data)
{
    assert(!strcmp(name,"bt_power") && dev && type==RFKILL_TYPE_BLUETOOTH && ops && data);
    if(call(RFKILL_ALLOC,0,-1)) return NULL;
    struct rfkill *r=calloc(1,sizeof(*r));assert(r);r->ops=ops;r->data=data;rfkill_owned++;return r;
}
static int device_create_file(struct device *dev,struct device_attribute *attr)
{assert(dev && attr->show);int ret=call(FILE_CREATE,0,-1);if(!ret) {assert(!file_owned);file_owned=1;}return ret;}
static void device_remove_file(struct device *dev,struct device_attribute *attr)
{assert(dev && attr && file_owned);file_owned=0;file_removes++;}
static void rfkill_init_sw_state(struct rfkill *r,bool blocked) {assert(r && blocked);r->blocked=blocked;}
static int rfkill_register(struct rfkill *r)
{
    assert(r && !r->registered);int ret=call(RFKILL_REGISTER,0,-1);if(ret) return ret;
    /* Registration may issue the initial blocked callback before publication. */
    assert(r->ops->set_block(r->data,true)==0);
    r->registered=true;rfkill_registered++;return 0;
}
static void rfkill_unregister(struct rfkill *r)
{assert(r && r->registered && rfkill_registered>0);r->registered=false;rfkill_registered--;}
static void rfkill_destroy(struct rfkill *r)
{if(r) {assert(!r->registered && rfkill_owned>0);rfkill_owned--;rfkill_destroys++;free(r);}}
static void platform_set_drvdata(struct platform_device *dev,void *data) {dev->drvdata=data;}
static void *platform_get_drvdata(struct platform_device *dev) {return dev->drvdata;}
static struct mbox_chan *mbox_request_channel(struct mbox_client *client,int index)
{
    assert(client->dev && client->tx_block && client->tx_tout==1000 && !client->knows_txdone && !index);
    mbox_gets++;int ret=call(MBOX_GET,0,-1);if(ret) return ERR_PTR(ret);assert(!channel.refs);channel.refs=1;return &channel;
}
static void mbox_free_channel(struct mbox_chan *chan)
{assert(chan==&channel && chan->refs==1);chan->refs=0;mbox_frees++;}
static int mbox_send_message(struct mbox_chan *chan,struct qmp_pkt *pkt)
{
    assert(chan==&channel && chan->refs==1 && pkt->size==64 && pkt->data);
    /* Copy the full transmitted size, so ASan detects literal/string overreads. */
    memcpy(last_message,pkt->data,64);char *end=memchr(last_message,0,64);assert(end);
    for(char *p=end;p<last_message+64;p++) assert(!*p);
    mbox_sends++;int ret=call(MBOX_SEND,0,-1);return ret?ret:mailbox_token;
}
static unsigned long copy_to_user(void *out,const void *in,size_t len)
{assert(bt_power_lock.held);copy_calls++;if(copy_error) return len;assert(out);memcpy(out,in,len);return 0;}
static int btfm_slim_hw_init(void *data)
{assert(data);return call(CLK_ENABLE,99,-1);}
"""

CASES = r"""
static void add_clock(void)
{add_property("clocks");add_property("clock-names")->string="ref_clk";}
static void add_mbox(bool pdc,bool ipa)
{
    add_property("mboxes");
    if(ipa) add_property("qcom,vreg_ipa")->string="l11c";
    if(pdc) {
        struct host_property *p=add_property("qcom,pdc_init_table");p->count=3;
        p->strings[0]="{class: wlan_pdc, res: pdc, enable: 0}";
        p->strings[1]="{class: wlan_pdc, res: pdc, enable: 1}";
        p->strings[2]="{class: wlan_pdc, res: pdc, enable: 2}";
    }
}
static void fixture(bool clock)
{
    matched_data=&bt_vreg_info_qca6490;node.name="bt_qca6490";
    device.dev.of_node=&node;device.dev.platform_data=&caller_platform_data;
    current_task=&host_task;
    for(int i=0;i<9;i++) {
        regs[i].id=i;regs[i].name=bt_vregs_info_qca6490[i].name;
        char name[64];snprintf(name,sizeof(name),"%s-supply",regs[i].name);add_property(name);
        snprintf(name,sizeof(name),"%s-config",regs[i].name);struct host_property *p=add_property(name);
        p->len=16;p->cells[0]=__builtin_bswap32(bt_vregs_info_qca6490[i].min_vol+1000);
        p->cells[1]=__builtin_bswap32(bt_vregs_info_qca6490[i].max_vol+1000);
        p->cells[2]=__builtin_bswap32(1000+i);p->cells[3]=__builtin_bswap32(1);
    }
    add_property("qcom,bt-reset-gpio")->gpio=10;
    add_property("qcom,wl-reset-gpio")->gpio=11;gpio_values[11]=1;
    add_property("qcom,bt-sw-ctrl-gpio")->gpio=12;gpio_values[12]=1;
    add_property("qcom,bt-debug-gpio")->gpio=13;
    add_property("qcom,xo-clk-gpio")->gpio=14;
    if(clock) add_clock();
}
static void probe_ok(void)
{
    assert(!bt_power_probe(&device) && probe_finished && bt_power_pdata);
    assert(device.dev.platform_data==bt_power_pdata && device.drvdata);
    struct rfkill *r=device.drvdata;assert(r->data==bt_power_pdata && r->blocked);
    assert(pwr_state==BT_POWER_DISABLE && previous && !bt_power_pdata->power_state_dirty);
    assert(bt_power_pdata->vreg_info!=bt_vregs_info_qca6490);
}
static void template_unchanged(void)
{
    assert(bt_vreg_info_qca6490.num_vregs==9 && !strcmp(bt_vreg_info_qca6490.compatible,"qcom,qca6490"));
    const int min[]={1800000,966000,950000,966000,950000,1900000,1900000,2800000,2200000};
    const int max[]={1800000,966000,950000,966000,952000,1900000,1900000,2800000,2210000};
    for(int i=0;i<9;i++) {
        const struct bt_power_vreg_data *v=&bt_vregs_info_qca6490[i];
        assert(!v->reg && !v->is_enabled && !v->is_retention && !v->load_curr && v->is_retention_supp);
        assert(v->min_vol==(u32)min[i] && v->max_vol==(u32)max[i]);
    }
    assert(bt_power_match_table[0].data==&bt_vreg_info_wcn399x);
    assert(bt_power_match_table[1].data==&bt_vreg_info_qca6490);
    assert(bt_vreg_info_wcn399x.num_vregs==5);
}
static void all_votes(bool active)
{
    for(int i=0;i<9;i++) {
        struct bt_power_vreg_data *v=&bt_power_pdata->vreg_info[i];
        if(!v->reg) {assert(!regs[i].refs && !regs[i].enable_count);continue;}
        assert(v->is_enabled && regs[i].enable_count==1);
        if(v->is_retention_supp) assert(v->is_retention==!active);
        assert(regs[i].voltage==(int)(active || !v->is_retention_supp?v->min_vol:0));
        if(v->load_curr>=0) assert(regs[i].load==(active || !v->is_retention_supp?v->load_curr:0));
    }
}
static void no_votes(void)
{
    for(int i=0;i<9;i++) assert(!regs[i].enable_count && !regs[i].voltage && !regs[i].load);
    assert(!chip_clk.prepare_count && !irq_owned);
    for(int i=0;i<256;i++) assert(!gpio_owned[i]);
}
static void probe_clean(void)
{
    assert(!bt_power_pdata && !probe_finished && !device.drvdata && !nonmanaged_live);
    assert(device.dev.platform_data==&caller_platform_data && !file_owned && !rfkill_owned && !rfkill_registered);
    assert(!channel.refs && !device.dev.refs && !host_module.refs);for(int i=0;i<9;i++) assert(!regs[i].refs && !regs[i].enable_count);
    release_devm(&device.dev);assert(!managed_live);template_unchanged();
}
static void finish(void)
{
    clear_failures();
    if(bt_power_pdata) {
        assert(!bluetooth_power(BT_POWER_DISABLE));no_votes();
        bt_power_remove(&device);probe_clean();
    }
    release_devm(&device.dev);assert(!managed_live && !nonmanaged_live && !bt_power_lock.held);
    assert(atomic_load(&host_task.refs)==1 && atomic_load(&replacement_task.refs)==1);
    template_unchanged();
}
static void turn_on(void)
{assert(!bt_ioctl(NULL,BT_CMD_PWR_CTRL,BT_POWER_ENABLE));assert(pwr_state==1 && !previous);all_votes(true);}
static int io_events(void)
{
    int count=0;for(int i=0;i<event_count;i++) if(events[i].op==GPIO_REQUEST ||
        events[i].op==GPIO_OUTPUT || events[i].op==GPIO_INPUT || events[i].op==IRQ_REQUEST) count++;
    return count;
}
static void quarantine_check(int rail)
{
    bt_power_remove(&device);release_devm(&device.dev);
    assert(bt_power_pdata && bt_power_pdata->teardown_pending && bt_power_pdata->teardown_detached);
    assert(bt_power_pdata->power_owner_pinned && host_module.refs==1 && device.dev.refs==1);
    assert(!probe_finished && !file_owned && !rfkill_owned && !rfkill_registered && !channel.refs);
    assert(!irq_owned && !chip_clk.prepare_count && !bt_power_pdata->bt_chip_clk);
    assert(bt_power_pdata->vreg_info[rail].disable_uncertain && bt_power_pdata->teardown_error<0);
    int before=event_count,live=nonmanaged_live;
    long error=bt_power_pdata->teardown_error;
    for(int i=0;i<3;i++) assert(bt_ioctl(NULL,BT_CMD_PWR_CTRL,0)==error);
    assert(bt_ioctl(NULL,BT_CMD_PWR_CTRL,1)==error);
    assert(btpower_toggle_radio(bt_power_pdata,true)==error);
    assert(bt_power_probe(&device)==-EBUSY && nonmanaged_live==live);
    for(int i=before;i<event_count;i++) assert(events[i].op!=DISABLE);
    for(int i=0;i<9;i++) assert(regs[i].refs==1 && !regs[i].puts);
#ifdef CONFIG_MSM_BT_OOBS
    assert(!bt_power_pdata->reftask_obs && !bt_power_pdata->reffilp_obs);
#endif
    assert(atomic_load(&host_task.refs)==1 && atomic_load(&replacement_task.refs)==1);
    quarantine_expected=true;quarantine_rail=rail;
}
static void enable_failure(int rail,int stage)
{
    fixture(true);probe_ok();enum op op[]={VOLTAGE,LOAD,ENABLE};
    inject(op[stage],rail,-1,1,1,-EIO);
    assert(bt_ioctl(NULL,BT_CMD_PWR_CTRL,1)==-EIO);failures_observed();
    assert(!pwr_state && previous && bt_power_pdata->power_state_dirty);no_votes();
    /* A same-state OFF request must really perform retry cleanup, not hit the cache. */
    int before=power_calls;clear_failures();assert(!bt_ioctl(NULL,BT_CMD_PWR_CTRL,0));
    assert(power_calls==before+1 && !bt_power_pdata->power_state_dirty);no_votes();turn_on();finish();
}
static void disable_failure(int rail,int stage)
{
    fixture(true);probe_ok();turn_on();enum op op[]={DISABLE,VOLTAGE,LOAD};
    inject(op[stage],rail,stage==0?-1:0,1,1,-EIO);int first=event_count;
    assert(bt_ioctl(NULL,BT_CMD_PWR_CTRL,0)==-EIO);failures_observed();
    assert(pwr_state==1 && !previous && bt_power_pdata->power_state_dirty);
    int next=8;
    for(int i=first;i<event_count;i++) if(events[i].op==DISABLE) assert(events[i].id==next--);
    assert(next==-1 && !chip_clk.prepare_count && !gpio_owned[10]);
    for(int i=0;i<9;i++) assert(regs[i].enable_count==(stage==0 && i==rail));
    if(stage==0) assert(bt_power_pdata->vreg_info[rail].is_enabled);
    if(stage==0) {clear_failures();quarantine_check(rail);return;}
    clear_failures();assert(!bt_ioctl(NULL,BT_CMD_PWR_CTRL,0));assert(!pwr_state && previous);no_votes();
    turn_on();finish();
}
static void retention_failure(int rail,int stage,bool wake)
{
    fixture(true);probe_ok();turn_on();
    if(wake) {assert(!bt_ioctl(NULL,BT_CMD_PWR_CTRL,2));all_votes(false);}
    int reset=io_events(),clock_enables=chip_clk.enables;
    inject(stage==0?VOLTAGE:LOAD,rail,-1,1,1,-EIO);
    assert(bt_ioctl(NULL,BT_CMD_PWR_CTRL,wake?1:2)==-EIO);failures_observed();
    assert(pwr_state==(wake?2:1) && !previous && bt_power_pdata->power_state_dirty);
    all_votes(!wake);assert(reset==io_events() && clock_enables==chip_clk.enables);
    for(int i=0;i<9;i++) assert(regs[i].enables==1 && !regs[i].disables);
    clear_failures();int before=event_count;
    assert(!bt_ioctl(NULL,BT_CMD_PWR_CTRL,wake?2:1));assert(event_count>before);
    all_votes(!wake);assert(!bt_power_pdata->power_state_dirty);
    assert(!bt_ioctl(NULL,BT_CMD_PWR_CTRL,2));all_votes(false);
    assert(!bt_ioctl(NULL,BT_CMD_PWR_CTRL,1));all_votes(true);
    assert(reset==io_events() && clock_enables==chip_clk.enables);finish();
}
static void secondary_failure(const char *which)
{
    fixture(true);probe_ok();
    if(!strcmp(which,"failed-enable-votes")) {
        inject(ENABLE,4,-1,1,1,-EIO);inject(LOAD,4,0,1,2,-EACCES);inject(VOLTAGE,4,0,1,2,-ETIMEDOUT);
        assert(bt_ioctl(NULL,BT_CMD_PWR_CTRL,1)==-EIO);failures_observed();
        assert(!pwr_state && bt_power_pdata->power_state_dirty && !regs[4].enable_count);
        assert(regs[4].voltage>0 && regs[4].load>0);
        clear_failures();int before=event_count;assert(!bt_ioctl(NULL,BT_CMD_PWR_CTRL,0));
        assert(event_count>before);no_votes();
    } else if(!strcmp(which,"failed-enable-disable")) {
        inject(ENABLE,4,-1,1,1,-EIO);inject(DISABLE,2,-1,1,1,-EACCES);
        assert(bt_ioctl(NULL,BT_CMD_PWR_CTRL,1)==-EIO);failures_observed();
        assert(!pwr_state && bt_power_pdata->power_state_dirty && regs[2].enable_count==1);
        clear_failures();quarantine_check(2);return;
    } else {
        turn_on();bool wake=!strcmp(which,"wake-rollback");
        if(wake) assert(!bt_ioctl(NULL,BT_CMD_PWR_CTRL,2));
        int io=io_events();
        inject(LOAD,4,-1,1,1,-EIO);
        inject(wake?LOAD:VOLTAGE,1,wake?0:(int)bt_power_pdata->vreg_info[1].min_vol,1,1,-EACCES);
        assert(bt_ioctl(NULL,BT_CMD_PWR_CTRL,wake?1:2)==-EIO);failures_observed();
        assert(bt_power_pdata->power_state_dirty && pwr_state==(wake?2:1) && io==io_events());
        for(int i=0;i<9;i++) assert(regs[i].enable_count==1 && regs[i].enables==1 && !regs[i].disables);
        clear_failures();assert(!bt_ioctl(NULL,BT_CMD_PWR_CTRL,wake?2:1));all_votes(!wake);
        assert(!bt_power_pdata->power_state_dirty && io==io_events());
    }
    finish();
}
static void gpio_failure(const char *which)
{
    fixture(true);probe_ok();bool off=!strcmp(which,"reset-off") || !strcmp(which,"debug-off");
    if(!strncmp(which,"debug",5)) gpio_values[12]=0;
    if(off) turn_on();
    if(!strcmp(which,"reset-request")) inject(GPIO_REQUEST,10,-1,1,1,-EBUSY);
    else if(!strcmp(which,"reset-low") || !strcmp(which,"reset-off")) inject(GPIO_OUTPUT,10,0,1,1,-EIO);
    else if(!strcmp(which,"reset-high")) inject(GPIO_OUTPUT,10,1,1,1,-EIO);
    else if(!strcmp(which,"xo-request-on")) inject(GPIO_REQUEST,14,-1,1,6,-EBUSY);
    else if(!strcmp(which,"xo-request-off")) inject(GPIO_REQUEST,14,-1,2,6,-EBUSY);
    else if(!strcmp(which,"xo-high")) inject(GPIO_OUTPUT,14,1,1,1,-EIO);
    else if(!strcmp(which,"xo-low")) inject(GPIO_OUTPUT,14,0,1,1,-EIO);
    else if(!strcmp(which,"sw-input")) inject(GPIO_INPUT,12,-1,1,1,-EIO);
    else if(!strcmp(which,"debug-request")) inject(GPIO_REQUEST,13,-1,1,1,-EBUSY);
    else if(!strcmp(which,"debug-high")) inject(GPIO_OUTPUT,13,1,1,1,-EIO);
    else if(!strcmp(which,"debug-off")) inject(GPIO_OUTPUT,13,0,1,1,-EIO);
    else assert(!"unknown GPIO failure");
    int expected=failures[0].error;
    assert(bt_ioctl(NULL,BT_CMD_PWR_CTRL,off?0:1)==expected);failures_observed();
    assert(pwr_state==(off?1:0) && bt_power_pdata->power_state_dirty);
    assert(!chip_clk.prepare_count && !irq_owned);for(int i=0;i<9;i++) assert(!regs[i].enable_count);
    if(!strcmp(which,"reset-off")) assert(gpio_owned[10] && bt_power_pdata->reset_gpio_requested);
    if(!strcmp(which,"debug-off")) assert(gpio_owned[13] && bt_power_pdata->debug_gpio_requested);
    assert(!gpio_outputs[11] && !gpio_owned[14] && !bt_power_pdata->xo_gpio_asserted);
    clear_failures();assert(!bt_ioctl(NULL,BT_CMD_PWR_CTRL,0));no_votes();turn_on();finish();
}
static void sequence(const char *which)
{
    fixture(true);
    if(!strcmp(which,"wlan-off")) gpio_values[11]=0;
    else if(!strcmp(which,"wlan-rising")) {wl_count=3;wl_sequence[0]=1;wl_sequence[1]=0;wl_sequence[2]=1;}
    else if(!strcmp(which,"wlan-falling")) {wl_count=3;wl_sequence[0]=1;wl_sequence[1]=1;wl_sequence[2]=0;}
    else if(!strcmp(which,"optional-gpios")) {
        property(&node,"qcom,wl-reset-gpio")->present=false;
        property(&node,"qcom,bt-sw-ctrl-gpio")->present=false;
        property(&node,"qcom,bt-debug-gpio")->present=false;
        property(&node,"qcom,xo-clk-gpio")->present=false;
    } else if(!strcmp(which,"gpio-zero")) {
        property(&node,"qcom,bt-reset-gpio")->gpio=0;
        property(&node,"qcom,bt-sw-ctrl-gpio")->gpio=1;gpio_values[1]=1;
    } else assert(!strcmp(which,"wlan-on"));
    probe_ok();turn_on();int reset=io_events(),clock=chip_clk.enables;
    assert(!bt_ioctl(NULL,BT_CMD_PWR_CTRL,1) && reset==io_events());
    assert(!bt_ioctl(NULL,BT_CMD_PWR_CTRL,2));all_votes(false);
    assert(!bt_ioctl(NULL,BT_CMD_PWR_CTRL,1));all_votes(true);
    assert(reset==io_events() && clock==chip_clk.enables && !gpio_outputs[11]);
    assert(sleeps_ms[0]==50 && sleeps_ms[sleep_count-1]==50);
    if(!strcmp(which,"wlan-off") || !strcmp(which,"wlan-falling"))
        assert(sleep_count==3 && sleeps_ms[1]==100);
    else assert(sleep_count==2);
    if(!strcmp(which,"wlan-falling")) assert(gpio_outputs[10]==4);
    if(!strcmp(which,"optional-gpios")) assert(!gpio_requests[14]);
    finish();
}
static void clock_case(const char *which)
{
    fixture(true);probe_ok();struct bt_power_clk_data *c=bt_power_pdata->bt_chip_clk;
    if(!strcmp(which,"enable")) {
        inject(CLK_ENABLE,0,-1,1,1,-ETIMEDOUT);
        assert(bt_ioctl(NULL,BT_CMD_PWR_CTRL,1)==-ETIMEDOUT);failures_observed();no_votes();
        assert(!pwr_state && bt_power_pdata->power_state_dirty);
    } else if(!strcmp(which,"invalid")) {
        assert(bt_clk_enable(NULL)==-EINVAL && bt_clk_disable(NULL)==-EINVAL);
        struct clk *saved=c->clk;c->clk=NULL;
        assert(bt_clk_enable(c)==-EINVAL && bt_clk_disable(c)==-EINVAL);
        c->clk=ERR_PTR(-EPROBE_DEFER);
        assert(bt_clk_enable(c)==-EINVAL && bt_clk_disable(c)==-EINVAL);c->clk=saved;
    } else {
        assert(!strcmp(which,"idempotent"));assert(!bt_clk_enable(c) && !bt_clk_enable(c));
        assert(chip_clk.prepare_count==1 && chip_clk.enables==1);
        assert(!bt_clk_disable(c) && !bt_clk_disable(c));assert(!chip_clk.prepare_count && chip_clk.disables==1);
    }
    finish();
}
static void probe_failure(const char *kind,int index,int error)
{
    fixture(false);
    if(!strcmp(kind,"reg")) inject(GET,index,-1,1,1,error);
    else if(!strcmp(kind,"gpio")) {
        const char *names[]={"qcom,bt-reset-gpio","qcom,wl-reset-gpio","qcom,bt-sw-ctrl-gpio",
            "qcom,bt-debug-gpio","qcom,xo-clk-gpio","qcom,btwake_gpio","qcom,bthostwake_gpio"};
        if(index>=5) add_property(names[index])->gpio=10+index;
        inject(GPIO_GET,index,-1,1,1,error);
    } else if(!strcmp(kind,"clock")) {add_clock();inject(CLK_GET,0,-1,1,1,error);}
    else if(!strcmp(kind,"clock-name")) {add_clock();inject(CLOCK_NAME,0,-1,1,1,error);}
    else if(!strcmp(kind,"alloc")) {
        if(index==3) add_clock();
        if(index==4) {add_clock();add_mbox(true,false);}
        inject(ALLOC,-1,-1,index,1,-ENOMEM);error=-ENOMEM;
    } else if(!strcmp(kind,"mbox")) {add_mbox(false,false);inject(MBOX_GET,0,-1,1,1,error);}
    else if(!strcmp(kind,"pdc-read")) {add_mbox(true,false);inject(PDC_READ,0,-1,1,1,error);}
    else if(!strcmp(kind,"pdc-send")) {add_mbox(true,false);inject(MBOX_SEND,0,-1,index,1,error);}
    else if(!strcmp(kind,"ipa-name")) {add_mbox(false,true);inject(IPA_NAME,0,-1,1,1,error);}
    else if(!strcmp(kind,"rfkill-alloc")) {inject(RFKILL_ALLOC,0,-1,1,1,-ENOMEM);error=-ENOMEM;}
    else if(!strcmp(kind,"sysfs")) {add_mbox(true,true);inject(FILE_CREATE,0,-1,1,1,error);}
    else if(!strcmp(kind,"rfkill-register")) {add_mbox(true,true);inject(RFKILL_REGISTER,0,-1,1,1,error);}
    else assert(!"unknown probe failure");
    assert(bt_power_probe(&device)==error);failures_observed();probe_clean();
    assert(bt_ioctl(NULL,BT_CMD_PWR_CTRL,1)==-EAGAIN && btpower_toggle_radio(NULL,false)==-EAGAIN);
    clear_failures();probe_ok();turn_on();finish();
}
static void malformed(const char *which)
{
    fixture(false);int expected=-EINVAL;
    if(!strcmp(which,"vreg-config")) property(&node,"qcom,bt-vdd-dig-config")->len=12;
    else if(!strcmp(which,"vreg-range")) {
        struct host_property *p=property(&node,"qcom,bt-vdd-dig-config");p->cells[0]=__builtin_bswap32(2000000);
    } else if(!strcmp(which,"pdc-empty")) {add_mbox(true,false);property(&node,"qcom,pdc_init_table")->count=0;}
    else if(!strcmp(which,"pdc-short")) {add_mbox(true,false);property(&node,"qcom,pdc_init_table")->len=-1;}
    else if(!strcmp(which,"pdc-no-mbox")) {add_mbox(true,false);property(&node,"mboxes")->present=false;}
    else if(!strcmp(which,"ipa-no-mbox")) add_property("qcom,vreg_ipa")->string="l11c";
    else if(!strcmp(which,"ipa-malformed")) {add_mbox(false,true);property(&node,"qcom,vreg_ipa")->string=NULL;expected=-EILSEQ;}
    else if(!strcmp(which,"required-reset")) property(&node,"qcom,bt-reset-gpio")->present=false;
    else if(!strcmp(which,"missing-clock-name")) add_property("clocks");
    else if(!strcmp(which,"no-match")) matched_data=NULL;
    else if(!strcmp(which,"converged")) {node.converged=true;expected=-EOPNOTSUPP;}
    else assert(!"unknown malformed case");
    assert(bt_power_probe(&device)==expected);probe_clean();
}
static void optional_supply(void)
{
    fixture(false);property(&node,"qcom,bt-vdd-ipa-2p2-supply")->present=false;probe_ok();
    assert(!regs[8].refs && !bt_power_pdata->vreg_info[8].reg && !bt_power_pdata->bt_chip_clk);
    assert(bt_power_src_status[BT_VDD_IPA_2p2]==PWR_SRC_NOT_AVAILABLE);
    turn_on();assert(!bt_ioctl(NULL,BT_CMD_PWR_CTRL,2));all_votes(false);
    assert(!bt_ioctl(NULL,BT_CMD_PWR_CTRL,1));all_votes(true);
    int out[BT_POWER_SRC_SIZE];assert(!bt_ioctl(NULL,BT_CMD_GETVAL_POWER_SRCS,(unsigned long)out));
    assert(out[BT_VDD_IPA_2p2_CURRENT]==PWR_SRC_NOT_AVAILABLE);
    for(int i=0;i<event_count;i++) assert(events[i].id!=8 || events[i].op>READ_ENABLED);
    finish();
}
static void signed_load(void)
{
    fixture(false);property(&node,"qcom,bt-vdd-io-config")->cells[2]=__builtin_bswap32(UINT32_MAX);
    probe_ok();assert(bt_power_pdata->vreg_info[0].load_curr==-1);turn_on();
    assert(!bt_ioctl(NULL,BT_CMD_PWR_CTRL,2));assert(!bt_ioctl(NULL,BT_CMD_PWR_CTRL,1));
    assert(!regs[0].load_calls);finish();assert(!regs[0].load_calls);
}
static void rfkill_case(void)
{
    assert(!btpower_toggle_radio(NULL,true));assert(btpower_toggle_radio(NULL,false)==-EAGAIN);
    assert(bt_ioctl(NULL,BT_CMD_PWR_CTRL,1)==-EAGAIN);fixture(true);probe_ok();
    struct btpower_platform_data wrong={0};assert(btpower_toggle_radio(&wrong,false)==-EINVAL);
    assert(btpower_toggle_radio(NULL,false)==-EINVAL);
    inject(ENABLE,4,-1,1,1,-EIO);
    assert(btpower_toggle_radio(bt_power_pdata,false)==-EIO);failures_observed();
    assert(!pwr_state && previous && bt_power_pdata->power_state_dirty);clear_failures();
    int before=event_count;assert(!btpower_toggle_radio(bt_power_pdata,true));
    /* Enable already unwound every tracked vote. An explicit OFF cleanup
     * must be idempotent, without adding a regulator disable reference.
     */
    assert(event_count==before && !bt_power_pdata->power_state_dirty);
    assert(!btpower_toggle_radio(bt_power_pdata,false));assert(pwr_state==1 && !previous);all_votes(true);
    assert(!bt_ioctl(NULL,BT_CMD_PWR_CTRL,2));all_votes(false);int io=io_events();
    assert(!btpower_toggle_radio(bt_power_pdata,false));all_votes(true);assert(pwr_state==1 && io==io_events());
    inject(DISABLE,4,-1,1,1,-EIO);
    assert(btpower_toggle_radio(bt_power_pdata,true)==-EIO);failures_observed();
    assert(pwr_state==1 && !previous && bt_power_pdata->power_state_dirty);clear_failures();
    /* Same cached ON state must restore the partially disabled rails. */
    assert(btpower_toggle_radio(bt_power_pdata,false)==-EIO);
    assert(bt_power_pdata->vreg_info[4].disable_uncertain);quarantine_check(4);
}
static void ioctl_case(void)
{
    fixture(false);probe_ok();int before=event_count;
    assert(bt_ioctl(NULL,BT_CMD_PWR_CTRL,3)==-EINVAL);
    assert(bt_ioctl(NULL,BT_CMD_PWR_CTRL,~0UL)==-EINVAL);
    assert(bluetooth_power(-1)==-EINVAL && bluetooth_power(3)==-EINVAL);
    assert(bt_power_vreg_set((enum bt_power_modes)3)==-EINVAL);
    assert(bt_ioctl(NULL,0xdead,0)==-ENOIOCTLCMD && event_count==before);
    assert(bt_ioctl(NULL,BT_CMD_PWR_CTRL,2)==-EINVAL && !pwr_state);
    assert(!bt_ioctl(NULL,BT_CMD_CHIPSET_VERS,0x6490));assert(btpower_get_chipset_version()==0x6490);
    assert(!bt_ioctl(NULL,BT_CMD_CHIPSET_VERS,0));assert(!btpower_get_chipset_version());
    char name[32];copy_error=1;assert(bt_ioctl(NULL,BT_CMD_GET_CHIPSET_ID,(unsigned long)name)==-EFAULT);
    copy_error=0;assert(!bt_ioctl(NULL,BT_CMD_GET_CHIPSET_ID,(unsigned long)name));assert(!strcmp(name,"qcom,qca6490"));
    assert(!bt_ioctl(NULL,BT_CMD_CHECK_SW_CTRL,0));inject(GPIO_INPUT,12,-1,1,1,-EIO);
    assert(bt_ioctl(NULL,BT_CMD_CHECK_SW_CTRL,0)==-EIO);failures_observed();clear_failures();
    bt_power_pdata->bt_gpio_sw_ctrl=0;gpio_values[0]=1;
    assert(!bt_ioctl(NULL,BT_CMD_CHECK_SW_CTRL,0));bt_power_pdata->bt_gpio_sw_ctrl=-EINVAL;
    assert(bt_ioctl(NULL,BT_CMD_CHECK_SW_CTRL,0)==-EINVAL);bt_power_pdata->bt_gpio_sw_ctrl=12;
    int out[BT_POWER_SRC_SIZE];copy_error=1;
    assert(bt_ioctl(NULL,BT_CMD_GETVAL_POWER_SRCS,(unsigned long)out)==-EFAULT);copy_error=0;
    turn_on();inject(READ_ENABLED,0,-1,1,1,-EIO);
    assert(!bt_ioctl(NULL,BT_CMD_GETVAL_POWER_SRCS,(unsigned long)out));failures_observed();
    assert(out[BT_VDD_IO_LDO_CURRENT]==DEFAULT_INVALID_VALUE);clear_failures();
    inject(READ_VOLTAGE,0,-1,1,1,-EIO);
    assert(!bt_ioctl(NULL,BT_CMD_GETVAL_POWER_SRCS,(unsigned long)out));failures_observed();
    assert(out[BT_VDD_IO_LDO_CURRENT]==-EIO);clear_failures();
#ifdef CONFIG_BT_SLIM
    assert(bt_ioctl(NULL,BT_CMD_SLIM_TEST,0)==-EINVAL);
    struct device slim={.platform_data=&caller_platform_data};assert(!btpower_register_slimdev(&slim));
    inject(CLK_ENABLE,99,-1,1,1,-EIO);assert(bt_ioctl(NULL,BT_CMD_SLIM_TEST,0)==-EIO);failures_observed();
    clear_failures();assert(!bt_ioctl(NULL,BT_CMD_SLIM_TEST,0));
#else
    assert(bt_ioctl(NULL,BT_CMD_SLIM_TEST,0)==-EOPNOTSUPP);
#endif
    finish();
}
static void ipa_case(void)
{
    fixture(false);add_mbox(false,true);probe_ok();
    inject(MBOX_SEND,0,-1,1,1,-ETIMEDOUT);
    assert(bt_ioctl(NULL,BT_CMD_SET_IPA_TCS_INFO,0)==-ETIMEDOUT);failures_observed();
    assert(!bt_power_pdata->ipa_config_done);clear_failures();
    assert(!bt_ioctl(NULL,BT_CMD_SET_IPA_TCS_INFO,0) && bt_power_pdata->ipa_config_done);
    assert(!strcmp(last_message,"{class: wlan_pdc, res: l11c.e, upval: 1}"));
    int before=mbox_sends;assert(!bt_ioctl(NULL,BT_CMD_SET_IPA_TCS_INFO,0) && before==mbox_sends);
    bt_power_remove(&device);probe_clean();probe_ok();
    assert(!bt_power_pdata->ipa_config_done);assert(!bt_ioctl(NULL,BT_CMD_SET_IPA_TCS_INFO,0));
    assert(mbox_sends==before+1);finish();
}
static void mailbox_case(void)
{
    fixture(false);add_mbox(false,true);probe_ok();int before=mbox_sends;
    assert(btpower_enable_ipa_vreg(NULL)==-EINVAL);
    assert(btpower_aop_set_vreg_param(bt_power_pdata,"l11c",(enum btpower_vreg_param)-1,BTPOWER_TCS_UP_SEQ,1)==-EINVAL);
    assert(btpower_aop_set_vreg_param(bt_power_pdata,"l11c",BTPOWER_VREG_ENABLE,(enum btpower_tcs_seq)-1,1)==-EINVAL);
    assert(btpower_aop_set_vreg_param(bt_power_pdata,NULL,BTPOWER_VREG_ENABLE,BTPOWER_TCS_UP_SEQ,1)==-EINVAL);
    char long_name[100];memset(long_name,'x',99);long_name[99]=0;
    assert(btpower_aop_set_vreg_param(bt_power_pdata,long_name,BTPOWER_VREG_ENABLE,BTPOWER_TCS_UP_SEQ,1)==-EMSGSIZE);
    assert(bt_aop_send_msg(bt_power_pdata,long_name)==-EMSGSIZE && mbox_sends==before);
    assert(bt_aop_send_msg(NULL,"x")==-EINVAL && bt_aop_send_msg(bt_power_pdata,NULL)==-EINVAL);
    assert(!bt_aop_send_msg(bt_power_pdata,"x") && !strcmp(last_message,"x"));
    assert(!bt_aop_pdc_reconfig(bt_power_pdata));finish();
}
static void regulator_helpers(void)
{
    fixture(false);probe_ok();struct bt_power_vreg_data absent={0};
    assert(!bt_vreg_enable(NULL) && !bt_vreg_enable(&absent));
    assert(!bt_vreg_enable_retention(NULL) && !bt_vreg_enable_retention(&absent));
    assert(!bt_vreg_disable(NULL) && !bt_vreg_disable(&absent));
    absent.reg=ERR_PTR(-EPROBE_DEFER);
    assert(bt_vreg_enable(&absent)==-EPROBE_DEFER);
    assert(bt_vreg_enable_retention(&absent)==-EPROBE_DEFER && bt_vreg_disable(&absent)==-EPROBE_DEFER);
    struct bt_power_vreg_data *v=&bt_power_pdata->vreg_info[0];
    v->min_vol=v->max_vol=0;v->load_curr=-1;assert(!bt_vreg_enable(v));
    assert(regs[0].enables==1 && !regs[0].voltage_calls && !regs[0].load_calls);
    assert(!bt_vreg_enable(v) && regs[0].enables==1);
    v->is_retention_supp=false;assert(!bt_vreg_enable_retention(v) && !v->is_retention);
    assert(!bt_vreg_disable(v) && !bt_vreg_disable(v));assert(regs[0].disables==1);finish();
}
static void remove_case(const char *which)
{
    fixture(true);add_mbox(true,true);
#ifdef CONFIG_MSM_BT_OOBS
    add_property("qcom,btwake_gpio")->gpio=15;
    add_property("qcom,bthostwake_gpio")->gpio=16;
#endif
    probe_ok();
    bool debug=!strcmp(which,"debug");if(debug) gpio_values[12]=0;
    turn_on();
#ifdef CONFIG_MSM_BT_OOBS
    assert(!bt_ioctl(&host_file,BT_CMD_OBS_SIGNAL_TASK,0));assert(atomic_load(&host_task.refs)==2);
    irq_delivery_on_free=true;
#endif
    bool uncertain=!strcmp(which,"disable-before") || !strcmp(which,"disable-after");
    int gpio=!strcmp(which,"reset")?10:(debug?13:14);
    if(uncertain) {
        disable_consumes_ref[4]=!strcmp(which,"disable-after");
        inject(DISABLE,4,-1,1,1,-EIO);
    } else if(!strcmp(which,"voltage")) inject(VOLTAGE,4,0,1,1,-EIO);
    else if(!strcmp(which,"load")) inject(LOAD,4,0,1,1,-EIO);
    else if(!strcmp(which,"normal") || !strcmp(which,"wrong-device")) {
        if(!strcmp(which,"wrong-device")) {
            struct platform_device other={0};bt_power_remove(&other);
            assert(probe_finished && bt_power_pdata && host_module.refs==1);all_votes(true);
        }
    } else {
        assert(gpio==10 || gpio==13 || !strcmp(which,"xo"));
        if(gpio==14) {
            assert(!btpower_set_xo_clk_gpio_state(true));
            inject(GPIO_OUTPUT,14,0,1,2,-EIO);
        } else inject(GPIO_OUTPUT,gpio,0,1,2,-EIO);
    }
    int signals=signal_calls;
    bt_power_remove(&device);release_devm(&device.dev);
    if(!strcmp(which,"normal") || !strcmp(which,"wrong-device")) {
        probe_clean();assert(!bt_release(NULL,&host_file));return;
    }
    assert(bt_power_pdata && bt_power_pdata->teardown_error==-EIO && !probe_finished);
    assert(bt_power_pdata->teardown_detached && !bt_power_pdata->bt_chip_clk && !managed_live);
    assert(device.dev.refs==1 && host_module.refs==1 && !file_owned && !rfkill_owned && !channel.refs);
    assert(!chip_clk.prepare_count && !irq_owned && signal_calls==signals);
#ifdef CONFIG_MSM_BT_OOBS
    assert(irq_delivery==1 && !bt_power_pdata->reftask_obs && !bt_power_pdata->reffilp_obs);
    assert(atomic_load(&host_task.refs)==1 && task_puts==1);
#endif
    assert(!bt_release(NULL,&host_file));
    if(uncertain) {
        failures_observed();
        assert(regs[4].enable_count==(!disable_consumes_ref[4]));
        int before=event_count;
        for(int i=0;i<3;i++) assert(bt_ioctl(NULL,BT_CMD_PWR_CTRL,0)==-EIO);
        assert(event_count==before);quarantine_check(4);return;
    }
    for(int i=0;i<9;i++) assert(!regs[i].enable_count && !regs[i].puts && regs[i].refs==1);
    if(gpio==10 || gpio==13 || !strcmp(which,"xo")) {
        assert(gpio_owned[gpio]);
        assert(bt_ioctl(NULL,BT_CMD_PWR_CTRL,0)==-EIO);
        assert(gpio_owned[gpio] && bt_power_pdata && host_module.refs==1);
    }
    failures_observed();clear_failures();
    assert(bt_ioctl(NULL,BT_CMD_PWR_CTRL,1)==-EIO && bt_ioctl(NULL,BT_CMD_SET_IPA_TCS_INFO,0)==-EIO);
    assert(bt_power_probe(&device)==-EBUSY);
    assert(!bt_ioctl(NULL,BT_CMD_PWR_CTRL,0));probe_clean();no_votes();
    probe_ok();turn_on();finish();
}
static void platform_case(const char *which)
{
    fixture(false);device.dev.of_node=NULL;
    if(!strcmp(which,"missing")) {
        device.dev.platform_data=NULL;assert(bt_power_probe(&device)==-ENODEV);
        assert(!bt_power_pdata && !nonmanaged_live && !probe_finished);device.dev.platform_data=&caller_platform_data;
    } else {
        struct btpower_platform_data original={.num_vregs=0,.bt_gpio_sys_rst=-EINVAL,
            .bt_gpio_sw_ctrl=-EINVAL,.bt_gpio_debug=-EINVAL,.xo_gpio_clk=-EINVAL};
        struct bt_power_vreg_data caller_vregs[1]={{.name="qcom,bt-vdd-io"}};
        original.vreg_info=caller_vregs;original.num_vregs=1;device.dev.platform_data=&original;
        if(!strcmp(which,"alloc")) {
            inject(ALLOC,0,-1,2,1,-ENOMEM);assert(bt_power_probe(&device)==-ENOMEM);failures_observed();
            assert(!bt_power_pdata && !nonmanaged_live && device.dev.platform_data==&original);
            assert(original.vreg_info==caller_vregs && !caller_vregs[0].reg);clear_failures();
        } else assert(!strcmp(which,"copy"));
        assert(!bt_power_probe(&device));assert(bt_power_pdata->pdev==&device && device.dev.platform_data==bt_power_pdata);
        assert(bt_power_pdata->vreg_info!=caller_vregs && original.vreg_info==caller_vregs);
        assert(!btpower_toggle_radio(bt_power_pdata,false));bt_power_remove(&device);
        assert(device.dev.platform_data==&original && !bt_power_pdata && !nonmanaged_live && !file_owned);
        device.dev.platform_data=&caller_platform_data;
    }
    template_unchanged();
}
static void duplicate_probe(void)
{
    fixture(false);probe_ok();struct btpower_platform_data *original=bt_power_pdata;
    int live=nonmanaged_live;assert(bt_power_probe(&device)==-EBUSY);
    assert(bt_power_pdata==original && probe_finished && nonmanaged_live==live);finish();
}
#ifdef CONFIG_MSM_BT_OOBS
static void observer_case(const char *which)
{
    fixture(true);add_property("qcom,btwake_gpio")->gpio=15;
    add_property("qcom,bthostwake_gpio")->gpio=16;probe_ok();turn_on();
    assert(bt_ioctl(NULL,BT_CMD_OBS_SIGNAL_TASK,0)==-EINVAL && atomic_load(&host_task.refs)==1);
    assert(!bt_ioctl(&host_file,BT_CMD_OBS_SIGNAL_TASK,0));assert(atomic_load(&host_task.refs)==2);
    int req=irq_requests;
    if(!strcmp(which,"same")) {
        for(int i=0;i<4;i++) assert(!bt_ioctl(&host_file,BT_CMD_OBS_SIGNAL_TASK,0));
        assert(atomic_load(&host_task.refs)==2 && task_puts==4);
        assert(!bt_release(NULL,&host_file));assert(atomic_load(&host_task.refs)==1 && task_puts==5);
    } else if(!strcmp(which,"replace")) {
        struct file other={0};current_task=&replacement_task;
        assert(!bt_ioctl(&other,BT_CMD_OBS_SIGNAL_TASK,0));
        assert(atomic_load(&host_task.refs)==1 && atomic_load(&replacement_task.refs)==2 && task_puts==1);
        assert(!bt_release(NULL,&host_file));assert(bt_power_pdata->reffilp_obs==&other);
        assert(btpower_host_wake_isr(272,bt_power_pdata)==IRQ_HANDLED && signal_pid==456);
        assert(!bt_release(NULL,&other));assert(atomic_load(&replacement_task.refs)==1 && task_puts==2);
    } else if(!strcmp(which,"close")) {
        struct file unrelated={0};assert(!bt_release(NULL,&unrelated));assert(atomic_load(&host_task.refs)==2);
        assert(!bt_release(NULL,&host_file));host_file.closed=true;
        int signals=signal_calls;assert(btpower_host_wake_isr(272,bt_power_pdata)==IRQ_HANDLED);
        assert(signal_calls==signals && !bt_power_pdata->reftask_obs && !bt_power_pdata->reffilp_obs);
        assert(!bt_release(NULL,&host_file));assert(task_puts==1 && atomic_load(&host_task.refs)==1);
    } else if(!strcmp(which,"dead") || !strcmp(which,"exiting") || !strcmp(which,"zombie")) {
        if(!strcmp(which,"dead")) host_task.alive=false;
        else if(!strcmp(which,"exiting")) host_task.flags=PF_EXITING;
        else host_task.exit_state=1;
        assert(btpower_host_wake_isr(272,bt_power_pdata)==IRQ_HANDLED && !signal_calls);
        assert(atomic_load(&host_task.refs)==2);
        assert(!bt_release(NULL,&host_file));assert(atomic_load(&host_task.refs)==1);
    } else if(!strcmp(which,"power-cycle")) {
        irq_delivery_on_free=true;
        assert(!bt_ioctl(NULL,BT_CMD_PWR_CTRL,0));assert(atomic_load(&host_task.refs)==2);
        assert(irq_delivery==1 && signal_calls==1);turn_on();
        assert(btpower_host_wake_isr(272,bt_power_pdata)==IRQ_HANDLED && signal_calls==2);
        assert(!bt_release(NULL,&host_file));
    } else assert(!"unknown observer case");
    assert(irq_requests==req || !strcmp(which,"power-cycle"));
    int signals=signal_calls;assert(btpower_host_wake_isr(272,bt_power_pdata)==IRQ_HANDLED && signal_calls==signals);
    finish();
}
static _Atomic bool mutation_started,mutation_finished;
static bool mutation_replace;
static struct file mutation_file;
static void *observer_irq_thread(void *unused)
{assert(btpower_host_wake_isr(272,bt_power_pdata)==IRQ_HANDLED);return NULL;}
static void *observer_mutation_thread(void *unused)
{
    atomic_store(&mutation_started,true);
    if(mutation_replace) assert(!bt_ioctl(&mutation_file,BT_CMD_OBS_SIGNAL_TASK,0));
    else assert(!bt_release(NULL,&host_file));
    atomic_store(&mutation_finished,true);return NULL;
}
static void observer_race(const char *which)
{
    fixture(true);add_property("qcom,btwake_gpio")->gpio=15;
    add_property("qcom,bthostwake_gpio")->gpio=16;probe_ok();turn_on();
    assert(!bt_ioctl(&host_file,BT_CMD_OBS_SIGNAL_TASK,0));
    mutation_replace=!strcmp(which,"replace");assert(mutation_replace || !strcmp(which,"close"));
    current_task=&replacement_task;send_blocked=true;
    pthread_t irq_thread,mutation_thread;assert(!pthread_create(&irq_thread,NULL,observer_irq_thread,NULL));
    pthread_mutex_lock(&send_mutex);
    while(!send_entered) pthread_cond_wait(&send_condition,&send_mutex);
    pthread_mutex_unlock(&send_mutex);
    assert(!pthread_create(&mutation_thread,NULL,observer_mutation_thread,NULL));
    while(!atomic_load(&mutation_started)) { /* bounded by the case process deadline */ }
    assert(!atomic_load(&mutation_finished) && atomic_load(&host_task.refs)==2);
    pthread_mutex_lock(&send_mutex);send_continue=true;pthread_cond_broadcast(&send_condition);pthread_mutex_unlock(&send_mutex);
    assert(!pthread_join(irq_thread,NULL) && !pthread_join(mutation_thread,NULL));
    assert(atomic_load(&mutation_finished) && signal_pid==123 && atomic_load(&host_task.refs)==1);
    send_blocked=false;int signals=signal_calls;
    assert(btpower_host_wake_isr(272,bt_power_pdata)==IRQ_HANDLED);
    if(mutation_replace) {
        assert(signal_calls==signals+1 && signal_pid==456 && atomic_load(&replacement_task.refs)==2);
        assert(!bt_release(NULL,&mutation_file));
    } else assert(signal_calls==signals);
    finish();
}
static void oobs_case(const char *which)
{
    fixture(true);add_property("qcom,btwake_gpio")->gpio=15;
    add_property("qcom,bthostwake_gpio")->gpio=16;probe_ok();
    if(!strcmp(which,"map") || !strcmp(which,"irq")) {
        inject(!strcmp(which,"map")?IRQ_MAP:IRQ_REQUEST,!strcmp(which,"map")?16:272,-1,1,1,-EIO);
        assert(bt_ioctl(NULL,BT_CMD_PWR_CTRL,1)==-EIO);failures_observed();
        assert(!irq_owned && !irq_frees && !gpio_values[15] && bt_power_pdata->power_state_dirty);
        clear_failures();turn_on();
    } else {
        turn_on();int req=irq_requests;assert(!bt_configure_wakeup_gpios(1) && req==irq_requests);
        assert(btpower_host_wake_isr(272,bt_power_pdata)==IRQ_HANDLED && !signal_calls);
        struct file filp={0};assert(!bt_ioctl(&filp,BT_CMD_OBS_SIGNAL_TASK,0));
        assert(bt_power_pdata->reftask_obs==&host_task && bt_power_pdata->reffilp_obs==&filp);
        gpio_values[16]=1;assert(btpower_host_wake_isr(272,bt_power_pdata)==IRQ_HANDLED);
        assert(signal_calls==1 && signal_value==1);
        inject(SIGNAL_SEND,0,-1,1,1,-ESRCH);assert(btpower_host_wake_isr(272,bt_power_pdata)==IRQ_HANDLED);
        failures_observed();clear_failures();
        int output=gpio_outputs[15];
        assert(!bt_ioctl(NULL,BT_CMD_OBS_VOTE_CLOCK,BTPOWER_OBS_CLK_ON));
        assert(!bt_ioctl(NULL,BT_CMD_OBS_VOTE_CLOCK,BTPOWER_OBS_CLK_OFF));assert(gpio_outputs[15]==output);
        assert(!bt_ioctl(NULL,BT_CMD_OBS_VOTE_CLOCK,BTPOWER_OBS_DEV_OFF) && !gpio_values[15]);
        assert(!bt_ioctl(NULL,BT_CMD_OBS_VOTE_CLOCK,BTPOWER_OBS_DEV_ON) && gpio_values[15]);
        assert(bt_ioctl(NULL,BT_CMD_OBS_VOTE_CLOCK,99)==-EINVAL);
        bt_power_pdata->bt_gpio_dev_wake=-EINVAL;assert(bt_ioctl(NULL,BT_CMD_OBS_VOTE_CLOCK,1)==-EIO);
        bt_power_pdata->bt_gpio_dev_wake=15;
    }
    int requests=irq_requests;assert(!bt_ioctl(NULL,BT_CMD_PWR_CTRL,2));assert(!bt_ioctl(NULL,BT_CMD_PWR_CTRL,1));
    assert(irq_requests==requests && irq_owned && bt_power_pdata->host_wake_irq_requested);
    finish();assert(irq_frees==1 && !gpio_values[15]);
}
#endif
static void slim_reference_case(const char *which)
{
    struct device slim={0},other={0};
    if(!strcmp(which,"no-provider")) {
        assert(btpower_register_slimdev(&slim)==-EPROBE_DEFER && !slim.refs);
        assert(!btpower_unregister_slimdev(&slim));
        assert(btpower_register_slimdev(NULL)==-EINVAL);
        assert(btpower_unregister_slimdev(NULL)==-EINVAL);
        return;
    }
    fixture(true);probe_ok();int calls=power_calls;
    if(!strcmp(which,"not-published")) {
        probe_finished=false;
        assert(btpower_register_slimdev(&slim)==-EPROBE_DEFER && !slim.refs);
        probe_finished=true;
    } else {
        assert(!btpower_register_slimdev(&slim) && slim.refs==1 && !pwr_state);
        assert(!btpower_register_slimdev(&slim) && slim.refs==1);
        if(!strcmp(which,"same-owner")) {
            assert(btpower_register_slimdev(&other)==-EBUSY && !other.refs);
            assert(btpower_unregister_slimdev(&other)==-ENODEV && slim.refs==1);
            assert(!btpower_unregister_slimdev(&slim) && !slim.refs);
            assert(!btpower_unregister_slimdev(&slim));
        } else if(!strcmp(which,"power-remove")) {
            finish();assert(!slim.refs && !btpower_unregister_slimdev(&slim));
            return;
        } else if(!strcmp(which,"teardown-pending")) {
            bt_power_pdata->teardown_pending=true;
            assert(btpower_register_slimdev(&other)==-EPROBE_DEFER && !other.refs);
            assert(!btpower_unregister_slimdev(&slim) && !slim.refs);
            bt_power_pdata->teardown_pending=false;
        } else assert(0);
    }
    assert(power_calls==calls);finish();
}
int main(int argc,char **argv)
{
    assert(argc==2);(void)bt_class;(void)bt_major;int rail,stage,error,index;char kind[40];
    if(sscanf(argv[1],"enable-%d-%d",&rail,&stage)==2) {assert(rail>=0 && rail<9 && stage>=0 && stage<3);enable_failure(rail,stage);}
    else if(sscanf(argv[1],"disable-%d-%d",&rail,&stage)==2) {assert(rail>=0 && rail<9 && stage>=0 && stage<3);disable_failure(rail,stage);}
    else if(sscanf(argv[1],"retention-%d-%d",&rail,&stage)==2) {assert(rail>=0 && rail<9 && stage>=0 && stage<2);retention_failure(rail,stage,false);}
    else if(sscanf(argv[1],"wake-%d-%d",&rail,&stage)==2) {assert(rail>=0 && rail<9 && stage>=0 && stage<2);retention_failure(rail,stage,true);}
    else if(sscanf(argv[1],"probe:%39[^:]:%d:%d",kind,&index,&error)==3) probe_failure(kind,index,error);
    else if(!strncmp(argv[1],"secondary:",10)) secondary_failure(argv[1]+10);
    else if(!strncmp(argv[1],"gpio:",5)) gpio_failure(argv[1]+5);
    else if(!strncmp(argv[1],"sequence:",9)) sequence(argv[1]+9);
    else if(!strncmp(argv[1],"clock:",6)) clock_case(argv[1]+6);
    else if(!strncmp(argv[1],"malformed:",10)) malformed(argv[1]+10);
    else if(!strncmp(argv[1],"platform:",9)) platform_case(argv[1]+9);
    else if(!strncmp(argv[1],"remove:",7)) remove_case(argv[1]+7);
    else if(!strcmp(argv[1],"optional-supply")) optional_supply();
    else if(!strcmp(argv[1],"signed-load")) signed_load();
    else if(!strcmp(argv[1],"rfkill")) rfkill_case();
    else if(!strcmp(argv[1],"ioctl")) ioctl_case();
    else if(!strcmp(argv[1],"ipa")) ipa_case();
    else if(!strcmp(argv[1],"mailbox")) mailbox_case();
    else if(!strcmp(argv[1],"regulator-helpers")) regulator_helpers();
    else if(!strcmp(argv[1],"duplicate-probe")) duplicate_probe();
    else if(!strncmp(argv[1],"slim-ref:",9)) slim_reference_case(argv[1]+9);
#ifdef CONFIG_MSM_BT_OOBS
    else if(!strncmp(argv[1],"oobs:",5)) oobs_case(argv[1]+5);
    else if(!strncmp(argv[1],"observer:",9)) observer_case(argv[1]+9);
    else if(!strncmp(argv[1],"observer-race:",14)) observer_race(argv[1]+14);
#endif
    else assert(!"unknown test case");
    assert(!bt_power_lock.held && !managed_live);
    if(quarantine_expected) {
        assert(bt_power_pdata && nonmanaged_live==2 && host_module.refs==1 && device.dev.refs==1);
        assert(bt_power_pdata->vreg_info[quarantine_rail].disable_uncertain);
    } else assert(!nonmanaged_live && !host_module.refs && !device.dev.refs);
    puts("ok");return 0;
}
"""


def production_unit(features):
    text = DRIVER.read_text()
    constants = "\n".join(re.findall(r"^#define (?:PWR_SRC_\w+|DEFAULT_INVALID_VALUE|"
                                          r"BTPOWER_MBOX_\w+|XO_CLK_RETRY_COUNT_MAX|MAX_PROP_SIZE)\b.*$",
                                          text, re.M)) + "\n"
    data = ""
    for signature in ("enum btpower_vreg_param {", "enum btpower_tcs_seq {", "enum power_src_pos {",
                      "static struct bt_power bt_vreg_info_wcn399x = {",
                      "static struct bt_power_vreg_data bt_vregs_info_qca6490[] = {",
                      "static struct bt_power bt_vreg_info_qca6490 = {",
                      "static const struct of_device_id bt_power_match_table[] = {"):
        data += production_function(text, signature).rstrip() + ";\n"
    globals_start = text.index("static int bt_power_src_status[")
    globals_end = text.index("#ifdef CONFIG_MSM_BT_OOBS", globals_start)
    globals_text = text[globals_start:globals_end]
    bodies = "static int bt_power_vreg_set(enum bt_power_modes mode);\n"
    bodies += "static int btpower_enable_ipa_vreg(struct btpower_platform_data *pdata);\n"
    bodies += "static void bt_power_teardown_finish_locked(void);\n"
    signatures = []
    if features:
        signatures += ["static void btpower_uart_transport_locked(", "static void btpower_observer_clear(",
                       "static int btpower_observer_set(", "static irqreturn_t btpower_host_wake_isr("]
    signatures += ["static int bt_vreg_enable(", "static int bt_vreg_enable_retention(",
                   "static int bt_vreg_disable(", "static int bt_clk_enable(", "static int bt_clk_disable(",
                   "static int btpower_set_xo_clk_gpio_state("]
    if features:
        signatures += ["static int bt_configure_wakeup_gpios("]
    signatures += ["static int bt_configure_gpios(", "static bool bt_power_resources_held(",
                   "static int bt_power_owner_get(", "static void bt_power_owner_put_if_idle(",
                   "static int bluetooth_power(",
                   "static int btpower_toggle_radio("]
    for signature in signatures:
        bodies += production_function(text, signature)
    bodies += production_function(text, "static const struct rfkill_ops btpower_rfkill_ops = {").rstrip() + ";\n"
    bodies += production_function(text, "static ssize_t extldo_show(") + "static DEVICE_ATTR_RO(extldo);\n"
    for signature in ("static int btpower_rfkill_probe(", "static void btpower_rfkill_remove(",
                      "static int bt_dt_parse_vreg_info(", "static int bt_dt_parse_clk_info(",
                      "static int bt_power_vreg_get(", "static int bt_power_vreg_set(",
                      "static void bt_power_vreg_put(", "static int bt_dt_parse_gpio_info(",
                      "static int bt_power_populate_dt_pinfo(", "static inline bool bt_is_converged_dt(",
                      "static int bt_power_pdc_init_params(", "static int bt_power_probe(",
                      "static void bt_power_teardown_finish_locked(", "static void bt_power_remove(",
                      "int btpower_register_slimdev(", "int btpower_unregister_slimdev(",
                      "int btpower_get_chipset_version(", "static void  set_pwr_srcs_status(",
                      "static void  set_gpios_srcs_status(", "static long bt_ioctl_locked(",
                      "static long bt_ioctl(", "static int bt_release(",
                      "int bt_aop_send_msg(", "int bt_aop_pdc_reconfig(",
                      "int btpower_aop_mbox_init(", "static int btpower_aop_set_vreg_param(",
                      "static int btpower_enable_ipa_vreg("):
        bodies += production_function(text, signature)
    return PREFIX + without_includes(HEADER.read_text()) + constants + data + globals_text + SHIM + bodies + CASES


REGULATOR_CORE_SHIM = r"""
#include <assert.h>
#include <errno.h>
#include <stdbool.h>
#include <stdio.h>
#include <string.h>
#define lockdep_assert_held_once(x) ((void)0)
#define rdev_err(...) ((void)0)
#define WARN(condition,...) ((bool)(condition))
#define REGULATOR_CHANGE_STATUS 1
#define REGULATOR_EVENT_PRE_DISABLE 1
#define REGULATOR_EVENT_ABORT_DISABLE 2
#define REGULATOR_EVENT_DISABLE 3
#define NOTIFY_STOP_MASK 0x8000
#define PM_SUSPEND_ON 0
struct regulator;
struct constraints {bool always_on;};
struct regulator_dev {
    int id,use_count;struct constraints *constraints;
    struct {int n_coupled;} coupling_desc;struct regulator *supply;
};
struct regulator {struct regulator_dev *rdev;int enable_count,uA_load;};
static int stage,provider_calls,balance_calls,load_calls;
static bool regulator_ops_is_valid(struct regulator_dev *dev,int op) {assert(op==1);return true;}
static int _notifier_call_chain(struct regulator_dev *dev,int event,void *data) {assert(!data);return 0;}
static int _regulator_do_disable(struct regulator_dev *dev)
{provider_calls++;return (stage==0 && dev->id==0) || (stage==3 && dev->id==1)?-EIO:0;}
static int drms_uA_update(struct regulator_dev *dev) {load_calls++;return stage==1?-EIO:0;}
static int regulator_balance_voltage(struct regulator_dev *dev,int state)
{assert(!state);balance_calls++;return stage==2?-EIO:0;}
"""

REGULATOR_CORE_CASES = r"""
int main(int argc,char **argv)
{
    assert(argc==2);struct constraints constraints={0};
    struct regulator_dev dev={.id=0,.use_count=1,.constraints=&constraints};
    struct regulator consumer={.rdev=&dev,.enable_count=1};
    struct regulator_dev supply_dev={.id=1,.use_count=1,.constraints=&constraints};
    struct regulator supply={.rdev=&supply_dev,.enable_count=1};
    if(!strcmp(argv[1],"provider-before")) stage=0;
    else if(!strcmp(argv[1],"load-after")) {stage=1;consumer.uA_load=1000;}
    else if(!strcmp(argv[1],"balance-after")) {stage=2;dev.coupling_desc.n_coupled=2;}
    else {assert(!strcmp(argv[1],"supply-after"));stage=3;dev.supply=&supply;}
    assert(_regulator_disable(&consumer)==-EIO);
    assert(consumer.enable_count==(stage==0) && dev.use_count==(stage==0));
    if(stage==1) assert(load_calls==1);
    if(stage==2) assert(balance_calls==1);
    if(stage==3) assert(provider_calls==2 && supply.enable_count==1);
    puts("ok");return 0;
}
"""


class BtpowerNativeTest(NativeTest):
    """Preserve the exact failing generated TU/binary before NativeTest cleanup."""
    @classmethod
    def preserve_failure(cls, case):
        destination = os.environ.get("LIUQIN_BT_TEST_EVIDENCE")
        if not destination or not hasattr(cls, "tmp"):
            return
        folder = Path(destination)
        folder.mkdir(parents=True, exist_ok=True)
        name = re.sub(r"[^A-Za-z0-9_.-]", "_", case)
        shutil.copytree(cls.tmp.name, folder / f"{cls.__name__}-{name}")

    @classmethod
    def setUpClass(cls):
        source = production_unit(cls.features)
        cls.generated_sha256 = hashlib.sha256(source.encode()).hexdigest()
        flags = ["-Werror", "-Wno-unused-function", "-Wno-unused-parameter",
                 "-Wno-missing-field-initializers", "-fno-pie", "-no-pie", "-pthread"]
        if cls.features:
            flags += ["-DCONFIG_MSM_BT_OOBS=1", "-DCONFIG_BT_SLIM=1"]
        cls.host_flags = flags
        try:
            cls.compile(source, "liuqin-btpower-safety-", extra_flags=flags)
        except Exception:
            cls.preserve_failure("compile")
            raise

    def check(self, case):
        try:
            super().check(case)
        except Exception:
            self.preserve_failure(case)
            raise


class BtpowerProductionTests(BtpowerNativeTest, unittest.TestCase):
    features = True


class BtpowerWithoutOptionalFeaturesTests(BtpowerNativeTest, unittest.TestCase):
    features = False


class BtpowerRegulatorCoreContractTests(BtpowerNativeTest, unittest.TestCase):
    """Execute the exact core contract that forbids a blind disable retry."""
    @classmethod
    def setUpClass(cls):
        text = (KERNEL / "drivers/regulator/core.c").read_text()
        source = REGULATOR_CORE_SHIM
        source += production_function(text, "static int _regulator_handle_consumer_disable(")
        source += production_function(text, "static int _regulator_disable(")
        source += REGULATOR_CORE_CASES
        cls.generated_sha256 = hashlib.sha256(source.encode()).hexdigest()
        cls.host_flags = ["-Werror", "-Wno-unused-parameter", "-fno-pie", "-no-pie"]
        try:
            cls.compile(source, "liuqin-btpower-core-contract-", extra_flags=cls.host_flags)
        except Exception:
            cls.preserve_failure("compile")
            raise


def add_case(cls, name, case):
    def test(self):
        self.check(case)
    test.__name__ = name
    test.__doc__ = "Actual production C: " + case
    setattr(cls, name, test)


for rail in range(9):
    for stage, operation in enumerate(("voltage", "load", "enable")):
        add_case(BtpowerProductionTests, f"test_enable_rail_{rail}_{operation}_failure", f"enable-{rail}-{stage}")
    for stage, operation in enumerate(("disable", "voltage", "load")):
        add_case(BtpowerProductionTests, f"test_disable_rail_{rail}_{operation}_failure", f"disable-{rail}-{stage}")
    for stage, operation in enumerate(("voltage", "load")):
        add_case(BtpowerProductionTests, f"test_retention_rail_{rail}_{operation}_rollback", f"retention-{rail}-{stage}")
        add_case(BtpowerProductionTests, f"test_wake_rail_{rail}_{operation}_rollback", f"wake-{rail}-{stage}")
    for error, label in ((-517, "deferred"), (-5, "real_error")):
        add_case(BtpowerProductionTests, f"test_probe_supply_{rail}_{label}_retry", f"probe:reg:{rail}:{error}")

for gpio in range(7):
    for error, label in ((-517, "deferred"), (-22, "malformed")):
        add_case(BtpowerProductionTests, f"test_probe_gpio_{gpio}_{label}_retry", f"probe:gpio:{gpio}:{error}")

for kind, index, error in (("clock", 0, -517), ("clock", 0, -5), ("clock-name", 0, -22),
                           ("mbox", 0, -517), ("mbox", 0, -5), ("pdc-read", 0, -22),
                           ("ipa-name", 0, -84), ("rfkill-alloc", 0, -12),
                           ("sysfs", 0, -5), ("rfkill-register", 0, -5)):
    add_case(BtpowerProductionTests, f"test_probe_{kind.replace('-', '_')}_{abs(error)}_cleanup_retry",
             f"probe:{kind}:{index}:{error}")
for index in range(1, 5):
    add_case(BtpowerProductionTests, f"test_probe_allocation_{index}_cleanup_retry", f"probe:alloc:{index}:-12")
for index in range(1, 4):
    add_case(BtpowerProductionTests, f"test_pdc_message_{index}_failure_cleanup_retry", f"probe:pdc-send:{index}:-110")

for which in ("failed-enable-votes", "failed-enable-disable", "retention-rollback", "wake-rollback"):
    add_case(BtpowerProductionTests, f"test_secondary_{which.replace('-', '_')}_preserves_first_error", f"secondary:{which}")
for which in ("reset-request", "reset-low", "reset-high", "xo-request-on", "xo-request-off", "xo-high", "xo-low",
              "sw-input", "debug-request", "debug-high", "reset-off", "debug-off"):
    add_case(BtpowerProductionTests, f"test_gpio_{which.replace('-', '_')}_failure_cleanup_retry", f"gpio:{which}")
for which in ("wlan-on", "wlan-off", "wlan-rising", "wlan-falling", "optional-gpios", "gpio-zero"):
    add_case(BtpowerProductionTests, f"test_original_sequence_{which.replace('-', '_')}_and_retention_wake", f"sequence:{which}")
for which in ("enable", "invalid", "idempotent"):
    add_case(BtpowerProductionTests, f"test_clock_{which}", f"clock:{which}")
for which in ("vreg-config", "vreg-range", "pdc-empty", "pdc-short", "pdc-no-mbox", "ipa-no-mbox",
              "ipa-malformed", "required-reset", "missing-clock-name", "no-match", "converged"):
    add_case(BtpowerProductionTests, f"test_reject_{which.replace('-', '_')}_without_fake_probe_success", f"malformed:{which}")
for which in ("missing", "alloc", "copy"):
    add_case(BtpowerProductionTests, f"test_platform_data_{which}", f"platform:{which}")
for which in ("map", "irq", "protocol"):
    add_case(BtpowerProductionTests, f"test_oobs_{which}_without_UART_takeover", f"oobs:{which}")
for which in ("normal", "wrong-device", "disable-before", "disable-after", "voltage", "load", "reset", "debug", "xo"):
    add_case(BtpowerProductionTests, f"test_remove_{which.replace('-', '_')}_resource_lifetime", f"remove:{which}")
for which in ("same", "replace", "close", "dead", "exiting", "zombie", "power-cycle"):
    add_case(BtpowerProductionTests, f"test_observer_{which.replace('-', '_')}_owned_task_lifetime", f"observer:{which}")
for which in ("replace", "close"):
    add_case(BtpowerProductionTests, f"test_observer_ISR_{which}_serialization", f"observer-race:{which}")
for case in ("optional-supply", "signed-load", "rfkill", "ioctl", "ipa", "mailbox", "regulator-helpers", "duplicate-probe"):
    add_case(BtpowerProductionTests, "test_" + case.replace("-", "_"), case)
for case in ("no-provider", "not-published", "same-owner", "power-remove", "teardown-pending"):
    add_case(BtpowerProductionTests, "test_slim_reference_" + case.replace("-", "_"), "slim-ref:" + case)

for case in ("optional-supply", "signed-load", "rfkill", "ioctl", "ipa", "regulator-helpers", "sequence:wlan-off"):
    add_case(BtpowerWithoutOptionalFeaturesTests, "test_" + re.sub(r"[^a-z0-9]", "_", case), case)
for which in ("normal", "disable-before", "disable-after", "voltage", "load", "reset", "debug", "xo"):
    add_case(BtpowerWithoutOptionalFeaturesTests, f"test_remove_{which.replace('-', '_')}_resource_lifetime", f"remove:{which}")
for which in ("provider-before", "load-after", "balance-after", "supply-after"):
    add_case(BtpowerRegulatorCoreContractTests, "test_" + which.replace("-", "_"), which)


if __name__ == "__main__":
    unittest.main(failfast=True, verbosity=2)
