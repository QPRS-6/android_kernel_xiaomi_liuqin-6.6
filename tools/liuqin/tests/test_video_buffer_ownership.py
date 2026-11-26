#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-only
"""Fresh v65 HOST-ONLY video buffer ownership tests against exact source bodies.

Execute VIDC acquisition/map/put and internal allocation/destruction, the real
VB2 DMABUF preparation/release and VIDC import callbacks, VIDC memory/pool
helpers, and Linux DMA-BUF get/put/attachment/map wrappers. Function bodies are
extracted unchanged. File tables/refcounts, allocation, exporter callbacks,
reservation locks, heap lookup and SG addresses are tracked host boundaries.
The addresses are not physical DMA; this neither opens a video device nor
establishes firmware, fence, codec, kernel-module or hardware readiness.

The old 77-test video suite is not imported or run. Every new case runs in a
fresh ASan/UBSan process with all compiler warnings treated as errors. Source
drift invalidates the fixture rather than silently switching its source.
"""

import hashlib
import json
import os
from pathlib import Path
import re
import shlex
import subprocess
import tempfile
import unittest


KERNEL = Path(__file__).resolve().parents[3]
VIDEO = KERNEL.parent / "android_kernel_xiaomi_sm8450-modules-6.6/qcom/opensource/video-driver"
VIDC = VIDEO / "driver/vidc"
PROVENANCE = {}


def production_function(text, signature):
    """Extract a definition without modifying even its preprocessor branches."""
    start = 0
    while True:
        start = text.index(signature, start)
        body = text.index("{", start)
        semicolon = text.find(";", start, body)
        if semicolon >= 0:
            start = semicolon + 1
            continue
        depth, end = 1, body + 1
        while depth:
            depth += (text[end] == "{") - (text[end] == "}")
            end += 1
        return text[start:end] + "\n"


def declaration(text, prefix):
    start = text.index(prefix)
    body = text.index("{", start)
    depth, end = 1, body + 1
    while depth:
        depth += (text[end] == "{") - (text[end] == "}")
        end += 1
    return text[start:text.index(";", end) + 1] + "\n"


def macro(text, name, last=False):
    lines = text.splitlines(keepends=True)
    pattern = re.compile(r"^#define\s+" + re.escape(name) + r"(?:\(|\s)")
    positions = [i for i, line in enumerate(lines) if pattern.match(line)]
    if not positions:
        raise AssertionError("Missing exact production macro: " + name)
    start = positions[-1 if last else 0]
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
#include <fcntl.h>
#include <sys/types.h>
typedef uint8_t u8;
typedef uint32_t u32;
typedef uint64_t u64;
typedef int64_t s64;
typedef unsigned int gfp_t;
#define __iomem
#define __force
#define ANDROID_KABI_RESERVE(n) uint64_t host_kabi_reserved_##n
#define CONFIG_DMABUF_MOVE_NOTIFY 0
#define IS_ENABLED(x) (x)
#define KERNEL_VERSION(a,b,c) (((a)<<16) + ((b)<<8) + (c))
#define LINUX_VERSION_CODE KERNEL_VERSION(6,6,144)
#define U32_MAX UINT32_MAX
#define EPROBE_DEFER 517
#define ERR_PTR(e) ((void *)(intptr_t)(e))
#define PTR_ERR(p) ((long)(intptr_t)(p))
#define IS_ERR(p) ((uintptr_t)(p) >= (uintptr_t)-4095)
#define IS_ERR_OR_NULL(p) (!(p) || IS_ERR(p))
#define BIT(n) (1U << (n))
#define ARRAY_SIZE(a) (sizeof(a) / sizeof((a)[0]))
#define container_of(p,t,m) ((t *)((char *)(p) - offsetof(t,m)))
#define list_first_entry(h,t,m) container_of((h)->next, t, m)
#define ALIGN(v,a) (((v) + (a) - 1) & ~((a) - 1))
#define SZ_4K 4096U
#define __PAGE_ALIGN(n) ALIGN((n), (size_t)SZ_4K)
#define check_add_overflow(a,b,p) __builtin_add_overflow(a,b,p)
#define sg_dma_address(sg) ((sg)->dma_address)
#define sg_dma_len(sg) ((sg)->dma_length)
#define for_each_sg(head,s,n,i) \
 for ((s) = (head), (i) = 0; (unsigned)(i) < (n); (i)++, (s) = (s)->next)
#define MAX_SCHEDULE_TIMEOUT LONG_MAX
#define DMA_RESV_USAGE_KERNEL 0
#define VMID_CP_BITSTREAM 9
#define PERM_READ 4
#define PERM_WRITE 2
#define VIDC_ERR 1
#define VIDC_HIGH 2
#define V4L2_BUF_TYPE_VIDEO_CAPTURE_MPLANE 9
#define V4L2_BUF_TYPE_VIDEO_OUTPUT_MPLANE 10
#define V4L2_BUF_TYPE_META_CAPTURE 13
#define V4L2_BUF_TYPE_META_OUTPUT 14
static unsigned warnings, diagnostics;
static void host_require(bool ok, const char *condition, const char *file, int line)
{
 if (ok) return;
 fprintf(stderr, "HOST OWNERSHIP CONTRACT FAILED: %s at %s:%d\n", condition, file, line);
 abort();
}
#define REQUIRE(x) host_require(!!(x), #x, __FILE__, __LINE__)
#define WARN_ON(x) ((x) ? (warnings++, true) : false)
#define WARN_ON_ONCE(x) WARN_ON(x)
#define BUG_ON(x) REQUIRE(!(x))
static void host_log(const char *format, ...) { REQUIRE(format); diagnostics++; }
#define d_vpr_e(...) host_log(__VA_ARGS__)
#define d_vpr_h(...) host_log(__VA_ARGS__)
#define d_vpr_l(...) host_log(__VA_ARGS__)
#define i_vpr_e(inst, ...) ((void)(inst), host_log(__VA_ARGS__))
#define i_vpr_h(inst, ...) ((void)(inst), host_log(__VA_ARGS__))
#define i_vpr_l(inst, ...) ((void)(inst), host_log(__VA_ARGS__))
#define dprintk(q, level, ...) ((void)(q), (void)(level), host_log(__VA_ARGS__))
#define trace_msm_vidc_dma_buffer(...) ((void)0)
#define trace_android_vh_dma_heap_buffer_alloc_start(...) ((void)0)
#define trace_android_vh_dma_heap_buffer_alloc_lat_start(p) ((void)(p))
#define trace_android_vh_dma_heap_buffer_alloc_end(...) ((void)0)
#define trace_android_vh_dma_heap_buffer_alloc_lat_end(stime, len, buffer) ((void)(stime), (void)(len), (void)(buffer))
struct list_head { struct list_head *next, *prev; };
struct mutex { bool held; };
struct ww_mutex { struct mutex base; };
struct dma_resv { struct ww_mutex lock; unsigned locks, unlocks; };
struct device { unsigned identity; };
struct dma_buf;
struct dma_buf_attachment;
struct vm_area_struct;
struct iosys_map;
struct file { unsigned references; struct dma_buf *private_data; bool dma_file; };
struct scatterlist { u64 dma_address; unsigned dma_length; struct scatterlist *next; };
struct sg_table { struct scatterlist *sgl; unsigned nents, orig_nents; };
struct media_request;
struct media_request_object { unsigned unused; };
struct mem_buf_lend_kernel_arg { unsigned nr_acl_entries; int *vmids, *perms; };
static void INIT_LIST_HEAD(struct list_head *h) { h->next = h->prev = h; }
static bool list_empty(const struct list_head *h) { return h->next == h; }
static void list_add(struct list_head *n, struct list_head *h)
{
 REQUIRE(h->next->prev == h && h->prev->next == h && n != h);
 n->next = h->next; n->prev = h; h->next->prev = n; h->next = n;
}
static void list_add_tail(struct list_head *n, struct list_head *h)
{
 REQUIRE(h->next->prev == h && h->prev->next == h && n != h);
 n->next = h; n->prev = h->prev; h->prev->next = n; h->prev = n;
}
static void list_del(struct list_head *n)
{
 REQUIRE(n->next && n->prev && n->next->prev == n && n->prev->next == n);
 n->next->prev = n->prev; n->prev->next = n->next;
 n->next = n->prev = NULL;
}
static void list_del_init(struct list_head *n) { list_del(n); INIT_LIST_HEAD(n); }
#define list_for_each_entry(pos,head,member) \
 for (struct list_head *host_node = (head)->next; \
      host_node != (head) && ((pos) = container_of(host_node, __typeof__(*(pos)), member), true); \
      host_node = host_node->next)
#define list_for_each_entry_safe(pos,tmp,head,member) \
 for (struct list_head *host_node = (head)->next, *host_next = host_node->next; \
      host_node != (head) && ((pos) = container_of(host_node, __typeof__(*(pos)), member), \
       (tmp) = host_next == (head) ? NULL : container_of(host_next, __typeof__(*(tmp)), member), \
       (void)(tmp), true); \
      host_node = host_next, host_next = host_node->next)
