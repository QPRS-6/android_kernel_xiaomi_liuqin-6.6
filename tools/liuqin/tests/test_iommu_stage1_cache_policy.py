#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-only
"""Fresh v65 tests of the real QCOM stage-1 allocator and page-table code.

The pre-edit allocator is an immutable, persistent negative control. The
original 5.10 TCR/MAIR expressions are a separate policy control, not a model
of the original allocator. No old test module or lost temporary input is used.
OS pages, the VMID pool, DMA maintenance and TLB callbacks are host boundaries;
this does not establish hardware coherence, SCM assignment or codec operation.
"""

import hashlib
import json
import os
from pathlib import Path
import re
import subprocess
import unittest

from qseecom_test_support import KERNEL, NativeTest, production_function, without_includes


REVIEW = KERNEL / "dist/host-v65-camera-video-review-20261126-01/cache-policy"
BASELINE = REVIEW / "qcom-io-pgtable-arm.before.c"
ORIGINAL = REVIEW / "original-5.10/qcom-io-pgtable-arm.c"
BASELINE_SHA256 = "10357b84bc90321424bbccd193e235100661ed90b3b900692d71e7ac1a26077b"
PROVENANCE = {}

PRIMITIVES = r'''
#include <assert.h>
#include <errno.h>
#include <stdbool.h>
#include <stdint.h>
#include <stddef.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

typedef uint64_t u64, phys_addr_t, dma_addr_t;
typedef int64_t s64;
typedef uint32_t u32;
typedef unsigned int gfp_t;
typedef struct { bool held; } spinlock_t;
struct device { unsigned int identity; };
struct scatterlist;
struct iommu_iotlb_gather { bool queued; };

#define BIT(n) (1UL << (n))
#define GENMASK(h, l) ((~0UL << (l)) & (~0UL >> (63 - (h))))
#define GENMASK_ULL(h, l) ((~0ULL << (l)) & (~0ULL >> (63 - (h))))
#define FIELD_GET(mask, value) (((value) & (mask)) >> __builtin_ctzll(mask))
#define FIELD_PREP(mask, value) (((uint64_t)(value) << __builtin_ctzll(mask)) & (mask))
#define container_of(pointer, type, member) ((type *)((char *)(pointer) - offsetof(type, member)))
#define SZ_4K (1UL << 12)
#define SZ_16K (1UL << 14)
#define SZ_64K (1UL << 16)
#define SZ_2M (1UL << 21)
#define SZ_32M (1UL << 25)
#define SZ_512M (1UL << 29)
#define SZ_1G (1UL << 30)
#define PAGE_SIZE (1UL << HOST_PAGE_SHIFT)
#define PAGE_MASK (~(PAGE_SIZE - 1))
#define GFP_KERNEL 1U
#define GFP_ATOMIC 2U
#define __GFP_ZERO 4U
#define __GFP_HIGHMEM 8U
#define DMA_TO_DEVICE 1
#define IOMMU_READ BIT(0)
#define IOMMU_WRITE BIT(1)
#define IOMMU_CACHE BIT(2)
#define IOMMU_NOEXEC BIT(3)
#define IOMMU_MMIO BIT(4)
#define IOMMU_PRIV BIT(5)
#define IOMMU_SYS_CACHE BIT(6)
#define IOMMU_SYS_CACHE_NWA BIT(7)
#define CONFIG_IOMMU_IO_PGTABLE_FAST 1
#define CONFIG_IOMMU_IO_PGTABLE_LPAE 1
#define DIV_ROUND_UP(n, d) (((n) + (d) - 1) / (d))
#define min(a, b) ((a) < (b) ? (a) : (b))
#define min_t(type, a, b) min((type)(a), (type)(b))
#define ilog2(n) (63 - __builtin_clzll(n))
#define __ffs(n) __builtin_ctzll(n)
#define __fls(n) (63 - __builtin_clzll(n))
#define round_down(n, alignment) ((n) & ~((alignment) - 1))
#define READ_ONCE(value) (value)
#define WRITE_ONCE(value, next) ((value) = (next))
#define VM_BUG_ON(condition) assert(!(condition))
#define EXPORT_SYMBOL(symbol)

static unsigned int warnings, device_errors, driver_errors;
static unsigned int barriers, dma_barriers, smp_barriers;
#define WARN_ON(condition) ((condition) ? (warnings++, true) : false)
#define dev_err(...) ((void)device_errors++)
#define pr_err(...) ((void)driver_errors++)
#define wmb() ((void)barriers++)
#define dma_wmb() ((void)dma_barriers++)
#define smp_wmb() ((void)smp_barriers++)
#define spin_lock_init(lock) ((lock)->held = false)
#define spin_lock_irqsave(lock, flags) do { \
    assert(!(lock)->held); (lock)->held = true; (flags) = 0; \
} while (0)
#define spin_unlock_irqrestore(lock, flags) do { \
    (void)(flags); assert((lock)->held); (lock)->held = false; \
} while (0)

static uint64_t cmpxchg64_relaxed(uint64_t *pointer, uint64_t expected, uint64_t next)
{
    uint64_t before = *pointer;
    if (before == expected)
        *pointer = next;
    return before;
}

static bool iommu_iotlb_gather_queued(struct iommu_iotlb_gather *gather)
{
    return gather && gather->queued;
}
'''

