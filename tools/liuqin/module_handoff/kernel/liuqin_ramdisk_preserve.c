// SPDX-License-Identifier: GPL-2.0-only
/*
 * Opt-in RAM-only ramdisk preservation. The kernel's disabled static UMH
 * remains disabled; no helper, shell, new init, ABI bypass or policy changes.
 * All VFS operations run synchronously in the genuine first-stage PID1 before
 * policy setup. The generated manifest fixes every path, size, hash and label.
 */
#include <crypto/sha2.h>
#include <linux/cred.h>
#include <linux/err.h>
#include <linux/fs.h>
#include <linux/hex.h>
#include <linux/init.h>
#include <linux/magic.h>
#include <linux/mm_types.h>
#include <linux/module.h>
#include <linux/moduleparam.h>
#include <linux/mount.h>
#include <linux/namei.h>
#include <linux/notifier.h>
#include <linux/path.h>
#include <linux/sched.h>
#include <linux/security.h>
#include <linux/slab.h>
#include <linux/string.h>
#include <linux/utsname.h>
#include <linux/xattr.h>

struct handoff_file {
	const char *source;
	const char *destination;
	const char *sha256;
	unsigned long bytes;
	const char *label;
};

#include "manifest.h"

#define HANDOFF_ROOT "/dev/liuqin-module-handoff"
#define VENDOR_LABEL "u:object_r:vendor_file:s0"
#define CONFIG_LABEL "u:object_r:vendor_configs_file:s0"
#define COPY_BUFFER_SIZE (64 * 1024)
#define BOOT_ROUTE_HASH_MAX (8 * 1024 * 1024)

static bool enabled;
module_param(enabled, bool, 0400);
MODULE_PARM_DESC(enabled, "Permit fixed RAM-only preservation during first-stage PID1");

struct handoff_directory {
	const char *path;
	const char *label;
};

static const struct handoff_directory directories[] = {
	{ HANDOFF_ROOT, VENDOR_LABEL },
	{ HANDOFF_ROOT "/modules", VENDOR_LABEL },
	{ HANDOFF_ROOT "/vendor-original", VENDOR_LABEL },
	{ HANDOFF_ROOT "/vendor-lower", VENDOR_LABEL },
	{ HANDOFF_ROOT "/vendor-lower/etc", CONFIG_LABEL },
	{ HANDOFF_ROOT "/vendor-lower/etc/wifi", CONFIG_LABEL },
	{ HANDOFF_ROOT "/vendor-lower/etc/audio", CONFIG_LABEL },
	{ HANDOFF_ROOT "/vendor-lower/etc/audio/sku_cape_qssi", CONFIG_LABEL },
	{ HANDOFF_ROOT "/vendor-lower/lib", VENDOR_LABEL },
	{ HANDOFF_ROOT "/vendor-lower/lib/modules", VENDOR_LABEL },
};

/* Held dentries survive SwitchRoot; only these newly created RAM objects. */
static struct path saved_directories[ARRAY_SIZE(directories)];
static struct path saved_files[ARRAY_SIZE(handoff_files)];
static bool policy_notification_seen;

static int handoff_fail(const char *operation, const char *path, int ret)
{
	pr_err("liuqin-ramdisk-preserve: FAIL %s %s errno=%d; no readiness publication\n",
	       operation, path, ret);
	return ret ?: -EIO;
}

static bool ram_filesystem(struct super_block *sb)
{
	return sb->s_magic == TMPFS_MAGIC || sb->s_magic == RAMFS_MAGIC;
}

static int first_stage_guard(struct path *dev)
{
	struct path init;
	struct file *exe;
	int ret;

	if (task_pid_nr(current) != 1 || !current->mm ||
	    !uid_eq(current_euid(), GLOBAL_ROOT_UID) ||
	    strcmp(init_utsname()->release, HANDOFF_KERNEL_RELEASE) ||
	    strncmp(init_utsname()->version, HANDOFF_KERNEL_BUILD " ",
		    sizeof(HANDOFF_KERNEL_BUILD)) ||
	    strcmp(init_utsname()->machine, "aarch64"))
		return -EPERM;

	ret = kern_path("/init", LOOKUP_NO_SYMLINKS, &init);
	if (ret)
		return ret;
	/* PID1 is this task, so it cannot concurrently exec while in module init. */
	exe = rcu_dereference_protected(current->mm->exe_file, 1);
	if (!exe || file_inode(exe) != d_inode(init.dentry) ||
	    !S_ISREG(d_inode(init.dentry)->i_mode) ||
	    !ram_filesystem(d_inode(init.dentry)->i_sb))
		ret = -EPERM;
	path_put(&init);
	if (ret)
		return ret;
	ret = kern_path("/dev", LOOKUP_DIRECTORY | LOOKUP_NO_SYMLINKS, dev);
	if (ret)
		return ret;
	if (d_inode(dev->dentry)->i_sb->s_magic != TMPFS_MAGIC) {
		path_put(dev);
		return -EINVAL;
	}
	return 0;
}

