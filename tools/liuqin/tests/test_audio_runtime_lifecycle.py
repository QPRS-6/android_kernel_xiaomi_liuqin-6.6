#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-only
"""Host production-C lifecycle tests; no tty, DSP firmware, HAL or real DMA."""
import re
import unittest

from qseecom_test_support import NativeTest, production_function, without_includes
from test_audio_api_semantics import AUDIO, KERNEL, declaration, macro, run_c


LOADER_SHIM = r"""
#include <assert.h>
#include <errno.h>
#include <stdbool.h>
#include <stdint.h>
#include <stddef.h>
#include <stdio.h>
#include <string.h>
typedef uint32_t u32;
#define dev_err(...) ((void)0)
#define dev_dbg(...) ((void)0)
#define dev_info(...) ((void)0)
#define pr_debug(...) ((void)0)
#define pr_err(...) ((void)0)
#define __init
#define __exit
#define container_of(p,t,m) ((t *)((char *)(p)-offsetof(t,m)))
struct device_node {int unused;};
struct device {struct device_node *of_node;};
struct platform_device {struct device dev;void *data;};
struct work_struct {bool pending;};
struct mutex {bool held;};
struct rproc {const char *name;int boots,shutdowns,refs,puts;};
struct kobject {int refs;};struct attribute_group {int unused;};struct kobj_attribute {int unused;};
static struct platform_device *adsp_private;
static struct mutex adsp_loader_mutex;
static int boot_error,fw_error,property_error;
static bool apm_ready;
static int work_cancels,kobject_puts,group_removes;
static char events[64];static int events_size;
static void event(char c){events[events_size++]=c;}
static void *platform_get_drvdata(struct platform_device *p){return p->data;}
static void platform_set_drvdata(struct platform_device *p,void *d){p->data=d;}
static void mutex_lock(struct mutex *m){assert(!m->held);m->held=true;}
static void mutex_unlock(struct mutex *m){assert(m->held);m->held=false;}
static void mutex_destroy(struct mutex *m){assert(!m->held);event('m');}
static void schedule_work(struct work_struct *w){w->pending=true;}
static void cancel_work_sync(struct work_struct *w){work_cancels++;w->pending=false;event('c');}
static int of_property_read_u32(struct device_node *n,const char *name,u32 *v)
{assert(n&&strcmp(name,"qcom,adsp-state")==0);*v=0;return property_error;}
static bool spf_core_is_apm_ready(void){return apm_ready;}
static int rproc_set_firmware(struct rproc *r,const char *fw){assert(r&&fw);return fw_error;}
static int rproc_boot(struct rproc *r){assert(r);if(boot_error)return boot_error;r->boots++;event('b');return 0;}
static void rproc_shutdown(struct rproc *r){assert(r&&r->boots>r->shutdowns);r->shutdowns++;event('s');}
static void rproc_put(struct rproc *r){assert(r&&r->refs>0);r->refs--;r->puts++;event('p');}
static void kobject_put(struct kobject *k){assert(k->refs==1);k->refs--;kobject_puts++;event('k');}
static void sysfs_remove_group(struct kobject *k,struct attribute_group *g)
{assert(k&&g&&!adsp_private);group_removes++;event('g');}
static int kstrtoint(const char *b,int base,int *v)
{char *e;long x=strtol(b,&e,base);if(e==b||(*e&&*e!='\n'))return -EINVAL;*v=x;return 0;}
enum {SPF_SUBSYS_DOWN,SPF_SUBSYS_UP,SPF_SUBSYS_LOADED,SPF_SUBSYS_UNKNOWN};
#define BOOT_CMD 1
#define IMAGE_UNLOAD_CMD 0
#define SSR_RESET_CMD 1
"""


