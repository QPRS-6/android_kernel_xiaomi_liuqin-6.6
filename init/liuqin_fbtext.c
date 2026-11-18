// SPDX-License-Identifier: GPL-2.0
/*
 * Liuqin bring-up: render the tail of the kernel log onto the bootloader's
 * splash framebuffer.
 *
 * This device offers no usable log channel: the DDR is reinitialised on every
 * boot (so ramoops never survives), /dev/mem is blocked, ramoops files are
 * never exposed by the vendor kernel, pstore/blk needs UFS which comes up far
 * too late, and the framebuffer console only appears if SimpleDRM manages to
 * bind. Painting text ourselves through the linear mapping always works, so a
 * panic shows its own log on the panel and can simply be photographed.
 */
#include <linux/font.h>
#include <linux/init.h>
#include <linux/kmsg_dump.h>
#include <linux/workqueue.h>
#include <linux/mm.h>
#include <linux/string.h>
#include <linux/sizes.h>
#include <linux/types.h>
#include <asm/cacheflush.h>
#include <asm/memory.h>

#define LIUQIN_FB_PHYS		0xb8000000UL
/* Panel scans out in its native orientation: 1800 px wide, 2880 tall, 4 B/px.
 * 2880x1800 and 1800x2880 give the same 20.7 MiB total, which is why the band
 * calibration could not tell them apart - but only the 7200 B stride makes
 * row-wise drawing line up. */
#define LIUQIN_FB_STRIDE	7200		/* 1800 px * 4 */
#define LIUQIN_FB_ROWS		2880
/* Visible part of the splash buffer, matching the 2880x1800x4 mode. */
#define LIUQIN_FB_BYTES		0x13c6800UL
#define LIUQIN_TXT_COLS		118
#define LIUQIN_TXT_LINES	88
#define LIUQIN_TXT_SCALE	2

static char liuqin_lines[LIUQIN_TXT_LINES][LIUQIN_TXT_COLS + 1];
static int liuqin_head;
static int liuqin_count;

/* init's failing syscalls, kept separately so the panic dump cannot push them
 * off the screen (the dump prints ~20 lines per CPU). */
#define LIUQIN_SYSCALL_LINES	12
static char liuqin_syscall_lines[LIUQIN_SYSCALL_LINES][LIUQIN_TXT_COLS + 1];
static int liuqin_syscall_head;
/* Newest captured log line, drawn at the top when there is no panic banner. */
static char liuqin_last_line[LIUQIN_TXT_COLS + 1];

/*
 * Hardware status board: one slot per subsystem, holding the newest line that
 * mentions it. A plain ring loses the interesting line as soon as the next
 * probe fails (the deferred-probe bursts are dozens of lines long), so the
 * slot keeps, for example, the last dwc3 message visible no matter what the
 * rest of the log does. Empty slots are simply not drawn.
 */
#define LIUQIN_HW_LINES		14
struct liuqin_board_slot {
	const char *key;
	char line[LIUQIN_TXT_COLS + 1];
};

static struct liuqin_board_slot liuqin_board[] = {
	{ "liuqin: build" },		/* which image is actually running */
	{ "init: " },			/* the last thing init did before it died */
	{ "segfault" },			/* userspace crash of init or a service */
	{ "execv" },			/* init failing to exec the next stage */
	{ "usbfail" },			/* module whose init failed and killed init */
	{ "Unable to handle" },		/* oops reason: bad memory access */
	{ "Internal error" },		/* oops reason: BUG() */
	{ "liuqin: geni i2c" },		/* geni i2c driver probe result */
	{ "liuqin: repeater probe" },	/* is the i2c repeater probed? */
	{ "liuqin: repeater supplies" },/* which ldo name is missing */
	{ "liuqin: repeater" },		/* eUSB2->USB level converter state */
	{ "rpmh reg ldob2" },		/* the regulator the usb i2c bus waits for */
	{ "liuqin: eusb2 step 2" },	/* is the eusb2 repeater available? */
	{ "liuqin: dev event" },	/* host handshake: reset / connect / suspend */
	{ "liuqin: setup" },		/* control requests, the enumeration handshake */
	{ "liuqin: usb configured" },	/* host enumeration reached a configuration */
	{ "liuqin: sof seen" },		/* host is actually driving the bus */
	{ "liuqin: state run" },	/* run/halt/devspd as single digits */
	{ "liuqin: ffs" },		/* functionfs state, the adb gadget path */
	{ "liuqin: UDC" },		/* configfs bind retry outcome */
};

