/* SPDX-License-Identifier: GPL-2.0 */
#ifndef _LINUX_LIUQIN_FBTEXT_H
#define _LINUX_LIUQIN_FBTEXT_H

#include <linux/kconfig.h>
#include <linux/types.h>

/* Legacy splash geometry/progress bands are off for normal-system bring-up. */
#define LIUQIN_FB_BOOT_BARS 0

extern bool liuqin_calibrate;
extern unsigned int liuqin_fb_fbdev;

/* Stop non-fault raw rendering once DRM owns the boot framebuffer. */
void liuqin_fb_set_fbdev(void);

#if IS_ENABLED(CONFIG_LIUQIN_FBTEXT)
void liuqin_fb_dump_log(void);
void liuqin_fb_note_fault(unsigned long pc, unsigned long lr);
void liuqin_fb_note_syscall(int scno, long ret);
void liuqin_fb_stash_module(const char *name);
const char *liuqin_fb_module_name(void);
void liuqin_fb_note_module(const char *name, int err);
void liuqin_fb_panic_banner(const char *msg);
#else
/* Release kernels do not paint the log; keep the call sites inert. */
static inline void liuqin_fb_dump_log(void) { }
static inline void liuqin_fb_note_fault(unsigned long pc, unsigned long lr) { }
static inline void liuqin_fb_note_syscall(int scno, long ret) { }
static inline void liuqin_fb_stash_module(const char *name) { }
static inline const char *liuqin_fb_module_name(void) { return ""; }
static inline void liuqin_fb_note_module(const char *name, int err) { }
static inline void liuqin_fb_panic_banner(const char *msg) { }
#endif

#endif
