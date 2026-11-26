#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0
"""Run the actual splash renderer on the host with mocked kernel primitives.

Only the kernel includes are replaced; the production C functions are compiled
unchanged. AddressSanitizer checks writes against the visible framebuffer, not
the larger reserved splash allocation. No device or kernel boot is required.
"""
import os
from pathlib import Path
import re
import shlex
import subprocess
import tempfile
import unittest

from test_geni_binding import function_source

KERNEL = Path(__file__).resolve().parents[3]

SHIM = r"""
#include <assert.h>
#include <stdbool.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

typedef uint8_t u8;
typedef uint32_t u32;
#define __init
#define SZ_1M (1024U * 1024U)
#define min(a, b) ((a) < (b) ? (a) : (b))
#define min_t(type, a, b) min((type)(a), (type)(b))
#define ARRAY_SIZE(a) (sizeof(a) / sizeof((a)[0]))
#define pr_err(...) ((void)0)
#define late_initcall(fn)
#define READ_ONCE(v) (v)
#define WRITE_ONCE(v, value) ((v) = (value))
#define LIUQIN_FB_BOOT_BARS 0
unsigned int liuqin_fb_fbdev;
unsigned int liuqin_fb_low, liuqin_fb_high;
#define LIUQIN_CHUNKS 16
#define LIUQIN_CHUNK_WORDS ((0x13c6800UL / LIUQIN_CHUNKS) / 4)

typedef struct { int value; } atomic_t;
#define ATOMIC_INIT(v) { (v) }
static int atomic_cmpxchg(atomic_t *a, int old, int new)
{
    int value = a->value;
    if (value == old)
        a->value = new;
    return value;
}
static void atomic_set(atomic_t *a, int value) { a->value = value; }
static void atomic_set_release(atomic_t *a, int value) { a->value = value; }
static int atomic_read_acquire(atomic_t *a) { return a->value; }

struct font_desc {
    unsigned int width, height, charcount;
    const void *data;
};
static unsigned char glyphs[256 * 16];
static const struct font_desc test_font = { 8, 16, 256, glyphs };
static const struct font_desc *find_font(const char *name)
{
    (void)name;
    return &test_font;
}
static char *framebuffer;
static unsigned long clean_start, clean_end;
static unsigned int phys_lookups;
static void *phys_to_virt(unsigned long addr)
{
    (void)addr;
    phys_lookups++;
    return framebuffer;
}
static void dcache_clean_poc(unsigned long start, unsigned long end)
{
    clean_start = start;
    clean_end = end;
}
static long strscpy(char *dst, const char *src, size_t size)
{
    size_t len = strlen(src);
    size_t copied = len < size - 1 ? len : size - 1;
    memcpy(dst, src, copied);
    dst[copied] = '\0';
    return len < size ? (long)len : -1;
}

enum kmsg_dump_reason { KMSG_DUMP_PANIC = 1, KMSG_DUMP_OOPS = 2 };
struct kmsg_dump_iter { size_t index; unsigned long cur_seq,next_seq; };
struct kmsg_dumper {
    void (*dump)(struct kmsg_dumper *, enum kmsg_dump_reason);
    enum kmsg_dump_reason max_reason;
};
static const char *records[8];
static size_t record_count;
static const char *oops_raw;
static size_t oops_raw_bytes;
static unsigned raw_buffer_calls;
static void kmsg_dump_rewind(struct kmsg_dump_iter *iter)
{ iter->index = 0; iter->cur_seq=0; iter->next_seq=record_count; }
static bool kmsg_dump_get_buffer(struct kmsg_dump_iter *iter, bool syslog,
                                 char *buf, size_t size, size_t *len)
{
    (void)syslog;raw_buffer_calls++;
    if (!oops_raw) return false;
    *len=oops_raw_bytes<size?oops_raw_bytes:size-1;
    memcpy(buf,oops_raw+oops_raw_bytes-*len,*len);buf[*len]=0;
    iter->next_seq=oops_raw_bytes>*len?1:0;return true;
}
static bool kmsg_dump_get_line(struct kmsg_dump_iter *iter, bool syslog,
                               char *buf, size_t size, size_t *len)
{
    (void)syslog;
    if (iter->index == record_count)
        return false;
    const char *record = records[iter->index++];
    *len = strlen(record);
    if (*len >= size)
        *len = size - 1;
    memcpy(buf, record, *len);
    buf[*len] = '\0';
    return true;
}
static int kmsg_dump_register(struct kmsg_dumper *d) { (void)d; return 0; }
struct work_struct { int unused; };
struct delayed_work { int unused; };
#define INIT_DELAYED_WORK(work, fn) ((void)(work))
static unsigned long msecs_to_jiffies(unsigned long ms) { return ms; }
static unsigned int scheduled;
static void schedule_delayed_work(struct delayed_work *work, unsigned long delay)
{
    (void)work;
    (void)delay;
    scheduled++;
}
"""

