#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-only
"""Production-C diagnostics retain actual commit/poll failures and a hard budget."""
import os
from pathlib import Path
import shlex
import subprocess
import tempfile
import unittest

KERNEL = Path(__file__).resolve().parents[3]
DISPLAY = KERNEL.parent / "android_kernel_xiaomi_sm8450-modules-6.6/qcom/opensource/display-drivers/msm"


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
#include <stdint.h>
#include <stdio.h>
#include <string.h>
#include <pthread.h>
#include <stdatomic.h>
typedef struct { _Atomic int value; } atomic_t;
#define ATOMIC_INIT(n) { .value = (n) }
static int atomic_read(atomic_t *p) { return atomic_load(&p->value); }
atomic_t msm_firstcommit_diag_armed = ATOMIC_INIT(1);
static bool atomic_add_unless(atomic_t *p, int add, int unless)
{
    int old = atomic_load(&p->value);
    while (old != unless) {
        if (atomic_compare_exchange_weak(&p->value, &old, old + add)) return true;
    }
    return false;
}
static int logs, reads;
static void diag_log(const char *format, ...) { (void)format; logs++; }
#define pr_info diag_log
#define DRM_ERROR(...) ((void)0)
#define SDE_EVT32(...) ((void)0)
#define SDE_EVTLOG_FUNC_ENTRY 0
#define SDE_EVTLOG_FUNC_EXIT 0
enum sde_reg_dma_queue { DMA_CTL_QUEUE0, DMA_CTL_QUEUE_MAX };
enum sde_reg_dma_last_cmd_mode { REG_DMA_NOWAIT, REG_DMA_WAIT4_COMP };
#define CTL_MAX 1
#define WRITE_IMMEDIATE 0
#define REG_DMA_WRITE 0
#define REG_DMA_TYPE_DB 0
#define REG_DMA_FEATURES_MAX 0
typedef uint32_t u32;
struct device { int unused; };
struct sg_entry { uint64_t dma; uint32_t len; };
struct sg_table { unsigned nents, orig_nents; struct sg_entry *sgl; };
struct drm_gem_object { int unused; };
struct msm_gem_object { struct drm_gem_object base; unsigned flags; struct sg_table *sgt; };
#define to_msm_bo(p) ((struct msm_gem_object *)(p))
#define sg_dma_address(p) ((p)->dma)
#define sg_dma_len(p) ((p)->len)
struct msm_gem_address_space { bool domain_attached; };
struct sde_reg_dma_buffer { struct drm_gem_object *buf; uint64_t iova; struct msm_gem_address_space *aspace; unsigned index; };
struct sde_hw_blk_reg_map { unsigned char *base_off; unsigned blk_off; };
struct sde_hw_ctl { unsigned idx; };
struct sde_reg_dma_setup_ops_cfg { struct sde_reg_dma_buffer *dma_buf; };
struct sde_reg_dma_kickoff_cfg { struct sde_hw_ctl *ctl; unsigned queue_select, trigger_mode, last_command, op, dma_type, feature;
    struct sde_reg_dma_buffer *dma_buf; };
struct reg_caps { unsigned version; };
struct regdma { struct reg_caps *caps; };
static struct regdma regdma;
static struct regdma *reg_dma = &regdma;
static struct sde_reg_dma_buffer *last_cmd_buf_db[CTL_MAX];
static uint32_t ctl_trigger_done_mask[1][1] = {{0x10000}};
static unsigned reg_dma_intr_status_offset, reg_dma_intr_4_status_offset;
static unsigned char regs[32];
#define SET_UP_REG_DMA_REG(hw, dma, kind) do { (hw).base_off = regs; (hw).blk_off = 0; } while (0)
static int kickoff_ret, poll_ret, resets, writes, kickoffs, polls;
static int reset_reg_dma_buffer_v1(struct sde_reg_dma_buffer *b) { resets++; b->index = 0; return 0; }
static int validate_last_cmd(struct sde_reg_dma_setup_ops_cfg *c) { assert(c->dma_buf); return 0; }
static int write_last_cmd(struct sde_reg_dma_setup_ops_cfg *c) { writes++; c->dma_buf->index = 8; return 0; }
static int kick_off_v1(struct sde_reg_dma_kickoff_cfg *c) { kickoffs++; assert(c->last_command == 1); return kickoff_ret; }
static int poll_stub(u32 *v) { polls++; *v = poll_ret ? 0 : 0x10000; return poll_ret; }
#define readl_poll_timeout(addr, val, condition, delay, timeout) poll_stub(&(val))
static u32 readl(void *addr) { (void)addr; reads++; return 0; }
static struct device *msm_gem_get_aspace_device(struct msm_gem_address_space *a) { (void)a; return NULL; }
static bool dev_is_dma_coherent(struct device *d) { (void)d; return true; }
struct drm_device { void *dev_private; };
struct drm_atomic_state { struct drm_device *dev; };
struct msm_kms;
struct msm_kms_funcs { void (*prepare_commit)(struct msm_kms *, struct drm_atomic_state *);
    void (*complete_commit)(struct msm_kms *, struct drm_atomic_state *); };
