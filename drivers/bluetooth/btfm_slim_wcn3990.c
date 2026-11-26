// SPDX-License-Identifier: GPL-2.0-only
/* Checked vendor transactions; port assignments match btfm_slim_slave.c. */
#include <linux/errno.h>
#include <linux/lockdep.h>
#include "btfm_slim_wcn3990.h"

const struct btfmslim_ch btfm_wcn3990_rxport[BTFM_SLIM_RX_PORTS] = {
	{ .id = BTFM_BT_SCO_A2DP_SLIM_RX, .name = "SCO_A2P_Rx",
	  .port = SLAVE_SB_PGD_PORT_RX_SCO },
	{ .id = BTFM_BT_SPLIT_A2DP_SLIM_RX, .name = "A2P_Rx",
	  .port = SLAVE_SB_PGD_PORT_RX_A2P },
};

const struct btfmslim_ch btfm_wcn3990_txport[BTFM_SLIM_TX_PORTS] = {
	{ .id = BTFM_BT_SCO_SLIM_TX, .name = "SCO_Tx",
	  .port = SLAVE_SB_PGD_PORT_TX_SCO },
	{ .id = BTFM_FM_SLIM_TX, .name = "FM_Tx1",
	  .port = SLAVE_SB_PGD_PORT_TX1_FM },
	{ .id = BTFM_FM_SLIM_TX, .name = "FM_Tx2",
	  .port = SLAVE_SB_PGD_PORT_TX2_FM },
};

int btfm_slim_wcn3990_hw_init(struct btfmslim *btfmslim)
{
	int major, minor;

	if (!btfmslim)
		return -EINVAL;
	lockdep_assert_held(&btfmslim->io_lock);
	major = btfm_slim_read(btfmslim, SLAVE_SB_SLAVE_HW_REV_MSB, IFD);
	if (major < 0)
		return major;
	minor = btfm_slim_read(btfmslim, SLAVE_SB_SLAVE_HW_REV_LSB, IFD);
	if (minor < 0)
		return minor;
	dev_dbg(btfmslim->dev, "SLIMbus revision %02x:%02x\n", major, minor);
	return 0;
}

static bool btfm_wcn3990_is_fm_port(uint8_t port)
{
	return port == SLAVE_SB_PGD_PORT_TX1_FM ||
	       port == SLAVE_SB_PGD_PORT_TX2_FM ||
	       port == CHRKVER3_SB_PGD_PORT_TX1_FM ||
	       port == CHRKVER3_SB_PGD_PORT_TX2_FM;
}

int btfm_slim_wcn3990_enable_port(struct btfmslim *btfmslim,
	uint8_t port_num, uint8_t rxport, uint8_t enable)
{
	unsigned int port;
	uint16_t reg;
	uint8_t value;
	int ret;

	if (!btfmslim || rxport > 1 || enable > 1 ||
	    (rxport ? port_num < 16 || port_num >= 32 : port_num >= 16))
		return -EINVAL;
	lockdep_assert_held(&btfmslim->io_lock);

	if (rxport) {
		if (enable && btfmslim->sample_rate != 44100 &&
		    btfmslim->sample_rate != 88200) {
			port = port_num < 24 ? port_num - 16 : port_num - 24;
			reg = port_num < 24 ?
				SLAVE_SB_PGD_RX_PORTn_MULTI_CHNL_0(port) :
				SLAVE_SB_PGD_RX_PORTn_MULTI_CHNL_1(port);
			ret = btfm_slim_write(btfmslim, reg, BIT(port), IFD);
			if (ret)
				return ret;
		}
		reg = SLAVE_SB_PGD_PORT_RX_CFGN(port_num - 16);
	} else {
		if (enable) {
			if (btfm_wcn3990_is_fm_port(port_num)) {
				if (port_num == CHRKVER3_SB_PGD_PORT_TX1_FM ||
				    port_num == CHRKVER3_SB_PGD_PORT_TX2_FM)
					value = BIT(port_num);
				else
					value = BIT(SLAVE_SB_PGD_PORT_TX1_FM) |
						BIT(SLAVE_SB_PGD_PORT_TX2_FM);
			} else if (port_num == SLAVE_SB_PGD_PORT_TX_SCO) {
				value = BIT(SLAVE_SB_PGD_PORT_TX_SCO);
			} else {
				return -EINVAL;
			}
			ret = btfm_slim_write(btfmslim,
				SLAVE_SB_PGD_TX_PORTn_MULTI_CHNL_0(port_num), value, IFD);
			if (ret)
				return ret;
			ret = btfm_slim_write(btfmslim,
				SLAVE_SB_PGD_PORT_TX_OR_UR_CFGN(port_num),
				SLAVE_ENABLE_OVERRUN_AUTO_RECOVERY |
				SLAVE_ENABLE_UNDERRUN_AUTO_RECOVERY, IFD);
			if (ret)
				return ret;
		}
		reg = SLAVE_SB_PGD_PORT_TX_CFGN(port_num);
	}

	value = enable ? SLAVE_SB_PGD_PORT_ENABLE : SLAVE_SB_PGD_PORT_DISABLE;
	if (!rxport && btfm_wcn3990_is_fm_port(port_num))
		value |= SLAVE_SB_PGD_PORT_WM_L8;
	else if (enable)
		value |= !rxport && port_num == SLAVE_SB_PGD_PORT_TX_SCO ?
			SLAVE_SB_PGD_PORT_WM_L1 : SLAVE_SB_PGD_PORT_WM_LB;

	return btfm_slim_write(btfmslim, reg, value, IFD);
}
