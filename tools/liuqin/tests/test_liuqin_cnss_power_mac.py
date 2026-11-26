#!/usr/bin/env python3
"""Production CNSS single-rail/XO/DT-pin/MAC safety; local fixtures only."""
import unittest
from pathlib import Path
from qseecom_test_support import NativeTest, production_function
from test_liuqin_cnss import SOURCE, POWER, UTILS, PREAMBLE, decl

CONTROL_API = r'''
struct fw_mem {void *va;u32 size;};
enum cnss_cal_db_op {CNSS_CAL_DB_UPLOAD,CNSS_CAL_DB_DOWNLOAD,CNSS_CAL_DB_INVALID_OP};
enum {CNSS_DAEMON_CONNECTED,CNSS_FW_READY,CNSS_DEV_ERR_NOTIFY,CNSS_FW_BOOT_RECOVERY,
 CNSS_DRIVER_RECOVERY,CNSS_IN_COLD_BOOT_CAL,CNSS_FW_MEM_READY,CNSS_QMI_DMS_CONNECTED};
enum {CNSS_TIMEOUT_DAEMON_CONNECTION,ENABLE_WALTEST,CNSS_CALIBRATION,CNSS_WALTEST,CNSS_VREG_PRIM};
#define CNSS_DMS_QMI_CONNECTION_WAIT_RETRY 2
#define CNSS_DMS_QMI_CONNECTION_WAIT_MS 1
#define CNSS_CAL_DB_FILE_NAME "wlfw_cal_db.bin"
#define CNSS_ASSERT(x) ((void)(x))
struct cnss_plat_data {unsigned long driver_state;bool cbc_file_download,use_nv_mac;struct fw_mem *cal_mem;struct completion daemon_connected;struct {unsigned long quirks;}ctrl_params;struct {bool mac_valid,nv_mac_not_prov;u8 mac[6];}dms;int fw_boot_timer;unsigned long cal_time;};
static bool test_bit(int b,unsigned long*v){return (*v&(1UL<<b))!=0;}
static void set_bit(int b,unsigned long*v){*v|=1UL<<b;}
static void clear_bit(int b,unsigned long*v){*v&=~(1UL<<b);}
static unsigned long jiffies=1;
static int stage,error_stage,control_error=-EIO,shutdowns,probes,mac_requests,cal_calls,wait_ready;
static struct cnss_plat_ipc_daemon_config daemon_config={.dms_mac_addr_supported=1};
static int op(int n){stage=n;return error_stage==n?control_error:0;}
static unsigned cnss_get_timeout(struct cnss_plat_data*p,int t){(void)p;(void)t;return 10;}
static unsigned long wait_for_completion_timeout(struct completion*c,unsigned long t){(void)c;(void)t;return wait_ready;}
static int cnss_plat_ipc_qmi_file_download(int id,char*n,char*b,u32*s){assert(id==1&&n&&b&&s);cal_calls++;return op(2);}
static int cnss_plat_ipc_qmi_file_upload(int id,char*n,u8*b,u32 s){assert(id==1&&n&&b&&s);cal_calls++;return op(2);}
static void del_timer(int*p){(void)p;}
static int cnss_wlfw_send_pcie_gen_speed_sync(struct cnss_plat_data*p){(void)p;return 0;}
static int cnss_wlfw_wlan_mode_send_sync(struct cnss_plat_data*p,int m){(void)p;(void)m;return op(5);}
static int cnss_request_antenna_sharing(struct cnss_plat_data*p){(void)p;return op(1);}
static int cnss_cal_file_download_to_mem(struct cnss_plat_data*p,u32*s){(void)p;(void)s;return op(2);}
static int cnss_wlfw_cal_report_req_send_sync(struct cnss_plat_data*p,u32 s){(void)p;(void)s;return op(3);}
static int cnss_bus_call_driver_probe(struct cnss_plat_data*p){(void)p;probes++;return op(4);}
static int cnss_vreg_unvote_type(struct cnss_plat_data*p,int t){(void)p;(void)t;return 0;}
static int cnss_bus_dev_shutdown(struct cnss_plat_data*p){(void)p;shutdowns++;return 0;}
static int cnss_qmi_get_dms_mac(struct cnss_plat_data*p){mac_requests++;int e=op(6);if(!e)p->dms.mac_valid=true;return e;}
static struct cnss_plat_ipc_daemon_config*cnss_plat_ipc_qmi_daemon_config(void){return &daemon_config;}
static int cnss_wlfw_wlan_mac_req_send_sync(struct cnss_plat_data*p,u8*m,u32 n){(void)p;assert(m&&n==6);return op(7);}
static void msleep(int n){(void)n;}
'''

