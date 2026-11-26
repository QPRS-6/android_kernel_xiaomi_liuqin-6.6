#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-only
"""Run the production QSEECom DMA-BUF importer against fault-injecting mocks.

SG addresses below are synthetic integers. No DMA, MMIO, device, secure call
or real key is accessed. Reservation-lock wrappers are checked at each mock.
"""
import unittest

from test_geni_binding import function_source
from qseecom_test_support import DRIVER, NativeTest

SHIM = r"""
#include <assert.h>
#include <errno.h>
#include <stdbool.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
typedef uint64_t phys_addr_t;
#define U32_MAX UINT32_MAX
#define U64_MAX UINT64_MAX
#define QSEE_VERSION_40 0x1000000
#define QSEECOM_MAX_SG_ENTRY 4096
#define pr_err(...) ((void)0)
#define ERR_PTR(e) ((void *)(intptr_t)(e))
#define PTR_ERR(p) ((long)(intptr_t)(p))
#define IS_ERR(p) ((uintptr_t)(p) >= (uintptr_t)-4095)
#define IS_ERR_OR_NULL(p) (!(p) || IS_ERR(p))
#define MAKE_NULL(a,b,c) do { (a)=NULL; (b)=NULL; (c)=NULL; } while (0)
enum dma_data_direction { DMA_BIDIRECTIONAL, DMA_TO_DEVICE, DMA_FROM_DEVICE };
enum qseecom_cache_ops { QSEECOM_CACHE_CLEAN, QSEECOM_CACHE_INVALIDATE };
struct scatterlist { uint64_t physical, dma; unsigned int length, dma_length; struct scatterlist *next; };
struct sg_table { struct scatterlist *sgl; unsigned int nents, orig_nents; };
struct dma_buf { size_t size; int refs; };
struct dma_buf_attachment { int live; };
struct iosys_map { union { void *vaddr; void *vaddr_iomem; }; bool is_iomem; };
#define IOSYS_MAP_INIT_VADDR(value) { .vaddr=(value) }
#define iosys_map_is_null(map) (!(map)->vaddr)
#define sg_phys(sg) ((sg)->physical)
#define sg_dma_address(sg) ((sg)->dma)
#define sg_dma_len(sg) ((sg)->dma_length)
#define for_each_sg(first,sg,n,i) for ((sg)=(first),(i)=0;(i)<(n);(i)++,(sg)=(sg)->next)
static struct { void *dev; unsigned int qsee_version; } qseecom = {(void *)0x40,QSEE_VERSION_40};
static struct dma_buf buffer;
static struct dma_buf_attachment attachment;
static struct scatterlist entries[2];
static struct sg_table table;
static unsigned char ram[8192];
static int get_error, attach_error, map_error, bridge_error, begin_error, end_error, vmap_error;
static bool get_null, attach_null, map_null, iomem, null_vmap, resv_locked;
static int get_calls, attach_calls, map_calls, bridge_calls, begin_calls, end_calls, vmap_calls;
static int unmap_calls, detach_calls, put_calls, vunmap_calls, mapped, vmapped, cpu_depth;
static enum dma_data_direction last_begin_direction, last_end_direction;
static char cleanup[32]; static size_t cleanup_size;
static void cleanup_event(char event) { assert(cleanup_size<sizeof(cleanup)-1); cleanup[cleanup_size++]=event; }
static struct dma_buf *dma_buf_get(int fd)
{
    assert(!resv_locked && fd==7); get_calls++;
    if (get_null) return NULL;
    if (get_error) return ERR_PTR(get_error);
    buffer.refs++; return &buffer;
}
static struct dma_buf_attachment *dma_buf_attach(struct dma_buf *buf, void *dev)
{
    assert(!resv_locked && buf==&buffer && dev==qseecom.dev); attach_calls++;
    if (attach_null) return NULL;
    if (attach_error) return ERR_PTR(attach_error);
    assert(!attachment.live); attachment.live=1; return &attachment;
}
static struct sg_table *dma_buf_map_attachment_unlocked(struct dma_buf_attachment *a, enum dma_data_direction direction)
{
    assert(!resv_locked && a==&attachment && a->live && direction==DMA_BIDIRECTIONAL); map_calls++;
    if (map_null) return NULL;
    if (map_error) return ERR_PTR(map_error);
    assert(!mapped); mapped=1; return &table;
}
static void dma_buf_unmap_attachment_unlocked(struct dma_buf_attachment *a, struct sg_table *sgt, enum dma_data_direction direction)
{
    assert(!resv_locked && a==&attachment && sgt==&table && mapped && !vmapped && direction==DMA_BIDIRECTIONAL);
    unmap_calls++; mapped=0; cleanup_event('u');
}
static void dma_buf_detach(struct dma_buf *buf, struct dma_buf_attachment *a)
{
    assert(!resv_locked && buf==&buffer && a==&attachment && a->live && !mapped);
    detach_calls++; a->live=0; cleanup_event('d');
}
static void dma_buf_put(struct dma_buf *buf)
{
    assert(!resv_locked && buf==&buffer && !attachment.live && buffer.refs==2);
    put_calls++; buffer.refs--; cleanup_event('p');
}
static int qseecom_create_bridge_for_secbuf(int fd, struct dma_buf *buf, struct sg_table *sgt)
{
    assert(fd==7 && buf==&buffer && sgt==&table && mapped); bridge_calls++; return bridge_error;
}
static int dma_buf_begin_cpu_access(struct dma_buf *buf, enum dma_data_direction direction)
{
    assert(!resv_locked && buf==&buffer); begin_calls++; last_begin_direction=direction;
    if (begin_error) return begin_error;
    cpu_depth++; return 0;
}
static int dma_buf_end_cpu_access(struct dma_buf *buf, enum dma_data_direction direction)
{
    assert(!resv_locked && buf==&buffer && cpu_depth>0 && direction==last_begin_direction);
    end_calls++; last_end_direction=direction; cpu_depth--; cleanup_event('e'); return end_error;
}
static int dma_buf_vmap_unlocked(struct dma_buf *buf, struct iosys_map *map)
{
    assert(!resv_locked && buf==&buffer && mapped && cpu_depth>0 && !vmapped); vmap_calls++;
    if (vmap_error) return vmap_error;
    vmapped=1; map->vaddr=null_vmap?NULL:ram; map->is_iomem=iomem; return 0;
}
static void dma_buf_vunmap_unlocked(struct dma_buf *buf, struct iosys_map *map)
{
    assert(!resv_locked && buf==&buffer && vmapped && map->is_iomem==iomem);
    assert(map->vaddr==(null_vmap?NULL:ram)); vunmap_calls++; vmapped=0; cleanup_event('v');
}
static void reset_case(void)
{
    buffer=(struct dma_buf){4096,1}; attachment=(struct dma_buf_attachment){0};
    entries[0]=(struct scatterlist){0x80000000,0x80000000,4096,4096,&entries[1]};
    entries[1]=(struct scatterlist){0x90000000,0x90000000,4096,4096,NULL};
    table=(struct sg_table){entries,1,1}; qseecom.qsee_version=QSEE_VERSION_40;
    get_error=attach_error=map_error=bridge_error=begin_error=end_error=vmap_error=0;
    get_null=attach_null=map_null=iomem=null_vmap=false;
    get_calls=attach_calls=map_calls=bridge_calls=begin_calls=end_calls=vmap_calls=0;
    unmap_calls=detach_calls=put_calls=vunmap_calls=mapped=vmapped=cpu_depth=0;
    cleanup_size=0; memset(cleanup,0,sizeof(cleanup));
}
"""

