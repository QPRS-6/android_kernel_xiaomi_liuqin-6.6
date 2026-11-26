#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-only
"""Run real QCOM S1 allocation/map/unmap C, including the v60 LLC failure.

Only OS allocation, DMA-cache and TLB callback boundaries are host shims.
The ops, page tables, permission bits, TCR/MAIR and cleanup are production C;
this is not a hardware-coherency, SCM-assignment or firmware test.
"""
import hashlib
from pathlib import Path
import unittest

from qseecom_test_support import KERNEL, NativeTest, production_function, without_includes
from test_audio_api_semantics import declaration

IOMMU = KERNEL / "drivers/iommu"
FROZEN = Path("/tmp/opencode/v59-iommu-build01/iommu")
PROVENANCE = {}

PRIMITIVES = r'''
#include <assert.h>
#include <errno.h>
#include <stdbool.h>
#include <stdint.h>
#include <stddef.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
typedef uint64_t u64, phys_addr_t, dma_addr_t;
typedef int64_t s64;
typedef uint32_t u32;
typedef unsigned gfp_t;
typedef struct { bool held; } spinlock_t;
struct device { int token; };
struct scatterlist;
struct iommu_iotlb_gather { bool queued; };
#define BIT(n) (1UL << (n))
#define GENMASK(h,l) ((~0UL << (l)) & (~0UL >> (63-(h))))
#define GENMASK_ULL(h,l) ((~0ULL << (l)) & (~0ULL >> (63-(h))))
#define FIELD_GET(m,v) (((v) & (m)) >> __builtin_ctzll(m))
#define FIELD_PREP(m,v) (((uint64_t)(v) << __builtin_ctzll(m)) & (m))
#define container_of(p,t,m) ((t *)((char *)(p)-offsetof(t,m)))
#define SZ_4K 4096UL
#define SZ_16K 16384UL
#define SZ_64K 65536UL
#define SZ_2M (1UL<<21)
#define SZ_32M (1UL<<25)
#define SZ_512M (1UL<<29)
#define SZ_1G (1UL<<30)
#define PAGE_SIZE SZ_4K
#define PAGE_MASK (~(PAGE_SIZE-1))
#define GFP_KERNEL 1U
#define GFP_ATOMIC 2U
#define __GFP_ZERO 4U
#define __GFP_HIGHMEM 8U
#define DMA_TO_DEVICE 1
#define IOMMU_READ BIT(0)
#define IOMMU_WRITE BIT(1)
#define IOMMU_CACHE BIT(2)
#define IOMMU_NOEXEC BIT(3)
#define IOMMU_MMIO BIT(4)
#define IOMMU_PRIV BIT(5)
#define IOMMU_SYS_CACHE BIT(6)
#define IOMMU_SYS_CACHE_NWA BIT(7)
#define CONFIG_IOMMU_IO_PGTABLE_LPAE 1
#define CONFIG_IOMMU_IO_PGTABLE_FAST 1
#define DIV_ROUND_UP(n,d) (((n)+(d)-1)/(d))
#define min(a,b) ((a)<(b)?(a):(b))
#define min_t(t,a,b) min((t)(a),(t)(b))
#define ilog2(n) (63-__builtin_clzll(n))
#define __ffs(n) __builtin_ctzll(n)
#define __fls(n) (63-__builtin_clzll(n))
#define round_down(n,a) ((n)&~((a)-1))
#define READ_ONCE(v) (v)
#define WRITE_ONCE(v,n) ((v)=(n))
#define VM_BUG_ON(v) assert(!(v))
static int warnings;
#define WARN_ON(v) ((v)?(warnings++,true):false)
#define pr_err(...) ((void)0)
#define dev_err(...) ((void)0)
#define EXPORT_SYMBOL(v)
static unsigned barriers, dma_barriers, smp_barriers;
#define wmb() ((void)barriers++)
#define dma_wmb() ((void)dma_barriers++)
#define smp_wmb() ((void)smp_barriers++)
#define spin_lock_init(l) ((l)->held=false)
#define spin_lock_irqsave(l,f) do { assert(!(l)->held); (l)->held=true; (f)=0; } while(0)
#define spin_unlock_irqrestore(l,f) do { (void)(f); assert((l)->held); (l)->held=false; } while(0)
static uint64_t cmpxchg64_relaxed(uint64_t *p, uint64_t old, uint64_t next)
{ uint64_t actual=*p; if(actual==old)*p=next; return actual; }
static bool iommu_iotlb_gather_queued(struct iommu_iotlb_gather *g)
{ return g && g->queued; }
'''