HOST_BOUNDARIES = r'''
enum { MAX_HOST_PAGES = 64, MAX_HOST_VMIDS = 32 };
struct page {
    void *address;
    u32 vmid;
    bool dma_mapped, deferred;
    dma_addr_t dma_address;
};
static struct page host_pages[MAX_HOST_PAGES];
static unsigned int registry_refs[MAX_HOST_VMIDS];
static unsigned int metadata_live, metadata_calls, registration_calls, unregistration_calls;
static unsigned int page_calls, pages_live, page_frees, deferred_pages;
static unsigned int dma_maps, dma_unmaps, dma_syncs, dma_failures;
static unsigned int tlb_syncs, tlb_invalidations, tlb_flushes, table_adds, table_removes;
static unsigned int generic_calls, fast_calls;
static unsigned int fail_metadata_at, fail_page_at, fail_dma_at;
static bool fail_registration, translate_dma;
static struct device walker = { .identity = 65 };
static unsigned int cookie_token;

static void *kmalloc(size_t size, gfp_t flags)
{
    assert(flags == GFP_KERNEL);
    if (++metadata_calls == fail_metadata_at)
        return NULL;
    void *memory = malloc(size);
    assert(memory);
    metadata_live++;
    return memory;
}

static void kfree(void *memory)
{
    assert(memory && metadata_live);
    metadata_live--;
    free(memory);
}

static int qcom_io_pgtable_allocator_register(u32 vmid)
{
    assert(vmid < MAX_HOST_VMIDS);
    registration_calls++;
    if (fail_registration)
        return -ENOMEM;
    registry_refs[vmid]++;
    return 0;
}

static void qcom_io_pgtable_allocator_unregister(u32 vmid)
{
    assert(vmid < MAX_HOST_VMIDS && registry_refs[vmid]);
    if (registry_refs[vmid] == 1)
        for (unsigned int i = 0; i < MAX_HOST_PAGES; i++)
            assert(!host_pages[i].address || host_pages[i].vmid != vmid);
    registry_refs[vmid]--;
    unregistration_calls++;
}

static struct page *qcom_io_pgtable_alloc_page(u32 vmid, gfp_t flags)
{
    assert(vmid < MAX_HOST_VMIDS && registry_refs[vmid]);
    assert((flags & __GFP_ZERO) && !(flags & __GFP_HIGHMEM));
    if (++page_calls == fail_page_at)
        return NULL;
    for (unsigned int i = 0; i < MAX_HOST_PAGES; i++) {
        if (host_pages[i].address)
            continue;
        void *memory = NULL;
        assert(!posix_memalign(&memory, PAGE_SIZE, PAGE_SIZE));
        memset(memory, 0, PAGE_SIZE);
        host_pages[i] = (struct page){ .address = memory, .vmid = vmid };
        pages_live++;
        return &host_pages[i];
    }
    assert(!"host page inventory exhausted");
    return NULL;
}

static struct page *virt_to_page(void *address)
{
    for (unsigned int i = 0; i < MAX_HOST_PAGES; i++) {
        uintptr_t begin = (uintptr_t)host_pages[i].address;
        if (begin && (uintptr_t)address >= begin && (uintptr_t)address < begin + PAGE_SIZE)
            return &host_pages[i];
    }
    assert(!"address does not belong to a live host page");
    return NULL;
}

static void *page_address(struct page *page)
{
    assert(page->address);
    return page->address;
}

static void qcom_io_pgtable_free_page(struct page *page)
{
    assert(page->address && !page->dma_mapped && registry_refs[page->vmid]);
    if (page->deferred) {
        assert(deferred_pages);
        deferred_pages--;
    }
    free(page->address);
    *page = (struct page){0};
    pages_live--;
    page_frees++;
}

static phys_addr_t virt_to_phys(void *address)
{
    return (uintptr_t)address;
}
#define __pa(address) virt_to_phys(address)
#define __va(address) ((void *)(uintptr_t)(address))

static dma_addr_t dma_map_single(struct device *device, void *address, size_t size, int direction)
{
    assert(device == &walker && size <= PAGE_SIZE && direction == DMA_TO_DEVICE);
    struct page *page = virt_to_page(address);
    assert(!page->dma_mapped);
    if (++dma_maps == fail_dma_at) {
        dma_failures++;
        return UINT64_MAX;
    }
    page->dma_mapped = true;
    page->dma_address = virt_to_phys(address) + (translate_dma ? PAGE_SIZE : 0);
    return page->dma_address;
}

static bool dma_mapping_error(struct device *device, dma_addr_t address)
{
    assert(device == &walker);
    return address == UINT64_MAX;
}

static void dma_unmap_single(struct device *device, dma_addr_t address, size_t size, int direction)
{
    assert(device == &walker && size <= PAGE_SIZE && direction == DMA_TO_DEVICE);
    for (unsigned int i = 0; i < MAX_HOST_PAGES; i++) {
        if (host_pages[i].address && host_pages[i].dma_mapped && host_pages[i].dma_address == address) {
            host_pages[i].dma_mapped = false;
            dma_unmaps++;
            return;
        }
    }
    assert(!"DMA unmap does not match an outstanding mapping");
}

static void dma_sync_single_for_device(struct device *device, dma_addr_t address, size_t size, int direction)
{
    assert(device == &walker && direction == DMA_TO_DEVICE);
    struct page *page = virt_to_page((void *)(uintptr_t)address);
    assert(page->dma_mapped && size && address + size <= (uintptr_t)page->address + PAGE_SIZE);
    dma_syncs++;
}

static void drain_deferred(void)
{
    for (unsigned int i = 0; i < MAX_HOST_PAGES; i++)
        if (host_pages[i].address && host_pages[i].deferred)
            qcom_io_pgtable_free_page(&host_pages[i]);
    assert(!deferred_pages);
}

static void host_tlb_add_walk_page(void *cookie, void *address)
{
    assert(cookie == &cookie_token);
    struct page *page = virt_to_page(address);
    assert(!page->deferred && !page->dma_mapped);
    page->deferred = true;
    deferred_pages++;
}

static void host_tlb_add_inv(void *cookie)
{
    assert(cookie == &cookie_token);
    tlb_invalidations++;
}

static void host_tlb_sync(void *cookie)
{
    assert(cookie == &cookie_token);
    tlb_syncs++;
    drain_deferred();
}

static void host_tlb_flush_all(void *cookie)
{
    assert(cookie == &cookie_token);
    tlb_flushes++;
    drain_deferred();
}

static void host_log_new_table(void *cookie, void *address, unsigned long iova, size_t size)
{
    (void)iova;
    (void)size;
    assert(cookie == &cookie_token && virt_to_page(address));
    table_adds++;
}

static void host_log_remove_table(void *cookie, void *address, unsigned long iova, size_t size)
{
    (void)address;
    (void)iova;
    (void)size;
    assert(cookie == &cookie_token);
    table_removes++;
}

static const struct qcom_iommu_flush_ops flush_ops = {
    .tlb_add_walk_page = host_tlb_add_walk_page,
    .tlb_add_inv = host_tlb_add_inv,
    .tlb_sync = host_tlb_sync,
};
static const struct qcom_iommu_pgtable_log_ops log_ops = {
    .log_new_table = host_log_new_table,
    .log_remove_table = host_log_remove_table,
};
static const struct iommu_flush_ops generic_flush_ops = { .tlb_flush_all = host_tlb_flush_all };

struct io_pgtable_ops *alloc_io_pgtable_ops(enum io_pgtable_fmt format, struct io_pgtable_cfg *cfg, void *cookie)
{
    assert(format < IO_PGTABLE_NUM_FMTS && cfg && cookie == &cookie_token);
    generic_calls++;
    return NULL;
}

void free_io_pgtable_ops(struct io_pgtable_ops *ops)
{
    (void)ops;
    assert(!"generic free is outside the QCOM fixture");
}

static struct io_pgtable *host_fast_alloc(struct io_pgtable_cfg *cfg, void *cookie)
{
    assert(cfg && cookie == &cookie_token);
    fast_calls++;
    return NULL;
}

static void host_fast_free(struct io_pgtable *iop)
{
    (void)iop;
    assert(!"FAST free is outside the QCOM fixture");
}

struct io_pgtable_init_fns io_pgtable_av8l_fast_init_fns = {
    .alloc = host_fast_alloc, .free = host_fast_free,
};
static bool qcom_selftest_running;
static size_t __arm_lpae_unmap(struct qcom_lpae_io_pgtable *, struct iommu_iotlb_gather *,
                             unsigned long, size_t, size_t, int, arm_lpae_iopte *, unsigned long *);
'''

