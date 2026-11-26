#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-only
"""Production modfd imports stay pinned across secure commands; host mocks only."""
import unittest

from qseecom_test_support import DRIVER, NativeTest, production_function, wire_headers

SHIM = r"""
#include <assert.h>
#include <limits.h>
#include <stdio.h>
#include <stdlib.h>
typedef uint8_t u8;typedef uint32_t u32;typedef uint64_t u64;typedef uint64_t phys_addr_t;
#define QSEECOM_LISTENER_SERVICE 2
#define QSEECOM_CLIENT_APP 1
#define ELFCLASS32 1
#define ELFCLASS64 2
#define QSEECOM_MAX_SG_ENTRY 4096
#define QSEE_VERSION_40 0x1000000
#define PHY_ADDR_4G 0x100000000ULL
#define U32_MAX UINT32_MAX
#define QSEECOM_CACHE_CLEAN 0
#define QSEECOM_CACHE_INVALIDATE 1
#define SG_ENTRY_SZ sizeof(struct qseecom_sg_entry)
#define SG_ENTRY_SZ_64BIT sizeof(struct qseecom_sg_entry_64bit)
#define QSEECOM_SG_LIST_BUF_HDR_SZ_64BIT 24
#define SGLISTINFO_SET_INDEX_FLAG(contiguous,wide,offset) ((offset)|((contiguous)?0x40000000:0)|((wide)?0x80000000:0))
#define pr_err(...) ((void)0)
#define pr_warn(...) ((void)0)
#define ERR_PTR(error) ((void *)(intptr_t)(error))
#define IS_ERR_OR_NULL(ptr) (!(ptr)||(uintptr_t)(ptr)>=(uintptr_t)-4095)
#define MAKE_NULL(a,b,c) do{(a)=NULL;(b)=NULL;(c)=NULL;}while(0)
#define put_unaligned(value,pointer) do{typeof(*(pointer)) v=(value);memcpy((pointer),&v,sizeof(v));}while(0)
struct scatterlist{phys_addr_t physical;unsigned int length;struct scatterlist *next;};
#define sg_phys(sg) ((sg)->physical)
#define sg_dma_address(sg) ((sg)->physical)
#define sg_next(sg) ((sg)->next)
struct sg_table{struct scatterlist *sgl;unsigned int nents;};
struct dma_buf{int fd;};struct dma_buf_attachment{int fd;};
struct qseecom_imported_buf{struct dma_buf *dmabuf;struct dma_buf_attachment *attach;struct sg_table *sgt;};
struct sglist_info{u32 indexAndFlags,sizeOrCount;};
struct qseecom_sec_buf_fd_info{bool is_sec_buf_fd;void *vbase;size_t size;phys_addr_t pbase;};
struct qseecom_dev_handle{
    int type;struct{u32 id;}listener;
    struct{u32 app_arch;char app_name[64];struct qseecom_imported_buf imported[4];struct qseecom_sec_buf_fd_info sec_buf_fd[4];}client;
    struct sglist_info *sglistinfo_ptr;u32 sglist_cnt;
};
struct qseecom_registered_listener_list{struct qseecom_imported_buf imported[4];u8 *sb_virt;struct sglist_info *sglistinfo_ptr;u32 sglist_cnt;};
static struct{u32 qsee_version;void *dev;}qseecom={QSEE_VERSION_40,(void *)1};
static struct dma_buf buffers[4];static struct dma_buf_attachment attachments[4];static struct sg_table tables[4];static struct scatterlist sg[4][2];
static struct qseecom_registered_listener_list listener;
static int maps,unmaps,live,cache_calls,map_fail_fd,cache_error;static bool missing_listener;
static unsigned char message[256];static struct sglist_info info[4];
static struct qseecom_registered_listener_list *__qseecom_find_svc(u32 id){assert(id==7);return missing_listener?NULL:&listener;}
static int qseecom_dmabuf_map(int fd,struct sg_table **sgt,struct dma_buf_attachment **attach,struct dma_buf **buf){
    assert(fd>=10&&fd<14);if(fd==map_fail_fd){*sgt=NULL;*attach=NULL;*buf=NULL;return -EBADF;}
    unsigned int i=fd-10;maps++;live++;*sgt=&tables[i];*attach=&attachments[i];*buf=&buffers[i];return 0;
}
static void qseecom_dmabuf_unmap(struct sg_table *sgt,struct dma_buf_attachment *attach,struct dma_buf *buf){assert(sgt&&attach&&buf&&live>0);unmaps++;live--;}
static int qseecom_dmabuf_cache_operations(struct dma_buf *buf,int op){assert(buf&&(op==0||op==1));cache_calls++;return cache_error;}
static int __qseecom_allocate_sg_list_buffer(struct qseecom_dev_handle *data,char *field,u32 i,struct sg_table *sgt){(void)data;(void)field;(void)i;(void)sgt;assert(!"unreachable excessive SG");return -EINVAL;}
static void dma_free_coherent(void *dev,size_t size,void *v,phys_addr_t pa){(void)dev;(void)size;(void)v;(void)pa;assert(!"no SG list allocated");}
static void reset_case(void){
    maps=unmaps=live=cache_calls=map_fail_fd=cache_error=0;missing_listener=false;memset(info,0,sizeof(info));memset(message,0,sizeof(message));
    memset(&listener,0,sizeof(listener));listener.sb_virt=message;listener.sglistinfo_ptr=info;
    for(int i=0;i<4;i++){buffers[i].fd=attachments[i].fd=10+i;sg[i][0]=(struct scatterlist){0x80000000U+0x1000*i,4096,&sg[i][1]};sg[i][1]=(struct scatterlist){0x90000000U+0x1000*i,4096,NULL};tables[i]=(struct sg_table){sg[i],1};}
}
"""

