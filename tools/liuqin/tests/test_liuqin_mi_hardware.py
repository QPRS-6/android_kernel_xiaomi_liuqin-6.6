#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-only
"""Production MI hardware ioctl C with faultable buses, no device operations.

Whole ioctl translation unit and the kernel's DCS write helpers are compiled.
RAM shims establish validation/lock/payload/error contracts, not an optical or
electrical hardware result. In particular no unsupported feature is success.
"""
import hashlib
import unittest

from qseecom_test_support import KERNEL, NativeTest, production_function, without_includes

DISPLAY = KERNEL.parent / "android_kernel_xiaomi_sm8450-modules-6.6/qcom/opensource/display-drivers"
PROVENANCE = {}

PREAMBLE = r'''
#include <assert.h>
#include <errno.h>
#include <stdbool.h>
#include <stdint.h>
#include <stddef.h>
#include <stdlib.h>
#include <stdio.h>
#include <string.h>
#include <sys/types.h>
#include <sys/ioctl.h>
typedef uint8_t u8;
typedef uint16_t u16;
typedef uint32_t u32;
typedef uint64_t u64;
typedef uint8_t __u8;
typedef uint32_t __u32;
typedef int32_t __s32;
typedef uint64_t __u64;
#define __aligned_u64 __u64 __attribute__((aligned(8)))
#define ARRAY_SIZE(a) (sizeof(a)/sizeof((a)[0]))
#define GFP_KERNEL 0
#define mult_frac(x,n,d) (((x)/(d))*(n)+(((x)%(d))*(n))/(d))
#define SDE_MODE_DPMS_ON 0
#define SDE_MODE_DPMS_OFF 5
#define DSI_CMD_SET_MI_DIMMINGON 1
#define DSI_DISPLAY_MI_FPS 1
#define MIPI_DCS_SET_DISPLAY_BRIGHTNESS 0x51
struct mutex { bool held; };
static unsigned locks;
static void mutex_lock(struct mutex *m) { assert(m && !m->held); m->held=true; ++locks; }
static void mutex_unlock(struct mutex *m) { assert(m && m->held && locks); m->held=false; --locks; }
static int atomic_read(const int *n) { return *n; }
static void *kmalloc(size_t n,int g) { assert(g==GFP_KERNEL); return malloc(n); }
static void kfree(void *p) { free(p); }
'''

TYPES = r'''
struct mipi_dsi_device { unsigned channel; };
struct dsi_panel_cmd_set { unsigned count; };
struct mode_private { struct dsi_panel_cmd_set cmd_sets[2]; };
struct mode { struct mode_private *priv_info; };
struct dsi_panel {
    struct mutex panel_lock;
    struct { unsigned bl_max_level,brightness_max_level; bool bl_inverted_dbv; } bl_config;
    struct { bool doze,hbm_active; unsigned lhbm_nits; } mi;
    bool panel_initialized;
    int power_mode,esd_recovery_pending;
    struct mipi_dsi_device mipi_device;
    struct mode *cur_mode;
};
struct sde_kms { bool held,owned; };
struct msm_drm_private { struct sde_kms *kms; };
struct drm_device { struct msm_drm_private *dev_private; };
struct drm_connector { struct drm_device *dev; };
struct dsi_display {
    struct dsi_panel *panel;
    struct mutex display_lock;
    struct { struct mutex lock; unsigned state[3];
        struct { struct drm_connector *connector; bool initialized; unsigned brightness; } clone;
    } mi;
};
#define to_sde_kms(x) (x)
static struct sde_kms kms;
static struct dsi_display display;
static bool supported=true;
static int hardware_level=1234,dsi_error,command_error;
static unsigned reads,command_calls,dcs_calls;
static unsigned char payload[8];
static size_t payload_size;
static bool liuqin_backlight_supported(struct dsi_panel *p) { assert(p); return supported; }
static int liuqin_backlight_get(struct dsi_panel *p) { assert(p->panel_lock.held); ++reads; return hardware_level; }
static void sde_vm_lock(struct sde_kms *k) { assert(k && !k->held && !locks); k->held=true; }
static void sde_vm_unlock(struct sde_kms *k) { assert(k && k->held && !locks); k->held=false; }
static bool sde_vm_owns_hw(struct sde_kms *k) { assert(k->held); return k->owned; }
static int dsi_panel_tx_cmd_set(struct dsi_panel *p,int t) {
    assert(kms.held && display.display_lock.held && p->panel_lock.held);
    assert(t==DSI_CMD_SET_MI_DIMMINGON && p->cur_mode->priv_info->cmd_sets[t].count);
    ++command_calls; return command_error;
}
static ssize_t mipi_dsi_dcs_write_buffer(struct mipi_dsi_device *dev,const void *p,size_t n) {
    assert(dev && kms.held && display.display_lock.held && display.panel->panel_lock.held);
    assert(n<=sizeof(payload)); memcpy(payload,p,n); payload_size=n; ++dcs_calls;
    return dsi_error ? dsi_error : (ssize_t)n;
}
'''

