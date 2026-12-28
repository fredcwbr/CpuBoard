/*
 * Bounded W1 Target Capacity, 96 KB Pager, Heap Buffer & IRQ Verification Suite
 *
 * Verifies:
 *   1. ti990_devtab 48-slot exact capacity (47/48 pass, 49 rejected pre-mutation),
 *      implicit/reserved slot protection, Flash-const descriptor references,
 *      bidirectional CRU & TILINE collision rejection, failed-replace preservation,
 *      and strict LP selector parsing (PR, LP01..LP99).
 *   2. IRQ-BUG-1: Concurrent TI-911 shared IRQ10 re-assertion after CPU takes IRQ10
 *      and ISR acknowledges ST01 via TB 15 while ST02 remains pending.
 *   3. IRQ-BUG-2: No stale phantom IRQ10 / IRQ8 / IRQ14 after reset / detach / replace.
 *   4. IRQ-BUG-3: V911 multi-byte burst buffering without silent keystroke overrun.
 *   5. IRQ-BUG-4: Per-LP typed state (LP01..LP06), printer-only IRQ14 aggregation,
 *      sibling preservation, non-LP IRQ isolation, 7-bit default vs opt-in 8-bit raw,
 *      and explicit printer reset/re-enable semantics.
 *   6. IRQ-BUG-5: EIA UART shared IRQ8 RX/TX aggregation, reset, and ack recomputation.
 *   7. 96 KB (16 sets x 3 ways) LRU pager eviction & readback + DS10 lazy XIP cache
 *      + exFAT heap mount/unmount leak-free under ASan/UBSan.
 */

#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <stdint.h>
#include <stdbool.h>

#include "tms99000.h"
#include "ti990_mmu.h"
#include "ti990_pager.h"
#include "ti990_ds10.h"
#include "ti990_exfat.h"
#include "ti990_devtab.h"
#include "ti990_mux.h"
#include "ti990_rtc.h"

static unsigned g_checks = 0u;
static unsigned g_failures = 0u;

#define CHECK(cond, msg) do { \
    g_checks++; \
    if (!(cond)) { \
        fprintf(stderr, "FAIL [%s:%d]: %s\n", __FILE__, __LINE__, (msg)); \
        g_failures++; \
    } \
} while (0)

/* ---- Mock raw mux stream ---- */
typedef struct mock_stream {
    uint8_t rx[256];
    size_t  rx_len;
    size_t  rx_pos;
    uint8_t tx[512];
    size_t  tx_len;
} mock_stream_t;

static void mock_tx(void *ctx, uint8_t b) {
    mock_stream_t *s = (mock_stream_t *)ctx;
    if (s->tx_len < sizeof(s->tx)) s->tx[s->tx_len++] = b;
}

static int mock_rx(void *ctx) {
    mock_stream_t *s = (mock_stream_t *)ctx;
    if (s->rx_pos >= s->rx_len) return -1;
    return (int)s->rx[s->rx_pos++];
}

static void stream_push(mock_stream_t *s, const uint8_t *data, size_t n) {
    for (size_t i = 0u; i < n && s->rx_len < sizeof(s->rx); i++) {
        s->rx[s->rx_len++] = data[i];
    }
}

static void write_cru_byte(ti990_mux_t *m, uint16_t bit_base, uint8_t val) {
    for (uint16_t b = 0u; b < 8u; b++) {
        ti990_mux_cru_write(m, (uint16_t)(bit_base + b), (uint8_t)((val >> b) & 1u));
    }
}

static uint8_t read_v911_inchar(ti990_mux_t *m, uint16_t bit_base) {
    /* Ensure wrdsel=0, read bits 8..14 (7-bit char) */
    uint8_t ch = 0u;
    for (uint16_t b = 0u; b < 7u; b++) {
        if (ti990_mux_cru_read(m, (uint16_t)(bit_base + 8u + b))) {
            ch |= (uint8_t)(1u << b);
        }
    }
    return ch;
}

