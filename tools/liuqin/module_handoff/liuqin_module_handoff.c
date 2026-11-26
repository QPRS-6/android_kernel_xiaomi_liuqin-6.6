// SPDX-License-Identifier: GPL-2.0-only
/* Temporary, opt-in first-stage ramdisk preservation for liuqin bring-up. */
#include <linux/errno.h>
#include <linux/init.h>
#include <linux/module.h>
#include <linux/moduleparam.h>
#include <linux/printk.h>
#include <linux/umh.h>

static bool enabled;
module_param(enabled, bool, 0400);
MODULE_PARM_DESC(enabled, "Run the fixed RAM-only preservation helper in first-stage init");

static int __init liuqin_module_handoff_init(void)
{
	char *argv[] = { "/liuqin_module_handoff/prepare", "--prepare", NULL };
	char *envp[] = { "HOME=/", NULL };
	int ret;

	if (!enabled)
		return -EPERM;

	/* An empty static UMH path reports success without executing anything. */
#ifdef CONFIG_STATIC_USERMODEHELPER
	if (!CONFIG_STATIC_USERMODEHELPER_PATH[0]) {
		pr_err("liuqin-module-handoff: refusing disabled static usermode helper; no execution occurred\n");
		return -EOPNOTSUPP;
	}
#endif

	/*
	 * First-stage init loads this last, before SwitchRoot/FreeRamdisk and
	 * policy setup. The helper checks PID1, kernel identity and every source
	 * digest, copies only into a new /dev tmpfs, then makes it read-only.
	 * No partition access, module loading, shell, or readiness publication.
	 */
	pr_info("liuqin-module-handoff: starting fixed first-stage RAM preservation\n");
	ret = call_usermodehelper(argv[0], argv, envp, UMH_WAIT_PROC);
	if (ret) {
		pr_err("liuqin-module-handoff: helper failed, status=%d\n", ret);
		return ret < 0 ? ret : -EIO;
	}
	pr_info("liuqin-module-handoff: helper completed; second-stage binds still require validation\n");
	return 0;
}
module_init(liuqin_module_handoff_init);

MODULE_LICENSE("GPL");
MODULE_DESCRIPTION("Opt-in liuqin RAM-only first/second-stage module handoff");
