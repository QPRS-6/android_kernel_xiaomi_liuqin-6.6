// SPDX-License-Identifier: GPL-2.0
/*
 * Dump the devices still stuck behind a missing supplier so the audio
 * bring-up problem can be diagnosed without root on the device.
 */

#include <linux/delay.h>
#include <linux/fs.h>
#include <linux/init.h>
#include <linux/kobject.h>
#include <linux/sysfs.h>
#include <linux/kernel.h>
#include <linux/string.h>
#include <linux/workqueue.h>

#define LIUQIN_DIAG_SIZE	8192

static char liuqin_diag_buf[LIUQIN_DIAG_SIZE];
static struct delayed_work liuqin_diag_work;
static int liuqin_diag_rounds;

int deferred_probe_names(char *buf, size_t len);

static int liuqin_diag_write_file(const char *path, const char *buf, size_t len)
{
	loff_t pos = 0;
	ssize_t rc;
	struct file *f;

	f = filp_open(path, O_WRONLY | O_CREAT | O_TRUNC, 0644);
	if (IS_ERR(f))
		return PTR_ERR(f);
	rc = kernel_write(f, buf, len, &pos);
	filp_close(f, NULL);
	return rc == (ssize_t)len ? 0 : -EIO;
}

static ssize_t liuqin_defer_show(struct kobject *kobj,
				 struct kobj_attribute *attr, char *buf)
{
	return deferred_probe_names(buf, PAGE_SIZE - 1);
}

static struct kobj_attribute liuqin_defer_attr =
	__ATTR(liuqin_deferred, 0444, liuqin_defer_show, NULL);

static void liuqin_diag_work_fn(struct work_struct *work)
{
	int count;

	memset(liuqin_diag_buf, 0, sizeof(liuqin_diag_buf));
	count = deferred_probe_names(liuqin_diag_buf,
				     sizeof(liuqin_diag_buf) - 1);
	pr_err("liuqin-defer: round %d, %d device(s) still deferred\n",
	       ++liuqin_diag_rounds, count);
	if (count)
		pr_err("%s", liuqin_diag_buf);

	liuqin_diag_write_file("/data/local/tmp/liuqin-deferred.txt",
			       liuqin_diag_buf, strlen(liuqin_diag_buf));
	liuqin_diag_write_file("/dev/liuqin-deferred.txt",
			       liuqin_diag_buf, strlen(liuqin_diag_buf));

	if (liuqin_diag_rounds < 4)
		schedule_delayed_work(&liuqin_diag_work, msecs_to_jiffies(20000));
}

static int __init liuqin_diag_init(void)
{
	if (sysfs_create_file(kernel_kobj, &liuqin_defer_attr.attr))
		pr_err("liuqin-defer: sysfs attribute not created\n");
	INIT_DELAYED_WORK(&liuqin_diag_work, liuqin_diag_work_fn);
	schedule_delayed_work(&liuqin_diag_work, msecs_to_jiffies(25000));
	return 0;
}
late_initcall(liuqin_diag_init);
