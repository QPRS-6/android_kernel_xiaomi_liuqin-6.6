/* SPDX-License-Identifier: GPL-2.0-only */
#ifndef BTFM_SLIM_WCN3990_H
#define BTFM_SLIM_WCN3990_H

#include "btfm_slim_slave.h"

#define BTFM_SLIM_RX_PORTS 2
#define BTFM_SLIM_TX_PORTS 3

extern const struct btfmslim_ch btfm_wcn3990_rxport[BTFM_SLIM_RX_PORTS];
extern const struct btfmslim_ch btfm_wcn3990_txport[BTFM_SLIM_TX_PORTS];

int btfm_slim_wcn3990_hw_init(struct btfmslim *btfmslim);
int btfm_slim_wcn3990_enable_port(struct btfmslim *btfmslim,
	uint8_t port_num, uint8_t rxport, uint8_t enable);

#endif
