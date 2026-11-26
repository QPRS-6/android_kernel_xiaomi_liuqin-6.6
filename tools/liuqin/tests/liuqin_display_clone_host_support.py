# SPDX-License-Identifier: GPL-2.0-only
"""Faultable RAM dependency fixtures, not a clone implementation or device.

The new clone C is compiled whole, and the kernel's kstrtoull implementation
is extracted without changing its algorithm. Connector init/unwind and cooling
callbacks are production C; their driver-core, DRM and thermal dependencies
below only model bounded ownership. The MI parent is an ownership/call proxy;
the actual event-device C is tested separately in test_liuqin_mi_display.py.
Neither fixture establishes driver-core concurrency or a running kernel ABI.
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
#include <sys/types.h>
#include <sys/ioctl.h>
typedef uint8_t u8;
typedef uint16_t u16;
typedef uint32_t u32;
typedef uint64_t u64;
typedef uint32_t __u32;
typedef uint64_t __u64;
typedef uint8_t __u8;
typedef int32_t __s32;
#define __aligned_u64 __u64 __attribute__((aligned(8)))
typedef unsigned int umode_t;
static int isxdigit(int c)
{ return ('0' <= c && c <= '9') || ('a' <= c && c <= 'f') || ('A' <= c && c <= 'F'); }
#define GFP_KERNEL 0
#define noinline
#define unlikely(x) (x)
#define ARRAY_SIZE(a) (sizeof(a) / sizeof((a)[0]))
#define container_of(p, t, m) ((t *)((char *)(p) - offsetof(t, m)))
#define min(a, b) ({ __typeof__(a) _a = (a); __typeof__(b) _b = (b); _a < _b ? _a : _b; })
#define min_t(t, a, b) ({ t _a = (a), _b = (b); _a < _b ? _a : _b; })
#define mult_frac(x, n, d) (((x) / (d)) * (n) + (((x) % (d)) * (n)) / (d))
#define div_u64(n, d) ((u64)(n) / (d))
#define ERR_PTR(n) ((void *)(intptr_t)(n))
#define PTR_ERR(p) ((long)(intptr_t)(p))
#define IS_ERR(p) ((uintptr_t)(p) >= (uintptr_t)-4095)
#define IS_ERR_OR_NULL(p) (!(p) || IS_ERR(p))
#define DSI_ERR(...) ((void)0)
#define SDE_ERROR(...) ((void)0)
#define SDE_INFO(...) ((void)0)
#define SDE_DEBUG(...) ((void)0)
#define SDE_DEBUG_CONN(...) ((void)0)
#define SDE_ERROR_CONN(...) ((void)0)
#define SDE_EVT32(...) ((void)0)
#define DRM_MODE_CONNECTOR_DSI 16
#define DRM_MODE_CONNECTOR_VIRTUAL 15
#define DRM_MODE_DPMS_ON 0
#define SDE_MODE_DPMS_ON 0
#define SDE_MODE_DPMS_OFF 5
#define SDE_MODE_DPMS_LP2 2
#define FB_BLANK_UNBLANK 0
#define BL_CORE_FBBLANK 1
#define BL_CORE_SUSPENDED 2
#define BACKLIGHT_RAW 1
#define MSM_DISPLAY_CAP_VID_MODE 1
#define SDE_CONN_EVENT_VID_FIFO_OVERFLOW 1
#define SDE_CONN_EVENT_PANEL_ID 2
#define VBIF_NRT 1
#define SDE_IOMMU_DOMAIN_UNSECURE 0
#define SDE_IOMMU_DOMAIN_SECURE 1
#define MSM_SMMU_DOMAIN_NRT_UNSECURE 0
#define MSM_SMMU_DOMAIN_NRT_SECURE 1
#define MSM_SMMU_DOMAIN_UNSECURE 0
#define MSM_SMMU_DOMAIN_SECURE 1
#define SDE_CONNECTOR_NAME_SIZE 32
#define CONNECTOR_PROP_COUNT 3
#define CONNECTOR_PROP_BLOBCOUNT 2
#define BL_NODE_NAME_SIZE 32
struct mutex { bool held; unsigned int locks, unlocks; };
#define DEFINE_MUTEX(n) struct mutex n
static void mutex_init(struct mutex *m) { assert(m && !m->held); memset(m, 0, sizeof(*m)); }
static void mutex_lock(struct mutex *m) { assert(m && !m->held); m->held = true; m->locks++; }
static void mutex_unlock(struct mutex *m) { assert(m && m->held); m->held = false; m->unlocks++; }
static void mutex_destroy(struct mutex *m) { assert(m && !m->held && m->locks == m->unlocks); }
struct kthread_work { unsigned int unused; };
struct kthread_worker { void *task; };
struct work_struct { unsigned int unused; };
struct delayed_work { struct work_struct work; };
struct pwm_device;
struct led_trigger;
struct backlight_device;
struct drm_connector;
"""

C_TYPES = r"""
struct device_node {
    u64 id;
    int id_error, max_error, normal_error;
    u32 max, normal;
    bool thermal, cooling;
};
struct dsi_parser_utils {
    struct device_node *data;
    int (*read_u64)(const struct device_node *, const char *, u64 *);
    int (*read_u32)(const struct device_node *, const char *, u32 *);
    bool (*read_bool)(const struct device_node *, const char *);
};
struct attribute { const char *name; umode_t mode; };
struct device;
struct device_attribute {
    struct attribute attr;
    ssize_t (*show)(struct device *, struct device_attribute *, char *);
    ssize_t (*store)(struct device *, struct device_attribute *, const char *, size_t);
};
struct attribute_group { struct attribute **attrs; };
struct class {
    const char *name;
    unsigned int devices;
    char *(*devnode)(const struct device *, umode_t *);
};
struct kobject { struct device *owner; };
struct device {
    struct kobject kobj;
    struct class *class;
    struct device *parent;
    void *data;
    const struct attribute_group **groups;
    struct device_node *of_node;
    dev_t devt;
    bool registered, attrs_live;
    unsigned int clone_events, cooling_events;
    struct dsi_display *mi_displays[MI_DISP_MAX];
    char name[32];
};
#define DEVICE_ATTR_RW(n) struct device_attribute dev_attr_##n = {{#n, 0644}, n##_show, n##_store}
#define DEVICE_ATTR_RO(n) struct device_attribute dev_attr_##n = {{#n, 0444}, n##_show, NULL}
static void *dev_get_drvdata(const struct device *dev) { assert(dev); return dev->data; }
struct platform_device { struct device dev; };
struct dsi_panel {
    const char *name, *type;
    struct dsi_parser_utils utils;
    struct dsi_backlight_config bl_config;
    struct { bool lhbm; } mi;
    struct mutex panel_lock;
    struct { bool esd_aod_enabled; } esd_config;
};
struct dsi_display {
    struct dsi_panel *panel;
    struct dsi_display_mi mi;
    struct platform_device *pdev;
    const char *display_type;
};
struct drm_panel { unsigned int unused; };
struct drm_mode_object { u32 id; };
struct msm_property_info { bool live; };
struct msm_property_state { unsigned int unused; };
struct sde_connector_state { struct msm_property_state property_state; };
struct drm_connector {
    struct drm_mode_object base;
    struct drm_device *dev;
    const void *helper_private;
    int polled, interlace_allowed, doublescan_allowed;
};
struct drm_encoder { struct drm_mode_object base; };
struct drm_event { u32 type, length; };
struct sde_mdss_cfg { bool has_demura; };
struct sde_kms {
    bool owns_hw, held, trusted;
    void *vbif[2], *aspace[2];
    struct sde_mdss_cfg *catalog;
};
struct msm_drm_private { struct sde_kms *kms; void *conn_property[3]; };
struct drm_device { struct msm_drm_private *dev_private; struct device *dev; };
struct msm_display_info { u32 capabilities; int display_type; };
struct notifier_block { int (*notifier_call)(struct notifier_block *, unsigned long, void *); };
struct thermal_cooling_device;
struct thermal_cooling_device_ops {
    int (*get_max_state)(struct thermal_cooling_device *, unsigned long *);
    int (*get_cur_state)(struct thermal_cooling_device *, unsigned long *);
    int (*set_cur_state)(struct thermal_cooling_device *, unsigned long);
};
struct thermal_cooling_device {
    struct device device;
    void *devdata;
    const struct thermal_cooling_device_ops *ops;
};
struct sde_cdev { struct thermal_cooling_device *cdev; struct backlight_device *bd; };
struct backlight_properties { int type, power, max_brightness, brightness; unsigned int state; };
struct backlight_ops {
    int (*update_status)(struct backlight_device *);
    int (*get_brightness)(struct backlight_device *);
};
struct backlight_device {
    struct device dev;
    struct backlight_properties props;
    const struct backlight_ops *ops;
    void *data;
};
struct sde_connector_ops {
    int (*set_backlight)(struct drm_connector *, void *, u32);
    int (*post_init)(struct drm_connector *, void *);
    void (*pre_destroy)(struct drm_connector *, void *);
    void *atomic_best_encoder, *atomic_check;
};
struct sde_connector {
    struct drm_connector base;
    struct drm_panel *panel;
    int connector_type, dpms_mode, lp_mode, last_panel_power_mode, max_esd_check_power_mode;
    struct drm_encoder *encoder;
    void *display;
    struct sde_connector_ops ops;
    struct mutex lock;
    unsigned int event_lock;
    void *aspace[2], *retire_fence;
    char name[32];
    struct msm_property_info property_info;
    unsigned int property_data[3];
    void *blob_caps, *blob_hdr, *blob_dither, *blob_mode_info, *blob_ext_hdr;
    struct delayed_work status_work;
    struct backlight_device *bl_device;
    struct sde_cdev *cdev;
    struct notifier_block n;
    HOST_CONNECTOR_FIELDS
};
#define to_sde_connector(p) container_of((p), struct sde_connector, base)
#define to_sde_kms(p) (p)
static void *bl_get_data(struct backlight_device *bd) { assert(bd); return bd->data; }
static const unsigned int sde_connector_ops, sde_connector_helper_ops_v2, sde_connector_helper_ops;
"""

