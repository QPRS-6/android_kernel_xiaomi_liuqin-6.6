#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-only
"""Run production touch helpers with ASan/UBSan; never access a device."""
import unittest
from pathlib import Path

from qseecom_test_support import NativeTest, production_function, without_includes


KERNEL = Path(__file__).resolve().parents[3]
TOUCH = KERNEL / "drivers/input/touchscreen/nt36532"

SHIM = r"""
#include <assert.h>
#include <stdbool.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <errno.h>
typedef uint8_t u8; typedef uint16_t u16; typedef uint32_t u32;
#define NVT_ERR(...) ((void)0)
#define NVT_LOG(...) ((void)0)
#define RESET_STATE_REK 0xa1
#define RESET_STATE_NORMAL_RUN 0xa3
#define EVENT_MAP_HOST_CMD 0x50
#define READ_ONCE(value) (value)
#define NVT_TRANSFER_LEN (63 * 1024)
static bool bTouchIsAwake;
struct mutex {bool held;};
struct work_struct {int unused;};
struct delayed_work {struct work_struct work;};
/* NVT_PRODUCTION_HELPERS */
struct mock_ts {
    bool stopping, panel_on, firmware_loaded;
    unsigned int consecutive_bad_packets;
    const char *fw_name;
    unsigned int hw_crc;
    struct {unsigned int EVENT_BUF_ADDR;} *mmap;
    void *client;
    void *ts_pinctrl, *pinctrl_state_active;
    bool irq_enabled, recovery_pending;
    unsigned int recovery_attempts, reset_packets;
    unsigned int firmware_attempts;
    unsigned int reset_signature_packets;
    u8 consecutive_reset_packets, recovery_reset_byte;
    unsigned int swrst_sif_addr;
    struct nvt_liuqin_report_snapshot first_reset_report, confirmed_reset_report;
    bool pen_support, pen_bluetooth_connect, pen_charge_connect;
    bool game_mode_enable, pen_input_dev_enable;
    unsigned int nvt_pid, abs_x_max, abs_y_max;
    int last_fw_error;
    struct mutex control_lock, lock;
    struct {int irq;} *client_device;
    void *event_wq;
};
static struct mock_ts context, *ts = &context;
static struct delayed_work nvt_reinit_work;
static int queue_calls, enable_calls, disable_calls, sync_calls, sleeps, pen_writes, idle_writes;
static bool pen_transport, close_panel_on_sleep, expect_live_irq_mailbox;
static bool reset_during_pen_sleep;
static uint8_t mailbox[3];
static bool nvt_handle_reset_report_locked(u8 *point_data,u16 report_length);
#define msecs_to_jiffies(n) (n)
static void mutex_lock(struct mutex *m) {assert(!m->held);m->held=true;}
static void mutex_unlock(struct mutex *m) {assert(m->held);m->held=false;}
static void release_touch_event(void) {assert(ts->lock.held);}
static void release_pen_event(void) {assert(ts->lock.held);}
static void nvt_mask_irq_nosync(void) {ts->irq_enabled=false;disable_calls++;}
static void nvt_irq_enable(bool enable) {
    if (enable) {
        if(ts->stopping||!ts->panel_on||!ts->firmware_loaded)return;
        ts->irq_enabled=true;enable_calls++;
    } else {assert(!ts->lock.held);ts->irq_enabled=false;disable_calls++;}
}
static void synchronize_irq(int irq) {
    assert(irq==241&&!ts->lock.held&&!ts->irq_enabled);sync_calls++;
}
static bool queue_delayed_work(void *queue,struct delayed_work *work,int delay) {
    assert(queue&&work==&nvt_reinit_work&&delay==300);queue_calls++;return true;
}
static int fail_stage, stage, reset_checks;
static int next_stage(void) {return ++stage == fail_stage ? -EIO : 0;}
static int nvt_update_firmware(const char *name) {
    assert(name && !strcmp(name, "csot"));reset_checks=0;return next_stage();
}
static int nvt_check_fw_reset_state(unsigned int state) {
    assert(state == RESET_STATE_REK && reset_checks++==0);
    return next_stage();
}
static void msleep(unsigned int delay) {
    assert(delay==35||delay==15);sleeps++;
    if(delay==35&&expect_live_irq_mailbox) {
        assert(ts->control_lock.held&&!ts->lock.held&&ts->irq_enabled);
        assert(ts->firmware_loaded&&bTouchIsAwake);
        if(reset_during_pen_sleep) {
            u8 frame[109]={0};memset(frame+1,0xfd,6);
            ts->lock.held=true;
            for(unsigned int n=0;n<11;n++)assert(nvt_handle_reset_report_locked(frame,109));
            ts->lock.held=false;
        }
    }
    if(close_panel_on_sleep) ts->panel_on=false;
}
static int pinctrl_select_state(void *pinctrl, void *state) {
    assert(pinctrl && state); return next_stage();
}
static int nvt_set_page(unsigned int address) {
    assert(address == 0x125800 || address >= 0x100000); return next_stage();
}
static int nvt_write_addr(unsigned int address,uint8_t data) {
    assert(address==0x1fb43e&&data==0xaa);idle_writes++;return next_stage();
}
static uint8_t transfer_buffer[NVT_TRANSFER_LEN + 2], *fwbuf = transfer_buffer;
static unsigned int write_calls, written;
static uint8_t expected_firmware[150000];
static int CTP_SPI_WRITE(void *client, uint8_t *data, uint16_t len) {
    assert(client == ts->client && len >= 2 && len <= NVT_TRANSFER_LEN + 1);
    if(pen_transport) {
        assert(len==3&&data[0]==0x50&&data[1]==0x7b&&data[2]<=1);
        if(expect_live_irq_mailbox) assert(ts->irq_enabled&&ts->firmware_loaded&&ts->lock.held);
        memcpy(mailbox,data,len);pen_writes++;return next_stage();
    }
    assert(!memcmp(data + 1, expected_firmware + 17 + written, len - 1));
    write_calls++; written += len - 1; return next_stage();
}
"""

