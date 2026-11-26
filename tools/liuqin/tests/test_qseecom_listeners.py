#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-only
"""Production listener reply/ownership tests with deterministic host scheduling.

Mocks drive blocked waits and secure responses; no actual threads, devices,
SCM calls, key material or Android success markers are used.
"""
import unittest

from test_geni_binding import function_source
from qseecom_test_support import DRIVER, KERNEL, NativeTest, wire_headers, without_includes

SHIM = r"""
#include <assert.h>
#include <stdio.h>
#include <stdlib.h>
#include <stddef.h>
#include <limits.h>
#include <signal.h>
typedef uint8_t u8;
typedef uint32_t u32;
typedef uint64_t u64;
typedef uint64_t phys_addr_t;
#define __packed __attribute__((packed))
#define ERESTARTSYS 512
#define QSEE_VERSION_40 0x1000000
#define QSEECOM_CACHE_INVALIDATE 1
#define QSEECOM_CACHE_CLEAN 0
#define CLK_QSEE 0
#define RPMB_SERVICE 0x2000
#define SSD_SERVICE 0x3000
#define SGLISTINFO_TABLE_SIZE 32
#define QSEECOM_LISTENER_SERVICE 2
#define QSEECOM_CLIENT_APP 1
#define SCM_SVC_TZSCHEDULER 0xfc
#define pr_err(...) ((void)0)
#define pr_debug(...) ((void)0)
#define pr_warn(...) ((void)0)
#define fallthrough __attribute__((fallthrough))
#define READ_ONCE(value) (value)
#define WRITE_ONCE(dst,value) ((dst)=(value))
#define container_of(ptr,type,field) ((type *)((char *)(ptr)-offsetof(type,field)))
struct mutex {bool held;};
static struct mutex app_access_lock={true},listener_access_lock={false};
static void mutex_lock(struct mutex *lock){assert(!lock->held);lock->held=true;}
static void mutex_unlock(struct mutex *lock){assert(lock->held);lock->held=false;}
struct list_head {struct list_head *next,*prev;};
static void init_list(struct list_head *head){head->next=head->prev=head;}
static void list_add_tail(struct list_head *entry,struct list_head *head){entry->prev=head->prev;entry->next=head;head->prev->next=entry;head->prev=entry;}
static void list_del(struct list_head *entry){entry->prev->next=entry->next;entry->next->prev=entry->prev;entry->next=entry->prev=NULL;}
#define list_for_each_entry(pos,head,field) for((pos)=container_of((head)->next,typeof(*(pos)),field); &(pos)->field!=(head); (pos)=container_of((pos)->field.next,typeof(*(pos)),field))
struct kref {int refs;};
static void kref_init(struct kref *ref){ref->refs=1;}
static void kref_get(struct kref *ref){assert(ref->refs>0);ref->refs++;}
static int kref_put(struct kref *ref,void (*destroy)(struct kref *)){assert(ref->refs>0);if(--ref->refs)return 0;destroy(ref);return 1;}
typedef unsigned int wait_queue_head_t;
#define sigfillset test_sigfillset
#define sigprocmask test_sigprocmask
static void test_sigfillset(sigset_t *set){memset(set,0xff,sizeof(*set));}
static int test_sigprocmask(int mode,const sigset_t *set,sigset_t *old){assert(mode==SIG_SETMASK&&set);if(old)memset(old,0,sizeof(*old));return 0;}
struct qtee_shm {void *vaddr;u64 paddr;};
struct sglist_info {unsigned int words[8];};
struct dma_buf {int unused;};struct sg_table {int unused;};struct dma_buf_attachment {int unused;};
struct qseecom_registered_listener_list {
    struct list_head list;struct kref refs;struct qseecom_register_listener_req svc;
    void *user_virt_sb_base;struct dma_buf *dmabuf;struct sg_table *sgt;struct dma_buf_attachment *attach;
    u8 *sb_virt;phys_addr_t sb_phys;size_t sb_length;wait_queue_head_t rcv_req_wq;
    int rcv_req_flag,send_resp_flag;bool listener_in_use,awaiting_response;
    wait_queue_head_t listener_block_app_wq;struct sglist_info *sglistinfo_ptr;
    struct qtee_shm sglistinfo_shm;uint32_t sglist_cnt;int abort;bool unregister_pending;
    void *imported;
};
struct qseecom_dev_handle {
    unsigned int type;bool released;int abort;int ioctl_count;wait_queue_head_t abort_wq;
    struct {u32 id;} listener;
    struct {u32 app_id;char app_name[64];bool from_loadapp,from_smcinvoke;} client;
};
static struct {
    struct list_head registered_listener_list_head;
    u32 qsee_version,qsee_reentrancy_support,app_block_ref_cnt;
    bool whitelist_support,smcinvoke_support;
    int send_resp_flag;wait_queue_head_t send_resp_wq,app_block_wq;
} qseecom;
static int destroys,unmaps,shm_frees,scm_calls,update_calls,cache_calls,clock_enables,clock_disables,wakeups,copy_error;
static int update_error,cache_error,scm_error,clock_error,wait_error,incomplete_error;
static bool remove_registry_during_wait;
static unsigned int scenario;
static struct qseecom_registered_listener_list *active_listener;
static struct qseecom_dev_handle *active_client;
static struct qseecom_command_scm_resp secure_response;
static u32 seen_status,seen_listener,seen_command;static bool saw_clean_table;
static unsigned char shared[128];
static void wake_up_interruptible(wait_queue_head_t *q){assert(q);wakeups++;}
static void wake_up_interruptible_all(wait_queue_head_t *q){wake_up_interruptible(q);}
static void wake_up_all(wait_queue_head_t *q){wake_up_interruptible(q);}
static void qseecom_vaddr_unmap(void *v,struct sg_table *s,struct dma_buf_attachment *a,struct dma_buf *b){assert(v&&s&&a&&b);unmaps++;}
static void __qseecom_free_tzbuf(struct qtee_shm *shm){if(shm->vaddr){shm_frees++;free(shm->vaddr);shm->vaddr=NULL;}}
static void kfree_sensitive(void *p){destroys++;free(p);}
static void qseecom_release_imports(void *imports){(void)imports;}
static void qtee_shmbridge_flush_shm_buf(struct qtee_shm *shm){assert(shm);}
static u64 virt_to_phys(void *ptr){assert(ptr);return 0x60000000;}
static int qseecom_dmabuf_cache_operations(struct dma_buf *buf,int op){assert(buf&&(op==0||op==1));cache_calls++;return cache_error;}
static int __qseecom_enable_clk(int clk){assert(clk==0);clock_enables++;return clock_error;}
static void __qseecom_disable_clk(int clk){assert(clk==0);clock_disables++;}
static void __qseecom_reentrancy_check_if_no_app_blocked(u32 id){assert(id==TZ_OS_DEREGISTER_LISTENER_ID);}
static int qseecom_scm_call(u32 service,u32 command,const void *input,size_t input_len,void *output,size_t output_len)
{
    assert(service==SCM_SVC_TZSCHEDULER&&command==1&&app_access_lock.held&&!listener_access_lock.held);
    assert(output_len==sizeof(struct qseecom_command_scm_resp));scm_calls++;
    const struct qseecom_client_listener_data_64bit_irsp *rsp=input;
    seen_command=rsp->qsee_cmd_id;
    if(seen_command==QSEOS_LISTENER_DATA_RSP_COMMAND||seen_command==QSEOS_LISTENER_DATA_RSP_COMMAND_WHITELIST){
        assert(input_len==sizeof(*rsp));seen_status=rsp->status;seen_listener=rsp->listener_id;
        saw_clean_table=rsp->sglistinfo_ptr==0&&rsp->sglistinfo_len==0;
    }
    if(scm_error)return scm_error;
    *(struct qseecom_command_scm_resp *)output=secure_response;return 0;
}
static int qseecom_request_read(void *out,void *input,size_t size){if(copy_error)return copy_error;memcpy(out,input,size);return 0;}
struct qseecom_ioctl_request;
static int __qseecom_update_cmd_buf(void *message,bool cleanup,struct qseecom_dev_handle *data)
{assert(message&&!cleanup&&data);update_calls++;return update_error;}
static int __qseecom_update_cmd_buf_64(void *message,bool cleanup,struct qseecom_dev_handle *data)
{return __qseecom_update_cmd_buf(message,cleanup,data);}
static int __qseecom_process_reentrancy_blocked_on_listener(struct qseecom_command_scm_resp *resp,void *app,struct qseecom_dev_handle *data)
{assert(resp&&data);(void)app;return -EOPNOTSUPP;}
static int wait_step(wait_queue_head_t *queue);
#define wait_event_interruptible(queue,condition) ({int error=0; if(!(condition)) error=wait_step(&(queue)); if(!error)assert(condition);error;})
#define wait_event(queue,condition) do{if(!(condition))assert(!wait_step(&(queue)));assert(condition);}while(0)
static int atomic_read(int *value){return *value;}
"""

