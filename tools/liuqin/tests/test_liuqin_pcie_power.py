#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-only
"""Production PCIe reset/GDSC/clock/PHY C with local failure-injection APIs."""
import unittest

from qseecom_test_support import NativeTest, production_function
from test_liuqin_pcie_resources import SOURCE

SHIM = r'''
#include <assert.h>
#include <errno.h>
#include <stdbool.h>
#include <stdint.h>
#include <stddef.h>
#include <stdio.h>
#include <string.h>
typedef uint32_t u32;
#define PCIE_DBG(...) ((void)0)
#define PCIE_DBG2(...) ((void)0)
#define PCIE_ERR(...) ((void)0)
#define PCIE_INFO(...) ((void)0)
#define MSM_PCIE_MAX_RESET 3
#define MSM_PCIE_MAX_PIPE_RESET 2
#define GEN1_SPEED 1
#define LINK_WIDTH_X1 1
#define PHY_STABILIZATION_DELAY_US_MIN 1
#define PHY_STABILIZATION_DELAY_US_MAX 2
#define REFCLK_STABILIZATION_DELAY_US_MIN 2
#define REFCLK_STABILIZATION_DELAY_US_MAX 3
#define PHY_READY_TIMEOUT_COUNT 4
#define MSM_PCIE_MAX_VREG 6
#define MSM_PCIE_GPIO_EP 2
#define RPMH_REGULATOR_LEVEL_RETENTION 16
#define RPMH_REGULATOR_LEVEL_MAX 65535
#define BIT(n) (1U << (n))
#define wmb() ((void)0)
struct device_node { bool legacy; };
struct device {struct device_node *of_node;int refs,id;};
struct platform_device {struct device dev;const char *name;};
struct regulator {int id,refs,voltage,load;};
struct clk {int id,refs,rate;struct clk *parent;};
struct reset_control {int id;bool asserted;};
struct msm_pcie_clk_info_t {struct clk *hdl;const char *name;u32 freq;bool suppressible,enabled;};
struct msm_pcie_reset_info_t {struct reset_control *hdl;const char *name;bool required;};
struct msm_pcie_vreg_info_t {struct regulator *hdl;char *name;u32 max_v,min_v,opt_mode;bool required;};
struct msm_pcie_gpio_info_t {char *name;int32_t num;bool out;u32 on,init;bool required;};
struct msm_pcie_phy_info_t {u32 offset,val,delay;};
struct msm_pcie_dev_t {
    struct platform_device *pdev;u32 rc_idx;
    struct regulator *gdsc_core,*gdsc_phy;
    struct msm_pcie_vreg_info_t vreg[6];
    struct msm_pcie_gpio_info_t gpio[3];
    struct device *gdsc_pd_core,*gdsc_pd_phy;
    struct msm_pcie_clk_info_t *clk,*pipe_clk;
    int num_clk,num_pipe_clk;
    struct clk *pipe_clk_mux,*pipe_clk_ext_src,*phy_aux_clk_mux,*ref_clk_src;
    struct msm_pcie_reset_info_t reset[3],pipe_reset[2];
    struct msm_pcie_phy_info_t *phy_sequence;int phy_len;
    unsigned char *phy;void *rumi;u32 phy_status_offset,phy_status_bit;
};
static int clock_error=-EIO,fail_rate=-1,fail_enable=-1,fail_parent;
static int prepare_calls,unprepare_calls,rate_calls,parent_calls,icc_calls,icc_error;
static int regulator_error=-EIO,fail_reg_enable=-1,fail_reg_disable=-1;
static int fail_voltage=-1,fail_load=-1,fail_unload=-1;
static int reg_enable_calls,reg_disable_calls,fail_pm_get,fail_pm_get_id=-1,fail_pm_put,pm_error=-EIO;
static int reset_error=-EIO,fail_assert=-1,fail_deassert=-1,reset_log[32],reset_calls;
static int delay_calls,phy_writes,phy_reads,phy_dumps;static bool phy_ready=true;
static int ep_gpio_calls,ep_gpio_number,ep_gpio_value;
static void gpio_set_value(int gpio,int value){assert(gpio>=0);ep_gpio_calls++;ep_gpio_number=gpio;ep_gpio_value=value;}
static bool of_property_present(struct device_node *n,const char *name)
{assert(!strcmp(name,"max-clock-frequency-hz"));return n->legacy;}
static int regulator_enable(struct regulator *r)
{reg_enable_calls++;if(r->id==fail_reg_enable)return regulator_error;r->refs++;return 0;}
static int regulator_disable(struct regulator *r)
{reg_disable_calls++;if(r->id==fail_reg_disable)return -EACCES;assert(r->refs>0);r->refs--;return 0;}
static int regulator_set_voltage(struct regulator*r,int min,int max)
{(void)max;if(r->id==fail_voltage)return regulator_error;r->voltage=min;return 0;}
static int regulator_set_load(struct regulator*r,int load)
{if(r->id==fail_load&&load)return regulator_error;if(r->id==fail_unload&&!load)return -EACCES;r->load=load;return 0;}
static int pm_runtime_resume_and_get(struct device *d)
{if(fail_pm_get||d->id==fail_pm_get_id)return pm_error;d->refs++;return 0;}
static int pm_runtime_put_sync(struct device *d)
{assert(d->refs>0);d->refs--;return fail_pm_put?-EACCES:0;}
static int clk_set_parent(struct clk *clk,struct clk *parent)
{parent_calls++;if(fail_parent){fail_parent=0;return clock_error;}clk->parent=parent;return 0;}
static int clk_set_rate(struct clk *clk,u32 rate)
{rate_calls++;if(clk->id==fail_rate)return clock_error;clk->rate=rate;return 0;}
static int clk_prepare_enable(struct clk *clk)
{prepare_calls++;if(clk->id==fail_enable)return clock_error;clk->refs++;return 0;}
static void clk_disable_unprepare(struct clk *clk)
{assert(clk->refs>0);unprepare_calls++;clk->refs--;}
static int msm_pcie_icc_vote(struct msm_pcie_dev_t *dev,int speed,int width,bool drv)
{assert(dev&&!drv);icc_calls++;if(speed&&width&&icc_error)return icc_error;return 0;}
static int reset_control_assert(struct reset_control *r)
{assert(reset_calls<32);reset_log[reset_calls++]=r->id*10+1;if(r->id==fail_assert)return reset_error;r->asserted=true;return 0;}
static int reset_control_deassert(struct reset_control *r)
{assert(reset_calls<32);reset_log[reset_calls++]=r->id*10+2;if(r->id==fail_deassert)return reset_error;r->asserted=false;return 0;}
static void usleep_range(unsigned low,unsigned high){assert(low<=high);delay_calls++;}
static u32 readl_relaxed(void *addr){assert(addr);phy_reads++;return phy_ready?0:64;}
static void msm_pcie_write_reg(void *base,u32 off,u32 val){assert(base);(void)off;(void)val;phy_writes++;}
static void pcie_phy_dump(struct msm_pcie_dev_t *dev){assert(dev);phy_dumps++;}
'''

