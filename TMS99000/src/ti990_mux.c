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
            /* Channel 1 is directly bridged to TI-911 VDT (avoid double-delivery via ch[1] ring) */
            if (mux->rx_active_ch == 1u) {
                mux->v911_inchar = b;
                mux->v911_kb_ready = true;
                if (mux->cpu) tms99000_set_irq(mux->cpu, 10u, true);
            } else {
                push_rx(&mux->ch[mux->rx_active_ch], b);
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
    mux->v911_last_cursor = 0xFFFFu;
    memset(mux->v911_screen, ' ', sizeof(mux->v911_screen));
    mux->panel_switches = 0x0000u; /* Default: DS10 Unit 0 boot */

    for (uint8_t i = 0; i < TI990_MUX_CHANNELS; i++) {
        mux->ch[i].ch_id = i;
        mux->ch[i].parent = mux;
        uint16_t cru_base = (uint16_t)(TMS_UART_DEFAULT_CRU_BASE + i * 0x20u);
        tms99000_uart_init(&mux->ch[i].uart, cru_base, mux_chan_tx, mux_chan_rx, &mux->ch[i]);
    }
}

void ti990_mux_reset(ti990_mux_t *mux) {
    if (!mux) return;
    mux->panel_leds = 0u;
    mux->panel_ready = true;
    mux->v911_wrdsel = false;
    mux->v911_wrdsel_prev = false;
    mux->v911_cursor = 0u;
    mux->v911_last_cursor = 0xFFFFu;
    mux->v911_kb_ready = false;
    mux->v911_stcr_seq = false;
    mux->rx_in_esc = false;
    for (uint8_t i = 0; i < TI990_MUX_CHANNELS; i++) {
        mux->ch[i].rx_head = 0u;
        mux->ch[i].rx_tail = 0u;
    }
    memset(mux->v911_screen, ' ', sizeof(mux->v911_screen));
    /* Clear host VDT framebuffer & terminal on Channel 1, then return to Channel 0 */
    static const char cls[] = "\x1b[2J\x1b[H";
    for (unsigned i = 0; i < sizeof(cls) - 1u; i++) {
        mux_chan_tx(&mux->ch[1], (uint8_t)cls[i]);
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
    /* TI-911 VDT Console 0 (CRU 0x0100 -> bit_addr 0x0080..0x008F, bridged to Ch 1 /tmp/ti990_tty1) */
    if (bit_addr >= 0x0080u && bit_addr < 0x0090u) {
        uint16_t off = (uint16_t)(bit_addr - 0x0080u);
        if (!m->v911_kb_ready) {
            int c = mux_chan_rx(&m->ch[1]);
            if (c >= 0) {
                m->v911_inchar = (uint8_t)c;
                m->v911_kb_ready = true;
                if (m->cpu) tms99000_set_irq(m->cpu, 10u, true); /* 911 VDT 0 IRQ Level 10 */
            }
        }
        if (off == 15u) { /* TB 15: Keyboard Ready */
            bool rdy = m->v911_kb_ready;
            m->v911_kb_ready = false;
            return rdy ? 1u : 0u;
        }
        if (!m->v911_wrdsel) {
            if (off < 8u) {
                uint8_t sc = (m->v911_cursor < 1920u) ? m->v911_screen[m->v911_cursor] : (uint8_t)' ';
                uint8_t bit = (uint8_t)((sc >> off) & 1u);
                if (off == 6u) m->v911_cursor = (uint16_t)((m->v911_cursor + 1u) % 1920u);
                return bit;
            }
            if (off < 15u) return (uint8_t)((m->v911_inchar >> (off - 8u)) & 1u);
        } else {
            if (off <= 10u) return (uint8_t)((m->v911_cursor >> off) & 1u); /* 11-bit cursor (24-line TI-911) */
            if (off == 11u) return (m->v911_inchar & 0x80u) ? 1u : 0u;     /* TB 3: key bit 7 (GOLD/CMD) */
            if (off == 13u) return m->v911_wrdsel_prev ? 1u : 0u;          /* TB 5: previous wrdsel state */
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
    /* TI-911 VDT Console 0 (CRU 0x0100 -> bit_addr 0x0080..0x008F, bridged to Ch 1 /tmp/ti990_tty1) */
    if (bit_addr >= 0x0080u && bit_addr < 0x0090u) {
        uint16_t off = (uint16_t)(bit_addr - 0x0080u);
        if (off == 15u) {
            m->v911_wrdsel_prev = m->v911_wrdsel;
            m->v911_wrdsel = (val != 0u);
            m->v911_stcr_seq = false;
            return;
        }
        if (!m->v911_wrdsel) {
            if (off < 8u) {
                if (val) m->v911_outchar |= (uint8_t)(1u << off);
                else     m->v911_outchar &= (uint8_t)~(1u << off);
            }
            if (off == 6u || (off == 10u && val != 0u)) {
                if (m->v911_cursor != m->v911_last_cursor && m->v911_cursor < 1920u) {
                    unsigned row = (unsigned)(m->v911_cursor / 80u) + 1u;
                    unsigned col = (unsigned)(m->v911_cursor % 80u) + 1u;
                    char esc[16];
                    int n = 0;
                    esc[n++] = '\x1b'; esc[n++] = '[';
                    if (row >= 10u) esc[n++] = (char)('0' + (row / 10u));
                    esc[n++] = (char)('0' + (row % 10u));
                    esc[n++] = ';';
                    if (col >= 10u) esc[n++] = (char)('0' + (col / 10u));
                    esc[n++] = (char)('0' + (col % 10u));
                    esc[n++] = 'H';
                    for (int k = 0; k < n; k++) mux_chan_tx(&m->ch[1], (uint8_t)esc[k]);
                }
                uint8_t disp;
                if (off == 10u) {
                    disp = (uint8_t)' '; /* TI-911 CRU bit 10 (wrdsel=0): erase char & advance */
                } else {
                    uint8_t ch = (uint8_t)(m->v911_outchar & 0x7Fu);
                    disp = (ch >= 0x20u && ch <= 0x7Eu) ? ch : (uint8_t)' ';
                }
                if (m->v911_cursor < 1920u) m->v911_screen[m->v911_cursor] = disp;
                mux_chan_tx(&m->ch[1], disp);
                m->v911_cursor = (uint16_t)((m->v911_cursor + 1u) % 1920u);
                m->v911_last_cursor = m->v911_cursor;
            }
        } else if (off <= 10u) {
            if (val) m->v911_cursor |= (uint16_t)(1u << off);
            else     m->v911_cursor &= (uint16_t)~(1u << off);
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
                    mux_chan_tx(&m->ch[2], ch);
                }
            }
        }
        return;
    }
    for (uint8_t i = 0; i < TI990_MUX_CHANNELS; i++) {
        uint16_t base = m->ch[i].uart.cru_bit_base;
        if (bit_addr >= base && bit_addr < base + 0x20u) {
            tms99000_uart_cru_write(&m->ch[i].uart, bit_addr, val);
            return;
        }
    }
}
