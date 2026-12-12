#include "ti990_mux.h"
#include <string.h>

static void mux_chan_tx(void *ctx, uint8_t byte) {
    ti990_mux_chan_t *c = (ti990_mux_chan_t *)ctx;
    ti990_mux_t *m = c->parent;
    if (!m->raw_tx) return;

    if (m->tx_active_ch != c->ch_id) {
        m->raw_tx(m->raw_ctx, TI990_MUX_ESC);
        m->raw_tx(m->raw_ctx, (uint8_t)('0' + c->ch_id));
        m->tx_active_ch = c->ch_id;
    }
    if (byte == TI990_MUX_ESC) {
        m->raw_tx(m->raw_ctx, TI990_MUX_ESC);
    }
    m->raw_tx(m->raw_ctx, byte);
}

static int mux_chan_rx(void *ctx) {
    ti990_mux_chan_t *c = (ti990_mux_chan_t *)ctx;
    ti990_mux_poll_rx(c->parent);
    if (c->rx_head == c->rx_tail) return -1;
    uint8_t b = c->rx_buf[c->rx_tail];
    c->rx_tail = (uint8_t)((c->rx_tail + 1u) % TI990_MUX_RX_BUF_SIZE);
    return (int)b;
}

static void push_rx(ti990_mux_chan_t *c, uint8_t b) {
    uint8_t next = (uint8_t)((c->rx_head + 1u) % TI990_MUX_RX_BUF_SIZE);
    if (next != c->rx_tail) {
        c->rx_buf[c->rx_head] = b;
        c->rx_head = next;
    }
}

void ti990_mux_poll_rx(ti990_mux_t *mux) {
    if (!mux || !mux->raw_rx) return;
    int v;
    while ((v = mux->raw_rx(mux->raw_ctx)) >= 0) {
        uint8_t b = (uint8_t)v;
        if (mux->rx_in_esc) {
            mux->rx_in_esc = false;
            if (b == TI990_MUX_ESC) {
                push_rx(&mux->ch[mux->rx_active_ch], TI990_MUX_ESC);
            } else if (b >= '0' && b < (uint8_t)('0' + TI990_MUX_CHANNELS)) {
                mux->rx_active_ch = (uint8_t)(b - '0');
            }
        } else if (b == TI990_MUX_ESC) {
            mux->rx_in_esc = true;
        } else {
            /* Ch 1..4 -> ST01..ST04 (TI-911 VDTs, IRQ 10); Ch 5..8 -> ST05..ST08 (EIA TMS9902, IRQ 8) */
            if (mux->rx_active_ch >= 1u && mux->rx_active_ch <= TI990_V911_COUNT) {
                ti990_v911_t *v = &mux->v911[mux->rx_active_ch - 1u];
                v->inchar = b;
                v->kb_ready = true;
                if (mux->cpu) tms99000_set_irq(mux->cpu, 10u, true);
            } else {
                push_rx(&mux->ch[mux->rx_active_ch], b);
                if (mux->rx_active_ch >= 5u && mux->rx_active_ch <= 8u && mux->cpu) {
                    tms99000_set_irq(mux->cpu, 8u, true); /* ST05..ST08 EIA -> IRQ Level 8 */
                }
            }
        }
    }
}

void ti990_mux_init(ti990_mux_t *mux, ti990_mux_raw_tx_fn tx, ti990_mux_raw_rx_fn rx, void *ctx) {
    memset(mux, 0, sizeof(*mux));
    mux->raw_tx = tx;
    mux->raw_rx = rx;
    mux->raw_ctx = ctx;
    mux->panel_ready = true;
    for (unsigned i = 0; i < TI990_V911_COUNT; i++) {
        mux->v911[i].last_cursor = 0xFFFFu;
        memset(mux->v911[i].screen, ' ', sizeof(mux->v911[i].screen));
    }
    mux->panel_switches = 0x0000u; /* Default: DS10 Unit 0 boot */

    for (uint8_t i = 0; i < TI990_MUX_CHANNELS; i++) {
        mux->ch[i].ch_id = i;
        mux->ch[i].parent = mux;
        uint16_t cru_base = (i >= 5u && i <= 8u)
            ? (uint16_t)(0x0B80u + (i - 5u) * 0x20u) /* ST05..ST08 EIA TMS9902 @ CRU 0x1700..0x17C0 */
            : (uint16_t)(TMS_UART_DEFAULT_CRU_BASE + i * 0x20u);
        tms99000_uart_init(&mux->ch[i].uart, cru_base, mux_chan_tx, mux_chan_rx, &mux->ch[i]);
    }
}