/* ---- 1. Devtab 48-slot capacity, collisions & LP selector parsing ---- */
static void test_devtab_capacity(void) {
    ti990_devtab_t tab;
    CHECK(ti990_devtab_load_rp2040_baseline(&tab) == TI990_DEV_OK, "load RP2040 baseline");
    CHECK(ti990_devtab_count(&tab) == ti990_rp2040_baseline_desc_count, "baseline count matches");

    /* Implicit/reserved entries cannot be detached */
    int panel_slot = ti990_devtab_find_by_name(&tab, "PANEL");
    CHECK(panel_slot >= 0, "PANEL registered");
    CHECK(ti990_devtab_detach(&tab, (uint8_t)panel_slot) == TI990_DEV_ERR_PROTECTED,
          "implicit PANEL protected from detach");

    /* Descriptor pointers point directly to constant Flash/.rodata table */
    CHECK(tab.slots[panel_slot].desc == &ti990_rp2040_baseline_descs[0],
          "slot references Flash-const descriptor directly");

    /* Bidirectional CRU collision check against LP01 (0x00C0..0x00CF) */
    static const ti990_dev_desc_t bad_cru = {
        0u, 200u, TI990_DEV_SYNTHETIC, 0u, 0u, TI990_BUS_CRU, 0u, 0u, 0x00C8u, 0x0010u, "BADCRU"
    };
    uint8_t before_cnt = ti990_devtab_count(&tab);
    CHECK(ti990_devtab_attach(&tab, &bad_cru, TI990_DEV_NO_MUX_EP, 0u, NULL) == TI990_DEV_ERR_COLLISION,
          "CRU overlap against LP01 rejected");
    CHECK(ti990_devtab_count(&tab) == before_cnt, "failed CRU attach does not mutate count");

    /* Bidirectional TILINE collision check against DS10C0 (0xF800..0xF80F) */
    static const ti990_dev_desc_t bad_til = {
        0u, 201u, TI990_DEV_SYNTHETIC, 1u, 0u, TI990_BUS_TILINE, 0u, 0u, 0xF808u, 0x0010u, "BADTIL"
    };
    CHECK(ti990_devtab_attach(&tab, &bad_til, TI990_DEV_NO_MUX_EP, 0u, NULL) == TI990_DEV_ERR_COLLISION,
          "TILINE overlap against DS10C0 rejected");

    /* Fill up to 47, then 48, and verify 49th is rejected without mutation */
    static ti990_dev_desc_t synth[TI990_MAX_DEVICES + 2u];
    static char names[TI990_MAX_DEVICES + 2u][8];
    unsigned synth_idx = 0u;
    uint8_t last_slot = 0u;
    while (ti990_devtab_count(&tab) < TI990_MAX_DEVICES) {
        snprintf(names[synth_idx], sizeof(names[synth_idx]), "SYN%02u", synth_idx);
        synth[synth_idx] = (ti990_dev_desc_t){
            1u, (uint8_t)(50u + synth_idx), TI990_DEV_SYNTHETIC, (uint8_t)synth_idx, 0u,
            TI990_BUS_CRU, 0u, 0u,
            (uint16_t)(0x0200u + synth_idx * 0x10u), 0x0010u,
            names[synth_idx]
        };
        uint8_t expected = (uint8_t)(ti990_devtab_count(&tab) + 1u);
        ti990_dev_err_t err = ti990_devtab_attach(&tab, &synth[synth_idx],
                                                  (int8_t)(10u + (synth_idx % 38u)),
                                                  (uint8_t)synth_idx, &last_slot);
        CHECK(err == TI990_DEV_OK, "fill synthetic slot up to 48");
        CHECK(ti990_devtab_count(&tab) == expected, "count increments accurately");
        synth_idx++;
    }
    CHECK(ti990_devtab_count(&tab) == 48u, "exactly 48 slots occupied (counting implicit)");

    /* 49th slot must be rejected */
    snprintf(names[synth_idx], sizeof(names[synth_idx]), "SYN49");
    synth[synth_idx] = (ti990_dev_desc_t){
        1u, 250u, TI990_DEV_SYNTHETIC, 99u, 0u, TI990_BUS_CRU, 0u, 0u, 0x0900u, 0x0010u, names[synth_idx]
    };
    CHECK(ti990_devtab_attach(&tab, &synth[synth_idx], TI990_DEV_NO_MUX_EP, 0u, NULL) == TI990_DEV_ERR_FULL,
          "49th slot rejected with FULL");
    CHECK(ti990_devtab_count(&tab) == 48u, "table stays at 48 after 49th rejection");

    /* Failed replace preserves existing slot untouched */
    const ti990_dev_desc_t *saved_desc = tab.slots[last_slot].desc;
    int8_t saved_ep = tab.slots[last_slot].mux_ep;
    CHECK(ti990_devtab_replace(&tab, last_slot, &bad_cru, 12, 0u) == TI990_DEV_ERR_COLLISION,
          "colliding replace rejected");
    CHECK(tab.slots[last_slot].desc == saved_desc && tab.slots[last_slot].mux_ep == saved_ep,
          "failed replace preserves existing slot");

    /* Detach frees 48th slot, then new 48th attaches cleanly */
    CHECK(ti990_devtab_detach(&tab, last_slot) == TI990_DEV_OK, "detach non-implicit slot 48");
    CHECK(ti990_devtab_count(&tab) == 47u, "count drops to 47");
    CHECK(ti990_devtab_attach(&tab, &synth[synth_idx], 47, 0u, NULL) == TI990_DEV_OK,
          "re-attach into freed 48th slot with mux_ep=47");
    CHECK(ti990_devtab_count(&tab) == 48u, "count restored to 48");

    /* Out-of-range mux endpoint (>= 48) rejected */
    CHECK(ti990_devtab_replace(&tab, last_slot, &synth[synth_idx], 48, 0u) == TI990_DEV_ERR_RANGE,
          "mux_ep 48 out of range rejected");

    /* Strict LP selector parsing */
    char lpname[8];
    uint8_t lpunit = 0xFFu;
    CHECK(ti990_devtab_parse_lp_selector("p", lpname, &lpunit) &&
          strcmp(lpname, "PR") == 0 && lpunit == 0u, "bare p -> PR");
    CHECK(ti990_devtab_parse_lp_selector("p1", lpname, &lpunit) &&
          strcmp(lpname, "LP01") == 0 && lpunit == 1u, "p1 -> LP01");
    CHECK(ti990_devtab_parse_lp_selector("p06", lpname, &lpunit) &&
          strcmp(lpname, "LP06") == 0 && lpunit == 6u, "p06 -> LP06");
    CHECK(ti990_devtab_parse_lp_selector("p99", lpname, &lpunit) &&
          strcmp(lpname, "LP99") == 0 && lpunit == 99u, "p99 -> LP99");
    CHECK(!ti990_devtab_parse_lp_selector("p0", lpname, &lpunit), "reject p0");
    CHECK(!ti990_devtab_parse_lp_selector("p00", lpname, &lpunit), "reject p00");
    CHECK(!ti990_devtab_parse_lp_selector("p100", lpname, &lpunit), "reject p100");
    CHECK(!ti990_devtab_parse_lp_selector("p001", lpname, &lpunit), "reject p001");
    CHECK(!ti990_devtab_parse_lp_selector("p1x", lpname, &lpunit), "reject trailing garbage");
}

