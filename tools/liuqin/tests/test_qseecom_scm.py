#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-only
"""Production SCM argument/result and bounded QSEECom retry checks; no SMC."""
import unittest

from test_geni_binding import function_source
from qseecom_test_support import DRIVER, KERNEL, NativeTest

SHIM = r"""
#include <assert.h>
#include <errno.h>
#include <stdbool.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
typedef uint32_t u32;
typedef uint64_t u64;
typedef int64_t s64;
#define EPROBE_DEFER 517
#define MAX_QCOM_SCM_ARGS 10
#define QSEECOM_SCM_EBUSY_WAIT_MS 30
#define QSEECOM_SCM_EBUSY_MAX_RETRY 67
#define QSEE_RESULT_FAIL_APP_BUSY 315
#define pr_warn(...) ((void)0)
struct device { int unused; };
struct qcom_scm { struct device *dev; };
struct qcom_scm_desc { u32 svc,cmd,owner,arginfo; u64 args[10]; };
struct qseecom_scm_desc { u32 arginfo; u64 args[10],ret[3]; };
struct qcom_scm_res { u64 result[3]; };
static struct device device;
static struct qcom_scm scm={&device};
static struct qcom_scm *__scm=&scm;
static struct qcom_scm_desc seen;
static int transport_error, retry_calls, noretry_calls, busy_count, delays, unlocks, locks;
static bool secure_busy, poison_error_result;
static int app_access_lock=1;
static u64 firmware_result[3]={0x1000000,0xee01,0x1234};
static int fake_call(struct device *dev, const struct qcom_scm_desc *desc, struct qcom_scm_res *res)
{
    assert(dev==&device && app_access_lock==1); seen=*desc;
    assert(res->result[0]==0 && res->result[1]==0 && res->result[2]==0);
    if(busy_count) {
        if(busy_count>0) busy_count--;
        if(secure_busy) {res->result[0]=(u64)(s64)-QSEE_RESULT_FAIL_APP_BUSY; return 0;}
        if(poison_error_result) res->result[0]=firmware_result[0];
        return -EBUSY;
    }
    if(!transport_error || poison_error_result) memcpy(res->result,firmware_result,sizeof(firmware_result));
    return transport_error;
}
static int qcom_scm_call(struct device *dev, const struct qcom_scm_desc *desc, struct qcom_scm_res *res)
{ retry_calls++; return fake_call(dev,desc,res); }
static int qcom_scm_call_noretry(struct device *dev, const struct qcom_scm_desc *desc, struct qcom_scm_res *res)
{ noretry_calls++; return fake_call(dev,desc,res); }
static void mutex_unlock(int *mutex) { assert(mutex==&app_access_lock && *mutex==1); *mutex=0; unlocks++; }
static void mutex_lock(int *mutex) { assert(mutex==&app_access_lock && *mutex==0); *mutex=1; locks++; }
static void msleep(unsigned int ms) { assert(!app_access_lock && ms==30); delays++; }
static void reset_case(void)
{
    transport_error=retry_calls=noretry_calls=busy_count=delays=unlocks=locks=0;
    secure_busy=poison_error_result=false; __scm=&scm; scm.dev=&device;
    memset(&seen,0,sizeof(seen)); app_access_lock=1;
}
"""

