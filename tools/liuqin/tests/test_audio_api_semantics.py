#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-only
"""Execute production audio API adapters; never access a target or fake a HAL."""
import os
from pathlib import Path
import re
import shlex
import subprocess
import tempfile
import unittest

from test_geni_binding import function_source

KERNEL = Path(__file__).resolve().parents[3]
AUDIO = KERNEL.parent / "android_kernel_xiaomi_sm8450-modules-6.6/qcom/opensource/audio-kernel"
BEFORE = KERNEL / "dist/host-audio-core-compat-review-20261122/source-before"


def declaration(text, prefix):
    start = text.index(prefix)
    body = text.index("{", start)
    depth, end = 1, body + 1
    while depth:
        depth += (text[end] == "{") - (text[end] == "}")
        end += 1
    end = text.index(";", end) + 1
    return text[start:end] + "\n"


def macro(text, name):
    lines = text.splitlines(keepends=True)
    start = next(i for i, line in enumerate(lines) if line.startswith("#define " + name + "("))
    end = start
    while lines[end].rstrip().endswith("\\"):
        end += 1
    return "".join(lines[start:end + 1])


def run_c(case, body, cases):
    with tempfile.TemporaryDirectory(prefix="liuqin-audio-" + case + "-", dir="/tmp/opencode") as directory:
        source = Path(directory) / "test.c"
        binary = Path(directory) / "test"
        source.write_text(body + cases)
        result = subprocess.run(shlex.split(os.environ.get("HOSTCC", "cc")) + [
            "-std=gnu11", "-O1", "-g", "-Werror=incompatible-pointer-types",
            "-fsanitize=address,undefined", str(source), "-o", str(binary)],
            capture_output=True, text=True, timeout=30)
        if result.returncode:
            raise AssertionError(result.stderr)
        result = subprocess.run([str(binary)], capture_output=True, text=True, timeout=10)
        if result.returncode:
            raise AssertionError(result.stdout + result.stderr)


