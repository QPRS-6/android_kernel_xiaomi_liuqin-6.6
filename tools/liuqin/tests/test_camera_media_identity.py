#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-only
"""Bounded HOST-ONLY camera media identity tests; run this fresh fixture alone.

Complete captured camera setup/release and Linux 6.6 registrar/MC enumeration
definitions are compiled, not rewritten. Public media UAPI values and descriptor
declarations come from include/uapi/linux/media.h, not the old fixture's tokens.
The frozen master fixture supplies extraction helpers ONLY: none of its tests,
translation-unit builders, assertions or completed-run provenance are executed.

Allocation, OS device/cdev services, locks, IDA, graph-walk storage and unrequested
operations are explicit checked host boundaries. Interface/link creation and
removal use real MC bodies, including the NULL-unsafe media_devnode_remove body.
HAL mode-0 matching is a bounded model of the parent's retained static byte
evidence, NOT execution of the HAL or an ioctl against a kernel/device.

No ADB, network, hardware, kernel/module build, image, boot or flash operation.
Every source is captured once and checked for drift after compilation/execution.
"""
import sys

sys.dont_write_bytecode = True

import hashlib
import importlib.util
import json
import os
from pathlib import Path
import re
import resource
import shlex
import signal
import subprocess
import unittest

from qseecom_test_support import KERNEL, NativeTest


HERE = Path(__file__).resolve()
FROZEN_HELPERS = HERE.with_name("test_camera_master_lifecycle.py")
SUPPORT = HERE.with_name("qseecom_test_support.py")
FROZEN_HELPERS_SHA256 = "dce9e7ad39368c034e937d58024608590045338e5dd663516d13dd18d213886e"
SUPPORT_SHA256 = "18c3bbcaed9abc1ff75bec80c988db3dc345e0d83adc7c590b6f2142051b4e96"
CAMERA = KERNEL.parent / "android_kernel_xiaomi_sm8450-modules-6.6/qcom/opensource/camera-kernel"
MASTER = CAMERA / "drivers/cam_req_mgr/cam_req_mgr_dev.c"
CURRENT_MASTER_SHA256 = "0605c30583568f9b27981464d9f755ba2eb6c6d44a97f26f777cbe663e703ca5"
MASTER_HEADER = MASTER.with_suffix(".h")
CAMERA_UAPI = CAMERA / "include/uapi/camera/media/cam_req_mgr.h"
HISTORICAL_MASTER = Path("/tmp/opencode/v63-camera-build17/camera/drivers/cam_req_mgr/cam_req_mgr_dev.c")
HISTORICAL_MASTER_SHA256 = "e4b5bc6a2e79338a29e636ae501397e8f9f1163bf6f709abc34e6b94c37aea1d"
VIDEO_CORE = KERNEL / "drivers/media/v4l2-core/v4l2-dev.c"
DEVICE_CORE = VIDEO_CORE.with_name("v4l2-device.c")
VIDEO_HEADER = KERNEL / "include/media/v4l2-dev.h"
DEVICE_HEADER = VIDEO_HEADER.with_name("v4l2-device.h")
MEDIA_CORE = KERNEL / "drivers/media/mc/mc-device.c"
ENTITY_CORE = MEDIA_CORE.with_name("mc-entity.c")
MEDIA_HEADER = KERNEL / "include/media/media-device.h"
ENTITY_HEADER = MEDIA_HEADER.with_name("media-entity.h")
MEDIA_UAPI = KERNEL / "include/uapi/linux/media.h"
VIDEO_UAPI = MEDIA_UAPI.with_name("videodev2.h")
REVIEW = KERNEL / "dist/host-v64-camera-review-20261125-01"
HAL_WITNESS = REVIEW / "camera-hal-code-witnesses-pass02.json"
HAL_INITIALIZE = REVIEW / "camera-hal-initialize-disassembly.log"
HAL_ENUMERATE = REVIEW / "camera-hal-enumerate-disassembly.log"
SNAPSHOTS = {}
PROVENANCE = {}


def digest(data):
    return hashlib.sha256(data).hexdigest()


def snapshot(path):
    if path not in SNAPSHOTS:
        SNAPSHOTS[path] = path.read_bytes()
    return SNAPSHOTS[path].decode("utf-8")


def frozen_helpers():
    snapshot(FROZEN_HELPERS)
    snapshot(SUPPORT)
    if digest(SNAPSHOTS[FROZEN_HELPERS]) != FROZEN_HELPERS_SHA256:
        raise AssertionError("frozen v63 helper fixture changed; no legacy tests will be run")
    if digest(SNAPSHOTS[SUPPORT]) != SUPPORT_SHA256:
        raise AssertionError("frozen NativeTest/extraction support changed")
    spec = importlib.util.spec_from_file_location("_camera_media_frozen_extraction_only", FROZEN_HELPERS)
    module = importlib.util.module_from_spec(spec)
    # A non-__main__ module name prevents its unittest.main block from running.
    # Compile the checked captured bytes, not a second read by the import loader.
    exec(compile(SNAPSHOTS[FROZEN_HELPERS], str(FROZEN_HELPERS), "exec"), module.__dict__)
    return module


def capture(path, signature, record, helpers, kind="function"):
    text = snapshot(path)
    if kind == "function":
        body = helpers.production_function(text, signature)
    elif kind == "declaration":
        body = helpers.declaration(text, signature)
    else:
        lines = text.splitlines(keepends=True)
        pattern = re.compile(r"^#\s*define\s+" + re.escape(signature) + r"(?:\(|\s)")
        start = next(i for i, line in enumerate(lines) if pattern.match(line))
        end = start
        while lines[end].rstrip().endswith("\\"):
            end += 1
        body = "".join(lines[start:end + 1])
    line = text[:text.index(body.rstrip("\n"))].count("\n") + 1
    record["production_" + kind + "s"].append({
        "path": str(path), "signature": signature, "line": line, "sha256": digest(body.encode()),
    })
    record["production_" + kind + "_sha256"][str(path) + "::" + signature] = digest(body.encode())
    return "\n#line " + str(line) + " " + json.dumps(str(path), ensure_ascii=False) + "\n" + body


def host_section(body):
    text = snapshot(HERE)
    line = text[:text.index(body)].count("\n") + 1
    return "\n#line " + str(line) + " " + json.dumps(str(HERE), ensure_ascii=False) + "\n" + body


PRIMITIVES = r'''
#include <assert.h>
#include <errno.h>
#include <limits.h>
#include <stdbool.h>
#include <stddef.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/ioctl.h>
typedef uint8_t u8, __u8;
typedef uint16_t u16, __u16;
typedef uint32_t u32, __u32;
typedef uint64_t u64, __u64;
typedef int32_t __s32;
typedef int64_t __s64;
typedef struct { int value; } atomic_t;
#define __user
#define __must_check
#define GFP_KERNEL 0
#define IS_ENABLED(x) (x)
#define CONFIG_MEDIA_CONTROLLER 1
#define LINUX_VERSION_CODE ((6 << 16) | (6 << 8) | 144)
#define ARRAY_SIZE(a) (sizeof(a) / sizeof((a)[0]))
#define container_of(p, t, m) ((t *)((char *)(p) - offsetof(t, m)))
#define GENMASK_ULL(h, l) ((~0ULL << (l)) & (~0ULL >> (63 - (h))))
#define max(a, b) ((a) > (b) ? (a) : (b))
#define ERR_PTR(e) ((void *)(intptr_t)(e))
#define PTR_ERR(p) ((long)(intptr_t)(p))
#define IS_ERR(p) ((uintptr_t)(p) >= (uintptr_t)-4095)
#define BUG_ON(x) assert(!(x))
static unsigned warnings, diagnostics;
#define WARN_ON(x) ((x) ? (warnings++, true) : false)
#define CAM_CRM 0
#define CAM_ERR(...) ((void)diagnostics++)
#define CAM_DBG(...) ((void)0)
#define pr_warn(...) ((void)diagnostics++)
#define pr_err(...) ((void)diagnostics++)
#define dev_warn(...) ((void)diagnostics++)
#define dev_dbg(...) ((void)0)
#define __MUTEX_INITIALIZER(m) { .initialized = true }
#define __SPIN_LOCK_UNLOCKED(m) { .initialized = true }
struct mutex { bool initialized, held; };
typedef struct { bool initialized, held; } spinlock_t;
struct list_head { struct list_head *next, *prev; };
struct kref { unsigned count; };
struct module { unsigned refs; };
struct device_driver { const char *name; struct module *owner; };
struct device {
 struct device_driver *driver;
 struct device *parent;
 void *data, *class;
 unsigned refs, devt;
 bool registered, parent_ref;
 void (*release)(struct device *);
 char name[64];
};
struct platform_device { struct device dev; };
struct cdev { const void *ops; struct module *owner; bool added; };
struct ida { bool initialized, used[256]; unsigned next; };
struct media_device;
struct media_entity;
struct media_pad;
struct media_interface;
struct media_pipeline;
struct media_device_ops;
struct media_entity_operations;
struct v4l2_device;
struct video_device;
struct v4l2_subdev;
struct v4l2_fh;
struct v4l2_ctrl_handler;
'''


HOST_TYPES = r'''
/* Reduced host peripheral types; real media graph/UAPI structures are above. */
struct v4l2_prio_state { unsigned host; };
struct v4l2_file_operations { struct module *owner; };
struct v4l2_ioctl_ops { unsigned host; };
struct v4l2_device {
 struct device *dev;
 struct media_device *mdev;
 struct list_head subdevs;
 spinlock_t lock;
 char name[64];
 struct v4l2_ctrl_handler *ctrl_handler;
 struct v4l2_prio_state prio;
 struct kref ref;
 void (*release)(struct v4l2_device *);
};
struct v4l2_subdev { struct list_head list; unsigned flags; };
#define V4L2_SUBDEV_FL_IS_I2C 4
#define V4L2_SUBDEV_FL_IS_SPI 8
struct video_device {
 struct v4l2_device *v4l2_dev;
 struct device dev;
 struct device *dev_parent;
 char name[64];
 const struct v4l2_file_operations *fops;
 const struct v4l2_ioctl_ops *ioctl_ops;
 struct v4l2_ctrl_handler *ctrl_handler;
 struct v4l2_prio_state *prio;
 void (*release)(struct video_device *);
 int minor, num, index;
 enum vfl_devnode_type vfl_type;
 enum vfl_devnode_direction vfl_dir;
 unsigned device_caps, dev_debug;
 unsigned long flags;
 spinlock_t fh_lock;
 struct list_head fh_list;
 struct media_entity entity;
 struct media_intf_devnode *intf_devnode;
 struct cdev *cdev;
 void *data;
};
struct media_devnode { struct device dev; bool registered; };
'''


