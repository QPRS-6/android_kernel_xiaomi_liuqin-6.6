#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-only
"""Fault-inject real audio DMA-BUF and SCM adapters; no DMA/device/key access."""
import unittest

from test_audio_api_semantics import AUDIO, KERNEL, declaration
from test_geni_binding import function_source
from qseecom_test_support import NativeTest


SHIM = r"""
#include <assert.h>
#include <errno.h>
#include <stdbool.h>
#include <stdint.h>
#include <stddef.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
typedef uint64_t u64;
typedef uint64_t dma_addr_t;
typedef uint64_t phys_addr_t;
#define U32_MAX UINT32_MAX
#define EPROBE_DEFER 517
#define GFP_KERNEL 0
#define pr_err(...) ((void)0)
#define pr_debug(...) ((void)0)
#define dev_err(...) ((void)0)
#define ERR_PTR(e) ((void *)(intptr_t)(e))
#define PTR_ERR(p) ((long)(intptr_t)(p))
#define IS_ERR(p) ((uintptr_t)(p)>=(uintptr_t)-4095)
#define IS_ERR_OR_NULL(p) (!(p)||IS_ERR(p))
#define ARRAY_SIZE(a) (sizeof(a)/sizeof((a)[0]))
#define BIT_ULL(x) (1ULL<<(x))
#define check_add_overflow(a,b,p) __builtin_add_overflow(a,b,p)
enum dma_data_direction {DMA_BIDIRECTIONAL};
struct device { void *data; };
static void *dev_get_drvdata(struct device *d){return d->data;}
struct list_head { struct list_head *next,*prev; };
static void list_init(struct list_head *l){l->next=l->prev=l;}
static void list_add_tail(struct list_head *l,struct list_head *h)
{l->prev=h->prev;l->next=h;h->prev->next=l;h->prev=l;}
static void list_del(struct list_head *l){l->prev->next=l->next;l->next->prev=l->prev;}
#define list_for_each_safe(p,n,h) for((p)=(h)->next,(n)=(p)->next;(p)!=(h);(p)=(n),(n)=(p)->next)
#define list_entry(p,t,m) ((t *)((char *)(p)-offsetof(t,m)))
struct mutex { int held; };
static void mutex_lock(struct mutex *m){assert(!m->held);m->held=1;}
static void mutex_unlock(struct mutex *m){assert(m->held);m->held=0;}
struct scatterlist {uint64_t physical,dma;unsigned length,dma_length;struct scatterlist *next;};
struct sg_table {struct scatterlist *sgl;unsigned nents,orig_nents;};
#define for_each_sg(f,s,n,i) for((s)=(f),(i)=0;(i)<(n);(i)++,(s)=(s)->next)
#define sg_phys(s) ((s)->physical)
#define sg_dma_address(s) ((s)->dma)
#define sg_dma_len(s) ((s)->dma_length)
struct dma_buf {size_t size;int refs;};
struct dma_buf_attachment {int live;};
struct iosys_map {union {void *vaddr,*vaddr_iomem;};bool is_iomem;};
#define iosys_map_is_null(m) (!(m)->vaddr)
#define iosys_map_is_set(m) (!!(m)->vaddr)
static void iosys_map_clear(struct iosys_map *m){memset(m,0,sizeof(*m));}
static struct dma_buf buffer;
static struct dma_buf_attachment attachment;
static struct sg_table table;
static struct scatterlist entries[2];
static struct device dev;
static unsigned char ram[8192];
static int alloc_count,alloc_error,get_error,attach_error,map_error,begin_error,vmap_error,end_error,flags_error;
static bool null_get,null_attach,null_table,iomem,null_vmap;
static int mapped,vmapped,cpu_depth,gets,put_calls,begins,ends,unmaps,detaches;
static char cleanup[32];static int cleanup_size;
static void event(char c){assert(cleanup_size<31);cleanup[cleanup_size++]=c;}
static void *kzalloc(size_t bytes,int flags){(void)flags;if(alloc_error)return NULL;alloc_count++;return calloc(1,bytes);}
static void kfree(void *p){if(p){alloc_count--;free(p);}}
static struct dma_buf *dma_buf_get(int fd)
{assert(fd==7);gets++;if(null_get)return NULL;if(get_error)return ERR_PTR(get_error);buffer.refs++;return &buffer;}
static void dma_buf_put(struct dma_buf *b)
{assert(b==&buffer&&!mapped&&!vmapped&&!cpu_depth&&!attachment.live&&b->refs==2);b->refs--;put_calls++;event('p');}
static int dma_buf_get_flags(struct dma_buf *b,unsigned long *f)
{assert(b==&buffer);*f=17;return flags_error;}
static struct dma_buf_attachment *dma_buf_attach(struct dma_buf *b,struct device *d)
{assert(b==&buffer&&d==&dev);if(null_attach)return NULL;if(attach_error)return ERR_PTR(attach_error);assert(!attachment.live);attachment.live=1;return &attachment;}
static struct sg_table *dma_buf_map_attachment_unlocked(struct dma_buf_attachment *a,enum dma_data_direction dir)
{assert(a==&attachment&&a->live&&dir==DMA_BIDIRECTIONAL);if(null_table)return NULL;if(map_error)return ERR_PTR(map_error);mapped=1;return &table;}
static void dma_buf_unmap_attachment_unlocked(struct dma_buf_attachment *a,struct sg_table *t,enum dma_data_direction dir)
{assert(a==&attachment&&t==&table&&mapped&&!vmapped&&!cpu_depth&&dir==DMA_BIDIRECTIONAL);mapped=0;unmaps++;event('u');}
static void dma_buf_detach(struct dma_buf *b,struct dma_buf_attachment *a)
{assert(b==&buffer&&a==&attachment&&a->live&&!mapped);a->live=0;detaches++;event('d');}
static int dma_buf_begin_cpu_access(struct dma_buf *b,enum dma_data_direction dir)
{assert(b==&buffer&&mapped&&dir==DMA_BIDIRECTIONAL);begins++;if(begin_error)return begin_error;cpu_depth++;return 0;}
static int dma_buf_end_cpu_access(struct dma_buf *b,enum dma_data_direction dir)
{assert(b==&buffer&&cpu_depth==1&&dir==DMA_BIDIRECTIONAL);cpu_depth--;ends++;event('e');return end_error;}
static int dma_buf_vmap_unlocked(struct dma_buf *b,struct iosys_map *m)
{assert(b==&buffer&&cpu_depth==1&&mapped&&!vmapped);if(vmap_error)return vmap_error;vmapped=1;m->vaddr=null_vmap?NULL:ram;m->is_iomem=iomem;return 0;}
static void dma_buf_vunmap_unlocked(struct dma_buf *b,struct iosys_map *m)
{assert(b==&buffer&&vmapped&&m->vaddr==(null_vmap?NULL:ram)&&m->is_iomem==iomem);vmapped=0;event('v');}
enum {VMID_HLOS=3,VMID_LPASS=0x16,VMID_ADSP_HEAP=0x25};
#define PERM_READ 4
#define PERM_WRITE 2
#define PERM_EXEC 1
struct qcom_scm_vmperm {int vmid,perm;};
static bool scm_available=true;
static int scm_error,scm_calls;
static u64 expected_source;
static bool expected_assign;
static bool qcom_scm_is_available(void){return scm_available;}
static int qcom_scm_assign_mem(phys_addr_t pa,size_t len,u64 *src,const struct qcom_scm_vmperm *dst,unsigned count)
{
    assert(pa==0x80000000&&len==4096&&*src==expected_source);scm_calls++;
    if(expected_assign){assert(count==2&&dst[0].vmid==VMID_LPASS&&dst[1].vmid==VMID_ADSP_HEAP&&dst[0].perm==6&&dst[1].perm==6);}
    else assert(count==1&&dst[0].vmid==VMID_HLOS&&dst[0].perm==7);
    return scm_error;
}
"""

