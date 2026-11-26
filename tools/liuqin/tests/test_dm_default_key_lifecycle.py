#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0
"""Exercise real dm-default-key construction/error cleanup without device I/O.

The constructor, destructor, argument parser and blk-crypto start function are
compiled unchanged against mocks under ASan/UBSan. No keys, partitions or
hardware are accessed; wrapped keys below are synthetic zero-filled fixtures.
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
typedef uint8_t u8;
typedef unsigned long long u64;
typedef unsigned long long sector_t;
#define GFP_KERNEL 0
#define SECTOR_SIZE 512
#define SECTOR_SHIFT 9
#define BLK_CRYPTO_MAX_ANY_KEY_SIZE 128
#define ARRAY_SIZE(a) (sizeof(a) / sizeof((a)[0]))
#define DIV_ROUND_UP(n, d) (((n) + (d) - 1) / (d))
#define DMDEBUG(...) ((void)0)
#define pr_warn_once(...) ((void)0)
enum blk_crypto_mode_num {
    BLK_ENCRYPTION_MODE_INVALID,
    BLK_ENCRYPTION_MODE_AES_256_XTS,
    BLK_ENCRYPTION_MODE_ADIANTUM,
};
enum blk_crypto_key_type {
    BLK_CRYPTO_KEY_TYPE_STANDARD = 1,
    BLK_CRYPTO_KEY_TYPE_HW_WRAPPED = 2,
};
struct blk_crypto_config {
    enum blk_crypto_mode_num crypto_mode;
    unsigned int data_unit_size, dun_bytes;
    enum blk_crypto_key_type key_type;
};
struct blk_crypto_key {
    struct blk_crypto_config crypto_cfg;
    unsigned int data_unit_size_bits, size;
    u8 raw[BLK_CRYPTO_MAX_ANY_KEY_SIZE];
};
struct block_device { bool zoned; };
struct dm_dev { struct block_device *bdev; };
struct dm_target {
    void *private;
    const char *error;
    sector_t len;
    unsigned int num_discard_bios, num_flush_bios;
    bool emulate_zone_append;
    void *table;
};
struct dm_arg { unsigned int min, max; const char *error; };
struct dm_arg_set { unsigned int argc; char **argv; };
static struct block_device device;
static struct dm_dev dm_device = { .bdev = &device };
static int get_calls, put_calls, evict_calls, start_calls, fallback_calls;
static int outstanding_allocs, allocation_calls, fail_allocation_at;
static int device_error, key_error, fallback_error;
static bool native_supported, key_accepted;

static bool is_power_of_2(unsigned int n) { return n && !(n & (n - 1)); }
static unsigned int ilog2(unsigned int n) { return 31 - __builtin_clz(n); }
static unsigned int fls64(u64 n) { return n ? 64 - __builtin_clzll(n) : 0; }
static void *test_alloc(size_t size)
{
    if (++allocation_calls == fail_allocation_at)
        return NULL;
    void *p = calloc(1, size);
    assert(p);
    outstanding_allocs++;
    return p;
}
static void *kzalloc(size_t size, int flags)
{ (void)flags; return test_alloc(size); }
static char *kstrdup(const char *value, int flags)
{
    (void)flags;
    char *p = test_alloc(strlen(value) + 1);
    if (p) strcpy(p, value);
    return p;
}
static void kfree_sensitive(const void *p)
{
    if (p) {
        assert(outstanding_allocs > 0);
        outstanding_allocs--;
        free((void *)p);
    }
}
static void memzero_explicit(void *p, size_t n)
{
    volatile u8 *bytes = p;
    while (n--) *bytes++ = 0;
}
static int hex2bin(u8 *out, const char *hex, size_t len)
{
    for (size_t i = 0; i < len; i++) {
        char pair[3] = {hex[2 * i], hex[2 * i + 1], 0};
        char *end;
        unsigned long value = strtoul(pair, &end, 16);
        if (*end || end != pair + 2) return -EINVAL;
        out[i] = value;
    }
    return 0;
}
static bool bdev_is_zoned(struct block_device *bdev) { return bdev->zoned; }
static int dm_table_get_mode(void *table) { (void)table; return 0; }
static int dm_get_device(struct dm_target *ti, const char *path, int mode,
                         struct dm_dev **result)
{
    (void)ti; (void)path; (void)mode;
    get_calls++;
    if (device_error) return device_error;
    *result = &dm_device;
    return 0;
}
static void dm_put_device(struct dm_target *ti, struct dm_dev *dev)
{ (void)ti; assert(dev == &dm_device); put_calls++; }
static char *dm_shift_arg(struct dm_arg_set *as)
{
    if (!as->argc) return NULL;
    as->argc--;
    return *as->argv++;
}
static int dm_read_arg_group(const struct dm_arg *spec, struct dm_arg_set *as,
                             unsigned int *value, const char **error)
{
    char *text = dm_shift_arg(as), *end;
    unsigned long n;
    if (!text) { *error = spec->error; return -EINVAL; }
    n = strtoul(text, &end, 10);
    if (*end || n < spec->min || n > spec->max || n > as->argc) {
        *error = spec->error;
        return -EINVAL;
    }
    *value = n;
    return 0;
}
static int blk_crypto_init_key(struct blk_crypto_key *key, const u8 *raw,
                               unsigned int size, enum blk_crypto_key_type type,
                               enum blk_crypto_mode_num mode, unsigned int dun,
                               unsigned int data_unit_size)
{
    if (key_error) return key_error;
    assert(size <= sizeof(key->raw));
    *key = (struct blk_crypto_key) {
        .crypto_cfg = { .crypto_mode = mode, .data_unit_size = data_unit_size,
                        .dun_bytes = dun, .key_type = type },
        .size = size,
    };
    memcpy(key->raw, raw, size);
    return 0;
}
static bool blk_crypto_config_supported_natively(struct block_device *bdev,
                                                const struct blk_crypto_config *cfg)
{
    (void)bdev; (void)cfg;
    start_calls++;
    if (native_supported) key_accepted = true;
    return native_supported;
}
static int blk_crypto_fallback_start_using_mode(enum blk_crypto_mode_num mode)
{
    (void)mode;
    fallback_calls++;
    if (!fallback_error) key_accepted = true;
    return fallback_error;
}
static void blk_crypto_evict_key(struct block_device *bdev,
                                 const struct blk_crypto_key *key)
{
    assert(bdev == &device && key->size > 0 && key_accepted);
    evict_calls++;
}
"""

