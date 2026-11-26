#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-only
"""Production listener registration/SCM contract; synthetic host buffers only.

The exporter and final SCM transport are mocks. Wire selection, QSEECom SCM
descriptors, raw error remapping and reply bounds are production C definitions.
No SMC, keys, device node, Android property or filesystem gate is accessed.
"""
import unittest

from qseecom_test_support import (
    DRIVER, KERNEL, NativeTest, production_function, wire_headers, without_includes,
)

TYPES = r"""
typedef uint32_t u32;
typedef uint64_t u64;
typedef int64_t s64;
typedef uint64_t phys_addr_t;
struct device;
#define __packed __attribute__((packed))
#define CONFIG_QCOM_SCM 1
"""

SHIM = r"""
#include <assert.h>
#include <limits.h>
#include <stdio.h>
#include <stdlib.h>
#include <stdarg.h>
#define QSEE_VERSION_40 0x1000000
#define QSEECOM_SCM_EBUSY_WAIT_MS 30
#define QSEECOM_SCM_EBUSY_MAX_RETRY 67
#define QSEE_RESULT_FAIL_APP_BUSY 315
#define U32_MAX UINT32_MAX
#define U64_MAX UINT64_MAX
#define PAGE_SIZE 4096
#define PAGE_ALIGN(size) (((size) + PAGE_SIZE - 1) & ~((size_t)PAGE_SIZE - 1))
#define SHA256_DIGEST_LENGTH 32
#define SCM_SAVE_PARTITION_HASH_ID 1
#define EPROBE_DEFER 517
#define pr_err(...) ((void)0)
#define pr_debug(...) ((void)0)
#define pr_warn(...) ((void)0)
#define READ_ONCE(value) (value)
#define QSEECOM_LISTENER_TRACE_MAX_REQUESTS 32
typedef int atomic_t;
static bool listener_trace;
static atomic_t listener_trace_requests;
static bool atomic_add_unless(atomic_t *value, int add, int limit)
{ if (*value==limit) return false; *value+=add; return true; }
static char trace_log[32768];
static size_t trace_length;
static unsigned int trace_records;
static void test_pr_info(const char *format, ...)
{
    va_list args; va_start(args,format);
    int count=vsnprintf(trace_log+trace_length,sizeof(trace_log)-trace_length,format,args);
    va_end(args);
    assert(count>=0 && (size_t)count<sizeof(trace_log)-trace_length);
    trace_length+=count; trace_records++;
}
#define pr_info test_pr_info
#define MAKE_NULL(sgt,attach,buf) do { (sgt)=NULL; (attach)=NULL; (buf)=NULL; } while (0)
struct device { int unused; };
struct qcom_scm { struct device *dev; };
struct qtee_shm { void *vaddr; phys_addr_t paddr; size_t size; };
struct dma_buf { size_t size; int refs; };
struct dma_buf_attachment { int unused; };
struct scatterlist { phys_addr_t physical; unsigned int length; };
struct sg_table { struct scatterlist *sgl; unsigned int nents, orig_nents; };
struct qseecom_dev_handle { int unused; };
struct qseecom_registered_listener_list {
    struct qseecom_register_listener_req svc;
    void *user_virt_sb_base;
    struct dma_buf *dmabuf;
    struct dma_buf_attachment *attach;
    struct sg_table *sgt;
    unsigned char *sb_virt;
    phys_addr_t sb_phys;
    size_t sb_length;
};
struct mutex { bool held; };
static struct mutex app_access_lock, listener_access_lock = { true };
static void mutex_lock(struct mutex *lock) { assert(!lock->held); lock->held=true; }
static void mutex_unlock(struct mutex *lock) { assert(lock->held); lock->held=false; }
static int delays;
static void msleep(unsigned int ms) { assert(ms==30 && !app_access_lock.held); delays++; }
static struct { unsigned int qsee_version; bool smcinvoke_support; } qseecom;
static struct device device;
static struct qcom_scm scm = { &device };
static struct qcom_scm *__scm = &scm;
static unsigned char shared[32768];
static struct dma_buf buffer;
static struct dma_buf_attachment attachment;
static struct scatterlist entry;
static struct sg_table table;
static int maps, unmaps, transport_calls, map_error;
static int raw_status, first_raw_status;
static u64 secure_status;
static struct qcom_scm_desc seen[70];
static size_t allocated;
static phys_addr_t physical;
static char *__qseecom_alloc_tzbuf(uint32_t size, phys_addr_t *pa, struct qtee_shm *shm)
{ (void)size; (void)pa; (void)shm; assert(!"unexpected indirect SCM allocation"); return NULL; }
static void __qseecom_free_tzbuf(struct qtee_shm *shm)
{ (void)shm; assert(!"unexpected indirect SCM allocation"); }
static void qtee_shmbridge_flush_shm_buf(struct qtee_shm *shm)
{ (void)shm; assert(!"unexpected indirect SCM allocation"); }
static size_t test_strlcpy(char *dst, const char *src, size_t size)
{ size_t len=strlen(src); if (size) { size_t n=len<size-1?len:size-1; memcpy(dst,src,n); dst[n]=0; } return len; }
#define strlcpy test_strlcpy
static void __qseecom_reentrancy_check_if_no_app_blocked(u32 id)
{ assert(id && app_access_lock.held); }
static int qseecom_vaddr_map(int fd, phys_addr_t *pa, void **va,
        struct sg_table **sgt, struct dma_buf_attachment **attach,
        size_t *length, struct dma_buf **buf)
{
    assert(fd==7 && listener_access_lock.held && !app_access_lock.held);
    if (map_error) return map_error;
    maps++; buffer=(struct dma_buf){allocated,2};
    entry=(struct scatterlist){physical,(unsigned int)allocated};
    table=(struct sg_table){&entry,1,1};
    *pa=physical; *va=shared; *sgt=&table; *attach=&attachment; *length=allocated; *buf=&buffer;
    return 0;
}
static void qseecom_vaddr_unmap(void *va, struct sg_table *sgt,
        struct dma_buf_attachment *attach, struct dma_buf *buf)
{
    assert(listener_access_lock.held && !app_access_lock.held);
    assert(va==shared && sgt==&table && attach==&attachment && buf==&buffer && buffer.refs==2);
    unmaps++; buffer.refs--;
}
static int transport(struct device *dev, const struct qcom_scm_desc *desc,
        struct qcom_scm_res *res)
{
    assert(dev==&device && app_access_lock.held && !listener_access_lock.held);
    assert(!res->result[0] && !res->result[1] && !res->result[2]);
    assert(transport_calls<70 && buffer.refs==2); seen[transport_calls]=*desc;
    int raw=transport_calls++==0?first_raw_status:raw_status;
    /* Poisoned secure values on transport failure must not become success. */
    res->result[0]=secure_status; res->result[1]=QSEOS_LISTENER_ID; res->result[2]=0x2000;
    return raw?qcom_scm_remap_error(raw):0;
}
static int qcom_scm_call(struct device *dev, const struct qcom_scm_desc *desc,
        struct qcom_scm_res *res) { return transport(dev,desc,res); }
static int qcom_scm_call_noretry(struct device *dev, const struct qcom_scm_desc *desc,
        struct qcom_scm_res *res) { return transport(dev,desc,res); }
static void reset_case(size_t bytes)
{
    assert(!app_access_lock.held && listener_access_lock.held);
    maps=unmaps=transport_calls=map_error=delays=raw_status=first_raw_status=0;
    secure_status=QSEOS_RESULT_SUCCESS;
    qseecom.qsee_version=0x1402000; qseecom.smcinvoke_support=false;
    listener_trace=false; listener_trace_requests=0;
    trace_length=trace_records=0; memset(trace_log,0,sizeof(trace_log));
    allocated=PAGE_ALIGN(bytes); physical=0x100800000ULL;
    memset(seen,0,sizeof(seen));
}
"""

