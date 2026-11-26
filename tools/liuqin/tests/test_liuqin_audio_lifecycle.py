#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-only
"""Production common/card/SSR lifetime C with RAM ownership/error boundaries."""
import unittest

from qseecom_test_support import KERNEL, NativeTest, production_function
from audio_lifecycle_test_support import BASE, AUDIO, common_source
from test_audio_api_semantics import declaration

COMMON_SETUP = r'''
static struct msm_common_pdata *fixture_common;
static struct msm_common_pdata *msm_common_get_pdata(struct snd_soc_card *card) {(void)card;return fixture_common;}
static void msm_common_set_pdata(struct snd_soc_card *card,struct msm_common_pdata *pdata) {(void)card;fixture_common=pdata;}
'''

COMMON_CASES = r'''
static void start_common(struct platform_device *p,struct snd_soc_card *card)
{assert(!msm_common_snd_init(p,card));assert(fixture_common&&fixture_common->state_live);}
static void finish_common(struct platform_device *p)
{struct msm_common_pdata *data=fixture_common;fixture_common=NULL;msm_common_snd_deinit(data);release_devres(&p->dev);}
int main(int argc,char **argv)
{
 assert(argc==2);const char *test=argv[1];int n;init_fixture();
 struct platform_device p={.dev.of_node=&root_node};struct snd_card snd={0};
 struct snd_soc_card card={.dev=&p.dev,.num_links=4,.snd_card=&snd};
 if(sscanf(test,"init-allocation-%d",&n)==1) {fail_alloc=n;assert(msm_common_snd_init(&p,&card)==-ENOMEM&&!fixture_common);release_devres(&p.dev);}
 else if(!strcmp(test,"clock-defer-honest")){clock_error=-EPROBE_DEFER;assert(msm_common_snd_init(&p,&card)==-EPROBE_DEFER&&!fixture_common);release_devres(&p.dev);}
 else if(!strcmp(test,"kobject-publication-failure")){fail_kobject=0;assert(msm_common_snd_init(&p,&card)==-EEXIST&&!fixture_common);assert(qos_removes==2);release_devres(&p.dev);}
 else if(!strcmp(test,"sysfs-publication-failure")){fail_sysfs=0;assert(msm_common_snd_init(&p,&card)==-EIO&&!fixture_common);assert(qos_removes==2);release_devres(&p.dev);}
 else if(sscanf(test,"qos-add-failure-%d",&n)==1){fail_qos_add=n;assert(msm_common_snd_init(&p,&card)==-ENOMEM&&!fixture_common);assert(qos_removes==n);release_devres(&p.dev);}
 else if(!strcmp(test,"sparse-cpus-bounded-capacity-selection")){possible_cpus=(1ULL<<2)|(1ULL<<7)|(1ULL<<63);cpu_capacity[2]=cpu_capacity[63]=512;cpu_capacity[7]=1024;start_common(&p,&card);assert(fixture_common->num_qos_requests==2&&fixture_common->audio_qos_dev[0]==&cpu_devs[2]&&fixture_common->audio_qos_dev[1]==&cpu_devs[63]);finish_common(&p);}
 else if(!strcmp(test,"no-real-cpu-devices-error")){for(unsigned i=0;i<64;i++)cpu_devs[i].id=-1;assert(msm_common_snd_init(&p,&card)==-ENODEV&&!fixture_common);release_devres(&p.dev);}
 else if(!strcmp(test,"retained-kobject-after-deinit-safe")){start_common(&p,&card);struct msm_common_pdata *data=fixture_common;kobject_get(&data->aud_dev_kobj);finish_common(&p);assert(data->deinitialized&&!data->state_live&&!data->audio_qos_dev[0]);assert(aud_dev_sysfs_store(&data->aud_dev_kobj,NULL,"0 1",3)==-ENODEV);msm_common_snd_deinit(data);kobject_put(&data->aud_dev_kobj);}
 else if(!strcmp(test,"strict-pcm-state-store")){start_common(&p,&card);const char *bad[]={"", "4 1", "-1 1", "0 2", "0 -1", "0", "0 1 1", "text", "0 x", "00000000000"};for(unsigned i=0;i<ARRAY_SIZE(bad);i++)assert(aud_dev_sysfs_store(&fixture_common->aud_dev_kobj,NULL,bad[i],strlen(bad[i]))<0);assert(aud_dev_sysfs_store(&fixture_common->aud_dev_kobj,NULL,"3 1\n",4)==4&&fixture_common->aud_dev_state[3]==1);assert(aud_dev_sysfs_store(&fixture_common->aud_dev_kobj,NULL,"0\0 1",4)==-EINVAL);finish_common(&p);}
 else if(!strcmp(test,"snd-card-global-init-error-and-exit")){fail_alloc=0;assert(snd_card_sysfs_init()==-ENOMEM);assert(snd_card_notify_user(SND_CARD_STATUS_ONLINE)==-ENODEV);fail_alloc=-1;assert(!snd_card_sysfs_init());assert(!snd_card_sysfs_init());assert(!snd_card_notify_user(SND_CARD_STATUS_ONLINE));snd_card_sysfs_deinit();snd_card_sysfs_deinit();assert(!snd_card_pdata);}
 else if(!strcmp(test,"snd-card-global-publication-errors")){fail_kobject=0;assert(snd_card_sysfs_init()==-EEXIST&&!snd_card_pdata);fail_kobject=-1;fail_sysfs=0;assert(snd_card_sysfs_init()==-EIO&&!snd_card_pdata);fail_sysfs=-1;assert(!snd_card_sysfs_init());snd_card_sysfs_deinit();}
 else if(!strcmp(test,"qos-control-own-state-reference")){start_common(&p,&card);struct snd_soc_component component={.card=&card};struct snd_soc_dai dai={.component=&component};struct snd_soc_dai_link link={.stream_name="CODEC_DMA-RX",.num_codecs=1};struct snd_soc_pcm_runtime rtd={.card=&card,.dai_link=&link,.component=&component,.codec={&dai}};assert(!msm_common_dai_link_init(&rtd)&&snd.count==2);assert(fixture_common->aud_dev_kobj.refs==2);free_controls(&snd);assert(fixture_common->aud_dev_kobj.refs==1&&!fixture_common->pm_qos_controls_registered);finish_common(&p);}
 else if(!strcmp(test,"qos-control-update-failure-rollback")){start_common(&p,&card);struct snd_kcontrol k={.private_data=fixture_common};struct snd_ctl_elem_value value={.value.enumerated.item={1}};fail_qos_update=1;assert(msm_qos_ctl_put(&k,&value)==-EIO&&!fixture_common->qos_client_active_cnt);assert(fixture_common->audio_qos_req[0].latency==PM_QOS_CPU_LATENCY_DEFAULT_VALUE);fail_qos_update=-1;assert(!msm_qos_ctl_put(&k,&value)&&fixture_common->qos_client_active_cnt==1);value.value.enumerated.item[0]=0;assert(!msm_qos_ctl_put(&k,&value)&&!fixture_common->qos_client_active_cnt);finish_common(&p);}
 else if(!strcmp(test,"fractional-hw-vote-error-rollback")){start_common(&p,&card);struct snd_soc_dai_link link={.stream_name="LPAIF-TERTIARY-TDM-RX"};struct snd_soc_pcm_runtime rtd={.card=&card,.dai_link=&link};struct snd_pcm_substream stream={.private_data=&rtd};struct snd_pcm_hw_params hw={.rate=44100};clock_set_error=-EIO;assert(msm_common_snd_hw_params(&stream,&hw)==-EIO&&!fixture_common->hw_vote_active[2]&&!atomic_read(&fixture_common->lpass_audio_hw_vote_ref_cnt));assert(vote_enables==1&&vote_disables==1);finish_common(&p);}
 else if(!strcmp(test,"common-normal-reprobe-no-state-leak")){for(unsigned i=0;i<3;i++){start_common(&p,&card);finish_common(&p);}assert(qos_removes==6&&lock_init_count==lock_destroy_count);}
 else assert(0);assert_clean();puts("ok");return 0;
}
'''