class AudioAPISemanticsTests(unittest.TestCase):
    def test_LPI_owned_descriptor_and_public_core_accessors(self):
        text = (AUDIO / "soc/pinctrl-lpi.c").read_text()
        self.assertNotIn('#include "core.h"', text)
        self.assertNotIn('#include "pinctrl-utils.h"', text)
        self.assertNotRegex(text, r"(?:pctldev|state->ctrl)->(?:desc|dev)")
        self.assertIn("state->desc = pctrldesc;", text)
        self.assertIn(".dt_free_map\t\t= pinconf_generic_dt_free_map", text)
        core = (KERNEL / "drivers/pinctrl/pinconf-generic.c").read_text()
        actual_free = function_source(core, "void pinconf_generic_dt_free_map(")
        self.assertIn("pinctrl_utils_free_map(pctldev, map, num_maps);", actual_free)
        body = r"""
#include <assert.h>
#include <string.h>
struct pinctrl_pin_desc { unsigned number; const char *name; void *drv_data; };
struct pinctrl_desc { const struct pinctrl_pin_desc *pins; unsigned npins; };
struct lpi_gpio_state { struct pinctrl_desc *desc; };
/* Deliberately opaque to the production callbacks. */
struct pinctrl_dev;
static struct lpi_gpio_state state;
static void *pinctrl_dev_get_drvdata(struct pinctrl_dev *dev)
{ assert(dev == (void *)&state); return &state; }
"""
        for signature in ("static int lpi_gpio_get_groups_count(",
                          "static const char *lpi_gpio_get_group_name(",
                          "static int lpi_gpio_get_group_pins("):
            body += function_source(text, signature)
        run_c("lpi", body, r"""
int main(void)
{
    const struct pinctrl_pin_desc pins[] = {{0,"gpio0",NULL},{1,"gpio1",NULL}};
    struct pinctrl_desc desc = {.pins=pins,.npins=2};
    struct pinctrl_dev *p = (void *)&state;
    state.desc = &desc;
    assert(lpi_gpio_get_groups_count(p) == 2);
    assert(!strcmp(lpi_gpio_get_group_name(p, 1), "gpio1"));
    const unsigned *group; unsigned count;
    assert(!lpi_gpio_get_group_pins(p, 1, &group, &count));
    assert(count == 1 && group == &pins[1].number && *group == 1);
    return 0;
}
""")

    def test_WCD_force_mask_writes_preserve_reserved_bits_and_errors(self):
        regmap = (KERNEL / "include/linux/regmap.h").read_text()
        body = r"""
#include <assert.h>
#include <stdbool.h>
#include <errno.h>
#include <stddef.h>
struct regmap { unsigned value, writes, last_reg; int error; };
static int regmap_update_bits_base(struct regmap *map, unsigned reg,
        unsigned mask, unsigned val, bool *change, bool async, bool force)
{
    assert(!change && !async && force);
    map->last_reg = reg;
    if (map->error) return map->error;
    map->value = (map->value & ~mask) | (val & mask);
    map->writes++;
    return 0;
}
#define WCD937X_DIGITAL_INTR_MASK_0 0x3468
#define WCD938X_DIGITAL_INTR_MASK_0 0x3468
struct wcd937x_priv { struct regmap *regmap; };
struct wcd938x_priv { struct regmap *regmap; };
"""
        body += function_source(regmap, "static inline int regmap_write_bits(")
        for variant in ("wcd937x", "wcd938x"):
            text = (AUDIO / "asoc/codecs" / variant / (variant + ".c")).read_text()
            body += function_source(text, "static int " + variant + "_irq_mask_sync(")
            chip = declaration(text, "static struct regmap_irq_chip " + variant + "_regmap_irq_chip =")
            self.assertIn(".handle_mask_sync = " + variant + "_irq_mask_sync", chip)
            self.assertIn(".use_ack = 1", chip)
            self.assertIn(".ack_base =", chip)
            if variant == "wcd937x":
                self.assertIn(".clear_ack = 1", chip)
        run_c("mask", body, r"""
int main(void)
{
    struct regmap map={.value=0xa0};
    struct wcd937x_priv a={.regmap=&map};
    struct wcd938x_priv b={.regmap=&map};
    assert(!wcd937x_irq_mask_sync(2,0xf,5,&a));
    assert(map.last_reg == 0x346a && map.value == 0xa5 && map.writes == 1);
    assert(!wcd937x_irq_mask_sync(2,0xf,5,&a));
    assert(map.writes == 2); /* old mask_writeonly forced unchanged writes */
    map.error=-EIO;
    assert(wcd938x_irq_mask_sync(1,0xf,0,&b)==-EIO && map.writes==2);
    map.error=0;
    assert(!wcd938x_irq_mask_sync(1,0xf,0,&b));
    assert(map.last_reg==0x3469 && map.value==0xa0 && map.writes==3);
    return 0;
}
""")

    def test_fixed_IRQ_types_are_real_checked_LEVEL_writes_not_config_guess(self):
        legacy = (KERNEL.parent / "liuqin-5.10-oss/drivers/base/regmap/regmap-irq.c").read_text()
        self.assertIn("if (chip->num_type_reg && !chip->type_in_mask)", legacy)
        for variant in ("wcd937x", "wcd938x", "wsa883x"):
            relative = Path("asoc/codecs") / variant / (variant + ".c")
            before = declaration((BEFORE / relative).read_text(),
                                 "static struct regmap_irq_chip " + variant + "_regmap_irq_chip =")
            self.assertNotIn("num_type_reg", before)
            self.assertNotIn(".type =", before)
            text = (AUDIO / relative).read_text()
            self.assertNotIn(".type_base", text)
            self.assertNotIn(".config_base", text)
            level = variant.upper() + ("_INTR_LEVEL0" if variant == "wsa883x" else "_DIGITAL_INTR_LEVEL_0")
            self.assertRegex(text, r"ret = regmap_write\([^;]*" + level + r" \+ i, 0\);\s*if \(ret\)\s*goto ")

    def test_single_and_DAPM_mixer_callbacks_use_actual_constructor_layout(self):
        variants = [Path("asoc/codecs/lpass-cdc") / ("lpass-cdc-" + x + "-macro.c")
                    for x in ("rx", "tx", "va", "wsa", "wsa2")]
        variants += [Path("asoc/codecs") / x / (x + suffix) for x in ("wcd937x", "wcd938x")
                     for suffix in (".c", "-mbhc.c")]
        for relative in variants:
            text = (AUDIO / relative).read_text()
            self.assertNotIn("SOC_SINGLE_MULTI_EXT", text)
            self.assertNotIn("soc_multi_mixer_control", text)
            self.assertIn("struct soc_mixer_control", text)
        header = (KERNEL / "include/sound/soc.h").read_text()
        body = r"""
#include <assert.h>
#include <stdint.h>
#include <stdbool.h>
#include <stddef.h>
#include <errno.h>
typedef uint32_t u32;
#define CONFIG_SND_SOC_TOPOLOGY 0
#undef CONFIG_SND_SOC_TOPOLOGY
#define ANDROID_KABI_RESERVE(n) unsigned long reserved##n;
#define SND_SOC_NOPM (-1)
#define SNDRV_CTL_ELEM_IFACE_MIXER 2
#define snd_soc_info_volsw 0
#define dev_dbg(...) ((void)0)
struct snd_ctl_elem_value { union { struct { long value[128]; } integer; } value; };
struct snd_kcontrol { unsigned long private_value; };
struct snd_kcontrol_new { int iface; const char *name; int info;
    int (*get)(struct snd_kcontrol*,struct snd_ctl_elem_value*);
    int (*put)(struct snd_kcontrol*,struct snd_ctl_elem_value*); unsigned long private_value; };
struct device { int unused; };
struct snd_soc_component { struct device *dev; void *data; };
struct wcd938x_priv { bool comp1_enable, comp2_enable; };
struct lpass_cdc_wsa_macro_priv { int comp_enabled[2]; };
struct snd_soc_dapm_context { struct snd_soc_component *component; };
struct snd_soc_dapm_widget { unsigned shift; struct snd_soc_dapm_context *dapm; };
struct lpass_cdc_va_macro_priv { unsigned long active_ch_mask[3]; };
static struct device dev;
static struct snd_soc_component component;
static struct snd_soc_dapm_context dapm={.component=&component};
static struct snd_soc_dapm_widget widget={.shift=2,.dapm=&dapm};
static struct snd_soc_component *snd_soc_kcontrol_component(struct snd_kcontrol *k)
{ (void)k; return &component; }
static void *snd_soc_component_get_drvdata(struct snd_soc_component *c){return c->data;}
static bool lpass_cdc_wsa_macro_get_data(struct snd_soc_component *c, struct device **d,
        struct lpass_cdc_wsa_macro_priv **p, const char *fn)
{ (void)fn; *d=c->dev; *p=c->data; return true; }
static bool lpass_cdc_va_macro_get_data(struct snd_soc_component *c, struct device **d,
        struct lpass_cdc_va_macro_priv **p, const char *fn)
{ (void)fn; *d=c->dev; *p=c->data; return true; }
static struct snd_soc_dapm_widget *snd_soc_dapm_kcontrol_widget(struct snd_kcontrol *k)
{ (void)k; return &widget; }
static struct snd_soc_component *snd_soc_dapm_to_component(struct snd_soc_dapm_context *d)
{ return d->component; }
static bool test_bit(unsigned bit,const unsigned long *bits){return !!(*bits&(1UL<<bit));}
"""
        body += declaration(header, "struct soc_mixer_control {")
        for name in ("SOC_DOUBLE_VALUE", "SOC_SINGLE_VALUE", "SOC_SINGLE_EXT"):
            body += macro(header, name)
        wcd = (AUDIO / "asoc/codecs/wcd938x/wcd938x.c").read_text()
        wsa = (AUDIO / "asoc/codecs/lpass-cdc/lpass-cdc-wsa-macro.c").read_text()
        va = (AUDIO / "asoc/codecs/lpass-cdc/lpass-cdc-va-macro.c").read_text()
        for text, signatures in ((wcd, ("wcd938x_get_compander", "wcd938x_set_compander")),
                                 (wsa, ("lpass_cdc_wsa_macro_get_compander", "lpass_cdc_wsa_macro_set_compander")),
                                 (va, ("lpass_cdc_va_macro_tx_mixer_get",))):
            for name in signatures:
                body += function_source(text, "static int " + name + "(")
        run_c("mixer", body, r"""
static const struct snd_kcontrol_new right = SOC_SINGLE_EXT("right",SND_SOC_NOPM,1,1,0,
        wcd938x_get_compander,wcd938x_set_compander);
static const struct snd_kcontrol_new speaker = SOC_SINGLE_EXT("speaker",SND_SOC_NOPM,1,1,0,
        lpass_cdc_wsa_macro_get_compander,lpass_cdc_wsa_macro_set_compander);
static const struct snd_kcontrol_new dec = SOC_SINGLE_EXT("DEC3",SND_SOC_NOPM,3,1,0,
        lpass_cdc_va_macro_tx_mixer_get,NULL);
int main(void)
{
    struct wcd938x_priv w={0}; struct snd_ctl_elem_value value={0};
    struct snd_kcontrol ctl={.private_value=right.private_value};
    component=(struct snd_soc_component){.dev=&dev,.data=&w};
    value.value.integer.value[0]=1;
    assert(!right.put(&ctl,&value) && w.comp2_enable && !w.comp1_enable);
    value.value.integer.value[0]=0;
    assert(!right.get(&ctl,&value) && value.value.integer.value[0]==1);
    struct lpass_cdc_wsa_macro_priv s={0}; component.data=&s;
    ctl.private_value=speaker.private_value;
    assert(!speaker.put(&ctl,&value) && s.comp_enabled[1]==1 && s.comp_enabled[0]==0);
    struct lpass_cdc_va_macro_priv v={.active_ch_mask={0,0,1UL<<3}};component.data=&v;
    ctl.private_value=dec.private_value;
    assert(!dec.get(&ctl,&value) && value.value.integer.value[0]==1);
    v.active_ch_mask[2]=1UL<<2;
    assert(!dec.get(&ctl,&value) && value.value.integer.value[0]==0);
    return 0;
}
""")

    def test_Cirrus_I2C_remove_keeps_actual_teardown_without_pointer_casts(self):
        for variant in ("cs35l41", "cs35l43"):
            text = (AUDIO / "asoc/codecs" / variant / (variant + "-i2c.c")).read_text()
            self.assertIn("static int " + variant + "_i2c_probe(struct i2c_client *client)", text)
            body = r"""
#include <assert.h>
struct i2c_client { void *data; };
struct cs35l41_private { int removed; };
struct cs35l43_private { int removed; };
static void *i2c_get_clientdata(struct i2c_client *c){return c->data;}
static int cs35l41_remove(struct cs35l41_private *p){p->removed++;return 0;}
static int cs35l43_remove(struct cs35l43_private *p){p->removed++;return 0;}
"""
            body += function_source(text, "static void " + variant + "_i2c_remove(")
            run_c(variant, body, "int main(void){struct " + variant + "_private p={0};"
                  "struct i2c_client c={.data=&p};void (*remove)(struct i2c_client*)="
                  + variant + "_i2c_remove;remove(&c);assert(p.removed==1);return 0;}\n")


if __name__ == "__main__":
    unittest.main()
