#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-only
"""M81 stock DSC profile -> production parameters/private packet/PPS bytes.

No MMIO, panel transaction, timing switch, decoded pixel or device execution.
"""
import hashlib
import re
import unittest

from qseecom_test_support import KERNEL, NativeTest, production_function

DISPLAY = KERNEL.parent / 'android_kernel_xiaomi_sm8450-modules-6.6/qcom/opensource/display-drivers/msm'
REVIEW = KERNEL / 'dist/host-radio-qca6490-review-20261123-01'


def declaration(text, signature):
    start = text.index(signature)
    return text[start:text.index('\n};', start) + 3] + '\n'


SHIM = r'''
#include <assert.h>
#include <errno.h>
#include <stdbool.h>
#include <stdint.h>
#include <stddef.h>
#include <stdio.h>
#include <string.h>
typedef uint8_t u8;
typedef uint16_t u16;
typedef uint32_t u32;
typedef uint64_t u64;
#define ARRAY_SIZE(v) (sizeof(v)/sizeof((v)[0]))
#define BIT(n) (1U<<(n))
#define DIV_ROUND_UP(v,d) (((v)+(d)-1)/(d))
#define MSM_CHROMA_444 0
#define MSM_CHROMA_422 1
#define MSM_CHROMA_420 2
#define MSM_RGB 0
#define MSM_DSC_RC_NVT_MAX_QP BIT(0)
#define MSM_DSC_RC_NVT_MIN_QP BIT(1)
#define MSM_DSC_PPS88_ZERO BIT(2)
#define DSI_DEBUG(...) ((void)0)
#define DSI_ERR(...) ((void)0)
#define SDE_ERROR(...) ((void)0)
#define DSC_BPP(config) ((config).bits_per_pixel >> 4)
'''

APIS = r'''
struct device_node {u64 panel_id;const char *profile;bool compressed;int id_error;};
struct dsi_parser_utils {struct device_node *data;
 const void *(*get_property)(const struct device_node *,const char *,u32 *);
 int (*read_u64)(const struct device_node *,const char *,u64 *);
 int (*read_u32)(const struct device_node *,const char *,u32 *);
 bool (*read_bool)(const struct device_node *,const char *);};
struct dsi_panel {struct dsi_parser_utils utils;u32 dsc_rc_profile;const char *name;};
struct scale {u32 numer,denom;};
struct dsi_display_mode_priv_info {bool dsc_enabled;struct msm_display_dsc_info dsc;struct scale pclk_scale;};
struct dsi_display_mode {struct {u32 h_active,v_active;bool dsc_enabled;struct msm_display_dsc_info *dsc;struct scale pclk_scale;}timing;
 struct dsi_display_mode_priv_info *priv_info;};
static const void *get_property(const struct device_node *node,const char *name,u32 *len)
{(void)len;if(!strcmp(name,"mi,dsc-rc-profile"))return node->profile;assert(!strcmp(name,"qcom,compression-mode"));return node->compressed?"dsc":NULL;}
static int read_u64(const struct device_node *node,const char *name,u64 *out)
{assert(!strcmp(name,"mi,panel-id"));if(node->id_error)return node->id_error;*out=node->panel_id;return 0;}
static int field_error;
static const char *fault_field;
static u32 fault_value;
static int read_u32(const struct device_node *node,const char *name,u32 *out)
{(void)node;if(fault_field&&!strcmp(name,fault_field)){if(field_error)return field_error;*out=fault_value;return 0;}
 if(!strcmp(name,"qcom,mdss-dsc-version"))*out=0x11;
 else if(!strcmp(name,"qcom,mdss-dsc-scr-version"))*out=0;
 else if(!strcmp(name,"qcom,mdss-dsc-slice-height"))*out=20;
 else if(!strcmp(name,"qcom,mdss-dsc-slice-width"))*out=450;
 else if(!strcmp(name,"qcom,mdss-dsc-slice-per-pkt"))*out=2;
 else if(!strcmp(name,"qcom,mdss-dsc-bit-per-component"))*out=8;
 else if(!strcmp(name,"qcom,mdss-dsc-bit-per-pixel"))*out=8;
 else return -EINVAL;return 0;}
static bool read_bool(const struct device_node *node,const char *name)
{(void)node;assert(!strcmp(name,"qcom,mdss-dsc-block-prediction-enable"));return true;}
static int msm_get_src_bpc(int chroma,int bpc) {assert(chroma==MSM_CHROMA_444);return 3*bpc;}
'''

