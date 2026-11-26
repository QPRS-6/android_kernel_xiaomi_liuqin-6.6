#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-only
"""Execute the production FPC power/GPIO/IRQ/reset/probe/unbind C on host.

Callbacks at regulator, GPIO, IRQ, pinctrl, sysfs and workqueue OS boundaries
are tracked doubles. This does not execute SPI/TA/enrollment/authentication.
"""
import hashlib
from pathlib import Path
import re
import unittest

from qseecom_test_support import KERNEL, NativeTest, production_function
from test_audio_api_semantics import declaration

FPC = KERNEL / "drivers/input/fingerprint/fpc_1540/fpc1020_tee.c"
BEFORE = KERNEL / "dist/host-v62-fingerprint-review-20261125-01/before/fpc_1540/fpc1020_tee.c"
PROVENANCE = {}

PRIMITIVES = r'''
#include <assert.h>
#include <errno.h>
#include <limits.h>
#include <stdbool.h>
#include <stddef.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/types.h>
typedef struct { int value; } atomic_t;
typedef int irqreturn_t;
struct mutex { bool initialized, held; };
struct pinctrl { int id; };
struct pinctrl_state { int id; };
struct drm_panel { int id; };
struct wakeup_source { bool live; };
struct work_struct { void (*function)(struct work_struct *); };
struct delayed_work { struct work_struct work; bool initialized, pending; };
struct workqueue_struct { bool live; };
struct device_node { bool rail, gpio_supply, on_boot; int refs; };
struct kobject { bool group; };
struct device { struct device_node *of_node; void *data; struct kobject kobj; bool wake; };
struct platform_device { struct device dev; };
struct regulator { int refs, votes, shared_votes, load; };
struct attribute { const char *name; unsigned mode; };
struct device_attribute { struct attribute attr; };
struct attribute_group { struct attribute **attrs; };
enum panel_event_notifier_tag { PANEL_EVENT_NOTIFICATION_NONE, PANEL_EVENT_NOTIFICATION_PRIMARY, PANEL_EVENT_NOTIFICATION_SECONDARY };
enum panel_event_notifier_client { PANEL_EVENT_NOTIFIER_CLIENT_FINGERPRINT=8 };
enum panel_event_notification_type { DRM_PANEL_EVENT_NONE,DRM_PANEL_EVENT_BLANK,DRM_PANEL_EVENT_UNBLANK,DRM_PANEL_EVENT_BLANK_LP,DRM_PANEL_EVENT_FPS_CHANGE };
struct panel_event_notification { enum panel_event_notification_type notif_type; struct { bool early_trigger; } notif_data; struct drm_panel *panel; };
#define GFP_KERNEL 0
#define HZ 100
#define PAGE_SIZE 4096
#define IRQ_HANDLED 1
#define IRQF_TRIGGER_RISING 1
#define IRQF_ONESHOT 2
#define ARRAY_SIZE(a) (sizeof(a)/sizeof((a)[0]))
#define min(a,b) ((a)<(b)?(a):(b))
#define container_of(p,t,m) ((t *)((char *)(p)-offsetof(t,m)))
#define ERR_PTR(e) ((void *)(intptr_t)(e))
#define PTR_ERR(p) ((long)(intptr_t)(p))
#define IS_ERR(p) ((uintptr_t)(p)>=(uintptr_t)-4095)
#define IS_ERR_OR_NULL(p) (!(p)||IS_ERR(p))
#define EPROBE_DEFER 517
#define READ_ONCE(v) (v)
#define WRITE_ONCE(v,n) ((v)=(n))
#define scnprintf snprintf
static unsigned diagnostics;
#define dev_dbg(...) ((void)0)
#define dev_info(...) ((void)0)
#define dev_err(...) ((void)diagnostics++)
#define pr_info(...) ((void)0)
#define pr_debug(...) ((void)0)
#define pr_err(...) ((void)diagnostics++)
#define printk(...) ((void)0)
static unsigned lock_inits,lock_destroys;
static void mutex_init(struct mutex *m){assert(!m->initialized);m->initialized=true;lock_inits++;}
static void mutex_lock(struct mutex *m){assert(m->initialized&&!m->held);m->held=true;}
static void mutex_unlock(struct mutex *m){assert(m->initialized&&m->held);m->held=false;}
static void mutex_destroy(struct mutex *m){assert(m->initialized&&!m->held);m->initialized=false;lock_destroys++;}
static void atomic_set(atomic_t *a,int v){a->value=v;}
static int atomic_read(atomic_t *a){return a->value;}
static void atomic_inc(atomic_t *a){a->value++;}
static bool sysfs_streq(const char *a,const char *b){size_t n=strlen(a);return !strcmp(a,b)||(n&&a[n-1]=='\n'&&n-1==strlen(b)&&!memcmp(a,b,n-1));}
static struct device_attribute dev_attr_irq={{"irq",0600}},dev_attr_screen={{"screen",0600}};
static const struct attribute_group attribute_group={0};
static irqreturn_t fpc1020_irq_handler(int irq,void *handle);
'''

