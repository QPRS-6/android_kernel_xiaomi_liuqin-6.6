#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-only
"""HOST-ONLY camera attachment/IOVA ownership against production C bodies.

Execute cam_smmu_map_buffer_validate, its list callers/destructor, region
reserve/release and IOVA helpers with the unchanged Linux DMA-BUF attachment,
map/unmap and get/put wrappers. Exporter callbacks, allocation, gen_pool, file
references, reservation primitives and IOMMU operations are tracked host
boundaries, not physical DMA mappings. No device, ADB, module or HFI is used.

Every case runs in a fresh ASAN/UBSAN process. Fault injection deliberately
includes short positive IOMMU results; it does not assert that real hardware or
the Linux IOMMU implementation produces those results. Missing-domain tests
require production to reject with ENODEV: the IOMMU boundary MUST NOT turn a
NULL domain into a convenient fake error. Short-unmap tests retain modeled
mapping ownership until the remaining mapping is actually removed, including
positive progress that advances the retry address. IOVA free failures use a
real production helper's argument rejection, not a fake gen_pool errno.

PROVENANCE hashes the captured source/function bytes used for compilation.
Concurrent source drift is reported as an incompatible fixture, not fixed by
editing production or rereading newer bytes into the recorded identities.
"""
import hashlib
import json
import os
from pathlib import Path
import re
import subprocess
import unittest

from qseecom_test_support import KERNEL, NativeTest, production_function


CAMERA = KERNEL.parent / "android_kernel_xiaomi_sm8450-modules-6.6/qcom/opensource/camera-kernel"
PROVENANCE = {}


def declaration(text, prefix):
    start = text.index(prefix)
    body = text.index("{", start)
    depth, end = 1, body + 1
    while depth:
        depth += (text[end] == "{") - (text[end] == "}")
        end += 1
    return text[start:text.index(";", end) + 1] + "\n"


def macro(text, name):
    lines = text.splitlines(keepends=True)
    pattern = re.compile(r"^#define\s+" + re.escape(name) + r"(?:\(|\s)")
    start = next(i for i, line in enumerate(lines) if pattern.match(line))
    end = start
    while lines[end].rstrip().endswith("\\"):
        end += 1
    return "".join(lines[start:end + 1])


PRIMITIVES = r'''
#include <assert.h>
#include <errno.h>
#include <stdbool.h>
#include <stdint.h>
#include <stddef.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <limits.h>
#include <sys/types.h>
#include <setjmp.h>
typedef uint32_t u32;
typedef uint64_t u64;
typedef uint64_t dma_addr_t;
typedef unsigned int gfp_t;
typedef struct { int64_t value; } atomic64_t;
struct timespec64 { int64_t tv_sec; long tv_nsec; };
struct work_struct { int unused; };
struct device { void *of_node; };
struct iommu_domain { unsigned host_identity; };
struct cam_smmu_pf_info;
struct vm_area_struct;
struct iosys_map;
struct dma_buf;
struct dma_buf_attachment;
struct mutex { bool held; };
struct dma_resv { struct mutex lock; unsigned locks, unlocks; };
struct list_head { struct list_head *next, *prev; };
struct inode { unsigned long i_ino; };
struct file { unsigned references; struct inode inode; struct dma_buf *private_data; };
struct scatterlist { dma_addr_t dma_address; unsigned length, dma_length; };
struct sg_table { struct scatterlist *sgl; unsigned nents, orig_nents; };
struct gen_pool { bool allocated; unsigned long address; size_t requested; };
#define __force
#define ANDROID_KABI_RESERVE(n) uint64_t host_kabi_reserved_##n
#define CONFIG_DMABUF_MOVE_NOTIFY 0
#define IS_ENABLED(x) (x)
#define EPROBE_DEFER 517
#define ERR_PTR(e) ((void *)(intptr_t)(e))
#define PTR_ERR(p) ((long)(intptr_t)(p))
#define IS_ERR(p) ((uintptr_t)(p) >= (uintptr_t)-4095)
#define IS_ERR_OR_NULL(p) (!(p) || IS_ERR(p))
#define ARRAY_SIZE(a) (sizeof(a) / sizeof((a)[0]))
#define container_of(p, t, m) ((t *)((char *)(p) - offsetof(t, m)))
#define min_t(t, a, b) ({ t host_a = (a), host_b = (b); host_a < host_b ? host_a : host_b; })
#define sg_dma_address(sg) ((sg)->dma_address)
#define DMA_RESV_USAGE_KERNEL 0
#define MAX_SCHEDULE_TIMEOUT LONG_MAX
#define CAM_SMMU 0
static unsigned warnings, diagnostics, missing_reservation;
static bool expect_reservation_guard;
static jmp_buf reservation_guard_target;
static char events[8192];
static size_t event_count;
static void event(char c)
{ assert(event_count + 1 < sizeof(events)); events[event_count++] = c; }
static void host_require(bool ok, const char *condition, const char *file, int line)
{
 if (ok) return;
 fprintf(stderr, "HOST OWNERSHIP CONTRACT FAILED: %s at %s:%d; events=%s\n",
         condition, file, line, events);
 abort();
}
#define REQUIRE(x) host_require(!!(x), #x, __FILE__, __LINE__)
#define WARN_ON(x) ((x) ? (warnings++, true) : false)
#define CAM_ERR(...) ((void)diagnostics++)
#define CAM_DBG(...) ((void)0)
static void might_sleep(void) { }
static void mutex_lock(struct mutex *m) { REQUIRE(!m->held); m->held = true; }
static void mutex_unlock(struct mutex *m) { REQUIRE(m->held); m->held = false; }
static int dma_resv_lock(struct dma_resv *r, void *ctx)
{ REQUIRE(!ctx); mutex_lock(&r->lock); r->locks++; event('L'); return 0; }
static void dma_resv_unlock(struct dma_resv *r)
{ r->unlocks++; event('U'); mutex_unlock(&r->lock); }
static void dma_resv_assert_held(struct dma_resv *r)
{
 if (r->lock.held) return;
 missing_reservation++;
 if (expect_reservation_guard) longjmp(reservation_guard_target, 1);
 host_require(false, "unchanged DMA-BUF reservation guard", __FILE__, __LINE__);
}
static void INIT_LIST_HEAD(struct list_head *h) { h->next = h->prev = h; }
static bool list_empty(const struct list_head *h) { return h->next == h; }
static void list_add(struct list_head *n, struct list_head *h)
{
 REQUIRE(h->next->prev == h && h->prev->next == h && n != h);
 n->next = h->next; n->prev = h; h->next->prev = n; h->next = n;
}
static void list_del(struct list_head *n)
{
 REQUIRE(n->next && n->prev && n->next->prev == n && n->prev->next == n);
 n->next->prev = n->prev; n->prev->next = n->next;
}
static void list_del_init(struct list_head *n) { list_del(n); INIT_LIST_HEAD(n); }
#define list_for_each_entry(pos, head, member) \
 for (struct list_head *host_node = (head)->next; \
      host_node != (head) && ((pos) = container_of(host_node, __typeof__(*(pos)), member), true); \
      host_node = host_node->next)
static struct inode *file_inode(struct file *f) { return &f->inode; }
static void ktime_get_real_ts64(struct timespec64 *t)
{ t->tv_sec = 1; t->tv_nsec = 0; }
'''


BUFFER_MODEL = r'''
/* Only the fields consumed by the production bodies are modeled, not the ABI. */
struct dma_buf {
 struct dma_resv *resv;
 const struct dma_buf_ops *ops;
 struct file *file;
 size_t size;
 struct list_head attachments;
};
void dma_buf_detach(struct dma_buf *, struct dma_buf_attachment *);
'''


