#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-only
"""Production PCIe legacy rail/voltage and reset acquisition; no regulator IO."""
import unittest

from qseecom_test_support import NativeTest, production_function
from test_liuqin_pcie_resources import SOURCE, SHIM

APIS = r'''
#define MSM_PCIE_MAX_VREG 6
#define MSM_PCIE_MAX_RESET 3
#define MSM_PCIE_MAX_PIPE_RESET 1
#define MSM_PCIE_MAX_LINKDOWN_RESET 1
typedef u32 __be32;
struct msm_pcie_vreg_info_t {struct regulator *hdl;char *name;u32 max_v,min_v,opt_mode;bool required;};
struct reset_control {int id;};
struct msm_pcie_reset_info_t {struct reset_control *hdl;char *name;bool required;};
static bool supply_present[6]={false,true,true,true,true,false},alias_1p2;
static bool malformed_voltage,missing_voltage;static u32 voltage_values[3]={1200000,1200000,18000};
static int supply_fail=-1,supply_error=-EPROBE_DEFER,acquire_calls;
static bool reset_present[5]={true,true,false,false,false};
static int reset_fail=-1,reset_error=-EPROBE_DEFER,reset_gets;
static struct reset_control reset_handles[5];
static const char * const rail_names[]={"vreg-3p3","vreg-1p8","vreg-0p9","vreg-cx","vreg-mx","vreg-qref"};
static bool supplied_property(const struct device_node *n,const char *name)
{
 if(!strcmp(name,"vreg-1p2-supply"))return alias_1p2;
 for(int i=0;i<6;i++){char buf[32];snprintf(buf,sizeof(buf),"%s-supply",rail_names[i]);if(!strcmp(name,buf))return supply_present[i];snprintf(buf,sizeof(buf),"qcom,%s-voltage-level",rail_names[i]);if(!strcmp(name,buf))return !missing_voltage;}
 if(!strcmp(name,"qcom,vreg-1p2-voltage-level"))return !missing_voltage;
 return of_property_present(n,name);
}
#define of_property_present supplied_property
static const __be32 *of_get_property(struct device_node *n,const char *name,int *len)
{assert(n&&name);if(missing_voltage)return NULL;*len=malformed_voltage?8:12;return voltage_values;}
static u32 be32_to_cpup(const __be32 *p){return *p;}
static struct regulator *get_supply(struct device *d,const char *name)
{
 assert(d);acquire_calls++;
 if(!strcmp(name,"vreg-1p2")){requested_rail="vreg-1p2";return alias_1p2?&rails[0]:ERR_PTR(-ENOENT);}
 for(int i=0;i<6;i++)if(!strcmp(name,rail_names[i])){requested_rail=name;if(i==supply_fail)return ERR_PTR(supply_error);assert(supply_present[i]);return &rails[i%2];}
 return devm_regulator_get_optional(d,name);
}
#define devm_regulator_get_optional get_supply
static int msm_pcie_get_gdsc_genpd(struct msm_pcie_dev_t *p){assert(p);return 0;}
static const char *reset_names[]={"pcie_0_core_reset","pcie_0_phy_reset","optional_reset","pipe_reset","linkdown_reset"};
static int reset_match(struct device_node *n,const char *prop,const char *name)
{
 if(strcmp(prop,"reset-names"))return of_property_match_string(n,prop,name);
 for(int i=0;i<5;i++)if(!strcmp(name,reset_names[i]))return reset_present[i]?i:-ENODATA;
 return -ENODATA;
}
#define of_property_match_string reset_match
static struct reset_control *devm_reset_control_get(struct device *d,const char *name)
{
 assert(d);reset_gets++;for(int i=0;i<5;i++)if(!strcmp(name,reset_names[i])){if(i==reset_fail)return ERR_PTR(reset_error);if(!reset_present[i])return ERR_PTR(-ENOENT);return &reset_handles[i];}assert(0);return NULL;
}
'''