OS_SHIM = r'''
struct page { void *memory; u32 vmid; bool mapped, deferred; dma_addr_t dma; };
static struct page pages[64];
static unsigned page_calls, page_live, page_frees, deferred_count;
static unsigned meta_live, registrations, unregistrations, registry_refs[32];
static unsigned dma_maps, dma_unmaps, dma_syncs, tlb_syncs, tlb_invalidations, tlb_flushes;
static unsigned table_adds, table_removes, generic_calls, fast_calls;
static unsigned fail_page_call;
static bool fail_metadata, fail_registration, fail_dma_map, translate_dma;
static struct device walker={7};
static unsigned cookie_token;
static void *kmalloc(size_t n, gfp_t f)
{ assert(f==GFP_KERNEL); if(fail_metadata)return NULL; void *p=malloc(n); assert(p); meta_live++; return p; }
static void kfree(void *p)
{ assert(p && meta_live); meta_live--; free(p); }
static int qcom_io_pgtable_allocator_register(u32 vmid)
{ assert(vmid<32); registrations++; if(fail_registration)return -ENOMEM; registry_refs[vmid]++; return 0; }
static void qcom_io_pgtable_allocator_unregister(u32 vmid)
{ assert(vmid<32 && registry_refs[vmid]); for(unsigned i=0;i<64;i++)assert(!pages[i].memory || pages[i].vmid!=vmid); registry_refs[vmid]--; unregistrations++; }
static struct page *qcom_io_pgtable_alloc_page(u32 vmid, gfp_t f)
{ assert(vmid<32 && registry_refs[vmid] && (f&__GFP_ZERO)); page_calls++; if(page_calls==fail_page_call)return NULL;
  for(unsigned i=0;i<64;i++)if(!pages[i].memory){ void *p=NULL; assert(!posix_memalign(&p,PAGE_SIZE,PAGE_SIZE)); memset(p,0,PAGE_SIZE);
    pages[i]=(struct page){.memory=p,.vmid=vmid}; page_live++; return &pages[i]; } assert(0); return NULL; }
static struct page *virt_to_page(void *p)
{ for(unsigned i=0;i<64;i++)if(pages[i].memory && (uintptr_t)p>=(uintptr_t)pages[i].memory && (uintptr_t)p<(uintptr_t)pages[i].memory+PAGE_SIZE)return &pages[i]; assert(0); return NULL; }
static void *page_address(struct page *p){ assert(p->memory); return p->memory; }
static void qcom_io_pgtable_free_page(struct page *p)
{ assert(p->memory && !p->mapped && registry_refs[p->vmid]); if(p->deferred){assert(deferred_count);deferred_count--;}
  free(p->memory); *p=(struct page){0}; page_live--; page_frees++; }
static phys_addr_t virt_to_phys(void *p){ return (uintptr_t)p; }
#define __pa(p) virt_to_phys(p)
#define __va(p) ((void *)(uintptr_t)(p))
static dma_addr_t dma_map_single(struct device *d, void *p, size_t n, int dir)
{ assert(d==&walker && n<=PAGE_SIZE && dir==DMA_TO_DEVICE); struct page *page=virt_to_page(p); assert(!page->mapped); dma_maps++;
  if(fail_dma_map)return UINT64_MAX; page->mapped=true; page->dma=virt_to_phys(p)+(translate_dma?n:0); return page->dma; }
static bool dma_mapping_error(struct device *d, dma_addr_t a){assert(d==&walker);return a==UINT64_MAX;}
static void dma_unmap_single(struct device *d, dma_addr_t a, size_t n, int dir)
{ assert(d==&walker && n<=PAGE_SIZE && dir==DMA_TO_DEVICE); for(unsigned i=0;i<64;i++)if(pages[i].memory&&pages[i].mapped&&pages[i].dma==a){pages[i].mapped=false;dma_unmaps++;return;}assert(0); }
static void dma_sync_single_for_device(struct device *d, dma_addr_t a, size_t n, int dir)
{ assert(d==&walker && n<=PAGE_SIZE && dir==DMA_TO_DEVICE); struct page *p=virt_to_page((void *)(uintptr_t)a);assert(p->mapped);dma_syncs++; }
static void drain_deferred(void)
{ for(unsigned i=0;i<64;i++)if(pages[i].memory&&pages[i].deferred)qcom_io_pgtable_free_page(&pages[i]);assert(!deferred_count); }
static void tlb_add_walk_page(void *cookie, void *p)
{ assert(cookie==&cookie_token); struct page *page=virt_to_page(p);assert(!page->deferred && !page->mapped);page->deferred=true;deferred_count++; }
static void tlb_add_inv(void *cookie){assert(cookie==&cookie_token);tlb_invalidations++;}
static void tlb_sync(void *cookie){assert(cookie==&cookie_token);tlb_syncs++;drain_deferred();}
static void tlb_flush_all(void *cookie){assert(cookie==&cookie_token);tlb_flushes++;drain_deferred();}
static void log_new_table(void *cookie, void *p, unsigned long iova, size_t granule)
{ (void)iova;(void)granule;assert(cookie==&cookie_token && virt_to_page(p));table_adds++; }
static void log_remove_table(void *cookie, void *p, unsigned long iova, size_t granule)
{ (void)p;(void)iova;(void)granule;assert(cookie==&cookie_token);table_removes++; }
static const struct qcom_iommu_flush_ops flush_ops={tlb_add_walk_page,tlb_add_inv,tlb_sync};
static const struct qcom_iommu_pgtable_log_ops log_ops={log_new_table,log_remove_table};
static const struct iommu_flush_ops generic_flush_ops={.tlb_flush_all=tlb_flush_all};
struct io_pgtable_ops *alloc_io_pgtable_ops(enum io_pgtable_fmt fmt, struct io_pgtable_cfg *cfg, void *cookie)
{ assert(fmt<IO_PGTABLE_NUM_FMTS && cfg && cookie==&cookie_token);generic_calls++;return NULL; }
void free_io_pgtable_ops(struct io_pgtable_ops *ops){(void)ops;assert(0);}
static struct io_pgtable *fast_alloc(struct io_pgtable_cfg *cfg, void *cookie)
{ assert(cfg && cookie==&cookie_token);fast_calls++;return NULL; }
static void fast_free(struct io_pgtable *iop){(void)iop;assert(0);}
struct io_pgtable_init_fns io_pgtable_av8l_fast_init_fns={fast_alloc,fast_free,NULL};
static bool qcom_selftest_running;
static size_t __arm_lpae_unmap(struct qcom_lpae_io_pgtable *, struct iommu_iotlb_gather *, unsigned long,
                              size_t, size_t, int, arm_lpae_iopte *, unsigned long *);
'''