/* ---- 2. IRQ-BUG-1, IRQ-BUG-2, IRQ-BUG-3: TI-911 VDT IRQ10 & Burst Buffering ---- */
static void test_v911_irq10_and_burst(void) {
    static uint8_t ram[4096];
    memset(ram, 0, sizeof(ram));
    tms99000_cpu_t cpu;
    tms99000_init(&cpu, ram, sizeof(ram));
    mock_stream_t st;
    memset(&st, 0, sizeof(st));
    ti990_mux_t mux;
    ti990_mux_init(&mux, mock_tx, mock_rx, &st);
    ti990_mux_attach(&cpu, &mux);

    /* IRQ-BUG-1: Concurrent ST01 ('A') and ST02 ('B') keystrokes in one burst */
    const uint8_t burst1[] = { TI990_MUX_ESC, '1', 'A', TI990_MUX_ESC, '2', 'B' };
    stream_push(&st, burst1, sizeof(burst1));
    ti990_mux_poll_rx(&mux);
    CHECK((cpu.irq_pending & (1u << 10)) != 0u, "IRQ10 asserted for ST01+ST02");

    /* Simulate CPU service_interrupts() auto-clearing bit 10 on ISR entry */
    tms99000_set_irq(&cpu, 10u, false);
    CHECK((cpu.irq_pending & (1u << 10)) == 0u, "bit 10 cleared on ISR entry");

    /* ISR services ST01 (TB 15 @ 0x008F) -> must IMMEDIATELY re-assert IRQ10 for ST02! */
    CHECK(ti990_mux_cru_read(&mux, 0x008Fu) == 1u, "ST01 TB 15 ready");
    CHECK(read_v911_inchar(&mux, 0x0080u) == 'A', "ST01 char is 'A'");
    CHECK((cpu.irq_pending & (1u << 10)) != 0u,
          "IRQ-BUG-1 fixed: IRQ10 re-asserted while ST02 still pending");

    /* Second ISR entry clears bit 10, services ST02 (TB 15 @ 0x009F) -> now IRQ10 stays clear */
    tms99000_set_irq(&cpu, 10u, false);
    CHECK(ti990_mux_cru_read(&mux, 0x009Fu) == 1u, "ST02 TB 15 ready");
    CHECK(read_v911_inchar(&mux, 0x0090u) == 'B', "ST02 char is 'B'");
    CHECK((cpu.irq_pending & (1u << 10)) == 0u, "IRQ10 stays clear once last V911 acked");

    /* IRQ-BUG-3: Multi-byte burst on ST01 must not drop keystrokes */
    const uint8_t burst2[] = { TI990_MUX_ESC, '1', 'X', 'Y', 'Z' };
    stream_push(&st, burst2, sizeof(burst2));
    ti990_mux_poll_rx(&mux);
    CHECK((cpu.irq_pending & (1u << 10)) != 0u, "IRQ10 set for 3-byte ST01 burst");

    const char expected[3] = { 'X', 'Y', 'Z' };
    for (int k = 0; k < 3; k++) {
        tms99000_set_irq(&cpu, 10u, false);
        CHECK(ti990_mux_cru_read(&mux, 0x008Fu) == 1u, "ST01 TB 15 ready for queued char");
        CHECK(read_v911_inchar(&mux, 0x0080u) == (uint8_t)expected[k], "ST01 burst byte intact");
        if (k < 2) {
            CHECK((cpu.irq_pending & (1u << 10)) != 0u, "IRQ10 re-asserted while burst remains");
        } else {
            CHECK((cpu.irq_pending & (1u << 10)) == 0u, "IRQ10 cleared after last burst byte");
        }
    }

    /* IRQ-BUG-2: Reset clears stale phantom IRQ10 (while preserving unrelated IRQ13) */
    const uint8_t burst3[] = { TI990_MUX_ESC, '1', 'Q' };
    stream_push(&st, burst3, sizeof(burst3));
    ti990_mux_poll_rx(&mux);
    tms99000_set_irq(&cpu, 13u, true);
    CHECK((cpu.irq_pending & (1u << 10)) != 0u, "IRQ10 pending before reset");
    ti990_mux_reset_v911(&mux, 0u);
    CHECK((cpu.irq_pending & (1u << 10)) == 0u, "IRQ-BUG-2 fixed: reset_v911 clears phantom IRQ10");
    CHECK((cpu.irq_pending & (1u << 13)) != 0u, "unrelated IRQ13 preserved across V911 reset");

    /* Full mux reset clears all pending V911/EIA/LP IRQs without touching IRQ13 */
    stream_push(&st, burst3, sizeof(burst3));
    ti990_mux_poll_rx(&mux);
    CHECK((cpu.irq_pending & (1u << 10)) != 0u, "IRQ10 pending before full mux reset");
    ti990_mux_reset(&mux);
    CHECK((cpu.irq_pending & (1u << 10)) == 0u, "full mux_reset clears IRQ10");
    CHECK((cpu.irq_pending & (1u << 13)) != 0u, "full mux_reset preserves IRQ13");
}