CASES = r'''
static unsigned long native_sizes(void)
{
    if (PAGE_SIZE == SZ_4K)
        return SZ_4K | SZ_2M | SZ_1G;
    if (PAGE_SIZE == SZ_16K)
        return SZ_16K | SZ_32M;
    assert(PAGE_SIZE == SZ_64K);
    return SZ_64K | SZ_512M;
}

static struct qcom_io_pgtable_info configuration(bool coherent, unsigned long quirks)
{
    return (struct qcom_io_pgtable_info){
        .cfg = {
            .pgsize_bitmap = native_sizes(), .ias = 39, .oas = 48,
            .coherent_walk = coherent, .quirks = quirks,
            .iommu_dev = &walker, .tlb = &generic_flush_ops,
        },
        .iommu_tlb_ops = &flush_ops, .pgtable_log_ops = &log_ops,
    };
}

static void no_leaks(void)
{
    assert(!metadata_live && !pages_live && !deferred_pages);
    for (unsigned int i = 0; i < MAX_HOST_VMIDS; i++)
        assert(!registry_refs[i]);
    assert(dma_maps == dma_unmaps + dma_failures);
}

static void mair_is_exact(const struct io_pgtable_cfg *cfg)
{
    const unsigned int bytes[8] = { 0x44, 0xff, 0x04, 0xf4, 0xe4, 0xef, 0x00, 0x00 };
    assert(cfg->arm_lpae_s1_cfg.mair == 0x0000efe4f404ff44ULL);
    for (unsigned int i = 0; i < 8; i++)
        assert(((cfg->arm_lpae_s1_cfg.mair >> (8 * i)) & 0xff) == bytes[i]);
}

static unsigned int granule_encoding(bool upper)
{
    if (PAGE_SIZE == SZ_4K)
        return upper ? 2 : 0;
    if (PAGE_SIZE == SZ_16K)
        return upper ? 1 : 2;
    return upper ? 3 : 1;
}

static struct io_pgtable_ops *allocate(struct qcom_io_pgtable_info *info)
{
    bool coherent = info->cfg.coherent_walk;
    unsigned long quirks = info->cfg.quirks;
    struct io_pgtable_ops *ops = qcom_alloc_io_pgtable_ops(QCOM_ARM_64_LPAE_S1, info, &cookie_token);
    assert(ops && !warnings);
    assert(info->cfg.coherent_walk == coherent && info->cfg.quirks == quirks);
    struct io_pgtable *iop = io_pgtable_ops_to_pgtable(ops);
    struct qcom_lpae_io_pgtable *data = qcom_io_pgtable_ops_to_data(ops);
    assert(iop->fmt == QCOM_ARM_64_LPAE_S1 && iop->cookie == &cookie_token);
    assert(iop->cfg.coherent_walk == coherent && iop->cfg.quirks == quirks);
    assert(data->vmid == info->vmid && registry_refs[data->vmid]);
    assert(ops->map_pages == qcom_arm_lpae_map_pages && ops->unmap_pages == qcom_arm_lpae_unmap_pages);
    assert(info->cfg.arm_lpae_s1_cfg.ttbr == virt_to_phys(data->pgd));
    assert(barriers);
    for (size_t i = 0; i < ARM_LPAE_PGD_SIZE(data) / sizeof(arm_lpae_iopte); i++)
        assert(!((arm_lpae_iopte *)data->pgd)[i]);
    mair_is_exact(&info->cfg);
    return ops;
}

static void release(struct io_pgtable_ops *ops)
{
    unsigned int before = tlb_flushes;
    qcom_free_io_pgtable_ops(ops);
    assert(tlb_flushes == before + 1);
}

static arm_lpae_iopte *leaf(struct io_pgtable_ops *ops, unsigned long iova)
{
    struct qcom_lpae_io_pgtable *data = qcom_io_pgtable_ops_to_data(ops);
    arm_lpae_iopte *entry = data->pgd;
    for (int level = data->start_level; level < ARM_LPAE_MAX_LEVELS; level++) {
        entry += ARM_LPAE_LVL_IDX(iova, level, data);
        assert(*entry);
        if (iopte_leaf(*entry, level, data->iop.fmt))
            return entry;
        entry = iopte_deref(*entry, data);
    }
    assert(!"no leaf in production page table");
    return NULL;
}

static unsigned long cache_hint(const char *name)
{
    if (!strcmp(name, "default"))
        return 0;
    if (!strcmp(name, "llc"))
        return IO_PGTABLE_QUIRK_ARM_OUTER_WBWA;
    if (!strcmp(name, "nwa"))
        return IO_PGTABLE_QUIRK_QCOM_USE_LLC_NWA;
    assert(!strcmp(name, "both"));
    return IO_PGTABLE_QUIRK_ARM_OUTER_WBWA | IO_PGTABLE_QUIRK_QCOM_USE_LLC_NWA;
}

static void map_two(struct io_pgtable_ops *ops, unsigned long iova, phys_addr_t pa, int prot)
{
    size_t mapped = 0;
    assert(!ops->map_pages(ops, iova, pa, PAGE_SIZE, 2, prot, GFP_KERNEL, &mapped));
    assert(mapped == 2 * PAGE_SIZE);
    assert(ops->iova_to_phys(ops, iova) == pa);
    assert(ops->iova_to_phys(ops, iova + PAGE_SIZE + 37) == pa + PAGE_SIZE + 37);
}

static void unmap_two(struct io_pgtable_ops *ops, unsigned long iova)
{
    unsigned int before = page_frees;
    assert(ops->unmap_pages(ops, iova, PAGE_SIZE, 2, NULL) == 2 * PAGE_SIZE);
    assert(!ops->iova_to_phys(ops, iova) && !ops->iova_to_phys(ops, iova + PAGE_SIZE));
    assert(deferred_pages == 1 && page_frees == before && tlb_invalidations);
}

int main(int argc, char **argv)
{
    assert(argc == 2);
    const char *name = argv[1];
    const unsigned long llc = IO_PGTABLE_QUIRK_ARM_OUTER_WBWA;
    struct qcom_io_pgtable_info info = configuration(true, llc);
    struct io_pgtable_ops *ops;
    unsigned long iova = 0x400000UL;
    phys_addr_t pa = 0x90000000ULL;
    const int rw = IOMMU_READ | IOMMU_WRITE | IOMMU_NOEXEC;

    if (!strncmp(name, "preedit-guard-", 14)) {
        info.cfg.quirks = cache_hint(name + 14);
        assert(!preedit_arm_64_lpae_alloc_pgtable_s1(&info.cfg, &cookie_token));
        assert(warnings == 1 && registration_calls == 1 && unregistration_calls == 1);
        assert(!page_calls && !dma_maps && info.cfg.coherent_walk);
    } else if (!strcmp(name, "preedit-mair-signed-shift")) {
        info = configuration(false, llc);
        (void)preedit_arm_64_lpae_alloc_pgtable_s1(&info.cfg, &cookie_token);
        assert(!"the pre-edit signed shift must be rejected by UBSan");
    } else if (!strncmp(name, "policy-", 7)) {
        const char *mode = name + 7;
        bool coherent = !strncmp(mode, "coherent-", 9);
        const char *hint = mode + (coherent ? 9 : 12);
        if (!coherent)
            assert(!strncmp(mode, "noncoherent-", 12));
        unsigned long quirks = cache_hint(hint);
        info = configuration(coherent, quirks);
        struct io_pgtable_cfg original = info.cfg;
        original.quirks = 0;
        if (quirks & llc)
            original.quirks |= ORIGINAL_IO_PGTABLE_QUIRK_QCOM_USE_UPSTREAM_HINT;
        if (quirks & IO_PGTABLE_QUIRK_QCOM_USE_LLC_NWA)
            original.quirks |= ORIGINAL_IO_PGTABLE_QUIRK_QCOM_USE_LLC_NWA;
        original_510_walk_and_mair(&original);
        ops = allocate(&info);
        assert(info.cfg.arm_lpae_s1_cfg.tcr.sh == (coherent ? 3 : 2));
        assert(info.cfg.arm_lpae_s1_cfg.tcr.irgn == (coherent ? 1 : 0));
        assert(info.cfg.arm_lpae_s1_cfg.tcr.orgn == (coherent || (quirks & llc) ? 1 : quirks ? 3 : 0));
        assert(info.cfg.arm_lpae_s1_cfg.tcr.sh == original.arm_lpae_s1_cfg.tcr.sh);
        assert(info.cfg.arm_lpae_s1_cfg.tcr.irgn == original.arm_lpae_s1_cfg.tcr.irgn);
        assert(info.cfg.arm_lpae_s1_cfg.tcr.orgn == original.arm_lpae_s1_cfg.tcr.orgn);
        assert(info.cfg.arm_lpae_s1_cfg.mair == original.arm_lpae_s1_cfg.mair);
        assert(dma_maps == (coherent ? 0U : 1U));
        release(ops);
    } else if (!strncmp(name, "allocation-", 11)) {
        const char *failure = name + 11;
        if (!strcmp(failure, "unknown-coherent"))
            info.cfg.quirks |= BIT(20);
        else if (!strcmp(failure, "unknown-noncoherent")) {
            info.cfg.coherent_walk = false;
            info.cfg.quirks |= BIT(20);
        } else if (!strcmp(failure, "empty-bitmap"))
            info.cfg.pgsize_bitmap = 0;
        else if (!strcmp(failure, "unsupported-bitmap"))
            info.cfg.pgsize_bitmap = SZ_2M;
        else if (!strcmp(failure, "output-size"))
            info.cfg.oas = 47;
        else if (!strcmp(failure, "metadata"))
            fail_metadata_at = 1;
        else if (!strcmp(failure, "registry"))
            fail_registration = true;
        else if (!strcmp(failure, "coherent-pgd"))
            fail_page_at = 1;
        else if (!strcmp(failure, "noncoherent-pgd")) {
            info.cfg.coherent_walk = false;
            fail_page_at = 1;
        } else if (!strcmp(failure, "pgd-dma-error")) {
            info.cfg.coherent_walk = false;
            fail_dma_at = 1;
        } else {
            assert(!strcmp(failure, "pgd-dma-translation"));
            info.cfg.coherent_walk = false;
            translate_dma = true;
        }
        unsigned long quirks = info.cfg.quirks;
        bool coherent = info.cfg.coherent_walk;
        assert(!qcom_alloc_io_pgtable_ops(QCOM_ARM_64_LPAE_S1, &info, &cookie_token));
        assert(!warnings && info.cfg.quirks == quirks && info.cfg.coherent_walk == coherent);
        assert(!info.cfg.arm_lpae_s1_cfg.ttbr);
        assert(registration_calls == unregistration_calls + (fail_registration ? 1U : 0U));
        if (!strncmp(failure, "unknown-", 8))
            assert(!metadata_calls && !registration_calls && !page_calls);
        if (fail_dma_at)
            assert(dma_maps == 1 && dma_failures == 1 && !dma_unmaps && page_frees == 1);
        if (translate_dma)
            assert(dma_maps == 1 && dma_unmaps == 1 && page_frees == 1 && device_errors == 1);
    } else if (!strncmp(name, "mapping-", 8)) {
        const char *failure = name + 8;
        bool dma_failure = !strncmp(failure, "child-dma-", 10);
        if (dma_failure)
            info.cfg.coherent_walk = false;
        ops = allocate(&info);
        size_t size = PAGE_SIZE, count = 1, mapped = 0;
        int expected = -EINVAL, prot = rw;
        if (!strcmp(failure, "unsupported-size"))
            size = SZ_16K;
        else if (!strcmp(failure, "zero-size"))
            size = 0;
        else if (!strcmp(failure, "zero-count"))
            count = 0;
        else if (!strcmp(failure, "iova-range")) {
            iova = 1UL << info.cfg.ias;
            expected = -ERANGE;
        } else if (!strcmp(failure, "physical-range")) {
            pa = 1ULL << info.cfg.oas;
            expected = -ERANGE;
        } else if (!strcmp(failure, "first-child-allocation")) {
            fail_page_at = page_calls + 1;
            expected = -ENOMEM;
        } else if (!strcmp(failure, "second-child-allocation")) {
            fail_page_at = page_calls + 2;
            expected = -ENOMEM;
        } else if (!strcmp(failure, "child-dma-error")) {
            fail_dma_at = dma_maps + 1;
            expected = -ENOMEM;
        } else if (!strcmp(failure, "child-dma-translation")) {
            translate_dma = true;
            expected = -ENOMEM;
        } else {
            assert(!strcmp(failure, "no-access"));
            prot = IOMMU_NOEXEC | IOMMU_SYS_CACHE;
            expected = 0;
        }
        assert(ops->map_pages(ops, iova, pa, size, count, prot, GFP_KERNEL, &mapped) == expected);
        assert(!mapped && !ops->iova_to_phys(ops, iova));
        assert(warnings == (expected == -EINVAL || expected == -ERANGE ? 1U : 0U));
        if (!expected)
            assert(page_calls == 1 && pages_live == 1);
        if (translate_dma)
            assert(device_errors == 1);
        release(ops);
    } else if (!strncmp(name, "pte-", 4)) {
        const char *attributes = name + 4;
        int prot = rw;
        unsigned int index = 0, mair_byte = 0x44;
        if (!strcmp(attributes, "uncached")) {
        } else if (!strcmp(attributes, "cached")) {
            prot |= IOMMU_CACHE;
            index = 1;
            mair_byte = 0xff;
        } else if (!strcmp(attributes, "outer-wa")) {
            prot |= IOMMU_SYS_CACHE;
            index = 3;
            mair_byte = 0xf4;
        } else if (!strcmp(attributes, "outer-nwa")) {
            prot |= IOMMU_SYS_CACHE_NWA;
            index = 4;
            mair_byte = 0xe4;
        } else if (!strcmp(attributes, "cached-outer-nwa")) {
            prot |= IOMMU_CACHE | IOMMU_SYS_CACHE_NWA;
            index = 5;
            mair_byte = 0xef;
        } else if (!strcmp(attributes, "device-priority")) {
            prot |= IOMMU_MMIO | IOMMU_CACHE | IOMMU_SYS_CACHE | IOMMU_SYS_CACHE_NWA;
            index = 2;
            mair_byte = 0x04;
        } else {
            assert(!strcmp(attributes, "readonly-privileged"));
            prot = IOMMU_READ | IOMMU_PRIV | IOMMU_NOEXEC;
        }
        ops = allocate(&info);
        map_two(ops, iova, pa, prot);
        arm_lpae_iopte value = *leaf(ops, iova);
        assert(((value >> 2) & 7) == index);
        assert(((info.cfg.arm_lpae_s1_cfg.mair >> (8 * index)) & 0xff) == mair_byte);
        assert((value & ARM_LPAE_PTE_AF) && (value & ARM_LPAE_PTE_nG));
        assert((value & ARM_LPAE_PTE_XN) == ARM_LPAE_PTE_XN);
        assert((value & (3ULL << 8)) == (prot & IOMMU_CACHE ? ARM_LPAE_PTE_SH_IS : ARM_LPAE_PTE_SH_OS));
        assert((value & (3ULL << 6)) == (prot & IOMMU_PRIV ? ARM_LPAE_PTE_AP_RDONLY : ARM_LPAE_PTE_AP_UNPRIV));
        unmap_two(ops, iova);
        assert(!dma_syncs);
        release(ops);
    } else if (!strncmp(name, "lifetime-", 9)) {
        const char *operation = name + 9;
        if (!strcmp(operation, "noncoherent-deferred"))
            info.cfg.coherent_walk = false;
        if (!strcmp(operation, "shared-vmid"))
            info.vmid = 9;
        ops = allocate(&info);
        map_two(ops, iova, pa, rw);
        if (!strcmp(operation, "duplicate-preserved")) {
            size_t mapped = 0;
            arm_lpae_iopte before = *leaf(ops, iova);
            assert(ops->map_pages(ops, iova, pa + SZ_2M, PAGE_SIZE, 1, rw, GFP_KERNEL, &mapped) == -EEXIST);
            assert(!mapped && warnings == 1 && *leaf(ops, iova) == before);
            assert(ops->iova_to_phys(ops, iova) == pa);
        } else if (!strcmp(operation, "shared-vmid")) {
            struct qcom_io_pgtable_info second = configuration(true, llc);
            second.vmid = 9;
            struct io_pgtable_ops *second_ops = allocate(&second);
            assert(registry_refs[9] == 2);
            release(second_ops);
            assert(registry_refs[9] == 1 && metadata_live == 1);
            assert(ops->iova_to_phys(ops, iova) == pa);
        } else
            assert(!strcmp(operation, "coherent-deferred") || !strcmp(operation, "noncoherent-deferred") ||
                   !strcmp(operation, "reuse-after-tlb-sync"));
        unmap_two(ops, iova);
        if (!strcmp(operation, "reuse-after-tlb-sync")) {
            unsigned int before = tlb_syncs;
            map_two(ops, iova, pa, rw);
            assert(tlb_syncs > before && !deferred_pages);
            unmap_two(ops, iova);
        }
        assert(info.cfg.coherent_walk ? !dma_syncs : dma_syncs > 0);
        release(ops);
    } else if (!strncmp(name, "unmapping-", 10)) {
        ops = allocate(&info);
        if (!strcmp(name, "unmapping-out-of-range")) {
            assert(!ops->unmap_pages(ops, 1UL << info.cfg.ias, PAGE_SIZE, 1, NULL));
        } else {
            assert(!strcmp(name, "unmapping-zero-count"));
            assert(!ops->unmap_pages(ops, iova, PAGE_SIZE, 0, NULL));
        }
        assert(warnings == 1 && !tlb_invalidations);
        release(ops);
    } else if (!strncmp(name, "output-", 7)) {
        const unsigned int sizes[] = {32, 36, 40, 42, 44, 48};
        bool found = false;
        for (unsigned int i = 0; i < sizeof(sizes) / sizeof(sizes[0]); i++) {
            if (strtoul(name + 7, NULL, 10) != sizes[i])
                continue;
            info.cfg.oas = sizes[i];
            ops = allocate(&info);
            assert(info.cfg.arm_lpae_s1_cfg.tcr.ips == i && info.cfg.arm_lpae_s1_cfg.tcr.tsz == 25);
            release(ops);
            found = true;
            break;
        }
        assert(found);
    } else if (!strncmp(name, "route-", 6)) {
        enum io_pgtable_fmt format;
        if (!strcmp(name, "route-generic"))
            format = ARM_64_LPAE_S1;
        else if (!strcmp(name, "route-fast"))
            format = ARM_V8L_FAST;
        else {
            assert(!strcmp(name, "route-invalid"));
            format = IO_PGTABLE_NUM_FMTS + 1;
        }
        assert(!qcom_alloc_io_pgtable_ops(format, &info, &cookie_token));
        assert(info.cfg.coherent_walk && info.cfg.quirks == llc);
        assert(!metadata_calls && !registration_calls && !page_calls && !warnings);
        assert(generic_calls == (!strcmp(name, "route-generic") ? 1U : 0U));
        assert(fast_calls == (!strcmp(name, "route-fast") ? 1U : 0U));
        assert(driver_errors == (!strcmp(name, "route-invalid") ? 1U : 0U));
    } else if (!strcmp(name, "native-preferred")) {
        info.cfg.pgsize_bitmap = SZ_4K | SZ_16K | SZ_64K | SZ_2M | SZ_32M | SZ_512M | SZ_1G;
        ops = allocate(&info);
        assert(info.cfg.pgsize_bitmap == native_sizes());
        assert(ARM_LPAE_GRANULE(qcom_io_pgtable_ops_to_data(ops)) == PAGE_SIZE);
        release(ops);
    } else if (!strcmp(name, "native-52-bit-physical")) {
        assert(PAGE_SIZE == SZ_64K);
        info.cfg.ias = 48;
        info.cfg.oas = 52;
        info.cfg.pgsize_bitmap |= 1ULL << 42;
        ops = allocate(&info);
        assert(info.cfg.arm_lpae_s1_cfg.tcr.ips == 6 && info.cfg.arm_lpae_s1_cfg.tcr.tsz == 16);
        assert(info.cfg.pgsize_bitmap == (SZ_64K | SZ_512M | (1ULL << 42)));
        pa |= 1ULL << 50;
        map_two(ops, iova, pa, rw | IOMMU_SYS_CACHE_NWA);
        unmap_two(ops, iova);
        release(ops);
    } else {
        assert(!strncmp(name, "native-", 7));
        bool upper = !strncmp(name + 7, "upper-", 6);
        const char *mode = name + 13;
        assert(upper || !strncmp(name + 7, "lower-", 6));
        bool coherent = !strcmp(mode, "coherent");
        assert(coherent || !strcmp(mode, "noncoherent"));
        info.cfg.coherent_walk = coherent;
        if (upper) {
            info.cfg.quirks |= IO_PGTABLE_QUIRK_ARM_NS | IO_PGTABLE_QUIRK_ARM_TTBR1;
            iova = ~0UL - (1UL << 30) + 1;
        }
        ops = allocate(&info);
        assert(info.cfg.arm_lpae_s1_cfg.tcr.tg == granule_encoding(upper));
        assert(info.cfg.arm_lpae_s1_cfg.tcr.sh == (coherent ? 3 : 2));
        assert(info.cfg.arm_lpae_s1_cfg.tcr.irgn == (coherent ? 1 : 0));
        assert(info.cfg.arm_lpae_s1_cfg.tcr.orgn == 1);
        assert(info.cfg.arm_lpae_s1_cfg.tcr.ips == 5 && info.cfg.arm_lpae_s1_cfg.tcr.tsz == 25);
        map_two(ops, iova, pa, rw | IOMMU_SYS_CACHE_NWA);
        assert(((*leaf(ops, iova) & ARM_LPAE_PTE_NS) != 0) == upper);
        if (upper) {
            struct qcom_lpae_io_pgtable *data = qcom_io_pgtable_ops_to_data(ops);
            arm_lpae_iopte *root = data->pgd;
            assert(root[ARM_LPAE_LVL_IDX(iova, data->start_level, data)] & ARM_LPAE_PTE_NSTABLE);
        }
        unmap_two(ops, iova);
        assert(coherent ? !dma_maps && !dma_syncs : dma_maps > 0 && dma_syncs > 0);
        release(ops);
    }

    no_leaks();
    if (!fail_registration)
        assert(registration_calls == unregistration_calls);
    puts("ok");
    return 0;
}
'''