/*
 * A ramfs /init and a second-stage message do not identify normal Android.
 * ABL can supply recovery resources in addition to the packaged ramdisks.
 * Observe only fixed, non-key paths in PID1's current namespace. Do not select
 * a boot mode, hide recovery, mount partitions, or bypass a failed VFS lookup.
 */
static int boot_route_digest(const struct path *path, loff_t bytes, char *hex)
{
	struct sha256_state sha;
	unsigned char digest[SHA256_DIGEST_SIZE];
	struct file *file;
	void *buffer;
	loff_t position = 0;
	ssize_t n;
	int ret = 0;

	if (bytes < 0 || bytes > BOOT_ROUTE_HASH_MAX)
		return -EFBIG;
	/* Open the held, resolved path with the ordinary current-credential checks. */
	file = dentry_open(path, O_RDONLY, current_cred());
	if (IS_ERR(file))
		return PTR_ERR(file);
	buffer = kmalloc(COPY_BUFFER_SIZE, GFP_KERNEL);
	if (!buffer) {
		ret = -ENOMEM;
		goto close;
	}
	sha256_init(&sha);
	while ((n = kernel_read(file, buffer, COPY_BUFFER_SIZE, &position)) != 0) {
		if (n < 0) {
			ret = n;
			goto out;
		}
		if (position > bytes) {
			ret = -ESTALE;
			goto out;
		}
		sha256_update(&sha, buffer, n);
	}
	if (position != bytes) {
		ret = -ESTALE;
		goto out;
	}
	sha256_final(&sha, digest);
	bin2hex(hex, digest, sizeof(digest));
	hex[2 * SHA256_DIGEST_SIZE] = '\0';
out:
	kfree(buffer);
close:
	filp_close(file, NULL);
	return ret;
}

static void observe_boot_route_path(const char *stage, const char *name, bool hash)
{
	char hex[2 * SHA256_DIGEST_SIZE + 1];
	struct file *exe;
	struct kstat stat;
	struct path path;
	int ret;

	/* IsRecoveryMode() uses access(F_OK), which follows the final symlink. */
	ret = kern_path(name, LOOKUP_FOLLOW, &path);
	if (ret) {
		pr_info("liuqin-boot-route: stage=%s path=%s state=lookup-error errno=%d\n",
			stage, name, ret);
		return;
	}
	ret = vfs_getattr(&path, &stat, STATX_TYPE | STATX_MODE | STATX_SIZE,
			 AT_STATX_SYNC_AS_STAT);
	if (ret || (stat.result_mask & (STATX_TYPE | STATX_MODE | STATX_SIZE)) !=
	    (STATX_TYPE | STATX_MODE | STATX_SIZE)) {
		pr_info("liuqin-boot-route: stage=%s path=%s state=getattr-error errno=%d\n",
			stage, name, ret ?: -EIO);
		goto put;
	}
	exe = current->mm ? rcu_dereference_protected(current->mm->exe_file, 1) : NULL;
	pr_info("liuqin-boot-route: stage=%s path=%s state=present mode=%#o sb_magic=%#lx bytes=%lld exe_match=%u\n",
		stage, name, stat.mode, d_inode(path.dentry)->i_sb->s_magic,
		(long long)stat.size, exe && file_inode(exe) == d_inode(path.dentry) ? 1U : 0U);
	if (hash && S_ISREG(stat.mode)) {
		ret = boot_route_digest(&path, stat.size, hex);
		if (ret)
			pr_info("liuqin-boot-route: stage=%s path=%s hash-error errno=%d\n",
				stage, name, ret);
		else
			pr_info("liuqin-boot-route: stage=%s path=%s sha256=%s bytes=%lld\n",
				stage, name, hex, (long long)stat.size);
	}
put:
	path_put(&path);
}