BOUNDARIES = r'''
static struct regulator rail;
static struct pinctrl controller;
static struct pinctrl_state pin_states[3]={{0},{1},{2}};
static struct drm_panel display_panel;
static struct device_node fp_node={.rail=true},screen_node,panel_node;
static struct wakeup_source wake;
static struct workqueue_struct queue;
static struct fpc1020_data *live_fpc;
static void *devres_memory;
static int regulator_error,pinctrl_error,lookup_error,lookup_fail_index=-1;
static int enable_error,disable_error,load_error,load_clear_error,power_is_error;
static int irq_gpio_value=552,supply_gpio_value=567,irq_request_error,irq_map_value=310,gpio_request_error,input_error;
static int gpio_request_fail_pin=-1,select_error,select_fail_call=-1;
static int wake_enable_error,wake_disable_error,panel_error,panel_register_error;
static bool alloc_fail,wake_alloc_fail,workqueue_fail,sysfs_fail,no_screen_node,no_panel_phandle,remove_during_register;
static unsigned gets,regulator_puts,enables,disables,set_loads,wake_allocations,wake_frees,gpio_gets_supply;
static unsigned gpio_requests,gpio_frees,irq_requests,irq_frees,irq_enables,irq_disables,irq_syncs,irq_wakes,irq_unwakes;
static unsigned selects,sleeps,sysfs_adds,sysfs_removes,sysfs_notifies,work_creates,work_destroys,work_queues,work_cancels;
static unsigned panel_registers,panel_unregisters,pm_wakes,pm_relaxes;
static bool gpio_owned[1024];static int gpio_level[1024];
static int hardware_irq_depth,hardware_wake_depth,reset_state;
static bool handler_live,panel_cookie_live;
static char events[4096];static unsigned event_count;
static void event(char c){assert(event_count+1<sizeof(events));events[event_count++]=c;events[event_count]=0;}
static void *dev_get_drvdata(struct device *d){return d->data;}
static void *platform_get_drvdata(struct platform_device *p){return p->dev.data;}
static void platform_set_drvdata(struct platform_device *p,void *data){p->dev.data=data;}
static const char *dev_name(struct device *d){assert(d);return "soc:fingerprint_fpc";}
static void *devm_kzalloc(struct device *d,size_t n,int flags){assert(flags==GFP_KERNEL&&!devres_memory);if(alloc_fail)return NULL;devres_memory=calloc(1,n);assert(devres_memory);live_fpc=devres_memory;(void)d;return devres_memory;}
static bool of_property_read_bool(struct device_node *n,const char *name){assert(n);if(!strcmp(name,"fp_vdd_vreg-supply"))return n->rail;if(!strcmp(name,"fpc,gpio_vdd1v8"))return n->gpio_supply;if(!strcmp(name,"fpc,enable-on-boot"))return n->on_boot;assert(0);return false;}
static struct regulator *devm_regulator_get_optional(struct device *d,const char *name){assert(d->of_node->rail&&!strcmp(name,"fp_vdd_vreg"));gets++;if(regulator_error)return ERR_PTR(regulator_error);rail.refs++;return &rail;}
static int regulator_set_load(struct regulator *r,int load){assert(r==&rail&&r->refs==1&&(load==0||load==100000));set_loads++;if(load?load_error:load_clear_error)return load?load_error:load_clear_error;r->load=load;event(load?'L':'l');return 0;}
static int regulator_enable(struct regulator *r){assert(r==&rail&&r->refs==1);enables++;if(enable_error)return enable_error;r->votes++;event('P');return 0;}
static int regulator_disable(struct regulator *r){assert(r==&rail&&r->refs==1&&r->votes==1);disables++;if(disable_error)return disable_error;r->votes--;event('p');return 0;}
static int regulator_is_enabled(struct regulator *r){assert(r==&rail&&r->refs==1);return power_is_error?power_is_error:!!(r->votes+r->shared_votes);}
static bool gpio_is_valid(int g){return g>=0&&g<1024;}
static int of_get_named_gpio(struct device_node *n,const char *name,int index){assert(n==&fp_node&&!index);if(!strcmp(name,"fpc,gpio_irq"))return irq_gpio_value;if(!strcmp(name,"fpc,gpio_vdd1v8")){gpio_gets_supply++;return n->gpio_supply?supply_gpio_value:-ENOENT;}assert(0);return -EINVAL;}
static int gpio_request(int g,const char *name){assert(gpio_is_valid(g)&&name);gpio_requests++;if(g==gpio_request_fail_pin)return gpio_request_error;assert(!gpio_owned[g]);gpio_owned[g]=true;return 0;}
static void gpio_free(int g){assert(gpio_is_valid(g)&&gpio_owned[g]);gpio_owned[g]=false;gpio_frees++;}
static int gpio_direction_input(int g){assert(g==552&&gpio_owned[g]);return input_error;}
static int gpio_direction_output(int g,int value){assert(g==567&&gpio_owned[g]);gpio_level[g]=value;event(value?'P':'p');return 0;}
static int gpio_get_value(int g){assert(gpio_is_valid(g)&&gpio_owned[g]);return gpio_level[g];}
static int gpio_to_irq(int g){assert(g==552&&gpio_owned[g]);return irq_map_value;}
static int devm_request_threaded_irq(struct device *d,int irq,void *top,irqreturn_t(*handler)(int,void*),int flags,const char *name,void *owner){assert(d&&irq==irq_map_value&&irq>0&&!top&&handler==fpc1020_irq_handler&&flags==3&&name&&owner==live_fpc);irq_requests++;if(irq_request_error)return irq_request_error;assert(!handler_live);handler_live=true;hardware_irq_depth=0;return 0;}
static void devm_free_irq(struct device *d,int irq,void *owner){assert(d&&irq==irq_map_value&&owner==live_fpc&&handler_live&&!hardware_wake_depth);assert(!live_fpc->lock.held||!live_fpc->ttw_wl||live_fpc->ttw_wl->live);handler_live=false;irq_frees++;event('I');}
static void enable_irq(int irq){assert(handler_live&&irq==irq_map_value&&hardware_irq_depth==1);hardware_irq_depth=0;irq_enables++;}
static void disable_irq_nosync(int irq){assert(handler_live&&irq==irq_map_value&&hardware_irq_depth==0);hardware_irq_depth=1;irq_disables++;}
static int enable_irq_wake(int irq){assert(handler_live&&irq==irq_map_value&&!hardware_wake_depth);irq_wakes++;if(wake_enable_error)return wake_enable_error;hardware_wake_depth=1;return 0;}
static int disable_irq_wake(int irq){assert(handler_live&&irq==irq_map_value&&hardware_wake_depth==1);irq_unwakes++;if(wake_disable_error)return wake_disable_error;hardware_wake_depth=0;return 0;}
static void synchronize_irq(int irq){assert(handler_live&&irq==irq_map_value&&hardware_irq_depth==1);irq_syncs++;}
static struct pinctrl *devm_pinctrl_get(struct device *d){assert(d);return pinctrl_error?ERR_PTR(pinctrl_error):&controller;}
static struct pinctrl_state *pinctrl_lookup_state(struct pinctrl *p,const char *name){assert(p==&controller);for(int i=0;i<3;i++)if(!strcmp(name,pctl_names[i]))return lookup_fail_index==i?ERR_PTR(lookup_error):&pin_states[i];assert(0);return NULL;}
static int pinctrl_select_state(struct pinctrl *p,struct pinctrl_state *state){assert(p==&controller&&state>=pin_states&&state<pin_states+3);unsigned call=selects++;if((int)call==select_fail_call)return select_error;reset_state=state->id;event(state->id==0?'R':state->id==1?'A':'Q');return 0;}
static void usleep_range(int low,int high){assert(low>0&&high>=low);sleeps++;}
static int device_init_wakeup(struct device *d,int on){d->wake=on;return 0;}
static struct wakeup_source *wakeup_source_register(struct device *d,const char *name){assert(d&&!strcmp(name,"fpc_ttw_wl"));if(wake_alloc_fail)return NULL;assert(!wake.live);wake.live=true;wake_allocations++;return &wake;}
static void wakeup_source_unregister(struct wakeup_source *w){assert(w==&wake&&w->live);assert(!handler_live || irq_syncs);w->live=false;wake_frees++;event('W');}
static void __pm_wakeup_event(struct wakeup_source *w,int milliseconds){assert(w==&wake&&w->live&&milliseconds==2000);pm_wakes++;}
static void __pm_relax(struct wakeup_source *w){assert(w==&wake&&w->live);pm_relaxes++;}
static int sysfs_create_group(struct kobject *k,const struct attribute_group *a){assert(a==&attribute_group&&!k->group);sysfs_adds++;if(sysfs_fail)return -EIO;k->group=true;return 0;}
static void sysfs_remove_group(struct kobject *k,const struct attribute_group *a){assert(a==&attribute_group&&k->group);k->group=false;sysfs_removes++;event('S');}
static void sysfs_notify(struct kobject *k,const char *dir,const char *name){assert(k->group&&!dir&&name);sysfs_notifies++;}
static void init_delayed_work(struct delayed_work *w,void(*fn)(struct work_struct*)){assert(!w->initialized);w->initialized=true;w->work.function=fn;}
#define INIT_DELAYED_WORK(w,f) init_delayed_work(w,f)
static struct workqueue_struct *create_singlethread_workqueue(const char *name){assert(!strcmp(name,"fpc_screen_state_wq"));work_creates++;if(workqueue_fail)return NULL;queue.live=true;return &queue;}
static bool queue_delayed_work(struct workqueue_struct *q,struct delayed_work *w,int delay){assert(q==&queue&&q->live&&w->initialized&&delay==500);assert(!live_fpc->removing);w->pending=true;work_queues++;return true;}
static bool cancel_delayed_work_sync(struct delayed_work *w){assert(w->initialized);w->pending=false;work_cancels++;event('C');return true;}
static void destroy_workqueue(struct workqueue_struct *q){assert(q==&queue&&q->live&&!live_fpc->screen_state_dw.pending);q->live=false;work_destroys++;event('D');}
static struct device_node *of_find_node_by_name(struct device_node *start,const char *name){assert(!start&&!strcmp(name,"fingerprint-screen"));if(no_screen_node)return NULL;screen_node.refs++;return &screen_node;}
static int of_count_phandle_with_args(struct device_node *n,const char *name,void *cells){assert(n==&screen_node&&!strcmp(name,"panel")&&!cells);return no_panel_phandle?0:1;}
static struct device_node *of_parse_phandle(struct device_node *n,const char *name,int index){assert(n==&screen_node&&!strcmp(name,"panel")&&!index);panel_node.refs++;return &panel_node;}
static void of_node_put(struct device_node *n){assert(n&&n->refs);n->refs--;}
static struct drm_panel *of_drm_find_panel(struct device_node *n){assert(n==&panel_node);return panel_error?ERR_PTR(panel_error):&display_panel;}
static void *panel_event_notifier_register(enum panel_event_notifier_tag tag,enum panel_event_notifier_client client,struct drm_panel *p,void(*handler)(enum panel_event_notifier_tag,struct panel_event_notification*,void*),void *data){assert(tag==1&&client==8&&p==&display_panel&&handler&&data==live_fpc&&!panel_cookie_live);panel_registers++;if(panel_register_error)return ERR_PTR(panel_register_error);panel_cookie_live=true;if(remove_during_register)live_fpc->removing=true;return &display_panel;}
static void panel_event_notifier_unregister_sync(void *cookie){assert(cookie==&display_panel&&panel_cookie_live&&!live_fpc->lock.held&&!live_fpc->fb_lock.held);panel_cookie_live=false;panel_unregisters++;event('N');}
static void release_devres(struct platform_device *p){assert(!handler_live&&!rail.votes&&!rail.load);if(rail.refs){rail.refs--;regulator_puts++;}free(devres_memory);devres_memory=NULL;live_fpc=NULL;assert(!p->dev.data);}
static void reset_errors(void){regulator_error=pinctrl_error=lookup_error=enable_error=disable_error=load_error=load_clear_error=power_is_error=0;irq_request_error=input_error=wake_enable_error=wake_disable_error=panel_error=panel_register_error=0;select_fail_call=lookup_fail_index=gpio_request_fail_pin=-1;alloc_fail=wake_alloc_fail=workqueue_fail=sysfs_fail=false;}
static void check_clean(void){assert(!handler_live&&!hardware_wake_depth&&!wake.live&&!queue.live&&!panel_cookie_live&&!screen_node.refs&&!panel_node.refs&&!rail.votes&&!rail.load);for(int i=0;i<1024;i++)assert(!gpio_owned[i]);}
'''