CASES = r"""
static void reset(void)
{
    assert(!alloc_count);buffer=(struct dma_buf){.size=4096,.refs=1};
    attachment=(struct dma_buf_attachment){0};
    entries[0]=(struct scatterlist){0x80000000,0x10000000,4096,4096,&entries[1]};
    entries[1]=(struct scatterlist){0x80001000,0x10001000,4096,4096,NULL};
    table=(struct sg_table){entries,1,1};
    alloc_error=get_error=attach_error=map_error=begin_error=vmap_error=end_error=flags_error=0;
    null_get=null_attach=null_table=iomem=null_vmap=false;
    mapped=vmapped=cpu_depth=gets=put_calls=begins=ends=unmaps=detaches=cleanup_size=0;memset(cleanup,0,sizeof(cleanup));
}
static void fail_import(struct msm_audio_ion_private *ion,int expected,const char *unwind)
{
    struct dma_buf *b=(void*)0x11;dma_addr_t addr=42;size_t len=42;void *va=(void*)0x22;
    assert(msm_audio_ion_import(&b,7,NULL,0,&addr,&len,&va,ion)==expected);
    assert(!b&&!addr&&!len&&!va&&buffer.refs==1&&!alloc_count&&!mapped&&!vmapped&&!cpu_depth);
    assert(!strcmp(cleanup,unwind));
}
int main(int argc,char **argv)
{
    assert(argc==2);reset();
    struct msm_audio_ion_private ion={.smmu_enabled=true,.cb_dev=&dev,.device_status=1,.smmu_sid_bits=1ULL<<32};
    list_init(&ion.alloc_list);dev.data=&ion;
    if(!strcmp(argv[1],"get-alloc-attach")) {
        get_error=-EBADF;fail_import(&ion,-EBADF,"");
        reset();null_get=true;fail_import(&ion,-EINVAL,"");
        reset();alloc_error=1;fail_import(&ion,-ENOMEM,"p");
        reset();attach_error=-EACCES;fail_import(&ion,-EACCES,"p");
        reset();null_attach=true;fail_import(&ion,-EINVAL,"p");
    } else if(!strcmp(argv[1],"attachment-errors")) {
        map_error=-EIO;fail_import(&ion,-EIO,"dp");
        reset();null_table=true;fail_import(&ion,-EINVAL,"dp");
        reset();entries[0].dma_length=2000;fail_import(&ion,-EINVAL,"udp");
        reset();buffer.size=0;fail_import(&ion,-EINVAL,"udp");
    } else if(!strcmp(argv[1],"CPU-rollback")) {
        begin_error=-EINTR;fail_import(&ion,-EINTR,"udp");assert(!ends);
        reset();vmap_error=-ENOMEM;fail_import(&ion,-ENOMEM,"eudp");
        reset();vmap_error=-ENOMEM;end_error=-EIO;fail_import(&ion,-ENOMEM,"eudp");
        reset();iomem=true;fail_import(&ion,-EOPNOTSUPP,"veudp");
        reset();null_vmap=true;fail_import(&ion,-EOPNOTSUPP,"veudp");
    } else if(!strcmp(argv[1],"successful-SMMU-lifetime")) {
        struct dma_buf *b;dma_addr_t addr;size_t len;void *va;
        assert(!msm_audio_ion_import(&b,7,NULL,0,&addr,&len,&va,&ion));
        assert(addr==0x110000000ULL&&len==4096&&va==ram&&alloc_count==1&&cpu_depth==1);
        end_error=-EIO;assert(msm_audio_ion_free(b,&ion)==-EIO);
        assert(!strcmp(cleanup,"veudp")&&!alloc_count&&buffer.refs==1);
        assert(msm_audio_ion_free(b,&ion)==-EINVAL&&put_calls==1);
    } else if(!strcmp(argv[1],"linear-SG-not-first-page")) {
        table.nents=table.orig_nents=2;buffer.size=8192;
        struct dma_buf *b;dma_addr_t addr;size_t len;void *va;
        assert(!msm_audio_ion_import(&b,7,NULL,0,&addr,&len,&va,&ion));
        assert(!msm_audio_ion_free(b,&ion));
        reset();table.nents=table.orig_nents=2;buffer.size=8192;entries[1].dma++;
        fail_import(&ion,-EINVAL,"udp");
        reset();entries[0].dma=UINT64_MAX-10;fail_import(&ion,-EOVERFLOW,"udp");
        reset();entries[0].dma=UINT32_MAX-2047;fail_import(&ion,-EOVERFLOW,"udp");
    } else if(!strcmp(argv[1],"CMA-physical-not-IOVA")) {
        ion.smmu_enabled=false;struct dma_buf *b;dma_addr_t addr;size_t len;void *va;
        assert(!msm_audio_ion_import(&b,7,NULL,0,&addr,&len,&va,&ion));
        assert(addr==0x80000000&&va==NULL&&!begins);
        assert(!msm_audio_ion_free(b,&ion)&&!strcmp(cleanup,"udp"));
        reset();table.nents=table.orig_nents=2;buffer.size=8192;entries[1].physical++;
        fail_import(&ion,-EINVAL,"udp");
    } else if(!strcmp(argv[1],"secure-ownership-failure-retained")) {
        ion.smmu_enabled=false;
        struct msm_audio_fd_data entry={.paddr=0x80000000,.plen=4096,.dev=&dev};
        expected_source=BIT_ULL(VMID_HLOS);expected_assign=true;
        assert(!msm_audio_assign_memory(&entry,true)&&entry.hyp_assign&&scm_calls==1);
        expected_source=BIT_ULL(VMID_LPASS)|BIT_ULL(VMID_ADSP_HEAP);expected_assign=false;scm_error=-EACCES;
        assert(msm_audio_hyp_unassign(&entry)==-EACCES&&entry.hyp_assign&&scm_calls==2);
        scm_error=0;assert(!msm_audio_hyp_unassign(&entry)&&!entry.hyp_assign&&scm_calls==3);
        ion.smmu_enabled=true;assert(msm_audio_assign_memory(&entry,true)==-EOPNOTSUPP&&scm_calls==3);
        ion.smmu_enabled=false;scm_available=false;assert(msm_audio_assign_memory(&entry,true)==-EPROBE_DEFER);
    } else assert(!"unknown case");
    puts("ok");return 0;
}
"""


