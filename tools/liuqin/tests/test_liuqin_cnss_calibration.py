#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-only
"""Real QMI codec/transactions/calibration handlers with RAM transport only.

No radio, filesystem, ready-bit injection or kernel driver execution. This
closes the old fixture gap: a successful QMI decode returns seven, not zero.
"""
import hashlib
import unittest

from qseecom_test_support import NativeTest, production_function
import cnss_antenna_test_support as support

PROVENANCE = {}

TRANSPORT = r'''
static unsigned request_calls, mode_calls, report_calls;
static u32 reported_size;
static int fault, remote_error, malformed_kind;
static unsigned last_request;
ssize_t qmi_send_request(struct qmi_handle *h, struct sockaddr_qrtr *sq,
                        struct qmi_txn *t, int msg, size_t max,
                        const struct qmi_elem_info *ei, const void *req) {
    assert(!sq && h==&current_plat->qmi_wlfw && t->qmi==h);
    request_calls++;last_request=msg;
    if(fault==1)return -EPIPE;
    size_t len=max;
    void *encoded=qmi_encode_message(QMI_REQUEST,msg,&len,t->id,ei,req);
    assert(!IS_ERR(encoded));
    if(msg==QMI_WLFW_CAL_REPORT_REQ_V01) {
        report_calls++;
        const struct wlfw_cal_report_req_msg_v01 *r=req;
        assert(r->cal_file_download_size_valid && !r->meta_data_len);
        reported_size=r->cal_file_download_size;
        const u8 *p=encoded;bool found=false;
        for(size_t off=7;off<len;) {
            u16 n=(u16)p[off+1]|((u16)p[off+2]<<8);
            if(p[off]==0x12){u64 size;assert(n==8);memcpy(&size,p+off+3,8);assert(size==reported_size);found=true;}
            off+=3+n;
        }
        assert(found);
    } else {
        assert(msg==QMI_WLFW_WLAN_MODE_REQ_V01);mode_calls++;
    }
    kfree(encoded);
    if(fault==2 || fault==3)return 0;
    struct qmi_response_type_v01 common={0};
    if(fault==4){common.result=1;common.error=remote_error;}
    struct wlfw_cal_report_resp_msg_v01 response={.resp=common};
    const struct qmi_elem_info *response_ei = msg==QMI_WLFW_CAL_REPORT_REQ_V01 ?
        wlfw_cal_report_resp_msg_v01_ei : wlfw_wlan_mode_resp_msg_v01_ei;
    len=7;encoded=qmi_encode_message(QMI_RESPONSE,msg,&len,t->id,response_ei,&response);
    assert(!IS_ERR(encoded));u8 wire[64]={0};memcpy(wire,encoded,len);kfree(encoded);
    struct sockaddr_qrtr peer=current_plat->cal_antenna.wlfw_peer;
    if(fault==5) {
        if(malformed_kind==0){len=7;((struct qmi_header*)wire)->msg_len=0;}
        else if(malformed_kind==1){wire[8]=3;}
        else if(malformed_kind==2){memcpy(wire+len,wire+7,7);len+=7;((struct qmi_header*)wire)->msg_len+=7;}
        else if(malformed_kind==3){((struct qmi_header*)wire)->msg_len++;}
        else if(malformed_kind==4){wire[len++]=0x11;wire[len++]=0xff;wire[len++]=0xff;((struct qmi_header*)wire)->msg_len=len-7;}
        else if(malformed_kind==5){wire[10]=0;wire[12]=94;}
        else if(malformed_kind==6){wire[10]=2;}
        else if(malformed_kind==7){peer.sq_port++;}
        else abort();
    }
    cnss_qmi_msg_handler(h,&peer,wire,len);
    return 0;
}
static unsigned long wait_for_completion_timeout(struct completion *c,unsigned long timeout) {
    assert(timeout==QMI_WLFW_TIMEOUT_JF || timeout==10);
    if(c==&current_plat->daemon_connected)return c->done;
    struct qmi_txn *t=container_of(c,struct qmi_txn,completion);txn_wait_calls++;
    if(fault==3){t->result=-EIO;return 1;}
    return c->done ? 1 : 0;
}
'''