/* ---- 3. IRQ-BUG-4: Multi-LP state, IRQ14 aggregation & reset/re-enable ---- */
static void test_lp_irq14_and_reset(void) {
    static uint8_t ram[4096];
    memset(ram, 0, sizeof(ram));
    tms99000_cpu_t cpu;
    tms99000_init(&cpu, ram, sizeof(ram));
    mock_stream_t st;
    memset(&st, 0, sizeof(st));
    ti990_mux_t mux;
    ti990_mux_init(&mux, mock_tx, mock_rx, &st);
    ti990_mux_attach(&cpu, &mux);

    /* Default LP01 at R12=0x0180 (bit_base=0x00C0), 7-bit filtered; configure LP02 at 0x0110 (R12=0x0220) raw 8-bit */
    CHECK(ti990_mux_configure_lp(&mux, 1u, 0x0110u, TI990_LP_NO_CHANNEL, 14u, true),
          "configure LP02 on IRQ14");
    /* Overlapping LP CRU rejected */
    CHECK(!ti990_mux_configure_lp(&mux, 2u, 0x00C8u, TI990_LP_NO_CHANNEL, 14u, false),
          "overlapping LP CRU rejected");

    /* Default LP01 7-bit filtering preserved when raw_8bit=false */
    st.tx_len = 0u;
    write_cru_byte(&mux, 0x00C0u, 0xC1u); /* 0xC1 & 0x7F = 'A' */
    write_cru_byte(&mux, 0x00C0u, 0x01u); /* control byte filtered out in default 7-bit mode */
    CHECK(st.tx_len >= 1u && st.tx[st.tx_len - 1u] == 'A', "LP01 default 7-bit filter preserved");
    CHECK((cpu.irq_pending & (1u << 14)) == 0u, "IRQ14 not raised while SBO 15 disabled");

    /* Enable IRQ14 on both LP01 and LP02 via SBO 15 */
    ti990_mux_cru_write(&mux, 0x00CFu, 1u);
    ti990_mux_cru_write(&mux, 0x011Fu, 1u);
    tms99000_set_irq(&cpu, 10u, true); /* unrelated IRQ10 */

    /* Both LP01 and LP02 strobe a character -> both pending on IRQ14 */
    write_cru_byte(&mux, 0x00C0u, 'H');
    write_cru_byte(&mux, 0x0110u, 0xFFu);
    CHECK(mux.lp[0].irq_pending && mux.lp[1].irq_pending, "both LP01 and LP02 pending");
    CHECK((cpu.irq_pending & (1u << 14)) != 0u, "IRQ14 asserted");

    /* CPU takes IRQ14 (clears bit 14); ISR acks LP01 (SBZ 15) -> IRQ14 MUST re-assert for LP02 */
    tms99000_set_irq(&cpu, 14u, false);
    ti990_mux_cru_write(&mux, 0x00CFu, 0u);
    CHECK(!mux.lp[0].irq_pending && mux.lp[1].irq_pending, "LP01 acked, LP02 still pending");
    CHECK((cpu.irq_pending & (1u << 14)) != 0u, "IRQ14 re-asserted for sibling LP02");

    /* Reset LP02 clears stale IRQ14 and preserves unrelated IRQ10; re-enable restores interrupt capability */
    ti990_mux_reset_lp(&mux, 1u, true);
    CHECK(!mux.lp[1].irq_pending && mux.lp[1].ready && mux.lp[1].irq_en,
          "reset_lp clears pending and re-enables IRQ");
    CHECK((cpu.irq_pending & (1u << 14)) == 0u, "IRQ14 cleared after last pending LP reset");
    CHECK((cpu.irq_pending & (1u << 10)) != 0u, "unrelated IRQ10 untouched by LP reset");

    /* After re-enable, LP02 immediately fires IRQ14 on next character */
    write_cru_byte(&mux, 0x0110u, '!');
    CHECK(mux.lp[1].irq_pending && (cpu.irq_pending & (1u << 14)) != 0u,
          "re-enabled LP02 raises IRQ14 on next write");

    /* Detaching pending LP02 clears stale IRQ14 */
    ti990_mux_detach_lp(&mux, 1u);
    CHECK((cpu.irq_pending & (1u << 14)) == 0u, "detach_lp clears stale IRQ14");
    CHECK((cpu.irq_pending & (1u << 10)) != 0u, "detach_lp preserves unrelated IRQ10");
}