#define LIUQIN_BOARD_SLOTS	(sizeof(liuqin_board) / sizeof(liuqin_board[0]))

static void liuqin_board_note(const char *line)
{
	unsigned int i;

	for (i = 0; i < LIUQIN_BOARD_SLOTS; i++) {
		const char *key = liuqin_board[i].key;

		/*
		 * A key starting with '^' must match at the beginning of the
		 * line. The deferred-probe summary repeats the device name
		 * ("platform 88e3000.hsphy: deferred probe pending"), so a plain
		 * substring key would overwrite the device's own error with it.
		 */
		if (key[0] == '^') {
			if (strncmp(line, key + 1, strlen(key + 1)))
				continue;
		} else if (!strstr(line, key)) {
			continue;
		}

		strscpy(liuqin_board[i].line, line, LIUQIN_TXT_COLS + 1);
		return;
	}
}

static int liuqin_syscall_count;

/* Set by the panic hook: draw the stride calibration instead of the log. */
bool liuqin_calibrate;

/* Once the panic message is in the window, keep filling until the window is
 * full and then freeze: the per-CPU dump that follows is hundreds of lines and
 * would otherwise push the reason off the top of the screen. */
static bool liuqin_panic_seen;
static bool liuqin_frozen;

static bool liuqin_is_noise(const char *line)
{
	/* register dumps and secondary-CPU traces eat the whole window */
	if (strstr(line, "pstate:") || strstr(line, " x0:") ||
	    strstr(line, "pc : ") || strstr(line, "lr : "))
		return true;
	if (strstr(line, "x19:") || strstr(line, "x20:") ||
	    strstr(line, " x29:") || strstr(line, " sp: "))
		return true;
	/* The real dump format is "x26: vvvv  x25: vvvv" and "sp : vvvv",
	 * i.e. the register name is at the start of the stripped line. */
	if (line[0] == 'x' && line[1] >= '0' && line[1] <= '9' &&
	    strchr(line, ':'))
		return true;
	if (line[0] == 's' && line[1] == 'p' && line[2] == ' ')
		return true;
	if (line[0] == 'p' && line[1] == 'c' && line[2] == ' ')
		return true;
	/* stack frames of the panic dump carry no information for us */
	if (strstr(line, "arch_local_irq") || strstr(line, "cpuidle_enter") ||
	    strstr(line, "do_idle") || strstr(line, "cpu_startup_entry") ||
	    strstr(line, "secondary_start_kernel") ||
	    strstr(line, "secondary_switched") || strstr(line, "ret_from_fork") ||
	    strstr(line, "worker_thread") || strstr(line, "kthread+") ||
	    strstr(line, "process_scheduled_works"))
		return true;
	/*
	 * The panic dump itself: "Hardware name:", the "Call trace:" header and
	 * the "VendorHooks: CPUn: stopping" lines are dozens of rows of
	 * register state that push the status board off screen exactly when we
	 * need it most.
	 */
	if (strstr(line, "Hardware name:") || strstr(line, "Call trace:") ||
	    strstr(line, "VendorHooks:") || strstr(line, "CPU0: stopping") ||
	    strstr(line, "CPU1: stopping") || strstr(line, "CPU2: stopping") ||
	    strstr(line, "CPU3: stopping") || strstr(line, "CPU4: stopping") ||
	    strstr(line, "CPU5: stopping") || strstr(line, "CPU6: stopping") ||
	    strstr(line, "CPU7: stopping"))
		return true;

	/* 374 modules loading would fill the whole screen twice over */
	if (strstr(line, "Loading module") || strstr(line, "Loaded kernel module"))
		return true;

	/* init's probe noise and the retries of our own helpers; the failing
	 * syscalls are pinned at the bottom of the screen anyway */
	if (!strncmp(line, "init: syscall", 13))
		return true;
	if (strstr(line, "pstore_blk:"))
		return true;
	if (!strncmp(line, "read descriptors", 16) ||
	    !strncmp(line, "read strings", 12))
		return true;
	if (strstr(line, "thermal_check_panel") ||
	    strstr(line, "screen_state_check"))
		return true;

	/* The OTG state machine retries "low power mode" every few ms while the
	 * dwc3 core child is not bound yet, which floods the window. */
	if (strstr(line, "DWC3 in low power mode") ||
	    strstr(line, "DWC3 exited from low power mode"))
		return true;
	if (strstr(line, "msm_eusb2_phy_flags"))
		return true;

	return false;
}