CASES = r'''
int main(int argc,char **argv) {
    assert(argc==2);struct cnss_plat_data p={0};current_plat=&p;
    p.cal_antenna.wlfw_peer=(struct sockaddr_qrtr){.sq_family=AF_QIPCRTR,.sq_node=7,.sq_port=1};
    p.cal_antenna.wlfw_peer_valid=true;
    struct fw_mem memory={.size=0x3a0000,.va=(void*)1};p.cal_mem=&memory;
    unsigned a,b;
    if(!strcmp(argv[1],"decode-count")) {
        assert(!cnss_wlfw_cal_report_req_send_sync(&p,0));
        assert(request_calls==1 && report_calls==1 && reported_size==0 && txn_wait_calls==1);
        assert(!active_transactions && !p.cal_done && !p.cal_complete.done);
    } else if(sscanf(argv[1],"errors-%u",&a)==1) {
        assert(a<4);fault=a+1;remote_error=94;
        int expected=a==0?-EPIPE:a==1?-ETIMEDOUT:a==2?-EIO:-EREMOTEIO;
        assert(cnss_wlfw_cal_report_req_send_sync(&p,128)==expected);
        assert(txn_cancel_calls==(a==0) && !active_transactions);
    } else if(sscanf(argv[1],"malformed-%u",&a)==1) {
        fault=5;malformed_kind=a;
        assert(cnss_wlfw_cal_report_req_send_sync(&p,0)==(a==7?-ETIMEDOUT:-EPROTO));
        assert(!active_transactions && !p.cal_done);
    } else if(sscanf(argv[1],"off-error-%u",&a)==1) {
        assert(a<4);fault=a+1;remote_error=94;
        int expected=a==0?-EPIPE:a==1?-ETIMEDOUT:a==2?-EIO:-1;
        assert(cnss_wlfw_wlan_mode_send_sync(&p,CNSS_OFF)==expected);
    } else if(!strcmp(argv[1],"no-caldb")) {
        u32 size=0xdead;assert(!cnss_cal_file_download_to_mem(&p,&size));
        assert(size==0 && !cal_downloads && !p.cal_done);
        assert(!cnss_wlfw_cal_report_req_send_sync(&p,size));assert(reported_size==0);
        assert(!cnss_wlfw_wlan_mode_send_sync(&p,CNSS_CALIBRATION));assert(mode_calls==1 && !p.cal_done);
    } else if(!strcmp(argv[1],"actual-caldb")) {
        p.cbc_file_download=true;p.daemon_connected.done=1;u32 size=0;
        assert(!cnss_cal_file_download_to_mem(&p,&size));assert(size==memory.size && cal_downloads==1);
        assert(!cnss_wlfw_cal_report_req_send_sync(&p,size));assert(reported_size==memory.size);
    } else if(!strcmp(argv[1],"size-null")) {
        u32 size=9;
        assert(cnss_cal_file_download_to_mem(NULL,&size)==-EINVAL);
        assert(cnss_cal_file_download_to_mem(&p,NULL)==-EINVAL);
        p.cbc_file_download=true;p.cal_mem=NULL;
        assert(cnss_cal_file_download_to_mem(&p,&size)==-ENODATA && size==0);
        assert(cnss_wlfw_cal_report_req_send_sync(NULL,0)==-ENODEV);
    } else abort();
    assert(!active_transactions && !live_allocations && !p.qmi_wlfw.txn_lock.held);
    puts("ok");return 0;
}
'''


class CnssCalibrationTests(NativeTest, unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        unit = support.production_unit()
        qmi = (support.CNSS / "qmi.c").read_text()
        service = (support.SOURCE / "cnss_utils/wlan_firmware_service_v01.c").read_text()
        for name in ("wlfw_cal_report_req_msg_v01_ei", "wlfw_wlan_mode_req_msg_v01_ei"):
            unit += support.declaration(service, "struct qmi_elem_info " + name + "[] = {")
        # Substitute only the old RAM transport / two stub dependencies. The
        # production codec, transaction, dispatch and calibration C stay intact.
        unit = unit.replace(support.TRANSPORT, TRANSPORT)
        for sig in ("static int cnss_wlfw_cal_report_req_send_sync(",
                    "static int cnss_wlfw_wlan_mode_send_sync("):
            unit = unit.replace(production_function(support.CALIBRATION, sig), "")
        declarations = ("int cnss_wlfw_cal_report_req_send_sync(struct cnss_plat_data *,u32);\n"
                        "int cnss_wlfw_wlan_mode_send_sync(struct cnss_plat_data *,enum cnss_driver_mode);\n")
        unit = unit.replace("static unsigned long jiffies=123;", declarations + "static unsigned long jiffies=123;")
        unit += production_function(qmi, "int cnss_wlfw_cal_report_req_send_sync(")
        unit += production_function(qmi, "int cnss_wlfw_wlan_mode_send_sync(")
        cls.compile(unit + CASES, "liuqin-calibration-real-codec-", extra_flags=("-fno-pie", "-no-pie"))
        files = (support.CNSS / "qmi.c", support.CNSS / "main.c", support.CODEC, support.INTERFACE)
        PROVENANCE[cls.__name__] = {"source_sha256": {str(p): hashlib.sha256(p.read_bytes()).hexdigest() for p in files},
                                  "real_codec_and_transactions": True, "hardware_executed": False,
                                  "device_operations": False, "calibration_success_not_fabricated": True}


def make_case(name):
    def test(self):
        self.check(name)
    return test


for name in ("decode-count", "no-caldb", "actual-caldb", "size-null"):
    setattr(CnssCalibrationTests, "test_" + name.replace("-", "_"), make_case(name))
for family, count in (("errors", 4), ("malformed", 8), ("off-error", 4)):
    for i in range(count):
        setattr(CnssCalibrationTests, "test_" + family.replace("-", "_") + "_" + str(i), make_case(f"{family}-{i}"))

if __name__ == "__main__":
    unittest.main()
