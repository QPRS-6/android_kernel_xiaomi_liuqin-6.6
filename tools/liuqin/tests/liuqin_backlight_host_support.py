# SPDX-License-Identifier: GPL-2.0-only
"""RAM-only C fixtures for extracted liuqin backlight production functions.

The SMBus, devres, mutex, workqueue, VM and DRM objects below are fixtures, not
an emulator of a device or a replacement brightness/rollback implementation.
Production headers supply the backlight configuration, MI state and LUT types.
Reduced panel/connector layouts intentionally do not establish a kernel ABI.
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
typedef uint8_t u8;
typedef uint16_t u16;
typedef uint32_t u32;
typedef uint64_t u64;
typedef uint32_t __u32;
typedef uint64_t __u64;
typedef int64_t ktime_t;
#define EPROBE_DEFER 517
#define ENOTSUPP 524
#define GFP_KERNEL 0
#define ARRAY_SIZE(a) (sizeof(a) / sizeof((a)[0]))
#define container_of(p, t, m) ((t *)((char *)(p) - offsetof(t, m)))
#define min_t(t, a, b) ({ t _a = (a), _b = (b); _a < _b ? _a : _b; })
#define mult_frac(x, n, d) (((x) / (d)) * (n) + (((x) % (d)) * (n)) / (d))
#define DSI_ERR(...) ((void)0)
#define DSI_DEBUG(...) ((void)0)
#define SDE_ERROR(...) ((void)0)
#define SDE_DEBUG(...) ((void)0)
#define SDE_ERROR_CONN(...) ((void)0)
#define SDE_DEBUG_CONN(...) ((void)0)
#define SDE_EVT32(...) ((void)0)
#define FB_BLANK_UNBLANK 0
#define FB_BLANK_POWERDOWN 4
#define BL_CORE_FBBLANK (1U << 0)
#define BL_CORE_SUSPENDED (1U << 1)
#define DSI_DISPLAY_MI_DBV 1
/* Property enumeration is not under test; only the BL/LUT dirty paths are. */
#define CONNECTOR_PROP_LP 1
#define CONNECTOR_PROP_HDR_METADATA 2
#define CONNECTOR_PROP_DIMMING_BL_LUT 3
struct mutex { bool held; unsigned int locks, unlocks; };
#define DEFINE_MUTEX(n) struct mutex n
static void mutex_lock(struct mutex *m)
{ assert(m && !m->held); m->held = true; m->locks++; }
static void mutex_unlock(struct mutex *m)
{ assert(m && m->held); m->held = false; m->unlocks++; }
struct work_struct { unsigned int unused; };
struct delayed_work { struct work_struct work; bool pending; unsigned long delay; };
struct workqueue_struct { unsigned int unused; };
static struct workqueue_struct host_wq;
#define system_wq (&host_wq)
#define to_delayed_work(w) container_of((w), struct delayed_work, work)
struct pwm_device;
struct led_trigger;
struct dsi_cmd_desc;
struct dsi_cmd_update;
struct backlight_device;
struct thermal_cooling_device;
"""

C_TYPES = r"""
struct device_node { u64 id; int read_error; };
struct dsi_parser_utils {
    struct device_node *data;
    int (*read_u64)(const struct device_node *, const char *, u64 *);
};
struct dsi_display_mode_priv_info { struct dsi_panel_cmd_set cmd_sets[DSI_CMD_SET_MAX]; };
struct dsi_display_mode { struct dsi_display_mode_priv_info *priv_info; };
struct dsi_host_common_cfg { bool ext_bridge_mode; };
struct dsi_panel {
    const char *name;
    struct dsi_parser_utils utils;
    struct dsi_backlight_config bl_config;
    struct dsi_panel_mi mi;
    struct mutex panel_lock;
    bool panel_initialized;
    struct dsi_display_mode *cur_mode;
    struct dsi_host_common_cfg host_config;
    struct device_node *rgb_left_led_node, *rgb_right_led_node;
};
struct dsi_display { struct dsi_panel *panel; };
struct sde_kms { bool owns_hw, held; unsigned int locks, unlocks; };
struct msm_drm_private { struct sde_kms *kms; };
struct drm_device { struct msm_drm_private *dev_private; };
struct drm_mode_object { u32 id; };
struct msm_property_info { struct mutex property_lock; };
struct msm_property_state { bool lut_dirty; };
struct sde_connector_state { struct msm_property_state property_state; };
struct drm_connector {
    struct drm_mode_object base;
    struct drm_device *dev;
    struct sde_connector_state *state;
};
struct sde_connector_ops {
    int (*set_backlight)(struct drm_connector *, void *, u32);
    int (*set_colorspace)(struct drm_connector *, void *);
    int (*config_hdr)(struct drm_connector *, void *, struct sde_connector_state *);
};
/* The tested scalar field declarations are inserted from sde_connector.h. */
struct sde_connector {
    struct drm_connector base;
    void *display;
    struct mutex lock;
    struct sde_connector_ops ops;
    struct msm_property_info property_info;
    int lp_mode;
    HOST_CONNECTOR_FIELDS
};
#define to_sde_connector(p) container_of((p), struct sde_connector, base)
#define to_sde_connector_state(p) (p)
#define to_sde_kms(p) (p)
struct backlight_ops {
    int (*update_status)(struct backlight_device *);
    int (*get_brightness)(struct backlight_device *);
};
struct backlight_device {
    struct { int brightness, power; unsigned int state; } props;
    const struct backlight_ops *ops;
    void *data;
};
static void *bl_get_data(struct backlight_device *bd) { assert(bd); return bd->data; }
struct drm_event { u32 type, length; };
struct device { unsigned int token; };
struct i2c_adapter { u32 functionality; };
struct i2c_client {
    struct device dev;
    struct i2c_adapter *adapter;
    void *data;
    u8 registers[256];
};
struct of_device_id { const char *compatible; };
struct i2c_driver {
    struct { const char *name; const struct of_device_id *of_match_table;
             bool suppress_bind_attrs; } driver;
    int (*probe)(struct i2c_client *);
    void (*remove)(struct i2c_client *);
};
"""

