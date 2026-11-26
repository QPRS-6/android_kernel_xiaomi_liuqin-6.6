#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-only
"""Production listener SMC packing and bounded trace against a host SMC mock.

No real SMC executes. ARM register fields, final raw-error mapping and trace
filtering come from production definitions. No key/TA/response buffer content
is logged or accessed; fixtures are synthetic metadata.
"""
import re
import unittest

from qseecom_test_support import KERNEL, NativeTest, production_function, without_includes

PREFIX = r"""
#include <assert.h>
#include <errno.h>
#include <stdbool.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <stdarg.h>
#define EPROBE_DEFER 517
typedef uint32_t u32;
typedef uint64_t u64;
typedef uint32_t __le32;
typedef uint64_t __le64;
typedef unsigned int gfp_t;
struct device;
#define _AC(value,suffix) value##suffix
#define ARM_SMCCC_STD_CALL 0U
#define ARM_SMCCC_FAST_CALL 1U
#define ARM_SMCCC_SMC_32 0U
#define ARM_SMCCC_SMC_64 1U
#define ARM_SMCCC_TYPE_SHIFT 31
#define ARM_SMCCC_CALL_CONV_SHIFT 30
#define ARM_SMCCC_OWNER_MASK 0x3f
#define ARM_SMCCC_OWNER_SHIFT 24
#define ARM_SMCCC_FUNC_MASK 0xffff
#define ARM_SMCCC_OWNER_TRUSTED_OS 50
"""

SHIM = r"""
#define GFP_ATOMIC 0
#define GFP_NOIO 1
#define PAGE_SIZE 4096
#define PAGE_ALIGN(value) (((value)+PAGE_SIZE-1)&~((size_t)PAGE_SIZE-1))
#define DMA_TO_DEVICE 1
#define unlikely(condition) (condition)
#define READ_ONCE(value) (value)
#define cpu_to_le32(value) ((uint32_t)(value))
#define cpu_to_le64(value) ((uint64_t)(value))
#define SCM_SMC_N_REG_ARGS 4
#define SCM_SMC_FIRST_EXT_IDX 3
#define SCM_SMC_N_EXT_ARGS 7
#define SCM_SMC_FIRST_REG_IDX 2
#define SCM_SMC_LAST_REG_IDX 5
#define QSEECOM_LISTENER_TRACE_MAX_CALLS 32
typedef int atomic_t;
static bool qseecom_listener_trace;
static atomic_t qseecom_listener_trace_calls;
static bool atomic_add_unless(atomic_t *value, int add, int limit)
{ if (*value==limit) return false; *value+=add; return true; }
struct arm_smccc_args { unsigned long args[8]; };
struct arm_smccc_res { unsigned long a0,a1,a2,a3; };
struct device { int unused; };
struct qtee_shm { void *vaddr; uint64_t paddr; size_t size; };
static struct device device;
static struct arm_smccc_args seen;
static unsigned int smc_calls,trace_records,allocation_calls;
static int local_error;
static unsigned long raw_a0,secure_a1,poison_a2,poison_a3;
static size_t log_length;
static char trace_log[32768];
static void test_pr_info(const char *format, ...)
{
    va_list args; va_start(args,format);
    int count=vsnprintf(trace_log+log_length,sizeof(trace_log)-log_length,format,args);
    va_end(args);
    assert(count>=0 && (size_t)count<sizeof(trace_log)-log_length);
    log_length+=count; trace_records++;
}
#define pr_info test_pr_info
static bool qtee_shmbridge_is_enabled(void)
{ allocation_calls++; assert(!"listener must not request indirect SCM memory"); return true; }
static int qtee_shmbridge_allocate_shm(size_t size,struct qtee_shm *shm)
{ (void)size; (void)shm; assert(!"unexpected indirect allocation"); return -ENOMEM; }
static void qtee_shmbridge_free_shm(struct qtee_shm *shm)
{ (void)shm; assert(!"unexpected indirect cleanup"); }
static void *kzalloc(size_t size,gfp_t flags)
{ (void)size; (void)flags; assert(!"unexpected indirect allocation"); return NULL; }
static void kfree(void *ptr) { (void)ptr; assert(!"unexpected indirect cleanup"); }
static uint64_t dma_map_single(struct device *dev,void *buf,size_t len,int dir)
{ (void)dev; (void)buf; (void)len; (void)dir; assert(!"unexpected indirect DMA"); return 0; }
static bool dma_mapping_error(struct device *dev,uint64_t addr)
{ (void)dev; (void)addr; assert(!"unexpected indirect DMA"); return false; }
static void dma_unmap_single(struct device *dev,uint64_t addr,size_t size,int dir)
{ (void)dev; (void)addr; (void)size; (void)dir; assert(!"unexpected indirect DMA"); }
static int __scm_smc_do(struct device *dev,struct arm_smccc_args *smc,
        struct arm_smccc_res *res,enum qcom_scm_call_type type,bool multi)
{
    assert(dev==&device && type==QCOM_SCM_CALL_NORETRY && !multi);
    assert(!res->a0 && !res->a1 && !res->a2 && !res->a3);
    seen=*smc; smc_calls++;
    res->a0=raw_a0; res->a1=secure_a1; res->a2=poison_a2; res->a3=poison_a3;
    return local_error;
}
static void reset_case(void)
{
    qseecom_listener_trace=false; qseecom_listener_trace_calls=0;
    smc_calls=trace_records=allocation_calls=0; local_error=0;
    raw_a0=secure_a1=0; poison_a2=0xfeedcafe; poison_a3=0xdeadbeef;
    log_length=0; memset(trace_log,0,sizeof(trace_log)); memset(&seen,0,sizeof(seen));
}
"""

