#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-only
"""Host-only production GPR callback ABI and explicit private codec headers."""
import os
from pathlib import Path
import shlex
import subprocess
import tempfile
import unittest

from test_geni_binding import function_source

KERNEL = Path(__file__).resolve().parents[3]
AUDIO = KERNEL.parent / "android_kernel_xiaomi_sm8450-modules-6.6/qcom/opensource/audio-kernel"

SHIM = r"""
#include <assert.h>
#include <errno.h>
#include <stddef.h>
#include <stdio.h>
#include <string.h>
#include <stdbool.h>
struct device_driver { int unused; };
struct device { struct device_driver *driver; struct device *parent; void *drvdata; };
struct kobj_uevent_env { int unused; };
struct gpr_device { struct device dev; unsigned svc_id; char name[32]; bool callback_ready; };
struct gpr_driver { struct device_driver driver; int (*remove)(struct gpr_device*); };
struct gpr { int svcs_lock,svcs_idr; };
#define container_of(p,t,m) ((t*)((char*)(p)-offsetof(t,m)))
#define container_of_const(p,t,m) ((const t*)((const char*)(p)-offsetof(t,m)))
#define to_gpr_device(p) container_of(p,struct gpr_device,dev)
#define to_gpr_driver(p) container_of(p,struct gpr_driver,driver)
static int removed,lock_count,lock_depth,unlocked,ids_removed,uevent_error,vars;
static unsigned last_svc;
static struct gpr_device *registered_child;
static int gpr_callback_srcu;
static void synchronize_srcu(int *s){(void)s;assert(ids_removed==1&&!lock_depth);}
static const struct device *event_dev;
static char modalias[64];
static void *dev_get_drvdata(struct device*d){return d->drvdata;}
static void spin_lock(int*p){(void)p;assert(!lock_depth);lock_depth++;lock_count++;}
static void spin_unlock(int*p){(void)p;assert(lock_depth==1);lock_depth--;unlocked++;}
static void idr_remove(int*p,unsigned id){(void)p;assert(lock_depth==1);ids_removed++;last_svc=id;registered_child=NULL;}
static struct gpr_device *idr_find(int*p,unsigned id){(void)p;(void)id;return registered_child;}
static int remove_callback(struct gpr_device*d){assert(!lock_depth&&ids_removed==1);removed++;return -EIO;}
static int of_device_uevent_modalias(const struct device*d,struct kobj_uevent_env*e){(void)e;event_dev=d;return uevent_error;}
static int add_uevent_var(struct kobj_uevent_env*e,const char*format,const char*name){(void)e;vars++;snprintf(modalias,sizeof(modalias),format,name);return 0;}
"""

CASES = r"""
int main(void)
{
    struct gpr g={0};struct device parent={.drvdata=&g};
    struct gpr_driver driver={.remove=remove_callback};
    struct gpr_device child={.dev={.driver=&driver.driver,.parent=&parent},.svc_id=3,.name="spf_core"};
    registered_child=&child;
    void (*bus_remove)(struct device*)=gpr_device_remove;
    int (*bus_uevent)(const struct device*,struct kobj_uevent_env*)=gpr_uevent;
    bus_remove(&child.dev);
    assert(removed==1&&ids_removed==1&&last_svc==3&&lock_count==1&&unlocked==1&&!lock_depth);
    child.dev.driver=NULL;bus_remove(&child.dev);assert(removed==1&&ids_removed==1);
    struct kobj_uevent_env env={0};uevent_error=-ENODEV;
    assert(!bus_uevent(&child.dev,&env)&&event_dev==&child.dev&&vars==1&&!strcmp(modalias,"MODALIAS=gpr:spf_core"));
    uevent_error=-ENOMEM;assert(bus_uevent(&child.dev,&env)==-ENOMEM&&vars==1);
    uevent_error=0;assert(!bus_uevent(&child.dev,&env)&&vars==1);
    return 0;
}
"""


class AudioCoreCompatTests(unittest.TestCase):
    def test_real_GPR_remove_and_const_uevent_preserve_callback_order(self):
        text = (AUDIO / "ipc/gpr-lite.c").read_text()
        body = function_source(text, "static void gpr_device_remove(")
        body += function_source(text, "static int gpr_uevent(")
        with tempfile.TemporaryDirectory(prefix="liuqin-gpr-compat-c-", dir="/tmp/opencode") as directory:
            source = Path(directory) / "gpr.c"
            binary = Path(directory) / "gpr-test"
            source.write_text(SHIM + body + CASES)
            result = subprocess.run(shlex.split(os.environ.get("HOSTCC", "cc")) + [
                "-std=gnu11", "-O1", "-g", "-Werror=incompatible-pointer-types", "-fsanitize=address,undefined",
                str(source), "-o", str(binary)], capture_output=True, text=True, timeout=30)
            self.assertEqual(result.returncode, 0, result.stderr)
            result = subprocess.run([str(binary)], capture_output=True, text=True, timeout=10)
            self.assertEqual(result.returncode, 0, result.stderr)

    def test_CS35L41_private_platform_data_is_unambiguous(self):
        for name in ("cs35l41.c", "cs35l41-i2c.c", "cs35l41-spi.c"):
            text = (AUDIO / "asoc/codecs/cs35l41" / name).read_text()
            self.assertIn("#include <uapi/audio/sound/cs35l41.h>", text)
            self.assertNotIn("#include <sound/cs35l41.h>", text)
        vendor = AUDIO / "include/uapi/audio/sound/cs35l41.h"
        self.assertIn("struct cs35l41_private", vendor.read_text())
        self.assertNotEqual(vendor.read_bytes(), (KERNEL / "include/sound/cs35l41.h").read_bytes())

    def test_explicit_GPIO_pinctrl_CPU_declarations(self):
        lpi = (AUDIO / "soc/pinctrl-lpi.c").read_text()
        self.assertIn("#include <linux/gpio/driver.h>", lpi)
        self.assertIn("#include <linux/pinctrl/pinctrl.h>", lpi)
        self.assertIn("#include <linux/pinctrl/consumer.h>", (AUDIO / "asoc/codecs/msm-cdc-pinctrl.c").read_text())
        self.assertIn("#include <linux/cpu.h>", (AUDIO / "asoc/msm_common.c").read_text())

    def test_runtime_codec_count_uses_real_6_6_link(self):
        text = (AUDIO / "asoc/msm_common.c").read_text()
        self.assertIn("rtd->dai_link->num_codecs <= MAX_CODEC_DAI", text)
        self.assertIn("for_each_rtd_codec_dais(rtd, index, codec_dai)", text)
        self.assertNotIn("rtd->num_codecs", text)
        core = (KERNEL / "include/sound/soc.h").read_text()
        self.assertIn("((i) < rtd->dai_link->num_codecs)", core)


if __name__ == "__main__":
    unittest.main()