CASES = r"""
static struct qseecom_scm_desc request(void)
{
    struct qseecom_scm_desc desc={.arginfo=10};
    for(int i=0;i<10;i++) desc.args[i]=0xabc0000000000000ULL+i;
    for(int i=0;i<3;i++) desc.ret[i]=UINT64_MAX;
    return desc;
}
int main(int argc, char **argv)
{
    assert(argc==2); reset_case(); struct qseecom_scm_desc desc=request();
    if(!strcmp(argv[1],"null-and-unprobed")) {
        assert(qcom_scm_qseecom_call(0x32000102,NULL,false)==-EINVAL && !noretry_calls);
        __scm=NULL; assert(qcom_scm_qseecom_call(0x32000102,&desc,false)==-EPROBE_DEFER);
        assert(!desc.ret[0] && !desc.ret[1] && !desc.ret[2] && !noretry_calls);
        reset_case(); scm.dev=NULL; desc=request();
        assert(qcom_scm_qseecom_call(0x32000102,&desc,true)==-EPROBE_DEFER && !retry_calls);
    } else if(!strcmp(argv[1],"argument-count")) {
        for(unsigned int count=11;count<=15;count++) {
            desc=request(); desc.arginfo=0xf0000000|count;
            assert(qcom_scm_qseecom_call(0x32000102,&desc,false)==-EINVAL && !noretry_calls && !desc.ret[0]);
        }
        for(unsigned int count=0;count<=10;count++) {
            desc=request(); desc.arginfo=0xaaaa0000|count;
            assert(!qcom_scm_qseecom_call(0x32000102,&desc,false) && seen.arginfo==desc.arginfo);
        }
    } else if(!strcmp(argv[1],"descriptor-and-results")) {
        assert(!qcom_scm_qseecom_call(0x3200fc0d,&desc,false));
        assert(seen.svc==0xfc && seen.cmd==0xd && seen.owner==0x32 && seen.arginfo==10);
        assert(!memcmp(seen.args,desc.args,sizeof(desc.args)) && !memcmp(desc.ret,firmware_result,sizeof(desc.ret)));
        assert(noretry_calls==1 && !retry_calls);
        assert(!qcom_scm_qseecom_call(0x02000603,&desc,true));
        assert(retry_calls==1 && seen.svc==6 && seen.cmd==3 && seen.owner==2);
    } else if(!strcmp(argv[1],"transport-error")) {
        const int errors[]={-EIO,-EBUSY,-ENODEV,-EACCES};
        for(size_t i=0;i<4;i++) {
            reset_case(); desc=request(); transport_error=errors[i]; poison_error_result=true;
            assert(qcom_scm_qseecom_call(0x32000102,&desc,false)==errors[i]);
            assert(!desc.ret[0] && !desc.ret[1] && !desc.ret[2]);
        }
    } else if(!strcmp(argv[1],"busy-then-success")) {
        for(int mode=0;mode<2;mode++) {
            reset_case(); desc=request(); busy_count=3; secure_busy=mode;
            assert(!__qseecom_scm_call2_locked(0x32000102,&desc));
            assert(noretry_calls==4 && !retry_calls && delays==3 && unlocks==3 && locks==3 && app_access_lock==1);
            assert(!memcmp(desc.ret,firmware_result,sizeof(desc.ret)));
        }
    } else if(!strcmp(argv[1],"busy-exhaustion")) {
        for(int mode=0;mode<2;mode++) {
            reset_case(); desc=request(); busy_count=-1; secure_busy=mode;
            assert(__qseecom_scm_call2_locked(0x32000102,&desc)==-EBUSY);
            assert(noretry_calls==68 && delays==67 && unlocks==locks && app_access_lock==1);
        }
    } else if(!strcmp(argv[1],"nonbusy-and-null")) {
        assert(__qseecom_scm_call2_locked(0x32000102,NULL)==-EINVAL && !noretry_calls);
        desc.ret[0]=(u64)(s64)-QSEE_RESULT_FAIL_APP_BUSY; transport_error=-EACCES;
        assert(__qseecom_scm_call2_locked(0x32000102,&desc)==-EACCES && noretry_calls==1 && !delays);
    } else assert(!"unknown case");
    puts("ok"); return 0;
}
"""


class QseecomScmTests(NativeTest, unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        scm = (KERNEL / "drivers/firmware/qcom_scm.c").read_text()
        driver = (DRIVER / "qseecom.c").read_text()
        body = function_source(scm, "int qcom_scm_qseecom_call(")
        body += function_source(driver, "static int __qseecom_scm_call2_locked(")
        cls.compile(SHIM + body + CASES, "liuqin-qsee-scm-")

    def test_null_and_absent_scm_never_dereference_or_publish_results(self): self.check("null-and-unprobed")
    def test_count_validation_preserves_argument_type_bits(self): self.check("argument-count")
    def test_service_owner_command_all_ten_args_and_three_results_are_real(self): self.check("descriptor-and-results")
    def test_transport_errno_cannot_publish_poisoned_secure_results(self): self.check("transport-error")
    def test_transport_and_secure_busy_retry_with_app_lock_released(self): self.check("busy-then-success")
    def test_busy_exhaustion_is_bounded_errno_not_success_or_extra_sleep(self): self.check("busy-exhaustion")
    def test_nonbusy_errno_and_null_do_not_retry(self): self.check("nonbusy-and-null")


if __name__ == "__main__":
    unittest.main()
