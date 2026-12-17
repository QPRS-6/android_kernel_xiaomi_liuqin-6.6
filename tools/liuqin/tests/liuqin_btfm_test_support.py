# SPDX-License-Identifier: GPL-2.0-only
"""Host-only boundary doubles; execute current BTFM and SLIMbus C unchanged."""
from pathlib import Path
import re

from qseecom_test_support import KERNEL, production_function, without_includes

BT = KERNEL / "drivers/bluetooth"
SLIM = KERNEL / "drivers/slimbus"

BASE = r'''
#include <assert.h>
#include <errno.h>
#include <limits.h>
#include <pthread.h>
#include <stdarg.h>
#include <stdatomic.h>
#include <stdbool.h>
#include <stddef.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/types.h>
typedef uint8_t u8;
typedef uint16_t u16;
typedef uint32_t u32;
typedef int32_t s32;
typedef uint16_t __u16;
typedef unsigned long kernel_ulong_t;
#define __packed __attribute__((packed))
#define __init
#define __exit
#define GFP_KERNEL 0
#define EPROBE_DEFER 517
#define ARRAY_SIZE(a) (sizeof(a) / sizeof((a)[0]))
#define BIT(n) (1UL << (n))
#define READ_ONCE(v) __atomic_load_n(&(v), __ATOMIC_ACQUIRE)
#define WRITE_ONCE(v,x) __atomic_store_n(&(v),(x),__ATOMIC_RELEASE)
#define ERR_PTR(e) ((void *)(intptr_t)(e))
#define PTR_ERR(p) ((long)(intptr_t)(p))
#define IS_ERR(p) ((uintptr_t)(p) >= (uintptr_t)-4095)
#define IS_ERR_OR_NULL(p) (!(p) || IS_ERR(p))
#define container_of(p,t,m) ((t *)((char *)(p) - offsetof(t,m)))
#define EXPORT_SYMBOL_GPL(...)
#define MODULE_LICENSE(...)
#define MODULE_DESCRIPTION(...)
#define MODULE_DEVICE_TABLE(...)
#define module_driver(...)
struct mutex {pthread_mutex_t native; bool initialized;};
#define DEFINE_MUTEX(n) struct mutex n = {PTHREAD_MUTEX_INITIALIZER, true}
static _Thread_local const void *held_locks[32];
static _Thread_local unsigned held_count;
static atomic_int locks_initialized, locks_destroyed;
static void remember_lock(const void *m) {
    assert(held_count < ARRAY_SIZE(held_locks));
    for(unsigned i=0; i<held_count; i++) assert(held_locks[i] != m);
    held_locks[held_count++]=m;
}
static bool lock_is_held(const void *m) {
    for(unsigned i=0;i<held_count;i++) if(held_locks[i]==m) return true;
    return false;
}
static void forget_lock(const void *m) {
    unsigned i;for(i=0;i<held_count;i++)if(held_locks[i]==m)break;
    assert(i<held_count);held_locks[i]=held_locks[--held_count];
}
static void mutex_init(struct mutex *m) {
    assert(!m->initialized);assert(!pthread_mutex_init(&m->native,NULL));
    m->initialized=true;atomic_fetch_add(&locks_initialized,1);
}
static void mutex_lock(struct mutex *m) {
    assert(m->initialized && !lock_is_held(m));
    assert(!pthread_mutex_lock(&m->native));remember_lock(m);
}
static void mutex_unlock(struct mutex *m) {
    assert(m->initialized && lock_is_held(m));forget_lock(m);
    assert(!pthread_mutex_unlock(&m->native));
}
static void mutex_destroy(struct mutex *m) {
    assert(m->initialized && !lock_is_held(m));
    assert(!pthread_mutex_destroy(&m->native));m->initialized=false;
    atomic_fetch_add(&locks_destroyed,1);
}
#define lockdep_assert_held(m) assert(lock_is_held(m))
typedef struct mutex spinlock_t;
#define DEFINE_SPINLOCK(n) spinlock_t n={PTHREAD_MUTEX_INITIALIZER,true}
static void spin_lock_init(spinlock_t *m) {mutex_init(m);}
static void spin_lock(spinlock_t *m) {mutex_lock(m);}
static void spin_unlock(spinlock_t *m) {mutex_unlock(m);}
#define spin_lock_irqsave(m,flags) do {(flags)=0;spin_lock(m);} while(0)
#define spin_unlock_irqrestore(m,flags) do {(void)(flags);spin_unlock(m);} while(0)
typedef struct {atomic_int value;} atomic_t;
static void atomic_set(atomic_t *a,int n){atomic_store(&a->value,n);}
static int atomic_read(const atomic_t *a){return atomic_load(&a->value);}
static void atomic_inc(atomic_t *a){atomic_fetch_add(&a->value,1);}
struct kref {atomic_int refs;};
static void kref_init(struct kref *r){atomic_init(&r->refs,1);}
static void kref_get(struct kref *r){assert(atomic_fetch_add(&r->refs,1)>0);}
static void kref_put(struct kref *r,void(*release)(struct kref *)){
    int n=atomic_fetch_sub(&r->refs,1);assert(n>0);if(n==1)release(r);
}
struct module {atomic_int refs;bool going;};
static struct module host_module;
#define THIS_MODULE (&host_module)
static bool try_module_get(struct module *m){if(m->going)return false;atomic_fetch_add(&m->refs,1);return true;}
static void module_put(struct module *m){assert(atomic_fetch_sub(&m->refs,1)>0);}
struct list_head {struct list_head *next,*prev;};
static void INIT_LIST_HEAD(struct list_head *h){h->next=h;h->prev=h;}
static void list_add_tail(struct list_head *n,struct list_head *h){
    n->prev=h->prev;n->next=h;h->prev->next=n;h->prev=n;
}
static void list_del(struct list_head *n){assert(n->next&&n->prev);n->prev->next=n->next;n->next->prev=n->prev;n->next=n->prev=NULL;}
struct completion {int unused;};struct ida {int unused;};struct idr {int unused;};
struct bus_type {int unused;};
struct device_node {bool available;};
struct device_driver {const char *name;struct module *owner;};
struct action {void(*fn)(void *);void *arg;};
struct device {
    char name[96];_Atomic(void *) data;atomic_int refs;struct device_node *of_node;
    struct device_driver *driver;struct bus_type *bus;struct action actions[8];unsigned action_count;
};
static void *dev_get_drvdata(const struct device *d){return atomic_load(&d->data);}
static void dev_set_drvdata(struct device *d,void *p){atomic_store(&d->data,p);}
static struct device *get_device(struct device *d){assert(d&&atomic_fetch_add(&d->refs,1)>0);return d;}
static void put_device(struct device *d){assert(d&&atomic_fetch_sub(&d->refs,1)>0);}
static bool of_device_is_available(struct device_node *n){return n&&n->available;}
static int name_error,action_error,action_calls,fail_action_at=-1;
static int dev_set_name(struct device *d,const char *fmt,...){
    if(name_error)return name_error;va_list ap;va_start(ap,fmt);
    assert(vsnprintf(d->name,sizeof(d->name),fmt,ap)>0);va_end(ap);return 0;
}
static int devm_add_action_or_reset(struct device *d,void(*fn)(void *),void *p){
    int call=action_calls++;
    if(action_error&&(fail_action_at<0||call==fail_action_at)){fn(p);return action_error;}
    assert(d->action_count<ARRAY_SIZE(d->actions));d->actions[d->action_count++]=(struct action){fn,p};return 0;
}
static void devm_release_action(struct device *d,void(*fn)(void *),void *p){
    unsigned i;for(i=0;i<d->action_count;i++)if(d->actions[i].fn==fn&&d->actions[i].arg==p)break;
    assert(i<d->action_count);memmove(&d->actions[i],&d->actions[i+1],(--d->action_count-i)*sizeof(d->actions[0]));fn(p);
}
static void devm_remove_action(struct device *d,void(*fn)(void *),void *p){
    unsigned i;for(i=0;i<d->action_count;i++)if(d->actions[i].fn==fn&&d->actions[i].arg==p)break;
    assert(i<d->action_count);memmove(&d->actions[i],&d->actions[i+1],(--d->action_count-i)*sizeof(d->actions[0]));
}
static void host_release_devres(struct device *d){
    while(d->action_count){struct action a=d->actions[--d->action_count];a.fn(a.arg);}
}
static void log_message(const char *fmt,...){(void)fmt;}
#define pr_err(...) log_message(__VA_ARGS__)
#define pr_debug(...) log_message(__VA_ARGS__)
#define pr_info(...) log_message(__VA_ARGS__)
#define dev_err(d,...) ((void)(d),log_message(__VA_ARGS__))
#define dev_dbg(d,...) ((void)(d),log_message(__VA_ARGS__))
struct allocation {void *p;size_t bytes;};
static struct allocation allocations[512];
static pthread_mutex_t alloc_lock=PTHREAD_MUTEX_INITIALIZER;
static int allocation_calls,fail_allocation=-1,live_allocations;
static void *host_alloc(size_t n,size_t size){
    assert(!pthread_mutex_lock(&alloc_lock));
    if(allocation_calls++==fail_allocation){assert(!pthread_mutex_unlock(&alloc_lock));return NULL;}
    assert(n&&size&&n<=SIZE_MAX/size);void *p=calloc(n,size);assert(p);
    unsigned i;for(i=0;i<ARRAY_SIZE(allocations);i++)if(!allocations[i].p)break;
    assert(i<ARRAY_SIZE(allocations));allocations[i]=(struct allocation){p,n*size};live_allocations++;
    assert(!pthread_mutex_unlock(&alloc_lock));return p;
}
static void *kcalloc(size_t n,size_t size,int flags){(void)flags;return host_alloc(n,size);}
static void *kzalloc(size_t size,int flags){return kcalloc(1,size,flags);}
static void *kmemdup(const void *s,size_t n,int flags){void *p=kzalloc(n,flags);if(p)memcpy(p,s,n);return p;}
static void kfree(const void *allocation){
    void *p=(void *)allocation;
    if(!p)return;assert(!IS_ERR(p));assert(!pthread_mutex_lock(&alloc_lock));
    unsigned i;for(i=0;i<ARRAY_SIZE(allocations);i++)if(allocations[i].p==p)break;
    assert(i<ARRAY_SIZE(allocations));allocations[i].p=NULL;live_allocations--;free(p);
    assert(!pthread_mutex_unlock(&alloc_lock));
}
typedef void (*dr_release_t)(struct device *,void *);
typedef int (*dr_match_t)(struct device *,void *,void *);
struct host_devres {dr_release_t release;struct device *dev;unsigned long data[];};
static void *devres_alloc(dr_release_t release,size_t bytes,int flags){
    struct host_devres *r=kzalloc(sizeof(*r)+bytes,flags);if(!r)return NULL;r->release=release;return r->data;
}
static void host_devres_release(void *data){
    struct host_devres *r=container_of(data,struct host_devres,data);r->release(r->dev,data);kfree(r);
}
static void devres_add(struct device *d,void *data){
    struct host_devres *r=container_of(data,struct host_devres,data);r->dev=d;
    assert(d->action_count<ARRAY_SIZE(d->actions));d->actions[d->action_count++]=(struct action){host_devres_release,data};
}
static void *devres_find(struct device *d,dr_release_t release,dr_match_t match,void *match_data){
    for(unsigned n=d->action_count;n;n--){struct action *a=&d->actions[n-1];
        if(a->fn!=host_devres_release)continue;
        struct host_devres *r=container_of(a->arg,struct host_devres,data);
        if(r->release==release&&(!match||match(d,r->data,match_data)))return r->data;
    }return NULL;
}
static char *kasprintf(int flags,const char *fmt,...){
    (void)flags;va_list ap;va_start(ap,fmt);va_list copy;va_copy(copy,ap);
    int n=vsnprintf(NULL,0,fmt,copy);va_end(copy);assert(n>=0);
    char *s=host_alloc(n+1,1);if(s)vsnprintf(s,n+1,fmt,ap);va_end(ap);return s;
}
static unsigned hweight32(unsigned long n){return __builtin_popcount((unsigned)n);}
#define for_each_set_bit(i,p,n) for((i)=0;(i)<(n);(i)++)if(*(p)&BIT(i))
struct work_struct {void(*fn)(struct work_struct *);bool pending,running;};
static pthread_mutex_t work_lock=PTHREAD_MUTEX_INITIALIZER;
static pthread_cond_t work_changed=PTHREAD_COND_INITIALIZER;
static struct work_struct *work_queue[16];static unsigned work_count;
#define INIT_WORK(w,f) do{(w)->fn=(f);(w)->pending=false;(w)->running=false;}while(0)
static bool schedule_work(struct work_struct *w){
    assert(!pthread_mutex_lock(&work_lock));bool queued=!w->pending;
    if(queued){assert(work_count<ARRAY_SIZE(work_queue));w->pending=true;work_queue[work_count++]=w;}
    assert(!pthread_mutex_unlock(&work_lock));return queued;
}
static void cancel_work_sync(struct work_struct *w){
    assert(!pthread_mutex_lock(&work_lock));
    for(unsigned i=0;i<work_count;)if(work_queue[i]==w){work_queue[i]=work_queue[--work_count];}else i++;
    w->pending=false;while(w->running)assert(!pthread_cond_wait(&work_changed,&work_lock));
    assert(!pthread_mutex_unlock(&work_lock));
}
static void host_flush_work(void){
    for(;;){assert(!pthread_mutex_lock(&work_lock));if(!work_count){assert(!pthread_mutex_unlock(&work_lock));break;}
        struct work_struct *w=work_queue[--work_count];w->pending=false;w->running=true;
        assert(!pthread_mutex_unlock(&work_lock));w->fn(w);
        assert(!pthread_mutex_lock(&work_lock));w->running=false;pthread_cond_broadcast(&work_changed);
        assert(!pthread_mutex_unlock(&work_lock));}
}
static unsigned sleep_calls;
static void msleep(unsigned n){assert(n==200);sleep_calls++;}
static unsigned long jiffies=1;
#define msecs_to_jiffies(n) ((unsigned long)(n))
#define time_before(a,b) ((long)((a)-(b))<0)
static void usleep_range(unsigned int lo,unsigned int hi){assert(lo<=hi);jiffies++;}
struct inode {int unused;};struct file {void *private_data;};
struct file_operations {
    struct module *owner;int(*open)(struct inode *,struct file *);int(*release)(struct inode *,struct file *);
    long(*unlocked_ioctl)(struct file *,unsigned int,unsigned long);
    long(*compat_ioctl)(struct file *,unsigned int,unsigned long);long(*llseek)(void);
};
static long no_llseek(void){return -ESPIPE;}
#define MISC_DYNAMIC_MINOR 255
struct miscdevice {int minor;const char *name;const struct file_operations *fops;struct device *parent;unsigned mode;};
static struct miscdevice *published_misc;static int misc_error,misc_registers,misc_deregisters;
static int misc_register(struct miscdevice *m){
    misc_registers++;if(misc_error)return misc_error;assert(!published_misc&&m->parent&&m->mode==0600);
    assert(!strcmp(m->name,"btfmslim"));assert(m->fops->owner==THIS_MODULE);published_misc=m;return 0;
}
static void misc_deregister(struct miscdevice *m){assert(published_misc==m);published_misc=NULL;misc_deregisters++;}
#define SNDRV_PCM_STREAM_PLAYBACK 0
#define SNDRV_PCM_STREAM_CAPTURE 1
#define SNDRV_PCM_FORMAT_S16_LE 2
#define SNDRV_PCM_FMTBIT_S16_LE (1ULL << SNDRV_PCM_FORMAT_S16_LE)
#define SNDRV_PCM_RATE_8000 BIT(0)
#define SNDRV_PCM_RATE_16000 BIT(1)
#define SNDRV_PCM_RATE_44100 BIT(2)
#define SNDRV_PCM_RATE_48000 BIT(3)
#define SNDRV_PCM_RATE_88200 BIT(4)
#define SNDRV_PCM_RATE_96000 BIT(5)
#define SNDRV_PCM_RATE_192000 BIT(6)
#define SNDRV_PCM_TRIGGER_START 0
#define SNDRV_PCM_TRIGGER_STOP 1
#define SNDRV_PCM_TRIGGER_PAUSE_PUSH 2
#define SNDRV_PCM_TRIGGER_PAUSE_RELEASE 3
#define SNDRV_PCM_TRIGGER_SUSPEND 4
#define SNDRV_PCM_TRIGGER_RESUME 5
struct snd_pcm {bool nonatomic;};
struct snd_pcm_substream {int stream;struct snd_pcm *pcm;};
struct snd_pcm_hw_params {unsigned rate,width,channels,format;};
#define params_rate(p) ((p)->rate)
#define params_width(p) ((p)->width)
#define params_channels(p) ((p)->channels)
#define params_format(p) ((p)->format)
struct snd_soc_dai;struct snd_soc_component;struct snd_soc_card;
struct snd_ctl_elem_value {union {struct {long value[4];}integer;}value;};
struct snd_ctl_elem_info {int unused;};
struct snd_kcontrol {struct snd_soc_component *component;};
struct snd_kcontrol_new {
    unsigned iface,access;const char *name;unsigned long private_value;
    int(*info)(struct snd_kcontrol *,struct snd_ctl_elem_info *);
    int(*get)(struct snd_kcontrol *,struct snd_ctl_elem_value *);
    int(*put)(struct snd_kcontrol *,struct snd_ctl_elem_value *);
};
#define SNDRV_CTL_ELEM_IFACE_MIXER 2
#define SNDRV_CTL_ELEM_ACCESS_READ 1
#define SNDRV_CTL_ELEM_ACCESS_VOLATILE 4
static int snd_soc_info_bool_ext(struct snd_kcontrol *k,struct snd_ctl_elem_info *i){(void)k;(void)i;return 0;}
#define SOC_SINGLE_BOOL_EXT(n,d,g,p) {.iface=SNDRV_CTL_ELEM_IFACE_MIXER,.name=(n),.info=snd_soc_info_bool_ext,.get=(g),.put=(p),.private_value=(d)}
struct snd_soc_dai_ops {
    int(*startup)(struct snd_pcm_substream *,struct snd_soc_dai *);
    void(*shutdown)(struct snd_pcm_substream *,struct snd_soc_dai *);
    int(*hw_params)(struct snd_pcm_substream *,struct snd_pcm_hw_params *,struct snd_soc_dai *);
    int(*hw_free)(struct snd_pcm_substream *,struct snd_soc_dai *);
    int(*prepare)(struct snd_pcm_substream *,struct snd_soc_dai *);
    int(*trigger)(struct snd_pcm_substream *,int,struct snd_soc_dai *);
    int(*set_channel_map)(struct snd_soc_dai *,unsigned,unsigned *,unsigned,unsigned *);
    int(*get_channel_map)(struct snd_soc_dai *,unsigned *,unsigned *,unsigned *,unsigned *);
};
struct snd_soc_pcm_stream {const char *stream_name;unsigned rates,rate_max,rate_min,channels_min,channels_max;uint64_t formats;};
struct snd_soc_dai_driver {const char *name;unsigned id;struct snd_soc_pcm_stream playback,capture;const struct snd_soc_dai_ops *ops;};
struct snd_soc_component_driver {
    const char *name;int(*probe)(struct snd_soc_component *);void(*remove)(struct snd_soc_component *);
    unsigned int(*read)(struct snd_soc_component *,unsigned);int(*write)(struct snd_soc_component *,unsigned,unsigned);
};
struct snd_soc_component {struct device *dev;struct snd_soc_card *card;const struct snd_soc_component_driver *driver;};
struct snd_soc_dai {int id;unsigned rate;const char *name;struct device *dev;struct snd_soc_component *component;};
struct snd_soc_dai_link {bool nonatomic;unsigned num_codecs;};
struct snd_soc_pcm_runtime {struct snd_soc_dai_link *dai_link;struct snd_soc_dai *codecs[2];};
struct snd_soc_card {struct snd_soc_pcm_runtime *rtds;unsigned count;};
#define for_each_card_rtds(c,r) for((r)=(c)->rtds;(r)<(c)->rtds+(c)->count;(r)++)
#define for_each_rtd_codec_dais(r,i,d) for((i)=0;(i)<(r)->dai_link->num_codecs&&((d)=(r)->codecs[i]);(i)++)
static void *snd_soc_component_get_drvdata(struct snd_soc_component *c){return c?dev_get_drvdata(c->dev):NULL;}
static struct snd_soc_component *snd_soc_kcontrol_component(struct snd_kcontrol *k){return k->component;}
static struct snd_soc_component host_component;static bool component_registered,component_probed;
static int register_error,control_error,codec_registers,codec_unregisters,controls_added;
static void *managed_codec_storage;
static void host_soc_storage_release(void *p){
    assert(!component_registered&&managed_codec_storage==p);
    managed_codec_storage=NULL;kfree(p);
}
static int snd_soc_register_component(struct device *d,const struct snd_soc_component_driver *driver,
                                     struct snd_soc_dai_driver *dais,unsigned count){
    codec_registers++;if(register_error)return register_error;
    assert(!component_registered&&count==4);assert(!driver->read&&!driver->write);
    assert(!strcmp(d->name,"btfmslim_slave"));
    for(unsigned i=0;i<count;i++){assert(dais[i].id==i);assert(dais[i].ops);}
    managed_codec_storage=kzalloc(16,GFP_KERNEL);if(!managed_codec_storage)return -ENOMEM;
    assert(d->action_count<ARRAY_SIZE(d->actions));
    d->actions[d->action_count++]=(struct action){host_soc_storage_release,managed_codec_storage};
    host_component=(struct snd_soc_component){.dev=d,.driver=driver};component_registered=true;return 0;
}
static void snd_soc_unregister_component(struct device *d){
    assert(component_registered&&managed_codec_storage&&host_component.dev==d);codec_unregisters++;
    if(component_probed)host_component.driver->remove(&host_component);
    component_registered=component_probed=false;host_component.card=NULL;
}
static int snd_soc_add_component_controls(struct snd_soc_component *c,const struct snd_kcontrol_new *k,unsigned n){
    assert(c==&host_component&&n==2);assert(k[0].get&&!k[0].put);
    assert(k[0].access==(SNDRV_CTL_ELEM_ACCESS_READ|SNDRV_CTL_ELEM_ACCESS_VOLATILE));
    if(control_error)return control_error;controls_added++;return 0;
}
'''

