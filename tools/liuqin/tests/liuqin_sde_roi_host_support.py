# SPDX-License-Identifier: GPL-2.0-only
"""Host fixtures for actual SDE ROI scratch lifetime and geometric checks.

The lifecycle binary supplies faultable helper callbacks. The geometry binary
executes the real helper C and rectangle C; only DRM enumeration, resource
lookup and allocation are host fixtures. Neither binary talks to hardware.
"""

ROI_PREAMBLE = r"""
#include <assert.h>
#include <errno.h>
#include <stdbool.h>
#include <stddef.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
typedef uint8_t u8;
typedef uint16_t u16;
typedef uint32_t u32;
typedef uint64_t u64;
#define GFP_KERNEL 0
#define noinline __attribute__((noinline))
#define ARRAY_SIZE(a) (sizeof(a) / sizeof((a)[0]))
#define BIT(n) (1U << (n))
#define container_of(p, t, m) ((t *)((char *)(p) - offsetof(t, m)))
#define min(a, b) ({ __auto_type _a = (a); __auto_type _b = (b); _a < _b ? _a : _b; })
#define max(a, b) ({ __auto_type _a = (a); __auto_type _b = (b); _a > _b ? _a : _b; })
#define SDE_ERROR(...) ((void)0)
#define pr_err(...) ((void)0)
#define SDE_DEBUG(...) ((void)0)
#define SDE_EVT32(...) ((void)0)
#define SDE_EVT32_VERBOSE(...) ((void)0)
#define DRMID(p) ((p)->base.id)
#define ERR_PTR(e) ((void *)(intptr_t)(e))
#define PTR_ERR(p) ((int)(intptr_t)(p))
#define IS_ERR_OR_NULL(p) (!(p) || (uintptr_t)(p) >= (uintptr_t)-4095)
#define CONNECTOR_PROP_ROI_V1 1
#define CONNECTOR_PROP_AUTOREFRESH 2
#define SDE_RM_TOPOLOGY_GROUP_3DMERGE_DSC 1
struct drm_clip_rect { u16 x1, y1, x2, y2; };
"""

