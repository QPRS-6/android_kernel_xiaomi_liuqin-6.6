#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0
"""Exercise production ICE/HWKM code with fake MMIO, TME and SCM under sanitizers.

All key bytes and registers are synthetic. No device, real firmware, block
device, persistent key or filesystem encryption operation is performed.
"""
import os
from pathlib import Path
import shlex
import subprocess
import tempfile
import unittest

from test_geni_binding import function_source

KERNEL = Path(__file__).resolve().parents[3]

SHIM = r"""
#include <assert.h>
#include <errno.h>
#include <stdbool.h>
#include <stddef.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
typedef uint8_t u8;
typedef uint32_t u32;
typedef uint32_t __le32;
typedef uint64_t resource_size_t;
#define container_of(ptr, type, member) ((type *)((char *)(ptr) - offsetof(type, member)))
#define module_param_named(...) /* No real module parameters in this host test. */
#define MODULE_PARM_DESC(...) /* No real module metadata. */
#define __iomem
#define BIT(n) (1U << (n))
#define GENMASK(h, l) ((~0U << (l)) & (~0U >> (31 - (h))))
#define FIELD_GET(mask, value) (((value) & (mask)) >> __builtin_ctz(mask))
#define ARRAY_SIZE(a) (sizeof(a) / sizeof((a)[0]))
#define IS_ENABLED(value) (value)
#define CONFIG_SCSI_UFS_CRYPTO_QTI 1
#define CONFIG_MMC_CRYPTO_QTI 0
#define CONFIG_MSM_TMECOM_QMP 1
#define dev_info(...) ((void)0)
#define dev_dbg(...) ((void)0)
#define dev_warn(...) ((void)0)
#define dev_err(...) ((void)0)
#define dev_err_ratelimited(...) ((void)0)
#define pr_err(...) ((void)0)
#define liuqin_probe_trace false
#define liuqin_probe_enter(...) ((void)0)
#define liuqin_probe_return(...) ((void)0)
#define liuqin_probe_return_void(...) ((void)0)
#define wmb() ((void)0)
#define le32_to_cpu(x) (x)
#define memzero_explicit(p, n) memset((p), 0, (n))
#define __cpu_to_be32s(p) (*(p) = __builtin_bswap32(*(p)))
enum { QCOM_ICE_CRYPTO_ALG_AES_XTS = 0, QCOM_ICE_CRYPTO_KEY_SIZE_256 = 3,
       QCOM_ICE_CRYPTO_KEY_SIZE_WRAPPED = 5, QCOM_SCM_ICE_CIPHER_AES_256_XTS = 3,
       BLK_CRYPTO_KEY_TYPE_STANDARD = 1, BLK_CRYPTO_KEY_TYPE_HW_WRAPPED = 2 };
struct device { int unused; };
struct clk { int unused; };
struct device_link { int unused; };
struct blk_crypto_key {
    struct { unsigned int key_type; } crypto_cfg;
    unsigned int size;
    u8 raw[128];
};
struct qtee_shm { void *vaddr; uintptr_t paddr; size_t size; };
struct tme_ext_err_info { unsigned int unused; };
static u8 mmio[0x19000];
static unsigned int reads, writes, clock_enables, clock_disables, sleeps;
static unsigned int allocs, frees, flushes, scm_calls, evicts, broadcasts;
static int scm_error, poll_error, clock_error, broadcast_error, v1_error, v1_evict_error;
static unsigned int transient_broadcasts, seen_slot;
static bool latch_transport_key = true;
static u32 write_values[64];
static size_t write_offsets[64];
static u32 readl(const void *address)
{
    uintptr_t p = (uintptr_t)address;
    assert(p >= (uintptr_t)mmio && p + 4 <= (uintptr_t)mmio + sizeof(mmio));
    reads++;
    u32 value;
    memcpy(&value, address, sizeof(value));
    return value;
}
static void writel(u32 value, void *address)
{
    assert(writes < ARRAY_SIZE(write_values));
    uintptr_t p = (uintptr_t)address;
    assert(p >= (uintptr_t)mmio && p + 4 <= (uintptr_t)mmio + sizeof(mmio));
    write_values[writes] = value;
    write_offsets[writes++] = p - (uintptr_t)mmio;
    memcpy(address, &value, sizeof(value));
}
#define readl_poll_timeout(address, value, condition, interval, timeout) \
    ({ (value) = readl(address); poll_error ? poll_error : ((condition) ? 0 : -ETIMEDOUT); })
static void udelay(unsigned int usec) { (void)usec; }
static void usleep_range(unsigned int lo, unsigned int hi)
{ assert(lo == 8000 && hi == 12000); sleeps++; }
static int clk_prepare_enable(struct clk *clk)
{ assert(clk); clock_enables++; return clock_error; }
static void clk_disable_unprepare(struct clk *clk)
{ assert(clk); clock_disables++; }
static int qtee_shmbridge_allocate_shm(size_t size, struct qtee_shm *shm)
{
    assert(size && size <= 128);
    shm->vaddr = malloc(size); assert(shm->vaddr);
    shm->paddr = (uintptr_t)shm->vaddr; shm->size = size; allocs++;
    return 0;
}
static void qtee_shmbridge_flush_shm_buf(struct qtee_shm *shm)
{ assert(shm->vaddr); flushes++; }
static void qtee_shmbridge_inv_shm_buf(struct qtee_shm *shm) { assert(shm->vaddr); }
static void qtee_shmbridge_free_shm(struct qtee_shm *shm)
{ free(shm->vaddr); shm->vaddr = NULL; frees++; }
static int qcom_scm_config_set_ice_key(u32 slot, uintptr_t address, size_t size,
                                      u32 cipher, unsigned int unit, unsigned int ce)
{
    assert(address && size == 100 && !cipher && !unit && !ce);
    seen_slot = slot; scm_calls++; return scm_error;
}
static int qcom_scm_clear_ice_key(u32 slot, unsigned int ce)
{ assert(!ce); seen_slot = slot; evicts++; return scm_error; }
static int qcom_scm_ice_set_key(u32 slot, const u8 *key, u32 size,
                               unsigned int cipher, u32 unit)
{ assert(key && size == 64 && cipher == 3 && unit == 8); seen_slot = slot; scm_calls++; return scm_error; }
static int tme_hwkm_master_broadcast_transportkey(struct tme_ext_err_info *info)
{
    assert(info); broadcasts++;
    if (broadcasts <= transient_broadcasts) return -EAGAIN;
    if (broadcast_error) return broadcast_error;
    if (latch_transport_key) {
        u32 status = 0x100;
        memcpy(mmio + 0x8000 + 0x1020, &status, 4);
    }
    return 0;
}
static int qcom_hwkm_program_key(void *base, const struct blk_crypto_key *key,
                                int slot, u8 unit, unsigned int cipher)
{ assert(base && key && unit == 8 && cipher == 3); seen_slot = slot; scm_calls++; return v1_error; }
static int qcom_hwkm_invalidate_key(unsigned int slot)
{ seen_slot = slot; evicts++; return v1_evict_error; }
"""

