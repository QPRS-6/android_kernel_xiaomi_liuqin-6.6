// SPDX-License-Identifier: GPL-2.0-only
/*
 * Copyright (c) 2016-2021, The Linux Foundation. All rights reserved.
 * Copyright (c) Qualcomm Technologies, Inc. and/or its subsidiaries.
 */

/*
 * Bluetooth Power Switch Module
 * controls power to external Bluetooth device
 * with interface to power management device
 */

#include <linux/init.h>
#include <linux/module.h>
#include <linux/kernel.h>
#include <linux/platform_device.h>
#include <linux/rfkill.h>
#include <linux/gpio.h>
#include <linux/of_gpio.h>
#include <linux/of.h>
#include <linux/delay.h>
#include <linux/slab.h>
#include <linux/regulator/consumer.h>
#include <linux/clk.h>
#include <linux/uaccess.h>
#include <linux/of_device.h>
#include <linux/mutex.h>
#ifdef CONFIG_MSM_BT_OOBS
#include <linux/sched.h>
#include <linux/sched/task.h>
#include <linux/sched/signal.h>
#endif
#include <soc/qcom/cmd-db.h>
#include "btpower.h"
#if (defined CONFIG_BT_SLIM)
#include "btfm_slim.h"
#endif
#include <linux/fs.h>
//#include <linux/cnss_utils.h>

#define PWR_SRC_NOT_AVAILABLE -2
#define DEFAULT_INVALID_VALUE -1
#define PWR_SRC_INIT_STATE_IDX 0
#define BTPOWER_MBOX_MSG_MAX_LEN 64
#define BTPOWER_MBOX_TIMEOUT_MS 1000
#define XO_CLK_RETRY_COUNT_MAX 5
/**
 * enum btpower_vreg_param: Voltage regulator TCS param
 * @BTPOWER_VREG_VOLTAGE: Provides voltage level to be configured in TCS
 * @BTPOWER_VREG_MODE: Regulator mode
 * @BTPOWER_VREG_TCS_ENABLE: Set Voltage regulator enable config in TCS
 */
enum btpower_vreg_param {
	BTPOWER_VREG_VOLTAGE,
	BTPOWER_VREG_MODE,
	BTPOWER_VREG_ENABLE,
};

/**
 * enum btpower_tcs_seq: TCS sequence ID for trigger
 * BTPOWER_TCS_UP_SEQ: TCS Sequence based on up trigger / Wake TCS
 * BTPOWER_TCS_DOWN_SEQ: TCS Sequence based on down trigger / Sleep TCS
 * BTPOWER_TCS_ALL_SEQ: Update for both up and down triggers
 */
enum btpower_tcs_seq {
	BTPOWER_TCS_UP_SEQ,
	BTPOWER_TCS_DOWN_SEQ,
	BTPOWER_TCS_ALL_SEQ,
};

enum power_src_pos {
	BT_RESET_GPIO = PWR_SRC_INIT_STATE_IDX,
	BT_SW_CTRL_GPIO,
	BT_VDD_AON_LDO,
	BT_VDD_DIG_LDO,
	BT_VDD_RFA1_LDO,
	BT_VDD_RFA2_LDO,
	BT_VDD_ASD_LDO,
	BT_VDD_XTAL_LDO,
	BT_VDD_PA_LDO,
	BT_VDD_CORE_LDO,
	BT_VDD_IO_LDO,
	BT_VDD_LDO,
	BT_VDD_RFA_0p8,
	BT_VDD_RFACMN,
	// these indexes GPIOs/regs value are fetched during crash.
	BT_RESET_GPIO_CURRENT,
	BT_SW_CTRL_GPIO_CURRENT,
	BT_VDD_AON_LDO_CURRENT,
	BT_VDD_DIG_LDO_CURRENT,
	BT_VDD_RFA1_LDO_CURRENT,
	BT_VDD_RFA2_LDO_CURRENT,
	BT_VDD_ASD_LDO_CURRENT,
	BT_VDD_XTAL_LDO_CURRENT,
	BT_VDD_PA_LDO_CURRENT,
	BT_VDD_CORE_LDO_CURRENT,
	BT_VDD_IO_LDO_CURRENT,
	BT_VDD_LDO_CURRENT,
	BT_VDD_RFA_0p8_CURRENT,
	BT_VDD_RFACMN_CURRENT,
	BT_VDD_IPA_2p2,
	BT_VDD_IPA_2p2_CURRENT,
	/* The below bucks are voted for HW WAR on some platform which supports
	 * WNC39xx.
	 */
	BT_VDD_SMPS,
	BT_VDD_SMPS_CURRENT,
	/* New entries need to be added before PWR_SRC_SIZE.
	 * Its hold the max size of power sources states.
	 */
	BT_POWER_SRC_SIZE,
};

// Regulator structure for WCN399x BT SoC series
static struct bt_power bt_vreg_info_wcn399x = {
	.compatible = "qcom,wcn3990",
	.vregs = (struct bt_power_vreg_data []) {
		{NULL, "qcom,bt-vdd-smps", 984000,  984000, 0, false, false,
			{BT_VDD_SMPS, BT_VDD_SMPS_CURRENT}},
		{NULL, "qcom,bt-vdd-io",   1700000, 1900000, 0, false, false,
			{BT_VDD_IO_LDO, BT_VDD_IO_LDO_CURRENT}},
		{NULL, "qcom,bt-vdd-core", 1304000, 1304000, 0, false, false,
			{BT_VDD_CORE_LDO, BT_VDD_CORE_LDO_CURRENT}},
		{NULL, "qcom,bt-vdd-pa",   3000000, 3312000, 0, false, false,
			{BT_VDD_PA_LDO, BT_VDD_PA_LDO_CURRENT}},
		{NULL, "qcom,bt-vdd-xtal", 1700000, 1900000, 0, false, false,
			{BT_VDD_XTAL_LDO, BT_VDD_XTAL_LDO_CURRENT}},
	},
	.num_vregs = 5,
};

/* Original liuqin QCA6490 supplies; the live DT overrides voltage limits.
 * Do not substitute WCN3990 rails or copy another device's power settings.
 */
static struct bt_power_vreg_data bt_vregs_info_qca6490[] = {
	{NULL, "qcom,bt-vdd-io", 1800000, 1800000, 0, false, true,
		{BT_VDD_IO_LDO, BT_VDD_IO_LDO_CURRENT}},
	{NULL, "qcom,bt-vdd-aon", 966000, 966000, 0, false, true,
		{BT_VDD_AON_LDO, BT_VDD_AON_LDO_CURRENT}},
	{NULL, "qcom,bt-vdd-rfacmn", 950000, 950000, 0, false, true,
		{BT_VDD_RFACMN, BT_VDD_RFACMN_CURRENT}},
	{NULL, "qcom,bt-vdd-dig", 966000, 966000, 0, false, true,
		{BT_VDD_DIG_LDO, BT_VDD_DIG_LDO_CURRENT}},
	{NULL, "qcom,bt-vdd-rfa-0p8", 950000, 952000, 0, false, true,
		{BT_VDD_RFA_0p8, BT_VDD_RFA_0p8_CURRENT}},
	{NULL, "qcom,bt-vdd-rfa1", 1900000, 1900000, 0, false, true,
		{BT_VDD_RFA1_LDO, BT_VDD_RFA1_LDO_CURRENT}},
	{NULL, "qcom,bt-vdd-rfa2", 1900000, 1900000, 0, false, true,
		{BT_VDD_RFA2_LDO, BT_VDD_RFA2_LDO_CURRENT}},
	{NULL, "qcom,bt-vdd-asd", 2800000, 2800000, 0, false, true,
		{BT_VDD_ASD_LDO, BT_VDD_ASD_LDO_CURRENT}},
	{NULL, "qcom,bt-vdd-ipa-2p2", 2200000, 2210000, 0, false, true,
		{BT_VDD_IPA_2p2, BT_VDD_IPA_2p2_CURRENT}},
};

static struct bt_power bt_vreg_info_qca6490 = {
	.compatible = "qcom,qca6490",
	.vregs = bt_vregs_info_qca6490,
	.num_vregs = ARRAY_SIZE(bt_vregs_info_qca6490),
};

static const struct of_device_id bt_power_match_table[] = {
	{	.compatible = "qcom,wcn3990", .data = &bt_vreg_info_wcn399x},
	{	.compatible = "qcom,qca6490", .data = &bt_vreg_info_qca6490},
	{},
};
MODULE_DEVICE_TABLE(of, bt_power_match_table);

static int bt_power_vreg_set(enum bt_power_modes mode);
static int btpower_enable_ipa_vreg(struct btpower_platform_data *pdata);
static void bt_power_teardown_finish_locked(void);

static int bt_power_src_status[BT_POWER_SRC_SIZE];
static struct btpower_platform_data *bt_power_pdata;
static bool previous;
static int pwr_state;
static struct class *bt_class;
static int bt_major;
static int soc_id;
static bool probe_finished;
static DEFINE_MUTEX(bt_power_lock);

#ifdef CONFIG_MSM_BT_OOBS
static void btpower_uart_transport_locked(struct btpower_platform_data *drvdata,
					  bool locked)
{
	pr_debug("%s: %s\n", __func__, (locked ? "busy" : "idle"));
}

static void btpower_observer_clear(struct btpower_platform_data *pdata,
				   struct file *file)
{
	struct task_struct *old = NULL;
	unsigned long flags;

	spin_lock_irqsave(&pdata->obs_lock, flags);
	if (!file || pdata->reffilp_obs == file) {
		old = pdata->reftask_obs;
		pdata->reftask_obs = NULL;
		pdata->reffilp_obs = NULL;
	}
	spin_unlock_irqrestore(&pdata->obs_lock, flags);
	if (old)
		put_task_struct(old);
}