ROI_TYPES = r"""
struct drm_mode_object { u32 id; };
struct drm_crtc;
struct drm_connector;
struct drm_connector_state { struct drm_crtc *crtc; struct drm_connector *connector; };
struct drm_connector { struct drm_mode_object base; struct drm_connector_state *state; };
struct drm_encoder { bool clone; };
struct msm_property_info { int unused; };
struct msm_property_state { bool roi_dirty; };
struct sde_connector_state {
    struct drm_connector_state base;
    struct msm_property_state property_state;
    struct msm_mode_info mode_info;
    struct msm_roi_list rois;
    u64 autorefresh;
    int mode_error;
};
struct sde_connector {
    struct drm_connector base;
    struct msm_property_info property_info;
    struct drm_encoder *encoder;
};
struct drm_plane { struct drm_mode_object base; };
struct drm_plane_state { int crtc_x, crtc_y; u32 crtc_w, crtc_h; };
struct drm_atomic_state {
    int num_connectors;
    struct drm_connector *connectors[8];
    struct drm_connector_state *connector_states[8];
};
struct drm_crtc_state {
    struct drm_atomic_state *state;
    struct { u32 hdisplay, vdisplay; } adjusted_mode;
    int plane_count;
    struct drm_plane *planes[8];
    struct drm_plane_state *plane_states[8];
};
struct drm_crtc { struct drm_mode_object base; };
struct sde_catalog { bool present; };
struct sde_rm { bool merge_dsc; };
struct sde_kms { struct sde_catalog *catalog; struct sde_rm rm; };
struct sde_crtc {
    struct drm_crtc base;
    const char *name;
    int num_mixers;
    bool mixers_swapped;
    struct sde_kms *kms;
};
struct sde_crtc_state {
    struct drm_crtc_state base;
    int num_connectors;
    struct drm_connector *connectors[8];
    struct msm_roi_list user_roi_list;
    struct sde_rect crtc_roi, lm_bounds[MAX_MIXERS_PER_CRTC], lm_roi[MAX_MIXERS_PER_CRTC];
    u32 num_ds_enabled;
    bool is_ppsplit, roi_dirty;
};
#define to_sde_crtc(p) container_of((p), struct sde_crtc, base)
#define to_sde_crtc_state(p) container_of((p), struct sde_crtc_state, base)
#define to_sde_connector(p) container_of((p), struct sde_connector, base)
#define to_sde_connector_state(p) container_of((p), struct sde_connector_state, base)
#define for_each_new_connector_in_state(a, conn, st, i) \
    for ((i) = 0; (i) < (a)->num_connectors && \
        (((conn) = (a)->connectors[i]), ((st) = (a)->connector_states[i]), 1); ++(i))
#define drm_atomic_crtc_state_for_each_plane_state(plane, pst, st) \
    for (int host_plane_index = 0; host_plane_index < (st)->plane_count && \
        (((plane) = (st)->planes[host_plane_index]), ((pst) = (st)->plane_states[host_plane_index]), 1); ++host_plane_index)
enum host_stage { MODE_INFO = 1, CRTC_ROI, AUTOREFRESH, LM_ROI = 10, SYMMETRY = 20, PLANES };
static int trace_stages[128], trace_count, fail_stage, fail_occurrence, fail_seen, helper_error;
static int allocation_calls, free_calls, mode_calls, mode_fail_at;
static bool allocation_fail, heap_live;
static void *heap_ptr;
static size_t heap_size;
static int host_trace(int stage)
{
    assert(trace_count < (int)ARRAY_SIZE(trace_stages)); trace_stages[trace_count++] = stage;
    if (stage == fail_stage && ++fail_seen == fail_occurrence) return helper_error;
    return 0;
}
static void *kzalloc(size_t size, int flags)
{
    assert(flags == GFP_KERNEL && size == sizeof(struct msm_mode_info) && !heap_live);
    allocation_calls++; heap_size = size;
    if (allocation_fail) return NULL;
    heap_ptr = calloc(1, size); assert(heap_ptr); heap_live = true;
    for (size_t i = 0; i < size; ++i) assert(((u8 *)heap_ptr)[i] == 0);
    return heap_ptr;
}
static void kfree(void *p)
{
    assert(p && heap_live && p == heap_ptr && free_calls == 0);
    free(p); heap_live = false; heap_ptr = NULL; free_calls++;
}
static int sde_connector_state_get_mode_info(struct drm_connector_state *state, struct msm_mode_info *info)
{
    assert(state && info); mode_calls++;
    int ret = host_trace(MODE_INFO); if (ret) return ret;
    if (mode_calls == mode_fail_at) return -EIO;
    struct sde_connector_state *s = to_sde_connector_state(state);
    if (s->mode_error) return s->mode_error;
    memcpy(info, &s->mode_info, sizeof(*info)); return 0;
}
static bool sde_crtc_is_crtc_roi_dirty(struct drm_crtc_state *state)
{ assert(state); return to_sde_crtc_state(state)->roi_dirty; }
static bool msm_property_is_dirty(struct msm_property_info *info, struct msm_property_state *state, int property)
{ assert(info && state && property == CONNECTOR_PROP_ROI_V1); return state->roi_dirty; }
static bool sde_crtc_state_in_clone_mode(struct drm_encoder *enc, struct drm_crtc_state *state)
{ assert(state); return enc && enc->clone; }
static u64 sde_connector_get_property(struct drm_connector_state *state, int property)
{ assert(state && property == CONNECTOR_PROP_AUTOREFRESH); return to_sde_connector_state(state)->autorefresh; }
static struct sde_kms *_sde_crtc_get_kms(struct drm_crtc *crtc)
{ assert(crtc); return to_sde_crtc(crtc)->kms; }
static bool sde_rm_topology_is_group(struct sde_rm *rm, struct drm_crtc_state *state, int group)
{ assert(rm && state && group == SDE_RM_TOPOLOGY_GROUP_3DMERGE_DSC); return rm->merge_dsc; }
"""

