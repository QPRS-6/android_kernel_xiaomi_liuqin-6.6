#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-only
"""Production probe/open/release/cleanup state transitions under host faults.

All platform, module, allocator, thread and secure-world operations are mocks.
This does not assert real hardware/HAL success or authorize any device action.
"""
import re
import unittest

from test_geni_binding import function_source
from qseecom_test_support import DRIVER, NativeTest

SHIM = r"""
#include <assert.h>
#include <errno.h>
#include <stdbool.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#define EPROBE_DEFER 517
#define QSEECOM_STATE_NOT_READY 0
#define QSEECOM_STATE_READY 1
#define QSEECOM_GENERIC 0
#define QSEECOM_CLIENT_APP 1
#define QSEECOM_LISTENER_SERVICE 2
#define QSEECOM_SECURE_SERVICE 3
#define QSEECOM_UNAVAILABLE_CLIENT_APP 4
#define QSEECOM_DEV "qseecom"
#define INACTIVE 0
#define MAX_APP_NAME_SIZE 64
#define MAX_ION_FD 4
#define GFP_KERNEL 0
#define ENOMEM 12
#define pr_err(...) ((void)0)
#define pr_debug(...) ((void)0)
#define dev_info(...) ((void)0)
#define WARN_ON(condition) (condition)
#define fallthrough __attribute__((fallthrough))
#define MAKE_NULL(a,b,c) do{(a)=NULL;(b)=NULL;(c)=NULL;}while(0)
struct mutex {bool held;};
struct module {int refs;bool going;};
static struct module module;
#define THIS_MODULE (&module)
static struct mutex qseecom_probe_lock, listener_access_lock, unload_app_pending_list_lock;
static void mutex_lock(struct mutex *lock){assert(!lock->held);lock->held=true;}
static void mutex_unlock(struct mutex *lock){assert(lock->held);lock->held=false;}
static bool try_module_get(struct module *m){if(m->going)return false;m->refs++;return true;}
static void __module_get(struct module *m){m->refs++;}
static void module_put(struct module *m){assert(m->refs>0);m->refs--;}
typedef int atomic_t;
#define atomic_read(value) (*(value))
#define atomic_set(value,n) (*(value)=(n))
struct list_head {struct list_head *next,*prev;};
static void init_list(struct list_head *list){list->next=list->prev=list;}
static bool list_empty(struct list_head *list){return list->next==list;}
struct qtee_shm {void *vaddr;uint64_t paddr;};
struct sglist_info {unsigned int a,b;};
struct dma_buf {int unused;};
struct dma_buf_attachment {int unused;};
struct sg_table {int unused;};
struct device {int unused;};
struct platform_device {struct device dev;};
struct inode {int unused;};
struct qseecom_dev_handle {
    int type;
    union {
        struct {unsigned int app_id;char app_name[MAX_APP_NAME_SIZE];size_t sb_length;void *sb_virt;
            uint64_t sb_phys;struct dma_buf *dmabuf;struct sg_table *sgt;struct dma_buf_attachment *attach;bool unload_pending;void *imported;} client;
        struct {unsigned int id;bool release_called;} listener;
    };
    bool released,secure_load_uncertain,secure_command_uncertain;int abort,mode;atomic_t ioctl_count;int abort_wq;
    struct sglist_info *sglistinfo_ptr;struct qtee_shm sglistinfo_shm;
};
struct file {struct qseecom_dev_handle *private_data;};
static struct {
    atomic_t qseecom_state;bool module_bound,bus_initialized,support_bus_scaling,no_clock_support;
    unsigned int active_files,active_kernel_clients,registered_heap_bridges;
    struct list_head registered_kclient_list_head;
} qseecom;
static int fault,alloc_error,secure_cleanup_error,unmaps,shm_frees,state_frees,heap_cleanup_error;
static int prepare_calls,listener_unregister_calls,thread_wakeups,heap_cleanup_calls;
static int deinit_dev_calls,stop_calls,publish_calls;static bool available=true;
static struct qseecom_dev_handle *retained_state;
static char events[128];static size_t event_count;
static void event(char value){assert(event_count<sizeof(events)-1);events[event_count++]=value;}
static void *kzalloc(size_t size,int flags){assert(flags==0);if(alloc_error==1)return NULL;return calloc(1,size);}
static void kfree_sensitive(void *p){if(p){state_frees++;free(p);}}
static void init_waitqueue_head(int *q){*q=0;}
static void *__qseecom_alloc_tzbuf(size_t size,uint64_t *pa,struct qtee_shm *shm)
{
    if(alloc_error==2)return NULL;shm->vaddr=calloc(1,size);assert(shm->vaddr);*pa=shm->paddr=0x1000;return shm->vaddr;
}
static void __qseecom_free_tzbuf(struct qtee_shm *shm){if(shm->vaddr){shm_frees++;free(shm->vaddr);shm->vaddr=NULL;}}
static void qseecom_vaddr_unmap(void *va,struct sg_table *sgt,struct dma_buf_attachment *a,struct dma_buf *buf)
{assert(va&&sgt&&a&&buf);unmaps++;}
static void __qseecom_release_disable_clk(struct qseecom_dev_handle *data){assert(data);}
static void qseecom_release_imports(void *imports){(void)imports;}
static int qseecom_unregister_listener(struct qseecom_dev_handle *data)
{assert(listener_access_lock.held);listener_unregister_calls++;retained_state=data;return secure_cleanup_error;}
static int qseecom_prepare_unload_app(struct qseecom_dev_handle *data)
{assert(unload_app_pending_list_lock.held);prepare_calls++;retained_state=data;data->client.unload_pending=!secure_cleanup_error;return secure_cleanup_error;}
static void __wakeup_unregister_listener_kthread(void){thread_wakeups++;}
static void __wakeup_unload_app_kthread(void){thread_wakeups++;}
static bool qcom_scm_is_available(void){return available;}
static int stage(struct platform_device *pdev,int id,char tag){assert(pdev&&qseecom_probe_lock.held);event(tag);return fault==id?-EIO:0;}
static int qseecom_init_dev(struct platform_device *p){return stage(p,1,'d');}
static int qseecom_register_shmbridge(struct platform_device *p){qseecom.registered_heap_bridges=1;return stage(p,2,'h');}
static int qseecom_init_control(void){event('v');return fault==3?-EIO:0;}
static int qseecom_parse_dt(struct platform_device *p){return stage(p,4,'t');}
static int qseecom_retrieve_ce_data(struct platform_device *p){return stage(p,5,'c');}
static int qseecom_init_clk(void){event('k');return fault==6?-EIO:0;}
static int qseecom_init_bus(struct platform_device *p){return stage(p,7,'b');}
static int qseecom_send_app_region(struct platform_device *p){return stage(p,8,'a');}
static int qseecom_create_kthreads(void){event('r');return fault==9?-EIO:0;}
static int qseecom_publish_dev(struct platform_device *p){publish_calls++;return stage(p,10,'p');}
static void qseecom_stop_kthreads(void){stop_calls++;event('R');}
static void qseecom_deinit_bus(void){event('B');qseecom.bus_initialized=false;}
static void qseecom_deinit_clk(void){event('K');}
static void qseecom_release_ce_data(void){event('C');}
static int qseecom_deregister_shmbridge(void){event('H');heap_cleanup_calls++;if(heap_cleanup_error)return heap_cleanup_error;qseecom.registered_heap_bridges=0;return 0;}
static void qseecom_deinit_dev(void){event('D');deinit_dev_calls++;}
static void reset_case(void)
{
    assert(!qseecom_probe_lock.held&&!listener_access_lock.held&&!unload_app_pending_list_lock.held);
    memset(&qseecom,0,sizeof(qseecom));qseecom.qseecom_state=QSEECOM_STATE_READY;
    qseecom.support_bus_scaling=true;init_list(&qseecom.registered_kclient_list_head);
    module=(struct module){0};fault=alloc_error=secure_cleanup_error=unmaps=shm_frees=state_frees=heap_cleanup_error=0;
    prepare_calls=listener_unregister_calls=thread_wakeups=heap_cleanup_calls=deinit_dev_calls=stop_calls=publish_calls=0;
    available=true;retained_state=NULL;event_count=0;memset(events,0,sizeof(events));
}
"""

