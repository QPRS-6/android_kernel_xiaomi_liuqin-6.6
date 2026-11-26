# SPDX-License-Identifier: GPL-2.0-only
"""RAM-only support for the production CNSS antenna/QMI host fixtures."""
from pathlib import Path

from qseecom_test_support import KERNEL, production_function, without_includes

SOURCE = KERNEL / "dist/host-radio-qca6490-review-20261123-01/cnss-stock-port/source"
CNSS = SOURCE / "cnss2"
CODEC = KERNEL / "drivers/soc/qcom/qmi_encdec.c"
INTERFACE = KERNEL / "drivers/soc/qcom/qmi_interface.c"


def declaration(text, signature):
    return production_function(text, signature).rstrip() + ";\n"


BASE = r'''
#include <assert.h>
#include <errno.h>
#include <stdbool.h>
#include <stddef.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <limits.h>
#include <sys/types.h>
typedef uint8_t u8; typedef uint16_t u16; typedef uint32_t u32; typedef uint64_t u64;
#define U8_MAX UINT8_MAX
#define U16_MAX UINT16_MAX
#define GFP_KERNEL 0
#define ETOOSMALL 525
#define EPROBE_DEFER 517
#define AF_QIPCRTR 42
#define __packed __attribute__((packed))
#define EXPORT_SYMBOL(x)
#define MODULE_DESCRIPTION(x)
#define MODULE_LICENSE(x)
#define cnss_pr_err(...) ((void)0)
#define cnss_pr_dbg(...) ((void)0)
#define cnss_pr_info(...) ((void)0)
#define pr_err(...) ((void)0)
#define CNSS_ASSERT(x) ((void)(x))
#define ARRAY_SIZE(x) (sizeof(x)/sizeof((x)[0]))
#define le16_to_cpu(x) (x)
#define cpu_to_le32(x) (x)
#define ERR_PTR(e) ((void *)(intptr_t)(e))
#define PTR_ERR(p) ((long)(intptr_t)(p))
#define IS_ERR(p) ((uintptr_t)(p) >= (uintptr_t)-4095)
#define container_of(p,t,m) ((t *)((char *)(p)-offsetof(t,m)))
struct completion {int done;};
struct mutex {int held;};
struct idr {void *values[64];};
static int alloc_calls, fail_alloc_at, live_allocations;
static void *kzalloc(size_t n, int flags) {
    assert(flags == GFP_KERNEL); alloc_calls++;
    if (alloc_calls == fail_alloc_at) return NULL;
    void *p = calloc(1, n ? n : 1); assert(p); live_allocations++; return p;
}
static void kfree(void *p) {if (p) {assert(live_allocations > 0); live_allocations--; free(p);}}
static void init_completion(struct completion *c) {c->done=0;}
static void complete(struct completion *c) {c->done++;}
static void mutex_lock(struct mutex *m) {assert(!m->held); m->held=1;}
static void mutex_unlock(struct mutex *m) {assert(m->held); m->held=0;}
static bool test_bit(unsigned b, unsigned long *s) {return (*s & (1UL<<b)) != 0;}
static void set_bit(unsigned b, unsigned long *s) {*s |= 1UL<<b;}
static void clear_bit(unsigned b, unsigned long *s) {*s &= ~(1UL<<b);}
static int txn_init_calls, txn_cancel_calls, txn_wait_calls, active_transactions;
static int fail_init_at, init_error=-ENOMEM;
static int idr_alloc_cyclic(struct idr *i, void *p, int start, int end, int flags) {
    assert(start==0 && end==U16_MAX && flags==GFP_KERNEL);
    txn_init_calls++;
    if(txn_init_calls==fail_init_at) return init_error;
    for(int n=0;n<64;n++) if(!i->values[n]) {i->values[n]=p;active_transactions++;return n;}
    return -ENOSPC;
}
static void *idr_find(struct idr *i, int n) {return n>=0 && n<64 ? i->values[n] : NULL;}
static void idr_remove(struct idr *i, int n) {
    assert(n>=0 && n<64 && i->values[n]); i->values[n]=NULL; active_transactions--;
}
struct list_head {int unused;};
struct work_struct {int unused;};
struct workqueue_struct;
struct socket;
struct sockaddr_qrtr {u16 sq_family; u32 sq_node,sq_port;};
struct sockaddr {u16 sa_family;char sa_data[14];};
'''

