#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0
"""Check real QTI capability initialization against mock UFS registers.

No key, register or block device is accessed. Capability masks, allocation
errors and native configuration matching are tested with production C code.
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
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
typedef uint32_t u32;
typedef uint8_t u8;
typedef uint32_t __le32;
#define GFP_KERNEL 0
#define ARRAY_SIZE(a) (sizeof(a) / sizeof((a)[0]))
#define BUILD_BUG_ON(x) _Static_assert(!(x), "bad build assertion")
#define cpu_to_le32(x) (x)
#define MASK_CRYPTO_SUPPORT (1U << 28)
#define UFSHCD_CAP_CRYPTO (1U << 9)
#define REG_CONTROLLER_CAPABILITIES 0
#define REG_UFS_CCAP 0x100
#define REG_UFS_CRYPTOCAP 0x104
enum blk_crypto_mode_num {
    BLK_ENCRYPTION_MODE_INVALID,
    BLK_ENCRYPTION_MODE_AES_256_XTS,
    BLK_ENCRYPTION_MODE_AES_128_CBC_ESSIV,
    BLK_ENCRYPTION_MODE_ADIANTUM,
    BLK_ENCRYPTION_MODE_SM4_XTS,
    BLK_ENCRYPTION_MODE_MAX,
};
enum ufs_crypto_alg { UFS_CRYPTO_ALG_AES_XTS, UFS_CRYPTO_ALG_BITLOCKER_AES_CBC };
enum ufs_crypto_key_size { UFS_CRYPTO_KEY_SIZE_INVALID, UFS_CRYPTO_KEY_SIZE_128,
                          UFS_CRYPTO_KEY_SIZE_192, UFS_CRYPTO_KEY_SIZE_256 };
enum { BLK_CRYPTO_KEY_TYPE_STANDARD = 1, BLK_CRYPTO_KEY_TYPE_HW_WRAPPED = 2 };
union ufs_crypto_cap_entry {
    __le32 reg_val;
    struct { u8 algorithm_id, sdus_mask, key_size, reserved; };
};
union ufs_crypto_capabilities {
    __le32 reg_val;
    struct { u8 num_crypto_cap, config_count, reserved, config_array_ptr; };
};
struct blk_crypto_config { enum blk_crypto_mode_num crypto_mode;
                          unsigned int data_unit_size, dun_bytes, key_type; };
struct blk_crypto_ll_ops { int tag; };
struct blk_crypto_profile {
    unsigned int num_slots, max_dun_bytes_supported, key_types_supported;
    unsigned int modes_supported[BLK_ENCRYPTION_MODE_MAX];
    struct blk_crypto_ll_ops ll_ops;
    void *dev;
};
struct ufs_hba {
    unsigned int caps;
    union ufs_crypto_capabilities crypto_capabilities;
    unsigned int crypto_cfg_register;
    union ufs_crypto_cap_entry *crypto_cap_array;
    struct blk_crypto_profile crypto_profile;
    void *dev;
};
static const struct blk_crypto_ll_ops ufshcd_qti_crypto_ops = { .tag = 1 };
static unsigned int registers[128];
static int reads, profile_inits, allocation_error, profile_error;
static unsigned int ufshcd_readl(struct ufs_hba *hba, unsigned int reg)
{
    (void)hba;
    reads++;
    if (reg == REG_CONTROLLER_CAPABILITIES) return registers[0];
    if (reg == REG_UFS_CCAP) return registers[1];
    assert(reg >= REG_UFS_CRYPTOCAP);
    unsigned int index = 2 + (reg - REG_UFS_CRYPTOCAP) / 4;
    assert(index < ARRAY_SIZE(registers));
    return registers[index];
}
static void *devm_kcalloc(void *dev, size_t count, size_t size, int flags)
{ (void)dev; (void)flags; return allocation_error ? NULL : calloc(count, size); }
static int devm_blk_crypto_profile_init(void *dev, struct blk_crypto_profile *p,
                                       unsigned int slots)
{
    (void)dev;
    profile_inits++;
    if (profile_error) return profile_error;
    memset(p, 0, sizeof(*p));
    p->num_slots = slots;
    return 0;
}
"""