CASES = r'''
int main(int argc,char **argv) {
    assert(argc==2);
    struct mode_private mp={.cmd_sets={{0},{4}}};
    struct mode mode={.priv_info=&mp};
    struct dsi_panel panel={.panel_initialized=true,.power_mode=SDE_MODE_DPMS_ON,.cur_mode=&mode,
        .bl_config={.bl_max_level=4095,.brightness_max_level=4095}};
    struct msm_drm_private priv={.kms=&kms}; struct drm_device drm={.dev_private=&priv};
    struct drm_connector conn={.dev=&drm};
    kms.owned=true; display.panel=&panel; display.mi.clone.connector=&conn;
    display.mi.clone.initialized=true; display.mi.clone.brightness=456;
    display.mi.state[DSI_DISPLAY_MI_FPS]=144;
    struct disp_feature_req req={.feature_id=DISP_FEATURE_HBM_BACKLIGHT,.feature_val=0x123};
    int r;
    if (!strcmp(argv[1],"features")) {
        for (unsigned f=0;f<128;f++) {
            if(f==DISP_FEATURE_DIMMING || f==DISP_FEATURE_HBM_BACKLIGHT) continue;
            req.feature_id=f; assert(mi_disp_ioctl_execute(&display,MI_DISP_IOCTL_SET_FEATURE,&req)==-EOPNOTSUPP);
        }
        req.feature_id=0; req.feature_val=0; assert(mi_disp_ioctl_execute(&display,MI_DISP_IOCTL_SET_FEATURE,&req)==-EOPNOTSUPP);
        req.feature_val=2; assert(mi_disp_ioctl_execute(&display,MI_DISP_IOCTL_SET_FEATURE,&req)==-EINVAL);
        req.feature_val=-1; assert(mi_disp_ioctl_execute(&display,MI_DISP_IOCTL_SET_FEATURE,&req)==-EINVAL);
        assert(!reads && !command_calls && !dcs_calls);
    } else if (!strcmp(argv[1],"payload")) {
        for(unsigned inverted=0;inverted<2;inverted++) for(unsigned v=0;v<=4095;v++) {
            req.feature_val=v; panel.bl_config.bl_inverted_dbv=inverted;
            assert(!mi_disp_ioctl_execute(&display,MI_DISP_IOCTL_SET_FEATURE,&req));
            assert(payload_size==3 && payload[0]==0x51);
            assert(payload[1]==(inverted ? v>>8 : v&255));
            assert(payload[2]==(inverted ? v&255 : v>>8));
        }
        req.feature_val=4096; assert(mi_disp_ioctl_execute(&display,MI_DISP_IOCTL_SET_FEATURE,&req)==-EINVAL);
        assert(!reads && !command_calls);
    } else if (!strcmp(argv[1],"dimming")) {
        req.feature_id=0; req.feature_val=1;
        assert(!mi_disp_ioctl_execute(&display,MI_DISP_IOCTL_SET_FEATURE,&req) && command_calls==1);
        mp.cmd_sets[1].count=0; assert(mi_disp_ioctl_execute(&display,MI_DISP_IOCTL_SET_FEATURE,&req)==-EOPNOTSUPP);
        mp.cmd_sets[1].count=4; panel.mi.hbm_active=true;
        assert(mi_disp_ioctl_execute(&display,MI_DISP_IOCTL_SET_FEATURE,&req)==-EBUSY);
        panel.mi.hbm_active=false; panel.mi.lhbm_nits=1000;
        assert(mi_disp_ioctl_execute(&display,MI_DISP_IOCTL_SET_FEATURE,&req)==-EBUSY);
        panel.mi.lhbm_nits=0; mode.priv_info=NULL;
        assert(mi_disp_ioctl_execute(&display,MI_DISP_IOCTL_SET_FEATURE,&req)==-ENODATA);
        assert(command_calls==1 && !dcs_calls);
    } else if (!strcmp(argv[1],"guards")) {
        for(unsigned f=0;f<2;f++) {
            req.feature_id=f ? 22 : 0; req.feature_val=1;
            req.tx_len=1; assert(mi_disp_ioctl_execute(&display,MI_DISP_IOCTL_SET_FEATURE,&req)==-EOPNOTSUPP); req.tx_len=0;
            req.rx_len=1; assert(mi_disp_ioctl_execute(&display,MI_DISP_IOCTL_SET_FEATURE,&req)==-EOPNOTSUPP); req.rx_len=0;
            req.base.flag=1; assert(mi_disp_ioctl_execute(&display,MI_DISP_IOCTL_SET_FEATURE,&req)==-EOPNOTSUPP); req.base.flag=0;
            supported=false; assert(mi_disp_ioctl_execute(&display,MI_DISP_IOCTL_SET_FEATURE,&req)==-EOPNOTSUPP); supported=true;
            kms.owned=false; assert(mi_disp_ioctl_execute(&display,MI_DISP_IOCTL_SET_FEATURE,&req)==-EAGAIN); kms.owned=true;
            panel.panel_initialized=false; assert(mi_disp_ioctl_execute(&display,MI_DISP_IOCTL_SET_FEATURE,&req)==-EHOSTDOWN); panel.panel_initialized=true;
            panel.power_mode=5; assert(mi_disp_ioctl_execute(&display,MI_DISP_IOCTL_SET_FEATURE,&req)==-EHOSTDOWN); panel.power_mode=0;
            panel.mi.doze=true; assert(mi_disp_ioctl_execute(&display,MI_DISP_IOCTL_SET_FEATURE,&req)==-EHOSTDOWN); panel.mi.doze=false;
            panel.esd_recovery_pending=1; assert(mi_disp_ioctl_execute(&display,MI_DISP_IOCTL_SET_FEATURE,&req)==-EAGAIN); panel.esd_recovery_pending=0;
            display.mi.clone.connector=NULL; assert(mi_disp_ioctl_execute(&display,MI_DISP_IOCTL_SET_FEATURE,&req)==-ENODEV); display.mi.clone.connector=&conn;
        }
        assert(!reads && !dcs_calls && !command_calls);
    } else if (!strcmp(argv[1],"bus-errors")) {
        int errors[]={-EIO,-ETIMEDOUT,-EAGAIN,-ENODEV};
        for(unsigned i=0;i<ARRAY_SIZE(errors);i++) {
            dsi_error=errors[i]; assert(mi_disp_ioctl_execute(&display,MI_DISP_IOCTL_SET_FEATURE,&req)==errors[i]);
            req.feature_id=0;req.feature_val=1; command_error=errors[i];
            assert(mi_disp_ioctl_execute(&display,MI_DISP_IOCTL_SET_FEATURE,&req)==errors[i]); req.feature_id=22;
        }
        assert(dcs_calls==4 && command_calls==4 && !reads);
    } else if (!strcmp(argv[1],"queries")) {
        struct disp_brightness_req br={.brightness=0xeeee,.brightness_clone=0xffff};
        assert(!mi_disp_ioctl_execute(&display,MI_DISP_IOCTL_GET_BRIGHTNESS,&br));
        assert(br.brightness==1234 && br.brightness_clone==456 && reads==1);
        hardware_level=-EIO; br.brightness=17;br.brightness_clone=18;
        assert(mi_disp_ioctl_execute(&display,MI_DISP_IOCTL_GET_BRIGHTNESS,&br)==-EIO && br.brightness==17 && br.brightness_clone==18);
        panel.bl_config.bl_max_level=0; assert(mi_disp_ioctl_execute(&display,MI_DISP_IOCTL_GET_BRIGHTNESS,&br)==-ENODATA);
        struct disp_fps_info fps={.fps=123}; assert(!mi_disp_ioctl_execute(&display,MI_DISP_IOCTL_GET_FPS,&fps) && fps.fps==144);
        display.mi.state[1]=0; assert(mi_disp_ioctl_execute(&display,MI_DISP_IOCTL_GET_FPS,&fps)==-ENODATA && fps.fps==144);
    } else if (!strcmp(argv[1],"invalid")) {
        assert(mi_disp_ioctl_execute(NULL,MI_DISP_IOCTL_SET_FEATURE,&req)==-EINVAL);
        assert(mi_disp_ioctl_execute(&display,MI_DISP_IOCTL_SET_FEATURE,NULL)==-EINVAL);
        for(unsigned i=2;i<32;i++) if(i!=6 && i!=11) {
            r=mi_disp_ioctl_execute(&display,_IO('D',i),&req); assert(r==-EOPNOTSUPP);
        }
    } else abort();
    assert(!locks && !kms.held && !display.display_lock.held && !panel.panel_lock.held);
    puts("ok");return 0;
}
'''