CASES = r"""
static struct file open_file(void)
{
    struct file file={0};assert(!qseecom_open(NULL,&file));assert(file.private_data&&module.refs==1&&qseecom.active_files==1);return file;
}
static void map_client(struct qseecom_dev_handle *data)
{
    data->client.dmabuf=(void *)1;data->client.sgt=(void *)2;data->client.attach=(void *)3;data->client.sb_virt=(void *)4;
}
int main(int argc,char **argv)
{
    assert(argc==2);reset_case();
    if(!strcmp(argv[1],"probe-order")) {
        struct platform_device p;assert(!qseecom_probe(&p));
        assert(!strcmp(events,"dhvtckbarp")&&qseecom.module_bound&&qseecom.qseecom_state==QSEECOM_STATE_READY&&!qseecom_probe_lock.held);
        assert(!heap_cleanup_calls&&!stop_calls&&publish_calls==1&&module.refs==1);
    } else if(!strcmp(argv[1],"probe-faults")) {
        const char *expected[]={"","d","dhHD","dhvHD","dhvtHD","dhvtcHD","dhvtckCHD","dhvtckbKCHD","dhvtckbaBKCHD","dhvtckbarBKCHD","dhvtckbarpRBKCHD"};
        for(int i=1;i<=10;i++){reset_case();fault=i;struct platform_device p;
            assert(qseecom_probe(&p)==-EIO);assert(!strcmp(events,expected[i]));
            assert(qseecom.qseecom_state==QSEECOM_STATE_NOT_READY&&!qseecom.module_bound&&!qseecom.registered_heap_bridges&&!qseecom_probe_lock.held);
        }
    } else if(!strcmp(argv[1],"probe-unavailable-busy")) {
        struct platform_device p;available=false;
        assert(qseecom_probe(&p)==-EPROBE_DEFER&&!event_count);
        for(int i=0;i<4;i++){reset_case();
            if(i==0)qseecom.module_bound=true;if(i==1)qseecom.active_files=1;
            if(i==2)qseecom.active_kernel_clients=1;if(i==3)qseecom.registered_heap_bridges=1;
            assert(qseecom_probe(&p)==-EBUSY&&!event_count&&!qseecom_probe_lock.held);
        }
    } else if(!strcmp(argv[1],"probe-cleanup-failure")) {
        struct platform_device p;fault=3;heap_cleanup_error=-EACCES;
        assert(qseecom_probe(&p)==-EIO);
        assert(!strcmp(events,"dhvH")&&module.refs==1&&qseecom.registered_heap_bridges==1&&!deinit_dev_calls&&!qseecom_probe_lock.held);
    } else if(!strcmp(argv[1],"open-faults")) {
        struct file file={0};alloc_error=1;assert(qseecom_open(NULL,&file)==-ENOMEM&&!module.refs&&!qseecom.active_files);
        reset_case();qseecom.qseecom_state=0;assert(qseecom_open(NULL,&file)==-ENODEV&&!file.private_data&&!module.refs&&state_frees==1);
        reset_case();module.going=true;assert(qseecom_open(NULL,&file)==-ENODEV&&!module.refs&&!qseecom.active_files);
        reset_case();alloc_error=2;assert(qseecom_open(NULL,&file)==-ENOMEM&&!file.private_data&&!module.refs&&!qseecom.active_files&&state_frees==1);
    } else if(!strcmp(argv[1],"generic-release")) {
        struct file file=open_file();map_client(file.private_data);assert(!qseecom_release(NULL,&file));
        assert(!file.private_data&&!module.refs&&!qseecom.active_files&&unmaps==1&&shm_frees==1&&state_frees==1);
        assert(!qseecom_release(NULL,&file)&&unmaps==1);
    } else if(!strcmp(argv[1],"pending-listener")) {
        struct file file=open_file();file.private_data->type=QSEECOM_LISTENER_SERVICE;file.private_data->listener.id=0x2000;
        assert(!qseecom_release(NULL,&file));
        assert(retained_state&&retained_state->listener.release_called&&listener_unregister_calls==1&&!state_frees&&module.refs==1&&qseecom.active_files==1);
        qseecom_release_file_state(retained_state);assert(!module.refs&&!qseecom.active_files&&shm_frees==1&&state_frees==1);
    } else if(!strcmp(argv[1],"pending-app")) {
        struct file file=open_file();file.private_data->type=QSEECOM_CLIENT_APP;file.private_data->client.app_id=7;
        assert(!qseecom_release(NULL,&file));
        assert(retained_state&&prepare_calls==1&&!state_frees&&module.refs==1&&qseecom.active_files==1);
        qseecom_release_file_state(retained_state);assert(!module.refs&&!qseecom.active_files);
    } else if(!strcmp(argv[1],"failed-secure-cleanup")) {
        for(int kind=0;kind<2;kind++){reset_case();struct file file=open_file();struct qseecom_dev_handle *data=file.private_data;
            data->type=kind?QSEECOM_CLIENT_APP:QSEECOM_LISTENER_SERVICE;
            if(kind)data->client.app_id=7;else data->listener.id=0x2000;
            secure_cleanup_error=-ENOMEM;assert(qseecom_release(NULL,&file)==-ENOMEM);
            assert(!file.private_data&&retained_state==data&&!state_frees&&!shm_frees&&module.refs==1&&qseecom.active_files==1);
            qseecom_release_file_state(data);
        }
    } else if(!strcmp(argv[1],"uncertain-secure-image")) {
        struct file file=open_file();struct qseecom_dev_handle *data=file.private_data;data->secure_load_uncertain=true;
        assert(qseecom_release(NULL,&file)==-EBUSY&&!file.private_data&&!state_frees&&!shm_frees&&module.refs==1&&qseecom.active_files==1);
        data->secure_load_uncertain=false;qseecom_release_file_state(data);
    } else if(!strcmp(argv[1],"failed-load-host-map")) {
        struct file file=open_file();file.private_data->type=QSEECOM_CLIENT_APP;map_client(file.private_data);
        assert(!qseecom_release(NULL,&file)&&!prepare_calls&&unmaps==1&&state_frees==1&&!module.refs);
    } else assert(!"unknown case");
    puts("ok");return 0;
}
"""