C_CORE = r"""
enum host_kind { HOST_CLASS, HOST_DEVICE, HOST_CONN, HOST_FENCE, HOST_BL, HOST_COOL };
struct host_allocation { void *ptr; enum host_kind kind; bool live; };
static struct host_allocation host_allocs[128];
static unsigned int host_alloc_count, host_fail_alloc, host_class_creates, host_device_creates;
static int host_class_error, host_parent_error, host_child_error, host_group_error;
static bool host_foreign_class, host_drain_store, host_add_store;
static unsigned int host_drain_callbacks, host_add_callbacks, host_dimming_events;
static unsigned int host_bus_writes, host_bl_updates, host_hw_calls, host_mi_groups, host_mi_removes;
static int host_hw_error, host_bl_registration_error, host_connector_error, host_encoder_error;
static int host_post_error, host_properties_error, host_property_status_error;
static unsigned int host_pre_destroy_calls, host_work_drains, host_property_destroy, host_connector_cleanups;
static unsigned int host_hbm_creates, host_hbm_destroys, host_group_fail_at;
static unsigned int host_feature_creates, host_feature_destroys, host_feature_attaches, host_feature_detaches;
static unsigned int host_feature_events;
static u32 host_feature_type, host_feature_value;
static struct dsi_display *host_feature_display;
static int host_feature_event_error, host_feature_attach_error;
static u32 host_hw_level;
static char host_order[256];
static unsigned int host_order_count;
static void (*host_device_drain_callback)(struct device *dev);
static void (*host_device_add_callback)(struct device *dev);
static void host_event(char c) { assert(host_order_count < sizeof(host_order) - 1); host_order[host_order_count++] = c; }
static void *host_alloc(size_t bytes, enum host_kind kind)
{
    assert(host_alloc_count < ARRAY_SIZE(host_allocs) - 1);
    unsigned int i = ++host_alloc_count;
    if (i == host_fail_alloc) return NULL;
    void *p = calloc(1, bytes); assert(p);
    host_allocs[i] = (struct host_allocation){p, kind, true}; return p;
}
static void host_free(void *ptr)
{
    if (!ptr) return;
    for (unsigned int i = 1; i <= host_alloc_count; ++i)
        if (host_allocs[i].ptr == ptr && host_allocs[i].live) {
            host_allocs[i].live = false; free(ptr); return;
        }
    assert(!"unowned or duplicate release");
}
static unsigned int host_live(void)
{
    unsigned int live = 0;
    for (unsigned int i = 1; i <= host_alloc_count; ++i) live += host_allocs[i].live;
    return live;
}
static void *kzalloc(size_t bytes, int flags) { assert(flags == GFP_KERNEL); return host_alloc(bytes, HOST_CONN); }
#define kfree host_free
static struct class *class_create(const char *name)
{
    assert(!strcmp(name, "mi_display")); host_class_creates++;
    if (host_class_error) return ERR_PTR(host_class_error);
    if (host_foreign_class) return ERR_PTR(-EEXIST);
    struct class *cls = host_alloc(sizeof(*cls), HOST_CLASS);
    if (!cls) return ERR_PTR(-ENOMEM);
    cls->name = name; host_event('C'); return cls;
}
static void class_destroy(const struct class *cls)
{ assert(cls && !cls->devices); host_event('c'); host_free((void *)cls); }
static struct device *host_create_device(struct class *cls, struct device *parent, dev_t devt,
        void *data, const struct attribute_group **groups, const char *format, va_list args)
{
    assert(cls && !IS_ERR(cls) && (parent ? !devt : devt != 0)); host_device_creates++;
    struct device *dev = host_alloc(sizeof(*dev), HOST_DEVICE);
    if (!dev) return ERR_PTR(-ENOMEM);
    dev->class = cls; dev->parent = parent; dev->devt = devt; dev->data = data;
    dev->kobj.owner = dev; dev->groups = groups;
    vsnprintf(dev->name, sizeof(dev->name), format, args);
    int error = parent ? host_child_error : host_parent_error;
    if (groups && host_group_error) error = host_group_error;
    if (error) { host_free(dev); return ERR_PTR(error); }
    if (parent) {
        assert(parent->registered && !strcmp(parent->name, "disp_feature"));
        assert(!strncmp(dev->name, "disp-DSI-", 9) && data && groups);
        assert(groups[0] && !groups[1] && groups[0]->attrs[0] && groups[0]->attrs[1] && !groups[0]->attrs[2]);
    } else assert(!strcmp(dev->name, "disp_feature") && !data && !groups);
    dev->registered = dev->attrs_live = true; cls->devices++;
    host_event(parent ? 'S' : 'P');
    if (parent && host_add_store && host_device_add_callback) host_device_add_callback(dev);
    return dev;
}
static struct device *device_create(struct class *cls, struct device *parent, dev_t devt, void *data,
                                    const char *format, ...)
{
    va_list args; va_start(args, format);
    struct device *dev = host_create_device(cls, parent, devt, data, NULL, format, args);
    va_end(args); return dev;
}
static struct device *device_create_with_groups(struct class *cls, struct device *parent, dev_t devt,
        void *data, const struct attribute_group **groups, const char *format, ...)
{
    va_list args; va_start(args, format);
    struct device *dev = host_create_device(cls, parent, devt, data, groups, format, args);
    va_end(args); return dev;
}
static void device_unregister(struct device *dev)
{
    assert(dev && dev->registered && dev->class && dev->class->devices);
    if (dev->groups && host_drain_store && host_device_drain_callback) host_device_drain_callback(dev);
    dev->attrs_live = dev->registered = false; dev->class->devices--;
    host_event(dev->parent ? 's' : 'p'); host_free(dev);
}
/* This dependency proxy keeps the pre-existing class/parent/child allocation
 * accounting comparable. It does not implement queues, cdevs or file IO.
 * test_liuqin_mi_display compiles the whole real mi_disp_feature.c instead.
 */
char *mi_disp_feature_devnode(const struct device *dev, umode_t *mode)
{ assert(dev); (void)mode; return dev->devt ? (char *)"mi_display/disp_feature" : NULL; }
struct device *mi_disp_feature_create(struct class *cls, struct dsi_display *disp, unsigned int id)
{
    assert(cls && cls->devnode == mi_disp_feature_devnode && disp && id < MI_DISP_MAX);
    host_feature_creates++;
    struct device *parent = device_create(cls, NULL, (dev_t)0x10001, NULL, "disp_feature");
    if (!IS_ERR(parent)) parent->mi_displays[id] = disp;
    return parent;
}
void mi_disp_feature_destroy(struct device *parent)
{
    if (!parent) return;
    assert(parent->class->devices == 1); /* No class child remains published. */
    memset(parent->mi_displays, 0, sizeof(parent->mi_displays));
    host_feature_destroys++; device_unregister(parent);
}
int mi_disp_feature_attach(struct device *parent, struct dsi_display *disp, unsigned int id)
{
    assert(parent && parent->registered && parent->devt && disp && id < MI_DISP_MAX);
    host_feature_attaches++;
    if (host_feature_attach_error) return host_feature_attach_error;
    if (parent->mi_displays[id] && parent->mi_displays[id] != disp) return -EBUSY;
    parent->mi_displays[id] = disp; return 0;
}
void mi_disp_feature_detach(struct device *parent, struct dsi_display *disp)
{
    assert(parent && parent->registered && disp); host_feature_detaches++;
    for (unsigned int id = 0; id < MI_DISP_MAX; ++id)
        if (parent->mi_displays[id] == disp) parent->mi_displays[id] = NULL;
}
int mi_disp_feature_event_notify(struct dsi_display *disp, u32 type, u32 value)
{
	/* The real producer holds panel_lock to serialize cache and FIFO order.
	 * This call proxy takes no sleeping display lock; the whole queue C is
	 * compiled and tested separately, including this lock nesting.
	 */
	assert(disp && disp->panel && disp->panel->panel_lock.held);
    assert(type == MI_DISP_EVENT_BRIGHTNESS_CLONE);
    host_feature_events++; host_feature_display = disp;
    host_feature_type = type; host_feature_value = value;
    return host_feature_event_error;
}
static void sysfs_notify(struct kobject *kobj, const char *dir, const char *name)
{
    assert(kobj && kobj->owner && !dir && name);
    struct device *dev = kobj->owner;
    assert(dev->registered && dev->attrs_live);
    if (!strcmp(name, "brightness_clone")) dev->clone_events++;
    else { assert(!strcmp(name, "cur_state")); dev->cooling_events++; }
}
static int sysfs_emit(char *buf, const char *format, ...)
{
    va_list args; va_start(args, format); int n = vsnprintf(buf, 4096, format, args); va_end(args); return n;
}
static int read_panel_id(const struct device_node *node, const char *name, u64 *value)
{
    assert(!strcmp(name, "mi,panel-id"));
    if (!node) return -ENOENT;
    if (node->id_error) return node->id_error;
    *value = node->id; return 0;
}
static int read_clone_u32(const struct device_node *node, const char *name, u32 *value)
{
    assert(node && name && value);
    bool normal = !strcmp(name, "mi,normal-max-brightness-clone");
    assert(normal || !strcmp(name, "mi,max-brightness-clone"));
    int error = normal ? node->normal_error : node->max_error;
    if (error) return error;
    *value = normal ? node->normal : node->max; return 0;
}
static bool read_clone_bool(const struct device_node *node, const char *name)
{ assert(node && !strcmp(name, "mi,thermal-dimming-flag")); return node->thermal; }
static void *of_find_property(const struct device_node *node, const char *name, void *unused)
{ assert(!strcmp(name, "#cooling-cells") && !unused); return node && node->cooling ? (void *)node : NULL; }
static bool sde_in_trusted_vm(struct sde_kms *kms) { return kms->trusted; }
static bool dsi_panel_mi_doze_ignores_bl(struct dsi_panel *panel) { assert(panel); return false; }
static int liuqin_backlight_get(struct dsi_panel *panel)
{ assert(panel); assert(!"clone tests must not read KTZ hardware"); return -EIO; }
static void sde_vm_lock(struct sde_kms *kms) { assert(kms && !kms->held); kms->held = true; }
static void sde_vm_unlock(struct sde_kms *kms) { assert(kms && kms->held); kms->held = false; }
static bool sde_vm_owns_hw(struct sde_kms *kms) { assert(kms->held); return kms->owns_hw; }
static void msm_mode_object_event_notify(struct drm_mode_object *obj, struct drm_device *drm,
        const struct drm_event *event, const u8 *data)
{ assert(obj && drm && event && data); host_dimming_events++; }
static void sde_dimming_bl_notify(struct sde_connector *conn, struct dsi_backlight_config *config)
{ assert(conn && config); host_dimming_events++; }
static int backlight_update_status(struct backlight_device *bd)
{ assert(bd && bd->ops); host_bl_updates++; return bd->ops->update_status(bd); }
static struct backlight_device *backlight_device_register(const char *name, struct device *parent,
        void *data, const struct backlight_ops *ops, const struct backlight_properties *props)
{
    assert(name && parent && data && ops && props);
    if (host_bl_registration_error) return ERR_PTR(host_bl_registration_error);
    struct backlight_device *bd = host_alloc(sizeof(*bd), HOST_BL);
    if (!bd) return ERR_PTR(-ENOMEM);
    bd->data = data; bd->ops = ops; bd->props = *props; bd->dev.parent = parent;
    bd->dev.kobj.owner = &bd->dev; bd->dev.registered = bd->dev.attrs_live = true;
    host_event('B'); return bd;
}
static void backlight_device_unregister(struct backlight_device *bd)
{ assert(bd && bd->dev.registered); host_event('b'); bd->dev.registered = false; host_free(bd); }
static struct thermal_cooling_device *thermal_of_cooling_device_register(struct device_node *node,
        const char *name, void *data, const struct thermal_cooling_device_ops *ops)
{
    assert(node && node->cooling && name && data && ops);
    struct thermal_cooling_device *cdev = host_alloc(sizeof(*cdev), HOST_COOL);
    if (!cdev) return ERR_PTR(-ENOMEM);
    cdev->devdata = data; cdev->ops = ops; cdev->device.kobj.owner = &cdev->device;
    cdev->device.registered = cdev->device.attrs_live = true;
    host_event('T'); return cdev;
}
static void thermal_cooling_device_unregister(struct thermal_cooling_device *cdev)
{ assert(cdev && cdev->device.registered); host_event('t'); cdev->device.registered = false; host_free(cdev); }
static struct sde_cdev *backlight_cdev_register(struct device *dev, struct backlight_device *bd,
        struct notifier_block *nb)
{
    assert(dev && bd && nb && nb->notifier_call);
    if (!dev->of_node || !dev->of_node->cooling) return ERR_PTR(-ENODEV);
    struct sde_cdev *cdev = host_alloc(sizeof(*cdev), HOST_COOL);
    if (!cdev) return ERR_PTR(-ENOMEM);
    cdev->bd = bd; host_event('N'); return cdev;
}
static void backlight_cdev_unregister(struct sde_cdev *cdev)
{ assert(cdev && cdev->bd); host_event('n'); host_free(cdev); }
static void spin_lock_init(unsigned int *lock) { *lock = 0; }
static int drm_connector_init(struct drm_device *dev, struct drm_connector *conn, const void *ops, int type)
{ assert(dev && conn && ops && type); conn->dev = dev; conn->base.id = 17; return host_connector_error; }
static int drm_connector_attach_encoder(struct drm_connector *conn, struct drm_encoder *encoder)
{ assert(conn && encoder); return host_encoder_error; }
static void drm_connector_cleanup(struct drm_connector *conn)
{ assert(conn); host_connector_cleanups++; host_event('d'); }
static void drm_connector_unregister(struct drm_connector *conn) { assert(conn); host_event('u'); }
static void *sde_fence_init(const char *name, u32 id)
{ assert(name && id); return host_alloc(8, HOST_FENCE) ?: ERR_PTR(-ENOMEM); }
static void sde_fence_deinit(void *fence) { assert(fence && !IS_ERR(fence)); host_event('f'); host_free(fence); }
static void msm_property_init(struct msm_property_info *info, struct drm_mode_object *obj,
        struct drm_device *dev, void *properties, void *data, unsigned int count, unsigned int blobs, size_t size)
{ assert(info && obj && dev && properties && data && count && blobs && size); info->live = true; }
static void msm_property_destroy(struct msm_property_info *info)
{ assert(info && info->live); info->live = false; host_property_destroy++; host_event('r'); }
static int msm_property_install_get_status(struct msm_property_info *info)
{ assert(info && info->live); return host_property_status_error; }
static int sde_connector_get_info(struct drm_connector *conn, struct msm_display_info *info)
{ assert(conn && info); info->capabilities = MSM_DISPLAY_CAP_VID_MODE; return 0; }
static int _sde_connector_install_properties(struct drm_device *dev, struct sde_kms *kms,
        struct sde_connector *conn, int type, void *display, struct msm_display_info *info)
{ assert(dev && kms && conn && type && display && info); return host_properties_error; }
static int sde_connector_handle_disp_recovery(void) { return 0; }
static int sde_connector_handle_panel_id(void) { return 0; }
static int sde_connector_register_event(struct drm_connector *conn, unsigned int event,
        int (*callback)(void), void *data)
{ assert(conn && event && callback && data); return 0; }
static void _sde_connector_lm_preference(struct sde_connector *conn, struct sde_kms *kms, int type)
{ assert(conn && kms); (void)type; }
static void sde_connector_check_status_work(struct work_struct *work) { assert(work); }
#define INIT_DELAYED_WORK(w, f) ((void)(w), (void)(f))
static int sde_connector_register_esd_irq(struct sde_connector *conn) { assert(conn); return 0; }
static void dsi_panel_mi_esd_irq_release(struct dsi_panel *panel) { assert(panel); }
static void sde_connector_schedule_status_work(struct drm_connector *conn, bool enable)
{ assert(conn && !enable); host_work_drains++; host_event('w'); }
static void drm_property_blob_put(void *blob) { assert(blob); }
static int sysfs_create_group(struct kobject *kobj, const struct attribute_group *group)
{ assert(kobj && group); host_mi_groups++; return host_mi_groups == host_group_fail_at ? -ENOMEM : 0; }
static void sysfs_remove_group(struct kobject *kobj, const struct attribute_group *group)
{ assert(kobj && group); host_mi_removes++; }
static struct kthread_worker *kthread_create_worker(unsigned int flags, const char *fmt, const char *type)
{ assert(!flags && fmt && type); host_hbm_creates++; return host_alloc(sizeof(struct kthread_worker), HOST_FENCE) ?: ERR_PTR(-ENOMEM); }
static void kthread_destroy_worker(struct kthread_worker *worker)
{ assert(worker && !IS_ERR(worker)); host_hbm_destroys++; host_free(worker); }
static void sched_set_fifo(void *task) { (void)task; }
static void kthread_init_work(struct kthread_work *work, void (*fn)(struct kthread_work *))
{ assert(work && fn); }
static void dsi_display_mi_lhbm_work(struct kthread_work *work) { (void)work; assert(!"LHBM hardware callback not requested"); }
static const struct attribute_group dsi_display_mi_state_group, dsi_display_mi_lhbm_group;
"""