CASES = r'''
static struct platform_device platform={.dev={.of_node=&fp_node}};
static void probe(void){assert(!fpc1020_probe(&platform));assert(platform.dev.data&&platform.dev.wake&&platform.dev.kobj.group);assert(!rail.votes&&!enables&&!live_fpc->gpios_requested&&live_fpc->irq==-1);}
static void acquire(void){assert(!request_vreg_gpio(live_fpc,true));assert(handler_live&&live_fpc->gpios_requested&&live_fpc->irq==310);}
static void remove_all(void){assert(!fpc1020_remove(&platform));check_clean();release_devres(&platform);assert(lock_inits==lock_destroys);}
static void worker(void){live_fpc->screen_state_dw.pending=false;fpc_register_panel_notifier_work(&live_fpc->screen_state_dw.work);}
int main(int argc,char **argv){assert(argc==2);const char *test=argv[1];char buffer[64];
 if(!strcmp(test,"old-3v3-wrong-gpio")){struct fpc1020_data old={.dev=&platform.dev,.power_cfg=FPC_POWER_REGULATOR_3V3};live_fpc=&old;mutex_init(&old.lock);old.irq_gpio=552;gpio_owned[552]=true;hardware_irq_depth=0;handler_live=true;old.irq_requested=true;old.irq=310;
  old_power_cfg=1;assert(!old_device_prepare(&old,true)&&old.prepared&&!enables&&!rail.votes&&old_vreg==NULL);assert(diagnostics==1&&old_vreg_conf[0].gpio==-1);puts("ok");return 0;}
 if(!strncmp(test,"probe-fail-",11)){int expected=-ENOMEM;
  if(!strcmp(test,"probe-fail-alloc"))alloc_fail=true;
  else if(!strcmp(test,"probe-fail-no-node")){platform.dev.of_node=NULL;expected=-EINVAL;}
  else if(!strcmp(test,"probe-fail-pinctrl-defer")){pinctrl_error=-EPROBE_DEFER;expected=-EPROBE_DEFER;}
  else if(!strcmp(test,"probe-fail-irq-pinctrl")){lookup_fail_index=2;lookup_error=-ENOENT;expected=-ENOENT;}
  else if(!strcmp(test,"probe-fail-regulator-defer")){regulator_error=-EPROBE_DEFER;expected=-EPROBE_DEFER;}
  else if(!strcmp(test,"probe-fail-regulator-error")){regulator_error=-EACCES;expected=-EACCES;}
  else if(!strcmp(test,"probe-fail-no-supply")){fp_node.rail=false;expected=-ENODEV;}
  else if(!strcmp(test,"probe-fail-wake-source"))wake_alloc_fail=true;
  else if(!strcmp(test,"probe-fail-workqueue"))workqueue_fail=true;
  else if(!strcmp(test,"probe-fail-sysfs")){sysfs_fail=true;expected=-EIO;}
  else{assert(!strcmp(test,"probe-fail-boot-enable"));fp_node.on_boot=true;enable_error=-EIO;expected=-EIO;}
  assert(fpc1020_probe(&platform)==expected&&!platform.dev.data);check_clean();if(devres_memory)release_devres(&platform);assert(lock_inits==lock_destroys);puts("ok");return 0;
 }
 if(!strcmp(test,"gpio-supply-lifecycle")){fp_node.rail=false;fp_node.gpio_supply=true;}
 if(!strcmp(test,"enable-on-boot-real-power")){fp_node.on_boot=true;assert(!fpc1020_probe(&platform));assert(live_fpc->prepared&&rail.votes==1&&handler_live);assert(!device_prepare(live_fpc,false));remove_all();puts("ok");return 0;}
 probe();
 if(!strncmp(test,"request-fail-",13)){int expected=-EINVAL;
  if(!strcmp(test,"request-fail-irq-defer")){irq_gpio_value=-EPROBE_DEFER;expected=-EPROBE_DEFER;}
  else if(!strcmp(test,"request-fail-gpio-busy")){gpio_request_fail_pin=552;gpio_request_error=-EBUSY;expected=-EBUSY;}
  else if(!strcmp(test,"request-fail-input")){input_error=-EIO;expected=-EIO;}
  else if(!strcmp(test,"request-fail-pinctrl")){select_fail_call=selects;select_error=-ENOENT;expected=-ENOENT;}
  else if(!strcmp(test,"request-fail-mapping")){irq_map_value=-ENXIO;expected=-ENXIO;}
  else if(!strcmp(test,"request-fail-zero-mapping"))irq_map_value=0;
  else{assert(!strcmp(test,"request-fail-threaded-irq"));irq_request_error=-EBUSY;expected=-EBUSY;}
  assert(request_vreg_gpio(live_fpc,true)==expected&&!live_fpc->gpios_requested&&!handler_live&&!gpio_owned[552]);assert(gpio_frees<=gpio_requests);remove_all();puts("ok");return 0;
 }
 if(!strcmp(test,"power-mode-real-dt-binding")){assert(power_cfg_set(&platform.dev,NULL,"3V3\n",4)==4&&live_fpc->power_cfg==1);assert(power_cfg_set(&platform.dev,NULL,"1V8",3)==-ENODEV);assert(power_cfg_set(&platform.dev,NULL,"3V3garbage",10)==-EINVAL);remove_all();puts("ok");return 0;}
 if(!strcmp(test,"prepare-needs-request")){assert(device_prepare(live_fpc,true)==-EINVAL&&!enables);remove_all();puts("ok");return 0;}
 acquire();assert(!request_vreg_gpio(live_fpc,true)&&irq_requests==1);
 if(!strncmp(test,"prepare-fail-",13)){int expected=-EIO;
  if(!strcmp(test,"prepare-fail-load"))load_error=-EIO;
  else if(!strcmp(test,"prepare-fail-enable"))enable_error=-EIO;
  else if(!strcmp(test,"prepare-fail-reset-first")){select_fail_call=selects;select_error=-EIO;}
  else if(!strcmp(test,"prepare-fail-reset-second")){select_fail_call=selects+2;select_error=-EIO;}
  else if(!strcmp(test,"prepare-fail-wake")){wake_enable_error=-EACCES;expected=-EACCES;}
  else{assert(!strcmp(test,"prepare-fail-load-unwind"));enable_error=-EACCES;load_clear_error=-EIO;expected=-EACCES;}
  assert(device_prepare(live_fpc,true)==expected&&!live_fpc->prepared&&!rail.votes&&!hardware_wake_depth);if(load_clear_error)assert(live_fpc->vreg_load_set&&rail.load==100000);
  reset_errors();assert(!device_prepare(live_fpc,false)&&!rail.load);remove_all();puts("ok");return 0;
 }
 if(!strcmp(test,"shared-regulator-own-vote"))rail.shared_votes=1;
 assert(!device_prepare(live_fpc,true)&&live_fpc->prepared&&live_fpc->power_enabled&&hardware_wake_depth==1);
 assert(gpio_gets_supply==(fp_node.rail?0:1));assert(fp_node.rail?rail.votes==1:gpio_level[567]==1);
  if(!strcmp(test,"prepare-idempotent")){assert(!device_prepare(live_fpc,true)&&enables==1&&hardware_wake_depth==1);}
 else if(!strcmp(test,"request-release-powered-rejected")){assert(request_vreg_gpio(live_fpc,false)==-EBUSY&&handler_live&&rail.votes==1);}
 else if(!strcmp(test,"mode-switch-powered-rejected")){fp_node.gpio_supply=true;assert(power_cfg_set(&platform.dev,NULL,"1V8",3)==-EBUSY&&live_fpc->power_cfg==1);}
 else if(!strcmp(test,"irq-enable-balanced")){assert(irq_enable_set(&platform.dev,NULL,"0",1)==1&&hardware_irq_depth==1);assert(irq_enable_set(&platform.dev,NULL,"0",1)==1&&hardware_irq_depth==1);assert(irq_enable_set(&platform.dev,NULL,"1",1)==1&&!hardware_irq_depth);assert(irq_enable_set(&platform.dev,NULL,"1",1)==1&&!hardware_irq_depth);}
 else if(!strcmp(test,"wake-enable-balanced")){assert(wakeup_enable_set(&platform.dev,NULL,"disable",7)==7&&!hardware_wake_depth);assert(wakeup_enable_set(&platform.dev,NULL,"disable",7)==7);assert(wakeup_enable_set(&platform.dev,NULL,"enable",6)==6&&hardware_wake_depth==1);}
 else if(!strcmp(test,"real-irq-notification")){assert(fpc1020_irq_handler(310,live_fpc)==1&&pm_wakes==1&&sysfs_notifies==1&&atomic_read(&live_fpc->nbr_irqs_received)==1);assert(irq_get(&platform.dev,NULL,buffer)>0&&!strcmp(buffer,"0\n"));}
 else if(!strcmp(test,"wakelock-verification")){assert(handle_wakelock_cmd(&platform.dev,NULL,START_IRQS_RECEIVED_CNT,strlen(START_IRQS_RECEIVED_CNT))>0);fpc1020_irq_handler(310,live_fpc);assert(handle_wakelock_cmd(&platform.dev,NULL,RELEASE_WAKELOCK_W_V,strlen(RELEASE_WAKELOCK_W_V))>0&&!pm_relaxes);assert(handle_wakelock_cmd(&platform.dev,NULL,RELEASE_WAKELOCK,strlen(RELEASE_WAKELOCK))>0&&pm_relaxes==1);}
 else if(!strcmp(test,"power-reset-real-votes")){unsigned old=enables;assert(hw_reset_set(&platform.dev,NULL,"reset\n",6)==6&&live_fpc->prepared&&enables==old+1&&rail.votes==1);}
 else if(!strcmp(test,"power-reset-enable-error")){enable_error=-EIO;assert(hw_reset_set(&platform.dev,NULL,"reset",5)==-EIO&&!rail.votes&&!live_fpc->prepared);enable_error=0;}
  else if(!strcmp(test,"disable-error-retains-owner")){disable_error=-EIO;assert(device_prepare(live_fpc,false)==-EIO&&rail.votes==1&&live_fpc->power_enabled&&!live_fpc->prepared);disable_error=0;}
  else if(!strcmp(test,"reset-error-retains-vote-not-ready")){select_fail_call=selects;select_error=-EIO;disable_error=-EIO;assert(power_ctrl_set(&platform.dev,NULL,"power_on_reset",14)==-EIO&&rail.votes==1&&live_fpc->power_enabled&&!live_fpc->prepared);reset_errors();}
 else if(!strcmp(test,"wake-disable-error-retains-owner")){wake_disable_error=-EIO;assert(device_prepare(live_fpc,false)==-EIO&&live_fpc->irq_wake_enabled&&hardware_irq_depth==1&&!rail.votes);assert(request_vreg_gpio(live_fpc,false)==-EIO&&handler_live);wake_disable_error=0;}
 else if(!strcmp(test,"disable-reset-error-still-drops-power")){select_fail_call=selects;select_error=-EIO;assert(device_prepare(live_fpc,false)==-EIO&&!rail.votes&&!live_fpc->prepared);reset_errors();}
 else if(!strcmp(test,"force-disable-only-owned-vote")){rail.shared_votes=1;assert(power_ctrl_set(&platform.dev,NULL,"force_disable",13)==13&&!rail.votes&&rail.shared_votes==1);}
 else if(!strcmp(test,"invalid-sysfs-never-mutates")){unsigned old=enables;assert(device_prepare_set(&platform.dev,NULL,"enablebad",9)==-EINVAL&&irq_enable_set(&platform.dev,NULL,"2",1)==-EINVAL&&wakeup_enable_set(&platform.dev,NULL,"nonsense",8)==-EINVAL);assert(enables==old);}
 else if(!strcmp(test,"power-read-actual-status")){assert(power_ctrl_get(&platform.dev,NULL,buffer)>0&&!strcmp(buffer,"1\n"));power_is_error=-EIO;assert(power_ctrl_get(&platform.dev,NULL,buffer)==-EIO);power_is_error=0;}
 else if(!strncmp(test,"panel-",6)){
  if(!strcmp(test,"panel-defer-then-register")){panel_error=-EPROBE_DEFER;worker();assert(!live_fpc->panel_cookie&&live_fpc->screen_state_dw.pending);panel_error=0;worker();}
  else if(!strcmp(test,"panel-registration-error-no-cookie")){panel_register_error=-EEXIST;worker();assert(!live_fpc->panel_cookie);panel_register_error=0;worker();}
  else if(!strcmp(test,"panel-removal-during-register")){remove_during_register=true;worker();assert(!live_fpc->panel_cookie&&!panel_cookie_live&&panel_unregisters==1);}
  else worker();
  if(!strcmp(test,"panel-screen-events")){struct panel_event_notification n={.notif_type=DRM_PANEL_EVENT_BLANK};fpc_screen_state_for_fingerprint_callback(1,&n,live_fpc);assert(live_fpc->fb_black);n.notif_type=DRM_PANEL_EVENT_UNBLANK;n.notif_data.early_trigger=true;fpc_screen_state_for_fingerprint_callback(1,&n,live_fpc);assert(live_fpc->fb_black);n.notif_data.early_trigger=false;fpc_screen_state_for_fingerprint_callback(1,&n,live_fpc);assert(!live_fpc->fb_black);}
 }
 else if(!strcmp(test,"shutdown-drains-before-wake-free")){worker();fpc1020_shutdown(&platform);assert(live_fpc->removing&&!handler_live&&!panel_cookie_live&&!rail.votes&&!wake.live);assert(strchr(events,'S')<strchr(events,'N')&&strchr(events,'N')<strchr(events,'I')&&strchr(events,'I')<strchr(events,'W'));}
 else if(!strcmp(test,"prepare-rearm-after-power-cycle")){assert(!device_prepare(live_fpc,false)&&hardware_irq_depth==1);assert(!device_prepare(live_fpc,true)&&!hardware_irq_depth&&hardware_wake_depth==1&&enables==2);}
  else assert(!strcmp(test,"power-3v3-lifecycle")||!strcmp(test,"gpio-supply-lifecycle")||!strcmp(test,"shared-regulator-own-vote"));
 reset_errors();remove_all();puts("ok");return 0;}
'''


