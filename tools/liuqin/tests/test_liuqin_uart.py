#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-only
"""ASan/UBSan tests of extracted production UART C, with RAM-only API shims.

No tty, device, firmware, real IRQ, DMA, clock rate, or kernel build is used.
The shims model API ownership and inject failures, not the driver's algorithm.
GENI wrapper/ICC acquisition and serial-core internals are explicit boundaries;
UART functions, common clock unwind and ICC enable/disable loops are extracted.
"""
import argparse
import hashlib
import json
import os
from pathlib import Path
import re
import unittest

from qseecom_test_support import KERNEL, NativeTest, production_function

UART = KERNEL / "drivers/tty/serial/msm_geni_serial.c"
SOURCE = UART
GENI = KERNEL / "drivers/soc/qcom/qcom-geni-se.c"
COMMON = KERNEL / "include/linux/qcom-geni-se-common.h"
GENI_HEADER = KERNEL / "include/linux/soc/qcom/geni-se.h"
PASS03_SHA256 = "c7d97d2244ff30cba560d2b1f042517d56fb774472d88f6aebbec165d3c1a03c"


def declaration(text, signature):
    start = text.index(signature)
    return text[start:text.index("};", start) + 2] + "\n"


def macro(text, name):
    match = re.search(r"^#define\s+" + re.escape(name) + r"\s+[^\n]+", text, re.M)
    if not match:
        raise AssertionError("missing production macro " + name)
    return match.group(0) + "\n"


SHIM = r"""
#include <assert.h>
#include <errno.h>
#include <limits.h>
#include <stdbool.h>
#include <stdint.h>
#include <stddef.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <stdarg.h>
typedef uint32_t u32;
typedef uint8_t u8;
typedef uint64_t dma_addr_t;
typedef struct { int value; } atomic_t;
typedef struct { bool initialized; } spinlock_t;
struct completion { bool initialized; };
struct work_struct { bool initialized; };
struct delayed_work { struct work_struct work; bool pending; };
struct workqueue_struct { bool live, allocated; int destroys; };
struct wakeup_source { bool live, active; int unregisters; };
struct pinctrl_state { int index; };
struct pinctrl { struct pinctrl_state *state; };
struct clk { int refs, prepares, index; };
struct icc_path { int refs, index; bool enabled; unsigned avg_bw, peak_bw; };
struct device_node {
    int alias;
    bool console, own_clocks, auto_disable, wake_byte, ignore_children;
};
struct action { void (*release)(void *); void *value; };
struct device {
    struct device_node *of_node;
    struct device *parent;
    void *drvdata;
    int refs, attrs;
    struct action actions[64];
    int action_count;
    struct {
        atomic_t usage_count;
        int disable_depth;
        bool suspended, runtime_auto, autosuspend;
    } power;
};
struct platform_device { struct device dev; int id; };
struct mutex { bool held; };
struct tty_port { void *tty; struct mutex mutex; };
struct uart_state { struct tty_port port; };
struct console { int unused; };
struct uart_driver { struct console *cons; };
struct uart_port {
    /* This field's unsigned type is checked against serial_core.h in Python. */
    unsigned int irq, line, fifosize;
    unsigned char *membase;
    uint64_t mapbase;
    struct device *dev;
    void *private_data;
    struct uart_state *state;
    struct console *cons;
    spinlock_t lock;
    bool suspended;
};
struct resource { uint64_t start, end; };
struct dentry { bool live; };
struct ktermios { int unused; };
struct uart_gsi { void *rx_c, *tx_c; }; /* DMA provider layout is not tested. */
struct kpi_time { unsigned int len; unsigned long long time_stamp; };
struct device_attribute { int unused; };
struct of_device_id { const char *compatible; const void *data; };
struct geni_wrapper { struct device *dev; };

#define __iomem
#define EPROBE_DEFER 517
#define IS_ENABLED(x) (x)
#define CONFIG_SERIAL_MSM_GENI_HALF_SAMPLING 0
#define ARRAY_SIZE(a) (sizeof(a) / sizeof((a)[0]))
#define BIT(x) (1U << (x))
#define ERR_PTR(e) ((void *)(intptr_t)(e))
#define PTR_ERR(p) ((long)(intptr_t)(p))
#define IS_ERR(p) ((uintptr_t)(p) >= (uintptr_t)-4095)
#define IS_ERR_OR_NULL(p) (!(p) || IS_ERR(p))
#define container_of(p, t, m) ((t *)((char *)(p) - offsetof(t, m)))
#define GET_DEV_PORT(p) container_of(p, struct msm_geni_serial_port, uport)
#define unlikely(x) (x)
#define likely(x) (x)
#define dev_err(...) ((void)0)
#define dev_err_ratelimited(...) ((void)0)
#define dev_info(...) ((void)0)
#define dev_dbg(...) ((void)0)
#define dev_warn(...) ((void)0)
#define pr_info(...) ((void)0)
#define UART_LOG_DBG(...) ((void)0)
#define IPC_LOG_MSG(...) ((void)0)
#define GFP_KERNEL 0
#define WQ_UNBOUND 1
#define WQ_HIGHPRI 2
#define IORESOURCE_MEM 1
#define IRQ_NOAUTOEN 1
#define IRQF_TRIGGER_HIGH 2
#define IRQF_TRIGGER_FALLING 4
#define IRQF_ONESHOT 8
#define GENI_DEFAULT_BW 1000
#define APPS_PROC_TO_QUP_VOTE 1000
#define UART_PM_STATE_ON 0
#define UART_PM_STATE_OFF 3
#define UART_PM_STATE_UNDEFINED (-1)
#define DMA_TO_DEVICE 1
#define msecs_to_jiffies(x) (x)
#define INIT_WORK(w, fn) ((w)->initialized = true)
#define INIT_DELAYED_WORK(w, fn) ((w)->work.initialized = true)
#define mb() ((void)0)
#define udelay(x) ((void)0)
#define usleep_range(a, b) ((void)0)

static struct device_attribute dev_attr_hs_uart_version, dev_attr_hs_uart_operation;
static struct device_attribute dev_attr_loopback, dev_attr_xfer_mode, dev_attr_ver_info;
static struct device_attribute dev_attr_capture_kpi;
static struct console console;
static struct uart_driver hs_driver, console_driver = { .cons = &console };
static const struct of_device_id msm_geni_device_tbl[] = {
    { "qcom,msm-geni-serial-hs", &hs_driver },
    { "qcom,msm-geni-console", &console_driver }, { NULL, NULL }
};
static const char * const icc_path_names[] = { "qup-core", "qup-config", "qup-memory" };
static bool con_enabled;
static unsigned char uart_line_id;
"""