FUNCTIONS = (
    "static arm_lpae_iopte iopte_val(",
    "static int iopte_tblcnt(",
    "static void iopte_tblcnt_set(",
    "static void iopte_tblcnt_sub(",
    "static void iopte_tblcnt_add(",
    "static arm_lpae_iopte paddr_to_iopte(",
    "static phys_addr_t iopte_to_paddr(",
    "static dma_addr_t __arm_lpae_dma_addr(",
    "static void *__qcom_lpae_alloc_pages(",
    "static void __qcom_lpae_free_pages(",
    "static void __qcom_lpae_sync_pte(",
    "static void __arm_lpae_set_pte(",
    "static void __arm_lpae_init_pte(",
    "static int arm_lpae_init_pte(",
    "static arm_lpae_iopte arm_lpae_install_table(",
    "static int __arm_lpae_map(",
    "static arm_lpae_iopte arm_lpae_prot_to_pte(",
    "int qcom_arm_lpae_map_pages(",
    "static void __qcom_lpae_free_pgtable(",
    "static void arm_lpae_free_pgtable(",
    "static size_t arm_lpae_split_blk_unmap(",
    "static size_t __arm_lpae_unmap(",
    "size_t qcom_arm_lpae_unmap_pages(",
    "static phys_addr_t arm_lpae_iova_to_phys(",
    "static void arm_lpae_restrict_pgsizes(",
    "static struct qcom_lpae_io_pgtable *\narm_lpae_alloc_pgtable(",
    "static struct io_pgtable *\narm_64_lpae_alloc_pgtable_s1(",
)
S1_SIGNATURE = FUNCTIONS[-1]

