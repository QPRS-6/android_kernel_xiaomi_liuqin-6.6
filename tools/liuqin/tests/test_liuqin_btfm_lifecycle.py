#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-only
"""ASan/UBSan host executions of production BTFM, stream and bus-probe C.

No module build, device, network, firmware download or controller operation.
"""
import hashlib
import os
from pathlib import Path
import re
import unittest

from qseecom_test_support import NativeTest, KERNEL, production_function
from liuqin_btfm_test_support import BT, SLIM, source, FIXTURE


CASES = r'''
static void bind_card(void){
    struct snd_soc_dai d=make_dai(2),other={0};
    struct snd_soc_dai_link links[2]={{.num_codecs=1},{.num_codecs=1}};
    struct snd_soc_pcm_runtime rtds[2]={{.dai_link=&links[0],.codecs={&d}},
                                      {.dai_link=&links[1],.codecs={&other}}};
    struct snd_soc_card card={.rtds=rtds,.count=2};host_component.card=&card;
    assert(!btfm_slim_codec_probe(&host_component));
    assert(links[0].nonatomic&&!links[1].nonatomic);host_component.card=NULL;
}
struct thread_arg {unsigned id;int ret;};
static void *thread_prepare(void *arg){struct thread_arg *a=arg;a->ret=prepare(a->id);return NULL;}
static void *thread_trigger(void *arg){struct thread_arg *a=arg;a->ret=trigger(a->id,SNDRV_PCM_TRIGGER_START);return NULL;}
static void *thread_status(void *unused){(void)unused;for(unsigned i=0;i<1000;i++)btfm_slim_status(&endpoint,SLIM_DEVICE_STATUS_UP);return NULL;}
static void *thread_ioctl(void *arg){struct file *f=arg;for(unsigned i=0;i<100;i++){
    long ret=btfm_slim_ioctl(f,BT_CMD_SLIM_TEST,0);assert(!ret||ret==-ENODEV);}
    return NULL;}
static void *thread_down(void *unused){(void)unused;host_bus_down();return NULL;}
static int generic_probe(struct slim_device *s){(void)s;return 0;}
static int status_notifications;
static int generic_status(struct slim_device *s,enum slim_device_status status){
    (void)s;(void)status;status_notifications++;return 0;
}
static struct slim_driver generic_driver={.probe=generic_probe,.device_status=generic_status};

int main(int argc,char **argv){
    assert(argc==2);const char *test=argv[1];fixture();
    if(!strncmp(test,"probe-allocation-",17)){
        fail_allocation=atoi(test+17);assert(btfm_slim_probe(&endpoint)==-ENOMEM);clean();
    }else if(!strcmp(test,"probe-action-failure")){
        action_error=-ENOMEM;assert(btfm_slim_probe(&endpoint)==-ENOMEM);clean();
    }else if(!strcmp(test,"probe-relocated-guard-failure")){
        action_error=-ENOMEM;fail_action_at=1;
        assert(btfm_slim_probe(&endpoint)==-ENOMEM);
        assert(codec_registers==1&&codec_unregisters==1&&!power_slimdev);clean();
    }else if(!strcmp(test,"probe-name-failure")){
        name_error=-EIO;assert(btfm_slim_probe(&endpoint)==-EIO);assert(!codec_registers);clean();
    }else if(!strcmp(test,"probe-codec-failure")){
        register_error=-EIO;assert(btfm_slim_probe(&endpoint)==-EIO);assert(!codec_unregisters);clean();
    }else if(!strcmp(test,"probe-misc-failure")){
        misc_error=-ENOMEM;assert(btfm_slim_probe(&endpoint)==-ENOMEM);
        assert(codec_registers==1&&codec_unregisters==1);clean();
    }else if(!strcmp(test,"probe-power-defer")){
        probe_finished=false;assert(btfm_slim_probe(&endpoint)==-EPROBE_DEFER);
        assert(!codec_registers&&!power_unregisters);clean();
    }else if(!strcmp(test,"probe-power-other-owner")){
        power_register_error=-EBUSY;assert(btfm_slim_probe(&endpoint)==-EBUSY);
        assert(!codec_registers&&!power_unregisters);clean();
    }else if(!strcmp(test,"power-registration-balanced-all-failures")){
        register_error=-ENOMEM;assert(btfm_slim_probe(&endpoint)==-ENOMEM);
        assert(power_registers==1&&power_unregisters==1&&!power_slimdev);clean();
    }else if(!strcmp(test,"power-real-contract-owner-and-teardown")){
        struct btfmslim *b=probe_ok();int refs=atomic_load(&endpoint.dev.refs);
        assert(!btpower_register_slimdev(&endpoint.dev)&&atomic_load(&endpoint.dev.refs)==refs);
        assert(btpower_register_slimdev(&query_pgd.dev)==-EBUSY);
        assert(btpower_unregister_slimdev(&query_pgd.dev)==-ENODEV);
        host_power_data.teardown_pending=true;
        assert(btpower_register_slimdev(&endpoint.dev)==-EPROBE_DEFER);
        assert(!btpower_unregister_slimdev(&endpoint.dev)&&!power_slimdev);
        assert(!btpower_unregister_slimdev(&endpoint.dev));b->power_registered=false;clean();
    }else if(!strcmp(test,"probe-no-controller")){
        endpoint.ctrl=NULL;assert(btfm_slim_probe(&endpoint)==-EPROBE_DEFER);assert(!live_allocations);clean();
    }else if(!strcmp(test,"probe-no-dt-query-device")){
        assert(btfm_slim_probe(&query_pgd)==-ENODEV);assert(!live_allocations);clean();
    }else if(!strcmp(test,"core-postprobe-on-demand-bound-with-invalid-address")){
        addr_error_at=-2;assert(!slim_device_probe(&endpoint.dev));
        assert(component_registered&&!endpoint.is_laddr_valid&&!addr_calls&&!read_calls&&!chipset_queries);
        assert(!bt_status());struct btfmslim *b=dev_get_drvdata(&endpoint.dev);
        assert(btfm_slim_hw_init(b)==-ENODEV&&!b->enabled&&!read_calls);
        host_release_devres(&endpoint.dev);
        assert(!component_registered&&!live_allocations&&!btfm_slim_owner);
        addr_error_at=-1;assert(!slim_device_probe(&endpoint.dev));
        assert(component_registered&&!read_calls);clean();
    }else if(!strcmp(test,"core-generic-still-requires-real-address")){
        endpoint.dev.driver=&generic_driver.driver;addr_error_at=0;
        assert(slim_device_probe(&endpoint.dev)==-EPROBE_DEFER&&!endpoint.is_laddr_valid);
        assert(addr_calls==1&&!status_notifications&&!component_registered);
        addr_error_at=-1;assert(!slim_device_probe(&endpoint.dev));
        assert(endpoint.is_laddr_valid&&status_notifications==1);clean();
    }else if(!strcmp(test,"core-address-policy-validation-and-devres-rollback")){
        assert(devm_slim_set_address_on_demand(NULL)==-EINVAL);
        endpoint.dev.bus=NULL;assert(devm_slim_set_address_on_demand(&endpoint)==-EINVAL);
        endpoint.dev.bus=&slimbus_bus;endpoint.dev.driver=NULL;
        assert(devm_slim_set_address_on_demand(&endpoint)==-EINVAL);
        endpoint.dev.driver=&btfm_slim_driver.driver;
        assert(!devm_slim_set_address_on_demand(&endpoint));int allocations=allocation_calls;
        assert(!devm_slim_set_address_on_demand(&endpoint)&&allocation_calls==allocations);
        assert(!endpoint.is_laddr_valid&&!addr_calls&&!endpoint.laddr);
        endpoint.dev.driver=&generic_driver.driver;assert(!slim_address_is_on_demand(&endpoint));
        endpoint.dev.driver=&btfm_slim_driver.driver;host_release_devres(&endpoint.dev);
        assert(!slim_address_is_on_demand(&endpoint)&&!live_allocations);clean();
    }else if(!strcmp(test,"core-on-demand-repeated-down-invalidates-remapped-product")){
        struct btfmslim *b=probe_ok();set_maps();chipset_version=QCA_CHEROKEE_SOC_ID_0310;
        startup(2,48000,1);assert(!prepare(2)&&!trigger(2,0));
        assert(endpoint.status==SLIM_DEVICE_STATUS_DOWN&&!endpoint.is_laddr_valid&&b->slim_pgd==&query_pgd);
        unsigned generation=atomic_read(&b->generation);host_bus_down();
        assert(atomic_read(&b->generation)==generation+1&&!bt_status());
        host_bus_down();assert(atomic_read(&b->generation)==generation+2);
        host_flush_work();assert(!remote_active&&!b->dais[2].sruntime->ports);
        shutdown(2);clean();
    }else if(!strcmp(test,"core-generic-duplicate-status-stays-suppressed")){
        endpoint.dev.driver=&generic_driver.driver;
        slim_device_update_status(&endpoint,SLIM_DEVICE_STATUS_DOWN);assert(!status_notifications);
        slim_device_update_status(&endpoint,SLIM_DEVICE_STATUS_UP);
        slim_device_update_status(&endpoint,SLIM_DEVICE_STATUS_UP);assert(status_notifications==1);
        slim_device_update_status(&endpoint,SLIM_DEVICE_STATUS_DOWN);
        slim_device_update_status(&endpoint,SLIM_DEVICE_STATUS_DOWN);assert(status_notifications==2);clean();
    }else if(!strcmp(test,"register-once-not-ready")){
        struct btfmslim *b=probe_ok();assert(!bt_status());
        for(unsigned i=0;i<20;i++){
            assert(!btfm_slim_status(&endpoint,SLIM_DEVICE_STATUS_UP));
            assert(!btfm_slim_status(&endpoint,SLIM_DEVICE_STATUS_DOWN));
        }
        host_flush_work();assert(codec_registers==1&&b->codec_registered&&!b->enabled);
        assert(btfm_slim_register_codec(b)==-EALREADY);assert(!bt_status());clean();
    }else if(!strcmp(test,"duplicate-dt-endpoint-rejected")){
        probe_ok();struct device_node node={.available=true};query_pgd.dev.of_node=&node;
        query_pgd.dev.driver=&btfm_slim_driver.driver;
        assert(btfm_slim_probe(&query_pgd)==-EBUSY);assert(codec_registers==1);
        host_release_devres(&query_pgd.dev);clean();
    }else if(!strcmp(test,"codec-control-error-and-nonatomic-links")){
        probe_ok();control_error=-ENOMEM;struct snd_soc_card card={0};host_component.card=&card;
        assert(btfm_slim_codec_probe(&host_component)==-ENOMEM);control_error=0;bind_card();clean();
    }else if(!strcmp(test,"open-file-survives-remove")){
        struct btfmslim *b=probe_ok();struct file f={.private_data=&b->miscdev};
        assert(!btfm_slim_open(NULL,&f));assert(atomic_load(&b->ref.refs)==2);
        btfm_slim_remove(&endpoint);host_release_devres(&endpoint.dev);
        assert(live_allocations==3&&!published_misc&&!btfm_slim_owner);
        assert(btfm_slim_ioctl(&f,BT_CMD_SLIM_TEST,0)==-ENODEV);
        assert(btfm_slim_ioctl(&f,0xdead,0)==-ENOTTY);
        assert(!btfm_slim_close(NULL,&f));clean();
    }else if(!strcmp(test,"open-denied-after-remove-begins")){
        struct btfmslim *b=probe_ok();struct file f={.private_data=&b->miscdev};
        WRITE_ONCE(b->removing,true);assert(btfm_slim_open(NULL,&f)==-ENODEV);
        assert(atomic_load(&b->ref.refs)==1);clean();
    }else if(!strcmp(test,"ioctl-validation-no-io")){
        struct btfmslim *b=probe_ok();struct file f={.private_data=&b->miscdev};assert(!btfm_slim_open(NULL,&f));
        assert(btfm_slim_ioctl(&f,0xdead,0)==-ENOTTY);
        assert(btfm_slim_ioctl(&f,BT_CMD_SLIM_TEST,1)==-EINVAL);
        assert(!addr_calls&&!read_calls);btfm_slim_close(NULL,&f);clean();
    }else if(!strcmp(test,"zero-chipset-not-ready")){
        struct btfmslim *b=probe_ok();chipset_version=0;assert(btfm_slim_hw_init(b)==-EAGAIN);
        assert(!b->enabled&&!addr_calls&&!read_calls);clean();
    }else if(!strncmp(test,"address-get-failure-",20)){
        struct btfmslim *b=probe_ok();get_error_at=atoi(test+20);assert(btfm_slim_hw_init(b)==-ENOMEM);
        assert(!b->enabled&&!read_calls);clean();
    }else if(!strncmp(test,"logical-address-failure-",24)){
        struct btfmslim *b=probe_ok();int retry=atoi(test+24);
        if(!retry){
            addr_error_at=-2;assert(btfm_slim_hw_init(b)==-ENODEV);
            assert(!b->enabled&&!read_calls&&addr_calls>1);
        }else{
            addr_error_at=0;assert(!btfm_slim_hw_init(b));
            assert(b->enabled&&read_calls==2&&addr_calls==3);
        }
        clean();
    }else if(!strncmp(test,"vendor-read-failure-",20)){
        struct btfmslim *b=probe_ok();read_error_at=atoi(test+20);assert(btfm_slim_hw_init(b)==-EIO);
        assert(!b->enabled&&read_calls==read_error_at+1);clean();
    }else if(!strcmp(test,"zero-register-values-are-valid")){
        struct btfmslim *b=probe_ok();assert(!btfm_slim_hw_init(b));assert(b->enabled&&read_calls==2);
        assert(!bt_status());assert(!btfm_slim_hw_init(b));assert(read_calls==2);clean();
    }else if(!strcmp(test,"bus-down-during-revision-read")){
        struct btfmslim *b=probe_ok();induce_down_in_read=true;endpoint.status=SLIM_DEVICE_STATUS_UP;
        assert(btfm_slim_hw_init(b)==-ENETRESET);assert(!b->enabled);host_flush_work();clean();
    }else if(!strcmp(test,"product-ea-selection-and-map-preserved")){
        struct btfmslim *b=probe_ok();set_maps();chipset_version=QCA_CHEROKEE_SOC_ID_0310;
        assert(!btfm_slim_hw_init(b));assert(endpoint.e_addr.prod_code==0x221);
        assert(b->slim_pgd==&query_pgd&&query_pgd.e_addr.prod_code==0x220&&query_ifd.e_addr.dev_index==0);
        assert(b->tx_chs[1].port==5&&b->tx_chs[2].port==4&&b->tx_chs[1].ch==160);
        assert(!btfm_slim_hw_deinit(b));chipset_version=QCA_MOSELLE_SOC_ID_0100;
        assert(!btfm_slim_hw_init(b));assert(query_pgd.e_addr.prod_code==0x222&&query_ifd.e_addr.prod_code==0x222);clean();
    }else if(!strcmp(test,"map-validation-transactional")){
        struct btfmslim *b=probe_ok();set_maps();struct snd_soc_dai d=make_dai(2);
        unsigned tx[]={159,300,161},rx[]={157,158};
        assert(btfm_slim_dai_set_channel_map(&d,3,tx,2,rx)==-EINVAL);assert(b->tx_chs[1].ch==160);
        tx[1]=159;assert(btfm_slim_dai_set_channel_map(&d,3,tx,2,rx)==-EINVAL);
        assert(btfm_slim_dai_set_channel_map(&d,4,tx,2,rx)==-EINVAL);
        assert(btfm_slim_dai_set_channel_map(&d,1,NULL,2,rx)==-EINVAL);
        assert(!btfm_slim_dai_set_channel_map(&d,0,NULL,0,NULL));clean();
    }else if(!strcmp(test,"map-get-null-other-direction-no-clobber")){
        probe_ok();set_maps();struct snd_soc_dai d=make_dai(0);unsigned tx_n=99,rx_n=99,slots[3]={9,9,1234};
        assert(!btfm_slim_dai_get_channel_map(&d,&tx_n,slots,&rx_n,NULL));
        assert(tx_n==2&&!rx_n&&slots[0]==160&&slots[1]==161&&slots[2]==1234);
        d=make_dai(2);assert(!btfm_slim_dai_get_channel_map(&d,&tx_n,NULL,&rx_n,slots));
        assert(!tx_n&&rx_n==1&&slots[0]==157&&slots[2]==1234);
        assert(btfm_slim_dai_get_channel_map(&d,NULL,NULL,&rx_n,slots)==-EINVAL);clean();
    }else if(!strcmp(test,"map-missing-not-fabricated")){
        probe_ok();struct snd_soc_dai d=make_dai(0);unsigned tx_n=99,rx_n=99,slots[]={42,43};
        assert(btfm_slim_dai_get_channel_map(&d,&tx_n,slots,&rx_n,NULL)==-ENODATA);
        assert(tx_n==99&&rx_n==99&&slots[0]==42);clean();
    }else if(!strcmp(test,"map-change-denied-with-stream")){
        probe_ok();set_maps();startup(2,48000,1);struct snd_soc_dai d=make_dai(2);unsigned rx[]={150};
        assert(btfm_slim_dai_set_channel_map(&d,0,NULL,1,rx)==-EBUSY);shutdown(2);clean();
    }else if(!strcmp(test,"mixer-return-values-truthful")){
        probe_ok();struct snd_kcontrol k={.component=&host_component};struct snd_ctl_elem_value v={0};
        assert(!btfm_get_feedback_ch_setting(&k,&v)&&!v.value.integer.value[0]);
        assert(!btfm_put_feedback_ch_setting(&k,&v));v.value.integer.value[0]=1;
        assert(btfm_put_feedback_ch_setting(&k,&v)==1);assert(!btfm_put_feedback_ch_setting(&k,&v));
        v.value.integer.value[0]=2;assert(btfm_put_feedback_ch_setting(&k,&v)==-EINVAL);
        assert(!bt_status());clean();
    }else if(!strcmp(test,"mixer-feedback-busy-while-prepared")){
        probe_ok();set_maps();startup(2,48000,1);assert(!prepare(2));
        struct snd_kcontrol k={.component=&host_component};struct snd_ctl_elem_value v={0};v.value.integer.value[0]=1;
        assert(btfm_put_feedback_ch_setting(&k,&v)==-EBUSY);shutdown(2);clean();
    }else if(!strcmp(test,"atomic-pcm-rejected-before-io")){
        probe_ok();struct snd_soc_dai d=make_dai(2);struct snd_pcm pcm={0};struct snd_pcm_substream s={.pcm=&pcm};
        assert(btfm_slim_dai_startup(&s,&d)==-EOPNOTSUPP);assert(!addr_calls);
        assert(btfm_slim_dai_trigger(&s,0,&d)==-EOPNOTSUPP);clean();
    }else if(!strncmp(test,"stream-allocation-failure-",26)){
        probe_ok();set_maps();int n=atoi(test+26);struct btfmslim *b=dev_get_drvdata(&endpoint.dev);
        assert(!btfm_slim_hw_init(b));fail_allocation=allocation_calls+n;
        struct snd_soc_dai d=make_dai(2);struct snd_pcm_substream s={.pcm=&host_pcm};
        assert(btfm_slim_dai_startup(&s,&d)==-ENOMEM);assert(!b->dais[2].owner&&!b->dais[2].sruntime);clean();
    }else if(!strcmp(test,"stream-invalid-params-and-owner")){
        probe_ok();set_maps();startup(2,48000,1);struct snd_soc_dai d=make_dai(2);
        struct snd_pcm_hw_params p={.rate=48000,.width=16,.channels=2,.format=SNDRV_PCM_FORMAT_S16_LE};
        assert(!btfm_slim_dai_hw_params(&streams[2],&p,&d));p.rate=0;
        assert(btfm_slim_dai_hw_params(&streams[2],&p,&d)==-EINVAL);p.rate=48000;p.width=32;
        assert(btfm_slim_dai_hw_params(&streams[2],&p,&d)==-EINVAL);
        assert(btfm_slim_dai_startup(&streams[2],&d)==-EBUSY);
        struct snd_pcm_substream stranger={.pcm=&host_pcm};assert(btfm_slim_dai_prepare(&stranger,&d)==-EINVAL);
        btfm_slim_dai_shutdown(&stranger,&d);assert(dev_get_drvdata(&endpoint.dev));shutdown(2);clean();
    }else if(!strcmp(test,"prepare-port-allocation-failure")){
        probe_ok();set_maps();startup(2,48000,1);fail_allocation=allocation_calls;
        assert(prepare(2)==-ENOMEM);assert(!remote_connections&&!remote_vendor_ports);shutdown(2);clean();
    }else if(!strcmp(test,"prepare-owner-pin-failure")){
        probe_ok();set_maps();startup(2,48000,1);host_module.going=true;
        assert(prepare(2)==-ENODEV);assert(!remote_connections&&!remote_vendor_ports);shutdown(2);host_module.going=false;clean();
    }else if(!strcmp(test,"prepare-unconfigured-map-and-controller")){
        struct btfmslim *b=probe_ok();startup(2,48000,1);assert(prepare(2)==-EINVAL);shutdown(2);
        set_maps();startup(2,48000,1);controller.disable_stream=NULL;
        assert(prepare(2)==-EOPNOTSUPP);controller.disable_stream=host_disable_stream;
        controller.a_framer=NULL;assert(prepare(2)==-EOPNOTSUPP);controller.a_framer=&framer;
        b->rx_chs[0].port=32;assert(prepare(2)==-EINVAL);b->rx_chs[0].port=16;shutdown(2);clean();
    }else if(!strncmp(test,"prepare-connect-failure-",24)){
        probe_ok();set_maps();startup(0,48000,2);connect_error_at=atoi(test+24);effect_on_error=true;
        assert(prepare(0)==-EIO);assert(!remote_connections&&!remote_vendor_ports&&!bt_status());shutdown(0);clean();
    }else if(!strncmp(test,"prepare-vendor-write-failure-",29)){
        probe_ok();set_maps();startup(0,48000,2);write_error_at=atoi(test+29);effect_on_error=true;
        assert(prepare(0)==-EIO);assert(!remote_connections&&!remote_vendor_ports&&!bt_status());shutdown(0);clean();
    }else if(!strcmp(test,"enable-error-not-fake-eisconn")){
        probe_ok();set_maps();startup(2,48000,1);enable_error=-EISCONN;effect_on_error=true;
        assert(prepare(2)==-EISCONN);
        assert(!bt_status()&&!remote_active&&!remote_vendor_ports&&!remote_connections);shutdown(2);clean();
    }else if(!strcmp(test,"prepare-order-port-before-connect-and-enable")){
        probe_ok();set_maps();startup(2,44100,1);event_count=0;events[0]=0;
        assert(!prepare(2));
        assert(!strcmp(events,"wce"));
        assert(bt_status()==1&&remote_active);
        assert((remote_connections&BIT(16))&&(remote_vendor_ports&BIT(16)));
        assert(!trigger(2,SNDRV_PCM_TRIGGER_START));
        shutdown(2);clean();
    }else if(!strcmp(test,"stream-four-dais-complete-cycle")){
        probe_ok();set_maps();for(unsigned id=0;id<4;id++){
            startup(id,48000,id==0?2:1);assert(!prepare(id));assert(bt_status()==1);
            assert(!trigger(id,SNDRV_PCM_TRIGGER_START));assert(bt_status()==1);
            assert(!trigger(id,SNDRV_PCM_TRIGGER_START));assert(!prepare(id));
            assert(!trigger(id,SNDRV_PCM_TRIGGER_PAUSE_PUSH));assert(!bt_status());
            assert(!trigger(id,SNDRV_PCM_TRIGGER_PAUSE_RELEASE));assert(bt_status()==1);
            assert(!trigger(id,SNDRV_PCM_TRIGGER_STOP));assert(!bt_status());shutdown(id);
            assert(!remote_connections&&!remote_vendor_ports&&!remote_active);
        }clean();
    }else if(!strcmp(test,"stream-all-supported-rates")){
        probe_ok();set_maps();unsigned rates[]={8000,16000,44100,48000,88200,96000,192000};
        for(unsigned n=0;n<ARRAY_SIZE(rates);n++)for(unsigned id=1;id<3;id++){
            startup(id,rates[n],1);assert(!prepare(id));assert(!trigger(id,0));assert(!trigger(id,1));shutdown(id);
        }clean();
    }else if(!strcmp(test,"fm-remapped-ports-channel-order")){
        probe_ok();set_maps();chipset_version=QCA_CHEROKEE_SOC_ID_0310;startup(0,48000,2);assert(!prepare(0));
        struct btfmslim *b=dev_get_drvdata(&endpoint.dev);struct slim_stream_runtime *rt=b->dais[0].sruntime;
        assert(rt->ports[0].id==5&&rt->ports[0].ch.id==160&&rt->ports[1].id==4&&rt->ports[1].ch.id==161);
        assert(!trigger(0,0));shutdown(0);clean();
    }else if(!strcmp(test,"concurrent-rx-tx-isolated")){
        probe_ok();set_maps();startup(1,8000,1);startup(2,88200,1);
        struct thread_arg a={.id=1},b={.id=2};pthread_t t,u;
        assert(!pthread_create(&t,NULL,thread_prepare,&a));assert(!pthread_create(&u,NULL,thread_prepare,&b));
        assert(!pthread_join(t,NULL)&&!pthread_join(u,NULL));assert(!a.ret&&!b.ret);
        assert(!pthread_create(&t,NULL,thread_trigger,&a));assert(!pthread_create(&u,NULL,thread_trigger,&b));
        assert(!pthread_join(t,NULL)&&!pthread_join(u,NULL));assert(!a.ret&&!b.ret);
        struct btfmslim *p=dev_get_drvdata(&endpoint.dev);assert(p->dais[1].sruntime->rate==8000&&p->dais[2].sruntime->rate==88200);
        shutdown(1);assert(bt_status()==1&&p->dais[2].active);shutdown(2);clean();
    }else if(!strcmp(test,"port-and-channel-conflict-rejected")){
        struct btfmslim *b=probe_ok();set_maps();startup(2,48000,1);startup(3,48000,1);assert(!prepare(2));
        b->rx_chs[1].port=b->rx_chs[0].port;assert(prepare(3)==-EBUSY);b->rx_chs[1].port=17;
        b->rx_chs[1].ch=b->rx_chs[0].ch;assert(prepare(3)==-EBUSY);b->rx_chs[1].ch=158;
        assert(!prepare(3));shutdown(2);shutdown(3);clean();
    }else if(!strcmp(test,"bus-down-old-stream-no-reuse")){
        probe_ok();set_maps();startup(2,48000,1);assert(!prepare(2)&&!trigger(2,0));host_bus_down();
        assert(!bt_status()&&trigger(2,0)==-EPIPE);host_flush_work();
        assert(!remote_connections&&!remote_vendor_ports&&!remote_active);assert(prepare(2)==-EPIPE);
        shutdown(2);startup(2,48000,1);assert(!prepare(2)&&!trigger(2,0));shutdown(2);clean();
    }else if(!strcmp(test,"bus-down-during-connect")){
        probe_ok();set_maps();startup(2,48000,1);induce_down_in_connect=true;
        assert(prepare(2)==-ENETRESET);host_flush_work();assert(!bt_status());shutdown(2);clean();
    }else if(!strcmp(test,"bus-down-during-enable")){
        probe_ok();set_maps();startup(2,48000,1);induce_down_in_enable=true;
        assert(prepare(2)==-ENETRESET);host_flush_work();assert(!bt_status());shutdown(2);clean();
    }else if(!strcmp(test,"bus-down-concurrent-status-no-io-lock-deadlock")){
        struct btfmslim *b=probe_ok();set_maps();startup(2,48000,1);assert(!prepare(2)&&!trigger(2,0));
        mutex_lock(&b->io_lock);pthread_t t;assert(!pthread_create(&t,NULL,thread_down,NULL));
        assert(!pthread_join(t,NULL));assert(atomic_read(&b->generation)!=b->dais[2].generation);
        mutex_unlock(&b->io_lock);assert(!bt_status());host_flush_work();shutdown(2);clean();
    }else if(!strcmp(test,"delayed-down-work-does-not-destroy-new-stream")){
        struct btfmslim *b=probe_ok();set_maps();startup(2,48000,1);assert(!prepare(2)&&!trigger(2,0));host_bus_down();
        shutdown(2);startup(2,48000,1);assert(!prepare(2)&&!trigger(2,0));
        unsigned generation=b->dais[2].generation;host_flush_work();
        assert(b->dais[2].active&&!b->dais[2].lost&&b->dais[2].generation==generation&&bt_status()==1);
        shutdown(2);clean();
    }else if(!strcmp(test,"stop-error-quarantine-no-replay")){
        struct btfmslim *b=probe_ok();set_maps();startup(2,48000,1);assert(!prepare(2)&&!trigger(2,0));
        disable_error=-ETIMEDOUT;assert(trigger(2,1)==-ETIMEDOUT);assert(!bt_status());
        assert(b->transport_error==-ETIMEDOUT&&b->dais[2].sruntime->ports&&atomic_load(&host_module.refs)==1);
        int attempts=disable_calls;assert(trigger(2,1)==-ETIMEDOUT&&disable_calls==attempts);
        assert(trigger(2,0)==-ETIMEDOUT);shutdown(2);assert(disable_calls==attempts&&!b->dais[2].owner);
        host_bus_down();host_flush_work();assert(!b->transport_error&&!b->dais[2].sruntime&&!atomic_load(&host_module.refs));clean();
    }else if(!strcmp(test,"disconnect-error-no-replay")){
        struct btfmslim *b=probe_ok();set_maps();startup(2,44100,1);assert(!prepare(2)&&!trigger(2,0));
        disconnect_error_at=0;assert(trigger(2,1)==-ETIMEDOUT);assert(disconnect_calls==1);
        assert(b->dais[2].sruntime->ports&&!bt_status());assert(trigger(2,1)==-ETIMEDOUT&&disconnect_calls==1);
        host_bus_down();host_flush_work();shutdown(2);clean();
    }else if(!strcmp(test,"stop-vendor-error-retained")){
        struct btfmslim *b=probe_ok();set_maps();startup(2,48000,1);assert(!prepare(2)&&!trigger(2,0));
        write_error_at=write_calls;assert(trigger(2,1)==-EIO);assert(b->dais[2].sruntime->ports&&!bt_status());
        host_bus_down();host_flush_work();shutdown(2);clean();
    }else if(!strcmp(test,"component-unbind-rebind-drains")){
        probe_ok();set_maps();startup(2,48000,1);assert(!prepare(2)&&!trigger(2,0));
        btfm_slim_codec_remove(&host_component);assert(!remote_connections&&!remote_vendor_ports&&!remote_active);
        assert(!bt_status());bind_card();set_maps();startup(2,48000,1);shutdown(2);clean();
    }else if(!strcmp(test,"partial-enable-cleanup-error-retained")){
        struct btfmslim *b=probe_ok();set_maps();startup(2,48000,1);
        enable_error=-EIO;disable_error=-ETIMEDOUT;effect_on_error=true;
        assert(prepare(2)==-EIO);assert(b->transport_error==-ETIMEDOUT&&b->dais[2].sruntime->ports);
        assert(!bt_status());int calls=disable_calls;assert(trigger(2,0)==-ETIMEDOUT&&disable_calls==calls);
        host_bus_down();host_flush_work();shutdown(2);clean();
    }else if(!strcmp(test,"hw-free-never-success-on-stop-error")){
        struct btfmslim *b=probe_ok();set_maps();startup(2,48000,1);assert(!prepare(2)&&!trigger(2,0));
        disable_error=-ETIMEDOUT;struct snd_soc_dai d=make_dai(2);
        assert(btfm_slim_dai_hw_free(&streams[2],&d)==-ETIMEDOUT&&b->dais[2].params_set);
        host_bus_down();host_flush_work();shutdown(2);clean();
    }else if(!strcmp(test,"remove-active-stream-stops-before-data-free")){
        probe_ok();set_maps();startup(2,48000,1);assert(!prepare(2)&&!trigger(2,0));
        clean();assert(!remote_connections&&!remote_vendor_ports&&!remote_active);
    }else if(!strcmp(test,"idle-reopen-rechecks-hardware")){
        struct btfmslim *b=probe_ok();set_maps();startup(2,48000,1);shutdown(2);assert(!b->enabled);
        int reads=read_calls;startup(2,48000,1);assert(read_calls==reads+2);shutdown(2);clean();
    }else if(!strcmp(test,"prate-matches-real-core-for-supported-rates")){
        unsigned rates[]={8000,16000,44100,48000,88200,96000,192000};
        for(unsigned i=0;i<ARRAY_SIZE(rates);i++)assert(btfm_slim_prate(rates[i])==slim_get_prate_code(rates[i]));
        assert(btfm_slim_prate(0)==-EINVAL);clean();
    }else if(!strcmp(test,"vendor-delay-consumes-feedback-only-on-success")){
        struct btfmslim *b=probe_ok();set_maps();chipset_version=QCA_APACHE_SOC_ID_0100;
        b->feedback_ch_setting=1;startup(1,8000,1);assert(!prepare(1)&&!trigger(1,0));assert(!b->feedback_ch_setting);
        assert(!trigger(1,1));assert(!trigger(1,0));assert(!trigger(1,1));shutdown(1);
        startup(2,44100,1);assert(!prepare(2)&&!trigger(2,0));assert(sleep_calls==1);shutdown(2);clean();
    }else if(!strcmp(test,"44k-sink-disconnect-before-remove")){
        probe_ok();set_maps();startup(2,44100,1);assert(!prepare(2)&&!trigger(2,0));event_count=0;events[0]=0;
        assert(!trigger(2,1));assert(events[0]=='d'&&strchr(events,'s'));shutdown(2);clean();
    }else if(!strcmp(test,"vendor-reg-zero-and-first-error")){
        struct btfmslim *b=probe_ok();assert(!btfm_slim_hw_init(b));mutex_lock(&b->io_lock);
        assert(btfm_slim_read(b,0,IFD)==0);assert(btfm_slim_read(b,0x400,IFD)==-EINVAL);
        assert(btfm_slim_read(b,0,2)==-EINVAL);assert(btfm_slim_write(b,0x400,0,IFD)==-EINVAL);
        assert(btfm_slim_wcn3990_enable_port(b,15,1,1)==-EINVAL);
        assert(btfm_slim_wcn3990_enable_port(b,32,1,1)==-EINVAL);
        assert(btfm_slim_wcn3990_enable_port(b,16,0,1)==-EINVAL);
        mutex_unlock(&b->io_lock);clean();
    }else if(!strcmp(test,"remove-versus-status-and-open-ioctl")){
        struct btfmslim *b=probe_ok();struct file f={.private_data=&b->miscdev};assert(!btfm_slim_open(NULL,&f));
        pthread_t t,u;assert(!pthread_create(&t,NULL,thread_status,NULL));assert(!pthread_create(&u,NULL,thread_ioctl,&f));
        btfm_slim_remove(&endpoint);assert(!pthread_join(t,NULL)&&!pthread_join(u,NULL));
        assert(btfm_slim_ioctl(&f,BT_CMD_SLIM_TEST,0)==-ENODEV);btfm_slim_close(NULL,&f);clean();
    }else assert(!"unknown case");
    puts("ok");return 0;
}
'''