CASES = r"""
static void check_import_failure(int expected, const char *unwind)
{
    struct sg_table *sgt=(void *)0x11; struct dma_buf_attachment *a=(void *)0x22; struct dma_buf *buf=(void *)0x33;
    assert(qseecom_dmabuf_map(7,&sgt,&a,&buf)==expected);
    assert(!sgt && !a && !buf && buffer.refs==1 && !mapped && !attachment.live);
    assert(!strcmp(cleanup,unwind));
}
static void check_vmap_failure(int expected, const char *unwind)
{
    struct sg_table *sgt=(void *)0x11; struct dma_buf_attachment *a=(void *)0x22; struct dma_buf *buf=(void *)0x33;
    phys_addr_t pa=0x44; void *va=(void *)0x55; size_t len=0x66;
    assert(qseecom_vaddr_map(7,&pa,&va,&sgt,&a,&len,&buf)==expected);
    assert(!sgt && !a && !buf && !pa && !va && !len && buffer.refs==1);
    assert(!mapped && !vmapped && !cpu_depth && !attachment.live && !strcmp(cleanup,unwind));
}
int main(int argc, char **argv)
{
    assert(argc==2); reset_case();
    if (!strcmp(argv[1],"get-failures")) {
        const int errors[]={-EBADF,-EACCES,-ENOMEM};
        for(size_t i=0;i<3;i++) { reset_case(); get_error=errors[i]; check_import_failure(errors[i],""); assert(!attach_calls); }
        reset_case(); get_null=true; check_import_failure(-EINVAL,"");
    } else if (!strcmp(argv[1],"attach-failures")) {
        const int errors[]={-ENODEV,-ENOMEM,-EACCES};
        for(size_t i=0;i<3;i++) { reset_case(); attach_error=errors[i]; check_import_failure(errors[i],"p"); assert(!map_calls); }
        reset_case(); attach_null=true; check_import_failure(-EINVAL,"p");
    } else if (!strcmp(argv[1],"map-failures")) {
        const int errors[]={-EIO,-ENOMEM,-EACCES};
        for(size_t i=0;i<3;i++) { reset_case(); map_error=errors[i]; check_import_failure(errors[i],"dp"); assert(!bridge_calls); }
        reset_case(); map_null=true; check_import_failure(-EINVAL,"dp");
    } else if (!strcmp(argv[1],"malformed-sg")) {
        for(int variant=0;variant<6;variant++) {
            reset_case();
            if(variant==0) table.sgl=NULL;
            if(variant==1) table.nents=0;
            if(variant==2) table.orig_nents=0;
            if(variant==3) table.nents=table.orig_nents=4097;
            if(variant==4) table.orig_nents=2;
            if(variant==5) entries[0].length=entries[0].dma_length=0;
            check_import_failure(-EINVAL,"udp"); assert(!bridge_calls);
        }
    } else if (!strcmp(argv[1],"physical-sg-only")) {
        for(int variant=0;variant<4;variant++) {
            reset_case(); table.nents=table.orig_nents=2;
            if(variant==0) entries[0].dma++;
            if(variant==1) entries[1].dma++;
            if(variant==2) entries[1].dma_length--;
            if(variant==3) entries[1].physical=entries[1].dma=UINT64_MAX-100;
            check_import_failure(-EINVAL,"udp"); assert(!bridge_calls);
        }
    } else if (!strcmp(argv[1],"bridge-failures")) {
        bridge_error=-EACCES; check_import_failure(-EACCES,"udp"); assert(bridge_calls==1 && !begin_calls);
    } else if (!strcmp(argv[1],"scatterlist-import")) {
        table.nents=table.orig_nents=2;
        struct sg_table *sgt; struct dma_buf_attachment *a; struct dma_buf *buf;
        assert(!qseecom_dmabuf_map(7,&sgt,&a,&buf) && sgt==&table && a==&attachment && buf==&buffer);
        qseecom_dmabuf_unmap(sgt,a,buf); assert(buffer.refs==1 && !strcmp(cleanup,"udp"));
        reset_case(); table.nents=table.orig_nents=2; check_vmap_failure(-EINVAL,"udp");
    } else if (!strcmp(argv[1],"shared-sizes")) {
        for(int variant=0;variant<3;variant++) {
            reset_case();
            if(variant==0) buffer.size=0;
            if(variant==1) buffer.size=(size_t)UINT32_MAX+1;
            if(variant==2) buffer.size=4097;
            check_vmap_failure(-EINVAL,"udp"); assert(!begin_calls);
        }
    } else if (!strcmp(argv[1],"legacy-physical-range")) {
        qseecom.qsee_version=QSEE_VERSION_40-1; entries[0].physical=entries[0].dma=UINT32_MAX-2047;
        check_vmap_failure(-EOVERFLOW,"udp"); assert(!begin_calls);
        reset_case(); qseecom.qsee_version=QSEE_VERSION_40-1; entries[0].physical=entries[0].dma=(uint64_t)UINT32_MAX-4095;
        struct sg_table *sgt; struct dma_buf_attachment *a; struct dma_buf *buf; phys_addr_t pa; void *va; size_t len;
        assert(!qseecom_vaddr_map(7,&pa,&va,&sgt,&a,&len,&buf));
        qseecom_vaddr_unmap(va,sgt,a,buf); assert(!strcmp(cleanup,"veudp"));
    } else if (!strcmp(argv[1],"begin-failure")) {
        begin_error=-EINTR; check_vmap_failure(-EINTR,"udp"); assert(!end_calls && !vmap_calls);
    } else if (!strcmp(argv[1],"vmap-failure")) {
        vmap_error=-ENOMEM; check_vmap_failure(-ENOMEM,"eudp"); assert(begin_calls==1 && end_calls==1 && !vunmap_calls);
        reset_case(); vmap_error=-ENOMEM; end_error=-EIO;
        check_vmap_failure(-ENOMEM,"eudp");
    } else if (!strcmp(argv[1],"reject-iomem-null")) {
        iomem=true; check_vmap_failure(-EOPNOTSUPP,"veudp");
        reset_case(); null_vmap=true; check_vmap_failure(-EOPNOTSUPP,"veudp");
    } else if (!strcmp(argv[1],"normal-ram-map")) {
        struct sg_table *sgt; struct dma_buf_attachment *a; struct dma_buf *buf; phys_addr_t pa; void *va; size_t len;
        assert(!qseecom_vaddr_map(7,&pa,&va,&sgt,&a,&len,&buf));
        assert(pa==entries[0].physical && va==ram && len==4096 && buf==&buffer && buffer.refs==2 && cpu_depth==1);
        end_error=-EIO; qseecom_vaddr_unmap(va,sgt,a,buf);
        assert(!strcmp(cleanup,"veudp") && buffer.refs==1 && !cpu_depth && !vmapped);
    } else if (!strcmp(argv[1],"cache-contract")) {
        for(int op=QSEECOM_CACHE_CLEAN;op<=QSEECOM_CACHE_INVALIDATE;op++) {
            reset_case(); enum dma_data_direction direction=op==QSEECOM_CACHE_CLEAN?DMA_BIDIRECTIONAL:DMA_FROM_DEVICE;
            assert(!qseecom_dmabuf_cache_operations(&buffer,op));
            assert(begin_calls==1 && end_calls==1 && last_begin_direction==direction && last_end_direction==direction && !cpu_depth);
            reset_case(); begin_error=-EIO;
            assert(qseecom_dmabuf_cache_operations(&buffer,op)==-EIO && !end_calls);
            reset_case(); end_error=-EACCES;
            assert(qseecom_dmabuf_cache_operations(&buffer,op)==-EACCES && end_calls==1 && !cpu_depth);
        }
        reset_case(); assert(qseecom_dmabuf_cache_operations(NULL,QSEECOM_CACHE_CLEAN)==-EINVAL);
        assert(qseecom_dmabuf_cache_operations(&buffer,99)==-EINVAL && !begin_calls && !end_calls);
    } else if (!strcmp(argv[1],"invalid-arguments")) {
        struct sg_table *sgt; struct dma_buf_attachment *a; struct dma_buf *buf; phys_addr_t pa; void *va; size_t len;
        assert(qseecom_dmabuf_map(7,NULL,&a,&buf)==-EINVAL);
        assert(qseecom_dmabuf_map(7,&sgt,NULL,&buf)==-EINVAL);
        assert(qseecom_dmabuf_map(7,&sgt,&a,NULL)==-EINVAL);
        assert(qseecom_vaddr_map(7,NULL,&va,&sgt,&a,&len,&buf)==-EINVAL);
        assert(qseecom_vaddr_map(7,&pa,NULL,&sgt,&a,&len,&buf)==-EINVAL);
        assert(qseecom_vaddr_map(7,&pa,&va,&sgt,&a,NULL,&buf)==-EINVAL);
        qseecom_vaddr_unmap(NULL,&table,&attachment,&buffer);
        assert(!get_calls && !vunmap_calls && !end_calls);
    } else assert(!"unknown case");
    puts("ok"); return 0;
}
"""


