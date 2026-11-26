/* SPDX-License-Identifier: GPL-2.0-only */
/* Bring-up initialization checkpoints; compiled out for production. */
#ifndef _LINUX_LIUQIN_PROBE_TRACE_H
#define _LINUX_LIUQIN_PROBE_TRACE_H

#include <linux/device.h>

/*
 * These hooks printed hundreds of "liuqin-init-trace" lines on every boot
 * (the cmdline even enabled them for UFS/platform/DWC3).  They are kept as
 * no-ops so the call sites stay reviewable, but they must not log or expose
 * a module parameter in a release kernel.
 */
static const bool liuqin_probe_trace = false;

static inline void liuqin_probe_enter(struct device *dev, const char *stage)
{
}

static inline void liuqin_probe_return(struct device *dev, const char *stage,
				       int ret)
{
}

static inline void liuqin_probe_return_void(struct device *dev,
					    const char *stage)
{
}

static inline void liuqin_probe_return_bool(struct device *dev,
					    const char *stage, bool result)
{
}

#endif /* _LINUX_LIUQIN_PROBE_TRACE_H */