C_IO = r"""
enum host_bus_kind { HOST_READ, HOST_WRITE };
struct host_bus_op {
    enum host_bus_kind kind;
    struct i2c_client *client;
    u8 reg, value;
    int result;
};
static struct host_bus_op bus_ops[64];
static int bus_count, bus_errors[64], delay_count, delay_after_op;
static bool commit_failed_write, bus_commit_errors[64];
static unsigned int delay_low, delay_high;
static int error_logs, info_logs, probe_logs;
static char last_info[256], last_error[256];
static int allocations, alloc_fail_at, driver_adds, driver_dels, driver_add_error;
static struct i2c_driver *registered_driver;
struct host_devres { struct device *owner; void *ptr; bool live; };
static struct host_devres devres[16];
static int devres_count;
static struct host_bus_op *host_bus_next(struct i2c_client *client, u8 reg,
                                         enum host_bus_kind kind, u8 value)
{
    /* A runaway/retrying rollback fails before an unbounded fixture trace. */
    assert(bus_count < (int)ARRAY_SIZE(bus_ops) - 1);
    if (reg != LIUQIN_BL_DEVICE_ID) assert(liuqin_bl_lock.held);
    struct host_bus_op *op = &bus_ops[bus_count++];
    *op = (struct host_bus_op){kind, client, reg, value, bus_errors[bus_count]};
    return op;
}
static int i2c_smbus_read_byte_data(struct i2c_client *client, u8 reg)
{
    assert(client && client->adapter);
    struct host_bus_op *op = host_bus_next(client, reg, HOST_READ, client->registers[reg]);
    if (!op->result) op->result = client->registers[reg];
    return op->result;
}
static int i2c_smbus_write_byte_data(struct i2c_client *client, u8 reg, u8 value)
{
    assert(client && client->adapter);
    struct host_bus_op *op = host_bus_next(client, reg, HOST_WRITE, value);
    if (!op->result || commit_failed_write || bus_commit_errors[bus_count]) client->registers[reg] = value;
    return op->result;
}
static void usleep_range(unsigned int low, unsigned int high)
{
    assert(liuqin_bl_lock.held);
    delay_count++; delay_low = low; delay_high = high; delay_after_op = bus_count;
    /* Deliberately no real sleep, I/O, clock or device access. */
}
static bool i2c_check_functionality(struct i2c_adapter *adapter, u32 mask)
{ assert(adapter); return (adapter->functionality & mask) == mask; }
static void *devm_kzalloc(struct device *dev, size_t size, int flags)
{
    assert(dev && flags == GFP_KERNEL);
    allocations++;
    if (allocations == alloc_fail_at) return NULL;
    assert(devres_count < (int)ARRAY_SIZE(devres));
    void *p = calloc(1, size); assert(p);
    devres[devres_count++] = (struct host_devres){dev, p, true};
    return p;
}
static void host_release_devres(struct device *dev)
{
    /* Models driver-core devres cleanup, not a driver-owned kfree(). */
    for (int i = 0; i < devres_count; ++i)
        if (devres[i].owner == dev && devres[i].live) {
            assert(liuqin_bl != devres[i].ptr);
            free(devres[i].ptr); devres[i].live = false;
        }
}
static void i2c_set_clientdata(struct i2c_client *c, void *data) { c->data = data; }
static void *i2c_get_clientdata(struct i2c_client *c) { return c->data; }
static void dev_err(struct device *dev, const char *format, ...)
{
    assert(dev && format); error_logs++;
    va_list ap; va_start(ap, format); vsnprintf(last_error, sizeof(last_error), format, ap); va_end(ap);
}
static int dev_err_probe(struct device *dev, int error, const char *format, ...)
{ assert(dev && error < 0 && format); probe_logs++; return error; }
static void dev_info(struct device *dev, const char *format, ...)
{
    assert(dev && format); info_logs++;
    va_list ap; va_start(ap, format); vsnprintf(last_info, sizeof(last_info), format, ap); va_end(ap);
}
static int i2c_add_driver(struct i2c_driver *driver)
{
    assert(driver && !registered_driver); driver_adds++;
    if (!driver_add_error) registered_driver = driver;
    return driver_add_error;
}
static void i2c_del_driver(struct i2c_driver *driver)
{ assert(driver && registered_driver == driver); driver_dels++; registered_driver = NULL; }
"""

C_PLATFORM = r"""
static int panel_id_reads, dimming_queues, dimming_commands, callback_calls;
static int dimming_events, sys_events, dbv_events, blob_reads;
static u32 callback_level, last_dbv;
static struct drm_msm_backlight_info last_dimming;
static struct drm_msm_dimming_bl_lut host_dimming_lut;
static int read_panel_id(const struct device_node *node, const char *name, u64 *id)
{
    panel_id_reads++; assert(!strcmp(name, "mi,panel-id"));
    if (!node) return -ENOENT;
    if (node->read_error) return node->read_error;
    *id = node->id; return 0;
}
static unsigned long msecs_to_jiffies(u32 ms) { return ms; }
static bool mod_delayed_work(struct workqueue_struct *wq, struct delayed_work *work,
                              unsigned long delay)
{
    assert(wq == system_wq && work); dimming_queues++;
    bool pending = work->pending; work->pending = true; work->delay = delay; return pending;
}
static int dsi_panel_tx_cmd_set(struct dsi_panel *panel, enum dsi_cmd_set_type type)
{ assert(panel && panel->panel_lock.held && type == DSI_CMD_SET_MI_DIMMINGON); dimming_commands++; return 0; }
static int backlight_device_set_brightness(struct backlight_device *bd, u32 level)
{ assert(bd); (void)level; assert(!"non-external WLED stub called"); return -EOPNOTSUPP; }
static int dsi_panel_update_backlight(struct dsi_panel *panel, u32 level)
{ assert(panel); (void)level; assert(!"non-external DCS stub called"); return -EOPNOTSUPP; }
static int dsi_panel_update_pwm_backlight(struct dsi_panel *panel, u32 level)
{ assert(panel); (void)level; assert(!"non-external PWM stub called"); return -EOPNOTSUPP; }
static void isl97900_led_event(struct device_node *node, int event, u32 level)
{ assert(node); (void)event; (void)level; assert(!"non-external RGB stub called"); }
static int dsi_panel_wled_register(struct dsi_panel *panel, struct dsi_backlight_config *bl)
{ assert(panel && bl); assert(!"non-external WLED registration stub called"); return -EOPNOTSUPP; }
static int dsi_panel_pwm_register(struct dsi_panel *panel)
{ assert(panel); assert(!"non-external PWM registration stub called"); return -EOPNOTSUPP; }
static void dsi_display_mi_notify(struct dsi_display *display, int type, u32 level)
{ assert(display && display->panel->panel_lock.held && type == DSI_DISPLAY_MI_DBV); dbv_events++; last_dbv = level; }
static void sde_vm_lock(struct sde_kms *kms)
{ assert(kms && !kms->held); kms->held = true; kms->locks++; }
static void sde_vm_unlock(struct sde_kms *kms)
{ assert(kms && kms->held); kms->held = false; kms->unlocks++; }
static bool sde_vm_owns_hw(struct sde_kms *kms) { assert(kms && kms->held); return kms->owns_hw; }
static void msm_mode_object_event_notify(struct drm_mode_object *object, struct drm_device *dev,
                                          const struct drm_event *event, const u8 *payload)
{
    assert(object && dev && event && payload);
    if (event->type == DRM_EVENT_DIMMING_BL) {
        assert(event->length == sizeof(last_dimming));
        dimming_events++; memcpy(&last_dimming, payload, sizeof(last_dimming));
    } else {
        assert(event->type == DRM_EVENT_SYS_BACKLIGHT && event->length == sizeof(u32)); sys_events++;
    }
}
static bool msm_property_is_dirty(struct msm_property_info *info, struct msm_property_state *state, int property)
{ assert(info && state && property == CONNECTOR_PROP_DIMMING_BL_LUT); return state->lut_dirty; }
static void *msm_property_get_blob(struct msm_property_info *info, struct msm_property_state *state,
                                  size_t *size, int property)
{ assert(info && state && size && property == CONNECTOR_PROP_DIMMING_BL_LUT); blob_reads++; *size = sizeof(host_dimming_lut); return &host_dimming_lut; }
static int msm_property_pop_dirty(struct msm_property_info *info, struct msm_property_state *state)
{ assert(info && info->property_lock.held && state); return -1; }
static u64 sde_connector_get_property(struct sde_connector_state *state, int property)
{ assert(state && property == CONNECTOR_PROP_LP); assert(!"unrelated LP property path called"); return 0; }
static int _sde_connector_update_power_locked(struct sde_connector *conn)
{ assert(conn && conn->lock.held); assert(!"unrelated power path called"); return -EOPNOTSUPP; }
"""

