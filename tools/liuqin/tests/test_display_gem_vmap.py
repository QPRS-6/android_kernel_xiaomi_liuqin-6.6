#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-only
"""Production GEM + DMA-BUF + DRM map/free paths; no device commands.

Reproduce the shipped v60 wrong-map BUG with the actual 6.6 core guards. The
new paths must balance real core counters and reservations, preserve errno,
and release imports/native pages. Host exporters and allocation are shims.
"""
import hashlib
from pathlib import Path
import unittest

from qseecom_test_support import KERNEL, NativeTest, production_function
from test_audio_api_semantics import declaration

DISPLAY = KERNEL.parent / "android_kernel_xiaomi_sm8450-modules-6.6/qcom/opensource/display-drivers"
FROZEN = KERNEL / "dist/host-v61-reboot-gem-review-20261125-01/before/msm/msm_gem.c"
PROVENANCE = {}

SHIM = r'''
#include <assert.h>
#include <errno.h>
#include <stdbool.h>
#include <stdint.h>
#include <stddef.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <limits.h>
#include <setjmp.h>
struct mutex { bool locked; };
struct list_head { struct list_head *next, *prev; };
struct llist_node { struct llist_node *next; };
struct dma_resv { struct mutex lock; unsigned locks, unlocks; };
struct device { bool coherent; };
struct sg_table { unsigned token; };
struct page { unsigned token; };
struct drm_device { struct device *dev; void *dev_private; };
struct drm_gem_object;
struct iosys_map { union { void *vaddr; void *vaddr_iomem; }; bool is_iomem; };
struct drm_gem_object_funcs {
 int (*vmap)(struct drm_gem_object *,struct iosys_map *);
 void (*vunmap)(struct drm_gem_object *,struct iosys_map *);
};
struct dma_buf;
struct dma_buf_attachment { struct dma_buf *dmabuf; };
struct drm_gem_object { struct drm_device *dev; struct dma_buf_attachment *import_attach;
 struct dma_resv *resv; const struct drm_gem_object_funcs *funcs; size_t size; };
struct dma_buf_ops { int (*vmap)(struct dma_buf *,struct iosys_map *); void (*vunmap)(struct dma_buf *,struct iosys_map *); };
struct dma_buf { struct dma_resv *resv; const struct dma_buf_ops *ops; unsigned vmapping_counter;
 struct iosys_map vmap_ptr; unsigned cpu_accesses; };
struct msm_gem_address_space { struct mutex list_lock; };
struct msm_drm_private { struct mutex mm_lock; };
#define container_of(p,t,m) ((t *)((char *)(p)-offsetof(t,m)))
#define to_msm_bo(p) container_of(p,struct msm_gem_object,base)
#define ERR_PTR(e) ((void *)(intptr_t)(e))
#define PTR_ERR(p) ((long)(intptr_t)(p))
#define IS_ERR(p) ((uintptr_t)(p)>=(uintptr_t)-4095)
#define DMA_BIDIRECTIONAL 0
#define VM_MAP 1
#define PAGE_KERNEL 2
#define PAGE_SHIFT 12
#define MSM_MADV_WILLNEED 0
#define __MSM_MADV_PURGED 2
enum msm_gem_lock { OBJ_LOCK_NORMAL, OBJ_LOCK_SHRINKER };
static unsigned warnings, bugs, missing_reservation, diagnostics;
static bool expect_old_bug, allow_old_missing_reservation;
static jmp_buf bug_target;
#define WARN_ON(x) ((x)?(warnings++,true):false)
#define WARN_ON_ONCE(x) WARN_ON(x)
#define BUG_ON(x) do { if(x){bugs++;if(expect_old_bug)longjmp(bug_target,1);assert(!(x));} } while(0)
#define dev_err(...) ((void)diagnostics++)
static void mutex_lock(struct mutex *m){assert(!m->locked);m->locked=true;}
static void mutex_unlock(struct mutex *m){assert(m->locked);m->locked=false;}
static bool mutex_is_locked(struct mutex *m){return m->locked;}
#define lockdep_assert_held(m) assert((m)->locked)
static void mutex_lock_nested(struct mutex *m,int subclass){(void)subclass;mutex_lock(m);}
static void dma_resv_assert_held(struct dma_resv *r){if(!r->lock.locked){missing_reservation++;assert(allow_old_missing_reservation);}}
static void dma_resv_lock(struct dma_resv *r,void *ctx){assert(!ctx);mutex_lock(&r->lock);r->locks++;}
static void dma_resv_unlock(struct dma_resv *r){r->unlocks++;mutex_unlock(&r->lock);}
static bool dev_is_dma_coherent(struct device *d){return d->coherent;}
static void iosys_map_clear(struct iosys_map *m){memset(m,0,sizeof(*m));}
static void iosys_map_set_vaddr(struct iosys_map *m,void *p){m->vaddr=p;m->is_iomem=false;}
static bool iosys_map_is_null(const struct iosys_map *m){return m->is_iomem?!m->vaddr_iomem:!m->vaddr;}
static bool iosys_map_is_set(const struct iosys_map *m){return !iosys_map_is_null(m);}
static bool iosys_map_is_equal(const struct iosys_map *a,const struct iosys_map *b)
{return a->is_iomem==b->is_iomem && (a->is_iomem?a->vaddr_iomem==b->vaddr_iomem:a->vaddr==b->vaddr);}
int dma_buf_vmap(struct dma_buf *,struct iosys_map *);
void dma_buf_vunmap(struct dma_buf *,struct iosys_map *);
int dma_buf_vmap_unlocked(struct dma_buf *,struct iosys_map *);
void dma_buf_vunmap_unlocked(struct dma_buf *,struct iosys_map *);
'''

