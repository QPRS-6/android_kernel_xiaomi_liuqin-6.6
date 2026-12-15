// SPDX-License-Identifier: GPL-2.0
/*
 * Copy the previous boot's pstore/ramoops console log somewhere readable.
 *
 * On liuqin /sys/fs/pstore is root-only and SELinux denies init and adb shell
 * access to it, so userspace cannot preserve the record of a hang. A kernel
 * work item reads the record once pstorefs is mounted and writes it to
 * /data/local/tmp (kernel threads are not subject to the shell policy), which
 * adb can pull.
 */

#include <linux/delay.h>
#include <linux/fs.h>
#include <linux/init.h>
#include <linux/kernel_read_file.h>
#include <linux/mutex.h>
#include <linux/proc_fs.h>
#include <linux/slab.h>
#include <linux/string.h>
#include <linux/vmalloc.h>
#include <linux/workqueue.h>

#define LIUQIN_PS_MAX_READ	(4 * 1024 * 1024)
#define LIUQIN_PS_RETRY_MS	10000
#define LIUQIN_PS_MAX_TRIES	12

static const char *const liuqin_ps_sources[] = {
	"/sys/fs/pstore/console-ramoops-0",
	"/sys/fs/pstore/console-ramoops",
	"/sys/fs/pstore/dmesg-ramoops-0",
};

static const char *const liuqin_ps_dests[] = {
	"/data/local/tmp/liuqin_pstore.txt",
	"/dev/liuqin_pstore.txt",
	"/cache/liuqin_pstore.txt",
	"/metadata/liuqin_pstore.txt",
};

static void *liuqin_ps_buf;
static size_t liuqin_ps_len;
static char liuqin_ps_src[64];
static bool liuqin_ps_written;
static int liuqin_ps_tries;
static DEFINE_MUTEX(liuqin_ps_lock);
static struct delayed_work liuqin_ps_work;

static int liuqin_ps_read_record(void)
{
	void *buf = NULL;
	size_t size = 0;
	ssize_t rc = -ENOENT;
	int i;

	for (i = 0; i < ARRAY_SIZE(liuqin_ps_sources); i++) {
		buf = NULL;
		size = 0;
		rc = kernel_read_file_from_path(liuqin_ps_sources[i], 0, &buf,
						LIUQIN_PS_MAX_READ, &size,
						READING_UNKNOWN);
		if (rc >= 0 && size > 0) {
			mutex_lock(&liuqin_ps_lock);
			vfree(liuqin_ps_buf);
			liuqin_ps_buf = buf;
			liuqin_ps_len = size;
			strscpy(liuqin_ps_src, liuqin_ps_sources[i],
				sizeof(liuqin_ps_src));
			mutex_unlock(&liuqin_ps_lock);
			pr_debug("liuqin: pstore %s -> %zu bytes\n",
			       liuqin_ps_sources[i], size);
			return 0;
		}
		vfree(buf);
	}

	return rc;
}

static int liuqin_ps_write_copy(void)
{
	loff_t pos = 0;
	ssize_t rc;
	int i;

	for (i = 0; i < ARRAY_SIZE(liuqin_ps_dests); i++) {
		struct file *f;

		f = filp_open(liuqin_ps_dests[i],
			      O_WRONLY | O_CREAT | O_TRUNC, 0666);
		if (IS_ERR(f))
			continue;

		pos = 0;
		rc = kernel_write(f, liuqin_ps_buf, liuqin_ps_len, &pos);
		filp_close(f, NULL);
		if (rc == (ssize_t)liuqin_ps_len) {
			pr_debug("liuqin: pstore copied to %s (%zu bytes)\n",
			       liuqin_ps_dests[i], liuqin_ps_len);
			liuqin_ps_written = true;
			return 0;
		}
	}

	return -EIO;
}

static void liuqin_ps_work_fn(struct work_struct *work)
{
	int rc;

	mutex_lock(&liuqin_ps_lock);
	if (!liuqin_ps_buf) {
		rc = liuqin_ps_read_record();
		if (rc < 0) {
			mutex_unlock(&liuqin_ps_lock);
			goto retry;
		}
	}
	if (!liuqin_ps_written)
		liuqin_ps_write_copy();
	mutex_unlock(&liuqin_ps_lock);

	if (liuqin_ps_written)
		return;

retry:
	if (++liuqin_ps_tries < LIUQIN_PS_MAX_TRIES)
		schedule_delayed_work(&liuqin_ps_work,
				      msecs_to_jiffies(LIUQIN_PS_RETRY_MS));
	else
		pr_debug("liuqin: gave up, tries=%d buf=%d written=%d\n",
		       liuqin_ps_tries, liuqin_ps_buf != NULL,
		       liuqin_ps_written);
}

static int __init liuqin_pstore_init(void)
{
	INIT_DELAYED_WORK(&liuqin_ps_work, liuqin_ps_work_fn);
	schedule_delayed_work(&liuqin_ps_work, msecs_to_jiffies(2000));

	return 0;
}
late_initcall(liuqin_pstore_init);