static void liuqin_push_line(const char *text, int len)
{
	const char *src = text;
	char *dst;
	int i, n = len;

	if (n > LIUQIN_TXT_COLS)
		n = LIUQIN_TXT_COLS;

	/*
	 * Strip "<4>[  1.386594] T1 " so the message itself gets the width: the
	 * prefix eats a fifth of an 118-column line and makes the log much
	 * harder to read on the panel.
	 */
	if (n > 4 && src[0] == '<') {
		const char *end = memchr(src, ']', n);

		if (end) {
			int skip = (int)(end - src) + 1;

			while (skip < n && src[skip] == ' ')
				skip++;
			if (skip + 2 < n && src[skip] == 'T' &&
			    src[skip + 1] >= '0' && src[skip + 1] <= '9')
				skip += 2;
			while (skip < n && src[skip] == ' ')
				skip++;
			src += skip;
			n -= skip;
		}
	}

	/* Start a fresh window at the panic message: everything before it is less
	 * interesting, and the per-CPU dump that follows would push it off. */
	if (n > 0 && (!strncmp(src, "Kernel panic", 12) ||
		      !strncmp(src, "Internal error", 14))) {
		liuqin_head = 0;
		liuqin_count = 0;
		liuqin_panic_seen = true;
	}

	if (liuqin_frozen)
		return;

	if (n > 0 && liuqin_is_noise(src))
		return;

	dst = liuqin_lines[liuqin_head];
	for (i = 0; i < n; i++)
		dst[i] = (src[i] >= 0x20 && src[i] < 0x7f) ? src[i] : ' ';
	dst[n] = '\0';

	liuqin_head = (liuqin_head + 1) % LIUQIN_TXT_LINES;
	if (liuqin_count < LIUQIN_TXT_LINES)
		liuqin_count++;

	memcpy(liuqin_last_line, dst, LIUQIN_TXT_COLS + 1);

	/* hardware status board: one pinned line per subsystem */
	liuqin_board_note(dst);

	/* Window full after the panic: stop accepting lines so the reason stays
	 * at the top of the screen. */
	if (liuqin_panic_seen && liuqin_count >= LIUQIN_TXT_LINES)
		liuqin_frozen = true;

	/* Keep the last few "init: syscall ..." lines in their own ring. */
	if (n > 12 && !strncmp(src, "init: syscall", 13)) {
		memcpy(liuqin_syscall_lines[liuqin_syscall_head], dst,
		       LIUQIN_TXT_COLS + 1);
		liuqin_syscall_head = (liuqin_syscall_head + 1) % LIUQIN_SYSCALL_LINES;
		if (liuqin_syscall_count < LIUQIN_SYSCALL_LINES)
			liuqin_syscall_count++;
	}
}

