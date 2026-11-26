#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-only
"""Execute real DDR lookup/catalog/UBWC/scanout C with mocked OF and MMIO."""
import os
from pathlib import Path
import re
import shlex
import subprocess
import tempfile
import unittest

from test_geni_binding import function_source

KERNEL = Path(__file__).resolve().parents[3]
DISPLAY = KERNEL.parent / "android_kernel_xiaomi_sm8450-modules-6.6/qcom/opensource/display-drivers/msm"

SHIM = r"""
#include <assert.h>
#include <errno.h>
#include <stdbool.h>
#include <stdint.h>
#include <stdio.h>
#include <string.h>
#include <stdatomic.h>
#include <stdarg.h>
typedef uint32_t u32;
struct device_node { int refs; };
static struct device_node memory;
static int ddr_type = 8, of_reads, of_finds, of_puts;
static bool no_memory;
static int property_error;
static struct device_node *of_find_node_by_path(const char *s)
{ assert(!strcmp(s,"/memory")); of_finds++; if(no_memory)return NULL; memory.refs++; return &memory; }
static int of_property_read_u32(struct device_node *n,const char *s,u32 *v)
{ assert(n==&memory && !strcmp(s,"ddr_device_type")); of_reads++; if(property_error)return property_error; *v=ddr_type; return 0; }
static void of_node_put(struct device_node *n)
{ assert(n==&memory&&n->refs>0); n->refs--; of_puts++; }
#define MAX_SDE_HW_BLK 64
#define MAX_BIT_OFFSET 2
#define MAX_SDE_DT_TABLE_SIZE 64
#define PROP_VALUE_ACCESS(p,i,j) ((p+i)->value[j])
#define PROP_BITVALUE_ACCESS(p,i,j,k) ((p+i)->bit_value[j][k])
#define SDE_HW_UBWC_VER(r) (((((r)>>8)&15)<<28)|((((r)>>4)&15)<<16)|((r)&15))
#define DEFAULT_SDE_LINE_WIDTH 2048
#define DEFAULT_SDE_MIXER_BLENDSTAGES 7
#define DEFAULT_SDE_HIGHEST_BANK_BIT 2
#define DEFAULT_SDE_UBWC_NONE 0
#define DEFAULT_SDE_UBWC_MACROTILE_MODE 0
#define DEFAULT_SDE_UBWC_STATIC 0
#define DEFAULT_SDE_UBWC_SWIZZLE 0
struct mdp_cfg { u32 highest_bank_bit,ubwc_static,ubwc_swizzle,has_dest_scaler,smart_panel_align_mode; };
struct region { u32 start,end; };
struct sde_mdss_cfg {
    u32 max_sspp_linewidth,vig_sspp_linewidth,scaling_linewidth,max_wb_linewidth,max_wb_linewidth_linear;
    u32 max_mixer_width,max_mixer_blendstages,ddr_count,ddr_list_index,ubwc_version,macrotile_mode,ubwc_bw_calc_version;
    struct mdp_cfg mdp[1];
    u32 sec_sid_mask_count,sec_sid_mask[16],has_src_split,has_dim_layer,has_idle_pc,enable_hibernation,wakeup_with_touch;
    u32 pipe_order_type,has_base_layer,qseed_hw_version,trusted_vm_env,max_trusted_vm_displays,tvm_reg_count;
    struct region tvm_reg[8];
};
static int catalog_logs,hw_logs,layout_logs,reads,writes;
static char last_config[512],last_hw[512],last_layout[1024];
static void diag_log(const char *s,...)
{
    va_list ap; va_start(ap,s);
    if(strstr(s,"SDE_UBWC_CONFIG")){catalog_logs++; vsnprintf(last_config,sizeof(last_config),s,ap);}
    else if(strstr(s,"SDE_UBWC_HW")){hw_logs++; vsnprintf(last_hw,sizeof(last_hw),s,ap);}
    else if(strstr(s,"SDE_SCANOUT_LAYOUT")){layout_logs++; vsnprintf(last_layout,sizeof(last_layout),s,ap);}
    else assert(false);
    va_end(ap);
}
#define pr_info_once(...) do { static bool done; if(!done){done=true; diag_log(__VA_ARGS__);} } while(0)
#define pr_info diag_log
#define SDE_ERROR(...) ((void)0)
#define SDE_ERROR_PLANE(...) ((void)0)
#define SDE_DEBUG_PLANE(...) ((void)0)
#define SDE_EVT32(...) ((void)0)
#define SDE_EVT32_VERBOSE(...) ((void)0)
#define SDE_FORMAT_IS_YUV(fmt) ((fmt)->yuv)
#define BIT(n) (1U<<(n))
#define DRM_FORMAT_ABGR8888 0x34324241
#define DRM_FORMAT_XBGR8888 0x34324258
#define IS_UBWC_10_SUPPORTED(r) (((r)&0xffff0000U)==0x10000000U)
#define IS_UBWC_20_SUPPORTED(r) (((r)&0xffff0000U)==0x20000000U)
#define IS_UBWC_30_SUPPORTED(r) (((r)&0xffff0000U)==0x30000000U)
#define IS_UBWC_40_SUPPORTED(r) (((r)&0xffff0000U)==0x40000000U)
#define IS_UBWC_43_SUPPORTED(r) (((r)&0xffff0000U)==0x40030000U)
#define UBWC_DEC_HW_VERSION 0x58
#define HW_UBWC_STATIC 0x144
#define UBWC_CTRL_2 0x150
#define UBWC_PREDICTION_MODE 0x154
struct sde_hw_blk_reg_map { u32 *regs; u32 blk_off; };
struct sde_hw_mdp { struct sde_hw_blk_reg_map hw; };
static u32 regread(struct sde_hw_blk_reg_map *c,u32 off)
{ assert(c->blk_off==0); reads++; return c->regs[off/4]; }
static void regwrite(struct sde_hw_blk_reg_map *c,u32 off,u32 v)
{ assert(c->blk_off==0); writes++; c->regs[off/4]=v; }
#define SDE_REG_READ(c,o) regread(c,o)
#define SDE_REG_WRITE(c,o,v) regwrite(c,o,v)
typedef struct { _Atomic int value; } atomic_t;
#define ATOMIC_INIT(v) { .value = (v) }
static int atomic_read(atomic_t*p){return atomic_load(&p->value);}
static bool atomic_add_unless(atomic_t*p,int add,int unless)
{ int n=atomic_load(&p->value); while(n!=unless){if(atomic_compare_exchange_weak(&p->value,&n,n+add))return true;} return false; }
atomic_t msm_firstcommit_diag_armed=ATOMIC_INIT(1);
struct sde_format { unsigned fetch_mode; bool yuv; };
struct sde_hw_fmt_layout { struct sde_format *format; u32 width,height,total_size; u32 plane_pitch[4],plane_size[4],plane_addr[4]; };
struct sde_hw_pipe_cfg { struct sde_hw_fmt_layout layout; };
struct msm_gem_address_space { bool domain_attached; };
struct mode_object { unsigned id; };
struct drm_gem_object { void *import_attach; };
struct drm_format_info { unsigned format; };
struct drm_framebuffer { struct mode_object base; struct drm_gem_object *obj[4]; struct drm_format_info *format;
    unsigned long long modifier; unsigned width,height,pitches[4],offsets[4]; };
struct sde_plane_state { bool defer_prepare_fb; struct msm_gem_address_space *aspace; unsigned multirect_index; };
struct sde_hw_pipe;
struct sde_hw_pipe_ops { void(*setup_sourceaddress)(struct sde_hw_pipe*,struct sde_hw_pipe_cfg*,unsigned); };
struct sde_hw_pipe { unsigned idx; struct sde_hw_pipe_ops ops; };
struct drm_plane { struct mode_object base; };
struct sde_plane { struct drm_plane base; struct sde_hw_pipe *pipe_hw; unsigned pipe; bool is_error; };
#define to_sde_plane(p) ((struct sde_plane*)(p))
#define DRMID(p) ((p)->base.id)
#define PLANE_PROP_FB_TRANSLATION_MODE 0
#define SDE_DRM_FB_SEC 1
#define SDE_DRM_FB_SEC_DIR_TRANS 2
static int aspace_error,prepare_error,layout_error,translation_mode,address_calls,prepare_calls,layout_calls;
static int _sde_plane_get_aspace(struct sde_plane*p,struct sde_plane_state*s,struct msm_gem_address_space**a)
{ (void)p; if(aspace_error)return aspace_error; *a=s->aspace; return 0; }
static int msm_framebuffer_prepare(struct drm_framebuffer*f,struct msm_gem_address_space*a)
{ (void)f;(void)a;prepare_calls++;return prepare_error; }
static int sde_plane_get_property(struct sde_plane_state*s,int p)
{(void)s;(void)p;return translation_mode;}
static int sde_format_populate_layout(struct msm_gem_address_space*a,struct drm_framebuffer*f,struct sde_hw_fmt_layout*l)
{
    static struct sde_format fmt={.fetch_mode=2};
    assert(a&&a->domain_attached); layout_calls++;
    if(layout_error)return layout_error;
    l->format=&fmt; l->width=f->width;l->height=f->height;l->total_size=230400;
    l->plane_pitch[0]=2048;l->plane_size[0]=229376;l->plane_addr[0]=0x201000;
    l->plane_pitch[2]=64;l->plane_size[2]=4096;l->plane_addr[2]=0x200000;
    return 0;
}
static void address_program(struct sde_hw_pipe*p,struct sde_hw_pipe_cfg*c,unsigned r)
{assert(p&&c->layout.plane_addr[0]==0x201000&&r==0);address_calls++;}
"""