CASES = r"""
static void push(const char *s) { liuqin_push_line(s, (int)strlen(s)); }
static const char *newest(void)
{
    return liuqin_lines[(liuqin_head + LIUQIN_TXT_LINES - 1) % LIUQIN_TXT_LINES];
}

static void prefix(void)
{
    push("<3>[    1.386594][    T1] init: execv failed (-2)\n");
    assert(!strcmp(newest(), "init: execv failed (-2)"));
    push("<4>[    C7] x26: ffffffc08278ad70 x25: 0000000000000000\n");
    assert(liuqin_count == 1);
    push("<3>init: no timestamp or caller\n");
    assert(!strcmp(newest(), "init: no timestamp or caller"));
    push("[    1.500000][   T123] init: timestamp without priority\n");
    assert(!strcmp(newest(), "init: timestamp without priority"));
}

static void bounded_input(void)
{
    const char raw[] = { 'o', 'k' };
    liuqin_push_line(raw, sizeof(raw));
    assert(!strcmp(newest(), "ok"));
    liuqin_push_line("", 0);
    liuqin_push_line("x", -1);
    assert(liuqin_count == 1);
    push("[not a printk prefix] preserve this message");
    assert(!strcmp(newest(), "[not a printk prefix] preserve this message"));
}

static void syscalls(void)
{
    char text[128];
    for (int i = 0; i < LIUQIN_SYSCALL_LINES + 3; i++) {
        snprintf(text, sizeof(text),
                 "<6>[ 1.500000][    T1] init: syscall %d failed (-22)\n", i);
        push(text);
    }
    assert(liuqin_syscall_count == LIUQIN_SYSCALL_LINES);
    assert(liuqin_count == 0);
    assert(!strcmp(liuqin_syscall_lines[liuqin_syscall_head],
                   "init: syscall 3 failed (-22)"));
}

static void panic_history(void)
{
    push("init: mount /system failed (-19)");
    push("init: exit_group(127)");
    push("Kernel panic - not syncing: Attempted to kill init!");
    push("cpufreq_hw_debug: cpufreq_panic_callback: register dump");
    push("init: syscall 167 failed (-22)");
    assert(liuqin_count == 3);
    assert(liuqin_syscall_count == 0);
    assert(!strcmp(liuqin_lines[0], "init: mount /system failed (-19)"));
    assert(!strcmp(liuqin_board[1].line, "init: exit_group(127)"));
    assert(strstr(newest(), "Kernel panic"));
}

static void board_matches(void)
{
    push("init: execv failed (-2)");
    bool found = false;
    for (unsigned int i = 0; i < LIUQIN_BOARD_SLOTS; i++)
        if (!strcmp(liuqin_board[i].key, "execv")) {
            assert(!strcmp(liuqin_board[i].line, "init: execv failed (-2)"));
            found = true;
        }
    assert(found);
    assert(!strcmp(liuqin_board[1].line, "init: execv failed (-2)"));
}

static void multiline(void)
{
    records[0] = "<3>[ 1.500000][    T1] init: line one\n"
                 "<3>[ 1.500000][    T1] init: line two\n";
    records[1] = "<3>[ 1.500000][    T1] Kernel panic - not syncing: init died\n";
    record_count = 2;
    liuqin_kmsg_dump(NULL, KMSG_DUMP_PANIC);
    assert(liuqin_count == 3);
    assert(!strcmp(liuqin_lines[0], "init: line one"));
    assert(!strcmp(liuqin_lines[1], "init: line two"));
}

static void long_record(void)
{
    char record[1024];
    snprintf(record, sizeof(record),
             "<3>[ 1.500000][    T1] %0200d\n"
             "<3>[ 1.500000][    T1] init: after the long line\n", 1);
    records[0] = record;
    record_count = 1;
    liuqin_kmsg_dump(NULL, KMSG_DUMP_OOPS);
    assert(liuqin_count == 2);
    assert(strlen(liuqin_lines[0]) == LIUQIN_TXT_COLS);
    assert(!strcmp(newest(), "init: after the long line"));
}

static void long_init_error(void)
{
    char record[256];
    snprintf(record, sizeof(record), "init: %0120d partition(s) not found: super metadata", 1);
    push(record);
    assert(liuqin_count == 2);
    assert(strlen(liuqin_lines[0]) == LIUQIN_TXT_COLS);
    assert(strstr(newest(), "super metadata"));
}

static void sync_summary_noise(void)
{
    push("qcom,rpmh-regulator 17a00000.rsc: sync_state() pending due 1d84000.ufshc");
    assert(liuqin_count == 0);
    push("ufshcd-qcom 1d84000.ufshc: liuqin: ufs hba get-clocks err -517");
    assert(liuqin_count == 1);
    assert(strstr(newest(), "get-clocks err -517"));
}

static void snapshot_reset(void)
{
    records[0] = "liuqin: build first snapshot\n";
    record_count = 1;
    liuqin_kmsg_dump(NULL, KMSG_DUMP_OOPS);
    assert(!strcmp(liuqin_board[0].line, "liuqin: build first snapshot"));
    records[0] = "init: second snapshot\n";
    liuqin_kmsg_dump(NULL, KMSG_DUMP_OOPS);
    assert(liuqin_count == 1);
    /* Early build/probe status survives printk-ring rollover. */
    assert(!strcmp(liuqin_board[0].line, "liuqin: build first snapshot"));
    assert(!strcmp(liuqin_board[1].line, "init: second snapshot"));
    assert(!strcmp(liuqin_last_line, "init: second snapshot"));
}

static void dump_contention(void)
{
    push("previous snapshot");
    records[0] = "panic takeover\n";
    record_count = 1;
    atomic_set(&liuqin_dump_busy, 1);
    liuqin_kmsg_dump(NULL, KMSG_DUMP_OOPS);
    assert(!strcmp(newest(), "previous snapshot"));
    /* A panic must not wait for or skip a stopped snapshot worker. */
    liuqin_kmsg_dump(NULL, KMSG_DUMP_PANIC);
    assert(liuqin_count == 1);
    assert(!strcmp(newest(), "panic takeover"));
}

static void module_error(void)
{
    liuqin_fb_note_module("test_module", -4095);
    assert(!strcmp(liuqin_bad_module, "test_module err -4095"));
    liuqin_fb_note_module(NULL, -22);
    assert(!strcmp(liuqin_bad_module, "(unknown) err -22"));
    liuqin_fb_stash_module("zram");
    liuqin_fb_stash_module("mdt_loader.ko");
    liuqin_fb_note_module(NULL, -8);
    assert(!strcmp(liuqin_bad_module, "mdt_loader.ko err -8"));
}

static void render_bounds(void)
{
    char text[LIUQIN_TXT_COLS + 1];
    memset(text, 'R', sizeof(text) - 1);
    text[sizeof(text) - 1] = '\0';
    for (int i = 0; i < LIUQIN_TXT_LINES; i++)
        push(text);
    for (unsigned int i = 0; i < LIUQIN_BOARD_SLOTS; i++)
        strcpy(liuqin_board[i].line, "board");
    for (int i = 0; i < LIUQIN_SYSCALL_LINES; i++) {
        char sc[80];
        snprintf(sc, sizeof(sc), "init: syscall %d failed (-22)", i);
        push(sc);
    }
    liuqin_fb_note_syscall(0, -22);
    liuqin_fb_note_module("bad_module", -22);
    liuqin_fb_note_fault(1, 2);
    liuqin_fb_panic_banner("Attempted to kill init!");
    framebuffer = malloc(LIUQIN_FB_BYTES);
    assert(framebuffer);
    memset(framebuffer, 0xa5, LIUQIN_FB_BYTES);
    memset(glyphs, 0xff, sizeof(glyphs));
    liuqin_fb_dump_log();
    assert(clean_start == (unsigned long)framebuffer);
    assert(clean_end <= (unsigned long)framebuffer + LIUQIN_FB_BYTES);
    /* The syscall-zero header has its own row, not the build board row. */
    assert(*(u32 *)(framebuffer + LIUQIN_FB_STRIDE * 32) == 0x00ffffff);
    /* Keep the two bottom text rows available for the panic marker. */
    for (size_t i = LIUQIN_FB_STRIDE * 2816UL; i < LIUQIN_FB_BYTES; i++)
        assert((unsigned char)framebuffer[i] == 0xa5);
    memset(framebuffer, 0, LIUQIN_FB_BYTES);
    liuqin_draw_char((u32 *)framebuffer, &test_font, -1, 0, 'x');
    liuqin_draw_char((u32 *)framebuffer, &test_font, 1800, 0, 'x');
    liuqin_draw_char((u32 *)framebuffer, &test_font, 0, 2880, 'x');
    assert(*(u32 *)framebuffer == 0);
    free(framebuffer);
}

static void assert_row_glyph(int row, unsigned char c)
{
    u32 *pixels = (u32 *)(framebuffer + row * 32UL * LIUQIN_FB_STRIDE);
    unsigned char actual = 0;
    for (int bit = 0; bit < 8; bit++) {
        assert(pixels[bit * 2] == 0 || pixels[bit * 2] == 0x00ffffff);
        if (pixels[bit * 2])
            actual |= 0x80 >> bit;
    }
    if (actual != c)
        fprintf(stderr, "row %d: expected glyph %u, got %u\n", row, c, actual);
    assert(actual == c);
}

static void render_layout(void)
{
    char text[80];
    for (int i = 0; i < LIUQIN_TXT_LINES; i++) {
        snprintf(text, sizeof(text), "%c tail %d", 'A' + i % 26, i);
        push(text);
    }
    for (unsigned int i = 0; i < LIUQIN_BOARD_SLOTS; i++)
        strcpy(liuqin_board[i].line, "board");
    for (int i = 0; i < LIUQIN_SYSCALL_LINES; i++) {
        snprintf(text, sizeof(text), "init: syscall %d failed (-22)", i);
        push(text);
    }
    liuqin_fb_note_syscall(0, -22);
    liuqin_fb_note_module("bad_module", -22);
    liuqin_fb_note_fault(1, 2);
    liuqin_fb_panic_banner("PANIC");
    framebuffer = calloc(1, LIUQIN_FB_BYTES);
    assert(framebuffer);
    /* Encode the character in its glyph so overlapping rows are detectable. */
    for (int c = 0; c < 256; c++)
        memset(glyphs + c * 16, c, 16);
    liuqin_fb_dump_log();
    assert_row_glyph(0, 'P');
    assert_row_glyph(1, 'l');
    assert_row_glyph(2, 'b');
    assert_row_glyph(3, 'p');
    for (unsigned int i = 0; i < LIUQIN_BOARD_SLOTS; i++)
        assert_row_glyph(4 + i, 'b');
    int body = 4 + LIUQIN_BOARD_SLOTS + 1;
    int syscall_row = LIUQIN_TXT_LINES - LIUQIN_SYSCALL_LINES;
    int skipped = LIUQIN_TXT_LINES - (syscall_row - body);
    assert_row_glyph(body, 'A' + skipped % 26);
    assert_row_glyph(syscall_row - 1, 'A' + (LIUQIN_TXT_LINES - 1) % 26);
    for (int i = syscall_row; i < LIUQIN_TXT_LINES; i++)
        assert_row_glyph(i, 'i');
    free(framebuffer);
}

static void display_ownership(void)
{
    framebuffer = malloc(LIUQIN_FB_BYTES);
    assert(framebuffer);
    memset(framebuffer, 0xa5, LIUQIN_FB_BYTES);
    liuqin_fb_low = liuqin_fb_high = ~0U;
    liuqin_fb_set_fbdev();
    assert(liuqin_fb_fbdev == 1);
    liuqin_fb_paint_fields();
    records[0] = "init: this periodic record must not repaint the GUI\n";
    record_count = 1;
    liuqin_periodic_dump(NULL);
    assert(!scheduled && !clean_start && !liuqin_count);
    for (size_t i = 0; i < LIUQIN_FB_BYTES; i++)
        assert((unsigned char)framebuffer[i] == 0xa5);
    free(framebuffer);
}

static void real_fault_after_display(void)
{
    framebuffer = malloc(LIUQIN_FB_BYTES);
    assert(framebuffer);
    memset(framebuffer, 0xa5, LIUQIN_FB_BYTES);
    liuqin_fb_set_fbdev();
    records[0] = "Kernel panic - not syncing: keep the real panic visible\n";
    record_count = 1;
    liuqin_kmsg_dump(NULL, KMSG_DUMP_PANIC);
    assert(liuqin_count == 1 && liuqin_panic_seen);
    assert(clean_start == (unsigned long)framebuffer);
    free(framebuffer);
}

static void periodic_before_display(void)
{
    records[0] = "init: periodic bring-up snapshot\n";
    record_count = 1;
    liuqin_periodic_dump(NULL);
    assert(liuqin_count == 1 && scheduled == 1);
}

static void progress_bars_disabled(void)
{
    framebuffer = malloc(LIUQIN_FB_BYTES);
    assert(framebuffer);
    memset(framebuffer, 0xa5, LIUQIN_FB_BYTES);
    liuqin_fb_low = liuqin_fb_high = ~0U;
    liuqin_fb_paint_fields();
    liuqin_fb_calibrate();
    assert(!phys_lookups && !clean_start);
    for (size_t i = 0; i < LIUQIN_FB_BYTES; i++)
        assert((unsigned char)framebuffer[i] == 0xa5);
    free(framebuffer);
}

static void calibration_off_keeps_text(void)
{
    framebuffer = malloc(LIUQIN_FB_BYTES);
    assert(framebuffer);
    memset(framebuffer, 0xa5, LIUQIN_FB_BYTES);
    push("init: keep diagnostic text");
    liuqin_calibrate = true;
    liuqin_fb_dump_log();
    assert(clean_start == (unsigned long)framebuffer);
    assert(clean_end < (unsigned long)framebuffer + LIUQIN_FB_BYTES);
    assert(*(u32 *)(framebuffer + LIUQIN_FB_BYTES - 4) == 0xa5a5a5a5);
    free(framebuffer);
}

static void panic_marker_kept(void)
{
    framebuffer = malloc(LIUQIN_FB_BYTES);
    assert(framebuffer);
    memset(framebuffer, 0xa5, LIUQIN_FB_BYTES);
    liuqin_fb_paint_panic();
    assert(*(u32 *)framebuffer == 0xa5a5a5a5);
    assert(*(u32 *)(framebuffer + LIUQIN_FB_BYTES - 4) == 0x00ff0000);
    free(framebuffer);
}

static void first_real_oops(void)
{
    static const char original[] =
        "<1>[ 1.2][ T88] Unable to handle kernel NULL pointer dereference at 0000000000000328\n"
        "<1>[ 1.2][ T88] Internal error: Oops: 0000000096000006 [#1] PREEMPT SMP\n"
        "<1>[ 1.2][ T88] Modules linked in: first_module other_module\n"
        "<1>[ 1.2][ T88]  extra_modules_in_continuation\n"
        "<1>[ 1.2][ T88] CPU: 3 PID: 88 Comm: kworker/u16:0\n"
        "<1>[ 1.2][ T88] pc : _raw_spin_lock_irqsave+0x90/0x110\n"
        "<1>[ 1.2][ T88] x0: 0000000000000328 x1: 0\n"
        "<1>[ 1.2][ T88] Call trace:\n"
        "<1>[ 1.2][ T88]  devres_add+0x10/0x100\n"
        "<1>[ 1.2][ T88]  first_driver_probe+0x44/0x180\n";
    struct kmsg_dumper real={0};
    oops_raw=original;oops_raw_bytes=sizeof(original)-1;
    liuqin_kmsg_dump(NULL,KMSG_DUMP_OOPS);
    assert(!raw_buffer_calls&&!atomic_read_acquire(&liuqin_first_oops_state));
    liuqin_capture_first_oops(&real,KMSG_DUMP_OOPS);
    assert(raw_buffer_calls==1&&atomic_read_acquire(&liuqin_first_oops_state)==2);
    assert(liuqin_first_oops_bytes==sizeof(original)-1&&!strcmp(liuqin_first_oops,original));
    assert(liuqin_first_oops_marker_found&&!liuqin_first_oops_older_records_omitted);
    oops_raw="later replaced log";oops_raw_bytes=strlen(oops_raw);
    liuqin_kmsg_dump(&real,KMSG_DUMP_PANIC);
    liuqin_capture_first_oops(&real,KMSG_DUMP_OOPS);
    assert(raw_buffer_calls==1&&!strcmp(liuqin_first_oops,original));
    framebuffer=calloc(1,LIUQIN_FB_BYTES);assert(framebuffer);
    for (int c=0;c<256;c++) memset(glyphs+c*16,c,16);
    assert(liuqin_draw_first_oops((u32*)framebuffer,&test_font));
    assert_row_glyph(0,'F');assert_row_glyph(1,'r');assert_row_glyph(2,'U');
    assert_row_glyph(3,'I');assert_row_glyph(4,'C');assert_row_glyph(5,'p');
    assert_row_glyph(6,'x');assert_row_glyph(7,'C');assert_row_glyph(8,'d');
    assert_row_glyph(9,'f');assert_row_glyph(87,'F');
    free(framebuffer);
}

static void first_oops_busy_and_empty(void)
{
    struct kmsg_dumper real={0};
    atomic_set(&liuqin_dump_busy,1);
    liuqin_kmsg_dump(&real,KMSG_DUMP_OOPS);
    assert(raw_buffer_calls==1&&atomic_read_acquire(&liuqin_first_oops_state)==2);
    assert(!liuqin_first_oops_bytes&&!liuqin_first_oops_marker_found);
    oops_raw="later unrelated stack";oops_raw_bytes=strlen(oops_raw);
    liuqin_capture_first_oops(&real,KMSG_DUMP_OOPS);
    assert(raw_buffer_calls==1&&!liuqin_first_oops_bytes);
}

static void first_oops_raw_and_screen_bounds(void)
{
    struct kmsg_dumper real={0};
    size_t size=LIUQIN_FIRST_OOPS_BYTES*2;
    char *input=malloc(size);assert(input);memset(input,'R',size);
    oops_raw=input;oops_raw_bytes=size;
    liuqin_capture_first_oops(&real,KMSG_DUMP_OOPS);
    assert(liuqin_first_oops_bytes==LIUQIN_FIRST_OOPS_BYTES-1);
    assert(liuqin_first_oops_older_records_omitted&&!liuqin_first_oops_marker_found);
    assert(liuqin_first_oops[liuqin_first_oops_bytes]==0);
    framebuffer=malloc(LIUQIN_FB_BYTES);assert(framebuffer);
    memset(framebuffer,0xa5,LIUQIN_FB_BYTES);
    liuqin_fb_dump_log();
    assert(clean_end<=(unsigned long)framebuffer+LIUQIN_FB_BYTES);
    for(size_t i=LIUQIN_FB_STRIDE*2816UL;i<LIUQIN_FB_BYTES;i++)assert((unsigned char)framebuffer[i]==0xa5);
    free(input);free(framebuffer);
}

int main(int argc, char **argv)
{
    assert(argc == 2);
    if (!strcmp(argv[1], "prefix")) prefix();
    else if (!strcmp(argv[1], "bounded_input")) bounded_input();
    else if (!strcmp(argv[1], "syscalls")) syscalls();
    else if (!strcmp(argv[1], "panic_history")) panic_history();
    else if (!strcmp(argv[1], "board_matches")) board_matches();
    else if (!strcmp(argv[1], "multiline")) multiline();
    else if (!strcmp(argv[1], "long_record")) long_record();
    else if (!strcmp(argv[1], "long_init_error")) long_init_error();
    else if (!strcmp(argv[1], "sync_summary_noise")) sync_summary_noise();
    else if (!strcmp(argv[1], "snapshot_reset")) snapshot_reset();
    else if (!strcmp(argv[1], "dump_contention")) dump_contention();
    else if (!strcmp(argv[1], "module_error")) module_error();
    else if (!strcmp(argv[1], "render_bounds")) render_bounds();
    else if (!strcmp(argv[1], "render_layout")) render_layout();
    else if (!strcmp(argv[1], "display_ownership")) display_ownership();
    else if (!strcmp(argv[1], "real_fault_after_display")) real_fault_after_display();
    else if (!strcmp(argv[1], "periodic_before_display")) periodic_before_display();
    else if (!strcmp(argv[1], "progress_bars_disabled")) progress_bars_disabled();
    else if (!strcmp(argv[1], "calibration_off_keeps_text")) calibration_off_keeps_text();
    else if (!strcmp(argv[1], "panic_marker_kept")) panic_marker_kept();
    else if (!strcmp(argv[1], "first_real_oops")) first_real_oops();
    else if (!strcmp(argv[1], "first_oops_busy_and_empty")) first_oops_busy_and_empty();
    else if (!strcmp(argv[1], "first_oops_raw_and_screen_bounds")) first_oops_raw_and_screen_bounds();
    else abort();
    return 0;
}
"""


class FramebufferTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory(prefix="liuqin-fbtext-test-")
        cls.addClassCleanup(cls.tmp.cleanup)
        source = (KERNEL / "init/liuqin_fbtext.c").read_text()
        source = re.sub(r"^#include[^\n]*\n", "", source, flags=re.MULTILINE)
        main_source = (KERNEL / "init/main.c").read_text()
        source += function_source(main_source, "void liuqin_fb_paint_fields(")
        source += function_source(main_source, "void liuqin_fb_set_fbdev(")
        source += function_source(main_source, "void liuqin_fb_paint_panic(")
        path = Path(cls.tmp.name) / "fbtext.c"
        path.write_text(SHIM + source + CASES)
        cls.binary = Path(cls.tmp.name) / "fbtext-test"
        compiler = shlex.split(os.environ.get("HOSTCC", "cc"))
        result = subprocess.run(
            compiler + ["-std=gnu11", "-g", "-O1", "-Wall", "-Wextra",
                        "-Wno-unused-function", "-Wno-unused-parameter",
                        "-Wno-missing-field-initializers",
                        "-fsanitize=address,undefined", "-fno-omit-frame-pointer",
                        str(path), "-o", str(cls.binary)],
            capture_output=True, text=True, check=False)
        if result.returncode:
            raise RuntimeError(result.stderr)

    def run_case(self, case):
        result = subprocess.run([str(self.binary), case],
                                capture_output=True, text=True, check=False)
        self.assertEqual(result.returncode, 0, result.stderr)

    def test_prefix(self):
        self.run_case("prefix")

    def test_bounded_input(self):
        self.run_case("bounded_input")

    def test_syscalls(self):
        self.run_case("syscalls")

    def test_panic_history(self):
        self.run_case("panic_history")

    def test_board_matches(self):
        self.run_case("board_matches")

    def test_multiline(self):
        self.run_case("multiline")

    def test_long_record(self):
        self.run_case("long_record")

    def test_long_init_error(self):
        self.run_case("long_init_error")

    def test_sync_summary_noise(self):
        self.run_case("sync_summary_noise")

    def test_snapshot_reset(self):
        self.run_case("snapshot_reset")

    def test_dump_contention(self):
        self.run_case("dump_contention")

    def test_module_error(self):
        self.run_case("module_error")

    def test_render_bounds(self):
        self.run_case("render_bounds")

    def test_render_layout(self):
        self.run_case("render_layout")

    def test_display_ownership(self):
        self.run_case("display_ownership")

    def test_real_fault_after_display(self):
        self.run_case("real_fault_after_display")

    def test_periodic_before_display(self):
        self.run_case("periodic_before_display")

    def test_progress_bars_disabled(self):
        self.run_case("progress_bars_disabled")

    def test_calibration_off_keeps_text(self):
        self.run_case("calibration_off_keeps_text")

    def test_panic_marker_kept(self):
        self.run_case("panic_marker_kept")

    def test_first_real_oops_raw_regs_and_stack_survive_later_panic(self):
        self.run_case("first_real_oops")

    def test_real_oops_not_lost_to_busy_tail_or_substituted_on_missing_window(self):
        self.run_case("first_oops_busy_and_empty")

    def test_first_oops_raw_and_screen_bounds_are_explicit(self):
        self.run_case("first_oops_raw_and_screen_bounds")

    def test_header_disables_boot_bars(self):
        header = (KERNEL / "include/linux/liuqin_fbtext.h").read_text()
        self.assertRegex(header, r"#define\s+LIUQIN_FB_BOOT_BARS\s+0\b")


if __name__ == "__main__":
    unittest.main()
