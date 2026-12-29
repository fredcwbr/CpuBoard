#ifndef TI990_MUX_H
#define TI990_MUX_H

#include <stdint.h>
#include <stdbool.h>
#include "tms99000.h"
#include "tms99000_uart.h"
#include "ti990_mmu.h"

/*
 * W2: 48 logical transport endpoints over one serial stream (not 48 UARTs).
 *
 * Framing protocol (byte-transparent, zero overhead for bursts):
 *   0x1D, (0x30 + ch): Select endpoint 0..47; 47 is 0x5F ('_').
 *                     Legacy selectors 0..9 are unchanged.
 *   Invalid selector: quarantine payload until a valid selector (no misrouting).
 *   0x1D, 0x1D       : Literal 0x1D byte on active channel
 *   Any other byte   : Raw data on active channel
 *
 * CRU Bit Bases (R12 = bit_base << 1):
 *   Ch 0: bit_base 0x0040 (R12 = 0x0080) - Console 0 / Monitor
 *   Ch 1: bit_base 0x0060 (R12 = 0x00C0) - VT102 Terminal 1
 *   Ch 2: bit_base 0x0080 (R12 = 0x0100) - VT102 Terminal 2
 *   Ch 3: bit_base 0x00A0 (R12 = 0x0140) - VT102 Terminal 3
 */

#define TI990_MUX_CHANNELS     48u      /* Transport capacity; endpoint IDs 0..47 */
#define TI990_MUX_LEGACY_CHANNELS 10u   /* Existing guest decode only; no new CRU windows */
#define TI990_V911_COUNT       4u       /* Active TI-911 VDTs (ST01..ST04 on Ch 1..4, CRU 0x0100..0x0160) */
#define TI990_LP_MAX_COUNT     6u       /* Typed per-LP state pool (LP01..LP06, W1 target groundwork) */
#define TI990_V911_COLS        80u
#define TI990_V911_ROWS        24u
#define TI990_V911_VISIBLE    (TI990_V911_COLS * TI990_V911_ROWS)
#define TI990_V911_RAM_CELLS   2048u    /* 11-bit address space; last 128 cells are not displayed */
#define TI990_LP01_CHANNEL     9u       /* LP01 Line Printer on Ch 9 (/tmp/ti990_tty9) */
#define TI990_LP_NO_CHANNEL    0xFFu
#define TI990_LP_DEFAULT_IRQ   14u      /* Printer-only IRQ level */
#define TI990_MUX_RX_BUF_SIZE  64u
#define TI990_MUX_ESC          0x1Du
#define TI990_PANEL_CRU_BASE   0x0FF0u  /* Front Panel CRU R12 = 0x1FE0 */
#define TI990_LP01_CRU_BASE    0x00C0u  /* LP01 Line Printer CRU R12 = 0x0180 (bridged to Ch 9) */

typedef void (*ti990_mux_raw_tx_fn)(void *ctx, uint8_t byte);
typedef int  (*ti990_mux_raw_rx_fn)(void *ctx); /* Returns 0..255 or -1 */
typedef void (*ti990_mux_link_poll_fn)(void *ctx); /* Must not consume raw bytes */

typedef struct ti990_mux_chan {
    tms99000_uart_t uart;
    uint8_t         rx_buf[TI990_MUX_RX_BUF_SIZE];
    uint8_t         rx_head;
    uint8_t         rx_tail;
    uint8_t         ch_id;
    uint32_t        rx_stalls;     /* Distinct blocked episodes (unblocked -> held-byte transition), saturating */
    uint32_t        rx_wait_polls; /* Subsequent poll_rx() retries while held-byte still cannot enqueue, saturating */
    struct ti990_mux *parent;
} ti990_mux_chan_t;

typedef struct ti990_mux_queue_stats {
    uint32_t hol_wait_episodes;                 /* Total shared-stream RX HOL blocked episodes (saturating u32) */
    uint32_t hol_wait_polls;                    /* Total shared-stream RX HOL retry polls while blocked (saturating u32) */
    bool     rx_stalled_now;                    /* True if shared RX stream is currently blocked on held_rx_ch */
    uint8_t  held_rx_ch;                        /* Endpoint causing current HOL stall (valid iff rx_stalled_now) */
    uint32_t ep_wait_episodes[TI990_MUX_CHANNELS]; /* Per-endpoint blocked episode counts (saturating u32) */
    uint32_t ep_wait_polls[TI990_MUX_CHANNELS];    /* Per-endpoint retry poll counts while blocked (saturating u32) */
} ti990_mux_queue_stats_t;

typedef struct ti990_v911 {
    bool                wrdsel;
    bool                wrdsel_prev;
    uint16_t            cursor;
    uint16_t            last_cursor;
    uint8_t             outchar;
    uint8_t             inchar;
    uint8_t             screen[TI990_V911_RAM_CELLS];
    bool                kb_ready;
    bool                stcr_seq;
} ti990_v911_t;