C_CASES = r"""
static struct device_node node, second_node;
static struct dsi_panel panel, second_panel;
static struct platform_device pdev, second_pdev;
static struct dsi_display display, second_display;
static struct sde_mdss_cfg catalog;
static struct sde_kms kms;
static struct msm_drm_private drm_private;
static struct drm_device drm_device;
static struct drm_encoder encoder;
static struct drm_connector owner, other_owner, second_owner;
static struct thermal_cooling_device cooling;
static struct dsi_display_clone *clone;
static void host_clear_trace(void) { host_order_count = 0; memset(host_order, 0, sizeof(host_order)); }
static void host_reset(void)
{
    assert(!host_live() && !mi_display_clone_class && !mi_display_clone_parent);
    assert(!mi_display_clone_slots[0] && !mi_display_clone_slots[1]);
    assert(!mi_display_clone_lock.held && mi_display_clone_lock.locks == mi_display_clone_lock.unlocks);
    memset(host_allocs, 0, sizeof(host_allocs)); host_alloc_count = host_fail_alloc = 0;
    host_class_error = host_parent_error = host_child_error = host_group_error = 0;
    host_bl_registration_error = host_connector_error = host_encoder_error = host_post_error = 0;
    host_properties_error = host_property_status_error = host_hw_error = 0;
    host_foreign_class = host_drain_store = host_add_store = false;
    host_device_creates = host_class_creates = host_drain_callbacks = host_add_callbacks = 0;
    host_bl_updates = host_hw_calls = host_hw_level = host_dimming_events = host_bus_writes = 0;
    host_pre_destroy_calls = host_work_drains = host_property_destroy = host_connector_cleanups = 0;
    host_mi_groups = host_mi_removes = host_hbm_creates = host_hbm_destroys = host_group_fail_at = 0;
    host_feature_creates = host_feature_destroys = host_feature_attaches = host_feature_detaches = 0;
    host_feature_events = host_feature_type = host_feature_value = 0;
    host_feature_display = NULL; host_feature_event_error = host_feature_attach_error = 0;
    memset(&panel, 0, sizeof(panel)); memset(&display, 0, sizeof(display)); memset(&pdev, 0, sizeof(pdev));
    memset(&second_panel, 0, sizeof(second_panel)); memset(&second_display, 0, sizeof(second_display));
    memset(&second_pdev, 0, sizeof(second_pdev)); memset(&kms, 0, sizeof(kms)); memset(&catalog, 0, sizeof(catalog));
    node = (struct device_node){.id = 0x004d383150420200ULL, .max_error = -ENOENT, .normal_error = -ENOENT,
        .thermal = true, .cooling = true}; second_node = node;
    panel.type = "primary"; panel.name = "host-only-M81";
    panel.utils = (struct dsi_parser_utils){&node, read_panel_id, read_clone_u32, read_clone_bool};
    panel.bl_config = (struct dsi_backlight_config){.type = DSI_BACKLIGHT_EXTERNAL,
        .brightness_max_level = 4095, .bl_max_level = 4095, .brightness_init_level = 307};
    second_panel = panel; second_panel.type = "secondary"; second_panel.utils.data = &second_node;
    display.panel = &panel; display.pdev = &pdev; display.display_type = panel.type;
    second_display.panel = &second_panel; second_display.pdev = &second_pdev; second_display.display_type = second_panel.type;
    pdev.dev.kobj.owner = &pdev.dev; pdev.dev.of_node = &node;
    second_pdev.dev.kobj.owner = &second_pdev.dev; second_pdev.dev.of_node = &second_node;
    clone = &display.mi.clone;
    kms.owns_hw = true; kms.catalog = &catalog; drm_private.kms = &kms;
    drm_device.dev_private = &drm_private; drm_device.dev = &pdev.dev; encoder.base.id = 18;
    memset(&cooling, 0, sizeof(cooling)); cooling.device.kobj.owner = &cooling.device;
    cooling.device.registered = cooling.device.attrs_live = true;
    host_clear_trace(); dsi_display_clone_init(&display);
}
static void host_unlocked(void)
{
    assert(!panel.panel_lock.held && panel.panel_lock.locks == panel.panel_lock.unlocks);
    assert(!second_panel.panel_lock.held && second_panel.panel_lock.locks == second_panel.panel_lock.unlocks);
    assert(!mi_display_clone_lock.held && mi_display_clone_lock.locks == mi_display_clone_lock.unlocks);
    assert(!kms.held);
}
static void host_clean(void)
{
    dsi_display_clone_deinit(&display); dsi_display_clone_deinit(&second_display);
    host_unlocked(); assert(!host_live() && !host_bus_writes);
}
static void host_expect_value(u32 request, u32 effective)
{
    u32 value = 0xabcdef;
    unsigned int writes = host_bus_writes, updates = host_bl_updates, calls = host_hw_calls;
    assert(!dsi_display_clone_set_brightness(&display, request));
    assert(!dsi_display_clone_get_brightness(&display, &value) && value == effective);
    assert(clone->requested == request && clone->brightness == effective);
    assert(host_feature_display == &display && host_feature_type == 5 && host_feature_value == effective);
    assert(host_bus_writes == writes && host_bl_updates == updates && host_hw_calls == calls);
    host_unlocked();
}
static void host_default_config(void)
{
    assert(clone->initialized && clone->max == 4095 && clone->normal_max == 4095);
    assert(clone->thermal_dimming && clone->thermal_max == 4095 && !clone->brightness && !clone->requested);
    panel.bl_config.brightness_max_level = 17; panel.bl_config.bl_max_level = 9;
    u32 value; assert(!dsi_display_clone_get_max_brightness(&display, &value) && value == 4095);
    for (u32 i = 0; i <= 65535; ++i) host_expect_value(i, i > 4095 ? 4095 : i);
    host_expect_value(0x80000000, 4095); host_expect_value(UINT32_MAX, 4095);
    dsi_display_clone_init(&display); assert(clone->requested == UINT32_MAX && clone->brightness == 4095);
}
static void host_config_case(int which)
{
    dsi_display_clone_deinit(&display);
    node.max_error = node.normal_error = 0;
    if (which == 0) { node.max = 16383; node.normal = 8191; }
    else if (which == 1) { node.max = 0; node.normal = 0; }
    else if (which == 2) { node.max = UINT32_MAX; node.normal = UINT32_MAX; }
    else if (which == 3) { node.max = 17; node.normal_error = -ENODATA; }
    else if (which == 4) { node.max_error = -EIO; node.normal = 7; }
    else if (which == 5) { panel.utils.read_u32 = NULL; node.max_error = node.normal_error = -ENOENT; }
    else { assert(which == 6); panel.utils.read_bool = NULL; node.max = 5000; node.normal = 9000; }
    dsi_display_clone_init(&display);
    assert(clone->max == (node.max_error ? 4095 : node.max));
    assert(clone->normal_max == (node.normal_error ? 4095 : node.normal));
    assert(clone->thermal_dimming == (which != 6));
    host_expect_value(UINT32_MAX, clone->max);
}
static void host_parse_valid(int which)
{
    static const struct { const char *text; u32 request; } inputs[] = {
        {"0", 0}, {"123\n", 123}, {"+123", 123}, {"0xfff", 4095}, {"0X1000\n", 4096},
        {"010", 8}, {"00000123", 83}, {"+0Xf", 15}, {"4294967295", UINT32_MAX},
        {"4294967296", 0}, {"4294967297\n", 1}, {"18446744073709551615", UINT32_MAX},
        {"0xffffffffffffffff", UINT32_MAX}, {"0x100000001", 1}, {"037777777777", UINT32_MAX},
        {"0000000000000000000000000000000000000000000000000000000000000", 0},
    };
    assert(which >= 0 && (size_t)which < ARRAY_SIZE(inputs));
    assert(!dsi_display_clone_attach(&display, &owner));
    const char *text = inputs[which].text; size_t count = strlen(text);
    assert(brightness_clone_store(clone->dev, &dev_attr_brightness_clone, text, count) == (ssize_t)count);
    assert(clone->requested == inputs[which].request);
    assert(clone->brightness == (inputs[which].request > 4095 ? 4095 : inputs[which].request));
    assert(clone->dev->clone_events == 1 && !host_hw_calls && !host_bl_updates);
}
static void host_parse_invalid(int which)
{
    static const struct { const char *text; int error; } inputs[] = {
        {"", -EINVAL}, {"\n", -EINVAL}, {"+", -EINVAL}, {"-1", -EINVAL}, {"-0", -EINVAL},
        {" 1", -EINVAL}, {"1 ", -EINVAL}, {"\t1", -EINVAL}, {"1\t", -EINVAL}, {"1\n\n", -EINVAL},
        {"08", -EINVAL}, {"09", -EINVAL}, {"0x", -EINVAL}, {"0XG", -EINVAL}, {"0b1", -EINVAL},
        {"1junk", -EINVAL}, {"18446744073709551616", -ERANGE}, {"0x10000000000000000", -ERANGE},
        {"9999999999999999999999999999999999999999999999", -ERANGE}, {"++1", -EINVAL},
    };
    assert(which >= 0 && (size_t)which < ARRAY_SIZE(inputs));
    assert(!dsi_display_clone_attach(&display, &owner)); host_expect_value(321, 321);
    unsigned int locks = panel.panel_lock.locks;
    assert(brightness_clone_store(clone->dev, NULL, inputs[which].text, strlen(inputs[which].text)) == inputs[which].error);
    assert(clone->requested == 321 && clone->brightness == 321 && !clone->dev->clone_events);
    assert(panel.panel_lock.locks == locks && !host_hw_calls && !host_bl_updates);
}
static void host_shows_and_notifications(void)
{
    assert(!dsi_display_clone_attach(&display, &owner));
    char buf[4096]; memset(buf, 0xa5, sizeof(buf));
    assert(brightness_clone_show(clone->dev, NULL, buf) == 2 && !strcmp(buf, "0\n"));
    assert(max_brightness_clone_show(clone->dev, NULL, buf) == 5 && !strcmp(buf, "4095\n"));
    assert(dev_attr_brightness_clone.attr.mode == 0644 && dev_attr_brightness_clone.show && dev_attr_brightness_clone.store);
    assert(dev_attr_max_brightness_clone.attr.mode == 0444 && dev_attr_max_brightness_clone.show && !dev_attr_max_brightness_clone.store);
    assert(brightness_clone_store(clone->dev, NULL, "321", 3) == 3);
    assert(brightness_clone_store(clone->dev, NULL, "321", 3) == 3 && clone->dev->clone_events == 2);
    assert(brightness_clone_show(clone->dev, NULL, buf) == 4 && !strcmp(buf, "321\n"));
    const char nul_input[] = {'1', '2', '3', 0, 'j', 'u', 'n', 'k', 0};
    assert(brightness_clone_store(clone->dev, NULL, nul_input, 8) == 8);
    assert(clone->requested == 123 && clone->dev->clone_events == 3);
    clone->initialized = false;
    assert(brightness_clone_store(clone->dev, NULL, "99", 2) == -EOPNOTSUPP && clone->dev->clone_events == 4);
    assert(clone->requested == 123);
    assert(brightness_clone_show(clone->dev, NULL, buf) == -EINVAL);
    assert(max_brightness_clone_show(clone->dev, NULL, buf) == -EINVAL);
    clone->initialized = true;
    clone->dev->data = NULL;
    assert(brightness_clone_store(clone->dev, NULL, "99", 2) == -EINVAL && clone->dev->clone_events == 5);
    assert(brightness_clone_show(clone->dev, NULL, buf) == -EINVAL);
    assert(max_brightness_clone_show(clone->dev, NULL, buf) == -EINVAL);
    clone->dev->data = &display;
    clone->max = UINT32_MAX; host_expect_value(UINT32_MAX, UINT32_MAX);
    assert(brightness_clone_show(clone->dev, NULL, buf) == 11 && !strcmp(buf, "4294967295\n"));
    assert(max_brightness_clone_show(clone->dev, NULL, buf) == 11 && !strcmp(buf, "4294967295\n"));
}
static void host_null_and_generic(void)
{
    u32 value = 0xabcdef;
    assert(dsi_display_clone_set_brightness(NULL, 3) == -EINVAL);
    assert(dsi_display_clone_get_brightness(NULL, &value) == -EINVAL && value == 0xabcdef);
    assert(dsi_display_clone_get_max_brightness(NULL, &value) == -EINVAL);
    assert(dsi_display_clone_get_brightness(&display, NULL) == -EINVAL);
    assert(dsi_display_clone_get_max_brightness(&display, NULL) == -EINVAL);
    assert(dsi_display_clone_attach(NULL, &owner) == -EINVAL);
    assert(dsi_display_clone_attach(&display, NULL) == -EINVAL);
    dsi_display_clone_detach(NULL, &owner); dsi_display_clone_detach(&display, NULL); dsi_display_clone_deinit(NULL);
    display.panel = NULL;
    assert(dsi_display_clone_set_brightness(&display, 1) == -EINVAL);
    assert(dsi_display_clone_get_brightness(&display, &value) == -EINVAL);
    assert(dsi_display_clone_get_max_brightness(&display, &value) == -EINVAL);
    assert(dsi_display_clone_attach(&display, &owner) == -EINVAL); dsi_display_clone_init(&display);
    display.panel = &panel; dsi_display_clone_deinit(&display);
    const u64 ids[] = {0, 0x004d383050420200ULL, 0x004d383150420201ULL, UINT64_MAX};
    for (size_t i = 0; i < ARRAY_SIZE(ids); ++i) {
        node.id = ids[i]; dsi_display_clone_init(&display); assert(!clone->initialized);
        assert(!dsi_display_clone_attach(&display, &owner) && !host_alloc_count && !clone->dev);
        assert(dsi_display_clone_set_brightness(&display, 3) == -EOPNOTSUPP);
        assert(dsi_display_clone_get_brightness(&display, &value) == -EOPNOTSUPP && value == 0xabcdef);
        assert(dsi_display_clone_get_max_brightness(&display, &value) == -EOPNOTSUPP);
    }
    node.id = 0x004d383150420200ULL; node.id_error = -EIO; dsi_display_clone_init(&display); assert(!clone->initialized);
    node.id_error = -ENOENT; dsi_display_clone_init(&display); assert(!clone->initialized);
    node.id_error = 0; panel.bl_config.type = DSI_BACKLIGHT_DCS; dsi_display_clone_init(&display); assert(!clone->initialized);
    panel.bl_config.type = DSI_BACKLIGHT_EXTERNAL; panel.utils.read_u64 = NULL; dsi_display_clone_init(&display); assert(!clone->initialized);
    panel.utils.read_u64 = read_panel_id; node.id = 0x004d383150360200ULL; dsi_display_clone_init(&display); assert(clone->initialized);
}
static void host_thermal(bool android, bool huge)
{
    clone->thermal_dimming = android;
    if (huge) clone->max = UINT32_MAX;
    for (unsigned long state = 1; state <= 200; ++state) {
        unsigned int notifications = cooling.device.cooling_events;
        u32 old_request = clone->requested, old_value = clone->brightness;
        dsi_display_clone_cooling_notify(&display, &owner, &cooling, state);
        assert(clone->thermal_max == (u64)clone->max * state / 200);
        assert(clone->brightness == old_value && clone->requested == old_request);
        assert(cooling.device.cooling_events == notifications + android);
        host_expect_value(UINT32_MAX, android ? clone->max : clone->thermal_max);
    }
    unsigned int notifications = cooling.device.cooling_events; u32 cap = clone->thermal_max;
    dsi_display_clone_cooling_notify(&display, &owner, &cooling, 0);
    dsi_display_clone_cooling_notify(&display, &owner, &cooling, 201);
    dsi_display_clone_cooling_notify(&display, &owner, &cooling, ULONG_MAX);
    dsi_display_clone_cooling_notify(NULL, &owner, &cooling, 1);
    dsi_display_clone_cooling_notify(&display, &owner, NULL, 1);
    dsi_display_clone_cooling_notify(&display, NULL, &cooling, 1);
    assert(cooling.device.cooling_events == notifications && clone->thermal_max == cap);
    clone->initialized = false; dsi_display_clone_cooling_notify(&display, &owner, &cooling, 1);
    assert(cooling.device.cooling_events == notifications && clone->thermal_max == cap); clone->initialized = true;
    clone->thermal_dimming = false; clone->thermal_max = UINT32_MAX; clone->max = 4095; host_expect_value(9000, 4095);
}
static void host_attach_failure(int which)
{
    if (which <= 3) host_fail_alloc = which;
    else if (which == 4) host_foreign_class = true;
    else if (which == 5) host_class_error = -ENOSPC;
    else if (which == 6) host_parent_error = -EIO;
    else if (which == 7) host_child_error = -ENODEV;
    else { assert(which == 8); host_group_error = -ENOMEM; }
    int expected = which <= 3 || which == 8 ? -ENOMEM :
        (which == 4 ? -EEXIST : (which == 5 ? -ENOSPC : (which == 6 ? -EIO : -ENODEV)));
    assert(dsi_display_clone_attach(&display, &owner) == expected);
    assert(!clone->dev && !clone->connector && !host_live());
    assert(!mi_display_clone_class && !mi_display_clone_parent && !mi_display_clone_slots[0]);
    host_foreign_class = false; host_fail_alloc = 0;
    host_class_error = host_parent_error = host_child_error = host_group_error = 0;
    assert(!dsi_display_clone_attach(&display, &owner) && clone->dev && host_live() == 3);
}
static void host_duplicates(void)
{
    assert(!dsi_display_clone_attach(&display, &owner)); struct device *dev = clone->dev;
    unsigned int allocations = host_alloc_count;
    assert(!dsi_display_clone_attach(&display, &owner) && host_alloc_count == allocations);
    assert(dsi_display_clone_attach(&display, &other_owner) == -EBUSY && clone->dev == dev);
    dsi_display_clone_detach(&display, &other_owner); assert(clone->dev == dev);
    second_panel.type = "primary"; dsi_display_clone_init(&second_display);
    assert(dsi_display_clone_attach(&second_display, &second_owner) == -EBUSY && !second_display.mi.clone.dev);
    dsi_display_clone_detach(&second_display, &second_owner); assert(clone->dev == dev && host_live() == 3);
    dsi_display_clone_detach(&display, &owner); assert(!clone->dev && !host_live());
    assert(!dsi_display_clone_attach(&second_display, &second_owner));
    dsi_display_clone_detach(&second_display, &second_owner); dsi_display_clone_detach(&second_display, &second_owner);
    assert(!host_live());
}
static void host_two_displays(bool reverse, bool fail_second)
{
    dsi_display_clone_init(&second_display);
    struct dsi_display *first = reverse ? &second_display : &display;
    struct dsi_display *second = reverse ? &display : &second_display;
    struct drm_connector *first_conn = reverse ? &second_owner : &owner;
    struct drm_connector *second_conn = reverse ? &owner : &second_owner;
    assert(!dsi_display_clone_attach(first, first_conn));
    assert(!strcmp(first->mi.clone.dev->name, reverse ? "disp-DSI-1" : "disp-DSI-0"));
    struct class *cls = mi_display_clone_class; struct device *parent = mi_display_clone_parent;
    if (fail_second) {
        host_group_error = -ENOMEM; assert(dsi_display_clone_attach(second, second_conn) == -ENOMEM);
        assert(mi_display_clone_class == cls && mi_display_clone_parent == parent && host_live() == 3);
        host_group_error = 0;
    }
    assert(!dsi_display_clone_attach(second, second_conn));
    assert(host_live() == 4 && host_class_creates == 1 && cls->devices == 3);
    dsi_display_clone_detach(first, first_conn);
    assert(mi_display_clone_class == cls && second->mi.clone.dev && host_live() == 3);
    dsi_display_clone_detach(second, second_conn); assert(!host_live());
}
static void host_callback_while_draining(struct device *dev)
{
    struct dsi_display *d = dev_get_drvdata(dev); assert(d && d->panel && d->mi.clone.initialized);
    assert(mi_display_clone_lock.held && !d->mi.clone.dev);
    assert(brightness_clone_store(dev, NULL, "42", 2) == 2);
    char buf[4096]; assert(brightness_clone_show(dev, NULL, buf) == 3 && !strcmp(buf, "42\n"));
    host_drain_callbacks++;
}
static void host_callback_while_adding(struct device *dev)
{
    struct dsi_display *d = dev_get_drvdata(dev); assert(d && d->panel && d->mi.clone.initialized);
    assert(mi_display_clone_lock.held && !d->mi.clone.dev);
    assert(brightness_clone_store(dev, NULL, "41", 2) == 2); host_add_callbacks++;
}
static void host_lifetime_drains(void)
{
    host_device_add_callback = host_callback_while_adding; host_add_store = true;
    host_device_drain_callback = host_callback_while_draining; host_drain_store = true;
    assert(!dsi_display_clone_attach(&display, &owner));
    assert(host_add_callbacks == 1 && clone->requested == 41);
    dsi_display_clone_deinit(&display);
    assert(host_drain_callbacks == 1 && !clone->initialized && clone->brightness == 42 && !host_live());
    dsi_display_clone_deinit(&display); assert(host_drain_callbacks == 1);
    dsi_display_clone_init(&display); assert(clone->initialized && !clone->brightness);
    assert(!dsi_display_clone_attach(&display, &other_owner));
    dsi_display_clone_detach(&display, &other_owner);
    assert(host_drain_callbacks == 2 && clone->initialized && !host_live());
}
static void host_mi_hooks(bool generic)
{
    dsi_display_clone_deinit(&display);
    if (generic) { node.id = 0; panel.mi.lhbm = true; }
    host_group_fail_at = 1; dsi_display_mi_init(&display);
    assert(clone->initialized == !generic && host_mi_groups == (generic ? 2U : 1U));
    assert(host_hbm_creates == generic);
    assert(!dsi_display_clone_attach(&display, &owner));
    dsi_display_mi_deinit(&display);
    assert(!clone->initialized && !clone->dev && !host_live());
    assert(host_mi_removes == (generic ? 2U : 1U) && host_hbm_destroys == generic);
}
static int host_set_hw(struct drm_connector *conn, void *disp, u32 level)
{ assert(conn && disp == &display); host_hw_calls++; host_hw_level = level; return host_hw_error; }
static int host_post_init(struct drm_connector *conn, void *disp)
{ assert(conn && disp == &display); return host_post_error; }
static void host_pre_destroy(struct drm_connector *conn, void *disp)
{ assert(conn && disp == &display && !clone->dev); host_pre_destroy_calls++; host_event('x'); }
static const struct sde_connector_ops host_ops = {
    .set_backlight = host_set_hw, .post_init = host_post_init, .pre_destroy = host_pre_destroy,
};
static struct drm_connector *host_connector_init(void)
{ return sde_connector_init(&drm_device, &encoder, NULL, &display, &host_ops, 0, DRM_MODE_CONNECTOR_DSI); }
static void host_connector_fault(int stage)
{
    if (stage == 0) host_connector_error = -EIO;
    else if (stage == 1) host_encoder_error = -ENOSPC;
    else if (stage == 2) host_bl_registration_error = -ENOMEM;
    else if (stage == 3) host_post_error = -EIO;
    else if (stage == 4) host_properties_error = -EIO;
    else if (stage == 5) host_property_status_error = -EIO;
    else if (stage == 6) host_foreign_class = true;
    else if (stage == 7) host_parent_error = -EIO;
    else if (stage == 8) host_child_error = -EIO;
    else { assert(stage == 9); host_group_error = -ENOMEM; }
    struct drm_connector *conn = host_connector_init();
    assert(IS_ERR(conn) && PTR_ERR(conn) < 0 && !clone->dev && !host_live());
    assert(!mi_display_clone_class && !mi_display_clone_parent);
    host_connector_error = host_encoder_error = host_bl_registration_error = host_post_error = 0;
    host_properties_error = host_property_status_error = host_parent_error = host_child_error = host_group_error = 0;
    host_foreign_class = false;
    conn = host_connector_init(); assert(!IS_ERR_OR_NULL(conn) && clone->dev);
    sde_connector_destroy(conn); assert(!host_live() && !clone->dev);
}
static void host_connector_allocation(int which)
{
    assert(which >= 1 && which <= 8); host_fail_alloc = which;
    struct drm_connector *conn = host_connector_init();
    /* Existing cooling-device registration is optional; all other failures abort. */
    if (which == 4 || which == 5) {
        assert(!IS_ERR_OR_NULL(conn) && clone->dev); sde_connector_destroy(conn);
    } else assert(IS_ERR(conn));
    assert(!host_live() && !clone->dev && !mi_display_clone_class && !mi_display_clone_parent);
    host_fail_alloc = 0; conn = host_connector_init(); assert(!IS_ERR_OR_NULL(conn));
    sde_connector_destroy(conn); assert(!host_live());
}
static void host_connector_cooling(bool android)
{
    clone->thermal_dimming = android;
    struct drm_connector *drm = host_connector_init(); assert(!IS_ERR_OR_NULL(drm));
    struct sde_connector *conn = to_sde_connector(drm);
    assert(clone->connector == drm && clone->dev && conn->clone_cdev && conn->bl_device);
    conn->allow_bl_update = true;
    host_expect_value(3000, 3000); conn->bl_device->props.brightness = 4095;
    unsigned long state; assert(!sde_clone_cdev_get_max_state(conn->clone_cdev, &state) && state == 200);
    assert(!sde_clone_cdev_get_cur_state(conn->clone_cdev, &state) && state == 200);
    assert(sde_clone_cdev_set_cur_state(conn->clone_cdev, 0) == -EINVAL);
    assert(sde_clone_cdev_set_cur_state(conn->clone_cdev, 201) == -EINVAL && !host_bl_updates);
    assert(!sde_clone_cdev_set_cur_state(conn->clone_cdev, 100));
    assert(conn->clone_state == 100 && host_bl_updates == 1 && host_hw_calls == 1 && host_hw_level == 2047);
    assert(conn->clone_cdev->device.cooling_events == android && clone->brightness == 3000);
    assert(clone->thermal_max == 2047 && !sde_clone_cdev_set_cur_state(conn->clone_cdev, 100));
    assert(host_bl_updates == 1 && conn->clone_cdev->device.cooling_events == android);
    host_expect_value(3000, android ? 3000 : 2047);
    host_hw_error = -EIO; assert(!sde_clone_cdev_set_cur_state(conn->clone_cdev, 50));
    assert(conn->clone_state == 50 && clone->thermal_max == 1023 && conn->bl_update_pending);
    assert(host_hw_level == 1023 && conn->bl_applied_brightness == 2047);
    assert(conn->clone_cdev->device.cooling_events == 2U * android);
    host_clear_trace(); sde_connector_destroy(drm);
    assert(host_work_drains == 1 && host_pre_destroy_calls == 1 && !host_live() && !clone->dev);
    assert(strchr(host_order, 's') < strchr(host_order, 'x') && strchr(host_order, 't') < strchr(host_order, 'b'));
}
static void host_connector_duplicate(void)
{
    struct drm_connector *first = host_connector_init(); assert(!IS_ERR_OR_NULL(first));
    struct device *dev = clone->dev; unsigned int live = host_live();
    struct sde_connector *first_conn = to_sde_connector(first);
    assert(!sde_clone_cdev_set_cur_state(first_conn->clone_cdev, 100) && clone->thermal_max == 2047);
    struct drm_connector *second = host_connector_init(); assert(IS_ERR(second) && PTR_ERR(second) == -EBUSY);
    assert(clone->connector == first && clone->dev == dev && host_live() == live && clone->thermal_max == 2047);
    dsi_display_clone_reset_thermal_limit(&display, &other_owner);
    dsi_display_clone_cooling_notify(&display, &other_owner, &cooling, 50);
    assert(clone->thermal_max == 2047 && !cooling.device.cooling_events);
    sde_connector_destroy(first); assert(!host_live());
    second = host_connector_init(); assert(!IS_ERR_OR_NULL(second)); sde_connector_destroy(second);
}
static void host_connector_generic(void)
{
    dsi_display_clone_deinit(&display); node.id = 0; dsi_display_clone_init(&display);
    struct drm_connector *drm = host_connector_init(); assert(!IS_ERR_OR_NULL(drm));
    struct sde_connector *conn = to_sde_connector(drm); assert(!clone->initialized && !clone->dev && !host_class_creates);
    conn->allow_bl_update = true;
    conn->bl_device->props.brightness = 4095;
    assert(!sde_clone_cdev_set_cur_state(conn->clone_cdev, 100) && host_hw_level == 2047);
    assert(!conn->clone_cdev->device.cooling_events); sde_connector_destroy(drm); assert(!host_live());
}
static void host_connector_cooling_reprobe(void)
{
    clone->thermal_dimming = false;
    struct drm_connector *drm = host_connector_init(); assert(!IS_ERR_OR_NULL(drm));
    struct sde_connector *conn = to_sde_connector(drm);
    assert(!sde_clone_cdev_set_cur_state(conn->clone_cdev, 50) && clone->thermal_max == 1023);
    host_expect_value(3000, 1023); sde_connector_destroy(drm);
    drm = host_connector_init(); assert(!IS_ERR_OR_NULL(drm));
    conn = to_sde_connector(drm); assert(conn->clone_state == 200 && clone->thermal_max == 4095);
    assert(!conn->clone_cdev->device.cooling_events); host_expect_value(3000, 3000);
    sde_connector_destroy(drm);
    dsi_display_clone_reset_thermal_limit(NULL, &owner);
    dsi_display_clone_reset_thermal_limit(&display, NULL);
    dsi_display_clone_deinit(&display); clone->thermal_max = 77;
    dsi_display_clone_reset_thermal_limit(&display, &owner); assert(clone->thermal_max == 77);
}
static void host_connector_resource_deinit_first(void)
{
    struct drm_connector *drm = host_connector_init(); assert(!IS_ERR_OR_NULL(drm));
    dsi_display_clone_deinit(&display); assert(!clone->initialized && !clone->dev);
    display.panel = NULL; dsi_display_clone_deinit(&display); dsi_display_clone_reset_thermal_limit(&display, &owner);
    dsi_display_clone_cooling_notify(&display, &owner, &cooling, 1);
    sde_connector_destroy(drm); assert(!host_live());
    display.panel = &panel;
}
static void host_feature_error(bool sysfs, int error)
{
    assert(!dsi_display_clone_attach(&display, &owner));
    clone->thermal_dimming = false; clone->thermal_max = 1234;
    host_feature_event_error = error;
    unsigned int notifications = clone->dev->clone_events;
    if (sysfs) assert(brightness_clone_store(clone->dev, NULL, "9000", 4) == error);
    else assert(dsi_display_clone_set_brightness(&display, 9000) == error);
    assert(clone->requested == 9000 && clone->brightness == 1234);
    assert(host_feature_events == 1 && host_feature_display == &display);
    assert(host_feature_type == MI_DISP_EVENT_BRIGHTNESS_CLONE && host_feature_value == 1234);
    assert(clone->dev->clone_events == notifications + sysfs && !host_hw_calls && !host_bl_updates);
    host_feature_event_error = 0; host_expect_value(42, 42);
}
static void host_feature_attach_unwind(bool second)
{
    if (second) {
        assert(!dsi_display_clone_attach(&display, &owner));
        dsi_display_clone_init(&second_display);
    }
    struct dsi_display *disp = second ? &second_display : &display;
    struct drm_connector *conn = second ? &second_owner : &owner;
    struct device *parent = mi_display_clone_parent;
    host_feature_attach_error = -ENODEV;
    assert(dsi_display_clone_attach(disp, conn) == -ENODEV && !disp->mi.clone.dev);
    assert(host_live() == (second ? 3U : 0U));
    if (second) assert(mi_display_clone_parent == parent && parent->mi_displays[0] == &display);
    else assert(!mi_display_clone_parent && !mi_display_clone_class);
    host_feature_attach_error = 0;
    assert(!dsi_display_clone_attach(disp, conn));
    assert(mi_display_clone_parent->mi_displays[second] == disp);
}
static void host_feature_namespace_calls(void)
{
    assert(!dsi_display_clone_attach(&display, &owner));
    assert(host_feature_creates == 1 && host_feature_attaches == 1 && !host_feature_detaches);
    assert(mi_display_clone_parent->devt && !clone->dev->devt);
    assert(mi_display_clone_class->devnode == mi_disp_feature_devnode);
    assert(mi_display_clone_parent->mi_displays[0] == &display);
    assert(!dsi_display_clone_attach(&display, &owner));
    assert(host_feature_creates == 1 && host_feature_attaches == 1);
    dsi_display_clone_detach(&display, &other_owner);
    assert(!host_feature_detaches && !host_feature_destroys);
    dsi_display_clone_detach(&display, &owner);
    assert(host_feature_detaches == 1 && host_feature_destroys == 1 && !host_live());
}
int main(int argc, char **argv)
{
    assert(argc == 2); host_reset(); const char *test = argv[1]; int a, b;
    if (!strcmp(test, "defaults-and-all-u16-requests")) host_default_config();
    else if (sscanf(test, "config-%d", &a) == 1) host_config_case(a);
    else if (sscanf(test, "parse-valid-%d", &a) == 1) host_parse_valid(a);
    else if (sscanf(test, "parse-invalid-%d", &a) == 1) host_parse_invalid(a);
    else if (!strcmp(test, "shows-notify-and-error-contract")) host_shows_and_notifications();
    else if (!strcmp(test, "null-errors-and-generic-panels")) host_null_and_generic();
    else if (sscanf(test, "thermal-%d-%d", &a, &b) == 2) host_thermal(a, b);
    else if (sscanf(test, "attach-failure-%d", &a) == 1) host_attach_failure(a);
    else if (!strcmp(test, "duplicate-and-foreign-remove")) host_duplicates();
    else if (sscanf(test, "two-displays-%d-%d", &a, &b) == 2) host_two_displays(a, b);
    else if (!strcmp(test, "publish-and-drain-callbacks")) host_lifetime_drains();
    else if (sscanf(test, "mi-resource-hooks-%d", &a) == 1) host_mi_hooks(a);
    else if (sscanf(test, "connector-fault-%d", &a) == 1) host_connector_fault(a);
    else if (sscanf(test, "connector-allocation-%d", &a) == 1) host_connector_allocation(a);
    else if (sscanf(test, "connector-cooling-%d", &a) == 1) host_connector_cooling(a);
    else if (!strcmp(test, "connector-duplicate-unwind")) host_connector_duplicate();
    else if (!strcmp(test, "connector-generic-unchanged")) host_connector_generic();
    else if (!strcmp(test, "connector-cooling-reprobe")) host_connector_cooling_reprobe();
    else if (!strcmp(test, "connector-resource-deinit-first")) host_connector_resource_deinit_first();
    else if (sscanf(test, "feature-event-error-%d-%d", &a, &b) == 2) host_feature_error(a, -b);
    else if (sscanf(test, "feature-attach-unwind-%d", &a) == 1) host_feature_attach_unwind(a);
    else if (!strcmp(test, "feature-namespace-delegation")) host_feature_namespace_calls();
    else assert(!"unknown case");
    host_clean(); puts("ok"); return 0;
}
"""