CASES = r'''
static struct qcom_io_pgtable_info info(bool coherent, unsigned long quirks)
{ return (struct qcom_io_pgtable_info){.cfg={.pgsize_bitmap=SZ_4K|SZ_2M|SZ_1G,.ias=39,.oas=48,
 .coherent_walk=coherent,.quirks=quirks,.tlb=&generic_flush_ops,.iommu_dev=&walker},
 .iommu_tlb_ops=&flush_ops,.pgtable_log_ops=&log_ops}; }
static void no_leaks(void)
{ assert(!page_live&&!deferred_count&&!meta_live);for(unsigned i=0;i<32;i++)assert(!registry_refs[i]); }
static void cleanup(struct io_pgtable_ops *ops)
{ qcom_free_io_pgtable_ops(ops);assert(tlb_flushes==1);no_leaks();assert(registrations==unregistrations); }
static void tcr(struct qcom_io_pgtable_info *p, unsigned sh, unsigned inner, unsigned outer)
{ assert(p->cfg.arm_lpae_s1_cfg.tcr.sh==sh && p->cfg.arm_lpae_s1_cfg.tcr.irgn==inner && p->cfg.arm_lpae_s1_cfg.tcr.orgn==outer);
 assert(p->cfg.arm_lpae_s1_cfg.tcr.tg==ARM_LPAE_TCR_TG0_4K && p->cfg.arm_lpae_s1_cfg.tcr.ips==ARM_LPAE_TCR_PS_48_BIT);
 assert(p->cfg.arm_lpae_s1_cfg.tcr.tsz==25 && p->cfg.arm_lpae_s1_cfg.ttbr); }
static arm_lpae_iopte *leaf(struct io_pgtable_ops *ops, unsigned long iova)
{ struct qcom_lpae_io_pgtable *d=qcom_io_pgtable_ops_to_data(ops);arm_lpae_iopte *p=d->pgd;
 for(int level=d->start_level;level<4;level++){p+=ARM_LPAE_LVL_IDX(iova,level,d);assert(*p);if(iopte_leaf(*p,level,d->iop.fmt))return p;p=iopte_deref(*p,d);}assert(0);return NULL; }
int main(int argc, char **argv)
{ assert(argc==2);const char *test=argv[1];unsigned long llc=IO_PGTABLE_QUIRK_ARM_OUTER_WBWA,nwa=IO_PGTABLE_QUIRK_QCOM_USE_LLC_NWA;
 struct qcom_io_pgtable_info p=info(true,llc);struct io_pgtable_ops *ops=NULL;
 if(!strcmp(test,"v60-old-coherent-llc-failure")){
  assert(!v60_qcom_alloc_io_pgtable_ops(QCOM_ARM_64_LPAE_S1,&p,&cookie_token));
  assert(warnings==1&&registrations==1&&unregistrations==1&&!page_calls&&p.cfg.quirks==llc);no_leaks();
 } else if(!strcmp(test,"lowlevel-conflict-still-rejected")){
  assert(!arm_64_lpae_alloc_pgtable_s1(&p.cfg,&cookie_token));assert(warnings==1&&registrations==unregistrations);no_leaks();
 } else if(!strcmp(test,"generic-route-not-normalized")||!strcmp(test,"fast-route-not-normalized")){
  enum io_pgtable_fmt fmt=!strcmp(test,"generic-route-not-normalized")?ARM_64_LPAE_S1:ARM_V8L_FAST;
  assert(!qcom_alloc_io_pgtable_ops(fmt,&p,&cookie_token));assert(p.cfg.quirks==llc&&p.cfg.coherent_walk);
  assert((generic_calls==1) != (fast_calls==1));assert(!page_calls&&!registrations&&!warnings);no_leaks();
 } else if(!strncmp(test,"policy-",7)){
  bool coherent=true;unsigned long quirks=0;unsigned outer=1,sh=3,inner=1;
  if(!strcmp(test,"policy-coherent-default")){}
  else if(!strcmp(test,"policy-coherent-llc"))quirks=llc;
  else if(!strcmp(test,"policy-coherent-nwa"))quirks=nwa;
  else if(!strcmp(test,"policy-coherent-both"))quirks=llc|nwa;
  else{coherent=false;sh=2;inner=0;outer=0;
   if(!strcmp(test,"policy-noncoherent-default")){}
   else if(!strcmp(test,"policy-noncoherent-llc")){quirks=llc;outer=1;}
   else if(!strcmp(test,"policy-noncoherent-nwa")){quirks=nwa;outer=3;}
   else{assert(!strcmp(test,"policy-noncoherent-both"));quirks=llc|nwa;outer=1;}}
  p=info(coherent,quirks);ops=qcom_alloc_io_pgtable_ops(QCOM_ARM_64_LPAE_S1,&p,&cookie_token);assert(ops);
  assert(p.cfg.coherent_walk==coherent&&p.cfg.quirks==(coherent?0:quirks));tcr(&p,sh,inner,outer);
  assert(!warnings&&dma_maps==(coherent?0:1));assert(io_pgtable_ops_to_pgtable(ops)->cfg.quirks==p.cfg.quirks);
  assert(ops->map_pages==qcom_arm_lpae_map_pages&&ops->unmap_pages==qcom_arm_lpae_unmap_pages);
  assert(p.cfg.arm_lpae_s1_cfg.mair==0xeff4f404ff44ULL || p.cfg.arm_lpae_s1_cfg.mair==0xefe4f404ff44ULL);
  cleanup(ops);assert(dma_maps==dma_unmaps);
 } else if(!strncmp(test,"alloc-fail-",11)){
  if(!strcmp(test,"alloc-fail-metadata"))fail_metadata=true;
  else if(!strcmp(test,"alloc-fail-register"))fail_registration=true;
  else if(!strcmp(test,"alloc-fail-pgd"))fail_page_call=1;
  else if(!strcmp(test,"alloc-fail-dma")){p=info(false,llc);fail_dma_map=true;}
  else if(!strcmp(test,"alloc-fail-translated-dma")){p=info(false,llc);translate_dma=true;}
  else if(!strcmp(test,"alloc-fail-unknown-quirk"))p.cfg.quirks|=BIT(20);
  else if(!strcmp(test,"alloc-fail-pagesizes"))p.cfg.pgsize_bitmap=0;
  else{assert(!strcmp(test,"alloc-fail-oas"));p.cfg.oas=47;}
  assert(!qcom_alloc_io_pgtable_ops(QCOM_ARM_64_LPAE_S1,&p,&cookie_token));no_leaks();assert(!warnings);
  if(fail_registration)assert(registrations==1&&!unregistrations);
  else assert(registrations==unregistrations);
  if(fail_dma_map)assert(dma_maps==1&&!dma_unmaps&&page_frees==1);
  if(translate_dma)assert(dma_maps==1&&dma_unmaps==1&&page_frees==1);
 } else {
  bool coherent=strcmp(test,"map-noncoherent-llc")&&strcmp(test,"map-block-split-noncoherent");
  unsigned long iova=0x10000000;phys_addr_t pa=0x80000000;unsigned long quirks=llc;
  if(!strcmp(test,"map-upper-ns-ttbr1")){quirks|=IO_PGTABLE_QUIRK_ARM_NS|IO_PGTABLE_QUIRK_ARM_TTBR1;iova=~0UL-(1UL<<30)+1;}
  p=info(coherent,quirks);if(!strcmp(test,"map-vmid-retained"))p.vmid=9;
  ops=qcom_alloc_io_pgtable_ops(QCOM_ARM_64_LPAE_S1,&p,&cookie_token);assert(ops&&!warnings);
  assert(p.cfg.coherent_walk==coherent&&!(p.cfg.quirks&(coherent?(llc|nwa):0)));
  struct qcom_lpae_io_pgtable *d=qcom_io_pgtable_ops_to_data(ops);assert(d->vmid==p.vmid);
  size_t mapped=0;int prot=IOMMU_READ|IOMMU_WRITE|IOMMU_SYS_CACHE|IOMMU_NOEXEC;unsigned attr=3;
  if(!strcmp(test,"map-pte-nwa")){prot=IOMMU_READ|IOMMU_WRITE|IOMMU_SYS_CACHE_NWA|IOMMU_NOEXEC;attr=4;}
  if(!strcmp(test,"map-pte-cached")){prot|=IOMMU_CACHE;attr=1;}
  if(!strcmp(test,"map-pte-cached-nwa")){prot|=IOMMU_CACHE|IOMMU_SYS_CACHE_NWA;attr=5;}
  if(!strcmp(test,"map-pte-device")){prot|=IOMMU_MMIO|IOMMU_CACHE;attr=2;}
  if(!strcmp(test,"map-readonly-privileged")){prot=IOMMU_READ|IOMMU_PRIV|IOMMU_NOEXEC;attr=0;}
  if(!strncmp(test,"map-reject-",11)){
   int expected=-EINVAL;size_t size=SZ_4K,count=1;
   if(!strcmp(test,"map-reject-invalid-size"))size=SZ_16K;
   else if(!strcmp(test,"map-reject-zero-count"))count=0;
   else if(!strcmp(test,"map-reject-iova")){iova=1UL<<39;expected=-ERANGE;}
   else if(!strcmp(test,"map-reject-pa")){pa=1ULL<<48;expected=-ERANGE;}
   else if(!strcmp(test,"map-reject-table-allocation")){fail_page_call=page_calls+1;expected=-ENOMEM;}
   else{assert(!strcmp(test,"map-reject-next-table-allocation"));fail_page_call=page_calls+2;expected=-ENOMEM;}
   assert(ops->map_pages(ops,iova,pa,size,count,prot,GFP_KERNEL,&mapped)==expected&&!mapped);
   assert(warnings==(expected==-ENOMEM?0:1));
  } else if(!strcmp(test,"map-no-access")){
   assert(!ops->map_pages(ops,iova,pa,SZ_4K,1,IOMMU_SYS_CACHE,GFP_KERNEL,&mapped)&&!mapped&&page_live==1);
  } else if(!strcmp(test,"unmap-reject-range")){
   assert(!ops->unmap_pages(ops,1UL<<39,SZ_4K,1,NULL)&&warnings==1&&!tlb_invalidations);
  } else if(!strncmp(test,"map-block-split-",16)){
   assert(!ops->map_pages(ops,iova,pa,SZ_2M,1,prot,GFP_KERNEL,&mapped)&&mapped==SZ_2M);
   assert(ops->iova_to_phys(ops,iova+SZ_4K)==pa+SZ_4K);
   assert(ops->unmap_pages(ops,iova+SZ_4K,SZ_4K,1,NULL)==SZ_4K);
   assert(!ops->iova_to_phys(ops,iova+SZ_4K)&&ops->iova_to_phys(ops,iova)==pa);
   mapped=0;assert(!ops->map_pages(ops,iova+SZ_4K,pa+SZ_4K,SZ_4K,1,prot,GFP_KERNEL,&mapped)&&mapped==SZ_4K);
   assert(ops->unmap_pages(ops,iova,SZ_2M,1,NULL)==SZ_2M&&!ops->iova_to_phys(ops,iova)&&deferred_count==1);
  } else {
   assert(!ops->map_pages(ops,iova,pa,SZ_4K,2,prot,GFP_KERNEL,&mapped)&&mapped==2*SZ_4K);
   assert(ops->iova_to_phys(ops,iova)==pa&&ops->iova_to_phys(ops,iova+SZ_4K+31)==pa+SZ_4K+31);
   arm_lpae_iopte value=*leaf(ops,iova);assert(FIELD_GET(GENMASK_ULL(4,2),value)==attr);
   assert(value&ARM_LPAE_PTE_AF);assert(value&ARM_LPAE_PTE_XN);
   assert((value&(3ULL<<8))==((prot&IOMMU_CACHE)?ARM_LPAE_PTE_SH_IS:ARM_LPAE_PTE_SH_OS));
   if(!strcmp(test,"map-readonly-privileged"))assert((value&(3ULL<<6))==ARM_LPAE_PTE_AP_RDONLY);
   if(!strcmp(test,"map-upper-ns-ttbr1")){assert(value&ARM_LPAE_PTE_NS);assert(p.cfg.quirks==(IO_PGTABLE_QUIRK_ARM_NS|IO_PGTABLE_QUIRK_ARM_TTBR1));}
   if(!strcmp(test,"map-duplicate-preserves-entry")){size_t again=0;assert(ops->map_pages(ops,iova,pa+SZ_2M,SZ_4K,1,prot,GFP_KERNEL,&again)==-EEXIST&&!again&&ops->iova_to_phys(ops,iova)==pa);assert(warnings==1);}
   assert(ops->unmap_pages(ops,iova,SZ_4K,2,NULL)==2*SZ_4K&&!ops->iova_to_phys(ops,iova)&&deferred_count==1);
   if(!strcmp(test,"map-deferred-reuse")){unsigned before=tlb_syncs;mapped=0;assert(!ops->map_pages(ops,iova,pa,SZ_4K,1,prot,GFP_KERNEL,&mapped)&&mapped==SZ_4K&&tlb_syncs>before&&!deferred_count);assert(ops->unmap_pages(ops,iova,SZ_4K,1,NULL)==SZ_4K&&deferred_count==1);}
  }
  assert((coherent&&!dma_syncs) || (!coherent&&dma_syncs));cleanup(ops);assert(dma_maps==dma_unmaps);
 }
 assert(!generic_calls&&!fast_calls || !strcmp(test,"generic-route-not-normalized") || !strcmp(test,"fast-route-not-normalized"));
 puts("ok");return 0;
}
'''