void ti990_mux_reset(ti990_mux_t *mux) {
    if (!mux) return;
    mux->panel_leds = 0u;
    mux->panel_ready = true;
    for (unsigned i = 0; i < TI990_V911_COUNT; i++) {
        mux->v911[i].wrdsel = false;
        mux->v911[i].wrdsel_prev = false;
        mux->v911[i].cursor = 0u;
        mux->v911[i].last_cursor = 0xFFFFu;
        mux->v911[i].kb_ready = false;
        mux->v911[i].stcr_seq = false;
        memset(mux->v911[i].screen, ' ', sizeof(mux->v911[i].screen));
    }
    mux->rx_in_esc = false;
    for (uint8_t i = 0; i < TI990_MUX_CHANNELS; i++) {
        mux->ch[i].rx_head = 0u;
        mux->ch[i].rx_tail = 0u;
    }
    /* Clear host VDT framebuffers & terminals on Ch 1..TI990_V911_COUNT, then return to Ch 0 */
    static const char cls[] = "\x1b[2J\x1b[H";
    for (unsigned ch = 1u; ch <= TI990_V911_COUNT; ch++) {
        for (unsigned i = 0; i < sizeof(cls) - 1u; i++) {
            mux_chan_tx(&mux->ch[ch], (uint8_t)cls[i]);
        }
    }
    if (mux->raw_tx && mux->tx_active_ch != 0u) {
        mux->raw_tx(mux->raw_ctx, TI990_MUX_ESC);
        mux->raw_tx(mux->raw_ctx, '0');
        mux->tx_active_ch = 0u;
    }
}

void ti990_mux_set_mmu(ti990_mux_t *mux, ti990_mmu_t *mmu) {
    mux->mmu = mmu;
}

void ti990_mux_attach(tms99000_cpu_t *cpu, ti990_mux_t *mux) {
    mux->cpu = cpu;
    cpu->cru_read = ti990_mux_cru_read;
    cpu->cru_write = ti990_mux_cru_write;
    cpu->cru_ctx = mux;
}

