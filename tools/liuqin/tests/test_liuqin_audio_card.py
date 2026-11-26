#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-only
"""Host tests of production M81 audio DAI clone/codec binding; no actual ALSA IO."""
from pathlib import Path
import unittest

from qseecom_test_support import KERNEL, NativeTest, production_function

SOURCE = KERNEL.parent / 'android_kernel_xiaomi_sm8450-modules-6.6/qcom/opensource/audio-kernel/asoc/waipio.c'

SHIM = r'''
#include <assert.h>
#include <errno.h>
#include <limits.h>
#include <stdbool.h>
#include <stddef.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#define GFP_KERNEL 0
#define BIT(n) (1U << (n))
#define ARRAY_SIZE(a) (sizeof(a)/sizeof((a)[0]))
#define HARDWARE_PROJECT_M81 16
#define LPASS_BE_TERT_TDM_RX_0 "TERT_TDM_RX"
#define LPASS_BE_TERT_TDM_RX_0_VIRT "TERT_TDM_RX_VIRT"
#define LPASS_BE_TERT_TDM_TX_0 "TERT_TDM_TX"
#define EPROBE_DEFER 517
#define dev_dbg(...) ((void)0)
#define dev_err(...) ((void)0)
struct device_node {const char *prefix;bool available;int refs,index;};
struct action {void (*fn)(void*);void *data;};
struct device {struct device_node *of_node;void *allocs[128];int allocations;struct action actions[128];int actions_count;};
struct snd_soc_dai_link_component {const char *name,*dai_name;struct device_node *of_node;void *dai_args;};
struct snd_soc_pcm_runtime {int unused;};
struct snd_soc_dai_link {const char *name,*stream_name;struct snd_soc_dai_link_component *cpus,*codecs,*platforms;unsigned num_cpus,num_codecs,num_platforms;int (*init)(struct snd_soc_pcm_runtime*);};
struct snd_soc_card {struct device *dev;struct snd_soc_dai_link *dai_link;unsigned num_links;};
static struct device_node sound_node,codec_nodes[8],speaker_nodes[4];
static const char *codec_names[]={"lpass-cdc","wcd938x_codec","swr-haptics","msm-stub-codec.1"};
static int names_count=4,phandle_count=4,malformed_names,missing_phandle=-1,fail_alloc=-1,alloc_calls,fail_action=-1,project=16,speaker_count=4;
static size_t array_size(unsigned n,size_t bytes){if(n&&bytes>SIZE_MAX/n)return SIZE_MAX;return (size_t)n*bytes;}
static void *devm_kcalloc(struct device*d,size_t n,size_t size,int flags){(void)flags;if(alloc_calls++==fail_alloc)return NULL;assert(d->allocations<128);void*p=calloc(n,size);assert(p);d->allocs[d->allocations++]=p;return p;}
static void *devm_kmemdup(struct device*d,const void*src,size_t n,int flags){void*p=devm_kcalloc(d,1,n,flags);if(p)memcpy(p,src,n);return p;}
static int devm_add_action_or_reset(struct device*d,void(*fn)(void*),void*data){if(d->actions_count==fail_action){fn(data);return -ENOMEM;}assert(d->actions_count<128);d->actions[d->actions_count++]=(struct action){fn,data};return 0;}
static void of_node_put(void *p){struct device_node*n=p;if(!n)return;assert(n->refs>0);n->refs--;}
static struct device_node *of_node_get(struct device_node*n){assert(n);n->refs++;return n;}
static bool of_device_is_available(struct device_node*n){return n&&n->available;}
static int of_property_count_strings(struct device_node*n,const char*prop){assert(n==&sound_node&&!strcmp(prop,"asoc-codec-names"));return names_count;}
static int of_count_phandle_with_args(struct device_node*n,const char*prop,const char*cells){assert(n==&sound_node&&!strcmp(prop,"asoc-codec")&&!cells);return phandle_count;}
static int of_property_match_string(struct device_node*n,const char*prop,const char*name){assert(n==&sound_node&&!strcmp(prop,"asoc-codec-names"));if(malformed_names)return -EILSEQ;for(int i=0;i<names_count;i++)if(!strcmp(codec_names[i],name))return i;return -ENODATA;}
static struct device_node *of_parse_phandle(struct device_node*n,const char*prop,int i){assert(n==&sound_node&&!strcmp(prop,"asoc-codec")&&i>=0&&i<4);if(i==missing_phandle)return NULL;return of_node_get(&codec_nodes[i]);}
static int of_property_read_string(struct device_node*n,const char*prop,const char**out){assert(!strcmp(prop,"sound-name-prefix"));if(!n->prefix)return -ENODATA;*out=n->prefix;return 0;}
static int get_hw_version_platform(void){return project;}
static struct device_node *next_speaker(struct device_node*old){int n=old?old->index+1:0;if(old)of_node_put(old);return n<speaker_count?of_node_get(&speaker_nodes[n]):NULL;}
#define for_each_compatible_node(node,type,compat) for(node=next_speaker(NULL);node;node=next_speaker(node))
static int msm_common_dai_link_init(struct snd_soc_pcm_runtime*r){(void)r;return 0;}
static void release(struct device*d){while(d->actions_count){struct action a=d->actions[--d->actions_count];a.fn(a.data);}while(d->allocations)free(d->allocs[--d->allocations]);for(int i=0;i<8;i++)assert(!codec_nodes[i].refs);for(int i=0;i<4;i++)assert(!speaker_nodes[i].refs);}
'''

