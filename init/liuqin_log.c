// SPDX-License-Identifier: GPL-2.0
/*
 * Persistent kernel log ring for liuqin.
 *
 * pstore/ramoops does not survive on this device, so the only way to see what
 * the kernel printed right before a hang is to keep the text ourselves.
 *
 * Two 1 MiB slots live in the ramoops reserved area (0xa7000000). Every boot
 * writes into the older slot, so the log of the previous boot survives the
 * current one. The console callback copies every printk line into the active
 * slot; once /data is mounted a work item copies the whole 2 MiB area to
 * /data/local/tmp/liuqin_klog.bin and replays the previous boot's tail through
 * printk so the fbtext panel can show it as well.
 */

#include <linux/console.h>
#include <linux/delay.h>
#include <linux/fs.h>
#include <linux/init.h>
#include <linux/io.h>
#include <linux/kernel.h>
#include <linux/spinlock.h>
#include <linux/string.h>
#include <linux/workqueue.h>

#define LIUQIN_LOG_PA		0xa7000000UL
#define LIUQIN_LOG_SLOT_SIZE	0x100000UL	/* 1 MiB per slot */
#define LIUQIN_LOG_DATA_OFF	0x40
#define LIUQIN_LOG_DATA_SIZE	(LIUQIN_LOG_SLOT_SIZE - LIUQIN_LOG_DATA_OFF)
#define LIUQIN_LOG_MAGIC	0x4c514c47	/* "LQLG" */
#define LIUQIN_LOG_TAIL_BYTES	3072

struct liuqin_log_hdr {
	u32 magic;
	u32 seq;
	u32 pos;
	u32 wrapped;
	u32 total;
	u32 pad[3];
};

static void __iomem *liuqin_log_base;
static struct liuqin_log_hdr __iomem *liuqin_log_hdr;
static struct liuqin_log_hdr __iomem *liuqin_log_prev;
static u8 __iomem *liuqin_log_data;
static bool liuqin_log_ready;
static DEFINE_SPINLOCK(liuqin_log_lock);
static struct delayed_work liuqin_log_work;
static struct delayed_work liuqin_log_replay_work;
static int liuqin_log_tries;
static int liuqin_log_replay_passes;

static void liuqin_log_write(struct console *con, const char *s, unsigned int n)
{
	unsigned long flags;
	u32 pos;

	if (!liuqin_log_ready || !n)
		return;

	spin_lock_irqsave(&liuqin_log_lock, flags);
	pos = readl(&liuqin_log_hdr->pos);
	while (n) {
		u32 space = LIUQIN_LOG_DATA_SIZE - pos;
		u32 chunk = min(n, space);

		memcpy_toio(liuqin_log_data + pos, s, chunk);
		pos += chunk;
		s += chunk;
		n -= chunk;
		if (pos == LIUQIN_LOG_DATA_SIZE) {
			pos = 0;
			writel(1, &liuqin_log_hdr->wrapped);
		}
		writel(readl(&liuqin_log_hdr->total) + chunk,
		       &liuqin_log_hdr->total);
	}
	writel(pos, &liuqin_log_hdr->pos);
	spin_unlock_irqrestore(&liuqin_log_lock, flags);
}

static struct console liuqin_log_console = {
	.name	= "liuqinlog",
	.write	= liuqin_log_write,
	.flags	= CON_PRINTBUFFER,
	.index	= -1,
};

static int liuqin_log_write_file(const char *path, const void __iomem *buf,
				 size_t len)
{
	loff_t pos = 0;
	ssize_t rc;
	struct file *f;

	f = filp_open(path, O_WRONLY | O_CREAT | O_TRUNC, 0666);
	if (IS_ERR(f))
		return PTR_ERR(f);

	rc = kernel_write(f, (const void __force *)buf, len, &pos);
	filp_close(f, NULL);

	return rc == (ssize_t)len ? 0 : -EIO;
}

/* Replay the tail of the previous boot's slot through printk for fbtext. */
static void liuqin_log_replay_prev(void)
{
	u32 len, start, i, n = 0;
	u8 line[200];
	u8 __iomem *data = (u8 __iomem *)liuqin_log_prev + LIUQIN_LOG_DATA_OFF;

	if (readl(&liuqin_log_prev->magic) != LIUQIN_LOG_MAGIC)
		return;

	len = readl(&liuqin_log_prev->total);
	if (!len)
		return;

	pr_err("liuqin-prevlog: seq=%u len=%u wrapped=%u\n",
	       readl(&liuqin_log_prev->seq), len,
	       readl(&liuqin_log_prev->wrapped));

	len = min_t(u32, len, LIUQIN_LOG_DATA_SIZE);
	len = min_t(u32, len, LIUQIN_LOG_TAIL_BYTES);
	start = (readl(&liuqin_log_prev->pos) + LIUQIN_LOG_DATA_SIZE - len) %
		LIUQIN_LOG_DATA_SIZE;

	for (i = 0; i < len; i++) {
		u8 c = readb(data + ((start + i) % LIUQIN_LOG_DATA_SIZE));

		if (c == '\n' || n == sizeof(line) - 1) {
			line[n] = '\0';
			if (n)
				pr_err("PREV|%s\n", line);
			n = 0;
		} else if (c >= 0x20 || c == '\t') {
			line[n++] = c;
		}
	}
	if (n) {
		line[n] = '\0';
		pr_err("PREV|%s\n", line);
	}
}

