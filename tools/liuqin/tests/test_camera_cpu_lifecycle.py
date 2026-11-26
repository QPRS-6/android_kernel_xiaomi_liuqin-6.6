#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-only
"""HOST-ONLY camera CPU-map ownership, using actual production C bodies.

Compile the >=5.15 camera adapters and memory-manager paths together with the
unchanged Linux 6.6 DMA-BUF vmap/vunmap bodies and iosys_map helpers. Exporters,
CPU-access callbacks, allocation/FD ownership, SMMU, and OS locks are modeled;
this does not execute a camera module, access a device, or establish coherency
on hardware. Frozen pre-change functions only receive symbol/type aliases.

PROVENANCE hashes the bytes used to build the fixture, not a later reread of a
concurrently edited source. Source drift during compilation or execution is a
fixture/source incompatibility, not permission to change production code.
"""
import hashlib
import json
from pathlib import Path
import re
import unittest

from qseecom_test_support import KERNEL, NativeTest, production_function


CAMERA = KERNEL.parent / "android_kernel_xiaomi_sm8450-modules-6.6/qcom/opensource/camera-kernel"
FROZEN = Path("/tmp/opencode/v63-camera-build01/camera")
PROVENANCE = {}


def declaration(text, prefix):
    """Keep a production struct/enum declaration, including conditional fields."""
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
#define __iomem
#define IS_REACHABLE(x) 0
typedef uint32_t __u32;
typedef int32_t __s32;
typedef uint64_t __u64;
typedef uint64_t dma_addr_t;
struct dma_buf;
struct mutex { bool locked, destroyed; };
typedef struct { bool locked; } spinlock_t;
struct kref { unsigned count; };
typedef struct { int value; } atomic_t;
struct timespec64 { int64_t tv_sec; long tv_nsec; };
struct dma_resv { struct mutex lock; unsigned locks, unlocks; };
enum expected_guard { GUARD_NONE, GUARD_BUG, GUARD_RESV };
static enum expected_guard expected_guard;
static jmp_buf guard_target;
static unsigned bugs, missing_reservation, warnings, diagnostics, camera_warnings;
static unsigned stack_dumps, mutex_destroys;
static bool task_context = true;
static char events[4096];
static size_t event_count;
static void event(char c)
{ assert(event_count + 1 < sizeof(events)); events[event_count++] = c; }
static void host_bug(bool condition)
{
 if (!condition) return;
 bugs++;
 if (expected_guard == GUARD_BUG) longjmp(guard_target, 1);
 fputs("unexpected production BUG_ON\n", stderr); abort();
}
#define BUG_ON(x) host_bug(!!(x))
#define WARN_ON(x) ((x) ? (warnings++, true) : false)
#define WARN_ON_ONCE(x) WARN_ON(x)
#define CAM_MEM 0
#define CAM_ERR(...) ((void)diagnostics++)
#define CAM_WARN(...) ((void)camera_warnings++)
#define CAM_DBG(...) ((void)0)
#define ATOMIC_INIT(v) { (v) }
#define container_of(p, t, m) ((t *)((char *)(p) - offsetof(t, m)))
#define ARRAY_SIZE(a) (sizeof(a) / sizeof((a)[0]))
#define DMA_BIDIRECTIONAL 0
#define DMA_TO_DEVICE 1
#define DMA_FROM_DEVICE 2
#define O_CLOEXEC 02000000
#define CAM_MEM_SHARED_BUFFER_PAD_4K (4 * 1024)
static int atomic_read(const atomic_t *a) { return a->value; }
static bool in_task(void) { return task_context; }
static void dump_stack(void) { stack_dumps++; }
static void mutex_lock(struct mutex *m)
{ assert(!m->locked && !m->destroyed); m->locked = true; }
static void mutex_unlock(struct mutex *m)
{ assert(m->locked && !m->destroyed); m->locked = false; }
static void mutex_destroy(struct mutex *m)
{ assert(!m->locked && !m->destroyed); m->destroyed = true; mutex_destroys++; }
static void spin_lock(spinlock_t *s) { assert(!s->locked); s->locked = true; }
static void spin_unlock(spinlock_t *s) { assert(s->locked); s->locked = false; }
static void spin_lock_bh(spinlock_t *s) { spin_lock(s); }
static void spin_unlock_bh(spinlock_t *s) { spin_unlock(s); }
static void dma_resv_assert_held(struct dma_resv *r)
{
 if (r->lock.locked) return;
 missing_reservation++;
 if (expected_guard == GUARD_RESV) longjmp(guard_target, 1);
 fputs("unexpected missing production reservation lock\n", stderr); abort();
}
static int dma_resv_lock(struct dma_resv *r, void *ctx)
{ assert(!ctx); mutex_lock(&r->lock); r->locks++; event('L'); return 0; }
static void dma_resv_unlock(struct dma_resv *r)
{ r->unlocks++; event('U'); mutex_unlock(&r->lock); }
static void kref_init(struct kref *k) { k->count = 1; }
static unsigned kref_read(const struct kref *k) { return k->count; }
static bool kref_get_unless_zero(struct kref *k)
{ if (!k->count) return false; assert(k->count < UINT_MAX); k->count++; return true; }
static int kref_put(struct kref *k, void (*release)(struct kref *))
{ assert(k->count); if (--k->count) return 0; release(k); return 1; }
#define BITS_PER_LONG (sizeof(unsigned long) * CHAR_BIT)
static bool test_bit(size_t bit, const void *storage)
{ const unsigned long *p = storage; return !!(p[bit / BITS_PER_LONG] & (1UL << (bit % BITS_PER_LONG))); }
static void set_bit(size_t bit, void *storage)
{ unsigned long *p = storage; p[bit / BITS_PER_LONG] |= 1UL << (bit % BITS_PER_LONG); }
static void clear_bit(size_t bit, void *storage)
{ unsigned long *p = storage; p[bit / BITS_PER_LONG] &= ~(1UL << (bit % BITS_PER_LONG)); }
static void bitmap_zero(void *storage, size_t bits)
{ memset(storage, 0, ((bits + BITS_PER_LONG - 1) / BITS_PER_LONG) * sizeof(unsigned long)); }
static size_t find_first_zero_bit(const void *storage, size_t bits)
{ for (size_t i = 0; i < bits; i++) if (!test_bit(i, storage)) return i; return bits; }
static void ktime_get_real_ts64(struct timespec64 *t) { t->tv_sec = 0; t->tv_nsec = 0; }
#define do_div(n, base) ({ unsigned remainder = (n) % (base); (n) /= (base); remainder; })
'''

CORE_TYPES = r'''
struct file { struct dma_buf *dma_buf; };
struct dma_buf_ops {
 int (*vmap)(struct dma_buf *, struct iosys_map *);
 void (*vunmap)(struct dma_buf *, struct iosys_map *);
};
struct dma_buf {
 struct dma_resv *resv;
 const struct dma_buf_ops *ops;
 unsigned vmapping_counter;
 struct iosys_map vmap_ptr;
 size_t size;
 unsigned cpu_accesses, references;
 struct file *file;
};
int dma_buf_vmap(struct dma_buf *, struct iosys_map *);
int dma_buf_vmap_unlocked(struct dma_buf *, struct iosys_map *);
void dma_buf_vunmap(struct dma_buf *, struct iosys_map *);
void dma_buf_vunmap_unlocked(struct dma_buf *, struct iosys_map *);
/* Handle encoding is a shim: preserve bits, not the signed -1 FD shift UB. */
#define GET_MEM_HANDLE(idx, fd) (((uint32_t)(idx) & CAM_MEM_MGR_HDL_IDX_MASK) | \
 ((uint32_t)(fd) << (CAM_MEM_MGR_HDL_FD_END_POS - CAM_MEM_MGR_HDL_FD_SIZE)))