BOUNDARIES = r'''
static unsigned char ram[4096];
static struct page backing_page;
static struct page *page_array[1]={&backing_page};
static struct sg_table sg={7};
static unsigned exporter_maps, exporter_unmaps, begins, ends, native_maps, native_unmaps;
static unsigned import_destroys, native_pages_freed, page_arrays_freed, objects_freed, object_releases, own_resv_fini;
static unsigned iovas_freed, aspace_removed;
static int map_error, begin_error, end_error, pages_error;
static bool iomem_map, null_export_map, fail_native_map, end_probe_shrinker;
static struct drm_gem_object *active_obj;
static void msm_gem_vunmap_locked(struct drm_gem_object *);
static int export_vmap(struct dma_buf *b,struct iosys_map *m)
{dma_resv_assert_held(b->resv);exporter_maps++;if(map_error)return map_error;
 iosys_map_set_vaddr(m,null_export_map?NULL:ram);m->is_iomem=iomem_map;return 0;}
static void export_vunmap(struct dma_buf *b,struct iosys_map *m)
{dma_resv_assert_held(b->resv);assert(iosys_map_is_equal(m,&b->vmap_ptr));exporter_unmaps++;}
static const struct dma_buf_ops exporter={export_vmap,export_vunmap};
static const struct dma_buf_ops no_vmap_exporter={0};
static int dma_buf_begin_cpu_access(struct dma_buf *b,int dir)
{assert(dir==DMA_BIDIRECTIONAL&&!b->resv->lock.locked);begins++;
 if(begin_error)return begin_error;b->cpu_accesses++;return 0;}
static int dma_buf_end_cpu_access(struct dma_buf *b,int dir)
{assert(dir==DMA_BIDIRECTIONAL&&!b->resv->lock.locked&&b->cpu_accesses);ends++;
 if(end_probe_shrinker){struct msm_gem_object *m=to_msm_bo(active_obj);assert(m->vmap_count);assert(!m->import_vmap_lock.locked);}
 b->cpu_accesses--;return end_error;}
static struct page **get_pages(struct drm_gem_object *o)
{if(pages_error)return ERR_PTR(pages_error);return to_msm_bo(o)->pages;}
static void *vmap(struct page **p,size_t n,unsigned flags,unsigned prot)
{assert(p==page_array&&n==1&&flags==VM_MAP&&prot==PAGE_KERNEL);native_maps++;return fail_native_map?NULL:ram;}
static void vunmap(void *p){assert(p==ram);native_unmaps++;}
static bool is_vunmapable(struct msm_gem_object *m){return !m->vmap_count&&m->vaddr;}
static bool is_active(struct msm_gem_object *m){return m->gpu!=NULL;}
static void list_del(struct list_head *h){assert(h->next==h&&h->prev==h);h->next=h->prev=NULL;}
static void put_iova(struct drm_gem_object *o){assert(to_msm_bo(o)->lock.locked);iovas_freed++;}
static void msm_gem_remove_obj_from_aspace_active_list(struct msm_gem_address_space *a,struct drm_gem_object *o)
{assert(a->list_lock.locked&&to_msm_bo(o)->lock.locked);aspace_removed++;}
static void kvfree(void *p){assert(p==page_array);page_arrays_freed++;}
static void put_pages(struct drm_gem_object *o){assert(!o->import_attach);native_pages_freed++;to_msm_bo(o)->pages=NULL;}
static void drm_prime_gem_destroy(struct drm_gem_object *o,struct sg_table *table)
{struct dma_buf *b=o->import_attach->dmabuf;assert(table==&sg&&!b->vmapping_counter&&!b->cpu_accesses&&!b->resv->lock.locked);
 assert(!to_msm_bo(o)->lock.locked || allow_old_missing_reservation);import_destroys++;}
static void dma_resv_fini(struct dma_resv *r){assert(!r->lock.locked);own_resv_fini++;}
static void drm_gem_object_release(struct drm_gem_object *o){assert(o);object_releases++;}
static void kfree(void *p){assert(p==to_msm_bo(active_obj));objects_freed++;}
'''