CASES = r"""
static void setup(void) {
    static typeof(*ts->mmap) map = {.EVENT_BUF_ADDR=0x125800};
    memset(ts, 0, sizeof(*ts)); ts->mmap = &map;
    ts->panel_on = true; ts->fw_name = "csot"; ts->hw_crc = 2;
    ts->pen_support=true;
    ts->swrst_sif_addr=0x1fb43e;
    ts->consecutive_bad_packets = 10; stage = 0; fail_stage = 0;
    write_calls = written = 0; bTouchIsAwake = false;
    queue_calls=enable_calls=disable_calls=sync_calls=0;
    sleeps=pen_writes=idle_writes=0;pen_transport=false;close_panel_on_sleep=false;
    expect_live_irq_mailbox=false;reset_during_pen_sleep=false;
    memset(mailbox,0,sizeof(mailbox));
    ts->event_wq=ts;
}
int main(int argc, char **argv) {
    assert(argc == 2); setup();
    if (!strcmp(argv[1], "panel")) {
        assert(nvt_liuqin_panel_variant(NULL) == 0);
        assert(nvt_liuqin_panel_variant("m81_42") == 0);
        assert(nvt_liuqin_panel_variant("msm_drm.dsi_display0=qcom,mdss_dsi_m81_42_02_0b_dualdsi_dsc_lcd_video:") == 1);
        assert(nvt_liuqin_panel_variant("msm_drm.dsi_display0=qcom,mdss_dsi_m81_36_02_0a_dualdsi_dsc_lcd_video:") == 2);
    } else if (!strcmp(argv[1], "extent")) {
        uint8_t b[39] = {0}; uint16_t x=0, y=0;
        b[1]=25; b[2]=230; b[5]=18000>>8; b[6]=18000&255;
        b[7]=28800>>8; b[8]=28800&255;
        assert(!nvt_liuqin_fw_extent(b,sizeof(b),&x,&y) && x==1800 && y==2880);
        b[5]=1800>>8; b[6]=1800&255; b[7]=2880>>8; b[8]=2880&255;
        assert(!nvt_liuqin_fw_extent(b,sizeof(b),&x,&y) && x==1800 && y==2880);
        b[6]++; assert(nvt_liuqin_fw_extent(b,sizeof(b),&x,&y)==-ERANGE);
        b[2]=0; assert(nvt_liuqin_fw_extent(b,sizeof(b),&x,&y)==-EBADMSG);
        assert(nvt_liuqin_fw_extent(b,12,&x,&y)==-EINVAL);
    } else if (!strcmp(argv[1], "signatures")) {
        uint8_t b[109] = {0};
        memset(b+1,0xfd,6); assert(nvt_liuqin_signature(b,0xfd));
        memset(b+1,0xfe,6); assert(nvt_liuqin_signature(b,0xfe));
        memset(b+1,0x77,6); assert(nvt_liuqin_signature(b,0x77));
        b[3]=0; assert(!nvt_liuqin_signature(b,0x77));
    } else if (!strcmp(argv[1], "mixed-reset-signature")) {
        uint8_t b[109]={0};
        for(unsigned int i=1;i<7;i++) b[i]=i&1?0xfd:0xfe;
        assert(nvt_liuqin_reset_signature(b));
        b[6]=0xff;assert(!nvt_liuqin_reset_signature(b));
        memset(b+1,0x77,6);assert(!nvt_liuqin_reset_signature(b));
    } else if (!strcmp(argv[1], "report-snapshot")) {
        struct nvt_liuqin_report_snapshot s={0};uint8_t b[109];
        for(unsigned int i=0;i<sizeof(b);i++) b[i]=(uint8_t)i;
        assert(nvt_liuqin_capture_report(&s,b,sizeof(b),-EBADMSG,4));
        assert(s.valid&&s.length==108&&s.error==-EBADMSG&&s.firmware_attempt==4);
        assert(!memcmp(s.data,b+1,108));
        memset(b,0xfd,sizeof(b));
        assert(!nvt_liuqin_capture_report(&s,b,sizeof(b),-EILSEQ,5));
        assert(s.data[0]==1&&s.data[107]==108&&s.firmware_attempt==4);
    } else if (!strcmp(argv[1], "report-bounds")) {
        struct nvt_liuqin_report_snapshot s={0};uint8_t b[110]={0};
        assert(!nvt_liuqin_capture_report(NULL,b,109,-EIO,1));
        assert(!nvt_liuqin_capture_report(&s,NULL,109,-EIO,1));
        assert(!nvt_liuqin_capture_report(&s,b,0,-EIO,1));
        assert(!nvt_liuqin_capture_report(&s,b,1,-EIO,1));
        assert(!nvt_liuqin_capture_report(&s,b,110,-EIO,1)&&!s.valid);
        b[1]=0xfe;assert(nvt_liuqin_capture_report(&s,b,2,-EILSEQ,2));
        assert(s.length==1&&s.data[0]==0xfe);
    } else if (!strcmp(argv[1], "budget")) {
        assert(nvt_liuqin_recovery_allowed(false,true,0));
        assert(nvt_liuqin_recovery_allowed(false,true,1));
        for(unsigned int n=2;n<1000;n++) assert(!nvt_liuqin_recovery_allowed(false,true,n));
        assert(!nvt_liuqin_recovery_allowed(true,true,0));
        assert(!nvt_liuqin_recovery_allowed(false,false,0));
    } else if (!strcmp(argv[1], "coordinate")) {
        uint8_t b[109] = {0}; uint32_t x=0,y=0;
        b[2]=4000>>8; b[3]=4000&255; b[4]=7000>>8; b[5]=7000&255;
        assert(!nvt_liuqin_contact(b,0,1800,2880,&x,&y) && x==4000 && y==7000);
        b[4]=21000>>8; b[5]=21000&255;
        assert(!nvt_liuqin_contact(b,0,1800,2880,&x,&y) && y==21000);
        b[2]=18000>>8; b[3]=18000&255;
        assert(nvt_liuqin_contact(b,0,1800,2880,&x,&y)==-ERANGE);
        assert(nvt_liuqin_contact(b,10,1800,2880,&x,&y)==-EINVAL);
    } else if (!strcmp(argv[1], "firmware-error")) {
        for(int f=1;f<=3;f++) {
            setup();pen_transport=true; fail_stage=f;
            assert(nvt_boot_firmware_locked()==-EIO);
            assert(!ts->firmware_loaded && !bTouchIsAwake && stage==f);
            assert(ts->firmware_attempts==1);
        }
    } else if (!strcmp(argv[1], "firmware-success")) {
        pen_transport=true;
        assert(!nvt_boot_firmware_locked());
        assert(ts->firmware_loaded && bTouchIsAwake && stage==3);
        assert(!ts->consecutive_bad_packets);
        assert(!sleeps&&!pen_writes&&ts->firmware_attempts==1);
    } else if (!strcmp(argv[1], "pen-state")) {
        for(unsigned int flags=0;flags<8;flags++) {
            setup();pen_transport=true;
            ts->pen_bluetooth_connect=flags&1;ts->pen_charge_connect=flags&2;
            ts->game_mode_enable=flags&4;
            bool expected=flags==1;
            assert(!nvt_apply_pen_state_locked());
            assert(mailbox[2]==expected&&ts->pen_input_dev_enable==expected&&stage==2);
            assert(!nvt_apply_pen_state_locked()&&pen_writes==2&&stage==4);
        }
    } else if (!strcmp(argv[1], "pen-errors")) {
        for(int failure=1;failure<=2;failure++) {
            setup();pen_transport=true;fail_stage=failure;
            ts->pen_bluetooth_connect=true;
            assert(nvt_apply_pen_state_locked()==-EIO);
            assert(stage==failure&&!ts->pen_input_dev_enable);
            assert(!ts->firmware_loaded&&!bTouchIsAwake);
        }
    } else if (!strcmp(argv[1], "pen-panel-off")) {
        pen_transport=true;close_panel_on_sleep=true;
        assert(nvt_apply_pen_state_locked()==-EHOSTDOWN&&!stage&&!pen_writes);
        setup();ts->pen_support=false;
        assert(!nvt_apply_pen_state_locked()&&!stage&&!sleeps);
    } else if (!strcmp(argv[1], "pinctrl-error")) {
        ts->ts_pinctrl=ts; ts->pinctrl_state_active=ts; fail_stage=1;
        assert(nvt_boot_firmware_locked()==-EIO && stage==1);
        assert(!ts->firmware_loaded && !bTouchIsAwake);
    } else if (!strcmp(argv[1], "closed")) {
        ts->stopping=true; assert(nvt_boot_firmware_locked()==-EHOSTDOWN && !stage);
        setup(); ts->panel_on=false; assert(nvt_boot_firmware_locked()==-EHOSTDOWN && !stage);
        setup(); ts->fw_name=NULL; assert(nvt_boot_firmware_locked()==-ENODEV && !stage);
        setup(); ts->hw_crc=0; assert(nvt_boot_firmware_locked()==-EOPNOTSUPP && !stage);
    } else if (!strcmp(argv[1], "sram")) {
        for(unsigned int i=0;i<sizeof(expected_firmware);i++) expected_firmware[i]=(uint8_t)(i*7);
        assert(!nvt_write_sram(expected_firmware,0x100000,140000,17));
        assert(written==140000 && write_calls==3);
        setup(); assert(!nvt_write_sram(expected_firmware,0x100000,3,17));
        assert(written==3 && write_calls==1);
        setup(); fail_stage=1; assert(nvt_write_sram(expected_firmware,0x100000,3,17)==-EIO && !write_calls);
        setup(); fail_stage=2; assert(nvt_write_sram(expected_firmware,0x100000,3,17)==-EIO && write_calls==1);
    } else if (!strcmp(argv[1], "recovery-failure")) {
        static typeof(*ts->client_device) device={.irq=241};
        ts->client_device=&device;ts->irq_enabled=true;ts->lock.held=true;
        nvt_request_recovery(-EILSEQ);ts->lock.held=false;
        assert(!ts->irq_enabled && ts->recovery_pending && queue_calls==1);
        fail_stage=1;nvt_reinit_work_fn(NULL);
        assert(ts->recovery_attempts==1&&ts->recovery_pending&&!ts->irq_enabled&&queue_calls==2);
        stage=0;fail_stage=1;nvt_reinit_work_fn(NULL);
        assert(ts->recovery_attempts==2&&!ts->recovery_pending&&!ts->irq_enabled&&queue_calls==2);
        assert(!enable_calls&&!ts->lock.held&&!ts->control_lock.held&&sync_calls==2);
        ts->lock.held=true;nvt_request_recovery(-EILSEQ);ts->lock.held=false;
        assert(queue_calls==2&&!ts->irq_enabled);
    } else if (!strcmp(argv[1], "recovery-success-budget")) {
        pen_transport=true;expect_live_irq_mailbox=true;
        static typeof(*ts->client_device) device={.irq=241};
        ts->client_device=&device;ts->lock.held=true;
        nvt_request_recovery(-EILSEQ);ts->lock.held=false;
        nvt_reinit_work_fn(NULL);
        assert(ts->firmware_loaded&&ts->irq_enabled&&ts->recovery_attempts==1);
        stage=0;ts->lock.held=true;nvt_request_recovery(-EILSEQ);ts->lock.held=false;
        nvt_reinit_work_fn(NULL);
        assert(ts->firmware_loaded&&ts->irq_enabled&&ts->recovery_attempts==2);
        ts->lock.held=true;nvt_request_recovery(-EILSEQ);ts->lock.held=false;
        assert(!ts->firmware_loaded&&!ts->irq_enabled&&queue_calls==2);
        assert(nvt_start_touch()==-EILSEQ&&!ts->irq_enabled&&queue_calls==2);
    } else if (!strcmp(argv[1], "start-ready-gate")) {
        pen_transport=true;expect_live_irq_mailbox=true;
        static typeof(*ts->client_device) device={.irq=241};ts->client_device=&device;
        assert(!nvt_start_touch()&&ts->irq_enabled&&ts->firmware_loaded&&stage==5);
        assert(!nvt_start_touch()&&stage==5&&pen_writes==1);
        setup();pen_transport=true;ts->client_device=&device;fail_stage=3;
        assert(nvt_start_touch()==-EIO&&!ts->irq_enabled&&!ts->firmware_loaded);
        assert(ts->recovery_pending&&queue_calls==1);
        assert(nvt_start_touch()==-EAGAIN&&!ts->irq_enabled&&stage==3&&queue_calls==1);
    } else if (!strcmp(argv[1], "streak-confirm")) {
        u8 b[109]={0},streak=0;memset(b+1,0xfd,6);
        for(unsigned int n=1;n<11;n++)assert(!nvt_liuqin_reset_confirmed(b,&streak)&&streak==n);
        assert(nvt_liuqin_reset_confirmed(b,&streak)&&!streak);
        memset(b+1,0xfe,6);streak=10;assert(nvt_liuqin_reset_confirmed(b,&streak)&&!streak);
        streak=255;assert(nvt_liuqin_reset_confirmed(b,&streak)&&!streak);
    } else if (!strcmp(argv[1], "streak-clears")) {
        u8 b[109]={0},streak=0;memset(b+1,0xfd,6);
        for(unsigned int n=0;n<10;n++)assert(!nvt_liuqin_reset_confirmed(b,&streak));
        b[4]=0;assert(!nvt_liuqin_reset_confirmed(b,&streak)&&!streak);
        for(unsigned int i=1;i<7;i++)b[i]=i&1?0xfd:0xfe;
        assert(!nvt_liuqin_reset_confirmed(b,&streak)&&streak==1);
        memset(b+1,0x77,6);assert(!nvt_liuqin_reset_confirmed(b,&streak)&&!streak);
    } else if (!strcmp(argv[1], "reset-handler")) {
        u8 b[109]={0};memset(b+1,0xfd,6);ts->lock.held=true;
        ts->firmware_loaded=true;bTouchIsAwake=true;ts->irq_enabled=true;ts->firmware_attempts=2;
        for(unsigned int n=1;n<11;n++) {
            assert(nvt_handle_reset_report_locked(b,109));
            assert(ts->irq_enabled&&ts->firmware_loaded&&!queue_calls&&ts->consecutive_reset_packets==n);
        }
        b[81]=0x7b;assert(nvt_handle_reset_report_locked(b,109));
        assert(!ts->irq_enabled&&!ts->firmware_loaded&&queue_calls==1&&ts->reset_signature_packets==11);
        assert(ts->first_reset_report.valid&&ts->first_reset_report.data[80]==0);
        assert(ts->confirmed_reset_report.valid&&ts->confirmed_reset_report.data[80]==0x7b);
        assert(ts->recovery_reset_byte==0xfd&&!ts->consecutive_reset_packets);
        ts->lock.held=false;
    } else if (!strcmp(argv[1], "reset-handler-clear")) {
        u8 b[109]={0};ts->lock.held=true;ts->consecutive_reset_packets=10;
        assert(!nvt_handle_reset_report_locked(b,109)&&!ts->consecutive_reset_packets&&!queue_calls);
        ts->lock.held=false;
    } else if (!strcmp(argv[1], "post-irq-mailbox-error")) {
        static typeof(*ts->client_device) device={.irq=241};
        for(int f=4;f<=5;f++) {
            setup();pen_transport=true;expect_live_irq_mailbox=true;ts->client_device=&device;fail_stage=f;
            assert(nvt_start_touch()==-EIO&&!ts->irq_enabled&&!ts->firmware_loaded&&stage==f);
            assert(ts->recovery_pending&&queue_calls==1&&enable_calls==1);
        }
    } else if (!strcmp(argv[1], "post-irq-reset-race")) {
        static typeof(*ts->client_device) device={.irq=241};
        pen_transport=true;expect_live_irq_mailbox=true;reset_during_pen_sleep=true;ts->client_device=&device;
        assert(nvt_start_touch()==-EILSEQ&&!ts->irq_enabled&&!ts->firmware_loaded&&stage==3&&!pen_writes);
        assert(ts->recovery_pending&&queue_calls==1&&ts->reset_signature_packets==11);
        assert(!ts->control_lock.held&&!ts->lock.held);
    } else if (!strcmp(argv[1], "fe-idle")) {
        assert(!nvt_confirmed_reset_idle_locked(0xfd)&&!idle_writes&&!stage&&!sleeps);
        assert(!nvt_confirmed_reset_idle_locked(0xfe)&&idle_writes==1&&stage==1&&sleeps==1);
        setup();fail_stage=1;
        assert(nvt_confirmed_reset_idle_locked(0xfe)==-EIO&&idle_writes==1&&!sleeps);
        setup();ts->panel_on=false;assert(nvt_confirmed_reset_idle_locked(0xfe)==-EHOSTDOWN&&!stage);
        setup();ts->stopping=true;assert(nvt_confirmed_reset_idle_locked(0xfe)==-EHOSTDOWN&&!stage);
    } else if (!strcmp(argv[1], "fe-recovery")) {
        static typeof(*ts->client_device) device={.irq=241};
        pen_transport=true;expect_live_irq_mailbox=true;ts->client_device=&device;ts->recovery_reset_byte=0xfe;
        nvt_reinit_work_fn(NULL);
        assert(ts->recovery_attempts==1&&idle_writes==1&&ts->irq_enabled&&ts->firmware_loaded&&stage==6);
        setup();ts->client_device=&device;ts->recovery_reset_byte=0xfe;fail_stage=1;
        nvt_reinit_work_fn(NULL);
        assert(ts->recovery_attempts==1&&idle_writes==1&&!ts->irq_enabled&&!ts->firmware_attempts);
        assert(ts->recovery_pending&&queue_calls==1);
    } else if (!strcmp(argv[1], "reset-burst-budget")) {
        static typeof(*ts->client_device) device={.irq=241};u8 b[109]={0};memset(b+1,0xfd,6);
        ts->client_device=&device;pen_transport=true;ts->irq_enabled=true;ts->firmware_loaded=true;
        for(unsigned int cycle=0;cycle<3;cycle++) {
            ts->lock.held=true;
            for(unsigned int n=0;n<11;n++)assert(nvt_handle_reset_report_locked(b,109));
            ts->lock.held=false;
            if(cycle<2){stage=0;nvt_reinit_work_fn(NULL);assert(ts->irq_enabled);}
        }
        assert(ts->reset_signature_packets==33&&ts->recovery_attempts==2&&queue_calls==2);
        assert(!ts->irq_enabled&&!ts->firmware_loaded&&ts->confirmed_reset_report.valid);
    } else assert(!"unknown case");
    puts("ok"); return 0;
}
"""