API = r'''
#define QCA6490_DEVICE_ID 0x1103
#define QMI_WLFW_TIMEOUT_JF 100
#define COEX_TIMEOUT 100
#define POWER_RESET_MIN_DELAY_MS 100
enum {CNSS_VREG_PRIM, CNSS_TIMEOUT_DAEMON_CONNECTION};
struct device_node {
    const char *status;
    bool notify_modem, esoc;
    int index, refs;
};
struct device {struct device_node *of_node;};
struct platform_device {struct device dev;};
struct timer_list {int unused;};
struct delayed_work {int unused;};
struct fw_mem {void *va; u32 size;};
struct cnss_plat_data {
    struct platform_device *plat_dev;
    unsigned long driver_state, device_id;
    bool use_nv_mac, cbc_file_download;
    struct cnss_control_params ctrl_params;
    struct qmi_handle qmi_wlfw, coex_qmi;
    u64 antenna, grant;
    struct cnss_cal_antenna cal_antenna;
    struct timer_list fw_boot_timer;
    u64 cal_time;
    struct fw_mem *cal_mem;
    u32 cal_file_size;
    u8 cal_done;
    u8 powered_on;
    int power_error;
    struct completion cal_complete, daemon_connected;
    struct delayed_work wlan_reg_driver_work;
};
static uint32_t project;
static struct device_node modem_nodes[3];
static int modem_count, dt_gets, dt_puts;
static bool of_property_read_bool(struct device_node *n, const char *p) {
    assert(n && !strcmp(p,"qcom,notify-modem-status")); return n->notify_modem;
}
static void *of_find_property(struct device_node *n, const char *p, void *len) {
    assert(n && !strcmp(p,"esoc-names") && !len); return n->esoc ? n : NULL;
}
static int of_property_read_string(struct device_node *n, const char *p, const char **v) {
    assert(n && !strcmp(p,"status")); if(!n->status) return -EINVAL; *v=n->status;return 0;
}
static void of_node_put(struct device_node *n) {
    if(n) {assert(n->refs==1);n->refs--;dt_puts++;}
}
static struct device_node *of_find_compatible_node(struct device_node *from,
                                                  const char *type,const char *compat) {
    assert(!type && !strcmp(compat,"qcom,cape-modem-pas"));
    int next=from ? from->index+1 : 0; of_node_put(from);
    if(next>=modem_count) return NULL;
    assert(!modem_nodes[next].refs);modem_nodes[next].refs++;dt_gets++;return &modem_nodes[next];
}
#define for_each_compatible_node(n,t,c) \
    for(n=of_find_compatible_node(NULL,t,c);n;n=of_find_compatible_node(n,t,c))
static struct cnss_plat_data *current_plat;
enum fixture_stage {ST_SWITCH,ST_ACQUIRE,ST_GRANT,ST_RELEASE,ST_COUNT};
enum fixture_fault {F_NONE,F_SEND,F_WAIT,F_REMOTE,F_MALFORMED,F_DROP};
struct reply_fixture {int fault, error;bool mask_valid;u64 mask;int malformed;};
static struct reply_fixture fixtures[ST_COUNT];
static int sent[ST_COUNT], wire_grants, zero_grants;
static int wrong_peer, connect_error;
static int kernel_connect(struct socket *s,struct sockaddr *a,int n,int flags) {
    (void)s;assert(a && n==(int)sizeof(struct sockaddr_qrtr) && !flags);return connect_error;
}
#define CNSS_QMI_ASSERT() ((void)0)
static int call_order[128], call_count;
static unsigned long wait_for_completion_timeout(struct completion *,unsigned long);
static int stage_for(struct qmi_handle *h,unsigned msg) {
    if(h==&current_plat->qmi_wlfw) {
        if(msg==QMI_WLFW_ANTENNA_SWITCH_REQ_V01) return ST_SWITCH;
        assert(msg==QMI_WLFW_ANTENNA_GRANT_REQ_V01); return ST_GRANT;
    }
    assert(h==&current_plat->coex_qmi && msg==QMI_COEX_SWITCH_ANTENNA_TO_WLAN_REQ_V01);
    return current_plat->cal_antenna.coex_release_required ? ST_RELEASE : ST_ACQUIRE;
}
static struct qmi_elem_info dispatch_common_ei[] = {
    {.data_type=QMI_STRUCT,.elem_len=1,.elem_size=sizeof(struct qmi_response_type_v01),
     .array_type=NO_ARRAY,.tlv_type=0x02,.offset=0,.ei_array=qmi_response_type_v01_ei},
    {.data_type=QMI_EOTI},
};
static int dispatch_callbacks;
static void dispatch_callback(struct qmi_handle *h,struct sockaddr_qrtr *sq,
                              struct qmi_txn *t,const void *decoded) {
    assert(h==&current_plat->qmi_wlfw && sq && t && decoded);
    const struct qmi_response_type_v01 *r=decoded;assert(!r->result && !r->error);
    dispatch_callbacks++;
}
static const struct qmi_msg_handler dispatch_handlers[] = {
    {.type=QMI_INDICATION,.msg_id=0x38,.ei=dispatch_common_ei,
     .decoded_size=sizeof(struct qmi_response_type_v01),.fn=dispatch_callback},
    {.type=QMI_RESPONSE,.msg_id=0x34,.ei=dispatch_common_ei,
     .decoded_size=sizeof(struct qmi_response_type_v01),.fn=dispatch_callback},
    {0},
};
'''