HW_SHIM = r'''
typedef struct {int value;} atomic_t;
#define ATOMIC_INIT(v) {v}
static atomic_t msm_firstcommit_diag_armed=ATOMIC_INIT(1);
static bool msm_firstcommit_diag_take(atomic_t *n) {if(!msm_firstcommit_diag_armed.value||n->value==4)return false;n->value++;return true;}
static void info_log(const char *fmt, ...) {(void)fmt;}
#define pr_info info_log
#define DSC_MODE_SPLIT_PANEL BIT(0)
#define DSC_MODE_MULTIPLEX BIT(1)
#define DSC_MODE_VIDEO BIT(2)
#define SDE_DSC_REDUCED_OB_MAX 0
#define SDE_DSC_NATIVE_422_EN 1
#define SDE_DSC_ENC 0
#define SDE_DSC_CTL 1
enum sde_dsc {DSC_0};
struct sde_dsc_sub_blks {struct {u32 base;}enc,ctl;};
struct sde_dsc_caps {unsigned long features;struct sde_dsc_sub_blks *sblk;};
struct sde_hw_blk_reg_map {u32 regs[512];};
struct sde_hw_dsc {enum sde_dsc idx;struct sde_dsc_caps *caps;struct sde_hw_blk_reg_map hw;};
static unsigned hw_writes,hw_reads;
static void hw_write(struct sde_hw_blk_reg_map *hw,u32 off,u32 value)
{assert(off%4==0&&off/4<512);hw->regs[off/4]=value;hw_writes++;}
static u32 hw_read(struct sde_hw_blk_reg_map *hw,u32 off)
{assert(off%4==0&&off/4<512);hw_reads++;return hw->regs[off/4];}
#define SDE_REG_WRITE(h,o,v) hw_write(h,o,v)
#define SDE_REG_READ(h,o) hw_read(h,o)
'''