static int btpower_observer_set(struct btpower_platform_data *pdata,
				  struct file *file)
{
	struct task_struct *task, *old;
	unsigned long flags;

	if (!file)
		return -EINVAL;
	task = get_task_struct(current);
	spin_lock_irqsave(&pdata->obs_lock, flags);
	old = pdata->reftask_obs;
	pdata->reftask_obs = task;
	/* Identity only: the VFS holds file during ioctl, and .release clears
	 * this token before freeing it. Taking get_file here would prevent
	 * the final release and create a reference cycle.
	 */
	pdata->reffilp_obs = file;
	spin_unlock_irqrestore(&pdata->obs_lock, flags);
	if (old)
		put_task_struct(old);
	return 0;
}

static irqreturn_t btpower_host_wake_isr(int irq, void *data)
{
	struct btpower_platform_data *drvdata = data;
	struct task_struct *task;
	unsigned long flags;
	int host_waking = gpio_get_value(drvdata->bt_gpio_host_wake);
	struct kernel_siginfo siginfo;
	int rc = 0;

	pr_debug("%s: bt-hostwake-gpio(%d) IRQ(%d) value(%d)\n", __func__,
		drvdata->bt_gpio_host_wake, drvdata->irq, host_waking);

	spin_lock_irqsave(&drvdata->obs_lock, flags);
	task = drvdata->reftask_obs;
	if (!task || !pid_alive(task) || READ_ONCE(task->exit_state) ||
	    (READ_ONCE(task->flags) & PF_EXITING)) {
		pr_info("%s: ignore BT-HOSTWAKE IRQ\n", __func__);
		spin_unlock_irqrestore(&drvdata->obs_lock, flags);
		return IRQ_HANDLED;
	}

	// Sending signal to HAL layer
	memset(&siginfo, 0, sizeof(siginfo));
	siginfo.si_signo = SIGIO;
	siginfo.si_code = SI_QUEUE;
	siginfo.si_int = host_waking;
	/* Keep obs_lock through send: replacement/release must not return
	 * while a notification to the old registration is still in flight.
	 * send_sig_info handles an exit racing the liveness check with ESRCH.
	 */
	rc = send_sig_info(siginfo.si_signo, &siginfo, task);
	if (rc < 0) {
		pr_err("%s: failed (%d) to send SIG to HAL(%d)\n", __func__,
			rc, task->pid);
	}
	spin_unlock_irqrestore(&drvdata->obs_lock, flags);
	return IRQ_HANDLED;
}
#endif

static int bt_vreg_enable(struct bt_power_vreg_data *vreg)
{
	int rc = 0;
	bool voltage_set = false;
	int err;

	if (!vreg || !vreg->reg)
		return 0; /* Do not vote a supply absent from the matched DT. */
	if (IS_ERR(vreg->reg))
		return PTR_ERR(vreg->reg);
	if (vreg->disable_uncertain)
		return vreg->disable_error;
	/* Retention releases votes, not the enable reference. Restore the
	 * voltage/load on wake even when the regulator is already enabled.
	 */
	if (vreg->min_vol && vreg->max_vol) {
		rc = regulator_set_voltage(vreg->reg, vreg->min_vol, vreg->max_vol);
		if (rc < 0)
			return rc;
		voltage_set = true;
		vreg->voltage_voted = true;
	}
	if (vreg->load_curr >= 0) {
		rc = regulator_set_load(vreg->reg, vreg->load_curr);
		if (rc < 0)
			goto undo_voltage;
		vreg->load_voted = vreg->load_curr > 0;
	}
	if (vreg->is_enabled) {
		vreg->is_retention = false;
		return 0;
	}
	rc = regulator_enable(vreg->reg);
	if (rc < 0) {
		if (vreg->load_curr >= 0) {
			err = regulator_set_load(vreg->reg, 0);
			if (err < 0)
				pr_err("%s: load rollback(%s) failed rc=%d\n",
				       __func__, vreg->name, err);
			else
				vreg->load_voted = false;
		}
		goto undo_voltage;
	}
	vreg->is_enabled = true;
	vreg->is_retention = false;
	return 0;

undo_voltage:
	if (voltage_set) {
		err = regulator_set_voltage(vreg->reg,
			vreg->is_enabled && !vreg->is_retention ? vreg->min_vol : 0,
			vreg->max_vol);
		if (err < 0)
			pr_err("%s: voltage rollback(%s) failed rc=%d\n",
			       __func__, vreg->name, err);
		else
			vreg->voltage_voted = vreg->is_enabled && !vreg->is_retention;
	}
	return rc;
}

static int bt_vreg_enable_retention(struct bt_power_vreg_data *vreg)
{
	int rc = 0;
	int err;

	if (!vreg || !vreg->reg)
		return rc;
	if (IS_ERR(vreg->reg))
		return PTR_ERR(vreg->reg);
	if (vreg->disable_uncertain)
		return vreg->disable_error;

	pr_debug("%s: enable_retention for : %s\n", __func__, vreg->name);

	if ((vreg->is_enabled) && (vreg->is_retention_supp)) {
		if ((vreg->min_vol != 0) && (vreg->max_vol != 0)) {
			/* Set the min voltage to 0 */
			rc = regulator_set_voltage(vreg->reg, 0, vreg->max_vol);
			if (rc < 0) {
				pr_err("%s: regulator_set_voltage(%s) failed rc=%d\n",
				__func__, vreg->name, rc);
				goto out;
			}
			vreg->voltage_voted = false;
		}
		if (vreg->load_curr >= 0) {
			rc = regulator_set_load(vreg->reg, 0);
			if (rc < 0) {
				pr_err("%s: regulator_set_load(%s) failed rc=%d\n",
				__func__, vreg->name, rc);
				if (vreg->min_vol && vreg->max_vol) {
					err = regulator_set_voltage(vreg->reg,
						vreg->is_retention ? 0 : vreg->min_vol,
						vreg->max_vol);
					if (err < 0)
						pr_err("%s: retention rollback(%s) failed rc=%d\n",
						       __func__, vreg->name, err);
					else
						vreg->voltage_voted = !vreg->is_retention;
				}
				goto out;
			}
			vreg->load_voted = false;
		}
		vreg->is_retention = true;
	}
out:
	return rc;
}

static int bt_vreg_disable(struct bt_power_vreg_data *vreg)
{
	int rc = 0, err;

	if (!vreg || !vreg->reg)
		return rc;
	if (IS_ERR(vreg->reg))
		return PTR_ERR(vreg->reg);
	if (vreg->disable_uncertain)
		return vreg->disable_error;

	pr_debug("%s for : %s\n", __func__, vreg->name);

	if (vreg->is_enabled) {
		rc = regulator_disable(vreg->reg);
		if (rc < 0) {
			pr_err("%s, regulator_disable(%s) failed. rc=%d\n",
					__func__, vreg->name, rc);
			/* 6.6 can fail before or after consumer enable_count is
			 * decremented. No public API reveals which. Never retry
			 * disable/enable or put this potentially live reference.
			 */
			vreg->disable_uncertain = true;
			vreg->disable_error = rc;
			goto out;
		}
		vreg->is_enabled = false;
		vreg->is_retention = false;
	}
	/* Undo votes installed before an enable failure too. Attempt both
	 * cleanups and preserve the first error, not a later success.
	 */
	if (vreg->voltage_voted) {
		rc = regulator_set_voltage(vreg->reg, 0, vreg->max_vol);
		if (!rc)
			vreg->voltage_voted = false;
	}
	if (vreg->load_voted) {
		err = regulator_set_load(vreg->reg, 0);
		if (!err)
			vreg->load_voted = false;
		if (!rc)
			rc = err;
	}
out:
	return rc;
}

static int bt_clk_enable(struct bt_power_clk_data *clk)
{
	int rc = 0;

	if (!clk || IS_ERR_OR_NULL(clk->clk))
		return -EINVAL;

	pr_info("%s: %s\n", __func__, clk->name);

	if (clk->is_enabled)
		return 0;

	rc = clk_prepare_enable(clk->clk);
	if (rc) {
		pr_err("%s: failed to enable %s, rc(%d)\n",
				__func__, clk->name, rc);
		return rc;
	}

	clk->is_enabled = true;
	return rc;
}

static int bt_clk_disable(struct bt_power_clk_data *clk)
{
	int rc = 0;

	if (!clk || IS_ERR_OR_NULL(clk->clk))
		return -EINVAL;

	pr_debug("%s: %s\n", __func__, clk->name);

	if (!clk->is_enabled)
		return 0;
	clk_disable_unprepare(clk->clk);

	clk->is_enabled = false;
	return rc;
}

static int btpower_set_xo_clk_gpio_state(bool enable)
{
	int xo_clk_gpio =  bt_power_pdata->xo_gpio_clk;
	int retry = 0;
	int rc = 0;

	if (xo_clk_gpio < 0)
		return 0;

retry_gpio_req:
	if (!bt_power_pdata->xo_gpio_requested) {
		rc = gpio_request(xo_clk_gpio, "bt_xo_clk_gpio");
		if (!rc)
			bt_power_pdata->xo_gpio_requested = true;
	}
	if (rc) {
		if (retry++ < XO_CLK_RETRY_COUNT_MAX) {
			/* wait for ~(10 - 20) ms */
			usleep_range(10000, 20000);
			goto retry_gpio_req;
		}
	}

	if (rc) {
		pr_err("%s: unable to request XO clk gpio %d (%d)\n",
			__func__, xo_clk_gpio, rc);
		return rc;
	}

	if (enable) {
		/* Direction failure may have partly asserted the line. Retain
		 * the request until an explicit deassert succeeds.
		 */
		bt_power_pdata->xo_gpio_asserted = true;
		rc = gpio_direction_output(xo_clk_gpio, 1);
		/*XO CLK must be asserted for some time before BT_EN */
		usleep_range(100, 200);
	} else {
		/* Assert XO CLK ~(2-5)ms before off for valid latch in HW */
		usleep_range(4000, 6000);
		rc = gpio_direction_output(xo_clk_gpio, 0);
	}

	if (!rc) {
		bt_power_pdata->xo_gpio_asserted = enable;
		pr_info("%s:gpio(%d) success\n", __func__, xo_clk_gpio);
	}

	if (!rc) {
		gpio_free(xo_clk_gpio);
		bt_power_pdata->xo_gpio_requested = false;
	}
	return rc;
}