TRANSPORT = r'''
static void put16(u8 *p,u16 v) {p[0]=(u8)v;p[1]=(u8)(v>>8);}
static void set_length(void *p,size_t n) {((struct qmi_header *)p)->msg_len=(u16)(n-sizeof(struct qmi_header));}
static void corrupt_reply(u8 *wire,size_t *n,int kind) {
    switch(kind) {
    case 0: /* no mandatory response TLV */
        memmove(wire+7,wire+14,*n-14);*n-=7;set_length(wire,*n);break;
    case 1: wire[8]=3;break;
    case 2: wire[15]=7;break;
    case 3: memmove(wire+14+7,wire+14,*n-14);memcpy(wire+14,wire+7,7);*n+=7;set_length(wire,*n);break;
    case 4: wire[4]^=1;break; /* response belongs to a different message */
    case 5: ((struct qmi_header *)wire)->msg_len++;break;
    case 6: wire[(*n)++]=0x11;wire[(*n)++]=0xff;wire[(*n)++]=0xff;set_length(wire,*n);break;
    case 7: put16(wire+10,2);break;
    case 8: put16(wire+10,0);put16(wire+12,94);break;
    case 9: put16(wire+10,1);put16(wire+12,0);break;
    case 10: wire[(*n)++]=0x11;wire[(*n)++]=0;set_length(wire,*n);break;
    case 11: wire[7]=0x01;break;
    case 12: wire[2]=0x01;break; /* unknown transaction, wait must expire */
    default: assert(0);
    }
}
ssize_t qmi_send_request(struct qmi_handle *h,struct sockaddr_qrtr *sq,
                                struct qmi_txn *t,int msg,size_t max,
                                const struct qmi_elem_info *ei,const void *request) {
    assert(!sq && t->qmi==h);int stage=stage_for(h,(unsigned)msg);
    sent[stage]++;call_order[call_count++]=stage;
    struct reply_fixture *f=&fixtures[stage];
    if(f->fault==F_SEND) return f->error;
    size_t request_len=max;
    void *wire=qmi_encode_message(QMI_REQUEST,(unsigned)msg,&request_len,t->id,ei,request);
    if(IS_ERR(wire)) return PTR_ERR(wire);
    const struct qmi_header *hdr=wire;
    assert(hdr->type==QMI_REQUEST && hdr->msg_id==msg && hdr->txn_id==t->id);
    if(stage==ST_SWITCH) {assert(max==0 && request_len==7 && !hdr->msg_len);}
    if(stage==ST_GRANT) {
        const u8 *tlv=(const u8 *)wire+7;u64 grant=0;
        assert(request_len==18 && hdr->msg_len==11 && tlv[0]==0x10 && tlv[1]==8 && !tlv[2]);
        memcpy(&grant,tlv+3,8);wire_grants++;if(!grant)zero_grants++;
        assert(grant && (grant & current_plat->antenna)==current_plat->antenna);
    }
    if(stage==ST_ACQUIRE || stage==ST_RELEASE) {
        assert(request_len==18 && hdr->msg_len==11 && ((u8 *)wire)[7]==0x01);
    }
    kfree(wire);
    if(f->fault==F_WAIT || f->fault==F_DROP) return 0;
    struct qmi_response_type_v01 common={0};
    if(f->fault==F_REMOTE) {common.result=QMI_RESULT_FAILURE_V01;common.error=(u16)f->error;}
    size_t response_len;const struct qmi_elem_info *response_ei;void *encoded;
    if(stage==ST_SWITCH) {
        struct wlfw_antenna_switch_resp_msg_v01 r={.resp=common,.antenna_valid=f->mask_valid,.antenna=f->mask};
        response_len=WLFW_ANTENNA_SWITCH_RESP_MSG_V01_MAX_MSG_LEN;
        response_ei=wlfw_antenna_switch_resp_msg_v01_ei;
        encoded=qmi_encode_message(QMI_RESPONSE,msg,&response_len,t->id,response_ei,&r);
    } else if(stage==ST_ACQUIRE) {
        struct coex_antenna_switch_to_wlan_resp_msg_v01 r={.resp=common,.grant_valid=f->mask_valid,.grant=f->mask};
        response_len=COEX_ANTENNA_SWITCH_TO_WLAN_RESP_MSG_V01_MAX_MSG_LEN;
        response_ei=coex_antenna_switch_to_wlan_resp_msg_v01_ei;
        encoded=qmi_encode_message(QMI_RESPONSE,msg,&response_len,t->id,response_ei,&r);
    } else {
        struct wlfw_antenna_grant_resp_msg_v01 r={.resp=common};
        response_len=WLFW_ANTENNA_GRANT_RESP_MSG_V01_MAX_MSG_LEN;
        response_ei=stage==ST_GRANT ? wlfw_antenna_grant_resp_msg_v01_ei : coex_antenna_switch_to_mdm_resp_msg_v01_ei;
        encoded=qmi_encode_message(QMI_RESPONSE,msg,&response_len,t->id,response_ei,&r);
    }
    assert(!IS_ERR(encoded));u8 buffer[128]={0};memcpy(buffer,encoded,response_len);kfree(encoded);
    if(f->fault==F_MALFORMED) corrupt_reply(buffer,&response_len,f->malformed);
    struct sockaddr_qrtr peer=stage==ST_SWITCH || stage==ST_GRANT ?
        current_plat->cal_antenna.wlfw_peer : current_plat->cal_antenna.coex_peer;
    if(wrong_peer==1)peer.sq_node++;else if(wrong_peer==2)peer.sq_port++;
    cnss_qmi_msg_handler(h,&peer,buffer,response_len);
    return 0;
}
static unsigned long wait_for_completion_timeout(struct completion *c,unsigned long timeout) {
    assert(timeout==QMI_WLFW_TIMEOUT_JF || timeout==10);
    if(c==&current_plat->daemon_connected) return c->done;
    struct qmi_txn *t=container_of(c,struct qmi_txn,completion);txn_wait_calls++;
    int i=t->ei==wlfw_antenna_switch_resp_msg_v01_ei ? ST_SWITCH :
          t->ei==wlfw_antenna_grant_resp_msg_v01_ei ? ST_GRANT :
          t->ei==coex_antenna_switch_to_wlan_resp_msg_v01_ei ? ST_ACQUIRE : ST_RELEASE;
    if(fixtures[i].fault==F_WAIT) {
        t->result=fixtures[i].error;
        if(t->result==-ENETRESET) {
            /* qmi_handle_release() owns this removal before waking waiters. */
            struct qmi_handle *h=t->qmi;mutex_lock(&h->txn_lock);
            idr_remove(&h->txns,t->id);mutex_unlock(&h->txn_lock);
        }
        return 1;
    }
    return c->done ? 1 : 0;
}
'''