POLICY_CASES = tuple(
    f"policy-{walk}-{hint}"
    for walk in ("coherent", "noncoherent")
    for hint in ("default", "llc", "nwa", "both")
)
COMMON_CASES = (
    *(f"preedit-guard-{hint}" for hint in ("llc", "nwa", "both")),
    *POLICY_CASES,
    *(f"allocation-{failure}" for failure in (
        "unknown-coherent", "unknown-noncoherent", "empty-bitmap", "unsupported-bitmap",
        "output-size", "metadata", "registry", "coherent-pgd", "noncoherent-pgd",
        "pgd-dma-error", "pgd-dma-translation",
    )),
    *(f"mapping-{failure}" for failure in (
        "unsupported-size", "zero-size", "zero-count", "iova-range", "physical-range",
        "first-child-allocation", "second-child-allocation", "child-dma-error",
        "child-dma-translation", "no-access",
    )),
    *(f"pte-{attributes}" for attributes in (
        "uncached", "cached", "outer-wa", "outer-nwa", "cached-outer-nwa",
        "device-priority", "readonly-privileged",
    )),
    *(f"lifetime-{operation}" for operation in (
        "duplicate-preserved", "coherent-deferred", "noncoherent-deferred",
        "reuse-after-tlb-sync", "shared-vmid",
    )),
    "unmapping-out-of-range", "unmapping-zero-count",
    *(f"output-{size}" for size in (32, 36, 40, 42, 44, 48)),
    "route-generic", "route-fast", "route-invalid",
)
NATIVE_CASES = (
    *(f"native-{space}-{walk}" for space in ("lower", "upper")
      for walk in ("coherent", "noncoherent")),
    "native-preferred",
)