CASES = r'''
int main(int argc,char **argv){assert(argc==2);const char*test=argv[1];int n;
 struct device_node node={.legacy=true,.gdsc=true};struct platform_device p={.dev={.of_node=&node},.name="pcie-supplies"};struct msm_pcie_dev_t d={.pdev=&p};
 const char*initial[]={"vreg-3p3","vreg-1p2","vreg-0p9","vreg-cx","vreg-mx","vreg-qref"};
 for(int i=0;i<6;i++)d.vreg[i]=(struct msm_pcie_vreg_info_t){.name=(char*)initial[i],.required=i==1||i==2,.min_v=1000000,.max_v=1000000};
 for(int i=0;i<3;i++)d.reset[i].name=(char*)reset_names[i];d.pipe_reset[0].name=(char*)reset_names[3];d.linkdown_reset[0].name=(char*)reset_names[4];
 if(!strcmp(test,"stock-rail-and-voltage")){assert(!msm_pcie_get_vreg(&d));assert(!strcmp(d.vreg[1].name,"vreg-1p8")&&d.vreg[1].min_v==1200000&&d.vreg[1].max_v==1200000&&d.vreg[1].opt_mode==18000&&d.vreg_n==4&&d.gdsc_core);}
 else if(!strcmp(test,"stock-missing-voltage-default")){missing_voltage=true;assert(!msm_pcie_get_vreg(&d)&&d.vreg[1].min_v==1800000&&d.vreg[1].max_v==1800000&&d.vreg[1].opt_mode==14000);}
 else if(!strcmp(test,"no-1p8-supply")){supply_present[1]=false;assert(msm_pcie_get_vreg(&d)==-EINVAL&&!acquire_calls);}
 else if(!strcmp(test,"ambiguous-1p2-1p8")){alias_1p2=true;assert(msm_pcie_get_vreg(&d)==-EINVAL&&!acquire_calls);}
 else if(sscanf(test,"supply-defer-%d",&n)==1){supply_fail=n;assert(msm_pcie_get_vreg(&d)==-EPROBE_DEFER&&d.vreg[n].hdl==NULL);}
 else if(!strcmp(test,"optional-supply-real-error")){supply_fail=3;supply_error=-EIO;assert(msm_pcie_get_vreg(&d)==-EIO);}
 else if(!strcmp(test,"malformed-voltage")){malformed_voltage=true;assert(msm_pcie_get_vreg(&d)==-EINVAL);}
 else if(!strcmp(test,"stock-rpmh-corner-tuple")){voltage_values[0]=65535;voltage_values[1]=256;voltage_values[2]=0;assert(!msm_pcie_get_vreg(&d)&&d.cx_vreg->min_v==256&&d.cx_vreg->max_v==65535&&!d.cx_vreg->opt_mode);}
 else if(!strcmp(test,"invalid-voltage-range")){voltage_values[0]=1000000;voltage_values[1]=1200000;assert(msm_pcie_get_vreg(&d)==-EINVAL);}
 else if(!strcmp(test,"mixed-power-ownership")){node.domains=true;assert(msm_pcie_get_vreg(&d)==-EINVAL&&!acquire_calls);}
 else if(!strcmp(test,"modern-rail-retained")){node.legacy=false;alias_1p2=true;assert(!msm_pcie_get_vreg(&d)&&!strcmp(d.vreg[1].name,"vreg-1p2"));}
 else if(!strcmp(test,"reset-optional-absent")){assert(!msm_pcie_get_reset(&d)&&d.reset[0].hdl&&d.reset[1].hdl&&!d.reset[2].hdl&&!d.pipe_reset[0].hdl&&!d.linkdown_reset[0].hdl);}
 else if(sscanf(test,"reset-defer-%d",&n)==1){reset_present[n]=true;reset_fail=n;assert(msm_pcie_get_reset(&d)==-EPROBE_DEFER);}
 else if(!strcmp(test,"declared-reset-error")){reset_fail=0;reset_error=-EIO;assert(msm_pcie_get_reset(&d)==-EIO&&!d.reset[0].hdl);}
 else if(!strcmp(test,"malformed-optional-reset-not-absent")){reset_fail=2;reset_error=-EINVAL;assert(msm_pcie_get_reset(&d)==-EINVAL&&!d.reset[2].hdl);}
 else assert(0);puts("ok");return 0;}
'''


class PcieSuppliesTests(NativeTest, unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        text = SOURCE.read_text()
        self_fields = ('struct regulator *hdl;', 'char *name;', 'uint32_t max_v;',
                       'uint32_t min_v;', 'uint32_t opt_mode;', 'bool required;')
        start = text.index('struct msm_pcie_vreg_info_t {')
        actual = text[start:text.index('};', start)]
        for field in self_fields:
            if field not in actual:
                raise AssertionError('supply host fixture no longer matches production field: ' + field)
        shim = SHIM.replace('struct msm_pcie_dev_t {',
                            'struct msm_pcie_vreg_info_t {struct regulator *hdl;char *name;u32 max_v,min_v,opt_mode;bool required;};\n'
                            'struct reset_control {int id;};\n'
                            'struct msm_pcie_reset_info_t {struct reset_control *hdl;char *name;bool required;};\n'
                            'struct msm_pcie_dev_t {')
        shim = shim.replace('struct platform_device *pdev;\n    u32 rc_idx;',
                            'struct platform_device *pdev;\n    struct msm_pcie_vreg_info_t vreg[6], *cx_vreg, *mx_vreg;\n'
                            '    unsigned vreg_n;\n    struct msm_pcie_reset_info_t reset[3],pipe_reset[1],linkdown_reset[1];\n    u32 rc_idx;')
        api = APIS.replace('struct msm_pcie_vreg_info_t {struct regulator *hdl;char *name;u32 max_v,min_v,opt_mode;bool required;};\n', '')
        api = api.replace('struct reset_control {int id;};\n', '').replace('struct msm_pcie_reset_info_t {struct reset_control *hdl;char *name;bool required;};\n', '')
        functions = ('static int msm_pcie_gdsc_vreg_get(', 'static int msm_pcie_get_gdsc_reg(',
                     'static int msm_pcie_get_vreg(', 'static int msm_pcie_get_reset(')
        cls.compile(shim + api + ''.join(production_function(text, signature) for signature in functions) + CASES,
                    'liuqin-pcie-supplies-', extra_flags=('-fno-pie', '-no-pie'))


NAMES = ('stock-rail-and-voltage', 'stock-missing-voltage-default', 'no-1p8-supply',
         'ambiguous-1p2-1p8', 'optional-supply-real-error', 'malformed-voltage',
         'invalid-voltage-range', 'mixed-power-ownership', 'modern-rail-retained', 'stock-rpmh-corner-tuple',
         'reset-optional-absent', 'declared-reset-error', 'malformed-optional-reset-not-absent')
NAMES += tuple(f'supply-defer-{n}' for n in range(1, 5))
NAMES += tuple(f'reset-defer-{n}' for n in range(5))
for _case in NAMES:
    setattr(PcieSuppliesTests, 'test_' + _case.replace('-', '_'), lambda self, case=_case: self.check(case))

if __name__ == '__main__':
    unittest.main()