class QseecomLifecycleTests(NativeTest, unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        source = (DRIVER / "qseecom.c").read_text()
        body = "\n".join(function_source(source, signature) for signature in (
            "static void qseecom_release_file_state(", "static int qseecom_open(",
            "static int qseecom_release(", "static int qseecom_probe("))
        cls.compile(SHIM + body + CASES, "liuqin-qsee-lifecycle-")

    def test_node_published_only_after_firmware_heaps_and_threads(self): self.check("probe-order")
    def test_each_probe_failure_unwinds_only_acquired_resources(self): self.check("probe-faults")
    def test_defer_and_outstanding_state_cannot_publish(self): self.check("probe-unavailable-busy")
    def test_failed_heap_rollback_keeps_module_and_reserved_memory(self): self.check("probe-cleanup-failure")
    def test_open_failures_free_state_and_module_reference(self): self.check("open-faults")
    def test_generic_release_unmaps_exactly_once(self): self.check("generic-release")
    def test_pending_listener_holds_state_and_module_until_cleanup(self): self.check("pending-listener")
    def test_pending_app_holds_state_and_module_until_cleanup(self): self.check("pending-app")
    def test_cleanup_allocation_failure_cannot_free_secure_owned_state(self): self.check("failed-secure-cleanup")
    def test_unresolved_load_is_not_freed_or_reported_success_on_close(self): self.check("uncertain-secure-image")
    def test_failed_load_without_app_id_still_unmaps_host_buffer(self): self.check("failed-load-host-map")

    def test_cleanup_wakeup_is_not_cleared_after_processing_and_stop_is_wake_condition(self):
        source = (DRIVER / "qseecom.c").read_text()
        for signature, handler, state in (
                ("static int __qseecom_unregister_listener_kthread_func(",
                 "__qseecom_processing_pending_lsnr_unregister();", "LSNR_UNREG_KT_SLEEP"),
                ("static int __qseecom_unload_app_kthread_func(",
                 "__qseecom_processing_pending_unload_app();", "UNLOAD_APP_KT_SLEEP")):
            body = function_source(source, signature)
            self.assertIn("kthread_should_stop() ||", body)
            self.assertLess(body.index(state), body.index(handler))

    def test_probe_rejects_retained_heap_state_and_failed_rollback_keeps_module(self):
        body = function_source((DRIVER / "qseecom.c").read_text(), "static int qseecom_probe(")
        self.assertIn("qseecom.registered_heap_bridges", body)
        self.assertIn("__module_get(THIS_MODULE)", body)
        self.assertLess(body.index("int cleanup = qseecom_deregister_shmbridge()"), body.index("qseecom_deinit_dev();"))


if __name__ == "__main__":
    unittest.main()