static void liuqin_draw_char(u32 *fb, const struct font_desc *font,
			     int x, int y, unsigned char c)
{
	const u8 *glyph = font->data + c * font->height;
	int row, col, sx, sy;

	for (row = 0; row < font->height; row++) {
		u8 bits = glyph[row];
		u32 *line = fb + (y + row * LIUQIN_TXT_SCALE) *
			    (LIUQIN_FB_STRIDE / 4);

		for (col = 0; col < font->width; col++) {
			u32 color = (bits & (0x80 >> col)) ?
				    0x00ffffff : 0x00000000;
			u32 *p = line + x + col * LIUQIN_TXT_SCALE;

			/* Replicate both ways: without the vertical loop each
			 * glyph row lands on a single scan line and the text
			 * turns into sparse horizontal streaks. */
			for (sx = 0; sx < LIUQIN_TXT_SCALE; sx++)
				p[sx] = color;

			for (sy = 1; sy < LIUQIN_TXT_SCALE; sy++)
				memcpy(line + sy * (LIUQIN_FB_STRIDE / 4) + x +
				       col * LIUQIN_TXT_SCALE,
				       line + x + col * LIUQIN_TXT_SCALE,
				       LIUQIN_TXT_SCALE * 4);
		}
	}
}

/*
 * Stride calibration: fill the visible buffer with alternating 1 MiB white and
 * black chunks. The number of white bands on the panel is
 * (stride_bytes * 1800) / (2 MiB), so counting them gives the real row stride:
 *   10 bands -> 11520 B (2880 px * 4)
 *    5 bands -> 5760 B (1440 px * 4)
 *    8 bands -> 8640 B (2880 px * 3, packed RGB888)
 */
void liuqin_fb_calibrate(void)
{
	u32 *base = (u32 *)phys_to_virt(LIUQIN_FB_PHYS);
	u32 *p;
	unsigned int chunk, i;
	unsigned int chunks = LIUQIN_FB_BYTES / SZ_1M;

	if (!base)
		return;

	for (chunk = 0; chunk < chunks; chunk++) {
		u32 color = (chunk & 1) ? 0x00000000 : 0x00ffffff;

		p = base + chunk * (SZ_1M / 4);
		for (i = 0; i < SZ_1M / 4; i++)
			p[i] = color;
	}

	dcache_clean_poc((unsigned long)base,
			 (unsigned long)base + (unsigned long)chunks * SZ_1M);
}

/* The panic reason handed over by kernel/panic.c, always drawn as the
 * first line so it cannot be pushed off by the per-CPU dump. */
static char liuqin_banner[LIUQIN_TXT_COLS + 1];

/* Last failing syscall of PID 1, drawn as the second line. */
static int liuqin_last_scno;
static long liuqin_last_ret;

/* Last module that failed to load, drawn as the third line. */
static char liuqin_bad_module[48];

/* Copy of the module name, taken while the module image is still live. */
static char liuqin_module_name[40];

/* Where the oops happened, drawn as the third line instead when set. */
static char liuqin_fault_info[80];

void liuqin_fb_note_fault(unsigned long pc, unsigned long lr)
{
	snprintf(liuqin_fault_info, sizeof(liuqin_fault_info),
		 "pc %pS lr %pS", (void *)pc, (void *)lr);
}

void liuqin_fb_note_syscall(int scno, long ret)
{
	liuqin_last_scno = scno;
	liuqin_last_ret = ret;
}

void liuqin_fb_stash_module(const char *name)
{
	int i;

	for (i = 0; i < 32 && name && name[i]; i++)
		liuqin_module_name[i] = (name[i] >= 0x20 && name[i] < 0x7f) ?
					name[i] : ' ';
	liuqin_module_name[i] = '\0';
}

/* Name of the module most recently handed to the loader. Used by the failure
 * print in kernel/module/main.c, where the real name is already freed. */
const char *liuqin_fb_module_name(void)
{
	return liuqin_module_name;
}

