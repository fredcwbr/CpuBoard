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

static bool chan_rx_nonempty(const ti990_mux_chan_t *c) {
    return c && (c->rx_head != c->rx_tail);
}

static int chan_rx_pop(ti990_mux_chan_t *c) {
    if (!c || c->rx_head == c->rx_tail) return -1;
    uint8_t b = c->rx_buf[c->rx_tail];
    c->rx_tail = (uint8_t)((c->rx_tail + 1u) % TI990_MUX_RX_BUF_SIZE);
    return (int)b;
}

static int mux_chan_rx(void *ctx) {
    ti990_mux_chan_t *c = (ti990_mux_chan_t *)ctx;
    ti990_mux_poll_rx(c->parent);
    return chan_rx_pop(c);
}

static bool push_rx(ti990_mux_chan_t *c, uint8_t b) {
    uint8_t next = (uint8_t)((c->rx_head + 1u) % TI990_MUX_RX_BUF_SIZE);
    if (next == c->rx_tail) return false;
    c->rx_buf[c->rx_head] = b;
    c->rx_head = next;
    return true;
}

bool ti990_mux_send(ti990_mux_t *mux, uint8_t endpoint, uint8_t byte) {
    if (!mux || endpoint >= TI990_MUX_CHANNELS || !mux->raw_tx) return false;
    mux_chan_tx(&mux->ch[endpoint], byte);
    return true;
}

int ti990_mux_receive(ti990_mux_t *mux, uint8_t endpoint) {
    if (!mux || endpoint >= TI990_MUX_CHANNELS) return -1;
    int byte;
    if (endpoint >= 1u && endpoint <= TI990_V911_COUNT &&
        mux->v911[endpoint - 1u].kb_ready) {
        byte = mux->v911[endpoint - 1u].inchar;
        mux->v911[endpoint - 1u].kb_ready = false;
    } else {
        byte = chan_rx_pop(&mux->ch[endpoint]);
    }
    if (endpoint >= 1u && endpoint <= TI990_V911_COUNT) ti990_mux_refresh_irq10(mux);
    if (endpoint >= 5u && endpoint <= 8u) ti990_mux_refresh_irq8(mux);
    return byte;
}

void ti990_mux_transport_reset(ti990_mux_t *mux) {
    if (!mux) return;
    mux->link_epoch++;
    mux->rx_stalled = false;
    mux->rx_in_esc = false;
    mux->rx_active_ch = 0u;
    mux->tx_active_ch = 0xFFu;
    for (unsigned i = 0u; i < TI990_MUX_CHANNELS; i++) {
        mux->ch[i].rx_head = mux->ch[i].rx_tail = 0u;
        mux->ch[i].uart.rx_ready = false;
    }
    for (unsigned i = 0u; i < TI990_V911_COUNT; i++) mux->v911[i].kb_ready = false;
    ti990_mux_refresh_irq10(mux);
    ti990_mux_refresh_irq8(mux);
}

void ti990_mux_refresh_irq10(ti990_mux_t *mux) {
    if (!mux || !mux->cpu) return;
    bool any = false;
    for (unsigned i = 0u; i < TI990_V911_COUNT; i++) {
        if (mux->v911[i].kb_ready || chan_rx_nonempty(&mux->ch[i + 1u])) {
            any = true;
            break;
        }
    }
    tms99000_set_irq(mux->cpu, 10u, any);
}

void ti990_mux_refresh_irq8(ti990_mux_t *mux) {
    if (!mux || !mux->cpu) return;
    bool any = false;
    for (unsigned ch = 5u; ch <= 8u; ch++) {
        const tms99000_uart_t *u = &mux->ch[ch].uart;
        if (u->rx_ready || chan_rx_nonempty(&mux->ch[ch]) ||
            (u->xbienb && u->tx_irq_pending)) {
            any = true;
            break;
        }
    }
    tms99000_set_irq(mux->cpu, 8u, any);
}

void ti990_mux_refresh_lp_irq(ti990_mux_t *mux, uint8_t irq_level) {
    if (!mux || !mux->cpu || irq_level < 1u || irq_level > 15u) return;
    bool any = false;
    for (unsigned i = 0u; i < TI990_LP_MAX_COUNT; i++) {
        const ti990_lp_t *lp = &mux->lp[i];
        if (lp->enabled && lp->irq_en && lp->irq_level == irq_level && lp->irq_pending) {
            any = true;
            break;
        }
    }
    tms99000_set_irq(mux->cpu, irq_level, any);
}