#ifdef CONFIG_MSM_BT_OOBS
static int bt_configure_wakeup_gpios(int on)
{
	int bt_gpio_dev_wake = bt_power_pdata->bt_gpio_dev_wake;
	int bt_host_wake_gpio = bt_power_pdata->bt_gpio_host_wake;
	int rc;

	if (on) {
		if (gpio_is_valid(bt_gpio_dev_wake)) {
			gpio_set_value(bt_gpio_dev_wake, 1);
			pr_debug("%s: BT-ON asserting BT_WAKE(%d)\n", __func__,
				 bt_gpio_dev_wake);
		}

		if (gpio_is_valid(bt_host_wake_gpio)) {
			if (bt_power_pdata->host_wake_irq_requested)
				return 0;
			bt_power_pdata->irq = gpio_to_irq(bt_host_wake_gpio);
			if (bt_power_pdata->irq < 0)
				return bt_power_pdata->irq;
			pr_debug("%s: BT-ON bt-host_wake-gpio(%d) IRQ(%d)\n",
				__func__, bt_host_wake_gpio, bt_power_pdata->irq);
			rc = request_irq(bt_power_pdata->irq,
					 btpower_host_wake_isr,
					 IRQF_TRIGGER_FALLING |
					 IRQF_TRIGGER_RISING,
					 "btpower_hostwake_isr", bt_power_pdata);
			if (rc) {
				pr_err("%s: unable to request IRQ %d (%d)\n",
				__func__, bt_host_wake_gpio, rc);
				return rc;
			}
			bt_power_pdata->host_wake_irq_requested = true;
		}
	} else {
		if (bt_power_pdata->host_wake_irq_requested) {
			pr_debug("%s: BT-OFF bt-hostwake-gpio(%d) IRQ(%d) value(%d)\n",
				 __func__, bt_host_wake_gpio, bt_power_pdata->irq,
				 gpio_get_value(bt_host_wake_gpio));
			free_irq(bt_power_pdata->irq, bt_power_pdata);
			bt_power_pdata->host_wake_irq_requested = false;
		}

		if (gpio_is_valid(bt_gpio_dev_wake))
			gpio_set_value(bt_gpio_dev_wake, 0);
	}
	return 0;
}
#endif

static int bt_configure_gpios(int on)
{
	int rc = 0;
	int bt_reset_gpio = bt_power_pdata->bt_gpio_sys_rst;
	int wl_reset_gpio = bt_power_pdata->wl_gpio_sys_rst;
	int bt_sw_ctrl_gpio  =  bt_power_pdata->bt_gpio_sw_ctrl;
	int bt_debug_gpio  =  bt_power_pdata->bt_gpio_debug;
	int assert_dbg_gpio = 0;

	if (on) {
		if (!bt_power_pdata->reset_gpio_requested) {
			rc = gpio_request(bt_reset_gpio, "bt_sys_rst_n");
			if (rc) {
				pr_err("%s: unable to request gpio %d (%d)\n",
						__func__, bt_reset_gpio, rc);
				return rc;
			}
			bt_power_pdata->reset_gpio_requested = true;
		}

		pr_info("BTON:Turn Bt OFF asserting BT_EN to low\n");
		pr_info("bt-reset-gpio(%d) value(%d)\n", bt_reset_gpio,
			gpio_get_value(bt_reset_gpio));
		rc = gpio_direction_output(bt_reset_gpio, 0);
		if (rc) {
			pr_err("%s: Unable to set direction\n", __func__);
			return rc;
		}
		bt_power_src_status[BT_RESET_GPIO] =
			gpio_get_value(bt_reset_gpio);
		msleep(50);
		pr_info("BTON:Turn Bt OFF post asserting BT_EN to low\n");
		pr_info("bt-reset-gpio(%d) value(%d)\n", bt_reset_gpio,
			gpio_get_value(bt_reset_gpio));

		if (bt_sw_ctrl_gpio >= 0) {
			bt_power_src_status[BT_SW_CTRL_GPIO] =
			gpio_get_value(bt_sw_ctrl_gpio);
			pr_info("BTON:Turn Bt OFF bt-sw-ctrl-gpio(%d) value(%d)\n",
				bt_sw_ctrl_gpio,
				bt_power_src_status[BT_SW_CTRL_GPIO]);
		}
		if (wl_reset_gpio >= 0)
			pr_info("BTON:Turn Bt ON wl-reset-gpio(%d) value(%d)\n",
				wl_reset_gpio, gpio_get_value(wl_reset_gpio));

		if ((wl_reset_gpio < 0) ||
			((wl_reset_gpio >= 0) && gpio_get_value(wl_reset_gpio))) {

			rc = btpower_set_xo_clk_gpio_state(true);
			if (rc)
				return rc;
			pr_info("BTON: WLAN ON Asserting BT_EN to high\n");
			rc = gpio_direction_output(bt_reset_gpio, 1);
			if (rc) {
				pr_err("%s: Unable to set direction\n", __func__);
				return rc;
			}
			bt_power_src_status[BT_RESET_GPIO] =
				gpio_get_value(bt_reset_gpio);
			rc = btpower_set_xo_clk_gpio_state(false);
			if (rc)
				return rc;
		}
		if ((wl_reset_gpio >= 0) && (gpio_get_value(wl_reset_gpio) == 0)) {
			if (gpio_get_value(bt_reset_gpio)) {
				pr_info("BTON: WLAN OFF and BT ON are too close\n");
				pr_info("reset BT_EN, enable it after delay\n");
				rc = gpio_direction_output(bt_reset_gpio, 0);
				if (rc) {
					pr_err("%s: Unable to set direction\n",
						 __func__);
					return rc;
				}
				bt_power_src_status[BT_RESET_GPIO] =
					gpio_get_value(bt_reset_gpio);
			}
			pr_info("BTON: WLAN OFF waiting for 100ms delay\n");
			pr_info("for AON output to fully discharge\n");
			msleep(100);
			pr_info("BTON: WLAN OFF Asserting BT_EN to high\n");
			rc = btpower_set_xo_clk_gpio_state(true);
			if (rc)
				return rc;
			rc = gpio_direction_output(bt_reset_gpio, 1);
			if (rc) {
				pr_err("%s: Unable to set direction\n", __func__);
				return rc;
			}
			bt_power_src_status[BT_RESET_GPIO] =
				gpio_get_value(bt_reset_gpio);
			rc = btpower_set_xo_clk_gpio_state(false);
			if (rc)
				return rc;
		}
		/* Below block of code executes if WL_EN is pulled high when
		 * BT_EN is about to pull high. so above two if conditions are
		 * not executed.
		 */
		if (!gpio_get_value(bt_reset_gpio)) {
			rc = btpower_set_xo_clk_gpio_state(true);
			if (rc)
				return rc;
			pr_info("BTON: WLAN ON and BT ON are too close\n");
			pr_info("Asserting BT_EN to high\n");
			rc = gpio_direction_output(bt_reset_gpio, 1);
			if (rc) {
				pr_err("%s: Unable to set direction\n", __func__);
				return rc;
			}
			bt_power_src_status[BT_RESET_GPIO] =
				gpio_get_value(bt_reset_gpio);
			rc = btpower_set_xo_clk_gpio_state(false);
			if (rc)
				return rc;
		}
		msleep(50);
#ifdef CONFIG_MSM_BT_OOBS
		rc = bt_configure_wakeup_gpios(on);
		if (rc)
			return rc;
#endif
		/*  Check  if  SW_CTRL  is  asserted  */
		if  (bt_sw_ctrl_gpio  >=  0)  {
			rc  =  gpio_direction_input(bt_sw_ctrl_gpio);
			if  (rc)  {
				pr_err("%s:SWCTRL Dir Set Problem:%d\n",
					__func__, rc);
				return rc;
			}  else  if  (!gpio_get_value(bt_sw_ctrl_gpio))  {
				/* SW_CTRL not asserted, assert debug GPIO */
				if  (bt_debug_gpio  >=  0)
					assert_dbg_gpio = 1;
			}
		}
		if (assert_dbg_gpio) {
			rc  =  gpio_request(bt_debug_gpio, "bt_debug_n");
			if  (rc)  {
				pr_err("unable to request Debug Gpio\n");
			}  else  {
				bt_power_pdata->debug_gpio_requested = true;
				rc = gpio_direction_output(bt_debug_gpio,  1);
				if (rc)
					pr_err("%s:Prob Set Debug-Gpio\n",
						__func__);
			}
		}
		pr_info("BTON:Turn Bt On bt-reset-gpio(%d) value(%d)\n",
			bt_reset_gpio, gpio_get_value(bt_reset_gpio));
		if (bt_sw_ctrl_gpio >= 0) {
			bt_power_src_status[BT_SW_CTRL_GPIO] =
			gpio_get_value(bt_sw_ctrl_gpio);
			pr_info("BTON: Turn BT ON bt-sw-ctrl-gpio(%d) value(%d)\n",
				bt_sw_ctrl_gpio,
				bt_power_src_status[BT_SW_CTRL_GPIO]);
		}
		if (!rc)
			bt_power_pdata->gpios_enabled = true;
	} else {
		bt_power_pdata->gpios_enabled = false;
#ifdef CONFIG_MSM_BT_OOBS
		bt_configure_wakeup_gpios(on);
#endif
		if (!bt_power_pdata->reset_gpio_requested)
			return 0;
		rc = gpio_direction_output(bt_reset_gpio, 0);
		if (rc)
			return rc;
		msleep(100);
		pr_info("BT-OFF:bt-reset-gpio(%d) value(%d)\n",
			bt_reset_gpio, gpio_get_value(bt_reset_gpio));
		if (bt_sw_ctrl_gpio >= 0) {
			pr_info("BT-OFF:bt-sw-ctrl-gpio(%d) value(%d)\n",
				bt_sw_ctrl_gpio,
				gpio_get_value(bt_sw_ctrl_gpio));
		}
	}

	pr_info("%s: bt_gpio= %d on: %d\n", __func__, bt_reset_gpio, on);

	return rc;
}