BOUNDARIES = r'''
enum allocation_kind { KIND_NONE, KIND_ATTACHMENT, KIND_INFO, KIND_PRIVATE, KIND_TABLE, KIND_SG };
struct allocation_record { void *pointer; size_t bytes; enum allocation_kind kind; };
struct exporter_state {
 struct sg_table *table;
 enum dma_data_direction direction;
 unsigned pins;
};
struct local_mapping {
 bool active;
 struct iommu_domain *domain;
 unsigned long address;
 size_t bytes;
 struct sg_table *source;
 unsigned long allocation_base;
};
static struct allocation_record allocations[64];
static struct local_mapping local_mappings[8];
static struct cam_iommu_cb_set iommu_cb_set;
static struct cam_context_bank_info cb;
static struct device device;
static struct iommu_domain domain = { .host_identity = 1 };
static struct gen_pool pool = { .address = 0x51000000UL };
static struct dma_resv reservation;
static struct file buffer_file;
static struct dma_buf buffer;
static unsigned live_allocations, total_allocations, total_frees;
static unsigned exporter_attaches, exporter_detaches, exporter_maps, exporter_unmaps;
static unsigned live_exporter_maps, live_pins, pins, unpins;
static unsigned own_gets, buffer_puts, buffer_releases, pool_allocs, pool_frees;
static unsigned map_calls, unmap_calls, fence_waits, monitor_maps, monitor_unmaps, profile_events;
static size_t last_pool_alloc_size, last_pool_free_size, last_unmap_size;
static unsigned long last_unmap_address;
static unsigned long exporter_map_attrs, exporter_unmap_attrs;
static ssize_t injected_map_result;
static bool inject_map_result, short_unmap, zero_dma_address, null_exporter_result, pool_failure;
static bool inject_unmap_result, invalidate_handle_after_unmap, caller_reference_active = true;
static size_t injected_unmap_result;
static int attach_error, map_error, pin_error;
static long fence_error;
static enum allocation_kind fail_allocation;
static const size_t buffer_bytes = 8192;

static bool is_live(const void *p, enum allocation_kind kind)
{
 for (size_t i = 0; i < ARRAY_SIZE(allocations); i++)
  if (allocations[i].pointer == p && allocations[i].kind == kind) return true;
 return false;
}
static void *host_alloc(size_t bytes, enum allocation_kind kind)
{
 if (fail_allocation == kind) return NULL;
 void *p = calloc(1, bytes); REQUIRE(p);
 for (size_t i = 0; i < ARRAY_SIZE(allocations); i++) {
  if (allocations[i].pointer) continue;
  allocations[i] = (struct allocation_record){ p, bytes, kind };
  live_allocations++; total_allocations++; return p;
 }
 REQUIRE(false); return NULL;
}
static void host_free(void *p, enum allocation_kind kind)
{
 if (!p) return;
 for (size_t i = 0; i < ARRAY_SIZE(allocations); i++) {
  if (allocations[i].pointer != p) continue;
  REQUIRE(allocations[i].kind == kind);
  allocations[i].pointer = NULL; live_allocations--; total_frees++; free(p); return;
 }
 host_require(false, "double free or release of unowned allocation", __FILE__, __LINE__);
}
static void *kzalloc(size_t bytes, gfp_t gfp)
{
 REQUIRE(gfp == GFP_KERNEL);
 enum allocation_kind kind;
 if (bytes == sizeof(struct dma_buf_attachment)) kind = KIND_ATTACHMENT;
 else { REQUIRE(bytes == sizeof(struct cam_dma_buff_info)); kind = KIND_INFO; }
 return host_alloc(bytes, kind);
}
static void kfree(void *p)
{
 if (!p) return;
 if (is_live(p, KIND_ATTACHMENT)) host_free(p, KIND_ATTACHMENT);
 else { REQUIRE(is_live(p, KIND_INFO)); host_free(p, KIND_INFO); }
}
static unsigned local_count(void)
{
 unsigned n = 0;
 for (size_t i = 0; i < ARRAY_SIZE(local_mappings); i++) n += local_mappings[i].active;
 return n;
}
static bool table_has_local_mapping(const struct sg_table *t)
{
 for (size_t i = 0; i < ARRAY_SIZE(local_mappings); i++)
  if (local_mappings[i].active && local_mappings[i].source == t) return true;
 return false;
}
static void get_file(struct file *f)
{
 REQUIRE(f == &buffer_file && f->references && f->references < UINT_MAX);
 f->references++; own_gets++; event('G');
}
static void fput(struct file *f)
{
 REQUIRE(f == &buffer_file && f->references && !reservation.lock.held);
 buffer_puts++; event('P');
 if (--f->references) return;
 REQUIRE(list_empty(&buffer.attachments) && !local_count() && !live_exporter_maps && !live_pins);
 buffer_releases++;
}
static int exporter_attach(struct dma_buf *b, struct dma_buf_attachment *a)
{
 REQUIRE(b == &buffer && b->file->references && a->dev == &device && !reservation.lock.held);
 REQUIRE(is_live(a, KIND_ATTACHMENT)); exporter_attaches++; event('a');
 if (attach_error) return attach_error;
 a->priv = host_alloc(sizeof(struct exporter_state), KIND_PRIVATE);
 return a->priv ? 0 : -ENOMEM;
}
static void exporter_detach(struct dma_buf *b, struct dma_buf_attachment *a)
{
 REQUIRE(b == &buffer && !reservation.lock.held && is_live(a, KIND_ATTACHMENT));
 struct exporter_state *s = a->priv;
 REQUIRE(is_live(s, KIND_PRIVATE) && !s->table && !s->pins);
 exporter_detaches++; event('d'); host_free(s, KIND_PRIVATE); a->priv = NULL;
}
static int exporter_pin(struct dma_buf_attachment *a)
{
 dma_resv_assert_held(a->dmabuf->resv); struct exporter_state *s = a->priv;
 REQUIRE(is_live(s, KIND_PRIVATE) && !s->pins); pins++; event('p');
 if (pin_error) return pin_error;
 s->pins++; live_pins++; return 0;
}
static void exporter_unpin(struct dma_buf_attachment *a)
{
 dma_resv_assert_held(a->dmabuf->resv); struct exporter_state *s = a->priv;
 REQUIRE(is_live(s, KIND_PRIVATE) && s->pins == 1 && !s->table);
 s->pins--; live_pins--; unpins++; event('q');
}
static struct sg_table *exporter_map(struct dma_buf_attachment *a, enum dma_data_direction dir)
{
 dma_resv_assert_held(a->dmabuf->resv);
 REQUIRE(is_live(a, KIND_ATTACHMENT) && a->dmabuf == &buffer && buffer_file.references);
 struct exporter_state *s = a->priv; REQUIRE(is_live(s, KIND_PRIVATE) && !s->table);
 exporter_maps++; exporter_map_attrs = a->dma_map_attrs; event('M');
 if (map_error) return ERR_PTR(map_error);
 if (null_exporter_result) return NULL;
 struct sg_table *t = host_alloc(sizeof(*t), KIND_TABLE);
 if (!t) return ERR_PTR(-ENOMEM);
 t->sgl = host_alloc(2 * sizeof(*t->sgl), KIND_SG);
 if (!t->sgl) { host_free(t, KIND_TABLE); return ERR_PTR(-ENOMEM); }
 /* Deliberately distinguish DMA nents from original SG nents. Addresses are tokens. */
 t->orig_nents = 2; t->nents = 1;
 t->sgl[0] = (struct scatterlist){ zero_dma_address ? 0 : 0x62000000, 4096, 8192 };
 t->sgl[1] = (struct scatterlist){ 0x62001000, 4096, 0 };
 s->table = t; s->direction = dir; live_exporter_maps++; return t;
}
static void exporter_unmap(struct dma_buf_attachment *a, struct sg_table *t,
 enum dma_data_direction dir)
{
 dma_resv_assert_held(a->dmabuf->resv); REQUIRE(is_live(a, KIND_ATTACHMENT));
 struct exporter_state *s = a->priv;
 REQUIRE(is_live(s, KIND_PRIVATE) && is_live(t, KIND_TABLE) && s->table == t);
 REQUIRE(is_live(t->sgl, KIND_SG) && s->direction == dir);
 /* Never "unmap" the exporter while the local mapping still owns its backing SG. */
 REQUIRE(!table_has_local_mapping(t));
 exporter_unmaps++; exporter_unmap_attrs = a->dma_map_attrs; live_exporter_maps--; event('m');
 host_free(t->sgl, KIND_SG); host_free(t, KIND_TABLE); s->table = NULL;
}
static struct dma_buf_ops exporter = {
 .attach = exporter_attach, .detach = exporter_detach,
 .map_dma_buf = exporter_map, .unmap_dma_buf = exporter_unmap,
};
static long dma_resv_wait_timeout(struct dma_resv *r, int usage, bool interruptible, long timeout)
{
 dma_resv_assert_held(r); REQUIRE(usage == DMA_RESV_USAGE_KERNEL && interruptible);
 REQUIRE(timeout == MAX_SCHEDULE_TIMEOUT); fence_waits++; event('W');
 return fence_error ? fence_error : 1;
}
static unsigned long gen_pool_alloc(struct gen_pool *p, size_t size)
{
 REQUIRE(p == &pool && size && !p->allocated); pool_allocs++; last_pool_alloc_size = size; event('A');
 if (pool_failure) return 0;
 p->allocated = true; p->requested = size; return p->address;
}
static void gen_pool_free(struct gen_pool *p, unsigned long address, size_t size)
{
 REQUIRE(p == &pool && p->allocated && address == p->address && size == p->requested);
 for (size_t i = 0; i < ARRAY_SIZE(local_mappings); i++)
  REQUIRE(!local_mappings[i].active || local_mappings[i].allocation_base != address);
 pool_frees++; last_pool_free_size = size; event('F'); p->allocated = false; p->requested = 0;
}
static ssize_t iommu_map_sg(struct iommu_domain *d, unsigned long address,
 struct scatterlist *sg, unsigned int nents, int prot, gfp_t gfp)
{
 /* Do not simulate ENODEV for a missing domain: it is the production caller's guard. */
 REQUIRE(d != NULL);
 REQUIRE(d == &domain && d->host_identity == 1 && !reservation.lock.held);
 REQUIRE(gfp == GFP_KERNEL && nents == 2 && is_live(sg, KIND_SG));
 REQUIRE(prot == (IOMMU_READ | IOMMU_WRITE | (iommu_cb_set.force_cache_allocs ? IOMMU_CACHE : 0)));
 struct sg_table *source = NULL;
 for (struct list_head *n = buffer.attachments.next; n != &buffer.attachments; n = n->next) {
  struct dma_buf_attachment *a = container_of(n, struct dma_buf_attachment, node);
  struct exporter_state *s = a->priv;
  if (s->table && s->table->sgl == sg) source = s->table;
 }
 REQUIRE(source && is_live(source, KIND_TABLE) && !table_has_local_mapping(source));
 if (address == pool.address) REQUIRE(pool.allocated);
 else REQUIRE(address == cb.secheap_info.iova_start || address == cb.fwuncached_region.iova_start);
 map_calls++; event('I');
 ssize_t result = inject_map_result ? injected_map_result : (ssize_t)(sg[0].length + sg[1].length);
 if (result <= 0) return result;
 for (size_t i = 0; i < ARRAY_SIZE(local_mappings); i++) {
  if (local_mappings[i].active) continue;
  local_mappings[i] = (struct local_mapping){
   .active = true, .domain = d, .address = address, .bytes = (size_t)result,
   .source = source, .allocation_base = address,
  };
  return result;
 }
 REQUIRE(false); return -ENOMEM;
}
static size_t iommu_unmap(struct iommu_domain *d, unsigned long address, size_t size)
{
 REQUIRE(d != NULL && d == &domain && !reservation.lock.held);
 for (size_t i = 0; i < ARRAY_SIZE(local_mappings); i++) {
  struct local_mapping *m = &local_mappings[i];
  if (!m->active || m->address != address) continue;
  REQUIRE(m->domain == d && size == m->bytes && is_live(m->source, KIND_TABLE));
  REQUIRE(is_live(m->source->sgl, KIND_SG));
  unmap_calls++; last_unmap_size = size; last_unmap_address = address; event('i');
  size_t result = short_unmap ? 0 : inject_unmap_result ? injected_unmap_result : size;
  /* An overreported boundary result does not remove PTE ownership or wrap it. */
  if (result > size) return result;
  m->address += result; m->bytes -= result;
  if (!m->bytes) m->active = false;
  if (invalidate_handle_after_unmap) cb.handle = HANDLE_INIT;
  return result;
 }
 host_require(false, "unmap of unowned/negative-wrapped IOMMU extent", __FILE__, __LINE__);
 return 0;
}
static void cam_smmu_update_monitor_array(struct cam_context_bank_info *c, bool is_map,
 struct cam_dma_buff_info *info)
{
 REQUIRE(c == &cb && is_live(info, KIND_INFO));
 if (is_map) monitor_maps++; else monitor_unmaps++;
}
static void trace_cam_log_event(const char *name, const char *detail, size_t size, long us)
{ REQUIRE(name && detail && size == buffer_bytes && us == 0); profile_events++; }
'''


