#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-only
"""Actual M81 DFPS/cache/mode-change C, including every allocation fault.

Shims replace host resources, not the production mode-selector/DFPS algorithm.
The canonical table is separately recovered from the original shipped module.
"""
import importlib.util
import hashlib
import os
from pathlib import Path
import re
import shlex
import subprocess
import tempfile
import unittest

KERNEL = Path(__file__).resolve().parents[3]
DISPLAY = KERNEL.parent / "android_kernel_xiaomi_sm8450-modules-6.6/qcom/opensource/display-drivers/msm"
REVIEW = KERNEL / "dist/host-display-mode-review-20261122-163734"


def function_source(text, signature):
    start = text.index(signature)
    body = text.index("{", start)
    depth, end = 1, body + 1
    while depth:
        depth += (text[end] == "{") - (text[end] == "}")
        end += 1
    return text[start:end] + "\n"


SHIM = r"""
#include <assert.h>
#include <errno.h>
#include <stdbool.h>
#include <stddef.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
typedef uint32_t u32;
typedef uint64_t u64;
typedef int32_t s32;
#define BIT(n) (1U << (n))
#define ARRAY_SIZE(x) (sizeof(x) / sizeof((x)[0]))
#define GFP_KERNEL 0
#define ENOTSUPP 524
#define NO_OVERRIDE -1
#define DSI_MODE_MATCH_ACTIVE_TIMINGS BIT(0)
#define DSI_MODE_MATCH_PORCH_TIMINGS BIT(1)
#define DSI_MODE_MATCH_FULL_TIMINGS (BIT(0) | BIT(1))
#define DSI_MODE_MATCH_DSC_CONFIG BIT(2)
#define ZERO_OR_NULL_PTR(p) (!(p))
#define mult_frac(x, n, d) ((x) * (n) / (d))
#define DSI_ERR(...) ((void)0)
#define DSI_DEBUG(...) ((void)0)
#define SDE_EVT32(...) ((void)0)
#define DSI_PIXEL_FORMAT_RGB888 3
#define DSI_PIXEL_FORMAT_RGB101010 7
#define MSM_DISPLAY_VIDEO_MODE 0
#define MSM_DISPLAY_CMD_MODE 1
#define MSM_DISPLAY_DSC_MODE_ENABLED 1
struct mutex { bool locked; };
static void mutex_lock(struct mutex *m) { assert(!m->locked); m->locked = true; }
static void mutex_unlock(struct mutex *m) { assert(m->locked); m->locked = false; }
enum dsi_op_mode { DSI_OP_VIDEO_MODE = 1, DSI_OP_CMD_MODE = 2 };
enum dsi_dfps_type { DSI_DFPS_NONE, DSI_DFPS_SUSPEND_RESUME, DSI_DFPS_IMMEDIATE_CLK,
    DSI_DFPS_IMMEDIATE_HFP, DSI_DFPS_IMMEDIATE_VFP };
enum dsi_mode_flags { DSI_MODE_FLAG_SEAMLESS = BIT(0), DSI_MODE_FLAG_DFPS = BIT(1),
    DSI_MODE_FLAG_VBLANK_PRE_MODESET = BIT(2), DSI_MODE_FLAG_DMS = BIT(3),
    DSI_MODE_FLAG_VRR = BIT(4), DSI_MODE_FLAG_DYN_CLK = BIT(5), DSI_MODE_FLAG_DMS_FPS = BIT(6),
    DSI_MODE_FLAG_POMS_TO_VID = BIT(7), DSI_MODE_FLAG_POMS_TO_CMD = BIT(8) };
struct dsi_mode_info {
    u32 h_active, h_back_porch, h_sync_width, h_front_porch, h_skew;
    u32 v_active, v_back_porch, v_sync_width, v_front_porch, refresh_rate;
    u64 clk_rate_hz;
    bool dsc_enabled, fsc_mode;
    u32 qsync_min_fps, dsi_transfer_time_us, min_dsi_clk_hz, mdp_transfer_time_us;
};
#define DSI_V_TOTAL(t) ((t)->v_active + (t)->v_back_porch + (t)->v_sync_width + (t)->v_front_porch)
static u32 dsi_h_total_dce(struct dsi_mode_info *t)
{ return t->h_active + t->h_back_porch + t->h_sync_width + t->h_front_porch; }
struct msm_dyn_clk_list { u32 count; u32 *rates, *front_porches, *pixel_clks_khz; };
struct dsi_display_mode_priv_info {
    bool dsc_enabled, widebus_support;
    u32 qsync_min_fps, dsi_transfer_time_us, min_dsi_clk_hz, mdp_transfer_time_us;
    u32 *phy_timing_val;
    struct msm_dyn_clk_list bit_clk_list;
    void *shared_command_payload;
};
struct dsi_display_mode { struct dsi_mode_info timing; u32 pixel_clk_khz, dsi_mode_flags,
    panel_mode_caps; bool is_preferred; u32 mode_idx; struct dsi_display_mode_priv_info *priv_info; };
struct dsi_dfps_capabilities { bool dfps_support; enum dsi_dfps_type type; u32 dfps_list_len; u32 *dfps_list; };
struct dsi_dyn_clk_caps { bool dyn_clk_support, maintain_const_fps; };
struct device_node { u64 panel_id; bool present; };
struct dsi_parser_utils { struct device_node *data; int (*read_u64)(const struct device_node *, const char *, u64 *); };
struct dsi_panel_mi { u32 dfps_vfp[8]; int dfps_vfp_count; };
struct dsi_host_common_cfg { int dst_format; struct { bool enabled; u32 num_sublinks; } split_link; };
struct dsi_qsync_capabilities { u32 qsync_min_fps, qsync_min_fps_list_len; u32 *qsync_min_fps_list; };
struct dsi_panel { struct dsi_parser_utils utils; enum dsi_op_mode panel_mode;
    struct dsi_display_mode *cur_mode; struct dsi_dfps_capabilities dfps_caps; struct dsi_dyn_clk_caps dyn_clk_caps;
    struct dsi_host_common_cfg host_config; u32 num_display_modes, num_timing_nodes; bool dsc_switch_supported;
    struct dsi_qsync_capabilities qsync_caps;
    struct dsi_panel_mi mi; };
struct dsi_ctrl { u32 frame_threshold_time_us; struct { bool widebus_support; } hw; };
struct dsi_display_ctrl { struct dsi_ctrl *ctrl; };
struct drm_connector { int expected_panel_mode; };
struct sde_connector { int expected_panel_mode; };
#define to_sde_connector(x) ((struct sde_connector *)(x))
struct dsi_display { struct dsi_panel *panel; struct dsi_display_mode *modes; struct drm_connector *drm_conn;
    struct mutex display_lock; u32 ctrl_count, clk_master_idx; struct dsi_display_ctrl ctrl[2];
    int cmdline_timing, cmdline_topology; const char *name;
    struct { enum dsi_op_mode panel_mode; } config; bool dyn_bit_clk_pending; };
struct msm_sub_mode { u32 dsc_mode; };
static int allocation_count, fail_at, cap_error, panel_error_index = -1;
static int adjustment_count, populate_calls, parse_calls;
static void *allocations[4096];
static bool alive[4096];
static size_t alloc_bytes[4096];
static void *allocate(size_t size)
{
    allocation_count++;
    if (allocation_count == fail_at) return NULL;
    void *ptr = calloc(1, size ? size : 1); assert(ptr);
    allocations[allocation_count] = ptr; alive[allocation_count] = true;
    alloc_bytes[allocation_count] = size; return ptr;
}
#define kcalloc(n, s, f) allocate((n) * (s))
#define kvzalloc(n, f) allocate(n)
static void *kmemdup(const void *source, size_t size, int flags)
{ (void)flags; void *ptr = allocate(size); if (ptr) memcpy(ptr, source, size); return ptr; }
static void kfree(void *ptr)
{
    if (!ptr) return;
    for (int i = 1; i <= allocation_count; ++i)
        if (allocations[i] == ptr && alive[i]) { alive[i] = false; free(ptr); return; }
    assert(!"free of unowned or previously freed resource");
}
#define kvfree kfree
static void all_freed(void)
{ for (int i = 1; i <= allocation_count; ++i) assert(!alive[i]); }
static bool owned_alive(void *ptr)
{ for (int i = 1; i <= allocation_count; ++i) if (ptr == allocations[i] && alive[i]) return true; return false; }
static int read_panel_id(const struct device_node *node, const char *name, u64 *value)
{ assert(!strcmp(name, "mi,panel-id")); if (!node || !node->present) return -ENOENT; *value = node->panel_id; return 0; }
static int dsi_panel_get_dfps_caps(struct dsi_panel *panel, struct dsi_dfps_capabilities *caps)
{ if (cap_error) return cap_error; *caps = panel->dfps_caps; return 0; }
static void adjust_timing_by_ctrl_count(struct dsi_display *display, struct dsi_display_mode *m, bool unused)
{
    (void)unused; adjustment_count++;
    m->timing.h_active /= display->ctrl_count; m->timing.h_front_porch /= display->ctrl_count;
    m->timing.h_back_porch /= display->ctrl_count; m->timing.h_sync_width /= display->ctrl_count;
    m->timing.h_skew /= display->ctrl_count; m->pixel_clk_khz /= display->ctrl_count;
}
static struct dsi_display_mode base_mode;
static int dsi_panel_get_mode(struct dsi_panel *panel, u32 idx, struct dsi_display_mode *mode, int topo)
{
    (void)topo; parse_calls++;
    if ((int)idx == panel_error_index) return -EIO;
    *mode = base_mode;
    mode->mode_idx = idx;
    struct dsi_display_mode_priv_info *p = allocate(sizeof(*p));
    if (!p) { mode->priv_info = NULL; return -ENOMEM; }
    mode->priv_info = p; p->dsc_enabled = mode->timing.dsc_enabled;
    p->phy_timing_val = allocate(16);
    if (!p->phy_timing_val) goto error;
    p->shared_command_payload = allocate(32);
    if (!p->shared_command_payload) goto error;
    if (panel->dyn_clk_caps.dyn_clk_support) {
        p->bit_clk_list.count = 2;
        p->bit_clk_list.rates = allocate(8);
        if (!p->bit_clk_list.rates) goto error;
        p->bit_clk_list.rates[0] = 1007032320; p->bit_clk_list.rates[1] = 1007032321;
    }
    return 0;
error:
    kfree(p->phy_timing_val); kfree(p->shared_command_payload);
    kfree(p->bit_clk_list.rates); kfree(p); mode->priv_info = NULL; return -ENOMEM;
}
static void dsi_panel_put_mode(struct dsi_display_mode *m)
{ kfree(m->priv_info->shared_command_payload); kfree(m->priv_info); m->priv_info = NULL; }
static void dsi_panel_calc_dsi_transfer_time(struct dsi_host_common_cfg *h, struct dsi_display_mode *m, u32 threshold)
{ (void)h; (void)m; (void)threshold; }
static void _dsi_display_populate_bit_clks(struct dsi_display *d, int start, int end)
{ assert(d && start <= end); populate_calls++; }
"""

