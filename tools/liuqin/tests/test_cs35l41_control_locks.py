#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-only
"""Real ALSA put/coefficient C: rwsem recursion, assigned IDs and owned work.

API doubles exercise control/storage/lock boundaries only. No device, DSP
firmware, PCM samples, HAL, calibration operation or reported-ready substitute.
"""
import subprocess
import unittest

from qseecom_test_support import KERNEL, NativeTest, production_function
from test_audio_api_semantics import declaration

CODEC = KERNEL.parent / "android_kernel_xiaomi_sm8450-modules-6.6/qcom/opensource/audio-kernel/asoc/codecs/cs35l41"
BEFORE = KERNEL / "dist/host-v58-audio-lock-review-20261125-01/source-before"

SHIM = r'''
#include <assert.h>
#include <errno.h>
#include <stdbool.h>
#include <stdint.h>
#include <stddef.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <stdarg.h>
typedef uint32_t __be32;
#define cpu_to_be32(x) __builtin_bswap32((uint32_t)(x))
#define be32_to_cpu(x) __builtin_bswap32((uint32_t)(x))
#define container_of(p,t,m) ((t*)((char*)(p)-offsetof(t,m)))
#define GFP_KERNEL 0
#define SNDRV_CTL_ELEM_ID_NAME_MAXLEN 44
#define SNDRV_CTL_ELEM_IFACE_MIXER 2
#define SNDRV_CTL_EVENT_MASK_VALUE 1
#define SNDRV_CTL_ELEM_ACCESS_READ 1
#define SNDRV_CTL_ELEM_ACCESS_WRITE 2
#define SNDRV_CTL_ELEM_ACCESS_VOLATILE 4
#define SNDRV_CTL_ELEM_ACCESS_TLV_READ 8
#define SNDRV_CTL_ELEM_ACCESS_TLV_WRITE 16
#define SNDRV_CTL_ELEM_ACCESS_TLV_CALLBACK 32
#define WMFW_CTL_FLAG_SYS 1
#define WMFW_CTL_FLAG_VOLATILE 2
#define WMFW_CTL_FLAG_WRITEABLE 4
#define WMFW_CTL_FLAG_READABLE 8
#define WMFW_CTL_TYPE_ACKED 1
#define WMFW_CTL_TYPE_BYTES 2
#define WMFW_ADSP2_XM 5
#define WMFW_ADSP2_YM 6
#define ADSP_MAX_STD_CTRL_SIZE 512
#define CONFIG_SND_CTL_INPUT_VALIDATION 0
#define IS_ENABLED(x) (x)
#define unlikely(x) (x)
#define ARRAY_SIZE(a) (sizeof(a)/sizeof((a)[0]))
#define smp_store_release(p,v) (*(p)=(v))
#define smp_load_acquire(p) (*(p))
#define WRITE_ONCE(p,v) ((p)=(v))
#define READ_ONCE(p) (p)
typedef struct {int value;} atomic_t;
static void atomic_set(atomic_t*p,int v){p->value=v;}
static int atomic_xchg(atomic_t*p,int v){int old=p->value;p->value=v;return old;}
struct list_head {struct list_head *next,*prev;};
static void INIT_LIST_HEAD(struct list_head*h){h->next=h->prev=h;}
static void list_add(struct list_head*n,struct list_head*h){n->next=h->next;n->prev=h;h->next->prev=n;h->next=n;}
static void list_del(struct list_head*n){n->next->prev=n->prev;n->prev->next=n->next;}
static bool list_empty(struct list_head*h){return h->next==h;}
#define list_for_each_entry(pos,h,m) for(pos=container_of((h)->next,__typeof__(*pos),m);&(pos)->m!=(h);pos=container_of((pos)->m.next,__typeof__(*pos),m))
#define list_first_entry(h,t,m) container_of((h)->next,t,m)
struct rw_semaphore {unsigned readers;bool writer;};
static unsigned recursive_reads,read_locks,write_locks;
static void down_read(struct rw_semaphore*s){read_locks++;if(s->writer){recursive_reads++;fputs("recursive controls_rwsem read inside put\n",stderr);exit(73);}s->readers++;}
static void up_read(struct rw_semaphore*s){assert(s->readers&&!s->writer);s->readers--;}
static void down_write(struct rw_semaphore*s){assert(!s->writer&&!s->readers);s->writer=true;write_locks++;}
static void up_write(struct rw_semaphore*s){assert(s->writer);s->writer=false;}
static void downgrade_write(struct rw_semaphore*s){assert(s->writer);s->writer=false;s->readers=1;}
#define lockdep_assert_held(s) assert((s)->writer||(s)->readers)
struct work_struct {void(*fn)(struct work_struct*);bool initialized,pending;};
static unsigned work_queued,work_cancelled;static char events[256];static unsigned event_count;
static void event(char c){assert(event_count+1<sizeof(events));events[event_count++]=c;events[event_count]=0;}
#define INIT_WORK(w,f) do{(w)->fn=(f);(w)->initialized=true;(w)->pending=false;}while(0)
static bool schedule_work(struct work_struct*w){assert(w->initialized);if(w->pending)return false;w->pending=true;work_queued++;event('q');return true;}
static bool cancel_work_sync(struct work_struct*w){assert(w->initialized);bool old=w->pending;w->pending=false;work_cancelled++;event('c');return old;}
static void run_work(struct work_struct*w){assert(w->initialized&&w->pending);w->pending=false;w->fn(w);}
static unsigned allocations,allocation_calls;static int fail_alloc=-1;
static void *kzalloc(size_t n,int flags){(void)flags;if((int)allocation_calls++==fail_alloc)return NULL;void*p=calloc(1,n);assert(p);allocations++;return p;}
static void *kmemdup(const void*s,size_t n,int flags){void*p=kzalloc(n,flags);if(p)memcpy(p,s,n);return p;}
static void kfree(void*p){if(p){assert(allocations);allocations--;event('f');free(p);}}
struct device {int unused;};struct snd_soc_component;
struct snd_ctl_elem_id {unsigned numid,iface;char name[44];unsigned index;};
struct snd_ctl_elem_value {struct snd_ctl_elem_id id;union {struct {long value[8];} integer;struct {unsigned item[8];} enumerated;struct {unsigned char data[512];} bytes;} value;};
struct snd_ctl_elem_info {struct snd_ctl_elem_id id;};
struct snd_ctl_file {int unused;};
struct snd_kcontrol;
struct snd_kcontrol_volatile {unsigned access;struct snd_ctl_file *owner;};
struct snd_kcontrol_new {const char *name;unsigned iface,access;int(*info)(struct snd_kcontrol*,struct snd_ctl_elem_info*);int(*get)(struct snd_kcontrol*,struct snd_ctl_elem_value*);int(*put)(struct snd_kcontrol*,struct snd_ctl_elem_value*);struct {int(*c)(struct snd_kcontrol*,int,unsigned,void*);} tlv;unsigned long private_value;};
struct snd_kcontrol {struct snd_ctl_elem_id id;struct list_head list;struct snd_kcontrol_volatile vd[1];int(*put)(struct snd_kcontrol*,struct snd_ctl_elem_value*);unsigned long private_value;void *private_data;};
struct snd_card {struct list_head controls;struct rw_semaphore controls_rwsem;unsigned assigned,control_count;};
struct snd_soc_card {struct snd_card *snd_card;};
struct snd_soc_component {struct snd_soc_card *card;const char *name_prefix;void *data;};
struct wm_adsp {struct list_head ctl_list;struct snd_soc_component *component;struct device *dev;const char *name;bool booted,running,no_preloader;unsigned fw,fw_ver;struct work_struct boot_work;void *rx_rate_cache,*tx_rate_cache;};
struct wm_adsp_alg_region {unsigned alg;int type;};
struct soc_bytes_ext {unsigned max;int(*get)(struct snd_kcontrol*,void*,unsigned);int(*put)(struct snd_kcontrol*,const void*,unsigned);};
static int raw_write_error,raw_read_error;static unsigned raw_writes,raw_reads,notifications;
static struct snd_ctl_elem_id last_id;static __be32 last_value;
static unsigned logs;
#define adsp_err(...) ((void)(logs++))
#define dev_dbg(...) ((void)0)
static unsigned powers,power_puts;static int power_error,add_error;
static int snd_power_ref_and_wait(struct snd_card*c){(void)c;powers++;return power_error;}
static void snd_power_unref(struct snd_card*c){(void)c;power_puts++;}
static unsigned snd_ctl_get_ioff(struct snd_kcontrol*k,struct snd_ctl_elem_id*i){(void)k;(void)i;return 0;}
static void snd_ctl_build_ioff(struct snd_ctl_elem_id*i,struct snd_kcontrol*k,unsigned n){assert(!n);*i=k->id;}
static struct snd_kcontrol *snd_ctl_find_id_locked(struct snd_card*c,struct snd_ctl_elem_id*i){lockdep_assert_held(&c->controls_rwsem);struct snd_kcontrol*k;list_for_each_entry(k,&c->controls,list)if(k->id.numid==i->numid)return k;return NULL;}
static int __snd_ctl_elem_info(struct snd_card*c,struct snd_kcontrol*k,struct snd_ctl_elem_info*i,void*f){(void)c;(void)k;(void)i;(void)f;return 0;}
static int sanity_check_input_values(struct snd_card*c,struct snd_ctl_elem_value*v,struct snd_ctl_elem_info*i,bool p){(void)c;(void)v;(void)i;(void)p;return 0;}
static void snd_ctl_notify(struct snd_card*c,unsigned mask,struct snd_ctl_elem_id*i){assert(c&&mask==1&&i->numid);notifications++;last_id=*i;event('n');}
static void snd_ctl_notify_one(struct snd_card*c,unsigned mask,struct snd_kcontrol*k,unsigned n){assert(!n);snd_ctl_notify(c,mask,&k->id);}
static struct snd_soc_component *snd_soc_kcontrol_component(struct snd_kcontrol*k){return k->private_data;}
static void *snd_soc_component_get_drvdata(struct snd_soc_component*c){return c->data;}
static int wm_coeff_info(struct snd_kcontrol*k,struct snd_ctl_elem_info*i){(void)k;(void)i;return 0;}
static int wm_coeff_get(struct snd_kcontrol*k,struct snd_ctl_elem_value*v){(void)k;(void)v;return 0;}
static int wm_coeff_put(struct snd_kcontrol*k,struct snd_ctl_elem_value*v){(void)k;(void)v;return 0;}
static int wm_coeff_get_acked(struct snd_kcontrol*k,struct snd_ctl_elem_value*v){(void)k;(void)v;return 0;}
static int wm_coeff_put_acked(struct snd_kcontrol*k,struct snd_ctl_elem_value*v){(void)k;(void)v;return 0;}
static int wm_coeff_tlv_get(struct snd_kcontrol*k,void*v,unsigned n){(void)k;(void)v;(void)n;return 0;}
static int wm_coeff_tlv_put(struct snd_kcontrol*k,const void*v,unsigned n){(void)k;(void)v;(void)n;return 0;}
static int snd_soc_bytes_tlv_callback(struct snd_kcontrol*k,int o,unsigned n,void*p){(void)k;(void)o;(void)n;(void)p;return 0;}
static struct snd_kcontrol *snd_soc_cnew(const struct snd_kcontrol_new*t,void*data,const char*name,const char*prefix){struct snd_kcontrol*k=kzalloc(sizeof(*k),GFP_KERNEL);if(!k)return NULL;k->id.iface=t->iface;if(prefix)snprintf(k->id.name,sizeof(k->id.name),"%s %s",prefix,name);else snprintf(k->id.name,sizeof(k->id.name),"%s",name);k->vd[0].access=t->access;k->private_data=data;k->private_value=t->private_value;k->put=t->put;return k;}
static int snd_ctl_add(struct snd_card*c,struct snd_kcontrol*k){assert(k);down_write(&c->controls_rwsem);if(add_error){up_write(&c->controls_rwsem);kfree(k);return add_error;}k->id.numid=++c->assigned;list_add(&k->list,&c->controls);c->control_count++;up_write(&c->controls_rwsem);return 0;}
static void free_controls(struct snd_card*c){while(!list_empty(&c->controls)){struct snd_kcontrol*k=list_first_entry(&c->controls,struct snd_kcontrol,list);list_del(&k->list);kfree(k);c->control_count--;}assert(!c->controls_rwsem.writer&&!c->controls_rwsem.readers);}
static __attribute__((unused)) int snd_soc_add_component_controls(struct snd_soc_component*c,const struct snd_kcontrol_new*k,unsigned count){assert(count==1);struct snd_kcontrol*r=snd_soc_cnew(k,c,k->name,c->name_prefix);return r?snd_ctl_add(c->card->snd_card,r):-ENOMEM;}
static const char *wm_adsp_fw_text[]={"Protection"};
static const char *wm_adsp_mem_region_name(int type){return type==WMFW_ADSP2_XM?"XM":NULL;}
static int scnprintf(char*b,size_t n,const char*fmt,...){va_list a;va_start(a,fmt);int r=vsnprintf(b,n,fmt,a);va_end(a);return r>=(int)n?(int)n-1:r;}
static void snd_soc_component_disable_pin(struct snd_soc_component*c,const char*n){(void)c;(void)n;}
static void wm_adsp2_init_debugfs(struct wm_adsp*d,struct snd_soc_component*c){(void)d;(void)c;}
static void wm_adsp2_cleanup_debugfs(struct wm_adsp*d){(void)d;}
static void boot_work(struct work_struct*w){(void)w;}
'''