CASES = r'''
int main(int argc,char **argv)
{assert(argc==2);const char *test=argv[1];memset(ram,0,sizeof(ram));
 struct dma_resv r={0};struct dma_buf b={.resv=&r,.ops=&exporter};struct dma_buf_attachment a={&b};
 struct device device={0};struct msm_drm_private priv={0};struct drm_device dev={&device,&priv};
 struct msm_gem_object m={.base={.dev=&dev,.import_attach=&a,.resv=&r,.size=4096},.pages=page_array,.sgt=&sg,.resv=&r};
 struct msm_gem_address_space aspace={0};m.mm_list.next=m.mm_list.prev=&m.mm_list;active_obj=&m.base;
 static const struct drm_gem_object_funcs funcs={msm_gem_object_vmap,msm_gem_object_vunmap};m.base.funcs=&funcs;
 if(!strcmp(test,"v60-raw-map-free-bug")){
  allow_old_missing_reservation=true;assert(old_get_vaddr(&m.base,0)==ram&&m.vmap_count==1&&b.vmapping_counter==1);
  m.vmap_count=0;expect_old_bug=true;
  if(!setjmp(bug_target)){old_msm_gem_free_object(&m.base);assert(0);}
  assert(bugs==1&&missing_reservation==3&&!exporter_unmaps&&b.vmapping_counter==1&&!objects_freed);
 }else if(!strcmp(test,"v60-core-guard-not-disabled")){
  struct iosys_map map,wrong;assert(!dma_buf_vmap_unlocked(&b,&map));iosys_map_set_vaddr(&wrong,ram+8);
  dma_resv_lock(&r,NULL);expect_old_bug=true;if(!setjmp(bug_target)){dma_buf_vunmap(&b,&wrong);assert(0);}
  assert(bugs==1&&!exporter_unmaps&&b.vmapping_counter==1);expect_old_bug=false;dma_buf_vunmap(&b,&map);dma_resv_unlock(&r);
 }else if(!strncmp(test,"native-",7)){
  m.base.import_attach=NULL;m.resv=&m._resv;m.base.resv=&m._resv;
  if(!strcmp(test,"native-map-error")){fail_native_map=true;assert(PTR_ERR(msm_gem_get_vaddr(&m.base))==-ENOMEM&&!m.vmap_count&&!m.vaddr);}
  else{assert(msm_gem_get_vaddr(&m.base)==ram&&m.vmap_count==1);msm_gem_put_vaddr(&m.base);assert(!m.vmap_count);
   if(!strcmp(test,"native-unmap-remap")){msm_gem_vunmap(&m.base,0);assert(native_unmaps==1&&!m.vaddr);assert(msm_gem_get_vaddr(&m.base)==ram);msm_gem_put_vaddr(&m.base);}}
  msm_gem_free_object(&m.base);assert(native_pages_freed==1&&own_resv_fini==1&&!import_destroys&&!begins&&!exporter_maps);
  assert(native_unmaps==(fail_native_map?0:native_maps)&&objects_freed==1);
 }else if(!strncmp(test,"get-fail-",9)){
  int expected=-ENOMEM;
  if(!strcmp(test,"get-fail-exporter-errno")){map_error=-EACCES;expected=-EACCES;}
  else if(!strcmp(test,"get-fail-begin")){begin_error=-EINTR;expected=-EINTR;}
  else if(!strcmp(test,"get-fail-no-export-vmap")){b.ops=&no_vmap_exporter;expected=-EINVAL;}
  else if(!strcmp(test,"get-fail-pages")){m.base.import_attach=NULL;pages_error=-EIO;expected=-EIO;}
  else if(!strcmp(test,"get-fail-iomem-unwinds")){iomem_map=true;expected=-EOPNOTSUPP;}
  else if(!strcmp(test,"get-fail-count-overflow")){m.vmap_count=UINT_MAX;expected=-EOVERFLOW;}
  else if(!strcmp(test,"get-fail-madv")){m.madv=2;expected=-EBUSY;}
  else assert(0);
  assert(PTR_ERR(msm_gem_get_vaddr(&m.base))==expected&&!m.vaddr&&!m.cpu_access_count&&iosys_map_is_null(&m.import_map));
  assert(m.vmap_count==(!strcmp(test,"get-fail-count-overflow")?UINT_MAX:0));
  assert(!b.vmapping_counter&&!b.cpu_accesses&&begins==(pages_error?0:1)&&ends==((begin_error||pages_error)?0:1));
  if(map_error)assert(diagnostics==0&&warnings==1);
  if(iomem_map)assert(exporter_maps==1&&exporter_unmaps==1);
  m.vmap_count=0;msm_gem_free_object(&m.base);assert(import_destroys==(pages_error?0:1)&&objects_freed==1);
 }else if(!strcmp(test,"drm-callback-error-is-not-pointer")){
  struct iosys_map map;map_error=-EACCES;assert(drm_gem_vmap_unlocked(&m.base,&map)==-EACCES&&!b.vmapping_counter&&!m.vmap_count&&!begins);
  msm_gem_free_object(&m.base);
 }else if(!strcmp(test,"put-underflow-does-not-wrap")){
  msm_gem_put_vaddr(&m.base);assert(warnings==1&&!m.vmap_count&&!ends);msm_gem_free_object(&m.base);
 }else {
  if(!strcmp(test,"import-coherent-lifecycle"))device.coherent=true;
  if(!strcmp(test,"free-with-aspace"))m.aspace=&aspace;
  struct iosys_map out={0};unsigned refs=1;
  if(!strcmp(test,"drm-callback-held-resv-no-recursion")||!strcmp(test,"mixed-drm-direct-references")){
   assert(!drm_gem_vmap_unlocked(&m.base,&out));assert(out.vaddr==ram&&!out.is_iomem&&!begins&&m.vmap_count==1);
   if(!strcmp(test,"mixed-drm-direct-references")){assert(msm_gem_get_vaddr(&m.base)==ram&&m.vmap_count==2&&m.cpu_access_count==1);msm_gem_put_vaddr(&m.base);}
   drm_gem_vunmap_unlocked(&m.base,&out);assert(iosys_map_is_null(&out)&&!m.vmap_count&&!m.cpu_access_count);
  }else{
   assert(msm_gem_get_vaddr(&m.base)==ram);assert(iosys_map_is_equal(&m.import_map,&b.vmap_ptr));
   if(!strcmp(test,"get-many-no-u8-wrap"))refs=300;
   else if(!strcmp(test,"import-two-refs")||!strcmp(test,"free-outstanding-cpu-references"))refs=2;
   for(unsigned i=1;i<refs;i++)assert(msm_gem_get_vaddr(&m.base)==ram);
   assert(m.vmap_count==refs&&exporter_maps==1&&b.vmapping_counter==1);
   if(!strcmp(test,"unmap-active-reference-rejected")){msm_gem_vunmap(&m.base,1);assert(warnings==1&&b.vmapping_counter==1);}
   if(!strcmp(test,"cpu-end-before-reference-drop"))end_probe_shrinker=true;
   if(!strcmp(test,"cpu-end-error-reported"))end_error=-EIO;
   if(strcmp(test,"free-outstanding-cpu-references"))for(unsigned i=0;i<refs;i++)msm_gem_put_vaddr(&m.base);
  }
  if(!strcmp(test,"unmap-remap-no-double-release")){
   msm_gem_vunmap(&m.base,1);assert(!m.vaddr&&iosys_map_is_null(&m.import_map)&&!b.vmapping_counter&&exporter_unmaps==1);
   msm_gem_vunmap(&m.base,1);assert(exporter_unmaps==1);
   assert(msm_gem_get_vaddr_active(&m.base)==ram);msm_gem_put_vaddr(&m.base);assert(exporter_maps==2);
  }
  if(!strcmp(test,"free-unmapped-import")){msm_gem_vunmap(&m.base,1);assert(!b.vmapping_counter);}
  end_probe_shrinker=false;msm_gem_free_object(&m.base);
  assert(!b.vmapping_counter&&!b.cpu_accesses&&iosys_map_is_null(&b.vmap_ptr)&&!m.vaddr&&iosys_map_is_null(&m.import_map));
  assert(import_destroys==1&&page_arrays_freed==1&&objects_freed==1&&object_releases==1&&!native_pages_freed&&!own_resv_fini);
  assert(begins==ends&&exporter_maps==exporter_unmaps);if(end_error)assert(diagnostics==1);
  if(m.aspace)assert(aspace_removed==1);assert(iovas_freed==1);
 }
 assert(!m.lock.locked&&!r.lock.locked || expect_old_bug);
 if(!expect_old_bug)assert(bugs==(!strcmp(test,"v60-core-guard-not-disabled")?1:0)&&!missing_reservation&&r.locks==r.unlocks);
 puts("ok");return 0;}
'''