CASES = r"""
static void set_register(size_t offset, u32 value)
{ assert(offset + 4 <= sizeof(mmio)); memcpy(mmio + offset, &value, 4); }
static void assert_no_requests(void)
{ assert(!reads && !writes && !allocs && !scm_calls && !evicts && !broadcasts); }
int main(int argc, char **argv)
{
    assert(argc == 2);
    struct device dev = {0}; struct clk clk = {0};
    struct qcom_ice_mmio storage = { .ice = { .dev = &dev, .base = mmio, .core_clk = &clk,
                                             .use_hwkm = true, .hwkm_version = 2,
                                             .hwkm_init_complete = true },
                                    .hwkm_base = mmio + QCOM_ICE_HWKM_REG_OFFSET,
                                    .ice_size = 0x8000 };
    struct qcom_ice *ice = &storage.ice;
    struct blk_crypto_key key = { .crypto_cfg.key_type = BLK_CRYPTO_KEY_TYPE_HW_WRAPPED,
                                  .size = 100 };
    memset(key.raw, 0xa5, key.size);
    set_register(QCOM_ICE_REG_VERSION, 0x03020001);
    set_register(QCOM_ICE_HWKM_REG_OFFSET + QTI_HWKM_ICE_RG_IPCAT_VERSION, 0x02000000);
    set_register(QCOM_ICE_HWKM_REG_OFFSET + QCOM_ICE_REG_HWKM_TZ_KM_STATUS, 0x287);
    set_register(QCOM_ICE_HWKM_REG_OFFSET + QCOM_ICE_REG_HWKM_TPKEY_RECEIVE_STATUS, 0x100);
    int ret;
    if (!strcmp(argv[1], "wrong-key-type")) {
        key.crypto_cfg.key_type = BLK_CRYPTO_KEY_TYPE_STANDARD; key.size = 64;
        ret = qcom_ice_program_key_hwkm(ice, 0, QCOM_ICE_CRYPTO_KEY_SIZE_WRAPPED, &key, 8, 3);
        assert(ret == -EINVAL); assert_no_requests();
    } else if (!strcmp(argv[1], "wrong-api-size")) {
        ret = qcom_ice_program_key_hwkm(ice, 0, QCOM_ICE_CRYPTO_KEY_SIZE_256, &key, 8, 3);
        assert(ret == -EINVAL); assert_no_requests();
    } else if (!strcmp(argv[1], "hwkm-not-ready")) {
        ice->hwkm_init_complete = false;
        ret = qcom_ice_program_key_hwkm(ice, 0, QCOM_ICE_CRYPTO_KEY_SIZE_WRAPPED, &key, 8, 3);
        assert(ret == -EINVAL); assert_no_requests();
    } else if (!strcmp(argv[1], "hwkm-bist-error")) {
        set_register(QCOM_ICE_HWKM_REG_OFFSET + QCOM_ICE_REG_HWKM_TZ_KM_STATUS, 0);
        ret = qcom_ice_wait_bist_status(ice);
        assert(ret == -EIO && ice->use_hwkm && !writes);
    } else if (!strcmp(argv[1], "suspend-state")) {
        assert(!qcom_ice_suspend(ice));
        assert(!ice->hwkm_init_complete && !clock_disables);
    } else if (!strcmp(argv[1], "resume-timeout")) {
        ice->handle_clks = true; poll_error = -ETIMEDOUT;
        ret = qcom_ice_resume(ice);
        assert(ret == -ETIMEDOUT && !ice->hwkm_init_complete);
        assert(clock_enables == 1 && clock_disables == 1);
    } else if (!strcmp(argv[1], "raw-while-hwkm")) {
        ret = qcom_ice_program_key(ice, 0, QCOM_ICE_CRYPTO_KEY_SIZE_256, key.raw, 8, 3);
        assert(ret == -EINVAL); assert_no_requests();
    } else if (!strcmp(argv[1], "transport-retry-bound")) {
        broadcast_error = -ENODEV;
        ret = qcom_ice_set_tpkey(ice);
        assert(ret == -ENODEV);
        assert(broadcasts == QCOM_ICE_HWKM_TPKEY_MAX_RETRIES + 1);
        assert(sleeps == QCOM_ICE_HWKM_TPKEY_MAX_RETRIES);
        assert(!(readl(mmio + QCOM_ICE_HWKM_REG_OFFSET + QCOM_ICE_REG_HWKM_TPKEY_RECEIVE_CTL) & BIT(8)));
        assert(!scm_calls && !allocs);
    } else if (!strcmp(argv[1], "transport-not-latched")) {
        latch_transport_key = false;
        set_register(QCOM_ICE_HWKM_REG_OFFSET + QCOM_ICE_REG_HWKM_TPKEY_RECEIVE_STATUS, 0);
        assert(qcom_ice_set_tpkey(ice) == -EINVAL && broadcasts == 1);
        assert(!(readl(mmio + QCOM_ICE_HWKM_REG_OFFSET + QCOM_ICE_REG_HWKM_TPKEY_RECEIVE_CTL) & BIT(8)));
    } else if (!strcmp(argv[1], "transport-recovered")) {
        transient_broadcasts = 3;
        assert(qcom_ice_set_tpkey(ice) == 0 && broadcasts == 4 && sleeps == 3);
    } else if (!strcmp(argv[1], "slot-versions")) {
        assert(translate_hwkm_slot(ice, 0) == 10);
        assert(translate_hwkm_slot(ice, 31) == 72);
        set_register(QCOM_ICE_HWKM_REG_OFFSET + QTI_HWKM_ICE_RG_IPCAT_VERSION, 0x02010000);
        assert(translate_hwkm_slot(ice, 31) == 62);
        ice->hwkm_version = 1;
        assert(translate_hwkm_slot(ice, 31) == 31);
        ice->use_hwkm = false;
        assert(translate_hwkm_slot(ice, 31) == 31);
    } else if (!strcmp(argv[1], "program-and-evict")) {
        assert(qcom_ice_program_key_hwkm(ice, 0, QCOM_ICE_CRYPTO_KEY_SIZE_WRAPPED, &key, 8, 4) == 0);
        assert(seen_slot == 18 && scm_calls == 1 && allocs == frees && flushes == 1);
        assert(writes == 2 && write_values[0] == 0 && write_values[1] == 0x80000308U);
        assert(write_offsets[0] == QCOM_ICE_LUT_KEYS_CRYPTOCFG_R16 + 4 * QCOM_ICE_LUT_KEYS_CRYPTOCFG_OFFSET);
        assert(qcom_ice_evict_key(ice, 4) == 0 && evicts == 1 && seen_slot == 18);
    } else if (!strcmp(argv[1], "program-failed")) {
        scm_error = -EIO;
        assert(qcom_ice_program_key_hwkm(ice, 0, QCOM_ICE_CRYPTO_KEY_SIZE_WRAPPED, &key, 8, 4) == -EIO);
        assert(writes == 1 && !write_values[0] && allocs == 1 && frees == 1);
    } else if (!strcmp(argv[1], "initial-clear")) {
        ice->hwkm_init_complete = false;
        assert(qcom_ice_evict_key(ice, 4) == 0); assert_no_requests();
        ice->hwkm_init_complete = true;
        scm_error = -EIO;
        assert(qcom_ice_evict_key(ice, 4) == -EIO && evicts == 1 && seen_slot == 18);
    } else if (!strcmp(argv[1], "v1-program-error")) {
        ice->hwkm_version = 1; key.size = 68; v1_error = -EIO;
        assert(qcom_ice_program_key_hwkm(ice, 0, QCOM_ICE_CRYPTO_KEY_SIZE_WRAPPED, &key, 8, 4) == -EIO);
        assert(scm_calls == 1 && evicts == 1);
    } else if (!strcmp(argv[1], "v1-program-ok")) {
        ice->hwkm_version = 1; key.size = 68;
        assert(qcom_ice_program_key_hwkm(ice, 0, QCOM_ICE_CRYPTO_KEY_SIZE_WRAPPED, &key, 8, 4) == 0);
        assert(scm_calls == 1 && !evicts);
    } else if (!strcmp(argv[1], "invalid-size")) {
        key.size = 0;
        assert(qcom_ice_program_key_hwkm(ice, 0, 5, &key, 8, 3) == -EINVAL);
        key.size = sizeof(key.raw) + 1;
        assert(qcom_ice_program_key_hwkm(ice, 0, 5, &key, 8, 3) == -EINVAL);
        key.size = 68;
        assert(qcom_ice_program_key_hwkm(ice, 0, 5, &key, 8, 3) == -EINVAL);
        assert(qcom_ice_program_key_hwkm(ice, 0, 5, NULL, 8, 3) == -EINVAL);
        assert_no_requests();
    } else if (!strcmp(argv[1], "invalid-unit")) {
        assert(qcom_ice_program_key_hwkm(ice, 0, 5, &key, 0, 3) == -EINVAL);
        assert(qcom_ice_program_key_hwkm(ice, 0, 5, &key, 3, 3) == -EINVAL);
        assert_no_requests();
    } else if (!strcmp(argv[1], "invalid-slot")) {
        const int slots[] = { -1, 128, 2147483647 };
        for (unsigned int i = 0; i < ARRAY_SIZE(slots); i++) {
            assert(qcom_ice_program_key_hwkm(ice, 0, 5, &key, 8, slots[i]) == -EINVAL);
            assert(qcom_ice_evict_key(ice, slots[i]) == -EINVAL);
        }
        assert_no_requests();
    } else if (!strcmp(argv[1], "split-noncontiguous")) {
        storage.hwkm_base = mmio + 0x12000;
        set_register(0x12000 + QCOM_ICE_REG_HWKM_TZ_KM_STATUS, 0x287);
        assert(qcom_ice_enable(ice) == 0 && ice->hwkm_init_complete);
        assert(writes == 10);
        assert(write_offsets[3] == 0x12000 + QCOM_ICE_REG_HWKM_TZ_KM_CTL);
        assert(write_offsets[4] == 0x12000 + QCOM_ICE_REG_HWKM_BANK0_BBAC_0);
        assert(write_offsets[9] == 0x12000 + QCOM_ICE_REG_HWKM_BANK0_BANKN_IRQ_STATUS);
        for (unsigned int i = 3; i < writes; i++) assert(write_offsets[i] >= 0x12000);
    } else if (!strcmp(argv[1], "transport-positive-error")) {
        broadcast_error = 1;
        assert(qcom_ice_set_tpkey(ice) == -EIO && broadcasts == 1);
        assert(!(readl(mmio + QCOM_ICE_HWKM_REG_OFFSET + QCOM_ICE_REG_HWKM_TPKEY_RECEIVE_CTL) & BIT(8)));
    } else if (!strcmp(argv[1], "transport-bit-status")) {
        set_register(QCOM_ICE_HWKM_REG_OFFSET + QCOM_ICE_REG_HWKM_TPKEY_RECEIVE_STATUS, 0x300);
        assert(qcom_ice_is_tpkey_set(ice));
        set_register(QCOM_ICE_HWKM_REG_OFFSET + QCOM_ICE_REG_HWKM_TPKEY_RECEIVE_STATUS, 0x200);
        assert(!qcom_ice_is_tpkey_set(ice));
    } else if (!strcmp(argv[1], "enable-failure")) {
        set_register(QCOM_ICE_HWKM_REG_OFFSET + QCOM_ICE_REG_HWKM_TZ_KM_STATUS, 0);
        assert(qcom_ice_enable(ice) == -EIO && !ice->hwkm_init_complete && ice->use_hwkm);
        assert(writes == 3); /* no BBAC/FIFO initialization after failed self-test */
    } else if (!strcmp(argv[1], "resume-clock-failure")) {
        ice->handle_clks = true; clock_error = -EIO;
        assert(qcom_ice_resume(ice) == -EIO && !ice->hwkm_init_complete);
        assert(clock_enables == 1 && !clock_disables && !writes && !reads);
    } else if (!strcmp(argv[1], "v1-cleanup-error")) {
        ice->hwkm_version = 1; key.size = 68; v1_error = -EIO; v1_evict_error = -EINVAL;
        assert(qcom_ice_program_key_hwkm(ice, 0, 5, &key, 8, 4) == -EIO);
        assert(scm_calls == 1 && evicts == 1);
    } else if (!strcmp(argv[1], "ufs-preinit-64-slots")) {
        ice->hwkm_init_complete = false;
        for (unsigned int slot = 0; slot < 64; slot++)
            assert(qcom_ice_evict_key(ice, slot) == 0);
        assert_no_requests(); /* selected HWKM; no legacy SCM clear before init */
        assert(qcom_ice_enable(ice) == 0 && ice->hwkm_init_complete);
        assert(!evicts && writes == 10);
        assert(qcom_ice_evict_key(ice, 0) == 0 && evicts == 1 && seen_slot == 10);
        assert(qcom_ice_evict_key(ice, 63) == 0 && evicts == 2 && seen_slot == 136);
    } else if (!strcmp(argv[1], "legacy-clear-kept")) {
        ice->use_hwkm = false; ice->hwkm_init_complete = false; scm_error = -EIO;
        assert(qcom_ice_evict_key(ice, 0) == -EIO && evicts == 1 && seen_slot == 0);
    } else if (!strcmp(argv[1], "hwkm-enable-program")) {
        ice->hwkm_init_complete = false;
        assert(qcom_ice_enable(ice) == 0 && ice->hwkm_init_complete);
        set_register(QCOM_ICE_HWKM_REG_OFFSET + QCOM_ICE_REG_HWKM_TPKEY_RECEIVE_STATUS, 0);
        assert(qcom_ice_program_key_hwkm(ice, 0, 5, &key, 8, 4) == 0);
        assert(broadcasts == 1 && scm_calls == 1 && seen_slot == 18);
        assert(allocs == 1 && frees == 1);
        scm_error = -EIO;
        assert(qcom_ice_evict_key(ice, 4) == -EIO && evicts == 1 && seen_slot == 18);
    } else assert(!"unknown case");
    puts("ok");
    return 0;
}
"""


class IceHwkmTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory(prefix="liuqin-ice-hwkm-", dir="/tmp/opencode")
        cls.addClassCleanup(cls.tmp.cleanup)
        source = (KERNEL / "drivers/soc/qcom/ice.c").read_text()
        definitions = source[source.index("#define AES_256_XTS_KEY_SIZE"):
                             source.index("static DEFINE_XARRAY(ice_handles);")]
        functions = ["static bool qcom_ice_check_supported(",
                     "static void qcom_ice_low_power_mode_enable(",
                     "static void qcom_ice_optimization_enable(",
                     "static int qcom_ice_wait_bist_status(",
                     "static void qcom_ice_enable_standard_mode(",
                     "static void qcom_ice_hwkm_init(",
                     "int qcom_ice_enable(", "int qcom_ice_resume(", "int qcom_ice_suspend(",
                     "static int translate_hwkm_slot(", "static bool qcom_ice_is_tpkey_set(",
                     "static int qcom_ice_set_tpkey(", "static int qcom_ice_program_wrapped_key(",
                     "int qcom_ice_program_key_hwkm(", "int qcom_ice_program_key(",
                     "int qcom_ice_evict_key("]
        body = SHIM + definitions
        body += "\n".join(function_source(source, name) for name in functions) + CASES
        path = Path(cls.tmp.name) / "hwkm.c"
        path.write_text(body)
        cls.binaries = {}
        for v1 in (0, 1):
            binary = Path(cls.tmp.name) / f"hwkm-v1-{v1}"
            command = shlex.split(os.environ.get("HOSTCC", "cc")) + [
                "-std=gnu11", "-g", "-O1", "-Wall", "-Wextra",
                "-fsanitize=address,undefined", "-fno-omit-frame-pointer",
                f"-DCONFIG_QTI_HW_KEY_MANAGER_V1={v1}", str(path), "-o", str(binary)]
            result = subprocess.run(command, capture_output=True, text=True, timeout=30)
            if result.returncode:
                raise AssertionError("production ICE/HWKM code failed to compile:\n" + result.stderr)
            cls.binaries[v1] = binary

    def check(self, case, v1=0):
        result = subprocess.run([str(self.binaries[v1]), case], capture_output=True, text=True, timeout=10)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(result.stdout.strip(), "ok")

    def test_non_wrapped_key_cannot_return_noop_success(self): self.check("wrong-key-type")
    def test_key_size_argument_must_match_wrapped_key_request(self): self.check("wrong-api-size")
    def test_program_rejects_uninitialized_hwkm_before_any_request(self): self.check("hwkm-not-ready")
    def test_hwkm_bist_failure_is_not_silent_raw_key_downgrade(self): self.check("hwkm-bist-error")
    def test_suspend_invalidates_hwkm_initialization_without_owning_clocks(self): self.check("suspend-state")
    def test_failed_resume_clears_state_and_releases_its_clock_vote(self): self.check("resume-timeout")
    def test_raw_key_is_rejected_when_hwkm_mode_is_selected(self): self.check("raw-while-hwkm")
    def test_transport_retry_budget_and_receive_mode_cleanup(self): self.check("transport-retry-bound")
    def test_transport_success_requires_hardware_receive_latch(self): self.check("transport-not-latched")
    def test_transport_transient_errors_can_recover(self): self.check("transport-recovered")
    def test_slot_translation_matches_hwkm_version(self): self.check("slot-versions")
    def test_program_and_evict_use_same_translated_slot(self): self.check("program-and-evict")
    def test_failed_scm_program_does_not_enable_cfge_or_leak_memory(self): self.check("program-failed")
    def test_initial_clear_guard_does_not_skip_real_post_init_evictions(self): self.check("initial-clear")
    def test_v1_cleanup_success_does_not_hide_program_errno(self): self.check("v1-program-error", v1=1)
    def test_v1_successful_program_does_not_evict(self): self.check("v1-program-ok", v1=1)
    def test_empty_oversized_and_wrong_version_keys_are_rejected(self): self.check("invalid-size")
    def test_data_unit_must_be_a_nonzero_power_of_two(self): self.check("invalid-unit")
    def test_invalid_slots_never_reach_registers_or_firmware(self): self.check("invalid-slot")
    def test_hwkm_accesses_use_the_separate_noncontiguous_mapping(self): self.check("split-noncontiguous")
    def test_positive_tme_failure_is_not_a_success_status(self): self.check("transport-positive-error")
    def test_transport_latch_checks_its_bit_not_unrelated_status_bits(self): self.check("transport-bit-status")
    def test_failed_enable_does_not_initialize_or_downgrade_hwkm(self): self.check("enable-failure")
    def test_failed_clock_vote_does_not_leave_hwkm_initialized(self): self.check("resume-clock-failure")
    def test_v1_cleanup_errno_cannot_replace_program_errno(self): self.check("v1-cleanup-error", v1=1)
    def test_64_slot_hwkm_preinit_clear_uses_reset_guard_then_real_eviction(self): self.check("ufs-preinit-64-slots")
    def test_legacy_mode_clear_still_calls_firmware_and_preserves_errno(self): self.check("legacy-clear-kept")
    def test_hwkm_enable_then_transport_program_and_real_eviction(self): self.check("hwkm-enable-program")


if __name__ == "__main__":
    unittest.main()