CASES = r'''
static bool named(const char *name, const char *expected) { return !strcmp(name, expected); }
static bool ends_with(const char *name, const char *ending)
{
 size_t n = strlen(name), e = strlen(ending);
 return n >= e && !strcmp(name + n - e, ending);
}
static void initialize(void)
{
 reservation = (struct dma_resv){0};
 buffer_file = (struct file){ .references = 1, .inode.i_ino = 77, .private_data = &buffer };
 buffer = (struct dma_buf){ .resv = &reservation, .ops = &exporter, .file = &buffer_file, .size = buffer_bytes };
 INIT_LIST_HEAD(&buffer.attachments);
 cb.dev = &device; cb.domain = &domain; cb.handle = 7;
 cb.shared_support = cb.io_support = cb.secheap_support = cb.fwuncached_region_support = true;
 cb.shared_mem_pool = &pool;
 cb.secheap_info = (struct cam_smmu_region_info){ .iova_start = 0x53000000, .iova_len = buffer_bytes };
 cb.fwuncached_region = (struct cam_smmu_region_info){ .iova_start = 0x54000000, .iova_len = buffer_bytes };
 INIT_LIST_HEAD(&cb.smmu_buf_list); INIT_LIST_HEAD(&cb.smmu_buf_kernel_list);
 iommu_cb_set.cb_info = &cb; iommu_cb_set.cb_num = 1;
}
static void resources_empty(void)
{
 REQUIRE(!live_allocations && total_allocations == total_frees);
 REQUIRE(!live_exporter_maps && !live_pins && !local_count() && !pool.allocated);
 REQUIRE(list_empty(&buffer.attachments) && list_empty(&cb.smmu_buf_list) && list_empty(&cb.smmu_buf_kernel_list));
 REQUIRE(!reservation.lock.held && !cb.lock.held && reservation.locks == reservation.unlocks);
 REQUIRE(!cb.io_mapping_size && !cb.shared_mapping_size);
 REQUIRE(!cb.is_secheap_allocated && !cb.is_fwuncached_buf_allocated);
 REQUIRE(!cb.secheap_buf.buf && !cb.secheap_buf.attach && !cb.secheap_buf.table && !cb.secheap_buf.mapped_len && !cb.secheap_buf.mapped_start);
 REQUIRE(!cb.fwuncached_reg_buf.buf && !cb.fwuncached_reg_buf.attach && !cb.fwuncached_reg_buf.table && !cb.fwuncached_reg_buf.mapped_len && !cb.fwuncached_reg_buf.mapped_start);
}
static void drop_caller_reference(void)
{ REQUIRE(caller_reference_active); dma_buf_put(&buffer); caller_reference_active = false; }
static unsigned smmu_puts(void) { return buffer_puts - (caller_reference_active ? 0 : 1); }
static size_t local_bytes(const struct sg_table *t)
{
 for (size_t i = 0; i < ARRAY_SIZE(local_mappings); i++)
  if (local_mappings[i].active && local_mappings[i].source == t) return local_mappings[i].bytes;
 return 0;
}
static unsigned long local_address(const struct sg_table *t)
{
 for (size_t i = 0; i < ARRAY_SIZE(local_mappings); i++)
  if (local_mappings[i].active && local_mappings[i].source == t) return local_mappings[i].address;
 REQUIRE(false); return 0;
}
static struct cam_dma_buff_info *map_success(enum cam_smmu_region_id region,
 enum dma_data_direction direction, bool dis_delayed, bool internal, bool kernel)
{
 unsigned unmaps_before = exporter_unmaps, puts_before = buffer_puts, gets_before = own_gets;
 unsigned refs_before = buffer_file.references;
 dma_addr_t address = 0; size_t len = buffer_bytes;
 int rc = kernel ? cam_smmu_map_kernel_buffer_and_add_to_list(0, &buffer, direction, &address, &len, region)
  : cam_smmu_map_buffer_and_add_to_list(0, 11, dis_delayed, direction, &address, &len, region, internal, &buffer);
 REQUIRE(rc == 0 && len == buffer_bytes && address);
 struct list_head *head = kernel ? &cb.smmu_buf_kernel_list : &cb.smmu_buf_list;
 REQUIRE(!list_empty(head));
 struct cam_dma_buff_info *info = container_of(head->next, struct cam_dma_buff_info, list);
 REQUIRE(is_live(info, KIND_INFO) && info->buf == &buffer && is_live(info->attach, KIND_ATTACHMENT));
 REQUIRE(is_live(info->table, KIND_TABLE) && is_live(info->table->sgl, KIND_SG));
 REQUIRE(info->dir == direction && info->len == len && info->paddr == address && info->ref_count == 1);
 REQUIRE(info->mapped_start == address);
 REQUIRE(info->region_id == region && info->i_ino == 77 && info->ion_fd == (kernel ? -1 : 11));
 REQUIRE(exporter_unmaps == unmaps_before && buffer_puts == puts_before && !buffer_releases);
 REQUIRE(own_gets == gets_before + 1 && buffer_file.references == refs_before + 1);
 if (region == CAM_SMMU_REGION_SHARED) {
  REQUIRE(address == pool.address && pool.allocated && local_count() == 1);
  REQUIRE(cb.shared_mapping_size == len && !(info->attach->dma_map_attrs & DMA_ATTR_DELAYED_UNMAP));
  REQUIRE(info->mapped_len == buffer_bytes && local_bytes(info->table) == buffer_bytes);
 } else {
  REQUIRE(address == 0x62000000 && cb.io_mapping_size == len && !map_calls);
  REQUIRE(!!(info->attach->dma_map_attrs & DMA_ATTR_DELAYED_UNMAP) == !(dis_delayed && !kernel));
  REQUIRE(!info->mapped_len);
 }
 return info;
}
static int remove_mapping(struct cam_dma_buff_info *info, bool kernel, bool use_public_api)
{
 if (!use_public_api) return cam_smmu_unmap_buf_and_remove_from_list(info, 0);
 if (kernel) return cam_smmu_unmap_kernel_iova(7, &buffer, info->region_id);
 return cam_smmu_unmap_user_iova(7, 11, &buffer, info->region_id);
}
static bool failed_teardown_case(const char *name)
{
 return strstr(name, "unmap-keeps-ownership") || strstr(name, "unmap-retry")
  || strstr(name, "repeated-unmap-failure");
}
static void teardown_fault(const char *name)
{
 short_unmap = true; inject_unmap_result = false;
 if (strstr(name, "partial")) { short_unmap = false; inject_unmap_result = true; injected_unmap_result = 4096; }
 if (strstr(name, "overreported")) { short_unmap = false; inject_unmap_result = true; injected_unmap_result = buffer_bytes + 4096; }
 if (strstr(name, "negative-token")) { short_unmap = false; inject_unmap_result = true; injected_unmap_result = (size_t)-EIO; }
}
static void clear_teardown_fault(void) { short_unmap = inject_unmap_result = false; }
static void reserve_retained_owner(struct region_buf_info *reserved, bool allocated,
 size_t remaining, dma_addr_t start, unsigned references)
{
 /* This flag indicates cleanup ownership, not a usable mapping or firmware readiness. */
 REQUIRE(allocated && remaining && reserved->buf == &buffer);
 REQUIRE(is_live(reserved->attach, KIND_ATTACHMENT) && is_live(reserved->table, KIND_TABLE));
 REQUIRE(is_live(reserved->table->sgl, KIND_SG) && local_count() == 1 && live_exporter_maps == 1);
 REQUIRE(reserved->mapped_len == remaining && reserved->mapped_start == start);
 REQUIRE(local_bytes(reserved->table) == remaining && local_address(reserved->table) == start);
 REQUIRE(own_gets == 1 && !smmu_puts() && !exporter_unmaps && !exporter_detaches && !buffer_releases);
 REQUIRE(buffer_file.references == references && !reservation.lock.held && !cb.lock.held);
 if (exporter.pin) REQUIRE(live_pins == 1 && !unpins);
 REQUIRE(!pool_allocs && !pool_frees && !monitor_maps && !profile_events);
}
static void reserve_combined_failure(const char *name, enum cam_smmu_region_id region,
 bool *allocated, struct region_buf_info *reserved, dma_addr_t *address, size_t *len)
{
 struct cam_smmu_region_info *extent = region == CAM_SMMU_REGION_SECHEAP ? &cb.secheap_info : &cb.fwuncached_region;
 /* The exporter maps 8 KiB of backing storage into a 12 KiB requested region. */
 extent->iova_len = buffer_bytes + 4096;
 dma_addr_t unpublished_address = *address;
 size_t unpublished_len = *len;
 inject_map_result = true; injected_map_result = buffer_bytes;
 teardown_fault(name);
 REQUIRE(cam_smmu_reserve_buf_region(region, cb.handle, &buffer, address, len) == -EIO);
 REQUIRE(*address == unpublished_address && *len == unpublished_len);
 REQUIRE(map_calls == 1 && unmap_calls == 1 && last_unmap_address == extent->iova_start && last_unmap_size == buffer_bytes);
 size_t removed = strstr(name, "partial") ? 4096 : 0;
 size_t remaining = buffer_bytes - removed;
 dma_addr_t start = extent->iova_start + removed;
 reserve_retained_owner(reserved, *allocated, remaining, start, 2);
 /* A second reserve must not mistake the retained failed map for readiness. */
 REQUIRE(cam_smmu_reserve_buf_region(region, cb.handle, &buffer, address, len) == -ENOMEM);
 REQUIRE(*address == unpublished_address && *len == unpublished_len && map_calls == 1);
 reserve_retained_owner(reserved, *allocated, remaining, start, 2);
 if (strstr(name, "caller-dropped")) drop_caller_reference();
 unsigned references = caller_reference_active ? 2 : 1;
 reserve_retained_owner(reserved, *allocated, remaining, start, references);
 clear_teardown_fault(); short_unmap = true;
 REQUIRE(cam_smmu_release_buf_region(region, cb.handle) == -EIO);
 REQUIRE(last_unmap_address == start && last_unmap_size == remaining);
 reserve_retained_owner(reserved, *allocated, remaining, start, references);
 if (remaining > 4096) {
  clear_teardown_fault(); inject_unmap_result = true; injected_unmap_result = 4096;
  REQUIRE(cam_smmu_release_buf_region(region, cb.handle) == -EIO);
  REQUIRE(last_unmap_address == start && last_unmap_size == remaining);
  remaining -= 4096; start += 4096;
  reserve_retained_owner(reserved, *allocated, remaining, start, references);
 }
 clear_teardown_fault();
 REQUIRE(cam_smmu_release_buf_region(region, cb.handle) == 0);
 REQUIRE(last_unmap_address == start && last_unmap_size == remaining && !*allocated);
 REQUIRE(exporter_unmaps == 1 && exporter_detaches == 1 && smmu_puts() == 1);
 REQUIRE(buffer_file.references == (caller_reference_active ? 1U : 0U));
 REQUIRE(!reserved->buf && !reserved->attach && !reserved->table && !reserved->mapped_start && !reserved->mapped_len);
 unsigned puts_before = buffer_puts;
 REQUIRE(cam_smmu_release_buf_region(region, cb.handle) == -ENOMEM && buffer_puts == puts_before);
 REQUIRE(*address == unpublished_address && *len == unpublished_len && map_calls == 1);
}
static void shared_retained_owner(struct cam_dma_buff_info *retained, size_t reserved,
 size_t remaining, dma_addr_t start, unsigned references)
{
 REQUIRE(is_live(retained, KIND_INFO) && retained->buf == &buffer && retained->ref_count == 1);
 REQUIRE(is_live(retained->attach, KIND_ATTACHMENT) && is_live(retained->table, KIND_TABLE));
 REQUIRE(is_live(retained->table->sgl, KIND_SG) && live_exporter_maps == 1);
 REQUIRE(retained->region_id == CAM_SMMU_REGION_SHARED && retained->ion_fd == -1 && retained->i_ino == 77);
 REQUIRE(retained->paddr == pool.address && retained->len == reserved);
 REQUIRE(retained->mapped_start == start && retained->mapped_len == remaining);
 REQUIRE(local_bytes(retained->table) == remaining && local_count() == (remaining ? 1U : 0U));
 if (remaining) REQUIRE(local_address(retained->table) == start);
 REQUIRE(pool.allocated && pool.requested == reserved && !pool_frees && cb.shared_mapping_size == reserved);
 REQUIRE(cb.smmu_buf_list.next == &retained->list && cb.smmu_buf_list.prev == &retained->list);
 REQUIRE(list_empty(&cb.smmu_buf_kernel_list) && !monitor_maps && !profile_events);
 REQUIRE(own_gets == 1 && !smmu_puts() && !exporter_unmaps && !exporter_detaches && !buffer_releases);
 REQUIRE(buffer_file.references == references && !reservation.lock.held && !cb.lock.held);
 if (exporter.pin) REQUIRE(live_pins == 1 && !unpins);
}
static void shared_combined_failure(const char *name, dma_addr_t *address, size_t *len,
 struct cam_dma_buff_info **published)
{
 *len = buffer_bytes + 4096;
 dma_addr_t unpublished_address = *address;
 size_t unpublished_len = *len;
 inject_map_result = true; injected_map_result = buffer_bytes;
 teardown_fault(name);
 int rc;
 if (strstr(name, "-kernel-"))
  rc = cam_smmu_map_kernel_buffer_and_add_to_list(0, &buffer, DMA_BIDIRECTIONAL, address, len, CAM_SMMU_REGION_SHARED);
 else if (strstr(name, "-user-"))
  rc = cam_smmu_map_buffer_and_add_to_list(0, 11, false, DMA_BIDIRECTIONAL, address, len, CAM_SMMU_REGION_SHARED, false, &buffer);
 else
  rc = cam_smmu_map_buffer_validate(&buffer, 0, DMA_BIDIRECTIONAL, address, len, CAM_SMMU_REGION_SHARED, false, published);
 REQUIRE(rc == -EIO && !*published && *address == unpublished_address && *len == unpublished_len);
 REQUIRE(map_calls == 1 && unmap_calls == 1 && last_unmap_address == pool.address && last_unmap_size == buffer_bytes);
 REQUIRE(pool_allocs == 1 && last_pool_alloc_size == unpublished_len && !pool_frees);
 REQUIRE(!list_empty(&cb.smmu_buf_list));
 struct cam_dma_buff_info *retained = container_of(cb.smmu_buf_list.next, struct cam_dma_buff_info, list);
 size_t removed = strstr(name, "partial") ? 4096 : 0;
 size_t remaining = buffer_bytes - removed;
 dma_addr_t start = pool.address + removed;
 shared_retained_owner(retained, unpublished_len, remaining, start, 2);
 /* The failed ownership record is not published through a successful caller lookup. */
 REQUIRE(!cam_smmu_find_mapping_by_ion_index(0, 11, &buffer));
 REQUIRE(!cam_smmu_find_mapping_by_dma_buf(0, &buffer));
 struct timespec64 *ts = NULL; dma_addr_t reused_address = unpublished_address; size_t reused_len = unpublished_len;
 REQUIRE(cam_smmu_user_reuse_fd_in_list(0, 11, &buffer, &reused_address, &reused_len, &ts) == CAM_SMMU_BUFF_NOT_EXIST);
 REQUIRE(reused_address == unpublished_address && reused_len == unpublished_len && !ts && retained->ref_count == 1);
 if (strstr(name, "caller-dropped")) drop_caller_reference();
 unsigned references = caller_reference_active ? 2 : 1;
 shared_retained_owner(retained, unpublished_len, remaining, start, references);
 clear_teardown_fault(); short_unmap = true;
 REQUIRE(cam_smmu_unmap_buf_and_remove_from_list(retained, 0) == -EIO);
 REQUIRE(last_unmap_address == start && last_unmap_size == remaining);
 shared_retained_owner(retained, unpublished_len, remaining, start, references);
 if (remaining > 4096) {
  clear_teardown_fault(); inject_unmap_result = true; injected_unmap_result = 4096;
  REQUIRE(cam_smmu_unmap_buf_and_remove_from_list(retained, 0) == -EIO);
  REQUIRE(last_unmap_address == start && last_unmap_size == remaining);
  remaining -= 4096; start += 4096;
  shared_retained_owner(retained, unpublished_len, remaining, start, references);
 }
 clear_teardown_fault();
 if (strstr(name, "iova-free-error")) {
  invalidate_handle_after_unmap = true;
  REQUIRE(cam_smmu_unmap_buf_and_remove_from_list(retained, 0) == -EINVAL);
  REQUIRE(last_unmap_address == start && last_unmap_size == remaining);
  shared_retained_owner(retained, unpublished_len, 0, start + remaining, references);
  invalidate_handle_after_unmap = false; cb.handle = 7;
 }
 REQUIRE(cam_smmu_unmap_buf_and_remove_from_list(retained, 0) == 0);
 REQUIRE(last_unmap_address == start && last_unmap_size == remaining);
 REQUIRE(pool_frees == 1 && last_pool_free_size == unpublished_len && !pool.allocated && !cb.shared_mapping_size);
 REQUIRE(exporter_unmaps == 1 && exporter_detaches == 1 && smmu_puts() == 1 && !local_count());
 REQUIRE(buffer_file.references == (caller_reference_active ? 1U : 0U));
 REQUIRE(!*published && *address == unpublished_address && *len == unpublished_len && map_calls == 1);
}
static int configure_failure(const char *name, size_t *len)
{
 if (ends_with(name, "-attach-errno")) { attach_error = -EBUSY; return -EBUSY; }
 if (ends_with(name, "-attach-defer")) { attach_error = -EPROBE_DEFER; return -EPROBE_DEFER; }
 if (ends_with(name, "-attachment-alloc-failure")) { fail_allocation = KIND_ATTACHMENT; return -ENOMEM; }
 if (ends_with(name, "-private-alloc-failure")) { fail_allocation = KIND_PRIVATE; return -ENOMEM; }
 if (ends_with(name, "-exporter-errno")) { map_error = -EACCES; return -EACCES; }
 if (ends_with(name, "-exporter-defer")) { map_error = -EPROBE_DEFER; return -EPROBE_DEFER; }
 if (ends_with(name, "-exporter-null")) { null_exporter_result = true; return -ENOMEM; }
 if (ends_with(name, "-exporter-table-alloc-failure")) { fail_allocation = KIND_TABLE; return -ENOMEM; }
 if (ends_with(name, "-exporter-sg-alloc-failure")) { fail_allocation = KIND_SG; return -ENOMEM; }
 if (ends_with(name, "-fence-wait-interrupt")) { fence_error = -EINTR; return -EINTR; }
 if (ends_with(name, "-map-info-alloc-failure")) { fail_allocation = KIND_INFO; return -ENOSPC; }
 if (ends_with(name, "-zero-dma-address")) { zero_dma_address = true; return -ENOSPC; }
 if (ends_with(name, "-iova-alloc-failure")) { pool_failure = true; return -ENOMEM; }
 if (ends_with(name, "-zero-reserved-size")) { *len = 0; return -EINVAL; }
 if (ends_with(name, "-missing-domain")) { cb.domain = NULL; return -ENODEV; }
 if (ends_with(name, "-negative-iommu-errno")) {
  inject_map_result = true; injected_map_result = -EREMOTEIO; return -EREMOTEIO;
 }
 if (ends_with(name, "-negative-iommu-defer")) {
  inject_map_result = true; injected_map_result = -EPROBE_DEFER; return -EPROBE_DEFER;
 }
 if (ends_with(name, "-zero-iommu-map")) { inject_map_result = true; injected_map_result = 0; return -EIO; }
 if (ends_with(name, "-short-iommu-map")) {
  inject_map_result = true; injected_map_result = 4096; return -EIO;
 }
 return 0;
}
int main(int argc, char **argv)
{
 REQUIRE(argc == 2); const char *name = argv[1]; initialize();
 dma_addr_t address = 0xabad; size_t len = buffer_bytes;
 struct cam_dma_buff_info *info = NULL;
 bool io = !strncmp(name, "io-", 3), reserve = !strncmp(name, "reserve-", 8);
 enum cam_smmu_region_id region = io ? CAM_SMMU_REGION_IO : CAM_SMMU_REGION_SHARED;
 int expected_error = configure_failure(name, &len);
 if (strstr(name, "cached-exporter")) exporter.cache_sgt_mapping = true;
 if (strstr(name, "dynamic-exporter")) { exporter.pin = exporter_pin; exporter.unpin = exporter_unpin; }
 if (ends_with(name, "-cache-protection")) iommu_cb_set.force_cache_allocs = true;

 if (!strncmp(name, "core-", 5)) {
  if (named(name, "core-dynamic-pin-error")) {
   exporter.pin = exporter_pin; exporter.unpin = exporter_unpin; pin_error = -EPROBE_DEFER;
   struct dma_buf_attachment *a = dma_buf_attach(&buffer, &device);
   REQUIRE(IS_ERR(a) && PTR_ERR(a) == -EPROBE_DEFER && pins == 1 && !unpins && !exporter_maps);
  } else {
   if (named(name, "core-cached-direction-guard")) exporter.cache_sgt_mapping = true;
   struct dma_buf_attachment *a = dma_buf_attach(&buffer, &device); REQUIRE(!IS_ERR_OR_NULL(a));
   struct sg_table *t;
   if (named(name, "core-map-reservation-guard")) {
    expect_reservation_guard = true;
    if (!setjmp(reservation_guard_target)) { dma_buf_map_attachment(a, DMA_BIDIRECTIONAL); REQUIRE(false); }
    expect_reservation_guard = false; REQUIRE(missing_reservation == 1 && !exporter_maps);
   }
   if (named(name, "core-locked-entrypoints")) {
    dma_resv_lock(&reservation, NULL); t = dma_buf_map_attachment(a, DMA_BIDIRECTIONAL);
    REQUIRE(!IS_ERR_OR_NULL(t)); dma_buf_unmap_attachment(a, t, DMA_BIDIRECTIONAL); dma_resv_unlock(&reservation);
   } else {
    enum dma_data_direction dir = named(name, "core-cached-direction-guard") ? DMA_TO_DEVICE : DMA_BIDIRECTIONAL;
    t = dma_buf_map_attachment_unlocked(a, dir); REQUIRE(!IS_ERR_OR_NULL(t));
    if (named(name, "core-unmap-reservation-guard")) {
     expect_reservation_guard = true;
     if (!setjmp(reservation_guard_target)) { dma_buf_unmap_attachment(a, t, dir); REQUIRE(false); }
     expect_reservation_guard = false; REQUIRE(missing_reservation == 1 && !exporter_unmaps);
    }
    if (named(name, "core-cached-direction-guard")) {
     struct sg_table *bad = dma_buf_map_attachment_unlocked(a, DMA_FROM_DEVICE);
     REQUIRE(IS_ERR(bad) && PTR_ERR(bad) == -EBUSY);
     REQUIRE(dma_buf_map_attachment_unlocked(a, DMA_TO_DEVICE) == t && exporter_maps == 1);
    }
    dma_buf_unmap_attachment_unlocked(a, t, dir);
    if (exporter.cache_sgt_mapping) REQUIRE(!exporter_unmaps && live_exporter_maps == 1);
   }
   dma_buf_detach(&buffer, a); REQUIRE(exporter_unmaps == 1);
  }
 } else if (!strncmp(name, "validate-", 9)) {
  if (named(name, "validate-null-buffer"))
   REQUIRE(cam_smmu_map_buffer_validate(NULL, 0, DMA_BIDIRECTIONAL, &address, &len, region, false, &info) == -EINVAL);
  else if (named(name, "validate-error-buffer"))
   REQUIRE(cam_smmu_map_buffer_validate(ERR_PTR(-EPROBE_DEFER), 0, DMA_BIDIRECTIONAL, &address, &len, region, false, &info) == -EPROBE_DEFER);
  else if (named(name, "validate-null-mapping-output"))
   REQUIRE(cam_smmu_map_buffer_validate(&buffer, 0, DMA_BIDIRECTIONAL, &address, &len, region, false, NULL) == -EINVAL);
  else {
   REQUIRE(named(name, "validate-invalid-region"));
   REQUIRE(cam_smmu_map_buffer_validate(&buffer, 0, DMA_BIDIRECTIONAL, &address, &len, CAM_SMMU_REGION_FIRMWARE, false, &info) == -EINVAL);
  }
  REQUIRE(!info && !own_gets && !buffer_puts);
 } else if (reserve) {
  region = strstr(name, "fwuncached") ? CAM_SMMU_REGION_FWUNCACHED : CAM_SMMU_REGION_SECHEAP;
  bool *allocated = region == CAM_SMMU_REGION_SECHEAP ? &cb.is_secheap_allocated : &cb.is_fwuncached_buf_allocated;
  struct region_buf_info *reserved = region == CAM_SMMU_REGION_SECHEAP ? &cb.secheap_buf : &cb.fwuncached_reg_buf;
  if (named(name, "reserve-empty-release-no-put")) {
   REQUIRE(cam_smmu_release_buf_region(region, cb.handle) == -ENOMEM && !buffer_puts && !own_gets);
  } else if (named(name, "reserve-invalid-region")) {
   REQUIRE(cam_smmu_reserve_buf_region(CAM_SMMU_REGION_FIRMWARE, cb.handle, &buffer, &address, &len) == -EINVAL);
   REQUIRE(!own_gets && !buffer_puts);
  } else if (named(name, "reserve-unsupported-region")) {
   cb.secheap_support = false;
   REQUIRE(cam_smmu_reserve_buf_region(region, cb.handle, &buffer, &address, &len) == -EINVAL);
   REQUIRE(!own_gets && !buffer_puts);
  } else if (named(name, "reserve-null-buffer") || named(name, "reserve-error-buffer")) {
   struct dma_buf *bad = named(name, "reserve-null-buffer") ? NULL : ERR_PTR(-EPROBE_DEFER);
   REQUIRE(cam_smmu_reserve_buf_region(region, cb.handle, bad, &address, &len) == (bad ? -EPROBE_DEFER : -EINVAL));
   REQUIRE(!own_gets && !buffer_puts);
   } else if (strstr(name, "combined-short-map-")) {
    reserve_combined_failure(name, region, allocated, reserved, &address, &len);
  } else if (expected_error) {
   REQUIRE(cam_smmu_reserve_buf_region(region, cb.handle, &buffer, &address, &len) == expected_error);
   REQUIRE(!*allocated && buffer_file.references == 1 && own_gets == buffer_puts);
   unsigned puts = buffer_puts;
   REQUIRE(cam_smmu_release_buf_region(region, cb.handle) == -ENOMEM && buffer_puts == puts);
  } else {
   REQUIRE(cam_smmu_reserve_buf_region(region, cb.handle, &buffer, &address, &len) == 0);
   REQUIRE(*allocated && reserved->buf == &buffer && is_live(reserved->attach, KIND_ATTACHMENT));
   REQUIRE(is_live(reserved->table, KIND_TABLE) && is_live(reserved->table->sgl, KIND_SG));
   REQUIRE(buffer_file.references == 2 && own_gets == 1 && !buffer_puts && local_count() == 1 && !exporter_unmaps);
   REQUIRE(len == buffer_bytes && address == (region == CAM_SMMU_REGION_SECHEAP ? cb.secheap_info.iova_start : cb.fwuncached_region.iova_start));
   if (named(name, "reserve-duplicate-rejected")) {
    REQUIRE(cam_smmu_reserve_buf_region(region, cb.handle, &buffer, &address, &len) == -ENOMEM);
    REQUIRE(own_gets == 1 && buffer_file.references == 2 && exporter_maps == 1 && map_calls == 1);
   }
    REQUIRE(reserved->mapped_len == buffer_bytes && reserved->mapped_start == address);
    if (named(name, "reserve-caller-drops-ref-first") || strstr(name, "caller-dropped")) {
     drop_caller_reference(); REQUIRE(buffer_file.references == 1 && !buffer_releases && local_count() == 1);
   }
   if (named(name, "reserve-two-regions-independent-refs")) {
    dma_addr_t other_address = 0; size_t other_len = buffer_bytes;
    REQUIRE(cam_smmu_reserve_buf_region(CAM_SMMU_REGION_FWUNCACHED, cb.handle, &buffer, &other_address, &other_len) == 0);
    REQUIRE(buffer_file.references == 3 && own_gets == 2 && local_count() == 2 && live_exporter_maps == 2);
    REQUIRE(cam_smmu_release_buf_region(region, cb.handle) == 0);
    REQUIRE(buffer_file.references == 2 && cb.is_fwuncached_buf_allocated && local_count() == 1 && live_exporter_maps == 1);
    REQUIRE(cam_smmu_release_buf_region(CAM_SMMU_REGION_FWUNCACHED, cb.handle) == 0);
   } else {
     if (failed_teardown_case(name)) {
      unsigned refs = buffer_file.references;
      unsigned repetitions = strstr(name, "repeated") ? 3 : 1;
      teardown_fault(name);
      for (unsigned attempt = 0; attempt < repetitions; attempt++) {
       REQUIRE(cam_smmu_release_buf_region(region, cb.handle) == -EIO);
       REQUIRE(*allocated && local_count() == 1 && live_exporter_maps == 1 && buffer_file.references == refs && !smmu_puts());
       REQUIRE(is_live(reserved->table, KIND_TABLE) && is_live(reserved->attach, KIND_ATTACHMENT));
       REQUIRE(reserved->mapped_len == local_bytes(reserved->table) && reserved->mapped_len);
      }
      size_t removed = strstr(name, "partial") ? 4096 : 0;
       REQUIRE(reserved->mapped_len == buffer_bytes - removed && last_unmap_size == buffer_bytes);
       REQUIRE(local_address(reserved->table) == address + removed && reserved->mapped_start == address + removed);
      if (removed) {
       clear_teardown_fault(); short_unmap = true;
       REQUIRE(cam_smmu_release_buf_region(region, cb.handle) == -EIO);
       REQUIRE(last_unmap_address == address + removed && last_unmap_size == buffer_bytes - removed);
       REQUIRE(reserved->mapped_len == buffer_bytes - removed && buffer_file.references == refs);
      }
      clear_teardown_fault();
    }
    REQUIRE(cam_smmu_release_buf_region(region, cb.handle) == 0);
   }
   unsigned puts = buffer_puts;
   REQUIRE(cam_smmu_release_buf_region(region, cb.handle) == -ENOMEM && buffer_puts == puts);
   REQUIRE(!*allocated && own_gets == (named(name, "reserve-two-regions-independent-refs") ? 2U : 1U));
  }
 } else if (named(name, "io-and-shared-independent-lifetimes")) {
  struct cam_dma_buff_info *io_info = map_success(CAM_SMMU_REGION_IO, DMA_TO_DEVICE, false, false, false);
  struct cam_dma_buff_info *shared_info = map_success(CAM_SMMU_REGION_SHARED, DMA_BIDIRECTIONAL, false, false, true);
  REQUIRE(live_exporter_maps == 2 && local_count() == 1 && buffer_file.references == 1 + own_gets - buffer_puts);
  REQUIRE(cam_smmu_unmap_buf_and_remove_from_list(io_info, 0) == 0);
  REQUIRE(!cb.io_mapping_size && cb.shared_mapping_size == buffer_bytes && local_count() == 1 && live_exporter_maps == 1);
  REQUIRE(is_live(shared_info->table, KIND_TABLE) && buffer_file.references >= 1);
  REQUIRE(cam_smmu_unmap_buf_and_remove_from_list(shared_info, 0) == 0);
 } else if (strstr(name, "combined-short-map-")) {
  shared_combined_failure(name, &address, &len, &info);
 } else if (expected_error) {
  if (named(name, "shared-padded-short-iommu-map")) len = buffer_bytes + 4096;
  size_t requested = len;
  REQUIRE(cam_smmu_map_buffer_validate(&buffer, 0, DMA_BIDIRECTIONAL, &address, &len, region, false, &info) == expected_error);
  REQUIRE(!info && buffer_file.references == 1 && own_gets == buffer_puts);
  if (fail_allocation == KIND_INFO) {
   REQUIRE(!total_allocations && !exporter_attaches && !exporter_maps && !pool_allocs && !map_calls);
   REQUIRE(!own_gets && !buffer_puts);
  }
  if (inject_map_result) {
   REQUIRE(map_calls == 1 && unmap_calls == (injected_map_result > 0 ? 1U : 0U));
   if (injected_map_result > 0) REQUIRE(last_unmap_size == (size_t)injected_map_result);
   if (!io) REQUIRE(pool_frees == 1 && last_pool_free_size == requested && last_pool_alloc_size == requested);
  }
 } else {
  REQUIRE(io || !strncmp(name, "shared-", 7));
  bool dis_delayed = named(name, "io-no-delayed-unmap"), internal = named(name, "io-internal-skip-cpu-sync");
   bool kernel = strstr(name, "-kernel-") != NULL;
   bool use_public_api = strstr(name, "-user-") != NULL || kernel;
  enum dma_data_direction direction = named(name, "io-to-device") ? DMA_TO_DEVICE
   : named(name, "io-from-device") ? DMA_FROM_DEVICE : DMA_BIDIRECTIONAL;
  if (named(name, "shared-map-profile")) iommu_cb_set.map_profile_enable = true;
  info = map_success(region, direction, dis_delayed, internal, kernel);
  if (strstr(name, "caller-dropped")) {
   drop_caller_reference(); REQUIRE(buffer_file.references == 1 && !buffer_releases);
  }
  unsigned references_before = buffer_file.references;
  if (named(name, "shared-user-reuse-refcount-unmap-retry")) {
   struct timespec64 *ts = NULL; dma_addr_t reused_address = 0; size_t reused_len = 0;
   REQUIRE(cam_smmu_user_reuse_fd_in_list(0, 11, &buffer, &reused_address, &reused_len, &ts) == CAM_SMMU_BUFF_EXIST);
   REQUIRE(info->ref_count == 2 && reused_address == info->paddr && reused_len == info->len && ts == &info->ts);
   REQUIRE(remove_mapping(info, kernel, true) == 0 && info->ref_count == 1);
   REQUIRE(!unmap_calls && !pool_frees && !exporter_unmaps && !smmu_puts() && buffer_file.references == references_before);
  }
  size_t removed = 0;
  if (failed_teardown_case(name)) {
   unsigned repetitions = strstr(name, "repeated") ? 3 : 1;
   teardown_fault(name);
   for (unsigned attempt = 0; attempt < repetitions; attempt++) {
    REQUIRE(remove_mapping(info, kernel, use_public_api) == -EIO);
    REQUIRE(is_live(info, KIND_INFO) && is_live(info->table, KIND_TABLE) && is_live(info->attach, KIND_ATTACHMENT));
    REQUIRE(local_count() == 1 && live_exporter_maps == 1 && pool.allocated && cb.shared_mapping_size == buffer_bytes);
    REQUIRE(buffer_file.references == references_before && !smmu_puts() && info->ref_count == 1);
    REQUIRE(info->mapped_len == local_bytes(info->table) && info->mapped_len);
   }
   removed = strstr(name, "partial") ? 4096 : 0;
   REQUIRE(info->mapped_len == buffer_bytes - removed && local_address(info->table) == info->paddr + removed);
   REQUIRE(info->mapped_start == info->paddr + removed);
   if (removed) {
    clear_teardown_fault(); short_unmap = true;
    REQUIRE(remove_mapping(info, kernel, use_public_api) == -EIO);
    REQUIRE(last_unmap_address == info->paddr + removed && last_unmap_size == buffer_bytes - removed);
    REQUIRE(info->mapped_len == buffer_bytes - removed && buffer_file.references == references_before && info->ref_count == 1);
    REQUIRE(info->mapped_start == info->paddr + removed);
   }
   clear_teardown_fault();
  }
  if (strstr(name, "iova-free-error")) {
   if (use_public_api) invalidate_handle_after_unmap = true;
   else cb.handle = HANDLE_INIT;
   REQUIRE(remove_mapping(info, kernel, use_public_api) == -EINVAL);
   REQUIRE(is_live(info, KIND_INFO) && !info->mapped_len && !local_count() && pool.allocated);
   REQUIRE(live_exporter_maps == 1 && !exporter_unmaps && !smmu_puts() && buffer_file.references == references_before);
   REQUIRE(info->ref_count == 1 && !pool_frees && cb.shared_mapping_size == buffer_bytes);
   invalidate_handle_after_unmap = false; cb.handle = 7;
  }
  REQUIRE(remove_mapping(info, kernel, use_public_api) == 0);
  REQUIRE(exporter_unmaps == 1 && exporter_detaches == 1 && own_gets == smmu_puts());
  REQUIRE(buffer_file.references == (caller_reference_active ? 1U : 0U));
  if (internal) REQUIRE(!map_calls && !unmap_calls && (exporter_unmap_attrs & DMA_ATTR_SKIP_CPU_SYNC));
  else REQUIRE(!(exporter_unmap_attrs & DMA_ATTR_SKIP_CPU_SYNC));
  if (io && !exporter.pin) REQUIRE(!!(exporter_map_attrs & DMA_ATTR_DELAYED_UNMAP) == !dis_delayed);
  if (exporter.pin) REQUIRE(pins == 1 && unpins == 1 && !live_pins);
  if (!io) {
   REQUIRE(last_pool_alloc_size == buffer_bytes && last_pool_free_size == buffer_bytes && last_unmap_size == buffer_bytes - removed);
   REQUIRE(last_unmap_address == pool.address + removed);
  }
  if (named(name, "shared-map-profile")) REQUIRE(profile_events == 2);
  if (use_public_api) {
   unsigned puts_before = buffer_puts;
   int repeated = kernel ? cam_smmu_unmap_kernel_iova(7, &buffer, region) : cam_smmu_unmap_user_iova(7, 11, &buffer, region);
   REQUIRE(repeated == -EINVAL && buffer_puts == puts_before);
  }
  if (named(name, "shared-repeat-maps-clean")) {
   info = map_success(region, direction, false, false, false);
   REQUIRE(cam_smmu_unmap_buf_and_remove_from_list(info, 0) == 0 && exporter_unmaps == 2);
   REQUIRE(pool_allocs == 2 && pool_frees == 2 && map_calls == 2 && unmap_calls == 2);
  }
 }

 if (inject_map_result && reserve && expected_error) {
  REQUIRE(map_calls == 1 && unmap_calls == (injected_map_result > 0 ? 1U : 0U));
  if (injected_map_result > 0) REQUIRE(last_unmap_size == (size_t)injected_map_result);
  REQUIRE(!pool_allocs && !pool_frees);
 }
 resources_empty(); REQUIRE(!warnings);
 if (caller_reference_active) { REQUIRE(buffer_file.references == 1); drop_caller_reference(); }
 REQUIRE(buffer_file.references == 0 && buffer_releases == 1 && buffer_puts == own_gets + 1);
 puts("ok"); return 0;
}
'''


