// SPDX-License-Identifier: GPL-2.0
/*
 * Persistent /dev/kmsg capture for liuqin bring-up.
 *
 * The device freezes hard after a few minutes of uptime and the printk ring is
 * lost on reboot. Every ten seconds this appends the newest kernel messages to
 * /data/local/tmp/liuqin-kmsg.log so the tail survives a watchdog reset.
 */

#include <linux/delay.h>
#include <linux/fs.h>
#include <linux/init.h>
#include <linux/kernel.h>
#include <linux/string.h>
#include <linux/workqueue.h>

#define LIUQIN_KMSG_LOG		"/data/local/tmp/liuqin-kmsg.log"
#define LIUQIN_KMSG_BUF		65536
#define LIUQIN_KMSG_KEEP	49152
#define LIUQIN_KMSG_RECORD	4096

static char liuqin_kmsg_buf[LIUQIN_KMSG_BUF];
static size_t liuqin_kmsg_len;
static struct delayed_work liuqin_kmsg_work;
static struct file *liuqin_kmsg_dev;

static void liuqin_kmsg_drain(void)
{
	loff_t pos = 0;
	char *rec;
	ssize_t rc;

	if (!liuqin_kmsg_dev) {
		liuqin_kmsg_dev = filp_open("/dev/kmsg",
					    O_RDONLY | O_NONBLOCK, 0);
		if (IS_ERR(liuqin_kmsg_dev)) {
			liuqin_kmsg_dev = NULL;
			return;
		}
	}

	rec = kmalloc(LIUQIN_KMSG_RECORD, GFP_KERNEL);
	if (!rec)
		return;

	for (;;) {
		rc = kernel_read(liuqin_kmsg_dev, rec, LIUQIN_KMSG_RECORD - 1,
				 &pos);
		if (rc <= 0)
			break;
		if (liuqin_kmsg_len + rc >= LIUQIN_KMSG_BUF) {
			memmove(liuqin_kmsg_buf,
				liuqin_kmsg_buf + LIUQIN_KMSG_KEEP,
				liuqin_kmsg_len - LIUQIN_KMSG_KEEP);
			liuqin_kmsg_len -= LIUQIN_KMSG_KEEP;
		}
		memcpy(liuqin_kmsg_buf + liuqin_kmsg_len, rec, rc);
		liuqin_kmsg_len += rc;
	}
	kfree(rec);
}

static void liuqin_kmsg_flush(void)
{
	struct file *f;
	loff_t pos = 0;

	if (!liuqin_kmsg_len)
		return;

	f = filp_open(LIUQIN_KMSG_LOG, O_WRONLY | O_CREAT | O_TRUNC, 0644);
	if (IS_ERR(f))
		return;
	kernel_write(f, liuqin_kmsg_buf, liuqin_kmsg_len, &pos);
	filp_close(f, NULL);
}

static void liuqin_kmsg_work_fn(struct work_struct *work)
{
	liuqin_kmsg_drain();
	liuqin_kmsg_flush();
	schedule_delayed_work(&liuqin_kmsg_work, msecs_to_jiffies(10000));
}

static int __init liuqin_kmsg_init(void)
{
	INIT_DELAYED_WORK(&liuqin_kmsg_work, liuqin_kmsg_work_fn);
	schedule_delayed_work(&liuqin_kmsg_work, msecs_to_jiffies(15000));

	return 0;
}
late_initcall(liuqin_kmsg_init);