HISTORICAL_HOST_PARENT_TYPE = r'''
/* Historical source never uses the new private parent. This type only lets
 * shared HOST allocation classification compile; no historical object has it. */
struct cam_video_parent { struct v4l2_device v4l2; struct v4l2_device *master; };
'''


BOUNDARIES = r'''
/* Allocation storage is really freed; the ledger never makes removal tolerant. */
enum allocation_kind { HOST_OTHER, HOST_VIDEO, HOST_MEDIA, HOST_INTF, HOST_LINK };
struct allocation {
 void *ptr;
 size_t size;
 enum allocation_kind kind;
 bool live;
};
static struct allocation allocations[256];
static unsigned allocated, freed, live;
static bool fail_video_alloc, fail_parent_alloc, fail_cdev_alloc, fail_intf_alloc, fail_link_alloc;
static int cdev_error, device_error, ida_error, walk_error, pads_error;
static unsigned cdev_adds, cdev_dels, device_registers, device_unregisters, video_callbacks;
static unsigned intf_alloc_attempts, intf_frees, link_alloc_attempts, link_frees;
static unsigned pads_inits, pads_cleanups, ida_allocs, ida_frees;
static unsigned lock_entries, lock_exits;
static bool pads_live[256];
static struct module root_module;
static struct device_driver root_driver = { "camera-host", &root_module };
static struct platform_device platform = {
 .dev = { .driver = &root_driver, .refs = 1, .name = "host-camera-root" },
};
static struct mutex videodev_lock = __MUTEX_INITIALIZER(videodev_lock);
static struct video_device *video_devices[VIDEO_NUM_DEVICES];
static bool node_used[VFL_TYPE_MAX][VIDEO_NUM_DEVICES];
static struct { unsigned host; } video_class, v4l2_fops;
#define THIS_MODULE (&root_module)
#define MKDEV(major, minor) (((major) << 8) | (minor))
#define to_video_device(d) container_of(d, struct video_device, dev)
/* Unrequested ioctl/file operations are not exercised or claimed. */
static const struct v4l2_ioctl_ops g_cam_ioctl_ops = { 0 };
static struct v4l2_file_operations g_cam_fops = { .owner = THIS_MODULE };

struct identity_watch {
 struct video_device *video;
 struct media_device *media;
 unsigned allocation_index;
 unsigned pre_type, core_type, last_type, writes_under_graph_mutex;
 bool core_returned, write_after_core_return, unpublished_identity_write;
};
static struct identity_watch watches[32];
static unsigned watch_count;
static bool synthetic_data_change;
static int last_core_return;
static unsigned register_returns, media_enum_calls, media_info_calls;
static long last_enum_error;
static unsigned last_enum_type, last_enum_id;
static int last_hal_return = -99;

int __video_register_device(struct video_device *, enum vfl_devnode_type, int, int, struct module *);
void video_unregister_device(struct video_device *);
void video_device_release(struct video_device *);
int v4l2_device_put(struct v4l2_device *);
void media_device_unregister_entity(struct media_entity *);
void __media_remove_intf_link(struct media_link *);
void __media_remove_intf_links(struct media_interface *);
void media_remove_intf_links(struct media_interface *);
void media_devnode_remove(struct media_intf_devnode *);

static struct allocation *allocation(const void *ptr)
{
 for (unsigned i = allocated; i; i--)
  if (allocations[i - 1].ptr == ptr)
   return &allocations[i - 1];
 return NULL;
}
static bool alive(const void *ptr)
{
 struct allocation *a = allocation(ptr);
 return a && a->live;
}
static struct identity_watch *watch(struct video_device *v)
{
 for (unsigned i = watch_count; i; i--)
  if (watches[i - 1].video == v)
   return &watches[i - 1];
 return NULL;
}
static void observe_type_writes(void)
{
 for (unsigned i = 0; i < watch_count; i++) {
  struct identity_watch *w = &watches[i];
  if (!w->core_returned || !alive(w->video) || allocation(w->video) != &allocations[w->allocation_index])
   continue;
  unsigned type = w->video->entity.function;
  if (type == w->last_type)
   continue;
  bool published = false;
  if (w->media && alive(w->media)) {
   struct list_head *h = &w->media->entities;
   for (struct list_head *p = h->next; p != h; p = p->next)
    if (p == &w->video->entity.graph_obj.list)
     published = true;
  }
  assert(!published || w->media->graph_mutex.held);
  if (!synthetic_data_change) {
   assert(type == CAM_VNODE_DEVICE_TYPE);
   assert(!videodev_lock.held && w->video->dev.registered);
   if (published) {
    assert(w->last_type == MEDIA_ENT_F_IO_V4L);
    w->writes_under_graph_mutex++;
   } else {
    assert(HOST_CURRENT && w->last_type == MEDIA_ENT_F_UNKNOWN &&
           !w->video->entity.graph_obj.mdev && !w->video->v4l2_dev->mdev);
    w->unpublished_identity_write = true;
   }
   w->write_after_core_return = true;
  }
  w->last_type = type;
 }
}
static void *kzalloc(size_t size, int flags)
{
 assert(size && flags == GFP_KERNEL);
 enum allocation_kind kind = HOST_OTHER;
 if (size == sizeof(struct video_device)) {
  kind = HOST_VIDEO;
  if (fail_video_alloc)
   return NULL;
 } else if (size == sizeof(struct media_device)) {
  kind = HOST_MEDIA;
 } else if (size == sizeof(struct cam_video_parent) && fail_parent_alloc) {
  return NULL;
 } else if (size == sizeof(struct cdev) && fail_cdev_alloc) {
  return NULL;
 } else if (size == sizeof(struct media_intf_devnode)) {
  kind = HOST_INTF;
  intf_alloc_attempts++;
  if (fail_intf_alloc)
   return NULL;
 } else if (size == sizeof(struct media_link)) {
  kind = HOST_LINK;
  link_alloc_attempts++;
  if (fail_link_alloc)
   return NULL;
 }
 assert(allocated < ARRAY_SIZE(allocations));
 void *ptr = calloc(1, size);
 assert(ptr);
 allocations[allocated++] = (struct allocation){ ptr, size, kind, true };
 live++;
 return ptr;
}
static void kfree(void *ptr)
{
 if (!ptr)
  return;
 observe_type_writes();
 struct allocation *a = allocation(ptr);
 assert(a && a->live && "real cleanup must not double-free a host allocation");
 if (a->kind == HOST_VIDEO) {
  struct video_device *v = ptr;
  assert(!(v->flags & (1UL << V4L2_FL_REGISTERED)) && !v->dev.refs);
  assert(!pads_live[a - allocations] && "preserve legacy entity cleanup ownership assertion");
  assert(!v->entity.graph_obj.mdev && "do not free an entity still associated with MC");
 } else if (a->kind == HOST_MEDIA) {
  struct media_device *m = ptr;
  assert(!m->devnode && !m->graph_mutex.initialized && !m->req_queue_mutex.initialized);
  assert(!m->entity_internal_idx.initialized);
  assert(m->entities.next == &m->entities && m->interfaces.next == &m->interfaces);
  assert(m->links.next == &m->links && m->pads.next == &m->pads);
 } else if (a->kind == HOST_INTF) {
  struct media_intf_devnode *i = ptr;
  assert(!i->intf.graph_obj.mdev && i->intf.links.next == &i->intf.links);
  intf_frees++;
 } else if (a->kind == HOST_LINK) {
  assert(!((struct media_link *)ptr)->graph_obj.mdev);
  link_frees++;
 }
 for (unsigned i = 0; i < allocated; i++) {
  if (!allocations[i].live || allocations[i].kind != HOST_VIDEO || allocations[i].ptr == ptr)
   continue;
  struct video_device *v = allocations[i].ptr;
  uintptr_t parent = (uintptr_t)v->v4l2_dev, start = (uintptr_t)ptr;
  assert(!(parent >= start && parent - start < a->size) &&
         "a live video reference must pin its actual V4L2 parent allocation");
 }
 a->live = false;
 live--;
 freed++;
 free(ptr);
}
static void mutex_init(struct mutex *m)
{
 assert(m && !m->initialized && !m->held);
 m->initialized = true;
}
static void mutex_lock(struct mutex *m)
{
 observe_type_writes();
 assert(m && m->initialized && !m->held);
 m->held = true;
 lock_entries++;
}
static void mutex_unlock(struct mutex *m)
{
 assert(m && m->initialized && m->held);
 observe_type_writes();
 m->held = false;
 lock_exits++;
}
static void mutex_destroy(struct mutex *m)
{
 assert(m && m->initialized && !m->held);
 m->initialized = false;
}
static void spin_lock_init(spinlock_t *s)
{
 assert(s && !s->held);
 s->initialized = true;
}
static void INIT_LIST_HEAD(struct list_head *h) { h->next = h->prev = h; }
static bool list_empty(const struct list_head *h)
{
 assert(h && h->next && h->prev);
 return h->next == h;
}
static void list_add_tail(struct list_head *e, struct list_head *h)
{
 assert(h && h->prev && h->prev->next == h);
 if (HOST_CURRENT && g_dev.v4l2_dev && g_dev.v4l2_dev->mdev) {
  struct media_device *m = g_dev.v4l2_dev->mdev;
  if (h == &m->entities || h == &m->interfaces || h == &m->links || h == &m->pads)
   assert(m->graph_mutex.held && "actual MC graph publication must hold its graph_mutex");
 }
 e->prev = h->prev;
 e->next = h;
 h->prev->next = e;
 h->prev = e;
}
static void list_del(struct list_head *e)
{
 assert(e && e->next && e->prev && e->next->prev == e && e->prev->next == e);
 e->prev->next = e->next;
 e->next->prev = e->prev;
 e->next = e->prev = NULL;
}
#define list_entry(p, t, m) container_of(p, t, m)
#define list_for_each_entry(p, h, m) \
 for ((p) = list_entry((h)->next, __typeof__(*(p)), m); &(p)->m != (h); \
      (p) = list_entry((p)->m.next, __typeof__(*(p)), m))
#define list_for_each_entry_safe(p, n, h, m) \
 for ((p) = list_entry((h)->next, __typeof__(*(p)), m), \
      (n) = list_entry((p)->m.next, __typeof__(*(p)), m); &(p)->m != (h); \
      (p) = (n), (n) = list_entry((n)->m.next, __typeof__(*(n)), m))
static void kref_init(struct kref *r) { r->count = 1; }
static void kref_get(struct kref *r) { assert(r && r->count && r->count < UINT_MAX); r->count++; }
static int kref_put(struct kref *r, void (*release)(struct kref *))
{
 assert(r && r->count);
 if (--r->count)
  return 0;
 release(r);
 return 1;
}
static bool test_bit(unsigned bit, const unsigned long *p) { return !!(*p & (1UL << bit)); }
static void set_bit(unsigned bit, unsigned long *p) { *p |= 1UL << bit; }
static void clear_bit(unsigned bit, unsigned long *p) { *p &= ~(1UL << bit); }
#define strlcpy host_strlcpy
static size_t host_strlcpy(char *out, const char *in, size_t size)
{
 size_t len = strlen(in);
 assert(size);
 snprintf(out, size, "%s", in);
 return len;
}
static long strscpy(char *out, const char *in, size_t size) { return (long)strlcpy(out, in, size); }
/* Real dev_name returns a dynamically named kobject, not a fixed-size C array.
 * Keep that host API boundary opaque without lowering any WERROR checks. */
static __attribute__((noinline)) const char *dev_name(struct device *d) { assert(d); return d->name; }
static void *dev_get_drvdata(struct device *d) { assert(d); return d->data; }
static void dev_set_drvdata(struct device *d, void *data) { assert(d); d->data = data; }
static struct device *get_device(struct device *d)
{
 if (d) { assert(d->refs); d->refs++; }
 return d;
}
static void put_device(struct device *d)
{
 if (!d)
  return;
 assert(d->refs);
 if (--d->refs)
  return;
 assert(d->release);
 struct device *parent = d->parent_ref ? d->parent : NULL;
 assert(d != &platform.dev);
 video_callbacks++;
 d->release(d);
 if (parent)
  put_device(parent);
}
static int device_register(struct device *d)
{
 assert(d && !d->refs && d->release && d->parent == &platform.dev);
 device_registers++;
 d->refs = 1;
 if (device_error)
  return device_error;
 d->registered = true;
 get_device(d->parent);
 d->parent_ref = true;
 return 0;
}
static void device_unregister(struct device *d)
{
 assert(d && d->registered && d->refs);
 d->registered = false;
 device_unregisters++;
 put_device(d);
}
static int dev_set_name(struct device *d, const char *format, const char *base, int num)
{ return snprintf(d->name, sizeof(d->name), format, base, num); }
static void video_set_drvdata(struct video_device *v, void *data) { assert(alive(v)); v->data = data; }
static void *video_get_drvdata(struct video_device *v) { assert(alive(v)); return v->data; }
static const char *video_device_node_name(struct video_device *v)
{
 assert(alive(v));
 observe_type_writes();
 return v->dev.name;
}
static bool video_is_registered(struct video_device *v)
{ assert(alive(v)); return test_bit(V4L2_FL_REGISTERED, &v->flags); }
static void v4l2_prio_init(struct v4l2_prio_state *p) { p->host = 0; }
static void v4l2_device_unregister_subdev(struct v4l2_subdev *s)
{ (void)s; assert(!"unrequested subdevice operation"); }
static void v4l2_i2c_subdev_unregister(struct v4l2_subdev *s)
{ (void)s; assert(!"unrequested I2C operation"); }
static void v4l2_spi_subdev_unregister(struct v4l2_subdev *s)
{ (void)s; assert(!"unrequested SPI operation"); }
static void v4l2_event_wake_all(struct video_device *v) { assert(alive(v)); }
static void determine_valid_ioctls(struct video_device *v) { assert(alive(v) && v->ioctl_ops); }
static int get_index(struct video_device *v) { assert(alive(v)); return 0; }
static int devnode_find(struct video_device *v, int from, int to)
{
 assert(from >= 0 && to <= VIDEO_NUM_DEVICES);
 for (int i = from; i < to; i++)
  if (!node_used[v->vfl_type][i])
   return i;
 return to;
}
static void devnode_set(struct video_device *v)
{ assert(!node_used[v->vfl_type][v->num]); node_used[v->vfl_type][v->num] = true; }
static void devnode_clear(struct video_device *v)
{ assert(node_used[v->vfl_type][v->num]); node_used[v->vfl_type][v->num] = false; }
static struct cdev *cdev_alloc(void) { return kzalloc(sizeof(struct cdev), GFP_KERNEL); }
static int cdev_add(struct cdev *c, unsigned devt, unsigned count)
{
 assert(alive(c) && devt && count == 1);
 cdev_adds++;
 if (cdev_error)
  return cdev_error;
 c->added = true;
 return 0;
}
static void cdev_del(struct cdev *c)
{
 assert(alive(c) && c->added);
 c->added = false;
 cdev_dels++;
 kfree(c);
}
static void ida_init(struct ida *ida) { assert(!ida->initialized); ida->initialized = true; ida->next = 1; }
static int ida_alloc_min(struct ida *ida, unsigned min, int flags)
{
 assert(ida->initialized && min == 1 && flags == GFP_KERNEL);
 ida_allocs++;
 if (ida_error)
  return ida_error;
 assert(ida->next < ARRAY_SIZE(ida->used));
 unsigned id = ida->next++;
 assert(!ida->used[id]);
 ida->used[id] = true;
 return (int)id;
}
static void ida_free(struct ida *ida, unsigned id)
{
 assert(ida->initialized && id < ARRAY_SIZE(ida->used) && ida->used[id]);
 ida->used[id] = false;
 ida_frees++;
}
static void ida_destroy(struct ida *ida)
{
 assert(ida->initialized);
 for (unsigned i = 0; i < ARRAY_SIZE(ida->used); i++)
  assert(!ida->used[i]);
 ida->initialized = false;
}
static void atomic_set(atomic_t *a, int value) { a->value = value; }
static void media_set_bus_info(char *out, size_t size, struct device *d)
{ (void)d; strlcpy(out, "platform:host-only", size); }
static void dev_dbg_obj(const char *name, struct media_gobj *gobj) { assert(name && gobj); }
static int media_graph_walk_init(struct media_graph *walk, struct media_device *m)
{
 assert(alive(m) && m->graph_mutex.held);
 if (walk_error)
  return walk_error;
 walk->ent_enum.idx_max = 256;
 return 0;
}
static void media_graph_walk_cleanup(struct media_graph *walk) { walk->ent_enum.idx_max = 0; }
static void __media_entity_remove_links(struct media_entity *e)
{
 assert(e->graph_obj.mdev && e->graph_obj.mdev->graph_mutex.held);
 assert(list_empty(&e->links) && !e->num_links && !e->num_backlinks &&
        "unrequested pad/data links are not modeled as successful removal");
}
static void __media_device_unregister_entity_notify(struct media_device *m, struct media_entity_notify *n)
{
 assert(m && n);
 assert(!"unrequested MC entity-notify teardown");
}
static int media_entity_pads_init(struct media_entity *e, u16 count, struct media_pad *pads)
{
 struct video_device *v = container_of(e, struct video_device, entity);
 struct allocation *a = allocation(v);
 assert(a && a->live && a->kind == HOST_VIDEO && !pads_live[a - allocations]);
 assert(!count && !pads);
 pads_inits++;
 if (pads_error)
  return pads_error;
 e->num_pads = count;
 e->pads = pads;
 pads_live[a - allocations] = true;
 return 0;
}
static void media_entity_cleanup(struct media_entity *e)
{
 struct allocation *a = allocation(container_of(e, struct video_device, entity));
 assert(a && a->live && pads_live[a - allocations]);
 pads_live[a - allocations] = false;
 pads_cleanups++;
}
static int media_device_register(struct media_device *m)
{
 assert(alive(m) && m->graph_mutex.initialized && !m->devnode && m->dev == &platform.dev);
 assert(!strcmp(m->model, CAM_REQ_MGR_VNODE_NAME));
 m->devnode = kzalloc(sizeof(*m->devnode), GFP_KERNEL);
 assert(m->devnode);
 m->devnode->registered = true;
 return 0;
}
static bool media_devnode_is_registered(struct media_devnode *d) { return d && d->registered; }
static void media_devnode_unregister_prepare(struct media_devnode *d)
{ assert(alive(d) && d->registered); d->registered = false; }
static void media_devnode_unregister(struct media_devnode *d) { assert(alive(d) && !d->registered); kfree(d); }
static void device_remove_file(struct device *d, const void *attr) { assert(d && attr); }
static const unsigned dev_attr_model;
'''