ROI_FAULT_HELPERS = r"""
static int _sde_crtc_set_crtc_roi(struct drm_crtc *crtc, struct drm_crtc_state *state)
{ assert(crtc && state && heap_live); return host_trace(CRTC_ROI); }
static int _sde_crtc_check_autorefresh(struct drm_crtc *crtc, struct drm_crtc_state *state)
{ assert(crtc && state && heap_live); return host_trace(AUTOREFRESH); }
static int _sde_crtc_set_lm_roi(struct drm_crtc *crtc, struct drm_crtc_state *state, int index)
{ assert(crtc && state && heap_live && index >= 0 && index < MAX_MIXERS_PER_CRTC); return host_trace(LM_ROI + index); }
static int _sde_crtc_check_rois_centered_and_symmetric(struct drm_crtc *crtc, struct drm_crtc_state *state)
{ assert(crtc && state && heap_live); return host_trace(SYMMETRY); }
static int _sde_crtc_check_planes_within_crtc_roi(struct drm_crtc *crtc, struct drm_crtc_state *state)
{ assert(crtc && state && heap_live); return host_trace(PLANES); }
"""

ROI_SETUP = r"""
static struct sde_crtc crtc;
static struct sde_crtc_state state;
static struct sde_connector connectors[8];
static struct sde_connector_state connector_states[8];
static struct drm_atomic_state atomic_state;
static struct drm_encoder encoder;
static struct drm_plane plane;
static struct drm_plane_state plane_state;
static struct sde_kms kms;
static struct sde_catalog catalog;
static void host_setup(int count, int mixers)
{
    assert(!heap_live); memset(&crtc, 0, sizeof(crtc)); memset(&state, 0, sizeof(state));
    memset(connectors, 0, sizeof(connectors)); memset(connector_states, 0, sizeof(connector_states));
    memset(&atomic_state, 0, sizeof(atomic_state)); memset(&encoder, 0, sizeof(encoder));
    memset(&kms, 0, sizeof(kms)); memset(&plane_state, 0, sizeof(plane_state));
    allocation_calls = free_calls = mode_calls = mode_fail_at = trace_count = 0;
    fail_stage = fail_seen = 0; fail_occurrence = 1; helper_error = -EIO;
    allocation_fail = false; heap_ptr = NULL; heap_size = 0;
    crtc.base.base.id = 1; crtc.name = "RAM-only-ROI"; crtc.num_mixers = mixers; crtc.kms = &kms;
    kms.catalog = &catalog; state.base.state = &atomic_state;
    state.base.adjusted_mode.hdisplay = 1800; state.base.adjusted_mode.vdisplay = 2880;
    state.num_connectors = count; atomic_state.num_connectors = count;
    state.user_roi_list.num_rects = 1; state.user_roi_list.roi[0] = (struct drm_clip_rect){600, 100, 1200, 200};
    state.roi_dirty = true;
    for (int i = 0; i < count; ++i) {
        connectors[i].base.state = &connector_states[i].base; connectors[i].encoder = &encoder;
        connector_states[i].base.connector = &connectors[i].base;
        connector_states[i].base.crtc = &crtc.base;
        connector_states[i].property_state.roi_dirty = true;
        connector_states[i].mode_info.roi_caps.enabled = true;
        connector_states[i].mode_info.roi_caps.num_roi = MSM_MAX_ROI;
        connector_states[i].rois = state.user_roi_list;
        state.connectors[i] = atomic_state.connectors[i] = &connectors[i].base;
        atomic_state.connector_states[i] = &connector_states[i].base;
    }
    state.lm_bounds[0] = (struct sde_rect){0, 0, 900, 2880};
    state.lm_bounds[1] = (struct sde_rect){900, 0, 900, 2880};
    for (int i = 2; i < MAX_MIXERS_PER_CRTC; ++i) state.lm_bounds[i] = state.lm_bounds[1];
    plane.base.id = 17; plane_state = (struct drm_plane_state){600, 100, 600, 100};
    state.base.plane_count = 1; state.base.planes[0] = &plane; state.base.plane_states[0] = &plane_state;
}
static void host_freed_once(void)
{ assert(allocation_calls == 1 && free_calls == 1 && !heap_live && heap_size == sizeof(struct msm_mode_info)); }
static void host_set_roi(struct drm_clip_rect roi)
{
    state.user_roi_list.roi[0] = roi;
    for (int i = 0; i < state.num_connectors; ++i) connector_states[i].rois = state.user_roi_list;
}
"""