FUNCTIONS = (
    "static arm_lpae_iopte iopte_val(", "static int iopte_tblcnt(",
    "static void iopte_tblcnt_set(", "static void iopte_tblcnt_sub(", "static void iopte_tblcnt_add(",
    "static arm_lpae_iopte paddr_to_iopte(", "static phys_addr_t iopte_to_paddr(",
    "static dma_addr_t __arm_lpae_dma_addr(", "static void *__qcom_lpae_alloc_pages(",
    "static void __qcom_lpae_free_pages(", "static void __qcom_lpae_sync_pte(",
    "static void __arm_lpae_set_pte(", "static void __arm_lpae_init_pte(",
    "static int arm_lpae_init_pte(", "static arm_lpae_iopte arm_lpae_install_table(",
    "static int __arm_lpae_map(", "static arm_lpae_iopte arm_lpae_prot_to_pte(",
    "int qcom_arm_lpae_map_pages(", "static void __qcom_lpae_free_pgtable(",
    "static void arm_lpae_free_pgtable(", "static size_t arm_lpae_split_blk_unmap(",
    "static size_t __arm_lpae_unmap(", "size_t qcom_arm_lpae_unmap_pages(",
    "static phys_addr_t arm_lpae_iova_to_phys(", "static void arm_lpae_restrict_pgsizes(",
    "arm_lpae_alloc_pgtable(struct io_pgtable_cfg", "arm_64_lpae_alloc_pgtable_s1(struct io_pgtable_cfg",
)