REGISTER_BOUNDARY = r'''
/* Host pre-wrapper contract is deliberately profile-specific. The historical
 * custom-before-register assertion is retained, NOT changed in the frozen file.
 * Current source starts generic/unknown and must establish its real identity
 * through the actual MC APIs after the core registrar returned successfully. */
static int video_register_device(struct video_device *v, enum vfl_devnode_type type, int nr)
{
 assert(alive(v) && type == VFL_TYPE_VIDEO && nr == -1);
 struct allocation *a = allocation(v);
 assert(pads_live[a - allocations] && v->entity.name == v->name);
 assert(v->fops == &g_cam_fops && v->ioctl_ops == &g_cam_ioctl_ops);
 assert(v->release == cam_video_device_release && v->device_caps == V4L2_CAP_VIDEO_CAPTURE);
 assert(!g_dev.ready && !g_dev.state && !g_dev.count && !g_dev.open_cnt);
 assert(watch_count < ARRAY_SIZE(watches));
 struct identity_watch *w = &watches[watch_count++];
 w->video = v;
 w->media = g_dev.v4l2_dev->mdev;
 w->allocation_index = (unsigned)(a - allocations);
 w->pre_type = v->entity.function;
 if (HOST_CURRENT) {
  assert(v->entity.function == MEDIA_ENT_F_UNKNOWN);
  assert(v->v4l2_dev != g_dev.v4l2_dev && !v->v4l2_dev->mdev);
  assert(v->dev_parent == &platform.dev && v->prio == &g_dev.v4l2_dev->prio);
#if HOST_CURRENT
  assert(v->v4l2_dev->release == cam_video_parent_release);
#endif
 } else {
  assert(v->entity.function == CAM_VNODE_DEVICE_TYPE && v->v4l2_dev == g_dev.v4l2_dev);
 }
 unsigned before_intfs = intf_alloc_attempts, before_links = link_alloc_attempts;
 int rc = __video_register_device(v, type, nr, 1, v->fops->owner);
 register_returns++;
 last_core_return = rc;
 if (!rc) {
  assert(alive(v) && video_is_registered(v) && v->dev.registered);
  assert(!videodev_lock.held && v->dev.refs == 1);
  w->core_returned = true;
  w->core_type = w->last_type = v->entity.function;
  if (HOST_CURRENT) {
   assert(w->core_type == MEDIA_ENT_F_UNKNOWN && !v->intf_devnode);
   assert(!v->entity.graph_obj.mdev && intf_alloc_attempts == before_intfs && link_alloc_attempts == before_links);
  } else {
   assert(w->core_type == MEDIA_ENT_F_IO_V4L);
  }
 }
 return rc;
}
'''