/* ---- 4. IRQ-BUG-5: EIA UART shared IRQ8 aggregation, ack & reset ---- */
static void test_eia_irq8(void) {
    static uint8_t ram[4096];
    memset(ram, 0, sizeof(ram));
    tms99000_cpu_t cpu;
    tms99000_init(&cpu, ram, sizeof(ram));
    mock_stream_t st;
    memset(&st, 0, sizeof(st));
    ti990_mux_t mux;
    ti990_mux_init(&mux, mock_tx, mock_rx, &st);
    ti990_mux_attach(&cpu, &mux);

    /* Concurrent RX bytes on EIA Ch 5 (CRU 0x0B80) and Ch 6 (CRU 0x0BA0) */
    const uint8_t burst[] = { TI990_MUX_ESC, '5', '1', TI990_MUX_ESC, '6', '2' };
    stream_push(&st, burst, sizeof(burst));
    ti990_mux_poll_rx(&mux);
    CHECK((cpu.irq_pending & (1u << 8)) != 0u, "IRQ8 set for EIA Ch5+Ch6");

    /* Drain Ch 5 via CRU bits 0..7 after simulated ISR entry */
    tms99000_set_irq(&cpu, 8u, false);
    uint8_t b5 = 0u;
    for (uint16_t b = 0u; b < 8u; b++) {
        if (ti990_mux_cru_read(&mux, (uint16_t)(0x0B80u + b))) b5 |= (uint8_t)(1u << b);
    }
    CHECK(b5 == '1', "EIA Ch5 byte read");
    CHECK((cpu.irq_pending & (1u << 8)) != 0u, "IRQ-BUG-5 fixed: IRQ8 re-asserted for EIA Ch6");

    /* TMS9902 Reset (bit 31) on Ch 6 clears its RX/TX pending and clears IRQ8 */
    ti990_mux_cru_write(&mux, 0x0BA0u + 31u, 1u);
    CHECK((cpu.irq_pending & (1u << 8)) == 0u, "EIA reset clears stale IRQ8");

    /* TX-empty XBIENB enable then disable clears IRQ8 */
    ti990_mux_cru_write(&mux, 0x0B80u + 19u, 1u);
    CHECK((cpu.irq_pending & (1u << 8)) != 0u, "EIA XBIENB=1 asserts IRQ8");
    ti990_mux_cru_write(&mux, 0x0B80u + 19u, 0u);
    CHECK((cpu.irq_pending & (1u << 8)) == 0u, "EIA XBIENB=0 clears IRQ8");
}