APIS = r"""
static struct msm_geni_serial_port msm_geni_console_port;
static struct msm_geni_serial_port msm_geni_serial_ports[GENI_UART_NR_PORTS];
static struct platform_device engine, wrapper, other_engine;
static struct device soc;
static struct device_node node, wrapper_node, other_node;
static struct geni_wrapper wrapper_data;
static struct uart_state states[GENI_UART_NR_PORTS];
static struct clk clks[3];
static struct icc_path paths[GENI_UART_NR_PORTS][3];
static struct workqueue_struct queues[24];
static struct wakeup_source wake_sources[GENI_UART_NR_PORTS];
static struct pinctrl pins[GENI_UART_NR_PORTS];
static struct pinctrl_state pin_states[4];
static struct resource mmio_resource = { .start = 0x1000, .end = 0x10ff };
static unsigned char ram_mmio[GENI_UART_NR_PORTS][4096];
static struct dentry debug_entry;
static struct {
    bool requested, enabled;
    unsigned wake_depth, status;
    int frees, requests;
    void *data;
    struct device *owner;
} irqs[128];
static int wake_irq = 33, main_irq = 32, wake_request_error, main_request_error;
static int pinctrl_error, pin_errors[4], pin_select_error, fail_pin_state = -1, fail_alloc = -1;
static int fail_clk = -1, clk_error = -EPROBE_DEFER, fail_clk_action = -1;
static int fail_prepare = -1, prepare_error = -EIO;
static int fail_icc_get = -1, icc_get_error = -EPROBE_DEFER;
static int fail_icc_enable = -1, fail_icc_bw = -1, fail_icc_disable = -1;
static int wrapper_error, uart_add_error, transfer_error, stop_rx_error;
static int alloc_calls, queue_calls, fail_queue = -1, clk_calls, invalid_irqs;
static int clock_device_seen[16], pm_gets, pm_puts, pm_noidle_puts, pm_enables, pm_disables;
static int port_adds, port_removes, wake_unregisters, serial_clock_toggles;
static int rx_starts, rx_stops, mdelay_calls, dma_frees, hw_reads, hw_writes, engine_stops;
static int hw_proto = GENI_SE_UART, gsi_register;
static bool no_match, no_resource, fail_mapping, fail_wake, remove_shutdown_hook;
static bool nested_probe_hook, nested_hook_running, serial_clock[GENI_UART_NR_PORTS];
static int manual_resume_error;

static int msm_geni_serial_probe(struct platform_device *pdev);
static void msm_geni_serial_shutdown(struct uart_port *uport);
static int msm_geni_serial_runtime_suspend(struct device *dev);
static int msm_geni_serial_runtime_resume(struct device *dev);

static int atomic_read(const atomic_t *a) { return a->value; }
static void atomic_set(atomic_t *a, int value) { a->value = value; }
static void init_completion(struct completion *c) { c->initialized = true; }
static void complete(struct completion *c) { assert(c->initialized); }
static void spin_lock_init(spinlock_t *l) { l->initialized = true; }
static bool mutex_trylock(struct mutex *m)
{ if (m->held) return false; m->held = true; return true; }
static void mutex_unlock(struct mutex *m) { assert(m->held); m->held = false; }
static void mutex_lock(struct mutex *m) { assert(!m->held); m->held = true; }
static int wait_for_completion_timeout(struct completion *c, unsigned t)
{ assert(c->initialized && t); return 1; }
static void mdelay(unsigned t) { assert(t == 10); mdelay_calls++; }
static const char *dev_name(struct device *d) { assert(d); return "uart-host-only"; }
static void *dev_get_drvdata(struct device *d) { assert(d); return d->drvdata; }
static void *platform_get_drvdata(struct platform_device *p) { return p->dev.drvdata; }
static void platform_set_drvdata(struct platform_device *p, void *data) { p->dev.drvdata = data; }
static int dev_err_probe(struct device *d, int e, const char *fmt, ...)
{ assert(d && fmt); return e; }
static const struct of_device_id *of_match_device(const struct of_device_id *ids, struct device *d)
{ if (no_match) return NULL; return &ids[d->of_node && d->of_node->console ? 1 : 0]; }
static int of_alias_get_id(struct device_node *n, const char *name)
{ assert(n && name); return n->alias; }
static bool of_property_read_bool(struct device_node *n, const char *name)
{
    if (!n) return false;
    if (!strcmp(name, "qcom,auto-suspend-disable")) return n->auto_disable;
    if (!strcmp(name, "qcom,suspend-ignore-children")) return n->ignore_children;
    return false;
}
static int of_property_read_u32(struct device_node *n, const char *name, u32 *v)
{ assert(n && !strcmp(name, "qcom,wakeup-byte")); if (!n->wake_byte) return -EINVAL; *v = 0xfd; return 0; }
static int of_property_match_string(struct device_node *n, const char *prop, const char *name)
{ assert(!strcmp(prop, "clock-names") && !strcmp(name, "m-ahb")); return n && n->own_clocks ? 0 : -EINVAL; }
static int pinctrl_pm_select_sleep_calls;
static int pinctrl_pm_select_sleep_state(struct device *d)
{ assert(d); pinctrl_pm_select_sleep_calls++; return 0; }

static void add_action(struct device *d, void (*fn)(void *), void *value)
{
    assert(d && d->action_count < (int)ARRAY_SIZE(d->actions));
    d->actions[d->action_count++] = (struct action){ fn, value };
}
static int devm_add_action_or_reset(struct device *d, void (*fn)(void *), void *value)
{
    for (int i = 0; i < 3; i++)
        if (value == &clks[i] && i == fail_clk_action) { fn(value); return -ENOMEM; }
    add_action(d, fn, value);
    return 0;
}
static void release_devres(struct device *d)
{
    while (d->action_count) {
        struct action a = d->actions[--d->action_count];
        a.release(a.value);
    }
}
static void mock_put_device(void *data)
{ struct device *d = data; assert(d->refs > 1); d->refs--; }
static struct device *geni_se_get_wrapper_dev(struct device *d)
{
    /* Inject at the API boundary, including an interleaved real UART probe. */
    assert(d == &engine.dev || d == &other_engine.dev);
    if (nested_probe_hook && !nested_hook_running && d == &engine.dev) {
        nested_hook_running = true;
        assert(msm_geni_serial_probe(&other_engine) == 0);
        nested_hook_running = false;
        return ERR_PTR(-EPROBE_DEFER);
    }
    if (wrapper_error) return ERR_PTR(wrapper_error);
    wrapper.dev.refs++;
    add_action(d, mock_put_device, &wrapper.dev);
    return &wrapper.dev;
}
static void clk_put(void *data)
{ struct clk *c = data; assert(c->refs > 0); c->refs--; }
static struct clk *clk_get(struct device *d, const char *name)
{
    int i = !strcmp(name, "se-clk") ? 0 : !strcmp(name, "m-ahb") ? 1 : 2;
    assert(d == &engine.dev || d == &other_engine.dev || d == &wrapper.dev);
    assert(clk_calls < (int)ARRAY_SIZE(clock_device_seen));
    clock_device_seen[clk_calls++] = d == &wrapper.dev ? 1 : 0;
    if (i == fail_clk) return ERR_PTR(clk_error);
    clks[i].refs++;
    return &clks[i];
}
static struct clk *devm_clk_get(struct device *d, const char *name)
{
    struct clk *c = clk_get(d, name);
    if (IS_ERR(c)) return c;
    if (devm_add_action_or_reset(d, clk_put, c)) return ERR_PTR(-ENOMEM);
    return c;
}
static int clk_prepare_enable(struct clk *c)
{ assert(c && !IS_ERR(c)); if (c->index == fail_prepare) return prepare_error; c->prepares++; return 0; }
static void clk_disable_unprepare(struct clk *c)
{ assert(c && !IS_ERR(c) && c->prepares > 0); c->prepares--; }
static void mock_icc_put(void *data)
{ struct icc_path *p = data; assert(p->refs > 0); p->refs--; p->enabled = false; }
static int geni_icc_get(struct geni_se *se, const char *name)
{
    assert(se->dev && se->wrapper == &wrapper_data && !strcmp(name, "qup-memory"));
    struct msm_geni_serial_port *p = container_of(se, struct msm_geni_serial_port, se);
    for (int i = 0; i < 3; i++) {
        if (i == fail_icc_get) { se->icc_paths[i].path = ERR_PTR(icc_get_error); return icc_get_error; }
        struct icc_path *path = &paths[p->uport.line][i];
        path->refs++;
        se->icc_paths[i].path = path;
        add_action(se->dev, mock_icc_put, path);
    }
    return 0;
}
static int icc_enable(struct icc_path *p)
{
    if (!p) return 0;
    assert(!IS_ERR(p) && p->refs > 0);
    /* Like __icc_enable(), enabled changes before provider constraints apply. */
    p->enabled = true;
    return p->index == fail_icc_enable ? -EIO : 0;
}
static int icc_disable(struct icc_path *p)
{ if (!p) return 0; assert(!IS_ERR(p)); p->enabled = false; return p->index == fail_icc_disable ? -EIO : 0; }
static int icc_set_bw(struct icc_path *p, unsigned avg, unsigned peak)
{ if (!p) return 0; assert(!IS_ERR(p)); if (p->index == fail_icc_bw) return -EIO; p->avg_bw = avg; p->peak_bw = peak; return 0; }

static struct pinctrl *devm_pinctrl_get(struct device *d)
{ if (pinctrl_error) return ERR_PTR(pinctrl_error); int line = d->of_node->alias < 0 ? 5 : d->of_node->alias; return &pins[line]; }
static struct pinctrl_state *pinctrl_lookup_state(struct pinctrl *p, const char *name)
{
    assert(p && !IS_ERR(p));
    int i = !strcmp(name, "active") ? 0 : !strcmp(name, "default") ? 1 : !strcmp(name, "sleep") ? 2 : 3;
    return pin_errors[i] ? ERR_PTR(pin_errors[i]) : &pin_states[i];
}
static int pinctrl_select_state(struct pinctrl *p, struct pinctrl_state *state)
{
    assert(p && state && !IS_ERR(p) && !IS_ERR(state));
    if (pin_select_error && (fail_pin_state < 0 || state->index == fail_pin_state))
        return pin_select_error;
    p->state = state;
    return 0;
}
static int platform_get_irq_optional(struct platform_device *p, unsigned i)
{ assert(p); return i ? wake_irq : main_irq; }
static int platform_get_irq(struct platform_device *p, unsigned i)
{ return platform_get_irq_optional(p, i); }
static void mock_free_irq(void *data)
{
    unsigned irq = (unsigned)(uintptr_t)data;
    assert(irq < ARRAY_SIZE(irqs) && irqs[irq].requested);
    irqs[irq].requested = false; irqs[irq].enabled = false; irqs[irq].frees++;
}
static void irq_set_status_flags(unsigned irq, unsigned flags)
{ if (irq >= ARRAY_SIZE(irqs)) { invalid_irqs++; return; } irqs[irq].status |= flags; }
static int devm_request_irq(struct device *d, unsigned irq, void *fn, unsigned flags,
                            const char *name, void *data)
{
    (void)fn; (void)flags;
    assert(d && data);
    if (irq >= ARRAY_SIZE(irqs)) { invalid_irqs++; return -EINVAL; }
    if (!name) return -EINVAL;
    int error = irq == (unsigned)main_irq ? main_request_error : wake_request_error;
    if (error) return error;
    assert(!irqs[irq].requested);
    irqs[irq].requested = true; irqs[irq].requests++;
    irqs[irq].owner = d; irqs[irq].data = data;
    irqs[irq].enabled = !(irqs[irq].status & IRQ_NOAUTOEN);
    add_action(d, mock_free_irq, (void *)(uintptr_t)irq);
    return 0;
}
static void devm_free_irq(struct device *d, unsigned irq, void *data)
{
    assert(irq < ARRAY_SIZE(irqs) && irqs[irq].owner == d && irqs[irq].data == data);
    for (int i = 0; i < d->action_count; i++)
        if (d->actions[i].release == mock_free_irq && d->actions[i].value == (void *)(uintptr_t)irq) {
            mock_free_irq((void *)(uintptr_t)irq);
            memmove(&d->actions[i], &d->actions[i + 1], (d->action_count - i - 1) * sizeof(d->actions[0]));
            d->action_count--;
            return;
        }
    assert(!"free of unowned IRQ");
}
static void disable_irq(unsigned irq)
{ assert(irq < ARRAY_SIZE(irqs) && irqs[irq].requested && irqs[irq].enabled); irqs[irq].enabled = false; }
static void enable_irq(unsigned irq)
{ assert(irq < ARRAY_SIZE(irqs) && irqs[irq].requested && !irqs[irq].enabled); irqs[irq].enabled = true; }
static int irq_wake_error;
static int irq_set_irq_wake(unsigned irq, unsigned on)
{
    assert(irq < ARRAY_SIZE(irqs) && irqs[irq].requested);
    if (irq_wake_error) return irq_wake_error;
    if (on) irqs[irq].wake_depth++;
    else { assert(irqs[irq].wake_depth > 0); irqs[irq].wake_depth--; }
    return 0;
}
#define msm_geni_serial_isr NULL
#define msm_geni_wakeup_isr NULL

static bool allocation_fails(void) { return alloc_calls++ == fail_alloc; }
static void *devm_kzalloc(struct device *d, size_t size, int flags)
{ (void)flags; if (allocation_fails()) return NULL; void *p = calloc(1, size); assert(p); add_action(d, free, p); return p; }
static char *devm_kasprintf(struct device *d, int flags, const char *fmt, ...)
{ (void)flags; (void)fmt; if (allocation_fails()) return NULL; char *p = malloc(32); assert(p); strcpy(p, "msm_serial_geni-host"); add_action(d, free, p); return p; }
static struct resource *platform_get_resource_byname(struct platform_device *p, unsigned type, const char *name)
{ assert(p && type == IORESOURCE_MEM && !strcmp(name, "se_phys")); return no_resource ? NULL : &mmio_resource; }
static size_t resource_size(struct resource *r) { return r->end - r->start + 1; }
static void *devm_ioremap(struct device *d, uint64_t start, size_t size)
{ assert(d && start == mmio_resource.start && size == resource_size(&mmio_resource)); return fail_mapping ? NULL : ram_mmio[d->of_node->alias < 0 ? 5 : d->of_node->alias]; }
static struct workqueue_struct *alloc_workqueue(const char *fmt, unsigned flags, unsigned max, ...)
{ assert(fmt && flags && max == 1 && queue_calls < (int)ARRAY_SIZE(queues)); int i = queue_calls++; if (i == fail_queue) return NULL; queues[i].live = true; queues[i].allocated = true; return &queues[i]; }
static void destroy_workqueue(struct workqueue_struct *q)
{ assert(q && q->live); q->live = false; q->destroys++; }
static void cancel_delayed_work_sync(struct delayed_work *w)
{ assert(w->work.initialized); w->pending = false; }
static struct wakeup_source *wakeup_source_register(struct device *d, const char *name)
{ assert(d && name); if (fail_wake) return NULL; struct wakeup_source *w = &wake_sources[d->of_node->alias < 0 ? 5 : d->of_node->alias]; assert(!w->live); w->live = true; return w; }
static void wakeup_source_unregister(struct wakeup_source *w)
{ if (!w) return; assert(w->live); w->live = false; w->active = false; w->unregisters++; wake_unregisters++; }
static void __pm_relax(struct wakeup_source *w)
{ if (w) { assert(w->live); w->active = false; } }
static void __pm_stay_awake(struct wakeup_source *w)
{ if (w) { assert(w->live); w->active = true; } }
static int device_create_file(struct device *d, struct device_attribute *a)
{ assert(d && a); d->attrs++; return 0; }
static void device_remove_file(struct device *d, struct device_attribute *a)
{ assert(d && a); if (d->attrs) d->attrs--; }
static void debugfs_remove(struct dentry *d) { if (d && !IS_ERR(d)) d->live = false; }
static void msm_geni_serial_debug_init(struct uart_port *u, bool console_port)
{ (void)console_port; debug_entry.live = true; GET_DEV_PORT(u)->dbg = &debug_entry; }
static int scnprintf(char *b, size_t size, const char *fmt, ...)
{ va_list args; va_start(args, fmt); int n = vsnprintf(b, size, fmt, args); va_end(args); return n < (int)size ? n : (int)size - 1; }
static int handle_rx_console(struct uart_port *u, unsigned a, unsigned b, unsigned c, bool d)
{ (void)u; (void)a; (void)b; (void)c; (void)d; return 0; }
static int handle_rx_hs(struct uart_port *u, unsigned a, unsigned b, unsigned c, bool d)
{ return handle_rx_console(u, a, b, c, d); }

static unsigned long long geni_capture_start_time(struct geni_se *s, void *log, const char *fn, int kpi)
{ (void)s; (void)log; (void)fn; (void)kpi; return 0; }
static void geni_capture_stop_time(struct geni_se *s, void *log, const char *fn, int kpi,
                                  unsigned long long start, unsigned a, unsigned b)
{ (void)s; (void)log; (void)fn; (void)kpi; (void)start; (void)a; (void)b; }
static unsigned geni_read_reg(void *base, int offset)
{ assert(base); hw_reads++; return offset == GENI_IF_DISABLE_RO ? gsi_register : 0; }
static void geni_write_reg(unsigned value, void *base, int offset)
{ (void)value; (void)offset; assert(base); hw_writes++; }
static int geni_se_common_get_proto(void *base) { assert(base); hw_reads++; return hw_proto; }
static int geni_se_common_get_m_fw(void *base) { assert(base); return 1; }
static int geni_se_common_get_s_fw(void *base) { assert(base); return 2; }
static u32 geni_se_get_qup_hw_version(struct geni_se *s) { assert(s->wrapper); return 0x20000000; }
static void geni_se_common_get_major_minor_num(u32 v, int *major, int *minor, int *step)
{ (void)v; *major = 2; *minor = 0; *step = 0; }
static void msm_geni_serial_enable_interrupts(struct uart_port *u)
{ struct msm_geni_serial_port *p = GET_DEV_PORT(u); assert(p->m_cmd_timeout.initialized && p->s_cmd_timeout.initialized && p->wakeup_comp.initialized); }
static void msm_geni_update_uart_error_code(struct msm_geni_serial_port *p, enum uart_error_code e)
{ p->uart_error = e; }
static void msm_geni_enable_disable_se_clk(struct uart_port *u, bool on)
{ if (on) assert(clks[0].prepares > 0); serial_clock[u->line] = on; serial_clock_toggles++; }
static void msm_geni_check_stop_engine(struct uart_port *u)
{ assert(serial_clock[u->line] && clks[0].prepares > 0); engine_stops++; }
static int wait_for_transfers_inflight(struct uart_port *u) { assert(u); return transfer_error; }
static int stop_rx_sequencer(struct uart_port *u)
{ assert(u); rx_stops++; return stop_rx_error; }
static void start_rx_sequencer(struct uart_port *u) { assert(u); rx_starts++; }
static void stop_tx_sequencer(struct uart_port *u) { assert(u); }
static void msm_geni_serial_stop_tx(struct uart_port *u) { assert(u); }
static void msm_geni_serial_set_manual_flow(bool on, struct msm_geni_serial_port *p)
{ assert(p); p->manual_flow = !on; }
static void msm_geni_serial_allow_rx(struct msm_geni_serial_port *p) { p->manual_flow = false; }
static int msm_geni_serial_port_setup(struct uart_port *u) { GET_DEV_PORT(u)->port_setup = true; return 0; }
static void msm_geni_serial_reconfigure_baud_rate(struct uart_port *u) { assert(u); }
static void console_stop(struct console *c) { assert(c); }
static int geni_se_common_iommu_free_buf(struct device *d, dma_addr_t *dma, void *buf, size_t size)
{ assert(d == &wrapper.dev && dma && buf && size == DMA_RX_BUF_SIZE); dma_frees++; return 0; }
static int geni_se_common_iommu_unmap_buf(struct device *d, dma_addr_t *dma, size_t size, int direction)
{ assert(d && dma && size && direction == DMA_TO_DEVICE); return 0; }

static bool pm_runtime_enabled(struct device *d) { return d->power.disable_depth == 0; }
static bool pm_runtime_status_suspended(struct device *d) { return d->power.suspended; }
static bool pm_runtime_active(struct device *d) { return !d->power.suspended; }
static void pm_runtime_get_noresume(struct device *d) { d->power.usage_count.value++; pm_gets++; }
static void pm_runtime_put_noidle(struct device *d)
{ assert(d->power.usage_count.value > 0); d->power.usage_count.value--; pm_noidle_puts++; }
static void pm_runtime_disable(struct device *d) { d->power.disable_depth++; pm_disables++; }
static void pm_runtime_enable(struct device *d) { assert(d->power.disable_depth > 0); d->power.disable_depth--; pm_enables++; }
static int pm_runtime_barrier(struct device *d) { assert(d); return 0; }
static int pm_runtime_set_active(struct device *d) { d->power.suspended = false; return 0; }
static int pm_runtime_set_suspended(struct device *d) { d->power.suspended = true; return 0; }
static void pm_runtime_forbid(struct device *d)
{ if (d->power.runtime_auto) { d->power.runtime_auto = false; d->power.usage_count.value++; } }
static void pm_runtime_allow(struct device *d)
{ if (!d->power.runtime_auto) { assert(d->power.usage_count.value > 0); d->power.usage_count.value--; d->power.runtime_auto = true; } }
static void pm_runtime_set_autosuspend_delay(struct device *d, int delay) { assert(d && delay == 150); }
static void pm_runtime_use_autosuspend(struct device *d) { d->power.autosuspend = true; }
static void pm_runtime_dont_use_autosuspend(struct device *d) { d->power.autosuspend = false; }
static void pm_runtime_mark_last_busy(struct device *d) { assert(d); }
static void pm_suspend_ignore_children(struct device *d, bool b) { assert(d && b); }
static int pm_runtime_get_sync(struct device *d)
{
    pm_runtime_get_noresume(d);
    if (!d->power.suspended) return 1;
    int ret = manual_resume_error ? manual_resume_error : msm_geni_serial_runtime_resume(d);
    if (!ret) d->power.suspended = false;
    return ret;
}
static int pm_runtime_put_autosuspend(struct device *d)
{ assert(d->power.usage_count.value > 0); d->power.usage_count.value--; pm_puts++; return 0; }
static int pm_runtime_put_sync_suspend(struct device *d)
{
    assert(d->power.usage_count.value > 0);
    d->power.usage_count.value--; pm_puts++;
    if (d->power.usage_count.value) return 0;
    if (d->power.suspended) return 1;
    int ret = msm_geni_serial_runtime_suspend(d);
    if (!ret) d->power.suspended = true;
    return ret;
}
static void msm_geni_serial_hs_pm(struct uart_port *, unsigned int, unsigned int);
static int uart_add_one_port(struct uart_driver *d, struct uart_port *u)
{
    assert(d && u && u->private_data == d);
    port_adds++;
    if (uart_add_error) return uart_add_error;
    u->state = &states[u->line];
    u->cons = d->cons;
    if (!d->cons) {
        msm_geni_serial_hs_pm(u, UART_PM_STATE_ON, UART_PM_STATE_UNDEFINED);
        msm_geni_serial_hs_pm(u, UART_PM_STATE_OFF, UART_PM_STATE_ON);
    }
    return 0;
}
static void uart_remove_one_port(struct uart_driver *d, struct uart_port *u)
{
    assert(d && u && u->private_data == d && u->state);
    /* The core may invoke the driver's shutdown before returning. */
    if (remove_shutdown_hook) {
        struct msm_geni_serial_port *p = GET_DEV_PORT(u);
        assert(p->geni_wake && p->geni_wake->live);
        if (p->gsi_mode) assert(p->tx_wq->live && p->rx_wq->live);
        msm_geni_serial_shutdown(u);
    }
    if (!d->cons && !pm_runtime_enabled(u->dev))
        msm_geni_serial_hs_pm(u, UART_PM_STATE_OFF, UART_PM_STATE_ON);
    u->state = NULL;
    port_removes++;
}
static bool uart_console(struct uart_port *u) { return u->cons != NULL; }
static struct platform_device *to_platform_device(struct device *d)
{ return container_of(d, struct platform_device, dev); }
"""