class LiuqinMiHardwareTests(NativeTest, unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        files = {"ioctl": DISPLAY / "msm/mi_disp/mi_disp_ioctl.c",
                 "uapi": DISPLAY / "include/uapi/display/drm/mi_disp.h",
                 "dcs": KERNEL / "drivers/gpu/drm/drm_mipi_dsi.c"}
        raw = {name: path.read_bytes() for name, path in files.items()}
        dcs = raw["dcs"].decode()
        body = PREAMBLE + without_includes(raw["uapi"].decode()) + TYPES
        for sig in ("ssize_t mipi_dsi_dcs_write(", "int mipi_dsi_dcs_set_display_brightness("):
            body += production_function(dcs, sig)
        body += without_includes(raw["ioctl"].decode()) + CASES
        cls.compile(body, "liuqin-mi-hardware-production-c-", extra_flags=("-fno-pie", "-no-pie"))
        PROVENANCE[cls.__name__] = {"source_sha256": {str(files[k]): hashlib.sha256(v).hexdigest() for k, v in raw.items()},
                                  "whole_ioctl_translation_unit": True, "kernel_dcs_helpers": True,
                                  "hardware_executed": False, "device_operations": False}


def case(name):
    def test(self):
        self.check(name)
    return test


for name in ("features", "payload", "dimming", "guards", "bus-errors", "queries", "invalid"):
    setattr(LiuqinMiHardwareTests, "test_" + name.replace("-", "_"), case(name))

if __name__ == "__main__":
    unittest.main()