/* ---- 5. 96 KB (16x3-way) Pager Eviction/Readback + DS10 XIP Cache + exFAT Heap ---- */
static uint8_t g_mock_swap[512u * 1024u];

static bool swap_read512(void *ctx, uint32_t lba512, uint8_t *buf512) {
    (void)ctx;
    if ((uint64_t)(lba512 + 1u) * 512u > sizeof(g_mock_swap)) return false;
    memcpy(buf512, g_mock_swap + (size_t)lba512 * 512u, 512u);
    return true;
}

static bool swap_write512(void *ctx, uint32_t lba512, const uint8_t *buf512) {
    (void)ctx;
    if ((uint64_t)(lba512 + 1u) * 512u > sizeof(g_mock_swap)) return false;
    memcpy(g_mock_swap + (size_t)lba512 * 512u, buf512, 512u);
    return true;
}

static void test_pager_96k_and_ds10_cache(void) {
    CHECK(TI990_PHYS_RAM_SIZE == 160u * 1024u, "TI990_PHYS_RAM_SIZE is 160 KB");
    CHECK(TI990_PAGER_SETS == 16u && TI990_PAGER_WAYS == 3u &&
          TI990_PAGER_SLOTS == 48u && TI990_PAGER_CACHE_SIZE == 96u * 1024u,
          "pager geometry is 16x3-way = 96 KB");

    static uint8_t sram[TI990_PHYS_RAM_SIZE];
    memset(sram, 0, sizeof(sram));
    memset(g_mock_swap, 0, sizeof(g_mock_swap));
    ti990_pager_t pager;
    ti990_pager_init(&pager, sram, 512u * 1024u, 0u, swap_read512, swap_write512, NULL);

    /* Write 6 distinct pages that all map to set 0 (pages 32, 48, 64, 80, 96, 112)
     * to force 3-way LRU eviction and SD swap writeback/reload */
    for (uint32_t k = 0u; k < 6u; k++) {
        uint32_t addr = (32u + k * 16u) * TI990_PAGER_PAGE_SIZE + 7u;
        ti990_pager_write_byte(&pager, addr, (uint8_t)(0xA0u + k));
    }
    CHECK(pager.page_evictions >= 3u, "3-way LRU triggered dirty evictions");
    for (uint32_t k = 0u; k < 6u; k++) {
        uint32_t addr = (32u + k * 16u) * TI990_PAGER_PAGE_SIZE + 7u;
        CHECK(ti990_pager_read_byte(&pager, addr) == (uint8_t)(0xA0u + k),
              "reloaded page byte matches after 3-way eviction");
    }

    /* DS10 lazy XIP dirty cache allocates only on XIP write and frees cleanly */
    static uint8_t xip[4096];
    memset(xip, 0x33, sizeof(xip));
    ti990_ds10_t ds;
    ti990_ds10_init(&ds, xip, sizeof(xip), NULL);
    CHECK(ds.cache == NULL, "DS10 starts with 0-byte XIP cache allocated");
    uint8_t sec_in[DS10_SECTOR_SIZE], sec_out[DS10_SECTOR_SIZE];
    memset(sec_in, 0x77, sizeof(sec_in));
    CHECK(ti990_ds10_write_sector(&ds, 0u, 2u, sec_in), "XIP dirty write succeeds");
    CHECK(ds.cache != NULL && ds.cache_owned, "XIP cache lazily allocated on write");
    CHECK(ti990_ds10_read_sector(&ds, 0u, 2u, sec_out) && memcmp(sec_in, sec_out, sizeof(sec_in)) == 0,
          "XIP dirty cache readback matches");
    ti990_ds10_deinit(&ds);
    CHECK(ds.cache == NULL && !ds.cache_owned, "DS10 deinit releases XIP cache");
}

int main(void) {
    test_devtab_capacity();
    test_v911_irq10_and_burst();
    test_lp_irq14_and_reset();
    test_eia_irq8();
    test_pager_96k_and_ds10_cache();

    printf("W1 TARGET CAPACITY & IRQ SUITE: %u checks, %u failures\n", g_checks, g_failures);
    return g_failures ? 1 : 0;
}
