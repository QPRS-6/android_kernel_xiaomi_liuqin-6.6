#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-only
"""Production CNSS antenna/QMI codec, ownership and M81 policy; RAM only."""
import unittest
import os
import shlex
import subprocess
import tempfile
from pathlib import Path

from cnss_antenna_test_support import CNSS, KERNEL, SOURCE, production_unit
from qseecom_test_support import NativeTest, production_function


CASES = r'''
static struct device_node wlan_node;
static struct platform_device platform;
static struct fw_mem memory;
static char calibration_memory[8];
static void reset_fixture(struct cnss_plat_data *p) {
    assert(!live_allocations && !active_transactions);
    for(int i=0;i<3;i++) assert(!modem_nodes[i].refs);
    memset(p,0,sizeof(*p));current_plat=p;
    memset(&wlan_node,0,sizeof(wlan_node));platform.dev.of_node=&wlan_node;p->plat_dev=&platform;
    p->device_id=QCA6490_DEVICE_ID;project=HARDWARE_PROJECT_M81;
    p->powered_on=true;
    p->cal_antenna.wlfw_peer=(struct sockaddr_qrtr){.sq_family=AF_QIPCRTR,.sq_node=7,.sq_port=1};
    p->cal_antenna.coex_peer=(struct sockaddr_qrtr){.sq_family=AF_QIPCRTR,.sq_node=3,.sq_port=34};
    p->cal_antenna.wlfw_peer_valid=p->cal_antenna.coex_peer_valid=true;
    set_bit(CNSS_QMI_WLFW_CONNECTED,&p->driver_state);
    set_bit(CNSS_FW_MEM_READY,&p->driver_state);set_bit(CNSS_FW_READY,&p->driver_state);
    set_bit(CNSS_IN_COLD_BOOT_CAL,&p->driver_state);set_bit(CNSS_DRIVER_REGISTER,&p->driver_state);
    memset(modem_nodes,0,sizeof(modem_nodes));modem_count=1;
    for(int i=0;i<3;i++) {modem_nodes[i].index=i;modem_nodes[i].status="disabled";}
    dt_gets=dt_puts=0;
    memory.va=calibration_memory;memory.size=sizeof(calibration_memory);p->cal_mem=&memory;
    memset(fixtures,0,sizeof(fixtures));
    for(int i=0;i<ST_COUNT;i++) {fixtures[i].mask_valid=true;fixtures[i].mask=0x0f;}
    memset(sent,0,sizeof(sent));memset(call_order,0,sizeof(call_order));call_count=0;
    alloc_calls=fail_alloc_at=0;txn_init_calls=txn_cancel_calls=txn_wait_calls=0;
    fail_init_at=0;init_error=-ENOMEM;wire_grants=zero_grants=wrong_peer=connect_error=0;
    shutdowns=probes=unvotes=cal_reports=cal_modes=off_modes=cal_downloads=0;
    cal_error_stage=daemon_error=schedule_calls=uploads=shutdown_error=off_error=shutdown_stays_on=0;
    dispatch_callbacks=0;
}
static void shared_board(struct cnss_plat_data *p) {
    modem_nodes[0].status="okay";set_bit(CNSS_COEX_CONNECTED,&p->driver_state);
}
static void seed_ownership(struct cnss_plat_data *p) {
    shared_board(p);p->antenna=0x0f;p->grant=0x0f;
    p->cal_antenna.antenna_valid=p->cal_antenna.grant_valid=true;
    p->cal_antenna.coex_release_required=p->cal_antenna.fw_granted=true;
}
static void remote_error(int stage,int error) {fixtures[stage].fault=F_REMOTE;fixtures[stage].error=error;}
static void malformed(int stage,int kind) {fixtures[stage].fault=F_MALFORMED;fixtures[stage].malformed=kind;}
static void local_error(int stage,int fault,int error) {fixtures[stage].fault=fault;fixtures[stage].error=error;}
static void balanced(void) {
    assert(!live_allocations && !active_transactions && dt_gets==dt_puts && !zero_grants);
    for(int i=0;i<3;i++) assert(!modem_nodes[i].refs);
    assert(!current_plat->qmi_wlfw.txn_lock.held && !current_plat->coex_qmi.txn_lock.held);
}
static void no_ownership(struct cnss_plat_data *p) {
    assert(!p->grant && !p->cal_antenna.grant_valid && !p->cal_antenna.fw_granted);
    assert(!p->cal_antenna.coex_release_required);
}
static int call_stage(struct cnss_plat_data *p,int stage) {
    if(stage==ST_SWITCH) {
        struct cnss_antenna_qmi_result reply;
        return cnss_wlfw_antenna_switch_send_sync_result(p,&reply);
    }
    if(stage==ST_ACQUIRE) return coex_antenna_switch_to_wlan_send_sync_msg(p);
    if(stage==ST_GRANT) return cnss_wlfw_antenna_grant_send_sync(p);
    assert(stage==ST_RELEASE);return cnss_release_antenna_sharing(p);
}
static void stage_setup(struct cnss_plat_data *p,int stage) {
    if(stage==ST_SWITCH) return;
    if(stage==ST_ACQUIRE) {shared_board(p);p->antenna=0x0f;p->cal_antenna.antenna_valid=true;return;}
    seed_ownership(p);
}
static void codec_case(int kind) {
    struct wlfw_antenna_switch_req_msg_v01 request={.placeholder=(char)0xa5};
    struct wlfw_antenna_switch_resp_msg_v01 response={.resp={1,94}};
    size_t n=0;void *wire=qmi_encode_message(QMI_REQUEST,0x47,&n,0x1234,
                                          wlfw_antenna_switch_req_msg_v01_ei,&request);
    const u8 golden_request[]={0x00,0x34,0x12,0x47,0,0,0};
    assert(!IS_ERR(wire) && n==sizeof(golden_request) && !memcmp(wire,golden_request,n));kfree(wire);
    n=18;wire=qmi_encode_message(QMI_RESPONSE,0x47,&n,0x1234,
                                wlfw_antenna_switch_resp_msg_v01_ei,&response);
    const u8 golden_response[]={2,0x34,0x12,0x47,0,7,0,2,4,0,1,0,0x5e,0};
    assert(!IS_ERR(wire) && n==sizeof(golden_response) && !memcmp(wire,golden_response,n));
    struct wlfw_antenna_switch_resp_msg_v01 decoded={0};
    assert(!cnss_antenna_validate_response(wire,n,true));
    assert(qmi_decode_message(wire,n,wlfw_antenna_switch_resp_msg_v01_ei,&decoded)==7);
    assert(decoded.resp.result==1 && decoded.resp.error==94 && !decoded.antenna_valid);kfree(wire);
    if(kind==1) {
        struct wlfw_antenna_grant_req_msg_v01 grant={.grant_valid=0,.grant=0x0f};
        n=11;wire=qmi_encode_message(QMI_REQUEST,0x48,&n,1,wlfw_antenna_grant_req_msg_v01_ei,&grant);
        assert(!IS_ERR(wire) && n==7);kfree(wire);
        grant.grant_valid=1;n=11;
        wire=qmi_encode_message(QMI_REQUEST,0x48,&n,1,wlfw_antenna_grant_req_msg_v01_ei,&grant);
        assert(!IS_ERR(wire) && n==18 && ((u8 *)wire)[7]==0x10 && ((u8 *)wire)[8]==8);
        assert(((u8 *)wire)[10]==0x0f);kfree(wire);
    }
}
static void policy_case(struct cnss_plat_data *p,int n) {
    bool expected=n==0;
    switch(n) {
    case 0:break;
    case 1:project=HARDWARE_PROJECT_UNKNOWN;break;
    case 2:project=HARDWARE_PROJECT_M80;break;
    case 3:p->device_id=0x1101;break;
    case 4:p->use_nv_mac=true;break;
    case 5:wlan_node.notify_modem=true;break;
    case 6:wlan_node.esoc=true;break;
    case 7:set_bit(CNSS_COEX_CONNECTED,&p->driver_state);break;
    case 8:set_bit(CNSS_QMI_DMS_CONNECTED,&p->driver_state);break;
    case 9:modem_count=0;break;
    case 10:modem_nodes[0].status=NULL;break;
    case 11:modem_nodes[0].status="okay";break;
    case 12:modem_nodes[0].status="reserved";break;
    case 13:modem_count=2;modem_nodes[1].status="okay";break;
    case 14:platform.dev.of_node=NULL;break;
    case 15:modem_count=2;expected=true;break;
    default:assert(0);
    }
    assert(cnss_cal_antenna_optional(p)==expected);balanced();
    remote_error(ST_SWITCH,94);
    int ret=cnss_request_antenna_sharing(p);
    assert(ret==(expected ? 0 : -EOPNOTSUPP));
    assert(p->cal_antenna.applicability==(expected ? CNSS_CAL_ANTENNA_NOT_APPLICABLE : CNSS_CAL_ANTENNA_QUERIED));
    assert(p->cal_antenna.query_reply.source==CNSS_ANTENNA_QMI_REMOTE);
    assert(sent[ST_SWITCH]==1 && !sent[ST_ACQUIRE] && !sent[ST_GRANT] && !sent[ST_RELEASE]);
}
static int run_case(struct cnss_plat_data *p,const char *which) {
    int a,b,c;
    if(sscanf(which,"codec-%d",&a)==1) {codec_case(a);return 0;}
    if(sscanf(which,"dispatch-%d",&a)==1) {
        p->qmi_wlfw.handlers=dispatch_handlers;
        struct qmi_response_type_v01 r={0},decoded={0};
        struct sockaddr_qrtr peer=p->cal_antenna.wlfw_peer;
        struct qmi_txn txn;int type=a==0 ? QMI_INDICATION : QMI_RESPONSE;
        int msg=a==0 ? 0x38 : 0x34;
        if(a==2) assert(qmi_txn_init(&p->qmi_wlfw,&txn,dispatch_common_ei,&decoded)>=0);
        else if(a==1) assert(qmi_txn_init(&p->qmi_wlfw,&txn,NULL,NULL)>=0);
        size_t len=7;void *frame=qmi_encode_message(type,msg,&len,a==0 ? 5 : txn.id,dispatch_common_ei,&r);
        assert(!IS_ERR(frame));cnss_qmi_msg_handler(&p->qmi_wlfw,&peer,frame,len);kfree(frame);
        assert(dispatch_callbacks==(a!=2));
        if(a==1)qmi_txn_cancel(&txn);
        if(a==2) {
            /* Codec length is still seven; CNSS operation status is zero. */
            assert(txn.result==0 && txn.completion.done==1);
            assert(!decoded.result && !decoded.error);qmi_txn_cancel(&txn);
        }
        return 0;
    }
    if(!strcmp(which,"malformed-fuzz")) {
        /* Exhaust selected envelope lengths without decoding invalid input. */
        u8 frame[128]={0};struct qmi_header *hdr=(struct qmi_header *)frame;
        hdr->type=QMI_RESPONSE;hdr->msg_id=0x47;
        for(size_t size=0;size<=sizeof(frame);size++) {
            for(unsigned len=0;len<65536;len+=251) {
                hdr->msg_len=(u16)(size>=7 ? size-7 : 0);
                frame[7]=0x11;put16(frame+8,(u16)len);
                assert(cnss_antenna_validate_response(frame,size,true)==-EPROTO);
            }
        }
        return 0;
    }
    if(sscanf(which,"policy-%d",&a)==1) {policy_case(p,a);return 0;}
    if(!strcmp(which,"optional-unsupported")) {
        remote_error(ST_SWITCH,94);assert(!cnss_fw_ready_hdlr(p));
        assert(p->cal_antenna.applicability==CNSS_CAL_ANTENNA_NOT_APPLICABLE);
        assert(p->cal_antenna.query_reply.source==CNSS_ANTENNA_QMI_REMOTE);
        assert(p->cal_antenna.query_reply.result==1 && p->cal_antenna.query_reply.error==94);
        assert(cal_reports==1 && cal_modes==1 && !shutdowns && !probes && !p->cal_done && !p->cal_complete.done);
        assert(!sent[ST_ACQUIRE] && !wire_grants && !sent[ST_RELEASE]);no_ownership(p);
        assert(!cnss_request_antenna_sharing(p) && sent[ST_SWITCH]==1);
        assert(!cnss_release_antenna_sharing(p) && !sent[ST_RELEASE]);return 0;
    }
    if(!strcmp(which,"optional-policy-changed")) {
        remote_error(ST_SWITCH,94);assert(!cnss_request_antenna_sharing(p));
        modem_nodes[0].status="okay";assert(cnss_request_antenna_sharing(p)==-EOPNOTSUPP);
        assert(sent[ST_SWITCH]==1 && !sent[ST_GRANT]);return 0;
    }
    if(sscanf(which,"state-%d",&a)==1) {
        unsigned bits[]={CNSS_IN_COLD_BOOT_CAL,CNSS_FW_READY,CNSS_QMI_WLFW_CONNECTED};
        assert(a>=0 && a<3);clear_bit(bits[a],&p->driver_state);
        remote_error(ST_SWITCH,94);assert(cnss_request_antenna_sharing(p)==-EINVAL);
        assert(!sent[ST_SWITCH] && p->cal_antenna.applicability==CNSS_CAL_ANTENNA_UNQUERIED);return 0;
    }
    if(!strcmp(which,"normal-non-cal-probe")) {
        clear_bit(CNSS_IN_COLD_BOOT_CAL,&p->driver_state);remote_error(ST_SWITCH,94);
        assert(!cnss_fw_ready_hdlr(p) && probes==1 && !sent[ST_SWITCH]);return 0;
    }
    if(sscanf(which,"wrong-peer-%d-%d",&a,&b)==2) {
        stage_setup(p,a);wrong_peer=b;remote_error(a,94);
        assert(call_stage(p,a)==-ETIMEDOUT);
        if(a==ST_SWITCH) {
            assert(p->cal_antenna.query_reply.source==CNSS_ANTENNA_QMI_LOCAL);
            assert(p->cal_antenna.applicability==CNSS_CAL_ANTENNA_UNQUERIED);
        }
        if(a==ST_ACQUIRE) {wrong_peer=0;assert(!cnss_release_antenna_sharing(p));}
        return 0;
    }
    if(!strcmp(which,"normal-release-error-blocks-probe")) {
        seed_ownership(p);clear_bit(CNSS_IN_COLD_BOOT_CAL,&p->driver_state);
        remote_error(ST_RELEASE,90);assert(cnss_fw_ready_hdlr(p)==-EREMOTEIO);
        assert(!probes && shutdowns==1 && p->cal_antenna.coex_release_required);return 0;
    }
    if(sscanf(which,"connect-cache-%d",&a)==1) {
        remote_error(ST_SWITCH,94);assert(!cnss_request_antenna_sharing(p));
        if(a==1)seed_ownership(p);
        if(a==2)connect_error=-EIO;
        struct cnss_qmi_event_server_arrive_data *arrival=kzalloc(sizeof(*arrival),GFP_KERNEL);
        arrival->node=7;arrival->port=2;
        assert(cnss_wlfw_connect_to_server(p,arrival)==(a==2 ? -EIO : 0));
        if(a==2) assert(p->cal_antenna.applicability==CNSS_CAL_ANTENNA_NOT_APPLICABLE);
        else {
            assert(p->cal_antenna.applicability==CNSS_CAL_ANTENNA_UNQUERIED);
            assert(p->cal_antenna.query_reply.source==CNSS_ANTENNA_QMI_LOCAL);
            assert(p->cal_antenna.query_reply.result==U16_MAX && p->cal_antenna.wlfw_peer.sq_port==2);
            if(a==1) {
                assert(p->cal_antenna.coex_release_required && p->antenna==0x0f);
                fixtures[ST_SWITCH].fault=F_NONE;
                assert(!cnss_request_antenna_sharing(p));
                assert(sent[ST_SWITCH]==2 && sent[ST_RELEASE]==1);
                assert(p->cal_antenna.applicability==CNSS_CAL_ANTENNA_QUERIED);
                assert(!cnss_release_antenna_sharing(p));
            }
            else assert(!p->antenna && !p->cal_antenna.antenna_valid);
        }
        return 0;
    }
    if(sscanf(which,"coex-connect-%d",&a)==1) {
        p->cal_antenna.coex_peer_valid=false;
        struct qmi_service service={.node=3,.port=55};
        if(a)connect_error=-EIO;
        assert(coex_new_server(&p->coex_qmi,&service)==(a ? -EIO : 0));
        assert(p->cal_antenna.coex_peer_valid==!a);
        if(!a)assert(p->cal_antenna.coex_peer.sq_port==55);return 0;
    }
    if(!strcmp(which,"switch-wrapper")) {assert(!cnss_wlfw_antenna_switch_send_sync(p));assert(p->cal_antenna.antenna_valid);return 0;}
    if(!strcmp(which,"switch-null")) {
        struct cnss_antenna_qmi_result r={.source=CNSS_ANTENNA_QMI_REMOTE,.result=1,.error=94};
        assert(cnss_wlfw_antenna_switch_send_sync_result(NULL,&r)==-ENODEV);
        assert(r.source==CNSS_ANTENNA_QMI_LOCAL && r.result==U16_MAX);
        assert(cnss_wlfw_antenna_switch_send_sync_result(p,NULL)==-EINVAL);return 0;
    }
    if(!strcmp(which,"shared-grant-superset")) {
        shared_board(p);fixtures[ST_SWITCH].mask=5;fixtures[ST_ACQUIRE].mask=0x0f;
        assert(!cnss_request_antenna_sharing(p) && p->antenna==5 && p->grant==0x0f);
        assert(wire_grants==1 && !cnss_release_antenna_sharing(p));return 0;
    }
    if(!strcmp(which,"coex-acquire-busy")) {
        seed_ownership(p);assert(coex_antenna_switch_to_wlan_send_sync_msg(p)==-EBUSY);
        assert(!sent[ST_ACQUIRE] && !cnss_release_antenna_sharing(p));return 0;
    }
    if(!strcmp(which,"switch-preserves-pending-release")) {
        seed_ownership(p);struct cnss_antenna_qmi_result reply;
        assert(cnss_wlfw_antenna_switch_send_sync_result(p,&reply)==-EBUSY);
        assert(p->antenna==0x0f && p->cal_antenna.antenna_valid && !sent[ST_SWITCH]);
        assert(reply.source==CNSS_ANTENNA_QMI_LOCAL && !cnss_release_antenna_sharing(p));return 0;
    }
    if(!strcmp(which,"grant-lost-coex")) {
        seed_ownership(p);clear_bit(CNSS_COEX_CONNECTED,&p->driver_state);
        assert(cnss_wlfw_antenna_grant_send_sync(p)==-ENOTCONN && !sent[ST_GRANT]);return 0;
    }
    if(sscanf(which,"optional-local-%d-%d",&a,&b)==2) {
        int error=b==0 ? -EOPNOTSUPP : b==1 ? -EIO : -ENETRESET;
        local_error(ST_SWITCH,a==0 ? F_SEND : F_WAIT,error);
        assert(cnss_fw_ready_hdlr(p)==error && shutdowns==1 && !cal_modes && !cal_reports);
        assert(p->cal_antenna.query_reply.source==CNSS_ANTENNA_QMI_LOCAL);
        assert(p->cal_antenna.applicability==CNSS_CAL_ANTENNA_UNQUERIED);
        assert(txn_cancel_calls==(a==0) && !sent[ST_GRANT]);return 0;
    }
    if(sscanf(which,"optional-remote-%d",&a)==1) {
        remote_error(ST_SWITCH,a);assert(cnss_fw_ready_hdlr(p)==-EREMOTEIO);
        assert(shutdowns==1 && !cal_reports && p->cal_antenna.applicability==CNSS_CAL_ANTENNA_QUERIED);
        assert(p->cal_antenna.query_reply.error==a && !sent[ST_GRANT]);return 0;
    }
    if(sscanf(which,"malformed-%d-%d",&a,&b)==2) {
        stage_setup(p,a);malformed(a,b);
        int expected=b==12 ? -ETIMEDOUT : -EPROTO;
        assert(call_stage(p,a)==expected);
        if(a==ST_SWITCH) assert(!p->cal_antenna.antenna_valid);
        if(a==ST_ACQUIRE) {assert(p->cal_antenna.coex_release_required);assert(!cnss_release_antenna_sharing(p));}
        if(a==ST_GRANT) assert(!p->cal_antenna.fw_granted);
        if(a==ST_RELEASE) assert(p->cal_antenna.coex_release_required && p->cal_antenna.release_error==expected);
        return 0;
    }
    if(sscanf(which,"allocation-%d-%d",&a,&b)==2) {
        stage_setup(p,a);fail_alloc_at=b;
        assert(call_stage(p,a)==-ENOMEM && !active_transactions && !live_allocations);
        if(a==ST_ACQUIRE && p->cal_antenna.coex_release_required) {
            fail_alloc_at=0;assert(!cnss_release_antenna_sharing(p));
        }
        assert(txn_cancel_calls==(b==3));return 0;
    }
    if(sscanf(which,"txn-init-%d",&a)==1) {
        stage_setup(p,a);fail_init_at=1;init_error=-ENOSPC;
        assert(call_stage(p,a)==-ENOSPC && !txn_cancel_calls && !txn_wait_calls && !sent[a]);return 0;
    }
    if(sscanf(which,"stage-local-%d-%d-%d",&a,&b,&c)==3) {
        stage_setup(p,a);int error=c==0 ? -EOPNOTSUPP : c==1 ? -EIO : -ENETRESET;
        local_error(a,b==0 ? F_SEND : F_WAIT,error);assert(call_stage(p,a)==error);
        assert(txn_cancel_calls==(b==0));
        if(a==ST_ACQUIRE && p->cal_antenna.coex_release_required) {
            assert(!cnss_release_antenna_sharing(p));
        }
        return 0;
    }
    if(sscanf(which,"stage-remote-%d-%d",&a,&b)==2) {
        stage_setup(p,a);remote_error(a,b);
        assert(call_stage(p,a)==(a==ST_SWITCH && b==94 ? -EOPNOTSUPP : -EREMOTEIO));
        if(a==ST_ACQUIRE) assert(!p->cal_antenna.coex_release_required && !p->cal_antenna.grant_valid);
        if(a==ST_RELEASE) assert(p->cal_antenna.coex_release_required);return 0;
    }
    if(sscanf(which,"optional-malformed-%d",&a)==1) {
        malformed(ST_SWITCH,a);assert(cnss_fw_ready_hdlr(p)==(a==12 ? -ETIMEDOUT : -EPROTO));
        assert(shutdowns==1 && !cal_reports && !sent[ST_GRANT]);
        assert(p->cal_antenna.query_reply.source==CNSS_ANTENNA_QMI_LOCAL);
        assert(p->cal_antenna.applicability==CNSS_CAL_ANTENNA_UNQUERIED);return 0;
    }
    if(sscanf(which,"mask-%d-%d",&a,&b)==2) {
        stage_setup(p,a);assert(a==ST_SWITCH || a==ST_ACQUIRE);
        if(b==0) fixtures[a].mask_valid=false;
        else fixtures[a].mask=b==1 ? 0 : 1;
        int ret=call_stage(p,a);
        assert(ret==((a==ST_SWITCH && b==2) ? 0 : -EPROTO));
        if(a==ST_ACQUIRE) {assert(!p->cal_antenna.grant_valid);assert(!cnss_release_antenna_sharing(p));}
        return 0;
    }
    if(sscanf(which,"grant-precondition-%d",&a)==1) {
        seed_ownership(p);
        if(a==0)p->cal_antenna.antenna_valid=false;
        else if(a==1)p->antenna=0;
        else if(a==2)p->cal_antenna.grant_valid=false;
        else if(a==3)p->cal_antenna.coex_release_required=false;
        else if(a==4)p->grant=0;
        else if(a==5)p->grant=1;
        else assert(0);
        assert(cnss_wlfw_antenna_grant_send_sync(p)==-EPROTO && !sent[ST_GRANT]);return 0;
    }
    if(!strcmp(which,"supported-no-coex")) {
        assert(cnss_fw_ready_hdlr(p)==-ENOTCONN && shutdowns==1 && !sent[ST_ACQUIRE] && !sent[ST_GRANT]);
        assert(p->cal_antenna.applicability==CNSS_CAL_ANTENNA_QUERIED);return 0;
    }
    if(!strcmp(which,"shared-success-release")) {
        shared_board(p);assert(!cnss_fw_ready_hdlr(p));
        assert(sent[ST_SWITCH]==1 && sent[ST_ACQUIRE]==1 && sent[ST_GRANT]==1 && wire_grants==1);
        assert(p->cal_antenna.fw_granted && !p->cal_done && !p->cal_complete.done);
        assert(!cnss_release_antenna_sharing(p));no_ownership(p);
        assert(sent[ST_RELEASE]==1 && !cnss_release_antenna_sharing(p) && sent[ST_RELEASE]==1);return 0;
    }
    if(!strcmp(which,"shared-grant-failure-release")) {
        shared_board(p);remote_error(ST_GRANT,94);
        assert(cnss_fw_ready_hdlr(p)==-EREMOTEIO && shutdowns==1 && !cal_modes);
        assert(sent[ST_ACQUIRE]==1 && sent[ST_GRANT]==1 && sent[ST_RELEASE]==1);no_ownership(p);
        assert(call_order[call_count-2]==ST_RELEASE && call_order[call_count-1]==10);return 0;
    }
    if(!strcmp(which,"shared-acquire-timeout-release")) {
        shared_board(p);fixtures[ST_ACQUIRE].fault=F_DROP;
        assert(cnss_fw_ready_hdlr(p)==-ETIMEDOUT && shutdowns==1 && !sent[ST_GRANT]);
        assert(sent[ST_RELEASE]==1);no_ownership(p);return 0;
    }
    if(!strcmp(which,"release-failure-retained")) {
        seed_ownership(p);remote_error(ST_RELEASE,90);
        assert(cnss_release_antenna_sharing(p)==-EREMOTEIO && p->cal_antenna.coex_release_required);
        assert(p->cal_antenna.release_error==-EREMOTEIO);
        fixtures[ST_RELEASE].fault=F_NONE;assert(!cnss_release_antenna_sharing(p));no_ownership(p);return 0;
    }
    if(!strcmp(which,"first-error-cleanup-error")) {
        shared_board(p);local_error(ST_GRANT,F_SEND,-EIO);remote_error(ST_RELEASE,90);
        assert(cnss_fw_ready_hdlr(p)==-EIO && shutdowns==1 && p->cal_antenna.release_error==-EREMOTEIO);
        assert(p->cal_antenna.coex_release_required && !cal_modes && !p->cal_done);
        fixtures[ST_RELEASE].fault=F_NONE;assert(!cnss_release_antenna_sharing(p));return 0;
    }
    if(!strcmp(which,"coex-disconnect-retained")) {
        seed_ownership(p);struct qmi_service service={0};coex_del_server(&p->coex_qmi,&service);
        assert(!test_bit(CNSS_COEX_CONNECTED,&p->driver_state) && p->cal_antenna.coex_release_required);
        assert(!p->grant && !p->cal_antenna.grant_valid);
        assert(cnss_release_antenna_sharing(p)==-ENOTCONN && !sent[ST_RELEASE]);
        set_bit(CNSS_COEX_CONNECTED,&p->driver_state);p->cal_antenna.coex_peer_valid=true;
        assert(!cnss_release_antenna_sharing(p));return 0;
    }
    if(sscanf(which,"cal-stage-%d",&a)==1) {
        shared_board(p);p->cbc_file_download=true;p->daemon_connected.done=1;cal_error_stage=a;
        assert(cnss_fw_ready_hdlr(p)==-EIO && shutdowns==1 && !p->cal_done && !p->cal_complete.done);
        assert(sent[ST_RELEASE]==1 && !test_bit(CNSS_FW_READY,&p->driver_state));no_ownership(p);
        assert(call_order[call_count-2]==10 && call_order[call_count-1]==ST_RELEASE);return 0;
    }
    if(!strcmp(which,"cal-shutdown-failure-retains-ownership")) {
        shared_board(p);cal_error_stage=5;shutdown_error=-EBUSY;
        assert(cnss_fw_ready_hdlr(p)==-EIO && shutdowns==1 && !sent[ST_RELEASE]);
        assert(p->cal_antenna.coex_release_required && !p->cal_done);return 0;
    }
    if(sscanf(which,"cal-shutdown-latched-%d",&a)==1) {
        shared_board(p);cal_error_stage=5;
        if(a==0)p->power_error=-EIO;else shutdown_stays_on=1;
        assert(cnss_fw_ready_hdlr(p)==-EIO && shutdowns==1 && !sent[ST_RELEASE]);
        assert(p->cal_antenna.coex_release_required && p->powered_on);return 0;
    }
    if(sscanf(which,"cal-done-shutdown-latched-%d",&a)==1) {
        shared_board(p);assert(!cnss_fw_ready_hdlr(p));
        if(a==0)p->power_error=-EIO;else shutdown_stays_on=1;
        struct cnss_cal_info *info=kzalloc(sizeof(*info),GFP_KERNEL);info->cal_status=CNSS_CAL_DONE;
        assert(cnss_cold_boot_cal_done_hdlr(p,info)==(a==0 ? -EIO : -EBUSY));
        assert(p->cal_done && !schedule_calls && p->powered_on);return 0;
    }
    if(sscanf(which,"cal-off-error-%d",&a)==1) {
        shared_board(p);assert(!cnss_fw_ready_hdlr(p));off_error=-EIO;
        if(a)shutdown_error=-EBUSY;
        struct cnss_cal_info *info=kzalloc(sizeof(*info),GFP_KERNEL);info->cal_status=CNSS_CAL_DONE;
        assert(cnss_cold_boot_cal_done_hdlr(p,info)==-EIO);
        assert(p->cal_done && !schedule_calls && p->cal_complete.done==1 && shutdowns==1);
        assert(sent[ST_RELEASE]==!a && p->cal_antenna.coex_release_required==(bool)a);
        if(!a)assert(call_order[call_count-2]==10 && call_order[call_count-1]==ST_RELEASE);return 0;
    }
    if(sscanf(which,"cal-done-%d-%d",&a,&b)==2) {
        shared_board(p);assert(!cnss_fw_ready_hdlr(p));
        if(b) remote_error(ST_RELEASE,90);
        struct cnss_cal_info *info=kzalloc(sizeof(*info),GFP_KERNEL);info->cal_status=a;
        assert(cnss_cold_boot_cal_done_hdlr(p,info)==(b ? -EREMOTEIO : 0));
        assert(p->cal_done==(a==CNSS_CAL_DONE));
        assert(p->cal_complete.done==1 && shutdowns==1 && off_modes==1);
        assert(!test_bit(CNSS_IN_COLD_BOOT_CAL,&p->driver_state));
        assert(schedule_calls==(!b && a==CNSS_CAL_DONE));
        assert(p->cal_antenna.coex_release_required==(bool)b);return 0;
    }
    return -1;
}
int main(int argc,char **argv) {
    assert(argc==2);struct cnss_plat_data p;reset_fixture(&p);
    assert(!run_case(&p,argv[1]));balanced();puts("ok");return 0;
}
'''


