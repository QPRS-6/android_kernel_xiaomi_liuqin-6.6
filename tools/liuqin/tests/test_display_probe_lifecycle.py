#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-only
"""Faultable production display resource/bind lifetime, no real rail toggles.

The compiled C is extracted without replacing its control flow. Peripheral
calls model ownership and report errors; this is not a TDDI/ReK hardware test.
"""
import hashlib
import unittest

from qseecom_test_support import KERNEL, NativeTest, production_function

SOURCE = KERNEL.parent / "android_kernel_xiaomi_sm8450-modules-6.6/qcom/opensource/display-drivers/msm/dsi/dsi_display.c"
PROVENANCE = {}

PREAMBLE = r'''
#include <assert.h>
#include <errno.h>
#include <stdbool.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <stddef.h>
#define EPROBE_DEFER 517
#define ERR_PTR(e) ((void *)(intptr_t)(e))
#define IS_ERR(p) ((uintptr_t)(p)>=(uintptr_t)-4095)
#define IS_ERR_OR_NULL(p) (!(p) || IS_ERR(p))
#define PTR_ERR(p) ((int)(intptr_t)(p))
#define DSI_ERR(...) ((void)0)
#define DSI_INFO(...) ((void)0)
#define DSI_DEBUG(...) ((void)0)
#define display_for_each_ctrl(i,d) for ((i)=0; (i)<(int)(d)->ctrl_count; (i)++)
#define MAX_STRING_LEN 32
struct mutex { bool held; };
static void mutex_init(struct mutex *m) { assert(!m->held); }
static void mutex_lock(struct mutex *m) { assert(m && !m->held);m->held=true; }
static void mutex_unlock(struct mutex *m) { assert(m && m->held);m->held=false; }
struct clk_ctrl_cb { void *priv; void *dsi_clk_cb; };
struct dsi_core_clk_info { void *drm; };
struct dsi_link_hs_clk_info { int unused; };
struct dsi_link_lp_clk_info { int unused; };
struct device { void *data; };
struct platform_device { struct device dev; };
struct node { const char *name,*full_name; };
struct ctrl {
    unsigned ref; bool driver; void *post_cmd_tx_workq,*drm_dev;
    struct clk_ctrl_cb clk_cb;
    int horiz_index,cell_index,clk_freq;
    struct { struct dsi_core_clk_info core_clks; struct dsi_link_hs_clk_info hs_link_clks;
        struct dsi_link_lp_clk_info lp_link_clks; } clk_info;
};
struct phy {
    unsigned ref; bool driver; const char *name;
    struct clk_ctrl_cb clk_cb;
    struct { int force_clk_lane_hs,phy_type; struct { int enabled,num_sublinks,lanes_per_sublink; } split_link; } cfg;
};
struct dsi_display_ctrl { struct ctrl *ctrl; struct phy *phy; struct ctrl *ctrl_of_node; struct phy *phy_of_node; };
struct dsi_host_common_cfg { bool ext_bridge_mode; int force_hs_clk_lane,phy_type; struct { int enabled,num_sublinks,lanes_per_sublink; } split_link; };
struct dsi_panel {
    const char *name; bool live,driver,te_using_watchdog_timer;
    struct dsi_host_common_cfg host_config;
    struct { bool dyn_clk_support; } dyn_clk_caps;
    int panel_mode,power_info;
};
#define DSI_OP_VIDEO_MODE 0
#define msm_dsi_phy phy
struct mipi_host { bool registered; };
struct dsi_display {
    struct mutex display_lock;
    struct platform_device *pdev;
    struct node *panel_node;
    void *fw,*parser_node,*root,*drm_dev,*clk_mngr,*dsi_clk_handle,*mdp_clk_handle,*post_cmd_tx_workq;
    const char *name,*display_type;
    struct dsi_panel *panel;
    struct dsi_display_ctrl ctrl[2];
    unsigned ctrl_count,clk_master_idx;
    bool trusted_vm_env,is_active,hw_ownership,sw_te_using_wd;
    unsigned ext_bridge_cnt;
    struct { struct node *node_of; } ext_bridge[2];
    int cmdline_topology,clkrate_change_pending,cached_clk_rate;
    struct mipi_host host;
};
struct drm_device { int unused; };
struct dsi_clk_info {
    struct dsi_core_clk_info c_clks[2];
    struct dsi_link_hs_clk_info l_hs_clks[2];
    struct dsi_link_lp_clk_info l_lp_clks[2];
    int ctrl_index[2]; void *pre_clkoff_cb,*pre_clkon_cb,*post_clkoff_cb,*post_clkon_cb,*phy_config_cb,*phy_pll_toggle_cb,*priv_data;
    unsigned master_ndx,dsi_ctrl_count; char name[MAX_STRING_LEN];
};
struct msm_vm_ops { void *vm_get_io_resources,*vm_pre_hw_release,*vm_post_hw_acquire; };
static unsigned calls,fail_at,cleanup_error,manager_live,client_live,ctrl_puts,phy_puts,panel_puts;
static unsigned rail_on,rail_off,mi_init,mi_deinit,dbg_live,vm_registered;
static int ready_error,component_error;
static bool m81=true;
static struct ctrl ctrls[2]; static struct phy phys[2]; static struct dsi_panel panel;
static unsigned failcall(void) { return ++calls==fail_at; }
static void atomic_set(int *p,int v) { *p=v; }
static void *dev_get_drvdata(struct device *d) { return d->data; }
static void *platform_get_drvdata(struct platform_device *p) { return p->dev.data; }
#define to_platform_device(p) ((struct platform_device *)(p))
static struct ctrl *dsi_ctrl_get(struct ctrl *c) { if(failcall())return ERR_PTR(-EPROBE_DEFER);assert(!c->ref);++c->ref;return c; }
static struct phy *dsi_phy_get(struct phy *p) { if(failcall())return ERR_PTR(-EPROBE_DEFER);assert(!p->ref);++p->ref;return p; }
static void dsi_ctrl_put(struct ctrl *c) { assert(c && c->ref==1 && !c->driver);--c->ref;++ctrl_puts; }
static void dsi_phy_put(struct phy *p) { assert(p && p->ref==1 && !p->driver);--p->ref;++phy_puts; }
static struct dsi_panel *dsi_panel_get(struct device *dev,struct node *n,void *p,const char *t,int topo,bool vm) {
    (void)dev;(void)n;(void)p;(void)t;(void)topo;(void)vm;
    if(failcall())return ERR_PTR(-ENOMEM);
    assert(!panel.live);panel.live=true;return &panel;
}
static void dsi_panel_put(struct dsi_panel *p) { assert(p && p->live && !p->driver);p->live=false;++panel_puts; }
static bool liuqin_backlight_supported(struct dsi_panel *p) { assert(p);return m81; }
static int liuqin_backlight_ready(struct dsi_panel *p) { assert(p->live);return ready_error; }
static bool dsi_display_validate_panel_resources(struct dsi_display *d) { assert(d->panel->live);return !failcall(); }
static void dsi_phy_pll_parse_dfps_data(struct phy *p) { assert(p); }
static int dsi_display_parse_lane_map(struct dsi_display *d) { assert(d->panel->live);return failcall()?-EINVAL:0; }
static int dsi_display_clocks_init(struct dsi_display *d) { assert(d->panel->live);return failcall()?-EIO:0; }
static void dsi_display_mi_init(struct dsi_display *d) { assert(d->panel->live);++mi_init; }
static void dsi_display_mi_deinit(struct dsi_display *d) { assert(d->panel->live);++mi_deinit; }
static void *of_drm_find_bridge(struct node *n) { return n; }
static int dsi_display_validate_split_link(struct dsi_display *d) { assert(d);return failcall()?-EINVAL:0; }
static int dsi_display_debugfs_init(struct dsi_display *d) { if(failcall())return -ENOMEM;assert(!dbg_live);++dbg_live;d->root=&dbg_live;return 0; }
static int dsi_display_debugfs_deinit(struct dsi_display *d) { if(d->root){assert(dbg_live);--dbg_live;d->root=NULL;}return 0; }
static int dsi_ctrl_drv_init(struct ctrl *c,void *r) { assert(c->ref && r);if(failcall())return -EIO;assert(!c->driver);c->driver=true;return 0; }
static int dsi_phy_drv_init(struct phy *p) { assert(p->ref);if(failcall())return -EIO;assert(!p->driver);p->driver=true;return 0; }
static int dsi_ctrl_drv_deinit(struct ctrl *c) { assert(c->driver);c->driver=false;return cleanup_error?-EIO:0; }
static int dsi_phy_drv_deinit(struct phy *p) { assert(p->driver);p->driver=false;return cleanup_error?-EIO:0; }
static void *dsi_display_clk_mngr_register(struct dsi_clk_info *i) { assert(i);if(failcall())return ERR_PTR(-ENOMEM);assert(!manager_live);manager_live=1;return &manager_live; }
static void *dsi_register_clk_handle(void *m,char *name) { assert(m && name);if(failcall())return ERR_PTR(-ENOMEM);return (void *)(uintptr_t)(100+ ++client_live); }
static int dsi_deregister_clk_handle(void *h) { assert(h && client_live);if(cleanup_error)return -EIO;--client_live;return 0; }
static int dsi_display_clk_mngr_deregister(void *m) { assert(m && manager_live);manager_live=client_live=0;return cleanup_error?-EIO:0; }
static int dsi_ctrl_clk_cb_register(struct ctrl *c,struct clk_ctrl_cb *b) { if(failcall())return -EINVAL;c->clk_cb=*b;return 0; }
static int dsi_phy_clk_cb_register(struct phy *p,struct clk_ctrl_cb *b) { if(failcall())return -EINVAL;p->clk_cb=*b;return 0; }
static void dsi_display_update_byte_intf_div(struct dsi_display *d) { assert(d); }
static int dsi_display_mipi_host_init(struct dsi_display *d) { if(failcall())return -EIO;assert(!d->host.registered);d->host.registered=true;return 0; }
static int dsi_display_mipi_host_deinit(struct dsi_display *d) { assert(d->host.registered);d->host.registered=false;return cleanup_error?-EIO:0; }
static int dsi_panel_drv_init(struct dsi_panel *p,struct mipi_host *h) { assert(p->live && h->registered);if(failcall())return -EIO;assert(!p->driver);p->driver=true;return 0; }
static int dsi_panel_drv_deinit(struct dsi_panel *p) { assert(p->driver);p->driver=false;return cleanup_error?-EIO:0; }
static int dsi_phy_set_clk_freq(struct phy *p,int *f) { assert(p && f);return failcall()?-EIO:0; }
static void msm_register_vm_event(struct device *m,struct device *d,struct msm_vm_ops *o,void *p) { assert(m && d && o && p);++vm_registered; }
static int _dsi_display_dev_init(struct dsi_display *);
static int component_add(struct device *,const void *);
static int dsi_pwr_enable_regulator(int *p,bool on) { assert(p);if(on)++rail_on;else ++rail_off;return 0; }
static const int dsi_display_comp_ops;
static int cb;
#define dsi_pre_clkoff_cb (&cb)
#define dsi_pre_clkon_cb (&cb)
#define dsi_post_clkoff_cb (&cb)
#define dsi_post_clkon_cb (&cb)
#define dsi_display_phy_configure (&cb)
#define dsi_display_phy_pll_toggle (&cb)
#define dsi_display_clk_ctrl_cb (&cb)
#define dsi_display_get_io_resources (&cb)
#define dsi_display_pre_release (&cb)
#define dsi_display_pre_acquire (&cb)
'''