class AudioCommonLifecycleTests(NativeTest, unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.compile(BASE + COMMON_SETUP + common_source() + COMMON_CASES,
                    'liuqin-audio-common-lifecycle-', extra_flags=('-fno-pie', '-no-pie'))


EVENT_SHIM = r'''
struct list_head {struct list_head *next,*prev;};
#define LIST_HEAD(n) struct list_head n={&n,&n}
#define INIT_LIST_HEAD(n) do{(n)->next=(n);(n)->prev=(n);}while(0)
#define list_for_each_entry(p,h,m) for(p=container_of((h)->next,__typeof__(*p),m);&p->m!=(h);p=container_of(p->m.next,__typeof__(*p),m))
static void list_add_tail(struct list_head *node,struct list_head *head){node->prev=head->prev;node->next=head;head->prev->next=node;head->prev=node;}
struct snd_event_ops {int(*enable)(struct device *,void *);void(*disable)(struct device *,void *);};
static int client_enable_error,client_enables,client_disables;
static int enable(struct device *dev,void *data){(void)dev;(void)data;client_enables++;return client_enable_error;}
static void disable(struct device *dev,void *data){(void)dev;(void)data;client_disables++;}
static const struct snd_event_ops fixture_ops={enable,disable};
static int compare(struct device *dev,void *data){return dev==data;}
'''

EVENT_CASES = r'''
int main(int argc,char **argv){assert(argc==2);const char *test=argv[1];int n;init_fixture();
 struct device dev={0},client_dev={0};struct snd_event_clients *clients=NULL;
 struct snd_event_client client={.dev=&client_dev,.ops=&fixture_ops,.state=true};INIT_LIST_HEAD(&client.node);list_add_tail(&client.node,&snd_event_client_list);
 if(sscanf(test,"client-allocation-%d",&n)==1){fail_alloc=n;for(unsigned i=0;i<3;i++)snd_event_mstr_add_client(&clients,compare,&client_dev);assert(IS_ERR(clients)&&PTR_ERR(clients)==-ENOMEM);}
 else if(!strcmp(test,"master-allocation-consumes-clients")){snd_event_mstr_add_client(&clients,compare,&client_dev);fail_alloc=allocation_calls;assert(snd_event_master_register(&dev,&fixture_ops,clients,NULL)==-ENOMEM&&!master);}
 else if(!strcmp(test,"partial-discovery-deregister-and-rebind")){snd_event_mstr_add_client(&clients,compare,&client_dev);struct device missing={0};snd_event_mstr_add_client(&clients,compare,&missing);assert(!snd_event_master_register(&dev,&fixture_ops,clients,NULL)&&master&&!master->clients_found&&client.attached);assert(!snd_event_master_deregister(&dev)&&!client.attached&&!master);clients=NULL;snd_event_mstr_add_client(&clients,compare,&client_dev);assert(!snd_event_master_register(&dev,&fixture_ops,clients,NULL)&&master->clients_found);assert(!snd_event_master_deregister(&dev)&&!client.attached);}
 else if(!strcmp(test,"duplicate-master-not-overwritten")){snd_event_mstr_add_client(&clients,compare,&client_dev);assert(!snd_event_master_register(&dev,&fixture_ops,clients,NULL));struct snd_master *old=master;clients=NULL;snd_event_mstr_add_client(&clients,compare,&client_dev);assert(snd_event_master_register(&dev,&fixture_ops,clients,NULL)==-EALREADY&&master==old);assert(!snd_event_master_deregister(&dev));}
 else if(!strcmp(test,"real-client-down-is-not-ready")){snd_event_mstr_add_client(&clients,compare,&client_dev);assert(!snd_event_master_register(&dev,&fixture_ops,clients,NULL));master->state=true;client.state=false;assert(!check_and_update_fwk_state()&&!master->fwk_state&&!client_enables);client.state=true;assert(!check_and_update_fwk_state()&&master->fwk_state&&client_enables==2);assert(!snd_event_master_deregister(&dev)&&client_disables==2);}
 else assert(0);assert(!master);assert_clean();puts("ok");return 0;}
'''

MACHINE_SHIM = r'''
struct msm_asoc_mach_data;
struct snd_event_clients;
struct wcd_mbhc_config {void *calibration;bool (*swap_gnd_mic)(struct snd_soc_component *);};
static struct wcd_mbhc_config wcd_mbhc_cfg;
static struct snd_soc_card *fixture_card;
static struct snd_soc_dai_link fixture_links[3];
static struct snd_soc_dai_link_component fixture_codec;
static struct msm_common_pdata *msm_common_get_pdata(struct snd_soc_card *card);
static void msm_common_set_pdata(struct snd_soc_card *card,struct msm_common_pdata *pdata);
static int populate_error,card_name_error,route_error,codec_error,register_error,master_error,notify_error;
static int register_calls,unregister_calls,master_register_calls,master_deregister_calls;
static bool deferred_core,fwk_enabled=true;
static bool msm_usbc_swap_gnd_mic(struct snd_soc_component *c){(void)c;return true;}
static struct snd_soc_card *populate_snd_card_dailinks(struct device *d,struct msm_asoc_mach_data *p);
static int msm_asoc_parse_soundcard_name(struct platform_device *p,struct snd_soc_card *c){(void)p;c->name="waipio-m81-snd-card";return card_name_error;}
static int snd_soc_of_parse_audio_routing(struct snd_soc_card *c,const char *n){(void)c;(void)n;return route_error;}
static int msm_populate_dai_link_component_of_node(struct snd_soc_card *c){(void)c;return codec_error;}
static void msm_parse_upd_configuration(struct platform_device *p,struct msm_asoc_mach_data *m){(void)p;(void)m;}
static int snd_soc_register_card(struct snd_soc_card *c){register_calls++;assert(msm_common_get_pdata(c));if(register_error)return register_error;c->instantiated=!deferred_core;return 0;}
static int snd_soc_unregister_card(struct snd_soc_card *c){assert(c);unregister_calls++;assert(msm_common_get_pdata(c));c->instantiated=false;event('U');return 0;}
static bool is_snd_event_fwk_enabled(void){return fwk_enabled;}
static struct snd_event_clients *opaque_clients;
static int master_adds;
static void snd_event_mstr_add_client(struct snd_event_clients **p,int (*cmp)(struct device *,void *),void *d){(void)cmp;(void)d;if(!*p)*p=(struct snd_event_clients *)kzalloc(8,GFP_KERNEL);master_adds++;}
static int snd_event_master_register(struct device *d,const struct snd_event_ops *o,struct snd_event_clients *p,void *data){(void)d;(void)o;(void)data;master_register_calls++;if(master_error){kfree(p);return master_error;}opaque_clients=p;return 0;}
static int snd_event_master_deregister(struct device *d){(void)d;master_deregister_calls++;assert(opaque_clients);kfree(opaque_clients);opaque_clients=NULL;event('D');return 0;}
static int snd_event_notify(struct device *d,unsigned n){(void)d;(void)n;return notify_error;}
#define SND_EVENT_UP 1
static const struct snd_event_ops waipio_ssr_ops={0};
static unsigned waipio_asoc_machine_driver;
static int driver_error,driver_registers,driver_unregisters;
static int platform_driver_register(void *p){(void)p;driver_registers++;return driver_error;}
static void platform_driver_unregister(void *p){(void)p;driver_unregisters++;}
'''

MACHINE_IMPL = r'''
static struct snd_soc_card *populate_snd_card_dailinks(struct device *d,struct msm_asoc_mach_data *p)
{(void)p;if(populate_error)return ERR_PTR(populate_error);fixture_card=devm_kzalloc(d,sizeof(*fixture_card),GFP_KERNEL);if(!fixture_card)return ERR_PTR(-ENOMEM);fixture_card->dai_link=fixture_links;fixture_card->num_links=3;return fixture_card;}
'''

MACHINE_CASES = r'''
int main(int argc,char **argv){assert(argc==2);const char *test=argv[1];int n;init_fixture();
 struct platform_device p={.dev.of_node=&root_node};for(unsigned i=0;i<3;i++)fixture_links[i]=(struct snd_soc_dai_link){.name="TERT_TDM",.codecs=&fixture_codec,.num_codecs=1};fixture_codec.dai_name="cs35l41-pcm";
 if(sscanf(test,"machine-alloc-%d",&n)==1){fail_alloc=n;assert(msm_asoc_machine_probe(&p)==-ENOMEM&&!p.dev.data);release_devres(&p.dev);}
 else if(!strcmp(test,"machine-common-clock-defer")){clock_error=-EPROBE_DEFER;assert(msm_asoc_machine_probe(&p)==-EPROBE_DEFER&&!p.dev.data);release_devres(&p.dev);}
 else if(!strcmp(test,"machine-codec-selection-error")){codec_error=-ENODEV;assert(msm_asoc_machine_probe(&p)==-ENODEV&&!p.dev.data&&!register_calls);release_devres(&p.dev);}
 else if(!strcmp(test,"machine-card-name-error")){card_name_error=-EILSEQ;assert(msm_asoc_machine_probe(&p)==-EILSEQ&&!p.dev.data);release_devres(&p.dev);}
 else if(!strcmp(test,"machine-routing-error")){route_error=-EINVAL;assert(msm_asoc_machine_probe(&p)==-EINVAL&&!p.dev.data);release_devres(&p.dev);}
 else if(!strcmp(test,"machine-register-failure")){register_error=-EPROBE_DEFER;assert(msm_asoc_machine_probe(&p)==-EPROBE_DEFER&&!p.dev.data&&!unregister_calls);release_devres(&p.dev);}
 else if(!strcmp(test,"machine-cleanup-action-failure")){fail_action=0;assert(msm_asoc_machine_probe(&p)==-ENOMEM&&!p.dev.data&&!register_calls);release_devres(&p.dev);}
 else if(!strcmp(test,"machine-ssr-registration-failure")){master_error=-ENOMEM;assert(msm_asoc_machine_probe(&p)==-ENOMEM&&!p.dev.data&&unregister_calls==1);release_devres(&p.dev);}
 else if(!strcmp(test,"machine-ssr-notify-failure")){notify_error=-EIO;assert(msm_asoc_machine_probe(&p)==-EIO&&!p.dev.data&&master_deregister_calls==1&&unregister_calls==1);release_devres(&p.dev);}
 else if(!strcmp(test,"machine-normal-remove")||!strcmp(test,"machine-deferred-core-remove")){deferred_core=!strcmp(test,"machine-deferred-core-remove");assert(!msm_asoc_machine_probe(&p));struct msm_asoc_mach_data *m=snd_soc_card_get_drvdata(p.dev.data);assert(m->card_registered&&m->ssr_registered&&m->common_pdata&&m->wcd_disabled);assert(!msm_asoc_machine_remove(&p)&&!p.dev.data);assert(!msm_asoc_machine_remove(&p));assert(unregister_calls==1&&master_deregister_calls==1);assert(strchr(events,'D')<strchr(events,'U'));release_devres(&p.dev);}
 else if(!strcmp(test,"machine-module-init-unwind")){driver_error=-EIO;assert(msm_asoc_machine_init()==-EIO&&!snd_card_pdata);driver_error=0;assert(!msm_asoc_machine_init());msm_asoc_machine_exit();assert(!snd_card_pdata&&driver_unregisters==1);}
 else assert(0);assert_clean();puts("ok");return 0;}
'''


class AudioSndEventLifecycleTests(NativeTest, unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        text = (AUDIO / 'soc/snd_event.c').read_text()
        types = ''.join(declaration(text, s) for s in ('struct snd_event_client {',
            'struct snd_event_client_array {', 'struct snd_event_clients {', 'struct snd_master {'))
        globals = 'static DEFINE_MUTEX(snd_event_mutex);\nstatic LIST_HEAD(snd_event_client_list);\nstatic struct snd_master *master;\n'
        funcs = ''.join(production_function(text, s) for s in ('static int check_and_update_fwk_state(',
            'static int snd_event_find_clients(', 'void snd_event_mstr_add_client(',
            'int snd_event_master_register(', 'int snd_event_master_deregister('))
        cls.compile(BASE + EVENT_SHIM + types + globals + funcs + EVENT_CASES,
                    'liuqin-snd-event-lifecycle-', extra_flags=('-fno-pie', '-no-pie'))


class AudioMachineLifecycleTests(NativeTest, unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        text = (AUDIO / 'asoc/waipio.c').read_text()
        shape = declaration(text, 'struct msm_asoc_mach_data {')
        funcs = ''.join(production_function(text, s) for s in ('struct msm_common_pdata *msm_common_get_pdata(',
            'void msm_common_set_pdata(', 'static int msm_audio_ssr_compare(', 'static int msm_audio_ssr_register(',
            'static void msm_machine_put_nodes(', 'static void msm_machine_cleanup(',
            'static int msm_asoc_machine_probe(', 'static int msm_asoc_machine_remove(',
            'static int __init msm_asoc_machine_init(', 'static void __exit msm_asoc_machine_exit('))
        cls.compile(BASE + EVENT_SHIM + MACHINE_SHIM + common_source() + shape + MACHINE_IMPL + funcs + MACHINE_CASES,
                    'liuqin-machine-lifecycle-', extra_flags=('-fno-pie', '-no-pie'))


MBHC_SHIM = r'''
struct wcd_mbhc_config {void *calibration;};
struct msm_asoc_mach_data {bool wcd_disabled,wsa_hac_enabled,ssr_online,removing;void *mbhc_calibration;struct wcd_mbhc_config mbhc_cfg;};
static struct msm_common_pdata *unused_common;
static const char *WCD938X_DRV_NAME="wcd938x",*WCD937X_DRV_NAME="wcd937x";
static struct snd_soc_pcm_runtime fixture_runtime;
static bool missing_runtime;
static int mbhc_error,mbhc_calls,cal_calls;
static struct snd_soc_pcm_runtime *snd_soc_get_pcm_runtime(struct snd_soc_card *card,struct snd_soc_dai_link *link){(void)card;(void)link;return missing_runtime?NULL:&fixture_runtime;}
static void *def_wcd_mbhc_cal(void){cal_calls++;return kzalloc(16,GFP_KERNEL);}
static int wcd938x_mbhc_hs_detect(struct snd_soc_component *c,struct wcd_mbhc_config *cfg){assert(c&&cfg->calibration);mbhc_calls++;return mbhc_error;}
static int wcd937x_mbhc_hs_detect(struct snd_soc_component *c,struct wcd_mbhc_config *cfg){return wcd938x_mbhc_hs_detect(c,cfg);}
static int snd_card_notify_user(unsigned status){(void)status;return 0;}
#define SND_CARD_STATUS_ONLINE 1
'''

MBHC_CASES = r'''
int main(int argc,char **argv){assert(argc==2);const char *test=argv[1];
 struct device dev={0};struct snd_soc_dai_link link={.name="RX"};struct snd_soc_card card={.dev=&dev,.dai_link=&link};
 struct msm_asoc_mach_data pdata={0};card.data=&pdata;struct snd_soc_component component={0};fixture_runtime.component=&component;
 if(!strcmp(test,"disabled-codec-no-fake-headset")){pdata.wcd_disabled=true;assert(!msm_snd_card_late_probe(&card)&&!mbhc_calls&&!cal_calls);}
 else if(!strcmp(test,"missing-runtime-error")){missing_runtime=true;assert(msm_snd_card_late_probe(&card)==-EINVAL&&!cal_calls);}
 else if(!strcmp(test,"calibration-allocation-error")){fail_alloc=0;assert(msm_snd_card_late_probe(&card)==-ENOMEM&&!pdata.mbhc_calibration);}
 else if(!strcmp(test,"detect-error-calibration-survives-core-unbind")){mbhc_error=-EIO;assert(msm_snd_card_late_probe(&card)==-EIO&&pdata.mbhc_calibration);mbhc_error=0;assert(!msm_snd_card_late_probe(&card)&&cal_calls==1);kfree(pdata.mbhc_calibration);}
 else if(!strcmp(test,"late-rebind-reuses-one-calibration")){assert(!msm_snd_card_late_probe(&card));assert(!msm_snd_card_late_probe(&card)&&cal_calls==1&&mbhc_calls==2);kfree(pdata.mbhc_calibration);}
 else assert(0);assert_clean();puts("ok");return 0;}
'''


class AudioMbhcLifecycleTests(NativeTest, unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        body = production_function((AUDIO / 'asoc/waipio.c').read_text(), 'static int msm_snd_card_late_probe(')
        cls.compile(BASE + MBHC_SHIM + body + MBHC_CASES, 'liuqin-audio-mbhc-', extra_flags=('-fno-pie', '-no-pie'))


class AudioLifecycleSourceGuards(unittest.TestCase):
    def test_common_is_private_and_mixer_reference_outlives_core_bind(self):
        text = (AUDIO / 'asoc/waipio.c').read_text()
        probe = production_function(text, 'static int msm_asoc_machine_probe(')
        self.assertLess(probe.index('msm_common_snd_init('), probe.index('snd_soc_register_card('))
        self.assertLess(probe.index('devm_add_action_or_reset('), probe.index('ret = snd_soc_register_card('))
        cleanup = production_function(text, 'static void msm_machine_cleanup(')
        self.assertLess(cleanup.index('snd_soc_unregister_card('), cleanup.index('msm_common_snd_deinit('))
        self.assertLess(cleanup.index('snd_soc_unregister_card('), cleanup.index('kfree(pdata->mbhc_calibration)'))
        self.assertIn('kobject_get(&pdata->aud_dev_kobj)', (AUDIO / 'asoc/msm_common.c').read_text())

    def test_fixed_asoc_late_probe_is_not_itself_instantiated_success(self):
        core = (KERNEL / 'sound/soc/soc-core.c').read_text()
        self.assertLess(core.index('ret = snd_soc_card_late_probe(card)'), core.index('card->instantiated = 1'))
        bind = production_function(core, 'static int snd_soc_bind_card(')
        self.assertIn('soc_cleanup_card_resources(card)', bind)


COMMON_NAMES = ('clock-defer-honest', 'kobject-publication-failure', 'sysfs-publication-failure',
                'sparse-cpus-bounded-capacity-selection', 'no-real-cpu-devices-error',
                'retained-kobject-after-deinit-safe', 'strict-pcm-state-store',
                'snd-card-global-init-error-and-exit', 'snd-card-global-publication-errors',
                'qos-control-own-state-reference', 'qos-control-update-failure-rollback',
                'fractional-hw-vote-error-rollback', 'common-normal-reprobe-no-state-leak')
COMMON_NAMES += tuple(f'init-allocation-{n}' for n in range(2)) + tuple(f'qos-add-failure-{n}' for n in range(2))
EVENT_NAMES = ('master-allocation-consumes-clients', 'partial-discovery-deregister-and-rebind',
               'duplicate-master-not-overwritten', 'real-client-down-is-not-ready')
EVENT_NAMES += tuple(f'client-allocation-{n}' for n in range(4))
MACHINE_NAMES = ('machine-common-clock-defer', 'machine-codec-selection-error', 'machine-card-name-error',
                 'machine-routing-error', 'machine-register-failure', 'machine-cleanup-action-failure',
                 'machine-ssr-registration-failure', 'machine-ssr-notify-failure', 'machine-normal-remove',
                 'machine-deferred-core-remove', 'machine-module-init-unwind') + tuple(f'machine-alloc-{n}' for n in range(4))
for cls, names in ((AudioCommonLifecycleTests, COMMON_NAMES), (AudioSndEventLifecycleTests, EVENT_NAMES),
                   (AudioMachineLifecycleTests, MACHINE_NAMES),
                   (AudioMbhcLifecycleTests, ('disabled-codec-no-fake-headset', 'missing-runtime-error',
                    'calibration-allocation-error', 'detect-error-calibration-survives-core-unbind',
                    'late-rebind-reuses-one-calibration'))):
    for _case in names:
        setattr(cls, 'test_' + _case.replace('-', '_'), lambda self, case=_case: self.check(case))
del cls

if __name__ == '__main__':
    unittest.main()
