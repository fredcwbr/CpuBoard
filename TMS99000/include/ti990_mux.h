#ifndef TI990_MUX_H
#define TI990_MUX_H

#include <stdint.h>
#include <stdbool.h>
#include "tms99000.h"
#include "tms99000_uart.h"
#include "ti990_mmu.h"

/*
 * 4-Channel CRU UART Multiplexer/Demultiplexer over a Single Serial Stream
 *
 * Framing protocol (byte-transparent, zero overhead for bursts):
 *   0x1D, ('0' + ch) : Switch active channel to ch (0..3)
 *   0x1D, 0x1D       : Literal 0x1D byte on active channel
 *   Any other byte   : Raw data on active channel
 *
 * CRU Bit Bases (R12 = bit_base << 1):
 *   Ch 0: bit_base 0x0040 (R12 = 0x0080) - Console 0 / Monitor
 *   Ch 1: bit_base 0x0060 (R12 = 0x00C0) - VT102 Terminal 1
 *   Ch 2: bit_base 0x0080 (R12 = 0x0100) - VT102 Terminal 2
 *   Ch 3: bit_base 0x00A0 (R12 = 0x0140) - VT102 Terminal 3
 */

#define TI990_MUX_CHANNELS     4u
#define TI990_MUX_RX_BUF_SIZE  64u
#define TI990_MUX_ESC          0x1Du
#define TI990_PANEL_CRU_BASE   0x0FF0u  /* Front Panel CRU R12 = 0x1FE0 */
#define TI990_LP01_CRU_BASE    0x00C0u  /* LP01 Line Printer CRU R12 = 0x0180 (bridged to Ch 2) */

typedef void (*ti990_mux_raw_tx_fn)(void *ctx, uint8_t byte);
typedef int  (*ti990_mux_raw_rx_fn)(void *ctx); /* Returns 0..255 or -1 */

typedef struct ti990_mux_chan {
    tms99000_uart_t uart;
    uint8_t         rx_buf[TI990_MUX_RX_BUF_SIZE];
    uint8_t         rx_head;
    uint8_t         rx_tail;
    uint8_t         ch_id;
    struct ti990_mux *parent;
} ti990_mux_chan_t;

typedef struct ti990_mux {
    ti990_mux_chan_t    ch[TI990_MUX_CHANNELS];
    tms99000_cpu_t     *cpu;            /* CPU pointer for 911 VDT IRQ Level 7 */
    ti990_mmu_t        *mmu;            /* Optional TI-990/10 CRU Mapper (0x1FA0) */
    uint16_t            panel_switches; /* Front Panel switches (CRU 0x1FE0) */
    uint16_t            panel_leds;     /* Front Panel LEDs */
    bool                panel_ready;    /* Front Panel bit 10/11/12/14 ready */
    /* TI-911 VDT state (CRU 0x0100 -> bit_addr 0x0080..0x008F, mapped to Ch 1) */
    bool                v911_wrdsel;
    bool                v911_wrdsel_prev;
    uint16_t            v911_cursor;
    uint16_t            v911_last_cursor;
    uint8_t             v911_outchar;
    uint8_t             v911_inchar;
    uint8_t             v911_screen[1920];
    bool                v911_kb_ready;
    bool                v911_stcr_seq;  /* Distinguishes STCR R10,7 (bit 3) from TB 3 (bit 7) */
    uint8_t             lp01_char;      /* LP01 Line Printer output latch (Ch 2) */
    uint8_t             tx_active_ch;
    uint8_t             rx_active_ch;
    bool                rx_in_esc;
    ti990_mux_raw_tx_fn raw_tx;
    ti990_mux_raw_rx_fn raw_rx;
    void               *raw_ctx;
} ti990_mux_t;

void    ti990_mux_init(ti990_mux_t *mux, ti990_mux_raw_tx_fn tx, ti990_mux_raw_rx_fn rx, void *ctx);
void    ti990_mux_reset(ti990_mux_t *mux);
void    ti990_mux_set_mmu(ti990_mux_t *mux, ti990_mmu_t *mmu);
void    ti990_mux_attach(tms99000_cpu_t *cpu, ti990_mux_t *mux);
void    ti990_mux_poll_rx(ti990_mux_t *mux);
uint8_t ti990_mux_cru_read(void *ctx, uint16_t bit_addr);
void    ti990_mux_cru_write(void *ctx, uint16_t bit_addr, uint8_t val);

#endif /* TI990_MUX_H */