AFTER_TYPES = r'''
struct cs35l41_private {struct wm_adsp dsp;};
static int wm_coeff_write_ctrl_raw(struct wm_coeff_ctl*c,const void*b,size_t n){(void)c;raw_writes++;if(n==4)memcpy(&last_value,b,4);event('w');return raw_write_error;}
static int wm_coeff_read_ctrl_raw(struct wm_coeff_ctl*c,void*b,size_t n){(void)c;raw_reads++;if(raw_read_error)return raw_read_error;if(n==4)memcpy(b,&last_value,4);return 0;}
static int wm_coeff_read_ctrl(struct wm_coeff_ctl*c,void*b,size_t n){return wm_coeff_read_ctrl_raw(c,b,n);}
'''

CASES = r'''
static void init(struct wm_adsp*d,struct snd_soc_component*c,struct snd_soc_card*sc,struct snd_card*card){INIT_LIST_HEAD(&card->controls);sc->snd_card=card;c->card=sc;d->component=c;d->name="DSP1";d->fw_ver=3;d->booted=d->running=true;d->no_preloader=true;INIT_LIST_HEAD(&d->ctl_list);INIT_WORK(&d->boot_work,boot_work);}
int main(int argc,char**argv){assert(argc==2);const char*t=argv[1];
 struct snd_card card={0};struct snd_soc_card sc={0};struct snd_soc_component c={.name_prefix="TL"};struct cs35l41_private chip={0};init(&chip.dsp,&c,&sc,&card);c.data=&chip;
 struct wm_adsp_alg_region region={.alg=0xcd,.type=WMFW_ADSP2_XM};
 if(!strncmp(t,"create-allocation-",18)){fail_alloc=atoi(t+18);assert(wm_adsp_create_control(&chip.dsp,&region,0,4,"CH_BAL",6,0,WMFW_CTL_TYPE_BYTES)==-ENOMEM&&!allocations&&list_empty(&chip.dsp.ctl_list)&&!work_queued);puts("ok");return 0;}
 assert(!wm_adsp_create_control(&chip.dsp,&region,0,4,"CH_BAL",6,0,WMFW_CTL_TYPE_BYTES));
 struct wm_coeff_ctl*ctl=list_first_entry(&chip.dsp.ctl_list,struct wm_coeff_ctl,list);
 if(!strcmp(t,"unpublished-write-notifies-after-real-registration")){__be32 v=cpu_to_be32(3);assert(!wm_adsp_write_ctl(&chip.dsp,"CH_BAL",5,0xcd,&v,4)&&raw_writes==1&&!notifications);assert(ctl->notify_pending.value==1);run_work(&ctl->control_work);assert(notifications==1&&last_id.numid==1&&!ctl->notify_pending.value);free_controls(&card);}
 else if(!strcmp(t,"registration-allocation-error")||!strcmp(t,"registration-constructor-error")||!strcmp(t,"registration-add-error")){
  if(!strcmp(t,"registration-allocation-error"))fail_alloc=allocation_calls;else if(!strcmp(t,"registration-constructor-error"))fail_alloc=allocation_calls+1;else add_error=-ENOMEM;
  run_work(&ctl->control_work);assert(!ctl->control_registered&&!card.control_count&&logs==1);__be32 v=0;assert(wm_adsp_write_ctl(&chip.dsp,"CH_BAL",5,0xcd,&v,4)==-ENOMEM&&!raw_writes&&!notifications);
 }else if(!strcmp(t,"pending-work-cancel-before-free")){unsigned n=work_cancelled;wm_adsp2_remove(&chip.dsp);assert(list_empty(&chip.dsp.ctl_list)&&work_cancelled==n+2&&!allocations);return puts("ok"),0;}
 else{
  run_work(&ctl->control_work);assert(ctl->control_registered&&ctl->notify_id.numid==1&&!strcmp(ctl->notify_id.name,"TL DSP1 Protection cd CH_BAL"));
  struct snd_kcontrol channel={.private_data=&c,.id={.numid=99},.vd={{.access=SNDRV_CTL_ELEM_ACCESS_WRITE}},.put=cs35l41_channel_swap_put};list_add(&channel.list,&card.controls);
  struct snd_ctl_elem_value value={.id={.numid=99},.value.enumerated.item={1}};
  if(!strcmp(t,"put-held-write-lock-no-recursive-read")){assert(!snd_ctl_elem_write(&card,NULL,&value)&&!recursive_reads&&powers==power_puts);assert(raw_writes==1&&notifications==1&&last_id.numid==1&&be32_to_cpu(last_value)==0x400000);}
  else if(!strcmp(t,"get-preserves-wire-value")){assert(!snd_ctl_elem_write(&card,NULL,&value));value.value.enumerated.item[0]=0;assert(!cs35l41_channel_swap_get(&channel,&value)&&value.value.enumerated.item[0]==1&&raw_reads==1);}
  else if(!strcmp(t,"raw-write-error-unlocks-without-notify")){raw_write_error=-EIO;assert(snd_ctl_elem_write(&card,NULL,&value)==-EIO&&!notifications&&!card.controls_rwsem.writer&&powers==power_puts);}
  else if(!strcmp(t,"raw-read-error-output-untouched")){raw_read_error=-EIO;value.value.enumerated.item[0]=7;assert(cs35l41_channel_swap_get(&channel,&value)==-EIO&&value.value.enumerated.item[0]==7);}
  else if(!strcmp(t,"oversized-write-no-io")){__be32 v=0;assert(wm_adsp_write_ctl(&chip.dsp,"CH_BAL",5,0xcd,&v,5)==-EINVAL&&!raw_writes&&!notifications);}
  else if(!strcmp(t,"invalid-enum-no-io")){value.value.enumerated.item[0]=2;assert(snd_ctl_elem_write(&card,NULL,&value)==-EINVAL&&!raw_writes&&!notifications&&!card.controls_rwsem.writer);}
  else if(!strcmp(t,"wrong-algorithm-no-io")){__be32 v=0;assert(wm_adsp_write_ctl(&chip.dsp,"CH_BAL",5,0xce,&v,4)==-EINVAL&&!raw_writes&&!notifications);}
  else if(!strcmp(t,"wrong-region-no-io")){__be32 v=0;assert(wm_adsp_write_ctl(&chip.dsp,"CH_BAL",6,0xcd,&v,4)==-EINVAL&&!raw_writes&&!notifications);}
  else if(!strcmp(t,"unknown-coefficient-no-io")){__be32 v=0;assert(wm_adsp_write_ctl(&chip.dsp,"MISSING",5,0xcd,&v,4)==-EINVAL&&!raw_writes&&!notifications);}
  else if(!strcmp(t,"system-coefficient-no-notify")){ctl->flags=WMFW_CTL_FLAG_SYS;ctl->control_registered=false;__be32 v=0;assert(!wm_adsp_write_ctl(&chip.dsp,"CH_BAL",5,0xcd,&v,4)&&raw_writes==1&&!notifications);}
  else if(!strcmp(t,"before-running-cache-and-notify")){chip.dsp.running=false;__be32 v=cpu_to_be32(3);assert(!wm_adsp_write_ctl(&chip.dsp,"CH_BAL",5,0xcd,&v,4)&&!raw_writes&&notifications==1&&!memcmp(ctl->cache,&v,4));}
  else if(!strcmp(t,"rebind-must-replace-assigned-id")){wm_adsp2_component_remove(&chip.dsp,&c);assert(!ctl->control_registered&&!chip.dsp.component);list_del(&channel.list);free_controls(&card);card.assigned=100;assert(!wm_adsp2_component_probe(&chip.dsp,&c));run_work(&ctl->control_work);assert(ctl->notify_id.numid==101);__be32 v=0;assert(!wm_adsp_write_ctl(&chip.dsp,"CH_BAL",5,0xcd,&v,4)&&last_id.numid==101);list_add(&channel.list,&card.controls);}
  else if(!strcmp(t,"removed-component-no-io")){wm_adsp2_component_remove(&chip.dsp,&c);__be32 v=0;assert(wm_adsp_write_ctl(&chip.dsp,"CH_BAL",5,0xcd,&v,4)==-ENODEV&&!notifications&&!raw_writes);}
  else if(!strcmp(t,"no-firmware-boot-does-not-claim-write")){chip.dsp.booted=false;assert(!snd_ctl_elem_write(&card,NULL,&value)&&!raw_writes&&!notifications);}
  else if(!strcmp(t,"all-four-prefix-identities")){const char*p[]={"TL","TR","BR","BL"};for(unsigned i=0;i<4;i++){wm_adsp2_component_remove(&chip.dsp,&c);list_del(&channel.list);free_controls(&card);c.name_prefix=p[i];assert(!wm_adsp2_component_probe(&chip.dsp,&c));run_work(&ctl->control_work);__be32 v=0;assert(!wm_adsp_write_ctl(&chip.dsp,"CH_BAL",5,0xcd,&v,4));assert(!strncmp(last_id.name,p[i],2)&&last_id.numid==i+2);list_add(&channel.list,&card.controls);}}
  else assert(!"unknown case");
  list_del(&channel.list);wm_adsp2_component_remove(&chip.dsp,&c);free_controls(&card);
 }
 wm_adsp2_remove(&chip.dsp);assert(!allocations);puts("ok");return 0;}
'''