def declaration(text, marker):
    start = text.index(marker)
    opening = text.index("{", start)
    depth, end = 1, opening + 1
    while depth:
        depth += (text[end] == "{") - (text[end] == "}")
        end += 1
    return text[start:text.index(";", end) + 1] + "\n"


def original_policy_control(text, original_header):
    body = production_function(text, S1_SIGNATURE)
    walk = body[body.index("\t/* TCR */"):body.index("\ttg1 =")]
    mair = body[body.index("\t/* MAIRs */"):body.index("\t/* Looking good;")]
    definitions = "\n".join(re.findall(r"^#define ARM_LPAE_MAIR_[^\n]+", text, re.M)) + "\n"
    quirks = "\n".join(re.findall(
        r"^#define IO_PGTABLE_QUIRK_QCOM_USE_(?:UPSTREAM_HINT|LLC_NWA)[^\n]+",
        original_header, re.M,
    )) + "\n"
    assert "0xf4ULL" in definitions and "BIT(31)" in quirks and "BIT(30)" in quirks
    control = (definitions + quirks + "\nstatic void original_510_walk_and_mair(struct io_pgtable_cfg *cfg)\n{\n"
               "\tu64 reg;\n\ttypeof(&cfg->arm_lpae_s1_cfg.tcr) tcr = &cfg->arm_lpae_s1_cfg.tcr;\n"
               + walk + mair + "}\n")
    # Namespace only: preserve the old ULL types and the actual old quirk bits.
    return control.replace("ARM_LPAE_MAIR_", "ORIGINAL_ARM_LPAE_MAIR_").replace(
        "IO_PGTABLE_QUIRK_QCOM_", "ORIGINAL_IO_PGTABLE_QUIRK_QCOM_"
    )