HAL_MODEL = r'''
_Static_assert(sizeof(struct media_device_info) == 256, "real DEVICE_INFO UAPI size");
_Static_assert(offsetof(struct media_device_info, model) == 16, "real model offset");
_Static_assert(sizeof(struct media_entity_desc) == 256, "real ENUM_ENTITIES UAPI size");
_Static_assert(offsetof(struct media_entity_desc, type) == 0x24, "HAL ldr w8 +0x24");
_Static_assert(offsetof(struct media_entity_desc, dev) == 72, "real legacy dev major/minor offset");
_Static_assert(sizeof(((struct media_entity_desc *)0)->raw) == 184, "real UAPI union");
_Static_assert(MEDIA_IOC_DEVICE_INFO == 0xc1007c00UL, "retained HAL ioctl bytes");
_Static_assert(MEDIA_IOC_ENUM_ENTITIES == 0xc1007c01UL, "retained HAL ioctl bytes");
_Static_assert(MEDIA_ENT_F_IO_V4L == 0x10001, "not frozen fixture token 1");
_Static_assert(CAM_VNODE_DEVICE_TYPE == 0x10000, "QCOM request-manager identity");

static long host_enum(struct media_device *m, struct media_entity_desc *desc)
{
 assert(alive(m) && m->devnode && m->devnode->registered);
 mutex_lock(&m->graph_mutex);
 assert(m->graph_mutex.held);
 long rc = media_device_enum_entities(m, desc);
 media_enum_calls++;
 last_enum_error = rc;
 if (!rc) {
  last_enum_type = desc->type;
  last_enum_id = desc->id;
 }
 mutex_unlock(&m->graph_mutex);
 return rc;
}
static long host_info(struct media_device *m, struct media_device_info *info)
{
 assert(alive(m) && m->devnode && m->devnode->registered);
 mutex_lock(&m->graph_mutex);
 long rc = media_device_get_info(m, info);
 media_info_calls++;
 mutex_unlock(&m->graph_mutex);
 return rc;
}
static u32 hal_type_at_byte_offset_0x24(const struct media_entity_desc *desc)
{
 u32 type;
 memcpy(&type, (const unsigned char *)desc + 0x24, sizeof(type));
 return type;
}
/* BOUNDED MODE-0 selector model, not a replacement HAL or complete CFG.
 * Parent byte evidence: w0=0/w1=0x10000 at 0x132cb04/08, return==1 required;
 * 20-byte model compare, first entity id=1, type load at desc+0x24,
 * exact cmp w8,w20 and NEXT on mismatch. No fd is opened and no ioctl issued. */
static int hal_mode0_selector(struct media_device *m, u32 mode, u32 expected_type)
{
 assert(mode == 0 && "other HAL enumeration modes are out of scope");
 struct media_device_info info;
 memset(&info, 0xa5, sizeof(info));
 if (host_info(m, &info))
  return 0;
 if (memcmp(info.model, "cam-req-mgr-devnode", sizeof("cam-req-mgr-devnode")))
  return 0;
 struct media_entity_desc desc = { .id = 1 };
 for (unsigned i = 0; i < 16; i++) {
  if (host_enum(m, &desc))
   return 0;
  if (hal_type_at_byte_offset_0x24(&desc) == expected_type)
   return 1;
  u32 next = desc.id | MEDIA_ENT_ID_FLAG_NEXT;
  memset(&desc, 0, sizeof(desc));
  desc.id = next;
 }
 assert(!"bounded host graph exhausted without a terminal enum result");
 return 0;
}
static int hal_request_manager_selector(struct media_device *m)
{
 last_hal_return = hal_mode0_selector(m, 0, 0x10000);
 return last_hal_return;
}
'''