CASES = r'''
int main(int argc,char **argv){assert(argc==2);const char *test=argv[1];int n;
 struct device_node node={.legacy=true};struct platform_device p={.dev={.of_node=&node},.name="pcie-power"};
 struct clk clk[5]={{.id=0},{.id=1},{.id=2},{.id=3},{.id=4}},mux={.id=10},ext={.id=11},xo={.id=12};
 struct msm_pcie_clk_info_t core[3]={{.hdl=&clk[0],.freq=19200000},{.hdl=&clk[1]},{.hdl=&clk[2]}},
  pipe[2]={{.hdl=&clk[3]},{.hdl=&clk[4]}};
 struct reset_control resets[3]={{.id=0},{.id=1},{.id=2}};
 struct regulator rails[2]={{.id=0},{.id=1}};struct device domains[2]={{.id=0},{.id=1}};
 unsigned char ram[64]={0};struct msm_pcie_dev_t d={.pdev=&p,.clk=core,.num_clk=3,.pipe_clk=pipe,.num_pipe_clk=2,
 .pipe_clk_mux=&mux,.pipe_clk_ext_src=&ext,.ref_clk_src=&xo,.phy=ram,.phy_status_bit=6};
 for(int i=0;i<3;i++)d.reset[i].hdl=&resets[i];d.pipe_reset[0].hdl=&resets[0];
 if(!strcmp(test,"stock-reset-order")){assert(!msm_pcie_core_phy_reset(&d)&&reset_calls==6&&delay_calls==3);int order[]={1,2,11,12,21,22};assert(!memcmp(order,reset_log,sizeof(order)));}
 else if(!strcmp(test,"modern-reset-order")){node.legacy=false;assert(!msm_pcie_core_phy_reset(&d));int order[]={1,11,21,22,12,2};assert(!memcmp(order,reset_log,sizeof(order))&&delay_calls==2);}
 else if(sscanf(test,"reset-assert-%d",&n)==1){fail_assert=n;assert(msm_pcie_core_phy_reset(&d)==-EIO&&reset_calls==n*2+1);}
 else if(sscanf(test,"reset-deassert-%d",&n)==1){fail_deassert=n;assert(msm_pcie_core_phy_reset(&d)==-EIO&&reset_calls==n*2+2);}
 else if(!strcmp(test,"clock-parent-error")){fail_parent=1;assert(msm_pcie_clk_init(&d)==-EIO&&!prepare_calls&&!icc_calls);}
 else if(!strcmp(test,"clock-icc-error")){icc_error=-ERANGE;assert(msm_pcie_clk_init(&d)==-ERANGE&&!prepare_calls&&mux.parent==&xo);}
 else if(!strcmp(test,"clock-rate-error")){fail_rate=0;assert(msm_pcie_clk_init(&d)==-EIO&&!prepare_calls&&mux.parent==&xo);}
 else if(sscanf(test,"clock-enable-%d",&n)==1){fail_enable=n;assert(msm_pcie_clk_init(&d)==-EIO&&unprepare_calls==n&&mux.parent==&xo);for(int i=0;i<3;i++)assert(!clk[i].refs&&!core[i].enabled);}
 else if(!strcmp(test,"clock-cycle")){assert(!msm_pcie_clk_init(&d)&&prepare_calls==3&&mux.parent==&ext);assert(!msm_pcie_clk_init(&d)&&prepare_calls==3);msm_pcie_clk_deinit(&d);msm_pcie_clk_deinit(&d);assert(unprepare_calls==3&&mux.parent==&xo);}
 else if(!strcmp(test,"pipe-partial-error")){fail_enable=4;assert(msm_pcie_pipe_clk_init(&d)==-EIO&&unprepare_calls==1);msm_pcie_pipe_clk_deinit(&d);assert(unprepare_calls==1&&!clk[3].refs&&!pipe[0].enabled);}
 else if(!strcmp(test,"pipe-cycle")){assert(!msm_pcie_pipe_clk_init(&d));assert(!msm_pcie_pipe_clk_init(&d)&&prepare_calls==2);msm_pcie_pipe_clk_deinit(&d);msm_pcie_pipe_clk_deinit(&d);assert(unprepare_calls==2);}
 else if(!strcmp(test,"phy-clock-error")){fail_enable=3;assert(pcie_phy_init(&d)==-EIO&&!reset_calls&&!phy_reads);msm_pcie_pipe_clk_deinit(&d);assert(!unprepare_calls);}
 else if(!strcmp(test,"phy-reset-error")){fail_assert=0;assert(pcie_phy_init(&d)==-EIO&&reset_calls==1&&!phy_reads);msm_pcie_pipe_clk_deinit(&d);assert(unprepare_calls==2);}
 else if(!strcmp(test,"phy-real-timeout")){phy_ready=false;assert(pcie_phy_init(&d)==-ENODEV&&phy_dumps==1&&phy_reads==5);msm_pcie_pipe_clk_deinit(&d);}
 else if(!strcmp(test,"phy-success")){assert(!pcie_phy_init(&d)&&phy_reads==2&&reset_calls==2);msm_pcie_pipe_clk_deinit(&d);}
 else if(!strcmp(test,"single-gdsc-enable")){d.gdsc_core=&rails[0];assert(!msm_pcie_reg_gdsc_init(&d)&&reg_enable_calls==1&&rails[0].refs==1);assert(!msm_pcie_reg_gdsc_deinit(&d)&&!rails[0].refs);}
 else if(!strcmp(test,"gdsc-core-error")){d.gdsc_core=&rails[0];fail_reg_enable=0;assert(msm_pcie_reg_gdsc_init(&d)==-EIO&&!rails[0].refs&&!reg_disable_calls);}
 else if(!strcmp(test,"gdsc-phy-error-preserved")){d.gdsc_core=&rails[0];d.gdsc_phy=&rails[1];fail_reg_enable=1;assert(msm_pcie_reg_gdsc_init(&d)==-EIO&&!rails[0].refs&&!rails[1].refs&&reg_disable_calls==1);}
 else if(!strcmp(test,"gdsc-rollback-error-not-success")){d.gdsc_core=&rails[0];d.gdsc_phy=&rails[1];fail_reg_enable=1;fail_reg_disable=0;assert(msm_pcie_reg_gdsc_init(&d)==-EIO&&rails[0].refs==1);}
 else if(!strcmp(test,"genpd-negative-error")){d.gdsc_pd_core=&domains[0];fail_pm_get=1;assert(msm_pcie_genpd_gdsc_init(&d)==-EIO&&!domains[0].refs);}
 else if(!strcmp(test,"genpd-success")){d.gdsc_pd_core=&domains[0];assert(!msm_pcie_genpd_gdsc_init(&d)&&domains[0].refs==1);}
 else if(!strcmp(test,"genpd-phy-error-preserved")){d.gdsc_pd_core=&domains[0];d.gdsc_pd_phy=&domains[1];fail_pm_get_id=1;assert(msm_pcie_genpd_gdsc_init(&d)==-EIO&&!domains[0].refs&&!domains[1].refs);}
 else if(!strcmp(test,"genpd-rollback-error-preserved")){d.gdsc_pd_core=&domains[0];d.gdsc_pd_phy=&domains[1];fail_pm_get_id=1;fail_pm_put=1;assert(msm_pcie_genpd_gdsc_init(&d)==-EIO&&!domains[0].refs);}
 else if(!strcmp(test,"rail-enable-original-error")){d.vreg[0]=(struct msm_pcie_vreg_info_t){.hdl=&rails[0],.name="vreg-1p8",.min_v=1200000,.max_v=1200000,.opt_mode=18000};d.vreg[1]=(struct msm_pcie_vreg_info_t){.hdl=&rails[1],.name="vreg-0p9",.opt_mode=100};fail_reg_enable=1;assert(msm_pcie_vreg_init(&d)==-EIO&&reg_disable_calls==1&&!rails[0].refs);}
 else if(!strcmp(test,"rail-unwind-error-does-not-replace-primary")){d.vreg[0]=(struct msm_pcie_vreg_info_t){.hdl=&rails[0],.name="vreg-1p8",.opt_mode=18000};d.vreg[1]=(struct msm_pcie_vreg_info_t){.hdl=&rails[1],.name="vreg-0p9"};fail_reg_enable=1;fail_unload=0;assert(msm_pcie_vreg_init(&d)==-EIO&&reg_disable_calls==1&&!rails[0].refs);}
 else if(!strcmp(test,"optional-ep-absent-no-gpio")){d.gpio[2].num=-EINVAL;msm_pcie_set_ep_enable(&d,true);msm_pcie_set_ep_enable(&d,false);assert(!ep_gpio_calls);}
 else if(!strcmp(test,"valid-ep-gpio-zero")){d.gpio[2].num=0;d.gpio[2].on=1;msm_pcie_set_ep_enable(&d,true);assert(ep_gpio_number==0&&ep_gpio_value==1);msm_pcie_set_ep_enable(&d,false);assert(ep_gpio_calls==2&&ep_gpio_value==0);}
 else assert(0);
 puts("ok");return 0;}
'''


