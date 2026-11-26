#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-only
"""Execute actual module-init failure control flow; no modules/devices loaded."""
import unittest

from qseecom_test_support import KERNEL, NativeTest, production_function

SHIM = r"""
#include <assert.h>
#include <errno.h>
#include <stdbool.h>
#include <stdlib.h>
#include <stdio.h>
#include <string.h>
#define noinline
#define GFP_KERNEL 0
#define pr_warn(...) ((void)0)
#define pr_err(...) ((void)0)
#define mod_stat_add_long(...) ((void)0)
#define mod_stat_inc(...) ((void)0)
#define for_class_mod_mem_type(type,cls) for (int type=0; type<3; type++)
enum {MOD_INIT_TEXT,MOD_INIT_DATA,MOD_INIT_RODATA};
enum {MODULE_STATE_COMING,MODULE_STATE_LIVE,MODULE_STATE_GOING};
struct module_memory {char *base;size_t size;};
struct module {struct module_memory mem[3];int state;bool async_probe_requested;const char *name;int (*init)(void);
    struct {int kobj;} mkobj;};
struct mod_initfree {char *init_text,*init_data,*init_rodata;int node;};
static int module_notify_list,module_mutex,module_wq,init_free_list,init_free_wq;
static int alloc_count,fail_alloc,init_errno,init_calls,ctors,live_notifications,going_notifications,wakeups,
    module_puts,klp_going,ftrace_releases,modules_freed,uevents,synced,scheduled,stack_dumps,notes,mutex_depth;
static bool exports_present=true;
static struct mod_initfree *deferred_free;
static char events[128];static unsigned event_count;
static void event(char c){assert(event_count<sizeof(events)-1);events[event_count++]=c;}
static void *kmalloc(size_t n,int g){(void)g;if(fail_alloc)return NULL;alloc_count++;return calloc(1,n);}
static void kfree(void *p){assert(p&&alloc_count);alloc_count--;free(p);event('f');}
static int init_callback(void){init_calls++;return init_errno;}
static int do_one_initcall(int (*fn)(void)){return fn();}
static void do_mod_ctors(struct module *m){assert(m->state==MODULE_STATE_COMING);ctors++;}
static bool liuqin_usbmod_interesting(const char *name){return !strcmp(name,"vendor_probe");}
static void liuqin_fb_note_module(const char *name,int err){assert(!strcmp(name,"vendor_probe")&&err==init_errno&&err<0);notes++;}
static void synchronize_rcu(void){assert(!live_notifications);event('r');}
static void module_put(struct module *m){assert(m);module_puts++;event('p');}
static int blocking_notifier_call_chain(int *list,int state,struct module *m)
{assert(list==&module_notify_list&&m->state==state);if(state==MODULE_STATE_LIVE){live_notifications++;event('l');}
 else{assert(state==MODULE_STATE_GOING);going_notifications++;event('g');}return 0;}
static void klp_module_going(struct module *m){assert(m->state==MODULE_STATE_GOING);klp_going++;event('k');}
static void ftrace_release_mod(struct module *m){assert(m->state==MODULE_STATE_GOING);ftrace_releases++;event('t');}
static void free_module(struct module *m){assert(m->state==MODULE_STATE_GOING&&!live_notifications);modules_freed++;exports_present=false;event('x');}
static void wake_up_all(int *w){assert(w==&module_wq);wakeups++;event('w');}
#define KOBJ_ADD 1
static void kobject_uevent(int *k,int reason){assert(reason==KOBJ_ADD);uevents++;}
static void async_synchronize_full(void){synced++;}
static void ftrace_free_mem(struct module *m,char *start,char *end){assert(start<end);}
static void mutex_lock(int *m){assert(m==&module_mutex&&!mutex_depth);mutex_depth=1;}
static void mutex_unlock(int *m){assert(m==&module_mutex&&mutex_depth);mutex_depth=0;}
static void trim_init_extable(struct module *m){(void)m;}
static void module_enable_ro(struct module *m,bool strict){assert(strict);}
static void trace_android_vh_set_mod_perm_after_init(struct module *m){(void)m;}
static void mod_tree_remove_init(struct module *m){(void)m;}
static void module_arch_freeing_init(struct module *m){(void)m;}
static bool llist_add(int *node,int *list)
{assert(list==&init_free_list);deferred_free=(struct mod_initfree*)((char*)node-__builtin_offsetof(struct mod_initfree,node));return true;}
static void schedule_work(int *work){assert(work==&init_free_wq);scheduled++;}
static void dump_stack(void){stack_dumps++;}
"""