CASES = r'''
static bool is_case(const char *name, const char *expected) { return !strcmp(name, expected); }
static unsigned count_list(const struct list_head *h)
{
 assert(h && h->next && h->prev);
 unsigned count = 0;
 for (const struct list_head *p = h->next; p != h; p = p->next) {
  assert(p && p->next && p->prev && p->next->prev == p && p->prev->next == p);
  assert(++count <= 32);
 }
 return count;
}
static bool entity_member(struct media_device *m, struct media_entity *e)
{
 struct media_entity *p;
 media_device_for_each_entity(p, m)
  if (p == e)
   return true;
 return false;
}
static void locks_balanced(void)
{
 assert(!videodev_lock.held && lock_entries == lock_exits);
 assert(g_dev.cam_lock.initialized && !g_dev.cam_lock.held);
 assert(g_dev.dev_lock.initialized && !g_dev.dev_lock.held);
 assert(g_dev.cam_eventq_lock.initialized && !g_dev.cam_eventq_lock.held);
 assert(!g_dev.state && !g_dev.ready && !g_dev.count && !g_dev.open_cnt && !g_dev.cam_eventq);
}
static void graph_counts(struct media_device *m, unsigned entities, unsigned interfaces, unsigned links)
{
 assert(alive(m) && !m->graph_mutex.held);
 assert(count_list(&m->entities) == entities && count_list(&m->interfaces) == interfaces);
 assert(count_list(&m->links) == links && list_empty(&m->pads));
}
static void root_setup(bool media)
{
 unsigned initial_platform_refs = platform.dev.refs;
 assert(!platform.dev.data && !g_dev.v4l2_dev && !g_dev.video);
 assert(!cam_v4l2_device_setup(&platform.dev));
 assert(g_dev.v4l2_dev && g_dev.v4l2_dev->ref.count == 1);
 assert(platform.dev.data == g_dev.v4l2_dev && platform.dev.refs == initial_platform_refs + 1);
 if (media) {
  assert(!cam_media_device_setup(&platform.dev));
  graph_counts(g_dev.v4l2_dev->mdev, 0, 0, 0);
 }
}
static void root_cleanup(bool media)
{
 if (g_dev.video)
  cam_video_device_cleanup();
 if (media)
  cam_media_device_cleanup();
 cam_v4l2_device_cleanup();
 assert(!g_dev.video && !g_dev.v4l2_dev && !platform.dev.data);
}
static void all_released(void)
{
 locks_balanced();
 assert(!live && allocated == freed && platform.dev.refs == 1 && !platform.dev.data);
 assert(!g_dev.video && !g_dev.v4l2_dev && !root_module.refs);
 for (unsigned i = 0; i < VIDEO_NUM_DEVICES; i++)
  assert(!video_devices[i]);
 for (unsigned type = 0; type < VFL_TYPE_MAX; type++)
  for (unsigned i = 0; i < VIDEO_NUM_DEVICES; i++)
   assert(!node_used[type][i]);
 for (unsigned i = 0; i < allocated; i++)
  assert(!allocations[i].live && !pads_live[i]);
}
static void report_observation(const char *name)
{
 struct video_device *v = g_dev.video;
 struct media_device *m = g_dev.v4l2_dev ? g_dev.v4l2_dev->mdev : NULL;
 struct identity_watch *w = watch_count ? &watches[watch_count - 1] : NULL;
 fprintf(stderr,
  "OBSERVATION={\"case\":\"%s\",\"profile\":\"%s\",\"core_return\":%d,"
  "\"pre_type\":%u,\"core_type\":%u,\"final_type\":%u,\"hal_return\":%d,"
  "\"last_enum_type\":%u,\"last_enum_error\":%ld,\"enum_calls\":%u,"
  "\"entities\":%u,\"interfaces\":%u,\"links\":%u,\"intf_frees\":%u,"
  "\"link_frees\":%u,\"video_callbacks\":%u,\"live_allocations\":%u}\n",
  name, HOST_CURRENT ? "current" : "unmodified-v63", last_core_return,
  w ? w->pre_type : 0, w ? w->core_type : 0, v && alive(v) ? v->entity.function : 0,
  last_hal_return, last_enum_type, last_enum_error, media_enum_calls,
  m ? count_list(&m->entities) : 0, m ? count_list(&m->interfaces) : 0,
  m ? count_list(&m->links) : 0, intf_frees, link_frees, video_callbacks, live);
 fflush(stderr);
}
static void assert_current_identity(struct video_device *v)
{
 assert(alive(v) && video_is_registered(v) && v->dev.registered && v->dev.refs == 1);
 struct media_device *m = g_dev.v4l2_dev->mdev;
 assert(v->entity.function == CAM_VNODE_DEVICE_TYPE && v->entity.obj_type == MEDIA_ENTITY_TYPE_VIDEO_DEVICE);
 assert(v->entity.graph_obj.mdev == m && entity_member(m, &v->entity));
 char expected_name[64];
 snprintf(expected_name, sizeof(expected_name), "video%d", v->num);
 assert(v->entity.name == v->dev.name && !strcmp(v->entity.name, expected_name));
 assert(!strcmp(v->name, "cam-req-mgr") && v->entity.info.dev.major == VIDEO_MAJOR);
 assert(v->minor >= 0 && v->num >= 0 && v->entity.info.dev.minor == (unsigned)v->minor);
 struct media_intf_devnode *i = v->intf_devnode;
 assert(alive(i) && i->intf.graph_obj.mdev == m && i->intf.type == MEDIA_INTF_T_V4L_VIDEO);
 assert(!i->intf.flags && i->major == VIDEO_MAJOR && i->minor == (unsigned)v->minor);
 assert(count_list(&i->intf.links) == 1);
 struct media_link *link = list_entry(i->intf.links.next, struct media_link, list);
 assert(alive(link) && link->entity == &v->entity && link->intf == &i->intf);
 assert(link->graph_obj.mdev == m && link->flags ==
        (MEDIA_LNK_FL_INTERFACE_LINK | MEDIA_LNK_FL_ENABLED | MEDIA_LNK_FL_IMMUTABLE));
 assert(v->vfl_type == VFL_TYPE_VIDEO && v->vfl_dir == VFL_DIR_RX);
 assert(v->device_caps == V4L2_CAP_VIDEO_CAPTURE && v->release == cam_video_device_release);
 assert(v->ioctl_ops == &g_cam_ioctl_ops && v->fops == &g_cam_fops && !video_get_drvdata(v));
 if (HOST_CURRENT) {
  assert(v->v4l2_dev != g_dev.v4l2_dev && !v->v4l2_dev->dev && v->v4l2_dev->mdev == m);
  assert(v->v4l2_dev->ref.count == 1);
#if HOST_CURRENT
  assert(v->v4l2_dev->release == cam_video_parent_release);
#endif
  struct cam_video_parent *parent = container_of(v->v4l2_dev, struct cam_video_parent, v4l2);
  assert(parent->master == g_dev.v4l2_dev && g_dev.v4l2_dev->ref.count == 2);
  assert(v->prio == &g_dev.v4l2_dev->prio && v->ctrl_handler == g_dev.v4l2_dev->ctrl_handler);
  struct identity_watch *w = watch(v);
  assert(w && w->core_returned && w->core_type == MEDIA_ENT_F_UNKNOWN);
  assert(w->pre_type == MEDIA_ENT_F_UNKNOWN && w->unpublished_identity_write && w->write_after_core_return);
  assert(!w->writes_under_graph_mutex && "identity is set BEFORE real graph publication, not repaired later");
 }
 graph_counts(m, 1, 1, 1);
 locks_balanced();
}
static void current_setup(void)
{
 root_setup(true);
 assert(!cam_video_device_setup());
 assert_current_identity(g_dev.video);
}
static void change_function(struct media_entity *e, u32 function)
{
 struct media_device *m = e->graph_obj.mdev;
 assert(m && entity_member(m, e));
 mutex_lock(&m->graph_mutex);
 synthetic_data_change = true;
 e->function = function;
 mutex_unlock(&m->graph_mutex);
 synthetic_data_change = false;
}
static void enum_reject_preserves_buffer(struct media_device *m, u32 id)
{
 struct media_entity_desc desc;
 memset(&desc, 0xa7, sizeof(desc));
 desc.id = id;
 struct media_entity_desc before = desc;
 assert(host_enum(m, &desc) == -EINVAL && !memcmp(&desc, &before, sizeof(desc)));
}
static void test_enum(const char *name)
{
 if (is_case(name, "enum-empty-no-entity")) {
  root_setup(true);
  struct media_device *m = g_dev.v4l2_dev->mdev;
  enum_reject_preserves_buffer(m, 1);
  enum_reject_preserves_buffer(m, MEDIA_ENT_ID_FLAG_NEXT);
  assert(hal_request_manager_selector(m) == 0);
  graph_counts(m, 0, 0, 0);
 } else {
  current_setup();
  struct media_device *m = g_dev.v4l2_dev->mdev;
  struct media_entity *e = &g_dev.video->entity;
  u32 id = media_entity_id(e);
  if (is_case(name, "enum-next-end-preserves-buffer")) {
   struct media_entity_desc first = { .id = MEDIA_ENT_ID_FLAG_NEXT };
   assert(!host_enum(m, &first) && first.id == id && first.type == CAM_VNODE_DEVICE_TYPE);
   enum_reject_preserves_buffer(m, id | MEDIA_ENT_ID_FLAG_NEXT);
  } else if (is_case(name, "enum-exact-missing-id")) {
   enum_reject_preserves_buffer(m, 0);
   enum_reject_preserves_buffer(m, id + 100);
  } else if (is_case(name, "enum-real-layout-reserved-dev-and-flags")) {
   e->flags = MEDIA_ENT_FL_DEFAULT | MEDIA_ENT_FL_CONNECTOR;
   e->num_links = 5;
   e->num_backlinks = 2;
   struct media_entity_desc desc;
   memset(&desc, 0xb1, sizeof(desc));
   desc.id = id;
   assert(!host_enum(m, &desc));
   assert(desc.id == id && !strcmp(desc.name, "video0") && desc.type == CAM_VNODE_DEVICE_TYPE);
   assert(hal_type_at_byte_offset_0x24(&desc) == 0x10000 && !desc.pads && desc.links == 3);
   assert(desc.flags == (MEDIA_ENT_FL_DEFAULT | MEDIA_ENT_FL_CONNECTOR));
   assert(!desc.revision && !desc.group_id && desc.dev.major == 81 && !desc.dev.minor);
   for (unsigned i = 0; i < ARRAY_SIZE(desc.reserved); i++)
    assert(!desc.reserved[i]);
   for (unsigned i = sizeof(e->info); i < sizeof(desc.raw); i++)
    assert(!desc.raw[i]);
   e->flags = 0;
   e->num_links = e->num_backlinks = 0;
  } else {
   assert(is_case(name, "enum-legacy-compat-mapping-retained"));
   change_function(e, MEDIA_ENT_F_BASE + 0x4009);
   struct media_entity_desc desc = { .id = id };
   assert(!host_enum(m, &desc) && desc.type == MEDIA_ENT_T_DEVNODE_UNKNOWN);
   assert(hal_request_manager_selector(m) == 0);
   e->obj_type = MEDIA_ENTITY_TYPE_V4L2_SUBDEV;
   desc.id = id;
   assert(!host_enum(m, &desc) && desc.type == MEDIA_ENT_F_V4L2_SUBDEV_UNKNOWN);
   e->obj_type = MEDIA_ENTITY_TYPE_VIDEO_DEVICE;
   change_function(e, CAM_VNODE_DEVICE_TYPE);
  }
 }
 report_observation(name);
 root_cleanup(true);
}
static void test_selector(const char *name)
{
 root_setup(true);
 assert(!cam_video_device_setup());
 if (HOST_CURRENT)
  assert_current_identity(g_dev.video);
 struct media_device *m = g_dev.v4l2_dev->mdev;
 if (is_case(name, "identity-generic-type-rejected")) {
  change_function(&g_dev.video->entity, MEDIA_ENT_F_IO_V4L);
  assert(hal_request_manager_selector(m) == 0 && last_enum_type == 0x10001);
  assert(media_enum_calls == 2 && last_enum_error == -EINVAL);
 } else if (is_case(name, "identity-wrong-private-type-rejected")) {
  change_function(&g_dev.video->entity, CAM_VNODE_DEVICE_TYPE + 7);
  assert(hal_request_manager_selector(m) == 0 && last_enum_type == 0x10007);
  assert(media_enum_calls == 2 && last_enum_error == -EINVAL);
 } else if (is_case(name, "identity-wrong-model-rejected")) {
  strlcpy(m->model, "cam-req-mgr-devnode-extra", sizeof(m->model));
  assert(hal_request_manager_selector(m) == 0 && media_info_calls == 1 && !media_enum_calls);
  assert(g_dev.video->entity.function == 0x10000 && !strcmp(g_dev.video->name, "cam-req-mgr"));
 } else {
  assert(is_case(name, "identity-correct-model-type-hal-return-one") ||
         is_case(name, "identity-graph-interface-link-ownership"));
  int result = hal_request_manager_selector(m);
  report_observation(name);
  assert(result == 1 && "actual mode-0 request-manager selector requires return 1");
  assert(last_enum_type == 0x10000 && !last_enum_error && last_enum_id == media_entity_id(&g_dev.video->entity));
 }
 report_observation(name);
 root_cleanup(true);
 assert(intf_frees == 1 && link_frees == 1 && pads_cleanups == 1 && video_callbacks == 1);
}
static void test_failures(const char *name)
{
 root_setup(true);
 struct media_device *m = g_dev.v4l2_dev->mdev;
 int expected;
 if (is_case(name, "video-alloc-error-no-publication"))
  fail_video_alloc = true, expected = -ENOMEM;
 else if (is_case(name, "private-parent-alloc-error-no-publication"))
  fail_parent_alloc = true, expected = -ENOMEM;
 else if (is_case(name, "video-pads-exact-errno"))
  pads_error = expected = -E2BIG;
 else if (is_case(name, "video-cdev-alloc-error-caller-cleans"))
  fail_cdev_alloc = true, expected = -ENOMEM;
 else if (is_case(name, "video-cdev-add-errno-caller-cleans"))
  cdev_error = expected = -ENOSPC;
 else if (is_case(name, "video-device-error-core-auto-releases-once"))
  device_error = expected = -EIO;
 else if (is_case(name, "media-ida-error-unpublished-pointer-cleared"))
  ida_error = expected = -EACCES;
 else if (is_case(name, "media-graph-walk-error-real-entity-unwind"))
  walk_error = expected = -ENOSPC;
 else if (is_case(name, "media-interface-alloc-error-guard-cleans"))
  fail_intf_alloc = true, expected = -ENOMEM;
 else {
  assert(is_case(name, "media-link-alloc-error-no-null-or-double-removal"));
  fail_link_alloc = true;
  expected = -ENOMEM;
 }
 int rc = cam_video_device_setup();
 report_observation(name);
 assert(rc == expected && "registration error must not become a falsely successful camera setup");
 assert(!g_dev.video && g_dev.v4l2_dev->ref.count == 1 && g_dev.v4l2_dev->mdev == m);
 graph_counts(m, 0, 0, 0);
 assert(hal_request_manager_selector(m) == 0);
 if (fail_video_alloc || fail_parent_alloc) {
  assert(!register_returns && !pads_inits && !pads_cleanups && !video_callbacks);
 } else if (pads_error) {
  assert(pads_inits == 1 && !pads_cleanups && !video_callbacks && !register_returns);
 } else if (fail_cdev_alloc || cdev_error) {
  assert(register_returns == 1 && last_core_return == expected && pads_cleanups == 1);
  assert(!video_callbacks && !device_registers && !device_unregisters && !ida_allocs);
 } else if (device_error) {
  assert(register_returns == 1 && last_core_return == expected && device_registers == 1);
  assert(video_callbacks == 1 && pads_cleanups == 1 && cdev_dels == 1 && !device_unregisters);
  assert(!ida_allocs && !intf_alloc_attempts && !intf_frees && !link_alloc_attempts);
 } else {
  assert(register_returns == 1 && last_core_return == 0 && device_unregisters == 1);
  assert(video_callbacks == 1 && pads_cleanups == 1 && cdev_dels == 1 && ida_allocs == 1);
  if (ida_error) {
   assert(!ida_frees && !intf_alloc_attempts && !link_alloc_attempts);
  } else if (walk_error) {
   assert(ida_frees == 1 && !intf_alloc_attempts && !link_alloc_attempts);
  } else if (fail_intf_alloc) {
   assert(ida_frees == 1 && intf_alloc_attempts == 1 && !intf_frees && !link_alloc_attempts);
  } else {
   assert(ida_frees == 1 && intf_alloc_attempts == 1 && intf_frees == 1);
   assert(link_alloc_attempts == 1 && !link_frees);
  }
 }
 report_observation(name);
 root_cleanup(true);
}
static void synthetic_entity_setup(struct media_device *m, struct media_entity *e)
{
 e->name = "unrelated-real-host-MC-object";
 e->obj_type = MEDIA_ENTITY_TYPE_VIDEO_DEVICE;
 e->function = MEDIA_ENT_F_IO_V4L;
 assert(!media_device_register_entity(m, e));
}
static void test_other_graph(const char *name)
{
 root_setup(true);
 struct media_device *m = g_dev.v4l2_dev->mdev;
 struct media_entity other = { 0 };
 synthetic_entity_setup(m, &other);
 if (is_case(name, "enum-next-skips-unrelated-real-entity")) {
  assert(!cam_video_device_setup());
  graph_counts(m, 2, 1, 1);
  assert(hal_request_manager_selector(m) == 1 && media_enum_calls == 2);
  assert(last_enum_id == media_entity_id(&g_dev.video->entity) && last_enum_id > media_entity_id(&other));
  cam_video_device_cleanup();
  graph_counts(m, 1, 0, 0);
 } else {
  assert(is_case(name, "media-link-error-keeps-unrelated-complete-graph"));
  mutex_lock(&m->graph_mutex);
  struct media_intf_devnode *i = media_devnode_create(m, MEDIA_INTF_T_V4L_VIDEO, 0, VIDEO_MAJOR, 100);
  assert(i);
  struct media_link *link = media_create_intf_link(&other, &i->intf,
    MEDIA_LNK_FL_ENABLED | MEDIA_LNK_FL_IMMUTABLE);
  assert(link);
  mutex_unlock(&m->graph_mutex);
  fail_link_alloc = true;
  assert(cam_video_device_setup() == -ENOMEM && !g_dev.video && g_dev.v4l2_dev->ref.count == 1);
  graph_counts(m, 1, 1, 1);
  assert(entity_member(m, &other) && alive(i) && alive(link));
  assert(link->entity == &other && link->intf == &i->intf && i->intf.graph_obj.mdev == m);
  assert(hal_request_manager_selector(m) == 0);
  media_devnode_remove(i);
  graph_counts(m, 1, 0, 0);
 }
 report_observation(name);
 media_device_unregister_entity(&other);
 graph_counts(m, 0, 0, 0);
 root_cleanup(true);
}
static void test_held_refs(const char *name)
{
 current_setup();
 struct video_device *v = g_dev.video;
 struct v4l2_device *private = v->v4l2_dev, *master = g_dev.v4l2_dev;
 struct media_device *m = master->mdev;
 struct media_intf_devnode *i = v->intf_devnode;
 video_get(v);
 cam_video_device_cleanup();
 assert(!g_dev.video && alive(v) && v->dev.refs == 1 && !video_is_registered(v));
 assert(private->ref.count == 1 && master->ref.count == 2 && !video_callbacks && !pads_cleanups);
 cam_media_device_cleanup();
 graph_counts(m, 0, 0, 0);
 assert(alive(i) && !i->intf.graph_obj.mdev && !v->entity.graph_obj.mdev && link_frees == 1);
 cam_v4l2_device_cleanup();
 assert(!g_dev.v4l2_dev && !platform.dev.data && alive(master) && alive(m) && alive(v));
 assert(master->ref.count == 1 && !master->dev && m->graph_mutex.initialized);
 if (is_case(name, "two-generations-private-parent-pins-independent-master")) {
  current_setup();
  assert(g_dev.v4l2_dev != master && g_dev.video != v && g_dev.video->v4l2_dev != private);
  assert(g_dev.v4l2_dev->mdev != m && g_dev.video->minor == 1 && g_dev.video->num == 1);
  assert(hal_request_manager_selector(g_dev.v4l2_dev->mdev) == 1);
  video_put(v);
  assert(!alive(v) && !alive(i) && !alive(master) && !alive(m));
  assert(alive(g_dev.video) && g_dev.v4l2_dev->ref.count == 2);
  root_cleanup(true);
 } else {
  assert(is_case(name, "held-video-ref-defers-private-master-media-final-put"));
  video_put(v);
  assert(!alive(v) && !alive(i) && !alive(master) && !alive(m));
 }
 assert(!live && intf_frees == video_callbacks && pads_cleanups == video_callbacks);
 report_observation(name);
}
static void test_core_checks(const char *name)
{
 assert(is_case(name, "core-required-release-v4l2-and-caps-checks-retained"));
 root_setup(false);
 for (unsigned which = 0; which < 3; which++) {
  struct video_device *v = video_device_alloc();
  assert(v);
  v->v4l2_dev = g_dev.v4l2_dev;
  v->release = video_device_release;
  v->device_caps = V4L2_CAP_VIDEO_CAPTURE;
  if (which == 0)
   v->release = NULL;
  else if (which == 1)
   v->v4l2_dev = NULL;
  else
   v->device_caps = 0;
  assert(__video_register_device(v, VFL_TYPE_VIDEO, -1, 1, THIS_MODULE) == -EINVAL);
  assert(v->minor == -1 && !v->dev.refs && !device_registers && !cdev_adds);
  video_device_release(v);
 }
 assert(warnings == 3 && !ida_allocs);
 root_cleanup(false);
 report_observation(name);
}
static void test_historical(const char *name)
{
 assert(!HOST_CURRENT);
 root_setup(true);
 if (is_case(name, "historical-core-media-error-still-returns-zero")) {
  fail_intf_alloc = true;
  assert(!cam_video_device_setup() && last_core_return == 0);
  struct video_device *v = g_dev.video;
  struct media_device *m = g_dev.v4l2_dev->mdev;
  assert(video_is_registered(v) && v->dev.registered && !v->intf_devnode);
  assert(!v->entity.graph_obj.mdev && ida_allocs == 1 && ida_frees == 1);
  graph_counts(m, 0, 0, 0);
  assert(hal_request_manager_selector(m) == 0);
  report_observation(name);
  /* This historical state cannot be released by unmodified core: it will
   * dereference media_devnode_remove(NULL). Run that exact release next and
   * archive its sanitizer failure, rather than tolerate NULL or patch state. */
  assert(!v->intf_devnode && !entity_member(m, &v->entity));
  root_cleanup(true);
  assert(!"unmodified fixed core unexpectedly accepted NULL interface removal");
 }
 assert(is_case(name, "historical-v63-custom-type-erased-hal-rejects"));
 assert(!cam_video_device_setup());
 struct video_device *v = g_dev.video;
 struct media_device *m = g_dev.v4l2_dev->mdev;
 struct identity_watch *w = watch(v);
 assert(w && w->pre_type == 0x10000 && w->core_type == 0x10001);
 assert(v->entity.function == 0x10001 && entity_member(m, &v->entity));
 graph_counts(m, 1, 1, 1);
 assert(hal_request_manager_selector(m) == 0 && last_enum_type == 0x10001 && last_enum_error == -EINVAL);
 assert(!w->write_after_core_return && v->entity.name == v->dev.name && !strcmp(v->name, "cam-req-mgr"));
 report_observation(name);
 root_cleanup(true);
}
int main(int argc, char **argv)
{
 assert(argc == 2);
 const char *name = argv[1];
 if (is_case(name, "uapi-real-media-layout-and-selector-values")) {
  assert(sizeof(struct media_entity_desc) == 256 && offsetof(struct media_entity_desc, type) == 0x24);
  assert(offsetof(struct media_entity_desc, dev) == 72 && MEDIA_ENT_F_IO_V4L == 0x10001);
  assert(CAM_VNODE_DEVICE_TYPE == 0x10000 && MEDIA_INTF_T_V4L_VIDEO == 0x200);
  report_observation(name);
 } else if (!strncmp(name, "historical-", 11))
  test_historical(name);
 else if (!strncmp(name, "identity-", 9))
  test_selector(name);
 else if (is_case(name, "enum-next-skips-unrelated-real-entity") ||
          is_case(name, "media-link-error-keeps-unrelated-complete-graph"))
  test_other_graph(name);
 else if (!strncmp(name, "enum-", 5))
  test_enum(name);
 else if (!strncmp(name, "held-", 5) || !strncmp(name, "two-generations-", 16))
  test_held_refs(name);
 else if (!strncmp(name, "core-required-", 14))
  test_core_checks(name);
 else
  test_failures(name);
 all_released();
 puts("ok");
 return 0;
}
'''