BOUNDARIES = r'''
struct bus_type slimbus_bus;
static struct slim_driver btfm_slim_driver;
static int btfm_slim_status(struct slim_device *,enum slim_device_status);
static struct slim_device endpoint,query_pgd,query_ifd;
static struct slim_controller controller;
static struct slim_framer framer;
static struct device_node endpoint_node={.available=true};
static int soc_id,chipset_queries,get_calls,get_error_at=-1,addr_calls,addr_error_at=-1;
#define chipset_version soc_id
static int read_calls,read_error_at=-1,write_calls,write_error_at=-1;
static int transfer_calls,connect_error_at=-1,disconnect_error_at=-1,connect_calls,disconnect_calls;
static int enable_calls,disable_calls,enable_error,disable_error;
static unsigned long remote_connections,remote_vendor_ports;static bool remote_active;
static bool effect_on_error;
static char events[2048];static unsigned event_count;
static void event(char c){assert(event_count+1<sizeof(events));events[event_count++]=c;events[event_count]=0;}
static DEFINE_MUTEX(bt_power_lock);
static struct btpower_platform_data host_power_data;
static struct btpower_platform_data *bt_power_pdata=&host_power_data;
static bool probe_finished=true;
#define power_slimdev (host_power_data.slim_dev)
static int power_register_error,power_unregister_error,power_registers,power_unregisters;
struct slim_device *slim_get_device(struct slim_controller *ctrl,struct slim_eaddr *ea){
    assert(ctrl==&controller);if(get_calls++==get_error_at)return ERR_PTR(-ENOMEM);
    struct slim_device *s=ea->dev_index==0?&query_ifd:
        ea->prod_code==endpoint.e_addr.prod_code?&endpoint:&query_pgd;
    s->e_addr=*ea;get_device(&s->dev);return s;
}
static int slim_device_alloc_laddr(struct slim_device *s,bool present);
static bool induce_down_in_read,induce_down_in_connect,induce_down_in_enable;
static void host_bus_down(void);
int slim_readb(struct slim_device *s,u32 reg){
    assert(s->is_laddr_valid&&reg<0xc00);event('r');
    if(induce_down_in_read){induce_down_in_read=false;host_bus_down();return -ENETRESET;}
    return read_calls++==read_error_at?-EIO:0;
}
int slim_writeb(struct slim_device *s,u32 reg,u8 value){
    assert(s->is_laddr_valid&&reg<0xc00);event('w');int ret=write_calls++==write_error_at?-EIO:0;
    if(!ret||effect_on_error){
        if(reg>=0x840&&reg<0x850){unsigned p=reg-0x840+16;if(value&1)remote_vendor_ports|=BIT(p);else remote_vendor_ports&=~BIT(p);}
        if(reg>=0x850&&reg<0x860){unsigned p=reg-0x850;if(value&1)remote_vendor_ports|=BIT(p);else remote_vendor_ports&=~BIT(p);}
    }
    return ret;
}
int slim_do_transfer(struct slim_controller *ctrl,struct slim_msg_txn *txn){
    assert(ctrl==&controller&&txn->mt==0&&txn->dt==SLIM_MSG_DEST_LOGICALADDR);
    assert(txn->msg&&txn->msg->wbuf&&txn->la);transfer_calls++;
    unsigned p=txn->msg->wbuf[0];assert(p<SLIM_DEVICE_MAX_PORTS);
    int ret;
    if(txn->mc==SLIM_MSG_MC_DISCONNECT_PORT){
        assert(txn->rl==5&&txn->msg->num_bytes==1);event('d');
        ret=disconnect_calls++==disconnect_error_at?-ETIMEDOUT:0;
        if(!ret||effect_on_error)remote_connections&=~BIT(p);
    }else{
        assert(txn->mc==SLIM_MSG_MC_CONNECT_SINK||txn->mc==SLIM_MSG_MC_CONNECT_SOURCE);
        assert(txn->rl==6&&txn->msg->num_bytes==2);event('c');
        ret=connect_calls++==connect_error_at?-EIO:0;
        if(!ret||effect_on_error)remote_connections|=BIT(p);
        if(induce_down_in_connect){induce_down_in_connect=false;host_bus_down();return -ENETRESET;}
    }
    return ret;
}
static int host_enable_stream(struct slim_stream_runtime *rt){
    lockdep_assert_held(&controller.stream_lock);assert(rt->ports&&rt->num_ports>0&&rt->rate&&rt->bps==16);
    event('e');enable_calls++;if(!enable_error||effect_on_error)remote_active=true;
    if(induce_down_in_enable){induce_down_in_enable=false;host_bus_down();return -ENETRESET;}
    return enable_error;
}
static int host_disable_stream(struct slim_stream_runtime *rt){
    lockdep_assert_held(&controller.stream_lock);assert(rt->ports&&rt->num_ports>0);
    event('s');disable_calls++;if(!disable_error||effect_on_error)remote_active=false;return disable_error;
}
'''


