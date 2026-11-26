#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-only
"""Production fixed-path VFS observer with synthetic files, no real mounts.

Compile actual C functions unchanged under ASan/UBSan. All bytes/digests are
synthetic; tests never open the tablet, run target init or read persistent keys.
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
#include <stdarg.h>
#include <stdbool.h>
#include <stddef.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/stat.h>
#define COPY_BUFFER_SIZE (64 * 1024)
#define BOOT_ROUTE_HASH_MAX (8 * 1024 * 1024)
#define SHA256_DIGEST_SIZE 32
#define GFP_KERNEL 0
#define O_RDONLY 0
#define LOOKUP_FOLLOW 1
#define STATX_TYPE 1
#define STATX_MODE 2
#define STATX_SIZE 4
#define AT_STATX_SYNC_AS_STAT 0
#define ERR_PTR(error) ((void *)(intptr_t)(error))
#define IS_ERR(pointer) ((intptr_t)(pointer) < 0 && (intptr_t)(pointer) >= -4095)
#define PTR_ERR(pointer) ((int)(intptr_t)(pointer))
#define rcu_dereference_protected(value, condition) (value)
struct super_block { unsigned long s_magic; };
struct inode { struct super_block *i_sb; };
struct dentry { struct inode *inode; };
struct path { struct dentry *dentry; };
struct file { struct inode *inode; };
struct kstat { unsigned int mode, result_mask; loff_t size; };
struct mm { struct file *exe_file; };
struct task { struct mm *mm; };
struct sha256_state { size_t bytes; };
static struct super_block superblock = { .s_magic = 0x858458f6 };
static struct inode inode = { .i_sb = &superblock };
static struct dentry dentry = { .inode = &inode };
static struct file file = { .inode = &inode };
static struct mm mm = { .exe_file = &file };
static struct task task = { .mm = &mm };
static struct task *current = &task;
static struct kstat attributes = { .mode = S_IFREG | 0750, .result_mask = 7, .size = 3 };
static int lookup_error, getattr_error, open_error, read_error;
static int lookups, getattrs, puts_count, opens, closes, allocs, frees;
static bool allocation_fail, short_read, grow_read;
static char messages[32768], observed_paths[16384];
#define d_inode(dentry) ((dentry)->inode)
#define file_inode(file) ((file)->inode)
static const void *current_cred(void) { return &task; }
static void pr_info(const char *format, ...)
{
    va_list args; va_start(args, format);
    vsnprintf(messages + strlen(messages), sizeof(messages) - strlen(messages), format, args);
    va_end(args);
}
static int kern_path(const char *name, int flags, struct path *path)
{
    assert(flags == LOOKUP_FOLLOW); lookups++;
    assert(strlen(observed_paths) + strlen(name) + 2 < sizeof(observed_paths));
    strcat(observed_paths, name); strcat(observed_paths, "\n");
    if (lookup_error) return lookup_error;
    path->dentry = &dentry; return 0;
}
static int vfs_getattr(const struct path *path, struct kstat *stat, unsigned mask, unsigned flags)
{
    assert(path->dentry == &dentry && mask == 7 && flags == 0); getattrs++;
    if (getattr_error) return getattr_error;
    *stat = attributes; return 0;
}
static void path_put(struct path *path) { assert(path->dentry == &dentry); puts_count++; }
static struct file *dentry_open(const struct path *path, int flags, const void *cred)
{
    assert(path->dentry == &dentry && flags == O_RDONLY && cred == &task); opens++;
    return open_error ? ERR_PTR(open_error) : &file;
}
static void *kmalloc(size_t size, int flags)
{
    assert(size == COPY_BUFFER_SIZE && flags == GFP_KERNEL); allocs++;
    return allocation_fail ? NULL : malloc(size);
}
static void kfree(void *buffer) { assert(buffer); frees++; free(buffer); }
static int filp_close(struct file *input, void *owner)
{ assert(input == &file && !owner); closes++; return 0; }
static ssize_t kernel_read(struct file *input, void *buffer, size_t size, loff_t *position)
{
    assert(input == &file && size == COPY_BUFFER_SIZE);
    if (read_error) return read_error;
    if (*position) return 0;
    memcpy(buffer, "abc", 3);
    *position = short_read ? 2 : grow_read ? 4 : 3;
    return short_read ? 2 : grow_read ? 4 : 3;
}
static void sha256_init(struct sha256_state *sha) { sha->bytes = 0; }
static void sha256_update(struct sha256_state *sha, const void *data, size_t size)
{ assert(data && size <= COPY_BUFFER_SIZE); sha->bytes += size; }
static void sha256_final(struct sha256_state *sha, unsigned char *digest)
{ assert(sha->bytes == 3); memset(digest, 0x42, SHA256_DIGEST_SIZE); }
static void bin2hex(char *hex, const void *bytes, size_t size)
{
    const unsigned char *data = bytes;
    for (size_t i = 0; i < size; i++) sprintf(hex + 2 * i, "%02x", data[i]);
}
"""