CASES = r"""
static void init_test(void)
{
    node = (struct device_node){ .alias = 0, .own_clocks = true, .wake_byte = true };
    other_node = (struct device_node){ .alias = 1, .own_clocks = true };
    soc.refs = 1;
    engine = (struct platform_device){ .dev = { .of_node = &node, .parent = &soc, .refs = 1,
        .power = { .disable_depth = 1, .suspended = true, .runtime_auto = true } } };
    other_engine = engine; other_engine.dev.of_node = &other_node;
    wrapper_data.dev = &wrapper.dev;
    wrapper = (struct platform_device){ .dev = { .of_node = &wrapper_node, .drvdata = &wrapper_data, .refs = 1 } };
    for (unsigned i = 0; i < GENI_UART_NR_PORTS; i++) {
        msm_geni_serial_ports[i].uport.line = i;
        states[i].port.tty = &states[i];
        for (int j = 0; j < 3; j++) paths[i][j].index = j;
    }
    for (int i = 0; i < 3; i++) clks[i].index = i;
    for (int i = 0; i < 4; i++) pin_states[i].index = i;
}
static struct msm_geni_serial_port *bound(void)
{
    assert(msm_geni_serial_probe(&engine) == 0);
    struct msm_geni_serial_port *p = platform_get_drvdata(&engine);
    assert(p == &msm_geni_serial_ports[node.alias < 0 ? 5 : node.alias]);
    assert(p->uport.private_data == &hs_driver && p->uport.dev == &engine.dev);
    assert(p->wrapper_dev == &wrapper.dev && p->se.wrapper == &wrapper_data);
    assert(p->se.base == p->uport.membase && port_adds == 1);
    return p;
}
static void no_enabled_resources(void)
{
    for (int i = 0; i < 3; i++) assert(clks[i].prepares == 0);
    for (int j = 0; j < 3; j++) assert(!paths[0][j].enabled);
}
static void no_uart_references(struct msm_geni_serial_port *p)
{
    assert(!p->uport.private_data && !p->uport.membase && !p->wrapper_dev);
    assert(!p->rx_fifo && !p->gsi && !p->gsi_mode && !p->geni_wake && !p->dbg);
    assert(!p->tx_wq && !p->rx_wq && !p->wakeup_irq_wq);
    assert(!p->serial_rsc.se_clk && !p->serial_rsc.m_ahb_clk && !p->serial_rsc.s_ahb_clk);
    assert(!p->se.clk && !p->se.dev && !p->se.wrapper && !p->se.base);
    assert(!p->se.clk_perf_tbl && p->se.num_clk_levels == 0);
    for (int i = 0; i < 3; i++) assert(!p->se.icc_paths[i].path);
    assert(!p->name && !p->rx_buf && !p->rx_dma && !p->current_termios);
}
static void all_released(void)
{
    release_devres(&engine.dev);
    assert(wrapper.dev.action_count == 0 && wrapper.dev.refs == 1 && soc.refs == 1);
    for (int i = 0; i < 3; i++) assert(clks[i].refs == 0 && clks[i].prepares == 0);
    for (int i = 0; i < 3; i++) assert(paths[0][i].refs == 0);
    for (int i = 0; i < queue_calls; i++)
        assert(!queues[i].live && queues[i].destroys == (queues[i].allocated ? 1 : 0));
    assert(!wake_sources[0].live && engine.dev.attrs == 0);
    assert(!irqs[32].requested && !irqs[33].requested && !irqs[33].wake_depth);
}
static void failed_probe(int error)
{
    assert(msm_geni_serial_probe(&engine) == error);
    assert(uart_line_id == 0 && !platform_get_drvdata(&engine));
    assert(!engine.dev.power.usage_count.value && engine.dev.power.disable_depth == 1);
    no_uart_references(&msm_geni_serial_ports[0]);
    all_released();
}
static void remove_and_check(struct msm_geni_serial_port *p)
{
    assert(msm_geni_serial_remove(&engine) == 0);
    assert(!platform_get_drvdata(&engine) && uart_line_id == 0);
    assert(engine.dev.power.disable_depth == 1 && engine.dev.power.usage_count.value == 0);
    assert(!engine.dev.power.autosuspend);
    no_uart_references(p);
    int removes = port_removes, unregisters = wake_unregisters;
    assert(msm_geni_serial_remove(&engine) == 0);
    assert(port_removes == removes && wake_unregisters == unregisters);
    all_released();
}
static void active_port(struct msm_geni_serial_port *p)
{
    p->port_state = UART_PORT_OPEN;
    assert(msm_geni_serial_power_on(&p->uport) == 0);
    assert(!engine.dev.power.suspended && engine.dev.power.usage_count.value == 1);
    assert(irqs[32].enabled && p->geni_wake->active);
}
int main(int argc, char **argv)
{
    assert(argc == 2); init_test();
    const char *name = argv[1];
    if (!strcmp(name, "wrapper_defer")) {
        wrapper_error = -EPROBE_DEFER; failed_probe(-EPROBE_DEFER);
    } else if (!strcmp(name, "wrapper_invalid")) {
        wrapper_error = -EINVAL; failed_probe(-EINVAL);
    } else if (!strcmp(name, "wrapper_unbound")) {
        wrapper.dev.drvdata = NULL; failed_probe(-EPROBE_DEFER);
    } else if (!strncmp(name, "clock_defer_", 12)) {
        fail_clk = name[12] - '0'; failed_probe(-EPROBE_DEFER);
    } else if (!strncmp(name, "clock_error_", 12)) {
        fail_clk = name[12] - '0'; clk_error = -EIO; failed_probe(-EIO);
    } else if (!strncmp(name, "icc_get_defer_", 14)) {
        fail_icc_get = name[14] - '0'; failed_probe(-EPROBE_DEFER);
    } else if (!strcmp(name, "no_mmio_resource")) {
        no_resource = true; failed_probe(-ENXIO);
    } else if (!strcmp(name, "mapping_failure")) {
        fail_mapping = true; failed_probe(-ENOMEM);
    } else if (!strcmp(name, "pinctrl_defer")) {
        pinctrl_error = -EPROBE_DEFER; failed_probe(-EPROBE_DEFER);
    } else if (!strcmp(name, "active_pins_defer")) {
        pin_errors[0] = -EPROBE_DEFER; failed_probe(-EPROBE_DEFER);
    } else if (!strcmp(name, "default_pins_defer")) {
        pin_errors[0] = -ENODEV; pin_errors[1] = -EPROBE_DEFER; failed_probe(-EPROBE_DEFER);
    } else if (!strcmp(name, "sleep_pins_defer")) {
        pin_errors[2] = -EPROBE_DEFER; failed_probe(-EPROBE_DEFER);
    } else if (!strcmp(name, "shutdown_pins_defer")) {
        pin_errors[3] = -EPROBE_DEFER; failed_probe(-EPROBE_DEFER);
    } else if (!strcmp(name, "primary_irq_defer")) {
        main_irq = -EPROBE_DEFER; failed_probe(-EPROBE_DEFER); assert(!invalid_irqs);
    } else if (!strcmp(name, "primary_irq_absent")) {
        main_irq = -ENXIO; failed_probe(-ENXIO); assert(!invalid_irqs);
    } else if (!strcmp(name, "optional_irq_defer")) {
        wake_irq = -EPROBE_DEFER; failed_probe(-EPROBE_DEFER);
    } else if (!strcmp(name, "irq_name_allocation_failure")) {
        fail_alloc = 0; failed_probe(-ENOMEM);
    } else if (!strcmp(name, "primary_irq_request_failure")) {
        main_request_error = -EBUSY; failed_probe(-EBUSY);
    } else if (!strcmp(name, "wakeup_irq_request_failure")) {
        wake_request_error = -EBUSY; failed_probe(-EBUSY);
    } else if (!strcmp(name, "wakeup_queue_failure")) {
        fail_queue = 0; failed_probe(-ENOMEM);
    } else if (!strcmp(name, "wake_source_failure")) {
        fail_wake = true; failed_probe(-ENOMEM);
    } else if (!strcmp(name, "rx_fifo_failure")) {
        fail_alloc = 1; failed_probe(-ENOMEM);
    } else if (!strcmp(name, "wrong_firmware_protocol")) {
        hw_proto = GENI_SE_SPI; failed_probe(-ENXIO); assert(port_adds == 0); no_enabled_resources();
    } else if (!strncmp(name, "prepare_failure_", 16)) {
        fail_prepare = name[16] - '0'; failed_probe(-EIO); no_enabled_resources();
    } else if (!strcmp(name, "gsi_allocation_failure")) {
        gsi_register = FIFO_IF_DISABLE; fail_alloc = 2; failed_probe(-ENOMEM);
    } else if (!strcmp(name, "gsi_tx_queue_failure")) {
        gsi_register = FIFO_IF_DISABLE; fail_queue = 1; failed_probe(-ENOMEM);
    } else if (!strcmp(name, "gsi_rx_queue_failure")) {
        gsi_register = FIFO_IF_DISABLE; fail_queue = 2; failed_probe(-ENOMEM);
    } else if (!strcmp(name, "uart_add_failure")) {
        uart_add_error = -ENOMEM; failed_probe(-ENOMEM); assert(port_adds == 1);
    } else if (!strcmp(name, "defer_then_retry")) {
        fail_clk = 2; failed_probe(-EPROBE_DEFER);
        fail_clk = -1;
        struct msm_geni_serial_port *p = bound();
        remove_and_check(p);
    } else if (!strcmp(name, "wrapper_clock_devres_owner")) {
        node.own_clocks = false;
        struct msm_geni_serial_port *p = bound();
        assert(clock_device_seen[0] == 0 && clock_device_seen[1] == 0);
        assert(clock_device_seen[2] == 1 && clock_device_seen[3] == 1);
        assert(wrapper.dev.action_count == 0);
        remove_and_check(p);
    } else if (!strcmp(name, "wrapper_clock_failure_releases_engine_refs")) {
        node.own_clocks = false; fail_clk = 2; failed_probe(-EPROBE_DEFER);
    } else if (!strcmp(name, "wrapper_clock_action_failure")) {
        node.own_clocks = false; fail_clk_action = 2; failed_probe(-ENOMEM);
    } else if (!strcmp(name, "duplicate_does_not_touch_live_port")) {
        struct msm_geni_serial_port *p = &msm_geni_serial_ports[0];
        p->uport.private_data = &hs_driver; p->uport.dev = &other_engine.dev;
        p->port_state = UART_PORT_OPEN; p->ioctl_count = 1;
        engine.dev.of_node = NULL; engine.id = 0;
        assert(msm_geni_serial_probe(&engine) == -ENODEV);
        assert(p->uport.private_data == &hs_driver && p->uport.dev == &other_engine.dev);
        assert(p->port_state == UART_PORT_OPEN && p->ioctl_count == 1 && !port_adds);
    } else if (!strcmp(name, "reservation_unwind_preserves_other_port")) {
        nested_probe_hook = true; wake_irq = -ENXIO;
        assert(msm_geni_serial_probe(&engine) == -EPROBE_DEFER);
        assert(uart_line_id == BIT(1));
        assert(other_engine.dev.drvdata == &msm_geni_serial_ports[1]);
        assert(msm_geni_serial_remove(&other_engine) == 0);
        release_devres(&other_engine.dev); release_devres(&engine.dev);
        assert(uart_line_id == 0 && wrapper.dev.refs == 1);
    } else if (!strcmp(name, "remove_releases_reservation_and_pm")) {
        struct msm_geni_serial_port *p = bound(); remove_and_check(p);
    } else if (!strcmp(name, "remove_keeps_wake_alive_for_shutdown")) {
        struct msm_geni_serial_port *p = bound(); active_port(p);
        msm_geni_serial_power_off(&p->uport); remove_shutdown_hook = true;
        remove_and_check(p);
    } else if (!strcmp(name, "remove_balances_existing_ioctl_vote")) {
        struct msm_geni_serial_port *p = bound();
        p->port_state = UART_PORT_OPEN;
        assert(vote_clock_on(&p->uport) == 0 && p->ioctl_count == 1);
        remove_shutdown_hook = true; remove_and_check(p);
    } else if (!strcmp(name, "remove_clears_cached_clock_table_and_rx_buffer")) {
        struct msm_geni_serial_port *p = bound();
        p->se.clk_perf_tbl = devm_kzalloc(&engine.dev, 16, GFP_KERNEL); p->se.num_clk_levels = 2;
        p->rx_buf = ram_mmio[0]; p->rx_dma = 123; p->current_termios = (void *)ram_mmio[0];
        remove_and_check(p); assert(dma_frees == 1);
    } else if (!strcmp(name, "remove_balances_forbid_vote")) {
        node.auto_disable = true;
        struct msm_geni_serial_port *p = bound();
        assert(engine.dev.power.usage_count.value == 1 && !engine.dev.power.runtime_auto);
        remove_and_check(p); assert(engine.dev.power.runtime_auto);
    } else if (!strcmp(name, "remove_gsi_workqueues_once")) {
        gsi_register = FIFO_IF_DISABLE;
        struct msm_geni_serial_port *p = bound(); assert(p->gsi_mode);
        remove_and_check(p);
    } else if (!strcmp(name, "optional_wakeup_absent_is_zero")) {
        wake_irq = -ENXIO; struct msm_geni_serial_port *p = bound();
        assert(p->wakeup_irq == 0 && !p->wakeup_irq_wq); remove_and_check(p);
    } else if (!strcmp(name, "default_pin_fallback")) {
        pin_errors[0] = -ENODEV; struct msm_geni_serial_port *p = bound();
        assert(p->serial_rsc.geni_gpio_active == &pin_states[1]); remove_and_check(p);
    } else if (!strcmp(name, "optional_shutdown_falls_back_to_sleep")) {
        pin_errors[3] = -ENODEV; struct msm_geni_serial_port *p = bound();
        assert(msm_geni_serial_resources_on(p) == 0);
        assert(msm_geni_serial_resources_off(p) == 0);
        assert(pins[0].state == &pin_states[2]); remove_and_check(p);
    } else if (!strcmp(name, "hs_pm_clock_failure_has_no_register_access")) {
        struct msm_geni_serial_port *p = bound(); pm_runtime_disable(&engine.dev);
        fail_prepare = 0; int writes = hw_writes, toggles = serial_clock_toggles;
        msm_geni_serial_hs_pm(&p->uport, UART_PM_STATE_ON, UART_PM_STATE_OFF);
        assert(hw_writes == writes && serial_clock_toggles == toggles);
        no_enabled_resources();
        msm_geni_serial_hs_pm(&p->uport, UART_PM_STATE_OFF, UART_PM_STATE_ON);
        assert(serial_clock_toggles == toggles);
        fail_prepare = -1; remove_and_check(p);
    } else if (!strncmp(name, "resources_enable_failure_", 25)) {
        struct msm_geni_serial_port *p = bound(); fail_icc_enable = name[25] - '0';
        assert(msm_geni_serial_resources_on(p) == -EIO); no_enabled_resources();
        fail_icc_enable = -1; remove_and_check(p);
    } else if (!strncmp(name, "resources_bw_failure_", 21)) {
        struct msm_geni_serial_port *p = bound(); fail_icc_bw = name[21] - '0';
        assert(msm_geni_serial_resources_on(p) == -EIO); no_enabled_resources();
        fail_icc_bw = -1; remove_and_check(p);
    } else if (!strncmp(name, "resources_clock_failure_", 24)) {
        struct msm_geni_serial_port *p = bound(); fail_prepare = name[24] - '0';
        assert(msm_geni_serial_resources_on(p) == -EIO); no_enabled_resources();
        fail_prepare = -1; remove_and_check(p);
    } else if (!strcmp(name, "clocks_partial_icc_enable_unwind")) {
        struct msm_geni_serial_port *p = bound(); fail_icc_enable = 1;
        assert(msm_geni_se_clks_on_off(p, true) == -EIO); no_enabled_resources();
        fail_icc_enable = -1; remove_and_check(p);
    } else if (!strcmp(name, "gsi_partial_icc_enable_unwind")) {
        struct msm_geni_serial_port *p = bound(); fail_icc_enable = 1;
        assert(msm_geni_serial_init_gsi(&p->uport) == -EIO); no_enabled_resources();
        fail_icc_enable = -1; remove_and_check(p);
    } else if (!strcmp(name, "firmware_teardown_error_propagates")) {
        struct msm_geni_serial_port *p = bound(); fail_icc_disable = 2;
        assert(msm_geni_serial_get_ver_info(&p->uport) == -EIO);
        fail_icc_disable = -1; no_enabled_resources(); remove_and_check(p);
    } else if (!strcmp(name, "firmware_error_has_precedence_over_teardown")) {
        struct msm_geni_serial_port *p = bound(); hw_proto = GENI_SE_SPI; fail_icc_disable = 2;
        assert(msm_geni_serial_get_ver_info(&p->uport) == -ENXIO);
        fail_icc_disable = -1; remove_and_check(p);
    } else if (!strcmp(name, "pm_get_failure_has_no_vote")) {
        struct msm_geni_serial_port *p = bound(); manual_resume_error = -EIO;
        assert(msm_geni_serial_power_on(&p->uport) == -EIO);
        assert(engine.dev.power.usage_count.value == 0 && pm_noidle_puts == 1);
        assert(vote_clock_on(&p->uport) == -EIO && !p->ioctl_count);
        assert(engine.dev.power.usage_count.value == 0); manual_resume_error = 0; remove_and_check(p);
    } else if (!strcmp(name, "manual_pm_resume_failure_propagates")) {
        struct msm_geni_serial_port *p = bound(); pm_runtime_disable(&engine.dev);
        fail_prepare = 0;
        assert(msm_geni_serial_power_on(&p->uport) == -EIO);
        assert(engine.dev.power.usage_count.value == 0 && engine.dev.power.disable_depth == 1);
        assert(!states[0].port.mutex.held); fail_prepare = -1; remove_and_check(p);
    } else if (!strcmp(name, "manual_pm_active_vote_is_balanced")) {
        node.auto_disable = true;
        struct msm_geni_serial_port *p = bound();
        assert(engine.dev.power.usage_count.value == 1);
        assert(msm_geni_serial_power_on(&p->uport) == 0);
        assert(engine.dev.power.usage_count.value == 2);
        msm_geni_serial_power_off(&p->uport);
        assert(engine.dev.power.usage_count.value == 1);
        remove_and_check(p);
    } else if (!strcmp(name, "shutdown_get_failure_has_no_unowned_put")) {
        struct msm_geni_serial_port *p = bound(); manual_resume_error = -EIO;
        int puts = pm_puts, reads = hw_reads;
        msm_geni_serial_shutdown(&p->uport);
        assert(engine.dev.power.usage_count.value == 0 && pm_puts == puts);
        assert(hw_reads == reads && p->port_state == UART_PORT_CLOSED_SHUTDOWN);
        manual_resume_error = 0; remove_and_check(p);
    } else if (!strcmp(name, "ioctl_votes_are_idempotent_and_balanced")) {
        struct msm_geni_serial_port *p = bound(); p->port_state = UART_PORT_OPEN;
        assert(vote_clock_off(&p->uport) == -EPERM);
        assert(vote_clock_on(&p->uport) == 0 && vote_clock_on(&p->uport) == 0);
        assert(p->ioctl_count == 1 && engine.dev.power.usage_count.value == 1);
        transfer_error = -EBUSY;
        assert(vote_clock_off(&p->uport) == -EAGAIN && p->ioctl_count == 1);
        transfer_error = 0;
        assert(vote_clock_off(&p->uport) == 0 && engine.dev.power.usage_count.value == 0);
        assert(vote_clock_off(&p->uport) == -EPERM);
        assert(msm_geni_serial_runtime_suspend(&engine.dev) == 0);
        engine.dev.power.suspended = true; remove_and_check(p);
    } else if (!strcmp(name, "pm_suspend_resume_balances_wake_and_resources")) {
        struct msm_geni_serial_port *p = bound(); active_port(p);
        assert(pm_runtime_put_sync_suspend(&engine.dev) == 0);
        assert(!irqs[32].enabled && irqs[33].enabled && irqs[33].wake_depth == 1);
        assert(p->wakeup_enabled && !p->geni_wake->active); no_enabled_resources();
        assert(msm_geni_serial_power_on(&p->uport) == 0);
        assert(irqs[32].enabled && !irqs[33].enabled && !irqs[33].wake_depth);
        assert(!p->wakeup_enabled); remove_shutdown_hook = true;
        p->ioctl_count = 1; remove_and_check(p);
    } else if (!strcmp(name, "pm_suspend_busy_retains_vote")) {
        struct msm_geni_serial_port *p = bound(); active_port(p); transfer_error = -EBUSY;
        assert(msm_geni_serial_runtime_suspend(&engine.dev) == -EBUSY);
        assert(irqs[32].enabled && clks[0].prepares == 1 && p->geni_wake->active);
        transfer_error = 0; p->ioctl_count = 1; remove_shutdown_hook = true; remove_and_check(p);
    } else if (!strcmp(name, "pm_resume_failure_retains_wakeup_irq")) {
        struct msm_geni_serial_port *p = bound(); active_port(p);
        assert(pm_runtime_put_sync_suspend(&engine.dev) == 0);
        fail_prepare = 0;
        assert(msm_geni_serial_runtime_resume(&engine.dev) == -EIO);
        assert(p->wakeup_enabled && irqs[33].enabled && irqs[33].wake_depth == 1);
        assert(!irqs[32].enabled && !p->geni_wake->active); no_enabled_resources();
        fail_prepare = -1; remove_and_check(p);
    } else if (!strcmp(name, "pm_suspend_off_failure_restores_resources")) {
        struct msm_geni_serial_port *p = bound(); active_port(p); fail_icc_disable = 2;
        assert(msm_geni_serial_runtime_suspend(&engine.dev) == -EIO);
        assert(irqs[32].enabled && clks[0].prepares == 1 && p->geni_wake->active);
        fail_icc_disable = -1; p->ioctl_count = 1; remove_shutdown_hook = true; remove_and_check(p);
    } else if (!strcmp(name, "pm_sleep_pin_failure_restores_resources")) {
        struct msm_geni_serial_port *p = bound(); active_port(p);
        fail_pin_state = 2; pin_select_error = -EIO;
        assert(msm_geni_serial_runtime_suspend(&engine.dev) == -EIO);
        assert(irqs[32].enabled && clks[0].prepares == 1 && p->geni_wake->active);
        pin_select_error = 0; p->ioctl_count = 1; remove_shutdown_hook = true; remove_and_check(p);
    } else if (!strcmp(name, "pm_unset_wake_failure_preserves_suspended_state")) {
        struct msm_geni_serial_port *p = bound(); active_port(p);
        assert(pm_runtime_put_sync_suspend(&engine.dev) == 0);
        irq_wake_error = -EIO;
        assert(msm_geni_serial_runtime_resume(&engine.dev) == -EIO);
        assert(p->wakeup_enabled && irqs[33].enabled && irqs[33].wake_depth == 1);
        assert(!irqs[32].enabled && !p->geni_wake->active); no_enabled_resources();
        irq_wake_error = 0; remove_and_check(p);
    } else if (!strcmp(name, "pm_stop_rx_error_retains_resources")) {
        struct msm_geni_serial_port *p = bound(); active_port(p); stop_rx_error = -EBUSY;
        assert(msm_geni_serial_runtime_suspend(&engine.dev) == -EBUSY);
        assert(irqs[32].enabled && clks[0].prepares == 1 && p->geni_wake->active);
        stop_rx_error = 0; p->ioctl_count = 1; remove_shutdown_hook = true; remove_and_check(p);
    } else if (!strcmp(name, "pm_stop_rx_timeout_restores_main_irq")) {
        struct msm_geni_serial_port *p = bound(); active_port(p);
        atomic_set(&p->stop_rx_inprogress, 1);
        assert(msm_geni_serial_runtime_suspend(&engine.dev) == -EBUSY);
        assert(mdelay_calls == 11 && irqs[32].enabled && clks[0].prepares == 1);
        atomic_set(&p->stop_rx_inprogress, 0);
        p->ioctl_count = 1; remove_shutdown_hook = true; remove_and_check(p);
    } else if (!strcmp(name, "pm_wake_arm_failure_restores_resources")) {
        struct msm_geni_serial_port *p = bound(); active_port(p); irq_wake_error = -EIO;
        assert(msm_geni_serial_runtime_suspend(&engine.dev) == -EIO);
        assert(irqs[32].enabled && clks[0].prepares == 1 && !p->wakeup_enabled);
        assert(!irqs[33].enabled && !irqs[33].wake_depth);
        irq_wake_error = 0; p->ioctl_count = 1; remove_shutdown_hook = true; remove_and_check(p);
    } else if (!strcmp(name, "disabled_console_never_registers_tty_or_pm")) {
        node.console = true;
        assert(msm_geni_serial_probe(&engine) == 0);
        assert(engine.dev.drvdata == &msm_geni_console_port);
        assert(!port_adds && !clk_calls && !engine.dev.action_count && !hw_reads && !hw_writes);
        assert(engine.dev.power.usage_count.value == 0 && engine.dev.power.disable_depth == 1);
        assert(msm_geni_serial_remove(&engine) == 0 && !engine.dev.drvdata);
    } else if (!strcmp(name, "invalid_alias_never_reserves")) {
        node.alias = GENI_UART_NR_PORTS;
        assert(msm_geni_serial_probe(&engine) == -EINVAL);
        assert(!uart_line_id && !port_adds && !clk_calls);
    } else if (!strcmp(name, "invalid_non_of_line_never_reserves")) {
        engine.dev.of_node = NULL; engine.id = GENI_UART_NR_PORTS;
        assert(msm_geni_serial_probe(&engine) == -ENXIO);
        assert(!uart_line_id && !port_adds && !clk_calls);
    } else if (!strcmp(name, "no_match_never_reserves")) {
        no_match = true; assert(msm_geni_serial_probe(&engine) == -ENODEV);
        assert(!uart_line_id && !port_adds && !clk_calls);
    } else if (!strcmp(name, "occupied_alias_never_touches_owner")) {
        uart_line_id = 1;
        msm_geni_serial_ports[0].uport.private_data = &hs_driver;
        assert(msm_geni_serial_probe(&engine) == -ENODEV);
        assert(uart_line_id == 1 && msm_geni_serial_ports[0].uport.private_data == &hs_driver);
    } else if (!strcmp(name, "platform_drvdata_is_enclosing_uart_port")) {
        struct msm_geni_serial_port *p = bound(); p->loopback = 7;
        char output[8]; assert(loopback_show(&engine.dev, &dev_attr_loopback, output) == 2);
        assert(!strcmp(output, "7\n")); remove_and_check(p);
    } else assert(!"unknown host case");
    puts("ok"); return 0;
}
"""


