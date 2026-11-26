#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-only
"""Execute production video DMA/firmware/IOMMU lifecycles on host, never hardware."""
import hashlib
import unittest

from qseecom_test_support import KERNEL, NativeTest, production_function
from test_audio_api_semantics import declaration

VIDEO = KERNEL.parent / "android_kernel_xiaomi_sm8450-modules-6.6/qcom/opensource/video-driver"
PROVENANCE = {}


def record(name, paths):
    PROVENANCE[name] = {"source_sha256": {str(p): hashlib.sha256(p.read_bytes()).hexdigest() for p in paths},
                        "production_functions_executed": True, "hardware_executed": False}


COMMON = r'''
#include <assert.h>
#include <errno.h>
#include <stdbool.h>
#include <stdint.h>
#include <stddef.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <limits.h>
typedef uint64_t u64;typedef uint32_t u32;typedef unsigned char u8;
#define GFP_KERNEL 0
#define U32_MAX UINT32_MAX
#define EPROBE_DEFER 517
#define KERNEL_VERSION(a,b,c) (((a)<<16)+((b)<<8)+(c))
#define LINUX_VERSION_CODE KERNEL_VERSION(6,6,144)
#define ARRAY_SIZE(a) (sizeof(a)/sizeof((a)[0]))
#define ERR_PTR(e) ((void *)(intptr_t)(e))
#define PTR_ERR(p) ((long)(intptr_t)(p))
#define IS_ERR(p) ((uintptr_t)(p)>=(uintptr_t)-4095)
#define IS_ERR_OR_NULL(p) (!(p)||IS_ERR(p))
#define d_vpr_e(...) ((void)0)
#define d_vpr_h(...) ((void)0)
#define d_vpr_l(...) ((void)0)
#define i_vpr_e(...) ((void)0)
#define dev_err(...) ((void)0)
#define pr_err(...) ((void)0)
#define trace_msm_vidc_dma_buffer(...) ((void)0)
#define SZ_4K 4096
#define ALIGN(v,a) (((v)+(a)-1)&~((a)-1))
#define check_add_overflow(a,b,p) __builtin_add_overflow(a,b,p)
enum {DMA_BIDIRECTIONAL};
struct list_head{struct list_head *next,*prev;};
static __attribute__((unused)) void INIT_LIST_HEAD(struct list_head*h){h->next=h->prev=h;}
static __attribute__((unused)) void list_add_tail(struct list_head*n,struct list_head*h){n->prev=h->prev;n->next=h;h->prev->next=n;h->prev=n;}
static __attribute__((unused)) void list_del_init(struct list_head*n){n->prev->next=n->next;n->next->prev=n->prev;INIT_LIST_HEAD(n);}
#define list_for_each_entry(p,h,m) for((p)=(void*)((char*)(h)->next - offsetof(__typeof__(*(p)),m));&(p)->m!=(h);(p)=(void*)((char*)(p)->m.next - offsetof(__typeof__(*(p)),m)))
'''