static bool bt_power_resources_held(struct btpower_platform_data *pdata)
{
	int i;

	if (pdata->reset_gpio_requested || pdata->debug_gpio_requested ||
	    pdata->xo_gpio_requested || pdata->xo_gpio_asserted ||
	    (pdata->bt_chip_clk && pdata->bt_chip_clk->is_enabled))
		return true;
	for (i = 0; i < pdata->num_vregs; i++) {
		struct bt_power_vreg_data *vreg = &pdata->vreg_info[i];

		if (vreg->is_enabled || vreg->disable_uncertain ||
		    vreg->voltage_voted || vreg->load_voted)
			return true;
	}
	return false;
}

static int bt_power_owner_get(struct btpower_platform_data *pdata)
{
	if (!pdata->power_owner_pinned) {
		if (!try_module_get(THIS_MODULE))
			return -ENODEV;
		pdata->power_owner_pinned = true;
	}
	return 0;
}

static void bt_power_owner_put_if_idle(struct btpower_platform_data *pdata)
{
	if (pdata->power_owner_pinned && !bt_power_resources_held(pdata)) {
		pdata->power_owner_pinned = false;
		module_put(THIS_MODULE);
	}
}

static int bluetooth_power(int on)
{
	int rc = 0;
	int cleanup_ret;
	bool was_on;

	pr_debug("%s: on: %d\n", __func__, on);
	if (on < BT_POWER_DISABLE || on > BT_POWER_RETENTION)
		return -EINVAL;
	was_on = bt_power_pdata->gpios_enabled;
	if (on == BT_POWER_RETENTION &&
	    gpio_is_valid(bt_power_pdata->bt_gpio_sys_rst) && !was_on)
		return -EINVAL;
	if (on != BT_POWER_DISABLE) {
		int i;

		for (i = 0; i < bt_power_pdata->num_vregs; i++)
			if (bt_power_pdata->vreg_info[i].disable_uncertain)
				return bt_power_pdata->vreg_info[i].disable_error;
	}
	if (on != BT_POWER_DISABLE) {
		rc = bt_power_owner_get(bt_power_pdata);
		if (rc)
			return rc;
	}

	if (on == 1) {
		rc = bt_power_vreg_set(BT_POWER_ENABLE);
		if (rc < 0) {
			pr_err("%s: bt_power regulators config failed\n",
				__func__);
			if (was_on)
				goto out; /* Wake rollback must keep the enable references. */
			goto regulator_fail;
		}
		/* Parse dt_info and check if a target requires clock voting.
		 * Enable BT clock when BT is on and disable it when BT is off
		 */
		if (bt_power_pdata->bt_chip_clk) {
			rc = bt_clk_enable(bt_power_pdata->bt_chip_clk);
			if (rc < 0) {
				pr_err("%s: bt_power gpio config failed\n",
					__func__);
				if (was_on)
					goto out;
				goto clk_fail;
			}
		}
		if (gpio_is_valid(bt_power_pdata->bt_gpio_sys_rst)) {
			/* Retention wake restores votes without pulsing BT_EN. */
			if (bt_power_pdata->gpios_enabled)
				goto out;
			bt_power_src_status[BT_RESET_GPIO] =
				DEFAULT_INVALID_VALUE;
			bt_power_src_status[BT_SW_CTRL_GPIO] =
				DEFAULT_INVALID_VALUE;
			rc = bt_configure_gpios(on);
			if (rc < 0) {
				pr_err("%s: bt_power gpio config failed\n",
					__func__);
				goto gpio_fail;
			}
		}
	} else if (on == 0) {
		// Power Off
gpio_fail:
#ifdef CONFIG_MSM_BT_OOBS
		/* Remove IRQ even if reset initialization was incomplete. */
		bt_configure_wakeup_gpios(0);
#endif
		if (bt_power_pdata->reset_gpio_requested) {
			cleanup_ret = bt_configure_gpios(0);
			if (!rc)
				rc = cleanup_ret;
			if (!cleanup_ret) {
				gpio_free(bt_power_pdata->bt_gpio_sys_rst);
				bt_power_pdata->reset_gpio_requested = false;
			}
		}
		if (bt_power_pdata->debug_gpio_requested) {
			cleanup_ret = gpio_direction_output(bt_power_pdata->bt_gpio_debug, 0);
			if (!rc)
				rc = cleanup_ret;
			if (!cleanup_ret) {
				gpio_free(bt_power_pdata->bt_gpio_debug);
				bt_power_pdata->debug_gpio_requested = false;
			}
		}
		if (bt_power_pdata->xo_gpio_asserted || bt_power_pdata->xo_gpio_requested) {
			cleanup_ret = btpower_set_xo_clk_gpio_state(false);
			if (!rc)
				rc = cleanup_ret;
		}
		if (bt_power_pdata->bt_chip_clk) {
			cleanup_ret = bt_clk_disable(bt_power_pdata->bt_chip_clk);
			if (!rc)
				rc = cleanup_ret;
		}
clk_fail:
regulator_fail:
		cleanup_ret = bt_power_vreg_set(BT_POWER_DISABLE);
		if (!rc)
			rc = cleanup_ret;
	} else if (on == 2) {
		/* Retention mode */
		rc = bt_power_vreg_set(BT_POWER_RETENTION);
	} else {
		pr_err("%s: Invalid power mode: %d\n", __func__, on);
		rc = -1;
	}
out:
	bt_power_pdata->power_state_dirty = rc != 0;
	bt_power_owner_put_if_idle(bt_power_pdata);
	return rc;
}

static int btpower_toggle_radio(void *data, bool blocked)
{
	int ret = 0;
	int (*power_control)(int enable);

	mutex_lock(&bt_power_lock);
	if (!bt_power_pdata || !probe_finished) {
		ret = bt_power_pdata && bt_power_pdata->teardown_pending ?
			bt_power_pdata->teardown_error : (blocked ? 0 : -EAGAIN);
		mutex_unlock(&bt_power_lock);
		return ret;
	}
	if (data != bt_power_pdata || !bt_power_pdata->bt_power_setup) {
		mutex_unlock(&bt_power_lock);
		return -EINVAL;
	}
	power_control =
		((struct btpower_platform_data *)data)->bt_power_setup;

	if (pwr_state != !blocked || bt_power_pdata->power_state_dirty)
		ret = (*power_control)(!blocked);
	bt_power_pdata->power_state_dirty = ret != 0;
	if (!ret) {
		previous = blocked;
		pwr_state = !blocked;
	}
	mutex_unlock(&bt_power_lock);
	return ret;
}

static const struct rfkill_ops btpower_rfkill_ops = {
	.set_block = btpower_toggle_radio,
};

static ssize_t extldo_show(struct device *dev, struct device_attribute *attr,
			char *buf)
{
	return scnprintf(buf, 6, "false\n");
}

static DEVICE_ATTR_RO(extldo);

static int btpower_rfkill_probe(struct platform_device *pdev)
{
	struct rfkill *rfkill;
	int ret;

	rfkill = rfkill_alloc("bt_power", &pdev->dev, RFKILL_TYPE_BLUETOOTH,
						&btpower_rfkill_ops,
						pdev->dev.platform_data);

	if (!rfkill) {
		dev_err(&pdev->dev, "rfkill allocate failed\n");
		return -ENOMEM;
	}

	/* add file into rfkill0 to handle LDO27 */
	ret = device_create_file(&pdev->dev, &dev_attr_extldo);
	if (ret < 0) {
		pr_err("%s: device create file error\n", __func__);
		rfkill_destroy(rfkill);
		return ret;
	}

	/* force Bluetooth off during init to allow for user control */
	rfkill_init_sw_state(rfkill, 1);
	previous = true;

	ret = rfkill_register(rfkill);
	if (ret) {
		dev_err(&pdev->dev, "rfkill register failed=%d\n", ret);
		rfkill_destroy(rfkill);
		device_remove_file(&pdev->dev, &dev_attr_extldo);
		return ret;
	}

	platform_set_drvdata(pdev, rfkill);

	return 0;
}

static void btpower_rfkill_remove(struct platform_device *pdev)
{
	struct rfkill *rfkill;

	rfkill = platform_get_drvdata(pdev);
	if (rfkill)
		rfkill_unregister(rfkill);
	rfkill_destroy(rfkill);
	device_remove_file(&pdev->dev, &dev_attr_extldo);
	platform_set_drvdata(pdev, NULL);
}

#define MAX_PROP_SIZE 32
static int bt_dt_parse_vreg_info(struct device *dev,
		struct bt_power_vreg_data *vreg_data)
{
	int len, ret = 0;
	const __be32 *prop;
	char prop_name[MAX_PROP_SIZE];
	struct bt_power_vreg_data *vreg = vreg_data;
	struct device_node *np = dev->of_node;
	const char *vreg_name = vreg_data->name;

	pr_debug("%s: vreg dev tree parse for %s\n", __func__, vreg_name);

