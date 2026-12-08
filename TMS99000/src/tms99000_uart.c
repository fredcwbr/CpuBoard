#include "tms99000_uart.h"
#include <string.h>

void tms99000_uart_init(tms99000_uart_t *uart, uint16_t cru_bit_base,
                        tms_uart_tx_fn tx_cb, tms_uart_rx_fn rx_cb, void *cb_ctx) {
    memset(uart, 0, sizeof(*uart));
    uart->cru_bit_base = cru_bit_base;
    uart->tx_cb = tx_cb;
    uart->rx_cb = rx_cb;
    uart->cb_ctx = cb_ctx;
}

void tms99000_uart_attach(tms99000_cpu_t *cpu, tms99000_uart_t *uart) {
    cpu->cru_read = tms99000_uart_cru_read;
    cpu->cru_write = tms99000_uart_cru_write;
    cpu->cru_ctx = uart;
}

uint8_t tms99000_uart_cru_read(void *ctx, uint16_t bit_addr) {
    tms99000_uart_t *u = (tms99000_uart_t *)ctx;
    if (bit_addr < u->cru_bit_base) return 0u;
    uint16_t off = (uint16_t)(bit_addr - u->cru_bit_base);

    if (off < 8u) {
        if (!u->rx_ready && u->rx_cb) {
            int c = u->rx_cb(u->cb_ctx);
            if (c >= 0) {
                u->rx_buf = (uint8_t)c;
                u->rx_ready = true;
            }
        }
        uint8_t bit = (uint8_t)((u->rx_buf >> off) & 1u);
        if (off == 7u) u->rx_ready = false;
        return bit;
    }
    if (off == 16u) { /* RX Ready */
        if (!u->rx_ready && u->rx_cb) {
            int c = u->rx_cb(u->cb_ctx);
            if (c >= 0) {
                u->rx_buf = (uint8_t)c;
                u->rx_ready = true;
            }
        }
        return u->rx_ready ? 1u : 0u;
    }
    if (off == 22u || off == 23u) { /* XBRE, XSRE = always ready (CTS bit 27 is active-low = 0) */
        return 1u;
    }
    if (off == 31u) { /* TMS9902 INT: active when RX byte ready OR TX-empty IRQ enabled */
        if (!u->rx_ready && u->rx_cb) {
            int c = u->rx_cb(u->cb_ctx);
            if (c >= 0) {
                u->rx_buf = (uint8_t)c;
                u->rx_ready = true;
            }
        }
        return (u->rx_ready || (u->xbienb && u->tx_irq_pending)) ? 1u : 0u;
    }
    return 0u;
}

void tms99000_uart_cru_write(void *ctx, uint16_t bit_addr, uint8_t val) {
    tms99000_uart_t *u = (tms99000_uart_t *)ctx;
    if (bit_addr < u->cru_bit_base) return;
    uint16_t off = (uint16_t)(bit_addr - u->cru_bit_base);

    if (off == 31u && val) { /* TMS9902 Reset */
        u->xbienb = false;
        u->tx_irq_pending = false;
        u->ldctrl = true;
        return;
    }
    if (off == 13u || off == 14u) { /* LDIR / LDCTRL */
        u->ldctrl = (val != 0u);
        return;
    }
    if (off == 19u) { /* XBIENB: TX Buffer Empty Interrupt Enable */
        u->xbienb = (val != 0u);
        if (u->xbienb) u->tx_irq_pending = true;
        else           u->tx_irq_pending = false;
        return;
    }
    if (off < 8u) {
        if (off == 0u) {
            u->tx_shift = 0u;
            u->tx_bit_count = 0u;
        }
        if (val) u->tx_shift |= (uint8_t)(1u << off);
        u->tx_bit_count++;
        if (off == 7u) {
            if (u->ldctrl) {
                u->ldctrl = false; /* Absorb control/baud register byte */
            } else {
                if (u->tx_cb) u->tx_cb(u->cb_ctx, u->tx_shift);
                if (u->xbienb) u->tx_irq_pending = true;
            }
        }
    }
}