CASES = r"""
static int update(bool wide,void *req,bool cleanup,struct qseecom_dev_handle *data){return wide?__qseecom_update_cmd_buf_64(req,cleanup,data):__qseecom_update_cmd_buf(req,cleanup,data);}
int main(int argc,char **argv){
    assert(argc==2);reset_case();struct qseecom_dev_handle data={.type=QSEECOM_CLIENT_APP,.client={.app_arch=ELFCLASS64},.sglistinfo_ptr=info};
    struct qseecom_send_modfd_cmd_req req={.cmd_req_buf=message,.cmd_req_len=128,.resp_buf=message+128,.resp_len=64};
    for(int i=0;i<4;i++){req.ifd_data[i].fd=10+i;req.ifd_data[i].cmd_buf_offset=32*i;}
    if(!strcmp(argv[1],"pinned-until-cleanup")){
        for(int wide=0;wide<2;wide++){reset_case();memset(data.client.imported,0,sizeof(data.client.imported));
            assert(!update(wide,&req,false,&data)&&maps==4&&!unmaps&&live==4);
            assert(!update(wide,&req,true,&data)&&maps==4&&unmaps==4&&!live);
            assert(!update(wide,&req,true,&data)&&maps==4&&unmaps==4);
        }
    }else if(!strcmp(argv[1],"map-failure-rollback")){
        map_fail_fd=12;assert(update(true,&req,false,&data)==-EBADF&&maps==2&&unmaps==2&&!live);
    }else if(!strcmp(argv[1],"cache-failure-rollback")){
        cache_error=-EIO;assert(update(false,&req,false,&data)==-EIO&&maps==1&&unmaps==1&&!live);
    }else if(!strcmp(argv[1],"bad-offset")){
        req.ifd_data[0].cmd_buf_offset=127;assert(update(true,&req,false,&data)==-EINVAL&&maps==1&&unmaps==1&&!live);
    }else if(!strcmp(argv[1],"reject-32bit-truncation")){
        sg[0][0].physical=0x100000000ULL;assert(update(false,&req,false,&data)==-EINVAL&&unmaps==1&&!live);
    }else if(!strcmp(argv[1],"unaligned-64bit")){
        req.ifd_data[0].cmd_buf_offset=1;for(int i=1;i<4;i++)req.ifd_data[i].fd=0;
        assert(!update(true,&req,false,&data)&&live==1);u64 value;memcpy(&value,message+1,8);assert(value==0x80000000U);
        assert(!update(true,&req,true,&data)&&!live);
    }else if(!strcmp(argv[1],"sg-list")){
        tables[0].nents=2;for(int i=1;i<4;i++)req.ifd_data[i].fd=0;
        assert(!update(true,&req,false,&data)&&live==1);assert(info[0].sizeOrCount==2);
        assert(!update(true,&req,true,&data)&&!live&&unmaps==1);
    }else if(!strcmp(argv[1],"listener-imports")){
        struct qseecom_send_modfd_listener_resp rsp={.resp_buf_ptr=message,.resp_len=128};data.type=QSEECOM_LISTENER_SERVICE;data.listener.id=7;
        rsp.ifd_data[0].fd=10;
        assert(!update(true,&rsp,false,&data)&&live==1&&listener.imported[0].dmabuf&&!data.client.imported[0].dmabuf);
        qseecom_release_imports(listener.imported);assert(!live&&unmaps==1);
    }else if(!strcmp(argv[1],"no-remap-on-closed-fd")){
        assert(!update(true,&req,false,&data)&&live==4);map_fail_fd=10;
        assert(!update(true,&req,true,&data)&&maps==4&&!live&&unmaps==4);
    }else assert(!"unknown case");
    puts("ok");return 0;
}
"""


class QseecomModfdTests(NativeTest, unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        source = (DRIVER / "qseecom.c").read_text()
        body = "\n".join(production_function(source, signature) for signature in (
            "static void qseecom_release_imports(", "static int __boundary_checks_offset(",
            "static int __qseecom_update_cmd_buf(", "static int __qseecom_update_cmd_buf_64("))
        cls.compile(wire_headers() + SHIM + body + CASES, "liuqin-qsee-modfd-")

    def test_native_and_64bit_imports_stay_pinned_until_cleanup(self): self.check("pinned-until-cleanup")
    def test_later_fd_mapping_failure_unwinds_previous_imports(self): self.check("map-failure-rollback")
    def test_cache_failure_preserves_errno_and_releases_pre_submit_imports(self): self.check("cache-failure-rollback")
    def test_boundary_error_unmaps_once_and_never_signals_success(self): self.check("bad-offset")
    def test_32bit_field_must_not_truncate_physical_address(self): self.check("reject-32bit-truncation")
    def test_unaligned_64bit_pointer_field_uses_safe_access(self): self.check("unaligned-64bit")
    def test_sg_table_remains_live_until_secure_command_finishes(self): self.check("sg-list")
    def test_listener_pins_its_own_imports_until_response_consumed(self): self.check("listener-imports")
    def test_cleanup_does_not_reimport_a_reused_or_closed_fd(self): self.check("no-remap-on-closed-fd")


if __name__ == "__main__":
    unittest.main()