	snprintf(prop_name, sizeof(prop_name), "%s-supply", vreg_name);
	if (of_find_property(np, prop_name, NULL)) {
		vreg->reg = regulator_get(dev, vreg_name);
		if (IS_ERR(vreg->reg)) {
			ret = PTR_ERR(vreg->reg);
			vreg->reg = NULL;
			pr_warn("%s: failed to get: %s error:%d\n", __func__,
				vreg_name, ret);
			return ret;
		}

		snprintf(prop_name, sizeof(prop_name), "%s-config", vreg->name);
		prop = of_get_property(dev->of_node, prop_name, &len);
		if (!prop || len != (4 * sizeof(__be32))) {
			pr_debug("%s: Property %s %s, use default\n",
				__func__, prop_name,
				prop ? "invalid format" : "doesn't exist");
		} else {
			vreg->min_vol = be32_to_cpup(&prop[0]);
			vreg->max_vol = be32_to_cpup(&prop[1]);
			vreg->load_curr = (s32)be32_to_cpup(&prop[2]);
			vreg->is_retention_supp = be32_to_cpup(&prop[3]);
		}
		if ((prop && len != 4 * sizeof(__be32)) ||
		    vreg->min_vol > vreg->max_vol)
			return -EINVAL;

		pr_debug("%s: Got regulator: %s, min_vol: %u, max_vol: %u, load_curr: %d,is_retention_supp: %u\n",
			__func__, vreg->name, vreg->min_vol, vreg->max_vol,
			vreg->load_curr, vreg->is_retention_supp);
	} else {
		pr_info("%s: %s is not provided in device tree\n", __func__,
			vreg_name);
	}

	return ret;
}

static int bt_dt_parse_clk_info(struct device *dev,
		struct bt_power_clk_data **clk_data)
{
	int ret = 0;
	struct bt_power_clk_data *clk = NULL;
	struct device_node *np = dev->of_node;

	*clk_data = NULL;
	if (of_find_property(np, "clocks", NULL)) {
		clk = devm_kzalloc(dev, sizeof(*clk), GFP_KERNEL);
		if (!clk) {
			ret = -ENOMEM;
			goto err;
		}

		/* Parse clock name from node */
		ret = of_property_read_string_index(np, "clock-names", 0,
				&(clk->name));
		if (ret < 0) {
			pr_err("%s: reading \"clock-names\" failed\n",
				__func__);
			return ret;
		}

		clk->clk = devm_clk_get(dev, clk->name);
		if (IS_ERR(clk->clk)) {
			ret = PTR_ERR(clk->clk);
			pr_err("%s: failed to get %s, ret (%d)\n",
				__func__, clk->name, ret);
			clk->clk = NULL;
			return ret;
		}

		*clk_data = clk;
	} else {
		dev_dbg(dev, "No optional Bluetooth clock\n");
	}

err:
	return ret;
}

static int bt_power_vreg_get(struct platform_device *pdev)
{
	int num_vregs, i = 0, ret = 0;
	const struct bt_power *data;

	data = of_device_get_match_data(&pdev->dev);
	if (!data) {
		pr_err("%s: failed to get dev node\n", __func__);
		return -EINVAL;
	}

	memcpy(&bt_power_pdata->compatible, &data->compatible, MAX_PROP_SIZE);
	bt_power_pdata->vreg_info = kmemdup(data->vregs,
					 sizeof(*data->vregs) * data->num_vregs,
					 GFP_KERNEL);
	if (!bt_power_pdata->vreg_info)
		return -ENOMEM;
	num_vregs = bt_power_pdata->num_vregs = data->num_vregs;
	for (; i < num_vregs; i++) {
		ret = bt_dt_parse_vreg_info(&(pdev->dev),
					    &bt_power_pdata->vreg_info[i]);
		/* No point to go further if failed to get regulator handler */
		if (ret)
			break;
	}

	return ret;
}

static int bt_power_vreg_set(enum bt_power_modes mode)
{
	int num_vregs, i = 0, ret = 0;
	int log_indx, err;
	bool wake = false;
	struct bt_power_vreg_data *vreg_info = NULL;

	num_vregs =  bt_power_pdata->num_vregs;
	if (mode == BT_POWER_ENABLE) {
		for (i = 0; i < num_vregs; i++)
			wake |= bt_power_pdata->vreg_info[i].is_retention;
		i = 0;
		for (; i < num_vregs; i++) {
			vreg_info = &bt_power_pdata->vreg_info[i];
			log_indx = vreg_info->indx.init;
			if (vreg_info->reg) {
				bt_power_src_status[log_indx] =
					DEFAULT_INVALID_VALUE;
				ret = bt_vreg_enable(vreg_info);
				if (ret < 0) {
					if (wake)
						goto restore_retention;
					goto out;
				}
				if (vreg_info->is_enabled) {
					bt_power_src_status[log_indx] =
						regulator_get_voltage(
							vreg_info->reg);
				}
			}
		}
	} else if (mode == BT_POWER_DISABLE) {
		for (i = num_vregs - 1; i >= 0; i--) {
			vreg_info = &bt_power_pdata->vreg_info[i];
			err = bt_vreg_disable(vreg_info);
			if (!ret)
				ret = err;
		}
	} else if (mode == BT_POWER_RETENTION) {
		for (; i < num_vregs; i++) {
			vreg_info = &bt_power_pdata->vreg_info[i];
			err = bt_vreg_enable_retention(vreg_info);
			if (err < 0) {
				ret = err;
				/* The failed rail may already have released voltage.
				 * Restore every touched active rail without re-enabling.
				 */
				for (; i >= 0; i--) {
					vreg_info = &bt_power_pdata->vreg_info[i];
					if (!vreg_info->is_enabled || !vreg_info->is_retention_supp)
						continue;
					err = bt_vreg_enable(vreg_info);
					if (err < 0)
						pr_err("%s: active vote rollback(%s) failed rc=%d\n",
						       __func__, vreg_info->name, err);
				}
				goto out;
			}
		}
	} else {
		pr_err("%s: Invalid power mode: %d\n", __func__, mode);
		ret = -EINVAL;
	}
	goto out;

restore_retention:
	/* Wake is a vote-only transition. Never drop the original enable
	 * references, clock, or BT_EN if restoring an active vote failed.
	 */
	for (; i >= 0; i--) {
		vreg_info = &bt_power_pdata->vreg_info[i];
		err = bt_vreg_enable_retention(vreg_info);
		if (err < 0)
			pr_err("%s: retention vote rollback(%s) failed rc=%d\n",
			       __func__, vreg_info->name, err);
	}

out:
	return ret;
}

static void bt_power_vreg_put(void)
{
	int i = 0;
	struct bt_power_vreg_data *vreg_info = NULL;
	int num_vregs = bt_power_pdata->num_vregs;

	if (!bt_power_pdata->vreg_info)
		return;
	for (i = 0; i < num_vregs; i++) {
		vreg_info = &bt_power_pdata->vreg_info[i];
		if (WARN_ON(vreg_info->is_enabled || vreg_info->disable_uncertain ||
			    vreg_info->voltage_voted || vreg_info->load_voted))
			return;
	}
	i = 0;
	for (; i < num_vregs; i++) {
		vreg_info = &bt_power_pdata->vreg_info[i];
		if (vreg_info->reg)
			regulator_put(vreg_info->reg);
	}
	kfree(bt_power_pdata->vreg_info);
	bt_power_pdata->vreg_info = NULL;
	bt_power_pdata->num_vregs = 0;
}

static int bt_dt_parse_gpio_info(struct device_node *np, const char *name,
				 int *gpio, bool required)
{
	*gpio = -EINVAL;
	if (!of_find_property(np, name, NULL))
		return required ? -EINVAL : 0;
	*gpio = of_get_named_gpio(np, name, 0);
	if (*gpio < 0)
		return *gpio; /* A supplied but unresolved/malformed GPIO is not absent. */
	return gpio_is_valid(*gpio) ? 0 : -EINVAL;
}

static int bt_power_populate_dt_pinfo(struct platform_device *pdev)
{
	int rc;
	struct device_node *child;

	if (!bt_power_pdata)
		return -ENOMEM;

	if (bt_power_pdata->is_converged_dt) {
		for_each_available_child_of_node(pdev->dev.of_node, child) {
/*
 *			if (bt_power_pdata->bt_device_type == CNSS_HSP_DEVICE_TYPE) {
 *				if (strcmp(child->name, "bt_qca6490"))
 *					continue;
 *				pr_info("%s: bt_qca6490 device node found", __func__);
 *			} else if (bt_power_pdata->bt_device_type == CNSS_HMT_DEVICE_TYPE) {
 *				if (strcmp(child->name, "bt_kiwi"))
 *					continue;
 *				pr_info("%s: bt_kiwi device node found", __func__);
 *			}
 */
			pdev->dev.of_node = child;
			break;
		}
	}
	if (pdev->dev.of_node) {
		rc = bt_power_vreg_get(pdev);
		if (rc)
			return rc;

		rc = bt_dt_parse_gpio_info(pdev->dev.of_node, "qcom,bt-reset-gpio",
			&bt_power_pdata->bt_gpio_sys_rst,
			!strcmp(bt_power_pdata->compatible, "qcom,qca6490"));
		if (rc)
			return rc;
		rc = bt_dt_parse_gpio_info(pdev->dev.of_node, "qcom,wl-reset-gpio",
			&bt_power_pdata->wl_gpio_sys_rst, false);
		if (rc)
			return rc;
		rc = bt_dt_parse_gpio_info(pdev->dev.of_node, "qcom,bt-sw-ctrl-gpio",
			&bt_power_pdata->bt_gpio_sw_ctrl, false);
		if (rc)
			return rc;
		rc = bt_dt_parse_gpio_info(pdev->dev.of_node, "qcom,bt-debug-gpio",
			&bt_power_pdata->bt_gpio_debug, false);
		if (rc)
			return rc;
		rc = bt_dt_parse_gpio_info(pdev->dev.of_node, "qcom,xo-clk-gpio",
			&bt_power_pdata->xo_gpio_clk, false);
		if (rc)
			return rc;

		rc = bt_dt_parse_clk_info(&pdev->dev,
					&bt_power_pdata->bt_chip_clk);
		if (rc < 0)
			return rc;
#ifdef CONFIG_MSM_BT_OOBS
		rc = bt_dt_parse_gpio_info(pdev->dev.of_node, "qcom,btwake_gpio",
			&bt_power_pdata->bt_gpio_dev_wake, false);
		if (rc)
			return rc;
		rc = bt_dt_parse_gpio_info(pdev->dev.of_node, "qcom,bthostwake_gpio",
			&bt_power_pdata->bt_gpio_host_wake, false);
		if (rc)
			return rc;
#endif
	}

	bt_power_pdata->bt_power_setup = bluetooth_power;

	return 0;
}