CASES = r"""
static void props_init(struct sde_dt_props*p,struct sde_prop_value*v)
{
    memset(p,0,sizeof(*p));memset(v,0,sizeof(*v)*SDE_PROP_MAX);p->values=v;
    p->exists[BANK_BIT]=true;p->counts[BANK_BIT]=2;
    v[BANK_BIT].bit_value[0][0]=8;v[BANK_BIT].bit_value[0][1]=3;
    v[BANK_BIT].bit_value[1][0]=7;v[BANK_BIT].bit_value[1][1]=2;
    p->exists[UBWC_VERSION]=true;v[UBWC_VERSION].value[0]=0x400;
    p->exists[UBWC_STATIC]=true;v[UBWC_STATIC].value[0]=1;
    p->exists[UBWC_SWIZZLE]=true;v[UBWC_SWIZZLE].value[0]=6;
    p->exists[MACROTILE_MODE]=true;v[MACROTILE_MODE].value[0]=1;
}
int main(int argc,char**argv)
{
    assert(argc==2);const char*c=argv[1];
    if(!strncmp(c,"lookup_",7)){
        if(!strcmp(c,"lookup_missing_memory"))no_memory=true;
        else if(!strcmp(c,"lookup_missing_property"))property_error=-ENODATA;
        else if(!strcmp(c,"lookup_malformed_property"))property_error=-EOVERFLOW;
        else if(!strcmp(c,"lookup_ddr4"))ddr_type=7;
        else if(!strcmp(c,"lookup_other_type"))ddr_type=0x1234;
        int expected=(no_memory||property_error)?-ENOENT:ddr_type;
        for(int i=0;i<100;i++)assert(of_fdt_get_ddrtype()==expected);
        assert(!memory.refs&&of_finds==100&&of_puts==(no_memory?0:100)&&of_reads==of_puts);
        return 0;
    }
    if(!strncmp(c,"capability_",11)){
        const char*want="DDR5";
        if(!strcmp(c,"capability_ddr4")){ddr_type=7;want="DDR4";}
        else if(!strcmp(c,"capability_unknown")){ddr_type=9;want="unknown";}
        else if(!strcmp(c,"capability_missing")){no_memory=true;want="unknown";}
        assert(!strcmp(sde_crtc_get_ddr_version(),want)&&!memory.refs);return 0;
    }
    if(!strncmp(c,"scanout_",8)){
        struct msm_gem_address_space a={.domain_attached=true};
        struct sde_plane_state s={.aspace=&a};
        struct sde_hw_pipe hw={.idx=1,.ops={.setup_sourceaddress=address_program}};
        struct sde_plane p={.base.base.id=131,.pipe_hw=&hw,.pipe=1};
        struct drm_gem_object bo={.import_attach=&bo};struct drm_format_info fmt={.format=0x34324241};
        struct drm_framebuffer fb={.base.id=274,.obj={&bo},.format=&fmt,.modifier=0x0500000000000001ULL,
            .width=512,.height=112,.pitches={2048}};
        struct sde_hw_pipe_cfg cfg={0};
        if(!strcmp(c,"scanout_layout_failure"))layout_error=-EINVAL;
        else if(!strcmp(c,"scanout_same_address"))layout_error=-EAGAIN;
        else if(!strcmp(c,"scanout_aspace_failure"))aspace_error=-EIO;
        else if(!strcmp(c,"scanout_prepare_failure")){s.defer_prepare_fb=true;prepare_error=-ENOMEM;}
        else if(!strcmp(c,"scanout_secure_not_logged"))translation_mode=SDE_DRM_FB_SEC;
        else if(!strcmp(c,"scanout_unimported_not_logged"))bo.import_attach=NULL;
        else if(!strcmp(c,"scanout_unarmed_not_logged"))atomic_store(&msm_firstcommit_diag_armed.value,0);
         for(int i=0;i<100;i++)_sde_plane_set_scanout(&p.base,&s,&cfg,&fb);
         if(!strcmp(c,"scanout_rgba_then_rgbx_budgets")) {
             fmt.format=DRM_FORMAT_XBGR8888;
             for(int i=0;i<100;i++)_sde_plane_set_scanout(&p.base,&s,&cfg,&fb);
             assert(layout_logs==4&&address_calls==200);
             return 0;
         }
         if(!strcmp(c,"scanout_all_format_classes_bounded")) {
             fmt.format=DRM_FORMAT_XBGR8888;
             for(int i=0;i<100;i++)_sde_plane_set_scanout(&p.base,&s,&cfg,&fb);
             fmt.format=0x34324252;
             for(int i=0;i<100;i++)_sde_plane_set_scanout(&p.base,&s,&cfg,&fb);
             fmt.format=0x34325241;
             for(int i=0;i<100;i++)_sde_plane_set_scanout(&p.base,&s,&cfg,&fb);
             assert(layout_logs==6&&address_calls==400);
             return 0;
         }
         if(!strcmp(c,"scanout_secure_class_does_not_consume")) {
             fmt.format=DRM_FORMAT_XBGR8888;translation_mode=SDE_DRM_FB_SEC;
             for(int i=0;i<100;i++)_sde_plane_set_scanout(&p.base,&s,&cfg,&fb);
             assert(layout_logs==2);translation_mode=0;
             for(int i=0;i<100;i++)_sde_plane_set_scanout(&p.base,&s,&cfg,&fb);
             assert(layout_logs==4&&address_calls==300);return 0;
         }
        bool fail=layout_error||aspace_error||prepare_error;
        assert(address_calls==(fail?0:100));
         bool quiet=fail||translation_mode||!bo.import_attach||!atomic_read(&msm_firstcommit_diag_armed);
         assert(layout_logs==(quiet?0:2));
        assert(p.is_error==(layout_error==-EINVAL));
        assert(s.defer_prepare_fb==!!prepare_error&&a.domain_attached);
        if(!quiet){assert(strstr(last_layout,"data_addr=201000"));assert(strstr(last_layout,"meta_addr=200000"));}
        return 0;
    }
    struct sde_prop_value v[SDE_PROP_MAX];struct sde_dt_props props;struct sde_mdss_cfg cfg={0};props_init(&props,v);
    if(!strcmp(c,"catalog_ddr4"))ddr_type=7;
    else if(!strcmp(c,"catalog_unknown_keeps_default"))ddr_type=9;
    else if(!strcmp(c,"catalog_missing_keeps_default"))no_memory=true;
    else if(!strcmp(c,"catalog_zero_wildcard_retained")){ddr_type=9;v[BANK_BIT].bit_value[0][0]=0;}
    else if(!strcmp(c,"catalog_last_match_retained")){v[BANK_BIT].bit_value[1][0]=8;v[BANK_BIT].bit_value[1][1]=4;}
    _sde_top_parse_dt_helper(&cfg,&props);
    u32 bank=!strcmp(c,"catalog_zero_wildcard_retained")?3:!strcmp(c,"catalog_last_match_retained")?4:(ddr_type==8&&!no_memory)?3:2;
    assert(cfg.mdp[0].highest_bank_bit==bank&&cfg.ubwc_version==0x40000000&&cfg.mdp[0].ubwc_swizzle==6);
    assert(cfg.mdp[0].ubwc_static==1&&cfg.macrotile_mode==1&&!memory.refs&&catalog_logs==1);
    if(!strcmp(c,"catalog_log_once")){for(int i=0;i<100;i++)_sde_top_parse_dt_helper(&cfg,&props);assert(catalog_logs==1);}
    if(!strncmp(c,"hardware_",9)){
        u32 regs[128]={0};struct sde_hw_mdp top={.hw={.regs=regs,.blk_off=0x1000}};regs[UBWC_DEC_HW_VERSION/4]=0x40000000;
        for(int i=0;i<10;i++)sde_hw_reset_ubwc(&top,&cfg);
        assert(regs[HW_UBWC_STATIC/4]==0x103e&&regs[UBWC_CTRL_2/4]==2&&regs[UBWC_PREDICTION_MODE/4]==1);
        assert(top.hw.blk_off==0x1000&&hw_logs==1&&writes==30&&reads==13);
        assert(strstr(last_hw,"static_expected=103e static_read=103e"));
    }
    return 0;
}
"""


class DisplayDdrUbwcTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory(prefix="liuqin-ddr-ubwc-c-", dir="/tmp/opencode")
        cls.addClassCleanup(cls.tmp.cleanup)
        catalog = (DISPLAY / "sde/sde_hw_catalog.c").read_text()
        enum = catalog[catalog.index("enum sde_prop {"):catalog.index("\n};", catalog.index("enum sde_prop {")) + 3]
        values = catalog[catalog.index("struct sde_prop_value {"):catalog.index("\n};", catalog.index("struct sde_prop_value {")) + 3]
        props = catalog[catalog.index("struct sde_dt_props {"):catalog.index("\n};", catalog.index("struct sde_dt_props {")) + 3]
        of_header = (KERNEL / "include/soc/qcom/of_common.h").read_text().replace("#include <linux/of.h>", "")
        diag = (DISPLAY / "msm_firstcommit_diag.h").read_text().replace("#include <linux/atomic.h>", "")
        body = function_source(catalog, "static void _sde_top_parse_dt_helper(")
        body += function_source((DISPLAY / "sde/sde_crtc.c").read_text(), "static const char *sde_crtc_get_ddr_version(")
        # Catalog's enum and top's register macro live in distinct production
        # translation units. Preserve each meaning around the unmodified body.
        body += "#define UBWC_STATIC HW_UBWC_STATIC\n"
        body += function_source((DISPLAY / "sde/sde_hw_top.c").read_text(), "void sde_hw_reset_ubwc(")
        body += "#undef UBWC_STATIC\n"
        body += function_source((DISPLAY / "sde/sde_plane.c").read_text(), "static inline void _sde_plane_set_scanout(")
        source = Path(cls.tmp.name) / "ubwc.c"
        source.write_text(SHIM + enum + values + props + of_header + diag + body + CASES)
        cls.binary = Path(cls.tmp.name) / "ubwc-tests"
        result = subprocess.run(shlex.split(os.environ.get("HOSTCC", "cc")) + [
            "-std=gnu11", "-g", "-O1", "-Wall", "-Wextra", "-fsanitize=address,undefined",
            "-fno-omit-frame-pointer", str(source), "-o", str(cls.binary)], capture_output=True, text=True, timeout=30)
        if result.returncode:
            raise RuntimeError(result.stderr)

    def check(self, name):
        result = subprocess.run([str(self.binary), name], capture_output=True, text=True, timeout=10)
        self.assertEqual(result.returncode, 0, result.stderr)

    def test_display_includes_real_kernel_helper_not_fixed_DDR_value(self):
        for name in ("sde_hw_catalog.c", "sde_crtc.c"):
            text = (DISPLAY / "sde" / name).read_text()
            self.assertIn("#include <soc/qcom/of_common.h>", text)
            self.assertNotIn("static inline int of_fdt_get_ddrtype", text)
            self.assertNotIn("if (0) /* of_fdt_get_ddrtype", text)

    def test_scanout_diag_cannot_log_protected_pixels_or_clear_errors(self):
        text = function_source((DISPLAY / "sde/sde_plane.c").read_text(), "static inline void _sde_plane_set_scanout(")
        self.assertIn("!secure && fb->obj[0] && fb->obj[0]->import_attach", text)
        self.assertIn("atomic_add_unless(format_diag, 1, 2)", text)
        self.assertIn("DRM_FORMAT_XBGR8888", text)
        for forbidden in ("clear_ubwc_error", "get_ubwc_error", "dma_buf_vmap", "ioremap", "memcpy", "readl", "writel"):
            self.assertNotIn(forbidden, text)


def case_test(name):
    def test(self):
        self.check(name)
    return test


for _case in ("lookup_ddr5", "lookup_ddr4", "lookup_other_type", "lookup_missing_memory", "lookup_missing_property",
              "lookup_malformed_property", "capability_ddr5", "capability_ddr4", "capability_unknown", "capability_missing",
              "catalog_ddr5", "catalog_ddr4", "catalog_unknown_keeps_default", "catalog_missing_keeps_default",
              "catalog_zero_wildcard_retained", "catalog_last_match_retained", "catalog_log_once", "hardware_exact_and_readback_bounded",
              "scanout_success_four_logs", "scanout_layout_failure", "scanout_same_address", "scanout_aspace_failure",
              "scanout_prepare_failure", "scanout_secure_not_logged", "scanout_unimported_not_logged", "scanout_unarmed_not_logged",
              "scanout_rgba_then_rgbx_budgets", "scanout_all_format_classes_bounded",
              "scanout_secure_class_does_not_consume"):
    setattr(DisplayDdrUbwcTests, "test_" + _case, case_test(_case))


if __name__ == "__main__":
    unittest.main()