CALIBRATION = r'''
static unsigned long jiffies=123;
static int shutdowns, probes, unvotes, cal_reports, cal_modes, off_modes, cal_downloads;
static int cal_error_stage, daemon_error, schedule_calls, uploads, shutdown_error, off_error, shutdown_stays_on;
static void del_timer(struct timer_list *t) {(void)t;}
static int cnss_wlfw_send_pcie_gen_speed_sync(struct cnss_plat_data *p) {(void)p;return 0;}
static int cnss_setup_dms_mac(struct cnss_plat_data *p) {(void)p;return daemon_error;}
static int cnss_bus_call_driver_probe(struct cnss_plat_data *p) {(void)p;probes++;return 0;}
static int cnss_bus_dev_shutdown(struct cnss_plat_data *p) {
    shutdowns++;call_order[call_count++]=10;
    if(!shutdown_error && !p->power_error && !shutdown_stays_on)p->powered_on=false;
    return shutdown_error;
}
static int cnss_vreg_unvote_type(struct cnss_plat_data *p,int v) {(void)p;(void)v;unvotes++;return 0;}
static int cnss_wlfw_cal_report_req_send_sync(struct cnss_plat_data *p,u32 n) {
    (void)p;(void)n;cal_reports++;return cal_error_stage==3 ? -EIO : 0;
}
static int cnss_wlfw_wlan_mode_send_sync(struct cnss_plat_data *p,enum cnss_driver_mode mode) {
    (void)p;
    if(mode==CNSS_OFF) {off_modes++;return off_error;}
    assert(mode==CNSS_CALIBRATION || mode==CNSS_WALTEST);cal_modes++;
    return cal_error_stage==5 ? -EIO : 0;
}
static unsigned cnss_get_timeout(struct cnss_plat_data *p,int n) {(void)p;(void)n;return 10;}
static int cnss_plat_ipc_qmi_file_download(int id,const char *n,char *p,u32 *size) {
    assert(id==1 && n && p && size);cal_downloads++;return cal_error_stage==2 ? -EIO : 0;
}
static int cnss_plat_ipc_qmi_file_upload(int id,const char *n,void *p,u32 size) {
    assert(id==1 && n && p && size);uploads++;return 0;
}
static void cnss_bus_free_qdss_mem(struct cnss_plat_data *p) {(void)p;}
static void msleep(unsigned n) {assert(n==POWER_RESET_MIN_DELAY_MS);}
static int cancel_delayed_work_sync(struct delayed_work *w) {(void)w;return 1;}
static int schedule_delayed_work(struct delayed_work *w,unsigned long n) {(void)w;assert(!n);schedule_calls++;return 1;}
#define CNSS_CAL_DB_FILE_NAME "wlfw_cal_db.bin"
#define msecs_to_jiffies(n) (n)
'''