static void observe_first_stage_boot_route(void)
{
	pr_info("liuqin-boot-route: readonly first-stage observations; not boot-mode selection or mount proof\n");
	observe_boot_route_path("first-stage", "/init", true);
	observe_boot_route_path("first-stage", "/system/bin/init", true);
	observe_boot_route_path("first-stage", "/system/bin/recovery", false);
	observe_boot_route_path("first-stage", "/etc/recovery.fstab", true);
	observe_boot_route_path("first-stage", "/first_stage_ramdisk/fstab.qcom", true);
	observe_boot_route_path("first-stage", "/system/etc/ramdisk/build.prop", true);
}

static void observe_policy_boot_route(void)
{
	pr_info("liuqin-boot-route: readonly policy-stage observations; denied reads remain unknown\n");
	observe_boot_route_path("policy-stage", "/system/bin/init", true);
	observe_boot_route_path("policy-stage", "/system/bin/recovery", false);
	observe_boot_route_path("policy-stage", "/system_ext/etc/init", false);
	observe_boot_route_path("policy-stage", "/vendor/etc/init", false);
}

static int verify_mode(const struct path *path, umode_t expected)
{
	struct kstat stat;
	int ret;

	/* Ordinary VFS getattr keeps the filesystem and LSM checks in place. */
	ret = vfs_getattr(path, &stat, STATX_TYPE | STATX_MODE,
			 AT_STATX_SYNC_AS_STAT);
	if (ret)
		return ret;
	if ((stat.result_mask & (STATX_TYPE | STATX_MODE)) !=
	    (STATX_TYPE | STATX_MODE) ||
	    (stat.mode & (S_IFMT | S_IALLUGO)) != expected)
		return -EIO;
	return 0;
}

static int label_path(struct path *path, const char *label)
{
	char check[128];
	ssize_t count;
	int ret;

	ret = vfs_setxattr(mnt_idmap(path->mnt), path->dentry,
			  XATTR_NAME_SELINUX, label, strlen(label), 0);
	if (ret)
		return ret;
	count = vfs_getxattr(mnt_idmap(path->mnt), path->dentry,
			    XATTR_NAME_SELINUX, check, sizeof(check));
	/* Filesystem xattrs omit NUL; SELinux's effective-context getter includes it. */
	if (count == strlen(label) + 1 && check[count - 1] == '\0')
		count--;
	if (count != strlen(label) || memcmp(check, label, strlen(label)))
		return count < 0 ? count : -EIO;
	return 0;
}

static void report_effective_label(const char *description, struct path *path)
{
	char context[128] = { 0 };
	ssize_t count;

	count = vfs_getxattr(mnt_idmap(path->mnt), path->dentry,
			    XATTR_NAME_SELINUX, context, sizeof(context) - 1);
	if (count >= 0) {
		context[count] = '\0';
		pr_info("liuqin-ramdisk-preserve: policy-effective %s context=%s\n",
			description, context);
	} else {
		pr_err("liuqin-ramdisk-preserve: policy-effective %s read failed=%zd\n",
		       description, count);
	}
}

static int verify_saved_modes(const char *stage)
{
	size_t i;
	int ret;

	for (i = 0; i < ARRAY_SIZE(saved_directories); i++) {
		ret = verify_mode(&saved_directories[i], S_IFDIR | 0555);
		if (ret)
			return handoff_fail("VFS directory type/mode readback",
					    directories[i].path, ret);
		pr_info("liuqin-ramdisk-preserve: mode-type verified %s %s directory=040555\n",
			stage, directories[i].path);
	}
	for (i = 0; i < ARRAY_SIZE(saved_files); i++) {
		ret = verify_mode(&saved_files[i], S_IFREG | 0444);
		if (ret)
			return handoff_fail("VFS file type/mode readback",
					    handoff_files[i].destination, ret);
		if (!strcmp(handoff_files[i].destination, "init.rc"))
			pr_info("liuqin-ramdisk-preserve: mode-type verified %s wrapper regular=0100444\n",
				stage);
	}
	pr_info("liuqin-ramdisk-preserve: actually VFS-readback-verified %zu RAM inode types/modes at %s; directories=0555 files=0444\n",
		ARRAY_SIZE(saved_directories) + ARRAY_SIZE(saved_files), stage);
	return 0;
}