'''

BOUNDARIES = r'''
static unsigned char ram[4096];
static struct cam_mem_table tbl;
static atomic_t cam_mem_mgr_state = ATOMIC_INIT(CAM_MEM_MGR_INITIALIZED);
static unsigned long slot_bitmap[(CAM_MEM_BUFQ_MAX + BITS_PER_LONG - 1) / BITS_PER_LONG];
static struct dma_buf *active_buffer;
static unsigned exporter_maps, exporter_unmaps, begins, ends;
static unsigned allocations, buffer_gets, buffer_puts, frees;
static unsigned fd_reserve_calls, fd_installs, fd_unused_puts, fd_closes;
static unsigned reserve_buffer_gets, reserve_fd_installs;
static unsigned hw_maps, hw_unmaps, hardware_refs, reservations, releases;
static int map_error, begin_error, end_error, alloc_error, fd_error, hw_error, hw_unmap_error, release_error;
static enum cam_smmu_mapping_client hardware_client;
static int reserved_fd = -1, owned_fd = -1;
static bool iomem_map, require_live_map_at_end, sequential_end_errors;
static int later_end_error;
static const struct iosys_map *end_mapping;
static void resource_contract(bool condition, const char *contract)
{
 if (condition) return;
 fprintf(stderr, "resource contract %s: refs=%u installed_fd=%d reserved_fd=%d core_vmaps=%u cpu_accesses=%u "
  "hw_refs=%u maps=%u unmaps=%u begins=%u ends=%u puts=%u frees=%u diagnostics=%u\n",
  contract, active_buffer->references, owned_fd, reserved_fd, active_buffer->vmapping_counter,
  active_buffer->cpu_accesses, hardware_refs, hw_maps, hw_unmaps, begins, ends,
  buffer_puts, frees, diagnostics);
 assert(condition);
}
static int export_vmap(struct dma_buf *b, struct iosys_map *m)
{
 dma_resv_assert_held(b->resv); exporter_maps++; event('M');
 /* An exporter may touch its output even when it returns an errno. */
 if (iomem_map) iosys_map_set_vaddr_iomem(m, ram);
 else iosys_map_set_vaddr(m, ram);
 return map_error;
}
static void export_vunmap(struct dma_buf *b, struct iosys_map *m)
{
 dma_resv_assert_held(b->resv);
 assert(iosys_map_is_equal(m, &b->vmap_ptr));
 exporter_unmaps++; event('V');
}
static const struct dma_buf_ops exporter = { export_vmap, export_vunmap };
static const struct dma_buf_ops no_vmap_exporter = { 0 };
static int dma_buf_begin_cpu_access(struct dma_buf *b, int direction)
{
 assert(b == active_buffer && direction == DMA_BIDIRECTIONAL);
 assert(!b->resv->lock.locked); begins++; event('B');
 if (reserved_fd != -1) assert(b->references == 1 && owned_fd == -1 &&
  fd_installs == reserve_fd_installs && buffer_gets == reserve_buffer_gets);
 if (begin_error) return begin_error;
 b->cpu_accesses++; return 0;
}
static int dma_buf_end_cpu_access(struct dma_buf *b, int direction)
{
 assert(b == active_buffer && direction == DMA_BIDIRECTIONAL);
 assert(!b->resv->lock.locked && b->cpu_accesses); ends++; event('E');
 if (require_live_map_at_end) {
  assert(b->vmapping_counter && iosys_map_is_set(&b->vmap_ptr));
  if (end_mapping) assert(iosys_map_is_equal(end_mapping, &b->vmap_ptr));
 }
 /* Count the paired end attempt even if the modeled exporter reports error. */
 b->cpu_accesses--; return sequential_end_errors && ends > 1 ? later_end_error : end_error;
}
static int cam_mem_util_get_dma_buf(size_t len, uint32_t flags,
 struct dma_buf **out, unsigned long *ino)
{
 (void)flags; allocations++; event('A');
 if (alloc_error) return alloc_error;
 assert(len == sizeof(ram) && !active_buffer->references);
 assert(!active_buffer->vmapping_counter && !active_buffer->cpu_accesses);
 active_buffer->references = 1; *out = active_buffer; *ino = 77; return 0;
}
static void get_dma_buf(struct dma_buf *b)
{ assert(b == active_buffer && b->references); buffer_gets++; b->references++; event('G'); }
/* Reserving a descriptor neither publishes a file nor takes a buffer ref. */
static int get_unused_fd_flags(int flags)
{
 assert(flags == O_CLOEXEC && reserved_fd == -1 && owned_fd == -1);
 assert(active_buffer->references == 1 && !active_buffer->vmapping_counter && !active_buffer->cpu_accesses);
 assert(!hardware_refs && !active_buffer->resv->lock.locked);
 fd_reserve_calls++; event('F'); if (fd_error) return fd_error;
 reserve_buffer_gets = buffer_gets; reserve_fd_installs = fd_installs;
 reserved_fd = 11; return reserved_fd;
}
static void put_unused_fd(unsigned int fd)
{
 assert(reserved_fd == 11 && fd == (unsigned int)reserved_fd && owned_fd == -1);
 assert(active_buffer->references == 1 && !active_buffer->resv->lock.locked);
 reserved_fd = -1; fd_unused_puts++; event('f');
}
static void fd_install(unsigned int fd, struct file *file)
{
 assert(reserved_fd == 11 && fd == (unsigned int)reserved_fd && owned_fd == -1);
 assert(file == active_buffer->file && file->dma_buf == active_buffer);
 assert(active_buffer->references == 2 && !active_buffer->resv->lock.locked);
 assert(buffer_gets == reserve_buffer_gets + 1 && fd_installs == reserve_fd_installs);
 struct cam_mem_buf_queue *q = &tbl.bufq[1];
 assert(q->active && q->q_lock.locked && q->dma_buf == active_buffer && q->fd == (int)fd);
 if (q->flags & CAM_MEM_FLAG_KMD_ACCESS) {
  assert(active_buffer->vmapping_counter == 1 && active_buffer->cpu_accesses == 1);
  assert(q->kmdvaddr == (uintptr_t)ram && iosys_map_is_equal(&q->cpu_map, &active_buffer->vmap_ptr));
 } else assert(!active_buffer->vmapping_counter && !active_buffer->cpu_accesses && iosys_map_is_null(&q->cpu_map));
 if (q->flags & (CAM_MEM_FLAG_HW_READ_WRITE | CAM_MEM_FLAG_HW_SHARED_ACCESS | CAM_MEM_FLAG_PROTECTED_MODE))
  assert(hardware_refs == (unsigned)q->num_hdl);
 else assert(!hardware_refs);
 assert(!map_error && !begin_error && !hw_error);
 owned_fd = reserved_fd; reserved_fd = -1; fd_installs++; event('I');
}
static void dma_buf_put(struct dma_buf *b)
{
 assert(b == active_buffer && b->references && !b->resv->lock.locked);
 buffer_puts++; event('P');
 if (!--b->references) {
  assert(!b->vmapping_counter && !b->cpu_accesses && !hardware_refs);
  assert(iosys_map_is_null(&b->vmap_ptr)); frees++;
 }
}
static void close_modeled_fd(void)
{ assert(owned_fd == 11 && reserved_fd == -1); owned_fd = -1; fd_closes++; dma_buf_put(active_buffer); }
static void cam_mem_mgr_print_tbl(void) { }
static bool cam_smmu_is_expanded_memory(void) { return false; }
static bool cam_smmu_supports_shared_region(int handle) { (void)handle; return false; }
static int host_hw_map(int handle, struct dma_buf *b, dma_addr_t *iova,
 size_t *len, enum cam_smmu_region_id region, enum cam_smmu_mapping_client client)
{
 assert(handle == 7 && b == active_buffer && b->references && !b->resv->lock.locked);
 assert(region == CAM_SMMU_REGION_IO || region == CAM_SMMU_REGION_SHARED);
 hw_maps++; event('H'); if (hw_error) return hw_error;
 assert(!hardware_refs || hardware_client == client); hardware_client = client;
 hardware_refs++; *iova = 0x10000; *len = b->size; return 0;
}
static int cam_smmu_map_kernel_iova(int handle, struct dma_buf *b,
 enum cam_smmu_map_dir direction, dma_addr_t *iova, size_t *len,
 enum cam_smmu_region_id region)
{ assert(direction == CAM_SMMU_MAP_RW); return host_hw_map(handle, b, iova, len, region, CAM_SMMU_MAPPING_KERNEL); }
static int cam_smmu_map_user_iova(int handle, int fd, struct dma_buf *b,
 bool delayed, enum cam_smmu_map_dir direction, dma_addr_t *iova, size_t *len,
 enum cam_smmu_region_id region, bool internal)
{ assert(fd >= 0 && (fd == reserved_fd || fd == owned_fd) && !delayed && direction == DMA_BIDIRECTIONAL && internal);
 if (fd == reserved_fd) assert(b->references == 1 && owned_fd == -1 && fd_installs == reserve_fd_installs);
 return host_hw_map(handle, b, iova, len, region, CAM_SMMU_MAPPING_USER); }
static int host_hw_unmap(int handle, struct dma_buf *b, enum cam_smmu_region_id region,
 enum cam_smmu_mapping_client client)
{
 assert(handle == 7 && b == active_buffer && hardware_refs && !b->resv->lock.locked);
 assert(region == CAM_SMMU_REGION_IO || region == CAM_SMMU_REGION_SHARED);
 assert(hardware_client == client); hw_unmaps++; event('h');
 if (hw_unmap_error) return hw_unmap_error;
 hardware_refs--; return 0;
}
static int cam_smmu_unmap_kernel_iova(int handle, struct dma_buf *b, enum cam_smmu_region_id region)
{ return host_hw_unmap(handle, b, region, CAM_SMMU_MAPPING_KERNEL); }
static int cam_smmu_unmap_user_iova(int handle, int fd, struct dma_buf *b, enum cam_smmu_region_id region)
{ resource_contract(fd >= 0 && (fd == reserved_fd || fd == owned_fd), "user-unmap-valid-reserved-or-installed-fd");
 return host_hw_unmap(handle, b, region, CAM_SMMU_MAPPING_USER); }
