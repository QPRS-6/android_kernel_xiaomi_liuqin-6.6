#!/usr/bin/env python3
"""Actual CNSS QMI/IDR/MAC/power C with RAM API fixtures, no radio or device IO."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import sys
import unittest

from qseecom_test_support import KERNEL, NativeTest, production_function, without_includes

REVIEW = KERNEL / 'dist/host-radio-qca6490-review-20261123-01'
SOURCE = REVIEW / 'cnss-stock-port/source'
QMI = SOURCE / 'cnss_utils/cnss_plat_ipc_qmi.c'
POWER = SOURCE / 'cnss2/power.c'
UTILS = SOURCE / 'cnss_utils/cnss_utils.c'


def decl(text, signature):
    return production_function(text, signature) + ';\n'


PREAMBLE = r'''
#include <assert.h>
#include <errno.h>
#include <stdbool.h>
#include <stdint.h>
#include <stddef.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <stdarg.h>
#include <limits.h>
typedef uint8_t u8; typedef uint16_t u16; typedef uint32_t u32; typedef uint64_t u64;
#define GFP_KERNEL 0
#define __user
#define __init
#define __exit
#define THIS_MODULE ((void *)1)
#define EPROBE_DEFER 517
#define ERR_PTR(e) ((void *)(intptr_t)(e))
#define PTR_ERR(p) ((long)(intptr_t)(p))
#define IS_ERR(p) ((uintptr_t)(p) >= (uintptr_t)-4095)
#define IS_ERR_OR_NULL(p) (!(p) || IS_ERR(p))
#define unlikely(x) (x)
#define READ_ONCE(x) (x)
#define WRITE_ONCE(x,v) ((x)=(v))
#define ARRAY_SIZE(a) (sizeof(a)/sizeof((a)[0]))
#define cnss_plat_ipc_err(...) ((void)0)
#define cnss_plat_ipc_dbg(...) ((void)0)
#define cnss_plat_ipc_info(...) ((void)0)
#define cnss_pr_err(...) ((void)0)
#define cnss_pr_dbg(...) ((void)0)
#define cnss_pr_info(...) ((void)0)
#define pr_err(...) ((void)0)
#define pr_debug(...) ((void)0)
#define msecs_to_jiffies(x) (x)
#define CNSS_PLAT_IPC_MAX_QMI_CLIENTS 1
#define CNSS_PLAT_IPC_MAX_USER 1
#define CNSS_MAX_FILE_SIZE (32U*1024*1024)
#define CNSS_PLAT_IPC_QMI_FILE_TXN_TIMEOUT 10000
#define QMI_RESULT_FAILURE_V01 1
#define QMI_RESULT_SUCCESS_V01 0
#define QMI_ERR_INVALID_ID_V01 41
#define QMI_ERR_INCOMPATIBLE_STATE_V01 90
struct mutex {int held;};
#define DEFINE_MUTEX(n) struct mutex n
static void mutex_init(struct mutex *m) {m->held=0;}
static void mutex_lock(struct mutex *m) {assert(!m->held);m->held=1;}
static void mutex_unlock(struct mutex *m) {assert(m->held);m->held=0;}
struct completion {int done;};
static void init_completion(struct completion *c) {c->done=0;}
static void complete(struct completion *c) {c->done++;}
struct qmi_elem_info {int unused;};
struct qmi_response_type_v01 {u16 result,error;};
struct sockaddr_qrtr {u16 sq_family;u32 sq_node,sq_port;};
struct qmi_handle {bool initialized;};
struct qmi_txn {int id;};
struct qmi_ops {int unused;};
struct qmi_msg_handler {int unused;};
typedef void (*cnss_plat_ipc_connection_update)(void *,bool);
struct cnss_plat_ipc_daemon_config {u8 dms_mac_addr_supported,qdss_hw_trace_override;u32 cal_file_available_bitmask;};
struct idr {void *data[32];};
static int alloc_fail, idr_error, active_allocations, module_refs, response_error, indication_error;
static int qmi_init_error, qmi_add_error, qmi_releases, responses, notifications;
static int wait_case;
static struct sockaddr_qrtr peer={.sq_node=7,.sq_port=8};
static struct qmi_handle handle;
static struct qmi_txn transaction;
static void *kzalloc(size_t n,int flags) {assert(!flags);if(alloc_fail){alloc_fail=0;return NULL;}void*p=calloc(1,n);assert(p);active_allocations++;return p;}
static void kfree(void *p) {if(p){assert(active_allocations>0);active_allocations--;free(p);}}
static bool try_module_get(void *m){assert(m==THIS_MODULE);module_refs++;return true;}
static void module_put(void *m){assert(m==THIS_MODULE && module_refs>0);module_refs--;}
static void idr_init(struct idr *i){memset(i,0,sizeof(*i));}
static void idr_destroy(struct idr *i){for(int n=0;n<32;n++)assert(!i->data[n]);}
static int idr_alloc_cyclic(struct idr*i,void*p,int start,int end,int flags){assert(!start&&!end&&!flags);if(idr_error)return idr_error;for(int n=0;n<32;n++)if(!i->data[n]){i->data[n]=p;return n;}return -ENOSPC;}
static void *idr_find(struct idr*i,int n){return n>=0&&n<32?i->data[n]:NULL;}
static void idr_remove(struct idr*i,int n){assert(n>=0&&n<32&&i->data[n]);i->data[n]=NULL;}
static int scnprintf(char *b,size_t n,const char *fmt,...){va_list ap;va_start(ap,fmt);int v=vsnprintf(b,n,fmt,ap);va_end(ap);return v<0?v:(size_t)v<n?v:(int)n-1;}
static int qmi_handle_init(struct qmi_handle*h,size_t n,const void*o,const void*r){(void)n;(void)o;(void)r;if(qmi_init_error)return qmi_init_error;h->initialized=true;return 0;}
static int qmi_add_server(struct qmi_handle*h,int a,int b,int c){(void)a;(void)b;(void)c;assert(h->initialized);return qmi_add_error;}
static void qmi_handle_release(struct qmi_handle*h){assert(h->initialized);h->initialized=false;qmi_releases++;}
static int qmi_send_response(struct qmi_handle*,struct sockaddr_qrtr*,struct qmi_txn*,int,size_t,struct qmi_elem_info*,const void*);
static int qmi_send_indication(struct qmi_handle*,struct sockaddr_qrtr*,int,size_t,struct qmi_elem_info*,const void*);
static unsigned long wait_for_completion_timeout(struct completion*,unsigned long);
static const struct qmi_ops cnss_plat_ipc_qmi_ops={0};
static const struct qmi_msg_handler cnss_plat_ipc_qmi_req_handlers[]={ {0} };
'''

APIS = r'''
static int qmi_send_response(struct qmi_handle*h,struct sockaddr_qrtr*sq,struct qmi_txn*t,int msg,size_t n,struct qmi_elem_info*e,const void*data){
 (void)h;(void)sq;(void)t;(void)n;(void)e;assert(data);responses++;
 if(msg==CNSS_PLAT_IPC_QMI_FILE_UPLOAD_RESP_V01 || msg==CNSS_PLAT_IPC_QMI_FILE_DOWNLOAD_RESP_V01)assert(plat_ipc_qmi_svc.file_idr_lock.held);
 if(msg==CNSS_PLAT_IPC_QMI_REG_CLIENT_RESP_V01){const struct cnss_plat_ipc_qmi_reg_client_resp_msg_v01*r=data;last_reg_result=r->resp.result;last_reg_error=r->resp.error;}
 return response_error;
}
static int qmi_send_indication(struct qmi_handle*h,struct sockaddr_qrtr*sq,int msg,size_t n,struct qmi_elem_info*e,const void*data){(void)h;(void)sq;(void)msg;(void)n;(void)e;(void)data;return indication_error;}
static void updated(void *ctx,bool on){assert(cnss_plat_ipc_client_lock.held);assert(ctx==(void*)2);notifications += on?1:10;}
static unsigned long wait_for_completion_timeout(struct completion*c,unsigned long t){
 assert(t==10000);struct cnss_plat_ipc_file_data*fd=NULL;for(int i=0;i<32;i++)if(plat_ipc_qmi_svc.file_idr.data[i]){fd=plat_ipc_qmi_svc.file_idr.data[i];break;}assert(fd && c==&fd->complete);
 if(!wait_case)return 0;
 if(fd->upload){struct cnss_plat_ipc_qmi_file_upload_req_msg_v01 req={.file_id=fd->id,.seg_index=wait_case==2?1:0};cnss_plat_ipc_qmi_file_upload_req_handler(&handle,&peer,&transaction,&req);}
 else {struct cnss_plat_ipc_qmi_file_download_req_msg_v01 *req=calloc(1,sizeof(*req));assert(req);req->file_id=fd->id;req->file_size=4;req->seg_buf_len=4;req->end=1;memcpy(req->seg_buf,"real",4);if(wait_case==2)req->seg_index=1;cnss_plat_ipc_qmi_file_download_req_handler(&handle,&peer,&transaction,req);free(req);}
 return c->done?1:0;
}
static void reset(void){assert(!active_allocations && !module_refs);memset(&plat_ipc_qmi_svc,0,sizeof(plat_ipc_qmi_svc));mutex_init(&plat_ipc_qmi_svc.file_idr_lock);idr_init(&plat_ipc_qmi_svc.file_idr);plat_ipc_qmi_svc.svc_hdl=&handle;plat_ipc_qmi_svc.active=true;alloc_fail=idr_error=response_error=indication_error=0;qmi_init_error=qmi_add_error=qmi_releases=responses=notifications=0;wait_case=0;}
static void connected(void){plat_ipc_qmi_svc.qmi_client_ctx[1].client_connected=true;plat_ipc_qmi_svc.qmi_client_ctx[1].client_sq=peer;}
'''

CASES = r'''
static int test_qmi(const char *which){
 reset();char buffer[128]={0};u32 size=sizeof(buffer);
 if(!strcmp(which,"client-bounds")){int bad[]={INT_MIN,-517,-1,2,INT_MAX};for(unsigned i=0;i<ARRAY_SIZE(bad);i++){assert(!cnss_plat_ipc_client_valid(bad[i]));assert(cnss_plat_ipc_register(bad[i],updated,(void*)2)==-EINVAL);assert(cnss_plat_ipc_qmi_file_upload(bad[i],"cal",(u8*)buffer,8)==-EINVAL);assert(cnss_plat_ipc_qmi_file_download(bad[i],"cal",buffer,&size)==-EINVAL);struct cnss_plat_ipc_qmi_reg_client_req_msg_v01 req={.client_id_valid=1,.client_id=bad[i]};cnss_plat_ipc_qmi_reg_client_req_handler(&handle,&peer,&transaction,&req);assert(last_reg_result==1&&last_reg_error==41);assert(!plat_ipc_qmi_svc.qmi_client_ctx[0].client_connected&&!plat_ipc_qmi_svc.qmi_client_ctx[1].client_connected);}return 0;}
 if(!strcmp(which,"late-register")){connected();assert(!cnss_plat_ipc_register(1,updated,(void*)2));assert(notifications==1);assert(cnss_plat_ipc_register(1,updated,(void*)2)==-EINVAL);cnss_plat_ipc_unregister(-1,(void*)2);assert(plat_ipc_qmi_svc.qmi_client_ctx[1].num_user==1);cnss_plat_ipc_unregister(1,(void*)2);assert(!plat_ipc_qmi_svc.qmi_client_ctx[1].num_user);return 0;}
 if(!strcmp(which,"service-failures")){plat_ipc_qmi_svc.svc_hdl=NULL;alloc_fail=1;assert(cnss_plat_ipc_start_service()==-ENOMEM);assert(!plat_ipc_qmi_svc.svc_hdl);qmi_init_error=-EPROBE_DEFER;assert(cnss_plat_ipc_start_service()==-EPROBE_DEFER);assert(!plat_ipc_qmi_svc.svc_hdl&&!active_allocations&&!qmi_releases);qmi_init_error=0;qmi_add_error=-EIO;assert(cnss_plat_ipc_start_service()==-EIO);assert(!plat_ipc_qmi_svc.svc_hdl&&!active_allocations&&qmi_releases==1);return 0;}
 if(!strcmp(which,"idr-errors")){alloc_fail=1;struct cnss_plat_ipc_file_data*fd=cnss_plat_ipc_init_file_data("cal",buffer,8,8,&peer);assert(IS_ERR(fd)&&PTR_ERR(fd)==-ENOMEM&&!module_refs);idr_error=-ENOSPC;fd=cnss_plat_ipc_init_file_data("cal",buffer,8,8,&peer);assert(IS_ERR(fd)&&PTR_ERR(fd)==-ENOSPC&&!active_allocations&&!module_refs);return 0;}
 if(!strcmp(which,"empty-arguments")){connected();assert(cnss_plat_ipc_qmi_file_download(1,"cal",buffer,NULL)==-EINVAL);size=0;assert(cnss_plat_ipc_qmi_file_download(1,"cal",buffer,&size)==-EINVAL);assert(cnss_plat_ipc_qmi_file_upload(1,"cal",(u8*)buffer,0)==-EINVAL);return 0;}
 if(!strncmp(which,"upload-",7)||(!strncmp(which,"download-",9)&&strncmp(which,"download-bounds-",16))){bool upload=which[0]=='u';const char*mode=strchr(which,'-')+1;connected();int expected=0;if(!strcmp(mode,"timeout"))expected=-ETIMEDOUT;else if(!strcmp(mode,"send-error")){indication_error=-EPIPE;expected=-EPIPE;}else if(!strcmp(mode,"segment-error")){wait_case=2;expected=-EPROTO;}else if(!strcmp(mode,"reply-error")){wait_case=1;response_error=-EIO;expected=-EIO;}else if(!strcmp(mode,"success"))wait_case=1;else assert(0);int ret=upload?cnss_plat_ipc_qmi_file_upload(1,"cal",(u8*)buffer,4):cnss_plat_ipc_qmi_file_download(1,"cal",buffer,&size);assert(ret==expected);assert(!active_allocations&&!module_refs&&!plat_ipc_qmi_svc.file_idr_lock.held);if(!upload){assert(size==(expected?sizeof(buffer):4));if(!expected)assert(!memcmp(buffer,"real",4));}return 0;}
 if(!strncmp(which,"download-bounds-",16)){int mode=atoi(which+16);struct cnss_plat_ipc_file_data*fd=cnss_plat_ipc_init_file_data("cal",buffer,8,0,&peer);assert(!IS_ERR(fd));struct cnss_plat_ipc_qmi_file_download_req_msg_v01 *req=calloc(1,sizeof(*req));req->file_id=fd->id;req->file_size=4;req->seg_buf_len=4;req->end=1;memset(req->seg_buf,0xa5,4);switch(mode){case 0:req->file_size=9;break;case 1:req->seg_buf_len=9;break;case 2:req->seg_buf_len=UINT32_MAX;break;case 3:req->seg_index=1;break;case 4:req->end=2;break;case 5:req->seg_buf_len=3;break;case 6:req->end=0;req->seg_buf_len=0;break;default:assert(0);}cnss_plat_ipc_qmi_file_download_req_handler(&handle,&peer,&transaction,req);assert(fd->end&&fd->result<0&&!fd->file_size&&!responses);for(int i=0;i<8;i++)assert(!buffer[i]);assert(cnss_plat_ipc_deinit_file_data(fd,NULL)<0);free(req);return 0;}
 if(!strcmp(which,"peer-and-ended")){struct cnss_plat_ipc_file_data*fd=cnss_plat_ipc_init_file_data("cal",buffer,4,4,&peer);struct cnss_plat_ipc_qmi_file_upload_req_msg_v01 req={.file_id=fd->id};struct sockaddr_qrtr foreign=peer;foreign.sq_port++;cnss_plat_ipc_qmi_file_upload_req_handler(&handle,&foreign,&transaction,&req);assert(!responses&&!fd->end);cnss_plat_ipc_qmi_file_upload_req_handler(&handle,&peer,&transaction,&req);assert(fd->end&&!fd->result);cnss_plat_ipc_qmi_file_upload_req_handler(&handle,&peer,&transaction,&req);assert(responses==1&&!fd->result);assert(!cnss_plat_ipc_deinit_file_data(fd,NULL));return 0;}
 if(!strcmp(which,"expired-id")){struct cnss_plat_ipc_file_data*fd=cnss_plat_ipc_init_file_data("cal",buffer,4,4,&peer);u32 id=fd->id;assert(cnss_plat_ipc_deinit_file_data(fd,NULL)==-EIO);struct cnss_plat_ipc_qmi_file_upload_req_msg_v01 req={.file_id=id};cnss_plat_ipc_qmi_file_upload_req_handler(&handle,&peer,&transaction,&req);assert(!responses&&!active_allocations&&!module_refs);return 0;}
 return -1;
}
'''


class QmiProductionTests(NativeTest, unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        text = QMI.read_text()
        wire = without_includes((SOURCE / 'cnss_utils/cnss_plat_ipc_service_v01.h').read_text())
        funcs = ('static bool cnss_plat_ipc_client_valid(',
                 'struct cnss_plat_ipc_file_data *cnss_plat_ipc_init_file_data(',
                 'static int cnss_plat_ipc_deinit_file_data(',
                 'static void\ncnss_plat_ipc_qmi_update_user(',
                 'int cnss_plat_ipc_qmi_file_upload(',
                 'static void\ncnss_plat_ipc_qmi_file_upload_req_handler(',
                 'int cnss_plat_ipc_qmi_file_download(',
                 'static void\ncnss_plat_ipc_qmi_file_download_req_handler(',
                 'static void\ncnss_plat_ipc_qmi_reg_client_req_handler(',
                 'int cnss_plat_ipc_register(', 'void cnss_plat_ipc_unregister(',
                 'static int cnss_plat_ipc_start_service(')
        body = PREAMBLE + wire
        for signature in ('struct cnss_plat_ipc_file_data {', 'struct cnss_plat_ipc_qmi_client_ctx {',
                          'struct cnss_plat_ipc_qmi_svc_ctx {'):
            body += decl(text, signature)
        body += '\nstatic struct cnss_plat_ipc_qmi_svc_ctx plat_ipc_qmi_svc;\nstatic DEFINE_MUTEX(cnss_plat_ipc_client_lock);\nstatic int last_reg_result,last_reg_error;\n'
        # Only function signatures are adapted: return/static prefixes remain
        # real C and are added where multiline source extraction starts at name.
        for signature in funcs:
            body += production_function(text, signature)
        for name in ('CNSS_PLATFORM_SERVICE_ID_V01', 'CNSS_PLATFORM_SERVICE_VERS_V01'):
            if name not in wire:
                raise AssertionError('actual wire declaration missing ' + name)
        body += APIS + CASES
        body += '\nint main(int argc,char**argv){assert(argc==2);assert(!test_qmi(argv[1]));assert(!active_allocations&&!module_refs);puts("ok");return 0;}\n'
        # QMI wire arrays are external providers; fixture copies only their
        # storage, not protocol parsing/response logic under test.
        symbols = []
        for line in wire.splitlines():
            if line.startswith('extern struct qmi_elem_info '):
                symbols.append(line.replace('extern ', '').replace('[];', '[1];'))
        body += '\n' + '\n'.join(symbols) + '\n'
        cls.compile(body, 'liuqin-cnss-qmi-production-', extra_flags=('-fno-pie', '-no-pie'))


for _case in ('client-bounds', 'late-register', 'service-failures', 'idr-errors', 'empty-arguments',
              'peer-and-ended', 'expired-id'):
    setattr(QmiProductionTests, 'test_' + _case.replace('-', '_'), lambda self, c=_case: self.check(c))
for _direction in ('upload', 'download'):
    for _mode in ('timeout', 'send-error', 'segment-error', 'reply-error', 'success'):
        _case = _direction + '-' + _mode
        setattr(QmiProductionTests, 'test_' + _case.replace('-', '_'), lambda self, c=_case: self.check(c))
for _mode in range(7):
    setattr(QmiProductionTests, f'test_download_bounds_{_mode}', lambda self, n=_mode: self.check(f'download-bounds-{n}'))


if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('--pass-number', type=int, required=True)
    args = parser.parse_args()
    if not 1 <= args.pass_number <= 99:
        raise ValueError('fresh CNSS host-test pass required')
    inputs = (QMI, POWER, UTILS, SOURCE / 'cnss2/main.c', SOURCE / 'cnss2/main.h', SOURCE / 'cnss2/qmi.c',
              Path(__file__), Path(__file__).with_name('test_liuqin_cnss_power_mac.py'))
    before = {str(p): hashlib.sha256(p.read_bytes()).hexdigest() for p in inputs}
    log = REVIEW / f'cnss-host-tests-pass{args.pass_number:02d}.log'
    with log.open('x') as stream:
        from test_liuqin_cnss_power_mac import CnssPowerMacTests, CnssControlErrorTests
        suite = unittest.TestSuite((unittest.defaultTestLoader.loadTestsFromTestCase(QmiProductionTests),
                                   unittest.defaultTestLoader.loadTestsFromTestCase(CnssPowerMacTests),
                                   unittest.defaultTestLoader.loadTestsFromTestCase(CnssControlErrorTests)))
        result = unittest.TextTestRunner(stream=stream, verbosity=2, failfast=True).run(suite)
    after = {p: hashlib.sha256(Path(p).read_bytes()).hexdigest() for p in before}
    summary = {'tests': result.testsRun, 'failures': len(result.failures), 'errors': len(result.errors),
               'returncode': 0 if result.wasSuccessful() and before == after else 1,
               'source_hashes': before, 'sources_unchanged': before == after,
               'device_operations': False, 'hardware_executed': False,
               'unknowns': ['RAM fixtures are not actual kernel locking or QMI radio protocol validation',
                            'CNSS full power/probe/PM/WLAN/calibration and long-run tests remain required']}
    with (REVIEW / f'cnss-host-tests-pass{args.pass_number:02d}.json').open('x') as stream:
        json.dump(summary, stream, indent=2)
        stream.write('\n')
    print(json.dumps(summary, indent=2))
    if summary['returncode']:
        for test, trace in result.failures + result.errors:
            print(str(test) + '\n' + trace)
        raise SystemExit(1)