uint8_t ti990_mux_cru_read(void *ctx, uint16_t bit_addr) {
    ti990_mux_t *m = (ti990_mux_t *)ctx;
    /* TI-990/10 Front Panel CRU (R12 = 0x1FE0 -> bit_addr 0x0FF0..0x0FFF) */
    if (bit_addr >= TI990_PANEL_CRU_BASE && bit_addr < TI990_PANEL_CRU_BASE + 16u) {
        uint16_t off = (uint16_t)(bit_addr - TI990_PANEL_CRU_BASE);
        if ((off >= 10u && off <= 12u) || off == 14u) return m->panel_ready ? 1u : 0u; /* Ready/LOAD/DS10 */
        if (off < 8u && (m->panel_leds & (1u << 8)) != 0u) {
            uint16_t sw = m->panel_switches ? m->panel_switches : 0x0001u;
            return (uint8_t)((sw >> off) & 1u);
        }
        return 0u;
    }
    /* TI-990/10 Interrupt / TILINE Timeout CRU (R12 = 0x1FC0 -> bit 15 = 0x0FEF) */
    if (m->mmu && bit_addr == 0x0FEFu) {
        return m->mmu->tiline_timeout ? 1u : 0u;
    }
    if (m->mmu && bit_addr >= TI990_MMU_CRU_BASE && bit_addr < TI990_MMU_CRU_BASE + 16u) {
        return ti990_mmu_cru_read(m->mmu, bit_addr);
    }
    /* Alias TI-911 VDT Console 0 (CRU 0x0100 -> bit_addr 0x0080..0x009F) & EIA 0x0000 to Ch 0 */
    if (bit_addr < 0x20u) {
        return tms99000_uart_cru_read(&m->ch[0].uart, (uint16_t)(m->ch[0].uart.cru_bit_base + bit_addr));
    }
    /* TI-911 VDTs: ST01..ST03 (CRU 0x0100/0x0120/0x0140 -> 0x0080..0x00AF, Ch 1..3) */
    if (bit_addr >= 0x0080u && bit_addr < (uint16_t)(0x0080u + TI990_V911_COUNT * 0x10u)) {
        uint8_t idx = (uint8_t)((bit_addr - 0x0080u) >> 4);
        uint8_t ch_id = (uint8_t)(idx + 1u);
        ti990_v911_t *v = &m->v911[idx];
        uint16_t off = (uint16_t)((bit_addr - 0x0080u) & 0x0Fu);
        if (!v->kb_ready) {
            int c = mux_chan_rx(&m->ch[ch_id]);
            if (c >= 0) {
                v->inchar = (uint8_t)c;
                v->kb_ready = true;
                if (m->cpu) tms99000_set_irq(m->cpu, 10u, true); /* 911 VDT IRQ Level 10 */
            }
        }
        if (off == 15u) { /* TB 15: Keyboard Ready */
            bool rdy = v->kb_ready;
            v->kb_ready = false;
            return rdy ? 1u : 0u;
        }
        if (!v->wrdsel) {
            if (off < 8u) {
                uint8_t sc = (v->cursor < TI990_V911_RAM_CELLS)
                    ? v->screen[v->cursor] : (uint8_t)' ';
                return (uint8_t)((sc >> off) & 1u); /* Readback has no cursor side effect. */
            }
            if (off < 15u) return (uint8_t)((v->inchar >> (off - 8u)) & 1u);
        } else {
            if (off <= 10u) return (uint8_t)((v->cursor >> off) & 1u); /* 11-bit cursor (24-line TI-911) */
            if (off == 11u) return (v->inchar & 0x80u) ? 1u : 0u;      /* TB 3: key bit 7 (GOLD/CMD) */
            if (off == 13u) return v->wrdsel_prev ? 1u : 0u;           /* TB 5: previous wrdsel state */
            return 0u; /* TB 6 (off 14): no keyboard error/overrun */
        }
        return 0u;
    }
    /* LP01 Line Printer (CRU 0x0180 -> bit_addr 0x00C0..0x00CF, bridged to Ch 2 /tmp/ti990_tty2) */
    if (bit_addr >= TI990_LP01_CRU_BASE && bit_addr < TI990_LP01_CRU_BASE + 16u) {
        uint16_t off = (uint16_t)(bit_addr - TI990_LP01_CRU_BASE);
        return (off == 0u || off == 15u) ? 1u : 0u;
    }
    for (uint8_t i = 0; i < TI990_MUX_CHANNELS; i++) {
        uint16_t base = m->ch[i].uart.cru_bit_base;
        if (bit_addr >= base && bit_addr < base + 0x20u) {
            return tms99000_uart_cru_read(&m->ch[i].uart, bit_addr);
        }
    }
    return 0u;
}