static int cam_smmu_map_stage2_iova(int handle, int fd, struct dma_buf *b,
 int direction, dma_addr_t *iova, size_t *len)
{ (void)handle; (void)fd; (void)b; (void)direction; (void)iova; (void)len; assert(0); return -EINVAL; }
static int cam_smmu_unmap_stage2_iova(int handle, int fd, struct dma_buf *b)
{ (void)handle; (void)fd; (void)b; assert(0); return -EINVAL; }
static int cam_smmu_reserve_buf_region(enum cam_smmu_region_id region,
 int32_t handle, struct dma_buf *b, dma_addr_t *iova, size_t *len)
{
 assert(handle == 7 && b == active_buffer && b->references && !b->resv->lock.locked);
 assert(region == CAM_SMMU_REGION_SECHEAP || region == CAM_SMMU_REGION_FWUNCACHED);
 reservations++; event('R'); if (hw_error) return hw_error;
 hardware_refs++; *iova = 0x20000; *len = b->size; return 0;
}
static int cam_smmu_release_buf_region(enum cam_smmu_region_id region, int32_t handle)
{
 assert(handle == 7 && hardware_refs && !active_buffer->resv->lock.locked);
 assert(region == CAM_SMMU_REGION_SECHEAP || region == CAM_SMMU_REGION_FWUNCACHED);
 releases++; event('r'); if (release_error) return release_error;
 hardware_refs--; return 0;
}
'''

CASES = r'''
static bool is_case(const char *name, const char *expected) { return !strcmp(name, expected); }
static void initialize_table(void)
{
 tbl.bitmap = slot_bitmap; tbl.bits = CAM_MEM_BUFQ_MAX; set_bit(0, slot_bitmap);
 for (int i = 1; i < CAM_MEM_BUFQ_MAX; i++) { tbl.bufq[i].fd = -1; tbl.bufq[i].buf_handle = -1; }
 active_buffer->references = 0;
}
static void exhaust_slots(void) { memset(slot_bitmap, 0xff, sizeof(slot_bitmap)); }
static void no_active_queues(void)
{
 for (int i = 1; i < CAM_MEM_BUFQ_MAX; i++) {
  assert(!tbl.bufq[i].active && !tbl.bufq[i].q_lock.locked && !tbl.bufq[i].idx_lock.locked);
  assert(iosys_map_is_null(&tbl.bufq[i].cpu_map));
 }
}
static struct cam_mem_buf_queue *check_transferred_map(uint32_t handle)
{
 int idx = CAM_MEM_MGR_GET_HDL_IDX(handle); assert(idx == 1);
 struct cam_mem_buf_queue *q = &tbl.bufq[idx];
 assert(q->active && q->dma_buf == active_buffer && q->kmdvaddr == (uintptr_t)ram);
 assert(!q->cpu_map.is_iomem && iosys_map_is_equal(&q->cpu_map, &active_buffer->vmap_ptr));
 assert(active_buffer->vmapping_counter == 1 && active_buffer->cpu_accesses == 1);
 assert(exporter_maps == 1 && !exporter_unmaps && begins == 1 && !ends);
 end_mapping = &q->cpu_map; return q;
}
int main(int argc, char **argv)
{
 assert(argc == 2); const char *name = argv[1];
 /* Static storage keeps deliberate guard longjmps free of indeterminate locals. */
 static struct dma_resv resv;
 static struct dma_buf b;
 static struct file buffer_file;
 static struct iosys_map map, other;
 static uintptr_t va;
 static size_t len;
 b.resv = &resv; b.ops = &exporter; b.size = sizeof(ram); b.references = 1;
 buffer_file.dma_buf = &b; b.file = &buffer_file;
 active_buffer = &b; va = 123; len = 123;
 bool allocator_case = !strncmp(name, "request-", 8) || !strncmp(name, "alloc-", 6) || !strncmp(name, "reserve-", 8);
 if (allocator_case) initialize_table();

 if (is_case(name, "compat-map-preserved-until-put")) {
  assert(!cam_compat_util_get_dmabuf_va(&b, &map, &va));
  assert(va == (uintptr_t)ram && !map.is_iomem && iosys_map_is_equal(&map, &b.vmap_ptr));
  assert(b.vmapping_counter == 1 && !begins && !ends);
  cam_compat_util_put_dmabuf_va(&b, &map);
  assert(iosys_map_is_null(&map) && !map.is_iomem && !b.vmapping_counter);
  assert(!strcmp(events, "LMULVU"));
 } else if (is_case(name, "cpu-map-invalid-arguments")) {
  assert(cam_mem_util_map_cpu_va(NULL, &map, &va, &len) == -EINVAL);
  assert(cam_mem_util_map_cpu_va(&b, NULL, &va, &len) == -EINVAL);
  assert(cam_mem_util_map_cpu_va(&b, &map, NULL, &len) == -EINVAL);
  assert(cam_mem_util_map_cpu_va(&b, &map, &va, NULL) == -EINVAL);
  assert(!begins && !ends && !resv.locks && !exporter_maps);
 } else if (is_case(name, "cpu-unmap-invalid-arguments")) {
  assert(cam_mem_util_unmap_cpu_va(NULL, &map) == -EINVAL);
  assert(cam_mem_util_unmap_cpu_va(&b, NULL) == -EINVAL);
  assert(cam_mem_util_unmap_cpu_va(&b, &map) == -EINVAL);
  iosys_map_set_vaddr_iomem(&map, NULL);
  assert(cam_mem_util_unmap_cpu_va(&b, &map) == -EINVAL);
  iosys_map_clear(&map); assert(!ends && !resv.locks && diagnostics == 4);
 } else if (!strncmp(name, "cpu-map-fail-", 13)) {
  int expected = -EACCES;
  if (is_case(name, "cpu-map-fail-no-vmap")) { b.ops = &no_vmap_exporter; expected = -EINVAL; }
  else if (is_case(name, "cpu-map-fail-begin")) { begin_error = -EINTR; expected = -EINTR; }
  else if (is_case(name, "cpu-map-fail-iomem") || is_case(name, "cpu-map-fail-iomem-end-error")) {
   iomem_map = true; expected = -EOPNOTSUPP;
  } else map_error = -EACCES;
  if (is_case(name, "cpu-map-fail-exporter-end-error") || is_case(name, "cpu-map-fail-iomem-end-error")) end_error = -EIO;
  iosys_map_set_vaddr_iomem(&map, ram + 8);
  assert(cam_mem_util_map_cpu_va(&b, &map, &va, &len) == expected);
  assert(!va && !len && iosys_map_is_null(&map) && !map.is_iomem);
  assert(begins == 1 && ends == (begin_error ? 0 : 1));
  assert(!b.vmapping_counter && !b.cpu_accesses && iosys_map_is_null(&b.vmap_ptr));
  assert(diagnostics == (end_error ? 2U : 1U));
  assert(warnings == (map_error ? 1U : 0U));
  if (iomem_map) assert(exporter_maps == 1 && exporter_unmaps == 1 && !strcmp(events, "BLMULVUE"));
  else if (map_error) assert(exporter_maps == 1 && !exporter_unmaps && !strcmp(events, "BLMUE"));
  else if (begin_error) assert(!exporter_maps && !resv.locks && !strcmp(events, "B"));
  else assert(!exporter_maps && !strcmp(events, "BLUE"));
 } else if (is_case(name, "cpu-iomem-rejection-keeps-other-core-ref")) {
  iomem_map = true; assert(!dma_buf_vmap_unlocked(&b, &other));
  assert(other.is_iomem && b.vmapping_counter == 1);
  assert(cam_mem_util_map_cpu_va(&b, &map, &va, &len) == -EOPNOTSUPP);
  assert(!va && !len && iosys_map_is_null(&map));
  assert(b.vmapping_counter == 1 && iosys_map_is_equal(&other, &b.vmap_ptr));
  assert(exporter_maps == 1 && !exporter_unmaps && begins == 1 && ends == 1 && !b.cpu_accesses);
  dma_buf_vunmap_unlocked(&b, &other);
 } else if (!strncmp(name, "cpu-", 4)) {
  assert(!cam_mem_util_map_cpu_va(&b, &map, &va, &len));
  assert(va == (uintptr_t)ram && len == sizeof(ram) && iosys_map_is_equal(&map, &b.vmap_ptr));
  require_live_map_at_end = true; end_mapping = &map;
  if (is_case(name, "cpu-duplicate-begin-failure-keeps-first")) {
   begin_error = -EINTR;
   assert(cam_mem_util_map_cpu_va(&b, &other, &va, &len) == -EINTR);
   assert(!va && !len && iosys_map_is_null(&other));
   assert(b.vmapping_counter == 1 && b.cpu_accesses == 1 && !ends && exporter_maps == 1);
   begin_error = 0; assert(!cam_mem_util_unmap_cpu_va(&b, &map));
   assert(begins == 2 && ends == 1);
  } else if (is_case(name, "cpu-duplicate-core-refs") || is_case(name, "cpu-duplicate-end-error-keeps-other")) {
   assert(!cam_mem_util_map_cpu_va(&b, &other, &va, &len));
   assert(iosys_map_is_equal(&other, &map) && b.vmapping_counter == 2 && b.cpu_accesses == 2);
   assert(exporter_maps == 1 && !exporter_unmaps);
   if (is_case(name, "cpu-duplicate-end-error-keeps-other")) end_error = -EIO;
   assert(cam_mem_util_unmap_cpu_va(&b, &map) == end_error);
   assert(iosys_map_is_null(&map) && !map.is_iomem && b.vmapping_counter == 1 && b.cpu_accesses == 1);
   assert(!exporter_unmaps && iosys_map_is_equal(&other, &b.vmap_ptr));
   end_error = 0; end_mapping = &other; assert(!cam_mem_util_unmap_cpu_va(&b, &other));
   assert(begins == 2 && ends == 2 && exporter_unmaps == 1);
  } else {
   if (is_case(name, "cpu-end-error-still-paired")) end_error = -EIO;
   assert(cam_mem_util_unmap_cpu_va(&b, &map) == end_error);
   assert(iosys_map_is_null(&map) && !map.is_iomem && exporter_unmaps == 1);
   assert(begins == 1 && ends == 1 && !strcmp(events, "BLMUELVU"));
   if (end_error) assert(diagnostics == 1);
   if (is_case(name, "cpu-double-unmap-rejected-before-core")) {
    assert(cam_mem_util_unmap_cpu_va(&b, &map) == -EINVAL);
    assert(ends == 1 && exporter_unmaps == 1 && resv.locks == 2 && diagnostics == 1);
   }
  }
 } else if (is_case(name, "old-map-missing-reservation")) {
  expected_guard = GUARD_RESV;
  if (!setjmp(guard_target)) { old_cam_mem_util_map_cpu_va(&b, &va, &len); assert(0); }
  expected_guard = GUARD_NONE;
  assert(missing_reservation == 1 && begins == 1 && !ends && b.cpu_accesses == 1);
  assert(!b.vmapping_counter && !exporter_maps && !resv.locks);
  assert(!dma_buf_end_cpu_access(&b, DMA_BIDIRECTIONAL));
 } else if (is_case(name, "old-unmap-missing-reservation")) {
  assert(!dma_buf_begin_cpu_access(&b, DMA_BIDIRECTIONAL));
  assert(!dma_buf_vmap_unlocked(&b, &map)); va = (uintptr_t)map.vaddr;
  expected_guard = GUARD_RESV;
  if (!setjmp(guard_target)) { old_cam_mem_util_unmap_cpu_va(&b, va); assert(0); }
  expected_guard = GUARD_NONE;
  assert(missing_reservation == 1 && !ends && b.cpu_accesses == 1 && b.vmapping_counter == 1 && !exporter_unmaps);
  require_live_map_at_end = true; end_mapping = &map;
  assert(!cam_mem_util_unmap_cpu_va(&b, &map));
 } else if (is_case(name, "old-iomem-kind-loss-core-bug")) {
  iomem_map = true; dma_resv_lock(&resv, NULL);
  assert(!old_cam_compat_util_get_dmabuf_va(&b, &va));
  map = b.vmap_ptr; assert(map.is_iomem && va == (uintptr_t)map.vaddr_iomem);
  expected_guard = GUARD_BUG;
  if (!setjmp(guard_target)) { old_cam_compat_util_put_dmabuf_va(&b, (void *)va); assert(0); }
  expected_guard = GUARD_NONE;
  assert(bugs == 1 && !missing_reservation && b.vmapping_counter == 1 && !exporter_unmaps);
  dma_buf_vunmap(&b, &map); dma_resv_unlock(&resv);
 } else if (!strncmp(name, "core-", 5)) {
  if (is_case(name, "core-locked-entry-points-no-recursion")) {
   dma_resv_lock(&resv, NULL); assert(!dma_buf_vmap(&b, &map));
   dma_buf_vunmap(&b, &map); dma_resv_unlock(&resv);
   assert(resv.locks == 1 && exporter_maps == 1 && exporter_unmaps == 1);
  } else if (is_case(name, "core-vmap-requires-reservation")) {
   expected_guard = GUARD_RESV;
   if (!setjmp(guard_target)) { dma_buf_vmap(&b, &map); assert(0); }
   expected_guard = GUARD_NONE; assert(missing_reservation == 1 && !b.vmapping_counter && !exporter_maps);
  } else if (is_case(name, "core-vunmap-requires-reservation")) {
   assert(!dma_buf_vmap_unlocked(&b, &map)); expected_guard = GUARD_RESV;
   if (!setjmp(guard_target)) { dma_buf_vunmap(&b, &map); assert(0); }
   expected_guard = GUARD_NONE; assert(missing_reservation == 1 && b.vmapping_counter == 1 && !exporter_unmaps);
   dma_buf_vunmap_unlocked(&b, &map);
  } else if (is_case(name, "core-vmap-stale-cache-bug") || is_case(name, "core-vmap-null-ref-bug")) {
   if (is_case(name, "core-vmap-stale-cache-bug")) iosys_map_set_vaddr(&b.vmap_ptr, ram);
   else b.vmapping_counter = 1;
   expected_guard = GUARD_BUG;
   if (!setjmp(guard_target)) { dma_buf_vmap_unlocked(&b, &map); assert(0); }
   expected_guard = GUARD_NONE; assert(bugs == 1 && !exporter_maps && resv.lock.locked);
   assert(iosys_map_is_null(&map));
   if (is_case(name, "core-vmap-null-ref-bug")) assert(b.vmapping_counter == 2);
   else assert(!b.vmapping_counter);
   b.vmapping_counter = 0; iosys_map_clear(&b.vmap_ptr); dma_resv_unlock(&resv);
  } else {
   if (!is_case(name, "core-vunmap-null-cache-bug")) assert(!dma_buf_vmap_unlocked(&b, &map));
   other = map;
   if (is_case(name, "core-vunmap-wrong-address-bug")) iosys_map_set_vaddr(&other, ram + 8);
   else if (is_case(name, "core-vunmap-wrong-kind-bug")) iosys_map_set_vaddr_iomem(&other, ram);
   else if (is_case(name, "core-vunmap-zero-ref-bug")) b.vmapping_counter = 0;
   else assert(is_case(name, "core-vunmap-null-cache-bug"));
   expected_guard = GUARD_BUG;
   if (!setjmp(guard_target)) { dma_buf_vunmap_unlocked(&b, &other); assert(0); }
   expected_guard = GUARD_NONE; assert(bugs == 1 && !exporter_unmaps && resv.lock.locked);
   if (is_case(name, "core-vunmap-null-cache-bug")) assert(!b.vmapping_counter);
   else { if (is_case(name, "core-vunmap-zero-ref-bug")) b.vmapping_counter = 1;
    else assert(b.vmapping_counter == 1); dma_buf_vunmap(&b, &map); }
   dma_resv_unlock(&resv);
  }
 } else if (!strncmp(name, "request-", 8)) {
  struct cam_mem_mgr_request_desc in = { .size = sizeof(ram), .smmu_hdl = 7, .flags = CAM_MEM_FLAG_HW_SHARED_ACCESS };
  struct cam_mem_mgr_memory_desc out = { 0 }; int expected = 0;
  if (is_case(name, "request-allocator-error")) { alloc_error = -ENOMEM; expected = -ENOMEM; }
  if (is_case(name, "request-exporter-error")) { map_error = -EACCES; expected = -EACCES; }
  if (is_case(name, "request-begin-error")) { begin_error = -EINTR; expected = -EINTR; }
  if (is_case(name, "request-iomem-rejected")) { iomem_map = true; expected = -EOPNOTSUPP; }
  if (is_case(name, "request-invalid-smmu-unwinds")) { in.smmu_hdl = 0; expected = -EINVAL; }
  if (is_case(name, "request-smmu-error-unwinds") || is_case(name, "request-smmu-and-end-error-keeps-primary")) {
   hw_error = -EACCES; expected = -EACCES;
  }
  if (is_case(name, "request-smmu-and-end-error-keeps-primary")) end_error = -EIO;
  if (is_case(name, "request-slots-exhausted-unwinds")) { exhaust_slots(); expected = -ENOMEM; }
  require_live_map_at_end = !map_error && !begin_error && !iomem_map && b.ops == &exporter;
  assert(cam_mem_mgr_request_mem(&in, &out) == expected);
  if (expected) {
   no_active_queues(); assert(!b.references && !b.vmapping_counter && !b.cpu_accesses && !hardware_refs);
   assert(ends == ((alloc_error || begin_error) ? 0U : 1U));
   if (is_case(name, "request-slots-exhausted-unwinds")) assert(hw_maps == 1 && hw_unmaps == 1);
   if (end_error) assert(diagnostics == 2 && exporter_unmaps == 1);
  } else {
   check_transferred_map(out.mem_handle);
   assert(out.kva == (uintptr_t)ram && out.len == sizeof(ram) && out.region == CAM_SMMU_REGION_SHARED);
   if (is_case(name, "request-release-end-error-still-paired") ||
       is_case(name, "request-cleanup-kernel-client-end-error")) end_error = -EIO;
   if (is_case(name, "request-cleanup-kernel-client") ||
       is_case(name, "request-cleanup-kernel-client-end-error")) {
    int cleanup_rc = cam_mem_mgr_cleanup_table();
    if (cleanup_rc != end_error) fprintf(stderr, "cleanup rc=%d expected=%d\n", cleanup_rc, end_error);
    resource_contract(cleanup_rc == end_error, "removal-cleanup-reports-cpu-end-error");
    assert(mutex_destroys == CAM_MEM_BUFQ_MAX - 1 && test_bit(0, slot_bitmap));
   } else assert(!cam_mem_mgr_release_mem(&out));
   no_active_queues();
   assert(!b.references && begins == ends && exporter_unmaps == 1 && hw_maps == hw_unmaps);
   if (end_error) assert(diagnostics >= 1);
   if (is_case(name, "request-release-twice-no-double-put")) {
    unsigned old_puts = buffer_puts; assert(!cam_mem_mgr_release_mem(&out));
    assert(buffer_puts == old_puts && ends == 1 && exporter_unmaps == 1);
   }
  }
 } else if (!strncmp(name, "alloc-", 6)) {
  struct cam_mem_mgr_alloc_cmd cmd = { .len = sizeof(ram), .flags = CAM_MEM_FLAG_KMD_ACCESS | CAM_MEM_FLAG_CACHE };
  int expected = 0;
  if (is_case(name, "alloc-allocator-error-no-resources")) { alloc_error = -ENOMEM; expected = -ENOMEM; }
  if (is_case(name, "alloc-fd-reserve-error-preserves-emfile")) { fd_error = -EMFILE; expected = -EMFILE; }
  if (is_case(name, "alloc-exporter-error-clears-slot")) { map_error = -EACCES; expected = -EACCES; }
  if (is_case(name, "alloc-begin-error-clears-slot")) { begin_error = -EINTR; expected = -EINTR; }
  if (is_case(name, "alloc-iomem-rejected-clears-slot")) { iomem_map = true; expected = -EOPNOTSUPP; }
  if (is_case(name, "alloc-slots-exhausted-no-cpu-map")) { exhaust_slots(); expected = -ENOMEM; }
  if (is_case(name, "alloc-no-kmd-cleanup-no-cpu-unmap")) cmd.flags = CAM_MEM_FLAG_CACHE;
  if (is_case(name, "alloc-hw-map-transfer-release") ||
      is_case(name, "alloc-hw-map-cpu-error-unwinds-resources") ||
      is_case(name, "alloc-hw-map-begin-error-unwinds-resources") ||
      is_case(name, "alloc-hw-map-iomem-unwinds-resources") ||
      is_case(name, "alloc-map-unwind-end-error-keeps-primary") ||
      is_case(name, "alloc-hw-map-error-no-cpu-access") ||
      is_case(name, "alloc-hw-unmap-error-preserves-helper-ownership") ||
      is_case(name, "alloc-active-cleanup-first-hw-error-cpu-still-paired")) {
   cmd.flags |= CAM_MEM_FLAG_HW_READ_WRITE; cmd.num_hdl = 1; cmd.mmu_hdls[0] = 7;
  }
  if (is_case(name, "alloc-hw-map-cpu-error-unwinds-resources")) { map_error = -EACCES; expected = -EACCES; }
  if (is_case(name, "alloc-hw-map-begin-error-unwinds-resources")) { begin_error = -EINTR; expected = -EINTR; }
  if (is_case(name, "alloc-hw-map-iomem-unwinds-resources")) { iomem_map = true; expected = -EOPNOTSUPP; }
  if (is_case(name, "alloc-map-unwind-end-error-keeps-primary")) { map_error = -EACCES; end_error = -EIO; expected = -EACCES; }
  if (is_case(name, "alloc-hw-map-error-no-cpu-access")) { hw_error = -ENOSPC; expected = -ENOSPC; }
  if (is_case(name, "alloc-no-vmap-error-unwinds-reservation")) { b.ops = &no_vmap_exporter; expected = -EINVAL; }
  require_live_map_at_end = !map_error && !begin_error && !iomem_map && b.ops == &exporter;
  if (is_case(name, "alloc-buffer-fd-reserve-error-null-output")) {
   struct dma_buf *out = NULL; int fd = -1; unsigned long ino = 0;
   fd_error = -EMFILE;
   assert(cam_mem_util_buffer_alloc(sizeof(ram), cmd.flags, &out, &fd, &ino) == -EMFILE);
   assert(!out && fd == -EMFILE && !b.references && frees == 1 && buffer_puts == 1);
   assert(fd_reserve_calls == 1 && !fd_installs && !fd_unused_puts && !fd_closes && !buffer_gets);
   assert(reserved_fd == -1 && owned_fd == -1 && !begins && !ends && !exporter_maps && !hardware_refs);
   no_active_queues();
  } else {
  int allocation_rc = cam_mem_mgr_alloc_and_map(&cmd);
  if (allocation_rc != expected) fprintf(stderr, "allocation rc=%d expected=%d\n", allocation_rc, expected);
  resource_contract(allocation_rc == expected, "allocation-preserves-primary-errno");
  if (expected) {
   /* No output FD was delivered on failure: neither hidden FD nor ref may leak. */
   no_active_queues();
   resource_contract(!b.references && owned_fd == -1 && reserved_fd == -1 && !b.vmapping_counter && !b.cpu_accesses && !hardware_refs,
    "failed-allocation-releases-undelivered-fd-buffer-and-iova");
   assert(!fd_installs && !buffer_gets && !fd_closes);
   assert(ends == ((alloc_error || fd_error || begin_error || hw_error ||
       is_case(name, "alloc-slots-exhausted-no-cpu-map")) ? 0U : 1U));
   if (cmd.num_hdl && !hw_error) assert(hw_maps == 1 && hw_unmaps == 1);
   if (alloc_error) assert(!fd_reserve_calls && !fd_unused_puts && !buffer_puts && !begins && !ends && !exporter_maps);
   else {
    assert(fd_reserve_calls == 1 && buffer_puts == 1 && frees == 1);
    assert(fd_unused_puts == (fd_error ? 0U : 1U));
   }
   if (fd_error) assert(!begins && !ends && !exporter_maps && !hw_maps);
   if (end_error) assert(diagnostics >= 3 && ends == 1 && hw_maps == hw_unmaps);
  } else {
   int idx = CAM_MEM_MGR_GET_HDL_IDX(cmd.out.buf_handle); assert(idx == 1);
   assert(b.references == 2 && owned_fd == cmd.out.fd && reserved_fd == -1);
   assert(fd_reserve_calls == 1 && fd_installs == 1 && !fd_unused_puts && buffer_gets == 1);
   struct cam_mem_mgr_release_cmd release = { .buf_handle = cmd.out.buf_handle };
   if (cmd.flags & CAM_MEM_FLAG_KMD_ACCESS) check_transferred_map(cmd.out.buf_handle);
   else assert(iosys_map_is_null(&tbl.bufq[idx].cpu_map) && !begins && !exporter_maps);
   if (is_case(name, "alloc-release-end-error-still-paired") || is_case(name, "alloc-cleanup-end-error-reported")) end_error = -EIO;
   if (is_case(name, "alloc-cleanup-full-map-not-raw-va") || is_case(name, "alloc-no-kmd-cleanup-no-cpu-unmap") ||
       is_case(name, "alloc-cleanup-end-error-reported")) {
    tbl.bufq[idx].kmdvaddr = 0;
    int cleanup_rc = cam_mem_mgr_cleanup_table();
    if (cleanup_rc != end_error) fprintf(stderr, "cleanup rc=%d expected=%d\n", cleanup_rc, end_error);
    resource_contract(cleanup_rc == end_error, "removal-cleanup-reports-cpu-end-error");
    assert(mutex_destroys == CAM_MEM_BUFQ_MAX - 1 && test_bit(0, slot_bitmap) && !test_bit(1, slot_bitmap));
    assert(!hw_maps && !hw_unmaps);
   } else if (is_case(name, "alloc-active-cleanup-first-hw-error-cpu-still-paired")) {
    hw_unmap_error = -EACCES; end_error = -EIO;
    assert(cam_mem_mgr_unmap_active_buf(idx) == -EACCES);
    assert(tbl.bufq[idx].active && b.references == 2 && hardware_refs == 1);
    assert(iosys_map_is_null(&tbl.bufq[idx].cpu_map) && !b.vmapping_counter && !b.cpu_accesses);
    assert(ends == 1 && exporter_unmaps == 1 && hw_unmaps == 1 && !buffer_puts);
    /* Retry through the real table cleanup; no synthetic map release. */
    hw_unmap_error = 0; end_error = 0;
    assert(!cam_mem_mgr_cleanup_table());
    assert(hw_unmaps == 2 && ends == 1 && exporter_unmaps == 1);
   } else if (is_case(name, "alloc-cleanup-table-keeps-first-error-across-queues")) {
    int second = cam_mem_get_slot(); assert(second == 2);
    get_dma_buf(&b);
    struct cam_mem_buf_queue *q = &tbl.bufq[second];
    q->dma_buf = &b; q->flags = CAM_MEM_FLAG_KMD_ACCESS; q->len = sizeof(ram);
    q->smmu_mapping_client = CAM_SMMU_MAPPING_USER;
    assert(!cam_mem_util_map_cpu_va(&b, &q->cpu_map, &q->kmdvaddr, &len));
    assert(b.references == 3 && b.vmapping_counter == 2 && b.cpu_accesses == 2 && exporter_maps == 1);
    end_mapping = NULL; sequential_end_errors = true; end_error = -EACCES; later_end_error = -EIO;
    assert(cam_mem_mgr_cleanup_table() == -EACCES);
    assert(ends == 2 && exporter_unmaps == 1 && buffer_puts == 2 && b.references == 1);
    assert(!hardware_refs && !hw_unmaps && mutex_destroys == CAM_MEM_BUFQ_MAX - 1);
   } else if (is_case(name, "alloc-hw-unmap-error-preserves-helper-ownership")) {
    hw_unmap_error = -EIO;
    assert(cam_mem_util_unmap_hw_va(idx, CAM_SMMU_REGION_IO, CAM_SMMU_MAPPING_USER) == -EIO);
    assert(tbl.bufq[idx].active && b.references == 2 && hardware_refs == 1);
    assert(b.vmapping_counter == 1 && b.cpu_accesses == 1 && !ends && !exporter_unmaps);
    assert(iosys_map_is_equal(&tbl.bufq[idx].cpu_map, &b.vmap_ptr));
    hw_unmap_error = 0; assert(!cam_mem_mgr_release(&release));
   } else if (is_case(name, "alloc-deferred-release-keeps-reader-map")) {
    assert(!cam_mem_get_cpu_buf(release.buf_handle, &va, &len));
    assert(!cam_mem_get_cpu_buf(release.buf_handle, &va, &len));
    assert(va == (uintptr_t)ram && len == sizeof(ram) && kref_read(&tbl.bufq[idx].krefcount) == 3);
    assert(cam_mem_mgr_release(&release) == -EINVAL && tbl.bufq[idx].release_deferred);
    assert(tbl.bufq[idx].active && b.vmapping_counter == 1 && b.cpu_accesses == 1 && !ends);
    cam_mem_put_cpu_buf(release.buf_handle);
    assert(tbl.bufq[idx].active && kref_read(&tbl.bufq[idx].krefcount) == 2 && !ends && !exporter_unmaps);
    cam_mem_put_cpu_buf(release.buf_handle);
   } else assert(!cam_mem_mgr_release(&release));
   no_active_queues(); assert(b.references == 1 && !hardware_refs && begins == ends);
   if (end_error) assert(diagnostics >= 1);
   if (is_case(name, "alloc-queue-reuse-remaps-once")) {
    close_modeled_fd(); end_mapping = NULL;
    assert(!cam_mem_mgr_alloc_and_map(&cmd));
    assert(CAM_MEM_MGR_GET_HDL_IDX(cmd.out.buf_handle) == idx);
    assert(iosys_map_is_equal(&tbl.bufq[idx].cpu_map, &b.vmap_ptr) && b.vmapping_counter == 1);
    assert(exporter_maps == 2 && exporter_unmaps == 1 && begins == 2 && ends == 1);
    assert(fd_reserve_calls == 2 && fd_installs == 2 && !fd_unused_puts && reserved_fd == -1 && owned_fd == 11 && b.references == 2);
    release.buf_handle = cmd.out.buf_handle; end_mapping = &tbl.bufq[idx].cpu_map;
    assert(!cam_mem_mgr_release(&release)); no_active_queues();
    assert(exporter_unmaps == 2 && ends == 2);
   }
  }
  }
 } else if (!strncmp(name, "reserve-", 8)) {
  struct cam_mem_mgr_request_desc in = { .size = sizeof(ram), .smmu_hdl = 7, .flags = CAM_MEM_FLAG_KMD_ACCESS | CAM_MEM_FLAG_CACHE };
  struct cam_mem_mgr_memory_desc out = { 0 }; enum cam_smmu_region_id region = CAM_SMMU_REGION_SECHEAP;
  int expected = 0;
  if (is_case(name, "reserve-fwuncached-transfer-free")) region = CAM_SMMU_REGION_FWUNCACHED;
  if (is_case(name, "reserve-no-kmd-free-no-cpu-unmap")) in.flags = CAM_MEM_FLAG_CACHE;
  if (is_case(name, "reserve-exporter-error")) { map_error = -EACCES; expected = -EACCES; }
  if (is_case(name, "reserve-begin-error")) { begin_error = -EINTR; expected = -EINTR; }
  if (is_case(name, "reserve-iomem-rejected")) { iomem_map = true; expected = -EOPNOTSUPP; }
  if (is_case(name, "reserve-smmu-error-unwinds")) { hw_error = -ENOSPC; expected = -ENOSPC; }
  if (is_case(name, "reserve-slots-exhausted-unwinds")) { exhaust_slots(); expected = -ENOMEM; }
  require_live_map_at_end = !map_error && !begin_error && !iomem_map;
  assert(cam_mem_mgr_reserve_memory_region(&in, region, &out) == expected);
  if (expected) {
   no_active_queues(); assert(!b.references && !b.vmapping_counter && !b.cpu_accesses && !hardware_refs);
   assert(ends == (begin_error ? 0U : 1U));
   if (is_case(name, "reserve-slots-exhausted-unwinds")) assert(reservations == 1 && releases == 1);
  } else {
   struct cam_mem_buf_queue *q = &tbl.bufq[CAM_MEM_MGR_GET_HDL_IDX(out.mem_handle)];
   if (in.flags & CAM_MEM_FLAG_KMD_ACCESS) check_transferred_map(out.mem_handle);
   else assert(q->active && iosys_map_is_null(&q->cpu_map) && !begins && !exporter_maps);
   assert(out.region == region && out.len == sizeof(ram));
   if (is_case(name, "reserve-release-error-keeps-map-for-retry")) {
    release_error = -EIO; assert(cam_mem_mgr_free_memory_region(&out) == -ENODEV);
    assert(q->active && b.vmapping_counter == 1 && b.cpu_accesses == 1 && !ends && !exporter_unmaps);
    assert(iosys_map_is_equal(&q->cpu_map, &b.vmap_ptr) && b.references == 1 && hardware_refs == 1);
    release_error = 0;
   }
   if (is_case(name, "reserve-free-end-error-still-paired")) end_error = -EIO;
   assert(!cam_mem_mgr_free_memory_region(&out)); no_active_queues();
   assert(!b.references && !hardware_refs && begins == ends);
   if (end_error) assert(diagnostics == 2);
  }
 } else assert(0);

 assert(expected_guard == GUARD_NONE && !resv.lock.locked && resv.locks == resv.unlocks);
 assert(!tbl.m_lock.locked && !b.vmapping_counter && !b.cpu_accesses && !hardware_refs);
 assert(iosys_map_is_null(&b.vmap_ptr));
  if (allocator_case) { if (owned_fd != -1) close_modeled_fd(); assert(!b.references && reserved_fd == -1); }
 else { assert(b.references == 1); dma_buf_put(&b); }
 assert(exporter_maps == exporter_unmaps + (map_error ? 1U : 0U));
 assert(bugs == ((is_case(name, "old-iomem-kind-loss-core-bug") ||
  strstr(name, "core-vmap-stale-cache-bug") || strstr(name, "core-vmap-null-ref-bug") ||
  strstr(name, "core-vunmap-wrong-address-bug") || strstr(name, "core-vunmap-wrong-kind-bug") ||
  strstr(name, "core-vunmap-zero-ref-bug") || strstr(name, "core-vunmap-null-cache-bug")) ? 1U : 0U));
  assert(missing_reservation == ((is_case(name, "old-map-missing-reservation") ||
  is_case(name, "old-unmap-missing-reservation") || is_case(name, "core-vmap-requires-reservation") ||
   is_case(name, "core-vunmap-requires-reservation")) ? 1U : 0U));
 assert(reserved_fd == -1 && owned_fd == -1 && fd_installs == fd_closes);
 assert(fd_reserve_calls == fd_installs + fd_unused_puts + (fd_error ? 1U : 0U));
 assert(!stack_dumps); puts("ok"); return 0;
}
'''

TEST_CASES = (
    "compat-map-preserved-until-put", "cpu-normal-map-unmap",
    "cpu-map-fail-exporter-errno", "cpu-map-fail-no-vmap", "cpu-map-fail-begin",
    "cpu-map-fail-exporter-end-error", "cpu-map-fail-iomem", "cpu-map-fail-iomem-end-error",
    "cpu-map-invalid-arguments", "cpu-unmap-invalid-arguments", "cpu-end-error-still-paired",
    "cpu-double-unmap-rejected-before-core", "cpu-duplicate-core-refs",
    "cpu-duplicate-begin-failure-keeps-first", "cpu-duplicate-end-error-keeps-other",
    "cpu-iomem-rejection-keeps-other-core-ref", "old-map-missing-reservation",
    "old-unmap-missing-reservation", "old-iomem-kind-loss-core-bug",
    "core-locked-entry-points-no-recursion", "core-vmap-requires-reservation",
    "core-vunmap-requires-reservation", "core-vmap-stale-cache-bug", "core-vmap-null-ref-bug",
    "core-vunmap-wrong-address-bug", "core-vunmap-wrong-kind-bug",
    "core-vunmap-zero-ref-bug", "core-vunmap-null-cache-bug",
    "request-transfer-release", "request-release-end-error-still-paired",
    "request-release-twice-no-double-put", "request-allocator-error", "request-exporter-error",
    "request-begin-error", "request-iomem-rejected", "request-invalid-smmu-unwinds",
    "request-smmu-error-unwinds", "request-smmu-and-end-error-keeps-primary",
    "request-slots-exhausted-unwinds", "alloc-transfer-release", "alloc-hw-map-transfer-release",
    "request-cleanup-kernel-client", "request-cleanup-kernel-client-end-error",
    "alloc-allocator-error-no-resources", "alloc-fd-reserve-error-preserves-emfile",
    "alloc-buffer-fd-reserve-error-null-output",
    "alloc-hw-map-cpu-error-unwinds-resources", "alloc-hw-map-error-no-cpu-access",
    "alloc-hw-map-begin-error-unwinds-resources", "alloc-hw-map-iomem-unwinds-resources",
    "alloc-map-unwind-end-error-keeps-primary", "alloc-no-vmap-error-unwinds-reservation",
    "alloc-hw-unmap-error-preserves-helper-ownership", "alloc-cleanup-end-error-reported",
    "alloc-active-cleanup-first-hw-error-cpu-still-paired", "alloc-cleanup-table-keeps-first-error-across-queues",
    "alloc-release-end-error-still-paired", "alloc-exporter-error-clears-slot",
    "alloc-begin-error-clears-slot", "alloc-iomem-rejected-clears-slot",
    "alloc-slots-exhausted-no-cpu-map", "alloc-cleanup-full-map-not-raw-va",
    "alloc-no-kmd-cleanup-no-cpu-unmap", "alloc-deferred-release-keeps-reader-map",
    "alloc-queue-reuse-remaps-once", "reserve-transfer-free", "reserve-fwuncached-transfer-free",
    "reserve-no-kmd-free-no-cpu-unmap", "reserve-exporter-error", "reserve-begin-error",
    "reserve-iomem-rejected", "reserve-smmu-error-unwinds", "reserve-slots-exhausted-unwinds",
    "reserve-free-end-error-still-paired", "reserve-release-error-keeps-map-for-retry",
)


class CameraCpuLifecycleTests(NativeTest, unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        files = {
            "compat": CAMERA / "drivers/cam_utils/cam_compat.c",
            "compat_header": CAMERA / "drivers/cam_utils/cam_compat.h",
            "memory": CAMERA / "drivers/cam_req_mgr/cam_mem_mgr.c",
            "memory_header": CAMERA / "drivers/cam_req_mgr/cam_mem_mgr.h",
            "api": CAMERA / "drivers/cam_req_mgr/cam_mem_mgr_api.h",
            "uapi": CAMERA / "include/uapi/camera/media/cam_req_mgr.h",
            "smmu": CAMERA / "drivers/cam_smmu/cam_smmu_api.h",
            "common": CAMERA / "drivers/cam_utils/cam_common_util.h",
            "core": KERNEL / "drivers/dma-buf/dma-buf.c",
            "iosys": KERNEL / "include/linux/iosys-map.h",
            "old_compat": FROZEN / "drivers/cam_utils/cam_compat.c",
            "old_memory": FROZEN / "drivers/cam_req_mgr/cam_mem_mgr.c",
        }
        cls.files = files
        captured = {name: path.read_bytes() for name, path in files.items()}
        text = {name: data.decode() for name, data in captured.items()}
        cls.source_hashes = {str(files[name]): hashlib.sha256(data).hexdigest() for name, data in captured.items()}
        provenance = PROVENANCE[cls.__name__] = {
            "source_sha256": cls.source_hashes,
            "production_function_sha256": {},
            "production_functions_executed": [],
            "passed_cases": [], "test_case_count": len(TEST_CASES),
            "camera_compat_branch": "first >=5.15 definition, Linux 6.6 target",
            "production_function_bodies_rewritten": False,
            "core_bug_and_reservation_guards_retained": True,
            "old_guard_reproduction_relaxes_reservation_guard": False,
            "resource_contracts_require_balanced_ownership": True,
            "fd_boundary_model": "get_unused_fd_flags reserves without a reference; fd_install publishes only after mappings and get_dma_buf; put_unused_fd releases an unpublished slot",
            "failed_cases": {},
            "hardware_executed": False,
            "sanitizers": ["address", "undefined"],
            "coverage_limitations": [
                "DMA-BUF core bodies and iosys_map helpers are production; exporter callbacks and CPU-access APIs are host shims",
                "OS mutexes/spinlocks, krefs/bitmap primitives, allocation/FD ownership, timestamps, diagnostics and SMMU are modeled",
                "GET_MEM_HANDLE is modeled with an unsigned FD shift; unrelated signed -1 FD encoding UB is not tested",
                "Frozen adapters have symbol aliases and dma_buf_map/initializer aliases to the real 6.6 iosys_map type",
                "Old I/O-kind BUG reproduction supplies the reservation externally to isolate kind loss; old missing-lock cases trap the unrelaxed guard",
                "CPU-end errno checks prove paired end attempts and map release, not successful exporter cache cleanup after an error",
                "Regular top-level release paths log CPU-end errors but do not return that helper errno; removal cleanup must report errors",
                "Serial ownership/deferred-reader tests do not establish all concurrent camera users or hardware cache coherency",
                "First-error active-buffer test retries a failed SMMU unmap before final table destruction; permanent hardware-unmap failure teardown is not proved",
                "Second queue in first-error table test is fixture-populated using real slot/map helpers; it is not a second full allocator invocation",
                "Protected/stage2, expanded-memory, pre-silicon, legacy <5.15 and real dma-heap/ION paths are not executed",
                "Real heap discovery/refcounting and heap allocator errors are tested separately in CameraHeapResourceTests",
            ],
        }
        chunks = ["#line 1 \"camera_cpu_lifecycle_host_platform.c\"\n" + SHIM,
                  declaration(text["iosys"], "struct iosys_map {"),
                  macro(text["iosys"], "IOSYS_MAP_INIT_VADDR")]

        def function(key, signature, source_text=None, executed_name=None):
            original = text[key] if source_text is None else source_text
            body = production_function(original, signature)
            line = text[key][:text[key].index(body[:-1])].count("\n") + 1
            identity = str(files[key]) + "::" + signature
            provenance["production_function_sha256"][identity] = hashlib.sha256(body.encode()).hexdigest()
            provenance["production_functions_executed"].append({
                "path": str(files[key]), "signature": signature, "line": line,
                "compiled_symbol": executed_name or signature.split("(")[0].split()[-1],
            })
            path_literal = json.dumps(str(files[key]), ensure_ascii=False)
            chunks.append(f"\n#line {line} {path_literal}\n" + body)

        for signature in (
            "static inline void iosys_map_set_vaddr(", "static inline void iosys_map_set_vaddr_iomem(",
            "static inline bool iosys_map_is_equal(", "static inline bool iosys_map_is_null(",
            "static inline bool iosys_map_is_set(", "static inline void iosys_map_clear(",
        ):
            function("iosys", signature)
        chunks.append("\n#line 1 \"camera_cpu_lifecycle_host_types.c\"\n" + CORE_TYPES)
        for name in re.findall(r"^#define\s+(CAM_MEM_FLAG_\w+)\s", text["uapi"], re.M):
            chunks.append(macro(text["uapi"], name))
        for name in (
            "CAM_MEM_MMU_MAX_HANDLE", "CAM_MEM_BUFQ_MAX", "CAM_MEM_MGR_SECURE_BIT_POS",
            "CAM_MEM_MGR_HDL_IDX_SIZE", "CAM_MEM_MGR_HDL_FD_SIZE", "CAM_MEM_MGR_HDL_FD_END_POS",
            "CAM_MEM_MGR_HDL_IDX_MASK", "CAM_MEM_MGR_GET_HDL_IDX", "CAM_MEM_MGR_SET_SECURE_HDL",
        ):
            chunks.append(macro(text["uapi"], name))
        for key, prefix in (
            ("smmu", "enum cam_smmu_map_dir {"), ("smmu", "enum cam_smmu_region_id {"),
            ("memory_header", "enum cam_mem_mgr_state {"),
            ("memory_header", "enum cam_smmu_mapping_client {"),
            ("memory_header", "struct cam_mem_buf_queue {"),
            ("memory_header", "struct cam_mem_table {"),
            ("api", "struct cam_mem_mgr_request_desc {"), ("api", "struct cam_mem_mgr_memory_desc {"),
            ("uapi", "struct cam_mem_alloc_out_params {"), ("uapi", "struct cam_mem_mgr_alloc_cmd {"),
            ("uapi", "struct cam_mem_mgr_release_cmd {"),
        ):
            chunks.append(declaration(text[key], prefix))
        for name in ("CAM_GET_TIMESTAMP", "CAM_CONVERT_TIMESTAMP_FORMAT",
                     "_SPIN_LOCK_PROCESS_TO_BH", "_SPIN_UNLOCK_PROCESS_TO_BH"):
            chunks.append(macro(text["common"], name))
        chunks.append("\n#line 1 \"camera_cpu_lifecycle_host_boundaries.c\"\n" + BOUNDARIES)
        for signature in ("int dma_buf_vmap(", "int dma_buf_vmap_unlocked(",
                          "void dma_buf_vunmap(", "void dma_buf_vunmap_unlocked("):
            function("core", signature)
        old_names = {
            "cam_compat_util_get_dmabuf_va": "old_cam_compat_util_get_dmabuf_va",
            "cam_compat_util_put_dmabuf_va": "old_cam_compat_util_put_dmabuf_va",
            "cam_mem_util_map_cpu_va": "old_cam_mem_util_map_cpu_va",
            "cam_mem_util_unmap_cpu_va": "old_cam_mem_util_unmap_cpu_va",
        }
        chunks.append("\n#define dma_buf_map iosys_map\n#define DMA_BUF_MAP_INIT_VADDR IOSYS_MAP_INIT_VADDR\n")
        chunks.extend(f"#define {name} {alias}\n" for name, alias in old_names.items())
        for key, signature, name in (
            ("old_compat", "int cam_compat_util_get_dmabuf_va(", "cam_compat_util_get_dmabuf_va"),
            ("old_compat", "void cam_compat_util_put_dmabuf_va(", "cam_compat_util_put_dmabuf_va"),
            ("old_memory", "static int cam_mem_util_map_cpu_va(", "cam_mem_util_map_cpu_va"),
            ("old_memory", "static int cam_mem_util_unmap_cpu_va(", "cam_mem_util_unmap_cpu_va"),
        ):
            function(key, signature, executed_name=old_names[name])
        chunks.extend(f"#undef {name}\n" for name in old_names)
        chunks.append("#undef dma_buf_map\n#undef DMA_BUF_MAP_INIT_VADDR\n")
        for signature in ("int cam_compat_util_get_dmabuf_va(", "void cam_compat_util_put_dmabuf_va("):
            function("compat", signature)
        # Select the real non-PRESIL definition, not a rewritten reset helper.
        reset_branch = text["memory"][text["memory"].index("#else\nstatic inline void cam_mem_mgr_reset_presil_params("):]
        function("memory", "static inline void cam_mem_mgr_reset_presil_params(", reset_branch)
        active_unmap = re.search(r"^static (?:void|int) cam_mem_mgr_unmap_active_buf\(", text["memory"], re.M)
        if active_unmap is None:
            raise AssertionError("fixture/source incompatibility: unsupported cam_mem_mgr_unmap_active_buf declaration")
        for signature in (
            "static int cam_mem_util_get_dma_dir(", "static int cam_mem_util_map_cpu_va(",
            "static int cam_mem_util_unmap_cpu_va(", "static int32_t cam_mem_get_slot(",
            "static void cam_mem_put_slot(", "int cam_mem_get_cpu_buf(",
            "static int cam_mem_util_buffer_alloc(", "static int cam_mem_util_check_alloc_flags(",
            "static int cam_mem_util_unmap_hw_va(", "static int cam_mem_util_map_hw_va(",
            "int cam_mem_mgr_alloc_and_map(", active_unmap.group(0),
            "static int cam_mem_mgr_cleanup_table(", "static void cam_mem_util_unmap_dummy(",
            "static void cam_mem_util_unmap(", "static void cam_mem_util_unmap_wrapper(",
            "void cam_mem_put_cpu_buf(", "int cam_mem_mgr_release(",
            "int cam_mem_mgr_request_mem(", "int cam_mem_mgr_release_mem(",
            "int cam_mem_mgr_reserve_memory_region(", "int cam_mem_mgr_free_memory_region(",
        ):
            function("memory", signature)
        source = "\n".join(chunks) + "\n#line 1 \"camera_cpu_lifecycle_host_cases.c\"\n" + CASES
        provenance["compiled_fixture_sha256"] = hashlib.sha256(source.encode()).hexdigest()
        provenance["fixture_compiled"] = False
        try:
            cls.compile(source, "camera-cpu-lifecycle-", extra_flags=(
                "-fno-pie", "-no-pie", "-Werror=incompatible-pointer-types", "-Werror=implicit-function-declaration",
            ))
        except AssertionError as error:
            provenance["fixture_compile_error"] = str(error)
            raise
        provenance["fixture_compiled"] = True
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
            raise AssertionError("camera fixture/source changed during " + phase + ": " + json.dumps(drift, ensure_ascii=False))

    @classmethod
    def tearDownClass(cls):
        cls.assert_source_snapshot("execution")

    def check(self, case):
        try:
            super().check(case)
        except AssertionError as error:
            PROVENANCE[type(self).__name__]["failed_cases"][case] = str(error)
            raise
        PROVENANCE[type(self).__name__]["passed_cases"].append(case)


for case in TEST_CASES:
    setattr(CameraCpuLifecycleTests, "test_" + case.replace("-", "_"), lambda self, c=case: self.check(c))


HEAP_PLATFORM = r'''
#include <sys/types.h>
#undef IS_REACHABLE
#define IS_REACHABLE(x) 1
#define CAM_INFO(...) ((void)0)
#define O_RDWR 2
#define O_ACCMODE 3
#define ERR_PTR(e) ((void *)(intptr_t)(e))
#define PTR_ERR(p) ((long)(intptr_t)(p))
#define IS_ERR(p) ((uintptr_t)(p) >= (uintptr_t)-4095)
#define IS_ERR_OR_NULL(p) (!(p) || IS_ERR(p))
#define __PAGE_ALIGN(len) (((len) + 4095) & ~(size_t)4095)
typedef uint32_t u32;
typedef uint64_t u64;
struct cdev { unsigned token; };
struct list_head { struct list_head *next, *prev; };
struct inode { unsigned long i_ino; };
struct file { struct inode *inode; };
struct dma_buf { struct file *file; unsigned references; };
struct mem_buf_lend_kernel_arg { int nr_acl_entries; int *vmids, *perms; };
#define VMID_CP_CAMERA 1
#define VMID_CP_CDSP 2
#define VMID_CP_NON_PIXEL 3
#define PERM_READ 1
#define PERM_WRITE 2
static struct inode *file_inode(struct file *f) { assert(f); return f->inode; }
static void kref_get(struct kref *k) { assert(kref_get_unless_zero(k)); }
static void list_add_tail(struct list_head *node, struct list_head *head)
{ node->next = head; node->prev = head->prev; head->prev->next = node; head->prev = node; }
static void list_del(struct list_head *node)
{ node->prev->next = node->next; node->next->prev = node->prev; node->next = node->prev = NULL; }
#define list_for_each_entry(pos, head, member) \
 for (struct list_head *node = (head)->next; node != (head) && \
      (((pos) = container_of(node, typeof(*(pos)), member)), true); node = node->next)