COMMON_FAILURES = (
    "attach-errno", "attach-defer", "attachment-alloc-failure", "private-alloc-failure",
    "exporter-errno", "exporter-defer", "exporter-null", "exporter-table-alloc-failure",
    "exporter-sg-alloc-failure", "fence-wait-interrupt",
)
IOMMU_FAILURES = (
    "negative-iommu-errno", "negative-iommu-defer", "zero-iommu-map", "short-iommu-map", "missing-domain",
)
TEST_CASES = (
    "io-normal", "io-to-device", "io-from-device", "io-no-delayed-unmap", "io-internal-skip-cpu-sync",
    "io-cached-exporter", "io-dynamic-exporter", "io-map-info-alloc-failure", "io-zero-dma-address",
    "shared-normal", "shared-cached-exporter", "shared-dynamic-exporter", "shared-cache-protection",
    "shared-map-profile", "shared-kernel-list-lifecycle", "shared-map-info-alloc-failure",
    "shared-iova-alloc-failure", "shared-zero-reserved-size", "shared-padded-short-iommu-map",
    "shared-short-unmap-keeps-ownership", "shared-repeat-maps-clean", "io-and-shared-independent-lifetimes",
    "validate-null-buffer", "validate-error-buffer", "validate-null-mapping-output", "validate-invalid-region",
    "reserve-secheap-normal", "reserve-fwuncached-normal", "reserve-cached-exporter", "reserve-dynamic-exporter",
    "reserve-cache-protection", "reserve-caller-drops-ref-first", "reserve-duplicate-rejected",
    "reserve-empty-release-no-put", "reserve-two-regions-independent-refs", "reserve-short-unmap-keeps-ownership",
    "reserve-invalid-region", "reserve-unsupported-region", "reserve-null-buffer", "reserve-error-buffer",
    "core-map-reservation-guard", "core-unmap-reservation-guard", "core-locked-entrypoints",
    "core-cached-direction-guard", "core-dynamic-pin-error",
    "io-cached-exporter-map-info-alloc-failure", "shared-cached-exporter-map-info-alloc-failure",
    "shared-dynamic-exporter-map-info-alloc-failure", "io-dynamic-exporter-defer",
    "shared-dynamic-exporter-defer", "reserve-dynamic-exporter-defer",
    "reserve-cached-exporter-short-iommu-map", "reserve-dynamic-exporter-short-iommu-map",
    "shared-dynamic-exporter-negative-iommu-defer",
    "io-caller-dropped-normal", "shared-caller-dropped-normal",
    "shared-partial-unmap-keeps-ownership", "shared-cached-exporter-partial-unmap-keeps-ownership",
    "shared-dynamic-exporter-partial-unmap-keeps-ownership", "shared-caller-dropped-partial-unmap-keeps-ownership",
    "shared-caller-dropped-repeated-unmap-failure", "shared-overreported-unmap-keeps-ownership",
    "shared-negative-token-unmap-keeps-ownership", "shared-iova-free-error",
    "shared-user-short-unmap-retry", "shared-user-partial-unmap-retry",
    "shared-user-reuse-refcount-unmap-retry", "shared-user-iova-free-error",
    "shared-kernel-partial-unmap-retry", "shared-kernel-iova-free-error",
    "reserve-partial-unmap-keeps-ownership", "reserve-cached-exporter-partial-unmap-keeps-ownership",
    "reserve-dynamic-exporter-partial-unmap-keeps-ownership", "reserve-fwuncached-partial-unmap-keeps-ownership",
    "reserve-caller-dropped-partial-unmap-keeps-ownership", "reserve-caller-dropped-repeated-unmap-failure",
    "reserve-overreported-unmap-keeps-ownership", "reserve-negative-token-unmap-keeps-ownership",
) + tuple(prefix + "-" + kind for prefix in ("io", "shared", "reserve") for kind in COMMON_FAILURES) + tuple(
    prefix + "-" + kind for prefix in ("shared", "reserve") for kind in IOMMU_FAILURES
) + tuple(
    prefix + "-combined-short-map-" + fault + "-unmap"
    for prefix in ("reserve", "reserve-fwuncached", "reserve-cached-exporter", "reserve-dynamic-exporter", "reserve-caller-dropped")
    for fault in ("no-progress", "partial")
) + tuple(
    prefix + "-combined-short-map-" + fault + "-unmap"
    for prefix in ("shared", "shared-cached-exporter", "shared-dynamic-exporter", "shared-caller-dropped",
                   "shared-user", "shared-kernel", "shared-iova-free-error")
    for fault in ("no-progress", "partial")
)