CASES = r'''
static unsigned be16(const char *p) {return ((u8)p[0]<<8)|(u8)p[1];}
static void check_parameters(struct dsi_display_mode_priv_info *info,unsigned bpg)
{
 struct drm_dsc_config *dsc=&info->dsc.config;
 assert(dsc->dsc_version_major==1&&dsc->dsc_version_minor==1&&dsc->bits_per_component==8&&dsc->bits_per_pixel==128);
 assert(dsc->slice_width==450&&dsc->slice_height==20&&dsc->pic_height==2880&&dsc->slice_count==2);
 assert(dsc->first_line_bpg_offset==bpg&&dsc->initial_dec_delay==(bpg==13?500:481));
 assert(dsc->nfl_bpg_offset==(bpg==13?1402:1294)&&dsc->scale_increment_interval==(bpg==13?427:444));
 assert(dsc->slice_bpg_offset==1562&&dsc->initial_xmit_delay==512&&dsc->slice_chunk_size==450);
 assert(info->dsc.slice_per_pkt==2&&info->dsc.pkt_per_line==1&&info->dsc.bytes_per_pkt==900&&info->dsc.pclk_per_line==300);
 assert(info->pclk_scale.numer==8&&info->pclk_scale.denom==24);
}
int main(int argc,char **argv)
{
 assert(argc==2);const char *test=argv[1];
 struct device_node root={.panel_id=0x004d383150420200ULL,.compressed=true},timing=root;
 struct dsi_panel panel={.utils={&root,get_property,read_u64,read_u32,read_bool},.dsc_rc_profile=123,.name="M81"};
 struct dsi_display_mode_priv_info priv={0};struct dsi_display_mode mode={.timing={.h_active=900,.v_active=2880},.priv_info=&priv};
 if(!strcmp(test,"m81-36-default-stock"))root.panel_id=0x004d383150360200ULL;
 else if(!strcmp(test,"unrelated-panel-generic"))root.panel_id=0x004d383250420200ULL;
 else if(!strcmp(test,"missing-panel-id-generic"))root.id_error=-ENOENT;
 else if(!strcmp(test,"malformed-panel-id-generic"))root.id_error=-EOVERFLOW;
 else if(!strcmp(test,"explicit-nvt-not-overridden"))root.profile="nvt";
 else if(!strcmp(test,"explicit-nt37705-preserved"))root.profile="nt37705";
 else if(!strcmp(test,"explicit-nt37801-preserved"))root.profile="nt37801";
 else if(!strcmp(test,"unknown-explicit-profile-not-defaulted"))root.profile="unknown";
 else if(!strcmp(test,"negative-old-profile-zero"))root.panel_id=0;
 else if(!strcmp(test,"bad-dsc-version-error")){fault_field="qcom,mdss-dsc-version";fault_value=0x13;}
 else if(!strcmp(test,"required-slice-property-error")){fault_field="qcom,mdss-dsc-slice-height";field_error=-ENODATA;}
 else if(!strcmp(test,"invalid-interface-slice-division"))mode.timing.h_active=901;
 else if(!strcmp(test,"compression-absent-does-not-fake-dsc"))timing.compressed=false;
 else if(!strcmp(test,"pps-buffer-too-short")){}
 else if(!strcmp(test,"both-nvt-row-zero-tables-identical")){}
 else if(!strcmp(test,"m81-root-profile-survives-timing-node")){timing.panel_id=0;timing.id_error=-ENOENT;}
 else if(!strcmp(test,"stock-derived-hardware-registers")){}
 else if(!strcmp(test,"unarmed-dsc-no-extra-mmio-reads"))msm_firstcommit_diag_armed.value=0;
 else if(!strcmp(test,"dsc-register-readback-budget-four")){}
 else assert(!strcmp(test,"m81-42-default-stock"));
 dsi_panel_parse_dsc_rc_profile(&panel);
 u32 profile=panel.dsc_rc_profile;
 if(root.profile) {
  u32 expected=!strcmp(root.profile,"nvt")?1:!strcmp(root.profile,"nt37705")?3:!strcmp(root.profile,"nt37801")?7:0;
  assert(profile==expected);
 } else assert(profile==((root.panel_id==0x004d383150420200ULL||root.panel_id==0x004d383150360200ULL)&&!root.id_error?3:0));
 /* The real parser redirects utils to timing children only after profile selection. */
 panel.utils.data=&timing;
 int ret=dsi_panel_parse_dsc_params(&mode,&panel.utils,profile);
 if(!strcmp(test,"bad-dsc-version-error")||!strcmp(test,"required-slice-property-error")||!strcmp(test,"invalid-interface-slice-division")) {
  assert(ret<0&&!mode.timing.dsc_enabled);puts("ok");return 0;
 }
 if(!strcmp(test,"compression-absent-does-not-fake-dsc")){assert(!ret&&!priv.dsc_enabled&&!mode.timing.dsc_enabled);puts("ok");return 0;}
 assert(!ret&&mode.timing.dsc_enabled&&mode.timing.dsc==&priv.dsc);
 unsigned bpg=profile&MSM_DSC_RC_NVT_MIN_QP?13:12;
 check_parameters(&priv,bpg);
 if(!strcmp(test,"both-nvt-row-zero-tables-identical")) {
  for(unsigned i=0;i<DSC_NUM_BUF_RANGES;i++) {
   assert(sde_dsc_rc_range_min_qp[0][i]==sde_dsc_rc_range_min_qp_nvt[0][i]);
   assert(sde_dsc_rc_range_max_qp[0][i]==sde_dsc_rc_range_max_qp_nvt[0][i]);
   assert(sde_dsc_rc_range_bpg[0][i]==sde_dsc_rc_range_bpg_nvt[0][i]);
  }
 }
 /* Dual DSI uses full1800 picture PPS, while each interface still consumes900. */
 priv.dsc.config.pic_width=1800;
 char pps[128];memset(pps,0xa5,sizeof(pps));
 if(!strcmp(test,"pps-buffer-too-short")){assert(sde_dsc_create_pps_buf_cmd(&priv.dsc,pps,0,127)==-EINVAL);assert((u8)pps[0]==0xa5);puts("ok");return 0;}
 assert(!sde_dsc_create_pps_buf_cmd(&priv.dsc,pps,0,sizeof(pps)));
 assert((u8)pps[0]==0x11&&be16(pps+6)==2880&&be16(pps+8)==1800&&be16(pps+10)==20&&be16(pps+12)==450);
 assert((u8)pps[27]==bpg&&be16(pps+18)==(bpg==13?500:481)&&be16(pps+28)==(bpg==13?1402:1294));
 assert(be16(pps+22)==(bpg==13?427:444)&&be16(pps+30)==1562);
 if(!strcmp(test,"stock-derived-hardware-registers")||!strcmp(test,"unarmed-dsc-no-extra-mmio-reads")||!strcmp(test,"dsc-register-readback-budget-four")) {
  struct sde_dsc_sub_blks sub={.enc.base=0x100,.ctl.base=0x300};struct sde_dsc_caps cap={.sblk=&sub};
  struct sde_hw_dsc hw={.caps=&cap};priv.dsc.num_active_ss_per_enc=2;
  sde_hw_dsc_config(&hw,&priv.dsc,DSC_MODE_SPLIT_PANEL|DSC_MODE_VIDEO,false);
  if(!strcmp(test,"unarmed-dsc-no-extra-mmio-reads"))assert(!hw_reads);
  else assert(hw_reads==5);
  if(!strcmp(test,"dsc-register-readback-budget-four")) {
   unsigned writes=hw_writes;
   for(unsigned i=0;i<99;i++)sde_hw_dsc_config(&hw,&priv.dsc,DSC_MODE_SPLIT_PANEL|DSC_MODE_VIDEO,false);
   assert(hw_reads==20&&hw_writes==writes*100);
  }
  assert(hw.hw.regs[(DSC_PICTURE_SIZE+0x100)/4]==((2880U<<16)|1800));
  assert(hw.hw.regs[(DSC_HRD_DELAYS+0x100)/4]==0x01f40200);
  assert(hw.hw.regs[(DSC_RC_OFFSETS_1+0x100)/4]==13);
  assert(hw.hw.regs[(DSC_RC_OFFSETS_2+0x100)/4]==0x061a057a);
  assert(hw.hw.regs[(DSC_RC_SCALE_INC_DEC+0x100)/4]==((priv.dsc.config.scale_decrement_interval<<16)|427));
 }
 for(unsigned i=88;i<128;i++)assert(!pps[i]);
 struct dsi_display_mode_priv_info reference={0};struct dsi_display_mode generic={.timing={.h_active=900,.v_active=2880},.priv_info=&reference};
 assert(!dsi_panel_parse_dsc_params(&generic,&panel.utils,0));reference.dsc.config.pic_width=1800;
 char before[128];assert(!sde_dsc_create_pps_buf_cmd(&reference.dsc,before,0,128));
 for(unsigned i=0;i<128;i++)if(i!=18&&i!=19&&i!=22&&i!=23&&i!=27&&i!=28&&i!=29)assert(pps[i]==before[i]);
 puts("ok");return 0;
}
'''


