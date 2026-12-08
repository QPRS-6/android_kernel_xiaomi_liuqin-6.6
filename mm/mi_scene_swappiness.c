// SPDX-License-Identifier: GPL-2.0-only
#include <linux/module.h>
#include <linux/sched.h>
#include <linux/sizes.h>
#include <linux/swap.h>
#include <trace/hooks/vmscan.h>

/* Piano defaults. Keep 100 MiB of swap headroom across page sizes. */
static int direct_swappiness = 60;
static int kswapd_vm_swappiness = 160;
static bool enabled = true;

static int set_swappiness(const char *val, const struct kernel_param *kp)
{
	int value;
	int ret;

	ret = kstrtoint(val, 0, &value);
	if (ret)
		return ret;
	if (value < -1 || value > 200)
		return -EINVAL;
	WRITE_ONCE(*(int *)kp->arg, value);
	return 0;
}

static const struct kernel_param_ops swappiness_ops = {
	.set = set_swappiness,
	.get = param_get_int,
};

module_param(enabled, bool, 0644);
module_param_cb(vm_swappiness, &swappiness_ops, &direct_swappiness, 0644);
module_param_cb(kswapd_vm_swappiness, &swappiness_ops,
		&kswapd_vm_swappiness, 0644);
MODULE_PARM_DESC(vm_swappiness, "Direct reclaim swappiness (-1 inherits)");
MODULE_PARM_DESC(kswapd_vm_swappiness, "kswapd swappiness (-1 inherits)");

static void tune_swappiness(void *unused, int *swappiness)
{
	int value;

	/* Respect a caller that has already disabled swapping. */
	if (!READ_ONCE(enabled) || !*swappiness)
		return;

	value = current_is_kswapd() ? READ_ONCE(kswapd_vm_swappiness) :
				     READ_ONCE(vm_swappiness);
	if (get_nr_swap_pages() < ((100UL * SZ_1M) >> PAGE_SHIFT))
		*swappiness = 0;
	else if (value >= 0)
		*swappiness = value;
}

static int __init mi_scene_swappiness_init(void)
{
	return register_trace_android_vh_tune_swappiness(tune_swappiness, NULL);
}
module_init(mi_scene_swappiness_init);
