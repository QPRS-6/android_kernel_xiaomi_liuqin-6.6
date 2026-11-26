/* SPDX-License-Identifier: GPL-2.0-only */
/* Restrict opt-in driver-core traces to the two liuqin boot controllers. */
#ifndef _LIUQIN_PROBE_TARGET_H
#define _LIUQIN_PROBE_TARGET_H

#include <linux/liuqin_probe_trace.h>

/* The matcher lives in platform.c, which already includes the firmware
 * property headers. Do not expand firmware types in dd.c's export context.
 */
bool liuqin_probe_match_boot_target(struct device *dev);

static inline bool liuqin_probe_boot_target(struct device *dev)
{
	if (!liuqin_probe_trace || !dev || !dev->of_node)
		return false;

	return liuqin_probe_match_boot_target(dev);
}

#endif /* _LIUQIN_PROBE_TARGET_H */