def bodies(wm, codec):
    source = SHIM + declaration(wm, "struct wm_coeff_ctl_ops {") + declaration(wm, "struct wm_coeff_ctl {") + AFTER_TYPES
    for signature in ("static int wm_coeff_write_ctrl(", "static unsigned int wmfw_convert_flags(",
                      "static void wm_adsp_notify_ctl(", "static int wmfw_add_ctl(", "static void wm_adsp_ctl_work(", "static void wm_adsp_free_ctl_blk(",
                      "static int wm_adsp_create_control(", "static struct wm_coeff_ctl *wm_adsp_get_ctl(",
                      "int wm_adsp_write_ctl(", "int wm_adsp_read_ctl(", "int wm_adsp2_component_probe(",
                      "int wm_adsp2_component_remove(", "void wm_adsp2_remove("):
        source += production_function(wm, signature)
    for signature in ("static int cs35l41_channel_swap_put(", "static int cs35l41_channel_swap_get("):
        source += production_function(codec, signature)
    source += production_function((KERNEL / "sound/core/control.c").read_text(), "static int snd_ctl_elem_write(")
    return source


class Cs35l41ControlLocksTests(NativeTest, unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.compile(bodies((CODEC / "wm_adsp.c").read_text(), (CODEC / "cs35l41.c").read_text()) + CASES,
                    "cs35l41-control-locks-", extra_flags=("-fno-pie", "-no-pie", "-Werror=incompatible-pointer-types"))


NAMES = ("put-held-write-lock-no-recursive-read", "get-preserves-wire-value", "raw-write-error-unlocks-without-notify",
         "raw-read-error-output-untouched", "oversized-write-no-io", "invalid-enum-no-io", "wrong-algorithm-no-io",
         "system-coefficient-no-notify", "before-running-cache-and-notify", "rebind-must-replace-assigned-id",
         "removed-component-no-io", "no-firmware-boot-does-not-claim-write", "all-four-prefix-identities",
         "unpublished-write-notifies-after-real-registration", "registration-allocation-error", "registration-constructor-error",
         "registration-add-error", "pending-work-cancel-before-free", "wrong-region-no-io", "unknown-coefficient-no-io")
NAMES += tuple(f"create-allocation-{n}" for n in range(4))
for _case in NAMES:
    setattr(Cs35l41ControlLocksTests, "test_" + _case.replace("-", "_"), lambda self, case=_case: self.check(case))


class Cs35l41SourceAndBaselineTests(unittest.TestCase):
    def test_real_old_put_recurses_through_core_rwsem_lookup(self):
        wm = (BEFORE / "wm_adsp.c").read_text()
        codec = (BEFORE / "cs35l41.c").read_text()
        old_write = production_function(wm, "int wm_adsp_write_ctl(")
        self.assertIn("snd_soc_card_get_kcontrol(", old_write)
        self.assertIn("wm_adsp_write_ctl(", production_function(codec, "static int cs35l41_channel_swap_put("))
        control = production_function((KERNEL / "sound/core/control.c").read_text(), "static int snd_ctl_elem_write(")
        self.assertLess(control.index("down_write(&card->controls_rwsem)"), control.index("kctl->put(kctl, control)"))
        lookup = production_function((KERNEL / "sound/soc/soc-card.c").read_text(), "struct snd_kcontrol *snd_soc_card_get_kcontrol(")
        self.assertIn("down_read(&card->controls_rwsem)", lookup)

    def test_no_relookup_or_unsafe_kcontrol_pointer_is_retained(self):
        wm = (CODEC / "wm_adsp.c").read_text()
        self.assertNotIn("snd_soc_card_get_kcontrol(", production_function(wm, "int wm_adsp_write_ctl("))
        ctl = declaration(wm, "struct wm_coeff_ctl {")
        self.assertIn("struct snd_ctl_elem_id notify_id;", ctl)
        self.assertNotIn("struct snd_kcontrol *", ctl)
        component = production_function((CODEC / "cs35l41.c").read_text(), "static void cs35l41_component_remove(")
        self.assertLess(component.index("cancel_work_sync(&cs35l41->dsp.delta_work)"), component.index("wm_adsp2_component_remove("))
        remove = production_function((CODEC / "cs35l41.c").read_text(), "int cs35l41_remove(")
        self.assertLess(remove.index("snd_soc_unregister_component("), remove.index("wm_adsp2_remove("))


class Cs35l41OldRecursiveLockWitness(NativeTest, unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        wm, codec = (BEFORE / "wm_adsp.c").read_text(), (BEFORE / "cs35l41.c").read_text()
        core = (KERNEL / "sound/soc/soc-card.c").read_text()
        source = SHIM + declaration(wm, "struct wm_coeff_ctl_ops {") + declaration(wm, "struct wm_coeff_ctl {") + AFTER_TYPES
        source += production_function(core, "struct snd_kcontrol *snd_soc_card_get_kcontrol_locked(")
        source += production_function(core, "struct snd_kcontrol *snd_soc_card_get_kcontrol(")
        for signature in ("static int wm_coeff_write_ctrl(", "static struct wm_coeff_ctl *wm_adsp_get_ctl(", "int wm_adsp_write_ctl("):
            source += production_function(wm, signature)
        source += production_function(codec, "static int cs35l41_channel_swap_put(")
        source += production_function((KERNEL / "sound/core/control.c").read_text(), "static int snd_ctl_elem_write(")
        source += r'''
int main(void){
 struct snd_card card={0};INIT_LIST_HEAD(&card.controls);
 struct snd_soc_card sc={.snd_card=&card};struct snd_soc_component c={.card=&sc,.name_prefix="TL"};
 struct cs35l41_private chip={.dsp={.component=&c,.booted=true,.running=true}};c.data=&chip;INIT_LIST_HEAD(&chip.dsp.ctl_list);
 __be32 cache=0;struct wm_coeff_ctl coeff={.name="DSP1 Protection cd CH_BAL",.subname="CH_BAL",.subname_len=6,.alg_region={.alg=0xcd,.type=WMFW_ADSP2_XM},.dsp=&chip.dsp,.cache=&cache,.len=4,.enabled=true};list_add(&coeff.list,&chip.dsp.ctl_list);
 struct snd_kcontrol target={.id={.numid=1,.name="TL DSP1 Protection cd CH_BAL"}};list_add(&target.list,&card.controls);
 struct snd_kcontrol channel={.private_data=&c,.id={.numid=99},.vd={{.access=SNDRV_CTL_ELEM_ACCESS_WRITE}},.put=cs35l41_channel_swap_put};list_add(&channel.list,&card.controls);
 struct snd_ctl_elem_value value={.id={.numid=99},.value.enumerated.item={1}};
 (void)snd_ctl_elem_write(&card,NULL,&value);return 0;
}
'''
        cls.compile(source, "cs35l41-old-lock-witness-", extra_flags=("-fno-pie", "-no-pie", "-Werror=incompatible-pointer-types"))

    def test_old_production_put_hits_same_recursive_rwsem_as_runtime_stack(self):
        result = subprocess.run([str(self.binary)], capture_output=True, text=True, timeout=10)
        self.assertEqual(result.returncode, 73, result.stderr)
        self.assertIn("recursive controls_rwsem read inside put", result.stderr)


if __name__ == "__main__":
    unittest.main()
