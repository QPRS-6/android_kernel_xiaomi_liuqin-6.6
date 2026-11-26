#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-only
"""Production TA load/unload rollback with synthetic C mocks, never a device."""
import unittest

from qseecom_test_support import DRIVER, KERNEL, NativeTest, production_function, wire_headers, without_includes

SHIM = r"""
#include <assert.h>
#include <limits.h>
#include <stdio.h>
#include <stdlib.h>
#include <stddef.h>
#include <elf.h>
typedef uint32_t u32;
typedef uint64_t u64;
typedef uint8_t u8;
typedef uint64_t phys_addr_t;
#define QSEE_VERSION_40 0x1000000
#define QSEEE_VERSION_00 0x400000
#define QSEECOM_CACHE_CLEAN 0
#define QSEECOM_CACHE_INVALIDATE 1
#define MAX_ION_FD 4
#define U32_MAX UINT32_MAX
#define GFP_KERNEL 0
#define SCM_SVC_TZSCHEDULER 0xfc
#define ERESTARTSYS 512
#define pr_err(...) ((void)0)
#define pr_debug(...) ((void)0)
#define pr_warn(...) ((void)0)
#define MAKE_NULL(a,b,c) do{(a)=NULL;(b)=NULL;(c)=NULL;}while(0)
#define container_of(ptr,type,field) ((type *)((char *)(ptr)-offsetof(type,field)))
struct list_head{struct list_head *next,*prev;};
static void init_list(struct list_head *head){head->next=head->prev=head;}
static void list_add_tail(struct list_head *entry,struct list_head *head){entry->prev=head->prev;entry->next=head;head->prev->next=entry;head->prev=entry;}
static void list_del(struct list_head *entry){entry->prev->next=entry->next;entry->next->prev=entry->prev;entry->next=entry->prev=NULL;}
#define list_for_each_entry(pos,head,field) for((pos)=container_of((head)->next,typeof(*(pos)),field); &(pos)->field!=(head);(pos)=container_of((pos)->field.next,typeof(*(pos)),field))
struct mutex{bool held;};
static struct mutex app_access_lock={true},qsee_bw_mutex;
static void mutex_lock(struct mutex *lock){assert(!lock->held);lock->held=true;}
static void mutex_unlock(struct mutex *lock){assert(lock->held);lock->held=false;}
typedef int spinlock_t;
#define spin_lock_irqsave(lock,flags) do{assert(!*(lock));*(lock)=1;(flags)=0;}while(0)
#define spin_unlock_irqrestore(lock,flags) do{assert(*(lock));*(lock)=0;(void)(flags);}while(0)
#define MEDIUM 2
struct dma_buf{int refs;};struct dma_buf_attachment{int unused;};struct sg_table{int unused;};
struct qseecom_registered_app_list{
    struct list_head list;u32 app_id,ref_cnt;char app_name[64];u32 app_arch;bool app_blocked;u32 check_block,blocked_on_listener_id;
};
struct qseecom_dev_handle{
    bool released,secure_load_uncertain,secure_command_uncertain;int abort;
    struct{u32 app_id,app_arch;char app_name[64];bool from_loadapp;
        struct dma_buf *dmabuf;struct dma_buf_attachment *attach;struct sg_table *sgt;
        u8 *sb_virt;phys_addr_t sb_phys;size_t sb_length;void *imported;}client;
    struct{struct dma_buf *dmabuf;struct dma_buf_attachment *attach;struct sg_table *sgt;
        u8 *vaddr;phys_addr_t paddr;size_t size;}retained_image;
};
struct qseecom_ioctl_request{struct qseecom_load_img_req *payload;};
static struct{struct list_head registered_app_list_head;spinlock_t registered_app_list_lock;
    u32 qsee_version;bool commonlib_loaded,commonlib64_loaded,commonlib_owned,commonlib64_owned;
    bool support_bus_scaling,smcinvoke_support;}qseecom;
static int alloc_fail,allocs,frees,maps,unmaps,reads,writes,read_error,write_error,map_error,cache_error;
static int secure_error,shutdown_calls,start_calls,lookup_error,lookup_calls,finish_error,cleanup_error;
static u32 lookup_id;static unsigned char image[4096],shared[4096];
static struct dma_buf image_buf={1};static struct dma_buf_attachment image_attachment;static struct sg_table image_sgt;
static struct qseecom_command_scm_resp start_response,shutdown_response;
static void *kzalloc(size_t size,int flags){assert(flags==0);if(alloc_fail&&++allocs==alloc_fail)return NULL;return calloc(1,size);}
static void kfree_sensitive(void *p){if(p){frees++;free(p);}}
#define strlcpy test_strlcpy
static size_t test_strlcpy(char *dst,const char *src,size_t len){size_t n=strlen(src);if(len){size_t copy=n<len-1?n:len-1;memcpy(dst,src,copy);dst[copy]=0;}return n;}
static int qseecom_request_read(void *dst,struct qseecom_ioctl_request *req,size_t size){reads++;if(read_error)return read_error;assert(size==sizeof(*req->payload));memcpy(dst,req->payload,size);return 0;}
static int qseecom_request_write(struct qseecom_ioctl_request *req,const void *src,size_t size){writes++;if(write_error)return write_error;memcpy(req->payload,src,size);return 0;}
static int __qseecom_check_app_exists(struct qseecom_check_app_ireq req,u32 *id){assert(req.qsee_cmd_id==QSEOS_APP_LOOKUP_COMMAND);lookup_calls++;*id=lookup_id;return lookup_error;}
static int qseecom_load_commonlib_image(struct qseecom_dev_handle *data,char *name){assert(data&&name);return 0;}
static int __qseecom_register_bus_bandwidth_needs(struct qseecom_dev_handle *data,int mode){assert(data&&mode==MEDIUM);return 0;}
static int qseecom_unregister_bus_bandwidth_needs(struct qseecom_dev_handle *data){assert(data);return 0;}
static int __qseecom_enable_clk_scale_up(struct qseecom_dev_handle *data){assert(data);return 0;}
static void __qseecom_disable_clk_scale_down(struct qseecom_dev_handle *data){assert(data);}
static int qseecom_vaddr_map(int fd,phys_addr_t *pa,void **va,struct sg_table **sgt,struct dma_buf_attachment **a,size_t *len,struct dma_buf **buf){
    assert(fd==7);if(map_error)return map_error;maps++;image_buf.refs++;*pa=0x80000000;*va=image;*sgt=&image_sgt;*a=&image_attachment;*len=4096;*buf=&image_buf;return 0;
}
static void qseecom_vaddr_unmap(void *va,struct sg_table *sgt,struct dma_buf_attachment *a,struct dma_buf *buf){assert(va&&sgt&&a&&buf);unmaps++;if(buf==&image_buf)image_buf.refs--;}
static int qseecom_dmabuf_cache_operations(struct dma_buf *buf,int op){assert(buf);return op==QSEECOM_CACHE_INVALIDATE?cache_error:0;}
static int qseecom_scm_call(u32 service,u32 cmd,const void *input,size_t len,void *output,size_t out_len){
    assert(service==SCM_SVC_TZSCHEDULER&&cmd==1&&len&&out_len==sizeof(struct qseecom_command_scm_resp));
    u32 command=*(const u32 *)input;
    if(command==QSEOS_APP_START_COMMAND){start_calls++;if(secure_error)return secure_error;*(struct qseecom_command_scm_resp *)output=start_response;}
    else{assert(command==QSEOS_APP_SHUTDOWN_COMMAND);shutdown_calls++;if(secure_error)return secure_error;*(struct qseecom_command_scm_resp *)output=shutdown_response;}
    return 0;
}
static int __qseecom_process_incomplete_cmd(struct qseecom_dev_handle *data,struct qseecom_command_scm_resp *resp){assert(data&&resp);if(finish_error)return finish_error;*resp=start_response;return 0;}
static int __qseecom_process_reentrancy_blocked_on_listener(struct qseecom_command_scm_resp *resp,void *app,struct qseecom_dev_handle *data){(void)app;return __qseecom_process_incomplete_cmd(data,resp);}
static int __qseecom_cleanup_app(struct qseecom_dev_handle *data){assert(data);return cleanup_error;}
static void qseecom_release_imports(void *imports){(void)imports;}
static void __qseecom_reentrancy_check_if_no_app_blocked(u32 id){assert(id==TZ_OS_APP_SHUTDOWN_ID);}
static struct qseecom_registered_app_list *register_app(u32 id,u32 refs,const char *name){
    struct qseecom_registered_app_list *entry=calloc(1,sizeof(*entry));assert(entry);entry->app_id=id;entry->ref_cnt=refs;entry->app_arch=ELFCLASS64;strlcpy(entry->app_name,name,64);list_add_tail(&entry->list,&qseecom.registered_app_list_head);return entry;
}
static void reset_case(void){
    memset(&qseecom,0,sizeof(qseecom));init_list(&qseecom.registered_app_list_head);qseecom.qsee_version=QSEE_VERSION_40;
    qseecom.commonlib_loaded=qseecom.commonlib64_loaded=true;
    alloc_fail=allocs=frees=maps=unmaps=reads=writes=read_error=write_error=map_error=cache_error=0;
    secure_error=shutdown_calls=start_calls=lookup_error=lookup_calls=finish_error=cleanup_error=0;lookup_id=0;
    image_buf.refs=1;start_response=(struct qseecom_command_scm_resp){0,QSEOS_APP_ID,17};shutdown_response=(struct qseecom_command_scm_resp){0,QSEOS_APP_ID,17};
}
"""