CASES = r"""
static u32 rate_list[] = {120,60,144,90,50,48,30};
static struct device_node node = {.panel_id = 0x004d383150420200ULL, .present = true};
static struct drm_connector connector;
static struct dsi_panel panel;
static struct dsi_display display;
static struct dsi_ctrl ctrl;
static void setup(void)
{
    panel.utils.data = &node; panel.utils.read_u64 = read_panel_id;
    panel.panel_mode = DSI_OP_VIDEO_MODE; panel.host_config.dst_format = DSI_PIXEL_FORMAT_RGB888;
    panel.num_timing_nodes = 1; panel.num_display_modes = ARRAY_SIZE(rate_list);
    panel.dfps_caps = (struct dsi_dfps_capabilities){true, DSI_DFPS_IMMEDIATE_VFP, ARRAY_SIZE(rate_list), rate_list};
    display.panel = &panel; display.ctrl_count = 2; display.ctrl[0].ctrl = &ctrl;
    display.ctrl[1].ctrl = &ctrl; display.drm_conn = &connector; display.config.panel_mode = DSI_OP_VIDEO_MODE;
    display.cmdline_timing = NO_OVERRIDE; display.name = "M81-test";
    base_mode = (struct dsi_display_mode){.timing = {.h_active=900,.h_front_porch=100,.h_back_porch=46,
        .h_sync_width=2,.v_active=2880,.v_front_porch=26,.v_back_porch=214,.v_sync_width=2,
        .refresh_rate=120,.clk_rate_hz=1007032320,.dsc_enabled=true},.panel_mode_caps=DSI_OP_VIDEO_MODE};
    panel.cur_mode = &base_mode;
}
static void release_successful_cache(void)
{
    for (u32 i = 0; i < panel.num_display_modes; ++i) {
        struct dsi_display_mode_priv_info *p = display.modes[i].priv_info;
        if (!p) continue;
        for (u32 j = i + 1; j < panel.num_display_modes; ++j) {
            struct dsi_display_mode_priv_info *other = display.modes[j].priv_info;
            if (!other) continue;
            if (other->phy_timing_val == p->phy_timing_val) other->phy_timing_val = NULL;
            if (other->shared_command_payload == p->shared_command_payload) other->shared_command_payload = NULL;
        }
        kfree(p->phy_timing_val); kfree(p->bit_clk_list.rates);
        kfree(p->bit_clk_list.front_porches); kfree(p->bit_clk_list.pixel_clks_khz);
        dsi_panel_put_mode(&display.modes[i]);
    }
    kfree(display.modes); display.modes = NULL; all_freed();
}
int main(int argc, char **argv)
{
    assert(argc >= 2); setup();
    if (!strcmp(argv[1], "all_stock_modes_and_vrr")) {
        struct dsi_display_mode *out = NULL;
        assert(!dsi_display_get_modes(&display, &out) && out == display.modes);
        const u32 hfp[] = {200,200,52,500,498,498,498};
        const u32 vfp[] = {26,3148,26,26,2524,2758,6270};
        for (u32 i = 0; i < ARRAY_SIZE(rate_list); ++i) {
            assert(out[i].timing.h_front_porch == hfp[i] && out[i].timing.v_front_porch == vfp[i]);
            assert(out[i].timing.refresh_rate == rate_list[i] && out[i].timing.h_active == 1800);
            assert(out[i].timing.v_active == 2880 && out[i].timing.clk_rate_hz == 1007032320);
            assert(owned_alive(out[i].priv_info->shared_command_payload));
            assert(owned_alive(out[i].priv_info->phy_timing_val));
            for (u32 j = 0; j < ARRAY_SIZE(rate_list); ++j) {
                struct dsi_display_mode next = out[j];
                if (i != j) {
                    assert(!dsi_display_validate_mode_change(&display, &out[i], &next));
                    assert(next.dsi_mode_flags & DSI_MODE_FLAG_VRR);
                    assert(!(next.dsi_mode_flags & DSI_MODE_FLAG_DMS));
                    assert(!dsi_display_mode_match(&out[i], &next, DSI_MODE_MATCH_FULL_TIMINGS));
                }
            }
        }
        int before = allocation_count;
        assert(!dsi_display_get_modes(&display, &out));
        assert(before == allocation_count);
        release_successful_cache();
    } else if (!strcmp(argv[1], "second_exact_panel_id")) {
        node.panel_id = 0x004d383150360200ULL;
        struct dsi_display_mode m = base_mode; m.timing.h_active *= 2; m.timing.h_front_porch *= 2;
        m.timing.refresh_rate = 144;
        assert(!dsi_panel_mi_get_dfps_timing(&panel,&m));
        assert(m.timing.h_front_porch == 52 && m.timing.v_front_porch == 26);
    } else if (!strcmp(argv[1], "120_keeps_original_input")) {
        struct dsi_display_mode m = base_mode; m.timing.h_active *= 2; m.timing.h_front_porch *= 2;
        struct dsi_display_mode before = m;
        assert(!dsi_panel_mi_get_dfps_timing(&panel,&m)); assert(!memcmp(&m,&before,sizeof(m)));
    } else if (!strcmp(argv[1], "unsupported_m81_mode_not_published")) {
        rate_list[2] = 165;
        struct dsi_display_mode *out = (void *)1;
        assert(dsi_display_get_modes(&display,&out) == -EINVAL);
        assert(!out && !display.modes); all_freed();
    } else if (!strcmp(argv[1], "unmatched_panel_keeps_generic_negative_error")) {
        node.panel_id = 0x004d38324100420200ULL;
        struct dsi_display_mode m = base_mode; m.timing.h_active *= 2; m.timing.h_front_porch *= 2;
        m.timing.refresh_rate = 144;
        assert(dsi_panel_mi_get_dfps_timing(&panel,&m) == -ENOENT);
        assert(dsi_display_get_dfps_timing(&display,&m,120) == -EINVAL);
        assert(m.timing.v_front_porch == 26 && m.timing.h_front_porch == 200);
    } else if (!strcmp(argv[1], "generic_failure_unwinds_shared_resources")) {
        node.present = false;
        struct dsi_display_mode *out = NULL;
        assert(dsi_display_get_modes(&display,&out) == -EINVAL); assert(!out && !display.modes); all_freed();
    } else if (!strcmp(argv[1], "allocation_failure") || !strcmp(argv[1], "allocation_failure_dyn")) {
        assert(argc == 3); fail_at = atoi(argv[2]);
        panel.dyn_clk_caps.dyn_clk_support = !strcmp(argv[1], "allocation_failure_dyn");
        struct dsi_display_mode *out = NULL;
        int ret = dsi_display_get_modes(&display,&out);
        if (fail_at <= allocation_count) { assert(ret == -ENOMEM); assert(!out && !display.modes); all_freed(); }
        else { assert(!ret && out); printf("%d\n",allocation_count); release_successful_cache(); }
    } else if (!strcmp(argv[1], "later_panel_failure_unwinds_previous_timing")) {
        panel.num_timing_nodes = 2; panel.num_display_modes *= 2; panel_error_index = 1;
        struct dsi_display_mode *out = NULL;
        assert(dsi_display_get_modes(&display,&out) == -EIO); assert(!out && !display.modes); all_freed();
    } else if (!strcmp(argv[1], "malformed_count_never_overruns_cache")) {
        panel.num_display_modes = 1;
        struct dsi_display_mode *out = NULL;
        assert(dsi_display_get_modes(&display,&out) == -EINVAL); assert(!out && !display.modes); all_freed();
    } else if (!strcmp(argv[1], "capability_error_not_faked")) {
        cap_error = -EIO;
        struct dsi_display_mode *out = NULL;
        assert(dsi_display_get_modes(&display,&out) == -EIO); assert(!out && !display.modes); all_freed();
    } else if (!strcmp(argv[1], "wrong_geometry_or_command_mode_not_overridden")) {
        struct dsi_display_mode m = base_mode;
        m.timing.refresh_rate = 144;
        assert(dsi_panel_mi_get_dfps_timing(&panel,&m) == -EINVAL);
        m.timing.h_active = 1800; panel.panel_mode = DSI_OP_CMD_MODE;
        assert(dsi_panel_mi_get_dfps_timing(&panel,&m) == -EINVAL);
        panel.panel_mode = DSI_OP_VIDEO_MODE; m.timing.dsc_enabled = false;
        assert(dsi_panel_mi_get_dfps_timing(&panel,&m) == -EINVAL);
    } else if (!strcmp(argv[1], "full_match_does_not_ignore_active_fps_mismatch")) {
        struct dsi_display_mode a = base_mode, b = a;
        b.timing.refresh_rate = 144;
        assert(!dsi_display_mode_match(&a,&b,DSI_MODE_MATCH_FULL_TIMINGS));
        b = a; b.timing.h_active = 123;
        assert(!dsi_display_mode_match(&a,&b,DSI_MODE_MATCH_FULL_TIMINGS));
        b = a;
        assert(dsi_display_mode_match(&a,&b,DSI_MODE_MATCH_FULL_TIMINGS));
    } else if (!strcmp(argv[1], "lookup_uses_exact_canonical_timings")) {
        struct dsi_display_mode *out = NULL, *found = NULL;
        assert(!dsi_display_get_modes(&display,&out));
        struct dsi_display_mode cmp = out[2];
        assert(!dsi_display_find_mode(&display,&cmp,NULL,&found) && found == &out[2]);
        cmp = out[2]; cmp.timing.h_front_porch++;
        assert(dsi_display_find_mode(&display,&cmp,NULL,&found) == -ENOENT && !found);
        release_successful_cache();
    } else assert(!"unknown case");
    assert(!display.display_lock.locked);
    return 0;
}
"""