ROI_LIFETIME_CASES = r"""
int main(int argc, char **argv)
{
    assert(argc == 2); const char *test = argv[1]; int stage, occurrence;
    if (sscanf(test, "helper-error-%d-%d", &stage, &occurrence) == 2) {
        host_setup(2, 4); fail_stage = stage; fail_occurrence = occurrence; helper_error = -EREMOTEIO;
        int expected[] = {MODE_INFO, CRTC_ROI, AUTOREFRESH, LM_ROI, LM_ROI + 1, LM_ROI + 2, LM_ROI + 3, SYMMETRY, PLANES};
        int offset = -1;
        for (size_t i = 0; i < ARRAY_SIZE(expected); ++i) if (expected[i] == stage) offset = i;
        assert(offset >= 0 && (occurrence == 1 || occurrence == 2));
        assert(_sde_crtc_check_rois(&crtc.base, &state.base) == (stage == MODE_INFO ? -EINVAL : helper_error));
        assert(trace_count == (occurrence - 1) * (int)ARRAY_SIZE(expected) + offset + 1);
        for (int i = 0; i < trace_count; ++i) assert(trace_stages[i] == expected[i % ARRAY_SIZE(expected)]);
        host_freed_once();
    } else if (!strcmp(test, "allocation-failure")) {
        host_setup(2, 4); allocation_fail = true;
        assert(_sde_crtc_check_rois(&crtc.base, &state.base) == -ENOMEM);
        assert(allocation_calls == 1 && !free_calls && !heap_live && !trace_count);
    } else if (!strcmp(test, "invalid-inputs")) {
        host_setup(2, 4);
        assert(_sde_crtc_check_rois(NULL, &state.base) == -EINVAL);
        assert(_sde_crtc_check_rois(&crtc.base, NULL) == -EINVAL);
        assert(!allocation_calls && !free_calls && !trace_count);
    } else if (!strcmp(test, "all-checks-all-connectors-success")) {
        host_setup(2, 4); assert(!_sde_crtc_check_rois(&crtc.base, &state.base)); host_freed_once();
        int expected[] = {MODE_INFO, CRTC_ROI, AUTOREFRESH, LM_ROI, LM_ROI + 1, LM_ROI + 2, LM_ROI + 3, SYMMETRY, PLANES};
        assert(trace_count == 2 * (int)ARRAY_SIZE(expected));
        for (int i = 0; i < trace_count; ++i) assert(trace_stages[i] == expected[i % ARRAY_SIZE(expected)]);
    } else if (!strcmp(test, "roi-count-error")) {
        for (int at = 0; at < 2; ++at) {
            host_setup(2, 4); connector_states[at].mode_info.roi_caps.num_roi = 0;
            assert(_sde_crtc_check_rois(&crtc.base, &state.base) == -E2BIG); host_freed_once();
            assert(trace_count == 9 * at + 1 && trace_stages[trace_count - 1] == MODE_INFO);
        }
    } else if (!strcmp(test, "no-connectors-success")) {
        host_setup(0, 4); assert(!_sde_crtc_check_rois(&crtc.base, &state.base)); host_freed_once(); assert(!trace_count);
    } else if (!strcmp(test, "disabled-and-missing-connector-skips")) {
        host_setup(4, 4); state.connectors[0] = NULL; connectors[1].base.state = NULL;
        connector_states[2].mode_info.roi_caps.enabled = false;
        assert(!_sde_crtc_check_rois(&crtc.base, &state.base)); host_freed_once();
        assert(trace_count == 10 && trace_stages[0] == MODE_INFO && trace_stages[1] == MODE_INFO);
    } else assert(!"unknown ROI lifetime fixture");
    puts("ok"); return 0;
}
"""

