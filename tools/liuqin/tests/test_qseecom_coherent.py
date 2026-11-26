#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-only
"""Production coherent allocation must prove physical identity; no real DMA."""
import unittest

from qseecom_test_support import DRIVER, NativeTest, production_function

SHIM = r"""
#include <assert.h>
#include <errno.h>
#include <stdbool.h>
#include <stdint.h>
#include <stdio.h>
#include <string.h>
typedef uint8_t u8;typedef uint32_t u32;typedef uint64_t u64;typedef uint64_t phys_addr_t;typedef uint64_t dma_addr_t;
#define U32_MAX UINT32_MAX
#define U64_MAX UINT64_MAX
#define PAGE_SIZE 4096
#define GFP_KERNEL 0
#define QSEE_VERSION_40 0x1000000
#define ALIGN(value,align) (((value)+(align)-1)&~((typeof(value))(align)-1))
#define WARN_ON(condition) (condition)
struct scatterlist{phys_addr_t physical;size_t length;};struct sg_table{struct scatterlist *sgl;unsigned int orig_nents;};
#define sg_phys(sg) ((sg)->physical)
static struct{void *dev;u32 qsee_version;}qseecom={(void *)1,QSEE_VERSION_40};
static unsigned char ram[8192];static struct scatterlist entry={0x80000000,8192};
static int allocs,frees,table_gets,table_frees,table_error;static bool alloc_fail,wrong_identity,multiple_sg;
static size_t allocated,freed;static dma_addr_t dma=0x80000000;
static void *dma_alloc_coherent(void *dev,size_t size,dma_addr_t *pa,int flags){assert(dev==qseecom.dev&&flags==0);allocs++;allocated=size;if(alloc_fail)return NULL;*pa=dma;return ram;}
static void dma_free_coherent(void *dev,size_t size,void *buf,dma_addr_t pa){assert(dev==qseecom.dev&&buf==ram&&pa==dma);frees++;freed=size;}
static int dma_get_sgtable_attrs(void *dev,struct sg_table *sgt,void *buf,dma_addr_t pa,size_t size,unsigned long attrs){assert(dev==qseecom.dev&&buf==ram&&pa==dma&&size==allocated&&!attrs);table_gets++;if(table_error)return table_error;entry.physical=wrong_identity?dma+4096:dma;sgt->sgl=&entry;sgt->orig_nents=multiple_sg?2:1;return 0;}
static void sg_free_table(struct sg_table *sgt){assert(sgt->sgl==&entry);table_frees++;}
"""

CASES = r"""
int main(int argc,char **argv){assert(argc==2);u8 *va=(void *)1;phys_addr_t pa=1;size_t aligned;
    if(!strcmp(argv[1],"aligned-size")){
        assert(!qseecom_coherent_size(4096,&aligned)&&aligned==4096);
        assert(!qseecom_coherent_size(4097,&aligned)&&aligned==8192);
        assert(qseecom_coherent_size(0,&aligned)==-EOVERFLOW);
        assert(qseecom_coherent_size(UINT32_MAX,&aligned)==-EOVERFLOW);
    }else if(!strcmp(argv[1],"allocation-and-free")){
        assert(!__qseecom_alloc_coherent_buf(4096,&va,&pa)&&va==ram&&pa==dma&&allocated==4096&&table_frees==1);
        __qseecom_free_coherent_buf(4096,va,pa);assert(frees==1&&freed==4096);
    }else if(!strcmp(argv[1],"allocation-failure")){
        alloc_fail=true;assert(__qseecom_alloc_coherent_buf(4096,&va,&pa)==-ENOMEM&&!va&&!pa&&!table_gets&&!frees);
    }else if(!strcmp(argv[1],"sgtable-failure")){
        table_error=-EOPNOTSUPP;assert(__qseecom_alloc_coherent_buf(4096,&va,&pa)==-EOPNOTSUPP&&!va&&!pa&&frees==1&&!table_frees);
    }else if(!strcmp(argv[1],"identity-and-contiguous")){
        wrong_identity=true;assert(__qseecom_alloc_coherent_buf(4096,&va,&pa)==-EINVAL&&!va&&!pa&&frees==1&&table_frees==1);
        wrong_identity=false;multiple_sg=true;assert(__qseecom_alloc_coherent_buf(4096,&va,&pa)==-EINVAL&&frees==2&&table_frees==2);
    }else if(!strcmp(argv[1],"legacy-range")){
        qseecom.qsee_version=QSEE_VERSION_40-1;dma=UINT32_MAX-2047;
        assert(__qseecom_alloc_coherent_buf(4096,&va,&pa)==-EOVERFLOW&&!va&&!pa&&frees==1);
    }else if(!strcmp(argv[1],"bad-arguments")){
        assert(__qseecom_alloc_coherent_buf(4096,NULL,&pa)==-EINVAL&&!allocs);
        assert(__qseecom_alloc_coherent_buf(4096,&va,NULL)==-EINVAL&&!allocs);
        assert(__qseecom_alloc_coherent_buf(UINT32_MAX,&va,&pa)==-EOVERFLOW&&!allocs&&!va&&!pa);
        __qseecom_free_coherent_buf(4096,NULL,0);assert(!frees);
    }else assert(!"unknown case");puts("ok");return 0;}
"""


class QseecomCoherentTests(NativeTest, unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        source = (DRIVER / "qseecom.c").read_text()
        body = "\n".join(production_function(source, signature) for signature in (
            "static int qseecom_coherent_size(", "static int __qseecom_alloc_coherent_buf(",
            "static void __qseecom_free_coherent_buf("))
        cls.compile(SHIM + body + CASES, "liuqin-qsee-coherent-")

    def test_page_roundup_without_zero_or_overflow_allocation(self): self.check("aligned-size")
    def test_allocation_and_free_use_identical_size_and_handle(self): self.check("allocation-and-free")
    def test_allocation_failure_has_no_sg_or_cleanup_side_effect(self): self.check("allocation-failure")
    def test_unverifiable_dma_handle_is_rejected_with_original_error(self): self.check("sgtable-failure")
    def test_iova_or_scattered_coherent_buffer_is_not_physical_scm_memory(self): self.check("identity-and-contiguous")
    def test_legacy_physical_range_cannot_be_truncated(self): self.check("legacy-range")
    def test_bad_arguments_and_overflow_never_start_dma(self): self.check("bad-arguments")


if __name__ == "__main__":
    unittest.main()