SCHEDULE = r"""
static struct qseecom_registered_listener_list *make_listener(u32 id)
{
    struct qseecom_registered_listener_list *listener=calloc(1,sizeof(*listener));assert(listener);
    listener->svc.listener_id=id;listener->user_virt_sb_base=(void *)0x80000000;listener->sb_virt=shared;
    listener->sb_length=sizeof(shared);listener->dmabuf=(void *)1;listener->sgt=(void *)2;listener->attach=(void *)3;
    listener->sglistinfo_ptr=calloc(1,sizeof(struct sglist_info));assert(listener->sglistinfo_ptr);
    listener->sglistinfo_shm.vaddr=listener->sglistinfo_ptr;kref_init(&listener->refs);
    list_add_tail(&listener->list,&qseecom.registered_listener_list_head);return listener;
}
static int wait_step(wait_queue_head_t *queue)
{
    if(wait_error)return wait_error;
    assert(active_listener);
    if(queue==&active_listener->rcv_req_wq){
        if(remove_registry_during_wait){list_del(&active_listener->list);qseecom_listener_put(active_listener);active_listener->abort=1;}
        else active_listener->rcv_req_flag=1;
    } else if(queue==&qseecom.send_resp_wq){
        assert(!listener_access_lock.held);
        if(scenario==1)active_listener->abort=1;
        else {active_listener->send_resp_flag=1;active_listener->awaiting_response=false;}
    } else if(queue==&active_client->abort_wq){active_client->ioctl_count=0;}
    else assert(!"unhandled wait");
    return 0;
}
static void reset_case(void)
{
    init_list(&qseecom.registered_listener_list_head);qseecom.qsee_version=QSEE_VERSION_40;
    qseecom.qsee_reentrancy_support=2;qseecom.whitelist_support=true;qseecom.send_resp_flag=0;qseecom.app_block_ref_cnt=0;
    destroys=unmaps=shm_frees=scm_calls=update_calls=cache_calls=clock_enables=clock_disables=wakeups=copy_error=0;
    update_error=cache_error=scm_error=clock_error=wait_error=incomplete_error=0;remove_registry_during_wait=false;scenario=0;
    app_access_lock.held=true;listener_access_lock.held=false;active_listener=NULL;active_client=NULL;
    secure_response=(struct qseecom_command_scm_resp){QSEOS_RESULT_SUCCESS,QSEOS_APP_ID,7};
    seen_status=seen_listener=seen_command=0;saw_clean_table=false;
}
"""

