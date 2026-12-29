/* W3 Host 6-LP Shared-IRQ14 & DX10 PCM Decoder Regression Suite.
 *
 * Exercises the exact DX10 GEN990 S300D TABLE/PCM shared-interrupt sequence
 * on the real sim990 CPU (stepprog + checkinterrupts + real CRU testbit/sbo/sbz/ldcr)
 * across LP01..LP06 at approved CRU bases (>0180, >0220..>02A0) on printer-only IRQ14.
 *
 * Credits: TI DX10 GEN990 / LPDSR; Dave Pitts sim990; Frederico Carlos Wilhelms;
 * local execution: Google Antigravity (Gemini), Debian Linux x86-64.
 */
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include "simio.c"

#ifndef SIM990_LP01_CANDIDATE
#error W3 shared-IRQ14 suite requires SIM990_LP01_CANDIDATE
#endif

extern uint16 pcreg, wpreg, statreg;
extern uint32 mpcreg, memlen;
extern uint8 memory[MEMSIZE];

static unsigned checks, failures;
static const char *cur_case = "init";

static void ck(int ok, const char *msg) {
    checks++;
    if (!ok) {
        failures++;
        if (failures <= 24) {
            fprintf(stderr, "FAIL [%s] %s\n", cur_case, msg);
        }
    }
}

static const uint16 LP_BASES[6] = {
    0x0180, 0x0220, 0x0240, 0x0260, 0x0280, 0x02A0
};

static FILE *sinks[6];

/* Layout in guest 16-bit memory (unmapped):
 *   0x0038..0x003B: IRQ14 vector -> WP=0x1000 (WSPE), PC=0x2000 (PCM)
 *   0x1000..0x101F: WSPE (R9 = 0x1100 = TABLE)
 *   0x1100..0x117F: TABLE (6 entries x 10 bytes + terminating 0x0000)
 *                   Each entry:
 *                     +0: base + 0x001E (CRU bit 15 probe address)
 *                     +2: ptr to vector (+4)
 *                     +4: PDT workspace (0x1200 + i*0x20)
 *                     +6: LPINT entry (0x2100)
 *                     +8: map file dummy (0)
 *   0x1200..0x12BF: PDLP01..PDLP06 workspaces:
 *                     R0  = service counter (incremented by LPINT)
 *                     R12 = LP_BASES[i] (CRU base for SBZ 15)
 *   0x2000..0x202F: Exact DX10 PCM shared decoder (unmapped equivalent):
 *                     PCM10: MOV  R9,R8          (0xC209)
 *                     PCM20: MOV  *R8+,R12       (0xC338)
 *                            JEQ  RET            (0x1305) -> +5 words = 0x2010
 *                            TB   0              (0x1F00)
 *                            JNE  PCM30          (0x1602) -> +2 words = 0x200C
 *                            MOV  *R8,R7         (0xC1D8)
 *                            BLWP *R7            (0x0417)
 *                     PCM30: AI   R8,8           (0x0228, 0x0008)
 *                            JMP  PCM20          (0x10F7) -> -9 words = 0x2002
 *                     RET:   RTWP                (0x0380)
 *   0x2100..0x210F: Minimal per-LP LPINT ISR:
 *                            INC  R0             (0x0580) ; count per-LP delivery
 *                            SBZ  15             (0x1E0F) ; acknowledge this LP
 *                            RTWP                (0x0380) ; return to PCM
 *   0x3000:         Main loop IDLE/JMP (0x10FE)
 */