NAMES = (
    "probe-action-failure", "probe-relocated-guard-failure", "probe-name-failure", "probe-codec-failure", "probe-misc-failure",
    "probe-no-controller", "probe-no-dt-query-device", "core-postprobe-on-demand-bound-with-invalid-address",
    "core-generic-still-requires-real-address", "core-address-policy-validation-and-devres-rollback",
    "core-on-demand-repeated-down-invalidates-remapped-product", "core-generic-duplicate-status-stays-suppressed",
    "probe-power-defer", "probe-power-other-owner", "power-registration-balanced-all-failures",
    "power-real-contract-owner-and-teardown",
    "register-once-not-ready", "duplicate-dt-endpoint-rejected", "codec-control-error-and-nonatomic-links",
    "open-file-survives-remove", "open-denied-after-remove-begins", "ioctl-validation-no-io",
    "zero-chipset-not-ready", "zero-register-values-are-valid", "bus-down-during-revision-read",
    "product-ea-selection-and-map-preserved", "map-validation-transactional",
    "map-get-null-other-direction-no-clobber", "map-missing-not-fabricated", "map-change-denied-with-stream",
    "mixer-return-values-truthful", "mixer-feedback-busy-while-prepared", "atomic-pcm-rejected-before-io",
    "stream-invalid-params-and-owner", "prepare-port-allocation-failure", "prepare-owner-pin-failure",
    "enable-error-not-fake-eisconn", "prepare-order-port-before-connect-and-enable",
    "stream-four-dais-complete-cycle", "stream-all-supported-rates",
    "fm-remapped-ports-channel-order", "concurrent-rx-tx-isolated", "port-and-channel-conflict-rejected",
    "bus-down-old-stream-no-reuse", "bus-down-during-connect", "bus-down-during-enable",
    "stop-error-quarantine-no-replay", "disconnect-error-no-replay", "stop-vendor-error-retained",
    "component-unbind-rebind-drains", "44k-sink-disconnect-before-remove", "vendor-reg-zero-and-first-error",
    "remove-versus-status-and-open-ioctl",
    "prepare-unconfigured-map-and-controller", "bus-down-concurrent-status-no-io-lock-deadlock",
    "delayed-down-work-does-not-destroy-new-stream", "partial-enable-cleanup-error-retained",
    "hw-free-never-success-on-stop-error", "remove-active-stream-stops-before-data-free",
    "idle-reopen-rechecks-hardware", "prate-matches-real-core-for-supported-rates",
    "vendor-delay-consumes-feedback-only-on-success",
)
NAMES += tuple(f"probe-allocation-{n}" for n in range(4))
NAMES += tuple(f"address-get-failure-{n}" for n in range(2))
NAMES += tuple(f"logical-address-failure-{n}" for n in range(2))
NAMES += tuple(f"vendor-read-failure-{n}" for n in range(2))
NAMES += tuple(f"stream-allocation-failure-{n}" for n in range(2))
NAMES += tuple(f"prepare-connect-failure-{n}" for n in range(2))
NAMES += tuple(f"prepare-vendor-write-failure-{n}" for n in range(6))