def source():
    public = without_includes((KERNEL / "include/linux/slimbus.h").read_text())
    internal = without_includes((SLIM / "slimbus.h").read_text())
    header = without_includes((BT / "btfm_slim.h").read_text())
    vendor_header = without_includes((BT / "btfm_slim_slave.h").read_text())
    checked_header = without_includes((BT / "btfm_slim_wcn3990.h").read_text())
    ids = (KERNEL / "include/linux/mod_devicetable.h").read_text()
    start = ids.index("struct slim_device_id {")
    slim_id = ids[start:ids.index("};", start) + 2]
    core = (SLIM / "core.c").read_text()
    core_bodies = production_function(core,"struct slim_address_policy {").rstrip()+";\n"
    core_bodies += "".join(production_function(core, name) for name in (
        "static void slim_address_policy_release(",
        "static int slim_address_policy_match(",
        "static bool slim_address_is_on_demand(",
        "int devm_slim_set_address_on_demand(",
        "static void slim_device_update_status(",
        "static int slim_device_probe(",
        "int slim_get_logical_addr(",
    ))
    addr_boundary = r'''
static int slim_device_alloc_laddr(struct slim_device *s,bool present){
    (void)present;int call=addr_calls++;if(addr_error_at==-2||call==addr_error_at)return -ENODEV;
    s->laddr=s->e_addr.dev_index?4:5;s->is_laddr_valid=true;
    slim_device_update_status(s,SLIM_DEVICE_STATUS_UP);return 0;
}
static void host_bus_down(void){
    endpoint.is_laddr_valid=query_pgd.is_laddr_valid=query_ifd.is_laddr_valid=false;
    remote_active=false;remote_connections=remote_vendor_ports=0;
    slim_device_update_status(&endpoint,SLIM_DEVICE_STATUS_DOWN);
}
'''
    stream = without_includes((SLIM / "stream.c").read_text())
    driver = without_includes((BT / "btfm_slim.c").read_text())
    codec = without_includes((BT / "btfm_slim_codec.c").read_text())
    vendor = without_includes((BT / "btfm_slim_wcn3990.c").read_text())
    power_header = "\nstruct mbox_client {int unused;};\n" + without_includes((BT / "btpower.h").read_text())
    power = (BT / "btpower.c").read_text()
    power_bodies = "\n#define btpower_register_slimdev production_btpower_register_slimdev\n"
    power_bodies += "#define btpower_unregister_slimdev production_btpower_unregister_slimdev\n"
    power_bodies += "#define btpower_get_chipset_version production_btpower_get_chipset_version\n"
    for signature in ("int btpower_register_slimdev(", "int btpower_unregister_slimdev(",
                      "int btpower_get_chipset_version("):
        power_bodies += production_function(power, signature)
    power_bodies += r'''
#undef btpower_register_slimdev
#undef btpower_unregister_slimdev
#undef btpower_get_chipset_version
int btpower_get_chipset_version(void){chipset_queries++;return production_btpower_get_chipset_version();}
int btpower_register_slimdev(struct device *dev){
    struct btfmslim *b=dev?dev_get_drvdata(dev):NULL;
    assert(!b||!lock_is_held(&b->io_lock));power_registers++;
    return power_register_error?:production_btpower_register_slimdev(dev);
}
int btpower_unregister_slimdev(struct device *dev){
    struct btfmslim *b=dev?dev_get_drvdata(dev):NULL;
    assert(!b||!lock_is_held(&b->io_lock));power_unregisters++;
    return power_unregister_error?:production_btpower_unregister_slimdev(dev);
}
'''
    return (BASE + "\n#define SLIMBUS_NAME_SIZE 32\n" + slim_id + public + internal +
            header + vendor_header + checked_header + power_header + BOUNDARIES + power_bodies +
            core_bodies + addr_boundary + stream + driver + codec + vendor)