typedef struct ti990_lp {
    bool     enabled;
    uint16_t cru_bit_base; /* CRU bit base (R12 >> 1); LP01 = 0x00C0 */
    uint8_t  mux_ch;       /* Output mux channel or TI990_LP_NO_CHANNEL */
    uint8_t  irq_level;    /* Printer-only IRQ level (default 14) */
    uint8_t  out_latch;    /* 8-bit character output latch */
    bool     ready;        /* Printer ready status (TB 0 / TB 15) */
    bool     irq_en;       /* SBO 15 enables, SBZ 15 acknowledges */
    bool     irq_pending;  /* Per-LP pending interrupt state */
    bool     raw_8bit;     /* false = default 7-bit filter; true = opt-in 8-bit */
    uint8_t  reset_count;
} ti990_lp_t;

typedef struct ti990_mux {
    ti990_mux_chan_t    ch[TI990_MUX_CHANNELS];
    tms99000_cpu_t     *cpu;            /* CPU pointer for V911/EIA/LP IRQs */
    ti990_mmu_t        *mmu;            /* Optional TI-990/10 CRU Mapper (0x1FA0) */
    uint16_t            panel_switches; /* Front Panel switches (CRU 0x1FE0) */
    uint16_t            panel_leds;     /* Front Panel LEDs */
    bool                panel_ready;    /* Front Panel bit 10/11/12/14 ready */
    /* TI-911 VDTs: [0..3]=ST01..ST04 (CRU 0x0100..0x0160 -> Ch 1..4) */
    ti990_v911_t        v911[TI990_V911_COUNT];
    /* Per-LP state pool (LP01 active by default on Ch 9, CRU R12=0x0180) */
    ti990_lp_t          lp[TI990_LP_MAX_COUNT];
    uint8_t             tx_active_ch;
    uint8_t             rx_active_ch;
    bool                rx_in_esc;
    uint32_t            invalid_selectors;
    uint32_t            link_epoch; /* Distinguishes partial command lines across reconnects */
    bool                rx_stalled;
    uint8_t             held_rx_byte;
    uint8_t             held_rx_ch;
    uint32_t            rx_hol_wait_episodes; /* Shared-stream RX HOL episodes (saturating u32) */
    uint32_t            rx_hol_wait_polls;    /* Shared-stream RX HOL wait-polls while blocked (saturating u32) */
    ti990_mux_raw_tx_fn raw_tx;
    ti990_mux_raw_rx_fn raw_rx;
    ti990_mux_link_poll_fn link_poll; /* Runs even while a full FIFO blocks raw RX */
    void               *raw_ctx;
} ti990_mux_t;

void    ti990_mux_init(ti990_mux_t *mux, ti990_mux_raw_tx_fn tx, ti990_mux_raw_rx_fn rx, void *ctx);
void    ti990_mux_reset(ti990_mux_t *mux);
void    ti990_mux_reset_v911(ti990_mux_t *mux, uint8_t idx);
bool    ti990_mux_configure_lp(ti990_mux_t *mux, uint8_t idx, uint16_t cru_bit_base,
                               uint8_t mux_ch, uint8_t irq_level, bool raw_8bit);
void    ti990_mux_detach_lp(ti990_mux_t *mux, uint8_t idx);
void    ti990_mux_reset_lp(ti990_mux_t *mux, uint8_t idx, bool reenable_irq);
void    ti990_mux_refresh_irq10(ti990_mux_t *mux);
void    ti990_mux_refresh_irq8(ti990_mux_t *mux);
void    ti990_mux_refresh_lp_irq(ti990_mux_t *mux, uint8_t irq_level);
void    ti990_mux_set_mmu(ti990_mux_t *mux, ti990_mmu_t *mmu);
void    ti990_mux_attach(tms99000_cpu_t *cpu, ti990_mux_t *mux);
void    ti990_mux_poll_rx(ti990_mux_t *mux);
/* One consumer per endpoint. Extra endpoints have no implicit guest device. */
bool    ti990_mux_send(ti990_mux_t *mux, uint8_t endpoint, uint8_t byte);
int     ti990_mux_receive(ti990_mux_t *mux, uint8_t endpoint);
/* Link boundary only: discard unconsumed RX, force next TX selector; no guest reset. */
void    ti990_mux_transport_reset(ti990_mux_t *mux);
/* Bounded queue-wait telemetry snapshot and explicit counter reset (no raw stream injection). */
void    ti990_mux_snapshot_queue_stats(const ti990_mux_t *mux, ti990_mux_queue_stats_t *out);
void    ti990_mux_reset_queue_stats(ti990_mux_t *mux);
uint8_t ti990_mux_cru_read(void *ctx, uint16_t bit_addr);
void    ti990_mux_cru_write(void *ctx, uint16_t bit_addr, uint8_t val);

#endif /* TI990_MUX_H */