LOADER_CASES = r"""
int main(int argc,char **argv)
{
    assert(argc==2);struct device_node node={0};struct rproc adsp={.name="3000000.remoteproc-adsp",.refs=1};
    struct rproc mdsp={.name="modem",.refs=1};
    struct platform_device p={.dev={.of_node=&node}};
    struct adsp_loader_private priv={.pil_h=&adsp,.pdev=&p};p.data=&priv;adsp_private=&p;
    if(!strcmp(argv[1],"owned-boot-unload")) {
        adsp_load_fw(&priv.work);assert(priv.boot_owned&&adsp.boots==1);
        adsp_load_fw(&priv.work);assert(adsp.boots==1);
        adsp_loader_unload(&p);assert(!priv.boot_owned&&adsp.shutdowns==1);
        adsp_loader_unload(&p);assert(adsp.shutdowns==1);
        assert(!strcmp(events,"bcsc"));
    } else if(!strcmp(argv[1],"boot-failure")) {
        boot_error=-EIO;adsp_load_fw(&priv.work);assert(!priv.boot_owned&&adsp.boots==0);
        adsp_loader_unload(&p);assert(adsp.shutdowns==0);
        boot_error=0;priv.adsp_fw_name="adsp_variant.mdt";fw_error=-EACCES;
        adsp_load_fw(&priv.work);assert(!priv.boot_owned&&adsp.boots==0);
    } else if(!strcmp(argv[1],"secondary-rproc-not-overwrite")) {
        priv.proc_img=&mdsp;adsp_load_fw(&priv.work);
        assert(priv.pil_h==&adsp&&priv.proc_img==&mdsp&&mdsp.boots==1&&adsp.boots==1);
        adsp_loader_unload(&p);assert(mdsp.shutdowns==1&&adsp.shutdowns==1);
    } else if(!strcmp(argv[1],"remove-drains-owned-work-and-refs")) {
        struct kobject object={.refs=1};struct attribute_group group={0};
        priv.boot_adsp_obj=&object;priv.attr_group=&group;priv.sysfs_registered=true;
        adsp_load_fw(&priv.work);priv.work.pending=true;
        assert(!adsp_loader_remove(&p)&&!adsp_private&&!p.data&&!priv.work.pending);
        assert(adsp.shutdowns==1&&adsp.puts==1&&adsp.refs==0&&group_removes==1&&kobject_puts==1);
        assert(strchr(events,'g')<strchr(events,'c')&&strchr(events,'c')<strchr(events,'s'));
    } else if(!strcmp(argv[1],"existing-APM-no-unowned-shutdown")) {
        apm_ready=true;adsp_load_fw(&priv.work);assert(!priv.boot_owned&&!adsp.boots);
        adsp_loader_unload(&p);assert(!adsp.shutdowns);
    } else assert(!"unknown case");
    puts("ok");return 0;
}
"""