static void refresh_all_lp_irqs(ti990_mux_t *mux) {
    if (!mux || !mux->cpu) return;
    uint16_t seen = (uint16_t)(1u << TI990_LP_DEFAULT_IRQ);
    for (unsigned i = 0u; i < TI990_LP_MAX_COUNT; i++) {
        uint8_t lvl = mux->lp[i].irq_level;
        if (lvl >= 1u && lvl <= 15u) seen |= (uint16_t)(1u << lvl);
    }
    for (uint8_t lvl = 1u; lvl <= 15u; lvl++) {
        if (seen & (uint16_t)(1u << lvl)) {
            ti990_mux_refresh_lp_irq(mux, lvl);
        }
    }
}

static bool deliver_rx(ti990_mux_t *mux, uint8_t ep, uint8_t b) {
    bool accepted;
    if (ep >= 1u && ep <= TI990_V911_COUNT) {
        ti990_v911_t *vdt = &mux->v911[ep - 1u];
        if (!vdt->kb_ready && !chan_rx_nonempty(&mux->ch[ep])) {
            vdt->inchar = b;
            vdt->kb_ready = true;
            accepted = true;
        } else {
            accepted = push_rx(&mux->ch[ep], b);
        }
        ti990_mux_refresh_irq10(mux);
    } else {
        accepted = push_rx(&mux->ch[ep], b);
        if (ep >= 5u && ep <= 8u) ti990_mux_refresh_irq8(mux);
    }
    return accepted;
}

static inline void sat_inc_u32(uint32_t *counter) {
    if (*counter != UINT32_MAX) (*counter)++;
}

void ti990_mux_snapshot_queue_stats(const ti990_mux_t *mux, ti990_mux_queue_stats_t *out) {
    if (!out) return;
    memset(out, 0, sizeof(*out));
    if (!mux) return;
    out->hol_wait_episodes = mux->rx_hol_wait_episodes;
    out->hol_wait_polls = mux->rx_hol_wait_polls;
    out->rx_stalled_now = mux->rx_stalled;
    out->held_rx_ch = mux->held_rx_ch;
    for (unsigned ep = 0u; ep < TI990_MUX_CHANNELS; ep++) {
        out->ep_wait_episodes[ep] = mux->ch[ep].rx_stalls;
        out->ep_wait_polls[ep] = mux->ch[ep].rx_wait_polls;
    }
}

void ti990_mux_reset_queue_stats(ti990_mux_t *mux) {
    if (!mux) return;
    mux->rx_hol_wait_episodes = 0u;
    mux->rx_hol_wait_polls = 0u;
    for (unsigned ep = 0u; ep < TI990_MUX_CHANNELS; ep++) {
        mux->ch[ep].rx_stalls = 0u;
        mux->ch[ep].rx_wait_polls = 0u;
    }
}

void ti990_mux_poll_rx(ti990_mux_t *mux) {
    if (!mux || !mux->raw_rx) return;
    if (mux->link_poll) mux->link_poll(mux->raw_ctx);
    if (mux->rx_stalled) {
        if (!deliver_rx(mux, mux->held_rx_ch, mux->held_rx_byte)) {
            /* Still blocked in the same episode: count retry poll separately from episode count. */
            sat_inc_u32(&mux->rx_hol_wait_polls);
            if (mux->held_rx_ch < TI990_MUX_CHANNELS) {
                sat_inc_u32(&mux->ch[mux->held_rx_ch].rx_wait_polls);
            }
            return;
        }
        mux->rx_stalled = false;
    }
    int v;
    unsigned budget = 256u; /* Bound continuous RX work; preserve partial selectors. */
    while (budget-- && (v = mux->raw_rx(mux->raw_ctx)) >= 0) {
        uint8_t b = (uint8_t)v;
        if (mux->rx_in_esc) {
            mux->rx_in_esc = false;
            if (b != TI990_MUX_ESC) {
                if (b >= '0' && b < (uint8_t)('0' + TI990_MUX_CHANNELS)) {
                    mux->rx_active_ch = (uint8_t)(b - '0');
                } else {
                    mux->rx_active_ch = 0xFFu;
                    sat_inc_u32(&mux->invalid_selectors);
                }
                continue;
            }
        } else if (b == TI990_MUX_ESC) {
            mux->rx_in_esc = true;
            continue;
        }
        if (mux->rx_active_ch >= TI990_MUX_CHANNELS) continue;
        if (!deliver_rx(mux, mux->rx_active_ch, b)) {
            mux->held_rx_ch = mux->rx_active_ch;
            mux->held_rx_byte = b;
            mux->rx_stalled = true; /* Transition into blocked HOL episode; no more raw reads. */
            sat_inc_u32(&mux->rx_hol_wait_episodes);
            sat_inc_u32(&mux->ch[mux->rx_active_ch].rx_stalls);
            break;
        }
    }
}

