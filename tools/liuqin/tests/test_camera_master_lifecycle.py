#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-only
"""HOST-ONLY camera master lifecycle tests, using extracted production C.

Camera setup/release, bind/unbind, open/close and subdevice functions are not
rewritten. Relevant Linux 6.6 V4L2 registration/refcount/release bodies also
run: video_unregister_device is NOT modeled as an immediate unconditional free.
Allocation, device/cdev, media graph, module refs, component drivers, sysfs,
camera core/util/memory services and OS locks are checked host doubles.

Callback probes enter at deterministic unlocked publication/teardown boundaries;
they are not a thread scheduler or a concurrent kernel-safety proof. Held video
and subdevice references are distinct from a successful camera open, and those
teardown cases remain separate. No kernel/module, ADB, device or hardware runs.

Run alone with python3 -B. PROVENANCE hashes the exact captured files/functions
and translation units. Source drift fails closed, not silently against a reread.
Only this file is maintained; NativeTest owns its temporary C executables.
"""
import hashlib
import json
import os
from pathlib import Path
import re
import resource
import sys
import unittest

from qseecom_test_support import KERNEL, NativeTest, production_function


CAMERA = KERNEL.parent / "android_kernel_xiaomi_sm8450-modules-6.6/qcom/opensource/camera-kernel"
MASTER = CAMERA / "drivers/cam_req_mgr/cam_req_mgr_dev.c"
MASTER_HEADER = MASTER.with_suffix(".h")
SUBDEV_HEADER = MASTER.with_name("cam_subdev.h")
TIMER_HEADER = MASTER.with_name("cam_req_mgr_timer.h")
COMPAT = CAMERA / "drivers/cam_utils/cam_compat.c"
CORE_SERVICE = MASTER.with_name("cam_req_mgr_core.c")
UTIL_SERVICE = MASTER.with_name("cam_req_mgr_util.c")
UAPI = CAMERA / "include/uapi/camera/media/cam_req_mgr.h"
MAIN = CAMERA / "drivers/camera_main.c"
VIDEO_CORE = KERNEL / "drivers/media/v4l2-core/v4l2-dev.c"
DEVICE_CORE = VIDEO_CORE.with_name("v4l2-device.c")
SUBDEV_CORE = VIDEO_CORE.with_name("v4l2-subdev.c")
FH_CORE = VIDEO_CORE.with_name("v4l2-fh.c")
IOCTL_CORE = VIDEO_CORE.with_name("v4l2-ioctl.c")
NODE = MASTER.with_name("cam_subdev_node.c")
NODE_HEADER = NODE.with_suffix(".h")
CAMERA_SUBDEV = CAMERA / "drivers/cam_core/cam_subdev.c"
CAMERA_NODE = CAMERA_SUBDEV.with_name("cam_node.c")
CAMERA_NODE_HEADER = CAMERA_NODE.with_suffix(".h")
CAMERA_DEFS = UAPI.with_name("cam_defs.h")
SUBDEV_CORE_HEADER = KERNEL / "include/media/v4l2-subdev.h"
DEVICE_HEADER = KERNEL / "include/media/v4l2-device.h"
SUPPORT = Path(__file__).with_name("qseecom_test_support.py")
PROVENANCE = {}
SNAPSHOTS = {}


def snapshot(path):
    if path not in SNAPSHOTS:
        SNAPSHOTS[path] = path.read_bytes()
    return SNAPSHOTS[path].decode("utf-8")


def declaration(text, prefix):
    start = text.index(prefix)
    body = text.find("{", start)
    semicolon = text.index(";", start)
    if body < 0 or semicolon < body:
        return text[start:semicolon + 1] + "\n"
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


def extract(path, signature, record, *, kind="function"):
    text = snapshot(path)
    try:
        body = (production_function(text, signature) if kind == "function"
                else declaration(text, signature))
    except (ValueError, IndexError) as error:
        raise AssertionError(f"production source mismatch: {path}::{signature}") from error
    identity = f"{path}::{signature}"
    record[f"production_{kind}_sha256"][identity] = hashlib.sha256(body.encode()).hexdigest()
    line = text[:text.index(body.rstrip("\n"))].count("\n") + 1
    record[f"production_{kind}s"].append({"path": str(path), "signature": signature, "line": line})
    return f"\n#line {line} {json.dumps(str(path), ensure_ascii=False)}\n" + body


def host_section(body):
    path = Path(__file__).resolve()
    text = path.read_text()
    line = text[:text.index(body)].count("\n") + 1
    return f"\n#line {line} {json.dumps(str(path), ensure_ascii=False)}\n" + body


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
typedef unsigned int uint;
typedef uint8_t u8;
typedef uint16_t u16;
typedef uint32_t u32;
typedef uint64_t u64;
typedef uint32_t __u32;
typedef int32_t __s32;
typedef uint64_t __u64;
typedef int64_t __s64;
typedef size_t __kernel_size_t;
#define __user
#define GFP_KERNEL 0
#define EPROBE_DEFER 517
#define __must_check
#define IS_ENABLED(x) (x)
#define CONFIG_ISPV3 0
#define CONFIG_MEDIA_CONTROLLER 1
#define CONFIG_VIDEO_V4L2_SUBDEV_API 1
#define CONFIG_COMPAT 1
#define ENOIOCTLCMD 515
#define LINUX_VERSION_CODE ((6 << 16) | (6 << 8))
#define ERR_PTR(e) ((void *)(intptr_t)(e))
#define PTR_ERR(p) ((long)(intptr_t)(p))
#define IS_ERR(p) ((uintptr_t)(p) >= (uintptr_t)-4095)
#define ARRAY_SIZE(a) (sizeof(a) / sizeof((a)[0]))
#define container_of(p, t, m) ((t *)((char *)(p) - offsetof(t, m)))
#define BUG_ON(x) assert(!(x))
static unsigned diagnostics, warnings;
#define WARN_ON(x) ((x) ? (warnings++, true) : false)
#define CAM_CRM 0
#define CAM_CPAS 1
#define CAM_UTIL 2
#define CAM_CORE 3
#define CAM_ERR(...) ((void)diagnostics++)
#define CAM_WARN(...) ((void)diagnostics++)
#define CAM_INFO(...) ((void)0)
#define CAM_DBG(...) ((void)0)
#define pr_err(...) ((void)diagnostics++)
#define pr_warn(...) ((void)diagnostics++)
#define dprintk(...) ((void)0)
#define __MUTEX_INITIALIZER(m) { .initialized = true }
#define __SPIN_LOCK_UNLOCKED(s) { .initialized = true }
struct mutex { bool initialized, held; };
typedef struct { bool initialized, held; } spinlock_t;
struct rw_semaphore { unsigned readers; bool writer; };
#define DECLARE_RWSEM(n) struct rw_semaphore n = { 0 }
struct list_head { struct list_head *next, *prev; };
struct kref { unsigned count; };
struct timer_list { uintptr_t host_only[4]; };
struct module { unsigned refs; };
struct device_driver { const char *name; struct module *owner; };
struct kobject { int host; };
struct device {
 struct kobject kobj;
 struct device_driver *driver;
 struct device *parent;
 void *data, *class;
 unsigned refs, devt;
 bool registered, parent_ref;
 void (*release)(struct device *);
 char name[64];
};
struct platform_device { struct device dev; };
struct attribute { const char *name; };
struct device_attribute { struct attribute attr; };
#define __ATTR(n, m, s, t) { .attr = { .name = #n } }
struct inode { int host; };
struct file { void *private_data; unsigned minor; };
struct poll_table_struct { int host; };
typedef struct poll_table_struct poll_table;
typedef unsigned __poll_t;
#define POLLPRI 2
#define EPOLLPRI 2
#define EPOLLERR 8
struct lock_class_key { int host; };
struct v4l2_device;
struct video_device;
struct v4l2_subdev;
struct v4l2_subdev_fh;
struct v4l2_ctrl_handler;
struct v4l2_fh {
 struct list_head list;
 struct video_device *vdev;
 struct v4l2_ctrl_handler *ctrl_handler;
 int prio, wait;
 struct mutex subscribe_lock;
 struct list_head subscribed, available;
 unsigned navailable, sequence;
};
struct v4l2_subdev_pad_config { unsigned host; };
struct v4l2_subdev_state {
 struct mutex _lock, *lock;
 struct v4l2_subdev_pad_config *pads;
 struct { void *routes; } routing;
 struct { void *configs; } stream_configs;
};
#define to_v4l2_subdev_fh(p) container_of(p, struct v4l2_subdev_fh, vfh)
struct media_device;
struct media_pad { int host; };
struct media_graph_obj { struct media_device *mdev; };
struct media_entity {
 struct media_graph_obj graph_obj;
 const char *name;
 unsigned function, obj_type, num_pads;
 struct media_pad *pads;
 struct { struct { unsigned major, minor; } dev; } info;
 bool pads_initialized;
};
struct media_device_ops { void (*req_queue)(void); };
struct media_device {
 struct device *dev;
 char model[64];
 struct mutex graph_mutex, req_queue_mutex;
 const struct media_device_ops *ops;
 bool initialized, registered;
 unsigned entities, interfaces;
};
struct media_interface { struct media_device *mdev; };
struct media_intf_devnode { struct media_interface intf; };
struct media_link { int host; };
struct v4l2_prio_state { unsigned host; };
struct v4l2_ctrl_handler { int host; };
struct v4l2_event_subscription { u32 type, id, flags, reserved[5]; };
struct v4l2_ioctl_ops {
 int (*vidioc_subscribe_event)(struct v4l2_fh *, const struct v4l2_event_subscription *);
 int (*vidioc_unsubscribe_event)(struct v4l2_fh *, const struct v4l2_event_subscription *);
 long (*vidioc_default)(struct file *, void *, bool, unsigned, void *);
};
struct v4l2_file_operations {
 struct module *owner;
 int (*open)(struct file *);
 unsigned (*poll)(struct file *, struct poll_table_struct *);
 int (*release)(struct file *);
 long (*unlocked_ioctl)(struct file *, unsigned, unsigned long);
 long (*compat_ioctl32)(struct file *, unsigned, unsigned long);
};
enum vfl_devnode_type {
 VFL_TYPE_VIDEO, VFL_TYPE_VBI, VFL_TYPE_RADIO, VFL_TYPE_SUBDEV,
 VFL_TYPE_SDR, VFL_TYPE_TOUCH, VFL_TYPE_MAX
};
enum { VFL_DIR_RX, VFL_DIR_TX, VFL_DIR_M2M };
enum { V4L2_FL_REGISTERED, V4L2_FL_USES_V4L2_FH, V4L2_FL_QUIRK,
 V4L2_FL_SUBDEV_RO_DEVNODE };
#define VIDEO_NUM_DEVICES 32
#define VIDEO_MAJOR 81
#define V4L2_DEV_DEBUG_FOP 1
#define V4L2_CAP_VIDEO_CAPTURE 1
#define V4L2_SUBDEV_NAME_SIZE 64
#define V4L2_SUBDEV_FL_HAS_DEVNODE 1
#define V4L2_SUBDEV_FL_HAS_EVENTS 2
#define V4L2_SUBDEV_FL_IS_I2C 4
#define V4L2_SUBDEV_FL_IS_SPI 8
#define V4L2_SUBDEV_FL_STREAMS 16
#define V4L2_PRIORITY_UNSET 0
/* API selector tokens, not an independent ioctl ABI witness. */
#define VIDIOC_G_PRIORITY 67
#define VIDIOC_S_PRIORITY 68
#define BASE_VIDIOC_PRIVATE 192
#define VIDIOC_G_CTRL 27
#define VIDIOC_DQEVENT 89
#define VIDIOC_SUBSCRIBE_EVENT 90
#define VIDIOC_UNSUBSCRIBE_EVENT 91
#define V4L2_SUBDEV_CAP_RO_SUBDEV 1
struct v4l2_subdev_capability { u32 version, capabilities, reserved[14]; };
#define VIDIOC_SUBDEV_QUERYCAP _IOR('V', 0, struct v4l2_subdev_capability)
#define MEDIA_ENT_F_UNKNOWN 0
#define MEDIA_ENT_F_IO_V4L 1
#define MEDIA_ENT_F_V4L2_SUBDEV_UNKNOWN 2
#define MEDIA_ENT_F_OLD_BASE 0x10000
#define MEDIA_ENTITY_TYPE_VIDEO_DEVICE 1
#define MEDIA_ENTITY_TYPE_V4L2_SUBDEV 2
struct cdev { const void *ops; struct module *owner; bool added; };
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
 unsigned vfl_dir, device_caps, dev_debug;
 unsigned long flags;
 spinlock_t fh_lock;
 struct list_head fh_list;
 struct media_entity entity;
 struct media_intf_devnode *intf_devnode;
 struct cdev *cdev;
 void *data;
 unsigned long valid_ioctls[8];
};
struct v4l2_device {
 struct device *dev;
 struct media_device *mdev;
 struct v4l2_ctrl_handler *ctrl_handler;
 char name[64];
 struct list_head subdevs;
 spinlock_t lock;
 struct v4l2_prio_state prio;
 struct kref ref;
 void (*release)(struct v4l2_device *);
};
struct v4l2_subdev_core_ops {
 long (*ioctl)(struct v4l2_subdev *, unsigned, void *);
 long (*compat_ioctl32)(struct v4l2_subdev *, unsigned, unsigned long);
 int (*subscribe_event)(struct v4l2_subdev *, struct v4l2_fh *, struct v4l2_event_subscription *);
 int (*unsubscribe_event)(struct v4l2_subdev *, struct v4l2_fh *, struct v4l2_event_subscription *);
};
struct v4l2_subdev_pad_ops { int (*init_cfg)(struct v4l2_subdev *, struct v4l2_subdev_state *); };
struct v4l2_subdev_ops {
 const struct v4l2_subdev_core_ops *core;
 const struct v4l2_subdev_pad_ops *pad;
};
struct v4l2_subdev_internal_ops {
 int (*registered)(struct v4l2_subdev *);
 void (*unregistered)(struct v4l2_subdev *);
 void (*release)(struct v4l2_subdev *);
 int (*open)(struct v4l2_subdev *, struct v4l2_subdev_fh *);
 int (*close)(struct v4l2_subdev *, struct v4l2_subdev_fh *);
};
struct v4l2_subdev {
 struct list_head list, async_subdev_endpoint_list;
 struct v4l2_device *v4l2_dev;
 const struct v4l2_subdev_ops *ops;
 const struct v4l2_subdev_internal_ops *internal_ops;
 struct module *owner;
 bool owner_v4l2_dev;
 struct device *dev;
 struct video_device *devnode;
 struct v4l2_ctrl_handler *ctrl_handler;
 unsigned flags, grp_id;
 char name[V4L2_SUBDEV_NAME_SIZE];
 void *dev_priv, *host_priv, *privacy_led;
 struct media_entity entity;
 struct mutex *state_lock;
};
struct v4l2_event { u32 id, type; union { unsigned char data[96]; } u; };
struct component_master_ops { int (*bind)(struct device *); void (*unbind)(struct device *); };
/* Reduced peripheral types only; callback/command and query bodies are real. */
struct cam_node {
 char name[20];
 u32 state;
 struct {
  void *hw_mgr_priv;
  int (*hw_get_caps)(void *, void *);
 } hw_mgr_intf;
 int (*sd_handler)(struct v4l2_subdev *, struct v4l2_subdev_fh *);
};
'''


BOUNDARIES = r'''
/* Every freed host allocation remains in the ledger, not in live storage. */
enum allocation_kind { ALLOC_OTHER, ALLOC_VIDEO, ALLOC_V4L2, ALLOC_MEDIA,
 ALLOC_INTERFACE, ALLOC_SUBDEV, ALLOC_CACHE, ALLOC_NODE };
