# SPDX-License-Identifier: GPL-2.0-only
"""Host-only kernel API doubles for executing the unmodified audio C bodies."""
from qseecom_test_support import KERNEL, production_function, without_includes
from test_audio_api_semantics import declaration

AUDIO = KERNEL.parent / "android_kernel_xiaomi_sm8450-modules-6.6/qcom/opensource/audio-kernel"

BASE = r'''
#include <assert.h>
#include <errno.h>
#include <limits.h>
#include <stdbool.h>
#include <stddef.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <stdarg.h>
#define GFP_KERNEL 0
#define __GFP_ZERO 0
#define EPROBE_DEFER 517
#define ENOTSUPP 524
#define IS_ERR(p) ((uintptr_t)(p) >= (uintptr_t)-4095)
#define PTR_ERR(p) ((int)(intptr_t)(p))
#define ERR_PTR(n) ((void *)(intptr_t)(n))
#define IS_ERR_OR_NULL(p) (!(p) || IS_ERR(p))
#define ARRAY_SIZE(a) (sizeof(a)/sizeof((a)[0]))
#define BIT(n) (1UL << (n))
#define min(a,b) ((a)<(b)?(a):(b))
#define container_of(p,t,m) ((t *)((char *)(p)-offsetof(t,m)))
#define READ_ONCE(x) (x)
#define WRITE_ONCE(x,v) ((x)=(v))
#define __init
#define __exit
#define IS_ENABLED(x) (x)
#define CONFIG_MIEV 0
typedef uint32_t u32;
typedef uint16_t u16;
typedef uint8_t u8;
struct mutex {bool initialized,held;};
#define DEFINE_MUTEX(n) struct mutex n={.initialized=true}
static int lock_init_count,lock_destroy_count;
static void mutex_init(struct mutex*m){assert(!m->initialized);m->initialized=true;lock_init_count++;}
static void mutex_lock(struct mutex*m){assert(m->initialized&&!m->held);m->held=true;}
static void mutex_unlock(struct mutex*m){assert(m->initialized&&m->held);m->held=false;}
static void mutex_destroy(struct mutex*m){assert(m->initialized&&!m->held);m->initialized=false;lock_destroy_count++;}
typedef struct {int value;} atomic_t;
static void atomic_set(atomic_t*a,int v){a->value=v;}
static int atomic_read(atomic_t*a){return a->value;}
static void atomic_inc(atomic_t*a){a->value++;}
static void atomic_dec(atomic_t*a){a->value--;}
static bool atomic_dec_and_test(atomic_t*a){return --a->value==0;}
static int fail_alloc=-1,allocation_calls,live_allocations;
static void *tracked_calloc(size_t n,size_t size){if(allocation_calls++==fail_alloc)return NULL;void*p=calloc(n,size);assert(p);live_allocations++;return p;}
static void *kcalloc(size_t n,size_t size,int flags){(void)flags;return tracked_calloc(n,size);}
static void *kzalloc(size_t size,int flags){return kcalloc(1,size,flags);}
static void kfree(void*p){if(p){assert(!IS_ERR(p)&&live_allocations>0);live_allocations--;free(p);}}
static void *krealloc_array(void*p,size_t n,size_t size,int flags){(void)flags;if(n&&size>SIZE_MAX/n)return NULL;if(allocation_calls++==fail_alloc)return NULL;void*q=realloc(p,n*size);assert(q);if(!p)live_allocations++;return q;}
struct device_node {const char *full_name;int refs,id;bool available;};
struct action {void(*fn)(void*);void*data;};
struct device {struct device_node *of_node;void *data;int refs,id;void *allocs[256];unsigned allocations;struct action actions[256];unsigned action_count;};
struct platform_device {struct device dev;};
static int fail_action=-1,action_calls,release_actions;
static void *devm_kcalloc(struct device*d,size_t n,size_t s,int flags){void*p=kcalloc(n,s,flags);if(p){assert(d->allocations<256);d->allocs[d->allocations++]=p;}return p;}
static void *devm_kzalloc(struct device*d,size_t s,int flags){return devm_kcalloc(d,1,s,flags);}
static void *devm_kmemdup(struct device*d,const void*src,size_t n,int flags){void*p=devm_kzalloc(d,n,flags);if(p)memcpy(p,src,n);return p;}
static void devm_kfree(struct device*d,void*p){for(unsigned i=0;i<d->allocations;i++)if(d->allocs[i]==p){d->allocs[i]=d->allocs[--d->allocations];kfree(p);return;}assert(!p);}
static int devm_add_action_or_reset(struct device*d,void(*fn)(void*),void*p){if(action_calls++==fail_action){fn(p);return -ENOMEM;}assert(d->action_count<256);d->actions[d->action_count++]=(struct action){fn,p};return 0;}
static void devm_release_action(struct device*d,void(*fn)(void*),void*p){for(unsigned i=0;i<d->action_count;i++)if(d->actions[i].fn==fn&&d->actions[i].data==p){memmove(&d->actions[i],&d->actions[i+1],(--d->action_count-i)*sizeof(d->actions[0]));release_actions++;fn(p);return;}assert(!"missing action");}
static void release_devres(struct device*d){while(d->action_count){struct action a=d->actions[--d->action_count];a.fn(a.data);}while(d->allocations)kfree(d->allocs[--d->allocations]);}
static void *dev_get_drvdata(struct device*d){return d->data;}
static void dev_set_drvdata(struct device*d,void*p){d->data=p;}
static void *platform_get_drvdata(struct platform_device*p){return p->dev.data;}
static void platform_set_drvdata(struct platform_device*p,void*d){p->dev.data=d;}
#define to_platform_device(d) container_of(d,struct platform_device,dev)
static struct device *get_device(struct device*d){if(d)d->refs++;return d;}
static void put_device(struct device*d){assert(d&&d->refs>0);d->refs--;}
static struct device_node *of_node_get(struct device_node*n){if(n)n->refs++;return n;}
static void of_node_put(void*p){struct device_node*n=p;if(n){assert(n->refs>0);n->refs--;}}
static bool of_device_is_available(struct device_node*n){return n&&n->available;}
static void log_message(const char*fmt,...){(void)fmt;}
#define pr_err(...) log_message(__VA_ARGS__)
#define pr_debug(...) log_message(__VA_ARGS__)
#define printk(...) log_message(__VA_ARGS__)
#define dev_info(d,...) ((void)(d),log_message(__VA_ARGS__))
#define dev_dbg(d,...) ((void)(d),log_message(__VA_ARGS__))
#define dev_err(d,...) ((void)(d),log_message(__VA_ARGS__))
static char events[4096];static unsigned event_count;
static void event(char c){assert(event_count+1<sizeof(events));events[event_count++]=c;events[event_count]=0;}
struct attribute {const char*name;unsigned mode;};
struct kobject;
struct sysfs_ops {ssize_t(*show)(struct kobject*,struct attribute*,char*);ssize_t(*store)(struct kobject*,struct attribute*,const char*,size_t);};
struct kobj_type {const struct sysfs_ops*sysfs_ops;void(*release)(struct kobject*);};
struct kobject {int refs;const struct kobj_type*type;bool added,file;};
static struct kobject kernel_object;static struct kobject *kernel_kobj=&kernel_object;
static int fail_kobject=-1,kobject_calls,fail_sysfs=-1,sysfs_calls,kobject_releases,sysfs_removes,sysfs_notifies;
static void kobject_init(struct kobject*k,const struct kobj_type*t){assert(!k->refs);k->refs=1;k->type=t;}
static int kobject_add(struct kobject*k,struct kobject*parent,const char*fmt,...){(void)parent;(void)fmt;assert(k->refs>0);if(kobject_calls++==fail_kobject)return -EEXIST;k->added=true;event('K');return 0;}
static int kobject_init_and_add(struct kobject*k,const struct kobj_type*t,struct kobject*p,const char*name){kobject_init(k,t);return kobject_add(k,p,"%s",name);}
static struct kobject *kobject_get(struct kobject*k){assert(k->refs>0);k->refs++;return k;}
static void kobject_del(struct kobject*k){assert(k->refs>0);k->added=false;event('d');}
static void kobject_put(struct kobject*k){assert(k->refs>0);if(!--k->refs){event('f');kobject_releases++;k->type->release(k);}}
static int sysfs_create_file(struct kobject*k,struct attribute*a){(void)a;assert(k->added);if(sysfs_calls++==fail_sysfs)return -EIO;k->file=true;event('S');return 0;}
static void sysfs_remove_file(struct kobject*k,struct attribute*a){(void)a;assert(k->refs>0);k->file=false;sysfs_removes++;event('s');}
static void sysfs_notify(struct kobject*k,const char*p,const char*n){(void)p;(void)n;assert(k->refs>0);sysfs_notifies++;}
static int kstrtoint(const char*s,int base,int*v){char*e;errno=0;long x=strtol(s,&e,base);if(errno||x<INT_MIN||x>INT_MAX)return -ERANGE;if(e==s||(*e&&strcmp(e,"\n")))return -EINVAL;*v=(int)x;return 0;}
static int kstrtouint(const char*s,int base,unsigned*v){int x,ret=kstrtoint(s,base,&x);if(ret||x<0)return -EINVAL;*v=x;return 0;}
struct clk {int unused;};
static struct clk vote_clock;static int clock_error,clock_calls,vote_error,vote_enables,vote_disables,clock_enables,clock_disables,clock_set_error;
static struct clk *devm_clk_get_optional(struct device*d,const char*n){(void)d;assert(!strcmp(n,"lpass_audio_hw_vote"));clock_calls++;if(clock_error)return ERR_PTR(clock_error);return &vote_clock;}
static int digital_cdc_rsc_mgr_hw_vote_enable(struct clk*c,struct device*d){(void)d;assert(c);if(vote_error)return vote_error;vote_enables++;event('v');return 0;}
static void digital_cdc_rsc_mgr_hw_vote_disable(struct clk*c,struct device*d){(void)d;assert(c);vote_disables++;event('V');}
struct dev_pm_qos_request {struct device*dev;unsigned latency;};
#define DEV_PM_QOS_RESUME_LATENCY 1
#define PM_QOS_CPU_LATENCY_DEFAULT_VALUE 2000
static struct device cpu_devs[64];static uint64_t possible_cpus=15;static unsigned long cpu_capacity[64];
static const uint64_t *cpu_possible_mask=&possible_cpus;
#define for_each_cpu(cpu,mask) for((cpu)=0;(cpu)<64;(cpu)++) if(*(mask)&(1ULL<<(cpu)))
static struct device *get_cpu_device(int n){assert(n>=0&&n<64);return cpu_devs[n].id<0?NULL:&cpu_devs[n];}
static unsigned long topology_get_cpu_scale(int n){assert(n>=0&&n<64);return cpu_capacity[n];}
static int fail_qos_add=-1,qos_add_calls,fail_qos_update=-1,qos_update_calls,qos_removes;
static int dev_pm_qos_add_request(struct device*d,struct dev_pm_qos_request*r,int t,unsigned value){assert(d&&t==1&&!r->dev);if(qos_add_calls++==fail_qos_add)return -ENOMEM;r->dev=d;r->latency=value;event('q');return 0;}
static bool dev_pm_qos_request_active(struct dev_pm_qos_request*r){return r->dev!=NULL;}
static int dev_pm_qos_update_request(struct dev_pm_qos_request*r,unsigned value){assert(r->dev);if(qos_update_calls++==fail_qos_update)return -EIO;r->latency=value;return 1;}
static int dev_pm_qos_remove_request(struct dev_pm_qos_request*r){assert(r->dev);r->dev=NULL;qos_removes++;event('Q');return 0;}
struct snd_soc_card;struct snd_soc_pcm_runtime;struct snd_soc_dai;struct snd_kcontrol;struct snd_ctl_elem_info;
struct snd_ctl_elem_value {union {struct {unsigned item[4];} enumerated;struct {long value[4];} integer;struct {unsigned char data[512];} bytes;} value;};
struct snd_kcontrol_new {int iface;const char*name;unsigned access;int(*info)(struct snd_kcontrol*,struct snd_ctl_elem_info*);int(*get)(struct snd_kcontrol*,struct snd_ctl_elem_value*);int(*put)(struct snd_kcontrol*,struct snd_ctl_elem_value*);unsigned long private_value;};
struct snd_kcontrol {void*private_data;unsigned long private_value;void(*private_free)(struct snd_kcontrol*);};
struct snd_info_entry {int unused;};struct pinctrl {int unused;};struct prm_earpa_hw_intf_config {const char*backend_used;};
struct snd_card {struct snd_kcontrol*controls[128];unsigned count;};
struct snd_soc_component {struct snd_soc_card*card;struct device*dev;const char*name_prefix;};
struct snd_soc_dai {struct snd_soc_component*component;};
struct snd_soc_dai_link_component {const char*name,*dai_name;struct device_node*of_node;};
struct snd_soc_dai_link {const char*name,*stream_name;struct snd_soc_dai_link_component*codecs;unsigned num_codecs;};
struct snd_soc_card {struct device*dev;void*data;const char*name;struct snd_soc_dai_link*dai_link;unsigned num_links;struct snd_card*snd_card;bool instantiated,probed;int(*probe)(struct snd_soc_card*);int(*remove)(struct snd_soc_card*);int(*late_probe)(struct snd_soc_card*);};
struct snd_soc_pcm_runtime {struct snd_soc_card*card;struct snd_soc_dai_link*dai_link;unsigned num;struct snd_soc_component*component;struct snd_soc_dai*codec[8];};
static void *snd_soc_card_get_drvdata(struct snd_soc_card*c){return c?c->data:NULL;}
static void snd_soc_card_set_drvdata(struct snd_soc_card*c,void*p){c->data=p;}
static bool snd_soc_card_is_instantiated(struct snd_soc_card*c){return c&&c->instantiated;}
static void *snd_kcontrol_chip(struct snd_kcontrol*k){return k->private_data;}
static struct snd_soc_component *snd_soc_kcontrol_component(struct snd_kcontrol*k){return k->private_data;}
static struct snd_soc_component *snd_soc_rtdcom_lookup(struct snd_soc_pcm_runtime*r,const char*n){(void)n;return r->component;}
static int fail_control=-1,control_calls,control_add_error;
static struct snd_kcontrol *snd_soc_cnew(const struct snd_kcontrol_new*t,void*data,const char*name,const char*prefix){(void)name;(void)prefix;if(control_calls++==fail_control)return NULL;struct snd_kcontrol*k=kzalloc(sizeof(*k),GFP_KERNEL);if(k){k->private_data=data;k->private_value=t->private_value;}return k;}
static void snd_ctl_free_one(struct snd_kcontrol*k){if(!k)return;if(k->private_free)k->private_free(k);kfree(k);}
static int snd_ctl_add(struct snd_card*c,struct snd_kcontrol*k){assert(k);if(control_add_error){snd_ctl_free_one(k);return control_add_error;}assert(c->count<128);c->controls[c->count++]=k;return 0;}
static void free_controls(struct snd_card*c){while(c->count)snd_ctl_free_one(c->controls[--c->count]);}
#define SNDRV_CTL_ELEM_TYPE_BYTES 1
#define SNDRV_CTL_ELEM_IFACE_MIXER 1
#define SNDRV_CTL_ELEM_ACCESS_READWRITE 3
struct snd_ctl_elem_info {unsigned type,count;};
#define SOC_ENUM_SINGLE_EXT_DECL(n,t) unsigned n
#define SOC_ENUM_EXT(n,e,g,p) {.name=(n),.get=(g),.put=(p),.private_value=(unsigned long)&(e)}
#define asoc_rtd_to_codec(r,i) ((r)->codec[i])
#define for_each_rtd_codec_dais(r,i,d) for((i)=0;(unsigned)(i)<(r)->dai_link->num_codecs && ((d)=(r)->codec[i]);(i)++)
static size_t host_strlcpy(char*d,const char*s,size_t n){size_t len=strlen(s);if(n){size_t k=len<n-1?len:n-1;memcpy(d,s,k);d[k]=0;}return len;}
#define strlcpy host_strlcpy
static char *strnstr(const char*s,const char*n,size_t len){size_t k=strlen(n);for(size_t i=0;i+k<=len;i++)if(!strncmp(s+i,n,k))return (char*)s+i;return NULL;}
static struct device_node root_node={.full_name="sound",.available=true},pin_nodes[16];
static int missing_node=-1,ssr_count=3,phandle_count_error;
static struct device_node *of_parse_phandle(struct device_node*n,const char*name,int index){assert(n==&root_node);int id=0;
 if(!strcmp(name,"fsa4480-i2c-handle"))id=0;else if(strstr(name,"cdc-dmic"))id=1+(name[13]-'0')/2;
 else if(!strcmp(name,"qcom,msm_audio_ssr_devs"))id=11+index;else if(!strcmp(name,"qcom,uart-audio-sw-gpio"))id=10;
 else if(strstr(name,"mi2s-gpios")){const char*names[]={"qcom,pri-mi2s-gpios","qcom,sec-mi2s-gpios","qcom,tert-mi2s-gpios","qcom,quat-mi2s-gpios","qcom,quin-mi2s-gpios","qcom,sen-mi2s-gpios"};for(int i=0;i<6;i++)if(!strcmp(name,names[i]))id=5+i;}
 else assert(!"unknown phandle");assert(id>=0&&id<16);return id==missing_node?NULL:of_node_get(&pin_nodes[id]);}
static int of_count_phandle_with_args(struct device_node*n,const char*p,const char*c){assert(n==&root_node&&!c&&!strcmp(p,"qcom,msm_audio_ssr_devs"));return phandle_count_error?phandle_count_error:ssr_count;}
static int of_property_read_u32(struct device_node*n,const char*p,void*out){assert(n==&root_node);*(u32*)out=0;if(!strcmp(p,"qcom,tdm-max-slots"))*(u32*)out=4;return 0;}
static int of_property_read_u32_array(struct device_node*n,const char*p,u32*out,unsigned count){assert(n==&root_node);(void)p;for(unsigned i=0;i<count;i++)out[i]=1;return 0;}
static int pin_error,pin_actives,pin_sleeps;
static int msm_cdc_pinctrl_select_active_state(struct device_node*n){assert(n&&n->refs>0);if(pin_error)return pin_error;pin_actives++;return 0;}
static int msm_cdc_pinctrl_select_sleep_state(struct device_node*n){assert(n&&n->refs>0);if(pin_error)return pin_error;pin_sleeps++;return 0;}
static int msm_cdc_pinctrl_set_wakeup_capable(struct device_node*n,bool b){assert(n&&!b&&n->refs>0);return 0;}
static int close_all_count,ion_crashes;
static void spf_core_apm_close_all(void){close_all_count++;}
static void msm_audio_ion_crash_handler(void){ion_crashes++;}
struct snd_pcm_hw_params {unsigned rate,format;};struct snd_pcm_runtime {unsigned rate;};
struct snd_pcm_substream {struct snd_soc_pcm_runtime*private_data;struct snd_pcm_runtime*runtime;const char*name;int stream;};
#define params_rate(p) ((p)->rate)
#define params_format(p) ((p)->format)
#define SNDRV_PCM_FORMAT_S16_LE 1
#define SNDRV_PCM_FORMAT_S24_LE 2
#define SNDRV_PCM_FORMAT_S24_3LE 3
#define SNDRV_PCM_FORMAT_S32_LE 4
struct clk_cfg {int clk_id;unsigned clk_freq_in_hz,clk_attri,clk_root;};
#define CLOCK_ATTRIBUTE_INVERT_COUPLE_NO 1
#define CLOCK_ATTRIBUTE_COUPLE_NO 1
#define CLOCK_ROOT_DEFAULT 0
#define CLOCK_ID_PRI_MI2S_IBIT 1
#define CLOCK_ID_SEP_MI2S_IBIT 2
#define CLOCK_ID_TER_MI2S_IBIT 3
#define CLOCK_ID_QUAD_MI2S_IBIT 4
#define CLOCK_ID_QUI_MI2S_IBIT 5
#define CLOCK_ID_SEN_MI2S_IBIT 6
#define CLOCK_ID_PRI_TDM_IBIT 7
#define CLOCK_ID_SEP_TDM_IBIT 8
#define CLOCK_ID_TER_TDM_IBIT 9
#define CLOCK_ID_QUAD_TDM_IBIT 10
#define CLOCK_ID_QUI_TDM_IBIT 11
#define CLOCK_ID_SEN_TDM_IBIT 12
static int audio_prm_set_lpass_clk_cfg(struct clk_cfg*c,int enable){assert(c->clk_id>0);if(clock_set_error)return clock_set_error;if(enable)clock_enables++;else clock_disables++;return 0;}
static int snd_soc_dai_get_channel_map(struct snd_soc_dai*d,u32*tx,u32*t,u32*rx,u32*r){assert(d);*tx=0;*rx=1;r[0]=1;t[0]=0;return 0;}
static void init_fixture(void){for(int i=0;i<64;i++){cpu_devs[i].id=i;cpu_capacity[i]=i<2?512:1024;}for(int i=0;i<16;i++)pin_nodes[i]=(struct device_node){.id=i,.available=true};}
static void assert_clean(void){assert(!live_allocations);for(int i=0;i<16;i++)assert(!pin_nodes[i].refs);for(int i=0;i<64;i++)assert(!cpu_devs[i].refs);}
'''


