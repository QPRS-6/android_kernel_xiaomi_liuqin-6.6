// SPDX-License-Identifier: GPL-2.0-only
/*
 * Asynchronous slab reclaim based on Xiaomi's piano-w-oss kshrink_slabd.
 * Copyright (C) 2024 Xiaomi Ltd.
 */

#include <linux/freezer.h>
#include <linux/gfp.h>
#include <linux/jiffies.h>
#include <linux/kthread.h>
#include <linux/memcontrol.h>
#include <linux/mmzone.h>
#include <linux/module.h>
#include <linux/sched.h>
#include <linux/spinlock.h>
#include <linux/wait.h>
#include <trace/hooks/vmscan.h>

unsigned long shrink_slab(gfp_t gfp_mask, int nid, struct mem_cgroup *memcg,
			  int priority);

struct slab_reclaim_request {
	gfp_t gfp_mask;
	int nid;
	int priority;
	struct mem_cgroup *memcg;
};

static DEFINE_SPINLOCK(request_lock);
static DECLARE_WAIT_QUEUE_HEAD(request_wait);
static struct slab_reclaim_request request;
static struct task_struct *slab_worker;
static unsigned long last_queued;
static bool pending;
static bool enabled = true;
module_param(enabled, bool, 0644);
MODULE_PARM_DESC(enabled, "Allow opportunistic asynchronous slab reclaim");

static void try_async_shrink(void *data, gfp_t gfp_mask, int nid,
			     struct mem_cgroup *memcg, int priority, bool *bypass)
{
	unsigned long flags;

	/* Keep stronger retries, drop_caches and background reclaim synchronous. */
	if (*bypass || !READ_ONCE(enabled) || (current->flags & PF_KSWAPD) ||
	    current == slab_worker || (current->flags & PF_MEMALLOC) ||
	    !gfpflags_allow_blocking(gfp_mask) || priority != DEF_PRIORITY)
		return;

	spin_lock_irqsave(&request_lock, flags);
	if (pending || time_before(jiffies, last_queued + HZ) ||
	    !mem_cgroup_tryget(memcg)) {
		spin_unlock_irqrestore(&request_lock, flags);
		return;
	}

	request = (struct slab_reclaim_request) {
		.gfp_mask = gfp_mask,
		.nid = nid,
		.priority = priority,
		.memcg = memcg,
	};
	last_queued = jiffies;
	WRITE_ONCE(pending, true);
	*bypass = true;
	spin_unlock_irqrestore(&request_lock, flags);
	wake_up(&request_wait);
}

static int kshrink_slabd(void *unused)
{
	struct slab_reclaim_request job;

	set_freezable();
	current->flags |= PF_MEMALLOC | PF_KSWAPD;

	for (;;) {
		wait_event_freezable(request_wait,
				     READ_ONCE(pending) || kthread_should_stop());
		if (kthread_freezable_should_stop(NULL))
			break;
		if (!READ_ONCE(pending))
			continue;

		spin_lock_irq(&request_lock);
		job = request;
		spin_unlock_irq(&request_lock);

		shrink_slab(job.gfp_mask, job.nid, job.memcg, job.priority);
		mem_cgroup_put(job.memcg);

		spin_lock_irq(&request_lock);
		WRITE_ONCE(pending, false);
		spin_unlock_irq(&request_lock);
	}

	current->flags &= ~(PF_MEMALLOC | PF_KSWAPD);
	return 0;
}

static int __init kshrink_slabd_init(void)
{
	int ret;

	last_queued = jiffies - HZ;
	slab_worker = kthread_run(kshrink_slabd, NULL, "kshrink_slabd");
	if (IS_ERR(slab_worker))
		return PTR_ERR(slab_worker);

	ret = register_trace_android_vh_shrink_slab_bypass(try_async_shrink, NULL);
	if (ret)
		kthread_stop(slab_worker);

	return ret;
}

static void __exit kshrink_slabd_exit(void)
{
	unregister_trace_android_vh_shrink_slab_bypass(try_async_shrink, NULL);
	tracepoint_synchronize_unregister();
	kthread_stop(slab_worker);
	if (pending)
		mem_cgroup_put(request.memcg);
}

module_init(kshrink_slabd_init);
module_exit(kshrink_slabd_exit);

MODULE_DESCRIPTION("Rate-limited asynchronous slab reclaim");
MODULE_LICENSE("GPL");