static void release_saved_paths(void)
{
	size_t i;

	for (i = 0; i < ARRAY_SIZE(saved_files); i++) {
		if (saved_files[i].dentry) {
			path_put(&saved_files[i]);
			memset(&saved_files[i], 0, sizeof(saved_files[i]));
		}
	}
	for (i = 0; i < ARRAY_SIZE(saved_directories); i++) {
		if (saved_directories[i].dentry) {
			path_put(&saved_directories[i]);
			memset(&saved_directories[i], 0, sizeof(saved_directories[i]));
		}
	}
}

static int restore_policy_labels(struct notifier_block *nb, unsigned long event,
				 void *unused)
{
	size_t i;
	int ret;

	if (event != LSM_POLICY_CHANGE || policy_notification_seen)
		return NOTIFY_DONE;
	policy_notification_seen = true;

	/* Initial policy load by PID1 alone does not identify normal userspace. */
	if (task_pid_nr(current) != 1 || !uid_eq(current_euid(), GLOBAL_ROOT_UID) ||
	    strcmp(init_utsname()->release, HANDOFF_KERNEL_RELEASE) ||
	    strncmp(init_utsname()->version, HANDOFF_KERNEL_BUILD " ",
		    sizeof(HANDOFF_KERNEL_BUILD))) {
		handoff_fail("policy bootstrap PID1 identity", HANDOFF_ROOT, -EPERM);
		goto done;
	}
	observe_policy_boot_route();

	/*
	 * fs_use_trans tmpfs ignores pre-policy backing xattrs on initial label
	 * assignment. Now that policy types exist, restore only the copied RAM
	 * objects with ordinary VFS relabel checks. Do not alter enforcement,
	 * credentials, policy data, return values, or any SELinux hook.
	 * This notifier never rejects or changes the policy-load event.
	 */
	pr_info("liuqin-ramdisk-preserve: initial policy notification, checking actual RAM labels\n");
	ret = verify_saved_modes("policy-before-labels");
	if (ret)
		goto done;
	report_effective_label("root-before", &saved_directories[0]);
	for (i = 0; i < ARRAY_SIZE(handoff_files); i++)
		if (!strcmp(handoff_files[i].destination, "init.rc"))
			report_effective_label("wrapper-before", &saved_files[i]);

	for (i = 0; i < ARRAY_SIZE(saved_directories); i++) {
		ret = label_path(&saved_directories[i], directories[i].label);
		if (ret) {
			handoff_fail("ordinary VFS policy-label restore", directories[i].path, ret);
			goto done;
		}
	}
	for (i = 0; i < ARRAY_SIZE(saved_files); i++) {
		ret = label_path(&saved_files[i], handoff_files[i].label);
		if (ret) {
			handoff_fail("ordinary VFS policy-label restore", handoff_files[i].destination, ret);
			goto done;
		}
		if (!strcmp(handoff_files[i].destination, "init.rc"))
			report_effective_label("wrapper-after", &saved_files[i]);
	}
	report_effective_label("root-after", &saved_directories[0]);
	ret = verify_saved_modes("policy-after-labels");
	if (ret)
		goto done;
	pr_info("liuqin-ramdisk-preserve: actually restored and effective-readback-verified %zu RAM labels after initial policy; normal Enforcing/mounts/loader still need evidence\n",
		ARRAY_SIZE(saved_directories) + ARRAY_SIZE(saved_files));
done:
	release_saved_paths();
	return NOTIFY_DONE;
}

static struct notifier_block policy_notifier = {
	.notifier_call = restore_policy_labels,
};

static int set_mode(struct path *path, umode_t mode)
{
	struct iattr attr = { .ia_valid = ATTR_MODE };
	struct inode *inode = d_inode(path->dentry);
	int ret;

	inode_lock(inode);
	/* notify_change() expects the full mode, not chmod's permission bits. */
	attr.ia_mode = (mode & S_IALLUGO) | (inode->i_mode & ~S_IALLUGO);
	ret = notify_change(mnt_idmap(path->mnt), path->dentry, &attr, NULL);
	inode_unlock(inode);
	return ret;
}