class NT36532ProductionTests(NativeTest, unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        c = (TOUCH / "nt36xxx.c").read_text()
        fw = (TOUCH / "nt36xxx_fw_update.c").read_text()
        helper = without_includes((TOUCH / "nt36xxx_liuqin.h").read_text())
        body = production_function(c, "static int nvt_write_pen_state_locked(")
        body += production_function(c, "static int nvt_apply_pen_state_locked(")
        body += production_function(c, "static int nvt_boot_firmware_locked(")
        sram = production_function(fw, "static int32_t nvt_write_sram(")
        lifecycle = "".join(production_function(c, signature) for signature in (
            "static uint8_t nvt_wdt_fw_recovery(", "static void nvt_request_recovery(",
            "static bool nvt_handle_reset_report_locked(", "static int nvt_restore_pen_after_irq(",
            "static int nvt_confirmed_reset_idle_locked(", "int nvt_start_touch(",
            "static void nvt_reinit_work_fn("))
        # The SPI client is opaque to the data helpers; only IRQ control needs
        # its irq field in this mock. Keep the production bodies unchanged.
        lifecycle = lifecycle.replace("ts->client->irq", "ts->client_device->irq")
        cls.compile(SHIM.replace("/* NVT_PRODUCTION_HELPERS */", helper) + body + sram + lifecycle + CASES,
                    "liuqin-nvt-safety-")

    def test_panel_42_is_csot_and_36_is_tm(self): self.check("panel")
    def test_extent_normalizes_wire_units_without_double_scaling(self): self.check("extent")
    def test_reset_and_esd_signatures_are_not_contact_frames(self): self.check("signatures")
    def test_mixed_fd_fe_signature_matches_original_vendor_semantics(self): self.check("mixed-reset-signature")
    def test_first_anomalous_report_retains_all_108_bytes_across_recovery(self): self.check("report-snapshot")
    def test_report_snapshot_rejects_invalid_lengths_and_null_inputs(self): self.check("report-bounds")
    def test_recovery_budget_is_finite_and_honors_teardown(self): self.check("budget")
    def test_raw_contacts_have_no_half_screen_flip(self): self.check("coordinate")
    def test_download_handshake_and_page_errors_never_claim_ready(self): self.check("firmware-error")
    def test_only_complete_handshake_publishes_ready(self): self.check("firmware-success")
    def test_pen_mailbox_resends_actual_state_not_force_argument(self): self.check("pen-state")
    def test_pen_mailbox_transport_errors_do_not_publish_state(self): self.check("pen-errors")
    def test_pen_mailbox_stops_on_panel_off_without_faking_awake(self): self.check("pen-panel-off")
    def test_failed_cs_pin_restore_does_not_download(self): self.check("pinctrl-error")
    def test_panel_off_shutdown_and_unknown_firmware_are_closed(self): self.check("closed")
    def test_sram_transfer_advances_by_actual_bytes_and_propagates_errors(self): self.check("sram")
    def test_recovery_error_exhausts_two_attempts_without_reenabling_irq(self): self.check("recovery-failure")
    def test_success_does_not_reset_the_recovery_budget(self): self.check("recovery-success-budget")
    def test_start_respects_ready_pending_and_failed_handshake_states(self): self.check("start-ready-gate")
    def test_stock_reset_streak_confirms_at_exactly_eleven_and_cannot_overflow(self): self.check("streak-confirm")
    def test_intervening_report_clears_reset_streak_including_mixed_signature(self): self.check("streak-clears")
    def test_reset_reports_are_non_events_and_confirmed_fault_keeps_first_and_last(self): self.check("reset-handler")
    def test_non_reset_report_is_not_consumed_by_reset_handler(self): self.check("reset-handler-clear")
    def test_failed_mailbox_after_irq_start_rolls_back_and_never_claims_success(self): self.check("post-irq-mailbox-error")
    def test_reset_during_pen_delay_is_observed_without_deadlock_or_mailbox_write(self): self.check("post-irq-reset-race")
    def test_only_confirmed_fe_uses_checked_aa_idle_with_panel_off_guards(self): self.check("fe-idle")
    def test_fe_recovery_failure_stops_before_firmware_download(self): self.check("fe-recovery")
    def test_three_confirmed_bursts_exhaust_two_recoveries_and_stop(self): self.check("reset-burst-budget")


class NT36532StaticSafetyTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.c = (TOUCH / "nt36xxx.c").read_text()
        cls.fw = (TOUCH / "nt36xxx_fw_update.c").read_text()

    def test_irq_is_created_masked(self):
        body = production_function(self.c, "static int32_t nvt_ts_probe(")
        self.assertIn("IRQF_NO_AUTOEN", body)
        self.assertNotIn("nvt_irq_enable(true)", body)
        self.assertIn("ts->panel_on = false;", body)

    def test_control_workers_drain_irq_before_spi_lock(self):
        for signature in ("int nvt_start_touch(", "static void nvt_reinit_work_fn("):
            body = production_function(self.c, signature)
            self.assertLess(body.index("synchronize_irq("), body.index("mutex_lock(&ts->lock)"))

    def test_irq_recovery_masks_without_waiting_for_itself(self):
        body = production_function(self.c, "static void nvt_request_recovery(")
        self.assertIn("nvt_mask_irq_nosync()", body)
        self.assertNotIn("disable_irq(", body)
        self.assertNotIn("nvt_update_firmware(", body)
        self.assertIn("nvt_liuqin_recovery_allowed", body)

    def test_contact_irq_does_not_promote_itself_to_fifo99(self):
        body = production_function(self.c, "static irqreturn_t nvt_ts_work_func(")
        self.assertNotIn("sched_setscheduler", body)
        self.assertNotIn("nvt_read_fw_history", body)
        self.assertIn("nvt_set_page(ts->mmap->EVENT_BUF_ADDR)", body)

    def test_no_post_panel_engineering_reset(self):
        for signature in ("static int nvt_boot_firmware_locked(",
                          "static void nvt_reinit_work_fn(",
                          "static int32_t __maybe_unused nvt_ts_resume("):
            body = production_function(self.c, signature)
            self.assertNotIn("nvt_eng_reset(", body)
            self.assertNotIn("nvt_ts_check_chip_ver_trim_loop(", body)
        self.assertNotIn("nvt_eng_reset(", production_function(self.fw, "void Boot_Update_Firmware("))

    def test_resume_is_post_commit_and_preserves_portrait_default(self):
        body = production_function(self.c, "static void nvt_panel_event_callback(")
        self.assertIn("notification->notif_data.early_trigger", body)
        self.assertIn("static int nvt_transform = 0;", self.c)
        self.assertNotIn("nvt_last_reinit", self.c)

    def test_boot_uses_stock_mailbox_not_diagnostic_status_clear(self):
        body = production_function(self.c, "static int nvt_boot_firmware_locked(")
        self.assertNotIn("nvt_clear_fw_status(", body)
        self.assertLess(body.index("nvt_check_fw_reset_state(RESET_STATE_REK)"),
                        body.index("ts->firmware_loaded = true"))
        mailbox = production_function(self.c, "static int nvt_write_pen_state_locked(")
        self.assertIn("EVENT_MAP_HOST_CMD, 0x7B, 0", mailbox)
        self.assertIn("nvt_liuqin_pen_enabled", mailbox)

    def test_cached_report_reads_do_not_issue_spi_or_recovery(self):
        body = production_function(self.c, "static ssize_t bringup_reports_show(")
        for call in ("CTP_SPI_", "nvt_set_page(", "nvt_update_firmware(", "nvt_request_recovery("):
            self.assertNotIn(call, body)
        self.assertIn("mutex_lock(&data->lock)", body)
        self.assertIn("min_t(unsigned int, bad.length, 64)", body)
        self.assertIn("%*phN%*phN", body)
        for signature in ("static void nvt_ts_remove(", "static void nvt_ts_shutdown("):
            self.assertIn("&dev_attr_bringup_reports", production_function(self.c, signature))

    def test_irq_retains_first_fault_without_changing_report_length(self):
        body = production_function(self.c, "static irqreturn_t nvt_ts_work_func(")
        self.assertIn("CTP_SPI_READ(ts->client, point_data, report_length)", body)
        self.assertIn("&ts->first_bad_report", body)
        self.assertIn("nvt_handle_reset_report_locked", body)
        self.assertIn("&ts->first_reset_report", production_function(self.c, "static bool nvt_handle_reset_report_locked("))
        self.assertIn("#define POINT_DATA_LEN 108", (TOUCH / "nt36xxx.h").read_text())

    def test_stock_rek_allows_report_reception_without_nonstock_a3_gate(self):
        body = production_function(self.c, "static int nvt_boot_firmware_locked(")
        self.assertIn("nvt_check_fw_reset_state(RESET_STATE_REK)", body)
        self.assertNotIn("nvt_check_fw_reset_state(RESET_STATE_NORMAL_RUN)", body)
        self.assertNotIn("nvt_apply_pen_state_locked()", body)
        self.assertNotIn("nvt_irq_enable(true)", body)

    def test_post_irq_pen_delay_releases_spi_mutex_but_serializes_mailbox(self):
        for signature in ("int nvt_start_touch(", "static void nvt_reinit_work_fn("):
            body = production_function(self.c, signature)
            self.assertLess(body.index("nvt_irq_enable(true)"), body.index("nvt_restore_pen_after_irq()"))
        body = production_function(self.c, "static int nvt_restore_pen_after_irq(")
        self.assertLess(body.index("msleep(35)"), body.index("mutex_lock(&ts->lock)"))
        self.assertLess(body.index("mutex_lock(&ts->lock)"), body.index("nvt_write_pen_state_locked()"))
        self.assertIn("nvt_request_recovery(ret)", body)

    def test_reset_report_skips_checksum_parser_before_contacts(self):
        body = production_function(self.c, "static irqreturn_t nvt_ts_work_func(")
        first = body.index("nvt_handle_reset_report_locked")
        self.assertLess(first, body.index("nvt_ts_point_data_checksum"))
        self.assertIn("goto XFER_ERROR;", body[first:body.index("#endif", first)])
        self.assertIn("&ts->confirmed_reset_report", production_function(self.c, "static bool nvt_handle_reset_report_locked("))


class NT36532ResetPollTests(NativeTest, unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        body = production_function((TOUCH / "nt36xxx.c").read_text(),
                                   "int32_t nvt_check_fw_reset_state(")
        shim = r"""
#include <assert.h>
#include <stdint.h>
#include <stdio.h>
#include <string.h>
#include <errno.h>
#define NVT_ERR(...) ((void)0)
#define unlikely(value) (value)
#define RESET_STATE_INIT 0xa0
#define RESET_STATE_REK 0xa1
#define RESET_STATE_NORMAL_RUN 0xa3
#define RESET_STATE_MAX 0xaf
#define EVENT_MAP_RESET_COMPLETE 0x60
typedef unsigned int RST_COMPLETE_STATE;
struct {unsigned int EVENT_BUF_ADDR;} map={0x125800};
struct mock {typeof(map) *mmap;void *client;uint8_t last_reset_state[5];};
static struct mock context={.mmap=&map},*ts=&context;
static unsigned int reads,sleeps;static int page_error,read_error,mode;
static int nvt_set_page(unsigned int addr){assert(addr==0x125860);return page_error;}
static int CTP_SPI_READ(void *client,uint8_t *b,unsigned int len){
    assert(client==ts->client&&len==6&&b[0]==0x60);reads++;
    if(read_error)return read_error;
    b[1]=mode==0?(reads<4?0xa1:0xa3):mode==1?0xa1:0xff;
    b[2]=0x62;b[3]=0;b[4]=0x32;b[5]=0x20;return 0;
}
static void usleep_range(unsigned int lo,unsigned int hi){
    assert(lo==10000&&hi==10000);sleeps++;
}
"""
        cases = r"""
int main(int argc,char **argv){
    assert(argc==2);
    if(!strcmp(argv[1],"transition")){
        assert(!nvt_check_fw_reset_state(RESET_STATE_NORMAL_RUN));
        assert(reads==4&&sleeps==3&&ts->last_reset_state[0]==0xa3);
    }else if(!strcmp(argv[1],"stuck")){
        mode=1;assert(nvt_check_fw_reset_state(RESET_STATE_NORMAL_RUN)<0);
        assert(reads==51&&sleeps==50&&ts->last_reset_state[0]==0xa1);
    }else if(!strcmp(argv[1],"corrupt")){
        mode=2;assert(nvt_check_fw_reset_state(RESET_STATE_NORMAL_RUN)<0);
        assert(reads==51&&sleeps==50&&ts->last_reset_state[0]==0xff);
    }else if(!strcmp(argv[1],"transport")){
        page_error=-EIO;assert(nvt_check_fw_reset_state(RESET_STATE_NORMAL_RUN)==-EIO&&!reads);
        page_error=0;read_error=-EIO;
        assert(nvt_check_fw_reset_state(RESET_STATE_NORMAL_RUN)==-EIO&&reads==1&&!sleeps);
        assert(!ts->last_reset_state[0]);
    }else assert(!"unknown case");
    puts("ok");return 0;
}
"""
        cls.compile(shim + body + cases, "liuqin-nvt-normal-poll-")

    def test_real_normal_state_transition_never_promotes_a1(self): self.check("transition")
    def test_stuck_rek_state_has_a_finite_half_second_poll_budget(self): self.check("stuck")
    def test_corrupt_reset_state_is_not_normal_scan_ready(self): self.check("corrupt")
    def test_state_poll_transport_failure_propagates_without_fake_cache(self): self.check("transport")


if __name__ == "__main__":
    unittest.main()
