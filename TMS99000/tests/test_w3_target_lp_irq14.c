/* W3 RP2040 Target 6-LP Shared-IRQ14 & DX10 PCM Decoder Verification Suite.
 *
 * Runs the exact DX10 GEN990 S300D TABLE/PCM shared-interrupt machine code on
 * the real TMS99000 target CPU core (src/tms99000.c) wired to ti990_mux_t across
 * LP01..LP06 (CRU R12 >0180, >0220..>02A0; mux raw endpoints 9..14; IRQ14 only).
 */
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <stdint.h>
#include <stdbool.h>

#include "tms99000.h"
#include "ti990_mux.h"

static unsigned checks = 0u, failures = 0u;
#define CHECK(cond, msg) do { \
    checks++; \
    if (!(cond)) { failures++; fprintf(stderr, "FAIL: %s\n", (msg)); } \
} while (0)

typedef struct {
    uint8_t ep_buf[48][512];
    size_t  ep_len[48];
    uint8_t cur_ep;
    bool    in_esc;
} capture_t;

static void cap_tx(void *ctx, uint8_t ch) {
    capture_t *c = (capture_t *)ctx;
    if (c->in_esc) {
        c->in_esc = false;
        if (ch != TI990_MUX_ESC) {
            c->cur_ep = (uint8_t)(ch - '0');
            return;
        }
    } else if (ch == TI990_MUX_ESC) {
        c->in_esc = true;
        return;
    }
    if (c->cur_ep < 48u && c->ep_len[c->cur_ep] < sizeof(c->ep_buf[0])) {
        c->ep_buf[c->cur_ep][c->ep_len[c->cur_ep]++] = ch;
    }
}

static int cap_rx(void *ctx) { (void)ctx; return -1; }

static const uint16_t LP_R12[6] = { 0x0180u, 0x0220u, 0x0240u, 0x0260u, 0x0280u, 0x02A0u };

static void wr_cru_byte(ti990_mux_t *m, uint16_t r12, uint8_t val) {
    uint16_t bit_base = (uint16_t)(r12 >> 1);
    for (uint16_t b = 0u; b < 8u; b++) {
        ti990_mux_cru_write(m, (uint16_t)(bit_base + b), (uint8_t)((val >> b) & 1u));
    }
}

static void setup_target(tms99000_cpu_t *cpu, uint8_t *ram, size_t ram_sz,
                         ti990_mux_t *mux, capture_t *cap) {
    memset(ram, 0, ram_sz);
    memset(cap, 0, sizeof(*cap));
    tms99000_init(cpu, ram, ram_sz);
    ti990_mux_init(mux, cap_tx, cap_rx, cap);
    ti990_mux_attach(cpu, mux);

    /* Configure LP01..LP06 at approved W3 CRU bases, raw 8-bit on mux endpoints 9..14, IRQ14 */
    for (uint8_t i = 0u; i < 6u; i++) {
        bool ok = ti990_mux_configure_lp(mux, i, (uint16_t)(LP_R12[i] >> 1),
                                         (uint8_t)(9u + i), 14u, true);
        CHECK(ok, "configure LP01..LP06 on IRQ14");
    }

    /* Verify IRQ4 is explicitly rejected for printers (R15) */
    CHECK(!ti990_mux_configure_lp(mux, 5u, (uint16_t)(LP_R12[5] >> 1), 14u, 4u, true),
          "IRQ4 explicitly rejected for LP");

    /* Program exact DX10 GEN990 S300D TABLE/PCM in guest RAM */
    tms99000_write_word(cpu, 14u * 4u, 0x1000u);      /* IRQ14 WP = WSPE */
    tms99000_write_word(cpu, 14u * 4u + 2u, 0x2000u); /* IRQ14 PC = PCM  */
    tms99000_write_word(cpu, 0x1000u + 9u * 2u, 0x1100u); /* WSPE R9 = TABLE */

    uint16_t tbl = 0x1100u;
    for (uint8_t i = 0u; i < 6u; i++) {
        uint16_t pdt = (uint16_t)(0x1200u + i * 0x20u);
        tms99000_write_word(cpu, (uint16_t)(tbl + 0u), (uint16_t)(LP_R12[i] + 0x001Eu));
        tms99000_write_word(cpu, (uint16_t)(tbl + 2u), (uint16_t)(tbl + 4u));
        tms99000_write_word(cpu, (uint16_t)(tbl + 4u), pdt);
        tms99000_write_word(cpu, (uint16_t)(tbl + 6u), 0x2100u);
        tms99000_write_word(cpu, (uint16_t)(tbl + 8u), 0x0000u);
        tbl += 10u;
        tms99000_write_word(cpu, (uint16_t)(pdt + 0u), 0x0000u);      /* R0 = hit counter */
        tms99000_write_word(cpu, (uint16_t)(pdt + 12u * 2u), LP_R12[i]); /* R12 = base */
    }
    tms99000_write_word(cpu, tbl, 0x0000u);

    const uint16_t pcm[] = {
        0xC209u, 0xC338u, 0x1307u, 0x1F00u, 0x1602u,
        0xC1D8u, 0x0417u, 0x0228u, 0x0008u, 0x10F7u, 0x0380u
    };
    for (unsigned k = 0u; k < sizeof(pcm) / sizeof(pcm[0]); k++) {
        tms99000_write_word(cpu, (uint16_t)(0x2000u + k * 2u), pcm[k]);
    }
    /* LPINT at 0x2100: INC R0; SBZ 15; RTWP */
    tms99000_write_word(cpu, 0x2100u, 0x0580u);
    tms99000_write_word(cpu, 0x2102u, 0x1E0Fu);
    tms99000_write_word(cpu, 0x2104u, 0x0380u);

    /* Main loop at 0x3000: JMP $ */
    tms99000_write_word(cpu, 0x3000u, 0x10FFu);
    cpu->wp = 0x0800u;
    cpu->pc = 0x3000u;
    cpu->st = 0x000Fu;
    cpu->idle = false;
}