CASES = r"""
static struct qseecom_registered_listener_list registration(u32 id, u32 bytes)
{
    struct qseecom_registered_listener_list svc={0};
    svc.svc=(struct qseecom_register_listener_req){.listener_id=id,.ifd_data_fd=7,
        .virt_sb_base=(void *)0x10000000,.sb_size=bytes};
    svc.user_virt_sb_base=svc.svc.virt_sb_base; svc.sb_length=bytes;
    return svc;
}
static int submit(struct qseecom_registered_listener_list *svc)
{
    struct qseecom_dev_handle handle={0};
    return __qseecom_set_sb_memory(svc,&handle,&svc->svc);
}
static void check_descriptor(unsigned int index, u32 command, u32 id)
{
    const struct qcom_scm_desc *desc=&seen[index];
    assert(desc->owner==50 && desc->svc==2 && desc->cmd==command);
    assert(desc->arginfo==0x83 && desc->args[0]==id && desc->args[1]==physical);
    assert(desc->args[2]==allocated && !desc->multicall_allowed);
    for (unsigned int i=3;i<MAX_QCOM_SCM_ARGS;i++) assert(!desc->args[i]);
}
int main(int argc, char **argv)
{
    assert(argc==2); reset_case(500);
    struct qseecom_registered_listener_list svc=registration(0x9000,500);
    if (!strcmp(argv[1],"observed-unaligned-sizes")) {
        const u32 ids[]={8192,36864,49152,45056}, sizes[]={25600,500,25600,1024};
        for (unsigned int i=0;i<4;i++) {
            reset_case(sizes[i]); svc=registration(ids[i],sizes[i]);
            assert(!submit(&svc)); check_descriptor(0,6,ids[i]);
            assert(svc.sb_length==sizes[i] && transport_calls==1 && !unmaps);
            qseecom_vaddr_unmap(svc.sb_virt,svc.sgt,svc.attach,svc.dmabuf);
        }
    } else if (!strcmp(argv[1],"larger-exported-allocation")) {
        allocated=32768;
        assert(!submit(&svc)); check_descriptor(0,6,0x9000);
        assert(svc.sb_length==500); qseecom_vaddr_unmap(svc.sb_virt,svc.sgt,svc.attach,svc.dmabuf);
    } else if (!strcmp(argv[1],"aligned-request")) {
        reset_case(4096); svc=registration(0x9000,4096);
        assert(!submit(&svc)); check_descriptor(0,6,0x9000);
        assert(qseecom.smcinvoke_support && svc.sb_length==4096);
        qseecom_vaddr_unmap(svc.sb_virt,svc.sgt,svc.attach,svc.dmabuf);
    } else if (!strcmp(argv[1],"fallback-eio-only")) {
        reset_case(4096); svc=registration(0x9000,4096); first_raw_status=-1;
        assert(!submit(&svc) && transport_calls==2 && !qseecom.smcinvoke_support);
        check_descriptor(0,6,0x9000); check_descriptor(1,1,0x9000);
        assert(!memcmp(seen[0].args,seen[1].args,sizeof(seen[0].args)));
        qseecom_vaddr_unmap(svc.sb_virt,svc.sgt,svc.attach,svc.dmabuf);
    } else if (!strcmp(argv[1],"no-invalid-fallback")) {
        const int raw[]={-2,-3,-4,-99}, expected[]={-EINVAL,-EINVAL,-EOPNOTSUPP,-EINVAL};
        for (unsigned int i=0;i<4;i++) {
            reset_case(4096); svc=registration(0x9000,4096); first_raw_status=raw[i];
            assert(submit(&svc)==expected[i] && transport_calls==1 && unmaps==1);
            assert(!svc.dmabuf && !svc.sgt && !svc.attach); check_descriptor(0,6,0x9000);
        }
    } else if (!strcmp(argv[1],"secure-failure")) {
        reset_case(4096); svc=registration(0x9000,4096); secure_status=QSEOS_RESULT_FAILURE;
        assert(submit(&svc)==-EPERM && transport_calls==1 && unmaps==1 && !svc.dmabuf);
    } else if (!strcmp(argv[1],"legacy-address-width")) {
        reset_case(4096); svc=registration(0x9000,4096);
        qseecom.qsee_version=QSEE_VERSION_40-1; physical=0xfffff000ULL;
        assert(!submit(&svc)); check_descriptor(0,6,0x9000);
        qseecom_vaddr_unmap(svc.sb_virt,svc.sgt,svc.attach,svc.dmabuf);
        reset_case(500); svc=registration(0x9000,500);
        qseecom.qsee_version=QSEE_VERSION_40-1; physical=UINT32_MAX-1023ULL;
        assert(submit(&svc)==-EINVAL && !transport_calls && unmaps==1);
    } else if (!strcmp(argv[1],"request-exceeds-allocation")) {
        svc.svc.sb_size=4097; svc.sb_length=4097;
        assert(submit(&svc)==-EINVAL && !transport_calls && unmaps==1);
    } else if (!strcmp(argv[1],"map-error")) {
        map_error=-EACCES;
        assert(submit(&svc)==-EACCES && !maps && !transport_calls && !unmaps);
    } else if (!strcmp(argv[1],"reply-user-bounds")) {
        assert(!submit(&svc));
        struct qseecom_dev_handle handle={0};
        struct qseecom_send_modfd_listener_resp resp={.resp_buf_ptr=svc.user_virt_sb_base,.resp_len=500};
        assert(!__validate_send_modfd_resp_inputs(&handle,&resp,&svc));
        resp.resp_len=501;
        assert(__validate_send_modfd_resp_inputs(&handle,&resp,&svc)==-EINVAL);
        resp.resp_len=1; resp.resp_buf_ptr=(void *)((uintptr_t)svc.user_virt_sb_base+500);
        assert(__validate_send_modfd_resp_inputs(&handle,&resp,&svc)==-EINVAL);
        assert(svc.sb_length==500); qseecom_vaddr_unmap(svc.sb_virt,svc.sgt,svc.attach,svc.dmabuf);
    } else if (!strcmp(argv[1],"trace-opt-in")) {
        assert(!submit(&svc) && !trace_records && !listener_trace_requests);
        qseecom_vaddr_unmap(svc.sb_virt,svc.sgt,svc.attach,svc.dmabuf);
        reset_case(500);
        svc=registration(0x9000,500); listener_trace=true; first_raw_status=-3;
        assert(submit(&svc)==-EINVAL && trace_records==2 && listener_trace_requests==1);
        assert(strstr(trace_log,"user_bytes=500 mapped_bytes=4096"));
        assert(strstr(trace_log,"errno=-22 secure_result_valid=0 secure_result=0x0"));
        assert(!strstr(trace_log,"virt_sb_base") && !strstr(trace_log,"resp_type"));
    } else if (!strcmp(argv[1],"trace-budget")) {
        reset_case(4096); listener_trace=true;
        for (unsigned int i=0;i<40;i++) {
            svc=registration(0x9000,4096); assert(!submit(&svc));
            qseecom_vaddr_unmap(svc.sb_virt,svc.sgt,svc.attach,svc.dmabuf);
        }
        assert(listener_trace_requests==32 && trace_records==64);
        assert(maps==40 && unmaps==40 && transport_calls==40);
    } else if (!strcmp(argv[1],"wire-layout")) {
        assert(sizeof(struct qseecom_register_listener_ireq)==16);
        assert(sizeof(struct qseecom_register_listener_64bit_ireq)==20);
        assert(offsetof(struct qseecom_register_listener_64bit_ireq,sb_ptr)==8);
        assert(offsetof(struct qseecom_register_listener_64bit_ireq,sb_len)==16);
        assert(TZ_OS_REGISTER_LISTENER_SMCINVOKE_ID==0x32000206);
        assert(TZ_OS_REGISTER_LISTENER_ID==0x32000201);
        assert(TZ_OS_REGISTER_LISTENER_ID_PARAM_ID==0x83);
    } else assert(!"unknown case");
    puts("ok"); return 0;
}
"""