static void liuqin_log_work_fn(struct work_struct *work)
{
	int rc;

	rc = liuqin_log_write_file("/data/local/tmp/liuqin_klog_state.txt",
				   (const void __iomem *)"liuqin ring alive\n", 18);
	if (rc)
		rc = liuqin_log_write_file("/dev/liuqin_klog_state.txt",
					   (const void __iomem *)"liuqin ring alive\n", 18);

	rc = liuqin_log_write_file("/data/local/tmp/liuqin_klog.bin",
				   liuqin_log_base,
				   LIUQIN_LOG_SLOT_SIZE * 2);
	if (rc)
		rc = liuqin_log_write_file("/dev/liuqin_klog.bin",
					   liuqin_log_base,
					   LIUQIN_LOG_SLOT_SIZE * 2);
	if (rc) {
		if (++liuqin_log_tries < 120) {
			schedule_delayed_work(&liuqin_log_work,
					      msecs_to_jiffies(1000));
			return;
		}
		pr_err("liuqin-prevlog: copy-out failed rc=%d\n", rc);
		return;
	}

	pr_err("liuqin-prevlog: copy-out ok\n");
}

static int __init liuqin_log_init(void)
{
	struct liuqin_log_hdr __iomem *a, *b, *hdr;
	u32 seq_a, seq_b;
	bool use_a;

	liuqin_log_base = ioremap_wc(LIUQIN_LOG_PA, LIUQIN_LOG_SLOT_SIZE * 2);
	if (!liuqin_log_base)
		return 0;

	a = (struct liuqin_log_hdr __iomem *)liuqin_log_base;
	b = (struct liuqin_log_hdr __iomem *)((u8 __iomem *)liuqin_log_base +
					      LIUQIN_LOG_SLOT_SIZE);

	seq_a = (readl(&a->magic) == LIUQIN_LOG_MAGIC) ? readl(&a->seq) : 0;
	seq_b = (readl(&b->magic) == LIUQIN_LOG_MAGIC) ? readl(&b->seq) : 0;

	/*
	 * Write into the older slot so the newer one keeps the previous boot.
	 * With no valid slot at all, start with A and leave B untouched.
	 */
	if (!seq_a && !seq_b)
		use_a = true;		/* nothing stored yet */
	else if (!seq_a)
		use_a = true;		/* B holds a log: keep it, write A */
	else if (!seq_b)
		use_a = false;		/* A holds a log: keep it, write B */
	else
		use_a = seq_a <= seq_b;	/* overwrite the older one */

	hdr = use_a ? a : b;
	liuqin_log_prev = use_a ? b : a;

	writel(LIUQIN_LOG_MAGIC, &hdr->magic);
	writel(max(seq_a, seq_b) + 1, &hdr->seq);
	writel(0, &hdr->pos);
	writel(0, &hdr->wrapped);
	writel(0, &hdr->total);

	liuqin_log_hdr = hdr;
	liuqin_log_data = (u8 __iomem *)hdr + LIUQIN_LOG_DATA_OFF;
	liuqin_log_ready = true;

	register_console(&liuqin_log_console);

	pr_err("liuqin-prevlog: slot %s seq %u\n", use_a ? "A" : "B",
	       readl(&hdr->seq));

	liuqin_log_replay_prev();

	return 0;
}
early_initcall(liuqin_log_init);

/*
 * system_wq only exists after the initcalls, so the dump work is queued from a
 * late_initcall; early_initcall would silently fail to schedule it.
 */
static void liuqin_log_replay_fn(struct work_struct *work)
{
	pr_err("liuqin-prevlog: ===== previous boot tail, pass %d =====\n",
	       ++liuqin_log_replay_passes);
	liuqin_log_replay_prev();
	if (liuqin_log_replay_passes < 8)
		schedule_delayed_work(&liuqin_log_replay_work,
				      msecs_to_jiffies(15000));
}

static int __init liuqin_log_late_init(void)
{
	INIT_DELAYED_WORK(&liuqin_log_work, liuqin_log_work_fn);
	schedule_delayed_work(&liuqin_log_work, msecs_to_jiffies(3000));

	INIT_DELAYED_WORK(&liuqin_log_replay_work, liuqin_log_replay_fn);
	schedule_delayed_work(&liuqin_log_replay_work, msecs_to_jiffies(15000));

	return 0;
}
late_initcall(liuqin_log_late_init);