static uint16_t lp_hits(tms99000_cpu_t *cpu, uint8_t idx) {
    return tms99000_read_word(cpu, (uint16_t)(0x1200u + idx * 0x20u));
}

static void run_irq14_pcm(tms99000_cpu_t *cpu) {
    CHECK((cpu->irq_pending & (1u << 14)) != 0u, "IRQ14 pending before step");
    tms99000_step(cpu); /* Takes IRQ14 -> enters PCM @ 0x2000 */
    CHECK(cpu->pc == 0x2000u && cpu->wp == 0x1000u, "CPU entered WSPE/PCM on IRQ14");
    unsigned guard = 0u;
    while ((cpu->pc != 0x3000u || cpu->wp != 0x0800u) && ++guard < 500u) {
        tms99000_step(cpu);
    }
    CHECK(cpu->pc == 0x3000u && cpu->wp == 0x0800u, "PCM returned cleanly via RTWP");
}

int main(void) {
    static uint8_t ram[16384];
    tms99000_cpu_t cpu;
    ti990_mux_t mux;
    capture_t cap;

    setup_target(&cpu, ram, sizeof(ram), &mux, &cap);

    /* 1. Disabled LP01 writes byte -> retained locally, TB15=0, IRQ14=0 */
    wr_cru_byte(&mux, LP_R12[0], 0x1Du); /* literal ESC byte too! */
    CHECK(mux.lp[0].irq_pending && !mux.lp[0].irq_en, "disabled LP01 retains local pending");
    CHECK(ti990_mux_cru_read(&mux, (uint16_t)((LP_R12[0] >> 1) + 15u)) == 0u,
          "disabled LP01 TB15 returns 0");
    CHECK((cpu.irq_pending & (1u << 14)) == 0u, "disabled LP01 does not assert IRQ14");

    /* 2. Enable LP04 via DX10 SBO 14 -> raises IRQ14, PCM dispatches ONLY LP04 */
    ti990_mux_cru_write(&mux, (uint16_t)((LP_R12[3] >> 1) + 14u), 1u);
    CHECK(ti990_mux_cru_read(&mux, (uint16_t)((LP_R12[3] >> 1) + 15u)) == 1u, "enabled LP04 TB15=1");
    run_irq14_pcm(&cpu);
    CHECK(lp_hits(&cpu, 0u) == 0u && lp_hits(&cpu, 3u) == 1u, "PCM skipped disabled LP01, serviced LP04");
    CHECK(mux.lp[0].irq_pending && !mux.lp[3].irq_pending, "LP01 pending retained, LP04 cleared");
    CHECK((cpu.irq_pending & (1u << 14)) == 0u, "IRQ14 cleared");

    /* 3. Enable LP01 via SBO 14 -> delivers retained completion; enable all 6 */
    ti990_mux_cru_write(&mux, (uint16_t)((LP_R12[0] >> 1) + 14u), 1u);
    run_irq14_pcm(&cpu);
    CHECK(lp_hits(&cpu, 0u) == 1u && !mux.lp[0].irq_pending, "LP01 retained completion delivered");

    for (uint8_t i = 0u; i < 6u; i++) {
        if (i == 0u || i == 3u) continue;
        ti990_mux_cru_write(&mux, (uint16_t)((LP_R12[i] >> 1) + 14u), 1u);
    }
    run_irq14_pcm(&cpu);
    for (uint8_t i = 0u; i < 6u; i++) {
        CHECK(lp_hits(&cpu, i) == 1u && !mux.lp[i].irq_pending, "all 6 initial enables drained");
    }
    CHECK((cpu.irq_pending & (1u << 14)) == 0u, "IRQ14 idle");

    /* 4. Simultaneous 256-byte binary sweep on all 6 LPs -> 6 isolated raw mux endpoints 9..14 */
    cap.ep_len[9] = 0u; /* clear initial 0x1D test byte */
    uint8_t expected[6][256];
    for (unsigned round = 0u; round < 256u; round++) {
        for (uint8_t i = 0u; i < 6u; i++) {
            uint8_t v = (uint8_t)((round + i * 41u) & 0xFFu);
            expected[i][round] = v;
            wr_cru_byte(&mux, LP_R12[i], v);
        }
        run_irq14_pcm(&cpu);
        CHECK((cpu.irq_pending & (1u << 14)) == 0u, "IRQ14 cleared after 6-LP round");
    }
    for (uint8_t i = 0u; i < 6u; i++) {
        CHECK(lp_hits(&cpu, i) == 257u, "exact 257 deliveries per LP on target CPU");
        CHECK(cap.ep_len[9u + i] == 256u &&
              memcmp(cap.ep_buf[9u + i], expected[i], 256u) == 0,
              "exact 256 raw bytes isolated on mux endpoint 9+i");
    }

    /* Unrelated IRQ4 & IRQ10 remain completely untouched */
    tms99000_set_irq(&cpu, 4u, true);
    ti990_mux_reset_lp(&mux, 0u, true);
    CHECK((cpu.irq_pending & (1u << 4)) != 0u, "LP reset preserves unrelated IRQ4");

    printf("W3 TARGET 6-LP SHARED IRQ14: %u checks, %u failures\n", checks, failures);
    return failures ? 1 : 0;
}