CASES = r"""
static struct qseecom_load_img_req request(void){struct qseecom_load_img_req req={.mdt_len=128,.img_len=4096,.ifd_data_fd=7,.app_arch=ELFCLASS64};strlcpy(req.img_name,"synthetic-ta",64);return req;}
static struct qseecom_dev_handle client(void){struct qseecom_dev_handle data={0};return data;}
int main(int argc,char **argv){
    assert(argc==2);reset_case();struct qseecom_dev_handle data=client();struct qseecom_load_img_req req=request();struct qseecom_ioctl_request tagged={&req};
    if(!strcmp(argv[1],"load-success")){
        assert(!qseecom_load_app(&data,&tagged)&&data.client.app_id==17&&req.app_id==17&&maps==1&&unmaps==1&&image_buf.refs==1);
        assert(!qseecom_unload_app(&data,false)&&shutdown_calls==1&&!data.client.app_id&&data.released);
    }else if(!strcmp(argv[1],"load-copyout-failure")){
        write_error=-EFAULT;assert(qseecom_load_app(&data,&tagged)==-EFAULT&&data.client.app_id==17&&!data.released);
        assert(!qseecom_unload_app(&data,false)&&shutdown_calls==1&&frees==1);
    }else if(!strcmp(argv[1],"load-cache-failure")){
        cache_error=-EIO;assert(qseecom_load_app(&data,&tagged)==-EIO&&data.client.app_id==17&&!data.secure_load_uncertain);
        assert(!qseecom_unload_app(&data,false)&&shutdown_calls==1);
    }else if(!strcmp(argv[1],"pre-submit-failures")){
        alloc_fail=1;assert(qseecom_load_app(&data,&tagged)==-ENOMEM&&!start_calls&&!maps);
        reset_case();data=client();map_error=-EACCES;assert(qseecom_load_app(&data,&tagged)==-EACCES&&!start_calls&&frees==1);
        reset_case();data=client();req=request();req.img_len=4097;assert(qseecom_load_app(&data,&tagged)==-EINVAL&&!start_calls&&unmaps==1);
    }else if(!strcmp(argv[1],"secure-failure")){
        start_response.result=QSEOS_RESULT_FAILURE;assert(qseecom_load_app(&data,&tagged)==-EFAULT&&!data.secure_load_uncertain&&!data.client.app_id&&unmaps==1&&image_buf.refs==1);
    }else if(!strcmp(argv[1],"uncertain-load")){
        secure_error=-EBUSY;assert(qseecom_load_app(&data,&tagged)==-EBUSY&&data.secure_load_uncertain&&data.abort&&!unmaps&&image_buf.refs==2&&data.retained_image.dmabuf==&image_buf);
        qseecom_vaddr_unmap(data.retained_image.vaddr,data.retained_image.sgt,data.retained_image.attach,data.retained_image.dmabuf);
    }else if(!strcmp(argv[1],"wrong-response-type")){
        start_response.resp_type=QSEOS_LISTENER_ID;assert(qseecom_load_app(&data,&tagged)==-EPROTO&&!data.client.app_id&&data.secure_load_uncertain&&!shutdown_calls);
        qseecom_vaddr_unmap(data.retained_image.vaddr,data.retained_image.sgt,data.retained_image.attach,data.retained_image.dmabuf);
    }else if(!strcmp(argv[1],"unload-failure")){
        struct qseecom_registered_app_list *entry=register_app(17,1,"synthetic-ta");data.client.app_id=17;strlcpy(data.client.app_name,"synthetic-ta",64);secure_error=-EIO;
        assert(qseecom_unload_app(&data,false)==-EIO&&entry->ref_cnt==1&&!data.released&&data.client.app_id==17&&!unmaps);
        secure_error=0;assert(!qseecom_unload_app(&data,false)&&shutdown_calls==2&&data.released);
    }else if(!strcmp(argv[1],"missing-and-busy-registry")){
        data.client.app_id=17;strlcpy(data.client.app_name,"synthetic-ta",64);
        assert(qseecom_unload_app(&data,false)==-EINVAL&&!data.released&&data.client.app_id==17);
        struct qseecom_registered_app_list *entry=register_app(17,1,"synthetic-ta");entry->check_block=1;
        assert(qseecom_unload_app(&data,false)==-EBUSY&&entry->ref_cnt==1&&!shutdown_calls);
        entry->check_block=0;assert(!qseecom_unload_app(&data,false));
    }else if(!strcmp(argv[1],"resident-keymaster")){
        struct qseecom_registered_app_list *entry=register_app(17,1,"keymaster");data.client.app_id=17;strlcpy(data.client.app_name,"keymaster",64);
        assert(!qseecom_unload_app(&data,false)&&!shutdown_calls&&!entry->ref_cnt&&!data.client.app_id&&data.released);
        list_del(&entry->list);free(entry);
    }else if(!strcmp(argv[1],"finish-load-contract")){
        u32 id=99;struct qseecom_command_scm_resp resp={QSEOS_RESULT_SUCCESS,QSEOS_APP_ID,17};
        assert(!qseecom_finish_app_load(&data,&resp,&id)&&id==17);
        resp.data=0;assert(qseecom_finish_app_load(&data,&resp,&id)==-EPROTO&&!id);
        resp=(struct qseecom_command_scm_resp){QSEOS_RESULT_BLOCKED_ON_LISTENER,QSEOS_LISTENER_ID,7};
        assert(qseecom_finish_app_load(&data,&resp,&id)==-EOPNOTSUPP&&!id&&!data.client.app_id);
        qseecom.smcinvoke_support=true;finish_error=-EIO;
        assert(qseecom_finish_app_load(&data,&resp,&id)==-EIO&&!data.client.from_loadapp&&!id);
    }else assert(!"unknown case");
    puts("ok");return 0;
}
"""