class M81DscNativeTests(NativeTest, unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        header = (KERNEL / 'include/drm/display/drm_dsc.h').read_text()
        constants = '\n'.join(line for line in header.splitlines() if line.startswith('#define DSC_')) + '\n'
        structs = declaration(header, 'struct drm_dsc_rc_range_parameters {')
        structs += declaration(header, 'struct drm_dsc_config {')
        structs += declaration((DISPLAY / 'msm_drv.h').read_text(), 'struct msm_display_dsc_info {')
        helper = (DISPLAY / 'sde_dsc_helper.c').read_text()
        implementation = helper[helper.index('#define SDE_DSC_PPS_SIZE'):]
        # Full helper bodies and tables are compiled, not a rewritten RC model.
        profile = production_function((DISPLAY / 'dsi/dsi_panel.c').read_text(), 'static void dsi_panel_parse_dsc_rc_profile(')
        parse = production_function((DISPLAY / 'dsi/dsi_panel.c').read_text(), 'static int dsi_panel_parse_dsc_params(')
        hw = (DISPLAY / 'sde/sde_hw_dsc_1_2.c').read_text()
        hw_constants = '\n'.join(line for line in hw.splitlines() if line.startswith('#define ')) + '\n'
        hw_functions = ''.join(production_function(hw, signature) for signature in (
            'static int _dsc_calc_ob_max_addr(', 'static inline int _dsc_subblk_offset(',
            'static void sde_hw_dsc_config('))
        cls.compile(SHIM + constants + structs + APIS + implementation + profile + parse +
                    HW_SHIM + hw_constants + hw_functions + CASES,
                    'liuqin-m81-dsc-', extra_flags=('-fno-pie', '-no-pie'))


class M81DscSourceEvidenceTests(unittest.TestCase):
    def test_stock_shipped_module_and_exact_m81_first_line_branch(self):
        path = REVIEW / 'stock-backlight-reference/msm_drm.ko'
        self.assertEqual(hashlib.sha256(path.read_bytes()).hexdigest(), 'd2ba07fc8231c546f4d75e846e5f14b898c784e5b9447db6e32efa56d512c13e')
        text = (REVIEW / 'v43-stock-m81-dsc01.asm').read_text()
        self.assertRegex(text, r'1007e8: 528001a8\s+mov\s+w8, #0xd')
        self.assertRegex(text, r'1007ec: 39006c08\s+strb\s+w8, \[x0, #0x1b\]')
        self.assertIn('14a558: f9447702', text)
        self.assertIn('R_AARCH64_CALL26\tsde_dsc_populate_dsc_config', text)

    def test_live_m81_descriptor_does_not_use_a_new_profile_or_geometry_override(self):
        text = (REVIEW / 'live-radio-tree.dts').read_text()
        start = text.index('\n\t\t\tqcom,mdss_dsi_m81_42_02_0b_dualdsi_dsc_lcd_video {')
        fragment = text[start:text.index('\n\t\t\t};', start) + 6]
        self.assertIn('mi,panel-id = <0x4d3831 0x50420200>', fragment)
        self.assertNotIn('mi,dsc-rc-profile', fragment)
        self.assertIn('qcom,mdss-dsc-slice-width = <0x1c2>', fragment)
        self.assertIn('qcom,mdss-dsc-slice-height = <0x14>', fragment)
        self.assertIn('qcom,display-topology = <0x02 0x02 0x02>', fragment)


NAMES = ('m81-42-default-stock', 'm81-36-default-stock', 'unrelated-panel-generic',
         'missing-panel-id-generic', 'malformed-panel-id-generic', 'explicit-nvt-not-overridden',
         'explicit-nt37705-preserved', 'explicit-nt37801-preserved', 'unknown-explicit-profile-not-defaulted',
         'negative-old-profile-zero', 'bad-dsc-version-error', 'required-slice-property-error',
         'invalid-interface-slice-division', 'compression-absent-does-not-fake-dsc',
         'pps-buffer-too-short', 'both-nvt-row-zero-tables-identical', 'm81-root-profile-survives-timing-node',
         'stock-derived-hardware-registers', 'unarmed-dsc-no-extra-mmio-reads', 'dsc-register-readback-budget-four')
for _case in NAMES:
    setattr(M81DscNativeTests, 'test_' + _case.replace('-', '_'), lambda self, case=_case: self.check(case))

if __name__ == '__main__':
    unittest.main()