CURRENT_CASES = (
    "uapi-real-media-layout-and-selector-values",
    "identity-correct-model-type-hal-return-one",
    "identity-graph-interface-link-ownership",
    "identity-generic-type-rejected",
    "identity-wrong-private-type-rejected",
    "identity-wrong-model-rejected",
    "enum-empty-no-entity",
    "enum-next-end-preserves-buffer",
    "enum-exact-missing-id",
    "enum-real-layout-reserved-dev-and-flags",
    "enum-legacy-compat-mapping-retained",
    "enum-next-skips-unrelated-real-entity",
    "video-alloc-error-no-publication",
    "private-parent-alloc-error-no-publication",
    "video-pads-exact-errno",
    "video-cdev-alloc-error-caller-cleans",
    "video-cdev-add-errno-caller-cleans",
    "video-device-error-core-auto-releases-once",
    "media-ida-error-unpublished-pointer-cleared",
    "media-graph-walk-error-real-entity-unwind",
    "media-interface-alloc-error-guard-cleans",
    "media-link-alloc-error-no-null-or-double-removal",
    "media-link-error-keeps-unrelated-complete-graph",
    "held-video-ref-defers-private-master-media-final-put",
    "two-generations-private-parent-pins-independent-master",
    "core-required-release-v4l2-and-caps-checks-retained",
)
HISTORICAL_CASES = ("historical-v63-custom-type-erased-hal-rejects",)
REGRESSION_PROBES = (
    "identity-correct-model-type-hal-return-one",
    "historical-core-media-error-still-returns-zero",
)
EXTRA_FLAGS = (
    "-fno-pie", "-no-pie", "-fno-sanitize-recover=all", "-Werror",
    "-Werror=incompatible-pointer-types", "-Werror=implicit-function-declaration",
    "-Wno-unused-function",
)
LIMITATIONS = [
    "HOST-ONLY: no device, ADB, network, actual media ioctl, HAL execution, kernel/module build, image or flash",
    "Complete captured function definitions are compiled; full original translation units and all configuration branches are not",
    "The original frozen master fixture is imported only for extraction helpers; none of its 142 completed tests are run or claimed",
    "Reduced OS device/cdev/allocation/lock and graph-walk/IDA host boundaries; not a kernel concurrency or hardware-model proof",
    "MC register/unregister entity, graph object publication, real interface/link create/remove and enum/get-info bodies execute unchanged",
    "Explicit fail-closed boundaries reject unrequested pad/data-link and MC entity-notify teardown operations",
    "media_entity_pads_init/cleanup doubles track the legacy allocation lifetime assertions for zero pads, not complete pad validation",
    "HAL mode-0 matcher models only retained static model/type/enum-next/return-one facts, not the complete symbol-less HAL CFG",
    "Synthetic wrong-type/model/flags/link-count and unrelated entity cases are declared host inputs, not injected device state",
    "Private video-parent final-put and two-generation teardown are tested; component bind/open/close/subdev/firmware/sensor/calibration/imaging are not",
    "The new implementation assigns custom type before real entity publication; there is no post-publication custom-type write to require a graph lock",
    "Host mutex tracking enforces actual MC list publication under graph_mutex and detects any later published identity changes without that lock",
    "Historical MC-failure probe deliberately executes unmodified NULL-unsafe release and must fail under sanitizers; its observation is not a passing cleanup claim",
]