FUNCTIONS = (
    "static struct msm_geni_serial_port *get_port_from_line(",
    "int msm_geni_serial_resources_on(", "int msm_geni_serial_resources_off(",
    "static int msm_geni_serial_power_on(", "static void msm_geni_serial_power_off(",
    "static int vote_clock_on(", "static int vote_clock_off(",
    "static void msm_geni_serial_shutdown(",
    "static int msm_geni_serial_init_gsi(", "static int msm_geni_se_clks_on_off(",
    "static int msm_geni_serial_get_ver_info(", "static int msm_geni_serial_get_irq_pinctrl(",
    "static int msm_geni_serial_get_clk(", "static int msm_geni_serial_read_dtsi(",
    "static int\nmsm_geni_serial_port_init(",
    "static void msm_geni_serial_probe_cleanup(", "static int msm_geni_serial_probe(",
    "static int msm_geni_serial_remove(", "static int msm_geni_serial_runtime_suspend(",
    "static int msm_geni_serial_runtime_resume(", "static ssize_t loopback_show(",
    "static void msm_geni_serial_hs_pm(",
)
OPTIONAL_FUNCTIONS = (
    "static void msm_geni_serial_clk_put(", "static struct clk *msm_geni_serial_get_ahb_clk(",
    "static void msm_geni_serial_remove_sysfs(", "static void msm_geni_serial_free_irqs(",
)