def generated_source():
    source = KERNEL / "drivers/iommu/qcom-io-pgtable-arm.c"
    wrapper = KERNEL / "drivers/iommu/qcom-iommu-util.c"
    headers = [KERNEL / "include/linux" / name for name in
               ("io-pgtable.h", "qcom-io-pgtable.h", "io-pgtable-arm.h")]
    original_header = REVIEW / "original-5.10/qcom-io-pgtable.h"
    files = [source, wrapper, BASELINE, ORIGINAL, original_header, *headers]
    manifest = json.loads((REVIEW / "source-before.sha256.json").read_text())
    for relative in ("qcom-io-pgtable-arm.before.c", "original-5.10/qcom-io-pgtable-arm.c",
                     "original-5.10/qcom-io-pgtable.h"):
        assert hashlib.sha256((REVIEW / relative).read_bytes()).hexdigest() == manifest[relative]["sha256"]
    assert hashlib.sha256(BASELINE.read_bytes()).hexdigest() == BASELINE_SHA256
    text, before = source.read_text(), BASELINE.read_text()
    before_s1, after_s1 = production_function(before, S1_SIGNATURE), production_function(text, S1_SIGNATURE)
    assert before_s1 != after_s1
    # Only the allowed S1 allocator may differ; all other producer bytes remain intact.
    assert before.replace(before_s1.rstrip("\n"), "S1_BODY", 1) == text.replace(after_s1.rstrip("\n"), "S1_BODY", 1)
    for signature in FUNCTIONS[:-1]:
        assert production_function(before, signature) == production_function(text, signature)
    for signature in ("struct io_pgtable_ops *qcom_alloc_io_pgtable_ops(", "void qcom_free_io_pgtable_ops("):
        assert production_function(wrapper.read_text(), signature) == production_function(
            (REVIEW / "qcom-iommu-util.control.c").read_text(), signature
        )

    prefix = text[text.index("#define ARM_LPAE_MAX_ADDR_BITS"):text.index("static arm_lpae_iopte iopte_val(")]
    result = PRIMITIVES + "".join(without_includes(path.read_text()) for path in headers)
    result += without_includes(prefix) + HOST_BOUNDARIES
    result += declaration(text, "struct map_state {") + "\n#define MAP_STATE_LVL 3\n"
    # Kernel APIs intentionally have unused arguments. Limit that diagnostic
    # exception to unchanged production bodies, not the fixture's own code.
    result += '#pragma GCC diagnostic push\n#pragma GCC diagnostic ignored "-Wunused-parameter"\n'
    for signature in FUNCTIONS:
        body = production_function(text, signature)
        if signature.startswith("static size_t arm_lpae_split_blk_unmap("):
            # Pre-existing log-only IOVA expression; retain the actual body and
            # do not turn an unrelated parenthesis warning into a cache-policy edit.
            result += '#pragma GCC diagnostic push\n#pragma GCC diagnostic ignored "-Wparentheses"\n'
            result += body + "#pragma GCC diagnostic pop\n"
        else:
            result += body
    result += '#pragma GCC diagnostic push\n#pragma GCC diagnostic ignored "-Wshift-overflow"\n'
    result += before_s1.replace("arm_64_lpae_alloc_pgtable_s1(", "preedit_arm_64_lpae_alloc_pgtable_s1(", 1)
    result += "#pragma GCC diagnostic pop\n"
    result += "#pragma GCC diagnostic pop\n"
    result += original_policy_control(ORIGINAL.read_text(), original_header.read_text())
    result += declaration(text, "struct io_pgtable_init_fns qcom_io_pgtable_arm_64_lpae_s1_init_fns =")
    result += production_function(wrapper.read_text(), "struct io_pgtable_ops *qcom_alloc_io_pgtable_ops(")
    result += production_function(wrapper.read_text(), "void qcom_free_io_pgtable_ops(")
    return result + CASES, files