def verify_hal_evidence():
    witness = json.loads(snapshot(HAL_WITNESS))
    facts = witness["facts"]
    expected = {
        "first_enumerate_arguments": {"w0_mode": 0, "w1_expected_media_entity_type": "0x10000"},
        "success_return_required": 1,
        "enumerate_entity_type_read_offset": "0x24",
        "media_device_info_ioctl": "0xc1007c00",
        "media_enum_entities_ioctl": "0xc1007c01",
        "model_literal": "cam-req-mgr-devnode",
        "exact_type_compare_addresses_mode0": ["0x1340098", "0x134009c"],
        "mode0_mismatch_continues_entities_at": "0x134000c",
    }
    for key, value in expected.items():
        if facts.get(key) != value:
            raise AssertionError("retained static HAL fact changed: " + key)
    init = snapshot(HAL_INITIALIZE)
    enum = snapshot(HAL_ENUMERATE)
    for address, word in (("132cb04", "2a1f03e0"), ("132cb08", "52a00021"),
                          ("132cb0c", "94004c45"), ("132cb10", "7100041f"),
                          ("132cb14", "54000801")):
        if not re.search(r"\b" + address + r":\s+" + word + r"\b", init):
            raise AssertionError("missing static initialization instruction: " + address)
    for address, word in (("133fef0", "b900d3fc"), ("1340098", "b940f7e8"),
                          ("134009c", "6b14011f"), ("13400a0", "54fffb61"),
                          ("134000c", "320102a8")):
        if not re.search(r"\b" + address + r":\s+" + word + r"\b", enum):
            raise AssertionError("missing static mode-0 enum instruction: " + address)
    artifact = Path(witness["artifact"]["path"])
    data = artifact.read_bytes()
    if len(data) != witness["artifact"]["bytes"] or digest(data) != witness["artifact"]["sha256"]:
        raise AssertionError("retained HAL artifact no longer matches the parent's static witnesses")
    SNAPSHOTS[artifact] = data
    return {
        "artifact": witness["artifact"], "facts": expected,
        "authority": "parent-retained read-only ARM64 byte witnesses; bounded selector model only",
        "executed": False,
    }


def new_record(profile, cases):
    return {
        "profile": profile, "test_case_count": len(cases), "cases": list(cases),
        "production_functions": [], "production_declarations": [], "production_macros": [],
        "production_function_sha256": {}, "production_declaration_sha256": {}, "production_macro_sha256": {},
        "production_function_bodies_rewritten": False,
        "production_function_execution_scope": "selected complete captured definitions",
        "host_doubles": [
            "OS allocation/free ledger, cdev/device/refs/minor bitmap and locks",
            "IDA allocation errors, media graph walk storage, dev logging/bus info and media-device sysfs registration",
            "zero-pad entity lifecycle and fail-closed unrequested subdev/pad-data-link/entity-notify services",
            "g_cam_fops/g_cam_ioctl_ops peripheral declarations; no file/ioctl operation is invoked",
            "profile-specific video_register_device host pre-wrapper forwarding to actual __video_register_device",
            "bounded HAL mode-0 selector using actual media get-info/enum-entities functions, without issuing an ioctl",
        ],
        "compiler": os.environ.get("HOSTCC", "cc"), "extra_compiler_flags": list(EXTRA_FLAGS),
        "sanitizers": ["address", "undefined"], "passed_cases": [], "failed_cases": {},
        "case_observations": {}, "limitations": LIMITATIONS,
        "hardware_executed": False, "network_executed": False,
    }


def translation_unit(record, helpers, master, current):
    f = lambda path, signature: capture(path, signature, record, helpers)
    d = lambda path, signature: capture(path, signature, record, helpers, "declaration")
    m = lambda path, name: capture(path, name, record, helpers, "macro")
    chunks = [host_section(PRIMITIVES), "#define HOST_CURRENT " + str(int(current)) + "\n"]
    for name in (
        "MEDIA_ENT_F_BASE", "MEDIA_ENT_F_OLD_BASE", "MEDIA_ENT_F_OLD_SUBDEV_BASE",
        "MEDIA_ENT_F_UNKNOWN", "MEDIA_ENT_F_V4L2_SUBDEV_UNKNOWN", "MEDIA_ENT_F_IO_V4L",
        "MEDIA_ENT_F_IO_VBI", "MEDIA_ENT_F_IO_SWRADIO", "MEDIA_ENT_F_TUNER",
        "MEDIA_ENT_FL_DEFAULT", "MEDIA_ENT_FL_CONNECTOR", "MEDIA_ENT_ID_FLAG_NEXT",
        "MEDIA_LNK_FL_ENABLED", "MEDIA_LNK_FL_IMMUTABLE", "MEDIA_LNK_FL_INTERFACE_LINK",
        "MEDIA_INTF_T_V4L_BASE", "MEDIA_INTF_T_V4L_VIDEO", "MEDIA_INTF_T_V4L_VBI",
        "MEDIA_INTF_T_V4L_SWRADIO", "MEDIA_INTF_T_V4L_TOUCH", "MEDIA_INTF_T_V4L_RADIO",
        "MEDIA_INTF_T_V4L_SUBDEV", "MEDIA_IOC_DEVICE_INFO", "MEDIA_IOC_ENUM_ENTITIES",
    ):
        chunks.append(m(MEDIA_UAPI, name))
    for name in ("MEDIA_ENT_SUBTYPE_MASK", "MEDIA_ENT_T_DEVNODE_UNKNOWN"):
        chunks.append(m(MEDIA_CORE, name))
    for signature in ("struct media_device_info {", "struct media_entity_desc {"):
        chunks.append(d(MEDIA_UAPI, signature))
    for name in ("CAM_REQ_MGR_VNODE_NAME", "CAM_DEVICE_TYPE_BASE", "CAM_VNODE_DEVICE_TYPE"):
        chunks.append(m(CAMERA_UAPI, name))
    chunks.append(m(VIDEO_UAPI, "V4L2_CAP_VIDEO_CAPTURE"))
    chunks.append(m(VIDEO_CORE, "VIDEO_NUM_DEVICES"))
    chunks.append(m(VIDEO_HEADER, "VIDEO_MAJOR"))
    for signature in ("enum vfl_devnode_type {", "enum vfl_devnode_direction {",
                      "enum v4l2_video_device_flags {"):
        chunks.append(d(VIDEO_HEADER, signature))
    for signature in (
        "enum media_gobj_type {", "struct media_gobj {", "struct media_entity_enum {",
        "struct media_graph {", "struct media_link {", "enum media_pad_signal_type {",
        "struct media_pad {", "enum media_entity_type {", "struct media_entity {",
        "struct media_interface {", "struct media_intf_devnode {",
    ):
        chunks.append(d(ENTITY_HEADER, signature))
    for name in ("MEDIA_BITS_PER_TYPE", "MEDIA_BITS_PER_ID", "MEDIA_ID_MASK", "MEDIA_ENTITY_ENUM_MAX_DEPTH",
                 "media_entity_for_each_pad"):
        chunks.append(m(ENTITY_HEADER, name))
    # media_graph's dependency macro must precede its declaration, without
    # changing any captured declaration or function text.
    macro_chunk = chunks.pop(chunks.index(next(c for c in chunks if "#define MEDIA_ENTITY_ENUM_MAX_DEPTH" in c)))
    graph_index = next(i for i, c in enumerate(chunks) if "struct media_graph {" in c)
    chunks.insert(graph_index, macro_chunk)
    for signature in ("struct media_entity_notify {", "struct media_device {"):
        chunks.append(d(MEDIA_HEADER, signature))
    chunks.extend([host_section(HOST_TYPES), d(MASTER_HEADER, "struct cam_req_mgr_device {"),
                   d(master, "static struct cam_req_mgr_device g_dev")])
    if current:
        chunks.append(d(master, "struct cam_video_parent {"))
    else:
        chunks.append(host_section(HISTORICAL_HOST_PARENT_TYPE))
    chunks.append(host_section(BOUNDARIES))
    chunks.append(m(MEDIA_HEADER, "media_device_for_each_entity"))
    for signature in ("static inline u32 media_entity_id(", "static inline u32 media_gobj_gen_id(",
                      "static inline bool is_media_entity_v4l2_subdev("):
        chunks.append(f(ENTITY_HEADER, signature))
    for signature in ("void media_gobj_create(", "void media_gobj_destroy(", "static struct media_link *media_add_link(",
                      "static void media_interface_init(", "struct media_intf_devnode *media_devnode_create(",
                      "void media_devnode_remove(", "struct media_link *media_create_intf_link(",
                      "void __media_remove_intf_link(", "void __media_remove_intf_links(",
                      "void media_remove_intf_links("):
        chunks.append(f(ENTITY_CORE, signature))
    for signature in ("static void __media_device_unregister_entity(",
                      "int __must_check media_device_register_entity(", "void media_device_unregister_entity(",
                      "void media_device_init(", "void media_device_cleanup(", "void media_device_unregister(",
                      "static struct media_entity *find_entity(", "static long media_device_enum_entities(",
                      "static long media_device_get_info("):
        chunks.append(f(MEDIA_CORE, signature))
    chunks.append(f(DEVICE_HEADER, "static inline void v4l2_device_get("))
    # Static names collide across these two real core files; alias symbols only.
    chunks.append("#define v4l2_device_release host_v4l2_kref_release\n")
    for signature in ("int v4l2_device_register(", "static void v4l2_device_release(",
                      "int v4l2_device_put(", "void v4l2_device_disconnect(", "void v4l2_device_unregister("):
        chunks.append(f(DEVICE_CORE, signature))
    chunks.append("#undef v4l2_device_release\n#define v4l2_device_release host_video_device_release\n")
    for signature in ("struct video_device *video_device_alloc(", "void video_device_release(",
                      "static inline void video_get(", "static inline void video_put(",
                      "static void v4l2_device_release(", "static int video_register_media_controller(",
                      "int __video_register_device(", "void video_unregister_device("):
        chunks.append(f(VIDEO_CORE, signature))
    chunks.append("#undef v4l2_device_release\n")
    for signature in ("static int cam_media_device_setup(", "static void cam_media_device_cleanup(",
                      "static void cam_v4l2_device_release(", "static int cam_v4l2_device_setup(",
                      "static void cam_v4l2_device_cleanup(", "static void cam_video_device_release("):
        chunks.append(f(master, signature))
    if current:
        for signature in ("static void cam_video_parent_release(",
                          "static struct v4l2_device *cam_video_parent_alloc(", "static int cam_video_register_media("):
            chunks.append(f(master, signature))
    chunks.append(host_section(REGISTER_BOUNDARY))
    for signature in ("static int cam_video_device_setup(", "void cam_video_device_cleanup("):
        chunks.append(f(master, signature))
    chunks.extend([host_section(HAL_MODEL), host_section(CASES)])
    source = "\n".join(chunks)
    record["production_master_path"] = str(master)
    record["translation_unit_sha256"] = digest(source.encode())
    record["new_media_path"] = (
        "actual camera private V4L2 parent (mdev NULL) -> actual __video_register_device -> "
        "actual cam_video_register_media -> actual MC entity/interface/link APIs -> actual core final release"
        if current else
        "unmodified v63 setup custom type -> actual __video_register_device -> actual video_register_media_controller overwrites type"
    )
    record["source_sha256"] = {str(p): digest(data) for p, data in SNAPSHOTS.items()}
    return source