CASES = r"""
int main(int argc, char **argv)
{
    assert(argc == 2);
    struct dm_target ti = { .len = 4096 };
    char key[2 * BLK_CRYPTO_MAX_ANY_KEY_SIZE + 1];
    memset(key, '0', sizeof(key));
    key[128] = '\0'; /* 64-byte synthetic standard key */
    char *args[] = { "aes-xts-plain64", key, "0", "/dev/mock", "0",
                     "2", "sector_size:4096", "iv_large_sectors" };
    unsigned int nr_args = ARRAY_SIZE(args);
    int expected = 0;
    bool success = false;
    if (!strcmp(argv[1], "wrapped-no-profile")) {
        key[128] = '0'; key[200] = '\0'; /* 100-byte wrapped fixture */
        args[6] = "wrappedkey_v0";
        args[7] = "allow_discards";
        expected = -EOPNOTSUPP;
    } else if (!strcmp(argv[1], "fallback-disabled")) {
        fallback_error = -ENOPKG;
        expected = -ENOPKG;
    } else if (!strcmp(argv[1], "key-init-failure")) {
        key_error = -EINVAL;
        expected = -EINVAL;
    } else if (!strcmp(argv[1], "invalid-cipher")) {
        args[0] = "unsupported";
        expected = -EINVAL;
    } else if (!strcmp(argv[1], "invalid-start")) {
        args[4] = "not-a-sector";
        expected = -EINVAL;
    } else if (!strcmp(argv[1], "invalid-option")) {
        args[7] = "unknown";
        expected = -EINVAL;
    } else if (!strcmp(argv[1], "invalid-length")) {
        ti.len = 4097;
        expected = -EINVAL;
    } else if (!strcmp(argv[1], "device-failure")) {
        device_error = -ENODEV;
        expected = -ENODEV;
    } else if (!strcmp(argv[1], "malformed-key")) {
        args[1] = "zz";
        expected = -EINVAL;
    } else if (!strcmp(argv[1], "invalid-iv")) {
        args[2] = "invalid";
        expected = -EINVAL;
    } else if (!strcmp(argv[1], "alloc-context-failure")) {
        fail_allocation_at = 1;
        expected = -ENOMEM;
    } else if (!strcmp(argv[1], "alloc-cipher-failure")) {
        fail_allocation_at = 2;
        expected = -ENOMEM;
    } else if (!strcmp(argv[1], "too-few-arguments")) {
        nr_args = 4;
        expected = -EINVAL;
    } else if (!strcmp(argv[1], "native-standard")) {
        native_supported = true;
        success = true;
    } else if (!strcmp(argv[1], "native-wrapped")) {
        native_supported = true;
        args[6] = "wrappedkey_v0";
        args[7] = "allow_discards";
        success = true;
    } else if (!strcmp(argv[1], "software-fallback")) {
        success = true;
    } else if (!strcmp(argv[1], "zoned-native")) {
        native_supported = true;
        device.zoned = true;
        success = true;
    } else {
        assert(!"unknown case");
    }

    int ret = default_key_ctr(&ti, nr_args, args);
    assert(ret == expected);
    if (success) {
        struct default_key_c *dkc = ti.private;
        assert(dkc && dkc->key_started && ti.num_flush_bios == 1);
        assert(!evict_calls && !put_calls);
        default_key_dtr(&ti);
        assert(evict_calls == 1 && put_calls == 1);
        assert((!strcmp(argv[1], "zoned-native")) == ti.emulate_zone_append);
    } else {
        assert(!evict_calls);
        assert(put_calls == (get_calls && !device_error));
        assert(ti.error);
    }
    if (!strcmp(argv[1], "wrapped-no-profile"))
        assert(start_calls == 1 && fallback_calls == 0);
    if (!strcmp(argv[1], "fallback-disabled"))
        assert(start_calls == 1 && fallback_calls == 1);
    assert(!outstanding_allocs);
    puts("ok");
    return 0;
}
"""


class DefaultKeyLifecycleTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory(prefix="liuqin-dm-key-", dir="/tmp/opencode")
        cls.addClassCleanup(cls.tmp.cleanup)
        source = (KERNEL / "drivers/md/dm-default-key.c").read_text()
        crypto = (KERNEL / "block/blk-crypto.c").read_text()
        definitions = source[source.index("static const struct dm_default_key_cipher {"):
                             source.index("static const struct dm_default_key_cipher *")]
        body = (SHIM + definitions
                + "static const struct dm_default_key_cipher *\n"
                + function_source(source, "lookup_cipher(")
                + function_source(crypto, "int blk_crypto_start_using_key(")
                + function_source(source, "static void default_key_dtr(")
                + function_source(source, "static int default_key_ctr_optional(")
                + function_source(source, "static int default_key_ctr(")
                + CASES)
        path = Path(cls.tmp.name) / "lifecycle.c"
        path.write_text(body)
        cls.binary = Path(cls.tmp.name) / "lifecycle"
        command = shlex.split(os.environ.get("HOSTCC", "cc")) + [
            "-std=gnu11", "-g", "-O1", "-Wall", "-Wextra",
            "-fsanitize=address,undefined", "-fno-omit-frame-pointer",
            str(path), "-o", str(cls.binary)]
        result = subprocess.run(command, capture_output=True, text=True, timeout=30)
        if result.returncode:
            raise AssertionError("real dm-default-key failed to compile:\n" + result.stderr)

    def check(self, case):
        result = subprocess.run([str(self.binary), case], capture_output=True, text=True, timeout=10)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(result.stdout.strip(), "ok")

    def test_rejected_wrapped_key_never_touches_uninitialized_fallback(self):
        self.check("wrapped-no-profile")

    def test_failed_software_crypto_initialization_does_not_evict(self):
        self.check("fallback-disabled")

    def test_failed_key_initialization_releases_device_without_evicting(self):
        self.check("key-init-failure")

    def test_constructor_errors_release_only_acquired_resources(self):
        for case in ("invalid-cipher", "invalid-start", "invalid-option", "invalid-length",
                     "device-failure", "malformed-key", "invalid-iv",
                     "alloc-context-failure", "alloc-cipher-failure", "too-few-arguments"):
            with self.subTest(case=case):
                self.check(case)

    def test_successful_native_and_fallback_keys_are_evicted_once(self):
        for case in ("native-standard", "native-wrapped", "software-fallback", "zoned-native"):
            with self.subTest(case=case):
                self.check(case)


if __name__ == "__main__":
    unittest.main()
