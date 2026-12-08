// SPDX-License-Identifier: GPL-2.0-only
/* Copyright (c) 2012,2014-2017,2019-2021 The Linux Foundation. All rights reserved. */

#include <linux/module.h>
#include <linux/slab.h>
#include <linux/mempool.h>
#include <linux/mm.h>
#include <linux/err.h>
#include <linux/of.h>
#include <linux/xarray.h>
#include <net/cnss_prealloc.h>

MODULE_LICENSE("GPL v2");
MODULE_DESCRIPTION("CNSS prealloc driver");

/* cnss preallocation scheme is a memory pool that always tries to keep a
 * list of free memory for use in emergencies. It is implemented on kernel
 * features: memorypool and kmem cache.
 */

struct cnss_pool {
	size_t size;
	int min;
	const char name[50];
	mempool_t *mp;
	struct kmem_cache *cache;
};

/**
 * Memory pool
 * -----------
 *
 * How to update this table:
 *
 *  1. Add a new row with following elements
 *      size  : Size of one allocation unit in bytes.
 *      min   : Minimum units to be reserved. Used only if a regular
 *              allocation fails.
 *      name  : Name of the cache/pool. Will be displayed in /proc/slabinfo
 *              if not merged with another pool.
 *      mp    : A pointer to memory pool. Updated during init.
 *      cache : A pointer to cache. Updated during init.
 * 2. Always keep the table in increasing order
 * 3. Please keep the reserve pool as minimum as possible as it's always
 *    preallocated.
 * 4. Always profile with different use cases after updating this table.
 * 5. A dynamic view of this pool can be viewed at /proc/slabinfo.
 * 6. Each pool has a sys node at /sys/kernel/slab/<name>
 *
 */

/* size, min pool reserve, name, memorypool handler, cache handler*/
static struct cnss_pool cnss_pools[] = {
	{8 * 1024, 22, "cnss-pool-8k", NULL, NULL},
	{16 * 1024, 16, "cnss-pool-16k", NULL, NULL},
	{32 * 1024, 6, "cnss-pool-32k", NULL, NULL},
	{64 * 1024, 8, "cnss-pool-64k", NULL, NULL},
	{128 * 1024, 5, "cnss-pool-128k", NULL, NULL},
};

/*
 * 6.6 dropped the page -> slab cache link the original put() used to decide
 * whether a buffer belongs to one of the pools. Keep the same information in
 * a small address map instead: get() records the owning pool, put() looks the
 * buffer up and either returns it to its pool or frees it with kfree().
 */
static DEFINE_XARRAY(cnss_pool_map);

/**
 * cnss_pool_alloc_threshold() - Allocation threshold
 *
 * Minimum memory size to be part of cnss pool.
 *
 * Return: Size
 *
 */
static inline size_t cnss_pool_alloc_threshold(void)
{
	return cnss_pools[0].size;
}

/**
 * cnss_pool_int() - Initialize memory pools.
 *
 * Create cnss pools as configured by cnss_pools[]. It is the responsibility of
 * the caller to invoke cnss_pool_deinit() routine to clean it up. This
 * function needs to be called at early boot to preallocate minimum buffers in
 * the pool.
 *
 * Return: 0 - success, otherwise error code.
 *
 */
static int cnss_pool_init(void)
{
	int i;

	for (i = 0; i < ARRAY_SIZE(cnss_pools); i++) {
		/* Create the slab cache */
		cnss_pools[i].cache =
			kmem_cache_create_usercopy(cnss_pools[i].name,
						   cnss_pools[i].size, 0,
						   SLAB_ACCOUNT, 0,
						   cnss_pools[i].size, NULL);
		if (!cnss_pools[i].cache) {
			pr_err("cnss_prealloc: cache %s failed\n",
			       cnss_pools[i].name);
			continue;
		}

		/* Create the pool and associate to slab cache */
		cnss_pools[i].mp =
		    mempool_create(cnss_pools[i].min, mempool_alloc_slab,
				   mempool_free_slab, cnss_pools[i].cache);

		if (!cnss_pools[i].mp) {
			pr_err("cnss_prealloc: mempool %s failed\n",
			       cnss_pools[i].name);
			kmem_cache_destroy(cnss_pools[i].cache);
			cnss_pools[i].cache = NULL;
			continue;
		}

		pr_info("cnss_prealloc: created mempool %s of min size %d * %zu\n",
			cnss_pools[i].name, cnss_pools[i].min,
			cnss_pools[i].size);
	}

	return 0;
}

/**
 * cnss_pool_deinit() - Destroy the pools created by cnss_pool_init().
 */