def source_drift():
    changed = {}
    for path, data in SNAPSHOTS.items():
        current = path.read_bytes()
        if current != data:
            changed[str(path)] = digest(current)
    return changed


def assert_captured_sources(phase, record):
    changed = source_drift()
    record["sources_changed_after_" + phase] = changed
    record["fixture_source_compatible"] = not changed
    if changed:
        raise AssertionError("captured bytes changed during " + phase + ": " + json.dumps(changed, ensure_ascii=False))


class RecordedNativeTest(NativeTest):
    @classmethod
    def prepare(cls, profile, cases, master, current):
        record = PROVENANCE[cls.__name__] = new_record(profile, cases)
        helpers = frozen_helpers()
        snapshot(HERE)
        snapshot(MASTER)
        snapshot(HISTORICAL_MASTER)
        if digest(SNAPSHOTS[MASTER]) != CURRENT_MASTER_SHA256:
            raise AssertionError("v64 master changed from the parent's frozen MC transaction revision")
        if digest(SNAPSHOTS[HISTORICAL_MASTER]) != HISTORICAL_MASTER_SHA256:
            raise AssertionError("historical v63 build17 master bytes changed")
        record["hal_selector_static_evidence"] = verify_hal_evidence()
        record["frozen_helper_sha256"] = FROZEN_HELPERS_SHA256
        record["fixture_sha256"] = digest(SNAPSHOTS[HERE])
        source = translation_unit(record, helpers, master, current)
        record["compiler_command_template"] = shlex.split(os.environ.get("HOSTCC", "cc")) + [
            "-std=gnu11", "-g", "-O1", "-Wall", "-Wextra", "-fsanitize=address,undefined",
            "-fno-omit-frame-pointer", *EXTRA_FLAGS, "<captured-translation-unit>", "-o", "<host-binary>",
        ]
        cls.compile(source, "camera-media-identity-", extra_flags=EXTRA_FLAGS)
        record["compiled_binary_sha256"] = digest(cls.binary.read_bytes())
        assert_captured_sources("compilation", record)

    @classmethod
    def tearDownClass(cls):
        assert_captured_sources("execution", PROVENANCE[cls.__name__])

    def execute_case(self, case):
        result = subprocess.run([str(self.binary), case], capture_output=True, text=True, timeout=10)
        observations = []
        for line in result.stderr.splitlines():
            if line.startswith("OBSERVATION="):
                observations.append(json.loads(line.partition("=")[2]))
        PROVENANCE[type(self).__name__]["case_observations"][case] = {
            "returncode": result.returncode, "stdout": result.stdout, "stderr": result.stderr,
            "observations": observations,
        }
        return result

    def check(self, case):
        record = PROVENANCE[type(self).__name__]
        try:
            result = self.execute_case(case)
            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertEqual(result.stdout.strip(), "ok")
            self.assertTrue(record["case_observations"][case]["observations"], "missing bounded host observation")
        except Exception as error:
            record["failed_cases"][case] = str(error)
            raise
        record["passed_cases"].append(case)


class CameraMediaIdentityTests(RecordedNativeTest, unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.prepare("current-v64-private-parent-real-MC-transaction", CURRENT_CASES, MASTER, True)


class HistoricalCameraMediaIdentityTests(RecordedNativeTest, unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.prepare("frozen-v63-current-fixed-core-reproduction", HISTORICAL_CASES, HISTORICAL_MASTER, False)
        record = PROVENANCE[cls.__name__]
        record["expected_regression_failures"] = {}
        for case in REGRESSION_PROBES:
            result = subprocess.run([str(cls.binary), case], capture_output=True, text=True, timeout=10)
            observations = [json.loads(line.partition("=")[2]) for line in result.stderr.splitlines()
                            if line.startswith("OBSERVATION=")]
            entry = record["expected_regression_failures"][case] = {
                "returncode": result.returncode, "stdout": result.stdout,
                "stderr": result.stderr, "observations": observations,
                "is_passing_cleanup_claim": False,
            }
            if not observations:
                raise AssertionError("historical regression lacks pre-failure source observation: " + case)
            if case.startswith("identity-"):
                valid = (result.returncode == -signal.SIGABRT and
                         "actual mode-0 request-manager selector requires return 1" in result.stderr and
                         observations[-1]["hal_return"] == 0 and observations[-1]["final_type"] == 0x10001)
                entry["failure_kind"] = "same current HAL-return-one assertion rejects actual historical enumeration"
            else:
                valid = (result.returncode != 0 and "runtime error" in result.stderr and
                         "null pointer" in result.stderr and observations[-1]["core_return"] == 0 and
                         observations[-1]["interfaces"] == 0)
                entry["failure_kind"] = "unchanged core ignored actual MC failure then real NULL-unsafe release failed"
            entry["expected_failure_verified"] = bool(valid)
            if not valid:
                raise AssertionError("unexpected historical regression failure: " + json.dumps(entry, ensure_ascii=False))
        assert_captured_sources("regression_probes", record)


def install_tests():
    for cls, cases in ((CameraMediaIdentityTests, CURRENT_CASES),
                       (HistoricalCameraMediaIdentityTests, HISTORICAL_CASES)):
        for case in cases:
            setattr(cls, "test_" + case.replace("-", "_"), lambda self, c=case: self.check(c))


install_tests()


if __name__ == "__main__":
    _, hard_core_limit = resource.getrlimit(resource.RLIMIT_CORE)
    resource.setrlimit(resource.RLIMIT_CORE, (0, hard_core_limit))
    os.environ["ASAN_OPTIONS"] = "detect_leaks=1:halt_on_error=1:abort_on_error=1"
    os.environ["UBSAN_OPTIONS"] = "halt_on_error=1:print_stacktrace=1"
    program = unittest.main(verbosity=2, exit=False)
    changed = source_drift()
    PROVENANCE["standalone_result"] = {
        "tests_run": program.result.testsRun, "successful": program.result.wasSuccessful() and not changed,
        "failures": [test.id() for test, _ in program.result.failures],
        "errors": [test.id() for test, _ in program.result.errors],
        "skips": [test.id() for test, _ in program.result.skipped],
        "fixture_sha256": digest(HERE.read_bytes()), "test_file_sha256": digest(HERE.read_bytes()),
        "source_sha256": {str(p): digest(data) for p, data in SNAPSHOTS.items()},
        "sources_changed_during_run_sha256": changed,
        "asan_options": os.environ.get("ASAN_OPTIONS"), "ubsan_options": os.environ.get("UBSAN_OPTIONS"),
        "expected_historical_failure_probe_count": len(REGRESSION_PROBES),
        "completed_legacy_tests_replayed": False,
    }
    print("PROVENANCE=" + json.dumps(PROVENANCE, sort_keys=True, ensure_ascii=False), flush=True)
    sys.exit(0 if program.result.wasSuccessful() and not changed else 1)
