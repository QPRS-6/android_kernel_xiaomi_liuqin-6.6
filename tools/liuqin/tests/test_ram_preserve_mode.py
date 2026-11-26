#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-only
"""Run actual RAM-copy chmod helper and VFS setattr_copy with synthetic inodes.

No mount, disk, device, xattr or policy operation is performed. The mock
notify_change retains the real setattr_copy mode semantics and error return.
"""
import os
from pathlib import Path
import shlex
import shutil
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
#include <string.h>
#include <sys/stat.h>
typedef uint16_t umode_t;
#define S_IALLUGO 07777
#define ATTR_MODE 1
#define ATTR_ATIME 2
#define ATTR_MTIME 4
#define ATTR_CTIME 8
#define STATX_TYPE 1
#define STATX_MODE 2
#define AT_STATX_SYNC_AS_STAT 0
struct kstat { umode_t mode; unsigned result_mask; };
struct mnt_idmap { int unused; };
struct inode { umode_t i_mode; long i_atime, i_mtime, ctime; bool locked; };
struct dentry { struct inode *inode; };
struct vfsmount { struct mnt_idmap *idmap; };
struct path { struct dentry *dentry; struct vfsmount *mnt; };
struct iattr { unsigned ia_valid; umode_t ia_mode; long ia_atime, ia_mtime, ia_ctime; };
static struct mnt_idmap idmap;
static bool group_capable = true;
static int notification_error, notifications;
static struct iattr submitted;
static int getattr_error, getattrs;
static int readback_mode = -1;
static unsigned readback_mask = STATX_TYPE | STATX_MODE;
#define d_inode(dentry) ((dentry)->inode)
#define mnt_idmap(mnt) ((mnt)->idmap)
#define i_uid_update(idmap, attr, inode) ((void)0)
#define i_gid_update(idmap, attr, inode) ((void)0)
#define i_gid_into_vfsgid(idmap, inode) 0
#define inode_set_ctime_to_ts(inode, value) ((inode)->ctime = (value))
#define in_group_or_capable(idmap, inode, gid) (group_capable)
static void inode_lock(struct inode *inode) { assert(!inode->locked); inode->locked = true; }
static void inode_unlock(struct inode *inode) { assert(inode->locked); inode->locked = false; }
static int vfs_getattr(const struct path *path, struct kstat *stat,
                       unsigned mask, unsigned flags)
{
    assert(!path->dentry->inode->locked);
    assert(mask == (STATX_TYPE | STATX_MODE) && flags == AT_STATX_SYNC_AS_STAT);
    getattrs++;
    if (getattr_error)
        return getattr_error;
    stat->mode = readback_mode < 0 ? path->dentry->inode->i_mode : (umode_t)readback_mode;
    stat->result_mask = readback_mask;
    return 0;
}
"""

NOTIFY = r"""
static int notify_change(struct mnt_idmap *map, struct dentry *dentry,
                         struct iattr *attr, struct inode **delegated)
{
    assert(dentry->inode->locked);
    assert(map == &idmap && delegated == NULL && attr->ia_valid == ATTR_MODE);
    notifications++;
    submitted = *attr;
    if (notification_error)
        return notification_error;
    setattr_copy(map, dentry->inode, attr);
    return 0;
}
"""

MAIN = r"""
static int apply(struct inode *inode, umode_t mode)
{
    struct dentry dentry = {.inode = inode};
    struct vfsmount mnt = {.idmap = &idmap};
    struct path path = {.dentry = &dentry, .mnt = &mnt};
    return set_mode(&path, mode);
}
static int readback(struct inode *inode, umode_t mode)
{
    struct dentry dentry = {.inode = inode};
    struct vfsmount mnt = {.idmap = &idmap};
    struct path path = {.dentry = &dentry, .mnt = &mnt};
    return verify_mode(&path, mode);
}
int main(int argc, char **argv)
{
    assert(argc == 2);
    struct inode inode = {.i_mode = S_IFDIR | 0755};
    if (!strcmp(argv[1], "directory")) {
        assert(apply(&inode, 0555) == 0);
        assert(S_ISDIR(inode.i_mode) && inode.i_mode == (S_IFDIR | 0555));
    } else if (!strcmp(argv[1], "file")) {
        inode.i_mode = S_IFREG | 0444;
        assert(apply(&inode, 0444) == 0);
        assert(S_ISREG(inode.i_mode) && inode.i_mode == (S_IFREG | 0444));
    } else if (!strcmp(argv[1], "caller-type-bits")) {
        assert(apply(&inode, S_IFREG | 0555) == 0);
        assert(S_ISDIR(inode.i_mode) && inode.i_mode == (S_IFDIR | 0555));
    } else if (!strcmp(argv[1], "notify-error")) {
        notification_error = -EACCES;
        assert(apply(&inode, 0555) == -EACCES);
        assert(inode.i_mode == (S_IFDIR | 0755));
        assert(submitted.ia_mode == (S_IFDIR | 0555));
    } else if (!strcmp(argv[1], "all-types")) {
        const umode_t types[] = {S_IFREG, S_IFDIR, S_IFCHR, S_IFBLK, S_IFIFO, S_IFSOCK};
        for (unsigned i = 0; i < sizeof(types) / sizeof(types[0]); i++) {
            inode.i_mode = types[i] | 0755;
            assert(apply(&inode, 0444) == 0);
            assert((inode.i_mode & S_IFMT) == types[i]);
            assert((inode.i_mode & S_IALLUGO) == 0444);
        }
    } else if (!strcmp(argv[1], "setgid-policy")) {
        inode.i_mode = S_IFREG | 0644;
        group_capable = false;
        assert(apply(&inode, 02644) == 0);
        assert(inode.i_mode == (S_IFREG | 0644));
    } else if (!strcmp(argv[1], "repeat")) {
        assert(apply(&inode, 0555) == 0);
        assert(apply(&inode, 0555) == 0);
        assert(inode.i_mode == (S_IFDIR | 0555) && notifications == 2);
    } else if (!strcmp(argv[1], "legacy")) {
        /* Reproduce the pre-fix direct ATTR_MODE payload through real VFS code. */
        struct iattr attr = {.ia_valid = ATTR_MODE, .ia_mode = 0555};
        setattr_copy(&idmap, &inode, &attr);
        assert(!S_ISDIR(inode.i_mode) && inode.i_mode == 0555);
        inode.i_mode = S_IFREG | 0444;
        attr.ia_mode = 0444;
        setattr_copy(&idmap, &inode, &attr);
        assert(!S_ISREG(inode.i_mode) && inode.i_mode == 0444);
    } else if (!strcmp(argv[1], "readback-correct")) {
        assert(apply(&inode, 0555) == 0);
        assert(readback(&inode, S_IFDIR | 0555) == 0 && getattrs == 1);
        inode.i_mode = S_IFREG | 0444;
        assert(readback(&inode, S_IFREG | 0444) == 0 && getattrs == 2);
    } else if (!strcmp(argv[1], "readback-no-type")) {
        inode.i_mode = 0555;
        assert(readback(&inode, S_IFDIR | 0555) == -EIO);
    } else if (!strcmp(argv[1], "readback-wrong-type")) {
        inode.i_mode = S_IFREG | 0555;
        assert(readback(&inode, S_IFDIR | 0555) == -EIO);
    } else if (!strcmp(argv[1], "readback-writeable")) {
        inode.i_mode = S_IFDIR | 0755;
        assert(readback(&inode, S_IFDIR | 0555) == -EIO);
        inode.i_mode = S_IFREG | 0644;
        assert(readback(&inode, S_IFREG | 0444) == -EIO);
    } else if (!strcmp(argv[1], "readback-incomplete")) {
        inode.i_mode = S_IFDIR | 0555;
        readback_mask = STATX_TYPE;
        assert(readback(&inode, S_IFDIR | 0555) == -EIO);
        readback_mask = STATX_MODE;
        assert(readback(&inode, S_IFDIR | 0555) == -EIO);
    } else if (!strcmp(argv[1], "readback-denied")) {
        getattr_error = -EACCES;
        assert(readback(&inode, S_IFDIR | 0555) == -EACCES);
        assert(inode.i_mode == (S_IFDIR | 0755) && notifications == 0);
    } else if (!strcmp(argv[1], "readback-authoritative")) {
        inode.i_mode = S_IFDIR | 0555;
        readback_mode = 0555;
        assert(readback(&inode, S_IFDIR | 0555) == -EIO);
        assert(inode.i_mode == (S_IFDIR | 0555) && notifications == 0);
    } else {
        assert(!"unknown case");
    }
    assert(!inode.locked);
    puts("ok");
    return 0;
}
"""


class RamPreserveModeTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        if not shutil.which("cc"):
            raise unittest.SkipTest("native C compiler unavailable")
        cls.tmp = tempfile.TemporaryDirectory(prefix="liuqin-ram-mode-", dir="/tmp/opencode")
        cls.addClassCleanup(cls.tmp.cleanup)
        cls.source = (KERNEL / "tools/liuqin/module_handoff/kernel/liuqin_ramdisk_preserve.c").read_text()
        vfs = (KERNEL / "fs/attr.c").read_text()
        body = (SHIM + function_source(vfs, "void setattr_copy(") + NOTIFY
                + function_source(cls.source, "static int set_mode(")
                + function_source(cls.source, "static int verify_mode(") + MAIN)
        path = Path(cls.tmp.name) / "mode.c"
        path.write_text(body)
        cls.binary = Path(cls.tmp.name) / "mode"
        command = shlex.split(os.environ.get("HOSTCC", "cc")) + [
            "-std=gnu11", "-g", "-O1", "-Wall", "-Wextra", "-fsanitize=address,undefined",
            "-fno-omit-frame-pointer", str(path), "-o", str(cls.binary)]
        result = subprocess.run(command, capture_output=True, text=True, timeout=30)
        if result.returncode:
            raise AssertionError("actual mode functions failed to compile:\n" + result.stderr)

    def check(self, case):
        result = subprocess.run([str(self.binary), case], capture_output=True, text=True, timeout=10)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(result.stdout.strip(), "ok")

    def test_directory_type_survives_readonly_permissions(self): self.check("directory")
    def test_regular_type_survives_readonly_permissions(self): self.check("file")
    def test_input_type_bits_cannot_replace_existing_inode_type(self): self.check("caller-type-bits")
    def test_real_notify_error_propagates_without_mutating_inode(self): self.check("notify-error")
    def test_all_valid_non_symlink_types_retained(self): self.check("all-types")
    def test_real_vfs_setgid_drop_not_bypassed(self): self.check("setgid-policy")
    def test_repeated_mode_setting_retains_type_and_releases_lock(self): self.check("repeat")
    def test_old_direct_mode_payload_reproduces_type_loss(self): self.check("legacy")
    def test_vfs_readback_confirms_full_directory_and_file_modes(self): self.check("readback-correct")
    def test_vfs_readback_rejects_missing_type_bits(self): self.check("readback-no-type")
    def test_vfs_readback_rejects_wrong_type_even_with_correct_permissions(self): self.check("readback-wrong-type")
    def test_vfs_readback_rejects_writeable_copied_files_and_directories(self): self.check("readback-writeable")
    def test_vfs_readback_requires_both_type_and_permission_result_bits(self): self.check("readback-incomplete")
    def test_vfs_getattr_access_denial_propagates_without_setting_mode(self): self.check("readback-denied")
    def test_vfs_result_not_direct_inode_field_is_authoritative(self): self.check("readback-authoritative")

    def test_mode_is_computed_under_inode_lock_like_normal_chmod(self):
        body = function_source(self.source, "static int set_mode(")
        self.assertLess(body.index("inode_lock"), body.index("attr.ia_mode ="))
        self.assertLess(body.index("attr.ia_mode ="), body.index("ret = notify_change("))
        self.assertIn("(mode & S_IALLUGO) | (inode->i_mode & ~S_IALLUGO)", body)
        self.assertNotIn("ATTR_FORCE", body)
        self.assertNotIn("inode->i_mode =", body)
        self.assertIn("return ret;", body)

    def test_saved_mode_checks_precede_observer_and_surround_policy_label_restore(self):
        init = function_source(self.source, "static int __init liuqin_ramdisk_preserve_init(")
        policy = function_source(self.source, "static int restore_policy_labels(")
        verify = function_source(self.source, "static int verify_saved_modes(")
        self.assertLess(init.index('verify_saved_modes("first-stage-complete")'),
                        init.index("register_blocking_lsm_notifier"))
        self.assertLess(policy.index('verify_saved_modes("policy-before-labels")'),
                        policy.index("ret = label_path("))
        self.assertGreater(policy.index('verify_saved_modes("policy-after-labels")'),
                           policy.index('report_effective_label("root-after"'))
        self.assertIn("S_IFDIR | 0555", verify)
        self.assertIn("S_IFREG | 0444", verify)
        self.assertIn("return handoff_fail", verify)
        self.assertIn("return NOTIFY_DONE;", policy)
        self.assertNotIn("NOTIFY_STOP", policy)


if __name__ == "__main__":
    unittest.main()