def common_source():
    text = (AUDIO / "asoc/msm_common.c").read_text()
    header = without_includes((AUDIO / "asoc/msm_common.h").read_text())
    declarations = declaration(text, "struct snd_card_pdata {")
    declarations += declaration(text, "struct chmap_pdata {")
    declarations += "static struct snd_card_pdata *snd_card_pdata;\nstatic DEFINE_MUTEX(snd_card_sysfs_lock);\n"
    constants = r'''
#define to_asoc_mach_common_pdata(k) container_of(k,struct msm_common_pdata,aud_dev_kobj)
#define MAX_USR_INPUT 10
#define DEVICE_ENABLE 1
#define DEVICE_DISABLE 0
#define BUF_SZ 32
#define DIR_SZ 10
#define MAX_CODEC_DAI 8
#define MAX_PORT 20
#define ARRAY_SZ 21
#define CODEC_CHMAP "Channel Map"
#define TDM_SLOT_WIDTH_BITS 32
#define TDM_MAX_SLOTS 4
#define MI2S_NUM_CHANNELS 2
#define SAMPLING_RATE_44P1KHZ 44100
#define SAMPLING_RATE_88P2KHZ 88200
#define SAMPLING_RATE_176P4KHZ 176400
#define SAMPLING_RATE_352P8KHZ 352800
#define MSM_LL_QOS_VALUE 300
enum {SLIM=1,CODEC_DMA};
static struct attribute device_state_attr={.name="state"},card_state_attr={.name="card_state"};
'''
    order = ["static ssize_t aud_dev_sysfs_store(", "static void aud_dev_release("]
    bodies = "".join(production_function(text, sig) for sig in order)
    bodies += declaration(text, "static const struct sysfs_ops aud_dev_sysfs_ops =")
    bodies += declaration(text, "static const struct kobj_type aud_dev_ktype =")
    for sig in ("static int aud_dev_sysfs_init(", "int snd_card_notify_user(",
                "int snd_card_set_card_status(", "static ssize_t snd_card_sysfs_show(",
                "static ssize_t snd_card_sysfs_store(", "static void snd_card_sysfs_release("):
        bodies += production_function(text, sig)
    bodies += declaration(text, "static const struct sysfs_ops snd_card_sysfs_ops =")
    bodies += declaration(text, "static const struct kobj_type snd_card_ktype =")
    for sig in ("int snd_card_sysfs_init(", "void snd_card_sysfs_deinit(",
                "static void check_userspace_service_state(", "static int get_mi2s_tdm_auxpcm_intf_index(",
                "static bool is_fractional_sample_rate(", "static int get_mi2s_clk_id(", "static int get_tdm_clk_id(",
                "int mi2s_tdm_hw_vote_req(", "int msm_common_snd_hw_params(", "int msm_common_snd_startup(",
                "void msm_common_snd_shutdown(", "static void msm_audio_remove_qos_request(",
                "static int msm_audio_add_qos_request(", "int msm_common_snd_init(",
                "void msm_common_snd_deinit(", "int msm_channel_map_info(", "int msm_channel_map_get(",
                "void msm_common_get_backend_name(", "static int msm_audio_update_qos_request(",
                "static int msm_qos_ctl_put(", "static int msm_qos_ctl_get("):
        bodies += production_function(text, sig)
    bodies += "static unsigned qos_vote;\n" + declaration(text, "static const struct snd_kcontrol_new card_pm_qos_controls[] =")
    for sig in ("static void msm_qos_ctl_free(", "static int register_pm_qos_latency_controls(",
                "static void msm_channel_map_free(", "int msm_common_dai_link_init("):
        bodies += production_function(text, sig)
    return header + constants + declarations + bodies