static void cnss_pool_deinit(void)
{
	int i;

	for (i = 0; i < ARRAY_SIZE(cnss_pools); i++) {
		if (cnss_pools[i].mp) {
			mempool_destroy(cnss_pools[i].mp);
			cnss_pools[i].mp = NULL;
		}
		if (cnss_pools[i].cache) {
			kmem_cache_destroy(cnss_pools[i].cache);
			cnss_pools[i].cache = NULL;
		}
	}

	xa_destroy(&cnss_pool_map);
}

/**
 * cnss_pool_lookup() - Find the smallest pool able to serve @size.
 *
 * Return: pool on success, NULL when @size has to be served by kmalloc().
 */
static struct cnss_pool *cnss_pool_lookup(size_t size)
{
	int i;

	for (i = 0; i < ARRAY_SIZE(cnss_pools); i++) {
		if (!cnss_pools[i].mp)
			continue;
		if (size <= cnss_pools[i].size)
			return &cnss_pools[i];
	}

	return NULL;
}

/**
 * wcnss_prealloc_get() - Allocate memory
 * @size: Size of the memory needed
 *
 * Get memory from the preallocated pool if possible, otherwise from the
 * regular heap. Buffers taken from a pool are remembered so that
 * wcnss_prealloc_put() can return them to the same pool.
 *
 * Return: allocated memory or NULL on failure
 */
void *wcnss_prealloc_get(size_t size)
{
	gfp_t gfp_mask = __GFP_ZERO;
	struct cnss_pool *pool;
	void *mem;

	if (in_interrupt() || irqs_disabled())
		gfp_mask |= GFP_ATOMIC;
	else
		gfp_mask |= GFP_KERNEL;

	if (size < cnss_pool_alloc_threshold())
		return kmalloc(size, gfp_mask);

	pool = cnss_pool_lookup(size);
	if (!pool)
		return kmalloc(size, gfp_mask);

	mem = mempool_alloc(pool->mp, gfp_mask);
	if (!mem)
		return NULL;

	if (xa_err(xa_store(&cnss_pool_map, (unsigned long)mem, pool,
			    GFP_ATOMIC)))
		pr_warn_ratelimited("cnss_prealloc: cannot track pooled buffer\n");

	return mem;
}
EXPORT_SYMBOL(wcnss_prealloc_get);

/**
 * wcnss_prealloc_put() - Relase allocated memory
 * @mem: Allocated memory
 *
 * Free the memory got by wcnss_prealloc_get() to slab or pool reserve if memory
 * pool doesn't have enough elements.
 *
 * Return: 1 - success
 *         0 - fail
 */
int wcnss_prealloc_put(void *mem)
{
	struct cnss_pool *pool;

	if (!mem)
		return 0;

	pool = xa_erase(&cnss_pool_map, (unsigned long)mem);
	if (pool) {
		mempool_free(mem, pool->mp);
		return 1;
	}

	kfree(mem);
	return 1;
}
EXPORT_SYMBOL(wcnss_prealloc_put);

/* Not implemented. Make use of Linux SLAB features. */
void wcnss_prealloc_check_memory_leak(void) {}
EXPORT_SYMBOL(wcnss_prealloc_check_memory_leak);

/* Not implemented. Make use of Linux SLAB features. */
int wcnss_pre_alloc_reset(void) { return -EOPNOTSUPP; }
EXPORT_SYMBOL(wcnss_pre_alloc_reset);

/**
 * cnss_prealloc_is_valid_dt_node_found - Check if valid device tree node
 *                                        present
 *
 * Valid device tree node means a node with "qcom,wlan" property present
 * and "status" property not disabled.
 *
 * Return: true if valid device tree node found, false if not found
 */
static bool cnss_prealloc_is_valid_dt_node_found(void)
{
	struct device_node *dn = NULL;

	for_each_node_with_property(dn, "qcom,wlan") {
		if (of_device_is_available(dn))
			break;
	}

	if (dn)
		return true;

	return false;
}

/*
 * Keep the pools optional so that a pool setup problem can never stop the
 * module (and therefore wlan.ko) from loading. Enabled by default.
 */
static bool create_pools = true;
module_param(create_pools, bool, 0444);
MODULE_PARM_DESC(create_pools, "Create the boot-time prealloc mempools");

static int __init cnss_prealloc_init(void)
{
	if (!cnss_prealloc_is_valid_dt_node_found())
		pr_warn("cnss_prealloc: no available DT node with qcom,wlan; loading anyway\n");

	if (!create_pools)
		return 0;

	cnss_pool_init();

	return 0;
}

static void __exit cnss_prealloc_exit(void)
{
	cnss_pool_deinit();
}

module_init(cnss_prealloc_init);
module_exit(cnss_prealloc_exit);
