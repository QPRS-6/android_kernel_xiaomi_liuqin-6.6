#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-only
"""Execute actual panel command parser on original DT bytes and allocation faults."""
import re
import unittest

from qseecom_test_support import NativeTest, production_function
from liuqin_m81_esd_test_support import DISPLAY, KERNEL

SHIM = r'''
#include <assert.h>
#include <errno.h>
#include <stdbool.h>
#include <stdint.h>
#include <stddef.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
typedef uint32_t u32;
typedef uint8_t u8;
#define GFP_KERNEL 0
#define ENOTSUPP 524
#define MIPI_DSI_MSG_BATCH_COMMAND 0x40
#define DSI_CMD_SET_STATE_LP 0
#define DSI_CMD_SET_STATE_HS 1
#define DUMP_PREFIX_NONE 0
static void log_message(const char *fmt,...) {(void)fmt;}
#define DSI_ERR log_message
#define DSI_DEBUG log_message
#define print_hex_dump_debug(...) ((void)0)
struct message {u8 type,channel;u32 flags;size_t tx_len;void *tx_buf;};
struct dsi_cmd_desc {struct message msg;int ctrl;unsigned post_wait_ms;bool last_command;};
struct dsi_panel_cmd_set {unsigned type,count,state;struct dsi_cmd_desc *cmds;void *updates;};
struct dsi_display_mode_priv_info {struct dsi_panel_cmd_set cmd_sets[128];};
struct dsi_parser_utils {void *data;const void *(*get_property)(void *,const char *,u32 *);};
static unsigned allocations,frees,live,fail_at;
static void *owned[256];
static void *kzalloc(size_t n,int f) {(void)f;allocations++;if(allocations==fail_at)return NULL;void *p=calloc(1,n?n:1);assert(p);owned[allocations]=p;live++;return p;}
static void *kcalloc(size_t n,size_t s,int f) {if(n&&s>SIZE_MAX/n)return NULL;return kzalloc(n*s,f);}
static void kfree(void *p) {if(!p)return;unsigned i;for(i=1;i<=allocations;i++)if(owned[i]==p)break;assert(i<=allocations);owned[i]=NULL;free(p);live--;frees++;}
static const unsigned char *fixture_bytes;
static size_t fixture_length;
static const char *fixture_state="dsi_lp_mode",*fixture_prop;
static const void *get_property(void *data,const char *name,u32 *length)
{(void)data;if(strstr(name,"-state"))return fixture_prop&&strstr(name,fixture_prop)?fixture_state:NULL;
 if(fixture_prop&&!strcmp(name,fixture_prop)){if(length)*length=fixture_length;return fixture_bytes;}return NULL;}
static void dsi_panel_mi_parse_cmd_update(struct dsi_panel_cmd_set *set,const char *name,struct dsi_parser_utils *utils)
{assert(set&&name&&utils);}
'''

CASES = r'''
static void release(struct dsi_panel_cmd_set *set)
{dsi_panel_destroy_cmd_packets(set);dsi_panel_dealloc_cmd_packets(set);memset(set,0,sizeof(*set));assert(!live);}
int main(int argc,char **argv)
{
 assert(argc==2);const char *test=argv[1];int n;
 unsigned char tiny[]={0x39,0,0,0,0,0,2,0xff,0x10};struct dsi_panel_cmd_set set={0};
 struct dsi_parser_utils utils={.get_property=get_property};u32 count=99;
 if(sscanf(test,"stock-command-%d",&n)==1){fixture_bytes=stock_packets[n];fixture_length=stock_lengths[n];fixture_prop=stock_properties[n];int type=stock_types[n];
  assert(!dsi_panel_parse_cmd_sets_sub(&set,type,&utils)&&set.count==3&&set.state==DSI_CMD_SET_STATE_LP);assert(set.cmds[0].msg.tx_len==2&&set.cmds[0].msg.flags==0x40&&!set.cmds[0].last_command);assert(((u8*)set.cmds[2].msg.tx_buf)[0]==0xb2||((u8*)set.cmds[2].msg.tx_buf)[0]==0xb3);release(&set);}
 else if(sscanf(test,"allocation-failure-%d",&n)==1){fixture_bytes=stock_packets[0];fixture_length=stock_lengths[0];fixture_prop=stock_properties[0];fail_at=n;assert(dsi_panel_parse_cmd_sets_sub(&set,stock_types[0],&utils)==-ENOMEM&&!set.cmds&&!set.count&&!live);}
 else if(!strcmp(test,"malformed-trailing-header-byte")){assert(dsi_panel_get_cmd_pkt_count((char*)tiny,sizeof(tiny)-1,&count)==-EINVAL&&count==0);}
 else if(!strcmp(test,"trailing-garbage-rejected")){unsigned char input[10];memcpy(input,tiny,9);input[9]=0xa5;assert(dsi_panel_get_cmd_pkt_count((char*)input,10,&count)==-EINVAL&&count==0);}
 else if(!strcmp(test,"length-field-unsigned")){unsigned char input[7+128]={0x39,0,0,0,0,0,0x80};assert(!dsi_panel_get_cmd_pkt_count((char*)input,sizeof(input),&count)&&count==1);struct dsi_cmd_desc packet={0};assert(!dsi_panel_create_cmd_packets((char*)input,sizeof(input),1,&packet)&&packet.msg.tx_len==128);kfree(packet.msg.tx_buf);}
 else if(!strcmp(test,"packet-count-mismatch-no-write")){struct dsi_cmd_desc p={0};assert(dsi_panel_create_cmd_packets((char*)tiny,sizeof(tiny),2,&p)==-EINVAL&&!allocations&&!p.msg.tx_buf);}
 else if(!strcmp(test,"invalid-state-frees-all-payloads")){fixture_bytes=stock_packets[0];fixture_length=stock_lengths[0];fixture_prop=stock_properties[0];fixture_state="not_a_valid_state";assert(dsi_panel_parse_cmd_sets_sub(&set,stock_types[0],&utils)==-EINVAL&&!set.count&&!set.cmds&&!live&&frees==4);}
 else if(!strcmp(test,"missing-optional-set-explicit")){assert(dsi_panel_parse_cmd_sets_sub(&set,DSI_CMD_SET_MI_PEN_50,&utils)==-ENOTSUPP&&!set.count&&!live);}
 else if(!strcmp(test,"present-empty-command-error")){fixture_bytes=tiny;fixture_length=0;fixture_prop=stock_properties[0];assert(dsi_panel_parse_cmd_sets_sub(&set,stock_types[0],&utils)==-EINVAL&&!live);}
 else if(!strcmp(test,"all-set-parser-present-fault-propagates")){fixture_bytes=stock_packets[0];fixture_length=stock_lengths[0];fixture_prop=stock_properties[0];fail_at=3;struct dsi_display_mode_priv_info priv={0};assert(dsi_panel_parse_cmd_sets(&priv,&utils)==-ENOMEM&&!live);}
 else if(!strcmp(test,"all-set-parser-absent-optional-ok")){struct dsi_display_mode_priv_info priv={0};assert(!dsi_panel_parse_cmd_sets(&priv,&utils));release(&priv.cmd_sets[DSI_CMD_SET_PPS]);}
 else assert(0);assert(!live);puts("ok");return 0;
}
'''