struct msm_kms { struct msm_kms_funcs *funcs; };
struct msm_drm_private { struct msm_kms *kms; };
struct msm_commit { struct drm_atomic_state *state; unsigned crtc_mask, plane_mask; bool nonblock; };
static char events[128];
static int nevents, fence_ret, state_puts, destroyed;
static void event(char c) { events[nevents++] = c; events[nevents] = 0; }
static int drm_atomic_helper_wait_for_fences(struct drm_device *d, struct drm_atomic_state *s, bool b)
{ (void)d; (void)s; assert(!b); event('F'); return fence_ret; }
static void prepare(struct msm_kms *k, struct drm_atomic_state *s) { (void)k; (void)s; event('P'); }
static void disables(struct drm_device *d, struct drm_atomic_state *s) { (void)d; (void)s; event('D'); }
static void planes(struct drm_device *d, struct drm_atomic_state *s, unsigned flag) { (void)d; (void)s; assert(flag == 1); event('L'); }
static void enables(struct drm_device *d, struct drm_atomic_state *s) { (void)d; (void)s; event('E'); }
static void waits(struct drm_device *d, struct drm_atomic_state *s) { (void)d; (void)s; event('W'); }
static void cleanup(struct drm_device *d, struct drm_atomic_state *s) { (void)d; (void)s; event('C'); }
static void complete(struct msm_kms *k, struct drm_atomic_state *s) { (void)k; (void)s; event('K'); }
#define msm_atomic_helper_commit_modeset_disables disables
#define drm_atomic_helper_commit_planes planes
#define msm_atomic_helper_commit_modeset_enables enables
#define msm_atomic_wait_for_commit_done waits
#define drm_atomic_helper_cleanup_planes cleanup
#define DRM_PLANE_COMMIT_ACTIVE_ONLY 1
static void drm_atomic_state_put(struct drm_atomic_state *s) { (void)s; event('R'); state_puts++; }
static void commit_destroy(struct msm_commit *c) { (void)c; event('X'); destroyed++; }
"""

CASES = r"""
static atomic_t shared_budget = ATOMIC_INIT(0);
static _Atomic int taken;
static void *take_budget(void *arg)
{
    (void)arg;
    for (int i = 0; i < 1000; ++i) if (msm_firstcommit_diag_take(&shared_budget)) atomic_fetch_add(&taken, 1);
    return NULL;
}
int main(int argc, char **argv)
{
    assert(argc == 2);
    if (!strcmp(argv[1], "unarmed_fbcon_never_consumes_budget")) {
        atomic_store(&msm_firstcommit_diag_armed.value, 0);
        for (int i = 0; i < 100000; ++i) assert(!msm_firstcommit_diag_take(&shared_budget));
        assert(atomic_load(&shared_budget.value) == 0);
        atomic_store(&msm_firstcommit_diag_armed.value, 1);
        for (int i = 0; i < 10; ++i) assert(msm_firstcommit_diag_take(&shared_budget) == (i < 4));
        return 0;
    }
    if (!strcmp(argv[1], "parallel_budget_four_total")) {
        pthread_t threads[16];
        for (int i = 0; i < 16; ++i) assert(!pthread_create(&threads[i], NULL, take_budget, NULL));
        for (int i = 0; i < 16; ++i) assert(!pthread_join(threads[i], NULL));
        assert(atomic_load(&taken) == 4 && atomic_load(&shared_budget.value) == 4);
        return 0;
    }
    if (!strcmp(argv[1], "sequential_budget_never_wraps")) {
        for (int i = 0; i < 100000; ++i) assert(msm_firstcommit_diag_take(&shared_budget) == (i < 4));
        assert(atomic_load(&shared_budget.value) == 4);
        return 0;
    }
    if (!strncmp(argv[1], "worker_", 7)) {
        struct msm_kms_funcs funcs = {.prepare_commit = prepare, .complete_commit = complete};
        struct msm_kms kms = {.funcs = &funcs};
        struct msm_drm_private priv = {.kms = &kms};
        struct drm_device dev = {.dev_private = &priv};
        struct drm_atomic_state state = {.dev = &dev};
        struct msm_commit commit = {.state = &state, .crtc_mask = 1, .plane_mask = 3, .nonblock = true};
        fence_ret = !strcmp(argv[1], "worker_actual_error_not_converted") ? -ETIMEDOUT : 0;
        for (int i = 0; i < 10; ++i) {
            nevents = 0; complete_commit(&commit);
            assert(!strcmp(events, "FPDLEWCKRX"));
        }
        assert(state_puts == 10 && destroyed == 10 && logs == 4 * 8);
        return 0;
    }
    struct reg_caps caps = {.version = 0x20000}; regdma.caps = &caps;
    struct sg_entry sg = {.dma = 0x20000, .len = 4096};
    struct sg_table table = {.nents = 1, .orig_nents = 1, .sgl = &sg};
    struct msm_gem_object bo = {.flags = 0x100, .sgt = &table};
    struct msm_gem_address_space aspace = {.domain_attached = true};
    struct sde_reg_dma_buffer buf = {.buf = &bo.base, .aspace = &aspace, .iova = 0x20100};
    struct sde_hw_ctl ctl = {.idx = 0}; last_cmd_buf_db[0] = &buf;
    if (!strcmp(argv[1], "invalid_buffer_never_kickoff")) {
        buf.iova = 0;
        assert(last_cmd_v1(&ctl, 0, REG_DMA_WAIT4_COMP) == -EINVAL);
        assert(!kickoffs && !polls && !reads);
    } else if (!strcmp(argv[1], "kickoff_error_returned_without_poll")) {
        kickoff_ret = -ENOMEM;
        assert(last_cmd_v1(&ctl, 0, REG_DMA_WAIT4_COMP) == -ENOMEM);
        assert(kickoffs == 1 && !polls && !reads);
    } else if (!strcmp(argv[1], "poll_timeout_retained_and_extra_reads_bounded")) {
        poll_ret = -ETIMEDOUT;
        for (int i = 0; i < 10; ++i) assert(last_cmd_v1(&ctl, 0, REG_DMA_WAIT4_COMP) == -ETIMEDOUT);
        assert(kickoffs == 10 && polls == 10 && writes == 10 && reads == 4);
    } else if (!strcmp(argv[1], "nowait_does_not_add_poll_or_register_read")) {
        for (int i = 0; i < 10; ++i) assert(!last_cmd_v1(&ctl, 0, REG_DMA_NOWAIT));
        assert(kickoffs == 10 && !polls && !reads);
    } else assert(false);
    assert(buf.iova == (!strcmp(argv[1], "invalid_buffer_never_kickoff") ? 0 : 0x20100));
    assert(bo.flags == 0x100 && aspace.domain_attached && table.nents == 1 && table.orig_nents == 1);
    return 0;
}
"""


class FirstCommitDiagTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory(prefix="liuqin-firstcommit-c-", dir="/tmp/opencode")
        cls.addClassCleanup(cls.tmp.cleanup)
        header = (DISPLAY / "msm_firstcommit_diag.h").read_text().replace("#include <linux/atomic.h>", "")
        # The file has a forward declaration; take the actual definition.
        text = (DISPLAY / "sde/sde_hw_reg_dma_v1.c").read_text()
        body = function_source(text[text.index("static int last_cmd_v1(", text.index("static int write_last_cmd(struct sde_reg_dma_setup_ops_cfg *cfg)\n{")):],
                               "static int last_cmd_v1(")
        body += function_source((DISPLAY / "msm_atomic.c").read_text(), "static void complete_commit(")
        source = Path(cls.tmp.name) / "diagnostics.c"
        source.write_text(SHIM + header + body + CASES)
        cls.binary = Path(cls.tmp.name) / "diag-tests"
        result = subprocess.run(shlex.split(os.environ.get("HOSTCC", "cc")) + [
            "-std=gnu11", "-g", "-O1", "-Wall", "-Wextra", "-fsanitize=address,undefined", "-pthread",
            "-fno-omit-frame-pointer", str(source), "-o", str(cls.binary)], capture_output=True, text=True, timeout=30)
        if result.returncode:
            raise RuntimeError(result.stderr)

    def check(self, name):
        result = subprocess.run([str(self.binary), name], capture_output=True, text=True, timeout=10)
        self.assertEqual(result.returncode, 0, result.stderr)

    def test_budget_armed_by_actual_imported_frame_not_property_write(self):
        text = function_source((DISPLAY / "msm_atomic.c").read_text(), "int msm_atomic_commit(")
        self.assertIn("fb && fb->obj[0] && fb->obj[0]->import_attach", text)
        self.assertIn("atomic_set(&msm_firstcommit_diag_armed, 1)", text)
        header = (DISPLAY / "msm_firstcommit_diag.h").read_text()
        self.assertIn("atomic_read(&msm_firstcommit_diag_armed)", header)
        self.assertNotIn("module_param", header)


def case_test(name):
    def test(self):
        self.check(name)
    return test


for _case in ("parallel_budget_four_total", "sequential_budget_never_wraps", "unarmed_fbcon_never_consumes_budget", "worker_order_same",
              "worker_actual_error_not_converted", "invalid_buffer_never_kickoff",
              "kickoff_error_returned_without_poll", "poll_timeout_retained_and_extra_reads_bounded",
              "nowait_does_not_add_poll_or_register_read"):
    setattr(FirstCommitDiagTests, "test_" + _case, case_test(_case))


if __name__ == "__main__":
    unittest.main()