class DisplayGemVmapTests(NativeTest, unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        files = [DISPLAY / "msm/msm_gem.c", DISPLAY / "msm/msm_gem.h", FROZEN,
                 KERNEL / "drivers/dma-buf/dma-buf.c", KERNEL / "drivers/gpu/drm/drm_gem.c"]
        current, header, old, core, drm = [p.read_text() for p in files]
        source = SHIM + declaration(header, "struct msm_gem_object {") + BOUNDARIES
        for signature in ("int dma_buf_vmap(", "int dma_buf_vmap_unlocked(",
                          "void dma_buf_vunmap(", "void dma_buf_vunmap_unlocked("):
            source += production_function(core, signature)
        source += production_function(old, "static void *get_vaddr(").replace("*get_vaddr(", "*old_get_vaddr(", 1)
        source += production_function(old, "void msm_gem_free_object(").replace("void msm_gem_free_object(", "void old_msm_gem_free_object(", 1)
        for signature in ("static struct mutex *msm_gem_vmap_mutex(", "static void *get_vaddr(", "static bool msm_gem_import_cpu_sync(",
                          "static void *msm_gem_get_vaddr_unlocked(", "void *msm_gem_get_vaddr(",
                          "void *msm_gem_get_vaddr_active(", "static void put_vaddr(", "void msm_gem_put_vaddr(",
                          "static void msm_gem_unmap_import_locked(", "static void msm_gem_vunmap_locked(",
                          "void msm_gem_vunmap(", "static int msm_gem_object_vmap(",
                          "static void msm_gem_object_vunmap(", "void msm_gem_free_object("):
            source += production_function(current, signature)
        for signature in ("int drm_gem_vmap(", "void drm_gem_vunmap(", "int drm_gem_vmap_unlocked(",
                          "void drm_gem_vunmap_unlocked("):
            source += production_function(drm, signature)
        cls.compile(source + CASES, "display-gem-vmap-", extra_flags=("-fno-pie", "-no-pie"))
        PROVENANCE[cls.__name__] = {"source_sha256": {str(p): hashlib.sha256(p.read_bytes()).hexdigest() for p in files},
            "production_functions_executed": True, "v60_raw_map_bug_reproduced": True,
            "core_bug_and_reservation_guards_retained": True, "hardware_executed": False,
            "coverage_limitations": ["exporter/allocators/OS mutexes are host shims", "no hardware reset observed",
                                     "serial lifecycles plus flush-lifetime assertion do not prove all concurrent users"]}


for case in ("v60-raw-map-free-bug", "v60-core-guard-not-disabled", "import-lifecycle", "import-coherent-lifecycle",
             "import-two-refs", "get-many-no-u8-wrap", "unmap-active-reference-rejected", "cpu-end-before-reference-drop",
             "cpu-end-error-reported", "unmap-remap-no-double-release", "free-unmapped-import", "free-with-aspace",
             "free-outstanding-cpu-references", "drm-callback-held-resv-no-recursion", "mixed-drm-direct-references",
             "drm-callback-error-is-not-pointer", "get-fail-exporter-errno", "get-fail-begin", "get-fail-no-export-vmap",
             "get-fail-pages", "get-fail-iomem-unwinds", "get-fail-count-overflow", "get-fail-madv",
             "native-lifecycle", "native-unmap-remap", "native-map-error", "put-underflow-does-not-wrap"):
    setattr(DisplayGemVmapTests, "test_" + case.replace("-", "_"), lambda self, c=case: self.check(c))


if __name__ == "__main__":
    unittest.main()
