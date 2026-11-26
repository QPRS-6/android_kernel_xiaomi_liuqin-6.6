# SPDX-License-Identifier: GPL-2.0-only
"""RAM resources for executing production M81 ESD and DDIC command functions."""
from pathlib import Path

KERNEL = Path(__file__).resolve().parents[3]
DISPLAY = KERNEL.parent / 'android_kernel_xiaomi_sm8450-modules-6.6/qcom/opensource/display-drivers/msm'

SHIM = r'''
#include <assert.h>
#include <errno.h>
#include <stdbool.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
typedef uint32_t u32;
typedef uint64_t u64;
typedef uint8_t u8;
#define ARRAY_SIZE(v) (sizeof(v)/sizeof((v)[0]))
#define BIT(n) (1U<<(n))
#define IRQF_TRIGGER_RISING 1
#define IRQF_TRIGGER_FALLING 2
#define IRQF_TRIGGER_HIGH 4
#define IRQF_TRIGGER_LOW 8
#define IRQF_TRIGGER_MASK 15
#define IRQF_ONESHOT 0x2000
#define IRQF_NO_AUTOEN 0x80000
#define GPIOF_IN 1
#define EPROBE_DEFER 517
#define DSI_OP_VIDEO_MODE 1
#define DSI_OP_CMD_MODE 2
#define DRM_MODE_CONNECTOR_DSI 16
#define DRM_EVENT_PANEL_DEAD 0x80000006
#define SDE_MODE_DPMS_ON 0
#define SDE_MODE_DPMS_LP1 1
#define SDE_MODE_DPMS_LP2 2
#define IRQ_HANDLED 1
typedef int irqreturn_t;
typedef struct {int v;} atomic_t;
static int atomic_read(atomic_t *p) {return p->v;}
static void atomic_set(atomic_t *p,int v) {p->v=v;}
struct mutex {bool locked;};
static void mutex_lock(struct mutex *m) {assert(!m->locked);m->locked=true;}
static void mutex_unlock(struct mutex *m) {assert(m->locked);m->locked=false;}
#define lockdep_assert_held(m) assert((m)->locked)
static void info_log(const char *fmt,...) {(void)fmt;}
#define DSI_ERR info_log
#define SDE_ERROR info_log
struct device {int id;};
struct device_node {u64 id;bool main,second;u32 flags[2];int args[2],pin[2],parse_error[2],lookup_error[2];};
struct of_phandle_args {struct device_node *np;int args_count;u32 args[8];};
struct dsi_parser_utils {struct device_node *data;bool (*read_bool)(struct device_node *,const char *);};
struct dsi_panel_mi {
 int esd_gpio,esd_gpio_second,esd_irq,esd_irq_second;
 u32 esd_irq_flags,esd_irq_flags_second;
 bool esd_irq_registered,esd_irq_second_registered,esd_irq_enabled,esd_irq_second_enabled;
 bool esd_irq_wake_enabled,esd_irq_second_wake_enabled,esd_teardown,esd_ignore_in_doze,initialized;
 struct device *esd_irq_dev;void *esd_irq_data;
 u32 pen_fps;
};
struct dsi_panel_cmd_set {unsigned count;};
struct dsi_display_mode_priv_info {struct dsi_panel_cmd_set cmd_sets[128];};
struct dsi_display_mode {struct {u32 refresh_rate;}timing;struct dsi_display_mode_priv_info *priv_info;};
struct dsi_panel {struct dsi_parser_utils utils;struct dsi_panel_mi mi;struct device *parent;
 struct mutex panel_lock;bool panel_initialized;atomic_t esd_recovery_pending;int panel_mode,power_mode;
 struct dsi_display_mode *cur_mode;const char *name;};
struct drm_event {u32 type,length;};
struct drm_encoder {int id;};
struct drm_device {struct device *dev;};
struct drm_connector {struct {int id;}base;struct drm_device *dev;};
struct dsi_display {struct dsi_panel *panel;const char *display_type;};
struct sde_connector {struct dsi_display *display;struct drm_connector base;struct drm_encoder *encoder;
 int connector_type;bool panel_dead;};
static unsigned calls_request,calls_free,calls_enable,calls_disable,calls_wake_on,calls_wake_off,raw_reads;
static unsigned events,recovery_notifications,parse_refs,first_count,second_count;
static int fail_request=-1,fail_gpio=-1,fail_irq=-1,fail_wake_on=-1,fail_wake_off=-1,tx_error,raw_level=1;
static bool pins_owned[2048],requested[2048],enabled[2048],wakes[2048];
static int depths[2048],irq_map[2048];
static void *owners[2048];
static unsigned tx_calls,tx_type,batch_reads,gamma_calls;
static int index_of(const char *property) {return strstr(property,"second")?1:0;}
static bool read_bool(struct device_node *n,const char *prop) {(void)n;assert(!strcmp(prop,"mi,panel-ignore-esd-in-aod"));return false;}
static const void *of_find_property(struct device_node *n,const char *prop,int *len)
{(void)len;return (index_of(prop)?n->second:n->main)?n:NULL;}
static int of_parse_phandle_with_args_map(struct device_node *n,const char *prop,const char *cells,int idx,struct of_phandle_args *out)
{assert(!strcmp(cells,"gpio")&&!idx);int i=index_of(prop);if(n->parse_error[i])return n->parse_error[i];
 out->np=n;out->args_count=n->args[i];out->args[0]=i?116:20;out->args[1]=n->flags[i];parse_refs++;return 0;}
static void of_node_put(struct device_node *n) {assert(n&&parse_refs);parse_refs--;}
static int of_get_named_gpio(struct device_node *n,const char *prop,int idx)
{assert(!idx);int i=index_of(prop);return n->lookup_error[i]?n->lookup_error[i]:n->pin[i];}
static bool gpio_is_valid(int n) {return n>=0;}
static int gpio_request_one(int pin,unsigned flags,const char *name)
{assert(pin>=0&&pin<2048&&flags==GPIOF_IN&&name);if(pin==fail_gpio)return -EBUSY;
 if(pins_owned[pin])return -EBUSY;pins_owned[pin]=true;return 0;}
static void gpio_free(int pin) {assert(pin>=0&&pin<2048&&pins_owned[pin]);pins_owned[pin]=false;}
static int gpio_to_irq(int pin) {return pin==fail_irq?-EINVAL:irq_map[pin];}
static bool liuqin_backlight_supported(struct dsi_panel *p)
{return p->utils.data->id==0x004d383150420200ULL||p->utils.data->id==0x004d383150360200ULL;}
static int enable_irq_wake(int irq) {calls_wake_on++;if(irq==fail_wake_on)return -EIO;assert(!wakes[irq]);wakes[irq]=true;return 0;}
static int disable_irq_wake(int irq) {calls_wake_off++;if(irq==fail_wake_off)return -EIO;assert(wakes[irq]);wakes[irq]=false;return 0;}
static void enable_irq(int irq) {calls_enable++;assert(requested[irq]&&!enabled[irq]&&depths[irq]==1);depths[irq]=0;enabled[irq]=true;}
static void disable_irq_nosync(int irq) {calls_disable++;assert(requested[irq]&&enabled[irq]&&!depths[irq]);depths[irq]=1;enabled[irq]=false;}
static int devm_request_threaded_irq(struct device *dev,int irq,void *primary,irqreturn_t (*thread)(int,void *),unsigned flags,const char *name,void *data)
{assert(dev&&!primary&&thread&&name&&data);calls_request++;if(irq==fail_request)return -ENOMEM;
 assert(!requested[irq]&&(flags&IRQF_NO_AUTOEN)&&(flags&IRQF_ONESHOT));assert(flags&IRQF_TRIGGER_MASK);
 requested[irq]=true;owners[irq]=data;depths[irq]=1;return 0;}
static void devm_free_irq(struct device *dev,int irq,void *data)
{assert(dev&&requested[irq]&&!enabled[irq]&&owners[irq]==data);calls_free++;requested[irq]=false;owners[irq]=NULL;depths[irq]=0;}
static int dsi_panel_initialized(struct dsi_panel *p) {return p->panel_initialized;}
static int gpio_get_value_cansleep(int gpio) {assert(gpio>=0&&pins_owned[gpio]);raw_reads++;return raw_level;}
static void _sde_connector_report_panel_dead(struct sde_connector *c,bool skip)
{assert(!skip&&!c->panel_dead&&atomic_read(&c->display->panel->esd_recovery_pending));c->panel_dead=true;events++;recovery_notifications++;}
static void msm_mode_object_event_notify(void *base,struct drm_device *dev,struct drm_event *e,u8 *payload)
{assert(base&&dev&&e->type==DRM_EVENT_PANEL_DEAD&&e->length==sizeof(bool)&&*payload);events++;}
static int dsi_panel_tx_cmd_set(struct dsi_panel *p,unsigned type)
{assert(p->panel_lock.locked);tx_calls++;tx_type=type;return tx_error;}
static void dsi_panel_mi_read_batch(struct dsi_panel *p) {assert(p->panel_lock.locked);batch_reads++;}
static void dsi_panel_mi_fps_gamma(struct dsi_panel *p) {assert(p->panel_lock.locked);gamma_calls++;}
static void reset_fixture(void) {for(unsigned i=0;i<2048;i++)irq_map[i]=i+20;}
static void check_clean(void)
{assert(!parse_refs);for(unsigned i=0;i<2048;i++)assert(!pins_owned[i]&&!requested[i]&&!enabled[i]&&!wakes[i]);}
'''