class AudioLoaderLifecycleTests(NativeTest, unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        text = (AUDIO / "dsp/adsp-loader.c").read_text()
        bodies = "".join(production_function(text, s) for s in (
            "static void adsp_load_fw(", "static void adsp_loader_do(",
            "static void adsp_loader_unload(", "static int adsp_loader_remove("))
        cls.compile(LOADER_SHIM.replace("#include <stdio.h>", "#include <stdio.h>\n#include <stdlib.h>")
                    + declaration(text, "struct adsp_loader_private {") + bodies + LOADER_CASES,
                    "liuqin-audio-loader-")

    def test_one_owned_remote_boot_and_idempotent_unload(self): self.check("owned-boot-unload")
    def test_boot_firmware_errors_do_not_claim_or_shutdown(self): self.check("boot-failure")
    def test_secondary_remoteproc_does_not_replace_primary(self): self.check("secondary-rproc-not-overwrite")
    def test_remove_cancels_work_before_shutdown_and_put(self): self.check("remove-drains-owned-work-and-refs")
    def test_real_ready_external_boot_not_acquired_or_shutdown(self): self.check("existing-APM-no-unowned-shutdown")


class AudioWireAndRuntimeTests(unittest.TestCase):
    def test_SPF_basic_error_is_never_a_true_ready_result(self):
        text = (AUDIO / "dsp/spf-core.c").read_text()
        shim = r"""
#include <assert.h>
#include <stdbool.h>
#include <stdint.h>
#include <stddef.h>
#include <stdio.h>
typedef uint32_t u32;
#define dev_err(...) ((void)0)
#define dev_dbg(...) ((void)0)
#define dev_info(...) ((void)0)
#define msecs_to_jiffies(x) (x)
#define wait_event_timeout(w,condition,time) (1)
struct gpr_device {int unused;};struct spf_core_private {void *dev;};
static struct spf_core_private priv;static struct spf_core_private *spf_core_priv=&priv;
struct gpr_hdr {u32 header,src_port,dst_port,dst_domain_id,src_domain_id,opcode;};
struct gpr_pkt {struct gpr_hdr hdr;};
struct spf_core {struct gpr_device *adev;int wait;bool resp_received;int status;u32 response_opcode,expected_cmd;};
#define GPR_SET_FIELD(f,v) (v)
#define GPR_PKT_VERSION 0
#define GPR_PKT_VER 0
#define GPR_PKT_HEADER_SIZE 0
#define GPR_PKT_HEADER_WORD_SIZE_V 6
#define GPR_PKT_PACKET_SIZE 0
#define GPR_PKT_HEADER_BYTE_SIZE_V 24
#define APM_MODULE_INSTANCE_ID 1
#define GPR_SVC_ADSP_CORE 3
#define GPR_IDS_DOMAIN_ID_ADSP_V 2
#define GPR_IDS_DOMAIN_ID_APPS_V 3
#define APM_CMD_GET_SPF_STATE 0x01001021
#define APM_CMD_RSP_GET_SPF_STATE 0x02001007
#define GPR_IBASIC_RSP_RESULT 0x02001005
#define Q6_READY_TIMEOUT_MS 1000
static struct spf_core *current_core;static u32 reply_opcode;static int reply_status;
static int gpr_send_pkt(struct gpr_device *adev,struct gpr_pkt *p)
{assert(adev&&p->hdr.opcode==APM_CMD_GET_SPF_STATE&&!current_core->resp_received);
 current_core->status=reply_status;current_core->response_opcode=reply_opcode;current_core->resp_received=true;return 24;}
"""
        run_c("spf-ready", shim + production_function(text, "static bool __spf_core_is_apm_ready("), r"""
int main(void)
{
    struct gpr_device dev={0};struct spf_core core={.adev=&dev};current_core=&core;
    reply_opcode=GPR_IBASIC_RSP_RESULT;reply_status=7;
    assert(!__spf_core_is_apm_ready(&core));
    reply_opcode=APM_CMD_RSP_GET_SPF_STATE;reply_status=0;
    assert(!__spf_core_is_apm_ready(&core));
    reply_status=2;assert(!__spf_core_is_apm_ready(&core));
    reply_status=1;assert(__spf_core_is_apm_ready(&core));
    assert(!core.resp_received);return 0;
}
""")

    def test_GPR_packet_size_payload_offset_and_PRM_wire_are_unmodified(self):
        header = (AUDIO / "include/ipc/gpr-lite.h").read_text()
        raw = declaration(header, "struct gpr_hdr {")
        raw = raw.replace("__packed", "__attribute__((packed))")
        raw += declaration(header, "struct gpr_pkt {")
        self.assertIn("payload[]", raw)
        prm = without_includes((AUDIO / "include/dsp/audio_prm.h").read_text())
        shim = "#include <assert.h>\n#include <stdint.h>\n#include <stddef.h>\n#define __packed __attribute__((packed))\n"
        run_c("prm-wire", shim + raw + prm, r"""
int main(void)
{
    assert(sizeof(struct gpr_hdr)==24 && sizeof(struct gpr_pkt)==24);
    assert(offsetof(struct gpr_pkt,payload)==24);
    assert(sizeof(apm_cmd_header_t)==16 && sizeof(apm_module_param_data_t)==16);
    assert(sizeof(prm_cmd_request_hw_core_t)==36);
    assert(sizeof(prm_cmd_request_rsc_t)==52 && sizeof(prm_cmd_release_rsc_t)==40);
    assert(PRM_CMD_REQUEST_HW_RSC==0x0100100F && PRM_CMD_RELEASE_HW_RSC==0x01001010);
    return 0;
}
""")

    def test_GPR_teardown_blocks_lookup_before_synchronizing_callback(self):
        text = (AUDIO / "ipc/gpr-lite.c").read_text()
        remove = production_function(text, "static void gpr_device_remove(")
        self.assertLess(remove.index("callback_ready = false"), remove.index("synchronize_srcu"))
        self.assertLess(remove.index("synchronize_srcu"), remove.index("adrv->remove(adev)"))
        callback = production_function(text, "static int gpr_callback(")
        self.assertLess(callback.index("srcu_read_lock"), callback.index("dev_get_drvdata"))
        self.assertIn("try_module_get", callback)
        self.assertIn("get_device(&svc->dev)", callback)
        self.assertIn("module_put", callback)
        self.assertIn("hdr_size > pkt_size", callback)
        probe = production_function(text, "static int gpr_probe(")
        self.assertLess(probe.index("wakeup_source_register"), probe.index("dev_set_drvdata(dev, gpr_priv)"))
        self.assertLess(probe.index("gpr_notifier_register()"), probe.index("of_register_gpr_devices"))
        self.assertNotIn("schedule_work", probe)

    def test_PDR_release_never_waits_with_notifier_state_mutex_held(self):
        text = (AUDIO / "dsp/audio_notifier.c").read_text()
        body = production_function(text, "int audio_notifier_deregister(")
        self.assertLess(body.index("mutex_unlock(&notifier_mutex)"), body.index("audio_notifier_dereg_service"))
        self.assertNotIn("audio_notifier_dereg_service", production_function(text, "static int audio_notifier_dereg_client("))
        self.assertIn('priv->ssr_name = "lpass"', text)
        self.assertIn("audio_ssr_register(priv->ssr_name", text)

    def test_Cirrus_retry_read_errors_do_not_dereference_uninitialized_output(self):
        for codec, attempts in (("cs35l41", 5), ("cs35l43", 3)):
            text = (AUDIO / "asoc/codecs" / codec / "wm_adsp.h").read_text()
            read = macro(text, "regmap_read")
            self.assertIn("(void *)(val)", read)
            self.assertNotIn("*(val)", read)
            self.assertIn("__i < " + str(attempts), read)

    def test_Compressed_textlog_and_thermal_real_callbacks_remain(self):
        codec = (AUDIO / "asoc/codecs/cs35l43/cs35l43.c").read_text()
        self.assertIn(".compress_new = snd_soc_new_compress", codec)
        self.assertIn(".ops = &cs35l43_textlog_ops", codec)
        self.assertIn(".compress_ops = &cs35l43_compr_ops", codec)
        thermal = (AUDIO / "asoc/codecs/wsa881x-temp-sensor.c").read_text()
        init = production_function(thermal, "int wsa881x_init_thermal(")
        self.assertIn("thermal_tripless_zone_device_register", init)
        self.assertIn("ret = register_pm_notifier", init)
        self.assertIn("thermal_zone_device_unregister", init)
        self.assertIn(".get_temp = wsa881x_get_temp", thermal)


if __name__ == "__main__":
    unittest.main()