class QseecomAppLifecycleTests(NativeTest, unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        source = (DRIVER / "qseecom.c").read_text()
        headers = wire_headers() + without_includes((KERNEL / "include/soc/qcom/qseecomi.h").read_text())
        body = "\n".join(production_function(source, signature) for signature in (
            "static int qseecom_finish_app_load(", "static int qseecom_load_app(",
            "static int __qseecom_unload_app(", "static int qseecom_unload_app("))
        cls.compile("#define __packed __attribute__((packed))\n" + headers + SHIM + body + CASES,
                    "liuqin-qsee-apps-")

    def test_load_and_real_secure_unload_have_validated_app_id(self): self.check("load-success")
    def test_copyout_failure_keeps_registered_handle_for_real_release(self): self.check("load-copyout-failure")
    def test_cache_failure_after_success_retains_app_handle_not_lost_registry(self): self.check("load-cache-failure")
    def test_host_failures_before_submit_do_not_create_secure_state(self): self.check("pre-submit-failures")
    def test_explicit_secure_failure_is_not_success_or_live_app(self): self.check("secure-failure")
    def test_transport_failure_retains_image_without_guessing_secure_owner(self): self.check("uncertain-load")
    def test_listener_or_zero_id_response_cannot_be_used_as_app(self): self.check("wrong-response-type")
    def test_any_unload_failure_restores_handle_ref_and_preserves_mapping(self): self.check("unload-failure")
    def test_missing_or_blocked_registry_cannot_be_freed_as_unloaded(self): self.check("missing-and-busy-registry")
    def test_keymaster_residency_does_not_leak_host_handle_reference(self): self.check("resident-keymaster")
    def test_load_completion_never_substitutes_listener_or_status_for_app_id(self): self.check("finish-load-contract")


if __name__ == "__main__":
    unittest.main()