static inline bool bt_is_converged_dt(struct platform_device *plat_dev)
{
	return of_property_read_bool(plat_dev->dev.of_node, "qcom,converged-dt");
}

static int bt_power_pdc_init_params(struct btpower_platform_data *pdata)
{
	int ret;
	struct device *dev = &pdata->pdev->dev;
	if (!of_find_property(dev->of_node, "qcom,pdc_init_table", NULL))
		return 0;

	pdata->pdc_init_table_len = of_property_count_strings(dev->of_node,
				"qcom,pdc_init_table");
	if (pdata->pdc_init_table_len > 0) {
		pdata->pdc_init_table = kcalloc(pdata->pdc_init_table_len,
				sizeof(char *), GFP_KERNEL);
		if (!pdata->pdc_init_table)
			return -ENOMEM;
		ret = of_property_read_string_array(dev->of_node, "qcom,pdc_init_table",
			pdata->pdc_init_table, pdata->pdc_init_table_len);
		if (ret != pdata->pdc_init_table_len)
			return ret < 0 ? ret : -EINVAL;
		else
			pr_info("PDC Init table configured\n");
	} else {
		return -EINVAL;
	}
	return 0;
}

static int bt_power_probe(struct platform_device *pdev)
{
	int ret = 0;
	int itr;
	struct btpower_platform_data *pdata;
	const struct bt_power_vreg_data *platform_vregs;
	void *original_platform_data = pdev->dev.platform_data;

	if (bt_is_converged_dt(pdev))
		return -EOPNOTSUPP; /* No unverified multi-chip child selection. */
	pdata = kzalloc(sizeof(*pdata), GFP_KERNEL);
	if (!pdata)
		return -ENOMEM;
	mutex_lock(&bt_power_lock);
	if (bt_power_pdata) {
		mutex_unlock(&bt_power_lock);
		kfree(pdata);
		return -EBUSY;
	}
	bt_power_pdata = pdata;
	probe_finished = false;
	pwr_state = BT_POWER_DISABLE;
	mutex_unlock(&bt_power_lock);

	/* Fill whole array with -2 i.e NOT_AVAILABLE state by default
	 * for any GPIO or Reg handle.
	 */
	for (itr = PWR_SRC_INIT_STATE_IDX;
		itr < BT_POWER_SRC_SIZE; ++itr)
		bt_power_src_status[itr] = PWR_SRC_NOT_AVAILABLE;

	bt_power_pdata->pdev = pdev;
	get_device(&pdev->dev);
	bt_power_pdata->device_ref_held = true;
	bt_power_pdata->is_converged_dt = bt_is_converged_dt(pdev);

	if (pdev->dev.of_node) {
		ret = bt_power_populate_dt_pinfo(pdev);
		if (ret < 0) {
			pr_err("%s, Failed to populate device tree info\n",
				__func__);
			goto free_pdata;
		}
		pdev->dev.platform_data = bt_power_pdata;
	} else if (pdev->dev.platform_data) {
		/* Optional data set to default if not provided */
		if (!((struct btpower_platform_data *)
			(pdev->dev.platform_data))->bt_power_setup)
			((struct btpower_platform_data *)
				(pdev->dev.platform_data))->bt_power_setup =
						bluetooth_power;

		memcpy(bt_power_pdata, pdev->dev.platform_data,
			sizeof(struct btpower_platform_data));
		bt_power_pdata->pdev = pdev;
		bt_power_pdata->device_ref_held = true;
		bt_power_pdata->pdc_init_table = NULL;
		bt_power_pdata->pdc_init_table_len = 0;
		bt_power_pdata->mbox_chan = NULL;
		bt_power_pdata->ipa_config_done = false;
		bt_power_pdata->reset_gpio_requested = false;
		bt_power_pdata->gpios_enabled = false;
		bt_power_pdata->debug_gpio_requested = false;
		bt_power_pdata->xo_gpio_asserted = false;
		bt_power_pdata->xo_gpio_requested = false;
		bt_power_pdata->power_state_dirty = false;
		bt_power_pdata->power_owner_pinned = false;
		bt_power_pdata->teardown_pending = false;
		bt_power_pdata->teardown_detached = false;
		bt_power_pdata->teardown_error = 0;
		/* Runtime ownership must never be copied from caller platform data. */
		bt_power_pdata->slim_dev = NULL;
#ifdef CONFIG_MSM_BT_OOBS
		bt_power_pdata->host_wake_irq_requested = false;
		bt_power_pdata->reffilp_obs = NULL;
		bt_power_pdata->reftask_obs = NULL;
#endif
		platform_vregs = bt_power_pdata->vreg_info;
		bt_power_pdata->vreg_info = NULL;
		if (bt_power_pdata->num_vregs < 0 ||
		    (bt_power_pdata->num_vregs && !platform_vregs)) {
			bt_power_pdata->num_vregs = 0;
			ret = -EINVAL;
			goto free_pdata;
		}
		bt_power_pdata->vreg_info = kmemdup(platform_vregs,
					    sizeof(*platform_vregs) * bt_power_pdata->num_vregs,
					    GFP_KERNEL);
		if (!bt_power_pdata->vreg_info) {
			ret = -ENOMEM;
			goto free_pdata;
		}
		pwr_state = 0;
	} else {
		pr_err("%s: Failed to get platform data\n", __func__);
		ret = -ENODEV;
		goto free_pdata;
	}
	bt_power_pdata->original_platform_data = original_platform_data;
#ifdef CONFIG_MSM_BT_OOBS
	spin_lock_init(&bt_power_pdata->obs_lock);
#endif
	pdev->dev.platform_data = bt_power_pdata;
	ret = bt_power_pdc_init_params(bt_power_pdata);
	if (ret)
		goto free_pdata;
	ret = btpower_aop_mbox_init(bt_power_pdata);
	if (ret)
		goto free_pdata;
	ret = btpower_rfkill_probe(pdev);
	if (ret < 0)
		goto free_pdata;

	mutex_lock(&bt_power_lock);
	probe_finished = true;
	mutex_unlock(&bt_power_lock);
	return 0;

free_pdata:
	if (bt_power_pdata->mbox_chan)
		mbox_free_channel(bt_power_pdata->mbox_chan);
	kfree(bt_power_pdata->pdc_init_table);
	bt_power_vreg_put();
	put_device(&pdev->dev);
	mutex_lock(&bt_power_lock);
	pdev->dev.platform_data = original_platform_data;
	kfree(bt_power_pdata);
	bt_power_pdata = NULL;
	mutex_unlock(&bt_power_lock);
	return ret;
}

static void bt_power_teardown_finish_locked(void)
{
	struct btpower_platform_data *pdata = bt_power_pdata;
	struct platform_device *pdev = pdata->pdev;

	if (WARN_ON(bt_power_resources_held(pdata)))
		return;
	bt_power_vreg_put();
	pdev->dev.platform_data = pdata->original_platform_data;
	bt_power_pdata = NULL;
	pwr_state = BT_POWER_DISABLE;
	previous = true;
	if (pdata->device_ref_held)
		put_device(&pdev->dev);
	kfree(pdata);
}

static void bt_power_remove(struct platform_device *pdev)
{
	struct btpower_platform_data *pdata;
	int ret;

	mutex_lock(&bt_power_lock);
	pdata = bt_power_pdata;
	if (!pdata || pdata->pdev != pdev || pdata->teardown_pending) {
		mutex_unlock(&bt_power_lock);
		return;
	}
	probe_finished = false;
	pdata->teardown_pending = true;
	pdata->teardown_detached = false;
#ifdef CONFIG_MSM_BT_OOBS
	/* Prevent any new notification before free_irq waits for ISR exit. */
	btpower_observer_clear(pdata, NULL);
	bt_configure_wakeup_gpios(0);
#endif
	ret = bluetooth_power(BT_POWER_DISABLE);
	pdata->teardown_error = ret;
	mutex_unlock(&bt_power_lock);
	/* rfkill unregister must not run with its set_block mutex held. */
	btpower_rfkill_remove(pdev);
	mutex_lock(&bt_power_lock);
	if (pdata->mbox_chan) {
		mbox_free_channel(pdata->mbox_chan);
		pdata->mbox_chan = NULL;
	}
	kfree(pdata->pdc_init_table);
	pdata->pdc_init_table = NULL;
	pdata->pdc_init_table_len = 0;
	pdata->vreg_ipa = NULL;
	if (pdata->slim_dev) {
		struct device *slim_dev = pdata->slim_dev;

		pdata->slim_dev = NULL;
		put_device(slim_dev);
	}
	/* The core releases devres after .remove_new regardless of errors.
	 * No detached retry may dereference the devm clock storage.
	 */
	pdata->bt_chip_clk = NULL;
	pdata->teardown_detached = true;
	if (!ret) {
		bt_power_teardown_finish_locked();
	} else {
		/* Do not put a possibly enabled regulator, free requested GPIOs,
		 * forget ownership, or retry an ambiguous regulator_disable.
		 * The power-state module pin and device reference keep this
		 * explicit quarantine valid until safe cleanup or reboot.
		 */
		dev_err(&pdev->dev, "power-off failed rc=%d; resources retained, only OFF cleanup permitted\n",
			ret);
	}
	mutex_unlock(&bt_power_lock);
}

