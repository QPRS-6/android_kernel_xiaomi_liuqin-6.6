#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-only
"""Production startup/ALSA constraint C; no PCM IO, firmware or HAL substitutes."""
import unittest

from qseecom_test_support import KERNEL, NativeTest, production_function
from test_audio_api_semantics import declaration

AUDIO = KERNEL.parent / "android_kernel_xiaomi_sm8450-modules-6.6/qcom/opensource/audio-kernel"

SHIM = r'''
#include <assert.h>
#include <errno.h>
#include <stdbool.h>
#include <stdint.h>
#include <stdio.h>
#include <string.h>
#include <limits.h>
typedef uint32_t u_int32_t;
typedef uint64_t u_int64_t;
typedef unsigned snd_pcm_hw_param_t;
#define PAGE_SIZE 4096
#define SNDRV_MASK_MAX 64
#define __force
#define PARAM_MASK_BIT(b) (1U << (b))
#define SNDRV_PCM_INFO_MMAP 1
#define SNDRV_PCM_INFO_INTERLEAVED 0x100
#define SNDRV_PCM_INFO_NONINTERLEAVED 0x200
#define SNDRV_PCM_INFO_COMPLEX 0x400
#define SNDRV_PCM_INFO_BLOCK_TRANSFER 0x10000
#define SNDRV_PCM_ACCESS_MMAP_INTERLEAVED 0
#define SNDRV_PCM_ACCESS_MMAP_NONINTERLEAVED 1
#define SNDRV_PCM_ACCESS_MMAP_COMPLEX 2
#define SNDRV_PCM_ACCESS_RW_INTERLEAVED 3
#define SNDRV_PCM_ACCESS_RW_NONINTERLEAVED 4
#define SNDRV_PCM_SUBFORMAT_STD 0
#define SNDRV_PCM_HW_PARAM_ACCESS 0
#define SNDRV_PCM_HW_PARAM_FORMAT 1
#define SNDRV_PCM_HW_PARAM_SUBFORMAT 2
#define SNDRV_PCM_HW_PARAM_CHANNELS 10
#define SNDRV_PCM_HW_PARAM_RATE 11
#define SNDRV_PCM_HW_PARAM_PERIOD_SIZE 13
#define SNDRV_PCM_HW_PARAM_PERIOD_BYTES 14
#define SNDRV_PCM_HW_PARAM_PERIODS 15
#define SNDRV_PCM_HW_PARAM_BUFFER_BYTES 18
#define SNDRV_PCM_RATE_KNOT 0x80000000U
#define SNDRV_PCM_RATE_CONTINUOUS 0x40000000U
#define SNDRV_PCM_RATE_48000 0x80
#define dev_dbg(...) ((void)0)
#define dev_err(...) ((void)0)
#define pr_debug(...) ((void)0)
#define pr_err(...) ((void)0)
#define snd_BUG_ON(x) (x)
#define min(a,b) ((a)<(b)?(a):(b))
#define max(a,b) ((a)>(b)?(a):(b))
#define min_not_zero(a,b) (!(a)?(b):!(b)?(a):min((a),(b)))
struct snd_mask {u_int32_t bits[2];};
struct snd_interval {unsigned min,max;bool openmin,openmax,integer,empty;};
struct snd_pcm_hw_constraints {struct snd_mask masks[3];struct snd_interval intervals[20];};
struct snd_pcm_hardware {
 unsigned info,rates,rate_min,rate_max,channels_min,channels_max;
 u_int64_t formats;
 size_t buffer_bytes_max,period_bytes_min,period_bytes_max;
 unsigned periods_min,periods_max;
};
struct snd_pcm_runtime {struct snd_pcm_hardware hw;struct snd_pcm_hw_constraints hw_constraints;size_t dma_bytes;};
struct device {int unused;};struct device_node {int unused;};
struct snd_soc_card {struct device *dev;};
struct snd_soc_pcm_stream {unsigned rates,rate_min,rate_max,channels_min,channels_max;u_int64_t formats;};
struct snd_soc_dai {bool dummy;struct snd_soc_pcm_stream playback,capture;};
struct snd_soc_component;struct snd_pcm_substream;
struct snd_soc_component_driver {int (*open)(struct snd_soc_component *,struct snd_pcm_substream *);};
struct snd_soc_component {const struct snd_soc_component_driver *driver;};
struct snd_soc_dai_link_component {const char *name;struct device_node *of_node;};
struct snd_soc_dai_link {
 const char *stream_name;
 bool no_pcm,dynamic;
 unsigned num_platforms,num_cpus,num_codecs;
 struct snd_soc_dai_link_component *platforms;
};
struct snd_soc_pcm_runtime {
 struct snd_soc_card *card;struct snd_soc_dai_link *dai_link;
 struct snd_soc_component *components[3];int num_components;
 struct snd_soc_dai *cpus[2],*codecs[4];
};
struct snd_pcm_substream {
 struct snd_pcm_runtime *runtime;struct snd_soc_pcm_runtime *private_data;
 const char *name;int stream;unsigned buffer_bytes_max;
};
struct snd_soc_ops {int (*hw_params)(struct snd_pcm_substream *,void *);int (*startup)(struct snd_pcm_substream *);void (*shutdown)(struct snd_pcm_substream *);};
#define asoc_substream_to_rtd(s) ((s)->private_data)
#define asoc_rtd_to_cpu(r,i) ((r)->cpus[i])
#define for_each_rtd_components(r,i,c) for((i)=0;(i)<(r)->num_components&&((c)=(r)->components[i]);(i)++)
#define for_each_rtd_cpu_dais(r,i,d) for((i)=0;(unsigned)(i)<(r)->dai_link->num_cpus&&((d)=(r)->cpus[i]);(i)++)
#define for_each_rtd_codec_dais(r,i,d) for((i)=0;(unsigned)(i)<(r)->dai_link->num_codecs&&((d)=(r)->codecs[i]);(i)++)
static __attribute__((unused)) int snd_soc_dai_is_dummy(struct snd_soc_dai *d){assert(d);return d->dummy;}
static bool snd_soc_dai_stream_valid(struct snd_soc_dai *d,int stream){return stream?d->capture.channels_min:d->playback.channels_min;}
static struct snd_soc_pcm_stream *snd_soc_dai_get_pcm_stream(struct snd_soc_dai*d,int s){return s?&d->capture:&d->playback;}
static unsigned snd_pcm_rate_mask_intersect(unsigned a,unsigned b){return a&b;}
static void snd_pcm_hw_limit_rates(struct snd_pcm_hardware*h){assert(h->rates==SNDRV_PCM_RATE_48000);h->rate_min=h->rate_max=48000;}
static struct snd_mask *constrs_mask(struct snd_pcm_hw_constraints*c,unsigned v){assert(v<3);return &c->masks[v];}
static struct snd_interval *constrs_interval(struct snd_pcm_hw_constraints*c,unsigned v){assert(v<20);return &c->intervals[v];}
static bool snd_interval_empty(const struct snd_interval*i){return i->empty;}
static bool snd_interval_checkempty(const struct snd_interval*i){return i->min>i->max||(i->min==i->max&&(i->openmin||i->openmax));}
static void snd_interval_none(struct snd_interval*i){i->empty=true;}
static bool hw_support_mmap(struct snd_pcm_substream*s){return s->runtime->hw.info&SNDRV_PCM_INFO_MMAP;}
struct snd_pcm_hw_params;struct snd_pcm_hw_rule;
static int snd_pcm_hw_rule_buffer_bytes_max(struct snd_pcm_hw_params*p,struct snd_pcm_hw_rule*r){(void)p;(void)r;return 0;}
static int snd_pcm_hw_rule_rate(struct snd_pcm_hw_params*p,struct snd_pcm_hw_rule*r){(void)p;(void)r;return 0;}
static unsigned rules;static int rule_error;
static int snd_pcm_hw_rule_add(struct snd_pcm_runtime*r,unsigned c,unsigned v,int(*f)(struct snd_pcm_hw_params*,struct snd_pcm_hw_rule*),void*p,...){(void)r;(void)c;(void)v;(void)f;(void)p;rules++;return rule_error;}
static int snd_pcm_hw_constraint_integer(struct snd_pcm_runtime*r,unsigned v){r->hw_constraints.intervals[v].integer=true;return 0;}
struct mutex {bool held;};typedef struct {unsigned n;} atomic_t;
enum {PRI_MI2S_TDM_AUXPCM,SEC_MI2S_TDM_AUXPCM,TER_MI2S_TDM_AUXPCM,QUAT_MI2S_TDM_AUXPCM,QUIN_MI2S_TDM_AUXPCM,SEN_MI2S_TDM_AUXPCM,MI2S_TDM_AUXPCM_MAX};
struct msm_common_pdata {struct device_node *mi2s_gpio_p[6];struct mutex lock[6];atomic_t mi2s_gpio_ref_cnt[6];};
static struct msm_common_pdata common;static bool missing_common;static int pin_error,pin_calls;
static struct msm_common_pdata *msm_common_get_pdata(struct snd_soc_card*c){assert(c);return missing_common?NULL:&common;}
static void mutex_lock(struct mutex*m){assert(!m->held);m->held=true;}
static void mutex_unlock(struct mutex*m){assert(m->held);m->held=false;}
static unsigned atomic_read(atomic_t*a){return a->n;}
static void atomic_inc(atomic_t*a){a->n++;}
static int msm_cdc_pinctrl_select_active_state(struct device_node*n){assert(n);pin_calls++;return pin_error;}
static char *strnstr(const char*s,const char*n,size_t len){size_t k=strlen(n);for(size_t i=0;i+k<=len;i++)if(!strncmp(s+i,n,k))return (char*)s+i;return NULL;}
static int msm_common_snd_hw_params(struct snd_pcm_substream*s,void*p){(void)s;(void)p;assert(!"not exercised");return -ENOSYS;}
static void msm_common_snd_shutdown(struct snd_pcm_substream*s){(void)s;assert(!"not exercised");}
'''