class BtfmProductionTests(NativeTest, unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.compile(source() + FIXTURE + CASES, "liuqin-btfm-production-", extra_flags=("-pthread",))


for name in NAMES:
    setattr(BtfmProductionTests, "test_" + name.replace("-", "_"),
            lambda self, case=name: self.check(case))


class BtfmSourceBoundaryTests(unittest.TestCase):
    def test_four_dai_names_rates_unchanged(self):
        before = KERNEL / "dist/host-v44-btfm-review-20261124-01/before/drivers/bluetooth/btfm_slim_codec.c"
        def table(text):
            start = text.index("static struct snd_soc_dai_driver btfmslim_dai[]")
            return text[start:text.index("\n};", start) + 3]
        self.assertEqual(table(before.read_text()), table((BT / "btfm_slim_codec.c").read_text()))

    def test_no_fabricated_addresses_or_uart_power_ready(self):
        text = (BT / "btfm_slim.c").read_text()
        self.assertNotRegex(text, r"is_laddr_valid\s*=\s*true")
        self.assertNotIn("->platform_data", text)
        self.assertIn("ret = btpower_register_slimdev(&slim->dev)", text)
        cleanup = production_function(text, "static void btfm_slim_cleanup(")
        self.assertIn("btpower_unregister_slimdev(btfmslim->dev)", cleanup)
        self.assertLess(cleanup.index("btpower_unregister_slimdev"), cleanup.index("mutex_lock(&btfmslim->io_lock)"))
        probe = production_function(text, "static int btfm_slim_probe(")
        for forbidden in ("slim_get_logical_addr(", "btfm_slim_hw_init(", "vendor_init(",
                          "bluetooth_power(", "hci_register", "serdev_", "request_firmware", "msleep("):
            self.assertNotIn(forbidden, probe)
        self.assertNotIn("while (", production_function(text, "int btfm_slim_read("))
        self.assertNotIn("while (", production_function(text, "int btfm_slim_write("))

    def test_checked_stream_boundary_not_unchecked_prepare_disable(self):
        text = (BT / "btfm_slim.c").read_text()
        self.assertNotRegex(text, r"\bslim_stream_prepare\s*\(")
        self.assertNotRegex(text, r"\bslim_stream_disable\s*\(")
        self.assertIn("slim_stream_unprepare_disconnect_port(rt, false, true)", text)
        self.assertIn("slim_stream_free(data->sruntime)", text)
        self.assertIn("slim_do_transfer(btfmslim->slim_pgd->ctrl, &txn)", text)

    def test_status_never_reregisters_codec(self):
        text = (BT / "btfm_slim.c").read_text()
        status = production_function(text, "static int btfm_slim_status(")
        self.assertNotIn("register_codec", status)
        self.assertNotIn("mutex_lock", status)
        self.assertIn("atomic_inc", status)
        self.assertIn("schedule_work", status)
        self.assertRegex(text, r"btfm_slim_id\[\][\s\S]*?\{ \},\s*\};")

    def test_address_policy_is_separate_from_real_address_state(self):
        core = (SLIM / "core.c").read_text()
        probe = production_function(core, "static int slim_device_probe(")
        self.assertIn("ret = slim_get_logical_addr(sbdev)", probe)
        self.assertIn("ret = -EPROBE_DEFER", probe)
        self.assertIn("if (slim_address_is_on_demand(sbdev))", probe)
        policy = production_function(core, "int devm_slim_set_address_on_demand(")
        for forbidden in ("is_laddr_valid =", "->laddr =", "->status =", "slim_get_logical_addr("):
            self.assertNotIn(forbidden, policy)
        self.assertIn("devm_add_action_or_reset", (BT / "btfm_slim.c").read_text())

    def test_public_slimbus_types_preserved_exactly(self):
        before = KERNEL / "dist/host-v44-btfm-review-20261124-01/slimbus-before-bind-on-demand/include/linux/slimbus.h"
        old, now = before.read_text(), (KERNEL / "include/linux/slimbus.h").read_text()
        for kind in ("slim_eaddr", "slim_device", "slim_driver", "slim_val_inf", "slim_stream_config"):
            self.assertEqual(production_function(old, "struct " + kind + " {"),
                             production_function(now, "struct " + kind + " {"))

    def test_unregister_guard_after_asoc_managed_storage(self):
        probe = production_function((BT / "btfm_slim.c").read_text(), "static int btfm_slim_probe(")
        self.assertLess(probe.index("btfm_slim_register_codec"), probe.index("devm_remove_action"))
        self.assertLess(probe.index("devm_remove_action"), probe.rindex("devm_add_action_or_reset"))


if __name__ == "__main__":
    unittest.main()