CASES = r"""
int main(int argc, char **argv)
{
    assert(argc == 2);
    struct ufs_hba hba = { .caps = UFSHCD_CAP_CRYPTO, .dev = registers };
    union ufs_crypto_capabilities ccap = { .num_crypto_cap = 2,
                                          .config_count = 31, .config_array_ptr = 0x40 };
    union ufs_crypto_cap_entry cap0 = { .algorithm_id = UFS_CRYPTO_ALG_AES_XTS,
                                      .sdus_mask = 8, .key_size = UFS_CRYPTO_KEY_SIZE_256 };
    union ufs_crypto_cap_entry cap1 = cap0;
    cap1.sdus_mask = 1;
    registers[0] = MASK_CRYPTO_SUPPORT;
    registers[1] = ccap.reg_val;
    assert(registers[1] == 0x40001f02U); /* UFSHCI CCAP byte layout */
    registers[2] = cap0.reg_val;
    registers[3] = cap1.reg_val;
    int expected = 0;
    bool skipped = false;
    if (!strcmp(argv[1], "no-controller-cap")) {
        registers[0] = 0; skipped = true;
    } else if (!strcmp(argv[1], "no-variant-cap")) {
        hba.caps = 0; skipped = true;
    } else if (!strcmp(argv[1], "allocation-failure")) {
        allocation_error = 1; expected = -ENOMEM;
    } else if (!strcmp(argv[1], "profile-failure")) {
        profile_error = -ENOMEM; expected = -ENOMEM;
    } else if (!strcmp(argv[1], "unknown-algorithm")) {
        cap0.algorithm_id = 0x7f; registers[2] = cap0.reg_val;
    } else if (!strcmp(argv[1], "invalid-keysize")) {
        cap0.key_size = UFS_CRYPTO_KEY_SIZE_128; registers[2] = cap0.reg_val;
    } else if (!strcmp(argv[1], "valid-capabilities")) {
        /* Use both matching capabilities. */
    } else {
        assert(!"unknown case");
    }
    int ret = ufshcd_qti_hba_init_crypto_capabilities(&hba);
    assert(ret == expected);
    if (skipped || expected) {
        assert(!(hba.caps & UFSHCD_CAP_CRYPTO));
        assert(!hba.crypto_profile.num_slots);
        if (skipped) assert(!profile_inits && reads <= 1);
    } else {
        assert(hba.caps & UFSHCD_CAP_CRYPTO);
        assert(hba.crypto_cfg_register == 0x4000);
        assert(hba.crypto_profile.num_slots == 32);
        assert(hba.crypto_profile.key_types_supported == BLK_CRYPTO_KEY_TYPE_HW_WRAPPED);
        struct blk_crypto_config cfg = { .crypto_mode = BLK_ENCRYPTION_MODE_AES_256_XTS,
                                        .data_unit_size = 4096, .dun_bytes = 8,
                                        .key_type = BLK_CRYPTO_KEY_TYPE_HW_WRAPPED };
        assert(__blk_crypto_cfg_supported(&hba.crypto_profile, &cfg) ==
               !strcmp(argv[1], "valid-capabilities"));
        cfg.data_unit_size = 512;
        assert(__blk_crypto_cfg_supported(&hba.crypto_profile, &cfg));
        cfg.data_unit_size = 8192;
        assert(!__blk_crypto_cfg_supported(&hba.crypto_profile, &cfg));
        cfg.data_unit_size = 512; cfg.dun_bytes = 9;
        assert(!__blk_crypto_cfg_supported(&hba.crypto_profile, &cfg));
        cfg.dun_bytes = 8; cfg.key_type = BLK_CRYPTO_KEY_TYPE_STANDARD;
        assert(!__blk_crypto_cfg_supported(&hba.crypto_profile, &cfg));
        assert(!__blk_crypto_cfg_supported(NULL, &cfg));
    }
    free(hba.crypto_cap_array);
    puts("ok");
    return 0;
}
"""


class UfsCryptoCapabilityTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory(prefix="liuqin-ufs-crypto-", dir="/tmp/opencode")
        cls.addClassCleanup(cls.tmp.cleanup)
        source = (KERNEL / "drivers/ufs/host/ufshcd-crypto-qti.c").read_text()
        profile = (KERNEL / "block/blk-crypto-profile.c").read_text()
        definition = source[source.index("static const struct ufs_crypto_alg_entry {"):
                            source.index("static int ufshcd_qti_crypto_keyslot_program(")]
        body = (SHIM + definition
                + "static enum blk_crypto_mode_num\n"
                + function_source(source, "ufshcd_find_blk_crypto_mode(")
                + function_source(source, "int ufshcd_qti_hba_init_crypto_capabilities(")
                + function_source(profile, "bool __blk_crypto_cfg_supported(")
                + CASES)
        path = Path(cls.tmp.name) / "caps.c"
        path.write_text(body)
        cls.binary = Path(cls.tmp.name) / "caps"
        command = shlex.split(os.environ.get("HOSTCC", "cc")) + [
            "-std=gnu11", "-g", "-O1", "-Wall", "-Wextra",
            "-fsanitize=address,undefined", "-fno-omit-frame-pointer",
            str(path), "-o", str(cls.binary)]
        result = subprocess.run(command, capture_output=True, text=True, timeout=30)
        if result.returncode:
            raise AssertionError("actual UFS capability code failed to compile:\n" + result.stderr)

    def check(self, case):
        result = subprocess.run([str(self.binary), case], capture_output=True, text=True, timeout=10)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(result.stdout.strip(), "ok")

    def test_crypto_is_not_advertised_without_both_capability_gates(self):
        for case in ("no-controller-cap", "no-variant-cap"):
            with self.subTest(case=case): self.check(case)

    def test_initialization_failure_clears_capability_and_preserves_errno(self):
        for case in ("allocation-failure", "profile-failure"):
            with self.subTest(case=case): self.check(case)

    def test_native_wrapped_key_configuration_must_match_real_caps(self):
        self.check("valid-capabilities")

    def test_unknown_hardware_algorithms_and_key_sizes_are_not_fabricated(self):
        for case in ("unknown-algorithm", "invalid-keysize"):
            with self.subTest(case=case): self.check(case)

    def test_variant_init_does_not_ignore_crypto_initialization_errors(self):
        source = (KERNEL / "drivers/ufs/host/ufs-qcom.c").read_text()
        self.assertIn("err = ufshcd_qti_hba_init_crypto_capabilities(hba);\n"
                      '\tliuqin_probe_return(dev, "crypto-capabilities", err);\n'
                      "\tif (err)\n\t\tgoto out_variant_clear;", source)

    def test_mock_ccap_layout_matches_production_union(self):
        header = (KERNEL / "include/ufs/ufshci.h").read_text()
        start = header.index("union ufs_crypto_capabilities {")
        union = header[start:header.index("\n};", start)]
        expected = ("num_crypto_cap", "config_count", "reserved", "config_array_ptr")
        self.assertEqual([line.strip()[3:-1] for line in union.splitlines()
                          if line.strip().startswith("u8 ")], list(expected))


if __name__ == "__main__":
    unittest.main()