CASE_NAMES = (
    "v60-old-coherent-llc-failure", "lowlevel-conflict-still-rejected", "generic-route-not-normalized",
    "fast-route-not-normalized", "policy-coherent-default", "policy-coherent-llc", "policy-coherent-nwa",
    "policy-coherent-both", "policy-noncoherent-default", "policy-noncoherent-llc", "policy-noncoherent-nwa",
    "policy-noncoherent-both", "alloc-fail-metadata", "alloc-fail-register", "alloc-fail-pgd", "alloc-fail-dma",
    "alloc-fail-translated-dma", "alloc-fail-unknown-quirk", "alloc-fail-pagesizes", "alloc-fail-oas",
    "map-coherent-llc", "map-noncoherent-llc", "map-pte-nwa", "map-pte-cached", "map-pte-cached-nwa",
    "map-pte-device", "map-readonly-privileged", "map-upper-ns-ttbr1", "map-vmid-retained",
    "map-reject-invalid-size", "map-reject-zero-count", "map-reject-iova", "map-reject-pa",
    "map-reject-table-allocation", "map-reject-next-table-allocation", "map-no-access", "unmap-reject-range",
    "map-block-split-coherent", "map-block-split-noncoherent", "map-duplicate-preserves-entry", "map-deferred-reuse",
)