def production_unit():
    qmi_header = (KERNEL / "include/linux/soc/qcom/qmi.h").read_text()
    main_header = (CNSS / "main.h").read_text()
    private_qmi = (CNSS / "qmi.h").read_text()
    wire = without_includes((SOURCE / "cnss_utils/wlan_firmware_service_v01.h").read_text())
    coex_wire = without_includes((CNSS / "coexistence_service_v01.h").read_text())
    hwid = without_includes((KERNEL / "drivers/misc/hwid/hwid.h").read_text())
    public_cnss = (SOURCE / "include/net/cnss2.h").read_text()
    unit = BASE + without_includes(qmi_header) + wire + coex_wire + hwid
    for signature in ("enum cnss_antenna_qmi_source {", "struct cnss_antenna_qmi_result {"):
        unit += declaration(private_qmi, signature)
    unit += declaration(private_qmi, "struct cnss_qmi_event_server_arrive_data {")
    for signature in ("enum cnss_driver_state {", "enum cnss_debug_quirks {",
                      "enum cnss_cal_status {", "struct cnss_cal_info {",
                      "struct cnss_control_params {", "enum cnss_cal_antenna_applicability {",
                      "struct cnss_cal_antenna {"):
        unit += declaration(main_header, signature)
    unit += declaration(public_cnss, "enum cnss_driver_mode {")
    unit += API
    unit += production_function((KERNEL / "drivers/misc/hwid/hwid.c").read_text(),
                                "uint32_t get_hw_version_platform(")
    unit += without_includes(CODEC.read_text())
    service_text = (SOURCE / "cnss_utils/wlan_firmware_service_v01.c").read_text()
    for name in ("wlfw_antenna_switch_req_msg_v01_ei", "wlfw_antenna_switch_resp_msg_v01_ei",
                 "wlfw_antenna_grant_req_msg_v01_ei", "wlfw_antenna_grant_resp_msg_v01_ei",
                 "wlfw_cal_report_resp_msg_v01_ei", "wlfw_wlan_mode_resp_msg_v01_ei",
                 "wlfw_wlan_cfg_resp_msg_v01_ei"):
        unit += declaration(service_text, "struct qmi_elem_info " + name + "[] = {")
    unit += without_includes((CNSS / "coexistence_service_v01.c").read_text())
    unit += without_includes((CNSS / "antenna.h").read_text())
    qmi = (CNSS / "qmi.c").read_text()
    for signature in ("static void cnss_qmi_invoke_handler(", "static void cnss_qmi_msg_handler("):
        unit += production_function(qmi, signature)
    unit += TRANSPORT
    interface = INTERFACE.read_text()
    for signature in ("int qmi_txn_init(", "int qmi_txn_wait(", "void qmi_txn_cancel("):
        body = production_function(interface, signature)
        if signature.startswith("void qmi_txn_cancel"):
            body = body.replace("{", "{\n\ttxn_cancel_calls++;", 1)
        unit += body
    for signature in ("int cnss_wlfw_antenna_switch_send_sync_result(",
                      "int cnss_wlfw_antenna_switch_send_sync(",
                      "int cnss_wlfw_antenna_grant_send_sync(",
                      "int coex_antenna_switch_to_wlan_send_sync_msg(",
                      "int coex_antenna_switch_to_mdm_send_sync_msg(",
                      "static int cnss_wlfw_connect_to_server(",
                      "static int coex_new_server(",
                      "static void coex_del_server("):
        unit += production_function(qmi, signature)
    main = (CNSS / "main.c").read_text()
    for signature in ("static bool cnss_cal_antenna_optional(", "static int cnss_release_antenna_sharing(",
                      "static int cnss_request_antenna_sharing("):
        unit += production_function(main, signature)
    unit += declaration(main, "enum cnss_cal_db_op {")
    platform_wire = (SOURCE / "cnss_utils/cnss_plat_ipc_service_v01.h").read_text()
    unit += declaration(platform_wire, "enum cnss_plat_ipc_qmi_client_id_v01 {")
    unit += CALIBRATION
    unit += production_function(main, "static int cnss_cal_antenna_shutdown(")
    for signature in ("static int cnss_cal_db_mem_update(", "static int cnss_cal_mem_upload_to_file(",
                      "static int cnss_cal_file_download_to_mem(", "static int cnss_fw_ready_hdlr(",
                      "static int cnss_cold_boot_cal_done_hdlr("):
        unit += production_function(main, signature)
    return unit