class QseecomDmaBufTests(NativeTest, unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        source = (DRIVER / "qseecom.c").read_text()
        signatures = ("static int qseecom_dmabuf_cache_operations(",
                      "static int qseecom_dmabuf_map(",
                      "static void qseecom_dmabuf_unmap(",
                      "static int qseecom_vaddr_map(",
                      "static void qseecom_vaddr_unmap(")
        body = "\n".join(function_source(source, signature) for signature in signatures)
        cls.compile(SHIM + body + CASES, "liuqin-qsee-dmabuf-")

    def test_get_errno_and_null_fail_before_attachment(self): self.check("get-failures")
    def test_attachment_failure_drops_only_acquired_ref(self): self.check("attach-failures")
    def test_mapping_failure_detaches_then_puts(self): self.check("map-failures")
    def test_empty_merged_excessive_and_zero_length_sg_are_rejected(self): self.check("malformed-sg")
    def test_every_sg_entry_must_be_identity_physical_and_nonoverflowing(self): self.check("physical-sg-only")
    def test_bridge_failure_is_not_relabelled_success_or_allocation_failure(self): self.check("bridge-failures")
    def test_modfd_can_import_sg_but_shared_request_must_be_contiguous(self): self.check("scatterlist-import")
    def test_shared_size_is_nonzero_32bit_and_fully_backed(self): self.check("shared-sizes")
    def test_legacy_scm_must_not_truncate_physical_addresses(self): self.check("legacy-physical-range")
    def test_failed_begin_does_not_end_unstarted_cpu_access(self): self.check("begin-failure")
    def test_failed_vmap_unwinds_cpu_then_attachment_without_masking_errno(self): self.check("vmap-failure")
    def test_iomem_and_null_iosys_maps_are_unmapped_and_rejected(self): self.check("reject-iomem-null")
    def test_normal_ram_map_preserves_exact_buffer_and_unwinds_on_end_error(self): self.check("normal-ram-map")
    def test_cache_begin_end_use_same_direction_and_propagate_errors(self): self.check("cache-contract")
    def test_invalid_arguments_do_not_start_dma_or_cleanup(self): self.check("invalid-arguments")


if __name__ == "__main__":
    unittest.main()