class QcomPgtableProductionTests(NativeTest, unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        source_file = IOMMU / "qcom-io-pgtable-arm.c"
        wrapper_file = IOMMU / "qcom-iommu-util.c"
        frozen_file = FROZEN / "qcom-iommu-util.c"
        headers = [KERNEL / "include/linux" / name for name in
                   ("io-pgtable.h", "qcom-io-pgtable.h", "io-pgtable-arm.h")]
        text = source_file.read_text()
        # The guarded low-level allocator is not patched or substituted.
        if text != (FROZEN / "qcom-io-pgtable-arm.c").read_text():
            raise AssertionError("low-level allocator unexpectedly differs from the v60 shipped source")
        prefix = without_includes(text[text.index("#define ARM_LPAE_MAX_ADDR_BITS"):text.index("static arm_lpae_iopte iopte_val(")])
        generated = PRIMITIVES + "".join(without_includes(p.read_text()) for p in headers) + prefix + OS_SHIM
        generated += declaration(text, "struct map_state {") + "\n#define MAP_STATE_LVL 3\n"
        for signature in FUNCTIONS:
            body = production_function(text, signature)
            if signature.startswith("arm_lpae_alloc_pgtable("):
                body = "static struct qcom_lpae_io_pgtable *\n" + body
            if signature.startswith("arm_64_lpae_alloc_pgtable_s1("):
                body = "static struct io_pgtable *\n" + body
            generated += body
        generated += declaration(text, "struct io_pgtable_init_fns qcom_io_pgtable_arm_64_lpae_s1_init_fns =")
        before = production_function(frozen_file.read_text(), "struct io_pgtable_ops *qcom_alloc_io_pgtable_ops(")
        generated += before.replace("*qcom_alloc_io_pgtable_ops(", "*v60_qcom_alloc_io_pgtable_ops(", 1)
        generated += production_function(wrapper_file.read_text(), "struct io_pgtable_ops *qcom_alloc_io_pgtable_ops(")
        generated += production_function(wrapper_file.read_text(), "void qcom_free_io_pgtable_ops(")
        cls.compile(generated + CASES, "qcom-pgtable-production-", extra_flags=("-fno-pie", "-no-pie"))
        files = [source_file, wrapper_file, frozen_file, FROZEN / "qcom-io-pgtable-arm.c", *headers]
        PROVENANCE[cls.__name__] = {"source_sha256": {str(p): hashlib.sha256(p.read_bytes()).hexdigest() for p in files},
            "production_functions_executed": True, "v60_bug_reproduced": True,
            "real_allocator_ops_and_pte_map_unmap_executed": True,
            "strict_lowlevel_guard_retained": True, "sanitizers": ["address", "undefined"],
            "hardware_executed": False, "scm_assignment_executed": False,
            "limitations": ["DMA/cache/TLB/OS allocators are host callbacks", "hardware coherency is not tested",
                            "single-threaded map/unmap does not prove concurrent or device lifecycle behavior"]}


for case in CASE_NAMES:
    setattr(QcomPgtableProductionTests, "test_" + case.replace("-", "_"), lambda self, c=case: self.check(c))


if __name__ == "__main__":
    unittest.main()