ROI_GEOMETRY_CASES = r"""
int main(int argc, char **argv)
{
    assert(argc == 2); const char *test = argv[1]; host_setup(1, 2); int expected = 0;
    if (!strcmp(test, "valid-centered-partial")) {
    } else if (!strcmp(test, "outer-mode-error")) {
        connector_states[0].mode_error = -EIO; expected = -EINVAL;
    } else if (!strcmp(test, "inner-mode-error")) {
        mode_fail_at = 2; expected = -EINVAL;
    } else if (!strcmp(test, "too-many-rois")) {
        state.user_roi_list.num_rects = 2; connector_states[0].mode_info.roi_caps.num_roi = 1; expected = -E2BIG;
    } else if (!strcmp(test, "dirty-mismatch")) {
        connector_states[0].property_state.roi_dirty = false; expected = -EINVAL;
    } else if (!strcmp(test, "clone-dirty-mismatch-allowed")) {
        connector_states[0].property_state.roi_dirty = false; encoder.clone = true;
    } else if (!strcmp(test, "connector-crtc-roi-mismatch")) {
        connector_states[0].rois.roi[0].x1++; expected = -EINVAL;
    } else if (!strcmp(test, "partial-autorefresh-refused")) {
        connector_states[0].autorefresh = 1; expected = -EINVAL;
    } else if (!strcmp(test, "missing-kms")) {
        crtc.kms = NULL; expected = -EINVAL;
    } else if (!strcmp(test, "missing-catalog")) {
        kms.catalog = NULL; expected = -EINVAL;
    } else if (!strcmp(test, "dest-scaler-partial-refused")) {
        state.num_ds_enabled = 1; expected = -EINVAL;
    } else if (!strcmp(test, "merge-dsc-partial-refused")) {
        kms.rm.merge_dsc = true; expected = -EINVAL;
    } else if (!strcmp(test, "too-many-mixers-refused")) {
        crtc.num_mixers = MAX_MIXERS_PER_CRTC + 1; expected = -EINVAL;
    } else if (!strcmp(test, "asymmetric-dual-roi-refused")) {
        host_set_roi((struct drm_clip_rect){500, 100, 1200, 200}); expected = -EINVAL;
    } else if (!strcmp(test, "plane-outside-roi-refused")) {
        plane_state.crtc_x = 0; expected = -E2BIG;
    } else if (!strcmp(test, "plane-state-error-propagates")) {
        state.base.plane_states[0] = ERR_PTR(-EACCES); expected = -EACCES;
    } else if (!strcmp(test, "fullscreen-clears-roi-and-allows-autorefresh")) {
        host_set_roi((struct drm_clip_rect){0, 0, 1800, 2880}); connector_states[0].autorefresh = 1;
    } else if (!strcmp(test, "no-roi-is-full-frame")) {
        state.user_roi_list.num_rects = 0; connector_states[0].rois = state.user_roi_list;
    } else if (!strcmp(test, "ppsplit-centered-success")) {
        crtc.num_mixers = 1; state.is_ppsplit = true; state.lm_bounds[0].w = 1800;
    } else if (!strcmp(test, "ppsplit-asymmetric-refused")) {
        crtc.num_mixers = 1; state.is_ppsplit = true; state.lm_bounds[0].w = 1800;
        host_set_roi((struct drm_clip_rect){500, 100, 1200, 200}); expected = -EINVAL;
    } else if (!strcmp(test, "ppsplit-left-only-success")) {
        crtc.num_mixers = 1; state.is_ppsplit = true; state.lm_bounds[0].w = 1800;
        host_set_roi((struct drm_clip_rect){100, 100, 200, 200}); plane_state.crtc_x = 100; plane_state.crtc_w = 100;
    } else if (!strcmp(test, "dual-left-only-success")) {
        host_set_roi((struct drm_clip_rect){100, 100, 200, 200}); plane_state.crtc_x = 100; plane_state.crtc_w = 100;
    } else if (!strcmp(test, "single-mixer-success")) {
        crtc.num_mixers = 1; state.lm_bounds[0].w = 1800;
    } else if (!strcmp(test, "unchanged-atomic-connectors-use-cached-list")) {
        atomic_state.num_connectors = 0;
    } else assert(!"unknown ROI geometry fixture");
    assert(_sde_crtc_check_rois(&crtc.base, &state.base) == expected); host_freed_once();
    if (!strcmp(test, "valid-centered-partial")) {
        assert(state.crtc_roi.x == 600 && state.crtc_roi.w == 600 && state.crtc_roi.y == 100 && state.crtc_roi.h == 100);
        assert(state.lm_roi[0].x == 600 && state.lm_roi[0].w == 300);
        assert(state.lm_roi[1].x == 900 && state.lm_roi[1].w == 300);
    }
    if (!strcmp(test, "fullscreen-clears-roi-and-allows-autorefresh") || !strcmp(test, "no-roi-is-full-frame")) {
        assert(sde_kms_rect_is_null(&state.crtc_roi));
        assert(sde_kms_rect_is_equal(&state.lm_roi[0], &state.lm_bounds[0]));
        assert(sde_kms_rect_is_equal(&state.lm_roi[1], &state.lm_bounds[1]));
    }
    puts("ok"); return 0;
}
"""