void ti990_mux_init(ti990_mux_t *mux, ti990_mux_raw_tx_fn tx, ti990_mux_raw_rx_fn rx, void *ctx) {
    memset(mux, 0, sizeof(*mux));
    mux->raw_tx = tx;
    mux->raw_rx = rx;
    mux->raw_ctx = ctx;
    mux->panel_ready = true;
    mux->tx_active_ch = 0xFFu; /* Explicit selector on first output after startup. */
    for (unsigned i = 0; i < TI990_V911_COUNT; i++) {
        mux->v911[i].last_cursor = 0xFFFFu;
        memset(mux->v911[i].screen, ' ', sizeof(mux->v911[i].screen));
    }
    for (unsigned i = 0; i < TI990_LP_MAX_COUNT; i++) {
        mux->lp[i].mux_ch = TI990_LP_NO_CHANNEL;
        mux->lp[i].irq_level = TI990_LP_DEFAULT_IRQ;
    }
    /* Default LP01 on CRU R12=0x0180 (bit_base 0x00C0), Ch 9, 7-bit default preserved */
    (void)ti990_mux_configure_lp(mux, 0u, TI990_LP01_CRU_BASE,
                                 TI990_LP01_CHANNEL, TI990_LP_DEFAULT_IRQ, false);

    mux->panel_switches = 0x0000u; /* Default: DS10 Unit 0 boot */

    for (uint8_t i = 0; i < TI990_MUX_CHANNELS; i++) {
        mux->ch[i].ch_id = i;
        mux->ch[i].parent = mux;
        if (i >= TI990_MUX_LEGACY_CHANNELS) continue; /* Raw/unbound, not a UART. */
        uint16_t cru_base = (i >= 5u && i <= 8u)
            ? (uint16_t)(0x0B80u + (i - 5u) * 0x20u) /* ST05..ST08 EIA TMS9902 @ CRU 0x1700..0x17C0 */
            : (uint16_t)(TMS_UART_DEFAULT_CRU_BASE + i * 0x20u);
        tms99000_uart_init(&mux->ch[i].uart, cru_base, mux_chan_tx, mux_chan_rx, &mux->ch[i]);
    }
}

void ti990_mux_reset_v911(ti990_mux_t *mux, uint8_t idx) {
    if (!mux || idx >= TI990_V911_COUNT) return;
    ti990_v911_t *v = &mux->v911[idx];
    v->wrdsel = false;
    v->wrdsel_prev = false;
    v->cursor = 0u;
    v->last_cursor = 0xFFFFu;
    v->outchar = 0u;
    v->inchar = 0u;
    v->kb_ready = false;
    v->stcr_seq = false;
    memset(v->screen, ' ', sizeof(v->screen));
    mux->ch[idx + 1u].rx_head = 0u;
    mux->ch[idx + 1u].rx_tail = 0u;
    if (mux->rx_stalled && mux->held_rx_ch == idx + 1u) mux->rx_stalled = false;
    ti990_mux_refresh_irq10(mux);
}

bool ti990_mux_configure_lp(ti990_mux_t *mux, uint8_t idx, uint16_t cru_bit_base,
                            uint8_t mux_ch, uint8_t irq_level, bool raw_8bit) {
    if (!mux || idx >= TI990_LP_MAX_COUNT) return false;
    if ((uint32_t)cru_bit_base + 16u > 0x1000u) return false;
    if (mux_ch != TI990_LP_NO_CHANNEL && mux_ch >= TI990_MUX_CHANNELS) return false;
    if (irq_level < 1u || irq_level > 15u || irq_level == 4u) return false; /* IRQ4 exclusive, never LP */

    /* Reject CRU overlap against other enabled LP slots before mutation */
    for (uint8_t i = 0u; i < TI990_LP_MAX_COUNT; i++) {
        if (i == idx || !mux->lp[i].enabled) continue;
        uint32_t a0 = cru_bit_base, a1 = a0 + 16u;
        uint32_t b0 = mux->lp[i].cru_bit_base, b1 = b0 + 16u;
        if ((a0 < b1) && (b0 < a1)) return false;
    }

    uint8_t old_irq = mux->lp[idx].irq_level;
    ti990_lp_t *lp = &mux->lp[idx];
    lp->enabled = true;
    lp->cru_bit_base = cru_bit_base;
    lp->mux_ch = mux_ch;
    lp->irq_level = irq_level;
    lp->out_latch = 0u;
    lp->ready = true;
    lp->irq_en = false;
    lp->irq_pending = false;
    lp->raw_8bit = raw_8bit;

    if (old_irq >= 1u && old_irq <= 15u && old_irq != irq_level) {
        ti990_mux_refresh_lp_irq(mux, old_irq);
    }
    ti990_mux_refresh_lp_irq(mux, irq_level);
    return true;
}