CASES = r'''
int main(int argc,char**argv){assert(argc==2);const char*t=argv[1];int n;
 for(int i=0;i<8;i++)codec_nodes[i]=(struct device_node){.available=true,.index=i};
 const char*prefix[]={"TL","TR","BR","BL"};for(int i=0;i<4;i++)speaker_nodes[i]=(struct device_node){.available=true,.index=i,.prefix=prefix[i]};
 codec_nodes[2].available=false;
 struct device dev={.of_node=&sound_node};
 struct snd_soc_dai_link_component cpu[]={ {.dai_name="real-cpu"} },plat[]={ {.name="real-platform"} },
  rx[]={ {.name="lpass-cdc",.dai_name="rx_macro_rx1"},{.name="wcd938x_codec",.dai_name="wcd938x_cdc"},{.name="wcd937x_codec",.dai_name="wcd937x_cdc"} },
  hap[]={ {.name="lpass-cdc",.dai_name="rx_macro_rx6"},{.name="swr-haptics",.dai_name="swr_haptics"} };
 struct snd_soc_dai_link templ[]={ {.name="RX",.cpus=cpu,.num_cpus=1,.platforms=plat,.num_platforms=1,.codecs=rx,.num_codecs=3},
  {.name="HAPTICS",.cpus=cpu,.num_cpus=1,.platforms=plat,.num_platforms=1,.codecs=hap,.num_codecs=2} },links[2];memcpy(links,templ,sizeof(links));
 struct snd_soc_card card={.dev=&dev,.dai_link=links,.num_links=2};
 if(!strcmp(t,"stock-optional-codec-pruning")){assert(!msm_clone_card_components(&card));assert(!msm_populate_dai_link_component_of_node(&card));assert(links[0].num_codecs==2&&links[1].num_codecs==1);assert(links[0].codecs[1].of_node==&codec_nodes[1]);assert(rx[0].name&&!rx[0].of_node&&hap[1].name&&!hap[1].of_node);}
 else if(!strcmp(t,"repeat-deferred-card-does-not-mutate-template")){for(int i=0;i<3;i++){memcpy(links,templ,sizeof(links));assert(!msm_clone_card_components(&card));assert(!msm_populate_dai_link_component_of_node(&card));assert(links[1].num_codecs==1);release(&dev);}assert(rx[0].name&&!rx[0].of_node&&hap[1].name);}
 else if(sscanf(t,"alloc-%d",&n)==1){fail_alloc=n;assert(msm_clone_card_components(&card)==-ENOMEM);}
 else if(!strcmp(t,"bad-codec-phandle")){assert(!msm_clone_card_components(&card));missing_phandle=1;assert(msm_populate_dai_link_component_of_node(&card)==-ENODEV);}
 else if(!strcmp(t,"all-codecs-disabled-error")){assert(!msm_clone_card_components(&card));codec_nodes[0].available=codec_nodes[1].available=false;assert(msm_populate_dai_link_component_of_node(&card)==-ENODEV);}
 else if(!strcmp(t,"malformed-codec-names")){assert(!msm_clone_card_components(&card));malformed_names=1;assert(msm_populate_dai_link_component_of_node(&card)==-EILSEQ);}
 else if(!strcmp(t,"codec-count-mismatch")){assert(!msm_clone_card_components(&card));phandle_count=3;assert(msm_populate_dai_link_component_of_node(&card)==-EINVAL);}
 else if(!strcmp(t,"action-error-put-real-node")){assert(!msm_clone_card_components(&card));fail_action=0;assert(msm_populate_dai_link_component_of_node(&card)==-ENOMEM&&!codec_nodes[0].refs);}
 else if(!strcmp(t,"named-amplifier-not-replaced-by-dummy")){links[0].codecs[0].name="cs35l41.real";links[0].num_codecs=1;card.num_links=1;assert(!msm_clone_card_components(&card));assert(!msm_populate_dai_link_component_of_node(&card));assert(!strcmp(links[0].codecs[0].name,"cs35l41.real")&&!links[0].codecs[0].of_node);}
 else if(!strcmp(t,"zero-component-count")){links[0].num_cpus=links[0].num_platforms=0;card.num_links=1;assert(!msm_clone_card_components(&card)&&!links[0].cpus&&!links[0].platforms);}
 else if(!strcmp(t,"positive-count-with-null-component-error")){links[0].cpus=NULL;assert(msm_clone_card_components(&card)==-EINVAL);}
 else if(strncmp(t,"speaker-",8)==0){struct snd_soc_dai_link speaker_links[]={ {.name=LPASS_BE_TERT_TDM_RX_0},{.name=LPASS_BE_TERT_TDM_RX_0_VIRT},{.name=LPASS_BE_TERT_TDM_TX_0} };card.dai_link=speaker_links;card.num_links=3;
  if(!strcmp(t,"speaker-real-m81-four")){assert(!msm_liuqin_speaker_components(&card));for(int i=0;i<3;i++){assert(speaker_links[i].num_codecs==4);for(int j=0;j<4;j++)assert(speaker_links[i].codecs[j].of_node==&speaker_nodes[j]&&!strcmp(speaker_links[i].codecs[j].dai_name,"cs35l41-pcm"));}}
  else if(!strcmp(t,"speaker-duplicate-prefix")){speaker_nodes[1].prefix="TL";assert(msm_liuqin_speaker_components(&card)==-EINVAL);}
  else if(!strcmp(t,"speaker-disabled-endpoint")){speaker_nodes[1].available=false;assert(msm_liuqin_speaker_components(&card)==-ENODEV);}
  else if(!strcmp(t,"speaker-missing-endpoint")){speaker_count=3;assert(msm_liuqin_speaker_components(&card)==-ENODEV);}
  else if(!strcmp(t,"speaker-wrong-project-not-imported")){project=15;assert(!msm_liuqin_speaker_components(&card)&&!speaker_links[0].codecs);}
  else if(!strcmp(t,"speaker-action-error")){fail_action=0;assert(msm_liuqin_speaker_components(&card)==-ENOMEM);}
  else if(!strcmp(t,"speaker-missing-dai-root-error")){card.num_links=2;assert(msm_liuqin_speaker_components(&card)==-EINVAL);}
  else assert(0);
 }else assert(0);release(&dev);puts("ok");return 0;}
'''