CASES = r'''
static int _dsi_display_dev_init(struct dsi_display *d) { return dsi_display_res_init(d); }
static struct device master; static struct drm_device drm;
static int component_add(struct device *dev,const void *ops) {
    assert(ops && rail_on); if(component_error)return component_error;
    return dsi_display_bind(dev,&master,NULL);
}
static void reset(struct dsi_display *d,struct platform_device *p) {
    memset(ctrls,0,sizeof(ctrls));memset(phys,0,sizeof(phys));memset(&panel,0,sizeof(panel));
    memset(d,0,sizeof(*d)); panel.name="M81";d->pdev=p;d->ctrl_count=2;d->panel_node=(struct node *)&(struct node){0};
    static struct node node={.name="M81",.full_name="M81"};d->panel_node=&node;d->name="M81";d->display_type="primary";
    for(unsigned i=0;i<2;i++){d->ctrl[i].ctrl_of_node=&ctrls[i];d->ctrl[i].phy_of_node=&phys[i];}
    p->dev.data=d; master.data=&drm;
    calls=fail_at=cleanup_error=manager_live=client_live=ctrl_puts=phy_puts=panel_puts=0;
    rail_on=rail_off=mi_init=mi_deinit=dbg_live=vm_registered=0;ready_error=component_error=0;m81=true;
}
static void clean(struct dsi_display *d) {
    assert(!d->display_lock.held && !manager_live && !client_live && !dbg_live && !d->host.registered);
    assert(!panel.live && !panel.driver);
    for(unsigned i=0;i<2;i++)assert(!ctrls[i].ref && !phys[i].ref && !ctrls[i].driver && !phys[i].driver);
}
int main(int argc,char **argv) {
    assert(argc==2);struct dsi_display d;struct platform_device p;reset(&d,&p);
    if(!strcmp(argv[1],"defer-no-rail")) {
        ready_error=-EPROBE_DEFER;assert(dsi_display_init(&d)==-EPROBE_DEFER);
        assert(!rail_on && !rail_off && !mi_init && ctrl_puts==2 && phy_puts==2 && panel_puts==1);clean(&d);
        reset(&d,&p);assert(!dsi_display_init(&d));assert(rail_on==1 && !rail_off && vm_registered==1);
        dsi_display_bind_cleanup(&d,2,true,true);dsi_display_res_deinit(&d);clean(&d);
    } else if(!strcmp(argv[1],"resource-faults")) {
        for(unsigned n=1;n<=8;n++){reset(&d,&p);fail_at=n;assert(dsi_display_res_init(&d));clean(&d);}
        reset(&d,&p);assert(!dsi_display_res_init(&d));assert(mi_init==1);dsi_display_res_deinit(&d);clean(&d);
        dsi_display_res_deinit(&d);clean(&d);assert(ctrl_puts==2 && phy_puts==2 && panel_puts==1 && mi_deinit==1);
    } else if(!strcmp(argv[1],"bind-faults")) {
        /* Eighteen initially estimated stages include two non-failing hooks;
         * faultable init calls actually total fifteen. Every one is reached.
         */
        for(unsigned n=1;n<=15;n++)for(unsigned cleanup=0;cleanup<2;cleanup++){
            reset(&d,&p);assert(!dsi_display_res_init(&d));calls=0;fail_at=n;cleanup_error=cleanup;
            assert(dsi_display_bind(&p.dev,&master,NULL));
            assert(calls==n);
            assert(ctrl_puts==0 && phy_puts==0 && panel.live && !panel.driver);
            dsi_display_res_deinit(&d);clean(&d);assert(ctrl_puts==2 && phy_puts==2);
        }
    } else if(!strcmp(argv[1],"component-faults")) {
        for(int e=0;e<2;e++){
            reset(&d,&p);component_error=e?-EPROBE_DEFER:-ENOMEM;assert(dsi_display_init(&d)==component_error);
            assert(rail_on==1 && rail_off==1 && ctrl_puts==2 && phy_puts==2);clean(&d);
        }
    } else if(!strcmp(argv[1],"bind-provider-disappeared")) {
        assert(!dsi_display_res_init(&d));ready_error=-EPROBE_DEFER;calls=0;
        assert(dsi_display_bind(&p.dev,&master,NULL)==-EPROBE_DEFER && !calls && !dbg_live);
        dsi_display_res_deinit(&d);clean(&d);
    } else abort();
    puts("ok");return 0;
}
'''