MEMORY_SHIM = COMMON + r'''
enum msm_vidc_buffer_region{MSM_VIDC_REGION_NONE,MSM_VIDC_NON_SECURE,MSM_VIDC_NON_SECURE_PIXEL,MSM_VIDC_SECURE_PIXEL,MSM_VIDC_SECURE_NONPIXEL,MSM_VIDC_SECURE_BITSTREAM};
enum{MSM_VIDC_BUF_QUEUE=1,MSM_VIDC_BUF_BIN=2,MSM_VIDC_BUF_INPUT=3,MSM_VIDC_BUF_OUTPUT=4};
#define DMA_ATTR_DELAYED_UNMAP (1UL<<17)
#define DMA_ATTR_SKIP_CPU_SYNC (1UL<<5)
#define DMA_ATTR_SYS_CACHE (1UL<<10)
#define VMID_CP_BITSTREAM 9
#define PERM_READ 4
#define PERM_WRITE 2
struct device{int unused;};
struct dma_buf{size_t size;int refs;bool secure,known;};
struct dma_heap{int refs;};
struct iosys_map{void*vaddr;bool is_iomem;};
#define iosys_map_is_null(m) (!(m)->vaddr)
static void iosys_map_clear(struct iosys_map*m){memset(m,0,sizeof(*m));}
struct dma_buf_attachment{struct dma_buf*dmabuf;unsigned long dma_map_attrs;int live;};
struct scatterlist{u64 dma_address;unsigned dma_length;struct scatterlist*next;};
struct sg_table{struct scatterlist*sgl;unsigned nents;};
#define for_each_sg(head,s,n,i) for((s)=(head),(i)=0;(unsigned)(i)<(n);(i)++,(s)=(s)->next)
#define sg_dma_address(s) ((s)->dma_address)
#define sg_dma_len(s) ((s)->dma_length)
struct context_bank_info{struct list_head list;const char*name;struct device*dev;bool is_secure;struct{u32 start,size;}addr_range;};
struct msm_vidc_dt{struct list_head context_banks;bool sys_cache_present;};
struct msm_vidc_core{struct msm_vidc_dt*dt;bool is_non_coherent;};
struct msm_vidc_map{u32 type,region,refcount;u64 device_addr;struct dma_buf*dmabuf;struct sg_table*table;struct dma_buf_attachment*attach;bool skip_delayed_unmap;};
struct msm_vidc_alloc{u32 type,region,size;bool secure,map_kernel;struct dma_buf*dmabuf;struct iosys_map dmabuf_map;void*kvaddr;};
struct mem_buf_lend_kernel_arg{unsigned nr_acl_entries;int*vmids,*perms;void*reserved;};
static struct dma_buf buffer;static struct dma_heap heap;
static struct dma_buf_attachment attachment;static struct sg_table table;
static struct scatterlist sg[2];static struct device dev;static unsigned char ram[8192];
static int attach_error,map_error,alloc_error,begin_error,vmap_error,end_error,lend_error;
static bool no_heap,null_alloc,io_map,null_map;
static int mapped,vmapped,cpu,attaches,detaches,unmaps,put_count,begins,ends,lends;
static char selected_heap[64];
static void*to_mem_buf_vmperm(struct dma_buf*b){return b->known?b:ERR_PTR(-EOPNOTSUPP);}
static bool mem_buf_dma_buf_exclusive_owner(struct dma_buf*b){assert(b->known);return !b->secure;}
static struct dma_buf_attachment*dma_buf_attach(struct dma_buf*b,struct device*d){assert(b==&buffer&&d==&dev);attaches++;if(attach_error)return ERR_PTR(attach_error);attachment=(struct dma_buf_attachment){.dmabuf=b,.live=1};return &attachment;}
static struct sg_table*dma_buf_map_attachment_unlocked(struct dma_buf_attachment*a,int dir){assert(a==&attachment&&a->live&&dir==DMA_BIDIRECTIONAL);if(map_error)return ERR_PTR(map_error);mapped++;return &table;}
static void dma_buf_unmap_attachment_unlocked(struct dma_buf_attachment*a,struct sg_table*t,int dir){assert(a==&attachment&&t==&table&&mapped==1&&dir==DMA_BIDIRECTIONAL);mapped--;unmaps++;}
static void dma_buf_detach(struct dma_buf*b,struct dma_buf_attachment*a){assert(b==&buffer&&a==&attachment&&a->live&&!mapped);a->live=0;detaches++;}
static struct dma_heap*dma_heap_find(const char*n){strcpy(selected_heap,n);if(no_heap)return NULL;heap.refs++;return &heap;}
static struct dma_buf*dma_heap_buffer_alloc(struct dma_heap*h,size_t n,unsigned f,u64 flags){assert(h==&heap&&h->refs==1&&n==4096&&!f&&!flags);if(alloc_error)return ERR_PTR(alloc_error);if(null_alloc)return NULL;buffer.refs++;return &buffer;}
static void dma_heap_put(struct dma_heap*h){assert(h==&heap&&h->refs==1);h->refs--;}
static void dma_heap_buffer_free(struct dma_buf*b){assert(b==&buffer&&!cpu&&!vmapped&&buffer.refs==1);b->refs--;put_count++;}
static int mem_buf_lend(struct dma_buf*b,struct mem_buf_lend_kernel_arg*a){assert(b==&buffer&&a->nr_acl_entries==1&&a->vmids[0]==9&&a->perms[0]==6&&!a->reserved);lends++;return lend_error;}
static int dma_buf_begin_cpu_access(struct dma_buf*b,int d){assert(b==&buffer&&d==DMA_BIDIRECTIONAL);begins++;if(begin_error)return begin_error;cpu++;return 0;}
static int dma_buf_end_cpu_access(struct dma_buf*b,int d){assert(b==&buffer&&cpu==1&&d==DMA_BIDIRECTIONAL);cpu--;ends++;return end_error;}
static int dma_buf_vmap_unlocked(struct dma_buf*b,struct iosys_map*m){assert(b==&buffer&&cpu==1&&!vmapped);if(vmap_error)return vmap_error;vmapped=1;m->vaddr=null_map?NULL:ram;m->is_iomem=io_map;return 0;}
static void dma_buf_vunmap_unlocked(struct dma_buf*b,struct iosys_map*m){assert(b==&buffer&&vmapped==1&&m->vaddr==(null_map?NULL:ram));vmapped=0;}
static void* vzalloc(unsigned long n){return calloc(1,n);}static void vfree(void*p){free(p);}
int msm_vidc_memory_free(struct msm_vidc_core*,struct msm_vidc_alloc*);
static void reset(void){buffer=(struct dma_buf){.size=4096,.known=true};heap=(struct dma_heap){0};attachment=(struct dma_buf_attachment){0};sg[0]=(struct scatterlist){0x10000000,4096,&sg[1]};sg[1]=(struct scatterlist){0x10001000,0,NULL};table=(struct sg_table){sg,1};}
'''

