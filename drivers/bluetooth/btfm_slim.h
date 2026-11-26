/* SPDX-License-Identifier: GPL-2.0-only */
/*
 * Copyright (c) 2016-2019, The Linux Foundation. All rights reserved.
 * Copyright (c) Qualcomm Technologies, Inc. and/or its subsidiaries.
 */

#ifndef BTFM_SLIM_H
#define BTFM_SLIM_H
#include <linux/atomic.h>
#include <linux/bitops.h>
#include <linux/kref.h>
#include <linux/miscdevice.h>
#include <linux/mutex.h>
#include <linux/slimbus.h>
#include <linux/workqueue.h>

#define BTFMSLIM_DBG(fmt, arg...)  pr_debug("%s: " fmt "\n", __func__, ## arg)
#define BTFMSLIM_INFO(fmt, arg...) pr_info("%s: " fmt "\n", __func__, ## arg)
#define BTFMSLIM_ERR(fmt, arg...)  pr_err("%s: " fmt "\n", __func__, ## arg)

/* Vendor specific defines
 * This should redefines in slimbus slave specific header
 */
#define SLIM_SLAVE_COMPATIBLE_STR	"btfmslim_slave"
#define SLIM_SLAVE_REG_OFFSET		0x0000
#define SLIM_SLAVE_RXPORT		NULL
#define SLIM_SLAVE_TXPORT		NULL
#define SLIM_SLAVE_INIT			NULL
#define SLIM_SLAVE_PORT_EN		NULL

/* Misc defines */
#define SLIM_SLAVE_RW_MAX_TRIES		3
#define SLIM_SLAVE_PRESENT_TIMEOUT	100

#define PGD	1
#define IFD	0



/* Codec driver defines */
enum {
	BTFM_FM_SLIM_TX = 0,
	BTFM_BT_SCO_SLIM_TX,
	BTFM_BT_SCO_A2DP_SLIM_RX,
	BTFM_BT_SPLIT_A2DP_SLIM_RX,
	BTFM_SLIM_NUM_CODEC_DAIS
};

struct btfm_slim_codec_dai_data {
	struct slim_stream_config sconfig;
	struct slim_stream_runtime *sruntime;
	struct slim_device *stream_dev;
	struct snd_pcm_substream *owner;
	unsigned int channels[2];
	uint16_t ports[2];
	unsigned long connected_ports;
	unsigned long vendor_ports;
	unsigned int generation;
	int last_error;
	bool params_set;
	bool enable_attempted;
	bool cleanup_attempted;
	bool active;
	bool lost;
};

struct btfmslim_ch {
	int id;
	const char *name;
	uint16_t port;		/* slimbus port number */
	uint8_t ch;		/* slimbus channel number */
	bool map_set;
};

/* Slimbus Port defines - This should be redefined in specific device file */
#define BTFM_SLIM_PGD_PORT_LAST				0xFF

struct btfmslim {
	struct device *dev;
	struct slim_device *endpoint;
	/* Real, reference-counted SLIMbus devices, not fabricated query handles. */
	struct slim_device *slim_pgd;
	struct slim_device *slim_ifd;
	struct kref ref;
	struct mutex io_lock;
	struct mutex xfer_lock;
	struct work_struct down_work;
	struct miscdevice miscdev;
	atomic_t generation;
	unsigned int enabled_generation;
	bool enabled;
	bool removing;
	bool detached;
	bool codec_registered;
	bool misc_registered;
	bool power_registered;
	bool owner_pinned;
	bool port_opening_delayed;
	int transport_error;
	uint32_t num_rx_port;
	uint32_t num_tx_port;
	/* Vendor port callbacks use this only while io_lock is held. */
	uint32_t sample_rate;
	unsigned int feedback_ch_setting;
	struct btfmslim_ch *rx_chs;
	struct btfmslim_ch *tx_chs;
	struct btfm_slim_codec_dai_data dais[BTFM_SLIM_NUM_CODEC_DAIS];
	int (*vendor_init)(struct btfmslim *btfmslim);
	int (*vendor_port_en)(struct btfmslim *btfmslim, uint8_t port_num,
		uint8_t rxport, uint8_t enable);
};

struct btfmslim_ch *btfm_slim_find_channel(struct btfmslim *btfmslim,
	unsigned int id, unsigned int *count, bool *rxport);
bool btfm_slim_hw_ready(struct btfmslim *btfmslim);
int btfm_slim_hw_init_locked(struct btfmslim *btfmslim);
int btfm_slim_prepare_ch(struct btfmslim *btfmslim, unsigned int id);
int btfm_slim_enable_ch(struct btfmslim *btfmslim, unsigned int id);
int btfm_slim_disable_ch(struct btfmslim *btfmslim, unsigned int id);
int btfm_slim_free_stream(struct btfmslim *btfmslim, unsigned int id);
int btfm_slim_drain(struct btfmslim *btfmslim, bool bus_lost);

/**
 * btfm_slim_hw_init: Initialize slimbus slave device
 * Returns:
 * 0: Success
 * else: Fail
 */
int btfm_slim_hw_init(struct btfmslim *btfmslim);

/**
 * btfm_slim_hw_deinit: Deinitialize slimbus slave device
 * Returns:
 * 0: Success
 * else: Fail
 */
int btfm_slim_hw_deinit(struct btfmslim *btfmslim);

/**
 * btfm_slim_write: write value to pgd or ifd device
 * @btfmslim: slimbus slave device data pointer.
 * @reg: slimbus slave register address
 * @reg_val: value to write at register address
 * @pgd: selection for device: either PGD or IFD
 * Returns zero on success, a negative error on failure.
 */
int btfm_slim_write(struct btfmslim *btfmslim,
	uint16_t reg, uint8_t reg_val, uint8_t pgd);



/**
 * btfm_slim_read: read value from pgd or ifd device
 * @btfmslim: slimbus slave device data pointer.
 * @reg: slimbus slave register address
 * @pgd: selection for device: either PGD or IFD
 * Returns the byte value (including zero), or a negative error.
 */
int btfm_slim_read(struct btfmslim *btfmslim,
	uint32_t reg, uint8_t pgd);


/**
 * btfm_slim_register_codec: Register codec driver in slimbus device node
 * @btfmslim: slimbus slave device data pointer.
 * Returns:
 * -ENOMEM
 * 0
 */
int btfm_slim_register_codec(struct btfmslim *btfmslim);

/**
 * btfm_slim_unregister_codec: Unregister codec driver in slimbus device node
 * @dev: device node
 * Returns:
 * VOID
 */
void btfm_slim_unregister_codec(struct device *dev);
#endif /* BTFM_SLIM_H */