int btpower_register_slimdev(struct device *dev)
{
	int ret = 0;

	if (!dev)
		return -EINVAL;
	mutex_lock(&bt_power_lock);
	if (!bt_power_pdata || !probe_finished ||
	    bt_power_pdata->teardown_pending) {
		ret = -EPROBE_DEFER;
		goto out;
	}
	if (bt_power_pdata->slim_dev && bt_power_pdata->slim_dev != dev) {
		ret = -EBUSY;
		goto out;
	}
	/* This is device lifetime ownership, not Bluetooth power or a logical
	 * SLIMbus address. Do not fake either state to publish the codec.
	 */
	if (!bt_power_pdata->slim_dev)
		bt_power_pdata->slim_dev = get_device(dev);
out:
	mutex_unlock(&bt_power_lock);
	return ret;
}
EXPORT_SYMBOL_GPL(btpower_register_slimdev);

int btpower_unregister_slimdev(struct device *dev)
{
	int ret = 0;

	if (!dev)
		return -EINVAL;
	mutex_lock(&bt_power_lock);
	if (!bt_power_pdata || !bt_power_pdata->slim_dev)
		goto out;
	if (bt_power_pdata->slim_dev != dev) {
		ret = -ENODEV;
		goto out;
	}
	bt_power_pdata->slim_dev = NULL;
	put_device(dev);
out:
	mutex_unlock(&bt_power_lock);
	return ret;
}
EXPORT_SYMBOL_GPL(btpower_unregister_slimdev);

int btpower_get_chipset_version(void)
{
	return READ_ONCE(soc_id);
}
EXPORT_SYMBOL_GPL(btpower_get_chipset_version);

static void  set_pwr_srcs_status(struct bt_power_vreg_data *handle)
{
	int ldo_index;

	if (handle && handle->reg) {
		ldo_index = handle->indx.crash;
		bt_power_src_status[ldo_index] =
			DEFAULT_INVALID_VALUE;
		if (handle->is_enabled &&
			(regulator_is_enabled(handle->reg) > 0)) {
			bt_power_src_status[ldo_index] =
				(int)regulator_get_voltage(handle->reg);
			pr_err("%s(%p) value(%d)\n", handle->name,
				handle, bt_power_src_status[ldo_index]);
		} else {
			pr_err("%s:%s is_enabled: %d\n",
				__func__, handle->name,
				handle->is_enabled);
		}
	}
}

static void  set_gpios_srcs_status(char *gpio_name,
		int gpio_index, int handle)
{
	if (handle >= 0) {
		bt_power_src_status[gpio_index] =
			DEFAULT_INVALID_VALUE;
		bt_power_src_status[gpio_index] =
			gpio_get_value(handle);
		pr_err("%s(%d) value(%d)\n", gpio_name,
			handle, bt_power_src_status[gpio_index]);
	} else {
		pr_err("%s: %s not configured\n",
			__func__, gpio_name);
	}
}

static long bt_ioctl_locked(struct file *file, unsigned int cmd, unsigned long arg)
{
	int ret = 0, pwr_cntrl = 0;
	int chipset_version = 0;
	int itr, num_vregs;
	struct bt_power_vreg_data *vreg_info = NULL;
#ifdef CONFIG_MSM_BT_OOBS
	enum btpower_obs_param clk_cntrl;
#endif
	if (!bt_power_pdata || !probe_finished) {
		if (bt_power_pdata && bt_power_pdata->teardown_pending) {
			if (!bt_power_pdata->teardown_detached)
				return -EBUSY;
			/* The detached device accepts only an explicit power-off
			 * cleanup. Ambiguous regulator references are never retried.
			 */
			if (cmd != BT_CMD_PWR_CTRL || arg != BT_POWER_DISABLE)
				return bt_power_pdata->teardown_error;
			ret = bluetooth_power(BT_POWER_DISABLE);
			bt_power_pdata->teardown_error = ret;
			if (!ret)
				bt_power_teardown_finish_locked();
			return ret;
		}
		pr_err("%s: BTPower Probing Pending.Try Again\n", __func__);
		return -EAGAIN;
	}

	switch (cmd) {
#ifdef CONFIG_MSM_BT_OOBS
	case BT_CMD_OBS_SIGNAL_TASK:
		ret = btpower_observer_set(bt_power_pdata, file);
		break;
	case BT_CMD_OBS_VOTE_CLOCK:
		if (!gpio_is_valid(bt_power_pdata->bt_gpio_dev_wake)) {
			pr_debug("%s: BT_CMD_OBS_VOTE_CLOCK bt_dev_wake_n(%d) not configured\n",
				__func__, bt_power_pdata->bt_gpio_dev_wake);
			return -EIO;
		}
		clk_cntrl = (enum btpower_obs_param)arg;
		switch (clk_cntrl) {
		case BTPOWER_OBS_CLK_OFF:
			btpower_uart_transport_locked(bt_power_pdata, false);
			ret = 0;
			break;
		case BTPOWER_OBS_CLK_ON:
			btpower_uart_transport_locked(bt_power_pdata, true);
			ret = 0;
			break;
		case BTPOWER_OBS_DEV_OFF:
			gpio_set_value(bt_power_pdata->bt_gpio_dev_wake, 0);
			ret = 0;
			break;
		case BTPOWER_OBS_DEV_ON:
			gpio_set_value(bt_power_pdata->bt_gpio_dev_wake, 1);
			ret = 0;
			break;
		default:
			pr_debug("%s: BT_CMD_OBS_VOTE_CLOCK clk_cntrl(%d)\n",
				__func__, clk_cntrl);
			return -EINVAL;
		}
		pr_debug("%s: BT_CMD_OBS_VOTE_CLOCK clk_cntrl(%d) %s\n",
			__func__, clk_cntrl,
			gpio_get_value(bt_power_pdata->bt_gpio_dev_wake) ?
				"Assert" : "Deassert");
		break;
#endif
	case BT_CMD_SLIM_TEST:
#if (defined CONFIG_BT_SLIM)
		if (!bt_power_pdata->slim_dev) {
			pr_err("%s: slim_dev is null\n", __func__);
			return -EINVAL;
		}
		ret = btfm_slim_hw_init(
			bt_power_pdata->slim_dev->platform_data
		);
#else
		ret = -EOPNOTSUPP;
#endif
		break;
	case BT_CMD_PWR_CTRL:
		if (arg > BT_POWER_RETENTION)
			return -EINVAL;
		pwr_cntrl = (int)arg;
		pr_warn("%s: BT_CMD_PWR_CTRL pwr_cntrl: %d\n",
			__func__, pwr_cntrl);
		if (pwr_state != pwr_cntrl || bt_power_pdata->power_state_dirty) {
			ret = bluetooth_power(pwr_cntrl);
			if (!ret) {
				pwr_state = pwr_cntrl;
				previous = pwr_state == BT_POWER_DISABLE;
			}
		} else {
			pr_err("%s: BT chip state is already: %d no change\n",
				__func__, pwr_state);
			ret = 0;
		}
		break;
	case BT_CMD_CHIPSET_VERS:
		chipset_version = (int)arg;
		pr_warn("%s: unified Current SOC Version : %x\n", __func__,
			chipset_version);
		if (chipset_version) {
			soc_id = chipset_version;
		} else {
			pr_err("%s: got invalid soc version\n", __func__);
			soc_id = 0;
		}
		break;
	case BT_CMD_GET_CHIPSET_ID:
		if (copy_to_user((void __user *)arg, bt_power_pdata->compatible,
		    MAX_PROP_SIZE)) {
			pr_err("%s: copy to user failed\n", __func__);
			ret = -EFAULT;
		}
		break;
	case BT_CMD_CHECK_SW_CTRL:
		/*  Check  if  SW_CTRL  is  asserted  */
		pr_info("BT_CMD_CHECK_SW_CTRL\n");
		if (gpio_is_valid(bt_power_pdata->bt_gpio_sw_ctrl)) {
			bt_power_src_status[BT_SW_CTRL_GPIO] =
				DEFAULT_INVALID_VALUE;
			ret  =  gpio_direction_input(
				bt_power_pdata->bt_gpio_sw_ctrl);
			if (ret) {
				pr_err("%s:gpio_direction_input api\n",
					 __func__);
				pr_err("%s:failed for SW_CTRL:%d\n",
					__func__, ret);
			} else {
				bt_power_src_status[BT_SW_CTRL_GPIO] =
					gpio_get_value(
					bt_power_pdata->bt_gpio_sw_ctrl);
				pr_info("bt-sw-ctrl-gpio(%d) value(%d)\n",
					bt_power_pdata->bt_gpio_sw_ctrl,
					bt_power_src_status[BT_SW_CTRL_GPIO]);
			}
		} else {
			pr_err("bt_gpio_sw_ctrl not configured\n");
			return -EINVAL;
		}
		break;
	case BT_CMD_GETVAL_POWER_SRCS:
		pr_err("BT_CMD_GETVAL_POWER_SRCS\n");
		set_gpios_srcs_status("BT_RESET_GPIO", BT_RESET_GPIO_CURRENT,
			bt_power_pdata->bt_gpio_sys_rst);
		set_gpios_srcs_status("SW_CTRL_GPIO", BT_SW_CTRL_GPIO_CURRENT,
			bt_power_pdata->bt_gpio_sw_ctrl);

		num_vregs =  bt_power_pdata->num_vregs;
		for (itr = 0; itr < num_vregs; itr++) {
			vreg_info = &bt_power_pdata->vreg_info[itr];
			set_pwr_srcs_status(vreg_info);
		}
		if (copy_to_user((void __user *)arg,
			bt_power_src_status, sizeof(bt_power_src_status))) {
			pr_err("%s: copy to user failed\n", __func__);
			ret = -EFAULT;
		}
		break;
	case BT_CMD_SET_IPA_TCS_INFO:
		pr_err("%s: BT_CMD_SET_IPA_TCS_INFO\n", __func__);
		ret = btpower_enable_ipa_vreg(bt_power_pdata);
		break;
	default:
		return -ENOIOCTLCMD;
	}
	return ret;
}