MEMORY_CASES = r'''
int main(int argc,char**argv){assert(argc==2);reset();const char*t=argv[1];struct msm_vidc_dt dt={.sys_cache_present=true};INIT_LIST_HEAD(&dt.context_banks);struct context_bank_info cb={.name="venus_ns",.dev=&dev,.addr_range={0x10000000,0x10000000}};list_add_tail(&cb.list,&dt.context_banks);struct msm_vidc_core core={.dt=&dt};struct msm_vidc_map map={.type=MSM_VIDC_BUF_INPUT,.region=MSM_VIDC_NON_SECURE,.dmabuf=&buffer};struct msm_vidc_alloc alloc={.type=MSM_VIDC_BUF_QUEUE,.region=MSM_VIDC_NON_SECURE,.size=4096,.map_kernel=true};
if(!strcmp(t,"map-valid")||!strcmp(t,"map-delayed-off")||!strcmp(t,"map-two-contiguous")){if(!strcmp(t,"map-delayed-off"))map.skip_delayed_unmap=true;if(!strcmp(t,"map-two-contiguous")){table.nents=2;sg[0].dma_length=2048;sg[1].dma_address=0x10000800;sg[1].dma_length=2048;}assert(!msm_vidc_memory_map(&core,&map));assert(map.refcount==1&&map.device_addr==0x10000000&&mapped==1);assert(attachment.dma_map_attrs==(DMA_ATTR_SKIP_CPU_SYNC|DMA_ATTR_SYS_CACHE|(map.skip_delayed_unmap?0:DMA_ATTR_DELAYED_UNMAP)));assert(!msm_vidc_memory_map(&core,&map)&&map.refcount==2&&attaches==1);assert(!msm_vidc_memory_unmap(&core,&map)&&map.refcount==1&&mapped==1);assert(!msm_vidc_memory_unmap(&core,&map)&&!mapped&&!map.device_addr&&!map.table&&!map.attach&&detaches==1);}
else if(!strcmp(t,"map-ref-overflow")){map.refcount=U32_MAX;assert(msm_vidc_memory_map(&core,&map)==-EOVERFLOW&&map.refcount==U32_MAX&&!attaches);}
else if(!strncmp(t,"map-",4)){int expected=-EINVAL;if(!strcmp(t,"map-attach-error")){attach_error=-EACCES;expected=-EACCES;}else if(!strcmp(t,"map-error")){map_error=-ENOMEM;expected=-ENOMEM;}else if(!strcmp(t,"map-unknown-exporter")){buffer.known=false;expected=-EOPNOTSUPP;}else if(!strcmp(t,"map-secure-to-ns"))buffer.secure=true;else if(!strcmp(t,"map-ns-to-secure"))map.region=MSM_VIDC_SECURE_PIXEL;else if(!strcmp(t,"map-no-bank")){map.region=99;buffer.secure=true;expected=-EIO;}else if(!strcmp(t,"map-empty"))table.nents=0;else if(!strcmp(t,"map-null-sgl"))table.sgl=NULL;else if(!strcmp(t,"map-discontinuous")){table.nents=2;sg[0].dma_length=2048;sg[1].dma_address=0x10002000;sg[1].dma_length=2048;}else if(!strcmp(t,"map-short")){sg[0].dma_length=1024;expected=-ERANGE;}else if(!strcmp(t,"map-outside-bank")){sg[0].dma_address=0x30000000;expected=-ERANGE;}else if(!strcmp(t,"map-32bit-overflow")){cb.addr_range.start=0xfffff000;cb.addr_range.size=8192;sg[0].dma_address=0xfffff000;sg[0].dma_length=8192;expected=-ERANGE;}else assert(0);assert(msm_vidc_memory_map(&core,&map)==expected&&!map.refcount&&!map.device_addr&&!mapped&&!attachment.live);}
else if(!strcmp(t,"bank-boundary")){assert(!get_context_bank(&core,6));assert(!get_context_bank(&core,0));}
else if(!strcmp(t,"vmem-double")){void*p=malloc(16),*save=p;assert(msm_vidc_vmem_alloc(16,&p,"test")==-EINVAL&&p==save);free(p);}
else if(!strcmp(t,"alloc-valid")||!strcmp(t,"alloc-free-end-error")||!strcmp(t,"alloc-secure-bin")){if(!strcmp(t,"alloc-secure-bin")){alloc.type=MSM_VIDC_BUF_BIN;alloc.region=MSM_VIDC_SECURE_BITSTREAM;alloc.secure=true;alloc.map_kernel=false;}assert(!msm_vidc_memory_alloc(&core,&alloc)&&alloc.dmabuf==&buffer&&!heap.refs);if(alloc.map_kernel)assert(cpu==1&&vmapped==1&&alloc.kvaddr==ram);else assert(lends==1);if(!strcmp(t,"alloc-free-end-error"))end_error=-EIO;assert(msm_vidc_memory_free(&core,&alloc)==end_error&&!alloc.dmabuf&&!alloc.kvaddr&&!buffer.refs&&!cpu&&!vmapped&&put_count==1);}
else if(!strncmp(t,"alloc-",6)){int expected=-ENOMEM;if(!strcmp(t,"alloc-no-heap"))no_heap=true;else if(!strcmp(t,"alloc-heap-error")){alloc_error=-EACCES;expected=-EACCES;}else if(!strcmp(t,"alloc-null"))null_alloc=true;else if(!strcmp(t,"alloc-begin-error")){begin_error=-EINTR;expected=-EINTR;}else if(!strcmp(t,"alloc-vmap-error")){vmap_error=-EFAULT;expected=-EFAULT;}else if(!strcmp(t,"alloc-iomem")){io_map=true;expected=-EOPNOTSUPP;}else if(!strcmp(t,"alloc-null-map")){null_map=true;expected=-EOPNOTSUPP;}else if(!strcmp(t,"alloc-lend-error")){alloc.secure=true;alloc.type=MSM_VIDC_BUF_BIN;alloc.region=MSM_VIDC_SECURE_BITSTREAM;lend_error=-EPERM;expected=-EPERM;}else if(!strcmp(t,"alloc-zero")){alloc.size=0;expected=-EINVAL;}else if(!strcmp(t,"alloc-invalid-secure")){alloc.secure=true;alloc.region=99;expected=-EINVAL;}else assert(0);assert(msm_vidc_memory_alloc(&core,&alloc)==expected&&!buffer.refs&&!heap.refs&&!cpu&&!vmapped&&!alloc.dmabuf);}
else assert(0);puts("ok");return 0;}
'''