class AudioDMALifecycleTests(NativeTest, unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        text = (AUDIO / "dsp/msm_audio_ion.c").read_text()
        private = r"""
struct msm_audio_ion_private {bool smmu_enabled;struct device *cb_dev;unsigned device_status;
    struct list_head alloc_list;struct mutex list_mutex;uint64_t smmu_sid_bits;};
#define MSM_AUDIO_ION_PROBED 1
"""
        private += declaration(text, "struct msm_audio_alloc_data {")
        private += declaration(text, "struct msm_audio_fd_data {")
        signatures = ("static void msm_audio_ion_add_allocation(",
                      "static int msm_audio_ion_map_kernel(", "static int msm_audio_ion_unmap_kernel(",
                      "static int msm_audio_dma_buf_address(", "static int msm_audio_dma_buf_map(",
                      "static int msm_audio_dma_buf_unmap(", "static int msm_audio_ion_import(",
                      "static int msm_audio_ion_free(", "static int msm_audio_assign_memory(",
                      "static int msm_audio_hyp_unassign(")
        body = "".join(function_source(text, s) for s in signatures)
        cls.compile(SHIM + private + body + CASES, "liuqin-audio-dma-", ("-Werror=implicit-function-declaration",))

    def test_get_alloc_and_attach_fail_drop_only_owned_ref(self): self.check("get-alloc-attach")
    def test_attachment_null_short_and_errno_keep_balanced_unwind(self): self.check("attachment-errors")
    def test_CPU_begin_vmap_IOMEM_errors_never_claim_mapping(self): self.check("CPU-rollback")
    def test_real_SMMU_SID_address_and_full_end_error_cleanup(self): self.check("successful-SMMU-lifetime")
    def test_all_mapped_SG_segments_linear_and_nonoverflowing(self): self.check("linear-SG-not-first-page")
    def test_CMA_physical_contiguity_is_not_an_IOVA(self): self.check("CMA-physical-not-IOVA")
    def test_real_SCM_source_dest_permissions_and_failed_reclaim_retained(self): self.check("secure-ownership-failure-retained")


if __name__ == "__main__":
    unittest.main()