void ti990_mux_detach_lp(ti990_mux_t *mux, uint8_t idx) {
    if (!mux || idx >= TI990_LP_MAX_COUNT) return;
    uint8_t old_irq = mux->lp[idx].irq_level;
    mux->lp[idx].enabled = false;
    mux->lp[idx].mux_ch = TI990_LP_NO_CHANNEL;
    mux->lp[idx].out_latch = 0u;
    mux->lp[idx].ready = false;
    mux->lp[idx].irq_en = false;
    mux->lp[idx].irq_pending = false;
    if (old_irq >= 1u && old_irq <= 15u) {
        ti990_mux_refresh_lp_irq(mux, old_irq);
    }
}

void ti990_mux_reset_lp(ti990_mux_t *mux, uint8_t idx, bool reenable_irq) {
    if (!mux || idx >= TI990_LP_MAX_COUNT) return;
    ti990_lp_t *lp = &mux->lp[idx];
    if (!lp->enabled) return;
    lp->out_latch = 0u;
    lp->irq_pending = false;
    lp->ready = true;
    lp->irq_en = reenable_irq;
    lp->reset_count++;
    ti990_mux_refresh_lp_irq(mux, lp->irq_level);
}

void ti990_mux_reset(ti990_mux_t *mux) {
    if (!mux) return;
    mux->panel_leds = 0u;
    mux->panel_ready = true;
    for (uint8_t i = 0u; i < TI990_V911_COUNT; i++) {
        ti990_mux_reset_v911(mux, i);
    }
    for (uint8_t i = 0u; i < TI990_LP_MAX_COUNT; i++) {
        if (mux->lp[i].enabled) {
            ti990_mux_reset_lp(mux, i, false);
        }
    }
    mux->rx_in_esc = false;
    mux->rx_stalled = false;
    for (uint8_t i = 0; i < TI990_MUX_CHANNELS; i++) {
        mux->ch[i].rx_head = 0u;
        mux->ch[i].rx_tail = 0u;
        mux->ch[i].uart.rx_ready = false;
        mux->ch[i].uart.xbienb = false;
        mux->ch[i].uart.tx_irq_pending = false;
        mux->ch[i].uart.ldctrl = false;
    }
    ti990_mux_refresh_irq10(mux);
    ti990_mux_refresh_irq8(mux);
    refresh_all_lp_irqs(mux);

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

static ti990_lp_t *find_lp_for_cru(ti990_mux_t *m, uint16_t bit_addr, uint16_t *out_off) {
    for (unsigned i = 0u; i < TI990_LP_MAX_COUNT; i++) {
        ti990_lp_t *lp = &m->lp[i];
        if (!lp->enabled) continue;
        if (bit_addr >= lp->cru_bit_base && bit_addr < (uint16_t)(lp->cru_bit_base + 16u)) {
            if (out_off) *out_off = (uint16_t)(bit_addr - lp->cru_bit_base);
            return lp;
        }
    }
    return NULL;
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
    /* Alias EIA 0x0000..0x001F to Ch 0 */
    if (bit_addr < 0x20u) {
        return tms99000_uart_cru_read(&m->ch[0].uart, (uint16_t)(m->ch[0].uart.cru_bit_base + bit_addr));
    }
    /* TI-911 VDTs: ST01..ST04 (CRU 0x0100..0x0160 -> bit_addr 0x0080..0x00BF, Ch 1..4) */
    if (bit_addr >= 0x0080u && bit_addr < (uint16_t)(0x0080u + TI990_V911_COUNT * 0x10u)) {
        uint8_t idx = (uint8_t)((bit_addr - 0x0080u) >> 4);
        uint8_t ch_id = (uint8_t)(idx + 1u);
        ti990_v911_t *v = &m->v911[idx];
        uint16_t off = (uint16_t)((bit_addr - 0x0080u) & 0x0Fu);
        if (off == 15u) { /* TB 15: Keyboard Ready */
            /* Only pop queued RX bytes on TB 15, never mid-STCR (off 8..14) */
            if (!v->kb_ready) {
                int c = mux_chan_rx(&m->ch[ch_id]);
                if (c >= 0) {
                    v->inchar = (uint8_t)c;
                    v->kb_ready = true;
                }
            }
            bool rdy = v->kb_ready;
            v->kb_ready = false;
            /* Recompute aggregate IRQ10 so sibling V911s or queued bursts are never stranded */
            ti990_mux_refresh_irq10(m);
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
    /* Configured Line Printers (default LP01 @ CRU R12=0x0180 -> bit_addr 0x00C0..0x00CF) */
    uint16_t lp_off = 0u;
    ti990_lp_t *lp = find_lp_for_cru(m, bit_addr, &lp_off);
    if (lp) {
        if (lp_off == 15u) {
            /* W3 DX10 PCM shared-IRQ14 pending probe (R12 = base + >001E, TB 0):
             * non-destructive and enable-gated so disabled LPs do not steal dispatch. */
            return (lp->irq_en && lp->irq_pending) ? 1u : 0u;
        }
        if (lp_off == 13u) return lp->ready ? 0u : 1u; /* LPDSR ready gate: 0=ready, 1=busy */
        if (lp_off == 11u || lp_off == 14u) return 1u;
        if (lp_off == 0u) return lp->ready ? 1u : 0u;
        return 0u;
    }
    for (uint8_t i = 0; i < TI990_MUX_LEGACY_CHANNELS; i++) {
        uint16_t base = m->ch[i].uart.cru_bit_base;
        if (bit_addr >= base && bit_addr < base + 0x20u) {
            uint8_t bit = tms99000_uart_cru_read(&m->ch[i].uart, bit_addr);
            if (i >= 5u && i <= 8u) {
                ti990_mux_refresh_irq8(m);
            }
            return bit;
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
    /* TI-911 VDTs: ST01..ST04 (CRU 0x0100..0x0160 -> bit_addr 0x0080..0x00BF, Ch 1..4) */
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
    /* Configured Line Printers (default LP01 @ CRU R12=0x0180 -> bit_addr 0x00C0..0x00CF) */
    uint16_t lp_off = 0u;
    ti990_lp_t *lp = find_lp_for_cru(m, bit_addr, &lp_off);
    if (lp) {
        if (lp_off < 8u) {
            if (val) lp->out_latch |= (uint8_t)(1u << lp_off);
            else     lp->out_latch &= (uint8_t)~(1u << lp_off);
            if (lp_off == 7u && lp->ready) {
                if (lp->mux_ch < TI990_MUX_CHANNELS) {
                    if (lp->raw_8bit) {
                        mux_chan_tx(&m->ch[lp->mux_ch], lp->out_latch);
                    } else {
                        uint8_t ch = (uint8_t)(lp->out_latch & 0x7Fu);
                        if (ch == '\r' || ch == '\n' || ch == '\f' ||
                            (ch >= 0x20u && ch <= 0x7Eu)) {
                            mux_chan_tx(&m->ch[lp->mux_ch], ch);
                        }
                    }
                }
                lp->irq_pending = true;
                ti990_mux_refresh_lp_irq(m, lp->irq_level);
            }
        } else if (lp_off == 14u) {
            if (val) {
                /* SBO 14 (DX10 LPDSR): enable LP IRQ with coalesced initial-ready event */
                bool was = lp->irq_en;
                lp->irq_en = true;
                if (!was && lp->ready && !lp->irq_pending) {
                    lp->irq_pending = true;
                }
            } else {
                /* SBZ 14 (DX10 LPDSR): disable delivery while retaining local pending */
                lp->irq_en = false;
            }
            ti990_mux_refresh_lp_irq(m, lp->irq_level);
        } else if (lp_off == 15u) {
            if (val) {
                /* SBO 15: W1-compatible enable printer interrupt generation */
                lp->irq_en = true;
            } else {
                /* SBZ 15 (DX10 LPINT): acknowledge this LP's pending IRQ; recompute level */
                lp->irq_pending = false;
            }
            ti990_mux_refresh_lp_irq(m, lp->irq_level);
        }
        return;
    }
    for (uint8_t i = 0; i < TI990_MUX_LEGACY_CHANNELS; i++) {
        uint16_t base = m->ch[i].uart.cru_bit_base;
        if (bit_addr >= base && bit_addr < base + 0x20u) {
            tms99000_uart_cru_write(&m->ch[i].uart, bit_addr, val);
            if (i >= 5u && i <= 8u) {
                tms99000_uart_t *u = &m->ch[i].uart;
                if (bit_addr == (uint16_t)(base + 31u) && val) {
                    u->rx_ready = false;
                    m->ch[i].rx_head = 0u;
                    m->ch[i].rx_tail = 0u;
                    if (m->rx_stalled && m->held_rx_ch == i) m->rx_stalled = false;
                }
                ti990_mux_refresh_irq8(m);
            }
            return;
        }
    }
}