#define trace_android_vh_dma_heap_buffer_alloc_start(...) ((void)0)
#define trace_android_vh_dma_heap_buffer_alloc_lat_start(...) ((void)0)
#define trace_android_vh_dma_heap_buffer_alloc_end(...) ((void)0)
#define trace_android_vh_dma_heap_buffer_alloc_lat_end(...) ((void)0)
#define trace_cam_log_event(...) ((void)0)
'''

HEAP_BOUNDARIES = r'''
struct dma_heap *dma_heap_find(const char *name);
void dma_heap_put(struct dma_heap *heap);
struct dma_buf *dma_heap_buffer_alloc(struct dma_heap *heap, size_t len, u32 fd_flags, u64 heap_flags);
static struct cam_mem_table tbl;
static struct list_head heap_list = { &heap_list, &heap_list };
static struct mutex heap_list_lock;
static struct inode allocated_inode = { .i_ino = 77 };
static struct file allocated_file = { .inode = &allocated_inode };
static struct dma_buf allocated_buffer = { .file = &allocated_file };
static struct dma_heap heaps[5];
static bool registered[5];
static unsigned heap_releases, heap_allocations, buffer_puts, buffer_frees, lend_calls;
static int camera_alloc_error, system_alloc_error, lend_error;
static void dma_heap_release(struct kref *ref)
{
 struct dma_heap *heap = container_of(ref, struct dma_heap, refcount);
 assert(heap_list_lock.locked && !ref->count);
 list_del(&heap->list); heap_releases++;
}
static struct dma_buf *heap_allocate(struct dma_heap *heap, unsigned long len,
 u32 fd_flags, u64 heap_flags)
{
 assert(heap && heap->refcount.count > 1 && len == 4096 && fd_flags == O_RDWR && !heap_flags);
 heap_allocations++;
 int error = heap == &heaps[3] ? camera_alloc_error : system_alloc_error;
 if (error) return ERR_PTR(error);
 assert(!allocated_buffer.references); allocated_buffer.references = 1;
 return &allocated_buffer;
}
static const struct dma_heap_ops heap_ops = { .allocate = heap_allocate };
static void dma_buf_put(struct dma_buf *b)
{
 assert(b == &allocated_buffer && b->references);
 buffer_puts++; if (!--b->references) buffer_frees++;
}
static int mem_buf_lend(struct dma_buf *b, struct mem_buf_lend_kernel_arg *arg)
{
 assert(b == &allocated_buffer && b->references == 1);
 assert(arg->nr_acl_entries == 1 && arg->vmids[0] == VMID_CP_CAMERA);
 assert(arg->perms[0] == (PERM_READ | PERM_WRITE)); lend_calls++; return lend_error;
}
static void register_heaps(int missing, bool missing_optional)
{
 static const char *names[5] = { "qcom,system", "qcom,system-uncached", "qcom,display", "qcom,camera", "qcom,camera-uncached" };
 for (int i = 0; i < 5; i++) {
  if (i == missing || (missing_optional && i >= 3)) continue;
  heaps[i].name = names[i]; heaps[i].ops = &heap_ops; kref_init(&heaps[i].refcount);
  list_add_tail(&heaps[i].list, &heap_list); registered[i] = true;
 }
}
static void assert_no_camera_heap_refs(void)
{
 for (int i = 0; i < 5; i++) if (registered[i]) {
  if (heaps[i].refcount.count != 1) fprintf(stderr, "heap %s refs=%u expected-registration-only=1\n",
   heaps[i].name, heaps[i].refcount.count);
  assert(heaps[i].refcount.count == 1);
 }
 assert(!tbl.system_heap && !tbl.system_uncached_heap && !tbl.camera_heap && !tbl.camera_uncached_heap && !tbl.secure_display_heap);
}
static void unregister_heaps(void)
{
 unsigned registered_count = 0;
 for (int i = 0; i < 5; i++) if (registered[i]) { dma_heap_put(&heaps[i]); registered_count++; }
 assert(heap_releases == registered_count && heap_list.next == &heap_list && heap_list.prev == &heap_list);
}
'''

HEAP_CASES = r'''
int main(int argc, char **argv)
{
 assert(argc == 2); const char *name = argv[1];
 int missing = -1;
 if (!strcmp(name, "heap-missing-system-is-error")) missing = 0;
 if (!strcmp(name, "heap-missing-uncached-unwinds-refs") ||
     !strcmp(name, "heap-cache-allows-missing-uncached")) missing = 1;
 if (!strcmp(name, "heap-missing-display-unwinds-refs")) missing = 2;
 register_heaps(missing, !strcmp(name, "heap-optional-camera-missing"));
 if (!strcmp(name, "heap-find-core-ref-balanced")) {
  struct dma_heap *found = dma_heap_find("qcom,system");
  assert(found == &heaps[0] && kref_read(&found->refcount) == 2);
  dma_heap_put(found); assert(kref_read(&heaps[0].refcount) == 1);
  assert(!dma_heap_find("not-a-registered-heap"));
 } else {
  tbl.force_cache_allocs = !strcmp(name, "heap-cache-allows-missing-uncached");
  int rc = cam_mem_mgr_get_dma_heaps();
  if (missing >= 0 && !tbl.force_cache_allocs) {
   if (rc >= 0) fprintf(stderr, "mandatory heap missing index=%d returned rc=%d\n", missing, rc);
   assert(rc < 0); assert_no_camera_heap_refs();
  } else {
   assert(!rc && tbl.system_heap == &heaps[0] && tbl.secure_display_heap == &heaps[2]);
   if (missing == 1) assert(!tbl.system_uncached_heap);
   if (!strcmp(name, "heap-optional-camera-missing")) assert(!tbl.camera_heap && !tbl.camera_uncached_heap);
   if (!strncmp(name, "heap-alloc-", 11)) {
    struct dma_buf *out = NULL; unsigned long ino = 0; uint32_t flags = CAM_MEM_FLAG_CACHE;
    int expected = 0;
    if (!strcmp(name, "heap-alloc-camera-fallback")) camera_alloc_error = -ENOMEM;
    if (!strcmp(name, "heap-alloc-camera-fallback-errno")) {
     camera_alloc_error = -ENOMEM; system_alloc_error = -EACCES; expected = -EACCES;
    }
    if (!strcmp(name, "heap-alloc-primary-errno")) {
     dma_heap_put(tbl.camera_heap); tbl.camera_heap = NULL; system_alloc_error = -EACCES; expected = -EACCES;
    }
    if (!strcmp(name, "heap-alloc-lend-error-clears-output")) {
     flags = CAM_MEM_FLAG_PROTECTED_MODE; lend_error = -EACCES; expected = -EACCES;
    }
    if (!strcmp(name, "heap-alloc-uncached-rejected-before-allocate")) { flags = 0; expected = -EINVAL; }
    if (!strcmp(name, "heap-alloc-no-available-heap")) {
     dma_heap_put(tbl.camera_heap); tbl.camera_heap = NULL;
     dma_heap_put(tbl.system_heap); tbl.system_heap = NULL; expected = -EINVAL;
    }
    if (!strcmp(name, "heap-alloc-null-output-argument")) {
     assert(cam_mem_util_get_dma_buf(4096, flags, NULL, &ino) == -EINVAL);
     assert(!heap_allocations && !buffer_puts && !allocated_buffer.references);
    } else {
     assert(cam_mem_util_get_dma_buf(4096, flags, &out, &ino) == expected);
     if (expected) {
      if (out || allocated_buffer.references) fprintf(stderr,
       "allocation errno=%d output=%p references=%u puts=%u frees=%u\n",
       expected, (void *)out, allocated_buffer.references, buffer_puts, buffer_frees);
      assert(!out && !allocated_buffer.references);
      if (lend_error) assert(lend_calls == 1 && buffer_puts == 1 && buffer_frees == 1);
      if (!flags) assert(!heap_allocations && !buffer_puts);
     } else {
      assert(out == &allocated_buffer && out->references == 1 && ino == 77);
      dma_buf_put(out); assert(buffer_puts == 1 && buffer_frees == 1);
     }
     if (camera_alloc_error) assert(heap_allocations == 2 && camera_warnings == 1);
    }
   } else if (!strncmp(name, "heap-core-", 10)) {
    u32 fd_flags = O_RDWR; u64 heap_flags = 0; size_t len = 4096; int expected = -EINVAL;
    if (!strcmp(name, "heap-core-allocator-errno")) { system_alloc_error = -EACCES; expected = -EACCES; }
    if (!strcmp(name, "heap-core-invalid-fd-flags")) fd_flags |= 0x40000000;
    if (!strcmp(name, "heap-core-invalid-heap-flags")) heap_flags = 1;
    if (!strcmp(name, "heap-core-zero-size")) len = 0;
    struct dma_buf *out = dma_heap_buffer_alloc(tbl.system_heap, len, fd_flags, heap_flags);
    assert(IS_ERR(out) && PTR_ERR(out) == expected && !allocated_buffer.references);
    assert(heap_allocations == (system_alloc_error ? 1U : 0U));
   }
   cam_mem_mgr_put_dma_heaps(); assert_no_camera_heap_refs();
   if (!strcmp(name, "heap-put-twice-no-underflow")) { cam_mem_mgr_put_dma_heaps(); assert_no_camera_heap_refs(); }
  }
 }
 assert(!allocated_buffer.references && !heap_list_lock.locked && !missing_reservation && !bugs);
 assert_no_camera_heap_refs(); unregister_heaps(); puts("ok"); return 0;
}
'''

HEAP_TEST_CASES = (
    "heap-find-core-ref-balanced", "heap-get-put-clears-owned-refs", "heap-put-twice-no-underflow",
    "heap-missing-system-is-error", "heap-missing-uncached-unwinds-refs", "heap-missing-display-unwinds-refs",
    "heap-optional-camera-missing", "heap-cache-allows-missing-uncached",
    "heap-alloc-primary-errno", "heap-alloc-camera-fallback", "heap-alloc-camera-fallback-errno",
    "heap-alloc-lend-error-clears-output", "heap-alloc-uncached-rejected-before-allocate",
    "heap-alloc-no-available-heap", "heap-alloc-null-output-argument",
    "heap-core-allocator-errno", "heap-core-invalid-fd-flags", "heap-core-invalid-heap-flags", "heap-core-zero-size",
)


class CameraHeapResourceTests(NativeTest, unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.files = {
            "memory": CAMERA / "drivers/cam_req_mgr/cam_mem_mgr.c",
            "memory_header": CAMERA / "drivers/cam_req_mgr/cam_mem_mgr.h",
            "uapi": CAMERA / "include/uapi/camera/media/cam_req_mgr.h",
            "common": CAMERA / "drivers/cam_utils/cam_common_util.h",
            "iosys": KERNEL / "include/linux/iosys-map.h",
            "heap": KERNEL / "drivers/dma-buf/dma-heap.c",
            "heap_header": KERNEL / "include/linux/dma-heap.h",
            "heap_uapi": KERNEL / "include/uapi/linux/dma-heap.h",
        }
        captured = {key: path.read_bytes() for key, path in cls.files.items()}
        text = {key: data.decode() for key, data in captured.items()}
        cls.source_hashes = {str(cls.files[key]): hashlib.sha256(data).hexdigest() for key, data in captured.items()}
        provenance = PROVENANCE[cls.__name__] = {
            "source_sha256": cls.source_hashes,
            "production_function_sha256": {}, "production_functions_executed": [],
            "passed_cases": [], "failed_cases": {}, "test_case_count": len(HEAP_TEST_CASES),
            "production_function_bodies_rewritten": False, "hardware_executed": False,
            "sanitizers": ["address", "undefined"],
            "resource_contracts_require_balanced_ownership": True,
            "coverage_limitations": [
                "Real dma_heap_find/put/buffer_alloc bodies run with modeled lists, krefs, mutexes, registered heaps and exporter allocation",
                "Heap release callback, file/inode metadata, secure lend, tracing and platform memory are host shims",
                "Resource contract failures are production-source findings, not a claim that camera CPU-map helpers failed",
                "Secure lend tests prove errno/ref/output ownership only, not VMID security or hardware behavior",
            ],
        }
        chunks = ["#line 1 \"camera_heap_resource_host_platform.c\"\n" + SHIM + HEAP_PLATFORM,
                  declaration(text["iosys"], "struct iosys_map {")]
        for name in re.findall(r"^#define\s+(CAM_MEM_FLAG_\w+)\s", text["uapi"], re.M):
            chunks.append(macro(text["uapi"], name))
        for name in ("CAM_MEM_MMU_MAX_HANDLE", "CAM_MEM_BUFQ_MAX"):
            chunks.append(macro(text["uapi"], name))
        for key, prefix in (
            ("memory_header", "enum cam_smmu_mapping_client {"),
            ("memory_header", "struct cam_mem_buf_queue {"), ("memory_header", "struct cam_mem_table {"),
            ("heap_header", "struct dma_heap_ops {"), ("heap", "struct dma_heap {"),
        ):
            chunks.append(declaration(text[key], prefix))
        for name in ("CAM_GET_TIMESTAMP", "CAM_GET_TIMESTAMP_DIFF_IN_MICRO"):
            chunks.append(macro(text["common"], name))
        for name in ("DMA_HEAP_VALID_FD_FLAGS", "DMA_HEAP_VALID_HEAP_FLAGS"):
            chunks.append(macro(text["heap_uapi"], name))
        chunks.extend([macro(text["memory"], "CAM_MAX_VMIDS"),
                       "\n#line 1 \"camera_heap_resource_host_boundaries.c\"\n" + HEAP_BOUNDARIES])
        for key, signature in (
            ("heap", "struct dma_heap *dma_heap_find("), ("heap", "void dma_heap_put("),
            ("heap", "struct dma_buf *dma_heap_buffer_alloc("),
            ("memory", "static void cam_mem_mgr_put_dma_heaps("),
            ("memory", "static int cam_mem_mgr_get_dma_heaps("),
            ("memory", "static int cam_mem_util_get_dma_buf("),
        ):
            body = production_function(text[key], signature)
            line = text[key][:text[key].index(body[:-1])].count("\n") + 1
            identity = str(cls.files[key]) + "::" + signature
            provenance["production_function_sha256"][identity] = hashlib.sha256(body.encode()).hexdigest()
            provenance["production_functions_executed"].append({
                "path": str(cls.files[key]), "signature": signature, "line": line,
            })
            chunks.append(f"\n#line {line} " + json.dumps(str(cls.files[key]), ensure_ascii=False) + "\n" + body)
        source = "\n".join(chunks) + "\n#line 1 \"camera_heap_resource_host_cases.c\"\n" + HEAP_CASES
        provenance["compiled_fixture_sha256"] = hashlib.sha256(source.encode()).hexdigest()
        provenance["fixture_compiled"] = False
        try:
            cls.compile(source, "camera-heap-resources-", extra_flags=(
                "-fno-pie", "-no-pie", "-Werror=incompatible-pointer-types", "-Werror=implicit-function-declaration",
            ))
        except AssertionError as error:
            provenance["fixture_compile_error"] = str(error)
            raise
        provenance["fixture_compiled"] = True
        cls.assert_source_snapshot("compilation")

    @classmethod
    def assert_source_snapshot(cls, phase):
        CameraCpuLifecycleTests.assert_source_snapshot.__func__(cls, phase)

    @classmethod
    def tearDownClass(cls):
        cls.assert_source_snapshot("execution")

    def check(self, case):
        try:
            super().check(case)
        except AssertionError as error:
            PROVENANCE[type(self).__name__]["failed_cases"][case] = str(error)
            raise
        PROVENANCE[type(self).__name__]["passed_cases"].append(case)


for case in HEAP_TEST_CASES:
    setattr(CameraHeapResourceTests, "test_" + case.replace("-", "_"), lambda self, c=case: self.check(c))


if __name__ == "__main__":
    program = unittest.main(verbosity=2, exit=False)
    print("PROVENANCE=" + json.dumps(PROVENANCE, ensure_ascii=False, sort_keys=True))
    raise SystemExit(0 if program.result.wasSuccessful() else 1)