static struct allocation {
 void *ptr; size_t size; enum allocation_kind kind; bool live, established;
} allocations[256];
static unsigned allocation_calls, allocation_successes, allocation_frees, allocation_live;
static int allocation_fail_call = -1;
static unsigned mutex_locks, mutex_unlocks, mutex_destroys, spin_depth;
static unsigned rwsem_writes, rwsem_write_releases, rwsem_reads, rwsem_read_releases;
static unsigned media_inits, media_registers, media_unregisters, media_cleanups;
static unsigned pads_inits, pads_cleanups, entity_registers, entity_unregisters;
static unsigned video_registers, video_unregisters, video_release_callbacks;
static unsigned device_registers, cdev_adds, cdev_dels, event_wakes;
static unsigned fh_opens, fh_releases, live_fhs, memory_inits, memory_deinits;
static unsigned subdev_registered_callbacks, subdev_unregistered_callbacks, subdev_release_callbacks;
static unsigned component_binds, component_unbinds, sysfs_creates, sysfs_removes;
static unsigned util_inits, util_deinits, core_inits, core_deinits, shutdown_calls, free_handle_calls;
static unsigned cache_creates, cache_destroys, publication_probes, teardown_probes;
static unsigned deferred_teardown_opens;
static unsigned node_open_callbacks, node_close_callbacks, state_alloc_callbacks;
static unsigned public_ioctl_calls, core_ioctl_calls, compat_ioctl_calls, control_calls, dequeue_calls;
static unsigned subscribe_calls, unsubscribe_calls, poll_calls;
static int node_open_error, state_init_error, forwarded_ioctl_error, control_error, subscribe_error;
static bool event_pending, module_get_error;
static unsigned native_caps_calls, native_event_subscribes, native_event_unsubscribes;
static unsigned copy_from_calls, copy_to_calls;
static int copy_from_fail_call = -1, copy_to_fail_call = -1;
static struct { void *ptr; size_t size; } user_regions[8];
static unsigned user_region_count;
static struct cam_node native_node;
static int media_register_error, pads_error, cdev_add_error, device_register_error;
static int util_error, core_error, memory_error, fh_error, sysfs_error;
static int subdev_register_error, ctrl_error, subdev_link_fail_call = -1;
static int component_fail_index = -1, component_error = -EPROBE_DEFER;
static bool timer_alloc_error, probe_publication, probe_teardown, callback_unregistration;
static bool util_live, core_live, memory_live, sysfs_live;
static bool bound[3];
static unsigned registered_callback_depth, message_callback_depth, close_callback_depth;
static char events[8192];
static size_t event_count;
static struct module root_module, subdev_module;
static struct device_driver root_driver = { "camera-host", &root_module };
static struct platform_device platform = { .dev = { .driver = &root_driver, .refs = 1, .name = "host-root" } };
static struct cam_subdev components[3];
static struct mutex videodev_lock = __MUTEX_INITIALIZER(videodev_lock);
static struct video_device *video_devices[VIDEO_NUM_DEVICES];
static bool node_used[VFL_TYPE_MAX][VIDEO_NUM_DEVICES];
static struct { unsigned host; } video_class, v4l2_fops;
static const struct v4l2_ioctl_ops g_cam_ioctl_ops = { 0 }; /* ioctl dispatch is out of scope */
#define THIS_MODULE (&root_module)
#define MKDEV(major, minor) (((major) << 8) | (minor))
#define to_video_device(d) container_of(d, struct video_device, dev)
#define MEDIA_INTF_T_V4L_VIDEO 1
#define MEDIA_INTF_T_V4L_VBI 2
#define MEDIA_INTF_T_V4L_SWRADIO 3
#define MEDIA_INTF_T_V4L_TOUCH 4
#define MEDIA_INTF_T_V4L_RADIO 5
#define MEDIA_INTF_T_V4L_SUBDEV 6
#define MEDIA_ENT_F_IO_VBI 3
#define MEDIA_ENT_F_IO_SWRADIO 4
#define MEDIA_LNK_FL_ENABLED 1
#define MEDIA_LNK_FL_IMMUTABLE 2

int cam_register_subdev(struct cam_subdev *);
int cam_unregister_subdev(struct cam_subdev *);
void cam_req_mgr_rwsem_read_op(enum cam_subdev_rwsem);
bool cam_req_mgr_is_shutdown(void);
static int cam_req_mgr_open(struct file *);
static int cam_req_mgr_close(struct file *);
void v4l2_device_unregister_subdev(struct v4l2_subdev *);
void video_unregister_device(struct video_device *);
void video_device_release(struct video_device *);
static void v4l2_device_get(struct v4l2_device *);
int v4l2_device_put(struct v4l2_device *);
static int v4l2_open(struct inode *, struct file *);
static int v4l2_release(struct inode *, struct file *);
void v4l2_fh_init(struct v4l2_fh *, struct video_device *);
void v4l2_fh_add(struct v4l2_fh *);
void v4l2_fh_del(struct v4l2_fh *);
void v4l2_fh_exit(struct v4l2_fh *);
long video_ioctl2(struct file *, unsigned, unsigned long);
int __video_register_device(struct video_device *, enum vfl_devnode_type, int, int, struct module *);
int cam_subdev_register_node(struct v4l2_subdev *);
static void publication_probe(struct video_device *);
static void teardown_probe(void);

static void event(const char *name)
{
 size_t len = strlen(name);
 assert(event_count + len + 2 < sizeof(events));
 memcpy(events + event_count, name, len); event_count += len;
 events[event_count++] = ';'; events[event_count] = 0;
}
static struct allocation *allocation(void *ptr)
{
 for (unsigned i = allocation_successes; i; i--)
  if (allocations[i - 1].ptr == ptr) return &allocations[i - 1];
 return NULL;
}
static bool alive(const void *ptr)
{ struct allocation *a = allocation((void *)ptr); return a && a->live; }
static void *kzalloc(size_t size, int flags)
{
 assert(size && flags == GFP_KERNEL);
 unsigned call = allocation_calls++;
 if ((int)call == allocation_fail_call) return NULL;
 assert(allocation_successes < ARRAY_SIZE(allocations));
 void *ptr = calloc(1, size); assert(ptr);
 enum allocation_kind kind = ALLOC_OTHER;
 if (size == sizeof(struct video_device)) kind = ALLOC_VIDEO;
 else if (size == sizeof(struct cam_subdev_video_node)) kind = ALLOC_NODE;
 else if (size == sizeof(struct v4l2_device)) kind = ALLOC_V4L2;
 else if (size == sizeof(struct media_device)) kind = ALLOC_MEDIA;
 else if (size == sizeof(struct cam_subdev)) kind = ALLOC_SUBDEV;
 allocations[allocation_successes++] = (struct allocation){ ptr, size, kind, true, false };
 allocation_live++; return ptr;
}
static void kfree(void *ptr)
{
 if (!ptr) return;
 struct allocation *a = allocation(ptr);
 assert(a && a->live && "production double-free or free of unowned storage");
 if (a->kind == ALLOC_VIDEO || a->kind == ALLOC_NODE) {
  struct video_device *v = ptr;
  assert(!(v->flags & (1UL << V4L2_FL_REGISTERED)) && !v->dev.refs);
  assert(!v->entity.pads_initialized && "video entity must be cleaned at its real release");
 } else if (a->kind == ALLOC_V4L2) {
  struct v4l2_device *v = ptr;
  assert(!v->dev && (!a->established || !v->ref.count));
  for (unsigned i = 0; i < allocation_successes; i++)
    if (allocations[i].live && (allocations[i].kind == ALLOC_VIDEO || allocations[i].kind == ALLOC_NODE))
    assert(((struct video_device *)allocations[i].ptr)->v4l2_dev != v);
 } else if (a->kind == ALLOC_MEDIA) {
  struct media_device *m = ptr;
  assert(!m->initialized && !m->registered && !m->entities && !m->interfaces);
 } else if (a->kind == ALLOC_SUBDEV) {
  struct cam_subdev *s = ptr;
  assert(!s->sd.v4l2_dev && !s->sd.devnode && !message_callback_depth && !close_callback_depth);
  assert(s->list.next == &s->list && s->list.prev == &s->list);
 }
 a->live = false; allocation_live--; allocation_frees++; free(ptr);
}
static void mutex_init(struct mutex *m)
{ assert(!m->initialized && !m->held); m->initialized = true; }
static void mutex_lock(struct mutex *m)
{
 assert(m && m->initialized && !m->held && !spin_depth);
 if (m == &g_dev.cam_lock) assert(!g_dev.dev_lock.held);
 if (m == &g_dev.dev_lock) assert(!g_dev.cam_lock.held);
 m->held = true; mutex_locks++;
}
static void mutex_unlock(struct mutex *m)
{ assert(m && m->initialized && m->held); m->held = false; mutex_unlocks++; }
static void mutex_destroy(struct mutex *m)
{
 assert(m && m->initialized && !m->held);
 assert(m != &g_dev.cam_lock && m != &g_dev.dev_lock && "persistent public locks must remain usable");
 m->initialized = false; mutex_destroys++;
}
static void spin_lock_init(spinlock_t *s) { assert(!s->held); s->initialized = true; }
static void spin_lock(spinlock_t *s)
{ assert(s && s->initialized && !s->held); s->held = true; spin_depth++; }
static void spin_unlock(spinlock_t *s)
{ assert(s && s->initialized && s->held && spin_depth); s->held = false; spin_depth--; }
static void spin_lock_bh(spinlock_t *s) { spin_lock(s); }
static void spin_unlock_bh(spinlock_t *s) { spin_unlock(s); }
static void down_write(struct rw_semaphore *s)
{ assert(!s->writer && !s->readers && !g_dev.cam_lock.held && !g_dev.dev_lock.held); s->writer = true; rwsem_writes++; }
static void up_write(struct rw_semaphore *s)
{ assert(s->writer && !g_dev.cam_lock.held && !g_dev.dev_lock.held); s->writer = false; rwsem_write_releases++; }
static void down_read(struct rw_semaphore *s) { assert(!s->writer); s->readers++; rwsem_reads++; }
static void up_read(struct rw_semaphore *s) { assert(!s->writer && s->readers); s->readers--; rwsem_read_releases++; }
static void INIT_LIST_HEAD(struct list_head *h) { h->next = h->prev = h; }
static bool list_empty(const struct list_head *h)
{ assert(h && h->next && h->prev); return h->next == h; }
static bool list_linked(const struct list_head *h)
{ return h->next && h->prev && h->next != h; }
static void list_add_between(struct list_head *e, struct list_head *prev, struct list_head *next)
{
 assert(!list_linked(e) && "production re-added an already linked subdevice");
 assert(prev && next && prev->next == next && next->prev == prev);
 e->prev = prev; e->next = next; prev->next = e; next->prev = e;
}
static void list_add(struct list_head *e, struct list_head *h) { list_add_between(e, h, h->next); }
static void list_add_tail(struct list_head *e, struct list_head *h) { list_add_between(e, h->prev, h); }
static void list_del(struct list_head *e)
{
 assert(e && e->prev && e->next && e->prev->next == e && e->next->prev == e);
 e->prev->next = e->next; e->next->prev = e->prev; e->next = e->prev = NULL;
}
static void list_del_init(struct list_head *e) { list_del(e); INIT_LIST_HEAD(e); }
#define list_entry(p, t, m) container_of(p, t, m)
#define list_for_each_entry(p, h, m) \
 for ((p) = list_entry((h)->next, __typeof__(*(p)), m); &(p)->m != (h); \
      (p) = list_entry((p)->m.next, __typeof__(*(p)), m))
#define list_for_each_entry_safe(p, n, h, m) \
 for ((p) = list_entry((h)->next, __typeof__(*(p)), m), \
      (n) = list_entry((p)->m.next, __typeof__(*(p)), m); &(p)->m != (h); \
      (p) = (n), (n) = list_entry((n)->m.next, __typeof__(*(n)), m))