CASES = r"""
int main(int argc,char **argv)
{
    assert(argc==2);reset_case();struct qseecom_dev_handle client={.type=QSEECOM_CLIENT_APP,.client={.app_id=7}};
    active_client=&client;
    if(!strcmp(argv[1],"empty-and-missing")){
        assert(!__qseecom_find_svc(7)&&!qseecom_listener_get(7));
        struct qseecom_registered_listener_list *one=make_listener(1);
        assert(__qseecom_find_svc(1)==one&&!__qseecom_find_svc(2));
        list_del(&one->list);qseecom_listener_put(one);assert(destroys==1);
    } else if(!strcmp(argv[1],"registry-lifetime")){
        active_listener=make_listener(7);struct qseecom_registered_listener_list *pin=qseecom_listener_get(7);
        assert(pin==active_listener&&pin->refs.refs==2);list_del(&pin->list);qseecom_listener_put(pin);
        assert(!destroys&&!unmaps&&pin->svc.listener_id==7);qseecom_listener_put(pin);assert(destroys==1&&unmaps==1&&shm_frees==1);
    } else if(!strcmp(argv[1],"receive-race")){
        active_listener=make_listener(7);client.listener.id=7;remove_registry_during_wait=true;
        assert(qseecom_receive_req(&client)==-ENODEV&&destroys==1&&unmaps==1);
    } else if(!strcmp(argv[1],"receive-signal")){
        active_listener=make_listener(7);client.listener.id=7;wait_error=-EINTR;
        assert(qseecom_receive_req(&client)==-ERESTARTSYS&&active_listener->refs.refs==1&&!destroys);
        list_del(&active_listener->list);qseecom_listener_put(active_listener);
    } else if(!strcmp(argv[1],"reply-timing")){
        active_listener=make_listener(7);client.listener.id=7;client.type=QSEECOM_LISTENER_SERVICE;
        assert(qseecom_send_resp(&client)==-EINVAL&&!wakeups);
        active_listener->listener_in_use=active_listener->awaiting_response=true;
        assert(!qseecom_send_resp(&client)&&active_listener->send_resp_flag==1&&!active_listener->awaiting_response);
        assert(qseecom_send_resp(&client)==-EINVAL);
        active_listener->awaiting_response=true;active_listener->abort=1;
        assert(qseecom_send_resp(&client)==-ENODEV);
        list_del(&active_listener->list);qseecom_listener_put(active_listener);
    } else if(!strcmp(argv[1],"modfd-error")){
        active_listener=make_listener(7);client.listener.id=7;client.type=QSEECOM_LISTENER_SERVICE;
        active_listener->listener_in_use=active_listener->awaiting_response=true;
        struct qseecom_send_modfd_listener_resp resp={.resp_buf_ptr=(void *)0x80000000,.resp_len=64};
        update_error=-EACCES;
        for(int variant=0;variant<2;variant++)assert(__qseecom_send_modfd_resp(&client,(void *)&resp,variant)==-EACCES);
        assert(update_calls==2&&!wakeups&&!active_listener->send_resp_flag&&active_listener->awaiting_response);
        copy_error=-EFAULT;assert(__qseecom_send_modfd_resp(&client,(void *)&resp,false)==-EFAULT&&update_calls==2);
        copy_error=0;update_error=0;assert(!__qseecom_send_modfd_resp(&client,(void *)&resp,true)&&wakeups==1&&!active_listener->awaiting_response);
        list_del(&active_listener->list);qseecom_listener_put(active_listener);
    } else if(!strcmp(argv[1],"incomplete-success")){
        for(int mode=0;mode<2;mode++){reset_case();active_listener=make_listener(7);active_client=&client;
            struct qseecom_command_scm_resp resp={QSEOS_RESULT_INCOMPLETE,QSEOS_LISTENER_ID,7};
            int ret=mode?__qseecom_reentrancy_process_incomplete_cmd(&client,&resp):__qseecom_process_incomplete_cmd(&client,&resp);
            assert(!ret&&scm_calls==1&&resp.result==QSEOS_RESULT_SUCCESS&&seen_listener==7&&seen_status==0);
            assert(!active_listener->listener_in_use&&active_listener->refs.refs==1&&!qseecom.app_block_ref_cnt);
            list_del(&active_listener->list);qseecom_listener_put(active_listener);
        }
    } else if(!strcmp(argv[1],"missing-incomplete")){
        for(int mode=0;mode<2;mode++){reset_case();struct qseecom_command_scm_resp resp={QSEOS_RESULT_INCOMPLETE,QSEOS_LISTENER_ID,99};
            int ret=mode?__qseecom_reentrancy_process_incomplete_cmd(&client,&resp):__qseecom_process_incomplete_cmd(&client,&resp);
            assert(ret==-EINVAL&&scm_calls==1&&seen_status==QSEOS_RESULT_FAILURE&&seen_listener==99&&saw_clean_table&&!qseecom.app_block_ref_cnt);
        }
    } else if(!strcmp(argv[1],"incomplete-scm-failure")){
        for(int mode=0;mode<2;mode++){reset_case();active_listener=make_listener(7);active_client=&client;scm_error=-EBUSY;
            struct qseecom_command_scm_resp resp={QSEOS_RESULT_INCOMPLETE,QSEOS_LISTENER_ID,7};
            int ret=mode?__qseecom_reentrancy_process_incomplete_cmd(&client,&resp):__qseecom_process_incomplete_cmd(&client,&resp);
            assert(ret==-EBUSY&&scm_calls==1&&active_listener->listener_in_use&&active_listener->refs.refs==1&&!qseecom.app_block_ref_cnt);
            listener_access_lock.held=true;assert(__qseecom_unregister_listener(&client,active_listener)==-EBUSY&&!destroys);
            listener_access_lock.held=false;active_listener->listener_in_use=false;list_del(&active_listener->list);qseecom_listener_put(active_listener);
        }
    } else if(!strcmp(argv[1],"incomplete-cache-failure")){
        active_listener=make_listener(7);cache_error=-EIO;
        struct qseecom_command_scm_resp resp={QSEOS_RESULT_INCOMPLETE,QSEOS_LISTENER_ID,7};
        assert(__qseecom_reentrancy_process_incomplete_cmd(&client,&resp)==-EIO&&!scm_calls&&!active_listener->listener_in_use&&active_listener->refs.refs==1);
        list_del(&active_listener->list);qseecom_listener_put(active_listener);
    } else if(!strcmp(argv[1],"deregister-error")){
        active_listener=make_listener(7);client.listener.id=7;listener_access_lock.held=true;app_access_lock.held=false;scm_error=-EIO;
        assert(__qseecom_unregister_listener(&client,active_listener)==-EIO&&!destroys&&active_listener->refs.refs==1&&!client.released);
        scm_error=0;secure_response.result=QSEOS_RESULT_FAILURE;
        assert(__qseecom_unregister_listener(&client,active_listener)==-EPERM&&!destroys&&!client.released);
        secure_response.result=0;assert(!__qseecom_unregister_listener(&client,active_listener)&&destroys==1&&client.released);
    } else assert(!"unknown case");
    puts("ok");return 0;
}
"""


