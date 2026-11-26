# SPDX-License-Identifier: GPL-2.0-only
"""RAM dependencies for whole production MI event C, never a real endpoint.

The queue, wire format, subscriptions, reads, ioctl validation and publication
are production C. Only allocator, lock, user-copy and driver-core dependencies
are faultable fixtures. Sequential hooks check lock boundaries, not scheduling
or actual kernel cdev/inode/device lifetimes. The hardware executor is a stub.
"""

C_PREAMBLE = r"""
#include <assert.h>
#include <errno.h>
#include <stdbool.h>
#include <stddef.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <stdarg.h>
#include <limits.h>
#include <fcntl.h>
#include <sys/types.h>
#include <sys/ioctl.h>
#include <sys/epoll.h>
typedef uint8_t u8;
typedef uint16_t u16;
typedef uint32_t u32;
typedef uint64_t u64;
typedef uint8_t __u8;
typedef uint32_t __u32;
typedef int32_t __s32;
typedef uint64_t __u64;
typedef unsigned int umode_t;
typedef unsigned int __poll_t;
#define __aligned_u64 __u64 __attribute__((aligned(8)))
#define __user
#define CONFIG_COMPAT 1
#define GFP_KERNEL 0
#define GFP_ATOMIC 1
#define noinline
#define unlikely(x) (x)
#define ARRAY_SIZE(a) (sizeof(a) / sizeof((a)[0]))
#define BIT(n) (1U << (n))
#define container_of(p, t, m) ((t *)((char *)(p) - offsetof(t, m)))
#define min(a, b) ({ __typeof__(a) _a = (a), _b = (b); _a < _b ? _a : _b; })
#define min_t(t, a, b) ({ t _a = (a), _b = (b); _a < _b ? _a : _b; })
#define div_u64(n, d) ((u64)(n) / (d))
#define ERR_PTR(n) ((void *)(intptr_t)(n))
#define PTR_ERR(p) ((long)(intptr_t)(p))
#define IS_ERR(p) ((uintptr_t)(p) >= (uintptr_t)-4095)
static int isxdigit(int c)
{ return ('0' <= c && c <= '9') || ('a' <= c && c <= 'f') || ('A' <= c && c <= 'F'); }

struct mutex { bool held; unsigned int locks, unlocks; };
struct host_spinlock { bool held; unsigned int locks, unlocks; };
#define DEFINE_MUTEX(n) struct mutex n
#define DEFINE_SPINLOCK(n) struct host_spinlock n
static unsigned int host_spin_depth, host_interrupt_calls, host_interrupt_at;
static int host_interrupt_error;
static void mutex_init(struct mutex *m) { assert(m && !m->held); memset(m, 0, sizeof(*m)); }
static void mutex_lock(struct mutex *m)
{ assert(m && !m->held && !host_spin_depth); m->held = true; m->locks++; }
static int mutex_lock_interruptible(struct mutex *m)
{
    host_interrupt_calls++;
    if (host_interrupt_calls == host_interrupt_at) return host_interrupt_error;
    mutex_lock(m); return 0;
}
static void mutex_unlock(struct mutex *m)
{ assert(m && m->held && !host_spin_depth); m->held = false; m->unlocks++; }
static void host_spin_lock(struct host_spinlock *s)
{ assert(s && !s->held && !host_spin_depth); s->held = true; s->locks++; host_spin_depth++; }
static void host_spin_unlock(struct host_spinlock *s)
{ assert(s && s->held && host_spin_depth == 1); s->held = false; s->unlocks++; host_spin_depth--; }
#define spin_lock_irqsave(s, f) do { (f) = 0; host_spin_lock(s); } while (0)
#define spin_unlock_irqrestore(s, f) do { assert((f) == 0); host_spin_unlock(s); } while (0)

struct list_head { struct list_head *next, *prev; };
static void INIT_LIST_HEAD(struct list_head *h) { h->next = h->prev = h; }
static bool list_empty(const struct list_head *h) { return h->next == h; }
static void list_add_tail(struct list_head *n, struct list_head *h)
{
    assert(n && h && h->prev->next == h);
    n->prev = h->prev; n->next = h; h->prev->next = n; h->prev = n;
}
static void list_del(struct list_head *n)
{
    assert(n && n->next && n->prev && n->next->prev == n && n->prev->next == n);
    n->next->prev = n->prev; n->prev->next = n->next; n->next = n->prev = NULL;
}
#define list_entry(p, t, m) container_of(p, t, m)
#define list_first_entry(h, t, m) list_entry((h)->next, t, m)
#define list_for_each_entry(p, h, m) \
    for (p = list_entry((h)->next, __typeof__(*p), m); &(p)->m != (h); \
         p = list_entry((p)->m.next, __typeof__(*p), m))
#define list_for_each_entry_safe(p, n, h, m) \
    for (p = list_entry((h)->next, __typeof__(*p), m), \
         n = list_entry((p)->m.next, __typeof__(*p), m); &(p)->m != (h); \
         p = n, n = list_entry((n)->m.next, __typeof__(*n), m))

typedef struct { unsigned int wakes; } wait_queue_head_t;
static unsigned int host_wait_calls, host_poll_calls;
static int host_wait_error = -EINTR;
static void (*host_wait_hook)(void);
static void init_waitqueue_head(wait_queue_head_t *w) { w->wakes = 0; }
static void wake_up_interruptible(wait_queue_head_t *w)
{ assert(w && host_spin_depth == 1); w->wakes++; }
static int host_wait_event(wait_queue_head_t *w)
{
    assert(w && !host_spin_depth); host_wait_calls++;
    if (host_wait_hook) {
        void (*hook)(void) = host_wait_hook; host_wait_hook = NULL; hook(); return 0;
    }
    return host_wait_error;
}
#define wait_event_interruptible(w, condition) ((condition) ? 0 : host_wait_event(&(w)))

struct class;
struct device;
struct cdev;
struct inode { struct cdev *i_cdev; };
struct poll_table_struct { unsigned int fixture; };
struct file_operations;
struct file { void *private_data; unsigned int f_flags; const struct file_operations *f_op; };
struct file_operations {
    void *owner;
    int (*open)(struct inode *, struct file *);
    int (*release)(struct inode *, struct file *);
    ssize_t (*read)(struct file *, char *, size_t, loff_t *);
    __poll_t (*poll)(struct file *, struct poll_table_struct *);
    long (*unlocked_ioctl)(struct file *, unsigned int, unsigned long);
    long (*compat_ioctl)(struct file *, unsigned int, unsigned long);
    loff_t (*llseek)(struct file *, loff_t, int);
};
struct kobject { struct device *owner; };
struct device {
    dev_t devt;
    struct class *class;
    void (*release)(struct device *);
    unsigned int refs;
    bool initialized, registered;
    char name[32];
    void *data;
    struct kobject kobj;
    unsigned int clone_notifications;
};
struct class {
    const char *name;
    unsigned int devices;
    char *(*devnode)(const struct device *, umode_t *);
};
struct cdev {
    const struct file_operations *ops;
    void *owner;
    struct device *parent;
    bool initialized, registered;
};
struct device_attribute { unsigned int fixture; };
static unsigned int host_module;
#define THIS_MODULE ((void *)&host_module)
static void poll_wait(struct file *f, wait_queue_head_t *w, struct poll_table_struct *p)
{ assert(f && w && p && !host_spin_depth); host_poll_calls++; }
static loff_t no_llseek(struct file *f, loff_t off, int whence)
{ assert(f); (void)off; (void)whence; return -ESPIPE; }
static long compat_ptr_ioctl(struct file *f, unsigned int cmd, unsigned long arg)
{ assert(f && f->f_op); return f->f_op->unlocked_ioctl(f, cmd, arg); }
"""

C_TYPES = r"""
struct dsi_panel { struct mutex panel_lock; };
struct dsi_display {
    struct dsi_panel *panel;
    struct { struct dsi_display_clone clone; } mi;
    unsigned int fixture_id;
};
"""