class AudioCardTests(NativeTest, unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        text = SOURCE.read_text()
        functions = ('static int msm_clone_link_components(', 'static int msm_clone_card_components(',
                     'static void msm_put_codec_node(', 'static int msm_liuqin_speaker_components(',
                     'static int msm_populate_dai_link_component_of_node(')
        cls.compile(SHIM + ''.join(production_function(text, signature) for signature in functions) + CASES,
                    'liuqin-audio-card-', extra_flags=('-fno-pie', '-no-pie'))


NAMES = ('stock-optional-codec-pruning', 'repeat-deferred-card-does-not-mutate-template',
         'bad-codec-phandle', 'all-codecs-disabled-error', 'malformed-codec-names',
         'codec-count-mismatch', 'action-error-put-real-node', 'named-amplifier-not-replaced-by-dummy',
         'zero-component-count', 'positive-count-with-null-component-error', 'speaker-real-m81-four',
         'speaker-duplicate-prefix', 'speaker-disabled-endpoint', 'speaker-missing-endpoint',
         'speaker-wrong-project-not-imported', 'speaker-action-error', 'speaker-missing-dai-root-error')
NAMES += tuple(f'alloc-{n}' for n in range(6))
for _case in NAMES:
    setattr(AudioCardTests, 'test_' + _case.replace('-', '_'), lambda self, case=_case: self.check(case))

if __name__ == '__main__':
    unittest.main()