class PciePowerTests(NativeTest, unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        text = SOURCE.read_text()
        functions = (
            'static void msm_pcie_set_ep_enable(',
            'static int msm_pcie_vreg_init(',
            'static int msm_pcie_genpd_gdsc_init(', 'static int msm_pcie_reg_gdsc_init(',
            'static int msm_pcie_reg_gdsc_deinit(', 'static int msm_pcie_core_phy_reset(',
            'static int msm_pcie_clk_init(', 'static void msm_pcie_clk_deinit(',
            'static int msm_pcie_pipe_reset(', 'static int msm_pcie_pipe_clk_init(',
            'static void msm_pcie_pipe_clk_deinit(', 'static bool pcie_phy_is_ready(',
            'static int pcie_phy_init(',
        )
        cls.compile(SHIM + ''.join(production_function(text, signature) for signature in functions) + CASES,
                    'liuqin-pcie-power-', extra_flags=('-fno-pie', '-no-pie'))


class PcieTransitionSourceGuards(unittest.TestCase):
    def test_drv_handoff_keeps_clock_vote_tracking_in_both_directions(self):
        text = SOURCE.read_text()
        resume = production_function(text, 'static int msm_pcie_drv_resume(')
        suspend = production_function(text, 'static int msm_pcie_drv_suspend(')
        self.assertEqual(resume.count('clk_info->enabled = true;'), 2)
        self.assertEqual(suspend.count('clk_info->enabled = false;'), 2)
        self.assertEqual(resume.count('!clk_info->suppressible && !clk_info->enabled'), 2)
        self.assertEqual(suspend.count('!clk_info->suppressible && clk_info->enabled'), 2)

    def test_original_bounded_phy_wait_not_extended(self):
        text = SOURCE.read_text()
        body = production_function(text, 'static int pcie_phy_init(')
        self.assertIn('retries < PHY_READY_TIMEOUT_COUNT', body)
        self.assertIn('if (!pcie_phy_is_ready(dev))', body)
        self.assertIn('return -ENODEV;', body)


NAMES = (
    'stock-reset-order', 'modern-reset-order', 'clock-parent-error', 'clock-icc-error',
    'clock-rate-error', 'clock-cycle', 'pipe-partial-error', 'pipe-cycle',
    'phy-clock-error', 'phy-reset-error', 'phy-real-timeout', 'phy-success',
    'single-gdsc-enable', 'gdsc-core-error', 'gdsc-phy-error-preserved',
    'gdsc-rollback-error-not-success', 'genpd-negative-error', 'genpd-success', 'rail-enable-original-error',
    'genpd-phy-error-preserved', 'genpd-rollback-error-preserved',
    'rail-unwind-error-does-not-replace-primary',
    'optional-ep-absent-no-gpio', 'valid-ep-gpio-zero',
) + tuple(f'{kind}-{n}' for kind in ('reset-assert', 'reset-deassert', 'clock-enable') for n in range(3))
for _case in NAMES:
    setattr(PciePowerTests, 'test_' + _case.replace('-', '_'), lambda self, case=_case: self.check(case))

if __name__ == '__main__':
    unittest.main()