def source():
    current, before = FPC.read_text(), BEFORE.read_text()
    constants = current[current.index("// clang-format off"):current.index("struct fpc1020_data {")]
    text = PRIMITIVES + constants + declaration(current, "struct fpc1020_data {") + BOUNDARIES
    # Use the shipped selector and shipped prepare logic unchanged to establish
    # the exact false electrical-ready path without inventing a HAL result.
    text += declaration(before, "struct vreg_config {")
    text += declaration(before, "static struct vreg_config vreg_conf[] =").replace("vreg_conf[]", "old_vreg_conf[]", 1)
    text += production_function(before, "static int vreg_setup(").replace("vreg_setup(", "old_vreg_setup(", 1).replace("vreg_conf", "old_vreg_conf")
    text += r'''
static struct regulator *old_vreg;static int old_power_cfg;
static int old_irq_setup(struct fpc1020_data *f,bool enable){(void)f;(void)enable;return 0;}
static int old_select_pin_ctl(struct fpc1020_data *f,const char *name){(void)f;(void)name;return 0;}
static int old_hw_reset(struct fpc1020_data *f){(void)f;return 0;}
static struct regulator *regulator_get(struct device *d,const char *name){(void)d;assert(!strcmp(name,"fp_vdd_vreg"));assert(0);return NULL;}
static void regulator_put(struct regulator *r){(void)r;assert(0);}
'''
    old = production_function(before, "static int device_prepare(")
    for a, b in (("device_prepare(", "old_device_prepare("), ("irq_setup(", "old_irq_setup("),
                 ("vreg_setup(", "old_vreg_setup("), ("select_pin_ctl(", "old_select_pin_ctl("),
                 ("hw_reset(", "old_hw_reset(")):
        old = old.replace(a, b)
    old = re.sub(r"\bvreg\b", "old_vreg", old)
    old = re.sub(r"\bpower_cfg\b", "old_power_cfg", old)
    text += old
    for signature in (
        "static int reset_gpio_res(", "static int fpc_irq_wake_locked(", "static int irq_setup(",
        "static int vreg_setup(", "static int fpc_release_gpios_locked(", "static int fpc1020_request_named_gpio(",
        "static int select_pin_ctl(", "static int request_vreg_gpio(", "static int fpc_power_set_locked(",
        "static int hw_reset(", "static int power_reset(", "static int fpc_power_off_locked(",
        "static int device_prepare(", "static ssize_t request_vreg_gpio_set(", "static ssize_t power_ctrl_get(",
        "static ssize_t power_ctrl_set(", "static ssize_t hw_reset_set(", "static ssize_t device_prepare_set(",
        "static ssize_t power_cfg_set(", "static ssize_t wakeup_enable_set(", "static ssize_t handle_wakelock_cmd(",
        "static ssize_t irq_get(", "static ssize_t irq_enable_set(", "static irqreturn_t fpc1020_irq_handler(",
        "static int fpc_check_panel(", "static void fpc_screen_state_for_fingerprint_callback(",
        "static void fpc_register_panel_notifier_work(", "static int fpc_quiesce(", "static int fpc1020_probe(",
        "static int fpc1020_remove(", "static void fpc1020_shutdown(",
    ):
        text += production_function(current, signature)
    # Declare real mutually calling helpers without substituting their bodies.
    prototypes = """static int fpc1020_request_named_gpio(struct fpc1020_data*,const char*,int*);
static int select_pin_ctl(struct fpc1020_data*,const char*);
static int fpc_power_off_locked(struct fpc1020_data*);
"""
    return text.replace(BOUNDARIES, prototypes + BOUNDARIES, 1) + CASES