C_CORE = r"""
struct host_allocation { void *ptr; size_t size; int flags; bool live; };
static struct host_allocation host_allocs[4096];
static unsigned int host_alloc_attempts, host_alloc_fail_at, host_frees;
static bool host_fail_all_allocations;
static void *kzalloc(size_t size, int flags)
{
    assert(size && (flags == GFP_KERNEL || flags == GFP_ATOMIC));
    assert(!host_spin_depth || flags == GFP_ATOMIC);
    assert(++host_alloc_attempts < ARRAY_SIZE(host_allocs));
    if (host_alloc_attempts == host_alloc_fail_at || host_fail_all_allocations) return NULL;
    void *p = calloc(1, size); assert(p);
    host_allocs[host_alloc_attempts] = (struct host_allocation){p, size, flags, true}; return p;
}
static void kfree(void *p)
{
    if (!p) return;
    for (unsigned int i = 1; i <= host_alloc_attempts; ++i)
        if (host_allocs[i].ptr == p && host_allocs[i].live) {
            host_allocs[i].live = false; host_frees++; free(p); return;
        }
    assert(!"unowned or duplicate free");
}
static unsigned int host_live(void)
{
    unsigned int count = 0;
    for (unsigned int i = 1; i <= host_alloc_attempts; ++i) count += host_allocs[i].live;
    return count;
}
static char *kasprintf(int flags, const char *format, ...)
{
    char buffer[128]; va_list args; va_start(args, format);
    int n = vsnprintf(buffer, sizeof(buffer), format, args); va_end(args);
    assert(n >= 0 && (size_t)n < sizeof(buffer));
    char *p = kzalloc((size_t)n + 1, flags); if (p) memcpy(p, buffer, (size_t)n + 1); return p;
}

struct host_region { dev_t devt; bool live; };
static struct host_region host_regions[32];
static unsigned int host_region_allocations, host_region_unregistrations;
static unsigned int host_device_gets, host_device_puts, host_device_releases;
static unsigned int host_device_initializations, host_name_calls, host_cdev_adds, host_cdev_dels;
static int host_region_error, host_name_error, host_cdev_add_error, host_stream_error;
static unsigned int host_stream_calls;
static void (*host_cdev_add_hook)(struct cdev *, struct device *);
static bool host_region_live(dev_t devt)
{
    for (unsigned int i = 1; i <= host_region_allocations; ++i)
        if (host_regions[i].devt == devt && host_regions[i].live) return true;
    return false;
}
static int alloc_chrdev_region(dev_t *devt, unsigned int first, unsigned int count, const char *name)
{
    assert(devt && !first && count == 1 && !strcmp(name, "mi_display") && !host_spin_depth);
    if (host_region_error) return host_region_error;
    assert(++host_region_allocations < ARRAY_SIZE(host_regions));
    *devt = (dev_t)(0x10000 + host_region_allocations);
    host_regions[host_region_allocations] = (struct host_region){*devt, true}; return 0;
}
static void unregister_chrdev_region(dev_t devt, unsigned int count)
{
    assert(count == 1 && !host_spin_depth);
    for (unsigned int i = 1; i <= host_region_allocations; ++i)
        if (host_regions[i].devt == devt && host_regions[i].live) {
            host_regions[i].live = false; host_region_unregistrations++; return;
        }
    assert(!"unowned or duplicate chrdev-region release");
}
static void device_initialize(struct device *d)
{
    assert(d && !d->initialized && !d->refs && !host_spin_depth);
    d->initialized = true; d->refs = 1; d->kobj.owner = d; host_device_initializations++;
}
static struct device *get_device(struct device *d)
{
    assert(d && d->initialized && d->refs && !host_spin_depth);
    d->refs++; host_device_gets++; return d;
}
static void put_device(struct device *d)
{
    assert(d && d->initialized && d->refs && d->release && !host_spin_depth);
    host_device_puts++;
    if (!--d->refs) {
        assert(!d->registered && !host_region_live(d->devt));
        host_device_releases++; d->release(d);
    }
}
static int dev_set_name(struct device *d, const char *name)
{
    assert(d && d->initialized && !strcmp(name, "disp_feature") && !host_spin_depth);
    host_name_calls++; if (host_name_error) return host_name_error;
    assert(strlen(name) < sizeof(d->name)); strcpy(d->name, name); return 0;
}
static const char *dev_name(const struct device *d) { assert(d); return d->name; }
static void cdev_init(struct cdev *c, const struct file_operations *ops)
{ assert(c && ops && !c->initialized); c->initialized = true; c->ops = ops; }
static int cdev_device_add(struct cdev *c, struct device *d)
{
    assert(c && d && c->initialized && !c->registered && d->initialized && !d->registered);
    assert(d->refs == 1 && d->class && d->class->name && host_region_live(d->devt));
    assert(!host_spin_depth && c->owner == THIS_MODULE);
    host_cdev_adds++; c->parent = d; c->registered = d->registered = true; d->class->devices++;
    if (host_cdev_add_hook) host_cdev_add_hook(c, d);
    if (host_cdev_add_error) {
        /* cdev_device_add itself unwinds registration, but an exposed open can
         * retain an independent device reference after it reports failure. */
        assert(c->registered && d->registered && d->class->devices);
        c->registered = d->registered = false; d->class->devices--;
        return host_cdev_add_error;
    }
    return 0;
}
static void cdev_device_del(struct cdev *c, struct device *d)
{
    assert(c && d && c->registered && d->registered && c->parent == d && d->class->devices);
    assert(!host_spin_depth); host_cdev_dels++;
    c->registered = d->registered = false; d->class->devices--;
}
static int stream_open(struct inode *inode, struct file *file)
{ assert(inode && inode->i_cdev && file && !host_spin_depth); host_stream_calls++; return host_stream_error; }

static unsigned int host_copy_in_calls, host_copy_out_calls;
static unsigned int host_copy_in_fail_call, host_copy_out_fail_call;
static size_t host_copy_in_fault, host_copy_out_fault;
static void (*host_copy_out_hook)(void);
static unsigned long copy_from_user(void *to, const void *from, unsigned long size)
{
    assert(to && size && !host_spin_depth); host_copy_in_calls++;
    if (!from) return size;
    size_t n = size;
    if (host_copy_in_calls == host_copy_in_fail_call) {
        assert(host_copy_in_fault < size); n = host_copy_in_fault;
    }
    memcpy(to, from, n); return size - n;
}
static unsigned long copy_to_user(void *to, const void *from, unsigned long size)
{
    assert(from && size && !host_spin_depth); host_copy_out_calls++;
    if (host_copy_out_hook) {
        void (*hook)(void) = host_copy_out_hook; host_copy_out_hook = NULL; hook();
    }
    if (!to) return size;
    size_t n = size;
    if (host_copy_out_calls == host_copy_out_fail_call) {
        assert(host_copy_out_fault < size); n = host_copy_out_fault;
    }
    memcpy(to, from, n); return size - n;
}
static void *dev_get_drvdata(const struct device *dev) { assert(dev); return dev->data; }
static void sysfs_notify(struct kobject *kobj, const char *dir, const char *name)
{
    assert(kobj && kobj->owner && !dir && !strcmp(name, "brightness_clone"));
    assert(!host_spin_depth); kobj->owner->clone_notifications++;
}
"""

C_EXECUTOR = r"""
/* Deliberately not the hardware implementation. It records selector, exact
 * command and zero-initialized union tail, and can fail after producing data.
 */
static unsigned int host_execute_calls, host_execute_cmd;
static struct dsi_display *host_execute_display;
static unsigned char host_execute_input[48];
static int host_execute_error;
static bool host_execute_mutate = true;
static void (*host_execute_hook)(void);
int mi_disp_ioctl_execute(struct dsi_display *display, unsigned int cmd, void *data)
{
    assert(display && data && mi_disp_active && mi_disp_active->display_lock.held);
    assert(!host_spin_depth && !mi_disp_event_lock.held);
    assert(mi_disp_active->display[display->fixture_id] == display);
    assert(_IOC_SIZE(cmd) <= sizeof(host_execute_input));
    host_execute_calls++; host_execute_display = display; host_execute_cmd = cmd;
    memcpy(host_execute_input, data, sizeof(host_execute_input));
    for (size_t i = _IOC_SIZE(cmd); i < sizeof(host_execute_input); ++i)
        assert(host_execute_input[i] == 0);
    if (host_execute_hook) host_execute_hook();
    if (host_execute_mutate)
        for (size_t i = sizeof(struct disp_base); i < _IOC_SIZE(cmd); ++i)
            ((unsigned char *)data)[i] = (unsigned char)(0x80 + i + display->fixture_id);
    return host_execute_error;
}
"""