class CachePolicyNativeBase(NativeTest):
    def check(self, case):
        NativeTest.check(self, case)
        record = PROVENANCE[self.__class__.__name__]
        record["unittest_passed_cases"].append(self._testMethodName)
        if case.startswith("preedit-"):
            record["expected_negative_controls"].append({
                "case": case, "outcome": "saved baseline returned NULL with one WARN and balanced cleanup",
                "new_production_success": False, "hardware_executed": False,
            })
        else:
            record["passed_cases"].append(case)

    @classmethod
    def setUpClass(cls):
        generated, files = generated_source()
        artifact_root = os.environ.get("IOMMU_CACHE_POLICY_ARTIFACT_DIR")
        cls.artifacts = Path(artifact_root) / f"host-page-{cls.page_shift}" if artifact_root else None
        if cls.artifacts:
            cls.artifacts.mkdir(parents=True, exist_ok=False)
            (cls.artifacts / "production.c").write_text(generated)
        flags = ("-Werror", "-fno-pie", "-no-pie", "-fno-sanitize-recover=all", f"-DHOST_PAGE_SHIFT={cls.page_shift}")
        record = {
            "source_sha256": {str(path): hashlib.sha256(path.read_bytes()).hexdigest() for path in files},
            "test_file_sha256": hashlib.sha256(Path(__file__).read_bytes()).hexdigest(),
            "fixture_c_sha256": hashlib.sha256(generated.encode()).hexdigest(),
            "test_case_count": unittest.defaultTestLoader.loadTestsFromTestCase(cls).countTestCases(),
            "unittest_passed_cases": [],
            "passed_cases": [],
            "expected_negative_controls": [],
            "host_page_shift": cls.page_shift,
            "compiler_extra_flags": list(flags),
            "sanitizers": ["address", "undefined"],
            "production_bodies_are_unmodified": True,
            "preedit_control_is_full_s1_allocator": True,
            "original_510_control_is_tcr_and_mair_expressions_only": True,
            "known_production_diagnostic_exceptions": [
                "unused API parameters (production-body pragma only)",
                "pre-existing block-split log IOVA parenthesis warning (that body only)",
                "pre-edit signed-shift compiler warning (negative control only; UBSan remains fatal)",
            ],
            "hardware_executed": False,
            "scm_assignment_executed": False,
            "limitations": [
                "OS allocation, VMID pool, DMA maintenance and TLB/log callbacks are host boundaries",
                "4/16/64 KiB native-page variants model separate compile-time kernel geometries",
                "the 4 KiB deployed kernel is not claimed to allocate larger child tables",
                "block split, map_sg, stage-2, concurrency, hardware TLB and codec/firmware are not exercised",
            ],
        }
        PROVENANCE[cls.__name__] = record
        if cls.artifacts:
            (cls.artifacts / "provenance-before-compile.json").write_text(json.dumps(record, indent=2) + "\n")
        cls.compile(generated, f"v65-cache-policy-{cls.page_shift}-", extra_flags=flags)
        if cls.artifacts:
            data = cls.binary.read_bytes()
            (cls.artifacts / "production.host-elf").write_bytes(data)
            record["host_binary_sha256"] = hashlib.sha256(data).hexdigest()

    @classmethod
    def tearDownClass(cls):
        record = PROVENANCE[cls.__name__]
        record["unittest_passed_case_count"] = len(record["unittest_passed_cases"])
        record["passed_case_count"] = len(record["passed_cases"])
        record["unittest_passed_cases_unique"] = len(set(record["unittest_passed_cases"])) == len(record["unittest_passed_cases"])
        record["passed_cases_unique"] = len(set(record["passed_cases"])) == len(record["passed_cases"])
        record["baseline_negative_controls_are_not_new_production_passes"] = True
        if cls.artifacts:
            (cls.artifacts / "provenance-after-tests.json").write_text(json.dumps(record, indent=2) + "\n")


class CachePolicy4KTests(CachePolicyNativeBase, unittest.TestCase):
    page_shift = 12

    def test_preedit_mair_signed_shift_is_a_real_ubsan_fault(self):
        env = dict(os.environ, UBSAN_OPTIONS="halt_on_error=1:print_stacktrace=1")
        result = subprocess.run([str(self.binary), "preedit-mair-signed-shift"],
                                capture_output=True, text=True, timeout=10, env=env)
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("left shift of 244 by 24 places cannot be represented in type 'int'", result.stderr)
        self.assertNotIn("AddressSanitizer", result.stderr)
        PROVENANCE[self.__class__.__name__]["expected_preedit_ubsan_fault"] = {
            "returncode": result.returncode, "stderr": result.stderr,
        }
        PROVENANCE[self.__class__.__name__]["unittest_passed_cases"].append(self._testMethodName)
        PROVENANCE[self.__class__.__name__]["expected_negative_controls"].append({
            "case": "preedit-mair-signed-shift", "outcome": "UBSan rejected the saved baseline signed shift",
            "new_production_success": False, "hardware_executed": False,
        })
        if self.artifacts:
            (self.artifacts / "preedit-mair-expected-ubsan.stderr").write_text(result.stderr)


class CachePolicy16KTests(CachePolicyNativeBase, unittest.TestCase):
    page_shift = 14


class CachePolicy64KTests(CachePolicyNativeBase, unittest.TestCase):
    page_shift = 16


def add_cases(test_class, cases):
    assert len(set(cases)) == len(cases)
    for case in cases:
        setattr(test_class, "test_" + case.replace("-", "_"), lambda self, name=case: self.check(name))


add_cases(CachePolicy4KTests, COMMON_CASES + NATIVE_CASES)
add_cases(CachePolicy16KTests, NATIVE_CASES)
add_cases(CachePolicy64KTests, NATIVE_CASES + ("native-52-bit-physical",))


if __name__ == "__main__":
    unittest.main()