CASES = r"""
static struct qcom_scm_desc request(void)
{
    struct qcom_scm_desc desc={.owner=50,.svc=2,.cmd=6,.arginfo=0x83,
        .args={8192,0x100800000ULL,28672,0}};
    return desc;
}
static int call(struct qcom_scm_desc *desc,enum qcom_scm_convention convention,
        struct qcom_scm_res *result)
{
    return __scm_smc_call(&device,desc,convention,result,QCOM_SCM_CALL_NORETRY);
}
int main(int argc,char **argv)
{
    assert(argc==2); reset_case(); struct qcom_scm_desc desc=request();
    struct qcom_scm_res result={0};
    if (!strcmp(argv[1],"arm64-registers")) {
        assert(!call(&desc,SMC_CONVENTION_ARM_64,&result));
        assert(seen.args[0]==0x72000206 && seen.args[1]==0x83);
        assert(seen.args[2]==8192 && seen.args[3]==0x100800000ULL && seen.args[4]==28672);
        assert(!seen.args[5] && !seen.args[6] && !seen.args[7] && !allocation_calls);
        assert(!trace_records && !qseecom_listener_trace_calls);
    } else if (!strcmp(argv[1],"arm32-registers")) {
        desc.args[1]=0xff000000;
        assert(!call(&desc,SMC_CONVENTION_ARM_32,&result));
        assert(seen.args[0]==0x32000206 && seen.args[1]==0x83 && seen.args[3]==desc.args[1]);
        desc.cmd=1; assert(!call(&desc,SMC_CONVENTION_ARM_32,&result));
        assert(seen.args[0]==0x32000201 && !allocation_calls);
    } else if (!strcmp(argv[1],"raw-invalid-address-argument")) {
        const int raws[]={-3,-2,-99}, errors[]={-EINVAL,-EINVAL,-EINVAL};
        for (unsigned int i=0;i<3;i++) {
            reset_case(); qseecom_listener_trace=true; raw_a0=(unsigned long)(long)raws[i];
            secure_a1=0xaabbccdd;
            assert(call(&desc,SMC_CONVENTION_ARM_64,&result)==errors[i] && trace_records==2);
            assert(strstr(trace_log,"local_ret=0 raw_valid=1 raw_a0=0x"));
            assert(strstr(trace_log,"errno=-22 secure_result_valid=0 secure_result=0x0"));
            assert(!strstr(trace_log,"aabbccdd") && !strstr(trace_log,"feedcafe") && !strstr(trace_log,"deadbeef"));
        }
    } else if (!strcmp(argv[1],"raw-other-errors")) {
        const int raws[]={-1,-4,-5,-12}, errors[]={-EIO,-EOPNOTSUPP,-ENOMEM,-EBUSY};
        for (unsigned int i=0;i<4;i++) {
            reset_case(); qseecom_listener_trace=true; raw_a0=(unsigned long)(long)raws[i];
            assert(call(&desc,SMC_CONVENTION_ARM_64,&result)==errors[i] && trace_records==2);
            assert(strstr(trace_log,"raw_valid=1") && strstr(trace_log,"secure_result_valid=0"));
        }
    } else if (!strcmp(argv[1],"local-error")) {
        qseecom_listener_trace=true; local_error=-EINVAL; raw_a0=(unsigned long)-3L;
        assert(call(&desc,SMC_CONVENTION_ARM_64,&result)==-EINVAL && trace_records==2);
        assert(strstr(trace_log,"local_ret=-22 raw_valid=0"));
        assert(!strstr(trace_log,"raw_a0=") && !strstr(trace_log,"secure_result="));
    } else if (!strcmp(argv[1],"successful-secure-status")) {
        qseecom_listener_trace=true; secure_a1=UINT32_MAX;
        assert(!call(&desc,SMC_CONVENTION_ARM_64,&result));
        assert(result.result[0]==UINT32_MAX && result.result[1]==poison_a2 && result.result[2]==poison_a3);
        assert(strstr(trace_log,"secure_result_valid=1 secure_result=0xffffffff"));
        assert(!strstr(trace_log,"feedcafe") && !strstr(trace_log,"deadbeef"));
    } else if (!strcmp(argv[1],"filter-exact-tuple")) {
        qseecom_listener_trace=true;
        for (unsigned int i=0;i<5;i++) {
            desc=request();
            if (i==0) desc.owner=48;
            if (i==1) desc.svc=6;
            if (i==2) desc.cmd=3;
            if (i==3) desc.arginfo=3;
            if (i==4) desc.arginfo=0x183;
            assert(!call(&desc,SMC_CONVENTION_ARM_64,&result));
        }
        assert(!trace_records && !qseecom_listener_trace_calls && smc_calls==5);
        desc=request(); desc.cmd=1;
        assert(!call(&desc,SMC_CONVENTION_ARM_64,&result) && trace_records==2);
    } else if (!strcmp(argv[1],"budget-does-not-change-calls")) {
        qseecom_listener_trace=true;
        for (unsigned int i=0;i<40;i++) assert(!call(&desc,SMC_CONVENTION_ARM_64,&result));
        assert(smc_calls==40 && trace_records==64 && qseecom_listener_trace_calls==32);
        assert(!allocation_calls);
    } else assert(!"unknown case");
    puts("ok"); return 0;
}
"""