void ti990_mux_cru_write(void *ctx, uint16_t bit_addr, uint8_t val) {
    ti990_mux_t *m = (ti990_mux_t *)ctx;
    /* TI-990/10 Front Panel CRU (R12 = 0x1FE0 -> bit_addr 0x0FF0..0x0FFF) */
    if (bit_addr >= TI990_PANEL_CRU_BASE && bit_addr < TI990_PANEL_CRU_BASE + 16u) {
        uint16_t off = (uint16_t)(bit_addr - TI990_PANEL_CRU_BASE);
        if (val) m->panel_leds |= (uint16_t)(1u << off);
        else     m->panel_leds &= (uint16_t)~(1u << off);
        return;
    }
    /* TI-990/10 Interrupt / TILINE Timeout CRU (R12 = 0x1FC0 -> bit 15 = 0x0FEF) */
    if (m->mmu && bit_addr == 0x0FEFu) {
        if (!val) m->mmu->tiline_timeout = false;
        return;
    }
    if (m->mmu && bit_addr >= TI990_MMU_CRU_BASE && bit_addr < TI990_MMU_CRU_BASE + 16u) {
        ti990_mmu_cru_write(m->mmu, bit_addr, val);
        return;
    }
    if (bit_addr < 0x20u) {
        tms99000_uart_cru_write(&m->ch[0].uart, (uint16_t)(m->ch[0].uart.cru_bit_base + bit_addr), val);
        return;
    }
    /* TI-911 VDTs: ST01..ST03 (CRU 0x0100/0x0120/0x0140 -> 0x0080..0x00AF, Ch 1..3) */
    if (bit_addr >= 0x0080u && bit_addr < (uint16_t)(0x0080u + TI990_V911_COUNT * 0x10u)) {
        uint8_t idx = (uint8_t)((bit_addr - 0x0080u) >> 4);
        uint8_t ch_id = (uint8_t)(idx + 1u);
        ti990_v911_t *v = &m->v911[idx];
        uint16_t off = (uint16_t)((bit_addr - 0x0080u) & 0x0Fu);
        if (off == 15u) {
            v->wrdsel_prev = v->wrdsel;
            v->wrdsel = (val != 0u);
            v->stcr_seq = false;
            return;
        }
        if (!v->wrdsel) {
            if (off < 8u) {
                if (val) v->outchar |= (uint8_t)(1u << off);
                else     v->outchar &= (uint8_t)~(1u << off);
            }
            /* TI-911: data load, display strobe, and cursor motion are separate.
             * Behavior reference: Dave Pitts's bundled sim911.c / simdef.h.
             * AI-assisted correction: Academia Co-scientist / Academia.edu;
             * model/environment and validation limits are recorded in the notes.
             */
            if (off == 8u) { /* Both SBO 8 and SBZ 8 strobe the output latch. */
                uint8_t ch = (uint8_t)(v->outchar & 0x7Fu);
                uint8_t disp = (ch >= 0x20u && ch <= 0x7Eu) ? ch : (uint8_t)' ';
                if (v->cursor < TI990_V911_RAM_CELLS) v->screen[v->cursor] = disp;
                if (v->cursor < TI990_V911_VISIBLE) {
                    unsigned row = (unsigned)(v->cursor / TI990_V911_COLS) + 1u;
                    unsigned col = (unsigned)(v->cursor % TI990_V911_COLS) + 1u;
                    char esc[16];
                    int n = 0;
                    esc[n++] = '\x1b'; esc[n++] = '[';
                    if (row >= 10u) esc[n++] = (char)('0' + (row / 10u));
                    esc[n++] = (char)('0' + (row % 10u));
                    esc[n++] = ';';
                    if (col >= 10u) esc[n++] = (char)('0' + (col / 10u));
                    esc[n++] = (char)('0' + (col % 10u));
                    esc[n++] = 'H';
                    /* Always position before a glyph: also cancels VT delayed
                     * autowrap after column 80, including the bottom-right cell.
                     */
                    for (int k = 0; k < n; k++) mux_chan_tx(&m->ch[ch_id], (uint8_t)esc[k]);
                    mux_chan_tx(&m->ch[ch_id], disp);
                }
                v->last_cursor = 0xFFFFu; /* No host-position cache assumptions. */
            } else if (off == 10u) {
                /* Eleven-bit cursor: set decrements, reset increments.
                 * 1920..2047 are valid RAM addresses, but are not visible.
                 */
                v->cursor = val
                    ? (uint16_t)((v->cursor - 1u) & (TI990_V911_RAM_CELLS - 1u))
                    : (uint16_t)((v->cursor + 1u) & (TI990_V911_RAM_CELLS - 1u));
                v->last_cursor = 0xFFFFu;
            }
        } else if (off <= 10u) {
            if (val) v->cursor |= (uint16_t)(1u << off);
            else     v->cursor &= (uint16_t)~(1u << off);
        }
        return;
    }
    /* LP01 Line Printer (CRU 0x0180 -> bit_addr 0x00C0..0x00CF, bridged to Ch 2 /tmp/ti990_tty2) */
    if (bit_addr >= TI990_LP01_CRU_BASE && bit_addr < TI990_LP01_CRU_BASE + 16u) {
        uint16_t off = (uint16_t)(bit_addr - TI990_LP01_CRU_BASE);
        if (off < 8u) {
            if (val) m->lp01_char |= (uint8_t)(1u << off);
            else     m->lp01_char &= (uint8_t)~(1u << off);
            if (off == 7u) {
                uint8_t ch = (uint8_t)(m->lp01_char & 0x7Fu);
                if (ch == '\r' || ch == '\n' || ch == '\f' || (ch >= 0x20u && ch <= 0x7Eu)) {
                    mux_chan_tx(&m->ch[TI990_LP01_CHANNEL], ch);
                }
            }
        }
        return;
    }
    for (uint8_t i = 0; i < TI990_MUX_CHANNELS; i++) {
        uint16_t base = m->ch[i].uart.cru_bit_base;
        if (bit_addr >= base && bit_addr < base + 0x20u) {
            tms99000_uart_cru_write(&m->ch[i].uart, bit_addr, val);
            if (i >= 5u && i <= 8u && m->cpu && m->ch[i].uart.xbienb && m->ch[i].uart.tx_irq_pending) {
                tms99000_set_irq(m->cpu, 8u, true); /* ST05..ST08 EIA TX-empty IRQ Level 8 */
            }
            return;
        }
    }
}
