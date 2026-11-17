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
#define LIUQIN_TXT_COLS		220
#define LIUQIN_TXT_LINES	176
#define LIUQIN_TXT_SCALE	1

static char liuqin_lines[LIUQIN_TXT_LINES][LIUQIN_TXT_COLS + 1];
static int liuqin_head;
static int liuqin_count;

/* init's failing syscalls, kept separately so the panic dump cannot push them
 * off the screen (the dump prints ~20 lines per CPU). */
#define LIUQIN_SYSCALL_LINES	12
static char liuqin_syscall_lines[LIUQIN_SYSCALL_LINES][LIUQIN_TXT_COLS + 1];
static int liuqin_syscall_head;
static int liuqin_syscall_count;

/* Set by the panic hook: draw the stride calibration instead of the log. */
bool liuqin_calibrate;

static bool liuqin_is_noise(const char *line)
{
	/* register dumps and secondary-CPU traces eat the whole window */
	if (strstr(line, "pstate:") || strstr(line, " x0:") ||
	    strstr(line, "pc : ") || strstr(line, "lr : "))
		return true;
	if (strstr(line, "x19:") || strstr(line, "x20:") ||
	    strstr(line, " x29:") || strstr(line, " sp: "))
		return true;

	return false;
}

static void liuqin_push_line(const char *text, int len)
{
	char *dst;
	int i;

	if (len > LIUQIN_TXT_COLS)
		len = LIUQIN_TXT_COLS;

	/* Start a fresh window at the panic message: everything before it is less
	 * interesting, and the per-CPU dump that follows would push it off. */
	if (len > 0 && (!strncmp(text, "Kernel panic", 12) ||
			!strncmp(text, "Internal error", 14))) {
		liuqin_head = 0;
		liuqin_count = 0;
	}

	if (len > 0 && liuqin_is_noise(text))
		return;

	dst = liuqin_lines[liuqin_head];
	for (i = 0; i < len; i++)
		dst[i] = (text[i] >= 0x20 && text[i] < 0x7f) ? text[i] : ' ';
	dst[len] = '\0';

	liuqin_head = (liuqin_head + 1) % LIUQIN_TXT_LINES;
	if (liuqin_count < LIUQIN_TXT_LINES)
		liuqin_count++;

	/* Keep the last few "init: syscall ..." lines in their own ring. */
	if (len > 12 && !strncmp(text, "init: syscall", 13)) {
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

		for (col = 0; s[col] && col < LIUQIN_TXT_COLS; col++)
			liuqin_draw_char(fb, font,
					 col * font->width * LIUQIN_TXT_SCALE,
					 line * font->height * LIUQIN_TXT_SCALE,
					 s[col]);
	}

	/* init's failing syscalls, pinned to the bottom of the screen. */
	first = liuqin_syscall_head - liuqin_syscall_count;
	if (first < 0)
		first += LIUQIN_SYSCALL_LINES;

	for (line = 0; line < liuqin_syscall_count; line++) {
		const char *s = liuqin_syscall_lines[(first + line) %
						    LIUQIN_SYSCALL_LINES];
		int row = LIUQIN_TXT_LINES - LIUQIN_SYSCALL_LINES + line;

		for (col = 0; s[col] && col < LIUQIN_TXT_COLS; col++)
			liuqin_draw_char(fb, font,
					 col * font->width * LIUQIN_TXT_SCALE,
					 row * font->height * LIUQIN_TXT_SCALE,
					 s[col]);
	}

	dcache_clean_poc((unsigned long)fb,
			 (unsigned long)fb + (unsigned long)height * LIUQIN_FB_STRIDE);
}

static struct kmsg_dumper liuqin_dumper;

static void liuqin_kmsg_dump(struct kmsg_dumper *dumper,
			     enum kmsg_dump_reason reason)
{
	struct kmsg_dump_iter iter;
	char buf[LIUQIN_TXT_COLS + 1];
	size_t len;

	kmsg_dump_rewind(&iter);
	liuqin_head = 0;
	liuqin_count = 0;

	while (kmsg_dump_get_line(&iter, true, buf, sizeof(buf) - 1, &len))
		liuqin_push_line(buf, (int)len);

	liuqin_fb_dump_log();
}

static int __init liuqin_fbtext_init(void)
{
	liuqin_dumper.dump = liuqin_kmsg_dump;
	liuqin_dumper.max_reason = KMSG_DUMP_OOPS;

	return kmsg_dump_register(&liuqin_dumper);
}
late_initcall(liuqin_fbtext_init);