class QseecomListenerTests(NativeTest, unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        source = (DRIVER / "qseecom.c").read_text()
        headers = wire_headers() + without_includes((KERNEL / "include/soc/qcom/qseecomi.h").read_text())
        body = "\n".join(function_source(source, signature) for signature in (
            "static struct qseecom_registered_listener_list *__qseecom_find_svc(",
            "static struct qseecom_registered_listener_list *qseecom_listener_get(",
            "static void qseecom_listener_destroy(", "static void qseecom_listener_put(",
            "static int __qseecom_listener_has_sent_rsp(", "static int __qseecom_reentrancy_listener_has_sent_rsp(",
            "static void __qseecom_clean_listener_sglistinfo(", "static int __qseecom_process_incomplete_cmd(",
            "static int __qseecom_reentrancy_process_incomplete_cmd(",
            "static int __qseecom_listener_has_rcvd_req(", "static int qseecom_receive_req(",
            "static int qseecom_send_resp(", "static int __validate_send_modfd_resp_inputs(",
            "static int __qseecom_send_modfd_resp(", "static int __qseecom_unregister_listener("))
        # Kernel wire headers use this attribute before our mock declarations.
        cls.compile("#define __packed __attribute__((packed))\n" + headers + SHIM + body + SCHEDULE + CASES,
                    "liuqin-qsee-listeners-")

    def test_empty_registry_and_missing_ids_return_null_not_fake_entries(self): self.check("empty-and-missing")
    def test_registry_removal_cannot_free_an_outstanding_listener_reference(self): self.check("registry-lifetime")
    def test_receive_keeps_listener_alive_during_deregistration_race(self): self.check("receive-race")
    def test_interrupted_receive_drops_only_its_own_reference(self): self.check("receive-signal")
    def test_unsolicited_duplicate_and_aborted_replies_are_not_success(self): self.check("reply-timing")
    def test_modfd_update_and_copy_errors_do_not_signal_a_response(self): self.check("modfd-error")
    def test_native_and_reentrant_listener_success_release_only_reply_ownership(self): self.check("incomplete-success")
    def test_missing_listener_sends_failure_without_stale_sg_table(self): self.check("missing-incomplete")
    def test_failed_secure_response_retains_in_use_buffer_and_stops_loop(self): self.check("incomplete-scm-failure")
    def test_cache_failure_never_wakes_unprepared_listener(self): self.check("incomplete-cache-failure")
    def test_failed_deregistration_keeps_registry_memory_and_file_state(self): self.check("deregister-error")


if __name__ == "__main__":
    unittest.main()
