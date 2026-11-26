#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-only
"""Cape ADSP binding uses source-proven resources and real PAS/SSR/QMP paths."""
import re
import unittest

from test_audio_api_semantics import KERNEL, declaration, function_source, run_c

PAS = KERNEL / "drivers/remoteproc/qcom_q6v5_pas.c"
STOCK = KERNEL.parent / "liuqin-5.10-oss/drivers/remoteproc/qcom_q6v5_pas.c"


def fields(text, name):
    return dict(re.findall(r"\.(\w+)\s*=\s*([^,\n]+)",
                          declaration(text, "static const struct adsp_data " + name + " =")))


class CapeADSPResourceTests(unittest.TestCase):
    def test_every_stock_Cape_field_is_mapped_without_neighboring_guess(self):
        stock = STOCK.read_text()
        cape = fields(stock, "cape_adsp_resource")
        self.assertEqual(cape, fields(stock, "waipio_adsp_resource"))
        self.assertEqual(cape.pop("has_aggre2_clk"), "false")
        cape["load_state"] = cape.pop("qmp_name")
        self.assertEqual(cape, fields(PAS.read_text(), "cape_adsp_resource"))
        clocks = function_source(PAS.read_text(), "static int adsp_init_clock(")
        self.assertIn('devm_clk_get_optional(adsp->dev, "aggre2")', clocks)

    def test_real_Cape_match_and_ELF_firmware_PAS_SSR_values_compile(self):
        text = PAS.read_text()
        match = declaration(text, "static const struct of_device_id adsp_of_match[] =")
        entry = re.search(r'\{\s*\.compatible = "qcom,cape-adsp-pas",\s*\.data = &cape_adsp_resource\s*\}', match)
        self.assertIsNotNone(entry)
        body = "#include <assert.h>\n#include <stdbool.h>\n#include <string.h>\n"
        body += declaration(text, "struct adsp_data {")
        body += declaration(text, "static const struct adsp_data cape_adsp_resource =")
        body += "struct of_device_id { const char *compatible; const void *data; };\n"
        body += "static const struct of_device_id cape_match=" + entry[0] + ";\n"
        run_c("cape-adsp", body, r"""
int main(void)
{
    const struct adsp_data *d = cape_match.data;
    assert(!strcmp(cape_match.compatible,"qcom,cape-adsp-pas"));
    assert(d == &cape_adsp_resource && d->pas_id==1 && d->minidump_id==5);
    assert(d->uses_elf64 && !d->auto_boot && d->crash_reason_smem==423);
    assert(!strcmp(d->firmware_name,"adsp.mdt") && !strcmp(d->ssr_name,"lpass"));
    assert(!strcmp(d->sysmon_name,"adsp") && !strcmp(d->load_state,"adsp"));
    assert(d->ssctl_id==0x14 && !d->dtb_firmware_name && !d->dtb_pas_id);
    assert(!d->decrypt_shutdown && !d->region_assign_count && !d->dma_phys_below_32b);
    return 0;
}
""")

    def test_QMP_and_failure_propagation_remain_real_6_6_prepare_unprepare(self):
        text = (KERNEL / "drivers/remoteproc/qcom_q6v5.c").read_text()
        toggle = function_source(text, "static int q6v5_load_state_toggle(")
        self.assertIn('"{class: image, res: load_state, name: %s, val: %s}"', toggle)
        self.assertIn('q6v5->load_state, enable ? "on" : "off"', toggle)
        prepare = function_source(text, "int qcom_q6v5_prepare(")
        self.assertIn("ret = q6v5_load_state_toggle(q6v5, true);", prepare)
        self.assertRegex(prepare, r"if \(ret\) \{\s*icc_set_bw\(q6v5->path, 0, 0\);\s*return ret;")
        self.assertIn("q6v5_load_state_toggle(q6v5, false);",
                      function_source(text, "int qcom_q6v5_unprepare("))
        pas = PAS.read_text()
        probe = function_source(pas, "static int adsp_probe(")
        self.assertIn("rproc->auto_boot = desc->auto_boot;", probe)
        self.assertIn("desc->load_state, qcom_pas_handover", probe)
        self.assertIn("qcom_add_ssr_subdev(rproc, &adsp->ssr_subdev, desc->ssr_name)", probe)
        start = function_source(pas, "static int adsp_start(")
        self.assertIn("qcom_q6v5_prepare(&adsp->q6v5)", start)
        self.assertIn("qcom_scm_pas_auth_and_reset(adsp->pas_id)", start)


if __name__ == "__main__":
    unittest.main()
