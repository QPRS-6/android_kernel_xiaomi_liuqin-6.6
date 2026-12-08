// SPDX-License-Identifier: GPL-2.0-only
/*
 * Low-memory readahead policy adapted from the Xiaomi XRing kernel.
 * Copyright (C) 2020-2022 Oplus. All rights reserved.
 */
#include <linux/cgroup.h>
#include <linux/fs.h>
#include <linux/mm.h>
#include <linux/module.h>
#include <linux/pagemap.h>
#include <linux/sched/rt.h>
#include <linux/vmstat.h>
#include <trace/hooks/mm.h>

static bool enabled = true;
module_param(enabled, bool, 0644);

static bool reduce_readahead(void)
{
	char name[sizeof("background")];
	unsigned long free_pages, high = 0;
	struct zone *zone;
	int len;

	if (!READ_ONCE(enabled) || rt_task(current))
		return false;

	rcu_read_lock();
	len = cgroup_name(task_css(current, cpuset_cgrp_id)->cgroup,
			  name, sizeof(name));
	rcu_read_unlock();
	if (len != sizeof("background") - 1 || strcmp(name, "background"))
		return false;

	free_pages = global_zone_page_state(NR_FREE_PAGES);
	for_each_populated_zone(zone)
		high += high_wmark_pages(zone);
	return free_pages < high;
}

static void tune_readahead(void *unused, struct readahead_control *ractl,
			   unsigned long *max_pages)
{
	if (*max_pages > 1 && reduce_readahead())
		*max_pages = min(*max_pages,
				 max_t(unsigned long, 1, ractl->ra->ra_pages / 2));
}

static void tune_readaround(void *unused, unsigned int ra_pages, pgoff_t pgoff,
			    pgoff_t *start, unsigned int *size,
			    unsigned int *async_size)
{
	unsigned int reduced = max(1U, ra_pages / 2);

	if (*size <= reduced || !reduce_readahead())
		return;

	*start = pgoff - min_t(pgoff_t, pgoff, reduced / 2);
	*size = reduced;
	*async_size = min(*async_size, reduced / 4);
}

static int __init mi_dynamic_readahead_init(void)
{
	int ret;

	ret = register_trace_android_vh_ra_tuning_max_page(tune_readahead, NULL);
	if (ret)
		return ret;

	ret = register_trace_android_vh_tune_mmap_readaround(tune_readaround, NULL);
	if (ret) {
		unregister_trace_android_vh_ra_tuning_max_page(tune_readahead, NULL);
		tracepoint_synchronize_unregister();
	}
	return ret;
}
module_init(mi_dynamic_readahead_init);
