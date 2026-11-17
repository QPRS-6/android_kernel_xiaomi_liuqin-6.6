/* SPDX-License-Identifier: GPL-2.0-only */
/*
 * Stub for the Xiaomi ISL97900 RGB LED driver interface.
 *
 * The vendor display code calls into the ISL97900 LED driver for devices with
 * an RGB LED ring. That driver lives in Xiaomi's own tree and is not part of
 * either the 5.10 OSS release or this 6.6 tree, so provide a no-op interface:
 * devices that do not have the LED ring (like liuqin) never take this path.
 */
#ifndef _ISL97900_LED_H
#define _ISL97900_LED_H

#include <linux/of.h>
#include <linux/types.h>

static inline int isl97900_led_event(struct device_node *node, int event,
				     int brightness)
{
	return 0;
}

#endif /* _ISL97900_LED_H */