void liuqin_fb_note_module(const char *name, int err)
{
	const char *src = name ? name : liuqin_module_name;
	int i = 0;

	while (i < 32 && src[i])
		i++;
	/* keep whatever the stash put there, only append the error code */
	if (i == 0) {
		memcpy(liuqin_bad_module, "(unknown)", 10);
		i = 9;
	} else {
		memcpy(liuqin_bad_module, src, i);
	}

	liuqin_bad_module[i++] = ' ';
	liuqin_bad_module[i++] = 'e';
	liuqin_bad_module[i++] = 'r';
	liuqin_bad_module[i++] = 'r';
	liuqin_bad_module[i++] = ' ';
	if (err < 0) {
		liuqin_bad_module[i++] = '-';
		err = -err;
	}
	if (err >= 100)
		liuqin_bad_module[i++] = '0' + (err / 100) % 10;
	if (err >= 10)
		liuqin_bad_module[i++] = '0' + (err / 10) % 10;
	liuqin_bad_module[i++] = '0' + err % 10;
	liuqin_bad_module[i] = '\0';
}

void liuqin_fb_panic_banner(const char *msg)
{
	int i;

	for (i = 0; i < LIUQIN_TXT_COLS && msg[i]; i++)
		liuqin_banner[i] = (msg[i] >= 0x20 && msg[i] < 0x7f) ? msg[i] : ' ';
	liuqin_banner[i] = '\0';
}

void liuqin_fb_dump_log(void)
{
	if (liuqin_calibrate) {
		liuqin_fb_calibrate();
		return;
	}

	const struct font_desc *font = find_font("VGA8x16");
	u32 *fb = (u32 *)phys_to_virt(LIUQIN_FB_PHYS);
	int line, col, first, height;

	if (!font || !fb)
		return;

	height = LIUQIN_TXT_LINES * font->height * LIUQIN_TXT_SCALE;

	/* Clear the text area. */
	for (line = 0; line < height; line++)
		memset(fb + line * (LIUQIN_FB_STRIDE / 4), 0,
		       LIUQIN_FB_STRIDE);

	first = liuqin_head - liuqin_count;
	if (first < 0)
		first += LIUQIN_TXT_LINES;

	for (line = 0; line < liuqin_count; line++) {
		const char *s = liuqin_lines[(first + line) % LIUQIN_TXT_LINES];
		int row = line + (liuqin_banner[0] ? 3 : 2) + LIUQIN_HW_LINES;

		for (col = 0; s[col] && col < LIUQIN_TXT_COLS; col++)
			liuqin_draw_char(fb, font,
					 col * font->width * LIUQIN_TXT_SCALE,
					 row * font->height * LIUQIN_TXT_SCALE,
					 s[col]);
	}

	/* Pinned hardware status board, one row per subsystem. */
	{
		unsigned int i;
		int r = 1;

		for (i = 0; i < LIUQIN_BOARD_SLOTS; i++) {
			const char *s2 = liuqin_board[i].line;

			if (!s2[0])
				continue;

			for (col = 0; s2[col] && col < LIUQIN_TXT_COLS; col++)
				liuqin_draw_char(fb, font,
						 col * font->width * LIUQIN_TXT_SCALE,
						 r * font->height * LIUQIN_TXT_SCALE,
						 s2[col]);
			r++;
		}
	}

	/* No panic: show the newest log line at the top so the last thing the
	 * kernel printed is always visible without reading the whole screen. */
	if (!liuqin_banner[0] && liuqin_last_line[0]) {
		for (col = 0; liuqin_last_line[col] && col < LIUQIN_TXT_COLS; col++)
			liuqin_draw_char(fb, font,
					 col * font->width * LIUQIN_TXT_SCALE,
					 0, liuqin_last_line[col]);
	}

	/* The panic reason, always at the very top, then the last failing
	 * syscall of PID 1. */
	if (liuqin_banner[0]) {
		for (col = 0; liuqin_banner[col] && col < LIUQIN_TXT_COLS; col++)
			liuqin_draw_char(fb, font,
					 col * font->width * LIUQIN_TXT_SCALE,
					 0, liuqin_banner[col]);

		if (liuqin_last_scno) {
			char info[64];
			int len;

			len = snprintf(info, sizeof(info),
				       "last syscall %d returned %ld",
				       liuqin_last_scno, liuqin_last_ret);
			for (col = 0; col < len && col < LIUQIN_TXT_COLS; col++)
				liuqin_draw_char(fb, font,
						 col * font->width * LIUQIN_TXT_SCALE,
						 font->height * LIUQIN_TXT_SCALE,
						 info[col]);
		}

		if (liuqin_bad_module[0]) {
			for (col = 0; liuqin_bad_module[col] &&
				      col < LIUQIN_TXT_COLS; col++)
				liuqin_draw_char(fb, font,
						 col * font->width * LIUQIN_TXT_SCALE,
						 2 * font->height * LIUQIN_TXT_SCALE,
						 liuqin_bad_module[col]);
		}

		if (liuqin_fault_info[0]) {
			for (col = 0; liuqin_fault_info[col] &&
				      col < LIUQIN_TXT_COLS; col++)
				liuqin_draw_char(fb, font,
						 col * font->width * LIUQIN_TXT_SCALE,
						 2 * font->height * LIUQIN_TXT_SCALE,
						 liuqin_fault_info[col]);
		}
	}

	dcache_clean_poc((unsigned long)fb,
			 (unsigned long)fb + (unsigned long)height * LIUQIN_FB_STRIDE);
}