static void list_sort(void *priv, struct list_head *h,
 int (*cmp)(void *, const struct list_head *, const struct list_head *))
{
 struct list_head *items[16]; unsigned count = 0;
 for (struct list_head *p = h->next; p != h; p = p->next) {
  assert(count < ARRAY_SIZE(items)); items[count++] = p;
 }
 for (unsigned i = 1; i < count; i++) {
  struct list_head *p = items[i]; unsigned j = i;
  while (j && cmp(priv, items[j - 1], p) > 0) { items[j] = items[j - 1]; j--; }
  items[j] = p;
 }
 INIT_LIST_HEAD(h);
 for (unsigned i = 0; i < count; i++) { INIT_LIST_HEAD(items[i]); list_add_tail(items[i], h); }
}
static void kref_init(struct kref *r) { r->count = 1; }
static void kref_get(struct kref *r) { assert(r->count && r->count < UINT_MAX); r->count++; }
static int kref_put(struct kref *r, void (*release)(struct kref *))
{ assert(r && r->count); if (--r->count) return 0; release(r); return 1; }
static bool test_bit(unsigned bit, const unsigned long *p)
{ return !!(p[bit / (sizeof(*p) * CHAR_BIT)] & (1UL << (bit % (sizeof(*p) * CHAR_BIT)))); }
static void set_bit(unsigned bit, unsigned long *p)
{ p[bit / (sizeof(*p) * CHAR_BIT)] |= 1UL << (bit % (sizeof(*p) * CHAR_BIT)); }
static void clear_bit(unsigned bit, unsigned long *p)
{ p[bit / (sizeof(*p) * CHAR_BIT)] &= ~(1UL << (bit % (sizeof(*p) * CHAR_BIT))); }
#define strlcpy host_strlcpy
static size_t host_strlcpy(char *out, const char *in, size_t size)
{ size_t len = strlen(in); assert(size); snprintf(out, size, "%s", in); return len; }
static long strscpy(char *out, const char *in, size_t size) { return (long)strlcpy(out, in, size); }
static const char *dev_name(struct device *d) { assert(d); return d->name; }
static void *dev_get_drvdata(struct device *d) { assert(d); return d->data; }
static void dev_set_drvdata(struct device *d, void *data)
{
 assert(d); d->data = data;
 struct allocation *a = allocation(data);
 if (data && a && a->live && a->kind == ALLOC_V4L2) a->established = true;
}
static struct device *get_device(struct device *d)
{ if (d) { assert(d->refs); d->refs++; } return d; }
static void put_device(struct device *d)
{
 if (!d) return;
 assert(d->refs);
 if (!--d->refs) {
  assert(d->release);
  struct device *parent = d->parent_ref ? d->parent : NULL;
  if (d != &platform.dev) { video_release_callbacks++; event("video-release"); }
  d->release(d);
  if (parent) put_device(parent);
 }
}
static bool try_module_get(struct module *m)
{ if (m == &root_module && module_get_error) return false; if (m) m->refs++; return true; }
static void module_put(struct module *m) { if (m) { assert(m->refs); m->refs--; } }
static void v4l2_prio_init(struct v4l2_prio_state *p) { p->host = 0; }
static int v4l2_ctrl_add_handler(struct v4l2_ctrl_handler *a,
 struct v4l2_ctrl_handler *b, void *filter, bool from_other)
{ (void)a; (void)b; assert(!filter && from_other); return ctrl_error; }
static void v4l2_i2c_subdev_unregister(struct v4l2_subdev *s) { (void)s; assert(0); }
static void v4l2_spi_subdev_unregister(struct v4l2_subdev *s) { (void)s; assert(0); }
static void v4l2_set_subdevdata(struct v4l2_subdev *s, void *data) { s->dev_priv = data; }
static void *v4l2_get_subdevdata(struct v4l2_subdev *s) { return s->dev_priv; }
static void video_set_drvdata(struct video_device *v, void *data) { v->data = data; }
static void *video_get_drvdata(struct video_device *v) { assert(alive(v)); return v->data; }
static struct video_device *video_devdata(struct file *f)
{ assert(f && f->minor < VIDEO_NUM_DEVICES); return video_devices[f->minor]; }
static bool video_is_registered(struct video_device *v)
{ assert(alive(v)); return test_bit(V4L2_FL_REGISTERED, &v->flags); }
static const char *video_device_node_name(struct video_device *v)
{ assert(alive(v)); return v->dev.name; }
static int dev_set_name(struct device *d, const char *format, const char *base, int num)
{ return snprintf(d->name, sizeof(d->name), format, base, num); }
static void devnode_set(struct video_device *v)
{ assert(!node_used[v->vfl_type][v->num]); node_used[v->vfl_type][v->num] = true; }
static void devnode_clear(struct video_device *v)
{ assert(node_used[v->vfl_type][v->num]); node_used[v->vfl_type][v->num] = false; }
static int devnode_find(struct video_device *v, int from, int to)
{ for (int i = from; i < to; i++) if (!node_used[v->vfl_type][i]) return i; return to; }
static int get_index(struct video_device *v) { (void)v; return 0; }
static void determine_valid_ioctls(struct video_device *v) { assert(alive(v)); }
static struct cdev *cdev_alloc(void) { return kzalloc(sizeof(struct cdev), GFP_KERNEL); }
static int cdev_add(struct cdev *c, unsigned devt, unsigned count)
{
 assert(alive(c) && devt && count == 1); cdev_adds++; event("cdev-add");
 if (cdev_add_error) return cdev_add_error; c->added = true; return 0;
}
static void cdev_del(struct cdev *c)
{ assert(alive(c) && c->added); c->added = false; cdev_dels++; kfree(c); }
static int device_register(struct device *d)
{
 assert(d && !d->refs && d->release && d->parent == &platform.dev);
 device_registers++; d->refs = 1;
 if (device_register_error) return device_register_error;
 d->registered = true; get_device(d->parent); d->parent_ref = true; return 0;
}
static void device_unregister(struct device *d)
{
 assert(d && d->registered && d->refs);
 struct video_device *v = to_video_device(d);
 video_unregisters++; event(v->vfl_type == VFL_TYPE_VIDEO ? "video-unregister" : "subnode-unregister");
 d->registered = false; put_device(d);
}
static void v4l2_event_wake_all(struct video_device *v) { assert(alive(v)); event_wakes++; }
static void __mutex_init(struct mutex *m, const char *name, struct lock_class_key *key)
{ assert(name && key); mutex_init(m); }
static void *kvcalloc(size_t count, size_t size, int flags)
{ assert(count && size && count <= SIZE_MAX / size); return kzalloc(count * size, flags); }
static void kvfree(void *p) { kfree(p); }
static void init_waitqueue_head(int *wait) { *wait = 0; }
static void v4l2_prio_open(struct v4l2_prio_state *p, int *prio) { p->host++; *prio = 1; }
/* Production API takes priority by value; the host helper only tracks it. */
#define v4l2_prio_close(p, prio) host_v4l2_prio_close((p), (prio))
static void host_v4l2_prio_close(struct v4l2_prio_state *p, int prio)
{ assert(p->host && prio); p->host--; }
static void v4l_disable_media_source(struct video_device *v) { assert(alive(v)); }
static void v4l2_event_unsubscribe_all(struct v4l2_fh *fh) { fh->navailable = 0; }
#define spin_lock_irqsave(lock, flags) do { (flags) = 0; spin_lock(lock); } while (0)
#define spin_unlock_irqrestore(lock, flags) do { (void)(flags); spin_unlock(lock); } while (0)
'''


MAIN_SERVICES = r'''
static unsigned init_calls, exit_calls, initialized_count, expected_count;
static unsigned exit_order[96];
static bool initialized[96];
static int fail_component = -1, init_errno = -EACCES;
static int host_component_init(unsigned id)
{
 assert(id == init_calls++ && id < ARRAY_SIZE(initialized) && !initialized[id]);
 if ((int)id == fail_component) return init_errno;
 initialized[id] = true; initialized_count++; return 0;
}
static void host_component_exit(unsigned id)
{
 assert(id < ARRAY_SIZE(initialized) && initialized[id] && initialized_count);
 assert(id == initialized_count - 1 && "production exits must be in reverse successful-init order");
 assert(exit_calls < ARRAY_SIZE(exit_order)); exit_order[exit_calls++] = id;
 initialized[id] = false; initialized_count--;
}
'''


MAIN_CASES = r'''
static void verify_actual_table(void)
{
 assert(ARRAY_SIZE(submodule_table) == 12 && !strcmp(submodule_table[0].name, "Camera BASE"));
 assert(submodule_table[0].num_component == 6 && camera_base[0].init == cam_req_mgr_init);
 assert(camera_base[0].exit == cam_req_mgr_exit);
 expected_count = 0;
 for (unsigned i = 0; i < ARRAY_SIZE(submodule_table); i++) expected_count += submodule_table[i].num_component;
 assert(expected_count && expected_count <= ARRAY_SIZE(initialized));
}
int main(int argc, char **argv)
{
 assert(argc == 2); const char *name = argv[1]; verify_actual_table();
 if (!strncmp(name, "main-fail-", 10)) {
  fail_component = atoi(name + 10); assert(fail_component >= 0 && (unsigned)fail_component < expected_count);
  init_errno = fail_component % 2 ? -EPROBE_DEFER : -EACCES;
  assert(camera_init() == init_errno);
  assert(init_calls == (unsigned)fail_component + 1 && exit_calls == (unsigned)fail_component);
 } else if (!strcmp(name, "main-verify-null-init-before-any-callback") ||
            !strcmp(name, "main-verify-null-exit-before-any-callback")) {
  /* A private host table is mutable; production table bytes compile separately. */
  assert(HOST_MUTABLE_TABLE);
  struct camera_submodule_component *entry = (void *)submodule_table[0].component;
  if (strstr(name, "null-init")) entry[0].init = NULL; else entry[0].exit = NULL;
  assert(camera_verify_submodules() == -EINVAL && camera_init() == -EINVAL);
  assert(!init_calls && !exit_calls && diagnostics == 2);
 } else {
  assert(!strcmp(name, "main-init-exit-full-table") || !strcmp(name, "main-verify-complete-table"));
  assert(!camera_verify_submodules() && !init_calls && !exit_calls);
  assert(!camera_init() && initialized_count == expected_count && init_calls == expected_count);
  camera_exit(); assert(exit_calls == expected_count);
 }
 assert(!initialized_count);
 for (unsigned i = 0; i < ARRAY_SIZE(initialized); i++) assert(!initialized[i]);
 puts("ok"); return 0;
}
'''


SERVICES = r'''
static void media_device_init(struct media_device *m)
{
 assert(alive(m) && !m->initialized); m->initialized = true; media_inits++;
 mutex_init(&m->graph_mutex); mutex_init(&m->req_queue_mutex); event("media-init");
}
static int media_device_register(struct media_device *m)
{
 assert(alive(m) && m->initialized && m->dev == &platform.dev && !m->registered);
 assert(!strcmp(m->model, CAM_REQ_MGR_VNODE_NAME)); media_registers++; event("media-register");
 if (media_register_error) return media_register_error; m->registered = true; return 0;
}
static int media_device_register_entity(struct media_device *m, struct media_entity *e)
{
 assert(alive(m) && m->initialized && m->registered && !e->graph_obj.mdev);
 mutex_lock(&m->graph_mutex); e->graph_obj.mdev = m; m->entities++; entity_registers++;
 mutex_unlock(&m->graph_mutex); return 0;
}
static void media_device_unregister_entity(struct media_entity *e)
{
 if (!e->graph_obj.mdev) return;
 struct media_device *m = e->graph_obj.mdev;
 assert(alive(m) && m->initialized && m->entities);
 mutex_lock(&m->graph_mutex); e->graph_obj.mdev = NULL; m->entities--; entity_unregisters++;
 mutex_unlock(&m->graph_mutex);
}
static void media_device_unregister(struct media_device *m)
{
 if (!m) return;
 assert(alive(m) && m->initialized);
 if (!m->registered) return;
 media_unregisters++; event("media-unregister"); m->registered = false;
 /* Real media_device_unregister detaches the graph but not its owners. */
 for (unsigned i = 0; i < allocation_successes; i++) {
  if (!allocations[i].live) continue;
  struct media_entity *e = NULL;
   if (allocations[i].kind == ALLOC_VIDEO || allocations[i].kind == ALLOC_NODE)
    e = &((struct video_device *)allocations[i].ptr)->entity;
  if (allocations[i].kind == ALLOC_SUBDEV) e = &((struct cam_subdev *)allocations[i].ptr)->sd.entity;
  if (e && e->graph_obj.mdev == m) media_device_unregister_entity(e);
 }
 for (unsigned i = 0; i < ARRAY_SIZE(components); i++)
  if (components[i].sd.entity.graph_obj.mdev == m) media_device_unregister_entity(&components[i].sd.entity);
 assert(!m->entities);
}
static void media_device_cleanup(struct media_device *m)
{
 assert(alive(m) && m->initialized && !m->registered && !m->entities && !m->interfaces);
 media_cleanups++; event("media-cleanup");
 mutex_destroy(&m->graph_mutex); mutex_destroy(&m->req_queue_mutex); m->initialized = false;
}
static int media_entity_pads_init(struct media_entity *e, unsigned count, struct media_pad *pads)
{
 assert(!e->pads_initialized && count == 0 && !pads); pads_inits++; event("pads-init");
 if (pads_error) return pads_error;
 e->num_pads = count; e->pads = pads; e->pads_initialized = true; return 0;
}
static void media_entity_cleanup(struct media_entity *e)
{
 /* The 6.6 helper is empty; the ledger records when the driver invokes it. */
 assert(e->pads_initialized); e->pads_initialized = false; pads_cleanups++; event("pads-cleanup");
}
static struct media_intf_devnode *media_devnode_create(struct media_device *m,
 u32 type, unsigned flags, unsigned major, unsigned minor)
{
 assert(alive(m) && m->initialized && m->registered && type && !flags && major == VIDEO_MAJOR);
 (void)minor;
 struct media_intf_devnode *i = kzalloc(sizeof(*i), GFP_KERNEL);
 if (!i) return NULL;
 allocation(i)->kind = ALLOC_INTERFACE; i->intf.mdev = m; m->interfaces++; return i;
}
static void media_devnode_remove(struct media_intf_devnode *i)
{
 if (!i) return;
 assert(alive(i)); struct media_device *m = i->intf.mdev;
 assert(alive(m) && m->initialized && m->interfaces); m->interfaces--; kfree(i);
}
static unsigned subdev_link_calls;
static struct media_link *media_create_intf_link(struct media_entity *e,
 struct media_interface *i, unsigned flags)
{
 static struct media_link link;
 assert(i && alive(i->mdev) && e->graph_obj.mdev == i->mdev);
 assert(flags == (MEDIA_LNK_FL_ENABLED | MEDIA_LNK_FL_IMMUTABLE));
 if (e->obj_type == MEDIA_ENTITY_TYPE_V4L2_SUBDEV) {
  unsigned call = subdev_link_calls++;
  if ((int)call == subdev_link_fail_call) return NULL;
 }
 return &link;
}

static int video_register_device(struct video_device *v, enum vfl_devnode_type type, int nr)
{
 assert(alive(v));
 if (type == VFL_TYPE_VIDEO) {
  assert(v->entity.pads_initialized && v->entity.function == CAM_VNODE_DEVICE_TYPE && v->entity.name == v->name);
 } else {
  assert(type == VFL_TYPE_SUBDEV && allocation(v)->kind == ALLOC_NODE);
  struct cam_subdev_video_node *node = container_of(v, struct cam_subdev_video_node, video);
  assert(video_get_drvdata(v) == node->sd && node->registration_released);
 }
 int rc = __video_register_device(v, type, nr, 1, v->fops->owner);
 if (type == VFL_TYPE_VIDEO) {
  video_registers++; event("video-register-return");
  if (!rc && probe_publication) publication_probe(v);
 }
 return rc;
}
static void poll_wait(struct file *f, int *wait, struct poll_table_struct *p)
{ (void)p; assert(f->private_data && wait); poll_calls++; }
static bool v4l2_event_pending(struct v4l2_fh *fh) { assert(alive(fh)); return event_pending; }
static void register_user_region(void *ptr, size_t size)
{
 assert(ptr && size && user_region_count < ARRAY_SIZE(user_regions));
 user_regions[user_region_count].ptr = ptr; user_regions[user_region_count++].size = size;
}
static bool valid_user_region(const void *ptr, size_t size)
{
 uintptr_t address = (uintptr_t)ptr;
 for (unsigned i = 0; i < user_region_count; i++) {
  uintptr_t base = (uintptr_t)user_regions[i].ptr;
  if (address >= base && size <= user_regions[i].size && address - base <= user_regions[i].size - size) return true;
 }
 return false;
}
static unsigned long copy_from_user(void *to, const void *from, size_t size)
{
 unsigned call = copy_from_calls++;
 if ((int)call == copy_from_fail_call || !valid_user_region(from, size)) return size;
 memcpy(to, from, size); return 0;
}
static unsigned long copy_to_user(void *to, const void *from, size_t size)
{
 unsigned call = copy_to_calls++;
 if ((int)call == copy_to_fail_call || !valid_user_region(to, size)) return size;
 memcpy(to, from, size); return 0;
}
static void *u64_to_user_ptr(u64 value) { return (void *)(uintptr_t)value; }
static int native_get_caps(void *priv, void *arg)
{
 struct cam_query_cap_cmd *query = arg;
 assert(priv == &native_node && rwsem_lock.readers == 1 && !rwsem_lock.writer);
 native_caps_calls++;
 if (forwarded_ioctl_error) return forwarded_ioctl_error;
 query->size = 77; return 0;
}
static int v4l2_event_subscribe(struct v4l2_fh *fh, struct v4l2_event_subscription *sub,
 unsigned depth, void *ops)
{
 assert(fh && sub && depth == CAM_SUBDEVICE_EVENT_MAX && !ops);
 native_event_subscribes++; return subscribe_error;
}
static int v4l2_event_unsubscribe(struct v4l2_fh *fh, struct v4l2_event_subscription *sub)
{ assert(fh && sub); native_event_unsubscribes++; return subscribe_error; }
static bool cam_debugfs_available(void) { return false; }
/* Unexercised operation services are explicit fail-closed boundaries, not
 * rewritten cam_node_handle_ioctl code. Only querycap reaches a real helper. */
#define UNTESTED_NODE_SERVICE(name, type) \
 static int name(struct cam_node *node, type *arg) \
 { (void)node; (void)arg; assert(!"unrequested lower camera operation"); return -EOPNOTSUPP; }