class VideoMemoryTests(NativeTest, unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        p = VIDEO / "driver/vidc/src/msm_vidc_memory.c"
        text = p.read_text()
        source = MEMORY_SHIM + declaration(text, "struct msm_vidc_buf_region_name {")
        for sig in ("struct context_bank_info *get_context_bank(", "static bool is_non_secure_buffer(",
                    "int msm_vidc_memory_map(", "int msm_vidc_memory_unmap(", "int msm_vidc_vmem_alloc(",
                    "int msm_vidc_memory_alloc(", "int msm_vidc_memory_free("):
            source += production_function(text, sig)
        cls.compile(source + MEMORY_CASES, "video-memory-", extra_flags=("-fno-pie", "-no-pie"))
        record(cls.__name__, [p])


MEMORY_NAMES = ("map-valid", "map-delayed-off", "map-two-contiguous", "map-ref-overflow", "map-attach-error",
                "map-error", "map-unknown-exporter", "map-secure-to-ns", "map-ns-to-secure", "map-no-bank",
                "map-empty", "map-null-sgl", "map-discontinuous", "map-short", "map-outside-bank", "map-32bit-overflow",
                "bank-boundary", "vmem-double", "alloc-valid", "alloc-free-end-error", "alloc-secure-bin",
                "alloc-no-heap", "alloc-heap-error", "alloc-null", "alloc-begin-error", "alloc-vmap-error",
                "alloc-iomem", "alloc-null-map", "alloc-lend-error", "alloc-zero", "alloc-invalid-secure")
for case in MEMORY_NAMES:
    setattr(VideoMemoryTests, "test_" + case.replace("-", "_"), lambda self, c=case: self.check(c))


FIRMWARE_SHIM = COMMON + r'''
#define MAX_FIRMWARE_NAME_SIZE 128
#define MEMREMAP_WC 1
#define scnprintf snprintf
typedef uint64_t phys_addr_t;
struct device_node{int unused;};struct device{struct device_node*of_node;struct device*parent;};
struct platform_device{struct device dev;};struct firmware{int unused;};
struct resource{u64 start,end;};
static u64 resource_size(struct resource*r){return r->end-r->start+1;}
static struct device_node node;static struct firmware fw;static char name[128];static unsigned char ram[8192];
static int prop_error,pas=9,res_error,request_error,mdt_error,auth_error;
static ssize_t image_size=4096;static bool no_node,no_remap;static int nodes,fwrefs,mappings,awake,loads,auths;
static int of_property_read_u32(struct device_node*n,const char*k,int*p){assert(n==&node&&!strcmp(k,"pas-id"));*p=pas;return prop_error;}
static struct device_node*of_parse_phandle(struct device_node*n,const char*k,unsigned idx){assert(n==&node&&!strcmp(k,"memory-region")&&!idx);if(no_node)return NULL;nodes++;return &node;}
static int of_address_to_resource(struct device_node*n,unsigned idx,struct resource*r){assert(n==&node&&nodes==1&&!idx);*r=(struct resource){0x80000000,0x80001fff};return res_error;}
static void of_node_put(struct device_node*n){assert(n==&node&&nodes==1);nodes--;}
static int request_firmware(const struct firmware**f,const char*n,struct device*d){assert(d&&strstr(n,".mbn"));strcpy(name,n);if(request_error)return request_error;fwrefs++;*f=&fw;return 0;}
static ssize_t qcom_mdt_get_size(const struct firmware*f){assert(f==&fw&&fwrefs==1);return image_size;}
static void*memremap(u64 p,size_t n,int type){assert(p==0x80000000&&n==8192&&type==MEMREMAP_WC);if(no_remap)return NULL;mappings++;return ram;}
static void memunmap(void*v){assert(v==ram&&mappings==1);mappings--;}
static void release_firmware(const struct firmware*f){assert(f==&fw&&fwrefs==1);fwrefs--;}
static void pm_stay_awake(struct device*d){assert(d);awake++;}
static void pm_relax(struct device*d){assert(d&&awake==1);awake--;}
static int qcom_mdt_load(struct device*d,const struct firmware*f,const char*n,int id,void*v,u64 p,size_t size,void*reloc){assert(d&&f==&fw&&!strcmp(name,n)&&id==9&&v==ram&&p==0x80000000&&size==8192&&!reloc&&awake==1);loads++;return mdt_error;}
static int qcom_scm_pas_auth_and_reset(int id){assert(id==9&&fwrefs==1&&mappings==1);auths++;return auth_error;}
'''


class VideoFirmwareLoadTests(NativeTest, unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        p = VIDEO / "driver/vidc/src/venus_hfi.c"
        cases = r'''
int main(int argc,char**argv){assert(argc==2);const char*t=argv[1];struct device parent={.of_node=&node};struct platform_device p={.dev={.of_node=&node,.parent=&parent}};int expected=9;
if(!strcmp(t,"fw-request-error")){request_error=-ENOENT;expected=-ENOENT;}else if(!strcmp(t,"fw-auth-error")){auth_error=-EACCES;expected=-EACCES;}else if(!strcmp(t,"fw-mdt-error")){mdt_error=-EIO;expected=-EIO;}else if(!strcmp(t,"fw-remap-error")){no_remap=true;expected=-ENOMEM;}else if(!strcmp(t,"fw-size-negative")){image_size=-EINVAL;expected=-EINVAL;}else if(!strcmp(t,"fw-size-zero")){image_size=0;expected=-EINVAL;}else if(!strcmp(t,"fw-size-large")){image_size=16384;expected=-EINVAL;}else if(!strcmp(t,"fw-no-node")){no_node=true;expected=-EINVAL;}else if(!strcmp(t,"fw-resource-error")){res_error=-EFAULT;expected=-EFAULT;}else if(!strcmp(t,"fw-prop-error")){prop_error=-EINVAL;expected=-EINVAL;}else if(!strcmp(t,"fw-pas-zero")){pas=0;expected=-EINVAL;}else assert(!strcmp(t,"fw-success"));
assert(__load_fw_to_memory(&p,"vpu20_4v")==expected&&!nodes&&!fwrefs&&!mappings&&!awake);if(!strcmp(t,"fw-success"))assert(loads==1&&auths==1&&!strcmp(name,"vpu20_4v.mbn"));if(mdt_error)assert(!auths);puts("ok");return 0;}
'''
        cls.compile(FIRMWARE_SHIM + production_function(p.read_text(), "static int __load_fw_to_memory(") + cases,
                    "video-firmware-", extra_flags=("-fno-pie", "-no-pie"))
        record(cls.__name__, [p])


for case in ("fw-success", "fw-request-error", "fw-auth-error", "fw-mdt-error", "fw-remap-error", "fw-size-negative",
             "fw-size-zero", "fw-size-large", "fw-no-node", "fw-resource-error", "fw-prop-error", "fw-pas-zero"):
    setattr(VideoFirmwareLoadTests, "test_" + case.replace("-", "_"), lambda self, c=case: self.check(c))


class VideoHandshakeTests(NativeTest, unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        driver = VIDEO / "driver/vidc/src/msm_vidc_driver.c"
        response = VIDEO / "driver/vidc/src/venus_hfi_response.c"
        shim = COMMON + r'''
enum{MSM_VIDC_CORE_DEINIT,MSM_VIDC_CORE_INIT_WAIT,MSM_VIDC_CORE_INIT,HW_RESPONSE_TIMEOUT};
#define HFI_CMD_INIT 0x01000001
#define HFI_FW_FLAGS_SUCCESS 1
struct completion{unsigned done;};struct capability{unsigned value;};
struct msm_vidc_core{unsigned state;struct completion init_done;struct capability*capabilities;bool smmu_fault_handled,pm_suspended;struct{bool trigger;}ssr;};
struct hfi_packet{u32 type,flags;};static int held,starts,deinits;static int start_error;static bool timeout,aborted;static unsigned begin_done;
static void core_lock(struct msm_vidc_core*c,const char*f){(void)c;(void)f;assert(!held);held=1;}
static void core_unlock(struct msm_vidc_core*c,const char*f){(void)c;(void)f;assert(held);held=0;}
static int msm_vidc_core_init_wait(struct msm_vidc_core*c){assert(held);return c->state==MSM_VIDC_CORE_INIT_WAIT?-EBUSY:0;}
static void msm_vidc_change_core_state(struct msm_vidc_core*c,unsigned s,const char*f){(void)f;c->state=s;}
static void reinit_completion(struct completion*c){c->done=0;}
static void complete(struct completion*c){c->done++;}
static int venus_hfi_core_init(struct msm_vidc_core*c){assert(held);starts++;begin_done=c->init_done.done;return start_error;}
static unsigned msecs_to_jiffies(unsigned n){return n;}
static unsigned wait_for_completion_timeout(struct completion*c,unsigned n){assert(!held&&n==200);if(timeout)return c->done;if(aborted)return 1;return 1;}
static int msm_vidc_core_deinit_locked(struct msm_vidc_core*c,bool force){assert(force&&held);c->state=MSM_VIDC_CORE_DEINIT;deinits++;return 0;}
'''
        body = production_function(driver.read_text(), "int msm_vidc_core_init(")
        # Inject an abort at the same wait point; production state test is unchanged.
        shim = shim.replace("if(aborted)return 1;", "if(aborted){active_core->state=MSM_VIDC_CORE_DEINIT;return 1;}")
        shim = shim.replace("static unsigned wait_for_completion_timeout", "static struct msm_vidc_core*active_core;\nstatic unsigned wait_for_completion_timeout")
        cases = r'''
int main(int argc,char**argv){assert(argc==2);const char*t=argv[1];struct capability caps[4]={{0}};caps[HW_RESPONSE_TIMEOUT].value=200;struct msm_vidc_core core={.state=MSM_VIDC_CORE_DEINIT,.capabilities=caps};active_core=&core;
if(!strcmp(t,"handshake-stale")){core.init_done.done=1;timeout=true;assert(msm_vidc_core_init(&core)==-ETIMEDOUT&&begin_done==0&&starts==1&&deinits==1);}
else if(!strcmp(t,"handshake-start-error")){start_error=-EACCES;assert(msm_vidc_core_init(&core)==-EACCES&&deinits==1);}
else if(!strcmp(t,"handshake-abort")){aborted=true;assert(msm_vidc_core_init(&core)==-EIO&&deinits==1);}
else if(!strcmp(t,"handshake-active")){core.state=MSM_VIDC_CORE_INIT;assert(!msm_vidc_core_init(&core)&&!starts&&!deinits);}
else if(!strcmp(t,"handshake-success")){assert(!msm_vidc_core_init(&core)&&core.state==MSM_VIDC_CORE_INIT&&starts==1&&!deinits);}
else {struct hfi_packet pkt={.type=HFI_CMD_INIT,.flags=1};core.state=MSM_VIDC_CORE_INIT_WAIT;if(!strcmp(t,"reply-wrong-type")){pkt.type++;assert(handle_system_init(&core,&pkt)==-EINVAL&&!core.init_done.done);}else if(!strcmp(t,"reply-late")){core.state=MSM_VIDC_CORE_DEINIT;assert(handle_system_init(&core,&pkt)==-EINVAL&&!core.init_done.done);}else if(!strcmp(t,"reply-failed")){pkt.flags=0;assert(!handle_system_init(&core,&pkt)&&!core.init_done.done);}else {assert(!strcmp(t,"reply-success"));assert(!handle_system_init(&core,&pkt)&&core.init_done.done==1);}}
assert(!held);puts("ok");return 0;}
'''
        cls.compile(shim + body + production_function(response.read_text(), "static int handle_system_init(") + cases,
                    "video-handshake-", extra_flags=("-fno-pie", "-no-pie"))
        record(cls.__name__, [driver, response])


for case in ("handshake-stale", "handshake-start-error", "handshake-abort", "handshake-active", "handshake-success",
             "reply-wrong-type", "reply-late", "reply-failed", "reply-success"):
    setattr(VideoHandshakeTests, "test_" + case.replace("-", "_"), lambda self, c=case: self.check(c))


class VideoIommuPolicyTests(NativeTest, unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        p = KERNEL / "drivers/iommu/qcom-iommu-util.c"
        shim = COMMON + r'''
#define QCOM_IOVAD_VENDOR_BEST_FIT_MASK (1ULL<<16)
#define QCOM_IOVAD_VENDOR_MAX_ALIGN_SHIFT_MASK 255
#define DMA_ATTR_SYS_CACHE (1UL<<10)
#define DMA_ATTR_SYS_CACHE_NWA (1UL<<11)
#define IOMMU_SYS_CACHE (1<<6)
#define IOMMU_SYS_CACHE_NWA (1<<7)
struct device_node{bool video,best_fit;u32 shift;};struct device{struct device_node*of_node;};
struct iova_domain{u64 android_vendor_data1;};static bool cape;
static bool of_machine_is_compatible(const char*n){assert(!strcmp(n,"qcom,cape"));return cape;}
static bool of_device_is_compatible(struct device_node*n,const char*k){assert(!strcmp(k,"qcom,msm-vidc,context-bank"));return n->video;}
static bool of_property_read_bool(struct device_node*n,const char*k){assert(!strcmp(k,"qcom,iova-best-fit"));return n->best_fit;}
static int of_property_read_u32(struct device_node*n,const char*k,u32*v){assert(!strcmp(k,"qcom,iova-max-align-shift"));if(!n->shift)return -ENOENT;*v=n->shift;return 0;}
static void iovad_set_max_align_shift(struct iova_domain*d,unsigned long n){d->android_vendor_data1|=n;}
'''
        text = p.read_text()
        source = shim + production_function(text, "static inline void iovad_set_best_fit_iova(")
        source += production_function(text, "static void init_iovad_attr(")
        source += production_function(text, "static void qcom_iommu_dma_info_to_prot(")
        cases = r'''
int main(int argc,char**argv){assert(argc==2);const char*t=argv[1];struct device_node node={0};struct device dev={&node};struct iova_domain d={0};bool expected=false;
if(!strcmp(t,"iommu-cape-video")){cape=true;node.video=true;expected=true;}else if(!strcmp(t,"iommu-cape-other"))cape=true;else if(!strcmp(t,"iommu-other-video"))node.video=true;else if(!strcmp(t,"iommu-explicit-policy")){node.best_fit=true;expected=true;}else if(!strcmp(t,"iommu-shift-retained")){node.best_fit=true;node.shift=9;expected=true;}else{int prot=3;if(!strcmp(t,"iommu-llc")){qcom_iommu_dma_info_to_prot(NULL,DMA_ATTR_SYS_CACHE,&prot);assert(prot==(3|64));}else if(!strcmp(t,"iommu-llc-nwa")){qcom_iommu_dma_info_to_prot(NULL,DMA_ATTR_SYS_CACHE_NWA,&prot);assert(prot==(3|128));}else if(!strcmp(t,"iommu-llc-both")){qcom_iommu_dma_info_to_prot(NULL,DMA_ATTR_SYS_CACHE|DMA_ATTR_SYS_CACHE_NWA,&prot);assert(prot==(3|64|128));}else{assert(!strcmp(t,"iommu-unrelated-attrs"));qcom_iommu_dma_info_to_prot(NULL,1UL<<17,&prot);assert(prot==3);}puts("ok");return 0;}
init_iovad_attr(NULL,&dev,&d);assert(!!(d.android_vendor_data1&(1ULL<<16))==expected);assert((d.android_vendor_data1&255)==node.shift);puts("ok");return 0;}
'''
        cls.compile(source + cases, "video-iommu-", extra_flags=("-fno-pie", "-no-pie"))
        record(cls.__name__, [p, KERNEL / "include/linux/qcom-dma-mapping.h", KERNEL / "include/linux/qcom-iommu-util.h"])


for case in ("iommu-cape-video", "iommu-cape-other", "iommu-other-video", "iommu-explicit-policy", "iommu-shift-retained",
             "iommu-llc", "iommu-llc-nwa", "iommu-llc-both", "iommu-unrelated-attrs"):
    setattr(VideoIommuPolicyTests, "test_" + case.replace("-", "_"), lambda self, c=case: self.check(c))


class VideoVb2ImportTests(NativeTest, unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        p = VIDEO / "driver/vidc/src/msm_vidc_vb2.c"
        shim = COMMON + r'''
struct dma_buf{unsigned long size;int refs;};struct device{int unused;};
struct msm_vidc_map{u32 type,region,refcount;struct dma_buf*dmabuf;bool skip_delayed_unmap;};
struct msm_vidc_core{void*platform_ops;};
struct msm_vidc_inst{struct msm_vidc_core*core;bool decoder;};
struct vb2_queue{void*drv_priv;};struct vb2_buffer{struct vb2_queue*vb2_queue;u32 type;};
static int allocations,mapped,map_error;static bool alloc_fail;
struct platform_ops{void*buffer_region;};
#define call_platform_op(c,op,inst,type,func) (2U)
static bool is_decode_session(struct msm_vidc_inst*i){return i->decoder;}
static bool is_output_buffer(u32 t){return t==4;}
static u32 v4l2_type_to_driver(u32 t,const char*f){(void)f;return t==3||t==4?t:0;}
static void*kzalloc(size_t n,int f){(void)f;if(alloc_fail)return NULL;allocations++;return calloc(1,n);}
static void kfree(void*p){assert(allocations==1);allocations--;free(p);}
static void get_dma_buf(struct dma_buf*b){b->refs++;}
static void dma_buf_put(struct dma_buf*b){assert(b->refs==2&&!mapped);b->refs--;}
static int msm_vidc_memory_map(struct msm_vidc_core*c,struct msm_vidc_map*m){assert(c&&m->region==2);if(map_error)return map_error;m->refcount++;mapped++;return 0;}
static int msm_vidc_memory_unmap(struct msm_vidc_core*c,struct msm_vidc_map*m){assert(c&&m->refcount==1&&mapped==1);m->refcount--;mapped--;return 0;}
'''
        shim = shim.replace("struct msm_vidc_core{void*platform_ops;};", "struct platform_ops{void*buffer_region;};struct msm_vidc_core{struct platform_ops*platform_ops;};")
        shim = shim.replace("struct platform_ops{void*buffer_region;};\n#define", "#define")
        text = p.read_text()
        source = shim + declaration(text, "struct msm_vidc_vb2_import {")
        for sig in ("void *msm_vb2_get_userptr(struct vb2_buffer", "void *msm_vb2_attach_dmabuf(struct vb2_buffer",
                    "void msm_vb2_detach_dmabuf(", "int msm_vb2_map_dmabuf(", "void msm_vb2_unmap_dmabuf("):
            source += production_function(text, sig)
        cases = r'''
int main(int argc,char**argv){assert(argc==2);const char*t=argv[1];struct dma_buf b={4096,1};struct platform_ops ops={(void*)1};struct msm_vidc_core core={&ops};struct msm_vidc_inst inst={&core,true};struct vb2_queue q={&inst};struct vb2_buffer vb={&q,4};
if(!strcmp(t,"vb2-no-userptr")){assert(PTR_ERR(msm_vb2_get_userptr(&vb,NULL,0,4096))==-EOPNOTSUPP);}
else if(!strncmp(t,"vb2-invalid-",12)){if(!strcmp(t,"vb2-invalid-size"))b.size=1024;else if(!strcmp(t,"vb2-invalid-type"))vb.type=99;else if(!strcmp(t,"vb2-invalid-core"))inst.core=NULL;else if(!strcmp(t,"vb2-invalid-ops"))core.platform_ops=NULL;else if(!strcmp(t,"vb2-invalid-alloc"))alloc_fail=true;else assert(0);void*p=msm_vb2_attach_dmabuf(&vb,NULL,&b,4096);assert(IS_ERR(p)&&b.refs==1&&!allocations&&!mapped);}
else{struct msm_vidc_vb2_import*p=msm_vb2_attach_dmabuf(&vb,NULL,&b,4096);assert(!IS_ERR(p)&&p->map.skip_delayed_unmap&&b.refs==2&&allocations==1);if(!strcmp(t,"vb2-map-error")){map_error=-EACCES;assert(msm_vb2_map_dmabuf(p)==-EACCES&&!mapped);msm_vb2_detach_dmabuf(p);}else{assert(!msm_vb2_map_dmabuf(p)&&mapped==1);assert(msm_vb2_map_dmabuf(p)==-EBUSY&&mapped==1);if(!strcmp(t,"vb2-normal-release")){msm_vb2_unmap_dmabuf(p);assert(!mapped);msm_vb2_detach_dmabuf(p);}else{assert(!strcmp(t,"vb2-detach-active"));msm_vb2_detach_dmabuf(p);}}assert(b.refs==1&&!allocations&&!mapped);}
puts("ok");return 0;}
'''
        cls.compile(source + cases, "video-vb2-", extra_flags=("-fno-pie", "-no-pie"))
        record(cls.__name__, [p])


for case in ("vb2-no-userptr", "vb2-invalid-size", "vb2-invalid-type", "vb2-invalid-core", "vb2-invalid-ops",
             "vb2-invalid-alloc", "vb2-map-error", "vb2-normal-release", "vb2-detach-active"):
    setattr(VideoVb2ImportTests, "test_" + case.replace("-", "_"), lambda self, c=case: self.check(c))


class VideoIommuInitTests(NativeTest, unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        p = KERNEL / "drivers/iommu/qcom-iommu-util.c"
        text = p.read_text()
        shim = COMMON + r'''
#define __init
typedef int(*initcall_t)(void);typedef void(*exitcall_t)(void);
static int fail_index=-1,hook_error,calls,undone,hooks;
static int i0(void){calls++;return fail_index==0?-EIO:0;}
static int i1(void){calls++;return fail_index==1?-ENOMEM:0;}
static void e0(void){undone++;}static void e1(void){undone++;}
static initcall_t init_table[]={i0,i1,NULL};static exitcall_t exit_table[]={e0,e1,NULL};
static int register_iommu_dma_info_to_prot_vh(void){hooks++;return hook_error;}
static void register_iommu_iovad_init_alloc_algo_vh(void){hooks++;}
static void register_iommu_alloc_insert_iova_vh(void){hooks++;}
static void register_iommu_limit_align_shift(void){hooks++;}
'''
        cases = r'''
int main(int argc,char**argv){assert(argc==2);const char*t=argv[1];if(!strcmp(t,"iommu-init-first-error")){fail_index=0;assert(qcom_iommu_util_init()==-EIO&&calls==1&&!undone&&!hooks);}else if(!strcmp(t,"iommu-init-second-error")){fail_index=1;assert(qcom_iommu_util_init()==-ENOMEM&&calls==2&&undone==1&&!hooks);}else if(!strcmp(t,"iommu-hook-error")){hook_error=-EBUSY;assert(qcom_iommu_util_init()==-EBUSY&&calls==2&&undone==2&&hooks==1);}else{assert(!strcmp(t,"iommu-init-success"));assert(!qcom_iommu_util_init()&&calls==2&&!undone&&hooks==4);}puts("ok");return 0;}
'''
        cls.compile(shim + production_function(text, "static int __init qcom_iommu_util_init(") + cases,
                    "video-iommu-init-", extra_flags=("-fno-pie", "-no-pie"))
        record(cls.__name__, [p])


for case in ("iommu-init-first-error", "iommu-init-second-error", "iommu-hook-error", "iommu-init-success"):
    setattr(VideoIommuInitTests, "test_" + case.replace("-", "_"), lambda self, c=case: self.check(c))


class VideoSourceContracts(unittest.TestCase):
    def test_context_banks_precede_published_nodes(self):
        p = VIDEO / "driver/vidc/src/msm_vidc_probe.c"
        body = production_function(p.read_text(), "static int msm_vidc_probe_video_device(")
        self.assertLess(body.index("msm_vidc_check_context_banks("), body.index("msm_vidc_register_video_device("))
        self.assertIn("of_platform_depopulate(", body)
        self.assertNotIn("rc = 0; /* Ignore error */", body)
        record(type(self).__name__, [p])

    def test_namespace_and_true_api(self):
        p = VIDEO / "driver/vidc/src/msm_vidc_memory.c"
        self.assertIn("dma_buf_map_attachment_unlocked(", p.read_text())
        self.assertIn("dma_buf_vmap_unlocked(", p.read_text())
        self.assertIn("MODULE_IMPORT_NS(DMA_BUF)", (VIDEO / "driver/vidc/src/msm_vidc_probe.c").read_text())

    def test_fixed_dts_not_changed_to_fake_nodes(self):
        dts = (KERNEL / "arch/arm64/boot/dts/vendor/qcom/video/waipio-vidc.dtsi").read_text()
        self.assertIn('vidc,firmware-name = "vpu20_4v";', dts)
        self.assertIn("pas-id = <9>;", dts)
        self.assertNotIn("qcom,iova-best-fit", dts)
        self.assertEqual(dts.count('compatible = "qcom,msm-vidc,context-bank";'), 5)


if __name__ == "__main__":
    unittest.main()