static void liuqin_kmsg_dump(struct kmsg_dumper *dumper,
			     enum kmsg_dump_reason reason)
{
	struct kmsg_dump_iter iter;
	char buf[LIUQIN_TXT_COLS + 1];
	size_t len;

	kmsg_dump_rewind(&iter);
	liuqin_head = 0;
	liuqin_count = 0;
	liuqin_syscall_head = 0;
	liuqin_syscall_count = 0;
	liuqin_panic_seen = false;
	liuqin_frozen = false;

	while (kmsg_dump_get_line(&iter, true, buf, sizeof(buf) - 1, &len))
		liuqin_push_line(buf, (int)len);

	liuqin_fb_dump_log();
}

static struct kmsg_dumper liuqin_dumper;
static struct delayed_work liuqin_dump_work;

/*
 * Snapshot the log every few seconds. A hang never triggers the panic path, so
 * without this the panel would keep showing the boot-time indicators and we
 * would have no idea where userspace or the kernel got stuck.
 */
static void liuqin_periodic_dump(struct work_struct *work)
{
	static int snapshots;

	liuqin_kmsg_dump(NULL, KMSG_DUMP_OOPS);

	/* A few snapshots are enough to show where things stall; after that the
	 * screen stays put so it can actually be read. */
	if (++snapshots < 3)
		schedule_delayed_work(&liuqin_dump_work, msecs_to_jiffies(8000));
}

static int __init liuqin_fbtext_init(void)
{
	/*
	 * Make the running image identifiable from a single photo. Without this
	 * there is no way to tell a freshly flashed kernel from the previous one.
	 * __DATE__/__TIME__ are exactly what we want here, even though they make
	 * the build non-reproducible (which is why -Wdate-time exists).
	 */
#pragma GCC diagnostic push
#pragma GCC diagnostic ignored "-Wdate-time"
	pr_err("liuqin: build " __DATE__ " " __TIME__ "\n");
#pragma GCC diagnostic pop

	liuqin_dumper.dump = liuqin_kmsg_dump;
	liuqin_dumper.max_reason = KMSG_DUMP_OOPS;

	kmsg_dump_register(&liuqin_dumper);

	INIT_DELAYED_WORK(&liuqin_dump_work, liuqin_periodic_dump);
	schedule_delayed_work(&liuqin_dump_work, msecs_to_jiffies(8000));

	return 0;
}
late_initcall(liuqin_fbtext_init);