static int make_directory(const struct handoff_directory *dir, struct path *dev)
{
	struct path parent, created;
	struct dentry *dentry;
	int ret;

	dentry = kern_path_create(AT_FDCWD, dir->path, &parent,
				  LOOKUP_DIRECTORY | LOOKUP_NO_SYMLINKS);
	if (IS_ERR(dentry))
		return PTR_ERR(dentry);
	if (parent.mnt != dev->mnt || d_inode(parent.dentry)->i_sb !=
	    d_inode(dev->dentry)->i_sb) {
		ret = -EXDEV;
		goto done;
	}
	ret = vfs_mkdir(mnt_idmap(parent.mnt), d_inode(parent.dentry), dentry, 0755);
done:
	done_path_create(&parent, dentry);
	if (ret)
		return ret;
	ret = kern_path(dir->path, LOOKUP_DIRECTORY | LOOKUP_NO_SYMLINKS, &created);
	if (!ret) {
		ret = label_path(&created, dir->label);
		path_put(&created);
	}
	return ret;
}

static int source_open(const struct handoff_file *item, struct file **file)
{
	struct path path;
	struct inode *inode;
	int ret;

	ret = kern_path(item->source, LOOKUP_NO_SYMLINKS, &path);
	if (ret)
		return ret;
	inode = d_inode(path.dentry);
	if (!S_ISREG(inode->i_mode) || !uid_eq(inode->i_uid, GLOBAL_ROOT_UID) ||
	    !ram_filesystem(inode->i_sb) || i_size_read(inode) != item->bytes) {
		path_put(&path);
		return -EINVAL;
	}
	*file = filp_open(item->source, O_RDONLY | O_NOFOLLOW, 0);
	if (IS_ERR(*file)) {
		ret = PTR_ERR(*file);
		*file = NULL;
	} else if (file_inode(*file) != inode) {
		filp_close(*file, NULL);
		*file = NULL;
		ret = -ESTALE;
	}
	path_put(&path);
	return ret;
}

static int hash_file(struct file *file, struct file *output, void *buffer,
		     const struct handoff_file *item)
{
	struct sha256_state sha;
	unsigned char digest[SHA256_DIGEST_SIZE];
	char hex[2 * SHA256_DIGEST_SIZE + 1];
	loff_t position = 0, written = 0;
	ssize_t n;

	sha256_init(&sha);
	while ((n = kernel_read(file, buffer, COPY_BUFFER_SIZE, &position)) != 0) {
		ssize_t done = 0;

		if (n < 0)
			return n;
		if (position > item->bytes)
			return -EFBIG;
		sha256_update(&sha, buffer, n);
		while (output && done < n) {
			ssize_t count = kernel_write(output, buffer + done, n - done, &written);

			if (count <= 0)
				return count ?: -EIO;
			done += count;
		}
	}
	if (position != item->bytes)
		return -EIO;
	sha256_final(&sha, digest);
	bin2hex(hex, digest, sizeof(digest));
	hex[sizeof(hex) - 1] = '\0';
	return strcmp(hex, item->sha256) ? -EIO : 0;
}

static int copy_item(const struct handoff_file *item, struct path *dev,
		     void *buffer, bool copy, struct path *saved)
{
	char destination[256];
	struct file *source = NULL, *output = NULL;
	int ret;

	ret = source_open(item, &source);
	if (ret)
		return ret;
	if (copy) {
		if (snprintf(destination, sizeof(destination), HANDOFF_ROOT "/%s",
			     item->destination) >= sizeof(destination)) {
			ret = -ENAMETOOLONG;
			goto out;
		}
		output = filp_open(destination, O_CREAT | O_EXCL | O_RDWR | O_NOFOLLOW, 0444);
		if (IS_ERR(output)) {
			ret = PTR_ERR(output);
			output = NULL;
			goto out;
		}
		if (output->f_path.mnt != dev->mnt || file_inode(output)->i_sb !=
		    d_inode(dev->dentry)->i_sb) {
			ret = -EXDEV;
			goto out;
		}
	}
	ret = hash_file(source, output, buffer, item);
	if (!ret && output)
		ret = hash_file(output, NULL, buffer, item);
	if (!ret && output)
		ret = label_path(&output->f_path, item->label);
	if (!ret && output)
		ret = set_mode(&output->f_path, 0444);
	if (!ret && output)
		ret = verify_mode(&output->f_path, S_IFREG | 0444);
	if (!ret && output && saved) {
		*saved = output->f_path;
		path_get(saved);
	}
out:
	if (output)
		filp_close(output, NULL);
	filp_close(source, NULL);
	return ret;
}

