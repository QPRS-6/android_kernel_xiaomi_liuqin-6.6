#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-only
"""Production mem-buf owned callback lifetime and release-failure tests.

Callbacks and buffers here are host fixtures. A failed callback must return an
error to the exporter so backing secure memory is not reclaimed as success.
"""
import unittest

from test_geni_binding import function_source
from qseecom_test_support import KERNEL, NativeTest

SHIM = r"""
#include <assert.h>
#include <errno.h>
#include <stdbool.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#define GFP_KERNEL 0
#define MEM_BUF_WRAPPER_FLAG_LENDSHARE 1
#define MEM_BUF_WRAPPER_FLAG_ACCEPT 2
#define ERR_PTR(e) ((void *)(intptr_t)(e))
#define PTR_ERR(p) ((long)(intptr_t)(p))
#define IS_ERR(p) ((uintptr_t)(p)>=(uintptr_t)-4095)
#define IS_ERR_OR_NULL(p) (!(p)||IS_ERR(p))
typedef int (*mem_buf_dma_buf_destructor)(void *);
struct module { int refs; bool going; };
struct mutex { bool held; };
struct mem_buf_vmperm {
    struct mutex lock; mem_buf_dma_buf_destructor dtor; void *dtor_data;
    unsigned int flags; void *perms,*vmids;
};
struct dma_buf { struct mem_buf_vmperm *vmperm; };
static struct module owner;
static bool fail_alloc,lookup_null;
static int lookup_error,allocations,frees,module_gets,module_puts,callback_calls,callback_result;
static int reclaim_calls,relinquish_calls,reclaim_error;
static bool in_callback;
static void *callback_data;
static void mutex_lock(struct mutex *lock) {assert(!lock->held);lock->held=true;}
static void mutex_unlock(struct mutex *lock) {assert(lock->held);lock->held=false;}
static void mutex_destroy(struct mutex *lock) {assert(!lock->held);}
static void *kmalloc(size_t size, int flags)
{
    assert(flags==GFP_KERNEL); if(fail_alloc) return NULL;
    void *p=malloc(size); assert(p); allocations++; return p;
}
static void kfree(void *p) {if(p) {frees++;free(p);}}
static bool try_module_get(struct module *module)
{
    module_gets++; if(module && module->going) return false;
    if(module) module->refs++; return true;
}
static void module_put(struct module *module)
{
    assert(!in_callback); module_puts++;
    if(module) {assert(module->refs>0);module->refs--;}
}
static struct mem_buf_vmperm *to_mem_buf_vmperm(struct dma_buf *buf)
{
    assert(buf); if(lookup_null) return NULL;
    return lookup_error?ERR_PTR(lookup_error):buf->vmperm;
}
static int __mem_buf_vmperm_reclaim(struct mem_buf_vmperm *vmperm, bool leak)
{assert(vmperm->lock.held && leak);reclaim_calls++;return reclaim_error;}
static int mem_buf_vmperm_relinquish(struct mem_buf_vmperm *vmperm)
{assert(vmperm->lock.held);relinquish_calls++;return reclaim_error;}
static int callback(void *data)
{
    assert(data==callback_data && owner.refs==1); in_callback=true;
    callback_calls++; assert(!module_puts); in_callback=false; return callback_result;
}
static int built_in_callback(void *data)
{assert(data==callback_data);callback_calls++;return callback_result;}
static struct mem_buf_vmperm *make_vmperm(void)
{
    struct mem_buf_vmperm *p=calloc(1,sizeof(*p)); assert(p); return p;
}
"""

