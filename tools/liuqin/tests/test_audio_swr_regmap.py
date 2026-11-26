#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-only
"""Run production SWR regmap callbacks without private regmap layout or hardware."""
import unittest

from qseecom_test_support import NativeTest, production_function
from test_audio_api_semantics import AUDIO

SHIM = r"""
#include <assert.h>
#include <errno.h>
#include <stdbool.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
typedef uint16_t u16;typedef uint8_t u8;
#define U16_MAX UINT16_MAX
#define GFP_KERNEL 0
#define dev_err(...) ((void)0)
#define SWR_REG_BYTES 2
#define SWR_VAL_BYTES 1
#define SWR_PAIR_BYTES 3
enum regmap_endian {REGMAP_ENDIAN_DEFAULT,REGMAP_ENDIAN_BIG,REGMAP_ENDIAN_LITTLE,REGMAP_ENDIAN_NATIVE};
struct regmap_config {int reg_bits,val_bits,pad_bits,reg_stride;enum regmap_endian reg_format_endian,val_format_endian;};
struct device {int unused;};struct swr_device {struct device dev;unsigned dev_num;};
#define to_swr_device(d) ((struct swr_device*)(d))
static u16 unaligned_get(const u16 *p){u16 n;memcpy(&n,p,2);return n;}
#define get_unaligned(p) unaligned_get(p)
static int calls,fail_call=-1,allocs,alloc_calls,fail_alloc=-1;
static u16 regs[4];static u8 vals[4];
static void *kcalloc(size_t n,size_t s,int g){(void)g;if(alloc_calls++==fail_alloc)return NULL;allocs++;return calloc(n,s);}
static void kfree(void *p){if(p){allocs--;free(p);}}
static int swr_write(struct swr_device *s,unsigned devnum,u16 reg,const void *value)
{assert(s&&devnum==3&&calls<4);regs[calls]=reg;vals[calls]=*(u8*)value;return calls++==fail_call?-EIO:0;}
static int swr_bulk_write(struct swr_device *s,unsigned devnum,void *r,const void *v,size_t n)
{assert(s&&devnum==3&&n==2);memcpy(regs,r,4);memcpy(vals,v,2);calls++;return fail_call==0?-EIO:0;}
static int swr_read(struct swr_device *s,unsigned devnum,u16 reg,void *v,size_t n)
{assert(s&&devnum==3);regs[0]=reg;memset(v,0x5a,n);calls++;return fail_call==0?-EIO:0;}
"""

CASES = r"""
int main(int argc,char **argv)
{
    assert(argc==2);struct swr_device dev={.dev_num=3};
    unsigned char unaligned[]={0,0x34,0x12,0xa7,0x35,0x12,0xa8};
    if(!strcmp(argv[1],"native-single-and-bulk")) {
        assert(!regmap_swr_write(&dev.dev,unaligned+1,3));
        assert(calls==1&&regs[0]==0x1234&&vals[0]==0xa7);
        calls=0;assert(!regmap_swr_write(&dev.dev,unaligned+1,6));
        assert(calls==1&&regs[0]==0x1234&&regs[1]==0x1235&&vals[0]==0xa7&&vals[1]==0xa8&&!allocs);
    } else if(!strcmp(argv[1],"incomplete-and-overflow")) {
        assert(regmap_swr_write(&dev.dev,unaligned+1,1)==-EINVAL);
        assert(regmap_swr_write(&dev.dev,unaligned+1,4)==-EINVAL);
        u16 r=UINT16_MAX;u8 v[2]={1,2};
        assert(regmap_swr_gather_write(&dev.dev,&r,2,v,2)==-EOVERFLOW);
        assert(regmap_swr_read(&dev.dev,&r,2,v,2)==-EOVERFLOW);
        assert(!calls&&!allocs);
    } else if(!strcmp(argv[1],"all-errors-propagate")) {
        fail_call=0;assert(regmap_swr_write(&dev.dev,unaligned+1,3)==-EIO&&calls==1);
        calls=0;assert(regmap_swr_write(&dev.dev,unaligned+1,6)==-EIO&&!allocs);
        calls=0;u8 v;assert(regmap_swr_read(&dev.dev,unaligned+1,2,&v,1)==-EIO);
        calls=0;fail_alloc=alloc_calls;assert(regmap_swr_write(&dev.dev,unaligned+1,6)==-ENOMEM&&!allocs);
        fail_alloc=alloc_calls+1;assert(regmap_swr_write(&dev.dev,unaligned+1,6)==-ENOMEM&&!allocs);
    } else if(!strcmp(argv[1],"unsupported-format-not-guessed")) {
        struct regmap_config c={.reg_bits=16,.val_bits=8};assert(regmap_swr_config_supported(&c));
        c.reg_stride=4;assert(!regmap_swr_config_supported(&c));c.reg_stride=0;c.val_bits=32;assert(!regmap_swr_config_supported(&c));
        c.val_bits=8;c.reg_format_endian=REGMAP_ENDIAN_BIG;assert(!regmap_swr_config_supported(&c));
        c.reg_format_endian=REGMAP_ENDIAN_NATIVE;c.pad_bits=8;assert(!regmap_swr_config_supported(&c));
    } else assert(!"unknown");
    puts("ok");return 0;
}
"""


class AudioSWRRegmapTests(NativeTest, unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        text = (AUDIO / "soc/regmap-swr.c").read_text()
        cls.compile(SHIM + "".join(production_function(text, s) for s in (
            "static bool regmap_swr_config_supported(", "static int regmap_swr_gather_write(",
            "static int regmap_swr_raw_multi_reg_write(", "static int regmap_swr_write(",
            "static int regmap_swr_read(")) + CASES, "liuqin-audio-swr-regmap-")

    def test_native_single_bulk_bytes_and_unaligned_addresses(self): self.check("native-single-and-bulk")
    def test_incomplete_and_wrapping_writes_fail_before_hardware(self): self.check("incomplete-and-overflow")
    def test_real_io_and_allocation_errno_cleanup(self): self.check("all-errors-propagate")
    def test_only_proven_regmap_format_supported(self): self.check("unsupported-format-not-guessed")

    def test_private_5_10_regmap_struct_not_used(self):
        text = (AUDIO / "soc/regmap-swr.c").read_text()
        self.assertNotIn("soc/internal.h", text)
        self.assertNotIn("map->format", text)


if __name__ == "__main__":
    unittest.main()