CASES = r"""
int main(int argc,char **argv)
{
    assert(argc==2);static char area[3][16];struct module m={.state=MODULE_STATE_COMING,.name="vendor_probe",.init=init_callback};
    for(int i=0;i<3;i++)m.mem[i]=(struct module_memory){area[i],16};
    if(!strcmp(argv[1],"negative-error")) {
        assert(argc==2);init_errno=-EIO;
        assert(do_init_module(&m)==-EIO);
        assert(m.state==MODULE_STATE_GOING&&!exports_present&&modules_freed==1&&going_notifications==1);
        assert(!alloc_count&&!live_notifications&&!uevents&&!scheduled&&!deferred_free&&notes==1);
        assert(!strcmp(events,"frpgktxw"));
    } else if(!strcmp(argv[1],"deferred-init-error")) {
        init_errno=-517;
        assert(do_init_module(&m)==-517&&m.state==MODULE_STATE_GOING&&notes==1&&!exports_present);
        assert(!alloc_count&&!live_notifications&&!uevents);
    } else if(!strcmp(argv[1],"allocation-error")) {
        fail_alloc=true;
        assert(do_init_module(&m)==-ENOMEM&&!init_calls&&!ctors&&!notes&&!alloc_count&&!exports_present);
        assert(!strcmp(events,"rpgktxw"));
    } else if(!strcmp(argv[1],"successful-init")) {
        assert(do_init_module(&m)==0&&m.state==MODULE_STATE_LIVE&&exports_present);
        assert(live_notifications==1&&!going_notifications&&!modules_freed&&!notes&&uevents==1&&synced==1);
        assert(init_calls==1&&ctors==1&&scheduled==1&&deferred_free&&alloc_count==1&&!mutex_depth);
        kfree(deferred_free);assert(!alloc_count);
    } else if(!strcmp(argv[1],"no-init-callback")) {
        m.init=NULL;m.async_probe_requested=true;
        assert(!do_init_module(&m)&&!init_calls&&ctors==1&&live_notifications==1&&exports_present&&!synced);
        kfree(deferred_free);
    } else if(!strcmp(argv[1],"positive-upstream-convention")) {
        init_errno=1;
        assert(!do_init_module(&m)&&m.state==MODULE_STATE_LIVE&&stack_dumps==1);
        assert(!going_notifications&&!modules_freed);kfree(deferred_free);
    } else assert(!"unknown test");
    puts("ok");return 0;
}
"""


class KernelModuleInitFailureTests(NativeTest, unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        source = (KERNEL / "kernel/module/main.c").read_text()
        function = production_function(source, "static noinline int do_init_module(")
        cls.compile(SHIM + function + CASES, "liuqin-kernel-module-init-error-")

    def test_negative_errno_withdraws_exports_and_never_publishes_LIVE(self): self.check("negative-error")
    def test_EPROBE_DEFER_not_fabricated_into_success(self): self.check("deferred-init-error")
    def test_alloc_error_uses_only_owned_teardown(self): self.check("allocation-error")
    def test_success_maintains_original_live_notification_and_init_free(self): self.check("successful-init")
    def test_no_init_and_async_case_unchanged(self): self.check("no-init-callback")
    def test_positive_upstream_return_convention_unchanged(self): self.check("positive-upstream-convention")


if __name__ == "__main__":
    unittest.main()