CASES = r'''
static void constraints_any(struct snd_pcm_runtime*r){for(unsigned i=0;i<3;i++)r->hw_constraints.masks[i]=(struct snd_mask){.bits={UINT_MAX,UINT_MAX}};for(unsigned i=0;i<20;i++)r->hw_constraints.intervals[i]=(struct snd_interval){.max=UINT_MAX};}
int main(int argc,char**argv){
 assert(argc==2);const char*t=argv[1];
 struct device dev={0};struct device_node node={0};struct snd_soc_card card={.dev=&dev};
 struct snd_soc_dai_link_component platform={.name="snd-soc-dummy"};
 struct snd_soc_dai_link link={.stream_name="TDM-LPAIF-RX-TERTIARY",.num_cpus=1,.num_platforms=1,.num_codecs=4,.platforms=&platform};
 struct snd_soc_component dummy={.driver=&dummy_platform};
 struct snd_soc_dai cpu={.dummy=true,.playback={.channels_min=1,.channels_max=384,.rates=SNDRV_PCM_RATE_48000,.formats=7},.capture={.channels_min=1,.channels_max=384,.rates=SNDRV_PCM_RATE_48000,.formats=7}};
 struct snd_soc_dai codec={.playback={.channels_min=1,.channels_max=2,.rates=SNDRV_PCM_RATE_48000,.formats=6},.capture={.channels_min=1,.channels_max=4,.rates=SNDRV_PCM_RATE_48000,.formats=3}};
 struct snd_soc_pcm_runtime rtd={.card=&card,.dai_link=&link,.num_components=1,.components={&dummy},.cpus={&cpu},.codecs={&codec,&codec,&codec,&codec}};
 struct snd_pcm_runtime runtime={0};struct snd_pcm_substream stream={.runtime=&runtime,.private_data=&rtd,.name="backend",.buffer_bytes_max=UINT_MAX};
 constraints_any(&runtime);common.mi2s_gpio_p[2]=&node;
 assert(!dummy_dma_open(&dummy,&stream)&&!runtime.hw.info);
 if(!strcmp(t,"core-dummy-does-not-initialize-backend")){assert(snd_pcm_hw_constraints_complete(&stream)==-EINVAL&&rules==0);}
 else if(!strcmp(t,"speaker-tdm")||!strcmp(t,"swr-microphone")||!strcmp(t,"va-microphone")){
  if(strcmp(t,"speaker-tdm")){stream.stream=1;link.num_codecs=2;link.stream_name=!strcmp(t,"swr-microphone")?"CODEC_DMA-LPAIF_RXTX-TX-3":"CODEC_DMA-LPAIF_VA-TX-0";}
  assert(!msm_common_be_ops.startup(&stream));assert(!snd_soc_runtime_calc_hw(&rtd,&runtime.hw,stream.stream));
  assert(runtime.hw.info==(SNDRV_PCM_INFO_INTERLEAVED|SNDRV_PCM_INFO_BLOCK_TRANSFER));
  assert(!snd_pcm_hw_constraints_complete(&stream));assert(runtime.hw_constraints.masks[SNDRV_PCM_HW_PARAM_ACCESS].bits[0]==(1U<<SNDRV_PCM_ACCESS_RW_INTERLEAVED));
  assert(runtime.hw.formats==(stream.stream?3:6)&&runtime.hw.rate_min==48000&&runtime.hw.rate_max==48000);
  assert(runtime.hw_constraints.intervals[SNDRV_PCM_HW_PARAM_PERIOD_BYTES].min==PAGE_SIZE);
  assert(runtime.hw_constraints.intervals[SNDRV_PCM_HW_PARAM_PERIOD_BYTES].max==PAGE_SIZE*2);
  assert(!runtime.dma_bytes&&rules==2);
 }else if(!strcmp(t,"physical-dai-rejection-retained")){
  assert(!msm_common_be_ops.startup(&stream));codec.playback.formats=0;
  assert(!snd_soc_runtime_calc_hw(&rtd,&runtime.hw,0));assert(snd_pcm_hw_constraints_complete(&stream)==-EINVAL&&rules==0);
 }else if(!strcmp(t,"pin-error-retained")){
  pin_error=-EIO;assert(msm_common_be_ops.startup(&stream)==-EIO&&pin_calls==1&&!common.mi2s_gpio_ref_cnt[2].n&&!common.lock[2].held);
 }else if(!strcmp(t,"missing-common-error-retained")){
  missing_common=true;assert(msm_common_be_ops.startup(&stream)==-EINVAL&&!pin_calls);
 }else if(!strcmp(t,"constraint-rule-error-retained")){
  assert(!msm_common_be_ops.startup(&stream));assert(!snd_soc_runtime_calc_hw(&rtd,&runtime.hw,0));rule_error=-ENOMEM;
  assert(snd_pcm_hw_constraints_complete(&stream)==-ENOMEM&&rules==1);
 }else{
  if(!strcmp(t,"real-platform"))platform.name="real-dma";
  else if(!strcmp(t,"real-cpu"))cpu.dummy=false;
  else if(!strcmp(t,"internal-dpcm"))link.no_pcm=true;
  else if(!strcmp(t,"dynamic-frontend"))link.dynamic=true;
  else if(!strcmp(t,"multiple-platforms"))link.num_platforms=2;
  else if(!strcmp(t,"multiple-cpus"))link.num_cpus=2;
  else if(!strcmp(t,"missing-platform-name"))platform.name=NULL;
  else if(!strcmp(t,"of-platform"))platform.of_node=&node;
  else if(!strcmp(t,"buffer-limit-only"))runtime.hw.buffer_bytes_max=8192;
  else if(!strcmp(t,"period-limit-only"))runtime.hw.period_bytes_min=512;
  else if(!strcmp(t,"period-count-only"))runtime.hw.periods_max=4;
  else if(!strcmp(t,"info-only"))runtime.hw.info=SNDRV_PCM_INFO_NONINTERLEAVED;
  else if(!strcmp(t,"configured-component"))runtime.hw=(struct snd_pcm_hardware){.info=SNDRV_PCM_INFO_MMAP|SNDRV_PCM_INFO_INTERLEAVED,.formats=2,.rates=SNDRV_PCM_RATE_48000,.rate_min=48000,.rate_max=48000,.channels_min=2,.channels_max=2,.buffer_bytes_max=16384,.period_bytes_min=512,.period_bytes_max=2048,.periods_min=4,.periods_max=8};
  else assert(!"unknown case");
  struct snd_pcm_hardware before=runtime.hw;assert(!msm_common_be_ops.startup(&stream));assert(!memcmp(&before,&runtime.hw,sizeof(before)));
 }
 puts("ok");return 0;
}
'''