static long bt_ioctl(struct file *file, unsigned int cmd, unsigned long arg)
{
	long ret;

	mutex_lock(&bt_power_lock);
	ret = bt_ioctl_locked(file, cmd, arg);
	mutex_unlock(&bt_power_lock);
	return ret;
}

static int bt_release(struct inode *inode, struct file *file)
{
#ifdef CONFIG_MSM_BT_OOBS
	mutex_lock(&bt_power_lock);
	if (bt_power_pdata)
		btpower_observer_clear(bt_power_pdata, file);
	mutex_unlock(&bt_power_lock);
#endif
	return 0;
}

static struct platform_driver bt_power_driver = {
	.probe = bt_power_probe,
	.remove_new = bt_power_remove,
	.driver = {
		.name = "bt_power",
		.of_match_table = bt_power_match_table,
	},
};

static const struct file_operations bt_dev_fops = {
	.owner = THIS_MODULE,
	.unlocked_ioctl = bt_ioctl,
	.compat_ioctl = bt_ioctl,
	.release = bt_release,
};

static int __init btpower_init(void)
{
	int ret = 0;
	struct device *bt_dev;

	probe_finished = false;
	ret = platform_driver_register(&bt_power_driver);
	if (ret) {
		pr_err("%s: platform_driver_register error: %d\n",
			__func__, ret);
		goto driver_err;
	}

	bt_major = register_chrdev(0, "bt", &bt_dev_fops);
	if (bt_major < 0) {
		pr_err("%s: failed to allocate char dev\n", __func__);
		ret = bt_major;
		goto chrdev_err;
	}

	bt_class = class_create("bt-dev");
	if (IS_ERR(bt_class)) {
		pr_err("%s: coudn't create class\n", __func__);
		ret = PTR_ERR(bt_class);
		goto class_err;
	}


	bt_dev = device_create(bt_class, NULL, MKDEV(bt_major, 0), NULL, "btpower");
	if (IS_ERR(bt_dev)) {
		pr_err("%s: failed to allocate char dev\n", __func__);
		ret = PTR_ERR(bt_dev);
		goto device_err;
	}
	return 0;

device_err:
	class_destroy(bt_class);
class_err:
	unregister_chrdev(bt_major, "bt");
chrdev_err:
	platform_driver_unregister(&bt_power_driver);
driver_err:
	return ret;
}

/**
 * bt_aop_send_msg: Sends json message to AOP using QMP
 * @plat_priv: Pointer to cnss platform data
 * @msg: String in json format
 *
 * AOP accepts JSON message to configure WLAN/BT resources. Format as follows:
 * To send VReg config: {class: wlan_pdc, ss: <pdc_name>,
 *                       res: <VReg_name>.<param>, <seq_param>: <value>}
 * To send PDC Config: {class: wlan_pdc, ss: <pdc_name>, res: pdc,
 *                      enable: <Value>}
 * QMP returns timeout error if format not correct or AOP operation fails.
 *
 * Return: 0 for success
 */
int bt_aop_send_msg(struct btpower_platform_data *plat_priv, char *mbox_msg)
{
	struct qmp_pkt pkt;
	char data[BTPOWER_MBOX_MSG_MAX_LEN] = { 0 };
	size_t len;
	int ret = 0;

	if (!plat_priv || IS_ERR_OR_NULL(plat_priv->mbox_chan) || !mbox_msg)
		return -EINVAL;
	len = strnlen(mbox_msg, sizeof(data));
	if (len >= sizeof(data))
		return -EMSGSIZE;
	memcpy(data, mbox_msg, len);
	pkt.size = BTPOWER_MBOX_MSG_MAX_LEN;
	pkt.data = data;
	ret = mbox_send_message(plat_priv->mbox_chan, &pkt);
	if (ret < 0)
		pr_err("Failed to send AOP mbox msg: %s\n", mbox_msg);
	else
		ret = 0;
	return ret;
}

int bt_aop_pdc_reconfig(struct btpower_platform_data *pdata)
{
	int i;
	int ret = 0;

	if (pdata->pdc_init_table_len <= 0 || !pdata->pdc_init_table)
		return 0;

	pr_debug("Setting PDC defaults\n");
	for (i = 0; i < pdata->pdc_init_table_len; i++) {
		ret = bt_aop_send_msg(pdata, (char *)pdata->pdc_init_table[i]);
		if (ret < 0)
			break;
	}
	return ret;
}

int btpower_aop_mbox_init(struct btpower_platform_data *pdata)
{
	struct mbox_client *mbox = &pdata->mbox_client_data;
	struct mbox_chan *chan;
	int ret = 0;

	mbox->dev = &pdata->pdev->dev;
	mbox->tx_block = true;
	mbox->tx_tout = BTPOWER_MBOX_TIMEOUT_MS;
	mbox->knows_txdone = false;

	pdata->mbox_chan = NULL;
	if (!of_find_property(pdata->pdev->dev.of_node, "mboxes", NULL))
		return pdata->pdc_init_table_len > 0 ||
			of_find_property(pdata->pdev->dev.of_node, "qcom,vreg_ipa", NULL) ?
			-EINVAL : 0;
	chan = mbox_request_channel(mbox, 0);
	if (IS_ERR(chan)) {
		pr_err("%s: failed to get mbox channel\n", __func__);
		return PTR_ERR(chan);
	}
	pdata->mbox_chan = chan;

	ret = of_property_read_string(pdata->pdev->dev.of_node,
				      "qcom,vreg_ipa",
				      &pdata->vreg_ipa);
	if (ret && of_find_property(pdata->pdev->dev.of_node, "qcom,vreg_ipa", NULL))
		return ret;
	if (ret)
		pr_info("%s: vreg for iPA not configured\n", __func__);
	else
		pr_info("%s: Mbox channel initialized\n", __func__);

	ret = bt_aop_pdc_reconfig(pdata);
	if (ret)
		pr_err("Failed to reconfig BT WLAN PDC, err = %d\n", ret);

	return ret;
}

static int btpower_aop_set_vreg_param(struct btpower_platform_data *pdata,
				   const char *vreg_name,
				   enum btpower_vreg_param param,
				   enum btpower_tcs_seq seq, int val)
{
	struct qmp_pkt pkt;
	char mbox_msg[BTPOWER_MBOX_MSG_MAX_LEN] = { 0 };
	static const char * const vreg_param_str[] = {"v", "m", "e"};
	static const char *const tcs_seq_str[] = {"upval", "dwnval", "enable"};
	int ret = 0;

	if (!pdata || IS_ERR_OR_NULL(pdata->mbox_chan) || !vreg_name ||
	    (unsigned int)param > BTPOWER_VREG_ENABLE ||
	    (unsigned int)seq > BTPOWER_TCS_ALL_SEQ)
		return -EINVAL;

	ret = snprintf(mbox_msg, BTPOWER_MBOX_MSG_MAX_LEN,
		 "{class: wlan_pdc, res: %s.%s, %s: %d}", vreg_name,
		 vreg_param_str[param], tcs_seq_str[seq], val);
	if (ret < 0 || (size_t)ret >= sizeof(mbox_msg))
		return -EMSGSIZE;

	pr_info("%s: sending AOP Mbox msg: %s\n", __func__, mbox_msg);
	pkt.size = BTPOWER_MBOX_MSG_MAX_LEN;
	pkt.data = mbox_msg;

	ret = mbox_send_message(pdata->mbox_chan, &pkt);
	if (ret < 0)
		pr_err("%s:Failed to send AOP mbox msg(%s), err(%d)\n",
					__func__, mbox_msg, ret);
	else
		ret = 0; /* The mailbox returns a nonnegative token, not an errno. */

	return ret;
}

static int btpower_enable_ipa_vreg(struct btpower_platform_data *pdata)
{
	int ret = 0;

	if (!pdata)
		return -EINVAL;
	if (pdata->ipa_config_done) {
		pr_info("%s: IPA Vreg already configured\n", __func__);
		return 0;
	}

	if (!pdata->vreg_ipa || !pdata->mbox_chan) {
		pr_info("%s: mbox/iPA vreg not configured\n", __func__);
	} else {
		ret = btpower_aop_set_vreg_param(pdata,
					       pdata->vreg_ipa,
					       BTPOWER_VREG_ENABLE,
					       BTPOWER_TCS_UP_SEQ, 1);
		if (ret >=  0) {
			pr_info("%s:Enabled iPA\n", __func__);
			pdata->ipa_config_done = true;
		}
	}

	return ret;
}

static void __exit btpower_exit(void)
{
	device_destroy(bt_class, MKDEV(bt_major, 0));
	class_destroy(bt_class);
	unregister_chrdev(bt_major, "bt");
	platform_driver_unregister(&bt_power_driver);
}

MODULE_LICENSE("GPL");
MODULE_DESCRIPTION("MSM Bluetooth power control driver");

module_init(btpower_init);
module_exit(btpower_exit);