static void mutex_lock(struct mutex *m) { REQUIRE(!m->held); m->held = true; }
static void mutex_unlock(struct mutex *m) { REQUIRE(m->held); m->held = false; }
static int dma_resv_lock(struct dma_resv *r, void *ctx)
{ REQUIRE(!ctx); mutex_lock(&r->lock.base); r->locks++; return 0; }
static void dma_resv_unlock(struct dma_resv *r) { r->unlocks++; mutex_unlock(&r->lock.base); }
static void dma_resv_assert_held(struct dma_resv *r) { REQUIRE(r->lock.base.held); }
static void might_sleep(void) { }
static void might_lock(struct mutex *m) { REQUIRE(m); }
static int dma_resv_usage_rw(bool write) { return write ? 2 : 1; }
static long dma_resv_wait_timeout(struct dma_resv *r, int usage, bool interruptible, long timeout)
{ REQUIRE(r && usage >= 0 && interruptible && timeout == MAX_SCHEDULE_TIMEOUT); return 1; }
'''


MODELS = r'''
/* Partial host primitive layouts, not kernel ABI declarations. */
struct dma_buf {
 const struct dma_buf_ops *ops;
 struct file *file;
 struct dma_resv *resv;
 size_t size;
 struct list_head attachments;
 unsigned vmapping_counter;
 struct iosys_map vmap_ptr;
 void *priv;
};
struct vb2_queue {
 struct device *dev, *alloc_devs[VB2_MAX_PLANES];
 const struct vb2_mem_ops *mem_ops;
 const struct vb2_ops *ops;
 const struct vb2_buf_ops *buf_ops;
 void *drv_priv;
};
struct msm_vidc_dt { struct list_head context_banks; bool sys_cache_present; };
struct context_bank_info {
 struct list_head list;
 const char *name;
 struct device *dev;
 struct { u32 start, size; } addr_range;
};
struct host_platform_ops {
 u32 (*buffer_region)(struct msm_vidc_inst *, enum msm_vidc_buffer_type, const char *);
};
struct msm_vidc_core {
 struct msm_vidc_dt *dt;
 bool is_non_coherent;
 const struct host_platform_ops *platform_ops;
};
struct msm_vidc_inst {
 struct msm_vidc_core *core;
 enum msm_vidc_domain_type domain;
 struct msm_memory_pool pool[MSM_MEM_POOL_MAX];
 struct msm_vidc_buffers_info buffers;
 struct msm_vidc_mappings_info mappings;
 struct msm_vidc_allocations_info allocations;
 struct list_head dmabuf_tracker;
 unsigned host_identity;
};
struct dma_heap;
struct host_heap_ops { struct dma_buf *(*allocate)(struct dma_heap *, size_t, u32, u64); };
struct dma_heap { const char *name; const struct host_heap_ops *ops; unsigned refs; bool secure; };
void dma_buf_put(struct dma_buf *);
void dma_buf_detach(struct dma_buf *, struct dma_buf_attachment *);
int msm_vidc_memory_free(struct msm_vidc_core *, struct msm_vidc_alloc *);
int msm_vidc_memory_unmap(struct msm_vidc_core *, struct msm_vidc_map *);
void *msm_memory_alloc(struct msm_vidc_inst *, enum msm_memory_pool_type);
void msm_memory_free(struct msm_vidc_inst *, void *);
int msm_vidc_vmem_alloc(unsigned long, void **, const char *);
void msm_vidc_vmem_free(void **);
'''


BOUNDARIES = r'''
enum host_kind { HOST_NONE, HOST_POOL, HOST_IMPORT, HOST_ATTACHMENT, HOST_EXPORTER, HOST_TABLE, HOST_SG, HOST_RAM };
struct host_allocation { void *p; size_t bytes; enum host_kind kind; struct msm_vidc_inst *owner; };
struct host_exporter_state { struct sg_table *table; unsigned pins; };
struct host_buffer {
 struct dma_buf dma;
 struct file file;
 struct dma_resv resv;
 unsigned identity, releases, gets, puts, maps, unmaps, attaches, detaches, pins, unpins, cpu;
 bool secure, known;
};
static struct host_allocation host_allocations[512];
static struct host_buffer host_buffers[64];
static struct file *fd_table[128];
static unsigned host_buffer_count, live_allocations, allocations_made, allocations_freed, fd_lookups;
static struct msm_vidc_inst *active_inst;
static int fail_pool = -1;
static enum host_kind fail_kind;
static int attach_error, exporter_map_error, lend_error, heap_error;
static bool no_heap, null_heap_buffer, empty_sg, invalid_iova;
static int begin_error, vmap_error, end_error;
static bool io_vmap;
static unsigned internal_create_stage, maps_during_create, premature_publications;
static struct msm_vidc_inst *create_inst;
static enum msm_vidc_buffer_type create_type;
static struct msm_vidc_dt dt;
static struct context_bank_info cbs[5];
static struct device devices[5];
static struct msm_vidc_core core;
static struct vb2_plane submitted[VB2_MAX_PLANES];
static const struct vb2_ops vb_ops;
static struct host_buffer *host_buffer(struct dma_buf *b)
{
 for (unsigned i = 0; i < host_buffer_count; i++) if (&host_buffers[i].dma == b) return &host_buffers[i];
 REQUIRE(false); return NULL;
}
static bool live_kind(const void *p, enum host_kind kind)
{
 for (size_t i = 0; i < ARRAY_SIZE(host_allocations); i++)
  if (host_allocations[i].p == p && host_allocations[i].kind == kind) return true;
 return false;
}
static void *host_alloc(size_t bytes, enum host_kind kind)
{
 if (fail_kind == kind && kind != HOST_NONE) return NULL;
 void *p = calloc(1, bytes); REQUIRE(p);
 for (size_t i = 0; i < ARRAY_SIZE(host_allocations); i++) {
  if (host_allocations[i].p) continue;
  host_allocations[i] = (struct host_allocation){ p, bytes, kind, active_inst };
  live_allocations++; allocations_made++; return p;
 }
 REQUIRE(false); return NULL;
}
static void host_free(void *p, enum host_kind kind)
{
 if (!p) return;
 for (size_t i = 0; i < ARRAY_SIZE(host_allocations); i++) {
  if (host_allocations[i].p != p) continue;
  REQUIRE(host_allocations[i].kind == kind);
  if (kind == HOST_POOL || kind == HOST_IMPORT) REQUIRE(host_allocations[i].owner == active_inst);
  host_allocations[i].p = NULL; live_allocations--; allocations_freed++; free(p); return;
 }
 REQUIRE(false);
}
static unsigned list_count(const struct list_head *h)
{
 unsigned count = 0;
 for (const struct list_head *n = h->next; n != h; n = n->next) {
  REQUIRE(n->next->prev == n && n->prev->next == n); REQUIRE(++count < 1024);
 }
 return count;
}
static void unpublished_transaction(void)
{
 if (!internal_create_stage) return;
 struct msm_vidc_buffers *b = msm_vidc_get_buffers(create_inst, create_type, __func__);
 struct msm_vidc_allocations *a = msm_vidc_get_allocations(create_inst, create_type, __func__);
 struct msm_vidc_mappings *m = msm_vidc_get_mappings(create_inst, create_type, __func__);
 if (!list_empty(&b->list) || !list_empty(&a->list) || !list_empty(&m->list)) premature_publications++;
 REQUIRE(!premature_publications);
}
static void *vzalloc(unsigned long bytes)
{
 unpublished_transaction();
 if (active_inst && fail_pool >= 0 && bytes == active_inst->pool[fail_pool].size + sizeof(struct msm_memory_alloc_header))
  return NULL;
 return host_alloc(bytes, HOST_POOL);
}
static void vfree(void *p) { host_free(p, HOST_POOL); }
static void *kzalloc(size_t bytes, gfp_t gfp)
{
 REQUIRE(gfp == GFP_KERNEL);
 enum host_kind kind = bytes == sizeof(struct dma_buf_attachment) ? HOST_ATTACHMENT : HOST_IMPORT;
 REQUIRE(kind != HOST_IMPORT || bytes == sizeof(struct msm_vidc_vb2_import));
 return host_alloc(bytes, kind);
}
static void kfree(void *p)
{
 if (!p) return;
 if (live_kind(p, HOST_ATTACHMENT)) host_free(p, HOST_ATTACHMENT);
 else host_free(p, HOST_IMPORT);
}
static void get_file(struct file *f)
{
 struct host_buffer *b = host_buffer(f->private_data);
 REQUIRE(f == &b->file && f->references && !b->releases && f->references < UINT_MAX);
 f->references++; b->gets++;
}
static void fput(struct file *f)
{
 struct host_buffer *b = host_buffer(f->private_data);
 REQUIRE(f == &b->file && f->references && !b->releases && !b->resv.lock.base.held);
 b->puts++;
 if (--f->references) return;
 REQUIRE(list_empty(&b->dma.attachments) && b->maps == b->unmaps && b->attaches == b->detaches);
 REQUIRE(!b->cpu && !b->dma.vmapping_counter && b->pins == b->unpins);
 b->releases++;
}
static struct file *fget(int fd)
{
 fd_lookups++;
 if (fd < 0 || (unsigned)fd >= ARRAY_SIZE(fd_table) || !fd_table[fd]) return NULL;
 get_file(fd_table[fd]); return fd_table[fd];
}
static bool is_dma_buf_file(struct file *f) { return f->dma_file; }
static struct host_buffer *new_buffer(size_t bytes, bool secure)
{
 REQUIRE(host_buffer_count < ARRAY_SIZE(host_buffers));
 struct host_buffer *b = &host_buffers[host_buffer_count++];
 b->identity = host_buffer_count; b->secure = secure; b->known = true;
 b->file = (struct file){ .references = 1, .private_data = &b->dma, .dma_file = true };
 b->dma.file = &b->file; b->dma.resv = &b->resv; b->dma.size = bytes;
 INIT_LIST_HEAD(&b->dma.attachments); return b;
}
static void install_fd(int fd, struct host_buffer *b)
{ REQUIRE(fd >= 0 && (unsigned)fd < ARRAY_SIZE(fd_table) && !fd_table[fd] && b->file.references); fd_table[fd] = &b->file; }
static void close_fd(int fd)
{ REQUIRE(fd >= 0 && (unsigned)fd < ARRAY_SIZE(fd_table) && fd_table[fd]); struct file *f = fd_table[fd]; fd_table[fd] = NULL; fput(f); }
static void *to_mem_buf_vmperm(struct dma_buf *b)
{ return host_buffer(b)->known ? b : ERR_PTR(-EOPNOTSUPP); }
static bool mem_buf_dma_buf_exclusive_owner(struct dma_buf *b)
{ REQUIRE(host_buffer(b)->known); return !host_buffer(b)->secure; }
static int mem_buf_lend(struct dma_buf *b, struct mem_buf_lend_kernel_arg *arg)
{ REQUIRE(host_buffer(b)->secure && arg->nr_acl_entries == 1 && arg->vmids[0] == VMID_CP_BITSTREAM); return lend_error; }
static int exporter_attach(struct dma_buf *b, struct dma_buf_attachment *a)
{
 struct host_buffer *h = host_buffer(b); unpublished_transaction();
 REQUIRE(h->file.references && !h->resv.lock.base.held && live_kind(a, HOST_ATTACHMENT));
 if (attach_error) return attach_error;
 a->priv = host_alloc(sizeof(struct host_exporter_state), HOST_EXPORTER);
 if (!a->priv) return -ENOMEM;
 h->attaches++; return 0;
}
static void exporter_detach(struct dma_buf *b, struct dma_buf_attachment *a)
{
 struct host_buffer *h = host_buffer(b); struct host_exporter_state *s = a->priv;
 REQUIRE(!h->resv.lock.base.held && live_kind(s, HOST_EXPORTER) && !s->table && !s->pins);
 h->detaches++; host_free(s, HOST_EXPORTER); a->priv = NULL;
}
static struct sg_table *exporter_map(struct dma_buf_attachment *a, enum dma_data_direction direction)
{
 struct host_buffer *h = host_buffer(a->dmabuf); struct host_exporter_state *s = a->priv;
 dma_resv_assert_held(&h->resv); REQUIRE(direction == DMA_BIDIRECTIONAL && h->file.references);
 REQUIRE(live_kind(s, HOST_EXPORTER) && !s->table); unpublished_transaction();
 if (exporter_map_error) return ERR_PTR(exporter_map_error);
 struct sg_table *t = host_alloc(sizeof(*t), HOST_TABLE);
 if (!t) return ERR_PTR(-ENOMEM);
 t->sgl = host_alloc(sizeof(*t->sgl), HOST_SG);
 if (!t->sgl) { host_free(t, HOST_TABLE); return ERR_PTR(-ENOMEM); }
 u64 base = (u64)(0x11000000U + (h->identity * 0x10000U));
 if (invalid_iova) base = 0x100000000ULL;
 *t->sgl = (struct scatterlist){ .dma_address = base, .dma_length = (unsigned)h->dma.size };
 t->nents = empty_sg ? 0 : 1; t->orig_nents = 1;
 s->table = t; h->maps++; if (internal_create_stage) maps_during_create++;
 return t;
}
static void exporter_unmap(struct dma_buf_attachment *a, struct sg_table *t, enum dma_data_direction direction)
{
 struct host_buffer *h = host_buffer(a->dmabuf); struct host_exporter_state *s = a->priv;
 dma_resv_assert_held(&h->resv); REQUIRE(direction == DMA_BIDIRECTIONAL && h->file.references);
 REQUIRE(live_kind(s, HOST_EXPORTER) && s->table == t && live_kind(t, HOST_TABLE));
 REQUIRE(live_kind(t->sgl, HOST_SG)); h->unmaps++;
 host_free(t->sgl, HOST_SG); host_free(t, HOST_TABLE); s->table = NULL;
}
static int exporter_pin(struct dma_buf_attachment *a)
{
 struct host_buffer *h = host_buffer(a->dmabuf); struct host_exporter_state *s = a->priv;
 dma_resv_assert_held(&h->resv); REQUIRE(live_kind(s, HOST_EXPORTER) && !s->pins);
 s->pins++; h->pins++; return 0;
}
static void exporter_unpin(struct dma_buf_attachment *a)
{
 struct host_buffer *h = host_buffer(a->dmabuf); struct host_exporter_state *s = a->priv;
 dma_resv_assert_held(&h->resv); REQUIRE(live_kind(s, HOST_EXPORTER) && s->pins == 1 && !s->table);
 s->pins--; h->unpins++;
}
static int exporter_begin(struct dma_buf *b, enum dma_data_direction direction)
{
 struct host_buffer *h = host_buffer(b); REQUIRE(direction == DMA_BIDIRECTIONAL && !h->cpu);
 if (begin_error) return begin_error;
 h->cpu++; return 0;
}
static int exporter_end(struct dma_buf *b, enum dma_data_direction direction)
{
 struct host_buffer *h = host_buffer(b); REQUIRE(direction == DMA_BIDIRECTIONAL && h->cpu == 1);
 h->cpu--; return end_error;
}
static int exporter_vmap(struct dma_buf *b, struct iosys_map *map)
{
 REQUIRE(host_buffer(b)->cpu == 1); dma_resv_assert_held(b->resv);
 if (vmap_error) return vmap_error;
 map->vaddr = host_alloc(b->size, HOST_RAM); REQUIRE(map->vaddr);
 map->is_iomem = io_vmap; return 0;
}
static void exporter_vunmap(struct dma_buf *b, struct iosys_map *map)
{ dma_resv_assert_held(b->resv); REQUIRE(host_buffer(b)->cpu == 1); host_free(map->vaddr, HOST_RAM); }
static struct dma_buf_ops exporter = {
 .attach = exporter_attach, .detach = exporter_detach, .map_dma_buf = exporter_map,
 .unmap_dma_buf = exporter_unmap, .begin_cpu_access = exporter_begin,
 .end_cpu_access = exporter_end, .vmap = exporter_vmap, .vunmap = exporter_vunmap,
};
static struct dma_buf *heap_allocate(struct dma_heap *heap, size_t size, u32 fd_flags, u64 heap_flags)
{
 REQUIRE(heap->refs == 1 && !fd_flags && !heap_flags && size && !(size % SZ_4K));
 unpublished_transaction();
 if (heap_error) return ERR_PTR(heap_error);
 if (null_heap_buffer) return NULL;
 struct host_buffer *b = new_buffer(size, heap->secure); b->dma.ops = &exporter; return &b->dma;
}
static const struct host_heap_ops heap_ops = { .allocate = heap_allocate };
static struct dma_heap heaps[] = {
 { .name = "qcom,system", .ops = &heap_ops },
 { .name = "qcom,system-uncached", .ops = &heap_ops },
 { .name = "qcom,secure-pixel", .ops = &heap_ops, .secure = true },
 { .name = "qcom,secure-non-pixel", .ops = &heap_ops, .secure = true },
};
static struct dma_heap *dma_heap_find(const char *name)
{
 unpublished_transaction();
 if (no_heap) return NULL;
 for (size_t i = 0; i < ARRAY_SIZE(heaps); i++) if (!strcmp(name, heaps[i].name)) {
  REQUIRE(!heaps[i].refs); heaps[i].refs++; return &heaps[i];
 }
 REQUIRE(false); return NULL;
}
static void dma_heap_put(struct dma_heap *heap) { REQUIRE(heap->refs == 1); heap->refs--; }
static const char *buf_name(enum msm_vidc_buffer_type type) { REQUIRE(type); return "host-buffer"; }
static void print_vidc_buffer(u32 tag, const char *tag_string, const char *reason,
 struct msm_vidc_inst *inst, struct msm_vidc_buffer *buffer)
{ REQUIRE(tag && tag_string && reason && inst && buffer); }
static u32 buffer_region(struct msm_vidc_inst *inst, enum msm_vidc_buffer_type type, const char *func)
{
 REQUIRE(inst && func);
 if (type == MSM_VIDC_BUF_INPUT && inst->domain == MSM_VIDC_ENCODER) return MSM_VIDC_NON_SECURE_PIXEL;
 if (type == MSM_VIDC_BUF_OUTPUT && inst->domain == MSM_VIDC_DECODER) return MSM_VIDC_NON_SECURE_PIXEL;
 if (type == MSM_VIDC_BUF_ARP) return MSM_VIDC_SECURE_NONPIXEL;
 return MSM_VIDC_NON_SECURE;
}
static const struct host_platform_ops platform_ops = { .buffer_region = buffer_region };
static int fill_buffer(struct vb2_buffer *vb, struct vb2_plane *planes)
{ REQUIRE(vb->num_planes <= VB2_MAX_PLANES); memcpy(planes, submitted, vb->num_planes * sizeof(*planes)); return 0; }
static const struct vb2_buf_ops vb_buf_ops = { .fill_vb2_buffer = fill_buffer };
static void initialize_core(void)
{
 INIT_LIST_HEAD(&dt.context_banks); dt.sys_cache_present = true;
 static const char *const names[] = { "venus_ns", "venus_ns_pixel", "venus_sec_pixel", "venus_sec_non_pixel", "venus_sec_bitstream" };
 for (size_t i = 0; i < ARRAY_SIZE(cbs); i++) {
  devices[i].identity = (unsigned)i + 1;
  cbs[i].name = names[i]; cbs[i].dev = &devices[i];
  cbs[i].addr_range.start = 0x10000000; cbs[i].addr_range.size = 0x60000000;
  INIT_LIST_HEAD(&cbs[i].list); list_add_tail(&cbs[i].list, &dt.context_banks);
 }
 core = (struct msm_vidc_core){ .dt = &dt, .platform_ops = &platform_ops };
}
'''


CASES = r'''
static void act(struct msm_vidc_inst *inst) { active_inst = inst; }
static void initialize_inst(struct msm_vidc_inst *inst, unsigned identity, enum msm_vidc_domain_type domain)
{
 memset(inst, 0, sizeof(*inst)); inst->core = &core; inst->host_identity = identity; inst->domain = domain;
 act(inst); REQUIRE(msm_memory_pools_init(inst) == 0); INIT_LIST_HEAD(&inst->dmabuf_tracker);
 REQUIRE(is_decode_session(inst) || is_encode_session(inst));
 for (unsigned t = MSM_VIDC_BUF_INPUT; t <= MSM_VIDC_BUF_VPSS; t++) {
  struct msm_vidc_buffers *b = msm_vidc_get_buffers(inst, t, __func__);
  struct msm_vidc_mappings *m = msm_vidc_get_mappings(inst, t, __func__);
  struct msm_vidc_allocations *a = msm_vidc_get_allocations(inst, t, __func__);
  if (b) INIT_LIST_HEAD(&b->list);
  if (m) INIT_LIST_HEAD(&m->list);
  if (a) INIT_LIST_HEAD(&a->list);
 }
 INIT_LIST_HEAD(&inst->buffers.release.list);
 /* Fault targeting must distinguish real production pool allocation sizes. */
 static const unsigned fault_pools[] = { MSM_MEM_POOL_BUFFER, MSM_MEM_POOL_MAP, MSM_MEM_POOL_ALLOC, MSM_MEM_POOL_DMABUF };
 for (unsigned i = 0; i < ARRAY_SIZE(fault_pools); i++)
  for (unsigned j = i + 1; j < ARRAY_SIZE(fault_pools); j++) REQUIRE(inst->pool[fault_pools[i]].size != inst->pool[fault_pools[j]].size);
}
static void queues_empty(struct msm_vidc_inst *inst)
{
 for (unsigned t = MSM_VIDC_BUF_INPUT; t <= MSM_VIDC_BUF_VPSS; t++) {
  struct msm_vidc_buffers *b = msm_vidc_get_buffers(inst, t, __func__);
  struct msm_vidc_mappings *m = msm_vidc_get_mappings(inst, t, __func__);
  struct msm_vidc_allocations *a = msm_vidc_get_allocations(inst, t, __func__);
  if (b) REQUIRE(list_empty(&b->list));
  if (m) REQUIRE(list_empty(&m->list));
  if (a) REQUIRE(list_empty(&a->list));
 }
 REQUIRE(list_empty(&inst->dmabuf_tracker));
 for (unsigned i = 0; i < MSM_MEM_POOL_MAX; i++) REQUIRE(list_empty(&inst->pool[i].busy_pool));
}
static void close_inst(struct msm_vidc_inst *inst)
{
 act(inst);
 for (unsigned t = MSM_VIDC_BUF_INPUT; t <= MSM_VIDC_BUF_VPSS; t++) {
  struct msm_vidc_buffers *b = msm_vidc_get_buffers(inst, t, __func__);
  if (!b) continue;
  while (!list_empty(&b->list)) {
   struct msm_vidc_buffer *buffer = container_of(b->list.next, struct msm_vidc_buffer, list);
   int rc = is_internal_buffer(t) ? msm_vidc_destroy_internal_buffer(inst, buffer) : msm_vidc_put_driver_buf(inst, buffer);
   REQUIRE(rc == 0);
  }
  if (msm_vidc_get_mappings(inst, t, __func__)) REQUIRE(msm_vidc_unmap_buffers(inst, t) == 0);
 }
 queues_empty(inst); msm_memory_pools_deinit(inst); queues_empty(inst);
}
static unsigned tracker_refs(struct msm_vidc_inst *inst, struct dma_buf *b)
{
 struct msm_memory_dmabuf *entry;
 list_for_each_entry(entry, &inst->dmabuf_tracker, list) if (entry->dmabuf == b) return entry->refcount;
 return 0;
}
static struct msm_vidc_map *map_for(struct msm_vidc_inst *inst, enum msm_vidc_buffer_type type, struct dma_buf *b)
{
 struct msm_vidc_map *map; struct msm_vidc_mappings *m = msm_vidc_get_mappings(inst, type, __func__);
 list_for_each_entry(map, &m->list, list) if (map->dmabuf == b) return map;
 return NULL;
}
static void setup_vb(struct vb2_buffer *vb, struct vb2_queue *q, struct msm_vidc_inst *inst,
 unsigned type, unsigned index, unsigned planes)
{
 *q = (struct vb2_queue){ .dev = &devices[0], .mem_ops = &vb_mem_ops,
  .ops = &vb_ops, .buf_ops = &vb_buf_ops, .drv_priv = inst };
 *vb = (struct vb2_buffer){ .vb2_queue = q, .type = type, .memory = VB2_MEMORY_DMABUF,
  .num_planes = planes, .index = index, .timestamp = 987654321 };
 for (unsigned i = 0; i < planes; i++) vb->planes[i].min_length = 1;
}
static struct host_buffer *prepare_vb(struct vb2_buffer *vb, struct vb2_queue *q,
 struct msm_vidc_inst *inst, unsigned type, unsigned index, int fd, unsigned used, unsigned offset)
{
 struct host_buffer *b = new_buffer(8192, false); b->dma.ops = &exporter;
 install_fd(fd, b); setup_vb(vb, q, inst, type, index, 1);
 memset(submitted, 0, sizeof(submitted));
 submitted[0] = (struct vb2_plane){ .m.fd = fd, .length = 8192, .bytesused = used, .data_offset = offset };
 act(inst); REQUIRE(__prepare_dmabuf(vb) == 0);
 REQUIRE(vb->planes[0].dbuf == &b->dma && vb->planes[0].dbuf_mapped && vb->planes[0].mem_priv);
 struct msm_vidc_vb2_import *import = vb->planes[0].mem_priv;
 REQUIRE(live_kind(import, HOST_IMPORT) && import->map.dmabuf == &b->dma && import->map.refcount == 1);
 REQUIRE(b->file.references == 3 && b->maps == 1 && b->attaches == 1);
 return b;
}
static void release_vb(struct vb2_buffer *vb, struct msm_vidc_inst *inst)
{
 act(inst); __vb2_buf_dmabuf_put(vb);
 for (unsigned i = 0; i < vb->num_planes; i++) REQUIRE(!vb->planes[i].dbuf && !vb->planes[i].mem_priv && !vb->planes[i].dbuf_mapped);
 /* Core release is idempotent while VB2 still owns the descriptor. */
 __vb2_buf_dmabuf_put(vb);
}
static void clear_faults(void)
{
 fail_pool = -1; fail_kind = HOST_NONE; attach_error = exporter_map_error = lend_error = heap_error = 0;
 no_heap = null_heap_buffer = empty_sg = invalid_iova = false;
 begin_error = vmap_error = end_error = 0; io_vmap = false;
}
static unsigned external_type(const char *name)
{
 if (strstr(name, "input-meta")) return INPUT_META_PLANE;
 if (strstr(name, "output-meta")) return OUTPUT_META_PLANE;
 if (strstr(name, "output")) return OUTPUT_MPLANE;
 return INPUT_MPLANE;
}
static void check_acquired(struct msm_vidc_inst *inst, struct msm_vidc_buffer *buffer,
 struct host_buffer *b, unsigned type, unsigned used, unsigned offset, unsigned index)
{
 REQUIRE(buffer && buffer->type == v4l2_type_to_driver(type, __func__) && buffer->dmabuf == &b->dma);
 REQUIRE(buffer->index == index && buffer->buffer_size == 8192 && buffer->data_offset == offset);
 REQUIRE(buffer->data_size == used - offset && buffer->timestamp == 987654321);
 REQUIRE(buffer->attr == MSM_VIDC_ATTR_DEFERRED && buffer->device_addr);
 struct msm_vidc_map *map = map_for(inst, buffer->type, &b->dma); REQUIRE(map && map->device_addr == buffer->device_addr);
 REQUIRE(map->refcount == (is_decode_session(inst) && is_output_buffer(buffer->type) ? 2U : 1U));
 REQUIRE(tracker_refs(inst, &b->dma) == 2 && b->file.references >= 1 && !b->releases);
}
static void external_success(const char *name)
{
 struct msm_vidc_inst inst; struct vb2_buffer vb; struct vb2_queue q;
 enum msm_vidc_domain_type domain = strstr(name, "encode") ? MSM_VIDC_ENCODER : MSM_VIDC_DECODER;
 initialize_inst(&inst, 1, domain);
 if (strstr(name, "dynamic")) { exporter.pin = exporter_pin; exporter.unpin = exporter_unpin; }
 unsigned type = external_type(name), used = type == OUTPUT_MPLANE ? 0 : 3072, offset = type == OUTPUT_MPLANE ? 0 : 128;
 struct host_buffer *b = prepare_vb(&vb, &q, &inst, type, 7, 11, used, offset);
 close_fd(11); REQUIRE(b->file.references == 2 && !b->releases);
 struct host_buffer *replacement = NULL;
 if (strstr(name, "reused-fd")) { replacement = new_buffer(8192, false); replacement->dma.ops = &exporter; install_fd(11, replacement); }
 unsigned lookups = fd_lookups; act(&inst);
 struct msm_vidc_buffer *buffer = msm_vidc_get_driver_buf(&inst, &vb);
 REQUIRE(fd_lookups == lookups); check_acquired(&inst, buffer, b, type, used, offset, 7);
 REQUIRE(b->file.references == 3 && b->maps == 2 && b->attaches == 2);
 if (replacement) REQUIRE(replacement->file.references == 1 && !replacement->maps && !replacement->attaches);
 if (strstr(name, "vb2-release-first")) { release_vb(&vb, &inst); REQUIRE(b->file.references == 1 && !b->releases); }
 REQUIRE(msm_vidc_put_driver_buf(&inst, buffer) == 0);
 if (type == OUTPUT_MPLANE && domain == MSM_VIDC_DECODER) {
  REQUIRE(b->file.references >= 1 && tracker_refs(&inst, &b->dma) == 1);
  REQUIRE(msm_vidc_unmap_buffers(&inst, MSM_VIDC_BUF_OUTPUT) == 0);
 }
 REQUIRE(!tracker_refs(&inst, &b->dma));
 if (!strstr(name, "vb2-release-first")) release_vb(&vb, &inst);
 REQUIRE(b->file.references == 0 && b->releases == 1 && fd_lookups == lookups);
 if (replacement) { close_fd(11); REQUIRE(replacement->releases == 1); }
 close_inst(&inst); close_inst(&inst);
}
static void external_invalid(const char *name)
{
 struct msm_vidc_inst inst; struct vb2_buffer vb; struct vb2_queue q;
 initialize_inst(&inst, 1, MSM_VIDC_DECODER);
 struct host_buffer *b = prepare_vb(&vb, &q, &inst, INPUT_MPLANE, 0, 11, 1024, 64);
 close_fd(11); unsigned refs = b->file.references, lookups = fd_lookups;
 struct vb2_plane saved = vb.planes[0];
 if (strstr(name, "null-dbuf")) vb.planes[0].dbuf = NULL;
 else if (strstr(name, "error-dbuf")) vb.planes[0].dbuf = ERR_PTR(-EINVAL);
 else if (strstr(name, "not-dmabuf")) vb.memory = VB2_MEMORY_USERPTR;
 else if (strstr(name, "zero-planes")) vb.num_planes = 0;
 else if (strstr(name, "extra-planes")) vb.num_planes = 2;
 else if (strstr(name, "zero-length")) vb.planes[0].length = 0;
 else if (strstr(name, "oversize-length")) vb.planes[0].length = 8193;
 else if (strstr(name, "oversize-payload")) vb.planes[0].bytesused = 8193;
 else if (strstr(name, "offset-underflow")) vb.planes[0].data_offset = 1025;
 else if (strstr(name, "invalid-type")) vb.type = 12345;
 else REQUIRE(false);
 REQUIRE(!msm_vidc_get_driver_buf(&inst, &vb));
 REQUIRE(b->file.references == refs && fd_lookups == lookups && b->maps == 1);
 queues_empty(&inst); vb.planes[0] = saved; vb.num_planes = 1; vb.memory = VB2_MEMORY_DMABUF; vb.type = INPUT_MPLANE;
 release_vb(&vb, &inst); REQUIRE(b->releases == 1); close_inst(&inst);
}
static void external_failure(const char *name)
{
 struct msm_vidc_inst inst; struct vb2_buffer vb; struct vb2_queue q;
 initialize_inst(&inst, 1, MSM_VIDC_DECODER);
 unsigned type = strstr(name, "delayed") ? OUTPUT_MPLANE : INPUT_MPLANE;
 struct host_buffer *b = prepare_vb(&vb, &q, &inst, type, 0, 11, type == INPUT_MPLANE ? 1024 : 0, 0);
 close_fd(11); unsigned refs = b->file.references, lookups = fd_lookups;
 if (strstr(name, "buffer-pool")) fail_pool = MSM_MEM_POOL_BUFFER;
 else if (strstr(name, "tracker-pool")) fail_pool = MSM_MEM_POOL_DMABUF;
 else if (strstr(name, "map-pool")) fail_pool = MSM_MEM_POOL_MAP;
 else if (strstr(name, "attachment-alloc")) fail_kind = HOST_ATTACHMENT;
 else if (strstr(name, "exporter-private")) fail_kind = HOST_EXPORTER;
 else if (strstr(name, "table-alloc")) fail_kind = HOST_TABLE;
 else if (strstr(name, "sg-alloc")) fail_kind = HOST_SG;
 else if (strstr(name, "attach-errno")) attach_error = -EPROBE_DEFER;
 else if (strstr(name, "map-errno")) exporter_map_error = -EACCES;
 else if (strstr(name, "empty-sg")) empty_sg = true;
 else if (strstr(name, "invalid-iova")) invalid_iova = true;
 else REQUIRE(false);
 for (unsigned attempt = 0; attempt < 3; attempt++) {
  REQUIRE(!msm_vidc_get_driver_buf(&inst, &vb)); queues_empty(&inst);
  REQUIRE(b->file.references == refs && !b->releases && fd_lookups == lookups);
  REQUIRE(b->maps - b->unmaps == 1 && b->attaches - b->detaches == 1);
 }
 clear_faults(); struct msm_vidc_buffer *buffer = msm_vidc_get_driver_buf(&inst, &vb);
 check_acquired(&inst, buffer, b, type, type == INPUT_MPLANE ? 1024 : 0, 0, 0);
 REQUIRE(msm_vidc_put_driver_buf(&inst, buffer) == 0);
 REQUIRE(msm_vidc_unmap_buffers(&inst, v4l2_type_to_driver(type, __func__)) == 0);
 release_vb(&vb, &inst); REQUIRE(b->releases == 1); close_inst(&inst);
}
static int internal_create(struct msm_vidc_inst *inst, enum msm_vidc_buffer_type type, unsigned index)
{
 act(inst); create_inst = inst; create_type = type; internal_create_stage = 1;
 int rc = msm_vidc_create_internal_buffer(inst, type, index); internal_create_stage = 0; return rc;
}
static struct msm_vidc_buffer *internal_buffer(struct msm_vidc_inst *inst, enum msm_vidc_buffer_type type)
{
 struct msm_vidc_buffers *b = msm_vidc_get_buffers(inst, type, __func__);
 REQUIRE(!list_empty(&b->list)); return container_of(b->list.prev, struct msm_vidc_buffer, list);
}
static void internal_failure(const char *name)
{
 struct msm_vidc_inst inst; initialize_inst(&inst, 1, MSM_VIDC_DECODER);
 struct msm_vidc_buffers *buffers = &inst.buffers.bin; buffers->size = 6000; buffers->min_count = 2;
 int expected = -ENOMEM;
 if (strstr(name, "buffer-pool")) fail_pool = MSM_MEM_POOL_BUFFER;
 else if (strstr(name, "alloc-pool")) fail_pool = MSM_MEM_POOL_ALLOC;
 else if (strstr(name, "map-pool")) fail_pool = MSM_MEM_POOL_MAP;
 else if (strstr(name, "missing-heap")) no_heap = true;
 else if (strstr(name, "heap-errno")) { heap_error = -EPROBE_DEFER; expected = -EPROBE_DEFER; }
 else if (strstr(name, "heap-null")) null_heap_buffer = true;
 else if (strstr(name, "attachment-alloc")) fail_kind = HOST_ATTACHMENT;
 else if (strstr(name, "exporter-private")) fail_kind = HOST_EXPORTER;
 else if (strstr(name, "table-alloc")) fail_kind = HOST_TABLE;
 else if (strstr(name, "sg-alloc")) fail_kind = HOST_SG;
 else if (strstr(name, "attach-errno")) { attach_error = -EPROBE_DEFER; expected = -EPROBE_DEFER; }
 else if (strstr(name, "map-errno")) { exporter_map_error = -EACCES; expected = -EACCES; }
 else if (strstr(name, "empty-sg")) { empty_sg = true; expected = -EINVAL; }
 else if (strstr(name, "invalid-iova")) { invalid_iova = true; expected = -ERANGE; }
 else REQUIRE(false);
 for (unsigned attempt = 0; attempt < 3; attempt++) {
  REQUIRE(internal_create(&inst, MSM_VIDC_BUF_BIN, 1) == expected); queues_empty(&inst);
  REQUIRE(buffers->size == 6000 && buffers->min_count == 2 && !premature_publications);
  for (unsigned i = 0; i < host_buffer_count; i++) REQUIRE(host_buffers[i].file.references == 0 && host_buffers[i].releases == 1);
 }
 clear_faults(); REQUIRE(internal_create(&inst, MSM_VIDC_BUF_BIN, 1) == 0);
 struct msm_vidc_buffer *buffer = internal_buffer(&inst, MSM_VIDC_BUF_BIN); struct host_buffer *b = host_buffer(buffer->dmabuf);
 REQUIRE(buffer->buffer_size == 6000 && buffer->index == 1 && b->file.references == 1 && b->dma.size == 8192);
 REQUIRE(list_count(&buffers->list) == 1 && list_count(&inst.allocations.bin.list) == 1 && list_count(&inst.mappings.bin.list) == 1);
 REQUIRE(msm_vidc_destroy_internal_buffer(&inst, buffer) == 0 && b->releases == 1);
 REQUIRE(msm_vidc_destroy_internal_buffer(&inst, buffer) == -EINVAL && b->releases == 1);
 close_inst(&inst); close_inst(&inst);
}
static void internal_success(const char *name)
{
 struct msm_vidc_inst inst; initialize_inst(&inst, 1, MSM_VIDC_DECODER);
 enum msm_vidc_buffer_type type = strstr(name, "secure") ? MSM_VIDC_BUF_ARP : MSM_VIDC_BUF_BIN;
 struct msm_vidc_buffers *buffers = msm_vidc_get_buffers(&inst, type, __func__);
 buffers->size = 6000; buffers->min_count = 2; buffers->extra_count = 1; buffers->actual_count = 3;
 REQUIRE(internal_create(&inst, type, 0) == 0); struct msm_vidc_buffer *first = internal_buffer(&inst, type);
 struct host_buffer *b = host_buffer(first->dmabuf); REQUIRE(b->file.references == 1 && b->secure == (type == MSM_VIDC_BUF_ARP));
 if (strstr(name, "second-owner")) {
  act(&inst); REQUIRE(msm_vidc_create_internal_buffer(&inst, type, 1) == 0);
  struct msm_vidc_buffer *second = internal_buffer(&inst, type); struct host_buffer *other = host_buffer(second->dmabuf);
  REQUIRE(second != first && other != b && other->file.references == 1);
  REQUIRE(msm_vidc_destroy_internal_buffer(&inst, first) == 0 && b->releases == 1 && !other->releases);
  REQUIRE(buffers->size == 6000 && buffers->min_count == 2 && buffers->extra_count == 1 && buffers->actual_count == 3);
  REQUIRE(list_count(&buffers->list) == 1 && second->dmabuf == &other->dma);
  REQUIRE(msm_vidc_destroy_internal_buffer(&inst, first) == -EINVAL && !other->releases);
  REQUIRE(msm_vidc_destroy_internal_buffer(&inst, second) == 0 && other->releases == 1);
 } else if (strstr(name, "busy-map")) {
  struct msm_vidc_map *map = map_for(&inst, type, &b->dma); REQUIRE(map && msm_vidc_memory_map(&core, map) == 0 && map->refcount == 2);
  for (unsigned i = 0; i < 3; i++) REQUIRE(msm_vidc_destroy_internal_buffer(&inst, first) == -EBUSY && map->refcount == 2 && !b->releases);
  REQUIRE(msm_vidc_memory_unmap(&core, map) == 0 && map->refcount == 1);
  REQUIRE(msm_vidc_destroy_internal_buffer(&inst, first) == 0 && b->releases == 1);
 } else if (strstr(name, "missing-allocation")) {
  struct msm_vidc_alloc *alloc = container_of(inst.allocations.bin.list.next, struct msm_vidc_alloc, list);
  list_del_init(&alloc->list);
  for (unsigned i = 0; i < 3; i++) REQUIRE(msm_vidc_destroy_internal_buffer(&inst, first) == -EINVAL && !b->releases && b->file.references == 1);
  REQUIRE(map_for(&inst, type, &b->dma)->refcount == 1); list_add_tail(&alloc->list, &inst.allocations.bin.list);
  REQUIRE(msm_vidc_destroy_internal_buffer(&inst, first) == 0 && b->releases == 1);
 } else if (strstr(name, "cpu-end-error")) {
  struct msm_vidc_alloc *alloc = container_of(inst.allocations.bin.list.next, struct msm_vidc_alloc, list);
  REQUIRE(dma_buf_begin_cpu_access(&b->dma, DMA_BIDIRECTIONAL) == 0);
  REQUIRE(dma_buf_vmap_unlocked(&b->dma, &alloc->dmabuf_map) == 0); alloc->kvaddr = alloc->dmabuf_map.vaddr;
  end_error = -EIO;
  REQUIRE(msm_vidc_destroy_internal_buffer(&inst, first) == -EIO);
  REQUIRE(b->file.references == 0 && b->releases == 1 && !b->cpu && !b->dma.vmapping_counter);
  REQUIRE(msm_vidc_destroy_internal_buffer(&inst, first) == -EINVAL && b->releases == 1); clear_faults();
 } else {
  REQUIRE(msm_vidc_destroy_internal_buffer(&inst, first) == 0 && b->releases == 1);
  REQUIRE(msm_vidc_destroy_internal_buffer(&inst, first) == -EINVAL && b->releases == 1);
 }
 REQUIRE(!buffers->size && !buffers->min_count && !buffers->actual_count && !buffers->extra_count);
 close_inst(&inst); close_inst(&inst);
}
static void two_workers(const char *name)
{
 /* Deterministic interleaving of two independent instance owners, not a race test. */
 struct msm_vidc_inst workers[2]; struct vb2_buffer vb[2]; struct vb2_queue q[2];
 initialize_inst(&workers[0], 1, MSM_VIDC_DECODER); initialize_inst(&workers[1], 2, MSM_VIDC_ENCODER);
 struct host_buffer *b = prepare_vb(&vb[0], &q[0], &workers[0], INPUT_MPLANE, 0, 11, 1024, 0);
 setup_vb(&vb[1], &q[1], &workers[1], INPUT_MPLANE, 0, 1); act(&workers[1]); REQUIRE(__prepare_dmabuf(&vb[1]) == 0);
 close_fd(11); struct msm_vidc_buffer *buffers[2];
 for (unsigned i = 0; i < 2; i++) { act(&workers[i]); buffers[i] = msm_vidc_get_driver_buf(&workers[i], &vb[i]); REQUIRE(buffers[i]); }
 REQUIRE(b->file.references == 6 && b->maps == 4 && buffers[0] != buffers[1]);
 REQUIRE(tracker_refs(&workers[0], &b->dma) == 2 && tracker_refs(&workers[1], &b->dma) == 2);
 if (strstr(name, "wrong-owner")) {
  act(&workers[1]); REQUIRE(msm_vidc_put_driver_buf(&workers[1], buffers[0]) == -EINVAL);
  REQUIRE(b->file.references == 6 && tracker_refs(&workers[0], &b->dma) == 2 && tracker_refs(&workers[1], &b->dma) == 2);
 }
 release_vb(&vb[0], &workers[0]); close_inst(&workers[0]); close_inst(&workers[0]);
 REQUIRE(b->file.references == 3 && !b->releases && tracker_refs(&workers[1], &b->dma) == 2);
 REQUIRE(b->maps - b->unmaps == 2 && b->attaches - b->detaches == 2);
 act(&workers[1]); REQUIRE(msm_vidc_put_driver_buf(&workers[1], buffers[1]) == 0);
 REQUIRE(b->file.references == 2 && !b->releases); release_vb(&vb[1], &workers[1]);
 REQUIRE(b->file.references == 0 && b->releases == 1); close_inst(&workers[1]); close_inst(&workers[1]);
}
static void same_object_requeue(void)
{
 struct msm_vidc_inst inst; struct vb2_buffer vb; struct vb2_queue q; initialize_inst(&inst, 1, MSM_VIDC_DECODER);
 struct host_buffer *b = prepare_vb(&vb, &q, &inst, OUTPUT_MPLANE, 4, 11, 0, 0); close_fd(11);
 unsigned lookups = fd_lookups;
 for (unsigned i = 0; i < 5; i++) {
  struct msm_vidc_buffer *buffer = msm_vidc_get_driver_buf(&inst, &vb); check_acquired(&inst, buffer, b, OUTPUT_MPLANE, 0, 0, 4);
  REQUIRE(msm_vidc_put_driver_buf(&inst, buffer) == 0); REQUIRE(tracker_refs(&inst, &b->dma) == 1 && b->file.references == 3);
  REQUIRE(msm_vidc_put_driver_buf(&inst, buffer) == -EINVAL && tracker_refs(&inst, &b->dma) == 1);
 }
 REQUIRE(fd_lookups == lookups && b->maps == 2 && b->attaches == 2);
 release_vb(&vb, &inst); REQUIRE(b->file.references == 1 && !b->releases);
 REQUIRE(msm_vidc_unmap_buffers(&inst, MSM_VIDC_BUF_OUTPUT) == 0 && b->releases == 1); close_inst(&inst);
}
static void meta_pair(void)
{
 struct msm_vidc_inst inst; struct vb2_buffer vb[2]; struct vb2_queue q[2]; initialize_inst(&inst, 1, MSM_VIDC_ENCODER);
 struct host_buffer *b[2]; struct msm_vidc_buffer *buffer[2];
 b[0] = prepare_vb(&vb[0], &q[0], &inst, INPUT_MPLANE, 6, 11, 4096, 256);
 b[1] = prepare_vb(&vb[1], &q[1], &inst, INPUT_META_PLANE, 6, 12, 2048, 96);
 close_fd(11); close_fd(12); unsigned lookups = fd_lookups;
 for (unsigned i = 0; i < 2; i++) { buffer[i] = msm_vidc_get_driver_buf(&inst, &vb[i]); REQUIRE(buffer[i] && buffer[i]->dmabuf == &b[i]->dma); }
 REQUIRE(buffer[0]->dmabuf != buffer[1]->dmabuf && get_meta_buffer(&inst, buffer[0]) == buffer[1]);
 REQUIRE(buffer[0]->data_offset == 256 && buffer[0]->data_size == 3840 && buffer[1]->data_offset == 96 && buffer[1]->data_size == 1952);
 REQUIRE(fd_lookups == lookups);
 for (unsigned i = 0; i < 2; i++) { release_vb(&vb[i], &inst); REQUIRE(b[i]->file.references == 1); REQUIRE(msm_vidc_put_driver_buf(&inst, buffer[i]) == 0 && b[i]->releases == 1); }
 close_inst(&inst);
}
static void internal_wrong_owner(void)
{
 struct msm_vidc_inst workers[2];
 for (unsigned i = 0; i < 2; i++) { initialize_inst(&workers[i], i + 1, MSM_VIDC_DECODER); workers[i].buffers.bin.size = 6000; REQUIRE(internal_create(&workers[i], MSM_VIDC_BUF_BIN, 0) == 0); }
 struct msm_vidc_buffer *first = internal_buffer(&workers[0], MSM_VIDC_BUF_BIN);
 struct msm_vidc_buffer *second = internal_buffer(&workers[1], MSM_VIDC_BUF_BIN);
 struct host_buffer *a = host_buffer(first->dmabuf), *b = host_buffer(second->dmabuf); act(&workers[1]);
 REQUIRE(msm_vidc_destroy_internal_buffer(&workers[1], first) == -EINVAL && !a->releases && !b->releases);
 close_inst(&workers[0]); close_inst(&workers[0]); REQUIRE(a->releases == 1 && !b->releases && b->file.references == 1);
 close_inst(&workers[1]); close_inst(&workers[1]); REQUIRE(b->releases == 1);
}
static void pinned_tracker_overflow(void)
{
 struct msm_vidc_inst inst; initialize_inst(&inst, 1, MSM_VIDC_DECODER);
 struct host_buffer *b = new_buffer(8192, false); b->dma.ops = &exporter;
 REQUIRE(msm_vidc_get_pinned_dmabuf(&inst, &b->dma) == &b->dma && b->file.references == 2);
 struct msm_memory_dmabuf *entry = container_of(inst.dmabuf_tracker.next, struct msm_memory_dmabuf, list);
 entry->refcount = U32_MAX;
 REQUIRE(!msm_vidc_get_pinned_dmabuf(&inst, &b->dma) && entry->refcount == U32_MAX && b->file.references == 2);
 entry->refcount = 1; msm_vidc_memory_put_dmabuf(&inst, &b->dma); REQUIRE(b->file.references == 1);
 dma_buf_put(&b->dma); REQUIRE(b->releases == 1); close_inst(&inst);
}
static void core_multiplane_release(void)
{
 struct msm_vidc_inst inst; struct vb2_buffer vb; struct vb2_queue q; initialize_inst(&inst, 1, MSM_VIDC_ENCODER);
 setup_vb(&vb, &q, &inst, INPUT_MPLANE, 0, 2); struct host_buffer *b[2]; memset(submitted, 0, sizeof(submitted));
 for (unsigned i = 0; i < 2; i++) { b[i] = new_buffer(8192, false); b[i]->dma.ops = &exporter; install_fd(11 + (int)i, b[i]); submitted[i] = (struct vb2_plane){ .m.fd = 11 + (int)i, .length = 8192, .bytesused = 1024 + i * 256, .data_offset = 64 + i * 32 }; }
 REQUIRE(__prepare_dmabuf(&vb) == 0); close_fd(11); close_fd(12); unsigned lookups = fd_lookups;
 REQUIRE(vb.planes[0].dbuf == &b[0]->dma && vb.planes[1].dbuf == &b[1]->dma);
 REQUIRE(!msm_vidc_get_driver_buf(&inst, &vb) && fd_lookups == lookups); queues_empty(&inst);
 release_vb(&vb, &inst); REQUIRE(b[0]->releases == 1 && b[1]->releases == 1); close_inst(&inst);
}
static void finished(void)
{
 REQUIRE(!live_allocations && allocations_made == allocations_freed && !premature_publications);
 for (unsigned i = 0; i < host_buffer_count; i++) {
  struct host_buffer *b = &host_buffers[i];
  REQUIRE(!b->file.references && b->releases == 1 && list_empty(&b->dma.attachments));
  REQUIRE(b->maps == b->unmaps && b->attaches == b->detaches && b->pins == b->unpins);
  REQUIRE(!b->cpu && !b->dma.vmapping_counter && !b->resv.lock.base.held && b->resv.locks == b->resv.unlocks);
  REQUIRE(b->puts == b->gets + 1);
 }
 for (unsigned i = 0; i < ARRAY_SIZE(fd_table); i++) REQUIRE(!fd_table[i]);
 for (unsigned i = 0; i < ARRAY_SIZE(heaps); i++) REQUIRE(!heaps[i].refs);
 REQUIRE(!warnings);
}
int main(int argc, char **argv)
{
 REQUIRE(argc == 2); initialize_core(); const char *name = argv[1];
 if (!strncmp(name, "external-success-", 17)) external_success(name);
 else if (!strncmp(name, "external-invalid-", 17)) external_invalid(name);
 else if (!strncmp(name, "external-failure-", 17)) external_failure(name);
 else if (!strncmp(name, "internal-failure-", 17)) internal_failure(name);
 else if (!strncmp(name, "internal-success-", 17)) internal_success(name);
 else if (!strncmp(name, "two-workers-", 12)) two_workers(name);
 else if (!strcmp(name, "same-object-requeue-and-repeat-put")) same_object_requeue();
 else if (!strcmp(name, "video-meta-independent-offsets-and-pinned-objects")) meta_pair();
 else if (!strcmp(name, "internal-two-workers-wrong-owner-and-repeat-close")) internal_wrong_owner();
 else if (!strcmp(name, "pinned-tracker-overflow-no-wrap-or-ref-loss")) pinned_tracker_overflow();
 else if (!strcmp(name, "core-multiplane-pins-distinct-objects-driver-rejects-extra-plane")) core_multiplane_release();
 else REQUIRE(false);
 finished(); puts("ok"); return 0;
}
'''


TEST_CASES = tuple(
    "external-success-" + domain + "-" + kind + "-" + lifetime
    for domain in ("decode", "encode")
    for kind in ("input", "output", "input-meta", "output-meta")
    for lifetime in ("closed-fd", "reused-fd", "reused-fd-vb2-release-first")
) + tuple(
    "external-invalid-" + kind
    for kind in ("null-dbuf", "error-dbuf", "not-dmabuf", "zero-planes", "extra-planes",
                 "zero-length", "oversize-length", "oversize-payload", "offset-underflow", "invalid-type")
) + tuple(
    "external-failure-" + mapping + "-" + fault
    for mapping in ("normal", "delayed")
    for fault in ("buffer-pool", "tracker-pool", "map-pool", "attachment-alloc", "exporter-private",
                  "table-alloc", "sg-alloc", "attach-errno", "map-errno", "empty-sg", "invalid-iova")
) + tuple(
    "internal-failure-" + fault
    for fault in ("buffer-pool", "alloc-pool", "map-pool", "missing-heap", "heap-errno", "heap-null",
                  "attachment-alloc", "exporter-private", "table-alloc", "sg-alloc", "attach-errno",
                  "map-errno", "empty-sg", "invalid-iova")
) + tuple(
    "internal-success-" + kind
    for kind in ("normal-repeat-destroy", "secure-repeat-destroy", "second-owner-preserves-sizing",
                 "busy-map-retains-owner", "missing-allocation-retains-map", "cpu-end-error-releases-once")
) + (
    "external-success-decode-output-dynamic-reused-fd-vb2-release-first",
    "two-workers-shared-buffer-and-repeat-close", "two-workers-wrong-owner-no-cross-put",
    "same-object-requeue-and-repeat-put", "video-meta-independent-offsets-and-pinned-objects",
    "internal-two-workers-wrong-owner-and-repeat-close", "pinned-tracker-overflow-no-wrap-or-ref-loss",
    "core-multiplane-pins-distinct-objects-driver-rejects-extra-plane",
)


class VideoBufferOwnershipTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.files = {
            "driver": VIDC / "src/msm_vidc_driver.c",
            "memory": VIDC / "src/msm_vidc_memory.c",
            "import": VIDC / "src/msm_vidc_vb2.c",
            "internal": VIDC / "inc/msm_vidc_internal.h",
            "memory_header": VIDC / "inc/msm_vidc_memory.h",
            "driver_header": VIDC / "inc/msm_vidc_driver.h",
            "inst_header": VIDC / "inc/msm_vidc_inst.h",
            "vb2_core": KERNEL / "drivers/media/common/videobuf2/videobuf2-core.c",
            "vb2_header": KERNEL / "include/media/videobuf2-core.h",
            "dma_core": KERNEL / "drivers/dma-buf/dma-buf.c",
            "dma_header": KERNEL / "include/linux/dma-buf.h",
            "heap_core": KERNEL / "drivers/dma-buf/dma-heap.c",
            "heap_header": KERNEL / "include/uapi/linux/dma-heap.h",
            "direction": KERNEL / "include/linux/dma-direction.h",
            "dma_mapping": KERNEL / "include/linux/dma-mapping.h",
            "qcom_dma_mapping": KERNEL / "include/linux/qcom-dma-mapping.h",
            "gfp": KERNEL / "include/linux/gfp_types.h",
            "iosys": KERNEL / "include/linux/iosys-map.h",
            "test": Path(__file__).resolve(),
        }
        captured = {name: path.read_bytes() for name, path in cls.files.items()}
        text = {name: raw.decode() for name, raw in captured.items()}
        cls.source_hashes = {str(cls.files[name]): hashlib.sha256(raw).hexdigest() for name, raw in captured.items()}
        provenance = PROVENANCE[cls.__name__] = {
            "source_sha256": cls.source_hashes,
            "driver_source_sha256": cls.source_hashes[str(cls.files["driver"])],
            "internal_header_sha256": cls.source_hashes[str(cls.files["internal"])],
            "test_sha256": cls.source_hashes[str(cls.files["test"])],
            "production_function_sha256": {}, "production_declaration_sha256": {},
            "production_functions_compiled": [], "production_function_bodies_rewritten": False,
            "pinned_object_access": "vb2->planes[0].dbuf, same object supplied to the real VIDC attach callback",
            "plane_contract": "All four VIDC queues advertise exactly one plane; extra planes are rejected, never silently dropped",
            "reference_contract": "Each instance tracker owns one get_dma_buf reference; logical buffer and mapping claims use the unchanged tracker put",
            "old_video_suite_replayed": False, "kernel_or_module_built": False,
            "test_case_count": len(TEST_CASES), "unique_test_case_count": len(set(TEST_CASES)),
            "test_class_count": 1, "passed_cases": [], "failed_cases": {},
            "fresh_process_per_case": True, "sanitizers": ["address", "undefined"],
            "all_warnings_are_errors": True, "hardware_executed": False,
            "physical_dma_mapping_claimed": False, "firmware_readiness_claimed": False,
            "coverage_limitations": [
                "Host-only extracted source, not a built/shipped module, V4L2 ioctl session or physical video codec",
                "Heap exporter, allocation/file tables/file references and reservation locks are modeled OS boundaries",
                "Real Linux DMA-BUF get/put and attachment/map/unmap bodies run with separately tracked objects and allocated SG tables",
                "VB2 DMABUF prepare/release and VIDC attach/map/unmap/detach bodies run unchanged; initial user-plane fill is a host boundary",
                "IOVA addresses are distinct host identity tokens and establish no physical DMA, cache/IOMMU coherency or throughput",
                "Two workers are independent instances under deterministic interleaving, not a scheduler/race or same-instance locking test",
                "Repeated close exercises production buffer/pool cleanup entry points, not the complete filehandle/kref/workqueue close chain",
                "Cleanup failures use real memory_unmap refcount rejection/busy ownership and memory_free CPU-access error-after-release behavior",
                "Void DMA-BUF unmap/detach callbacks cannot report a kernel cleanup errno; fabricated DMA-engine failure is not injected",
                "All four one-plane queue types and metadata offsets are covered; unsupported extra-plane driver input is rejected",
                "Kernel primitive/core/instance layouts are partial host models; listed VIDC buffer/map/allocation/pool and VB2 plane/buffer declarations are source-exact",
                "No fence, HFI, firmware worker, probe/DT/IRQ, device access or software fallback is tested or changed",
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
            provenance["production_functions_compiled"].append({"path": str(cls.files[key]), "signature": signature, "line": line})
            chunks.append("\n#line " + str(line) + " " + json.dumps(str(cls.files[key]), ensure_ascii=False) + "\n" + body)

        for key, prefix in (
            ("direction", "enum dma_data_direction {"), ("iosys", "struct iosys_map {"),
            ("dma_header", "struct dma_buf_ops {"), ("dma_header", "struct dma_buf_attach_ops {"),
            ("dma_header", "struct dma_buf_attachment {"), ("vb2_header", "enum vb2_memory {"),
            ("vb2_header", "struct vb2_plane {"), ("vb2_header", "enum vb2_buffer_state {"),
            ("vb2_header", "struct vb2_buffer {"), ("vb2_header", "struct vb2_mem_ops {"),
            ("vb2_header", "struct vb2_ops {"), ("vb2_header", "struct vb2_buf_ops {"),
            ("internal", "enum msm_vidc_domain_type {"), ("internal", "enum msm_vidc_buffer_type {"),
            ("internal", "enum msm_vidc_buffer_region {"), ("internal", "enum msm_vidc_buffer_attributes {"),
            ("internal", "struct msm_vidc_alloc {"), ("internal", "struct msm_vidc_map {"),
            ("internal", "struct msm_vidc_buffer {"), ("internal", "struct msm_vidc_buffers {"),
            ("internal", "struct msm_vidc_mappings {"), ("internal", "struct msm_vidc_allocations {"),
            ("internal", "struct msm_vidc_sort {"), ("internal", "struct msm_vidc_timestamp {"),
            ("memory_header", "enum msm_memory_pool_type {"), ("memory_header", "struct msm_memory_dmabuf {"),
            ("memory_header", "struct msm_memory_pool {"), ("memory_header", "struct msm_memory_alloc_header {"),
            ("inst_header", "struct msm_vidc_buffers_info {"), ("inst_header", "struct msm_vidc_mappings_info {"),
            ("inst_header", "struct msm_vidc_allocations_info {"),
        ):
            if key == "vb2_header" and prefix == "struct vb2_plane {":
                for name in ("VB2_MAX_PLANES", "VB2_MAX_FRAME"):
                    fragment(key, name, macro(text[key], name))
            fragment(key, prefix, declaration(text[key], prefix))
        chunks.append("struct msm_vidc_inst;\n" + MODELS)
        fragment("import", "struct msm_vidc_vb2_import {", declaration(text["import"], "struct msm_vidc_vb2_import {"))
        for name in (
            "___GFP_IO", "___GFP_FS", "___GFP_DIRECT_RECLAIM", "___GFP_KSWAPD_RECLAIM", "__GFP_IO",
            "__GFP_FS", "__GFP_DIRECT_RECLAIM", "__GFP_KSWAPD_RECLAIM", "__GFP_RECLAIM", "GFP_KERNEL",
        ):
            fragment("gfp", name, macro(text["gfp"], name))
        for key, names in (
            ("dma_mapping", ("DMA_ATTR_SKIP_CPU_SYNC",)),
            ("qcom_dma_mapping", ("DMA_ATTR_DELAYED_UNMAP", "DMA_ATTR_SYS_CACHE")),
            ("internal", ("INPUT_MPLANE", "OUTPUT_MPLANE", "INPUT_META_PLANE", "OUTPUT_META_PLANE")),
            ("heap_header", ("DMA_HEAP_VALID_FD_FLAGS", "DMA_HEAP_VALID_HEAP_FLAGS")),
            ("inst_header", ("call_platform_op",)),
        ):
            for name in names:
                fragment(key, name, macro(text[key], name))
        for name in ("call_memop", "call_ptr_memop", "call_void_memop", "call_vb_qop", "call_void_vb_qop", "call_bufop"):
            fragment("vb2_core", name, macro(text["vb2_core"], name, last=True))
        for signature in ("struct msm_vidc_buffers *msm_vidc_get_buffers(",
                          "struct msm_vidc_mappings *msm_vidc_get_mappings(",
                          "struct msm_vidc_allocations *msm_vidc_get_allocations("):
            function("driver", signature)
        chunks.append('\n#line 1 "video_buffer_ownership_host_boundaries.c"\n' + BOUNDARIES)
        for signature in ("static inline bool iosys_map_is_equal(", "static inline bool iosys_map_is_null(",
                          "static inline bool iosys_map_is_set(", "static inline void iosys_map_clear("):
            function("iosys", signature)
        for signature in ("static inline void get_dma_buf(", "static inline bool dma_buf_is_dynamic(",
                          "static inline bool\ndma_buf_attachment_is_dynamic("):
            function("dma_header", signature)
        for signature in ("static void mangle_sg_table(", "static struct sg_table * __map_dma_buf(",
                          "static void __unmap_dma_buf(", "void dma_buf_unpin(", "void dma_buf_detach(",
                          "struct dma_buf_attachment *\ndma_buf_dynamic_attach(", "struct dma_buf_attachment *dma_buf_attach(",
                          "struct sg_table *dma_buf_map_attachment(", "struct sg_table *\ndma_buf_map_attachment_unlocked(",
                          "void dma_buf_unmap_attachment(", "void dma_buf_unmap_attachment_unlocked(",
                          "struct dma_buf *dma_buf_get(", "void dma_buf_put(",
                          "static int __dma_buf_begin_cpu_access(", "int dma_buf_begin_cpu_access(",
                          "int dma_buf_end_cpu_access(", "int dma_buf_vmap(", "int dma_buf_vmap_unlocked(",
                          "void dma_buf_vunmap(", "void dma_buf_vunmap_unlocked("):
            function("dma_core", signature)
        for signature in ("void dma_heap_buffer_free(", "struct dma_buf *dma_heap_buffer_alloc("):
            function("heap_core", signature)
        for signature in ("static inline bool is_decode_session(", "static inline bool is_encode_session(",
                          "static inline bool is_output_buffer(", "static inline bool is_internal_buffer(",
                          "static inline bool is_secure_region("):
            function("driver_header", signature)
        fragment("memory", "struct msm_vidc_buf_region_name {", declaration(text["memory"], "struct msm_vidc_buf_region_name {"))
        for signature in ("struct context_bank_info *get_context_bank(", "static bool is_non_secure_buffer(",
                          "int msm_vidc_memory_map(", "int msm_vidc_memory_unmap(",
                          "int msm_vidc_vmem_alloc(", "void msm_vidc_vmem_free(", "int msm_vidc_memory_alloc(",
                          "int msm_vidc_memory_free(", "void *msm_memory_alloc(", "void msm_memory_free(",
                          "void msm_vidc_memory_put_dmabuf(", "static void msm_vidc_destroy_pool_buffers(",
                          "void msm_memory_pools_deinit("):
            function("memory", signature)
        fragment("memory", "struct msm_vidc_type_size_name {", declaration(text["memory"], "struct msm_vidc_type_size_name {"))
        array_start = text["memory"].index("static struct msm_vidc_type_size_name buftype_size_name_arr[] = {")
        array_end = text["memory"].index("};", array_start) + 2
        fragment("memory", "buftype_size_name_arr", text["memory"][array_start:array_end] + "\n")
        function("memory", "int msm_memory_pools_init(")
        function("driver", "enum msm_vidc_buffer_type v4l2_type_to_driver(")
        # Only the 6.6 definition, not the legacy constant-token import branch.
        for signature in ("void *msm_vb2_attach_dmabuf(struct vb2_buffer *vb,", "void msm_vb2_detach_dmabuf(",
                          "int msm_vb2_map_dmabuf(", "void msm_vb2_unmap_dmabuf("):
            function("import", signature)
        chunks.append("\nstatic const struct vb2_mem_ops vb_mem_ops = { .attach_dmabuf = msm_vb2_attach_dmabuf, "
                      ".detach_dmabuf = msm_vb2_detach_dmabuf, .map_dmabuf = msm_vb2_map_dmabuf, .unmap_dmabuf = msm_vb2_unmap_dmabuf };\n")
        for signature in ("static void __vb2_plane_dmabuf_put(", "static void __vb2_buf_dmabuf_put(",
                          "static int __prepare_dmabuf("):
            function("vb2_core", signature)
        for signature in ("static struct dma_buf *msm_vidc_get_pinned_dmabuf(", "static int vb2_buffer_to_driver(",
                          "int msm_vidc_get_delayed_unmap(", "int msm_vidc_memory_unmap_completely(",
                          "int msm_vidc_unmap_buffers(", "int msm_vidc_unmap_driver_buf(", "int msm_vidc_map_driver_buf(",
                          "int msm_vidc_put_driver_buf(", "struct msm_vidc_buffer *msm_vidc_get_driver_buf(",
                          "struct msm_vidc_buffer *get_meta_buffer(", "int msm_vidc_create_internal_buffer(",
                          "int msm_vidc_destroy_internal_buffer("):
            function("driver", signature)
        source = "\n".join(chunks) + '\n#line 1 "video_buffer_ownership_host_cases.c"\n' + CASES
        provenance["compiled_fixture_sha256"] = hashlib.sha256(source.encode()).hexdigest()
        cls.tmp = tempfile.TemporaryDirectory(prefix="v65-video-buffer-", dir="/tmp/opencode")
        cls.addClassCleanup(cls.tmp.cleanup)
        cls.fixture = Path(cls.tmp.name) / "production.c"
        cls.fixture.write_text(source)
        cls.binary = Path(cls.tmp.name) / "production"
        # Kernel callbacks routinely retain unused formal parameters; bodies
        # stay unchanged and every other enabled warning is fatal.
        flags = ["-std=gnu11", "-g", "-O1", "-Wall", "-Wextra", "-Wno-unused-parameter", "-Werror", "-fsanitize=address,undefined",
                 "-fno-omit-frame-pointer", "-fno-sanitize-recover=all", "-fno-pie", "-no-pie"]
        hostcc = os.environ.get("HOSTCC", str(KERNEL.parent / "toolchains/clang-r510928/bin/clang"))
        provenance["hostcc"] = hostcc
        command = shlex.split(hostcc) + flags + [str(cls.fixture), "-o", str(cls.binary)]
        provenance["compile_command"] = command
        result = subprocess.run(command, capture_output=True, text=True, timeout=60)
        provenance["compile_returncode"] = result.returncode
        provenance["compile_stdout"] = result.stdout
        provenance["compile_stderr"] = result.stderr
        artifact = os.environ.get("VIDEO_BUFFER_ARTIFACT_DIR")
        if artifact:
            out = Path(artifact)
            if not out.is_dir():
                raise AssertionError("Caller-selected video artifact directory does not exist: " + str(out))
            with (out / "video-buffer-fixture.c").open("x") as f:
                f.write(source)
        if result.returncode:
            raise AssertionError("exact production bodies failed WERROR compilation:\n" + result.stderr)
        provenance["compiled_host_binary_sha256"] = hashlib.sha256(cls.binary.read_bytes()).hexdigest()
        if artifact:
            with (Path(artifact) / "video-buffer-fixture-host").open("xb") as f:
                f.write(cls.binary.read_bytes())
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
            raise AssertionError("video ownership fixture/source changed during " + phase + ": " + json.dumps(drift, ensure_ascii=False))

    @classmethod
    def tearDownClass(cls):
        cls.assert_source_snapshot("execution")

    def check(self, case):
        provenance = PROVENANCE[type(self).__name__]
        env = dict(os.environ, ASAN_OPTIONS="detect_leaks=1:abort_on_error=1", UBSAN_OPTIONS="halt_on_error=1:print_stacktrace=1")
        try:
            result = subprocess.run([str(self.binary), case], capture_output=True, text=True, timeout=15, env=env)
            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertEqual(result.stdout.strip(), "ok")
        except (AssertionError, subprocess.TimeoutExpired) as error:
            provenance["failed_cases"][case] = str(error)
            raise
        provenance["passed_cases"].append(case)


for _case in TEST_CASES:
    def _test(self, case=_case):
        self.check(case)
    setattr(VideoBufferOwnershipTests, "test_" + _case.replace("-", "_"), _test)


if __name__ == "__main__":
    program = unittest.main(exit=False, verbosity=2)
    summary = {
        "class_count": 1, "unique_case_count": len(set(TEST_CASES)),
        "tests_run": program.result.testsRun,
        "passed": program.result.wasSuccessful(),
        "failures": len(program.result.failures), "errors": len(program.result.errors),
        "provenance": PROVENANCE,
    }
    print("PROVENANCE " + json.dumps(summary, sort_keys=True, ensure_ascii=False))
    raise SystemExit(0 if summary["passed"] else 1)