CASES = r"""
int main(int argc, char **argv)
{
    assert(argc == 2);
    if (!strcmp(argv[1], "regular")) {
        observe_boot_route_path("first-stage", "/init", true);
        assert(lookups == 1 && getattrs == 1 && puts_count == 1 && opens == 1 && closes == 1);
        assert(allocs == 1 && frees == 1 && strstr(messages, "exe_match=1"));
        assert(strstr(messages, "sha256=4242424242"));
        assert(strstr(messages, "state=present") && strstr(messages, "stage=first-stage"));
    } else if (!strcmp(argv[1], "lookup-errors")) {
        const int errors[] = {-ENOENT, -EACCES, -EIO, -ELOOP};
        for (size_t i = 0; i < sizeof(errors) / sizeof(*errors); i++) {
            lookup_error = errors[i];
            observe_boot_route_path("first-stage", "/system/bin/recovery", false);
        }
        assert(lookups == 4 && !getattrs && !puts_count && !opens);
        assert(!strstr(messages, "state=present") && strstr(messages, "errno=-13"));
    } else if (!strcmp(argv[1], "getattr-errors")) {
        getattr_error = -EACCES;
        observe_boot_route_path("policy-stage", "/system/bin/init", true);
        assert(puts_count == 1 && !opens && strstr(messages, "getattr-error errno=-13"));
        getattr_error = 0; attributes.result_mask = STATX_TYPE | STATX_MODE;
        observe_boot_route_path("policy-stage", "/system/bin/init", true);
        assert(puts_count == 2 && !opens && strstr(messages, "getattr-error errno=-5"));
    } else if (!strcmp(argv[1], "directory-and-presence")) {
        attributes.mode = S_IFDIR | 0755;
        observe_boot_route_path("policy-stage", "/vendor/etc/init", true);
        attributes.mode = S_IFREG | 0750;
        observe_boot_route_path("first-stage", "/system/bin/recovery", false);
        assert(puts_count == 2 && !opens && !allocs && !strstr(messages, "sha256="));
    } else if (!strcmp(argv[1], "digest-errors")) {
        open_error = -EACCES;
        observe_boot_route_path("policy-stage", "/system/bin/init", true);
        assert(opens == 1 && !closes && !allocs && puts_count == 1);
        assert(strstr(messages, "hash-error errno=-13") && !strstr(messages, "sha256="));
        open_error = 0; read_error = -EIO;
        observe_boot_route_path("policy-stage", "/system/bin/init", true);
        assert(opens == 2 && closes == 1 && allocs == 1 && frees == 1 && puts_count == 2);
        read_error = 0; allocation_fail = true;
        observe_boot_route_path("policy-stage", "/system/bin/init", true);
        assert(opens == 3 && closes == 2 && allocs == 2 && frees == 1 && puts_count == 3);
        assert(!strstr(messages, "sha256="));
    } else if (!strcmp(argv[1], "digest-size-guards")) {
        attributes.size = BOOT_ROUTE_HASH_MAX + 1LL;
        observe_boot_route_path("first-stage", "/init", true);
        assert(!opens && !allocs && puts_count == 1 && strstr(messages, "hash-error errno=-27"));
        attributes.size = 3; short_read = true;
        observe_boot_route_path("first-stage", "/init", true);
        short_read = false; grow_read = true;
        observe_boot_route_path("first-stage", "/init", true);
        assert(opens == 2 && closes == 2 && allocs == 2 && frees == 2 && puts_count == 3);
        assert(strstr(messages, "hash-error errno=-116") && !strstr(messages, "sha256="));
    } else if (!strcmp(argv[1], "no-mm")) {
        task.mm = NULL;
        observe_boot_route_path("policy-stage", "/system/bin/init", true);
        assert(strstr(messages, "exe_match=0") && strstr(messages, "sha256="));
    } else if (!strcmp(argv[1], "fixed-inventory")) {
        lookup_error = -ENOENT;
        observe_first_stage_boot_route(); observe_policy_boot_route();
        assert(lookups == 10 && !opens);
        const char *expected = "/init\n/system/bin/init\n/system/bin/recovery\n/etc/recovery.fstab\n"
            "/first_stage_ramdisk/fstab.qcom\n/system/etc/ramdisk/build.prop\n"
            "/system/bin/init\n/system/bin/recovery\n/system_ext/etc/init\n/vendor/etc/init\n";
        assert(!strcmp(observed_paths, expected));
        assert(!strstr(observed_paths, "/data") && !strstr(observed_paths, "/metadata"));
    } else assert(!"unknown case");
    puts("ok"); return 0;
}
"""


class BootRouteObserverTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory(prefix="liuqin-boot-route-", dir="/tmp/opencode")
        cls.addClassCleanup(cls.tmp.cleanup)
        cls.source = (KERNEL / "tools/liuqin/module_handoff/kernel/liuqin_ramdisk_preserve.c").read_text()
        functions = ("static int boot_route_digest(", "static void observe_boot_route_path(",
                     "static void observe_first_stage_boot_route(", "static void observe_policy_boot_route(")
        body = SHIM + "\n".join(function_source(cls.source, name) for name in functions) + CASES
        path = Path(cls.tmp.name) / "observe.c"
        path.write_text(body)
        cls.binary = Path(cls.tmp.name) / "observe"
        command = shlex.split(os.environ.get("HOSTCC", "cc")) + [
            "-std=gnu11", "-g", "-O1", "-Wall", "-Wextra", "-fsanitize=address,undefined",
            "-fno-omit-frame-pointer", str(path), "-o", str(cls.binary)]
        result = subprocess.run(command, capture_output=True, text=True, timeout=30)
        if result.returncode:
            raise AssertionError("production route observer failed to compile:\n" + result.stderr)

    def check(self, name):
        result = subprocess.run([str(self.binary), name], capture_output=True, text=True, timeout=10)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(result.stdout.strip(), "ok")

    def test_present_regular_image_hash_and_inode_match(self): self.check("regular")
    def test_lookup_enoent_denied_and_io_errors_remain_distinct(self): self.check("lookup-errors")
    def test_getattr_failure_and_incomplete_results_are_not_presence(self): self.check("getattr-errors")
    def test_directory_and_recovery_presence_need_no_file_read(self): self.check("directory-and-presence")
    def test_open_read_and_allocation_errors_release_only_owned_resources(self): self.check("digest-errors")
    def test_size_bound_and_changed_length_do_not_publish_digest(self): self.check("digest-size-guards")
    def test_missing_mm_cannot_claim_executable_inode_match(self): self.check("no-mm")
    def test_fixed_inventory_excludes_keys_and_device_paths(self): self.check("fixed-inventory")

    def test_observer_surrounding_guards_and_no_policy_or_mount_control(self):
        init = function_source(self.source, "static int __init liuqin_ramdisk_preserve_init(")
        policy = function_source(self.source, "static int restore_policy_labels(")
        self.assertLess(init.index("ret = first_stage_guard(&dev)"), init.index("observe_first_stage_boot_route()"))
        self.assertLess(policy.index('handoff_fail("policy bootstrap PID1 identity"'),
                        policy.index("observe_policy_boot_route()"))
        self.assertIn("return NOTIFY_DONE;", policy)
        bodies = "\n".join(function_source(self.source, name) for name in (
            "static int boot_route_digest(", "static void observe_boot_route_path(",
            "static void observe_first_stage_boot_route(", "static void observe_policy_boot_route("))
        for forbidden in ("kernel_write(", "O_CREAT", "vfs_unlink", "init_mount", "setprop", "setenforce", "override_creds", "/data", "/metadata", "call_usermodehelper"):
            self.assertNotIn(forbidden, bodies)
        self.assertIn("dentry_open(path, O_RDONLY, current_cred())", bodies)


if __name__ == "__main__":
    unittest.main()