C_CASES = r"""
struct host_wire_event { struct disp_event base; u32 value; };
_Static_assert(sizeof(struct disp_event) == 12, "production event header is twelve bytes");
_Static_assert(sizeof(struct host_wire_event) == 16, "whole event is sixteen bytes");
_Static_assert(offsetof(struct host_wire_event, value) == 12, "payload follows whole header");
_Static_assert(sizeof(struct disp_base) == 8, "wire selector size");
_Static_assert(sizeof(struct disp_feature_req) == 48, "feature wire size");
_Static_assert(sizeof(struct disp_dsi_cmd_req) == 40, "DSI wire size");
_Static_assert(sizeof(struct disp_panel_info) == 24, "panel-info wire size");
_Static_assert(sizeof(struct disp_manufacturer_info_req) == 48, "manufacturer wire size");
_Static_assert(offsetof(struct disp_feature_req, tx_ptr) == 24, "aligned tx pointer");
_Static_assert(offsetof(struct disp_feature_req, rx_ptr) == 40, "aligned rx pointer");
_Static_assert(_Alignof(struct disp_feature_req) == 8, "explicit 64-bit wire alignment");
static struct class host_class = {.name = "mi_display", .devnode = mi_disp_feature_devnode};
static struct dsi_panel host_panels[2];
static struct dsi_display host_displays[2];
static struct device host_sysfs[2];
static struct device *host_parent;
static struct file host_files[4];
static unsigned int host_exposure_id, host_exposure_opens;
static const unsigned int host_expected_commands[16] = {
    0x800c4400U, 0xc0304401U, 0x400c4402U, 0x800c4403U,
    0xc0184404U, 0xc0184405U, 0x800c4406U, 0x400c4407U,
    0x400c4408U, 0x40284409U, 0xc028440aU, 0x8010440bU,
    0U, 0xc030440dU, 0x400c440eU, 0xc030440fU,
};
static struct mi_disp_feature *host_feature(struct device *dev)
{ assert(dev && !IS_ERR(dev)); return container_of(dev, struct mi_disp_feature, dev); }
static struct mi_disp_client *host_client(unsigned int index)
{ assert(index < ARRAY_SIZE(host_files) && host_files[index].private_data); return host_files[index].private_data; }
static void host_balanced(void)
{
    assert(!host_spin_depth && !mi_disp_event_lock.held);
    assert(mi_disp_event_lock.locks == mi_disp_event_lock.unlocks);
    for (unsigned int id = 0; id < 2; ++id) {
        assert(!host_panels[id].panel_lock.held);
        assert(host_panels[id].panel_lock.locks == host_panels[id].panel_lock.unlocks);
    }
    for (unsigned int i = 0; i < ARRAY_SIZE(host_files); ++i)
        if (host_files[i].private_data) {
            struct mi_disp_client *c = host_client(i);
            assert(!c->read_lock.held && c->read_lock.locks == c->read_lock.unlocks);
            assert(!c->feature->display_lock.held);
            assert(c->feature->display_lock.locks == c->feature->display_lock.unlocks);
        }
}
static unsigned int host_pending(struct mi_disp_client *c)
{
    unsigned int count = 0; struct list_head *h = &c->events;
    for (struct list_head *n = h->next; n != h; n = n->next) {
        assert(n->next->prev == n && n->prev->next == n); count++;
    }
    return count;
}
static int host_open_file(struct device *dev, unsigned int index)
{
    assert(index < ARRAY_SIZE(host_files) && !host_files[index].private_data);
    struct inode inode = {.i_cdev = &host_feature(dev)->cdev};
    host_files[index].f_op = &mi_disp_fops; host_files[index].f_flags = O_NONBLOCK;
    int ret = mi_disp_fops.open(&inode, &host_files[index]); host_balanced(); return ret;
}
static void host_close(unsigned int index)
{
    if (!host_files[index].private_data) return;
    host_balanced(); struct inode inode = {.i_cdev = &host_client(index)->feature->cdev};
    assert(!mi_disp_fops.release(&inode, &host_files[index]));
    assert(!host_files[index].private_data); host_balanced();
}
static long host_ioctl(unsigned int index, unsigned int cmd, void *arg)
{
    assert(host_files[index].private_data);
    long ret = mi_disp_fops.unlocked_ioctl(&host_files[index], cmd, (unsigned long)(uintptr_t)arg);
    host_balanced(); return ret;
}
static int host_sub(unsigned int index, u32 id, u32 type, bool subscribe)
{
    struct disp_event_req req = {.base = {.flag = MI_DISP_FLAG_BLOCK, .disp_id = id}, .type = type};
    return (int)host_ioctl(index, subscribe ? MI_DISP_IOCTL_REGISTER_EVENT : MI_DISP_IOCTL_DEREGISTER_EVENT, &req);
}
static __poll_t host_poll(unsigned int index)
{
    struct poll_table_struct table = {0};
    __poll_t mask = mi_disp_fops.poll(&host_files[index], &table); host_balanced(); return mask;
}
static ssize_t host_read(unsigned int index, void *buffer, size_t size)
{
    loff_t off = 77;
    ssize_t n = mi_disp_fops.read(&host_files[index], buffer, size, &off);
    assert(off == 77); host_balanced(); return n;
}
static struct host_wire_event host_packet(u32 id, u32 type, u32 value)
{
    return (struct host_wire_event){.base = {.disp_id = (__s32)id, .type = type, .length = 16}, .value = value};
}
static void host_expect_packet(const void *bytes, u32 id, u32 type, u32 value)
{
    struct host_wire_event expected = host_packet(id, type, value);
    assert(!memcmp(bytes, &expected, sizeof(expected)));
}
static void host_empty(unsigned int index)
{
    unsigned char b = 0xa5;
    assert(!host_pending(host_client(index)) && host_client(index)->space == 4096);
    assert(host_read(index, &b, 1) == -EAGAIN && b == 0xa5 && !host_poll(index));
}
static void host_start(unsigned int id, bool both)
{
    assert(id < 2 && !host_parent);
    host_parent = mi_disp_feature_create(&host_class, &host_displays[id], id);
    assert(!IS_ERR(host_parent) && mi_disp_active == host_feature(host_parent));
    assert(!mi_disp_active->dead && mi_disp_active->display[id] == &host_displays[id]);
    assert(host_parent->registered && host_parent->refs >= 1);
    assert(host_parent->devt && !strcmp(host_parent->name, "disp_feature"));
    assert(!mi_disp_feature_attach(host_parent, &host_displays[id], id));
    if (both) assert(!mi_disp_feature_attach(host_parent, &host_displays[id ^ 1], id ^ 1));
    host_balanced();
}
static void host_stop(void)
{
    assert(host_parent); struct device *parent = host_parent; host_parent = NULL;
    mi_disp_feature_destroy(parent); assert(!mi_disp_active); host_balanced();
}
static void host_finish(void)
{
    if (host_parent) host_stop();
    for (unsigned int i = 0; i < ARRAY_SIZE(host_files); ++i) host_close(i);
    host_balanced(); assert(!host_live() && !host_class.devices && !mi_disp_active);
    assert(host_region_allocations == host_region_unregistrations);
    assert(host_device_puts == host_device_initializations + host_device_gets);
    assert(host_device_releases == host_device_initializations);
    assert(!host_execute_calls || host_execute_display);
}
static void host_reset(void)
{
    assert(!host_live() && !mi_disp_active);
    for (unsigned int id = 0; id < 2; ++id) {
        host_displays[id].panel = &host_panels[id]; host_displays[id].fixture_id = id;
        host_displays[id].mi.clone = (struct dsi_display_clone){
            .initialized = true, .max = 4095, .normal_max = 4095, .thermal_max = 4095, .thermal_dimming = true};
        host_sysfs[id].data = &host_displays[id]; host_sysfs[id].kobj.owner = &host_sysfs[id];
    }
}

static void host_wire_table(void)
{
    assert(ARRAY_SIZE(mi_disp_ioctl_commands) == 16);
    assert(!memcmp(mi_disp_ioctl_commands, host_expected_commands, sizeof(host_expected_commands)));
    assert(MI_DISP_FEATURE_VERSION == 0x0100 && MI_DISP_EVENT_BRIGHTNESS_CLONE == 5);
    assert(offsetof(struct disp_event, disp_id) == 0 && offsetof(struct disp_event, type) == 4);
    assert(offsetof(struct disp_event, length) == 8);
    for (unsigned int nr = 0; nr < 16; ++nr)
        if (nr != 12) {
            assert(_IOC_NR(mi_disp_ioctl_commands[nr]) == nr);
            assert(_IOC_TYPE(mi_disp_ioctl_commands[nr]) == 'D');
            assert(_IOC_SIZE(mi_disp_ioctl_commands[nr]) <= 48);
        }
    assert(mi_disp_fops.owner == THIS_MODULE && mi_disp_fops.compat_ioctl == compat_ptr_ioctl);
    assert(mi_disp_fops.llseek == no_llseek);
}
static void host_payload(unsigned int id, u32 type)
{
    host_start(id, true); assert(!host_open_file(host_parent, 0));
    assert(!host_open_file(host_parent, 1));
    assert(!host_sub(0, id, type, true) && !host_sub(1, id ^ 1, type, true));
    const u32 values[] = {0, 1, 4095, 0x80000000U, UINT32_MAX};
    for (unsigned int i = 0; i < ARRAY_SIZE(values); ++i) {
        assert(!mi_disp_feature_event_notify(&host_displays[id], type, values[i]));
        assert(host_poll(0) == (EPOLLIN | EPOLLRDNORM) && !host_poll(1));
        unsigned char out[17]; memset(out, 0xa5, sizeof(out));
        assert(host_read(0, out, 16) == 16 && out[16] == 0xa5);
        host_expect_packet(out, id, type, values[i]); host_empty(0); host_empty(1);
    }
    assert(host_client(0)->wait.wakes == ARRAY_SIZE(values));
    assert(!host_execute_calls);
}
static void host_subscriptions(void)
{
    host_start(0, true); assert(!host_open_file(host_parent, 0) && !host_open_file(host_parent, 1));
    assert(!host_sub(0, 0, 5, true) && !host_sub(0, 0, 5, true));
    assert(!host_sub(0, 1, 5, true) && !host_sub(1, 0, 5, true));
    assert(host_client(0)->subscriptions[0] == BIT(5) && host_client(0)->subscriptions[1] == BIT(5));
    assert(!mi_disp_feature_event_notify(&host_displays[0], 5, 11));
    assert(host_pending(host_client(0)) == 1 && host_pending(host_client(1)) == 1);
    assert(!host_sub(0, 0, 5, false) && !host_sub(0, 0, 5, false));
    assert(!host_client(0)->subscriptions[0] && host_client(0)->subscriptions[1] == BIT(5));
    assert(!mi_disp_feature_event_notify(&host_displays[0], 5, 12));
    assert(!mi_disp_feature_event_notify(&host_displays[1], 5, 21));
    assert(host_pending(host_client(0)) == 2 && host_pending(host_client(1)) == 2);
    unsigned char out[32]; assert(host_read(0, out, sizeof(out)) == 32);
    host_expect_packet(out, 0, 5, 11); host_expect_packet(out + 16, 1, 5, 21);
    assert(host_read(1, out, sizeof(out)) == 32);
    host_expect_packet(out, 0, 5, 11); host_expect_packet(out + 16, 0, 5, 12);
    host_empty(0); host_empty(1);
}
static void host_unsupported(u32 type)
{
    assert(type < MI_DISP_EVENT_MAX && !mi_disp_event_supported(type));
    host_start(0, true); assert(!host_open_file(host_parent, 0));
    assert(!host_sub(0, 0, 5, true));
    assert(host_sub(0, 0, type, true) == -EOPNOTSUPP);
    assert(host_sub(0, 1, type, false) == -EOPNOTSUPP);
    assert(mi_disp_feature_event_notify(&host_displays[0], type, 123) == -EOPNOTSUPP);
    assert(host_client(0)->subscriptions[0] == BIT(5) && !host_client(0)->subscriptions[1]);
    host_empty(0);
}
static void host_invalid_and_detach(void)
{
    assert(mi_disp_feature_event_notify(NULL, 5, 1) == -EINVAL);
    assert(mi_disp_feature_event_notify(&host_displays[0], MI_DISP_EVENT_MAX, 1) == -EINVAL);
    assert(mi_disp_feature_event_notify(&host_displays[0], UINT32_MAX, 1) == -EINVAL);
    assert(!mi_disp_feature_event_notify(&host_displays[0], 5, 1));
    assert(IS_ERR(mi_disp_feature_create(NULL, &host_displays[0], 0)));
    assert(PTR_ERR(mi_disp_feature_create(&host_class, NULL, 0)) == -EINVAL);
    assert(PTR_ERR(mi_disp_feature_create(&host_class, &host_displays[0], 2)) == -EINVAL);
    assert(!host_alloc_attempts);
    mi_disp_feature_detach(NULL, &host_displays[0]); mi_disp_feature_destroy(NULL);
    host_start(0, true); assert(!host_open_file(host_parent, 0));
    assert(!host_sub(0, 0, 5, true) && !host_sub(0, 1, 5, true));
    assert(host_sub(0, 0, MI_DISP_EVENT_MAX, true) == -EINVAL);
    assert(host_sub(0, 0, UINT32_MAX, false) == -EINVAL);
    assert(mi_disp_feature_attach(NULL, &host_displays[0], 0) == -EINVAL);
    assert(mi_disp_feature_attach(host_parent, NULL, 0) == -EINVAL);
    assert(mi_disp_feature_attach(host_parent, &host_displays[0], 2) == -EINVAL);
    assert(mi_disp_feature_attach(host_parent, &host_displays[1], 0) == -EBUSY);
    struct dsi_display foreign = {.panel = &host_panels[0]};
    assert(!mi_disp_feature_event_notify(&foreign, 5, 123));
    mi_disp_feature_detach(host_parent, &foreign); mi_disp_feature_detach(host_parent, NULL);
    assert(host_feature(host_parent)->display[0] == &host_displays[0]);
    unsigned int locks = host_feature(host_parent)->display_lock.locks;
    mi_disp_feature_detach(host_parent, &host_displays[0]);
    assert(host_feature(host_parent)->display_lock.locks == locks + 1);
    assert(!host_feature(host_parent)->display[0] && host_feature(host_parent)->display[1] == &host_displays[1]);
    struct disp_version version = {.base = {.disp_id = 0}};
    assert(host_ioctl(0, MI_DISP_IOCTL_VERSION, &version) == -ENODEV);
    assert(!mi_disp_feature_event_notify(&host_displays[0], 5, 124));
    assert(!mi_disp_feature_event_notify(&host_displays[1], 5, 125));
    unsigned char out[16]; assert(host_read(0, out, 16) == 16); host_expect_packet(out, 1, 5, 125);
    host_empty(0); assert(!host_execute_calls);
}
static void host_partial(unsigned int id, unsigned int first)
{
    assert(first > 0 && first < 16); host_start(id, false);
    assert(!host_open_file(host_parent, 0) && !host_sub(0, id, 5, true));
    assert(!mi_disp_feature_event_notify(&host_displays[id], 5, 0x12345678));
    unsigned char out[17]; memset(out, 0xa5, sizeof(out));
    assert(host_read(0, out, first) == (ssize_t)first);
    struct mi_disp_pending_event *event = list_first_entry(&host_client(0)->events, struct mi_disp_pending_event, link);
    assert(event->offset == first && host_client(0)->space == 4080 && host_pending(host_client(0)) == 1);
    assert(host_poll(0) == (EPOLLIN | EPOLLRDNORM));
    assert(host_read(0, out + first, 16 - first) == (ssize_t)(16 - first));
    host_expect_packet(out, id, 5, 0x12345678); assert(out[16] == 0xa5); host_empty(0);
}
static void host_copy_fault(unsigned int position, bool following)
{
    assert(position < 16); host_start(0, false);
    assert(!host_open_file(host_parent, 0) && !host_sub(0, 0, 5, true));
    assert(!mi_disp_feature_event_notify(&host_displays[0], 5, 111));
    if (following) assert(!mi_disp_feature_event_notify(&host_displays[0], 5, 222));
    unsigned char out[33]; memset(out, 0xa5, sizeof(out));
    host_copy_out_fail_call = host_copy_out_calls + 1 + following; host_copy_out_fault = position;
    assert(host_read(0, out, following ? 32 : 16) == (following ? 16 : -EFAULT));
    struct mi_disp_pending_event *event = list_first_entry(&host_client(0)->events, struct mi_disp_pending_event, link);
    assert(!event->offset && host_pending(host_client(0)) == 1 && host_client(0)->space == 4080);
    struct host_wire_event expected = host_packet(0, 5, following ? 222 : 111);
    if (following) host_expect_packet(out, 0, 5, 111);
    assert(!memcmp(out + (following ? 16 : 0), &expected, position));
    assert(out[(following ? 16 : 0) + position] == 0xa5 && out[32] == 0xa5);
    host_copy_out_fail_call = 0;
    assert(host_read(0, out, 16) == 16); host_expect_packet(out, 0, 5, following ? 222 : 111); host_empty(0);
}
static void host_copy_after_partial(unsigned int first)
{
    assert(first > 0 && first < 16); host_start(1, false);
    assert(!host_open_file(host_parent, 0) && !host_sub(0, 1, 5, true));
    for (unsigned int fault = 0; fault < 16 - first; ++fault) {
        assert(!mi_disp_feature_event_notify(&host_displays[1], 5, 0xabcdef01));
        unsigned char out[17]; memset(out, 0xa5, sizeof(out));
        assert(host_read(0, out, first) == (ssize_t)first);
        struct mi_disp_pending_event *event = list_first_entry(&host_client(0)->events, struct mi_disp_pending_event, link);
        host_copy_out_fail_call = host_copy_out_calls + 1; host_copy_out_fault = fault;
        assert(host_read(0, out + first, 16 - first) == -EFAULT);
        assert(event->offset == first && host_client(0)->space == 4080);
        host_copy_out_fail_call = 0;
        assert(host_read(0, out + first, 16 - first) == (ssize_t)(16 - first));
        host_expect_packet(out, 1, 5, 0xabcdef01); assert(out[16] == 0xa5); host_empty(0);
    }
}
static void host_fifo(void)
{
    host_start(0, true);
    for (unsigned int i = 0; i < 3; ++i) assert(!host_open_file(host_parent, i));
    const u32 types[] = {0, 1, 4, 5};
    for (unsigned int i = 0; i < 2; ++i)
        for (unsigned int id = 0; id < 2; ++id)
            for (unsigned int t = 0; t < ARRAY_SIZE(types); ++t) assert(!host_sub(i, id, types[t], true));
    struct host_wire_event expected[40];
    for (u32 i = 0; i < ARRAY_SIZE(expected); ++i) {
        expected[i] = host_packet(i & 1, types[i % 4], 0x10000 + i);
        assert(!mi_disp_feature_event_notify(&host_displays[i & 1], types[i % 4], 0x10000 + i));
    }
    host_empty(2); assert(host_pending(host_client(0)) == 40 && host_pending(host_client(1)) == 40);
    unsigned char out[sizeof(expected) + 1]; memset(out, 0xa5, sizeof(out));
    size_t offset = 0;
    while (offset < sizeof(expected)) {
        size_t chunk = 1 + (offset % 47); if (chunk > sizeof(expected) - offset) chunk = sizeof(expected) - offset;
        assert(host_read(0, out + offset, chunk) == (ssize_t)chunk); offset += chunk;
    }
    assert(!memcmp(out, expected, sizeof(expected)) && out[sizeof(expected)] == 0xa5); host_empty(0);
    memset(out, 0xa5, sizeof(out)); assert(host_read(1, out, sizeof(out)) == (ssize_t)sizeof(expected));
    assert(!memcmp(out, expected, sizeof(expected)) && out[sizeof(expected)] == 0xa5); host_empty(1);
}
static void host_bound(void)
{
    host_start(0, false); assert(!host_open_file(host_parent, 0) && !host_open_file(host_parent, 1));
    assert(!host_sub(0, 0, 5, true) && !host_sub(1, 0, 5, true));
    for (u32 i = 0; i < 256; ++i) assert(!mi_disp_feature_event_notify(&host_displays[0], 5, i));
    assert(host_live() == 515 && host_pending(host_client(0)) == 256 && host_pending(host_client(1)) == 256);
    assert(!host_client(0)->space && !host_client(1)->space);
    assert(mi_disp_feature_event_notify(&host_displays[0], 5, 256) == -ENOSPC);
    assert(host_poll(0) == (EPOLLIN | EPOLLRDNORM | EPOLLERR));
    unsigned char first[16]; assert(host_read(0, first, 15) == 15);
    assert(!host_client(0)->space && host_pending(host_client(0)) == 256);
    assert(mi_disp_feature_event_notify(&host_displays[0], 5, 257) == -ENOSPC);
    assert(host_read(0, first + 15, 1) == 1); host_expect_packet(first, 0, 5, 0);
    assert(host_client(0)->space == 16 && !host_client(1)->space);
    assert(mi_disp_feature_event_notify(&host_displays[0], 5, 999) == -ENOSPC);
    assert(!host_client(0)->space && host_pending(host_client(0)) == 256);
    unsigned char out[4096]; assert(host_read(0, out, sizeof(out)) == 4096);
    for (u32 i = 0; i < 255; ++i) host_expect_packet(out + 16 * i, 0, 5, i + 1);
    host_expect_packet(out + 4080, 0, 5, 999);
    assert(host_read(1, out, sizeof(out)) == 4096);
    for (u32 i = 0; i < 256; ++i) host_expect_packet(out + 16 * i, 0, 5, i);
    for (unsigned int index = 0; index < 2; ++index) {
        assert(host_client(index)->space == 4096 && host_poll(index) == EPOLLERR);
        assert(host_read(index, out, 1) == -EOVERFLOW); host_empty(index);
    }
}
static void host_enqueue_during_copy(void)
{
    assert(host_client(0)->read_lock.held && !host_client(0)->space);
    assert(host_pending(host_client(0)) == 256);
    assert(mi_disp_feature_event_notify(&host_displays[0], 5, 999) == -ENOSPC);
    assert(!host_client(0)->space);
}
static void host_copy_keeps_budget(void)
{
    host_start(0, false); assert(!host_open_file(host_parent, 0) && !host_open_file(host_parent, 1));
    assert(!host_sub(0, 0, 5, true) && !host_sub(1, 0, 1, true));
    for (u32 i = 0; i < 256; ++i) assert(!mi_disp_feature_event_notify(&host_displays[0], 5, i));
    host_copy_out_hook = host_enqueue_during_copy; unsigned char out[16];
    assert(host_read(0, out, 16) == 16); host_expect_packet(out, 0, 5, 0);
    assert(host_client(0)->space == 16 && host_pending(host_client(0)) == 255);
    assert(!mi_disp_feature_event_notify(&host_displays[0], 5, 1000));
    assert(!host_client(0)->space && host_poll(0) == (EPOLLIN | EPOLLRDNORM | EPOLLERR));
    host_empty(1); /* No budget or overflow is shared between clients/types. */
    host_close(0); assert(host_live() == 2);
}
static void host_event_allocation(unsigned int failed_client)
{
    assert(failed_client < 2); host_start(0, false);
    assert(!host_open_file(host_parent, 0) && !host_open_file(host_parent, 1));
    assert(!host_sub(0, 0, 5, true) && !host_sub(1, 0, 5, true));
    host_alloc_fail_at = host_alloc_attempts + 1 + failed_client;
    assert(mi_disp_feature_event_notify(&host_displays[0], 5, 123) == -ENOMEM);
    assert(host_pending(host_client(failed_client)) == 0 && host_client(failed_client)->space == 4096);
    assert(host_poll(failed_client) == EPOLLERR);
    unsigned char out[32]; assert(host_read(failed_client, out, sizeof(out)) == -EOVERFLOW); host_empty(failed_client);
    assert(host_read(failed_client ^ 1, out, 16) == 16); host_expect_packet(out, 0, 5, 123);
    host_alloc_fail_at = 0; assert(!mi_disp_feature_event_notify(&host_displays[0], 5, 124));
    for (unsigned int i = 0; i < 2; ++i) {
        assert(host_read(i, out, 16) == 16); host_expect_packet(out, 0, 5, 124); host_empty(i);
    }
    host_fail_all_allocations = true;
    assert(mi_disp_feature_event_notify(&host_displays[0], 5, 125) == -ENOMEM);
    host_fail_all_allocations = false;
    for (unsigned int i = 0; i < 2; ++i) {
        assert(host_poll(i) == EPOLLERR && host_client(i)->space == 4096);
        assert(host_read(i, out, 1) == -EOVERFLOW); host_empty(i);
    }
}

static void host_exposure_hook(struct cdev *cdev, struct device *dev)
{
    assert(cdev == &host_feature(dev)->cdev && cdev->registered && dev->registered);
    assert(mi_disp_active == host_feature(dev) && !mi_disp_active->dead);
    assert(mi_disp_active->display[host_exposure_id] == &host_displays[host_exposure_id]);
    assert(!host_open_file(dev, 0)); host_exposure_opens++;
    assert(!host_sub(0, host_exposure_id, 5, true));
    struct disp_version version = {.base = {.disp_id = host_exposure_id}, .version = UINT32_MAX};
    assert(!host_ioctl(0, MI_DISP_IOCTL_VERSION, &version) && version.version == 0x0100);
    assert(!mi_disp_feature_event_notify(&host_displays[host_exposure_id], 5, 0x100 + host_exposure_id));
    assert(host_poll(0) == (EPOLLIN | EPOLLRDNORM));
}
static void host_publication(unsigned int id)
{
    host_exposure_id = id; host_cdev_add_hook = host_exposure_hook;
    host_start(id, false); host_cdev_add_hook = NULL;
    assert(host_exposure_opens == 1 && host_parent->refs == 2 && host_device_gets == 1);
    assert(host_client(0)->feature == host_feature(host_parent));
    unsigned char out[16]; assert(host_read(0, out, 16) == 16);
    host_expect_packet(out, id, 5, 0x100 + id); host_empty(0);
    assert(!host_execute_calls);
}
static void host_create_failure(unsigned int stage)
{
    assert(stage >= 1 && stage <= 4);
    int error;
    if (stage == 1) { host_alloc_fail_at = 1; error = -ENOMEM; }
    else if (stage == 2) { host_region_error = -ENOSPC; error = -ENOSPC; }
    else if (stage == 3) { host_name_error = -EINVAL; error = -EINVAL; }
    else { host_cdev_add_error = -EIO; error = -EIO; }
    struct device *result = mi_disp_feature_create(&host_class, &host_displays[0], 0);
    assert(IS_ERR(result) && PTR_ERR(result) == error);
    assert(!host_live() && !mi_disp_active && !host_class.devices && !host_cdev_dels);
    assert(host_region_allocations == host_region_unregistrations);
    assert(host_device_releases == (stage >= 3));
    host_alloc_fail_at = 0; host_region_error = host_name_error = host_cdev_add_error = 0;
    host_start(1, false); assert(!host_open_file(host_parent, 0)); host_empty(0);
}
static void host_failed_add_open(unsigned int id)
{
    host_exposure_id = id; host_cdev_add_hook = host_exposure_hook; host_cdev_add_error = -EIO;
    struct device *result = mi_disp_feature_create(&host_class, &host_displays[id], id);
    assert(IS_ERR(result) && PTR_ERR(result) == -EIO && host_exposure_opens == 1);
    host_cdev_add_hook = NULL; host_cdev_add_error = 0;
    struct mi_disp_feature *old = host_client(0)->feature;
    assert(old->dead && !old->display[0] && !old->display[1] && !mi_disp_active);
    assert(!old->dev.registered && !old->cdev.registered && old->dev.refs == 1);
    assert(!host_region_live(old->dev.devt) && !host_class.devices && host_live() == 3);
    assert(host_client(0)->wait.wakes == 2 && !host_device_releases);
    assert(host_poll(0) == (EPOLLIN | EPOLLRDNORM | EPOLLHUP));
    struct disp_version version = {.base = {.disp_id = id}};
    assert(host_ioctl(0, MI_DISP_IOCTL_VERSION, &version) == -ENODEV);
    assert(mi_disp_feature_attach(&old->dev, &host_displays[id], id) == -ENODEV);
    assert(host_open_file(&old->dev, 3) == -ENODEV && old->dev.refs == 1);
    host_start(id, false); assert(!host_open_file(host_parent, 1) && !host_sub(1, id, 5, true));
    assert(host_client(1)->feature != old);
    assert(!mi_disp_feature_event_notify(&host_displays[id], 5, 999));
    assert(host_pending(host_client(0)) == 1 && host_pending(host_client(1)) == 1);
    unsigned char out[32]; assert(host_read(0, out, sizeof(out)) == 16);
    host_expect_packet(out, id, 5, 0x100 + id);
    assert(host_poll(0) == EPOLLHUP && host_read(0, out, sizeof(out)) == 0);
    unsigned int releases = host_device_releases;
    host_close(0); assert(host_device_releases == releases + 1);
    assert(host_read(1, out, 16) == 16); host_expect_packet(out, id, 5, 999); host_empty(1);
}
static void host_open_failures(unsigned int stage)
{
    assert(stage < 3); host_start(0, false); unsigned int gets = host_device_gets, puts = host_device_puts;
    if (stage == 0) host_alloc_fail_at = host_alloc_attempts + 1;
    else if (stage == 1) host_stream_error = -EIO;
    else {
        /* Existing client retains the old cdev storage for an acquired-open
         * reference arriving after stop. This is not actual inode observation. */
        assert(!host_open_file(host_parent, 1)); host_stop();
    }
    struct device *parent = stage == 2 ? &host_client(1)->feature->dev : host_parent;
    gets = host_device_gets; puts = host_device_puts;
    int expected = stage == 0 ? -ENOMEM : (stage == 1 ? -EIO : -ENODEV);
    assert(host_open_file(parent, 0) == expected && !host_files[0].private_data);
    assert(host_device_gets == gets + 1 && host_device_puts == puts + 1 && parent->refs == 1);
    assert(host_live() == (stage == 2 ? 2U : 1U));
    host_alloc_fail_at = 0; host_stream_error = 0;
    if (stage != 2) { assert(!host_open_file(host_parent, 0)); host_empty(0); }
}
static void host_busy_create(void)
{
    host_start(0, true); assert(!host_open_file(host_parent, 0) && !host_sub(0, 0, 5, true));
    struct mi_disp_feature *live = mi_disp_active;
    unsigned int adds = host_cdev_adds;
    struct device *duplicate = mi_disp_feature_create(&host_class, &host_displays[1], 1);
    assert(IS_ERR(duplicate) && PTR_ERR(duplicate) == -EBUSY && mi_disp_active == live);
    assert(host_cdev_adds == adds && host_live() == 2 && host_class.devices == 1);
    assert(!mi_disp_feature_event_notify(&host_displays[0], 5, 321));
    unsigned char out[16]; assert(host_read(0, out, 16) == 16); host_expect_packet(out, 0, 5, 321);
    host_empty(0);
}
static void host_destroy_drain_reprobe(unsigned int first)
{
    assert(first < 16); host_start(0, true);
    assert(!host_open_file(host_parent, 0) && !host_open_file(host_parent, 1));
    assert(!host_sub(0, 0, 5, true) && !host_sub(1, 1, 1, true));
    assert(!mi_disp_feature_event_notify(&host_displays[0], 5, 123));
    assert(!mi_disp_feature_event_notify(&host_displays[0], 5, 124));
    unsigned char out[33]; memset(out, 0xa5, sizeof(out));
    if (first) assert(host_read(0, out, first) == (ssize_t)first);
    struct mi_disp_feature *old = host_feature(host_parent); dev_t old_devt = host_parent->devt;
    unsigned int wakes = host_client(0)->wait.wakes, releases = host_device_releases;
    host_stop();
    assert(old->dead && !old->display[0] && !old->display[1] && old->dev.refs == 2);
    assert(!host_region_live(old_devt) && host_device_releases == releases);
    assert(host_client(0)->wait.wakes == wakes + 1 && host_client(1)->wait.wakes == 1);
    assert(host_poll(0) == (EPOLLIN | EPOLLRDNORM | EPOLLHUP) && host_poll(1) == EPOLLHUP);
    struct disp_fps_info fps = {.base = {.disp_id = 0}};
    assert(host_ioctl(0, MI_DISP_IOCTL_GET_FPS, &fps) == -ENODEV && !host_execute_calls);
    assert(!mi_disp_feature_event_notify(&host_displays[0], 5, 125));
    host_start(0, true); assert(host_parent->devt != old_devt && host_feature(host_parent) != old);
    assert(!host_open_file(host_parent, 2)); host_empty(2);
    assert(!mi_disp_feature_event_notify(&host_displays[0], 5, 126)); host_empty(2); /* no auto-subscription */
    assert(!host_sub(2, 0, 5, true) && !mi_disp_feature_event_notify(&host_displays[0], 5, 127));
    assert(host_pending(host_client(0)) == 2 && host_pending(host_client(2)) == 1);
    assert(host_read(0, out + first, sizeof(out) - first) == (ssize_t)(32 - first));
    host_expect_packet(out, 0, 5, 123); host_expect_packet(out + 16, 0, 5, 124); assert(out[32] == 0xa5);
    assert(host_poll(0) == EPOLLHUP && host_read(0, out, 32) == 0 && host_read(1, out, 32) == 0);
    host_close(0); assert(host_device_releases == releases && old->dev.refs == 1);
    host_close(1); assert(host_device_releases == releases + 1);
    assert(host_read(2, out, 16) == 16); host_expect_packet(out, 0, 5, 127); host_empty(2);
}
static void host_dead_overflow(void)
{
    host_start(1, false); assert(!host_open_file(host_parent, 0) && !host_sub(0, 1, 5, true));
    host_alloc_fail_at = host_alloc_attempts + 1;
    assert(mi_disp_feature_event_notify(&host_displays[1], 5, 123) == -ENOMEM);
    host_alloc_fail_at = 0; assert(!mi_disp_feature_event_notify(&host_displays[1], 5, 124));
    host_stop(); assert(host_poll(0) == (EPOLLIN | EPOLLRDNORM | EPOLLERR | EPOLLHUP));
    unsigned char out[32]; assert(host_read(0, out, sizeof(out)) == 16); host_expect_packet(out, 1, 5, 124);
    assert(host_poll(0) == (EPOLLERR | EPOLLHUP));
    assert(host_read(0, out, 1) == -EOVERFLOW && host_poll(0) == EPOLLHUP);
    assert(host_read(0, out, 1) == 0);
}
static void host_release_queued(void)
{
    host_start(0, true);
    assert(!host_open_file(host_parent, 0) && !host_open_file(host_parent, 1));
    assert(!host_sub(0, 0, 5, true) && !host_sub(1, 0, 5, true));
    for (u32 i = 0; i < 19; ++i) assert(!mi_disp_feature_event_notify(&host_displays[0], 5, i));
    unsigned char out[16]; assert(host_read(0, out, 7) == 7);
    unsigned int frees = host_frees; host_close(0);
    assert(host_frees == frees + 20 && host_parent->refs == 2 && host_pending(host_client(1)) == 19);
    assert(!mi_disp_feature_event_notify(&host_displays[0], 5, 19));
    assert(host_pending(host_client(1)) == 20);
    host_close(1); assert(host_parent->refs == 1 && host_live() == 1 && list_empty(&mi_disp_active->clients));
    unsigned int allocs = host_alloc_attempts;
    assert(!mi_disp_feature_event_notify(&host_displays[0], 5, 20) && host_alloc_attempts == allocs);
}
static void host_devnode(void)
{
    host_start(0, false); umode_t mode = 0600;
    char *name = mi_disp_feature_devnode(host_parent, &mode);
    assert(name && !strcmp(name, "mi_display/disp_feature") && mode == 0600); kfree(name);
    struct device sysfs = {.devt = 0};
    assert(!mi_disp_feature_devnode(&sysfs, &mode) && mode == 0600);
    host_alloc_fail_at = host_alloc_attempts + 1;
    assert(!mi_disp_feature_devnode(host_parent, &mode)); host_alloc_fail_at = 0;
}

static void host_wait_producer(void)
{
    assert(!host_client(0)->read_lock.held && !host_client(0)->feature->display_lock.held);
    assert(!mi_disp_feature_event_notify(&host_displays[0], 5, 333));
}
static void host_wait_stopper(void)
{ assert(!host_client(0)->read_lock.held); host_stop(); }
static void host_read_empty_and_wait(void)
{
    host_start(0, false); assert(!host_open_file(host_parent, 0));
    unsigned char out[17]; memset(out, 0xa5, sizeof(out));
    unsigned int locks = host_client(0)->read_lock.locks, copies = host_copy_out_calls;
    assert(!host_read(0, NULL, 0));
    assert(host_client(0)->read_lock.locks == locks && host_copy_out_calls == copies);
    host_empty(0); host_files[0].f_flags = 0;
    assert(host_read(0, out, 1) == -EINTR && host_wait_calls == 1 && out[0] == 0xa5);
    host_interrupt_at = host_interrupt_calls + 1; host_interrupt_error = -EINTR;
    assert(host_read(0, out, 1) == -EINTR && host_wait_calls == 1); host_interrupt_at = 0;
    assert(!host_sub(0, 0, 5, true));
    host_wait_hook = host_wait_producer;
    assert(host_read(0, out, 16) == 16); host_expect_packet(out, 0, 5, 333);
    assert(host_wait_calls == 2);
    host_wait_hook = host_wait_producer; host_interrupt_at = host_interrupt_calls + 2;
    assert(host_read(0, out, 16) == -EINTR && host_pending(host_client(0)) == 1);
    host_interrupt_at = 0; assert(host_read(0, out, 16) == 16); host_expect_packet(out, 0, 5, 333);
    host_wait_hook = host_wait_stopper; assert(host_read(0, out, 16) == 0 && host_poll(0) == EPOLLHUP);
    assert(host_wait_calls == 4);
}

static void host_ioctl_request(unsigned char *request, unsigned int cmd, unsigned int id)
{
    memset(request, 0, 64); struct disp_base base = {.flag = MI_DISP_FLAG_NONBLOCK, .disp_id = id};
    memcpy(request, &base, sizeof(base));
    for (size_t i = sizeof(base); i < _IOC_SIZE(cmd); ++i) request[i] = (unsigned char)(0x20 + i);
    if (cmd == MI_DISP_IOCTL_REGISTER_EVENT || cmd == MI_DISP_IOCTL_DEREGISTER_EVENT) {
        u32 type = 5; memcpy(request + 8, &type, 4);
    }
    memset(request + _IOC_SIZE(cmd), 0x5a, 64 - _IOC_SIZE(cmd));
}
static void host_ioctl_success(unsigned int nr, unsigned int id)
{
    assert(nr < 16 && nr != 12 && id < 2); host_start(0, true); assert(!host_open_file(host_parent, 0));
    unsigned int cmd = host_expected_commands[nr];
    unsigned char request[64], original[64]; host_ioctl_request(request, cmd, id); memcpy(original, request, 64);
    unsigned int in = host_copy_in_calls, out = host_copy_out_calls;
    assert(!host_ioctl(0, cmd, request));
    assert(host_copy_in_calls == in + 1 && host_copy_out_calls == out + !!(_IOC_DIR(cmd) & _IOC_READ));
    assert(!memcmp(request, original, sizeof(struct disp_base)));
    assert(!memcmp(request + _IOC_SIZE(cmd), original + _IOC_SIZE(cmd), 64 - _IOC_SIZE(cmd)));
    if (nr == 0) {
        u32 version; memcpy(&version, request + 8, 4); assert(version == 0x0100 && !host_execute_calls);
    } else if (nr == 7 || nr == 8) {
        assert(!host_execute_calls && !memcmp(request, original, sizeof(request)));
        assert(host_client(0)->subscriptions[id] == (nr == 7 ? BIT(5) : 0));
    } else {
        assert(host_execute_calls == 1 && host_execute_display == &host_displays[id] && host_execute_cmd == cmd);
        assert(!memcmp(host_execute_input, original, _IOC_SIZE(cmd)));
        if (_IOC_DIR(cmd) & _IOC_READ)
            for (size_t i = sizeof(struct disp_base); i < _IOC_SIZE(cmd); ++i)
                assert(request[i] == (unsigned char)(0x80 + i + id));
        else assert(!memcmp(request, original, sizeof(request)));
    }
    loff_t off = 0; assert(mi_disp_fops.llseek(&host_files[0], off, SEEK_SET) == -ESPIPE);
}
static void host_ioctl_malformed(unsigned int nr)
{
    assert(nr < 16 && nr != 12); host_start(0, true); assert(!host_open_file(host_parent, 0));
    unsigned int cmd = host_expected_commands[nr]; unsigned char req[64]; host_ioctl_request(req, cmd, 0);
    unsigned int invalid[] = {
        _IOC(_IOC_DIR(cmd) ^ _IOC_WRITE, _IOC_TYPE(cmd), nr, _IOC_SIZE(cmd)),
        _IOC(_IOC_DIR(cmd), 'X', nr, _IOC_SIZE(cmd)),
        _IOC(_IOC_DIR(cmd), 'D', nr, _IOC_SIZE(cmd) - 1),
        _IOC(_IOC_DIR(cmd), 'D', nr, _IOC_SIZE(cmd) + 1),
        _IOC(_IOC_DIR(cmd), 'D', nr, 0),
        _IOC(_IOC_DIR(cmd), 'D', nr, 0x3fff),
        _IOC(_IOC_DIR(cmd), 'D', 16, _IOC_SIZE(cmd)),
        _IOC(_IOC_DIR(cmd), 'D', 255, _IOC_SIZE(cmd)),
        _IO('D', 12), 0, UINT32_MAX,
    };
    unsigned int copies = host_copy_in_calls, locks = host_feature(host_parent)->display_lock.locks;
    for (unsigned int i = 0; i < ARRAY_SIZE(invalid); ++i) {
        assert(invalid[i] != cmd && host_ioctl(0, invalid[i], req) == -ENOTTY);
        assert(host_ioctl(0, invalid[i], NULL) == -ENOTTY);
    }
    assert(host_copy_in_calls == copies && !host_copy_out_calls && !host_execute_calls);
    assert(host_feature(host_parent)->display_lock.locks == locks);
}
static void host_ioctl_invalid_selector(unsigned int nr)
{
    assert(nr < 16 && nr != 12); host_start(0, true); assert(!host_open_file(host_parent, 0));
    unsigned int cmd = host_expected_commands[nr]; unsigned char request[64];
    const u32 invalid[] = {2, 3, UINT32_MAX};
    unsigned int locks = host_feature(host_parent)->display_lock.locks;
    for (unsigned int i = 0; i < ARRAY_SIZE(invalid); ++i) {
        host_ioctl_request(request, cmd, 0); memcpy(request, &invalid[i], 4);
        assert(host_ioctl(0, cmd, request) == -EINVAL);
        host_ioctl_request(request, cmd, 0); memcpy(request + 4, &invalid[i], 4);
        assert(host_ioctl(0, cmd, request) == -EINVAL);
    }
    assert(!host_execute_calls && !host_copy_out_calls && host_feature(host_parent)->display_lock.locks == locks);
    mi_disp_feature_detach(host_parent, &host_displays[1]);
    host_ioctl_request(request, cmd, 1); assert(host_ioctl(0, cmd, request) == -ENODEV);
    host_ioctl_request(request, cmd, 0); host_interrupt_at = host_interrupt_calls + 1; host_interrupt_error = -EINTR;
    assert(host_ioctl(0, cmd, request) == -EINTR && !host_execute_calls); host_interrupt_at = 0;
}
static void host_ioctl_copy_in(unsigned int nr)
{
    assert(nr < 16 && nr != 12); host_start(0, true); assert(!host_open_file(host_parent, 0));
    unsigned int cmd = host_expected_commands[nr];
    unsigned char req[64], original[64]; host_ioctl_request(req, cmd, 1); memcpy(original, req, 64);
    unsigned int locks = host_feature(host_parent)->display_lock.locks;
    for (size_t i = 0; i < _IOC_SIZE(cmd); ++i) {
        host_copy_in_fail_call = host_copy_in_calls + 1; host_copy_in_fault = i;
        assert(host_ioctl(0, cmd, req) == -EFAULT && !memcmp(req, original, sizeof(req)));
        assert(!host_execute_calls && !host_copy_out_calls && host_feature(host_parent)->display_lock.locks == locks);
        assert(!host_client(0)->subscriptions[0] && !host_client(0)->subscriptions[1]);
    }
    host_copy_in_fail_call = 0;
    assert(host_ioctl(0, cmd, NULL) == -EFAULT && !host_execute_calls);
    assert(!host_ioctl(0, cmd, req));
}
static void host_ioctl_copy_out(unsigned int nr)
{
    assert(nr < 16 && nr != 12); unsigned int cmd = host_expected_commands[nr]; assert(_IOC_DIR(cmd) & _IOC_READ);
    host_start(0, true); assert(!host_open_file(host_parent, 0));
    unsigned char req[64], expected[64]; host_ioctl_request(req, cmd, 1); memcpy(expected, req, 64);
    assert(!host_ioctl(0, cmd, expected));
    for (size_t i = 0; i < _IOC_SIZE(cmd); ++i) {
        host_ioctl_request(req, cmd, 1); unsigned char original[64]; memcpy(original, req, 64);
        host_copy_out_fail_call = host_copy_out_calls + 1; host_copy_out_fault = i;
        unsigned int executes = host_execute_calls;
        assert(host_ioctl(0, cmd, req) == -EFAULT);
        assert(!memcmp(req, expected, i) && !memcmp(req + i, original + i, 64 - i));
        assert(host_execute_calls == executes + (nr != 0));
        assert(!host_feature(host_parent)->display_lock.held);
    }
    host_copy_out_fail_call = 0; host_ioctl_request(req, cmd, 1); assert(!host_ioctl(0, cmd, req));
    assert(!memcmp(req, expected, sizeof(req)));
}
static void host_ioctl_executor_error(unsigned int nr)
{
    assert(nr < 16 && nr != 0 && nr != 7 && nr != 8 && nr != 12);
    host_start(0, true); assert(!host_open_file(host_parent, 0));
    unsigned int cmd = host_expected_commands[nr]; unsigned char req[64], original[64];
    const int errors[] = {-EIO, -ETIMEDOUT, -EOPNOTSUPP, -EINVAL, -ENODEV, -ENOMEM};
    for (unsigned int i = 0; i < ARRAY_SIZE(errors); ++i) {
        host_ioctl_request(req, cmd, i & 1); memcpy(original, req, 64); host_execute_error = errors[i];
        unsigned int copies = host_copy_out_calls, calls = host_execute_calls;
        assert(host_ioctl(0, cmd, req) == errors[i]);
        assert(host_execute_calls == calls + 1 && host_execute_display == &host_displays[i & 1]);
        assert(host_copy_out_calls == copies && !memcmp(req, original, 64));
    }
    host_execute_error = 0; host_ioctl_request(req, cmd, 1); assert(!host_ioctl(0, cmd, req));
}
static void host_ioctl_lock_and_detach(void)
{
    host_start(0, true); assert(!host_open_file(host_parent, 0));
    unsigned int locks = host_feature(host_parent)->display_lock.locks;
    unsigned char req[64]; host_ioctl_request(req, MI_DISP_IOCTL_GET_BRIGHTNESS, 0);
    assert(!host_ioctl(0, MI_DISP_IOCTL_GET_BRIGHTNESS, req));
    assert(host_feature(host_parent)->display_lock.locks == locks + 1);
    mi_disp_feature_detach(host_parent, &host_displays[0]);
    assert(host_feature(host_parent)->display_lock.locks == locks + 2);
    unsigned int calls = host_execute_calls; host_ioctl_request(req, MI_DISP_IOCTL_GET_BRIGHTNESS, 0);
    assert(host_ioctl(0, MI_DISP_IOCTL_GET_BRIGHTNESS, req) == -ENODEV && host_execute_calls == calls);
    host_ioctl_request(req, MI_DISP_IOCTL_GET_BRIGHTNESS, 1);
    assert(!host_ioctl(0, MI_DISP_IOCTL_GET_BRIGHTNESS, req) && host_execute_display == &host_displays[1]);
}
static void host_compat(void)
{
    host_start(0, true); assert(!host_open_file(host_parent, 0));
    struct disp_version version = {.base = {.flag = 1, .disp_id = 1}};
    assert(!mi_disp_fops.compat_ioctl(&host_files[0], MI_DISP_IOCTL_VERSION, (unsigned long)(uintptr_t)&version));
    assert(version.version == 0x0100 && version.base.disp_id == 1 && !host_execute_calls);
    assert(mi_disp_fops.compat_ioctl(&host_files[0], _IO('D', 12), (unsigned long)(uintptr_t)&version) == -ENOTTY);
}
static void host_producer_under_panel_lock(void)
{
    host_start(0, false); assert(!host_open_file(host_parent, 0) && !host_sub(0, 0, 1, true));
    unsigned int display_locks = host_feature(host_parent)->display_lock.locks;
    mutex_lock(&host_panels[0].panel_lock);
    assert(!mi_disp_feature_event_notify(&host_displays[0], 1, 2345));
    mutex_unlock(&host_panels[0].panel_lock);
    assert(host_feature(host_parent)->display_lock.locks == display_locks);
    unsigned char out[16]; assert(host_read(0, out, 16) == 16); host_expect_packet(out, 0, 1, 2345);
}

static void host_clone_effective(unsigned int id, bool android)
{
    host_start(id, false); assert(!host_open_file(host_parent, 0) && !host_sub(0, id, 5, true));
    struct dsi_display_clone *clone = &host_displays[id].mi.clone;
    clone->thermal_dimming = android; clone->thermal_max = 1234; clone->max = 3000;
    assert(!dsi_display_clone_set_brightness(&host_displays[id], 9000));
    assert(clone->requested == 9000 && clone->brightness == (android ? 3000U : 1234U));
    unsigned char out[32]; assert(host_read(0, out, 16) == 16);
    host_expect_packet(out, id, 5, android ? 3000 : 1234);
    assert(brightness_clone_store(&host_sysfs[id], NULL, "9000\n", 5) == 5);
    assert(host_sysfs[id].clone_notifications == 1 && host_read(0, out, 16) == 16);
    host_expect_packet(out, id, 5, android ? 3000 : 1234);
    assert(brightness_clone_store(&host_sysfs[id], NULL, "invalid", 7) == -EINVAL);
    assert(host_sysfs[id].clone_notifications == 1); host_empty(0);
    clone->initialized = false;
    assert(brightness_clone_store(&host_sysfs[id], NULL, "1", 1) == -EOPNOTSUPP);
    assert(host_sysfs[id].clone_notifications == 2 && !host_pending(host_client(0)));
    clone->initialized = true; assert(!host_execute_calls);
}
static void host_clone_overflow(unsigned int id, bool sysfs)
{
    host_start(id, false); assert(!host_open_file(host_parent, 0) && !host_sub(0, id, 5, true));
    for (u32 i = 0; i < 256; ++i) assert(!dsi_display_clone_set_brightness(&host_displays[id], i));
    if (sysfs) assert(brightness_clone_store(&host_sysfs[id], NULL, "9000", 4) == -ENOSPC);
    else assert(dsi_display_clone_set_brightness(&host_displays[id], 9000) == -ENOSPC);
    assert(host_displays[id].mi.clone.requested == 9000 && host_displays[id].mi.clone.brightness == 4095);
    assert(host_sysfs[id].clone_notifications == sysfs && host_poll(0) == (EPOLLIN | EPOLLRDNORM | EPOLLERR));
    unsigned char out[4096]; assert(host_read(0, out, sizeof(out)) == 4096);
    for (u32 i = 0; i < 256; ++i) host_expect_packet(out + 16 * i, id, 5, i);
    assert(host_read(0, out, 1) == -EOVERFLOW); host_empty(0);
    assert(!dsi_display_clone_set_brightness(&host_displays[id], 4095));
    assert(host_read(0, out, 16) == 16); host_expect_packet(out, id, 5, 4095);
    assert(!host_execute_calls);
}
static void host_clone_allocation(unsigned int id, bool sysfs)
{
    host_start(id, false); assert(!host_open_file(host_parent, 0) && !host_sub(0, id, 5, true));
    host_alloc_fail_at = host_alloc_attempts + 1;
    if (sysfs) assert(brightness_clone_store(&host_sysfs[id], NULL, "1234", 4) == -ENOMEM);
    else assert(dsi_display_clone_set_brightness(&host_displays[id], 1234) == -ENOMEM);
    assert(host_displays[id].mi.clone.requested == 1234 && host_displays[id].mi.clone.brightness == 1234);
    assert(host_sysfs[id].clone_notifications == sysfs && host_poll(0) == EPOLLERR);
    unsigned char out[16]; assert(host_read(0, out, 16) == -EOVERFLOW); host_empty(0);
    host_alloc_fail_at = 0; assert(!dsi_display_clone_set_brightness(&host_displays[id], 1234));
    assert(host_read(0, out, 16) == 16); host_expect_packet(out, id, 5, 1234);
}
int main(int argc, char **argv)
{
    assert(argc == 2); host_reset(); const char *test = argv[1]; unsigned int a, b;
    if (!strcmp(test, "wire-table-layout")) host_wire_table();
    else if (sscanf(test, "payload-%u-%u", &a, &b) == 2) host_payload(a, b);
    else if (!strcmp(test, "subscriptions-and-unsubscribe")) host_subscriptions();
    else if (sscanf(test, "unsupported-%u", &a) == 1) host_unsupported(a);
    else if (!strcmp(test, "invalid-and-detach")) host_invalid_and_detach();
    else if (sscanf(test, "partial-%u-%u", &a, &b) == 2) host_partial(a, b);
    else if (sscanf(test, "copy-fault-%u-%u", &a, &b) == 2) host_copy_fault(a, b);
    else if (sscanf(test, "copy-after-partial-%u", &a) == 1) host_copy_after_partial(a);
    else if (!strcmp(test, "fifo-multiple-clients-displays-types")) host_fifo();
    else if (!strcmp(test, "bound-256-full-event-reservation")) host_bound();
    else if (!strcmp(test, "copy-does-not-return-budget")) host_copy_keeps_budget();
    else if (sscanf(test, "event-allocation-%u", &a) == 1) host_event_allocation(a);
    else if (sscanf(test, "publication-open-%u", &a) == 1) host_publication(a);
    else if (sscanf(test, "create-failure-%u", &a) == 1) host_create_failure(a);
    else if (sscanf(test, "failed-add-open-%u", &a) == 1) host_failed_add_open(a);
    else if (sscanf(test, "open-failure-%u", &a) == 1) host_open_failures(a);
    else if (!strcmp(test, "busy-create-preserves-owner")) host_busy_create();
    else if (sscanf(test, "destroy-drain-reprobe-%u", &a) == 1) host_destroy_drain_reprobe(a);
    else if (!strcmp(test, "dead-overflow-drain-eof")) host_dead_overflow();
    else if (!strcmp(test, "release-all-queued-events")) host_release_queued();
    else if (!strcmp(test, "devnode-without-mode-fabrication")) host_devnode();
    else if (!strcmp(test, "empty-read-and-wait-hooks")) host_read_empty_and_wait();
    else if (sscanf(test, "ioctl-success-%u-%u", &a, &b) == 2) host_ioctl_success(a, b);
    else if (sscanf(test, "ioctl-malformed-%u", &a) == 1) host_ioctl_malformed(a);
    else if (sscanf(test, "ioctl-selector-%u", &a) == 1) host_ioctl_invalid_selector(a);
    else if (sscanf(test, "ioctl-copy-in-%u", &a) == 1) host_ioctl_copy_in(a);
    else if (sscanf(test, "ioctl-copy-out-%u", &a) == 1) host_ioctl_copy_out(a);
    else if (sscanf(test, "ioctl-executor-error-%u", &a) == 1) host_ioctl_executor_error(a);
    else if (!strcmp(test, "ioctl-lock-and-detach")) host_ioctl_lock_and_detach();
    else if (!strcmp(test, "compat-same-wire")) host_compat();
    else if (!strcmp(test, "producer-under-panel-lock")) host_producer_under_panel_lock();
    else if (sscanf(test, "clone-effective-%u-%u", &a, &b) == 2) host_clone_effective(a, b);
    else if (sscanf(test, "clone-overflow-%u-%u", &a, &b) == 2) host_clone_overflow(a, b);
    else if (sscanf(test, "clone-allocation-%u-%u", &a, &b) == 2) host_clone_allocation(a, b);
    else assert(!"unknown case");
    host_finish(); puts("ok"); return 0;
}
"""