def harness_source():
    text = SOURCE.read_text()
    common = COMMON.read_text()
    geni = GENI.read_text()
    header = GENI_HEADER.read_text()
    uart_header = (KERNEL / "include/linux/serial_core.h").read_text()
    irq = re.search(r"^\s*(unsigned int)\s+irq;", uart_header, re.M)
    if not irq:
        raise AssertionError("UART host irq shim must match the production unsigned field")
    macros = "".join(macro(text, name) for name in (
        "GENI_UART_NR_PORTS", "GENI_UART_CONS_PORTS", "DEF_FIFO_DEPTH_WORDS", "DEF_FIFO_WIDTH_BITS",
        "PINCTRL_SHUTDOWN", "PINCTRL_DEFAULT", "PINCTRL_ACTIVE", "PINCTRL_SLEEP", "DEFAULT_SE_CLK",
        "DEFAULT_BUS_WIDTH", "UART_CORE2X_VOTE", "MAX_LEN", "DMA_RX_BUF_SIZE", "POLL_WAIT_TIMEOUT_MSEC",
        "SUSPEND_RETRY_COUNT", "UART_KPI_TX_RX_INSTANCES"))
    macros += "".join(macro(header, name) for name in (
        "GENI_OUTPUT_CTRL", "GENI_IF_DISABLE_RO", "FIFO_IF_DISABLE", "SE_GENI_STATUS",
        "M_GENI_CMD_ACTIVE", "GENI_SER_M_CLK_CFG", "GENI_SER_S_CLK_CFG"))
    declarations = "".join(declaration(header, name) for name in (
        "enum geni_se_xfer_mode {", "enum geni_se_protocol_type {", "enum geni_icc_path_index {",
        "struct geni_icc_path {", "struct geni_se {"))
    declarations += "".join(declaration(text, name) for name in (
        "enum uart_error_code {", "enum uart_port_state {", "struct uart_kpi_capture {",
        "struct msm_geni_serial_ver_info {", "struct msm_geni_serial_rsc {", "struct msm_geni_serial_port {"))
    bodies = "".join(production_function(geni, s) for s in (
        "int geni_icc_enable(", "int geni_icc_set_bw(", "int geni_icc_disable("))
    bodies += "".join(production_function(common, s) for s in (
        "static inline int geni_se_common_resources_init(",
        "static inline int geni_se_common_clks_on(", "static inline void geni_se_common_clks_off("))
    bodies += "".join(production_function(text, s) for s in OPTIONAL_FUNCTIONS if s in text)
    bodies += "".join(production_function(text, s) for s in FUNCTIONS)
    return SHIM + macros + declarations + APIS + bodies + CASES