class CnssAntennaProductionTests(NativeTest, unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.compile(production_unit() + CASES, "liuqin-cnss-antenna-v44-",
                    extra_flags=("-fno-pie", "-no-pie", "-Werror=incompatible-pointer-types"))


class CnssV44ControlRegressionTests(NativeTest, unittest.TestCase):
    """Keep old generic-error cases without modifying their frozen fixture."""

    @classmethod
    def setUpClass(cls):
        from test_liuqin_cnss_power_mac import CONTROL_API, CONTROL_CASES, PREAMBLE, decl
        source = (CNSS / "main.c").read_text()
        wire = (SOURCE / "cnss_utils/cnss_plat_ipc_service_v01.h").read_text()
        body = PREAMBLE.split("static int alloc_fail,")[0]
        api = CONTROL_API.replace("int fw_boot_timer;", "int power_error;u8 powered_on;int fw_boot_timer;")
        body += decl(wire, "enum cnss_plat_ipc_qmi_client_id_v01 {") + api
        body += "\nstatic int cnss_release_antenna_sharing(struct cnss_plat_data *p) {(void)p;return 0;}\n"
        body += production_function(source, "static int cnss_cal_antenna_shutdown(")
        for signature in ("static int cnss_setup_dms_mac(", "static int cnss_cal_db_mem_update(",
                          "static int cnss_fw_ready_hdlr("):
            body += production_function(source, signature)
        cls.compile(body + CONTROL_CASES, "liuqin-cnss-v44-control-regression-",
                    extra_flags=("-fno-pie", "-no-pie"))


for case in ("daemon-timeout", "invalid-cal-op", "no-cal-file-required", "cal-reply-error",
             "cal-stage-1", "cal-stage-2", "cal-stage-3", "cal-stage-5",
             "optional-no-dms", "real-mac-error"):
    setattr(CnssV44ControlRegressionTests, "test_" + case.replace("-", "_"),
            lambda self, c=case: self.check(c))


CASES_TO_RUN = [
    "codec-0", "codec-1", "optional-unsupported", "optional-policy-changed",
    "normal-non-cal-probe", "switch-wrapper", "switch-null", "supported-no-coex",
    "shared-success-release", "shared-grant-failure-release", "shared-acquire-timeout-release",
    "release-failure-retained", "first-error-cleanup-error", "coex-disconnect-retained",
    "normal-release-error-blocks-probe",
    "dispatch-0", "dispatch-1", "dispatch-2", "malformed-fuzz",
    "shared-grant-superset", "coex-acquire-busy", "grant-lost-coex",
    "switch-preserves-pending-release",
    "cal-shutdown-failure-retains-ownership", "cal-off-error-0", "cal-off-error-1",
    "cal-shutdown-latched-0", "cal-shutdown-latched-1",
    "cal-done-shutdown-latched-0", "cal-done-shutdown-latched-1",
]
CASES_TO_RUN += [f"wrong-peer-{s}-{p}" for s in range(4) for p in (1, 2)]
CASES_TO_RUN += [f"connect-cache-{n}" for n in range(3)]
CASES_TO_RUN += [f"coex-connect-{n}" for n in range(2)]
CASES_TO_RUN += [f"policy-{n}" for n in range(16)]
CASES_TO_RUN += [f"state-{n}" for n in range(3)]
CASES_TO_RUN += [f"optional-local-{s}-{e}" for s in range(2) for e in range(3)]
CASES_TO_RUN += [f"optional-remote-{e}" for e in (1, 2, 3, 90, 69)]
CASES_TO_RUN += [f"optional-malformed-{n}" for n in range(13)]
for stage in range(4):
    CASES_TO_RUN += [f"allocation-{stage}-{n}" for n in range(1, 4)]
    CASES_TO_RUN += [f"txn-init-{stage}"]
    CASES_TO_RUN += [f"stage-local-{stage}-{s}-{e}" for s in range(2) for e in range(3)]
    CASES_TO_RUN += [f"stage-remote-{stage}-{e}" for e in (94, 90, 3)]
    CASES_TO_RUN += [f"malformed-{stage}-{n}" for n in range(13)
                     if n != 2 or stage in (0, 1)]
CASES_TO_RUN += [f"mask-{stage}-{n}" for stage in (0, 1) for n in range(3)]
CASES_TO_RUN += [f"grant-precondition-{n}" for n in range(6)]
CASES_TO_RUN += [f"cal-stage-{n}" for n in (2, 3, 5)]
CASES_TO_RUN += [f"cal-done-{s}-{e}" for s in range(3) for e in range(2)]

for case in CASES_TO_RUN:
    setattr(CnssAntennaProductionTests, "test_" + case.replace("-", "_"),
            lambda self, c=case: self.check(c))


class CnssAntennaScopeTests(unittest.TestCase):
    def test_private_qmi_header_disabled_config_fails_locally(self):
        prefix = r'''
            #include <assert.h>
            #include <stdint.h>
            #include <stddef.h>
            #include <stdio.h>
            #include <errno.h>
            #include <limits.h>
            #include <stdbool.h>
            typedef uint8_t u8; typedef uint16_t u16; typedef uint32_t u32; typedef uint64_t u64;
            #define U16_MAX UINT16_MAX
            enum cnss_driver_mode {CNSS_MISSION};
            struct cnss_wlan_enable_cfg;
            struct qmi_elem_info {int unused;};
            struct qmi_response_type_v01 {u16 result,error;};
        '''
        suffix = r'''
            int main(void) {
                struct cnss_antenna_qmi_result r={.source=CNSS_ANTENNA_QMI_REMOTE,.result=1,.error=94};
                assert(cnss_wlfw_antenna_switch_send_sync_result(NULL,&r)==-EOPNOTSUPP);
                assert(r.source==CNSS_ANTENNA_QMI_LOCAL && r.result==U16_MAX && r.error==U16_MAX);
                puts("ok");return 0;
            }
        '''
        with tempfile.TemporaryDirectory(prefix="liuqin-cnss-antenna-header-", dir="/tmp/opencode") as folder:
            root = Path(folder)
            (root / "linux").mkdir()
            (root / "linux/errno.h").write_text("#include_next <linux/errno.h>\n")
            (root / "linux/limits.h").write_text("#include <limits.h>\n")
            (root / "linux/soc/qcom").mkdir(parents=True)
            (root / "linux/soc/qcom/qmi.h").write_text("/* Types supplied by RAM fixture. */\n")
            source = root / "test.c"
            source.write_text(prefix + '#include "qmi.h"\n' + suffix)
            command = shlex.split(os.environ.get("HOSTCC", "cc")) + [
                "-std=gnu11", "-O1", "-g", "-fsanitize=address,undefined", "-fno-pie", "-no-pie",
                "-I" + str(root), "-I" + str(CNSS), "-I" + str(SOURCE / "cnss_utils"),
                str(source), "-o", str(root / "test"),
            ]
            result = subprocess.run(command, capture_output=True, text=True, timeout=30)
            self.assertEqual(result.returncode, 0, result.stderr)
            result = subprocess.run([str(root / "test")], capture_output=True, text=True, timeout=10)
            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertEqual(result.stdout.strip(), "ok")

    def test_hwid_policy_is_real_m81_and_explicit_disabled_modem(self):
        hwid = (KERNEL / "drivers/misc/hwid/hwid.h").read_text()
        self.assertIn("HARDWARE_PROJECT_M81        16 // liuqin", hwid)
        main = (CNSS / "main.c").read_text()
        policy = production_function(main, "static bool cnss_cal_antenna_optional(")
        self.assertIn("get_hw_version_platform() != HARDWARE_PROJECT_M81", policy)
        self.assertIn('strcmp(status, "disabled")', policy)
        self.assertIn("return modem_found;", policy)
        self.assertNotIn("board_info.board_id", policy)
        self.assertNotIn("of_machine_is_compatible", policy)

    def test_idl_and_coex_registration_are_unchanged(self):
        stock = KERNEL.parent / "liuqin-5.10-oss/drivers/net/wireless"
        for relative in ("cnss_utils/wlan_firmware_service_v01.c", "cnss_utils/wlan_firmware_service_v01.h",
                         "cnss2/coexistence_service_v01.c", "cnss2/coexistence_service_v01.h"):
            self.assertEqual((SOURCE / relative).read_bytes(), (stock / relative).read_bytes())
        qmi = (CNSS / "qmi.c").read_text()
        before = KERNEL / "dist/host-v44-cnss-antenna-review-20261124-01/before/cnss2/qmi.c"
        signature = "int cnss_register_coex_service("
        self.assertEqual(production_function(qmi, signature), production_function(before.read_text(), signature))

    def test_private_state_is_appended_and_no_exports_change(self):
        before = KERNEL / "dist/host-v44-cnss-antenna-review-20261124-01/before/cnss2"
        old = production_function((before / "main.h").read_text(), "struct cnss_plat_data {")
        new = production_function((CNSS / "main.h").read_text(), "struct cnss_plat_data {")
        new = new.replace("\t/* Private v44 calibration state; existing field offsets stay unchanged. */\n", "")
        new = new.replace("\tstruct cnss_cal_antenna cal_antenna;\n", "")
        self.assertEqual(old, new)
        for name in ("main.c", "qmi.c"):
            exports = lambda text: [line for line in text.splitlines() if line.startswith("EXPORT_SYMBOL")]
            self.assertEqual(exports((before / name).read_text()), exports((CNSS / name).read_text()))


if __name__ == "__main__":
    unittest.main(verbosity=2)