CASES = r"""
int main(int argc, char **argv)
{
    assert(argc==2); struct mem_buf_vmperm *vmperm=make_vmperm(); struct dma_buf buf={vmperm};
    int token=7; callback_data=&token;
    if(!strcmp(argv[1],"install-and-invoke")) {
        assert(!mem_buf_dma_buf_set_destructor_owned(&buf,callback,&token,&owner));
        assert(owner.refs==1 && module_gets==1 && !module_puts && vmperm->dtor);
        assert(!mem_buf_vmperm_release(vmperm)); vmperm=NULL;
        assert(callback_calls==1 && owner.refs==0 && module_puts==1 && !reclaim_calls && allocations==1);
    } else if(!strcmp(argv[1],"callback-error")) {
        vmperm->flags=MEM_BUF_WRAPPER_FLAG_LENDSHARE; callback_result=-EACCES;
        assert(!mem_buf_dma_buf_set_destructor_owned(&buf,callback,&token,&owner));
        assert(mem_buf_vmperm_release(vmperm)==-EACCES); vmperm=NULL;
        assert(callback_calls==1 && owner.refs==0 && module_puts==1 && !reclaim_calls && !relinquish_calls);
    } else if(!strcmp(argv[1],"set-once")) {
        assert(!mem_buf_dma_buf_set_destructor(&buf,built_in_callback,&token));
        void *original_data=vmperm->dtor_data; mem_buf_dma_buf_destructor original_function=vmperm->dtor;
        assert(mem_buf_dma_buf_set_destructor(&buf,built_in_callback,NULL)==-EBUSY);
        assert(mem_buf_dma_buf_set_destructor_owned(&buf,callback,&token,&owner)==-EBUSY);
        assert(owner.refs==0 && module_gets==1 && module_puts==1 && allocations==1 && frees==1);
        assert(vmperm->dtor==original_function && vmperm->dtor_data==original_data);
    } else if(!strcmp(argv[1],"invalid-input")) {
        assert(mem_buf_dma_buf_set_destructor(NULL,callback,&token)==-EINVAL);
        assert(mem_buf_dma_buf_set_destructor(&buf,NULL,&token)==-EINVAL);
        assert(mem_buf_dma_buf_set_destructor_owned(NULL,callback,&token,&owner)==-EINVAL);
        assert(mem_buf_dma_buf_set_destructor_owned(&buf,NULL,&token,&owner)==-EINVAL);
        assert(!allocations && !module_gets);
    } else if(!strcmp(argv[1],"allocation-failure")) {
        fail_alloc=true;
        assert(mem_buf_dma_buf_set_destructor_owned(&buf,callback,&token,&owner)==-ENOMEM);
        assert(!module_gets && !module_puts && !owner.refs && !vmperm->dtor);
    } else if(!strcmp(argv[1],"module-going")) {
        owner.going=true;
        assert(mem_buf_dma_buf_set_destructor_owned(&buf,callback,&token,&owner)==-ENODEV);
        assert(module_gets==1 && !module_puts && allocations==1 && frees==1 && !vmperm->dtor);
    } else if(!strcmp(argv[1],"bad-exporter")) {
        lookup_error=-EINVAL;
        assert(mem_buf_dma_buf_set_destructor_owned(&buf,callback,&token,&owner)==-EINVAL);
        assert(!owner.refs && module_gets==1 && module_puts==1 && frees==1 && !vmperm->dtor);
        lookup_error=0;lookup_null=true;
        assert(mem_buf_dma_buf_set_destructor_owned(&buf,callback,&token,&owner)==-EINVAL);
        assert(!owner.refs && module_gets==2 && module_puts==2 && frees==2);
    } else if(!strcmp(argv[1],"builtin-and-reclaim")) {
        vmperm->flags=MEM_BUF_WRAPPER_FLAG_LENDSHARE; reclaim_error=-EIO;
        assert(!mem_buf_dma_buf_set_destructor_owned(&buf,built_in_callback,&token,NULL));
        assert(mem_buf_vmperm_release(vmperm)==-EIO); vmperm=NULL;
        assert(callback_calls==1 && module_puts==1 && reclaim_calls==1 && !relinquish_calls);
    } else assert(!"unknown case");
    if(vmperm) free(vmperm);
    puts("ok");return 0;
}
"""


class QseecomOwnedDestructorTests(NativeTest, unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        source = (KERNEL / "drivers/soc/qcom/mem_buf/mem_buf_dma_buf.c").read_text()
        body = function_source(source, "struct mem_buf_owned_destructor {") + ";\n"
        for signature in ("static int mem_buf_set_destructor_once(",
                          "int mem_buf_dma_buf_set_destructor(",
                          "static int mem_buf_call_owned_destructor(",
                          "int mem_buf_dma_buf_set_destructor_owned(",
                          "int mem_buf_vmperm_release("):
            body += function_source(source, signature)
        cls.compile(SHIM + body + CASES, "liuqin-qsee-destructor-")

    def test_owner_is_pinned_until_callback_returns_to_core(self): self.check("install-and-invoke")
    def test_failed_callback_propagates_without_secure_reclaim(self): self.check("callback-error")
    def test_set_once_preserves_original_and_rolls_back_new_reference(self): self.check("set-once")
    def test_null_arguments_do_not_allocate_or_pin(self): self.check("invalid-input")
    def test_allocation_failure_never_takes_module_ref(self): self.check("allocation-failure")
    def test_going_module_is_rejected_and_wrapper_freed(self): self.check("module-going")
    def test_invalid_or_null_exporter_lookup_releases_wrapper_and_ref(self): self.check("bad-exporter")
    def test_builtin_callback_and_failed_reclaim_preserve_failure(self): self.check("builtin-and-reclaim")


if __name__ == "__main__":
    unittest.main()