CASES_LIST = (
    "wrapper_defer", "wrapper_invalid", "wrapper_unbound",
    *("clock_defer_" + str(i) for i in range(3)),
    *("clock_error_" + str(i) for i in range(3)),
    *("icc_get_defer_" + str(i) for i in range(3)),
    "no_mmio_resource", "mapping_failure", "pinctrl_defer", "active_pins_defer",
    "default_pins_defer", "sleep_pins_defer", "shutdown_pins_defer",
    "primary_irq_defer", "primary_irq_absent", "optional_irq_defer", "irq_name_allocation_failure",
    "primary_irq_request_failure", "wakeup_irq_request_failure", "wakeup_queue_failure",
    "wake_source_failure", "rx_fifo_failure", "wrong_firmware_protocol",
    *("prepare_failure_" + str(i) for i in range(3)),
    "gsi_allocation_failure", "gsi_tx_queue_failure", "gsi_rx_queue_failure", "uart_add_failure",
    "defer_then_retry", "wrapper_clock_devres_owner", "wrapper_clock_failure_releases_engine_refs",
    "wrapper_clock_action_failure", "duplicate_does_not_touch_live_port",
    "reservation_unwind_preserves_other_port", "remove_releases_reservation_and_pm",
    "remove_keeps_wake_alive_for_shutdown", "remove_balances_existing_ioctl_vote",
    "remove_clears_cached_clock_table_and_rx_buffer", "remove_balances_forbid_vote",
    "remove_gsi_workqueues_once", "optional_wakeup_absent_is_zero", "default_pin_fallback",
    "optional_shutdown_falls_back_to_sleep",
    "hs_pm_clock_failure_has_no_register_access",
    *("resources_enable_failure_" + str(i) for i in range(3)),
    *("resources_bw_failure_" + str(i) for i in range(3)),
    *("resources_clock_failure_" + str(i) for i in range(3)),
    "clocks_partial_icc_enable_unwind", "gsi_partial_icc_enable_unwind",
    "firmware_teardown_error_propagates", "firmware_error_has_precedence_over_teardown",
    "pm_get_failure_has_no_vote", "manual_pm_resume_failure_propagates",
    "manual_pm_active_vote_is_balanced", "shutdown_get_failure_has_no_unowned_put",
    "ioctl_votes_are_idempotent_and_balanced", "pm_suspend_resume_balances_wake_and_resources",
    "pm_suspend_busy_retains_vote", "pm_resume_failure_retains_wakeup_irq",
    "pm_suspend_off_failure_restores_resources", "pm_wake_arm_failure_restores_resources",
    "pm_sleep_pin_failure_restores_resources", "pm_unset_wake_failure_preserves_suspended_state",
    "pm_stop_rx_error_retains_resources", "pm_stop_rx_timeout_restores_main_irq",
    "disabled_console_never_registers_tty_or_pm", "invalid_alias_never_reserves",
    "invalid_non_of_line_never_reserves", "no_match_never_reserves",
    "occupied_alias_never_touches_owner", "platform_drvdata_is_enclosing_uart_port",
)