C_CASES = r"""
static struct device_node node;
static struct dsi_panel panel;
static struct dsi_display display;
static struct dsi_display_mode mode;
static struct dsi_display_mode_priv_info mode_private;
static struct i2c_adapter adapter;
static struct i2c_client client, other_client;
static struct liuqin_backlight fixture_bl;
static struct sde_kms kms;
static struct msm_drm_private drm_private;
static struct drm_device drm_device;
static struct sde_connector conn;
static struct sde_connector_state conn_state;
static struct backlight_device bd;
static int host_set_backlight(struct drm_connector *connector, void *disp, u32 level)
{
    assert(connector == &conn.base && disp == &display);
    callback_calls++; callback_level = level;
    return dsi_display_set_backlight(connector, disp, level);
}
static void host_clear_bus(void)
{
    memset(bus_ops, 0, sizeof(bus_ops)); memset(bus_errors, 0, sizeof(bus_errors));
    memset(bus_commit_errors, 0, sizeof(bus_commit_errors));
    bus_count = delay_count = delay_after_op = 0; delay_low = delay_high = 0;
    error_logs = probe_logs = info_logs = 0; commit_failed_write = false;
    last_error[0] = '\0';
}
static void host_clear_events(void)
{
    dimming_queues = dimming_commands = dimming_events = sys_events = dbv_events = 0;
    callback_calls = blob_reads = 0; callback_level = last_dbv = 0;
}
static void host_set_registers(u8 enable, u16 raw)
{
    client.registers[LIUQIN_BL_ENABLE] = enable;
    client.registers[LIUQIN_BL_LSB] = (raw & 7) | 0xf8;
    client.registers[LIUQIN_BL_MSB] = raw >> 3;
}
static u16 host_register_raw(void)
{ return (client.registers[LIUQIN_BL_MSB] << 3) | (client.registers[LIUQIN_BL_LSB] & 7); }
static u32 host_readback_expected(void)
{
    u16 raw = host_register_raw();
    if (!(client.registers[LIUQIN_BL_ENABLE] & LIUQIN_BL_ENABLE_BIT) || !raw) return 0;
    if (liuqin_bl->applied_valid && raw == liuqin_bl->applied_raw) return liuqin_bl->applied_level;
    return host_stock_inverse[raw];
}
static void host_setup(bool bound)
{
    for (int i = 0; i < devres_count; ++i) assert(!devres[i].live);
    devres_count = allocations = alloc_fail_at = 0;
    memset(&panel, 0, sizeof(panel)); memset(&mode_private, 0, sizeof(mode_private));
    memset(&client, 0, sizeof(client)); memset(&other_client, 0, sizeof(other_client));
    memset(&conn, 0, sizeof(conn)); memset(&conn_state, 0, sizeof(conn_state));
    memset(&kms, 0, sizeof(kms)); memset(&bd, 0, sizeof(bd));
    memset(&liuqin_bl_lock, 0, sizeof(liuqin_bl_lock));
    memset(&host_dimming_lut, 0, sizeof(host_dimming_lut));
    node = (struct device_node){0x004d383150420200ULL, 0};
    panel.name = "host-only-M81"; panel.utils.data = &node; panel.utils.read_u64 = read_panel_id;
    panel.panel_initialized = true;
    panel.bl_config = (struct dsi_backlight_config){.type = DSI_BACKLIGHT_EXTERNAL,
        .bl_max_level = 4095, .brightness_max_level = 4095, .bl_level = 321, .brightness = 321,
        .bl_scale = MAX_BL_SCALE_LEVEL, .bl_scale_sv = MAX_SV_BL_SCALE_LEVEL,
        .dimming_status = DIMMING_ENABLE, .dimming_min_bl = 7};
    mode.priv_info = &mode_private; panel.cur_mode = &mode;
    mode_private.cmd_sets[DSI_CMD_SET_MI_DIMMINGON].count = 1;
    panel.mi.bl_on = true; panel.mi.last_bl_lvl = 321; panel.mi.dimming_delay_ms = 42;
    display.panel = &panel;
    adapter.functionality = I2C_FUNC_SMBUS_BYTE_DATA;
    client.adapter = other_client.adapter = &adapter; client.dev.token = 1; other_client.dev.token = 2;
    client.registers[LIUQIN_BL_DEVICE_ID] = 0xa5;
    other_client.registers[LIUQIN_BL_DEVICE_ID] = 0x13;
    fixture_bl = (struct liuqin_backlight){.client = &client, .applied_valid = true,
        .applied_level = 321, .applied_raw = host_stock_raw[321]};
    liuqin_bl = bound ? &fixture_bl : NULL; client.data = bound ? &fixture_bl : NULL;
    host_set_registers(LIUQIN_BL_ON, host_stock_raw[321]);
    kms.owns_hw = true; drm_private.kms = &kms; drm_device.dev_private = &drm_private;
    conn.base.dev = &drm_device; conn.base.state = &conn_state; conn.base.base.id = 17;
    conn.display = &display; conn.ops.set_backlight = host_set_backlight;
    conn.allow_bl_update = true; conn.dimming_bl_notify_enabled = true;
    conn.bl_scale = MAX_BL_SCALE_LEVEL; conn.bl_scale_sv = MAX_SV_BL_SCALE_LEVEL;
    conn.thermal_max_brightness = 4095; conn.clone_state = SDE_CLONE_CDEV_MAX_STATE;
    conn.bl_applied_brightness = 321; conn.bl_applied_valid = true;
    bd.props.brightness = 2719; bd.props.power = FB_BLANK_UNBLANK; bd.data = &conn;
    panel.bl_config.raw_bd = &bd;
    panel_id_reads = 0; host_clear_bus(); host_clear_events();
}
static void host_assert_unlocked(void)
{
    assert(!liuqin_bl_lock.held && liuqin_bl_lock.locks == liuqin_bl_lock.unlocks);
    assert(!panel.panel_lock.held && panel.panel_lock.locks == panel.panel_lock.unlocks);
    assert(!conn.property_info.property_lock.held);
    assert(conn.property_info.property_lock.locks == conn.property_info.property_lock.unlocks);
    assert(!kms.held && kms.locks == kms.unlocks);
}
static void host_expect_op(int index, enum host_bus_kind kind, u8 reg, u8 value)
{
    assert(index >= 0 && index < bus_count);
    assert(bus_ops[index].client == &client && bus_ops[index].kind == kind && bus_ops[index].reg == reg);
    if (kind == HOST_WRITE) assert(bus_ops[index].value == value);
}
static void host_expect_failed_control(u8 old_enable, u8 attempted, u8 old_lsb, u8 old_msb,
                                       int primary_error, int cleanup_error,
                                       bool primary_committed, bool cleanup_committed)
{
    /* The revised contract is exactly three reads, the failed control write,
     * one OFF cleanup and one discharge delay. No brightness write or retry. */
    assert(primary_error < 0 && cleanup_error <= 0 && bus_count == 5);
    host_expect_op(0, HOST_READ, LIUQIN_BL_ENABLE, 0);
    host_expect_op(1, HOST_READ, LIUQIN_BL_LSB, 0);
    host_expect_op(2, HOST_READ, LIUQIN_BL_MSB, 0);
    host_expect_op(3, HOST_WRITE, LIUQIN_BL_ENABLE, attempted);
    host_expect_op(4, HOST_WRITE, LIUQIN_BL_ENABLE, LIUQIN_BL_OFF);
    assert(bus_ops[3].result == primary_error && bus_ops[4].result == cleanup_error);
    assert(delay_count == 1 && delay_low == 10000 && delay_high == 10010 && delay_after_op == 5);
    assert(client.registers[LIUQIN_BL_LSB] == old_lsb && client.registers[LIUQIN_BL_MSB] == old_msb);
    /* Cleanup failure is not proof of safe-off: both errored writes may or
     * may not have committed, independently. Check the actual fixture state. */
    u8 expected_enable = !cleanup_error || cleanup_committed ? LIUQIN_BL_OFF :
                         (primary_committed ? attempted : old_enable);
    assert(client.registers[LIUQIN_BL_ENABLE] == expected_enable);
}
/* 0: already on/nonzero; 1: initially off/nonzero; 2/3: zero from on/off. */
static u32 host_protocol_setup(int path)
{
    assert(path >= 0 && path <= 3); host_setup(true);
    u8 enable = path == 0 ? 0x6f : (path == 1 || path == 3 ? LIUQIN_BL_OFF : LIUQIN_BL_ON);
    host_set_registers(enable, host_stock_raw[321]);
    panel.mi.bl_on = path == 0 || path == 2;
    return path >= 2 ? 0 : 2719;
}
static int host_first_brightness_step(int path) { return path == 0 ? 4 : 5; }
static void host_success(int path)
{
    u32 level = host_protocol_setup(path); u16 raw = host_stock_raw[level];
    assert(!liuqin_backlight_set(&panel, level));
    assert(fixture_bl.applied_valid && fixture_bl.applied_level == level && fixture_bl.applied_raw == raw);
    host_expect_op(0, HOST_READ, LIUQIN_BL_ENABLE, 0);
    host_expect_op(1, HOST_READ, LIUQIN_BL_LSB, 0);
    host_expect_op(2, HOST_READ, LIUQIN_BL_MSB, 0);
    int next = 3;
    if (path != 0) host_expect_op(next++, HOST_WRITE, LIUQIN_BL_ENABLE, raw ? LIUQIN_BL_ON : LIUQIN_BL_OFF);
    host_expect_op(next++, HOST_WRITE, LIUQIN_BL_LSB, raw & 7);
    host_expect_op(next++, HOST_WRITE, LIUQIN_BL_MSB, raw >> 3);
    assert(bus_count == next && host_register_raw() == raw);
    assert(client.registers[LIUQIN_BL_ENABLE] == (path == 0 ? 0x6f : (raw ? LIUQIN_BL_ON : LIUQIN_BL_OFF)));
    assert(delay_count == (level == 0));
    if (!level) assert(delay_low == 10000 && delay_high == 10010 && delay_after_op == 4);
}
static void host_failure(int path, int primary, int cleanup_mask, bool committed, bool through_sde)
{
    u32 level = host_protocol_setup(path); u16 old_raw = host_register_raw();
    u8 old_enable = client.registers[LIUQIN_BL_ENABLE];
    u8 old_lsb = client.registers[LIUQIN_BL_LSB], old_msb = client.registers[LIUQIN_BL_MSB];
    const int primary_error = -EREMOTEIO;
    int first_brightness = host_first_brightness_step(path);
    assert(primary >= 1 && primary <= first_brightness + 1);
    bool control_failed = path != 0 && primary == 4;
    int cleanups = control_failed ? 1 : (primary >= first_brightness ? 2 + (path == 1) : 0);
    assert(cleanup_mask >= 0 && cleanup_mask < (1 << cleanups));
    bus_errors[primary] = primary_error; commit_failed_write = committed;
    for (int i = 0; i < cleanups; ++i)
        if (cleanup_mask & (1 << i)) bus_errors[primary + i + 1] = -(EIO + i);
    bool old_on = panel.mi.bl_on; u32 old_level = panel.mi.last_bl_lvl;
    int ret;
    if (through_sde) {
        bd.props.brightness = level; conn.unset_bl_level = 777; conn.bl_update_pending = true;
        ret = sde_backlight_device_update_status(&bd);
        assert(callback_calls == 1 && callback_level == level);
        assert(conn.bl_update_pending && conn.unset_bl_level == level);
        assert(!dimming_events && !dimming_queues && !dbv_events);
        assert(panel.mi.bl_on == old_on && panel.mi.last_bl_lvl == old_level);
        assert(conn.bl_applied_brightness == 321);
    } else ret = liuqin_backlight_set(&panel, level);
    assert(ret == primary_error && !fixture_bl.applied_valid);
    assert(fixture_bl.applied_level == 321 && fixture_bl.applied_raw == host_stock_raw[321]);
    assert(bus_count == primary + cleanups && bus_count <= 9);
    assert(delay_count == (control_failed || (path >= 2 && primary > 4)));
    int expected_logs = 0;
    for (int i = 0; i < cleanups; ++i) {
        if (cleanup_mask & (1 << i)) expected_logs++;
        host_expect_op(primary + i, HOST_WRITE,
            control_failed ? LIUQIN_BL_ENABLE : (i == 0 ? LIUQIN_BL_LSB : (i == 1 ? LIUQIN_BL_MSB : LIUQIN_BL_ENABLE)),
            control_failed ? LIUQIN_BL_OFF : (i == 0 ? old_raw & 7 : (i == 1 ? old_raw >> 3 : LIUQIN_BL_OFF)));
    }
    assert(error_logs == expected_logs);
    if (control_failed)
        host_expect_failed_control(old_enable, level ? LIUQIN_BL_ON : LIUQIN_BL_OFF,
                                   old_lsb, old_msb, primary_error, bus_errors[5], committed, committed);
    if (cleanups && !cleanup_mask) assert(host_register_raw() == old_raw);
    if (!control_failed && cleanups && path == 1 && !(cleanup_mask & 4)) assert(client.registers[LIUQIN_BL_ENABLE] == LIUQIN_BL_OFF);
    if (path >= 2 && primary > 4) assert(client.registers[LIUQIN_BL_ENABLE] == LIUQIN_BL_OFF);
    /* Even an incomplete rollback must use subsequent actual register reads. */
    host_clear_bus(); u32 expected = host_readback_expected();
    assert(liuqin_backlight_get(&panel) == (int)expected && bus_count == 3);
}
static void host_control_failure(int path, bool primary_committed, bool cleanup_fails,
                                 bool cleanup_committed, bool timeout_error, bool through_sde)
{
    assert(path >= 1 && path <= 3);
    u32 level = host_protocol_setup(path);
    u8 old_enable = client.registers[LIUQIN_BL_ENABLE];
    u8 old_lsb = client.registers[LIUQIN_BL_LSB], old_msb = client.registers[LIUQIN_BL_MSB];
    bool old_on = panel.mi.bl_on; u32 old_level = panel.mi.last_bl_lvl;
    int primary_error = timeout_error ? -ETIMEDOUT : -EREMOTEIO;
    int cleanup_error = cleanup_fails ? -EIO : 0;
    bus_errors[4] = primary_error; bus_errors[5] = cleanup_error;
    bus_commit_errors[4] = primary_committed; bus_commit_errors[5] = cleanup_committed;
    int ret;
    if (through_sde) {
        bd.props.brightness = level; conn.unset_bl_level = 777; conn.bl_update_pending = true;
        conn.bl_scale_dirty = true;
        ret = sde_backlight_device_update_status(&bd);
        assert(callback_calls == 1 && callback_level == level);
        assert(conn.bl_update_pending && conn.unset_bl_level == level && conn.bl_scale_dirty);
        assert(conn.bl_applied_brightness == 321 && conn.bl_applied_valid);
        assert(sys_events == (level != 0));
    } else {
        ret = liuqin_backlight_set(&panel, level);
        assert(!callback_calls && !sys_events);
    }
    assert(ret == primary_error && !fixture_bl.applied_valid);
    assert(fixture_bl.applied_level == 321 && fixture_bl.applied_raw == host_stock_raw[321]);
    assert(liuqin_bl == &fixture_bl && fixture_bl.client == &client);
    assert(panel.mi.bl_on == old_on && panel.mi.last_bl_lvl == old_level);
    assert(!dimming_events && !dimming_queues && !dimming_commands && !dbv_events && !panel.mi.dimming_work.pending);
    assert(error_logs == (cleanup_fails ? 1 : 0));
    host_expect_failed_control(old_enable, level ? LIUQIN_BL_ON : LIUQIN_BL_OFF,
                               old_lsb, old_msb, primary_error, cleanup_error,
                               primary_committed, cleanup_committed);
    /* A failed/noncommitted cleanup can leave the initial state on. Neither
     * controller get nor SDE get may turn that into a fabricated zero. */
    u32 expected = host_readback_expected(); host_clear_bus();
    assert(liuqin_backlight_get(&panel) == (int)expected && bus_count == 3 && !fixture_bl.applied_valid);
    host_clear_bus();
    assert(sde_backlight_device_get_brightness(&bd) == (int)expected && bus_count == 3 && !fixture_bl.applied_valid);
}
static void host_dump_u32(u32 value)
{
    u8 bytes[] = {value, value >> 8, value >> 16, value >> 24};
    assert(fwrite(bytes, 1, sizeof(bytes), stdout) == sizeof(bytes));
}
static void host_identity(bool rejected)
{
    host_setup(true);
    if (!rejected) {
        const u64 ids[] = {0x004d383150420200ULL, 0x004d383150360200ULL};
        for (size_t i = 0; i < ARRAY_SIZE(ids); ++i) { node.id = ids[i]; assert(liuqin_backlight_supported(&panel)); }
        assert(panel_id_reads == 2 && !bus_count);
        return;
    }
    const u64 ids[] = {0, 0x004d383050420200ULL, 0x004d383150420201ULL, UINT64_MAX};
    for (size_t i = 0; i < ARRAY_SIZE(ids); ++i) {
        node.id = ids[i]; assert(!liuqin_backlight_supported(&panel));
        assert(liuqin_backlight_set(&panel, 17) == -EOPNOTSUPP);
        assert(liuqin_backlight_get(&panel) == -EOPNOTSUPP);
        assert(liuqin_backlight_ready(&panel) == -EOPNOTSUPP);
    }
    node.id = 0x004d383150420200ULL; node.read_error = -ENOENT;
    assert(!liuqin_backlight_supported(&panel)); node.read_error = -EIO;
    assert(!liuqin_backlight_supported(&panel)); node.read_error = 0;
    panel.utils.read_u64 = NULL; assert(!liuqin_backlight_supported(&panel));
    panel.utils.read_u64 = read_panel_id; panel.bl_config.type = DSI_BACKLIGHT_DCS;
    assert(!liuqin_backlight_supported(&panel)); assert(!liuqin_backlight_supported(NULL));
    assert(liuqin_backlight_set(NULL, 5) == -EOPNOTSUPP);
    assert(liuqin_backlight_get(NULL) == -EOPNOTSUPP && !bus_count && fixture_bl.applied_valid);
}
static void host_probe_case(int which)
{
    host_setup(false);
    if (which == 0) {
        const u32 masks[] = {0, I2C_FUNC_SMBUS_READ_BYTE_DATA, I2C_FUNC_SMBUS_WRITE_BYTE_DATA};
        for (size_t i = 0; i < ARRAY_SIZE(masks); ++i) {
            adapter.functionality = masks[i]; assert(liuqin_bl_probe(&client) == -EOPNOTSUPP);
            assert(!allocations && !bus_count && !liuqin_bl && !client.data);
        }
    } else if (which == 1) {
        alloc_fail_at = 1; assert(liuqin_bl_probe(&client) == -ENOMEM);
        assert(allocations == 1 && !bus_count && !liuqin_bl && !client.data);
    } else if (which == 2) {
        bus_errors[1] = -ENXIO; assert(liuqin_bl_probe(&client) == -ENXIO);
        assert(bus_count == 1 && bus_ops[0].reg == LIUQIN_BL_DEVICE_ID && probe_logs == 1);
        assert(!liuqin_bl && !client.data && !info_logs); host_release_devres(&client.dev);
    } else {
        u8 before[256]; memcpy(before, client.registers, sizeof(before));
        assert(!liuqin_bl_probe(&client));
        assert(liuqin_bl && liuqin_bl->client == &client && client.data == liuqin_bl && !liuqin_bl->applied_valid);
        assert(bus_count == 1 && bus_ops[0].reg == LIUQIN_BL_DEVICE_ID && info_logs == 1);
        assert(strstr(last_info, "ID=a5") && !memcmp(before, client.registers, sizeof(before)) && !delay_count);
        if (which == 4) {
            struct liuqin_backlight *owner = liuqin_bl;
            assert(liuqin_bl_probe(&other_client) == -EBUSY);
            assert(liuqin_bl == owner && !other_client.data && bus_count == 2);
            assert(bus_ops[1].reg == LIUQIN_BL_DEVICE_ID && bus_ops[1].client == &other_client);
            host_release_devres(&other_client.dev); host_clear_bus();
            liuqin_bl_remove(&other_client); assert(liuqin_bl == owner && !bus_count);
        }
        host_clear_bus(); liuqin_bl_remove(&client);
        assert(!liuqin_bl && bus_count == 6 && !host_register_raw());
        assert(client.registers[LIUQIN_BL_ENABLE] == LIUQIN_BL_OFF && delay_count == 1);
        host_clear_bus(); liuqin_bl_remove(&client); assert(!bus_count);
        host_release_devres(&client.dev); client.data = NULL;
    }
}
static void host_remove_failure(int step, int cleanup_mask)
{
    host_setup(false); assert(!liuqin_bl_probe(&client)); host_clear_bus();
    u8 old_enable = client.registers[LIUQIN_BL_ENABLE];
    u8 old_lsb = client.registers[LIUQIN_BL_LSB], old_msb = client.registers[LIUQIN_BL_MSB];
    assert(step >= 1 && step <= 6); int cleanups = step == 4 ? 1 : (step >= 5 ? 2 : 0);
    assert(cleanup_mask >= 0 && cleanup_mask < (1 << cleanups));
    bus_errors[step] = -ETIMEDOUT;
    for (int i = 0; i < cleanups; ++i) if (cleanup_mask & (1 << i)) bus_errors[step + i + 1] = -EIO;
    liuqin_bl_remove(&client);
    assert(!liuqin_bl && bus_count == step + cleanups && bus_count <= 8 && error_logs >= 1);
    int expected_logs = 1;
    for (int i = 0; i < cleanups; ++i) {
        if (cleanup_mask & (1 << i)) expected_logs++;
        host_expect_op(step + i, HOST_WRITE,
                       step == 4 ? LIUQIN_BL_ENABLE : (i == 0 ? LIUQIN_BL_LSB : LIUQIN_BL_MSB),
                       step == 4 ? LIUQIN_BL_OFF : (i == 0 ? old_lsb & 7 : old_msb));
    }
    assert(error_logs == expected_logs);
    char expected_error[256];
    snprintf(expected_error, sizeof(expected_error), "KTZ8866 shutdown failed: %d\n", -ETIMEDOUT);
    assert(!strcmp(last_error, expected_error));
    assert(delay_count == (step >= 4));
    if (step == 4)
        host_expect_failed_control(old_enable, LIUQIN_BL_OFF, old_lsb, old_msb,
                                   -ETIMEDOUT, bus_errors[5], false, false);
    else if (step >= 5)
        assert(delay_low == 10000 && delay_high == 10010 && delay_after_op == 4);
    host_release_devres(&client.dev); client.data = NULL;
    assert(liuqin_backlight_ready(&panel) == -EPROBE_DEFER && liuqin_backlight_get(&panel) == -ENODEV);
}
static void host_remove_control_failure(bool initially_off, bool primary_committed,
                                        bool cleanup_fails, bool cleanup_committed)
{
    host_setup(false);
    host_set_registers(initially_off ? LIUQIN_BL_OFF : LIUQIN_BL_ON, host_stock_raw[321]);
    assert(!liuqin_bl_probe(&client)); struct liuqin_backlight *owner = liuqin_bl; host_clear_bus();
    u8 old_enable = client.registers[LIUQIN_BL_ENABLE];
    u8 old_lsb = client.registers[LIUQIN_BL_LSB], old_msb = client.registers[LIUQIN_BL_MSB];
    int cleanup_error = cleanup_fails ? -EIO : 0;
    bus_errors[4] = -ETIMEDOUT; bus_errors[5] = cleanup_error;
    bus_commit_errors[4] = primary_committed; bus_commit_errors[5] = cleanup_committed;
    liuqin_bl_remove(&client);
    host_expect_failed_control(old_enable, LIUQIN_BL_OFF, old_lsb, old_msb,
                               -ETIMEDOUT, cleanup_error, primary_committed, cleanup_committed);
    assert(!liuqin_bl && client.data == owner && owner->client == &client);
    assert(error_logs == 1 + (cleanup_fails ? 1 : 0));
    char expected_error[256];
    snprintf(expected_error, sizeof(expected_error), "KTZ8866 shutdown failed: %d\n", -ETIMEDOUT);
    assert(!strcmp(last_error, expected_error));
    assert(!callback_calls && !dimming_events && !dimming_queues && !dbv_events);
    host_release_devres(&client.dev); client.data = NULL; host_clear_bus();
    assert(liuqin_backlight_ready(&panel) == -EPROBE_DEFER && liuqin_backlight_get(&panel) == -ENODEV);
    assert(liuqin_backlight_set(&panel, 0) == -ENODEV && !bus_count);
}
static void host_get_failure(int step)
{
    host_setup(true); bus_errors[step] = -ETIMEDOUT;
    assert(liuqin_backlight_get(&panel) == -ETIMEDOUT && bus_count == step);
    for (int i = 0; i < bus_count; ++i) assert(bus_ops[i].kind == HOST_READ);
    host_clear_bus(); bus_errors[step] = -ENXIO;
    assert(sde_backlight_device_get_brightness(&bd) == -ENXIO && bus_count == step);
    host_clear_bus(); u8 enable = 0xaa; u16 raw = 0xbeef; bus_errors[step] = -EIO;
    mutex_lock(&liuqin_bl_lock); assert(liuqin_bl_read(&fixture_bl, &enable, &raw) == -EIO); mutex_unlock(&liuqin_bl_lock);
    assert(enable == 0xaa && raw == 0xbeef && bus_count == step);
}
static void host_sde_deferred(bool zero, bool fail)
{
    host_setup(true); bd.props.brightness = zero ? 0 : 2719;
    conn.allow_bl_update = false;
    assert(!sde_backlight_device_update_status(&bd));
    assert(conn.bl_update_pending && conn.unset_bl_level == (zero ? 0U : 2719U));
    assert(!bus_count && !callback_calls && !dimming_events && !dimming_queues);
    conn.allow_bl_update = true; conn.bl_scale_dirty = true;
    if (fail) bus_errors[1] = -EIO;
    int ret = _sde_connector_update_dirty_properties(&conn.base);
    assert(ret == (fail ? -EIO : 0));
    assert(callback_calls == 1 && callback_level == (zero ? 0U : 2719U));
    if (fail) {
        assert(conn.bl_scale_dirty && conn.bl_update_pending && conn.unset_bl_level == (zero ? 0U : 2719U));
        assert(!dimming_events && !dimming_queues && !dbv_events && !fixture_bl.applied_valid);
        assert(panel.mi.bl_on && panel.mi.last_bl_lvl == 321);
    } else {
        assert(!conn.bl_scale_dirty && !conn.bl_update_pending && !conn.unset_bl_level && dimming_events == 1);
        assert(fixture_bl.applied_valid && fixture_bl.applied_level == (zero ? 0U : 2719U));
        assert(host_register_raw() == host_stock_raw[zero ? 0 : 2719]);
    }
}
static void host_sde_lut(int which)
{
    host_setup(true); conn_state.property_state.lut_dirty = true;
    conn.bl_update_pending = which != 4; conn.unset_bl_level = which >= 2 ? 0 : 321;
    if (which == 1 || which == 4 || which == 5) bus_errors[1] = -EIO;
    if (which == 3) conn.allow_bl_update = false;
    int ret = _sde_connector_update_dimming_bl_lut(&conn, &conn_state);
    if (which == 0) {
        assert(!ret && !conn.bl_update_pending && !conn.unset_bl_level && callback_calls == 1);
    } else if (which == 1) {
        assert(ret == -EIO && conn.bl_update_pending && conn.unset_bl_level == 321);
        assert(!dimming_events && !dimming_queues && !dbv_events && !fixture_bl.applied_valid);
    } else if (which == 2) {
        assert(!ret);
        /* A successful old-level LUT apply may not falsely consume pending 0. */
        assert((conn.bl_update_pending && conn.unset_bl_level == 0) ||
               (!host_register_raw() && !panel.mi.bl_on && panel.mi.last_bl_lvl == 0));
    } else if (which == 3) {
        assert(!ret && !callback_calls && !bus_count);
        assert(conn.bl_update_pending && conn.unset_bl_level == 0 && !dimming_events);
    } else if (which == 4) {
        assert(ret == -EIO && conn.bl_update_pending && conn.unset_bl_level == 321);
        assert(!dimming_events && !dimming_queues && !dbv_events && !fixture_bl.applied_valid);
    } else {
        assert(which == 5 && ret == -EIO && conn.bl_update_pending && conn.unset_bl_level == 0);
        assert(!dimming_events && !dimming_queues && !dbv_events && !fixture_bl.applied_valid);
    }
}
static void host_sde_blocked_scale(bool zero, bool dirty_path)
{
    host_setup(true); conn.allow_bl_update = false;
    conn.bl_update_pending = true; conn.unset_bl_level = zero ? 0 : 2719;
    conn.bl_scale_dirty = true;
    int ret = dirty_path ? _sde_connector_update_dirty_properties(&conn.base) :
                          _sde_connector_update_bl_scale(&conn);
    assert(!ret && conn.bl_update_pending && conn.unset_bl_level == (zero ? 0U : 2719U));
    assert(!bus_count && !callback_calls && !dimming_events && !dimming_queues && !dbv_events);
    assert(panel.mi.bl_on && panel.mi.last_bl_lvl == 321);
    conn.allow_bl_update = true;
    assert(!_sde_connector_update_dirty_properties(&conn.base));
    assert(callback_calls == 1 && callback_level == (zero ? 0U : 2719U));
    assert(!conn.bl_update_pending && !conn.unset_bl_level && !conn.bl_scale_dirty);
    assert(host_register_raw() == host_stock_raw[zero ? 0 : 2719]);
}
static void host_display_scaling_edges(void)
{
    /* 4095 * 262140 = 1073463300 fits u32. 16385 * 262140 exceeds
     * UINT32_MAX; the oversized pre-clamp level distinguishes the old
     * truncated multiplication (2) from the correct saturated result. */
    const struct {u32 request, scale, sv, expected;} cases[] = {
        {4095, 1024, 262140, 4095},
        {16385, 1024, 262140, 4095},
        {4194304, 1024, 65535, 4095},
        {UINT32_MAX, 1024, 262140, 4095},
        {4095, 512, 32767, 1023},
        {4095, 1, 65535, 3},
        {2047, 1024, 262140, 4095},
        {1, 1024, 262140, 4},
        {4095, 1024, 0, 0},
        {4095, 0, 262140, 0},
    };
    for (size_t i = 0; i < ARRAY_SIZE(cases); ++i) {
        host_setup(true); panel.bl_config.bl_scale = cases[i].scale; panel.bl_config.bl_scale_sv = cases[i].sv;
        assert(!dsi_display_set_backlight(&conn.base, &display, cases[i].request));
        assert(fixture_bl.applied_valid && fixture_bl.applied_level == cases[i].expected);
        assert(host_register_raw() == host_stock_raw[cases[i].expected] && last_dbv == cases[i].expected);
        host_assert_unlocked();
    }
}
static void host_display_lut_boundaries(int which)
{
    host_setup(true); panel.bl_config.dimming_bl_lut = &host_dimming_lut;
    host_dimming_lut.length = UINT32_MAX;
    if (which == 0) {
        /* A lying length must not authorize an index at/past the array end. */
        const u32 indices[] = {8192, 8193, 16380, 65535, UINT32_MAX};
        for (size_t i = 0; i < ARRAY_SIZE(indices); ++i) {
            host_clear_bus(); assert(!dsi_display_set_backlight(&conn.base, &display, indices[i]));
            assert(fixture_bl.applied_level == 4095 && host_register_raw() == 2047);
        }
    } else if (which == 1) {
        host_dimming_lut.length = DIMMING_BL_LUT_LEN;
        host_dimming_lut.mapped_bl[8191] = 1234;
        assert(!dsi_display_set_backlight(&conn.base, &display, 8191));
        assert(fixture_bl.applied_level == 1234 && host_register_raw() == host_stock_raw[1234]);
        host_clear_bus(); host_dimming_lut.length = 8191;
        assert(!dsi_display_set_backlight(&conn.base, &display, 8191));
        assert(fixture_bl.applied_level == 4095);
    } else if (which == 2) {
        host_dimming_lut.length = 2048; host_dimming_lut.mapped_bl[2047] = 222;
        assert(!dsi_display_set_backlight(&conn.base, &display, 2047)); assert(fixture_bl.applied_level == 222);
        host_clear_bus(); assert(!dsi_display_set_backlight(&conn.base, &display, 2048));
        assert(fixture_bl.applied_level == 2048);
        host_clear_bus(); host_dimming_lut.length = 0;
        assert(!dsi_display_set_backlight(&conn.base, &display, 2047)); assert(fixture_bl.applied_level == 2047);
    } else {
        host_dimming_lut.mapped_bl[2047] = 1; panel.bl_config.bl_min_level = 17;
        assert(!dsi_display_set_backlight(&conn.base, &display, 2047)); assert(fixture_bl.applied_level == 17);
        host_clear_bus(); host_dimming_lut.mapped_bl[2047] = 0;
        assert(!dsi_display_set_backlight(&conn.base, &display, 2047)); assert(!fixture_bl.applied_level && !host_register_raw());
        host_clear_bus(); host_dimming_lut.mapped_bl[2047] = UINT32_MAX;
        assert(!dsi_display_set_backlight(&conn.base, &display, 2047)); assert(fixture_bl.applied_level == 4095);
        host_clear_bus(); host_dimming_lut.mapped_bl[2047] = 123;
        panel.mi.doze = true; mode_private.cmd_sets[DSI_CMD_SET_MI_DOZE_LBM].count = 1;
        assert(!dsi_display_set_backlight(&conn.base, &display, 2047)); assert(fixture_bl.applied_level == 2047);
    }
}
int main(int argc, char **argv)
{
    assert(argc == 2); const char *test = argv[1];
    int a, b, c, d, e;
    if (!strcmp(test, "lut-bytes")) {
        for (size_t i = 0; i < ARRAY_SIZE(liuqin_bl_lut); ++i) host_dump_u32(liuqin_bl_lut[i]); return 0;
    } else if (!strcmp(test, "mapping-bytes")) {
        for (u32 i = 0; i < 4096; ++i) host_dump_u32(liuqin_bl_raw(i)); return 0;
    } else if (!strcmp(test, "inverse-bytes")) {
        for (u32 i = 0; i <= UINT16_MAX; ++i) host_dump_u32(liuqin_bl_level_from_raw(i)); return 0;
    } else if (sscanf(test, "success-%d", &a) == 1) host_success(a);
    else if (sscanf(test, "failure-%d-%d-%d-%d", &a, &b, &c, &d) == 4) host_failure(a, b, c, d, false);
    else if (sscanf(test, "sde-failure-%d-%d-%d-%d", &a, &b, &c, &d) == 4) host_failure(a, b, c, d, true);
    else if (sscanf(test, "control-failure-%d-%d-%d-%d-%d", &a, &b, &c, &d, &e) == 5) host_control_failure(a, b, c, d, e, false);
    else if (sscanf(test, "sde-control-failure-%d-%d-%d-%d-%d", &a, &b, &c, &d, &e) == 5) host_control_failure(a, b, c, d, e, true);
    else if (sscanf(test, "probe-%d", &a) == 1) host_probe_case(a);
    else if (sscanf(test, "remove-failure-%d-%d", &a, &b) == 2) host_remove_failure(a, b);
    else if (sscanf(test, "remove-control-failure-%d-%d-%d-%d", &a, &b, &c, &d) == 4) host_remove_control_failure(a, b, c, d);
    else if (sscanf(test, "get-failure-%d", &a) == 1) host_get_failure(a);
    else if (sscanf(test, "sde-deferred-%d-%d", &a, &b) == 2) host_sde_deferred(a, b);
    else if (sscanf(test, "sde-lut-%d", &a) == 1) host_sde_lut(a);
    else if (sscanf(test, "sde-blocked-scale-%d-%d", &a, &b) == 2) host_sde_blocked_scale(a, b);
    else if (sscanf(test, "display-lut-boundaries-%d", &a) == 1) host_display_lut_boundaries(a);
    else if (!strcmp(test, "display-scaling-edges")) host_display_scaling_edges();
    else if (!strcmp(test, "identity-supported")) host_identity(false);
    else if (!strcmp(test, "identity-rejected")) host_identity(true);
    else if (!strcmp(test, "all-levels-programmed")) {
        for (u32 level = 0; level < 4096; ++level) {
            host_setup(true); assert(!liuqin_backlight_set(&panel, level));
            assert(fixture_bl.applied_valid && fixture_bl.applied_level == level && host_register_raw() == host_stock_raw[level]);
            assert(bus_count == (host_stock_raw[level] ? 5 : 6)); host_assert_unlocked();
        }
    } else if (!strcmp(test, "all-raw-readbacks")) {
        host_setup(true); fixture_bl.applied_valid = false;
        for (u32 raw = 0; raw <= 2047; ++raw) {
            host_set_registers(LIUQIN_BL_ON, raw); host_clear_bus();
            assert(liuqin_backlight_get(&panel) == (int)host_stock_inverse[raw] && bus_count == 3);
            host_set_registers(LIUQIN_BL_OFF, raw); host_clear_bus();
            assert(liuqin_backlight_get(&panel) == 0 && bus_count == 3);
        }
    } else if (!strcmp(test, "get-cache-is-verified")) {
        host_setup(true); assert(!liuqin_backlight_set(&panel, 2048)); host_clear_bus();
        assert(liuqin_backlight_get(&panel) == 2048 && bus_count == 3);
        host_set_registers(LIUQIN_BL_ON, 107); host_clear_bus();
        assert(liuqin_backlight_get(&panel) == (int)host_stock_inverse[107] && bus_count == 3);
        host_set_registers(LIUQIN_BL_OFF, fixture_bl.applied_raw); host_clear_bus();
        assert(liuqin_backlight_get(&panel) == 0 && bus_count == 3);
        host_set_registers(LIUQIN_BL_ON, 0); host_clear_bus();
        assert(liuqin_backlight_get(&panel) == 0 && bus_count == 3);
    } else if (!strcmp(test, "all-control-byte-readbacks")) {
        host_setup(true); fixture_bl.applied_valid = false;
        for (u32 enable = 0; enable <= UINT8_MAX; ++enable) {
            host_set_registers(enable, 2047); host_clear_bus();
            assert(liuqin_backlight_get(&panel) == (enable & LIUQIN_BL_ENABLE_BIT ? (int)host_stock_inverse[2047] : 0));
            assert(bus_count == 3);
        }
    } else if (!strcmp(test, "down-refuses-nonzero-allows-zero")) {
        host_setup(true); panel.panel_initialized = false;
        assert(liuqin_backlight_set(&panel, 2719) == -EHOSTDOWN && !bus_count && fixture_bl.applied_valid);
        assert(!liuqin_backlight_set(&panel, 0));
        assert(!host_register_raw() && client.registers[LIUQIN_BL_ENABLE] == LIUQIN_BL_OFF && fixture_bl.applied_valid);
    } else if (!strcmp(test, "invalid-levels")) {
        host_setup(true); const u32 levels[] = {4096, 4097, 8192, 0x7fffffff, 0x80000000, UINT32_MAX};
        for (size_t i = 0; i < ARRAY_SIZE(levels); ++i) {
            assert(liuqin_bl_raw(levels[i]) == -EINVAL && liuqin_backlight_set(&panel, levels[i]) == -EINVAL);
            assert(!bus_count && fixture_bl.applied_valid && fixture_bl.applied_level == 321);
        }
    } else if (!strcmp(test, "no-controller-and-ready")) {
        host_setup(false);
        assert(liuqin_backlight_ready(&panel) == -EPROBE_DEFER && dsi_panel_bl_register(&panel) == -EPROBE_DEFER);
        assert(liuqin_backlight_set(&panel, 17) == -ENODEV && liuqin_backlight_set(&panel, 0) == -ENODEV);
        assert(liuqin_backlight_get(&panel) == -ENODEV && !bus_count);
        assert(!liuqin_bl_probe(&client)); assert(!dsi_panel_bl_register(&panel));
        liuqin_bl_remove(&client); host_release_devres(&client.dev); client.data = NULL;
    } else if (!strcmp(test, "registration-ownership")) {
        host_setup(false);
        assert(!strcmp(liuqin_bl_driver.driver.name, "liuqin-ktz8866"));
        assert(liuqin_bl_driver.driver.suppress_bind_attrs && liuqin_bl_driver.probe == liuqin_bl_probe && liuqin_bl_driver.remove == liuqin_bl_remove);
        assert(!strcmp(liuqin_bl_driver.driver.of_match_table[0].compatible, "ktz,ktz8866"));
        driver_add_error = -EIO; assert(liuqin_backlight_register() == -EIO && !registered_driver);
        driver_add_error = 0; assert(!liuqin_backlight_register() && registered_driver == &liuqin_bl_driver);
        liuqin_backlight_unregister(); assert(!registered_driver && driver_adds == 2 && driver_dels == 1 && !bus_count);
    } else if (!strcmp(test, "panel-external-success-and-failure")) {
        host_protocol_setup(1); assert(!dsi_panel_set_backlight(&panel, 2719));
        assert(panel.mi.bl_on && panel.mi.last_bl_lvl == 2719 && dimming_queues == 1);
        assert(panel.mi.dimming_work.pending && panel.mi.dimming_work.delay == 42);
        host_clear_bus(); host_clear_events(); bus_errors[5] = -EIO;
        assert(dsi_panel_set_backlight(&panel, 0) == -EIO);
        assert(panel.mi.bl_on && panel.mi.last_bl_lvl == 2719 && !dimming_queues && !fixture_bl.applied_valid);
    } else if (!strcmp(test, "dimming-queue-guards")) {
        host_setup(true); panel.mi.bl_on = false;
        panel.cur_mode = NULL; dsi_panel_mi_external_backlight_done(&panel, 2719); assert(!dimming_queues);
        panel.cur_mode = &mode; mode.priv_info = NULL; panel.mi.bl_on = false;
        dsi_panel_mi_external_backlight_done(&panel, 2719); assert(!dimming_queues);
        mode.priv_info = &mode_private; mode_private.cmd_sets[DSI_CMD_SET_MI_DIMMINGON].count = 0; panel.mi.bl_on = false;
        dsi_panel_mi_external_backlight_done(&panel, 2719); assert(!dimming_queues);
        mode_private.cmd_sets[DSI_CMD_SET_MI_DIMMINGON].count = 1; panel.mi.bl_on = false;
        dsi_panel_mi_external_backlight_done(&panel, 2719); assert(dimming_queues == 1);
        dsi_panel_mi_external_backlight_done(&panel, 3000); assert(dimming_queues == 1);
        dsi_panel_mi_external_backlight_done(&panel, 0); assert(!panel.mi.bl_on && !panel.mi.last_bl_lvl && dimming_queues == 1);
    } else if (!strcmp(test, "dimming-worker-guards")) {
        host_setup(true);
        for (int mask = 0; mask < 16; ++mask) {
            panel.panel_initialized = !(mask & 1); panel.mi.doze = !!(mask & 2);
            panel.mi.lhbm_nits = mask & 4; panel.mi.hbm_active = !!(mask & 8); dimming_commands = 0;
            dsi_panel_mi_dimming_work(&panel.mi.dimming_work.work);
            assert(dimming_commands == (mask == 0)); host_assert_unlocked();
        }
    } else if (!strcmp(test, "sde-vm-zero-pending")) {
        host_setup(true); bd.props.brightness = 0; kms.owns_hw = false;
        assert(sde_backlight_device_update_status(&bd) == -EAGAIN);
        assert(conn.bl_update_pending && !conn.unset_bl_level && !bus_count && !callback_calls && !dimming_events);
    } else if (!strcmp(test, "sde-missing-callback-zero-pending")) {
        host_setup(true); bd.props.brightness = 0; conn.ops.set_backlight = NULL;
        assert(sde_backlight_device_update_status(&bd) == -EOPNOTSUPP);
        assert(conn.bl_update_pending && !conn.unset_bl_level && !bus_count && !dimming_events);
    } else if (!strcmp(test, "sde-missing-kms")) {
        host_setup(true); conn.base.dev = NULL;
        assert(sde_backlight_device_update_status(&bd) == -EINVAL && !bus_count && !callback_calls);
    } else if (!strcmp(test, "sde-success-and-hardware-get")) {
        host_protocol_setup(1); bd.props.brightness = 2719;
        assert(!sde_backlight_device_update_status(&bd));
        assert(conn.bl_applied_valid && conn.bl_applied_brightness == 2719 && !conn.bl_update_pending);
        assert(dimming_events == 1 && dimming_queues == 1 && dbv_events == 1 && sys_events == 1);
        assert(last_dimming.brightness == 2719 && last_dbv == 2719);
        host_clear_bus(); conn.bl_applied_brightness = 0;
        assert(sde_backlight_device_get_brightness(&bd) == 2719 && bus_count == 3);
        fixture_bl.applied_valid = false; host_set_registers(LIUQIN_BL_ON, 107); host_clear_bus();
        assert(sde_backlight_device_get_brightness(&bd) == (int)host_stock_inverse[107] && bus_count == 3);
    } else if (!strcmp(test, "sde-generic-readback-is-not-fabricated")) {
        host_setup(true); panel.bl_config.type = DSI_BACKLIGHT_DCS; conn.bl_applied_valid = false;
        assert(sde_backlight_device_get_brightness(&bd) == -ENODATA && !bus_count);
        conn.bl_applied_valid = true; conn.bl_applied_brightness = 123;
        assert(sde_backlight_device_get_brightness(&bd) == 123 && !bus_count);
    } else if (!strcmp(test, "sde-power-and-blank-force-zero")) {
        for (int which = 0; which < 3; ++which) {
            host_setup(true);
            if (which == 0) bd.props.power = FB_BLANK_POWERDOWN;
            if (which == 1) bd.props.state = BL_CORE_FBBLANK;
            if (which == 2) bd.props.state = BL_CORE_SUSPENDED;
            assert(!sde_backlight_device_update_status(&bd));
            assert(callback_level == 0 && !host_register_raw() && !sys_events && dimming_events == 1);
        }
    } else if (!strcmp(test, "sde-ui-thermal-clone-caps")) {
        host_setup(true); bd.props.brightness = 5000;
        assert(!sde_backlight_device_update_status(&bd) && callback_level == 4095);
        host_clear_bus(); conn.thermal_max_brightness = 1000;
        assert(!sde_backlight_device_update_status(&bd) && callback_level == 1000);
        host_clear_bus(); conn.clone_cdev = (struct thermal_cooling_device *)&conn; conn.clone_state = 10;
        assert(!sde_backlight_device_update_status(&bd) && callback_level == 204);
        host_clear_bus(); panel.bl_config.brightness_max_level = 8192; conn.thermal_max_brightness = 8192;
        conn.clone_cdev = NULL; bd.props.brightness = 1;
        assert(!sde_backlight_device_update_status(&bd) && callback_level == 1);
    } else if (!strcmp(test, "display-two-scale-and-readback-units")) {
        host_setup(true); panel.bl_config.brightness_max_level = 2047; bd.props.brightness = 2047;
        conn.bl_scale = 512; conn.bl_scale_sv = MAX_SV_BL_SCALE_LEVEL;
        assert(!_sde_connector_update_bl_scale(&conn));
        assert(fixture_bl.applied_level == 160 && host_register_raw() == host_stock_raw[160]);
        panel.bl_config.bl_scale_sv = MAX_SV_BL_SCALE_LEVEL / 2;
        assert(!dsi_display_set_backlight(&conn.base, &display, 4095));
        assert(fixture_bl.applied_level == 1023 && host_register_raw() == host_stock_raw[1023]);
        host_clear_bus(); assert(sde_backlight_device_get_brightness(&bd) == 511 && bus_count == 3);
    } else if (!strcmp(test, "display-down-does-not-publish")) {
        host_setup(true); panel.panel_initialized = false;
        assert(dsi_display_set_backlight(&conn.base, &display, 2719) < 0);
        assert(!bus_count && !dbv_events && !dimming_queues && panel.bl_config.bl_level == 321);
    } else if (!strcmp(test, "external-handoff-hardware-read")) {
        host_setup(true); fixture_bl.applied_valid = false; host_set_registers(LIUQIN_BL_ON, 107);
        dsi_panel_bl_handoff(&panel);
        assert(panel.bl_config.bl_level == host_stock_inverse[107] && bus_count == 3);
    } else if (!strcmp(test, "external-handoff-read-error-not-published")) {
        host_setup(true); panel.bl_config.bl_level = 2719; bus_errors[1] = -EIO;
        dsi_panel_bl_handoff(&panel);
        assert(panel.bl_config.bl_level == 2719 && bus_count == 1);
    } else assert(!"unknown host case");
    host_assert_unlocked();
    for (int i = 0; i < devres_count; ++i) assert(!devres[i].live);
    puts("ok"); return 0;
}
"""