class AgmBackendPcmTests(NativeTest, unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        utils = (KERNEL / "sound/soc/soc-utils.c").read_text()
        pcm = (KERNEL / "sound/soc/soc-pcm.c").read_text()
        lib = (KERNEL / "sound/core/pcm_lib.c").read_text()
        native = (KERNEL / "sound/core/pcm_native.c").read_text()
        common = (AUDIO / "asoc/msm_common.c").read_text()
        waipio = (AUDIO / "asoc/waipio.c").read_text()
        body = SHIM + production_function(pcm, "int snd_soc_set_runtime_hwparams(")
        body += declaration(utils, "static const struct snd_pcm_hardware dummy_dma_hardware =")
        body += "static const struct snd_soc_component_driver dummy_platform;\n"
        body += production_function(utils, "static int dummy_dma_open(")
        body += declaration(utils, "static const struct snd_soc_component_driver dummy_platform =")
        for signature in ("static void soc_pcm_hw_init(", "static void soc_pcm_hw_update_rate(",
                          "static void soc_pcm_hw_update_chan(", "static void soc_pcm_hw_update_format(",
                          "int snd_soc_runtime_calc_hw("):
            body += production_function(pcm, signature)
        for signature in ("int snd_interval_refine(", "int snd_pcm_hw_constraint_mask(",
                          "int snd_pcm_hw_constraint_mask64(", "int snd_pcm_hw_constraint_minmax("):
            body += production_function(lib, signature)
        body += production_function(native, "static int snd_pcm_hw_constraints_complete(")
        body += production_function(common, "static int get_mi2s_tdm_auxpcm_intf_index(")
        body += production_function(common, "int msm_common_snd_startup(")
        if "static int msm_waipio_snd_startup(" in waipio:
            body += declaration(waipio, "static const struct snd_pcm_hardware msm_waipio_backend_hardware =")
            body += production_function(waipio, "static int msm_waipio_snd_startup(")
        body += declaration(waipio, "static struct snd_soc_ops msm_common_be_ops =")
        cls.compile(body + CASES, "liuqin-agm-backend-pcm-", extra_flags=("-fno-pie", "-no-pie", "-Werror"))


NAMES = ("core-dummy-does-not-initialize-backend", "speaker-tdm", "swr-microphone", "va-microphone",
         "physical-dai-rejection-retained", "pin-error-retained", "missing-common-error-retained",
         "constraint-rule-error-retained", "real-platform", "real-cpu", "internal-dpcm", "dynamic-frontend",
         "multiple-platforms", "multiple-cpus", "missing-platform-name", "of-platform", "configured-component",
         "buffer-limit-only", "period-limit-only", "period-count-only", "info-only")
for _case in NAMES:
    setattr(AgmBackendPcmTests, "test_" + _case.replace("-", "_"), lambda self, case=_case: self.check(case))

if __name__ == "__main__":
    unittest.main()