class LiuqinUartTests(NativeTest, unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.compile(harness_source(), "liuqin-uart-host-", extra_flags=("-Wno-unused-function",))


def case_test(name):
    def test(self):
        self.check(name)
    return test


for _case in CASES_LIST:
    setattr(LiuqinUartTests, "test_" + _case, case_test(_case))


class UartScopeTests(unittest.TestCase):
    def test_vendor_ttyhs_remains_without_kernel_hci_or_serdev_binding(self):
        text = SOURCE.read_text()
        driver = declaration(text, "static struct uart_driver msm_geni_serial_hs_driver = {")
        self.assertIn('.dev_name = "ttyHS"', driver)
        self.assertNotIn(".cons", driver)
        for token in ("serdev_device", "hci_uart", '"qcom,qca6490"'):
            self.assertNotIn(token, text)

    def test_uart_clock_rates_and_baud_algorithm_are_unchanged(self):
        before = KERNEL / "dist/host-radio-qca6490-review-20261123-01/before-uart-safety-source/msm_geni_serial.c"
        if not before.exists():
            self.skipTest("before-source snapshot is required for this review-only comparison")
        old, new = before.read_text(), SOURCE.read_text()
        for name in ("DEFAULT_SE_CLK", "UART_CORE2X_VOTE", "UART_CONSOLE_CORE2X_VOTE", "UART_OVERSAMPLING"):
            self.assertEqual(macro(old, name), macro(new, name))
        for signature in ("static int msm_geni_serial_config_baud_rate(",
                          "static void msm_geni_serial_set_termios("):
            self.assertEqual(production_function(old, signature), production_function(new, signature))


BASELINE_REGRESSIONS = (
    "primary_irq_defer", "optional_irq_defer", "wrapper_clock_devres_owner",
    "duplicate_does_not_touch_live_port", "reservation_unwind_preserves_other_port",
    "remove_releases_reservation_and_pm", "remove_keeps_wake_alive_for_shutdown",
    "optional_shutdown_falls_back_to_sleep", "resources_bw_failure_1",
    "clocks_partial_icc_enable_unwind", "firmware_teardown_error_propagates",
    "manual_pm_resume_failure_propagates", "pm_resume_failure_retains_wakeup_irq",
    "pm_suspend_off_failure_restores_resources", "pm_wake_arm_failure_restores_resources",
)


def review_run(review, pass_label="pass01", baseline_json=None):
    """Write exclusive new artifacts; never replace evidence from an earlier pass."""
    global SOURCE
    if not re.fullmatch(r"pass[0-9]{2}", pass_label):
        raise ValueError("pass label must be passNN")
    log_path = review / ("uart-host-tests-" + pass_label + ".log")
    json_path = review / ("uart-host-tests-" + pass_label + ".json")
    if log_path.exists() or json_path.exists():
        raise FileExistsError("refusing to overwrite UART host-test artifacts")
    before = review / "before-uart-safety-source/msm_geni_serial.c"
    before_hash = hashlib.sha256(before.read_bytes()).hexdigest()
    if before_hash != PASS03_SHA256:
        raise AssertionError("before-source is not the retained successful pass03 source")
    start_hash = hashlib.sha256(UART.read_bytes()).hexdigest()
    results = {}
    with log_path.open("x") as log:
        log.write("RAM-only production-C UART tests, ASan+UBSan. No kernel or device operations.\n")
        log.write("before_sha256=" + before_hash + "\nsource_sha256=" + start_hash + "\n")
        if baseline_json:
            baseline_data = json.loads(baseline_json.read_text())
            if baseline_data["before_source_sha256"] != before_hash:
                raise AssertionError("baseline evidence source identity differs")
            results["baseline_regressions"] = baseline_data["baseline_regressions"]
            results["baseline_evidence"] = {"path": str(baseline_json),
                "sha256": hashlib.sha256(baseline_json.read_bytes()).hexdigest(),
                "rerun": False}
            log.write("\nRetained baseline regression witnesses: " + str(baseline_json) + "\n")
        else:
            SOURCE = before
            log.write("\n=== retained pass03 regression witnesses (failure is expected evidence) ===\n")
            baseline = unittest.TestSuite(LiuqinUartTests("test_" + c) for c in BASELINE_REGRESSIONS)
            baseline_result = unittest.TextTestRunner(stream=log, verbosity=2).run(baseline)
            results["baseline_regressions"] = {
                "tests_run": baseline_result.testsRun,
                "failures": [{"test": str(t), "traceback": e} for t, e in baseline_result.failures],
                "errors": [{"test": str(t), "traceback": e} for t, e in baseline_result.errors],
                "all_regressions_reproduced": baseline_result.testsRun == len(BASELINE_REGRESSIONS)
                    and len(baseline_result.failures) == len(BASELINE_REGRESSIONS) and not baseline_result.errors,
            }
        SOURCE = UART
        log.write("\n=== current production source ===\n")
        current = unittest.TestSuite((unittest.defaultTestLoader.loadTestsFromTestCase(LiuqinUartTests),
                                     unittest.defaultTestLoader.loadTestsFromTestCase(UartScopeTests)))
        result = unittest.TextTestRunner(stream=log, verbosity=2).run(current)
        results["current"] = {
            "tests_run": result.testsRun, "passed": result.wasSuccessful(),
            "failures": [{"test": str(t), "traceback": e} for t, e in result.failures],
            "errors": [{"test": str(t), "traceback": e} for t, e in result.errors],
            "skipped": [{"test": str(t), "reason": e} for t, e in result.skipped],
        }
    end_hash = hashlib.sha256(UART.read_bytes()).hexdigest()
    results.update({
        "source": str(UART), "source_sha256": start_hash,
        "source_unchanged_during_tests": start_hash == end_hash,
        "before_source_sha256": before_hash, "parent_recompile_required": start_hash != before_hash,
        "test_source_sha256": hashlib.sha256(Path(__file__).read_bytes()).hexdigest(),
        "related_source_sha256": {str(p.relative_to(KERNEL)): hashlib.sha256(p.read_bytes()).hexdigest()
                                  for p in (GENI, COMMON, GENI_HEADER, KERNEL / "include/linux/serial_core.h")},
        "functions_extracted": list(FUNCTIONS), "hostcc": os.environ.get("HOSTCC", "cc"),
        "sanitizers": ["address", "undefined"], "temporary_directory": "/tmp/opencode (tmpfs)",
        "device_operations": False, "kernel_builds": False, "hardware_runtime": "unknown",
        "boundaries": [
            "GENI wrapper resolution and ICC acquisition are API stubs; their independent existing tests are not replaced.",
            "No firmware, real MMIO, DMA provider operation, IRQ delivery, PM scheduler/concurrency, or serial-core allocation failure internals are emulated.",
            "Persistent ICC disable/rollback failure cannot guarantee restored hardware; error propagation is not runtime recovery evidence.",
            "Normal close/remove ioctl and wake references are tested; every in-flight GSI/TX completion interleaving is not.",
            "Enabled console, deep sleep/hibernation and no-PM kernel configurations are not executed.",
        ],
    })
    with json_path.open("x") as output:
        json.dump(results, output, indent=2)
        output.write("\n")
    print(json.dumps({"log": str(log_path), "json": str(json_path),
                      "current": results["current"], "baseline_regressions": results["baseline_regressions"]["all_regressions_reproduced"],
                      "source_sha256": start_hash, "parent_recompile_required": results["parent_recompile_required"]}, indent=2))
    return 0 if result.wasSuccessful() and start_hash == end_hash else 1


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--review-dir", type=Path, help="write exclusive NEW UART pass01 evidence and compare the retained baseline")
    parser.add_argument("--pass-label", default="pass01", help="explicit new passNN filename after a correction; earlier logs are immutable")
    parser.add_argument("--reuse-baseline-json", type=Path, help="retain prior baseline witnesses instead of executing unchanged failures again")
    options, remaining = parser.parse_known_args()
    if options.review_dir:
        raise SystemExit(review_run(options.review_dir.resolve(), options.pass_label,
                                    options.reuse_baseline_json.resolve() if options.reuse_baseline_json else None))
    unittest.main(argv=[__file__, *remaining])