FIXTURE = r'''
static void init_device(struct slim_device *s,const char *name,unsigned index){
    memset(s,0,sizeof(*s));atomic_init(&s->dev.refs,1);snprintf(s->dev.name,sizeof(s->dev.name),"%s",name);
    s->dev.bus=&slimbus_bus;
    s->ctrl=&controller;s->e_addr=(struct slim_eaddr){.manf_id=0x217,.prod_code=0x221,.dev_index=index};
    INIT_LIST_HEAD(&s->stream_list);spin_lock_init(&s->stream_list_lock);
}
static void fixture(void){
    memset(&controller,0,sizeof(controller));memset(&framer,0,sizeof(framer));
    mutex_init(&controller.stream_lock);framer.superfreq=4000;controller.a_framer=&framer;
    controller.enable_stream=host_enable_stream;controller.disable_stream=host_disable_stream;
    init_device(&endpoint,"217:221:1:0",1);init_device(&query_pgd,"217:220:1:0",1);init_device(&query_ifd,"217:221:0:0",0);
    endpoint.dev.of_node=&endpoint_node;endpoint.dev.driver=&btfm_slim_driver.driver;
    memset(&host_power_data,0,sizeof(host_power_data));bt_power_pdata=&host_power_data;probe_finished=true;
    chipset_version=QCA_HSP_SOC_ID_0100;
}
static struct btfmslim *probe_ok(void){
    assert(!btfm_slim_probe(&endpoint));struct btfmslim *b=dev_get_drvdata(&endpoint.dev);
    assert(b&&b->codec_registered&&!b->enabled&&component_registered&&published_misc);
    assert(!chipset_queries&&!addr_calls&&!read_calls&&!write_calls&&!transfer_calls);return b;
}
static struct snd_soc_dai make_dai(unsigned id){
    assert(id<ARRAY_SIZE(btfmslim_dai));return (struct snd_soc_dai){.id=(int)id,.name=btfmslim_dai[id].name,
        .rate=192000,.dev=&endpoint.dev,.component=&host_component};
}
static void set_maps(void){
    unsigned tx[]={159,160,161},rx[]={157,158};struct snd_soc_dai d=make_dai(2);
    assert(!btfm_slim_dai_set_channel_map(&d,3,tx,2,rx));
}
static struct snd_pcm host_pcm={.nonatomic=true};
static struct snd_pcm_substream streams[4];
static void startup(unsigned id,unsigned rate,unsigned channels){
    struct snd_soc_dai d=make_dai(id);streams[id]=(struct snd_pcm_substream){.stream=id<2?1:0,.pcm=&host_pcm};
    struct snd_pcm_hw_params p={.rate=rate,.width=16,.channels=channels,.format=SNDRV_PCM_FORMAT_S16_LE};
    assert(!btfm_slim_dai_startup(&streams[id],&d));assert(!btfm_slim_dai_hw_params(&streams[id],&p,&d));
}
static int prepare(unsigned id){struct snd_soc_dai d=make_dai(id);return btfm_slim_dai_prepare(&streams[id],&d);}
static int trigger(unsigned id,int cmd){struct snd_soc_dai d=make_dai(id);return btfm_slim_dai_trigger(&streams[id],cmd,&d);}
static void shutdown(unsigned id){struct snd_soc_dai d=make_dai(id);btfm_slim_dai_shutdown(&streams[id],&d);}
static long bt_status(void){struct snd_kcontrol k={.component=&host_component};struct snd_ctl_elem_value v={0};
    assert(!btfm_soc_status_get(&k,&v));return v.value.integer.value[0];}
static void clean(void){
    btfm_slim_remove(&endpoint);host_release_devres(&endpoint.dev);host_flush_work();
    assert(!btfm_slim_owner&&!published_misc&&!component_registered&&!power_slimdev&&!dev_get_drvdata(&endpoint.dev));
    assert(!live_allocations&&!atomic_load(&host_module.refs)&&!held_count&&!work_count);
    assert(!lock_is_held(&bt_power_lock));
    struct slim_device *s[]={&endpoint,&query_pgd,&query_ifd};
    for(unsigned i=0;i<ARRAY_SIZE(s);i++){
        assert(atomic_load(&s[i]->dev.refs)==1);assert(s[i]->stream_list.next==&s[i]->stream_list);
        mutex_destroy(&s[i]->stream_list_lock);
    }
    mutex_destroy(&controller.stream_lock);
    assert(atomic_load(&locks_initialized)==atomic_load(&locks_destroyed));
}
'''