static void setup_machine(const char *name) {
    cur_case = name;
    for (int i = 0; i < 6; i++) {
        if (sinks[i]) fclose(sinks[i]);
        sinks[i] = tmpfile();
        if (!sinks[i]) exit(2);
    }
    memset(devices, 0, sizeof(Device) * MAXDEVICES);
    memset(memory, 0, MEMSIZE);
    model = 10;
    mapenabled = 0;
    intsenabled = 1;
    idle = 0;
    memlen = 512 * 1024;
    wpreg = 0x0800;
    statreg = 0x000F;
    pcreg = mpcreg = 0x3000;
    intrequest = 0;
    errcrudata = 0;
    devcnt = 6;

    for (int i = 0; i < 6; i++) {
        devices[i].type = PRINTER;
        snprintf(devices[i].dev, sizeof(devices[i].dev), "LP%02d", i + 1);
        devices[i].devaddr = LP_BASES[i];
        devices[i].intlvl = 14;
        devices[i].fd = sinks[i];
    }

    /* IRQ14 trap vector */
    putmem(14 * 4, 0x1000, SRC);
    putmem(14 * 4 + 2, 0x2000, SRC);
    /* WSPE R9 = TABLE (0x1100) */
    putmem(0x1000 + 9 * 2, 0x1100, SRC);

    /* TABLE entries matching TI GEN990 S300D D$SOURCE */
    uint16 tbl = 0x1100;
    for (int i = 0; i < 6; i++) {
        uint16 pdt = (uint16)(0x1200 + i * 0x20);
        putmem(tbl + 0, (uint16)(LP_BASES[i] + 0x001E), SRC);
        putmem(tbl + 2, (uint16)(tbl + 4), SRC);
        putmem(tbl + 4, pdt, SRC);
        putmem(tbl + 6, 0x2100, SRC);
        putmem(tbl + 8, 0x0000, SRC);
        tbl += 10;

        /* PDLP0n workspace: R0=0 (counter), R12=LP_BASES[i] */
        putmem(pdt + 0 * 2, 0x0000, SRC);
        putmem(pdt + 12 * 2, LP_BASES[i], SRC);
    }
    putmem(tbl, 0x0000, SRC);

    /* PCM at 0x2000 */
    const uint16 pcm[] = {
        0xC209,         /* 2000: MOV  R9,R8       */
        0xC338,         /* 2002: MOV  *R8+,R12    */
        0x1306,         /* 2004: JEQ  2012 (RET)  */
        0x1F00,         /* 2006: TB   0           */
        0x1602,         /* 2008: JNE  200E (PCM30)*/
        0xC1D8,         /* 200A: MOV  *R8,R7      */
        0x0417,         /* 200C: BLWP *R7         */
        0x0228, 0x0008, /* 200E: AI   R8,8        */
        0x10F7,         /* 2012: JMP  2002        */
        0x0380          /* 2014: RTWP             */
    };
    /* Fix JEQ target: from 2004 (PC after fetch = 2006), RET is at 2014 -> +7 words */
    uint16 a = 0x2000;
    for (unsigned k = 0; k < sizeof(pcm) / sizeof(pcm[0]); k++) {
        uint16 op = pcm[k];
        if (k == 2) op = 0x1307; /* JEQ +7 words -> 2006 + 14 = 2014 */
        if (k == 9) op = 0x10F7; /* JMP -9 words -> 2014 - 18 = 2002 */
        putmem(a, op, SRC);
        a += 2;
    }

    /* LPINT at 0x2100 */
    putmem(0x2100, 0x0580, SRC); /* INC R0 */
    putmem(0x2102, 0x1E0F, SRC); /* SBZ 15 */
    putmem(0x2104, 0x0380, SRC); /* RTWP   */

    /* Main idle target at 0x3000 */
    putmem(0x3000, 0x10FF, SRC); /* JMP $ */
}

static uint16 lp_hits(int idx) {
    return getmem((uint16)(0x1200 + idx * 0x20), SRC);
}

static void pulse_lp(int idx, uint8 byte_val) {
    uint16 saved_r12 = getreg(12);
    putreg(12, LP_BASES[idx]);
    loadcru(0x3209, (uint16)((~byte_val) & 0xFF));
    setbitzero(0x1E08);
    setbitone(0x1D08);
    putreg(12, saved_r12);
}

static void enable_lp(int idx, int en) {
    uint16 saved_r12 = getreg(12);
    putreg(12, LP_BASES[idx]);
    if (en) setbitone(0x1D0E);
    else setbitzero(0x1E0E);
    putreg(12, saved_r12);
}