class FingerprintProductionTests(NativeTest, unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.compile(source(), "fpc-power-lifecycle-", extra_flags=("-fno-pie", "-no-pie"))
        paths = [FPC, BEFORE, KERNEL / "include/linux/soc/qcom/panel_event_notifier.h"]
        PROVENANCE[cls.__name__] = {"source_sha256": {str(p): hashlib.sha256(p.read_bytes()).hexdigest() for p in paths},
            "production_functions_executed": True, "v61_power_selector_bug_reproduced": True,
            "real_resource_ownership_error_unwind_tested": True, "hardware_executed": False,
            "fingerprint_templates_or_ta_touched": False,
            "limitations": ["regulator/GPIO/IRQ/pinctrl/workqueue/sysfs OS boundaries are doubles",
                            "SPI/TA fingerprint enrollment/authentication are not exercised"]}


CASES_NAMES = (
    "old-3v3-wrong-gpio", "probe-fail-alloc", "probe-fail-no-node", "probe-fail-pinctrl-defer",
    "probe-fail-irq-pinctrl", "probe-fail-regulator-defer", "probe-fail-regulator-error", "probe-fail-no-supply",
    "probe-fail-wake-source", "probe-fail-workqueue", "probe-fail-sysfs", "probe-fail-boot-enable",
    "request-fail-irq-defer", "request-fail-gpio-busy", "request-fail-input", "request-fail-pinctrl",
    "request-fail-mapping", "request-fail-zero-mapping", "request-fail-threaded-irq",
    "power-mode-real-dt-binding", "prepare-needs-request", "prepare-fail-load", "prepare-fail-enable",
    "prepare-fail-reset-first", "prepare-fail-reset-second", "prepare-fail-wake", "prepare-fail-load-unwind",
    "power-3v3-lifecycle", "gpio-supply-lifecycle", "enable-on-boot-real-power", "shared-regulator-own-vote",
    "prepare-idempotent", "request-release-powered-rejected", "mode-switch-powered-rejected", "irq-enable-balanced",
    "wake-enable-balanced", "real-irq-notification", "wakelock-verification", "power-reset-real-votes",
    "power-reset-enable-error", "disable-error-retains-owner", "reset-error-retains-vote-not-ready", "wake-disable-error-retains-owner",
    "disable-reset-error-still-drops-power", "force-disable-only-owned-vote", "invalid-sysfs-never-mutates",
    "power-read-actual-status", "panel-defer-then-register", "panel-registration-error-no-cookie",
    "panel-removal-during-register", "panel-screen-events", "shutdown-drains-before-wake-free",
    "prepare-rearm-after-power-cycle",
)
for case in CASES_NAMES:
    setattr(FingerprintProductionTests, "test_" + case.replace("-", "_"), lambda self, c=case: self.check(c))


if __name__ == "__main__":
    unittest.main()