CASES = r'''
static void free_gpio(struct dsi_panel *p)
{if(gpio_is_valid(p->mi.esd_gpio_second))gpio_free(p->mi.esd_gpio_second);
 if(gpio_is_valid(p->mi.esd_gpio))gpio_free(p->mi.esd_gpio);
 p->mi.esd_gpio=p->mi.esd_gpio_second=-1;}
static void start(struct dsi_panel *p,struct sde_connector *c)
{assert(!dsi_panel_mi_parse_esd(p));assert(!sde_connector_register_esd_irq(c));}
static int control(struct dsi_panel *p,bool on)
{mutex_lock(&p->panel_lock);int ret=dsi_panel_mi_esd_irq_ctrl(p,on);mutex_unlock(&p->panel_lock);return ret;}
int main(int argc,char **argv)
{
 assert(argc==2);reset_fixture();const char *test=argv[1];int n;
 struct device_node node={.id=0x004d383150420200ULL,.main=true,.second=true,.flags={0x2004,0x2004},.args={2,2},.pin={532,628}};
 struct device dev={.id=1};struct drm_device drm={.dev=&dev};struct dsi_display display;
 struct drm_encoder encoder={0};struct dsi_display_mode_priv_info priv={0};struct dsi_display_mode mode={.timing.refresh_rate=120,.priv_info=&priv};
 struct dsi_panel p={.utils={&node,read_bool},.parent=&dev,.panel_initialized=true,.panel_mode=DSI_OP_VIDEO_MODE,.cur_mode=&mode,.name="M81"};
 display=(struct dsi_display){.panel=&p,.display_type="primary"};
 struct sde_connector c={.display=&display,.base.dev=&drm,.encoder=&encoder,.connector_type=DRM_MODE_CONNECTOR_DSI};
 for(unsigned i=0;i<128;i++)priv.cmd_sets[i].count=3;
 if(!strcmp(test,"dual-legacy-flags-not-gpio-polarity")){start(&p,&c);assert(p.mi.esd_gpio==532&&p.mi.esd_gpio_second==628&&p.mi.esd_irq_flags==0x2004&&p.mi.esd_irq_flags_second==0x2004);assert(!enabled[552]&&!enabled[648]);dsi_panel_mi_esd_irq_release(&p);free_gpio(&p);}
 else if(!strcmp(test,"second-exact-m81-id")){node.id=0x004d383150360200ULL;start(&p,&c);dsi_panel_mi_esd_irq_release(&p);free_gpio(&p);}
 else if(!strcmp(test,"no-gpio-generic-optional")){node.id=0;node.main=node.second=false;assert(!dsi_panel_mi_parse_esd(&p)&&!p.mi.esd_irq);}
 else if(!strcmp(test,"generic-single-line-preserved")){node.id=0;assert(!dsi_panel_mi_parse_esd(&p)&&p.mi.esd_irq&&!p.mi.esd_irq_second);free_gpio(&p);}
 else if(!strcmp(test,"m81-main-required")){node.main=false;assert(dsi_panel_mi_parse_esd(&p)==-ENODEV);}
 else if(!strcmp(test,"m81-second-required")){node.second=false;assert(dsi_panel_mi_parse_esd(&p)==-ENODEV);}
 else if(sscanf(test,"bad-phandle-count-%d",&n)==1){node.args[n]=1;assert(dsi_panel_mi_parse_esd(&p)==-EINVAL);}
 else if(sscanf(test,"provider-defer-%d",&n)==1){node.lookup_error[n]=-EPROBE_DEFER;assert(dsi_panel_mi_parse_esd(&p)==-EPROBE_DEFER);}
 else if(sscanf(test,"gpio-request-error-%d",&n)==1){fail_gpio=node.pin[n];assert(dsi_panel_mi_parse_esd(&p)==-EBUSY);}
 else if(sscanf(test,"irq-map-error-%d",&n)==1){fail_irq=node.pin[n];assert(dsi_panel_mi_parse_esd(&p)==-EINVAL);}
 else if(!strcmp(test,"duplicate-irq-rejected")){irq_map[628]=552;assert(dsi_panel_mi_parse_esd(&p)==-EINVAL);}
 else if(sscanf(test,"bad-irq-flags-%d",&n)==1){const u32 bad[]={0,0x2000,0x2005,0x200c,0x4004,0x2014,0x80004};node.flags[1]=bad[n];assert(dsi_panel_mi_parse_esd(&p)==-EINVAL);}
 else if(sscanf(test,"valid-irq-flags-%d",&n)==1){const u32 valid[]={1,2,3,4,8,0x2001,0x2002,0x2003,0x2004,0x2008};node.flags[0]=node.flags[1]=valid[n];start(&p,&c);assert(p.mi.esd_irq_flags==valid[n]&&p.mi.esd_irq_flags_second==valid[n]);dsi_panel_mi_esd_irq_release(&p);free_gpio(&p);}
 else if(!strcmp(test,"unregistered-cannot-be-enabled")){p.panel_initialized=false;assert(!control(&p,true)&&!calls_enable&&!calls_wake_on);}
 else if(sscanf(test,"registration-error-%d",&n)==1){assert(!dsi_panel_mi_parse_esd(&p));fail_request=n?648:552;assert(sde_connector_register_esd_irq(&c)==-ENOMEM);assert(!p.mi.esd_irq_registered&&!p.mi.esd_irq_second_registered&&calls_free==(unsigned)n);free_gpio(&p);}
 else if(!strcmp(test,"duplicate-registration-not-overwritten")){start(&p,&c);assert(sde_connector_register_esd_irq(&c)==-EBUSY&&calls_request==2);dsi_panel_mi_esd_irq_release(&p);free_gpio(&p);}
 else if(sscanf(test,"wake-on-error-%d",&n)==1){start(&p,&c);fail_wake_on=n?648:552;assert(control(&p,true)==-EIO&&!p.mi.esd_irq_enabled&&!p.mi.esd_irq_second_enabled);dsi_panel_mi_esd_irq_release(&p);free_gpio(&p);}
 else if(!strcmp(test,"wake-off-failure-not-fake-state")){start(&p,&c);assert(!control(&p,true));fail_wake_off=552;assert(control(&p,false)==-EIO&&!p.mi.esd_irq_enabled&&p.mi.esd_irq_wake_enabled);fail_wake_off=-1;dsi_panel_mi_esd_irq_release(&p);free_gpio(&p);}
 else if(!strcmp(test,"power-down-cannot-arm")){start(&p,&c);p.panel_initialized=false;assert(control(&p,true)==-EHOSTDOWN&&!calls_enable);dsi_panel_mi_esd_irq_release(&p);free_gpio(&p);}
 else if(!strcmp(test,"recovery-pending-cannot-arm")){start(&p,&c);atomic_set(&p.esd_recovery_pending,1);assert(control(&p,true)==-EHOSTDOWN&&!calls_enable);dsi_panel_mi_esd_irq_release(&p);free_gpio(&p);}
 else if(!strcmp(test,"many-cycle-balanced-dual-irqs")){start(&p,&c);for(unsigned i=0;i<500;i++){assert(!control(&p,true)&&!control(&p,true)&&!control(&p,false)&&!control(&p,false));}assert(calls_enable==1000&&calls_disable==1000&&calls_wake_on==1000&&calls_wake_off==1000);dsi_panel_mi_esd_irq_release(&p);dsi_panel_mi_esd_irq_release(&p);free_gpio(&p);assert(calls_free==2);}
 else if(!strcmp(test,"second-line-real-fault-recovery")){start(&p,&c);assert(!control(&p,true));assert(sde_connector_esd_err_irq(648,&c)==IRQ_HANDLED&&c.panel_dead&&p.esd_recovery_pending.v==1&&events==1&&recovery_notifications==1&&!p.mi.esd_irq_enabled&&!p.mi.esd_irq_second_enabled);dsi_panel_mi_esd_irq_release(&p);free_gpio(&p);}
 else if(!strcmp(test,"late-raw-low-does-not-swallow-real-irq")){start(&p,&c);assert(!control(&p,true));raw_level=0;assert(sde_connector_esd_err_irq(552,&c)==IRQ_HANDLED&&events==1&&raw_reads==1);dsi_panel_mi_esd_irq_release(&p);free_gpio(&p);}
 else if(!strcmp(test,"pending-duplicate-no-second-event")){start(&p,&c);assert(!control(&p,true));assert(sde_connector_esd_err_irq(552,&c)==IRQ_HANDLED);assert(sde_connector_esd_err_irq(648,&c)==IRQ_HANDLED&&events==1);dsi_panel_mi_esd_irq_release(&p);free_gpio(&p);}
 else if(!strcmp(test,"uninitialized-no-dead-notification")){start(&p,&c);assert(!control(&p,true));p.panel_initialized=false;assert(sde_connector_esd_err_irq(552,&c)==IRQ_HANDLED&&!events);dsi_panel_mi_esd_irq_release(&p);free_gpio(&p);}
 else if(!strcmp(test,"lp2-error-notifies-without-kickoff")){start(&p,&c);assert(!control(&p,true));p.power_mode=SDE_MODE_DPMS_LP2;assert(sde_connector_esd_err_irq(552,&c)==IRQ_HANDLED&&events==1&&!recovery_notifications);dsi_panel_mi_esd_irq_release(&p);free_gpio(&p);}
 else if(!strcmp(test,"doze-ignore-is-explicit-product-property")){start(&p,&c);assert(!control(&p,true));p.power_mode=SDE_MODE_DPMS_LP2;p.mi.esd_ignore_in_doze=true;assert(sde_connector_esd_err_irq(552,&c)==IRQ_HANDLED&&!events&&!p.esd_recovery_pending.v);dsi_panel_mi_esd_irq_release(&p);free_gpio(&p);}
 else if(sscanf(test,"pen-fps-%d",&n)==1){const unsigned fps[]={30,48,50,60,90,120,144};const unsigned types[]={DSI_CMD_SET_MI_PEN_30,DSI_CMD_SET_MI_PEN_48,DSI_CMD_SET_MI_PEN_48,DSI_CMD_SET_MI_PEN_60,DSI_CMD_SET_MI_PEN_90,DSI_CMD_SET_MI_PEN_120,DSI_CMD_SET_MI_PEN_144};mode.timing.refresh_rate=fps[n];mutex_lock(&p.panel_lock);assert(!dsi_panel_mi_match_fps_pen(&p,&mode)&&tx_calls==1&&tx_type==types[n]&&p.mi.pen_fps==fps[n]);mutex_unlock(&p.panel_lock);}
 else if(!strcmp(test,"pen-unsupported-mode-error")){mode.timing.refresh_rate=165;mutex_lock(&p.panel_lock);assert(dsi_panel_mi_match_fps_pen(&p,&mode)==-EINVAL&&!tx_calls);mutex_unlock(&p.panel_lock);}
 else if(!strcmp(test,"pen-missing-real-command-error")){priv.cmd_sets[DSI_CMD_SET_MI_PEN_120].count=0;mutex_lock(&p.panel_lock);assert(dsi_panel_mi_match_fps_pen(&p,&mode)==-ENODATA&&!tx_calls&&!p.mi.pen_fps);mutex_unlock(&p.panel_lock);}
 else if(!strcmp(test,"pen-write-error-not-ready")){tx_error=-EIO;p.mi.pen_fps=60;mutex_lock(&p.panel_lock);assert(dsi_panel_mi_match_fps_pen(&p,&mode)==-EIO&&p.mi.pen_fps==60);mutex_unlock(&p.panel_lock);}
 else if(!strcmp(test,"pen-unrelated-panel-no-command")){node.id=0;assert(!dsi_panel_mi_match_fps_pen(&p,&mode)&&!tx_calls);}
 else if(!strcmp(test,"post-enable-real-pen-order")){assert(!dsi_panel_post_enable(&p)&&tx_calls==2&&tx_type==DSI_CMD_SET_MI_PEN_120&&batch_reads==1&&gamma_calls==1);}
 else if(!strcmp(test,"post-enable-tx-failure-stops")){tx_error=-EIO;assert(dsi_panel_post_enable(&p)==-EIO&&tx_calls==1&&!batch_reads&&!gamma_calls);}
 else if(!strcmp(test,"post-enable-missing-pen-does-not-read-batch")){priv.cmd_sets[DSI_CMD_SET_MI_PEN_120].count=0;assert(dsi_panel_post_enable(&p)==-ENODATA&&tx_calls==1&&!batch_reads&&!gamma_calls);}
 else assert(0);
 check_clean();puts("ok");return 0;
}
'''
