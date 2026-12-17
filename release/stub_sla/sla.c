// SPDX-License-Identifier: GPL-2.0-only
/*
 * The OS4 vendor init still unconditionally runs
 *   insmod /vendor/lib/modules/sla.ko
 * even though that module is not shipped on this build.  Provide a no-op
 * placeholder with the matching vermagic so init does not log a missing file
 * failure on every boot; no kernel functionality depends on it.
 */
#include <linux/init.h>
#include <linux/module.h>

static int __init sla_stub_init(void)
{
	return 0;
}

static void __exit sla_stub_exit(void)
{
}

module_init(sla_stub_init);
module_exit(sla_stub_exit);

MODULE_DESCRIPTION("liuqin no-op placeholder for absent vendor sla module");
MODULE_LICENSE("GPL");