class DisplayProbeLifecycleTests(NativeTest, unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        raw = SOURCE.read_bytes()
        text = raw.decode()
        signatures = ("static int dsi_display_res_init(", "static int dsi_display_res_deinit(",
                      "static void dsi_display_bind_cleanup(", "static int dsi_display_bind(",
                      "static int dsi_display_init(")
        body = PREAMBLE + "\n".join(production_function(text, sig) for sig in signatures) + CASES
        cls.compile(body, "display-probe-lifetime-production-c-", extra_flags=("-fno-pie", "-no-pie"))
        PROVENANCE[cls.__name__] = {"source_sha256": {str(SOURCE): hashlib.sha256(raw).hexdigest()},
                                  "compiled_functions": list(signatures), "device_operations": False,
                                  "hardware_executed": False, "real_driver_core_concurrency": False}
        cls.text = text

    def test_defer_no_rail_then_reprobe(self):
        self.check("defer-no-rail")

    def test_every_resource_fault_has_single_cleanup_owner(self):
        self.check("resource-faults")

    def test_every_bind_fault_leaves_probe_references_for_resource_cleanup(self):
        self.check("bind-faults")

    def test_component_failure_balances_vote_and_refs(self):
        self.check("component-faults")

    def test_bind_revalidates_actual_provider(self):
        self.check("bind-provider-disappeared")

    def test_char_operations_drain_before_display_lock(self):
        for sig in ("static int _dsi_display_dev_deinit(", "static void dsi_display_unbind("):
            body = production_function(self.text, sig)
            self.assertLess(body.index("dsi_display_clone_disconnect(display);"),
                            body.index("mutex_lock(&display->display_lock);"))
        cleanup = production_function(self.text, "static void dsi_display_bind_cleanup(")
        self.assertNotIn("dsi_ctrl_put(", cleanup)
        self.assertNotIn("dsi_phy_put(", cleanup)

if __name__ == "__main__":
    unittest.main()