class QseecomListenerRegistrationTests(NativeTest, unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        driver = (DRIVER / "qseecom.c").read_text()
        scm = (KERNEL / "drivers/firmware/qcom_scm.c").read_text()
        headers = wire_headers() + TYPES
        for name in ("include/soc/qcom/qseecomi.h", "include/soc/qcom/qseecom_scm.h",
                     "drivers/firmware/qcom_scm.h"):
            headers += without_includes((KERNEL / name).read_text())
        body = production_function(scm, "int qcom_scm_qseecom_call(")
        for signature in ("static int __qseecom_scm_call2_locked(",
                          "static int qseecom_scm_call2(", "static int qseecom_scm_call(",
                          "static int __qseecom_set_sb_memory(",
                          "static int __validate_send_modfd_resp_inputs("):
            body += production_function(driver, signature)
        cls.compile(headers + SHIM + body + CASES, "liuqin-qsee-registration-")

    def test_observed_non_page_sizes_pass_actual_exported_allocation_to_tz(self): self.check("observed-unaligned-sizes")
    def test_exporter_length_is_used_not_guessed_page_rounding(self): self.check("larger-exported-allocation")
    def test_aligned_request_retains_descriptor_and_only_one_call(self): self.check("aligned-request")
    def test_legacy_fallback_requires_stock_eio_and_keeps_all_arguments(self): self.check("fallback-eio-only")
    def test_invalid_address_argument_unknown_and_unsupported_do_not_expand_fallback(self): self.check("no-invalid-fallback")
    def test_secure_failure_is_not_listener_success(self): self.check("secure-failure")
    def test_legacy_scm_checks_entire_exported_range_without_truncation(self): self.check("legacy-address-width")
    def test_oversize_user_request_rejected_before_scm(self): self.check("request-exceeds-allocation")
    def test_map_errno_is_preserved_without_scm_or_fake_cleanup(self): self.check("map-error")
    def test_tz_allocation_does_not_expand_userspace_reply_bounds(self): self.check("reply-user-bounds")
    def test_existing_wire_layout_and_smcinvoke_legacy_ids_are_unchanged(self): self.check("wire-layout")
    def test_registration_trace_is_off_by_default_and_masks_invalid_secure_results(self): self.check("trace-opt-in")
    def test_registration_trace_budget_does_not_limit_or_change_real_calls(self): self.check("trace-budget")


if __name__ == "__main__":
    unittest.main()
