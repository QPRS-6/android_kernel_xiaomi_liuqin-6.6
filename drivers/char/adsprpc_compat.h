/* SPDX-License-Identifier: GPL-2.0-only */
/*
 * Copyright (c) 2014, 2018-2019 The Linux Foundation. All rights reserved.
 */
#ifndef ADSPRPC_COMPAT_H
#define ADSPRPC_COMPAT_H

#include <linux/types.h>

/* Present in 5.10 qcom-dma-mapping.h, dropped from the 6.6 copy. */
#ifndef DMA_ATTR_SKIP_ZEROING
#define DMA_ATTR_SKIP_ZEROING		(1UL << 12)
#endif
#ifndef DMA_ATTR_EXEC_MAPPING
#define DMA_ATTR_EXEC_MAPPING		(1UL << 14)
#endif
/* 6.6 qcom-dma-mapping.h renders the sys-cache attrs ineffective. */
#ifndef DMA_ATTR_SYS_CACHE_ONLY
#define DMA_ATTR_SYS_CACHE_ONLY		(0UL)
#endif

/*
 * iommu_dma_enable_best_fit_algo() was a QCOM 5.10 backport that no longer
 * exists in 6.6. The 6.6 dma-iommu IOVA allocator needs no equivalent hint,
 * so provide a no-op to keep the vendor driver unchanged.
 */
struct device;
static inline int iommu_dma_enable_best_fit_algo(struct device *dev)
{
	return 0;
}

#if IS_ENABLED(CONFIG_COMPAT)

#include <linux/compat.h>

/*
 * compat_alloc_user_space() was removed upstream; the compat_ioctl pointer
 * marshalling it backed is now handled by the in_compat_syscall() path.
 * Reimplement the 5.10 helper so the vendor 32-bit ioctl thunks keep
 * working unchanged. It allocates temporary space below the compat user
 * stack pointer, exactly as the 5.10 arm64 arch helper did.
 */
static inline void __user *compat_alloc_user_space(unsigned long len)
{
	void __user *ptr;

	/* If len would occupy more than half of the entire compat space... */
	if (unlikely(len > (((compat_uptr_t)~0) >> 1)))
		return NULL;

	ptr = (void __user *)compat_user_stack_pointer() - len;

	if (unlikely(!access_ok(ptr, len)))
		return NULL;

	return ptr;
}

long compat_fastrpc_device_ioctl(struct file *filp, unsigned int cmd,
				unsigned long arg);
#else

#define compat_fastrpc_device_ioctl	NULL

#endif /* CONFIG_COMPAT */
#endif /* ADSPRPC_COMPAT_H */
