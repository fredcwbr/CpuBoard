#ifndef TMS99000_UART_H
#define TMS99000_UART_H

#include <stdint.h>
#include <stdbool.h>
#include "tms99000.h"

/*
 * TMS9902-inspired CRU-mapped Serial Console for TMS99000.
 *
 * Default CRU Base: 0x0080 (bit address 0x0040, R12 = 0x0080)
 *   Bits 0..7  : 8-bit TX (write via LDCR) / RX (read via STCR) data
 *   Bit  16    : RX Ready (read via TB 16 -> EQ=1 when byte available)
 *   Bit  22    : TX Buffer Empty (read via TB 22 -> EQ=1 when ready)
 */

#define TMS_UART_DEFAULT_CRU_BASE  0x0040u  /* Bit address = R12 >> 1 */

typedef void (*tms_uart_tx_fn)(void *ctx, uint8_t ch);
typedef int  (*tms_uart_rx_fn)(void *ctx);  /* Returns 0..255 or -1 if none */

typedef struct tms99000_uart {
    uint16_t       cru_bit_base;
    uint8_t        tx_shift;
    uint8_t        tx_bit_count;
    uint8_t        rx_buf;
    bool           rx_ready;
    bool           xbienb;          /* TMS9902 CRU bit 19: TX Buffer Empty IRQ Enable */
    bool           tx_irq_pending;  /* Pending TX-empty interrupt */
    bool           ldctrl;          /* Suppress TX during TMS9902 control/baud load */
    tms_uart_tx_fn tx_cb;
    tms_uart_rx_fn rx_cb;
    void          *cb_ctx;
} tms99000_uart_t;

void    tms99000_uart_init(tms99000_uart_t *uart, uint16_t cru_bit_base,
                           tms_uart_tx_fn tx_cb, tms_uart_rx_fn rx_cb, void *cb_ctx);
void    tms99000_uart_attach(tms99000_cpu_t *cpu, tms99000_uart_t *uart);
uint8_t tms99000_uart_cru_read(void *ctx, uint16_t bit_addr);
void    tms99000_uart_cru_write(void *ctx, uint16_t bit_addr, uint8_t val);

#endif /* TMS99000_UART_H */