CONTROL_CASES = r'''
int main(int argc,char**argv){assert(argc==2);char buf[8]={0};struct fw_mem mem={.va=buf,.size=8};struct cnss_plat_data p={.cbc_file_download=true,.cal_mem=&mem};u32 size=8;int n;
 if(!strcmp(argv[1],"daemon-timeout")){assert(cnss_cal_db_mem_update(&p,CNSS_CAL_DB_DOWNLOAD,&size)==-ETIMEDOUT);assert(!cal_calls);}
 else if(!strcmp(argv[1],"invalid-cal-op")){assert(cnss_cal_db_mem_update(&p,-1,&size)==-EINVAL);assert(!cal_calls);}
 else if(!strcmp(argv[1],"no-cal-file-required")){p.cbc_file_download=false;assert(!cnss_cal_db_mem_update(&p,CNSS_CAL_DB_DOWNLOAD,&size)&&!cal_calls);}
 else if(!strcmp(argv[1],"cal-reply-error")){set_bit(CNSS_DAEMON_CONNECTED,&p.driver_state);error_stage=2;assert(cnss_cal_db_mem_update(&p,CNSS_CAL_DB_DOWNLOAD,&size)==-EIO);}
 else if(sscanf(argv[1],"cal-stage-%d",&n)==1){set_bit(CNSS_IN_COLD_BOOT_CAL,&p.driver_state);error_stage=n;assert(cnss_fw_ready_hdlr(&p)==-EIO);assert(shutdowns==1&&!test_bit(CNSS_FW_READY,&p.driver_state));assert(stage==n&&!probes);}
 else if(!strcmp(argv[1],"optional-no-dms")){assert(!cnss_fw_ready_hdlr(&p));assert(probes==1&&!mac_requests);}
 else if(!strcmp(argv[1],"real-mac-error")){set_bit(CNSS_QMI_DMS_CONNECTED,&p.driver_state);error_stage=7;assert(cnss_fw_ready_hdlr(&p)==-EIO);assert(!probes&&shutdowns==1);}
 else assert(0);puts("ok");return 0;}
'''