class M81PanelPacketTests(NativeTest, unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        header = (DISPLAY / 'dsi/dsi_defs.h').read_text()
        start = header.index('enum dsi_cmd_set_type {')
        enums = header[start:header.index('};', start) + 2] + '\n'
        panel = (DISPLAY / 'dsi/dsi_panel.c').read_text()
        maps = ''
        for name in ('cmd_set_prop_map', 'cmd_set_state_map'):
            start = panel.index('const char *' + name + '[')
            maps += panel[start:panel.index('};', start) + 2] + '\n'
        # Select exactly the CSOT M81 panel, not an arbitrary same-named property.
        dt = (KERNEL / 'dist/host-radio-qca6490-review-20261123-01/live-radio-tree.dts').read_text()
        dt = dt.split('qcom,mdss_dsi_m81_42_02_0b_dualdsi_dsc_lcd_video {', 1)[1]
        dt = dt.split('\n\t\t\t};', 1)[0]
        names = [f'qcom,mdss-dsi-dispparam-pen-{fps}hz-command' for fps in (144, 120, 90, 60, 48, 30)]
        names.append('mi,mdss-dsi-dispparam-pen-clear-command')
        arrays = []
        lengths = []
        for i, name in enumerate(names):
            value = re.search(re.escape(name) + r' = \[([^]]+)\];', dt).group(1)
            packet = bytes.fromhex(value)
            arrays.append('static const unsigned char stock_' + str(i) + '[]={' + ','.join(str(x) for x in packet) + '};\n')
            lengths.append(len(packet))
        arrays.append('static const unsigned char *stock_packets[]={' + ','.join('stock_' + str(i) for i in range(len(names))) + '};\n')
        arrays.append('static const size_t stock_lengths[]={' + ','.join(str(n) for n in lengths) + '};\n')
        arrays.append('static const char *stock_properties[]={' + ','.join('"' + n + '"' for n in names) + '};\n')
        arrays.append('static const unsigned stock_types[]={' + ','.join('DSI_CMD_SET_MI_PEN_' + str(fps) for fps in (144, 120, 90, 60, 48, 30)) + ',DSI_CMD_SET_MI_PEN_CLEAR};\n')
        funcs = ''.join(production_function(panel, n) for n in (
            'int dsi_panel_get_cmd_pkt_count(', 'int dsi_panel_create_cmd_packets(',
            'void dsi_panel_destroy_cmd_packets(', 'void dsi_panel_dealloc_cmd_packets(',
            'int dsi_panel_alloc_cmd_packets(', 'static int dsi_panel_parse_cmd_sets_sub(',
            'static int dsi_panel_parse_cmd_sets('))
        cls.compile(SHIM + enums + maps + ''.join(arrays) + funcs + CASES,
                    'liuqin-m81-packets-', extra_flags=('-fno-pie', '-no-pie'))


for _case in (tuple(f'stock-command-{i}' for i in range(7)) + tuple(f'allocation-failure-{i}' for i in range(1, 5)) +
              ('malformed-trailing-header-byte', 'trailing-garbage-rejected', 'length-field-unsigned',
               'packet-count-mismatch-no-write', 'invalid-state-frees-all-payloads',
               'missing-optional-set-explicit', 'present-empty-command-error',
               'all-set-parser-present-fault-propagates', 'all-set-parser-absent-optional-ok')):
    setattr(M81PanelPacketTests, 'test_' + _case.replace('-', '_'), lambda self, case=_case: self.check(case))


if __name__ == '__main__':
    unittest.main()