UNTESTED_NODE_SERVICE(__cam_node_handle_acquire_dev, struct cam_acquire_dev_cmd)
UNTESTED_NODE_SERVICE(__cam_node_handle_acquire_hw_v1, void)
UNTESTED_NODE_SERVICE(__cam_node_handle_acquire_hw_v2, void)
UNTESTED_NODE_SERVICE(__cam_node_handle_start_dev, struct cam_start_stop_dev_cmd)
UNTESTED_NODE_SERVICE(__cam_node_handle_stop_dev, struct cam_start_stop_dev_cmd)
UNTESTED_NODE_SERVICE(__cam_node_handle_config_dev, struct cam_config_dev_cmd)
UNTESTED_NODE_SERVICE(__cam_node_handle_release_dev, struct cam_release_dev_cmd)
UNTESTED_NODE_SERVICE(__cam_node_handle_release_hw_v1, void)
UNTESTED_NODE_SERVICE(__cam_node_handle_flush_dev, struct cam_flush_dev_cmd)
UNTESTED_NODE_SERVICE(__cam_node_handle_dump_dev, struct cam_dump_req_cmd)
static long __video_do_ioctl(struct file *f, unsigned cmd, void *arg)
{
 /* This is the public-core boundary double, NOT a rewritten adapter or a
  * claim to exercise complete V4L2 control/event/usercopy implementation. */
 struct video_device *v = video_devdata(f); struct v4l2_fh *fh = f->private_data;
 assert(alive(v) && fh && v->ioctl_ops); public_ioctl_calls++;
 if (cmd == VIDIOC_G_CTRL) {
  assert(v->ctrl_handler && fh->ctrl_handler == v->ctrl_handler); control_calls++; return control_error;
 }
 if (cmd == VIDIOC_DQEVENT) { dequeue_calls++; return event_pending ? 0 : -EAGAIN; }
 if (cmd == VIDIOC_SUBSCRIBE_EVENT) return v->ioctl_ops->vidioc_subscribe_event(fh, arg);
 if (cmd == VIDIOC_UNSUBSCRIBE_EVENT) return v->ioctl_ops->vidioc_unsubscribe_event(fh, arg);
 return v->ioctl_ops->vidioc_default(f, fh, true, cmd, arg);
}
static long video_usercopy(struct file *f, unsigned cmd, unsigned long arg,
 long (*handler)(struct file *, unsigned, void *))
{
 if (cmd == VIDIOC_CAM_CONTROL && vdev_to_v4l2_subdev(video_devdata(f))->dev_priv == &native_node) {
  struct cam_control command;
  if (copy_from_user(&command, (void *)(uintptr_t)arg, sizeof(command))) return -EFAULT;
  long rc = handler(f, cmd, &command);
  if (rc) return rc;
  return copy_to_user((void *)(uintptr_t)arg, &command, sizeof(command)) ? -EFAULT : 0;
 }
 assert(arg); return handler(f, cmd, (void *)(uintptr_t)arg);
}
static int v4l2_fh_open(struct file *f)
{
 assert(g_dev.cam_lock.held && rwsem_lock.writer && g_dev.ready);
 struct video_device *v = video_devdata(f); assert(alive(v) && v->dev.refs >= 2);
 fh_opens++; f->private_data = NULL;
 if (fh_error) return fh_error;
 struct v4l2_fh *fh = kzalloc(sizeof(*fh), GFP_KERNEL);
 if (!fh) return -ENOMEM;
 v4l2_fh_init(fh, v); v4l2_fh_add(fh); f->private_data = fh; live_fhs++; return 0;
}
static int v4l2_fh_release(struct file *f)
{
 struct v4l2_fh *fh = f->private_data;
 if (!fh) return 0;
 assert(alive(fh) && alive(fh->vdev) && live_fhs && g_dev.cam_lock.held && rwsem_lock.writer);
 if (!memory_live && !g_dev.open_cnt && memory_error)
  assert(!g_dev.cam_eventq && "failed-open event queue must be cleared before its handle is freed");
 fh_releases++; live_fhs--; v4l2_fh_del(fh); v4l2_fh_exit(fh); kfree(fh); f->private_data = NULL; return 0;
}
static int cam_mem_mgr_init(void)
{
 assert(g_dev.cam_lock.held && rwsem_lock.writer && g_dev.ready && core_live && util_live && !memory_live);
 memory_inits++; event("memory-init"); if (memory_error) return memory_error;
 memory_live = true; return 0;
}
static int cam_mem_mgr_deinit(void)
{
 assert(g_dev.cam_lock.held && rwsem_lock.writer && memory_live && core_live && util_live && g_dev.state);
 memory_deinits++; memory_live = false; event("memory-deinit"); return 0;
}
static int cam_req_mgr_util_init(void)
{
 assert(!util_live && !g_dev.ready); util_inits++; event("util-init");
 if (probe_publication) publication_probe(g_dev.video);
 if (util_error) return util_error; util_live = true; return 0;
}
static int cam_req_mgr_util_deinit(void)
{
 if (!util_live) return -EINVAL;
 assert(!g_dev.ready && !bound[0] && !bound[1] && !bound[2]);
 if (probe_teardown) teardown_probe();
 util_deinits++; util_live = false; event("util-deinit"); return 0;
}
static int cam_req_mgr_core_device_init(void)
{
 assert(util_live && !core_live && !g_dev.ready); core_inits++; event("core-init");
 if (probe_publication) publication_probe(g_dev.video);
 if (core_error) return core_error; core_live = true; return 0;
}
static int cam_req_mgr_core_device_deinit(void)
{
 if (!core_live) return -EINVAL;
 assert(!g_dev.ready && !bound[0] && !bound[1] && !bound[2]);
 if (probe_teardown) teardown_probe();
 core_deinits++; core_live = false; event("core-deinit"); return 0;
}
static void cam_req_mgr_handle_core_shutdown(void)
{
 /* The real service dereferences g_crm_core_dev without a NULL guard. */
 assert(core_live && "production close reached an already deinitialized camera core");
 assert(g_dev.cam_lock.held && rwsem_lock.writer && g_dev.state);
 for (unsigned i = 0; i < ARRAY_SIZE(components); i++)
  if (bound[i]) assert(components[i].sd.v4l2_dev && list_linked(&components[i].list));
 shutdown_calls++; event("core-shutdown");
}
static int cam_req_mgr_util_free_hdls(void)
{
 assert(util_live && g_dev.state && g_dev.cam_lock.held && rwsem_lock.writer);
 free_handle_calls++; event("handles-free"); return 0;
}
struct kmem_cache { const char *name; unsigned objects; };
static struct kmem_cache *kmem_cache_create(const char *name, size_t size,
 size_t alignment, unsigned flags, void *constructor)
{
 assert(!strcmp(name, "crm_timer") && size == sizeof(struct cam_req_mgr_timer));
 assert(alignment == 64 && !flags && !constructor && core_live && util_live && !g_dev.ready);
 cache_creates++; event("cache-create"); if (timer_alloc_error) return NULL;
 struct kmem_cache *c = kzalloc(sizeof(*c), GFP_KERNEL);
 if (c) { c->name = name; allocation(c)->kind = ALLOC_CACHE; } return c;
}
static void kmem_cache_destroy(struct kmem_cache *c)
{
 assert(alive(c) && !c->objects && !bound[0] && !bound[1] && !bound[2]);
 cache_destroys++; event("cache-destroy"); kfree(c);
}
static int sysfs_create_file(struct kobject *k, const struct attribute *a)
{
 assert(k == &platform.dev.kobj && !strcmp(a->name, "debug_node") && !sysfs_live);
 assert(bound[0] && bound[1] && bound[2] && g_dev.state && !g_dev.ready);
 sysfs_creates++; event("sysfs-create");
 if (probe_publication) publication_probe(g_dev.video);
 if (sysfs_error) return sysfs_error; sysfs_live = true; return 0;
}
static void sysfs_remove_file(struct kobject *k, const struct attribute *a)
{
 assert(k == &platform.dev.kobj && !strcmp(a->name, "debug_node") && !g_dev.ready);
 if (!sysfs_live) return;
 if (probe_teardown) teardown_probe(); sysfs_removes++; sysfs_live = false; event("sysfs-remove");
}
static int registered_callback(struct v4l2_subdev *sd)
{
 assert(g_dev.state && g_dev.dev_lock.held && alive(sd->v4l2_dev));
 registered_callback_depth++; subdev_registered_callbacks++;
 int rc = subdev_register_error; registered_callback_depth--; return rc;
}
static void unregistered_callback(struct v4l2_subdev *sd)
{
 assert(g_dev.dev_lock.held && alive(sd->v4l2_dev));
 subdev_unregistered_callbacks++;
}
static void released_callback(struct v4l2_subdev *sd)
{
 (void)sd;
 assert(!registered_callback_depth && !message_callback_depth && !close_callback_depth);
 subdev_release_callbacks++;
}
static unsigned close_callback_order[16], close_callback_count, message_calls;
static long close_callback(struct v4l2_subdev *sd, unsigned cmd, void *fh)
{
 struct cam_subdev *csd = container_of(sd, struct cam_subdev, sd);
 assert(cmd == CAM_SD_SHUTDOWN && fh && core_live && util_live && g_dev.cam_lock.held);
 assert(g_dev.shutdown_state && rwsem_lock.writer && sd->v4l2_dev && list_linked(&csd->list));
 close_callback_depth++; assert(close_callback_count < ARRAY_SIZE(close_callback_order));
 close_callback_order[close_callback_count++] = csd->close_seq_prior; close_callback_depth--; return 0;
}
static long node_core_ioctl(struct v4l2_subdev *sd, unsigned cmd, void *arg)
{
 if (cmd == CAM_SD_SHUTDOWN) return close_callback(sd, cmd, arg);
 assert(sd && arg); core_ioctl_calls++; return forwarded_ioctl_error;
}
static long node_compat_ioctl(struct v4l2_subdev *sd, unsigned cmd, unsigned long arg)
{ assert(sd && cmd && arg); compat_ioctl_calls++; return forwarded_ioctl_error; }
static int node_subscribe(struct v4l2_subdev *sd, struct v4l2_fh *fh, struct v4l2_event_subscription *sub)
{ assert(sd && fh && sub && fh->vdev == sd->devnode); sub->reserved[0] = 9; subscribe_calls++; return subscribe_error; }
static int node_unsubscribe(struct v4l2_subdev *sd, struct v4l2_fh *fh, struct v4l2_event_subscription *sub)
{ assert(sd && fh && sub && fh->vdev == sd->devnode); sub->reserved[0] = 9; unsubscribe_calls++; return subscribe_error; }
static int state_init_callback(struct v4l2_subdev *sd, struct v4l2_subdev_state *state)
{ assert(sd && alive(state) && state->lock->held); state_alloc_callbacks++; return state_init_error; }
static int node_internal_open(struct v4l2_subdev *sd, struct v4l2_subdev_fh *fh)
{
 assert(sd->v4l2_dev && fh->vfh.vdev == sd->devnode && alive(fh->state));
 assert(list_linked(&fh->vfh.list) && fh->owner == &root_module && root_module.refs);
 node_open_callbacks++; return node_open_error;
}
static int node_internal_close(struct v4l2_subdev *sd, struct v4l2_subdev_fh *fh)
{
 assert(sd && fh && fh->vfh.vdev && alive(fh->state) && list_linked(&fh->vfh.list));
 assert(fh->owner == &root_module && root_module.refs); node_close_callbacks++; return 0;
}
static const struct v4l2_subdev_core_ops subdev_core_ops = {
 .ioctl = node_core_ioctl, .compat_ioctl32 = node_compat_ioctl,
 .subscribe_event = node_subscribe, .unsubscribe_event = node_unsubscribe,
};
static const struct v4l2_subdev_pad_ops subdev_pad_ops = { .init_cfg = state_init_callback };
static const struct v4l2_subdev_ops subdev_ops = { .core = &subdev_core_ops, .pad = &subdev_pad_ops };
static const struct v4l2_subdev_internal_ops subdev_internal_ops = {
 .registered = registered_callback, .unregistered = unregistered_callback, .release = released_callback,
};
static const struct v4l2_subdev_internal_ops subdev_camera_style_ops = {
 .registered = registered_callback, .unregistered = unregistered_callback,
};
static const struct v4l2_subdev_internal_ops subdev_file_ops = {
 .registered = registered_callback, .unregistered = unregistered_callback, .release = released_callback,
 .open = node_internal_open, .close = node_internal_close,
};
static void message_callback(struct v4l2_subdev *sd, enum cam_subdev_message_type_t type, void *data)
{
 assert(type == CAM_SUBDEV_MESSAGE_REG_DUMP && data && sd->v4l2_dev);
 struct cam_subdev *csd = container_of(sd, struct cam_subdev, sd);
 assert(list_linked(&csd->list)); message_callback_depth++; message_calls++; message_callback_depth--;
 if (callback_unregistration) {
  /* The public notify API's callback can request unregister. The iterator
   * must not access a removed list node after that callback returns. */
  assert(!cam_unregister_subdev(csd));
  for (unsigned i = 0; i < ARRAY_SIZE(components); i++) if (csd == &components[i]) bound[i] = false;
 }
}
static void prepare_subdev(struct cam_subdev *c, unsigned index, bool node)
{
 assert(!c->sd.v4l2_dev && !c->sd.devnode && !list_linked(&c->list));
 memset(c, 0, sizeof(*c)); INIT_LIST_HEAD(&c->list);
 c->name = index == 0 ? "host-low" : index == 1 ? "host-high" : "host-medium";
 c->ops = &subdev_ops; c->internal_ops = &subdev_internal_ops;
 c->sd.owner = &subdev_module; c->token = c;
 c->sd_flags = node ? V4L2_SUBDEV_FL_HAS_DEVNODE | V4L2_SUBDEV_FL_HAS_EVENTS : 0;
 c->ent_function = CAM_VNODE_DEVICE_TYPE + 2 + index;
 c->close_seq_prior = index == 0 ? CAM_SD_CLOSE_LOW_PRIORITY :
  index == 1 ? CAM_SD_CLOSE_HIGH_PRIORITY : CAM_SD_CLOSE_MEDIUM_PRIORITY;
 c->msg_cb = message_callback;
}
static void unbind_one(unsigned i)
{
 assert(bound[i] && g_dev.state && !g_dev.ready && util_live && core_live && alive(g_cam_req_mgr_timer_cachep));
 if (probe_teardown) teardown_probe();
 assert(!cam_unregister_subdev(&components[i])); bound[i] = false;
 event(i == 0 ? "slave-unbind-0" : i == 1 ? "slave-unbind-1" : "slave-unbind-2");
}
static int component_bind_all(struct device *dev, void *data)
{
 assert(dev == &platform.dev && !data && g_dev.state && !g_dev.ready);
 assert(core_live && util_live && alive(g_cam_req_mgr_timer_cachep)); component_binds++; event("components-bind");
 for (unsigned i = 0; i < ARRAY_SIZE(components); i++) {
  assert(!bound[i]); if (probe_publication) publication_probe(g_dev.video);
  int rc = 0;
  if ((int)i == component_fail_index) rc = component_error;
  else { prepare_subdev(&components[i], i, true); rc = cam_register_subdev(&components[i]); }
  if (rc) {
   /* Real component_bind_all rolls back only preceding successful slaves. */
   while (i) unbind_one(--i);
   return rc;
  }
  bound[i] = true; event(i == 0 ? "slave-bind-0" : i == 1 ? "slave-bind-1" : "slave-bind-2");
 }
 return 0;
}
static void component_unbind_all(struct device *dev, void *data)
{
 assert(dev == &platform.dev && !data && !g_dev.ready && g_dev.state);
 component_unbinds++; event("components-unbind");
 for (unsigned i = ARRAY_SIZE(components); i; ) { i--; if (bound[i]) unbind_one(i); }
}
'''


CASES = r'''
static bool is_case(const char *name, const char *expected) { return !strcmp(name, expected); }
static void locks_balanced(void)
{
 assert(g_dev.cam_lock.initialized && g_dev.dev_lock.initialized && g_dev.cam_eventq_lock.initialized);
 assert(!g_dev.cam_lock.held && !g_dev.dev_lock.held && !g_dev.cam_eventq_lock.held && !spin_depth);
 assert(mutex_locks == mutex_unlocks && !rwsem_lock.writer && !rwsem_lock.readers);
 assert(rwsem_writes == rwsem_write_releases && rwsem_reads == rwsem_read_releases);
}
static void publication_probe(struct video_device *v)
{
 assert(!g_dev.ready && alive(v) && video_is_registered(v));
 assert(!g_dev.cam_lock.held && !g_dev.dev_lock.held && !videodev_lock.held);
 struct file f = { .minor = v->minor };
 unsigned refs = v->dev.refs, calls = fh_opens;
 assert(v4l2_open(NULL, &f) == -ENODEV);
 assert(!f.private_data && !g_dev.open_cnt && !g_dev.cam_eventq && fh_opens == calls);
 assert(v->dev.refs == refs && !memory_live); publication_probes++; locks_balanced();
}
static void teardown_probe(void)
{
 assert(!g_dev.ready && !g_dev.cam_lock.held && !g_dev.dev_lock.held);
 if (rwsem_lock.writer) {
  /* The production unbind now owns the outer writer. A new user open must
   * wait, not recursively acquire that writer inside this serial probe.
   * Exercise each deferred actual open after the outer writer is released. */
  assert(!rwsem_lock.readers); deferred_teardown_opens++; return;
 }
 struct file f = { 0 }; unsigned calls = fh_opens;
 if (g_dev.video) {
  assert(alive(g_dev.video)); f.minor = g_dev.video->minor;
  assert(v4l2_open(NULL, &f) == -ENODEV);
 } else assert(cam_req_mgr_open(&f) == -ENODEV);
 assert(!f.private_data && fh_opens == calls); teardown_probes++; locks_balanced();
}
static void low_level_setup(bool media, bool video)
{
 assert(!cam_v4l2_device_setup(&platform.dev));
 assert(g_dev.v4l2_dev && g_dev.v4l2_dev->ref.count == 1);
 assert(g_dev.v4l2_dev->release == cam_v4l2_device_release && platform.dev.data == g_dev.v4l2_dev);
 if (media) assert(!cam_media_device_setup(&platform.dev));
 if (video) {
  assert(media && !cam_video_device_setup());
  assert(!video_get_drvdata(g_dev.video) && "successful video registration must not retain its stack bool");
 }
}
static void low_level_cleanup(bool media, bool video)
{
 if (video) cam_video_device_cleanup();
 if (media) cam_media_device_cleanup();
 cam_v4l2_device_cleanup();
}
static void bound_success(void)
{
 assert(!cam_req_mgr_component_master_bind(&platform.dev));
 assert(g_dev.state && g_dev.ready && g_dev.count == 3 && !g_dev.open_cnt);
 assert(core_live && util_live && sysfs_live && alive(g_cam_req_mgr_timer_cachep));
 assert(g_dev.video && !video_get_drvdata(g_dev.video) && video_is_registered(g_dev.video));
 assert(g_dev.video->release == cam_video_device_release && g_dev.v4l2_dev->release == cam_v4l2_device_release);
 assert(g_dev.v4l2_dev->ref.count == 5 && !memory_live); locks_balanced();
}
static void unbound_clean(void)
{
 assert(!g_dev.state && !g_dev.ready && !g_dev.video && !g_dev.v4l2_dev && !g_dev.count);
 assert(!core_live && !util_live && !sysfs_live && !g_cam_req_mgr_timer_cachep);
 assert(!bound[0] && !bound[1] && !bound[2] && !platform.dev.data);
 for (unsigned i = 0; i < ARRAY_SIZE(components); i++) {
  assert(!components[i].sd.v4l2_dev && !components[i].sd.devnode);
  if (components[i].list.next) assert(list_empty(&components[i].list));
 }
 if (cam_req_mgr_ordered_sd_list.next) assert(list_empty(&cam_req_mgr_ordered_sd_list));
 while (deferred_teardown_opens) {
  assert(!rwsem_lock.writer && !rwsem_lock.readers);
  struct file f = { 0 }; unsigned before = fh_opens;
  assert(cam_req_mgr_open(&f) == -ENODEV && !f.private_data && before == fh_opens);
  deferred_teardown_opens--; teardown_probes++;
 }
 locks_balanced();
}
static void all_released(void)
{
 locks_balanced();
 assert(!allocation_live && allocation_successes == allocation_frees && !live_fhs);
 assert(!memory_live && !core_live && !util_live && !sysfs_live);
 assert(!root_module.refs && !subdev_module.refs && platform.dev.refs == 1 && !platform.dev.data);
 assert(!registered_callback_depth && !message_callback_depth && !close_callback_depth);
 for (unsigned i = 0; i < VIDEO_NUM_DEVICES; i++) assert(!video_devices[i]);
 for (unsigned type = 0; type < VFL_TYPE_MAX; type++)
  for (unsigned i = 0; i < VIDEO_NUM_DEVICES; i++) assert(!node_used[type][i]);
}
static void assert_order(const char *first, const char *second)
{
 const char *a = strstr(events, first), *b = strstr(events, second);
 if (!a || !b || a >= b) fprintf(stderr, "bad cleanup order: %s before %s, events=%s\n", first, second, events);
 assert(a && b && a < b);
}
static void run_low_level(const char *name)
{
 if (is_case(name, "v4l2-alloc-failure")) {
  allocation_fail_call = 0;
  assert(cam_v4l2_device_setup(&platform.dev) == -ENOMEM && !g_dev.v4l2_dev);
 } else if (is_case(name, "v4l2-register-invalid-null-parent")) {
  assert(cam_v4l2_device_setup(NULL) == -EINVAL && !g_dev.v4l2_dev && warnings == 1);
 } else if (is_case(name, "v4l2-deferred-final-put")) {
  low_level_setup(false, false); struct v4l2_device *v = g_dev.v4l2_dev;
  v4l2_device_get(v); cam_v4l2_device_cleanup();
  assert(!g_dev.v4l2_dev && alive(v) && !v->dev && v->ref.count == 1 && !platform.dev.data);
  assert(v4l2_device_put(v) == 1 && !alive(v));
 } else if (is_case(name, "v4l2-setup-cleanup")) {
  low_level_setup(false, false); low_level_cleanup(false, false);
 } else if (!strncmp(name, "media-", 6)) {
  low_level_setup(false, false);
  if (is_case(name, "media-alloc-failure")) {
   allocation_fail_call = allocation_calls;
   assert(cam_media_device_setup(&platform.dev) == -ENOMEM && !g_dev.v4l2_dev->mdev && !media_inits);
   cam_v4l2_device_cleanup();
  } else if (is_case(name, "media-register-error-cleans-init")) {
   media_register_error = -EACCES;
   assert(cam_media_device_setup(&platform.dev) == -EACCES && !g_dev.v4l2_dev->mdev);
   assert(media_inits == 1 && media_cleanups == 1 && !media_unregisters);
   cam_v4l2_device_cleanup();
  } else if (is_case(name, "media-unregister-defers-parent-cleanup")) {
   assert(!cam_media_device_setup(&platform.dev));
   struct v4l2_device *v = g_dev.v4l2_dev; struct media_device *m = v->mdev;
   v4l2_device_get(v); cam_media_device_cleanup();
   assert(alive(m) && m->initialized && !m->registered && v->mdev == m && !media_cleanups);
   cam_v4l2_device_cleanup(); assert(alive(v) && alive(m) && !media_cleanups);
   assert(v4l2_device_put(v) == 1 && !alive(m) && !alive(v) && media_cleanups == 1);
  } else { assert(is_case(name, "media-setup-cleanup")); assert(!cam_media_device_setup(&platform.dev)); low_level_cleanup(true, false); }
 } else {
  low_level_setup(true, false);
  if (is_case(name, "video-alloc-failure")) {
   allocation_fail_call = allocation_calls;
   assert(cam_video_device_setup() == -ENOMEM && !g_dev.video && !pads_inits);
  } else if (is_case(name, "video-pads-error-never-published")) {
   pads_error = -E2BIG;
   assert(cam_video_device_setup() == -E2BIG && !g_dev.video && !video_registers && !device_registers);
   assert(pads_inits == 1 && !pads_cleanups);
  } else if (is_case(name, "video-cdev-allocation-error")) {
   allocation_fail_call = allocation_calls + 1;
   assert(cam_video_device_setup() == -ENOMEM && !g_dev.video && pads_cleanups == 1 && !video_release_callbacks);
  } else if (is_case(name, "video-register-cdev-error-caller-frees")) {
   cdev_add_error = -ENOSPC;
   assert(cam_video_device_setup() == -ENOSPC && !g_dev.video && pads_cleanups == 1 && !video_release_callbacks);
  } else if (is_case(name, "video-register-device-error-auto-releases")) {
   device_register_error = -EIO;
   assert(cam_video_device_setup() == -EIO && !g_dev.video && pads_cleanups == 1 && video_release_callbacks == 1);
   assert(g_dev.v4l2_dev->ref.count == 1 && cdev_dels == 1);
  } else {
   assert(!cam_video_device_setup());
   struct video_device *v = g_dev.video; struct v4l2_device *parent = v->v4l2_dev;
   assert(!video_get_drvdata(v) && v->entity.pads_initialized && parent->ref.count == 2);
   if (is_case(name, "video-consumer-defers-video-media-v4l2-free")) {
    video_get(v); cam_video_device_cleanup();
    assert(!g_dev.video && alive(v) && v->dev.refs == 1 && !video_is_registered(v));
    assert(v->entity.pads_initialized && !pads_cleanups && !video_release_callbacks);
    struct media_device *m = parent->mdev;
    cam_media_device_cleanup(); cam_v4l2_device_cleanup();
    assert(alive(v) && alive(parent) && alive(m) && parent->ref.count == 1 && m->initialized && !m->registered);
    assert(!media_cleanups && !pads_cleanups); video_put(v);
    assert(!alive(v) && !alive(parent) && !alive(m) && pads_cleanups == 1 && media_cleanups == 1);
    return;
   }
   assert(is_case(name, "video-setup-cleanup")); cam_video_device_cleanup();
   assert(!g_dev.video && !alive(v) && pads_cleanups == 1 && parent->ref.count == 1);
  }
  low_level_cleanup(true, false);
 }
}
static void run_bind(const char *name)
{
 if (is_case(name, "bind-sysfs-error-then-retry")) {
  sysfs_error = -EACCES; assert(cam_req_mgr_component_master_bind(&platform.dev) == -EACCES);
  unbound_clean(); assert(!allocation_live && !memory_live);
  sysfs_error = 0; bound_success(); cam_req_mgr_component_master_unbind(&platform.dev);
  unbound_clean(); assert(cache_creates == 2 && cache_destroys == 2 && media_cleanups == 2);
  return;
 }
 if (!strncmp(name, "bind-error-", 11)) {
  int expected;
  if (is_case(name, "bind-error-v4l2-alloc")) allocation_fail_call = 0, expected = -ENOMEM;
  else if (is_case(name, "bind-error-media-alloc")) allocation_fail_call = 1, expected = -ENOMEM;
  else if (is_case(name, "bind-error-media-register")) media_register_error = expected = -EACCES;
  else if (is_case(name, "bind-error-video-alloc")) allocation_fail_call = 2, expected = -ENOMEM;
  else if (is_case(name, "bind-error-video-pads")) pads_error = expected = -E2BIG;
  else if (is_case(name, "bind-error-video-cdev")) cdev_add_error = expected = -ENOSPC;
  else if (is_case(name, "bind-error-video-device-auto-release")) device_register_error = expected = -EIO;
  else if (is_case(name, "bind-error-util")) util_error = expected = -EINVAL;
  else if (is_case(name, "bind-error-core")) core_error = expected = -ERANGE;
  else if (is_case(name, "bind-error-timer")) timer_alloc_error = true, expected = -ENOMEM;
  else if (is_case(name, "bind-error-component-first")) component_fail_index = 0, expected = component_error;
  else if (is_case(name, "bind-error-component-middle")) component_fail_index = 1, expected = component_error;
  else if (is_case(name, "bind-error-component-last")) component_fail_index = 2, expected = component_error;
  else { assert(is_case(name, "bind-error-sysfs-unbinds-slaves")); sysfs_error = expected = -EACCES; }
  probe_publication = probe_teardown = true;
  int rc = cam_req_mgr_component_master_bind(&platform.dev);
  if (rc != expected) fprintf(stderr, "bind rc=%d expected=%d state=%d ready=%d events=%s\n", rc, expected, g_dev.state, g_dev.ready, events);
  assert(rc == expected); unbound_clean();
  assert(!allocation_live && !memory_live && !fh_opens && !g_dev.cam_eventq);
  assert(util_deinits == (util_inits && !util_error ? 1U : 0U));
  assert(core_deinits == (core_inits && !core_error ? 1U : 0U));
  assert(cache_destroys == (cache_creates && !timer_alloc_error ? 1U : 0U));
  if (timer_alloc_error) assert(!component_binds && !sysfs_creates);
  if (component_fail_index >= 0) assert(!sysfs_creates && !component_unbinds);
  if (sysfs_error) {
   assert(component_unbinds == 1 && !sysfs_removes);
   assert_order("slave-unbind-0;", "core-deinit;"); assert_order("slave-unbind-0;", "cache-destroy;");
  }
  if (util_inits && !video_registers) assert(0);
  if (video_unregisters) assert_order("video-unregister;", "media-unregister;");
  return;
 }
 probe_publication = true; bound_success();
 assert(publication_probes >= 7 && !fh_opens && !g_dev.cam_eventq);
 if (is_case(name, "bind-slaves-visible-before-user-ready")) {
  assert(subdev_registered_callbacks == 3 && g_dev.count == 3);
 } else if (is_case(name, "bind-ready-only-after-sysfs")) assert(sysfs_creates == 1 && sysfs_live);
 else assert(is_case(name, "bind-unbind-rebind-persistent-locks") || is_case(name, "bind-unbind-clean-order"));
 probe_teardown = true; cam_req_mgr_component_master_unbind(&platform.dev); unbound_clean();
 assert(teardown_probes >= 6 && !fh_opens && !allocation_live);
 assert_order("slave-unbind-2;", "slave-unbind-1;"); assert_order("slave-unbind-1;", "slave-unbind-0;");
 assert_order("slave-unbind-0;", "core-deinit;"); assert_order("slave-unbind-0;", "util-deinit;");
 assert_order("video-unregister;", "media-unregister;"); assert_order("media-unregister;", "media-cleanup;");
 if (is_case(name, "bind-unbind-rebind-persistent-locks")) {
  bound_success(); cam_req_mgr_component_master_unbind(&platform.dev); unbound_clean();
  assert(cache_creates == 2 && cache_destroys == 2 && media_cleanups == 2);
 }
}
'''


SUBDEV_CASES = r'''
static void subdev_only_setup(void)
{
 low_level_setup(true, false); INIT_LIST_HEAD(&cam_req_mgr_ordered_sd_list); g_dev.state = true;
}
static void subdev_only_cleanup(void)
{
 assert(!g_dev.count && list_empty(&cam_req_mgr_ordered_sd_list));
 g_dev.state = false; low_level_cleanup(true, false);
}
static void run_subdev(const char *name)
{
 struct cam_subdev c = { 0 }; prepare_subdev(&c, 0, true);
 if (is_case(name, "subdev-root-unready-defers")) {
  assert(cam_register_subdev(&c) == -EPROBE_DEFER && !g_dev.count && !mutex_locks);
  assert(cam_unregister_subdev(&c) == -ENODEV && !mutex_locks);
  return;
 }
 subdev_only_setup();
 if (is_case(name, "subdev-null-registration")) {
  assert(cam_register_subdev(NULL) == -EINVAL && !g_dev.count);
 } else if (is_case(name, "subdev-null-name")) {
  c.name = NULL; assert(cam_register_subdev(&c) == -EINVAL && !g_dev.count);
 } else if (is_case(name, "subdev-register-core-error-removes-list")) {
  ctrl_error = -EACCES;
  assert(cam_register_subdev(&c) == -EACCES && !c.sd.v4l2_dev && !c.sd.devnode);
  assert(list_empty(&c.list) && list_empty(&cam_req_mgr_ordered_sd_list) && !subdev_registered_callbacks);
  assert(!subdev_module.refs && !subdev_unregistered_callbacks);
 } else if (is_case(name, "subdev-register-callback-error-removes-list")) {
  subdev_register_error = -ERANGE;
  assert(cam_register_subdev(&c) == -ERANGE && !c.sd.v4l2_dev && !c.sd.devnode);
  assert(list_empty(&c.list) && !subdev_module.refs && subdev_registered_callbacks == 1);
 } else if (is_case(name, "subdev-node-alloc-error-unregisters")) {
  allocation_fail_call = allocation_calls;
  assert(cam_register_subdev(&c) == -ENOMEM && !c.sd.v4l2_dev && !c.sd.devnode && !g_dev.count);
  assert(list_empty(&c.list) && subdev_unregistered_callbacks == 1 && subdev_release_callbacks == 1);
 } else if (is_case(name, "subdev-node-cdev-error-unregisters")) {
  cdev_add_error = -ENOSPC;
  assert(cam_register_subdev(&c) == -ENOSPC && !c.sd.v4l2_dev && !c.sd.devnode && !g_dev.count);
  assert(list_empty(&c.list) && subdev_unregistered_callbacks == 1 && subdev_release_callbacks == 1);
 } else if (is_case(name, "subdev-node-link-error-camera-style-unregisters")) {
  c.sd.owner = NULL; c.internal_ops = &subdev_camera_style_ops; subdev_link_fail_call = 0;
  assert(cam_register_subdev(&c) == -ENOMEM && !c.sd.v4l2_dev && !c.sd.devnode && !g_dev.count);
  assert(list_empty(&c.list) && subdev_unregistered_callbacks == 1 && !subdev_release_callbacks);
 } else if (is_case(name, "subdev-node-link-error-separate-owner-no-double-put")) {
  subdev_link_fail_call = 0;
  assert(cam_register_subdev(&c) == -ENOMEM && !c.sd.v4l2_dev && !c.sd.devnode && !g_dev.count);
  assert(list_empty(&c.list) && subdev_unregistered_callbacks == 1);
 } else if (is_case(name, "subdev-node-device-error-no-double-free")) {
  c.sd.owner = NULL; c.internal_ops = &subdev_camera_style_ops; device_register_error = -EIO;
  assert(cam_register_subdev(&c) == -EIO && !c.sd.v4l2_dev && !c.sd.devnode && !g_dev.count);
  assert(list_empty(&c.list) && subdev_unregistered_callbacks == 1);
 } else if (is_case(name, "subdev-node-link-error-keeps-other-subdev")) {
  struct cam_subdev first = { 0 }; prepare_subdev(&first, 1, true);
  assert(!cam_register_subdev(&first)); struct video_device *existing = first.sd.devnode;
  c.sd.owner = NULL; c.internal_ops = &subdev_camera_style_ops;
  subdev_link_fail_call = subdev_link_calls;
  assert(cam_register_subdev(&c) == -ENOMEM && !c.sd.v4l2_dev && !c.sd.devnode && list_empty(&c.list));
  assert(g_dev.count == 1 && first.sd.v4l2_dev && first.sd.devnode == existing && video_is_registered(existing));
  assert(!cam_unregister_subdev(&first));
 } else if (is_case(name, "subdev-no-devnode-registration")) {
  c.sd_flags = 0; assert(!cam_register_subdev(&c));
  assert(c.sd.v4l2_dev == g_dev.v4l2_dev && !c.sd.devnode && g_dev.count == 1);
  assert(!cam_unregister_subdev(&c) && list_empty(&c.list) && !g_dev.count);
 } else if (is_case(name, "subdev-error-retry-same-storage")) {
  subdev_register_error = -EIO; assert(cam_register_subdev(&c) == -EIO && list_empty(&c.list));
  subdev_register_error = 0; assert(!cam_register_subdev(&c));
  assert(g_dev.count == 1 && c.sd.v4l2_dev && c.sd.devnode); assert(!cam_unregister_subdev(&c));
 } else if (is_case(name, "subdev-unregistered-storage-can-be-freed")) {
  struct cam_subdev *dynamic = kzalloc(sizeof(*dynamic), GFP_KERNEL); assert(dynamic);
  prepare_subdev(dynamic, 0, true); assert(!cam_register_subdev(dynamic));
  assert(!cam_unregister_subdev(dynamic) && list_empty(&dynamic->list)); kfree(dynamic);
 } else {
  assert(is_case(name, "subdev-success-unregister-removes-both-lists")); assert(!cam_register_subdev(&c));
  assert(g_dev.count == 1 && c.sd.devnode && c.sd.v4l2_dev == g_dev.v4l2_dev);
  assert(!strcmp(c.sd.name, c.name) && c.sd.dev_priv == c.token && list_linked(&c.list));
  assert(c.sd.entity.name == video_device_node_name(c.sd.devnode));
  assert(!cam_unregister_subdev(&c) && !g_dev.count && !c.sd.v4l2_dev && !c.sd.devnode);
  assert(list_empty(&c.list) && list_empty(&g_dev.v4l2_dev->subdevs));
 }
 subdev_only_cleanup();
}
static void run_open(const char *name)
{
 struct file f = { 0 }, second = { 0 };
 if (is_case(name, "open-before-bind-persistent-locks")) {
  assert(cam_req_mgr_open(&f) == -ENODEV && !fh_opens && !memory_inits && !g_dev.cam_eventq);
  assert(!cam_req_mgr_is_open() && !cam_req_mgr_is_shutdown());
  cam_req_mgr_rwsem_read_op(CAM_SUBDEV_LOCK); cam_req_mgr_rwsem_read_op(CAM_SUBDEV_UNLOCK);
  return;
 }
 bound_success(); f.minor = second.minor = g_dev.video->minor;
 struct video_device *v = g_dev.video;
 if (is_case(name, "open-fh-error-exact-errno")) {
  fh_error = -ENOSPC; assert(v4l2_open(NULL, &f) == -ENOSPC);
  assert(!f.private_data && !g_dev.cam_eventq && !g_dev.open_cnt && !memory_inits && v->dev.refs == 1);
 } else if (is_case(name, "open-memory-error-no-dangling-eventq")) {
  memory_error = -EACCES; assert(v4l2_open(NULL, &f) == -EACCES);
  assert(!f.private_data && !g_dev.open_cnt && !memory_live && !live_fhs && v->dev.refs == 1);
  if (g_dev.cam_eventq) fprintf(stderr, "memory-init failure left cam_eventq=%p after fh release\n", (void *)g_dev.cam_eventq);
  assert(!g_dev.cam_eventq && "production failed open must not retain a freed V4L2 file handle");
 } else if (is_case(name, "open-memory-error-then-retry")) {
  memory_error = -EINTR; assert(v4l2_open(NULL, &f) == -EINTR);
  assert(!g_dev.cam_eventq && !g_dev.open_cnt && !f.private_data && !live_fhs && v->dev.refs == 1);
  memory_error = 0; assert(!v4l2_open(NULL, &f) && g_dev.cam_eventq == f.private_data);
  assert(!v4l2_release(NULL, &f)); assert(!g_dev.cam_eventq && !g_dev.open_cnt && !memory_live);
  assert(memory_inits == 2 && memory_deinits == 1 && fh_opens == 2 && fh_releases == 2);
 } else if (is_case(name, "open-fh-error-then-retry")) {
  fh_error = -ENOMEM; assert(v4l2_open(NULL, &f) == -ENOMEM);
  assert(!g_dev.cam_eventq && !g_dev.open_cnt && !memory_live && v->dev.refs == 1);
  fh_error = 0; assert(!v4l2_open(NULL, &f)); assert(!v4l2_release(NULL, &f));
  assert(!g_dev.cam_eventq && !memory_live && fh_opens == 2 && fh_releases == 1);
 } else if (is_case(name, "open-after-unbind-rejected")) {
  cam_req_mgr_component_master_unbind(&platform.dev); unbound_clean();
  assert(cam_req_mgr_open(&f) == -ENODEV && !fh_opens && !g_dev.open_cnt); return;
 } else {
  assert(!v4l2_open(NULL, &f));
  assert(g_dev.open_cnt == 1 && g_dev.cam_eventq == f.private_data && live_fhs == 1 && v->dev.refs == 2);
  assert(cam_req_mgr_is_open() && !cam_req_mgr_is_shutdown() && memory_live);
  if (is_case(name, "open-exclusive-second-keeps-first")) {
   unsigned calls = fh_opens; assert(v4l2_open(NULL, &second) == -EALREADY);
   assert(!second.private_data && fh_opens == calls && g_dev.cam_eventq == f.private_data && v->dev.refs == 2);
  } else if (is_case(name, "open-close-priority-order")) {
   assert(!v4l2_release(NULL, &f));
   assert(close_callback_count == 3 && close_callback_order[0] == CAM_SD_CLOSE_HIGH_PRIORITY);
   assert(close_callback_order[1] == CAM_SD_CLOSE_MEDIUM_PRIORITY && close_callback_order[2] == CAM_SD_CLOSE_LOW_PRIORITY);
  } else assert(is_case(name, "open-close-lifecycle"));
  if (f.private_data) assert(!v4l2_release(NULL, &f));
  assert(!g_dev.open_cnt && !g_dev.cam_eventq && !f.private_data && !memory_live && !live_fhs);
  assert(!cam_req_mgr_is_open() && !cam_req_mgr_is_shutdown() && shutdown_calls == 1 && free_handle_calls == 1);
  assert(v->dev.refs == 1 && memory_inits == memory_deinits && fh_opens == fh_releases);
 }
 cam_req_mgr_component_master_unbind(&platform.dev); unbound_clean();
}
static void run_consumers(const char *name)
{
 bound_success();
 struct video_device *v = g_dev.video, *node = components[0].sd.devnode;
 struct v4l2_device *parent = g_dev.v4l2_dev; struct media_device *m = parent->mdev;
 if (is_case(name, "consumer-video-ref-survives-unbind") || is_case(name, "consumer-two-video-refs-final-put-only")) {
  bool two = is_case(name, "consumer-two-video-refs-final-put-only");
  video_get(v); if (two) video_get(v); cam_req_mgr_component_master_unbind(&platform.dev);
  assert(!g_dev.ready && !g_dev.state && !g_dev.video && !g_dev.v4l2_dev && alive(v) && alive(parent) && alive(m));
  assert(!video_is_registered(v) && v->dev.refs == (two ? 2U : 1U) && parent->ref.count == 1 && !m->registered && m->initialized);
  assert(v->entity.pads_initialized && !media_cleanups && pads_cleanups == 0);
  if (two) {
   video_put(v); assert(alive(v) && alive(parent) && alive(m) && v->dev.refs == 1);
   assert(!pads_cleanups && !media_cleanups && parent->ref.count == 1);
  }
  video_put(v);
  unbound_clean(); assert(!alive(v) && !alive(parent) && !alive(m) && media_cleanups == 1 && pads_cleanups == 1);
 } else if (is_case(name, "consumer-subnode-ref-survives-unbind")) {
  video_get(node); cam_req_mgr_component_master_unbind(&platform.dev);
  assert(alive(node) && alive(parent) && alive(m) && !components[0].sd.v4l2_dev && components[0].sd.devnode == node);
  assert(subdev_release_callbacks == 2 && parent->ref.count == 1 && !media_cleanups);
  video_put(node); assert(subdev_release_callbacks == 3 && !components[0].sd.devnode); unbound_clean();
 } else if (is_case(name, "consumer-two-generations-independent-final-put")) {
  video_get(v); cam_req_mgr_component_master_unbind(&platform.dev);
  assert(alive(v) && alive(parent) && alive(m) && !g_dev.video && !g_dev.v4l2_dev);
  bound_success(); struct v4l2_device *new_parent = g_dev.v4l2_dev;
  assert(new_parent != parent && g_dev.video != v && new_parent->ref.count == 5);
  video_put(v); assert(alive(new_parent) && g_dev.ready && g_dev.v4l2_dev == new_parent && !alive(parent));
  cam_req_mgr_component_master_unbind(&platform.dev); unbound_clean(); assert(media_cleanups == 2);
 } else {
  assert(is_case(name, "consumer-successful-open-close-after-unbind"));
  struct file f = { .minor = v->minor }; assert(!v4l2_open(NULL, &f));
  cam_req_mgr_component_master_unbind(&platform.dev);
  assert(alive(v) && alive(parent) && alive(m) && !g_dev.ready && !core_live && !util_live);
  assert(!g_dev.state && g_dev.open_cnt == 1 && f.private_data && live_fhs == 1 && !memory_live);
  assert(shutdown_calls == 1 && free_handle_calls == 1 && memory_deinits == 1 && !fh_releases);
  assert_order("core-shutdown;", "slave-unbind-2;");
  assert_order("handles-free;", "slave-unbind-2;");
  assert_order("memory-deinit;", "slave-unbind-2;");
  assert(!rwsem_lock.writer && !rwsem_lock.readers);
  /* A reference-only witness must not masquerade as a successful open/close. */
  assert(!v4l2_release(NULL, &f));
  assert(!g_dev.open_cnt && !g_dev.cam_eventq && !memory_live && !live_fhs && !f.private_data);
  assert(shutdown_calls == 1 && free_handle_calls == 1 && memory_deinits == 1 && fh_releases == 1);
  unbound_clean();
 }
}
static void run_callbacks(const char *name)
{
 bound_success();
 if (is_case(name, "callback-notify-matching-subdev")) {
  unsigned token = 7;
  cam_subdev_notify_message(components[0].ent_function, CAM_SUBDEV_MESSAGE_REG_DUMP, &token);
  assert(message_calls == 1 && components[0].sd.v4l2_dev && list_linked(&components[0].list));
  cam_subdev_notify_message(UINT_MAX, CAM_SUBDEV_MESSAGE_REG_DUMP, &token); assert(message_calls == 1);
 } else if (is_case(name, "callback-notify-self-unregister-no-stale-iterator")) {
  unsigned token = 3; callback_unregistration = true;
  cam_subdev_notify_message(components[0].ent_function, CAM_SUBDEV_MESSAGE_REG_DUMP, &token);
  assert(message_calls == 1 && !components[0].sd.v4l2_dev && !components[0].sd.devnode);
  assert(!bound[0] && list_empty(&components[0].list));
 } else {
  assert(is_case(name, "callback-unregistered-consumer-not-called"));
  unsigned token = 9; assert(!cam_unregister_subdev(&components[0])); bound[0] = false;
  assert(!components[0].sd.v4l2_dev && !components[0].sd.devnode && list_empty(&components[0].list));
  cam_subdev_notify_message(components[0].ent_function, CAM_SUBDEV_MESSAGE_REG_DUMP, &token);
  assert(!message_calls);
  struct file f = { .minor = g_dev.video->minor }; assert(!v4l2_open(NULL, &f));
  assert(!v4l2_release(NULL, &f)); assert(close_callback_count == 2);
 }
 cam_req_mgr_component_master_unbind(&platform.dev); unbound_clean();
}
static void run_adapter(const char *name);
int main(int argc, char **argv)
{
 assert(argc == 2); const char *name = argv[1];
 if (!strncmp(name, "v4l2-", 5) || !strncmp(name, "media-", 6) || !strncmp(name, "video-", 6)) run_low_level(name);
 else if (!strncmp(name, "bind-", 5)) run_bind(name);
 else if (!strncmp(name, "subdev-", 7)) run_subdev(name);
 else if (!strncmp(name, "open-", 5)) run_open(name);
 else if (!strncmp(name, "consumer-", 9)) run_consumers(name);
 else if (!strncmp(name, "callback-", 9)) run_callbacks(name);
 else if (!strncmp(name, "adapter-", 8)) run_adapter(name);
 else assert(0);
 all_released(); puts("ok"); return 0;
}
'''


ADAPTER_CASES = r'''
static void run_adapter(const char *name)
{
 struct cam_subdev c = { 0 }; prepare_subdev(&c, 0, true); c.internal_ops = &subdev_file_ops;
 bool native_callback = is_case(name, "adapter-private-ioctl-keeps-real-callback") ||
  is_case(name, "adapter-compat-private-ioctl-forward") ||
  is_case(name, "adapter-native-querycap-success") || is_case(name, "adapter-native-invalid-opcode") ||
  is_case(name, "adapter-native-usercopy-error") || is_case(name, "adapter-native-event-callbacks");
 if (native_callback) {
  native_node.state = CAM_NODE_STATE_INIT;
  snprintf(native_node.name, sizeof(native_node.name), "host-native");
  native_node.hw_mgr_intf.hw_mgr_priv = &native_node;
  native_node.hw_mgr_intf.hw_get_caps = native_get_caps;
  c.ops = &cam_subdev_ops; c.token = &native_node;
 }
 static struct v4l2_ctrl_handler controls;
 c.sd.ctrl_handler = &controls;
 if (is_case(name, "adapter-null-registration-rejected")) {
  assert(cam_subdev_register_node(NULL) == -EINVAL && !allocation_calls); return;
 }
 subdev_only_setup(); assert(!cam_register_subdev(&c));
 struct video_device *v = c.sd.devnode;
 assert(alive(v) && allocation(v)->kind == ALLOC_NODE && video_get_drvdata(v) == &c.sd);
 assert(v->fops == &cam_subdev_node_fops && v->release == cam_subdev_video_node_release);
 assert(v->ioctl_ops == &cam_subdev_node_ioctl_ops && v->ctrl_handler == &controls);
 struct cam_subdev_video_node *node = container_of(v, struct cam_subdev_video_node, video);
 assert(!node->registration_released && "successful registration must not retain a stack bool");
 struct file f = { .minor = v->minor };
 if (is_case(name, "adapter-existing-node-no-new-allocation")) {
  unsigned before = allocation_calls;
  assert(!cam_subdev_register_node(&c.sd) && c.sd.devnode == v && allocation_calls == before);
 } else if (is_case(name, "adapter-open-fh-allocation-failure")) {
  allocation_fail_call = allocation_calls;
  assert(v4l2_open(NULL, &f) == -ENOMEM && !f.private_data && v->dev.refs == 1 && !state_alloc_callbacks);
 } else if (is_case(name, "adapter-open-state-allocation-failure")) {
  allocation_fail_call = allocation_calls + 1;
  assert(v4l2_open(NULL, &f) == -ENOMEM && !f.private_data && v->dev.refs == 1 && !state_alloc_callbacks);
 } else if (is_case(name, "adapter-open-state-callback-error")) {
  state_init_error = -ERANGE;
  assert(v4l2_open(NULL, &f) == -ERANGE && !f.private_data && v->dev.refs == 1 && !node_open_callbacks);
 } else if (is_case(name, "adapter-open-owner-module-error")) {
  module_get_error = true;
  assert(v4l2_open(NULL, &f) == -EBUSY && !f.private_data && v->dev.refs == 1 && !node_open_callbacks);
 } else if (is_case(name, "adapter-open-missing-driver-error")) {
  platform.dev.driver = NULL;
  assert(v4l2_open(NULL, &f) == -ENODEV && !f.private_data && v->dev.refs == 1 && !node_open_callbacks);
  platform.dev.driver = &root_driver;
 } else if (is_case(name, "adapter-open-internal-callback-error")) {
  node_open_error = -EIO;
  assert(v4l2_open(NULL, &f) == -EIO && !f.private_data && v->dev.refs == 1 && node_open_callbacks == 1);
  assert(!node_close_callbacks && !root_module.refs && list_empty(&v->fh_list));
 } else {
  assert(!v4l2_open(NULL, &f));
  struct v4l2_fh *fh = f.private_data;
  struct v4l2_subdev_fh *sfh = to_v4l2_subdev_fh(fh);
  assert(fh && alive(sfh) && alive(sfh->state) && sfh->state->lock == &sfh->state->_lock);
  assert(fh->vdev == v && fh->ctrl_handler == &controls && root_module.refs == 1 && v->dev.refs == 2);
  assert(node_open_callbacks == 1 && !node_close_callbacks && list_linked(&fh->list));
  if (is_case(name, "adapter-private-ioctl-keeps-real-callback")) {
   struct cam_query_cap_cmd query = { .size = 9, .caps_handle = 7 };
   struct cam_control command = { .op_code = CAM_QUERY_CAP, .size = sizeof(query), .handle = (uintptr_t)&query };
   register_user_region(&command, sizeof(command)); register_user_region(&query, sizeof(query));
   forwarded_ioctl_error = -ERANGE;
   assert(v->fops->unlocked_ioctl(&f, VIDIOC_CAM_CONTROL, (unsigned long)&command) == -ERANGE);
   assert(c.sd.ops == &cam_subdev_ops && public_ioctl_calls == 1 && native_caps_calls == 1 && !core_ioctl_calls);
   assert(query.size == 9 && !rwsem_lock.readers && rwsem_reads == rwsem_read_releases && copy_from_calls == 2);
  } else if (is_case(name, "adapter-compat-private-ioctl-forward")) {
   struct cam_query_cap_cmd query = { .size = 9 };
   struct cam_control command = { .op_code = CAM_QUERY_CAP, .size = sizeof(query), .handle = (uintptr_t)&query };
   register_user_region(&command, sizeof(command)); register_user_region(&query, sizeof(query));
   forwarded_ioctl_error = -EINTR;
   assert(v->fops->compat_ioctl32(&f, VIDIOC_CAM_CONTROL, (unsigned long)&command) == -EINTR);
   assert(!public_ioctl_calls && !compat_ioctl_calls && native_caps_calls == 1 && copy_from_calls == 2);
   assert(query.size == 9 && !rwsem_lock.readers && rwsem_reads == rwsem_read_releases);
  } else if (is_case(name, "adapter-native-querycap-success")) {
   struct cam_query_cap_cmd query = { .size = 9 };
   struct cam_control command = { .op_code = CAM_QUERY_CAP, .size = sizeof(query), .handle = (uintptr_t)&query };
   register_user_region(&command, sizeof(command)); register_user_region(&query, sizeof(query));
   assert(!v->fops->unlocked_ioctl(&f, VIDIOC_CAM_CONTROL, (unsigned long)&command));
   assert(query.size == 77 && native_caps_calls == 1 && copy_from_calls == 2 && copy_to_calls == 2);
   assert(!v->fops->compat_ioctl32(&f, VIDIOC_CAM_CONTROL, (unsigned long)&command));
   assert(native_caps_calls == 2 && copy_from_calls == 4 && copy_to_calls == 4 && !rwsem_lock.readers);
  } else if (is_case(name, "adapter-native-invalid-opcode")) {
   struct cam_control command = { .op_code = UINT_MAX };
   register_user_region(&command, sizeof(command));
   assert(v->fops->unlocked_ioctl(&f, VIDIOC_CAM_CONTROL, (unsigned long)&command) == -EINVAL);
   assert(!native_caps_calls && !copy_to_calls && rwsem_reads == rwsem_read_releases);
   native_node.state = CAM_NODE_STATE_UNINIT;
   assert(v->fops->compat_ioctl32(&f, VIDIOC_CAM_CONTROL, (unsigned long)&command) == -EINVAL);
   assert(!native_caps_calls);
  } else if (is_case(name, "adapter-native-usercopy-error")) {
   struct cam_query_cap_cmd query = { .size = 9 };
   struct cam_control command = { .op_code = CAM_QUERY_CAP, .size = sizeof(query), .handle = (uintptr_t)&query };
   register_user_region(&command, sizeof(command)); register_user_region(&query, sizeof(query));
   copy_from_fail_call = 1; /* Real camera dispatcher attempts the nested query copy. */
   assert(v->fops->unlocked_ioctl(&f, VIDIOC_CAM_CONTROL, (unsigned long)&command) == -EFAULT);
   assert(!native_caps_calls && !rwsem_lock.readers && !copy_to_calls);
   copy_from_fail_call = -1; copy_to_fail_call = 0;
   assert(v->fops->compat_ioctl32(&f, VIDIOC_CAM_CONTROL, (unsigned long)&command) == -EFAULT);
   assert(native_caps_calls == 1 && query.size == 9 && copy_to_calls == 1 && !rwsem_lock.readers);
  } else if (is_case(name, "adapter-native-event-callbacks")) {
   struct v4l2_event_subscription sub = { .type = 9, .id = 3 }; subscribe_error = -ENOSPC;
   assert(v->fops->unlocked_ioctl(&f, VIDIOC_SUBSCRIBE_EVENT, (unsigned long)&sub) == -ENOSPC);
   assert(v->fops->unlocked_ioctl(&f, VIDIOC_UNSUBSCRIBE_EVENT, (unsigned long)&sub) == -ENOSPC);
   assert(native_event_subscribes == 1 && native_event_unsubscribes == 1 && !subscribe_calls && !unsubscribe_calls);
  } else if (is_case(name, "adapter-querycap-reserved-and-version")) {
   struct v4l2_subdev_capability cap; memset(&cap, 0xaa, sizeof(cap));
   assert(!v->fops->unlocked_ioctl(&f, VIDIOC_SUBDEV_QUERYCAP, (unsigned long)&cap));
   assert(cap.version == LINUX_VERSION_CODE && !cap.capabilities);
   for (unsigned i = 0; i < ARRAY_SIZE(cap.reserved); i++) assert(!cap.reserved[i]);
   set_bit(V4L2_FL_SUBDEV_RO_DEVNODE, &v->flags);
   assert(!v->fops->unlocked_ioctl(&f, VIDIOC_SUBDEV_QUERYCAP, (unsigned long)&cap));
   assert(cap.capabilities == V4L2_SUBDEV_CAP_RO_SUBDEV && !core_ioctl_calls);
  } else if (is_case(name, "adapter-control-handler-forward")) {
   unsigned control = 3; control_error = -EACCES;
   assert(v->fops->unlocked_ioctl(&f, VIDIOC_G_CTRL, (unsigned long)&control) == -EACCES);
   assert(control_calls == 1 && public_ioctl_calls == 1 && !core_ioctl_calls);
  } else if (is_case(name, "adapter-event-subscribe-copy-errno")) {
   struct v4l2_event_subscription sub = { .type = 9, .id = 3 };
   struct v4l2_event_subscription before = sub; subscribe_error = -ENOSPC;
   assert(v->fops->unlocked_ioctl(&f, VIDIOC_SUBSCRIBE_EVENT, (unsigned long)&sub) == -ENOSPC);
   assert(!memcmp(&sub, &before, sizeof(sub)) && subscribe_calls == 1);
   assert(v->fops->unlocked_ioctl(&f, VIDIOC_UNSUBSCRIBE_EVENT, (unsigned long)&sub) == -ENOSPC);
   assert(!memcmp(&sub, &before, sizeof(sub)) && unsubscribe_calls == 1);
  } else if (is_case(name, "adapter-event-dequeue-poll-forward")) {
   unsigned output = 0; poll_table wait = { 0 };
   assert(v->fops->unlocked_ioctl(&f, VIDIOC_DQEVENT, (unsigned long)&output) == -EAGAIN);
   assert(!v->fops->poll(&f, &wait) && poll_calls == 1);
   event_pending = true;
   assert(!v->fops->unlocked_ioctl(&f, VIDIOC_DQEVENT, (unsigned long)&output));
   assert(v->fops->poll(&f, &wait) == EPOLLPRI && poll_calls == 2 && dequeue_calls == 2);
  } else if (is_case(name, "adapter-no-events-reject-dequeue-poll")) {
   unsigned output = 0; poll_table wait = { 0 }; c.sd.flags &= ~V4L2_SUBDEV_FL_HAS_EVENTS;
   assert(v->fops->unlocked_ioctl(&f, VIDIOC_DQEVENT, (unsigned long)&output) == -ENOTTY);
   assert(v->fops->poll(&f, &wait) == EPOLLERR && !public_ioctl_calls && !poll_calls);
  } else if (is_case(name, "adapter-open-close-after-unregister")) {
   assert(!cam_unregister_subdev(&c));
   assert(!c.sd.v4l2_dev && c.sd.devnode == v && alive(v) && v->dev.refs == 1 && !subdev_release_callbacks);
   unsigned token = 5;
   assert(v->fops->unlocked_ioctl(&f, VIDIOC_CAM_CONTROL, (unsigned long)&token) == -ENODEV);
   assert(v->fops->compat_ioctl32(&f, VIDIOC_CAM_CONTROL, (unsigned long)&token) == -ENODEV);
   struct file refused = { .minor = v->minor };
   assert(v4l2_open(NULL, &refused) == -ENODEV && !refused.private_data && v->dev.refs == 1);
   assert(!v4l2_release(NULL, &f));
   assert(!alive(v) && !c.sd.devnode && !f.private_data && !root_module.refs);
   assert(subdev_release_callbacks == 1 && node_close_callbacks == 1);
   subdev_only_cleanup(); return;
  } else assert(is_case(name, "adapter-open-close-real-fh-state"));
  assert(!v4l2_release(NULL, &f));
  assert(!f.private_data && !root_module.refs && node_close_callbacks == 1 && v->dev.refs == 1);
  assert(list_empty(&v->fh_list));
 }
 assert(!cam_unregister_subdev(&c)); subdev_only_cleanup();
}
'''


TEST_CASES = (
    "v4l2-alloc-failure", "v4l2-register-invalid-null-parent", "v4l2-setup-cleanup",
    "v4l2-deferred-final-put", "media-alloc-failure", "media-register-error-cleans-init",
    "media-setup-cleanup", "media-unregister-defers-parent-cleanup",
    "video-alloc-failure", "video-pads-error-never-published", "video-cdev-allocation-error",
    "video-register-cdev-error-caller-frees", "video-register-device-error-auto-releases",
    "video-setup-cleanup", "video-consumer-defers-video-media-v4l2-free",
    "bind-error-v4l2-alloc", "bind-error-media-alloc", "bind-error-media-register",
    "bind-error-video-alloc", "bind-error-video-pads", "bind-error-video-cdev",
    "bind-error-video-device-auto-release", "bind-error-util", "bind-error-core", "bind-error-timer",
    "bind-error-component-first", "bind-error-component-middle", "bind-error-component-last",
    "bind-error-sysfs-unbinds-slaves", "bind-slaves-visible-before-user-ready",
    "bind-ready-only-after-sysfs", "bind-unbind-clean-order", "bind-unbind-rebind-persistent-locks",
    "bind-sysfs-error-then-retry",
    "subdev-root-unready-defers", "subdev-null-registration", "subdev-null-name",
    "subdev-register-core-error-removes-list", "subdev-register-callback-error-removes-list",
    "subdev-node-alloc-error-unregisters", "subdev-node-cdev-error-unregisters",
    "subdev-node-link-error-camera-style-unregisters", "subdev-node-link-error-separate-owner-no-double-put",
    "subdev-node-device-error-no-double-free", "subdev-node-link-error-keeps-other-subdev",
    "subdev-no-devnode-registration",
    "subdev-error-retry-same-storage", "subdev-unregistered-storage-can-be-freed",
    "subdev-success-unregister-removes-both-lists", "open-before-bind-persistent-locks",
    "open-fh-error-exact-errno", "open-fh-error-then-retry", "open-memory-error-no-dangling-eventq",
    "open-memory-error-then-retry", "open-after-unbind-rejected",
    "open-close-lifecycle", "open-exclusive-second-keeps-first", "open-close-priority-order",
    "consumer-video-ref-survives-unbind", "consumer-subnode-ref-survives-unbind",
    "consumer-two-video-refs-final-put-only",
    "consumer-two-generations-independent-final-put", "consumer-successful-open-close-after-unbind",
    "callback-notify-matching-subdev", "callback-unregistered-consumer-not-called",
    "callback-notify-self-unregister-no-stale-iterator",
)
ADAPTER_TEST_CASES = (
    "adapter-null-registration-rejected", "adapter-existing-node-no-new-allocation",
    "adapter-open-fh-allocation-failure", "adapter-open-state-allocation-failure",
    "adapter-open-state-callback-error", "adapter-open-owner-module-error",
    "adapter-open-missing-driver-error", "adapter-open-internal-callback-error",
    "adapter-open-close-real-fh-state", "adapter-private-ioctl-keeps-real-callback",
    "adapter-compat-private-ioctl-forward", "adapter-querycap-reserved-and-version",
    "adapter-control-handler-forward", "adapter-event-subscribe-copy-errno",
    "adapter-event-dequeue-poll-forward", "adapter-no-events-reject-dequeue-poll",
    "adapter-open-close-after-unregister",
    "adapter-native-querycap-success", "adapter-native-invalid-opcode",
    "adapter-native-usercopy-error", "adapter-native-event-callbacks",
)
TEST_CASES += ADAPTER_TEST_CASES

LIMITATIONS = [
    "Unchanged camera master C and selected Linux 6.6 V4L2 functions execute under ASAN/UBSAN, not a full kernel/module",
    "V4L2 structs are reduced host types; actual camera device/subdevice/timer declarations are extracted",
    "Device/cdev, allocation, module refs, media graph, sysfs, component callbacks, camera core/util/memory services and locks are doubles",
    "video ref/kref get-put and last-user release callbacks use the production 6.6 bodies; no forced immediate free on unregister",
    "Root video registration errors cover both caller-owned cdev failure and synchronous device_register last-reference release",
    "The zero-pad media_entity_pads_init errno is injected at an OS boundary although that exact call cannot fail in normal 6.6",
    "6.6 media_entity_cleanup is empty; the double observes invocation timing, not an additional kernel allocation",
    "Deterministic publication/teardown callbacks and held consumer refs do not prove simultaneous-thread safety or core shutdown concurrency",
    "Writer-held unbind probes queue actual rejected opens until writer release; they do not fake recursive access through the outer semaphore",
    "Core/util failure doubles own no residual resource after an error; camera core internal init/unwind is not covered",
    "Successful-open removal is tested separately from reference-only users; close cannot assume core services survive unbind",
    "Media devnode consumer, subdevice driver allocation/release implementations, DMA/SMMU, workqueues, firmware and HAL are not executed",
    "Default slaves model separate subdevice-module ownership to track refs; labeled camera-style edge cases use NULL owner/no internal release",
    "Synthetic self-unregistering msg_cb tests iterator lifetime if allowed; reachability from actual driver callbacks is not established",
    "Camera nodes use the actual private single-node adapter, not the frozen core bulk-registration helper",
    "Adapter state alloc/free and V4L2 FH init/add/del/exit are real 6.6 bodies; zero-pad init callbacks and peripheral APIs are modeled",
    "video_ioctl2 is real but video_usercopy/__video_do_ioctl are explicit doubles: forwarding only, not complete compat/usercopy/control/event-core proof",
    "Private camera control runs actual cam_subdev_ioctl/compat_ioctl, cam_node_handle_ioctl and querycap helper; only hw_get_caps/peripheral operations are host callbacks",
    "Native camera command declarations/ioctl macro are extracted; registered user buffers enforce copy faults but do not test kernel usercopy or an actual process address space",
    "Non-camera poll/ctrl/event tests use token selectors; generic pad/streams and complete non-camera ioctl ABI are not verified",
    "No device, hardware, image build, boot configuration, BTF or flash operation is touched; this test is only a bounded host gate",
]
EXTRA_FLAGS = (
    "-fno-pie", "-no-pie", "-fno-sanitize-recover=all",
    "-Werror=incompatible-pointer-types", "-Werror=implicit-function-declaration", "-Wno-unused-function",
)


def new_record(name, cases):
    record = PROVENANCE[name] = {
        "production_function_sha256": {}, "production_declaration_sha256": {},
        "production_functions": [], "production_declarations": [],
        "production_function_bodies_rewritten": False,
        "production_function_execution_scope": "selected complete definitions, not the full translation unit",
        "source_sha256": {}, "passed_cases": [], "failed_cases": {}, "test_case_count": len(cases),
        "compiler": os.environ.get("HOSTCC", "cc"), "sanitizers": ["address", "undefined"],
        "extra_compiler_flags": list(EXTRA_FLAGS), "hardware_executed": False,
        "limitations": LIMITATIONS,
    }
    return record


def master_translation_unit(record):
    d = lambda path, signature: extract(path, signature, record, kind="declaration")
    f = lambda path, signature: extract(path, signature, record)
    chunks = [host_section(PRIMITIVES)]
    for path, signature in (
        (MASTER_HEADER, "struct cam_req_mgr_device {"),
        (SUBDEV_HEADER, "enum cam_subdev_message_type_t {"),
        (SUBDEV_HEADER, "enum cam_subdev_close_seq_priority {"),
        (SUBDEV_HEADER, "enum cam_subdev_rwsem {"), (SUBDEV_HEADER, "struct cam_subdev {"),
        (TIMER_HEADER, "struct cam_req_mgr_timer {"),
        (SUBDEV_CORE_HEADER, "struct v4l2_subdev_fh {"),
        (NODE, "struct cam_subdev_video_node {"),
    ):
        chunks.append(d(path, signature))
    for name in (
        "CAM_COMMON_OPCODE_BASE", "CAM_COMMON_OPCODE_BASE_v2", "CAM_QUERY_CAP", "CAM_ACQUIRE_DEV",
        "CAM_START_DEV", "CAM_STOP_DEV", "CAM_CONFIG_DEV", "CAM_RELEASE_DEV", "CAM_SD_SHUTDOWN",
        "CAM_FLUSH_REQ", "CAM_ACQUIRE_HW", "CAM_RELEASE_HW", "CAM_DUMP_REQ",
        "CAM_MAX_ACQ_RES", "CAM_MAX_HW_SPLIT", "VIDIOC_CAM_CONTROL",
    ):
        chunks.append(macro(snapshot(CAMERA_DEFS), name))
    for signature in (
        "struct cam_control {", "struct cam_query_cap_cmd {", "struct cam_acquire_dev_cmd {",
        "struct cam_acquire_hw_cmd_v1 {", "struct cam_acquired_hw_info {", "struct cam_acquire_hw_cmd_v2 {",
        "struct cam_start_stop_dev_cmd {", "struct cam_config_dev_cmd {", "struct cam_release_dev_cmd {",
        "struct cam_release_hw_cmd_v1 {", "struct cam_flush_dev_cmd {", "struct cam_dump_req_cmd {",
    ):
        chunks.append(d(CAMERA_DEFS, signature))
    for name in ("CAM_NODE_STATE_INIT", "CAM_NODE_STATE_UNINIT"):
        chunks.append(macro(snapshot(CAMERA_NODE_HEADER), name))
    chunks.append(macro(snapshot(SUBDEV_HEADER), "CAM_SUBDEVICE_EVENT_MAX"))
    chunks.append(d(MASTER, "static struct cam_req_mgr_device g_dev"))
    chunks.append("struct kmem_cache *g_cam_req_mgr_timer_cachep;\n"
                  "static struct list_head cam_req_mgr_ordered_sd_list;\nDECLARE_RWSEM(rwsem_lock);\n")
    chunks.append(d(MASTER, "static struct device_attribute camera_debug_sysfs_attr"))
    snapshot(NODE_HEADER)
    if "#include \"cam_subdev_node.h\"" not in snapshot(MASTER):
        raise AssertionError("production master has not included the real adapter")
    register_body = production_function(snapshot(MASTER), "int cam_register_subdev(")
    if "cam_subdev_register_node(sd)" not in register_body or "v4l2_device_register_subdev_nodes(" in register_body:
        raise AssertionError("production master has not hooked the real single-node adapter")
    for name in ("CAM_REQ_MGR_VNODE_NAME", "CAM_DEVICE_TYPE_BASE", "CAM_VNODE_DEVICE_TYPE"):
        chunks.append(macro(snapshot(UAPI), name))
    chunks.append(host_section(BOUNDARIES))
    chunks.append("static const struct v4l2_subdev_ops v4l2_subdev_call_wrappers = { 0 };\n")
    for name in ("vdev_to_v4l2_subdev", "v4l2_subdev_call"):
        chunks.append(macro(snapshot(SUBDEV_CORE_HEADER), name))
    for signature in ("static inline void v4l2_subdev_lock_state(", "static inline void v4l2_subdev_unlock_state("):
        chunks.append(f(SUBDEV_CORE_HEADER, signature))
    chunks.append(f(DEVICE_HEADER, "static inline void v4l2_device_get("))
    chunks.append(f(DEVICE_HEADER, "static inline bool v4l2_device_supports_requests("))
    # Two core files each name a static v4l2_device_release. Only symbols alias;
    # both complete definitions and their preprocessor-controlled bodies remain intact.
    chunks.append("#define v4l2_device_release host_v4l2_kref_release\n")
    for signature in ("int v4l2_device_register(", "static void v4l2_device_release(",
                      "int v4l2_device_put(", "void v4l2_device_disconnect(", "void v4l2_device_unregister("):
        chunks.append(f(DEVICE_CORE, signature))
    chunks.append("#undef v4l2_device_release\n")
    chunks.append(host_section(SERVICES))
    for signature in ("static int __cam_node_handle_query_cap(", "int cam_node_handle_ioctl("):
        chunks.append(f(CAMERA_NODE, signature))
    for signature in (
        "static int cam_subdev_subscribe_event(", "static int cam_subdev_unsubscribe_event(",
        "static long cam_subdev_ioctl(", "static long cam_subdev_compat_ioctl(",
    ):
        chunks.append(f(CAMERA_SUBDEV, signature))
    chunks.append(d(CAMERA_SUBDEV, "const struct v4l2_subdev_core_ops cam_subdev_core_ops"))
    chunks.append(d(CAMERA_SUBDEV, "static const struct v4l2_subdev_ops cam_subdev_ops"))
    for signature in ("void v4l2_subdev_init(",):
        chunks.append(f(SUBDEV_CORE, signature))
    for signature in ("int v4l2_device_register_subdev(", "static void v4l2_subdev_release(",
                      "void v4l2_device_unregister_subdev("):
        chunks.append(f(DEVICE_CORE, signature))
    for signature in ("void v4l2_fh_init(", "void v4l2_fh_add(", "void v4l2_fh_del(", "void v4l2_fh_exit("):
        chunks.append(f(FH_CORE, signature))
    for signature in ("struct v4l2_subdev_state *\n__v4l2_subdev_state_alloc(", "void __v4l2_subdev_state_free("):
        chunks.append(f(SUBDEV_CORE, signature))
    chunks.append(f(IOCTL_CORE, "long video_ioctl2("))
    chunks.append("#define v4l2_device_release host_video_device_release\n")
    for signature in ("struct video_device *video_device_alloc(", "void video_device_release(",
                      "void video_device_release_empty(", "static inline void video_get(",
                      "static inline void video_put(", "static void v4l2_device_release(",
                      "static int video_register_media_controller(", "int __video_register_device(",
                      "void video_unregister_device(", "static int v4l2_open(", "static int v4l2_release("):
        chunks.append(f(VIDEO_CORE, signature))
    chunks.append("#undef v4l2_device_release\n")
    for signature in (
        "static int cam_subdev_node_open(", "static int cam_subdev_node_close(",
        "static long cam_subdev_node_default_ioctl(", "static int cam_subdev_node_subscribe_event(",
        "static int cam_subdev_node_unsubscribe_event(", "static long cam_subdev_node_ioctl(",
        "static long cam_subdev_node_compat_ioctl32(", "static __poll_t cam_subdev_node_poll(",
    ):
        chunks.append(f(NODE, signature))
    for signature in ("static const struct v4l2_ioctl_ops cam_subdev_node_ioctl_ops",
                      "static const struct v4l2_file_operations cam_subdev_node_fops"):
        chunks.append(d(NODE, signature))
    for signature in ("static void cam_subdev_video_node_release(", "int cam_subdev_register_node("):
        chunks.append(f(NODE, signature))
    for signature in ("static int inline cam_subdev_list_cmp(", "int cam_req_mgr_ordered_list_cmp("):
        chunks.append(f(COMPAT, signature))
    for signature in (
        "static int cam_media_device_setup(", "static void cam_media_device_cleanup(",
        "static void cam_v4l2_device_release(", "static int cam_v4l2_device_setup(",
        "static void cam_v4l2_device_cleanup(", "void cam_req_mgr_rwsem_read_op(",
        "static void cam_req_mgr_rwsem_write_op(", "static int cam_req_mgr_open(",
        "static unsigned int cam_req_mgr_poll(", "static int cam_req_mgr_close(",
    ):
        chunks.append(f(MASTER, signature))
    chunks.append(d(MASTER, "static struct v4l2_file_operations g_cam_fops"))
    for signature in (
        "static void cam_video_device_release(", "static int cam_video_device_setup(",
        "void cam_video_device_cleanup(", "void cam_subdev_notify_message(",
        "bool cam_req_mgr_is_open(", "bool cam_req_mgr_is_shutdown(", "int cam_register_subdev(",
        "int cam_unregister_subdev(", "static inline void cam_req_mgr_destroy_timer_slab(",
        "static int cam_req_mgr_component_master_bind(", "static void cam_req_mgr_component_master_unbind(",
    ):
        chunks.append(f(MASTER, signature))
    chunks.extend([host_section(CASES), host_section(SUBDEV_CASES), host_section(ADAPTER_CASES)])
    record["modeled_dependency_contracts"] = []
    for path, signature in (
        (CORE_SERVICE, "void cam_req_mgr_handle_core_shutdown("),
        (CORE_SERVICE, "int cam_req_mgr_core_device_deinit("),
        (UTIL_SERVICE, "int cam_req_mgr_util_free_hdls("),
    ):
        body = production_function(snapshot(path), signature)
        record["modeled_dependency_contracts"].append({
            "path": str(path), "signature": signature,
            "sha256": hashlib.sha256(body.encode()).hexdigest(),
            "evidence_scope": "source-inspected service contract; NOT compiled or executed",
        })
    record["conditional_synthetic_cases"] = {
        "subdev-node-link-error-separate-owner-no-double-put": "separate module owner and tracked internal release, unlike current NULL-owner camera slaves",
        "callback-notify-self-unregister-no-stale-iterator": "synthetic msg_cb invokes unregister; actual camera callback reachability not established",
    }
    record["subdev_node_registration_path"] = "production cam_register_subdev -> production cam_subdev_register_node -> production __video_register_device"
    record["native_camera_ioctl_path"] = (
        "production cam_subdev_node_ioctl -> production video_ioctl2 -> modeled video_usercopy/__video_do_ioctl "
        "-> production cam_subdev_ioctl -> production cam_node_handle_ioctl -> production __cam_node_handle_query_cap "
        "-> tracked host hw_get_caps callback"
    )
    record["native_camera_compat_path"] = (
        "production cam_subdev_node_compat_ioctl32 -> production cam_subdev_compat_ioctl -> "
        "production cam_subdev_ioctl -> production cam_node_handle_ioctl"
    )
    record["generic_bulk_subdev_node_registration_executed"] = False
    return "\n".join(chunks)


def main_translation_unit(record, profile="all", invalid=False):
    text = snapshot(MAIN)
    d = lambda signature: extract(MAIN, signature, record, kind="declaration")
    names = re.findall(r"static const struct camera_submodule_component\s+(camera_\w+)\[\]", text)
    table_text = declaration(text, "static const struct camera_submodule submodule_table")
    table_order = re.findall(r"\.component\s*=\s*(camera_\w+)", table_text)
    if len(names) != 12 or len(table_order) != 12:
        raise AssertionError("production camera_main table structure mismatch")
    component_pairs = {
        name: re.findall(r"\{\s*&([A-Za-z_0-9]+),\s*&([A-Za-z_0-9]+)\s*\}",
                         declaration(text, "static const struct camera_submodule_component " + name))
        for name in names
    }
    pairs = [pair for name in table_order for pair in component_pairs[name]
             if profile == "all" or name == "camera_base"]
    chunks = [host_section(PRIMITIVES), "#define HOST_MUTABLE_TABLE " + str(int(invalid)) + "\n"]
    if profile == "all":
        for config in sorted(set(re.findall(r"^#ifdef\s+(CONFIG_\w+)", text, re.M))):
            chunks.append(f"#define {config} 1\n")
        chunks.append("#undef CONFIG_ISPV3\n#define CONFIG_ISPV3 1\n")
    chunks.extend([d("struct camera_submodule_component {"), d("struct camera_submodule {"),
                   host_section(MAIN_SERVICES)])
    for index, (init, exit_) in enumerate(pairs):
        chunks.append(f"static int {init}(void) {{ return host_component_init({index}); }}\n"
                      f"static void {exit_}(void) {{ host_component_exit({index}); }}\n")
    if invalid:
        # Invalid-pointer verification is an explicit synthetic descriptor input,
        # never an edit to a read-only production table or its function bodies.
        chunks.append("static struct camera_submodule_component camera_base[] = {\n" +
                      "".join(f"{{ &{init}, &{exit_} }},\n" for init, exit_ in component_pairs["camera_base"]) + "};\n")
        chunks.append('static const struct camera_submodule submodule_table[12] = {\n'
                      ' { "Camera BASE", ARRAY_SIZE(camera_base), camera_base },\n'
                      '};\n')
    else:
        chunks.extend(d("static const struct camera_submodule_component " + name) for name in names)
        chunks.append(d("static const struct camera_submodule submodule_table"))
    for signature in ("static int camera_verify_submodules(", "static void __camera_exit(",
                      "static int camera_init(", "static void camera_exit("):
        chunks.append(extract(MAIN, signature, record))
    chunks.append(host_section(MAIN_CASES))
    record["camera_main_profile"] = profile
    record["camera_main_table_input"] = "synthetic invalid-pointer descriptors" if invalid else "unchanged production declarations"
    record["component_count"] = len(pairs)
    record["component_callbacks"] = [{"index": i, "init": init, "exit": exit_}
                                     for i, (init, exit_) in enumerate(pairs)]
    record["limitations"] = LIMITATIONS + [
        "camera_main callbacks are tracked host functions; actual platform submodule drivers do not run",
        "all-features and base-only preprocessor profiles are test inputs, not assertions about Image #176 configuration",
        "invalid table-pointer cases use labeled synthetic descriptor data, not patched camera_main functions",
    ]
    return "\n".join(chunks)


def compile_and_record(cls, cases, builder):
    record = new_record(cls.__name__, cases)
    snapshot(SUPPORT)
    source = builder(record)
    record["source_sha256"] = {str(p): hashlib.sha256(data).hexdigest() for p, data in SNAPSHOTS.items()}
    record["translation_unit_sha256"] = hashlib.sha256(source.encode()).hexdigest()
    cls.compile(source, "camera-master-lifecycle-", extra_flags=EXTRA_FLAGS)
    record["compiled_binary_sha256"] = hashlib.sha256(cls.binary.read_bytes()).hexdigest()
    cls.assert_source_snapshot("compilation")


class ProvenanceNativeTest(NativeTest):
    @classmethod
    def assert_source_snapshot(cls, phase):
        current = {p: p.read_bytes() for p in SNAPSHOTS}
        changed = {str(p): hashlib.sha256(data).hexdigest()
                   for p, data in current.items() if data != SNAPSHOTS[p]}
        record = PROVENANCE[cls.__name__]
        record["sources_changed_after_" + phase] = changed
        record["fixture_source_compatible"] = not changed
        if changed:
            raise AssertionError("production source changed during " + phase + ": " + json.dumps(changed, ensure_ascii=False))

    @classmethod
    def tearDownClass(cls):
        cls.assert_source_snapshot("execution")

    def check(self, case):
        try:
            super().check(case)
        except Exception as error:
            PROVENANCE[type(self).__name__]["failed_cases"][case] = str(error)
            raise
        PROVENANCE[type(self).__name__]["passed_cases"].append(case)


class CameraMasterLifecycleTests(ProvenanceNativeTest, unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        compile_and_record(cls, TEST_CASES, master_translation_unit)


MAIN_ALL_CASES = ("main-init-exit-full-table", "main-verify-complete-table", *(f"main-fail-{i}" for i in range(44)))
MAIN_BASE_CASES = ("main-init-exit-full-table", *(f"main-fail-{i}" for i in range(6)))
MAIN_INVALID_CASES = ("main-verify-null-init-before-any-callback", "main-verify-null-exit-before-any-callback")


class CameraMainAllFeaturesTests(ProvenanceNativeTest, unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        compile_and_record(cls, MAIN_ALL_CASES, lambda record: main_translation_unit(record, "all"))


class CameraMainBaseOnlyTests(ProvenanceNativeTest, unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        compile_and_record(cls, MAIN_BASE_CASES, lambda record: main_translation_unit(record, "base"))


class CameraMainInvalidDescriptorTests(ProvenanceNativeTest, unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        compile_and_record(cls, MAIN_INVALID_CASES, lambda record: main_translation_unit(record, "base", invalid=True))


def install_tests():
    # Keep class aliases local: unittest otherwise discovers an alias twice.
    for cls, cases in ((CameraMasterLifecycleTests, TEST_CASES),
                       (CameraMainAllFeaturesTests, MAIN_ALL_CASES),
                       (CameraMainBaseOnlyTests, MAIN_BASE_CASES),
                       (CameraMainInvalidDescriptorTests, MAIN_INVALID_CASES)):
        for case in cases:
            setattr(cls, "test_" + case.replace("-", "_"), lambda self, c=case: self.check(c))


install_tests()


if __name__ == "__main__":
    _, hard_core_limit = resource.getrlimit(resource.RLIMIT_CORE)
    resource.setrlimit(resource.RLIMIT_CORE, (0, hard_core_limit))
    program = unittest.main(verbosity=2, exit=False)
    current = {p: p.read_bytes() for p in SNAPSHOTS}
    changed = {str(p): hashlib.sha256(data).hexdigest()
               for p, data in current.items() if data != SNAPSHOTS[p]}
    PROVENANCE["standalone_result"] = {
        "tests_run": program.result.testsRun, "successful": program.result.wasSuccessful() and not changed,
        "failures": [test.id() for test, _ in program.result.failures],
        "errors": [test.id() for test, _ in program.result.errors],
        "skips": [test.id() for test, _ in program.result.skipped],
        "test_file_sha256": hashlib.sha256(Path(__file__).read_bytes()).hexdigest(),
        "sources_changed_during_run_sha256": changed,
        "asan_options": os.environ.get("ASAN_OPTIONS"), "ubsan_options": os.environ.get("UBSAN_OPTIONS"),
    }
    print("PROVENANCE=" + json.dumps(PROVENANCE, sort_keys=True, ensure_ascii=False), flush=True)
    if changed:
        print("SOURCE MISMATCH: results bind to captured bytes, not concurrently edited sources", file=sys.stderr)
    sys.exit(0 if program.result.wasSuccessful() and not changed else 1)