class CnssControlErrorTests(NativeTest, unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        source = (SOURCE / 'cnss2/main.c').read_text()
        preamble = PREAMBLE.split('static int alloc_fail,')[0]
        wire = (SOURCE / 'cnss_utils/cnss_plat_ipc_service_v01.h').read_text()
        api = CONTROL_API.replace("int fw_boot_timer;", "int power_error;u8 powered_on;int fw_boot_timer;")
        body = preamble + decl(wire, 'enum cnss_plat_ipc_qmi_client_id_v01 {') + api
        body += "\nstatic int cnss_release_antenna_sharing(struct cnss_plat_data *p) {(void)p;return 0;}\n"
        body += production_function(source, "static int cnss_cal_antenna_shutdown(")
        for signature in ('static int cnss_setup_dms_mac(', 'static int cnss_cal_db_mem_update(',
                          'static int cnss_fw_ready_hdlr('):
            body += production_function(source, signature)
        cls.compile(body + CONTROL_CASES, 'liuqin-cnss-control-errors-', extra_flags=('-fno-pie', '-no-pie'))


for _case in ('daemon-timeout', 'invalid-cal-op', 'no-cal-file-required', 'cal-reply-error',
              'cal-stage-1', 'cal-stage-2', 'cal-stage-3', 'cal-stage-5', 'optional-no-dms', 'real-mac-error'):
    setattr(CnssControlErrorTests, 'test_' + _case.replace('-', '_'), lambda self, c=_case: self.check(c))


API = r'''
struct regulator {int refs,voltage,load;};
struct pinctrl {int unused;};
struct pinctrl_state {int id;};
struct clk {int unused;};
struct cnss_plat_data {u32 device_id;struct cnss_pinctrl_info pinctrl_info;};
#define QCA6490_DEVICE_ID 0x1103
#define CNSS_XO_CLK_RETRY_COUNT_MAX 5
#define BOOTSTRAP_DELAY 100
#define WLAN_ENABLE_DELAY 100
static int fail_voltage,fail_load,fail_enable,fail_disable;
static int voltage_calls,load_calls,enable_calls,disable_calls;
static int gpio_request_error,gpio_direction_error,pin_error,pin_failure_id;
static int gpio_requests,gpio_frees,gpio_directions,pin_calls,xo_value,bt_value,sleeps;
static bool gpio_owned;
static int regulator_set_voltage(struct regulator*r,int low,int high){(void)high;voltage_calls++;if(fail_voltage){fail_voltage=0;return -EIO;}r->voltage=low;return 0;}
static int regulator_set_load(struct regulator*r,int load){load_calls++;if(fail_load){fail_load=0;return -EIO;}r->load=load;return 0;}
static int regulator_enable(struct regulator*r){enable_calls++;if(fail_enable){fail_enable=0;return -EIO;}r->refs++;return 0;}
static int regulator_disable(struct regulator*r){disable_calls++;if(fail_disable){fail_disable=0;return -EIO;}assert(r->refs>0);r->refs--;return 0;}
static void udelay(unsigned n){(void)n;}
static void msleep(unsigned n){(void)n;sleeps++;}
static void usleep_range(unsigned a,unsigned b){assert(a<=b);sleeps++;}
static int gpio_request(int gpio,const char*name){assert(gpio==204&&name);gpio_requests++;if(gpio_request_error)return gpio_request_error;assert(!gpio_owned);gpio_owned=true;return 0;}
static void gpio_free(int gpio){assert(gpio==204&&gpio_owned);gpio_frees++;gpio_owned=false;}
static int gpio_direction_output(int gpio,int val){assert(gpio==204&&gpio_owned);gpio_directions++;if(gpio_direction_error){gpio_direction_error=0;return -EIO;}xo_value=val;return 0;}
static int gpio_get_value(int gpio){assert(gpio==81);return bt_value;}
static int pinctrl_select_state(struct pinctrl*p,struct pinctrl_state*s){assert(p&&s);pin_calls++;if(pin_error&&s->id==pin_failure_id){pin_error=0;return -EIO;}return 0;}
struct cnss_wlan_mac_addr {u8 mac_addr[4][6];u32 no_of_mac_addr_set;};
struct cnss_utils_priv {struct cnss_wlan_mac_addr wlan_mac_addr,wlan_der_mac_addr;};
struct seq_file {void*private;};
struct file {void*private_data;};
#define ETH_ALEN 6
#define MAX_NO_OF_MAC_ADDR 4
#define MAC_PREFIX_LEN 2
static int copy_error;
static int copy_from_user(void*d,const void*s,size_t n){if(copy_error)return 1;memcpy(d,s,n);return 0;}
static int hex2bin(u8*d,const char*s,size_t n){for(size_t i=0;i<n;i++){int a,b;char x=s[2*i],y=s[2*i+1];a=x>='0'&&x<='9'?x-'0':x>='a'&&x<='f'?x-'a'+10:x>='A'&&x<='F'?x-'A'+10:-1;b=y>='0'&&y<='9'?y-'0':y>='a'&&y<='f'?y-'a'+10:y>='A'&&y<='F'?y-'A'+10:-1;if(a<0||b<0)return -EINVAL;d[i]=(a<<4)|b;}return 0;}
'''

CASES = r'''
static void rail_case(int mode){struct regulator reg={0};struct cnss_vreg_info v={.reg=&reg,.cfg={.name="liuqin",.min_uv=1000000,.max_uv=1100000,.load_ua=100}};
 if(mode<3){if(mode==0)fail_voltage=1;if(mode==1)fail_load=1;if(mode==2)fail_enable=1;assert(cnss_vreg_on_single(&v)==-EIO);assert(!v.enabled&&!reg.refs&&!reg.voltage&&!reg.load&&!v.voltage_voted&&!v.load_voted);assert(!cnss_vreg_on_single(&v));assert(!cnss_vreg_off_single(&v));return;}
 assert(!cnss_vreg_on_single(&v));assert(v.enabled&&reg.refs==1);int enable_before=enable_calls;assert(!cnss_vreg_on_single(&v)&&enable_calls==enable_before);
 if(mode==3){fail_disable=1;assert(cnss_vreg_off_single(&v)==-EIO);assert(v.enabled&&v.disable_error==-EIO);int n=disable_calls;assert(cnss_vreg_off_single(&v)==-EIO&&disable_calls==n);assert(cnss_vreg_on_single(&v)==-EIO&&enable_calls==enable_before);return;}
 if(mode==4)fail_load=1;if(mode==5)fail_voltage=1;if(mode==6){fail_load=1;fail_voltage=1;}int ret=cnss_vreg_off_single(&v);assert(ret==(mode==7?0:-EIO));assert(!v.enabled&&!reg.refs);if(ret)assert(!cnss_vreg_off_single(&v));assert(!reg.voltage&&!reg.load&&!v.load_voted&&!v.voltage_voted);
}
static void pin_case(int mode){struct pinctrl p={0};struct pinctrl_state bootstrap={1},sol={2},active={3},sleep={4};struct cnss_plat_data dev={.device_id=QCA6490_DEVICE_ID,.pinctrl_info={.pinctrl=&p,.bootstrap_active=&bootstrap,.sol_default=&sol,.wlan_en_active=&active,.wlan_en_sleep=&sleep,.xo_clk_gpio=204,.bt_en_gpio=81}};
 if(mode==0){gpio_request_error=-EBUSY;assert(cnss_select_pinctrl_state(&dev,true)==-EBUSY);assert(gpio_requests==6&&!gpio_owned&&!gpio_directions);return;}
 if(mode==1){gpio_direction_error=1;assert(cnss_select_pinctrl_state(&dev,true)==-EIO);assert(gpio_requests==1&&gpio_frees==1&&gpio_directions==2&&!gpio_owned&&!xo_value);return;}
 if(mode==2){pin_failure_id=3;pin_error=1;assert(cnss_select_pinctrl_state(&dev,true)==-EIO);assert(gpio_requests==2&&gpio_frees==2&&!gpio_owned&&!xo_value);return;}
 if(mode==3){assert(!cnss_select_pinctrl_state(&dev,true));assert(gpio_requests==2&&gpio_frees==2&&gpio_directions==2&&!xo_value);return;}
 if(mode==4){pin_failure_id=4;pin_error=1;assert(cnss_select_pinctrl_state(&dev,false)==-EIO);assert(!gpio_requests);return;}
 if(mode==5){bt_value=1;assert(!cnss_select_pinctrl_enable(&dev));assert(pin_calls==3&&gpio_requests==2);return;}
 if(mode==6){pin_failure_id=1;pin_error=1;bt_value=1;assert(cnss_select_pinctrl_enable(&dev)==-EIO);assert(pin_calls==1&&!gpio_requests);return;}
 if(mode==7){dev.pinctrl_info.xo_clk_gpio=-1;assert(!cnss_select_pinctrl_state(&dev,true)&&!gpio_requests);return;}
 assert(0);
}
static void mac_case(int mode){struct cnss_utils_priv priv={0};priv.wlan_mac_addr.no_of_mac_addr_set=1;memset(priv.wlan_mac_addr.mac_addr,0x55,sizeof(priv.wlan_mac_addr.mac_addr));struct seq_file seq={.private=&priv};struct file fp={.private_data=&seq};loff_t off=0;const char*input="provisioned\n0x102030405060\n";size_t n=strlen(input);bool valid=mode==0||mode==1;
 if(mode==1){input="derived\n0x102030405060112233445566123456789abc123456789abd\n";n=strlen(input);}if(mode==2){input="provisioned\n0x1020304050ZZ\n";n=strlen(input);}if(mode==3){input="provisioned\n0x10\n";n=strlen(input);}if(mode==4){input="bad\n0x102030405060\n";n=strlen(input);}if(mode==5){input="provisioned\n102030405060\n";n=strlen(input);}if(mode==6){input="provisioned\n0x102030405060\nextra";n=strlen(input);}if(mode==7){n=128;}if(mode==8){copy_error=1;}struct cnss_wlan_mac_addr before=priv.wlan_mac_addr;long ret=cnss_utils_mac_write(&fp,input,n,&off);if(valid){assert(ret==(long)n);if(mode==0){assert(priv.wlan_mac_addr.no_of_mac_addr_set==1&&priv.wlan_mac_addr.mac_addr[0][0]==0x10&&priv.wlan_mac_addr.mac_addr[0][5]==0x60);}else assert(priv.wlan_der_mac_addr.no_of_mac_addr_set==4);}else{assert(ret<0&&!memcmp(&before,&priv.wlan_mac_addr,sizeof(before)));}
}
int main(int argc,char**argv){assert(argc==2);int n;if(sscanf(argv[1],"rail-%d",&n)==1)rail_case(n);else if(sscanf(argv[1],"pin-%d",&n)==1)pin_case(n);else if(sscanf(argv[1],"mac-%d",&n)==1)mac_case(n);else assert(0);puts("ok");return 0;}
'''


class CnssPowerMacTests(NativeTest, unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        main = (SOURCE / 'cnss2/main.h').read_text()
        body = PREAMBLE + '\nstruct list_head {int unused;};\n'
        for signature in ('struct cnss_vreg_cfg {', 'struct cnss_vreg_info {', 'struct cnss_pinctrl_info {'):
            body += decl(main, signature)
        body += API
        for signature in ('static int cnss_vreg_on_single(', 'static int cnss_vreg_off_single(',
                          'static int cnss_set_xo_clk_gpio_state(', 'static int cnss_select_pinctrl_state(',
                          'static int cnss_select_pinctrl_enable('):
            body += production_function(POWER.read_text(), signature)
        body += production_function(UTILS.read_text(), 'static ssize_t cnss_utils_mac_write(')
        cls.compile(body + CASES, 'liuqin-cnss-power-mac-', extra_flags=('-fno-pie', '-no-pie'))


for _group, _count in (('rail', 8), ('pin', 8), ('mac', 9)):
    for _n in range(_count):
        setattr(CnssPowerMacTests, f'test_{_group}_{_n}', lambda self, g=_group, n=_n: self.check(f'{g}-{n}'))