class QseecomListenerSmcTraceTests(NativeTest, unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        source = (KERNEL / "drivers/firmware/qcom_scm-smc.c").read_text()
        header = without_includes((KERNEL / "drivers/firmware/qcom_scm.h").read_text())
        smccc = (KERNEL / "include/linux/arm-smccc.h").read_text()
        macro = re.search(r"^#define ARM_SMCCC_CALL_VAL[\s\S]*?(?=\n\n)", smccc, re.M)
        if macro is None:
            raise AssertionError("production SMCCC call macro missing")
        body = production_function(source, "static bool qseecom_listener_trace_take(")
        body += production_function(source, "int __scm_smc_call(")
        cls.compile(PREFIX + header + macro[0] + "\n" + SHIM + body + CASES,
                    "liuqin-qsee-smc-trace-")

    def test_arm64_listener_registers_have_exact_fnid_arginfo_and_no_indirect_dma(self): self.check("arm64-registers")
    def test_arm32_listener_fnids_preserve_calling_convention(self): self.check("arm32-registers")
    def test_raw_address_argument_and_unknown_errors_are_not_collapsed_in_trace(self): self.check("raw-invalid-address-argument")
    def test_raw_io_unsupported_allocation_and_busy_errno_mapping_is_preserved(self): self.check("raw-other-errors")
    def test_local_waitq_error_is_not_claimed_as_valid_final_smc_status(self): self.check("local-error")
    def test_secure_status_is_valid_only_after_transport_success_and_never_logs_return_data(self): self.check("successful-secure-status")
    def test_trace_only_accepts_exact_public_listener_register_tuple(self): self.check("filter-exact-tuple")
    def test_trace_has_atomic_32_call_budget_without_limiting_real_smc_calls(self): self.check("budget-does-not-change-calls")


if __name__ == "__main__":
    unittest.main()