static int run_one_irq14_delivery(void) {
    uint16 saved_pc = pcreg, saved_wp = wpreg, saved_st = statreg;
    checkinterrupts();
    if (pcreg != 0x2000 || wpreg != 0x1000) return 0;
    unsigned guard = 0;
    while (pcreg != saved_pc || wpreg != saved_wp) {
        stepprog();
        if (++guard > 500) {
            ck(0, "PCM did not return within 500 instructions");
            return 0;
        }
    }
    ck(statreg == saved_st, "RTWP restored interrupted status register");
    return 1;
}

static void check_sink_exact(int idx, const uint8 *expected, size_t len) {
    fflush(sinks[idx]);
    fseek(sinks[idx], 0, SEEK_END);
    long actual_len = ftell(sinks[idx]);
    rewind(sinks[idx]);
    uint8 buf[512];
    size_t nr = fread(buf, 1, sizeof(buf), sinks[idx]);
    fseek(sinks[idx], 0, SEEK_END);
    ck(actual_len == (long)len && nr == len && memcmp(buf, expected, len) == 0,
       "exact isolated per-LP sink bytes");
}

int main(void) {
    /* 1. Non-destructive TB 0 probe at base + >001E and R12 preservation */
    setup_machine("probe-nondestructive-and-r12");
    enable_lp(2, 1); /* LP03 initial-ready pending */
    ck((intrequest & (1 << 14)) != 0, "LP03 raises IRQ14 on enable");
    for (int i = 0; i < 6; i++) {
        uint16 probe = (uint16)(LP_BASES[i] + 0x001E);
        putreg(12, probe);
        statreg = (i == 2) ? 0x000F : 0x200F; /* test stale EQ clear & set */
        testbit(0x1F00);
        ck(getreg(12) == probe, "TB 0 preserves guest R12");
        ck(!!(statreg & 0x2000) == (i == 2), "TB 0 at base+>1E matches only pending enabled LP");
    }
    /* Repeat probe: must still be pending (non-destructive!) */
    putreg(12, (uint16)(LP_BASES[2] + 0x001E));
    statreg = 0x000F;
    testbit(0x1F00);
    ck(!!(statreg & 0x2000) && devices[2].lp01.pending, "repeated TB 0 does not consume pending");

    /* 2. Two sources then all six sources simultaneous dispatch through real PCM */
    setup_machine("two-then-six-simultaneous-pcm");
    enable_lp(0, 1);
    enable_lp(5, 1);
    ck(run_one_irq14_delivery(), "PCM serviced simultaneous LP01 + LP06");
    ck(lp_hits(0) == 1 && lp_hits(5) == 1, "LP01 and LP06 each dispatched once");
    ck(lp_hits(1) == 0 && lp_hits(2) == 0 && lp_hits(3) == 0 && lp_hits(4) == 0,
       "idle LP02..LP05 not falsely dispatched");
    ck(intrequest == 0, "IRQ14 cleared after both sources acknowledged");

    /* Enable remaining 4 and strobe all 6 simultaneously */
    for (int i = 1; i <= 4; i++) enable_lp(i, 1);
    ck(run_one_irq14_delivery(), "PCM drained initial-ready for LP02..LP05");
    ck(intrequest == 0, "IRQ14 idle before 6-LP simultaneous burst");
    for (int i = 0; i < 6; i++) pulse_lp(i, (uint8)('A' + i));
    ck((intrequest & (1 << 14)) != 0, "IRQ14 asserted for 6-LP simultaneous burst");
    ck(run_one_irq14_delivery(), "PCM dispatched all 6 simultaneous LPs in one scan");
    for (int i = 0; i < 6; i++) {
        ck(lp_hits(i) == 2 && !devices[i].lp01.pending, "each LP serviced and acknowledged");
    }
    ck(intrequest == 0, "IRQ14 cleared after all 6 acknowledged");

    /* 3. Disabled/masked source isolation (disabled pending LP01 must NOT steal PCM from LP04) */
    setup_machine("disabled-source-isolation");
    enable_lp(0, 0);
    pulse_lp(0, 'X'); /* LP01 local pending=1 while intenabled=0 */
    ck(devices[0].lp01.pending && !devices[0].intenabled && intrequest == 0,
       "disabled LP01 retains local pending without asserting IRQ14");
    enable_lp(3, 1); /* LP04 enabled -> raises IRQ14 */
    ck(run_one_irq14_delivery(), "PCM ran for LP04 while LP01 disabled+pending");
    ck(lp_hits(0) == 0 && devices[0].lp01.pending, "disabled LP01 NOT dispatched and pending preserved");
    ck(lp_hits(3) == 1 && !devices[3].lp01.pending && intrequest == 0, "LP04 serviced cleanly");
    /* Re-enable LP01 -> retained local pending must immediately deliver */
    enable_lp(0, 1);
    ck((intrequest & (1 << 14)) != 0, "re-enabling LP01 asserts IRQ14 for retained pending");
    ck(run_one_irq14_delivery(), "PCM delivered LP01 retained completion on re-enable");
    ck(lp_hits(0) == 1 && !devices[0].lp01.pending && intrequest == 0, "LP01 retained completion acked");

    /* 4. Generation race: new event after IRQ14 vector entry and before SBZ15 ack */
    setup_machine("generation-race-during-pcm");
    enable_lp(1, 1); /* LP02 initial-ready (gen 1) */
    ck((intrequest & (1 << 14)) != 0, "LP02 gen 1 pending");
    /* Enter IRQ14 vector -> lp01_irq_taken snapshots LP02 serviced=1 */
    checkinterrupts();
    ck(pcreg == 0x2000 && wpreg == 0x1000, "entered PCM vector");
    /* New byte completes on LP02 BEFORE PCM runs LPINT's SBZ 15 (gen 2) */
    pulse_lp(1, 'Z');
    ck(devices[1].lp01.generation == 2, "LP02 advanced to gen 2 before ack");
    /* Run PCM to completion (returns to 0x3000) */
    unsigned guard = 0;
    while (pcreg != 0x3000 && ++guard < 500) stepprog();
    ck(pcreg == 0x3000 && lp_hits(1) == 1, "first delivery completed");
    ck(devices[1].lp01.pending && (intrequest & (1 << 14)) != 0,
       "gen 2 survived earlier SBZ15 ack and kept IRQ14 asserted");
    /* Second delivery services gen 2 */
    ck(run_one_irq14_delivery(), "second IRQ14 delivery serviced gen 2");
    ck(lp_hits(1) == 2 && !devices[1].lp01.pending && intrequest == 0, "gen 2 acknowledged cleanly");

    /* 5. Repeated/coalesced enable does not fabricate phantom event */
    setup_machine("coalesced-enable");
    enable_lp(4, 1);
    ck(run_one_irq14_delivery() && lp_hits(4) == 1, "initial 0->1 enable fires once");
    enable_lp(4, 1);
    enable_lp(4, 1);
    ck(intrequest == 0 && !devices[4].lp01.pending, "repeated SBO 14 creates no phantom event");

    /* 6. Full 256-byte binary sweep across all 6 isolated sinks + bounded fairness */
    setup_machine("six-lp-256-bytes-fairness-isolation");
    for (int i = 0; i < 6; i++) enable_lp(i, 1);
    ck(run_one_irq14_delivery(), "drain initial enables");
    uint8 expected[6][256];
    for (int round = 0; round < 256; round++) {
        for (int i = 0; i < 6; i++) {
            uint8 v = (uint8)((round + i * 37) & 0xFF);
            expected[i][round] = v;
            pulse_lp(i, v);
        }
        ck((intrequest & (1 << 14)) != 0, "IRQ14 asserted in round");
        ck(run_one_irq14_delivery(), "PCM serviced round");
        ck(intrequest == 0, "IRQ14 cleared after round");
    }
    for (int i = 0; i < 6; i++) {
        ck(lp_hits(i) == 257, "exact 1 initial + 256 byte deliveries per LP (fairness)");
        ck(devices[i].lp01.accepted == 256, "exact 256 bytes accepted per LP");
        check_sink_exact(i, expected[i], 256);
    }

    for (int i = 0; i < 6; i++) {
        if (sinks[i]) fclose(sinks[i]);
    }
    printf("W3 HOST 6-LP SHARED IRQ14: %u checks, %u failures\n", checks, failures);
    return failures ? 1 : 0;
}
