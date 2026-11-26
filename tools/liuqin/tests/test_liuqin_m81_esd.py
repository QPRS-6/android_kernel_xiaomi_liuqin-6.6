#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-only
"""Production dual-DDIC ESD lifecycle and exact stock refresh/pen commands."""
import hashlib
import json
import unittest

from qseecom_test_support import NativeTest, production_function
from liuqin_m81_esd_test_support import DISPLAY, KERNEL, SHIM, CASES


class M81EsdNativeTests(NativeTest, unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        mi = (DISPLAY / 'dsi/dsi_panel_mi.c').read_text()
        panel = (DISPLAY / 'dsi/dsi_panel.c').read_text()
        conn = (DISPLAY / 'sde/sde_connector.c').read_text()
        header = (DISPLAY / 'dsi/dsi_defs.h').read_text()
        start = header.index('enum dsi_cmd_set_type {')
        enums = header[start:header.index('};', start) + 2] + '\n'
        source = ''.join(production_function(mi, n) for n in (
            'static int dsi_panel_mi_parse_esd_gpio(', 'static int dsi_panel_mi_parse_esd(',
            'static int dsi_panel_mi_esd_ctrl_one(', 'int dsi_panel_mi_esd_irq_ctrl(',
            'void dsi_panel_mi_esd_irq_release(', 'int dsi_panel_mi_match_fps_pen('))
        source += production_function(panel, 'int dsi_panel_post_enable(')
        source += production_function(conn, 'static irqreturn_t sde_connector_esd_err_irq(')
        source += production_function(conn, 'static int sde_connector_register_esd_irq(')
        cls.compile(SHIM + enums + source + CASES, 'liuqin-m81-esd-', extra_flags=('-fno-pie', '-no-pie'))


NAMES = (
    'dual-legacy-flags-not-gpio-polarity', 'second-exact-m81-id', 'no-gpio-generic-optional',
    'generic-single-line-preserved', 'm81-main-required', 'm81-second-required',
    'duplicate-irq-rejected', 'unregistered-cannot-be-enabled', 'duplicate-registration-not-overwritten',
    'wake-off-failure-not-fake-state', 'power-down-cannot-arm', 'recovery-pending-cannot-arm',
    'many-cycle-balanced-dual-irqs', 'second-line-real-fault-recovery',
    'late-raw-low-does-not-swallow-real-irq', 'pending-duplicate-no-second-event',
    'uninitialized-no-dead-notification', 'lp2-error-notifies-without-kickoff',
    'doze-ignore-is-explicit-product-property', 'pen-unsupported-mode-error',
    'pen-missing-real-command-error', 'pen-write-error-not-ready', 'pen-unrelated-panel-no-command',
    'post-enable-real-pen-order', 'post-enable-tx-failure-stops', 'post-enable-missing-pen-does-not-read-batch',
) + tuple(f'{prefix}-{i}' for prefix in ('bad-phandle-count', 'provider-defer', 'gpio-request-error',
    'irq-map-error', 'registration-error', 'wake-on-error') for i in range(2))
NAMES += tuple(f'{prefix}-{i}' for prefix in ('bad-irq-flags', 'pen-fps') for i in range(7))
NAMES += tuple(f'valid-irq-flags-{i}' for i in range(10))
for _case in NAMES:
    setattr(M81EsdNativeTests, 'test_' + _case.replace('-', '_'), lambda self, case=_case: self.check(case))


class M81EsdSourceGuards(unittest.TestCase):
    def test_stock_dual_line_and_fps_reference_identity(self):
        r = KERNEL / 'dist/host-v43-flicker-review-20261124-01'
        module = KERNEL / 'dist/host-radio-qca6490-review-20261123-01/stock-backlight-reference/msm_drm.ko'
        self.assertEqual(hashlib.sha256(module.read_bytes()).hexdigest(),
                         'd2ba07fc8231c546f4d75e846e5f14b898c784e5b9447db6e32efa56d512c13e')
        esd = (r / 'stock-m81-esd-pass01.asm').read_text()
        self.assertIn('mi_sde_connector_register_esd_irq', esd)
        self.assertIn('#0x994', esd)
        self.assertIn('mi_dsi_panel_esd_irq_ctrl_locked', esd)
        table = json.loads((r / 'stock-m81-command-table-pass01.json').read_text())
        props = {e['index']: e['property'] for e in table['tables']['cmd_set_prop_map']['entries']}
        self.assertEqual(props[69], 'qcom,mdss-dsi-dispparam-pen-144hz-command')
        self.assertEqual(props[77], 'qcom,mdss-dsi-dispparam-pen-48hz-command')

    def test_no_automatic_arming_before_first_frame_handoff(self):
        display = production_function((DISPLAY / 'dsi/dsi_display.c').read_text(), 'int dsi_display_post_enable(')
        self.assertNotIn('dsi_panel_mi_esd_irq_ctrl(display->panel, true)', display)
        bridge = production_function((DISPLAY / 'dsi/dsi_drm.c').read_text(), 'static void dsi_bridge_enable(')
        self.assertLess(bridge.index('sde_connector_helper_bridge_enable('), bridge.index('dsi_panel_mi_esd_irq_ctrl('))
        self.assertIn('return;', bridge[bridge.index('if (rc)'):bridge.index('display->enabled = true')])
        handoff = production_function((DISPLAY / 'sde/sde_connector.c').read_text(), 'int sde_connector_helper_bridge_enable(')
        self.assertIn('rc = sde_encoder_wait_for_event(', handoff)
        self.assertIn('rc = backlight_update_status(', handoff)
        self.assertGreaterEqual(handoff.count('return rc;'), 2)

    def test_connector_drains_thread_before_callback_storage_release(self):
        destroy = production_function((DISPLAY / 'sde/sde_connector.c').read_text(), 'void sde_connector_destroy(')
        self.assertLess(destroy.index('dsi_panel_mi_esd_irq_release('), destroy.index('kfree(c_conn)'))
        release = production_function((DISPLAY / 'dsi/dsi_panel_mi.c').read_text(), 'void dsi_panel_mi_esd_irq_release(')
        self.assertLess(release.index('mutex_unlock('), release.index('devm_free_irq('))
        self.assertNotIn('synchronize_irq', production_function((DISPLAY / 'dsi/dsi_panel_mi.c').read_text(), 'static int dsi_panel_mi_esd_ctrl_one('))

    def test_pen_update_after_real_phys_kickoff_and_handlers(self):
        kickoff = production_function((DISPLAY / 'sde/sde_encoder.c').read_text(), 'void sde_encoder_kickoff(')
        self.assertLess(kickoff.index('_sde_encoder_m81_prepare_fps_pen('), kickoff.index('_sde_encoder_kickoff_phys('))
        self.assertLess(kickoff.index('_sde_encoder_kickoff_phys('), kickoff.index('_sde_encoder_m81_finish_fps_pen('))
        self.assertLess(kickoff.index('phys->ops.handle_post_kickoff(phys)'), kickoff.index('_sde_encoder_m81_finish_fps_pen('))
        pre = production_function((DISPLAY / 'sde/sde_encoder.c').read_text(), 'static int _sde_encoder_m81_prepare_fps_pen(')
        self.assertIn('DSI_CMD_SET_MI_PEN_CLEAR', pre)
        self.assertNotIn('match_fps_pen(', pre)
        original = (KERNEL / 'dist/host-v43-flicker-review-20261124-01/stock-m81-refresh-kickoff-range-pass01.asm').read_text()
        self.assertLess(original.index('0000000000078ff4:'), original.index('0000000000079018:'))
        self.assertLess(original.index('0000000000079018:'), original.index('00000000000790e8:'))

    def test_pen_commands_append_only_private_enum_ids(self):
        header = (DISPLAY / 'dsi/dsi_defs.h').read_text()
        old = (KERNEL / 'dist/host-v44-display-esd-review-20261124-01/source-before/msm/dsi/dsi_defs.h').read_text()
        added = ''.join(f'\tDSI_CMD_SET_MI_PEN_{fps},\n' for fps in (144, 120, 90, 60, 50, 48, 30))
        added += '\tDSI_CMD_SET_MI_PEN_CLEAR,\n'
        self.assertEqual(header.replace(added, '', 1), old)
        panel = (DISPLAY / 'dsi/dsi_panel.c').read_text()
        for fps in (144, 120, 90, 60, 50, 48, 30):
            self.assertIn(f'"qcom,mdss-dsi-dispparam-pen-{fps}hz-command"', panel)
            self.assertIn(f'"qcom,mdss-dsi-dispparam-pen-{fps}hz-command-state"', panel)


HANDOFF_SHIM = r'''
#include <assert.h>
#include <errno.h>
#include <stdbool.h>
#include <stdint.h>
#include <stdio.h>
#include <string.h>
typedef uint32_t u32;
typedef uint32_t uint;
typedef struct {int flags;} atomic_t;
#define DSI_MODE_FLAG_SEAMLESS 1
#define DSI_MODE_FLAG_VRR 16
#define DSI_MODE_FLAG_DYN_CLK 32
#define BL_UPDATE_DELAY_UNTIL_FIRST_FRAME 1
#define FB_BLANK_UNBLANK 0
#define BL_CORE_FBBLANK 2
#define MSM_ENC_TX_COMPLETE 1
#define MSM_ENC_VBLANK 2
#define DSI_CMD_SET_MI_PEN_CLEAR 50
#define DRM_MODE_CONNECTOR_DSI 16
#define MSM_DISPLAY_VIDEO_MODE 1
#define lockdep_assert_held(p) assert(p)
struct mutex {bool locked;};
static void mutex_lock(struct mutex *p) {assert(!p->locked);p->locked=true;}
static void mutex_unlock(struct mutex *p) {assert(p->locked);p->locked=false;}
static int atomic_read(atomic_t *p) {return p->flags;}
static void log_error(const char *fmt,...) {(void)fmt;}
#define SDE_ERROR log_error
#define DSI_ERR log_error
#define DSI_DEBUG log_error
#define SDE_ERROR_ENC(e,...) log_error(__VA_ARGS__)
#define SDE_DEBUG_ENC(e,...) ((void)0)
#define SDE_ATRACE_BEGIN(...) ((void)0)
#define SDE_ATRACE_END(...) ((void)0)
#define SDE_EVT32(...) ((void)0)
#define DRMID(...) 1
#define DELAY_KICKOFF_POLL_TIMEOUT_US 1000
struct dsi_panel_cmd_set {unsigned count;};
struct dsi_display_mode_priv_info {struct dsi_panel_cmd_set cmd_sets[128];};
struct dsi_display_mode {u32 dsi_mode_flags;struct {u32 refresh_rate;}timing;struct dsi_display_mode_priv_info *priv_info;};
struct dsi_panel {struct {int bl_update;} bl_config;struct mutex panel_lock;bool panel_initialized,m81;atomic_t esd_recovery_pending;struct {u32 pen_fps;bool esd_teardown;}mi;struct dsi_display_mode *cur_mode;};
struct backlight_device {struct {int power,state;}props;};
struct drm_encoder;
struct drm_bridge {struct drm_encoder *encoder;};
struct sde_kms {bool trusted;};
struct drm_connector {void *data;};
struct dsi_display {struct dsi_panel *panel;struct drm_connector *drm_conn;bool poms_pending,enabled;};
struct dsi_bridge {struct drm_bridge base;struct dsi_display_mode dsi_mode;struct dsi_display *display;unsigned id;};
struct drm_encoder {struct drm_bridge *bridge;};
struct sde_connector {struct dsi_display *display;struct drm_encoder *encoder;struct backlight_device *bl_device;bool allow_bl_update;};
struct sde_encoder_phys {struct {void (*handle_post_kickoff)(struct sde_encoder_phys *);}ops;struct drm_connector *connector;};
struct sde_encoder_virt {struct drm_encoder base;struct {int intf_type;}disp_info;
 bool delay_kickoff,autorefresh_solver_disable;unsigned num_phys_encs;struct sde_encoder_phys *phys_encs[2],*cur_master;};
#define container_of(p,t,m) ((t *)((char *)(p)-__builtin_offsetof(t,m)))
#define to_dsi_bridge(p) container_of(p,struct dsi_bridge,base)
#define to_sde_encoder_virt(p) container_of(p,struct sde_encoder_virt,base)
static struct sde_connector connector;
static struct sde_kms kms;
static bool missing_kms,wrong_mode;
static int wait_error,backlight_error,post_error,arm_error,pen_error,clear_error,active_error;
static unsigned active_calls,fail_active_at,kickoffs,post_kickoffs,reported_errors;
static bool transition_lock_expected;
static struct dsi_panel *current_panel;
static unsigned waits,backlights,arms,posts,pen_calls,status_calls;
static char order[32];static unsigned order_length;
static void event(char c) {order[order_length++]=c;order[order_length]=0;}
static struct sde_kms *_sde_connector_get_kms(struct drm_connector *p) {assert(p);return missing_kms?NULL:&kms;}
static struct sde_connector *to_sde_connector(struct drm_connector *p) {assert(p);return &connector;}
static int sde_encoder_wait_for_event(struct drm_encoder *p,int e) {assert(p&&(e==MSM_ENC_TX_COMPLETE||e==MSM_ENC_VBLANK));waits++;event(e==MSM_ENC_TX_COMPLETE?'F':'V');return wait_error;}
static int _sde_encoder_vid_wait_for_active(struct sde_encoder_virt *p) {assert(p&&current_panel->panel_lock.locked);event('A');active_calls++;return fail_active_at==active_calls?active_error:0;}
static int dsi_panel_tx_cmd_set(struct dsi_panel *p,int type) {assert(p->panel_lock.locked&&type==DSI_CMD_SET_MI_PEN_CLEAR);event('C');return clear_error;}
static bool sde_in_trusted_vm(struct sde_kms *p) {return p->trusted;}
static int backlight_update_status(struct backlight_device *p) {assert(p);backlights++;event('B');return backlight_error;}
static int dsi_display_post_enable(struct dsi_display *p) {assert(p);posts++;event('P');return post_error;}
static void sde_connector_schedule_status_work(struct drm_connector *p,bool enabled) {assert(p&&enabled);status_calls++;}
static void dsi_panel_acquire_panel_lock(struct dsi_panel *p) {mutex_lock(&p->panel_lock);}
static void dsi_panel_release_panel_lock(struct dsi_panel *p) {mutex_unlock(&p->panel_lock);}
static int dsi_panel_mi_esd_irq_ctrl(struct dsi_panel *p,bool on) {assert(p->panel_lock.locked&&on);arms++;event('E');return arm_error;}
static bool sde_encoder_check_curr_mode(struct drm_encoder *p,int mode) {assert(p&&mode==MSM_DISPLAY_VIDEO_MODE);return !wrong_mode;}
static struct drm_bridge *drm_bridge_chain_get_first_bridge(struct drm_encoder *p) {return p->bridge;}
static bool liuqin_backlight_supported(struct dsi_panel *p) {return p->m81;}
static int dsi_panel_mi_match_fps_pen(struct dsi_panel *p,struct dsi_display_mode *m) {assert(p->panel_lock.locked&&m);pen_calls++;event('T');return pen_error;}
static void _sde_encoder_mi_fps_gamma(struct sde_encoder_virt *p) {(void)p;}
static void _sde_encoder_kickoff_phys(struct sde_encoder_virt *p,bool changed) {assert(p&&changed&&current_panel->panel_lock.locked==transition_lock_expected);kickoffs++;event('K');}
static void phys_post(struct sde_encoder_phys *p) {assert(p&&current_panel->panel_lock.locked==transition_lock_expected);post_kickoffs++;event('H');}
static bool _sde_encoder_is_autorefresh_enabled(struct sde_encoder_virt *p) {(void)p;return false;}
static void _sde_encoder_update_rsc_client(struct drm_encoder *p,bool on) {(void)p;(void)on;}
static void usleep_range(unsigned lo,unsigned hi) {(void)lo;(void)hi;}
static void sde_connector_report_panel_cmd_error(struct drm_connector *p,int rc) {assert(p&&rc<0&&!current_panel->panel_lock.locked);reported_errors++;event('R');}
static void run_pen(struct sde_encoder_virt *p) {
 struct dsi_bridge *locked=NULL;int rc=_sde_encoder_m81_prepare_fps_pen(p,&locked);
 if(!rc)rc=_sde_encoder_m81_finish_fps_pen(locked);
 if(rc)assert(!current_panel->panel_lock.locked);
}
'''

HANDOFF_CASES = r'''
int main(int argc,char **argv)
{
 assert(argc==2);const char *test=argv[1];struct dsi_panel panel={.bl_config.bl_update=BL_UPDATE_DELAY_UNTIL_FIRST_FRAME,.panel_initialized=true,.m81=true};
 struct drm_connector drm={0};struct backlight_device bd={.props={4,BL_CORE_FBBLANK}};
 struct dsi_display display={.panel=&panel,.drm_conn=&drm};struct sde_encoder_virt enc={.disp_info.intf_type=DRM_MODE_CONNECTOR_DSI};
 struct dsi_bridge bridge={.base.encoder=&enc.base,.display=&display};enc.base.bridge=&bridge.base;
 struct dsi_display_mode_priv_info priv={0};priv.cmd_sets[DSI_CMD_SET_MI_PEN_CLEAR].count=3;struct dsi_display_mode mode={.priv_info=&priv};panel.cur_mode=&mode;
 current_panel=&panel;
 struct sde_encoder_phys phys={.ops.handle_post_kickoff=phys_post,.connector=&drm};enc.num_phys_encs=1;enc.phys_encs[0]=&phys;enc.cur_master=&phys;
 bridge.dsi_mode.timing.refresh_rate=144;
 connector=(struct sde_connector){.display=&display,.encoder=&enc.base,.bl_device=&bd};
 if(!strcmp(test,"bridge-success-frame-backlight-before-esd")){dsi_bridge_enable(&bridge.base);assert(display.enabled&&connector.allow_bl_update&&!strcmp(order,"PFBE"));}
 else if(!strcmp(test,"bridge-post-failure-not-enabled")){post_error=-EIO;dsi_bridge_enable(&bridge.base);assert(!display.enabled&&!arms&&!backlights&&!waits);}
 else if(!strcmp(test,"bridge-frame-timeout-no-bl-no-irq")){wait_error=-ETIMEDOUT;dsi_bridge_enable(&bridge.base);assert(!display.enabled&&!arms&&!backlights&&waits==1);}
 else if(!strcmp(test,"bridge-bl-failure-not-ready")){backlight_error=-EIO;dsi_bridge_enable(&bridge.base);assert(!display.enabled&&!connector.allow_bl_update&&!arms&&backlights==1);}
 else if(!strcmp(test,"bridge-vrr-does-not-rearm-esd")){bridge.dsi_mode.dsi_mode_flags=DSI_MODE_FLAG_VRR;dsi_bridge_enable(&bridge.base);assert(!posts&&!arms&&!waits&&!backlights);}
 else if(!strcmp(test,"handoff-missing-kms-error")){missing_kms=true;assert(sde_connector_helper_bridge_enable(&drm)==-EINVAL&&!waits);}
 else if(!strcmp(test,"handoff-trusted-no-physical-bl-write")){kms.trusted=true;assert(!sde_connector_helper_bridge_enable(&drm)&&waits==1&&!backlights);}
  else if(!strcmp(test,"pen-vrr-valid-callback")){bridge.dsi_mode.dsi_mode_flags=DSI_MODE_FLAG_VRR;run_pen(&enc);assert(pen_calls==1&&!panel.panel_lock.locked);}
  else if(!strcmp(test,"pen-vrr-pending-no-command")){bridge.dsi_mode.dsi_mode_flags=DSI_MODE_FLAG_VRR;panel.esd_recovery_pending.flags=1;run_pen(&enc);assert(!pen_calls&&!panel.panel_lock.locked);}
  else if(!strcmp(test,"pen-vrr-missing-bridge-no-command")){enc.base.bridge=NULL;run_pen(&enc);assert(!pen_calls);}
  else if(!strcmp(test,"pen-vrr-other-panel-no-command")){bridge.dsi_mode.dsi_mode_flags=DSI_MODE_FLAG_VRR;panel.m81=false;run_pen(&enc);assert(!pen_calls);}
  else if(!strcmp(test,"pen-non-vrr-no-command")){run_pen(&enc);assert(!pen_calls);}
  else if(!strcmp(test,"pen-command-failure-unlocks")){bridge.dsi_mode.dsi_mode_flags=DSI_MODE_FLAG_VRR;pen_error=-EIO;run_pen(&enc);assert(pen_calls==1&&!panel.panel_lock.locked);}
  else if(!strcmp(test,"pen-leaving-60-clear-vblank-active-before-new")){bridge.dsi_mode.dsi_mode_flags=DSI_MODE_FLAG_VRR;panel.mi.pen_fps=60;run_pen(&enc);assert(pen_calls==1&&!strcmp(order,"ACVAT"));}
  else if(!strcmp(test,"pen-clear-failed-no-new-command")){bridge.dsi_mode.dsi_mode_flags=DSI_MODE_FLAG_VRR;panel.mi.pen_fps=60;clear_error=-EIO;run_pen(&enc);assert(!pen_calls&&!waits&&!panel.panel_lock.locked);}
  else if(!strcmp(test,"pen-clear-vblank-timeout-no-new-command")){bridge.dsi_mode.dsi_mode_flags=DSI_MODE_FLAG_VRR;panel.mi.pen_fps=60;wait_error=-ETIMEDOUT;run_pen(&enc);assert(!pen_calls&&waits==1&&!strcmp(order,"ACV")&&!panel.panel_lock.locked);}
  else if(!strcmp(test,"pen-60-to-120-no-clear")){bridge.dsi_mode.dsi_mode_flags=DSI_MODE_FLAG_VRR;bridge.dsi_mode.timing.refresh_rate=120;panel.mi.pen_fps=60;run_pen(&enc);assert(pen_calls==1&&!waits&&!strcmp(order,"AT"));}
  else if(!strcmp(test,"pen-clear-pre-kickoff-post-phys-rate-lock-spans")){bridge.dsi_mode.dsi_mode_flags=DSI_MODE_FLAG_VRR;panel.mi.pen_fps=60;transition_lock_expected=true;sde_encoder_kickoff(&enc.base,true);assert(!strcmp(order,"ACVAKHT")&&kickoffs==1&&post_kickoffs==1&&pen_calls==1&&!panel.panel_lock.locked&&!reported_errors);}
  else if(!strcmp(test,"pen-failed-pre-command-reports-no-kickoff")){bridge.dsi_mode.dsi_mode_flags=DSI_MODE_FLAG_VRR;panel.mi.pen_fps=60;clear_error=-EIO;sde_encoder_kickoff(&enc.base,true);assert(!kickoffs&&!pen_calls&&reported_errors==1&&!strcmp(order,"ACR"));}
  else if(!strcmp(test,"pen-active-window-timeout-no-kickoff")){bridge.dsi_mode.dsi_mode_flags=DSI_MODE_FLAG_VRR;fail_active_at=1;active_error=-ETIMEDOUT;sde_encoder_kickoff(&enc.base,true);assert(!kickoffs&&!pen_calls&&reported_errors==1&&!strcmp(order,"AR"));}
  else if(!strcmp(test,"pen-second-active-window-timeout-no-kickoff")){bridge.dsi_mode.dsi_mode_flags=DSI_MODE_FLAG_VRR;panel.mi.pen_fps=60;fail_active_at=2;active_error=-ETIMEDOUT;sde_encoder_kickoff(&enc.base,true);assert(!kickoffs&&!pen_calls&&reported_errors==1&&!strcmp(order,"ACVAR"));}
  else if(!strcmp(test,"pen-post-command-failure-reports-real-error")){bridge.dsi_mode.dsi_mode_flags=DSI_MODE_FLAG_VRR;pen_error=-EIO;transition_lock_expected=true;sde_encoder_kickoff(&enc.base,true);assert(kickoffs==1&&post_kickoffs==1&&pen_calls==1&&reported_errors==1&&!strcmp(order,"AKHTR"));}
  else if(!strcmp(test,"non-vrr-kickoff-no-ddic-or-lock")){sde_encoder_kickoff(&enc.base,true);assert(kickoffs==1&&post_kickoffs==1&&!pen_calls&&!reported_errors&&!strcmp(order,"KH"));}
 else assert(0);puts("ok");return 0;
}
'''


class M81FirstFrameHandoffTests(NativeTest, unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        funcs = production_function((DISPLAY / 'sde/sde_connector.c').read_text(), 'int sde_connector_helper_bridge_enable(')
        funcs += production_function((DISPLAY / 'dsi/dsi_drm.c').read_text(), 'static void dsi_bridge_enable(')
        for signature in ('static int _sde_encoder_m81_prepare_fps_pen(', 'static int _sde_encoder_m81_finish_fps_pen(', 'void sde_encoder_kickoff('):
            funcs += production_function((DISPLAY / 'sde/sde_encoder.c').read_text(), signature)
        declarations = 'static int _sde_encoder_m81_prepare_fps_pen(struct sde_encoder_virt *,struct dsi_bridge **);\nstatic int _sde_encoder_m81_finish_fps_pen(struct dsi_bridge *);\n'
        position = HANDOFF_SHIM.index('static void run_pen(')
        shim = HANDOFF_SHIM[:position] + declarations + HANDOFF_SHIM[position:]
        cls.compile(shim + funcs + HANDOFF_CASES, 'liuqin-m81-handoff-', extra_flags=('-fno-pie', '-no-pie'))


for _case in ('bridge-success-frame-backlight-before-esd', 'bridge-post-failure-not-enabled',
              'bridge-frame-timeout-no-bl-no-irq', 'bridge-bl-failure-not-ready',
              'bridge-vrr-does-not-rearm-esd', 'handoff-missing-kms-error',
              'handoff-trusted-no-physical-bl-write', 'pen-vrr-valid-callback',
              'pen-vrr-pending-no-command', 'pen-vrr-missing-bridge-no-command',
              'pen-vrr-other-panel-no-command', 'pen-non-vrr-no-command',
              'pen-command-failure-unlocks', 'pen-leaving-60-clear-vblank-active-before-new',
              'pen-clear-failed-no-new-command', 'pen-clear-vblank-timeout-no-new-command',
              'pen-60-to-120-no-clear', 'pen-clear-pre-kickoff-post-phys-rate-lock-spans',
              'pen-failed-pre-command-reports-no-kickoff', 'pen-active-window-timeout-no-kickoff',
              'pen-second-active-window-timeout-no-kickoff', 'pen-post-command-failure-reports-real-error',
              'non-vrr-kickoff-no-ddic-or-lock'):
    setattr(M81FirstFrameHandoffTests, 'test_' + _case.replace('-', '_'), lambda self, case=_case: self.check(case))


if __name__ == '__main__':
    unittest.main()