class M81DfpsTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory(prefix="liuqin-m81-dfps-c-", dir="/tmp/opencode")
        cls.addClassCleanup(cls.tmp.cleanup)
        display = (DISPLAY / "dsi/dsi_display.c").read_text()
        body = function_source((DISPLAY / "dsi/dsi_panel_mi.c").read_text(), "int dsi_panel_mi_get_dfps_timing(")
        body += function_source((DISPLAY / "dsi/dsi_panel_mi.c").read_text(), "void dsi_panel_mi_override_dfps_vfp(")
        for signature in ("static bool dsi_display_is_seamless_dfps_possible(",
                          "static int dsi_display_dfps_calc_front_porch(",
                          "static int dsi_display_get_dfps_timing(",
                          "static int dsi_display_mode_dyn_clk_cpy(",
                          "static void dsi_display_free_unpublished_modes(",
                          "int dsi_display_get_modes(",
                          "static bool dsi_display_match_timings(",
                          "bool dsi_display_mode_match(",
                          "int dsi_display_find_mode(",
                          "static inline bool dsi_display_mode_switch_dfps(",
                          "int dsi_display_validate_mode_change("):
            body += function_source(display, signature)
        source = Path(cls.tmp.name) / "dfps.c"
        source.write_text(SHIM + body + CASES)
        cls.binary = Path(cls.tmp.name) / "dfps-tests"
        result = subprocess.run(shlex.split(os.environ.get("HOSTCC", "cc")) + [
            "-std=gnu11", "-g", "-O1", "-Wall", "-Wextra", "-fsanitize=address,undefined",
            "-fno-omit-frame-pointer", str(source), "-o", str(cls.binary)], capture_output=True, text=True, timeout=30)
        if result.returncode:
            raise RuntimeError(result.stderr)

    def check(self, case, *args):
        result = subprocess.run([str(self.binary), case, *map(str, args)], capture_output=True, text=True, timeout=10)
        self.assertEqual(result.returncode, 0, result.stderr)
        return result.stdout

    def test_all_allocation_failures_no_partial_cache_or_leak(self):
        for case in ("allocation_failure", "allocation_failure_dyn"):
            count = int(self.check(case, 9999))
            for point in range(1, count + 1):
                with self.subTest(case=case, allocation=point):
                    self.check(case, point)

    def test_actual_shipped_m81_table_and_production_cases_agree(self):
        spec = importlib.util.spec_from_file_location("m81_stock_proof", REVIEW / "stock_dfps_proof.py")
        proof = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(proof)
        rows = proof.inspect((REVIEW / "stock-module/msm_drm.ko").read_bytes())["rows"]
        source = function_source((DISPLAY / "dsi/dsi_panel_mi.c").read_text(), "int dsi_panel_mi_get_dfps_timing(")
        parsed = {int(fps): (int(hfp), int(vfp)) for fps, hfp, vfp in
                  re.findall(r"case (\d+):\s*hfp = (\d+);\s*vfp = (\d+);", source)}
        expected = {row["fps"]: (row["h_front_porch"], row["v_front_porch"])
                    for row in rows if row["action"] == "write_both"}
        self.assertEqual(parsed, expected)
        self.assertEqual(next(row for row in rows if row["fps"] == 120)["action"], "retain_input_timing")

    def test_lookup_failure_is_boolean_false_before_programming(self):
        source = function_source((DISPLAY / "dsi/dsi_drm.c").read_text(), "static bool dsi_bridge_mode_fixup(")
        self.assertRegex(source, r"dsi_display_find_mode\([^;]+;\s*if \(rc\)\s*return false;")
        self.assertNotRegex(source, r"if \(rc\)\s*return rc;")

    def test_no_public_abi_extension_or_video_host_acceptance(self):
        # v44 appends private DDIC command IDs; existing enum IDs, timing
        # structures and video-host acceptance must remain exactly unchanged.
        name = "dsi/dsi_display.h"
        self.assertEqual((DISPLAY / name).read_bytes(), (REVIEW / "source-before/msm" / name).read_bytes())
        defs = (DISPLAY / "dsi/dsi_defs.h").read_text()
        new_commands = ''.join(f'\tDSI_CMD_SET_MI_PEN_{fps},\n' for fps in (144, 120, 90, 60, 50, 48, 30))
        new_commands += '\tDSI_CMD_SET_MI_PEN_CLEAR,\n'
        self.assertIn(new_commands + '\tDSI_CMD_SET_MAX', defs)
        self.assertEqual(defs.replace(new_commands, '', 1).encode(),
                         (REVIEW / "source-before/msm/dsi/dsi_defs.h").read_bytes())
        # The user's later, already-installed controller fix establishes pdev
        # before failure cleanup. Do not require its older NULL-backpointer
        # version or discard that work to satisfy a whole-file guard.
        controller = (DISPLAY / 'dsi/dsi_ctrl.c').read_bytes()
        self.assertEqual(hashlib.sha256(controller).hexdigest(),
                         '8ba4a8d245abd52af558f6ee3ca06724fedca58c78b0d15e56f0f397fb58c75c')
        probe = function_source(controller.decode(), 'static int dsi_ctrl_dev_probe(')
        self.assertLess(probe.index('dsi_ctrl->pdev = pdev'), probe.index('dsi_ctrl_clocks_init('))
        source = (DISPLAY / "dsi/dsi_panel_mi.c").read_text()
        self.assertNotIn("EXPORT_SYMBOL(dsi_panel_mi_get_dfps_timing)", source)


def case_test(name):
    def test(self):
        self.check(name)
    return test


for _case in ("all_stock_modes_and_vrr", "second_exact_panel_id", "120_keeps_original_input",
              "unsupported_m81_mode_not_published", "unmatched_panel_keeps_generic_negative_error",
              "generic_failure_unwinds_shared_resources", "later_panel_failure_unwinds_previous_timing",
              "malformed_count_never_overruns_cache", "capability_error_not_faked",
              "wrong_geometry_or_command_mode_not_overridden", "full_match_does_not_ignore_active_fps_mismatch",
              "lookup_uses_exact_canonical_timings"):
    setattr(M81DfpsTests, "test_" + _case, case_test(_case))


if __name__ == "__main__":
    unittest.main()