static int __init liuqin_ramdisk_preserve_init(void)
{
	struct path dev;
	void *buffer;
	size_t i, init_rc = ARRAY_SIZE(handoff_files);
	int ret;

	if (!enabled)
		return -EPERM;
	/* Pre-policy labels need a real backing xattr, not an in-core fallback. */
	if (!IS_ENABLED(CONFIG_TMPFS_XATTR))
		return handoff_fail("tmpfs backing xattrs required", "/dev", -EOPNOTSUPP);
	ret = first_stage_guard(&dev);
	if (ret)
		return handoff_fail("first-stage identity/tmpfs", "/init", ret);
	observe_first_stage_boot_route();
	buffer = kmalloc(COPY_BUFFER_SIZE, GFP_KERNEL);
	if (!buffer) {
		ret = -ENOMEM;
		goto out;
	}

	/* Every original is verified before any destination is created. */
	for (i = 0; i < ARRAY_SIZE(handoff_files); i++) {
		ret = copy_item(&handoff_files[i], &dev, buffer, false, NULL);
		if (ret) {
			ret = handoff_fail("source size/type/digest", handoff_files[i].source, ret);
			goto out;
		}
		if (!strcmp(handoff_files[i].destination, "init.rc"))
			init_rc = i;
	}
	if (init_rc == ARRAY_SIZE(handoff_files)) {
		ret = -EINVAL;
		goto out;
	}
	for (i = 0; i < ARRAY_SIZE(directories); i++) {
		ret = make_directory(&directories[i], &dev);
		if (ret) {
			ret = handoff_fail("new directory/label", directories[i].path, ret);
			goto out;
		}
		ret = kern_path(directories[i].path, LOOKUP_DIRECTORY | LOOKUP_NO_SYMLINKS,
				&saved_directories[i]);
		if (ret)
			goto out;
	}
	for (i = 0; i < ARRAY_SIZE(handoff_files); i++) {
		if (i == init_rc)
			continue;
		ret = copy_item(&handoff_files[i], &dev, buffer, true, &saved_files[i]);
		if (ret) {
			ret = handoff_fail("RAM copy/readback/label", handoff_files[i].source, ret);
			goto out;
		}
	}
	/* Publish the wrapper only after all its inputs have actually been copied. */
	ret = copy_item(&handoff_files[init_rc], &dev, buffer, true, &saved_files[init_rc]);
	if (ret) {
		ret = handoff_fail("wrapper copy/readback", handoff_files[init_rc].source, ret);
		goto out;
	}
	for (i = ARRAY_SIZE(directories); i; i--) {
		struct path dir;

		ret = kern_path(directories[i - 1].path, LOOKUP_DIRECTORY | LOOKUP_NO_SYMLINKS, &dir);
		if (ret)
			goto out;
		ret = set_mode(&dir, 0555);
		if (!ret)
			ret = verify_mode(&dir, S_IFDIR | 0555);
		path_put(&dir);
		if (ret)
			goto out;
	}
	ret = verify_saved_modes("first-stage-complete");
	if (ret)
		goto out;
	ret = register_blocking_lsm_notifier(&policy_notifier);
	if (ret) {
		handoff_fail("initial policy label observer registration", HANDOFF_ROOT, ret);
		goto out;
	}
	pr_info("liuqin-ramdisk-preserve: actually copied and readback-verified %zu files in /dev RAM; static UMH unchanged; second-stage read-only mounts still need validation\n",
		ARRAY_SIZE(handoff_files));
out:
	if (ret)
		release_saved_paths();
	kfree(buffer);
	path_put(&dev);
	/* A partial new RAM directory is not reused or recursively deleted. */
	return ret;
}
module_init(liuqin_ramdisk_preserve_init);

MODULE_IMPORT_NS(VFS_internal_I_am_really_a_filesystem_and_am_NOT_a_driver);
MODULE_LICENSE("GPL");
MODULE_DESCRIPTION("Opt-in fixed RAM filesystem handoff; no usermode helper execution");