class CameraDmaMappingTests(NativeTest, unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.files = {
            "camera": CAMERA / "drivers/cam_smmu/cam_smmu_api.c",
            "camera_header": CAMERA / "drivers/cam_smmu/cam_smmu_api.h",
            "common": CAMERA / "drivers/cam_utils/cam_common_util.h",
            "core": KERNEL / "drivers/dma-buf/dma-buf.c",
            "core_header": KERNEL / "include/linux/dma-buf.h",
            "direction": KERNEL / "include/linux/dma-direction.h",
            "dma_mapping": KERNEL / "include/linux/dma-mapping.h",
            "qcom_dma_mapping": KERNEL / "include/linux/qcom-dma-mapping.h",
            "gfp": KERNEL / "include/linux/gfp_types.h",
            "iommu": KERNEL / "include/linux/iommu.h",
            "native_test_support": Path(__file__).with_name("qseecom_test_support.py"),
            "test": Path(__file__).resolve(),
        }
        captured = {name: path.read_bytes() for name, path in cls.files.items()}
        text = {name: raw.decode() for name, raw in captured.items()}
        cls.source_hashes = {str(cls.files[name]): hashlib.sha256(raw).hexdigest() for name, raw in captured.items()}
        provenance = PROVENANCE[cls.__name__] = {
            "source_sha256": cls.source_hashes,
            "production_function_sha256": {},
            "production_declaration_sha256": {},
            "production_functions_compiled": [],
            "production_function_bodies_rewritten": False,
            "core_reservation_guards_retained": True,
            "allocation_attachment_sg_iova_and_reference_contracts_tracked": True,
            "missing_domain_is_not_converted_to_errno_by_boundary": True,
            "reserve_combined_failure_cases": [case for case in TEST_CASES if case.startswith("reserve-") and "combined-short-map-" in case],
            "shared_combined_failure_cases": [case for case in TEST_CASES if case.startswith("shared-") and "combined-short-map-" in case],
            "retained_reserve_ownership_flag_is_not_readiness": True,
            "failed_shared_owner_is_not_published_as_success": True,
            "map_info_allocation_failure_precedes_attachment_or_pte": True,
            "test_case_count": len(TEST_CASES), "passed_cases": [], "failed_cases": {},
            "sanitizers": ["address", "undefined"], "fresh_process_per_case": True,
            "hardware_executed": False, "physical_dma_mapping_claimed": False, "hfi_readiness_claimed": False,
            "kernel_core_configuration": {
                "CONFIG_DMABUF_MOVE_NOTIFY": 0, "CONFIG_DMABUF_DEBUG": False, "CONFIG_DMA_API_DEBUG": False,
            },
            "direct_fixture_entry_points": [
                "cam_smmu_map_buffer_validate", "cam_smmu_map_buffer_and_add_to_list",
                "cam_smmu_map_kernel_buffer_and_add_to_list", "cam_smmu_unmap_buf_and_remove_from_list",
                "cam_smmu_reserve_buf_region", "cam_smmu_release_buf_region",
                "cam_smmu_unmap_user_iova", "cam_smmu_unmap_kernel_iova", "cam_smmu_user_reuse_fd_in_list",
                "dma_buf_attach", "dma_buf_detach", "dma_buf_map_attachment", "dma_buf_map_attachment_unlocked",
                "dma_buf_unmap_attachment", "dma_buf_unmap_attachment_unlocked", "dma_buf_put",
            ],
            "coverage_limitations": [
                "Host contract tests execute extracted production source, not a built module or a shipped-binary/device runtime",
                "IOMMU map_sg/unmap and gen_pool are logical ownership boundaries; address tokens do not represent physical mappings",
                "Exporter callbacks allocate tracked SG/table storage; no real heap, dma_map_sg, cache coherency or DMA is exercised",
                "Linux DMA-BUF attach/detach/map/unmap/get/put bodies are unchanged; file references, locks, lists and fence waits are modeled",
                "Camera structures and DMA-BUF attachment/ops declarations are production; dma_buf and other kernel primitive layouts are partial host models",
                "Static, cached and dynamic-exporter/static-importer paths are covered with MOVE_NOTIFY=0; not all core branches/concurrency are covered",
                "GFP_KERNEL and IOMMU/attribute macros are copied from the target headers, but no kernel allocator or page table is executed",
                "Short positive map, zero/partial-progress and overreported unmap results are injected boundary faults, not observed Linux/hardware behavior",
                "Unmap progress advances logical remaining extents; no hardware PTE/IOTLB operation is observed",
                "IOVA free failure uses cam_smmu_free_iova's real HANDLE_INIT rejection, not a modeled gen_pool errno; user/kernel cases invalidate the handle at the unmap boundary",
                "Direct mapper tests use a caller-valid CB index and non-NULL address/length outputs; other top-level handle validation is out of scope",
                "Caller-reference-loss tests require a distinct SMMU reference; repeated failed teardown retains it but eventual hardware recovery is not established",
                "Reserve combined short-map plus zero/partial-progress unwind tests require EIO, unpublished outputs and retained ownership until cleanup completes",
                "SHARED combined short-map/unmap faults execute the production retention helper and destructor; the reserved-pool extent and remaining mapped extent are tracked separately",
                "Retained failed SHARED records are inspected on the production user list and cleaned by the real destructor; full CB removal/automatic cleanup initiation is not exercised",
                "Late validation plus failed unwind, overreported combined-unwind results, and every possible paired failure are not covered",
                "A failing ownership guard aborts before final leak checks; sanitizer success is claimed only for passing cases",
                "Firmware-region allocation, scratch, QDSS, stage2/protected buffers, teardown and complete memory-manager queue lifecycles are out of scope",
                "Production-functions-compiled lists retained source bodies, not a claim that every branch or helper was executed",
                "Frozen/pre-change function variants are not used, and core IOMMU production is not changed",
            ],
        }
        chunks = [PRIMITIVES]

        def fragment(key, label, body):
            identity = str(cls.files[key]) + "::" + label
            provenance["production_declaration_sha256"][identity] = hashlib.sha256(body.encode()).hexdigest()
            chunks.append(body)

        def function(key, signature):
            body = production_function(text[key], signature)
            line = text[key][:text[key].index(body[:-1])].count("\n") + 1
            identity = str(cls.files[key]) + "::" + signature
            provenance["production_function_sha256"][identity] = hashlib.sha256(body.encode()).hexdigest()
            provenance["production_functions_compiled"].append({
                "path": str(cls.files[key]), "signature": signature, "line": line,
            })
            chunks.append(f"\n#line {line} " + json.dumps(str(cls.files[key]), ensure_ascii=False) + "\n" + body)

        for key, prefix in (
            ("direction", "enum dma_data_direction {"), ("core_header", "struct dma_buf_ops {"),
            ("core_header", "struct dma_buf_attach_ops {"), ("core_header", "struct dma_buf_attachment {"),
        ):
            fragment(key, prefix, declaration(text[key], prefix))
        chunks.append(BUFFER_MODEL)
        for name in (
            "___GFP_IO", "___GFP_FS", "___GFP_DIRECT_RECLAIM", "___GFP_KSWAPD_RECLAIM",
            "__GFP_IO", "__GFP_FS", "__GFP_DIRECT_RECLAIM", "__GFP_KSWAPD_RECLAIM", "__GFP_RECLAIM", "GFP_KERNEL",
        ):
            fragment("gfp", name, macro(text["gfp"], name))
        for key, names in (
            ("iommu", ("IOMMU_READ", "IOMMU_WRITE", "IOMMU_CACHE")),
            ("dma_mapping", ("DMA_ATTR_SKIP_CPU_SYNC",)), ("qcom_dma_mapping", ("DMA_ATTR_DELAYED_UNMAP",)),
            ("camera", ("BYTE_SIZE", "COOKIE_NUM_BYTE", "COOKIE_SIZE", "COOKIE_MASK", "GET_SMMU_TABLE_IDX",
                        "HANDLE_INIT", "CAM_SMMU_CB_MAX", "CAM_SMMU_SHARED_HDL_MAX", "CAM_SMMU_MONITOR_MAX_ENTRIES")),
            ("common", ("CAM_GET_TIMESTAMP", "CAM_GET_TIMESTAMP_DIFF_IN_MICRO")),
        ):
            for name in names:
                fragment(key, name, macro(text[key], name))
        for key, prefix in (
            ("camera_header", "enum cam_smmu_ops_param {"), ("camera_header", "enum cam_smmu_region_id {"),
            ("camera", "enum cam_smmu_buf_state {"),
            ("camera_header", "struct cam_smmu_region_info {"), ("camera", "enum cam_io_coherency_mode {"),
            ("camera", "struct scratch_mapping {"), ("camera", "struct region_buf_info {"),
            ("camera", "struct cam_smmu_monitor {"), ("camera", "struct cam_context_bank_info {"),
            ("camera", "struct cam_iommu_cb_set {"), ("camera", "struct cam_dma_buff_info {"),
        ):
            fragment(key, prefix, declaration(text[key], prefix))
        chunks.append('\n#line 1 "camera_dma_mapping_host_boundaries.c"\n' + BOUNDARIES)
        for signature in (
            "static inline void get_dma_buf(", "static inline bool dma_buf_is_dynamic(",
            "static inline bool\ndma_buf_attachment_is_dynamic(",
        ):
            function("core_header", signature)
        for signature in (
            "static void mangle_sg_table(", "static struct sg_table * __map_dma_buf(", "static void __unmap_dma_buf(",
            "void dma_buf_unpin(", "void dma_buf_detach(", "struct dma_buf_attachment *\ndma_buf_dynamic_attach(",
            "struct dma_buf_attachment *dma_buf_attach(", "struct sg_table *dma_buf_map_attachment(",
            "struct sg_table *\ndma_buf_map_attachment_unlocked(", "void dma_buf_unmap_attachment(",
            "void dma_buf_unmap_attachment_unlocked(", "void dma_buf_put(",
        ):
            function("core", signature)
        for signature in (
            "static int cam_smmu_alloc_iova(", "static int cam_smmu_free_iova(",
            "int cam_smmu_reserve_buf_region(", "int cam_smmu_release_buf_region(",
            "static void cam_smmu_retain_failed_shared_mapping(",
            "static int cam_smmu_map_buffer_validate(", "static int cam_smmu_map_buffer_and_add_to_list(",
            "static int cam_smmu_map_kernel_buffer_and_add_to_list(", "static int cam_smmu_unmap_buf_and_remove_from_list(",
            "static struct cam_dma_buff_info *cam_smmu_find_mapping_by_ion_index(",
            "static struct cam_dma_buff_info *cam_smmu_find_mapping_by_dma_buf(",
            "static enum cam_smmu_buf_state cam_smmu_user_reuse_fd_in_list(",
            "static int cam_smmu_unmap_validate_params(", "int cam_smmu_unmap_user_iova(", "int cam_smmu_unmap_kernel_iova(",
        ):
            function("camera", signature)
        source = "\n".join(chunks) + '\n#line 1 "camera_dma_mapping_host_cases.c"\n' + CASES
        provenance["compiled_fixture_sha256"] = hashlib.sha256(source.encode()).hexdigest()
        provenance["hostcc"] = os.environ.get("HOSTCC", "cc")
        cls.compile(source, "camera-dma-mapping-", extra_flags=(
            "-fno-pie", "-no-pie", "-fno-sanitize-recover=all",
            "-Werror=incompatible-pointer-types", "-Werror=implicit-function-declaration",
        ))
        provenance["compiled_host_binary_sha256"] = hashlib.sha256(cls.binary.read_bytes()).hexdigest()
        cls.assert_source_snapshot("compilation")

    @classmethod
    def assert_source_snapshot(cls, phase):
        current = {str(path): hashlib.sha256(path.read_bytes()).hexdigest() for path in cls.files.values()}
        provenance = PROVENANCE[cls.__name__]
        provenance["source_sha256_after_" + phase] = current
        drift = {path: {"fixture": digest, "current": current[path]}
                 for path, digest in cls.source_hashes.items() if current[path] != digest}
        provenance["fixture_source_compatible"] = not drift
        if drift:
            provenance["source_incompatibility"] = drift
            raise AssertionError("DMA fixture/source changed during " + phase + ": " + json.dumps(drift, ensure_ascii=False))

    @classmethod
    def tearDownClass(cls):
        cls.assert_source_snapshot("execution")

    def check(self, case):
        provenance = PROVENANCE[type(self).__name__]
        env = dict(os.environ, ASAN_OPTIONS="detect_leaks=1:abort_on_error=1", UBSAN_OPTIONS="halt_on_error=1:print_stacktrace=1")
        try:
            result = subprocess.run([str(self.binary), case], capture_output=True, text=True, timeout=10, env=env)
            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertEqual(result.stdout.strip(), "ok")
        except (AssertionError, subprocess.TimeoutExpired) as error:
            provenance["failed_cases"][case] = str(error)
            raise
        provenance["passed_cases"].append(case)


for case in TEST_CASES:
    setattr(CameraDmaMappingTests, "test_" + case.replace("-", "_"), lambda self, c=case: self.check(c))


if __name__ == "__main__":
    program = unittest.main(verbosity=2, exit=False)
    PROVENANCE["standalone_result"] = {
        "successful": program.result.wasSuccessful(), "tests_run": program.result.testsRun,
        "failures": len(program.result.failures), "errors": len(program.result.errors),
    }
    print("PROVENANCE=" + json.dumps(PROVENANCE, ensure_ascii=False, sort_keys=True))
    raise SystemExit(0 if program.result.wasSuccessful() else 1)
