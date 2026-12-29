/* Deterministic injected-I/O + real local POSIX PTY regression suite for
 * ASR-TX-001 (simasr733_candidate.h) and host IRQ 4 exclusion (simio.c).
 *
 * Explicitly separates [INJECTED-IO] deterministic failure cases from
 * [REAL-PTY] live Linux openpty() saturation/recovery/disconnect cases.
 *
 * Credits: TI 990 TTY/733 ASR & DX10 DSR733; Dave Pitts sim990;
 * Frederico Carlos Wilhelms; Academia Co-scientist / GPT-6.1 Sol review.
 */
#include <errno.h>
#include <fcntl.h>
#include <pty.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <termios.h>
#include <unistd.h>

enum {
    INJ_PASSTHROUGH = 0,
    INJ_OK,
    INJ_EAGAIN,
    INJ_EWOULDBLOCK,
    INJ_EINTR,
    INJ_ZERO,
    INJ_EIO,
    INJ_EPIPE
};

static int inj_fd = -1;
static int inj_mode = INJ_PASSTHROUGH;
static int inj_write_calls = 0;
static unsigned char inj_tx_log[512];
static size_t inj_tx_len = 0;

static unsigned char inj_rx_queue[64];
static size_t inj_rx_head = 0, inj_rx_tail = 0;

static void inj_reset(int fd) {
    inj_fd = fd;
    inj_mode = INJ_OK;
    inj_write_calls = 0;
    inj_tx_len = 0;
    inj_rx_head = inj_rx_tail = 0;
}

static void inj_push_rx(unsigned char b) {
    inj_rx_queue[inj_rx_head++ % sizeof(inj_rx_queue)] = b;
}

static ssize_t test_write(int fd, const void *buf, size_t count) {
    if (inj_fd < 0 || fd != inj_fd || inj_mode == INJ_PASSTHROUGH)
        return write(fd, buf, count);
    inj_write_calls++;
    switch (inj_mode) {
    case INJ_OK:
        if (count > 0 && inj_tx_len < sizeof(inj_tx_log))
            inj_tx_log[inj_tx_len++] = ((const unsigned char *)buf)[0];
        return (ssize_t)count;
    case INJ_EAGAIN:
        errno = EAGAIN;
        return -1;
    case INJ_EWOULDBLOCK:
        errno = EWOULDBLOCK;
        return -1;
    case INJ_EINTR:
        errno = EINTR;
        return -1;
    case INJ_ZERO:
        return 0;
    case INJ_EIO:
        errno = EIO;
        return -1;
    case INJ_EPIPE:
        errno = EPIPE;
        return -1;
    default:
        return write(fd, buf, count);
    }
}

static ssize_t test_read(int fd, void *buf, size_t count) {
    if (inj_fd < 0 || fd != inj_fd || inj_mode == INJ_PASSTHROUGH)
        return read(fd, buf, count);
    if (inj_rx_tail == inj_rx_head) {
        errno = EAGAIN;
        return -1;
    }
    size_t n = 0;
    unsigned char *dst = (unsigned char *)buf;
    while (n < count && inj_rx_tail < inj_rx_head) {
        dst[n++] = inj_rx_queue[inj_rx_tail++ % sizeof(inj_rx_queue)];
    }
    return (ssize_t)n;
}

#define write test_write
#define read test_read
#include "simio.c"
#undef read
#undef write

#ifndef SIM990_ASR733_CANDIDATE
#error test_asr733_tx_lifecycle requires SIM990_ASR733_CANDIDATE
#endif

extern uint16 pcreg, wpreg, statreg;
extern uint32 memlen;
extern int devcnt;
extern Device devices[MAXDEVICES];

static unsigned checks = 0, failures = 0;
static const char *cur_case = "init";

static void ck(int cond, const char *msg) {
    checks++;
    if (!cond) {
        failures++;
        fprintf(stderr, "FAIL [%s]: %s\n", cur_case, msg);
    }
}

static void init_sim(void) {
    for (int i = 0; i < devcnt; i++) {
        if (devices[i].type == ASR733) asr733_close_dev(&devices[i]);
    }
    memset(devices, 0, sizeof(devices));
    devcnt = 0;
    intrequest = 0;
    intsenabled = TRUE;
    model = 10;
    statreg = 0x000F;
    wpreg = 0x0100;
    memlen = MEMLEN;
}

static Device *setup_injected_asr(int idx, uint16 cru, int lvl, int fake_fd) {
    Device *d = &devices[idx];
    memset(d, 0, sizeof(*d));
    d->type = ASR733;
    d->fd = DEV_ASR;
    d->devaddr = cru;
    d->intlvl = (int16)lvl;
    d->intenabled = TRUE;
    snprintf(d->dev, sizeof(d->dev), "ASR%02d", idx + 1);
    d->asr733.pfd = fake_fd;
    d->asr733.wrq_ready = (fake_fd >= 0) ? 1u : 0u;
    if (idx + 1 > devcnt) devcnt = idx + 1;
    return d;
}

static int probe_tb(uint16 r12, int8 bit) {
    putreg(12, r12);
    testbit((uint16)(0x1F00u | ((uint8)bit)));
    return IS_EQ ? 1 : 0;
}

static void do_sbo(uint16 r12, int8 bit) {
    putreg(12, r12);
    setbitone((uint16)(0x1D00u | ((uint8)bit)));
}

static void do_sbz(uint16 r12, int8 bit) {
    putreg(12, r12);
    setbitzero((uint16)(0x1E00u | ((uint8)bit)));
}

static void do_ldcr8(uint16 r12, uint8 ch) {
    putreg(12, r12);
    loadcru(0x3200u, ch); /* cnt = 8 */
}

static void do_ldcr7(uint16 r12, uint8 ch) {
    putreg(12, r12);
    loadcru(0x31C0u, ch); /* cnt = 7 */
}

static uint16 do_stcr7(uint16 r12) {
    putreg(12, r12);
    return storecru(0x35C0u); /* cnt = 7 */
}

static void test_injected_cases(void) {
    Device *d;

    /* 1. Immediate success + IRQ enable/disable + ack */
    cur_case = "INJECTED-IO:immediate-ok";
    init_sim();
    inj_reset(77);
    d = setup_injected_asr(0, 0x02C0, 6, 77);
    do_ldcr7(0x02C0, 0x90); /* bit 7 stripped for cnt=7 -> 0x10 DLE */
    ck(inj_tx_len == 1 && inj_tx_log[0] == 0x10, "immediate 7-bit DLE accepted");
    ck(d->asr733.tx_total == 1 && d->asr733.tx_valid == 0, "ownership released after accept");
    ck(probe_tb(0x02C0, 11) == 1 && probe_tb(0x02C0, 13) == 1, "WRQ/XBRE ready");
    ck(probe_tb(0x02DE, 0) == 1 && chkinterrupt(6), "TABL6 TB15 & IRQ6 asserted");
    do_sbo(0x02C0, 13); /* ack TX IRQ */
    ck(probe_tb(0x02DE, 0) == 0 && !chkinterrupt(6), "SBO 13 clears TX IRQ");

    /* Disabled interrupt masks IRQ6 and TB15 */
    do_sbz(0x02C0, 14);
    do_ldcr8(0x02C0, 0x12); /* DC2 */
    ck(inj_tx_len == 2 && inj_tx_log[1] == 0x12, "8-bit DC2 accepted while IE=0");
    ck(probe_tb(0x02DE, 0) == 0 && !chkinterrupt(6), "IE=0 suppresses TB15 & IRQ6");
    do_sbo(0x02C0, 14);
    ck(probe_tb(0x02DE, 0) == 1 && chkinterrupt(6), "SBO 14 surfaces pending TX IRQ");

    /* 2. Prolonged EAGAIN (>50 old budget = 120 polls) + extra LDCR overrun + recovery */
    cur_case = "INJECTED-IO:eagain-120-overrun-recovery";
    init_sim();
    inj_reset(77);
    d = setup_injected_asr(0, 0x02C0, 6, 77);
    inj_mode = INJ_EAGAIN;
    do_ldcr8(0x02C0, 'X');
    ck(inj_write_calls == 1, "single nonblocking write attempt (no busy-wait)");
    ck(d->asr733.tx_valid == 1 && d->asr733.tx_byte == 'X', "adapter retains 'X'");
    ck(d->asr733.tx_total == 0 && d->asr733.tx_blocked_count == 1, "blocked counted, tx_total=0");
    ck(probe_tb(0x02C0, 11) == 0 && probe_tb(0x02C0, 13) == 0, "WRQ/XBRE=0 while blocked");
    ck(probe_tb(0x02DE, 0) == 0 && !chkinterrupt(6), "no fabricated IRQ6 while blocked");

    /* Extra guest write while capacity exhausted must NOT overwrite 'X' */
    do_ldcr8(0x02C0, 'Z');
    ck(d->asr733.tx_overrun_count == 1, "overrun explicitly counted");
    ck(d->asr733.tx_valid == 1 && d->asr733.tx_byte == 'X', "original pending byte 'X' preserved");
    ck(!chkinterrupt(6), "overrun does not fabricate IRQ6");

    /* 120 blocked poll cycles (> 50 old retry budget) alternating EAGAIN / EWOULDBLOCK */
    for (int p = 0; p < 120; p++) {
        inj_mode = (p & 1) ? INJ_EWOULDBLOCK : INJ_EAGAIN;
        ck(asr733_poll_all() == 0, "blocked poll reports no progress");
    }
    ck(d->asr733.tx_valid == 1 && d->asr733.tx_byte == 'X' && d->asr733.tx_total == 0,
       "byte still owned after 120 blocked polls");
    ck(d->asr733.tx_retry_count >= 120, "retry count tracks blocked polls");

    /* Host becomes writable -> single poll drains 'X' exact-once */
    inj_mode = INJ_OK;
    ck(asr733_poll_all() == 1, "recovery poll drains pending byte");
    ck(d->asr733.tx_valid == 0 && d->asr733.tx_total == 1, "tx_total incremented exact-once");
    ck(inj_tx_len == 1 && inj_tx_log[0] == 'X', "exact byte 'X' delivered, 'Z' not overwritten");
    ck(probe_tb(0x02C0, 11) == 1 && probe_tb(0x02DE, 0) == 1 && chkinterrupt(6),
       "WRQ & IRQ6 raised only on actual host acceptance");

    /* Next byte arrives in exact order */
    do_sbo(0x02C0, 13);
    do_ldcr8(0x02C0, 'Y');
    ck(inj_tx_len == 2 && inj_tx_log[0] == 'X' && inj_tx_log[1] == 'Y', "exact-once ordering X then Y");

    /* 3. EINTR and zero-byte write recovery */
    cur_case = "INJECTED-IO:eintr-and-zero";
    init_sim();
    inj_reset(77);
    d = setup_injected_asr(0, 0x02C0, 6, 77);
    inj_mode = INJ_EINTR;
    do_ldcr8(0x02C0, 'I');
    ck(d->asr733.tx_valid == 1 && !chkinterrupt(6), "EINTR retains byte without false IRQ");
    inj_mode = INJ_ZERO;
    ck(asr733_poll_all() == 0 && d->asr733.tx_valid == 1 && !chkinterrupt(6),
       "zero-byte write retains byte without false IRQ");
    inj_mode = INJ_OK;
    ck(asr733_poll_all() == 1 && inj_tx_len == 1 && inj_tx_log[0] == 'I' && chkinterrupt(6),
       "recovery after EINTR+ZERO accepts 'I' exact-once");

    /* 4. Hard errors EIO and EPIPE */
    cur_case = "INJECTED-IO:hard-errors-eio-epipe";
    for (int m = 0; m < 2; m++) {
        init_sim();
        inj_reset(77);
        d = setup_injected_asr(0, 0x02C0, 6, 77);
        inj_mode = (m == 0) ? INJ_EIO : INJ_EPIPE;
        do_ldcr8(0x02C0, 'F');
        ck(d->asr733.tx_fault == 1 && d->asr733.tx_fault_count == 1, "hard error sets explicit tx_fault");
        ck(d->asr733.tx_last_errno == ((m == 0) ? EIO : EPIPE), "tx_last_errno matches");
        ck(d->asr733.tx_total == 0 && inj_tx_len == 0, "hard error does not increment tx_total");
        ck(probe_tb(0x02C0, 11) == 0 && probe_tb(0x02C0, 13) == 0 && probe_tb(0x02C0, 14) == 0,
           "WRQ/XBRE/DSR all 0 on fault");
        ck(probe_tb(0x02DE, 0) == 0 && !chkinterrupt(6), "no fabricated IRQ6 on hard error");
        /* Subsequent write rejected offline without clearing fault */
        do_ldcr8(0x02C0, 'G');
        ck(d->asr733.tx_rejected_offline == 1 && !chkinterrupt(6), "write rejected while faulted");
    }

    /* 5. Absent / disconnected descriptor (pfd = -1) */
    cur_case = "INJECTED-IO:disconnected-pfd";
    init_sim();
    inj_reset(77);
    d = setup_injected_asr(0, 0x02C0, 6, -1);
    do_ldcr8(0x02C0, 'D');
    ck(d->asr733.tx_rejected_offline == 1 && d->asr733.tx_total == 0, "pfd=-1 rejects TX");
    ck(probe_tb(0x02C0, 11) == 0 && probe_tb(0x02C0, 13) == 0 && probe_tb(0x02C0, 14) == 0,
       "offline status bits 0");
    ck(!chkinterrupt(6), "pfd=-1 does not fabricate IRQ6");

    /* 6. Reset with pending output explicitly cancels byte and never replays it */
    cur_case = "INJECTED-IO:reset-cancels-pending";
    init_sim();
    inj_reset(77);
    d = setup_injected_asr(0, 0x02C0, 6, 77);
    inj_mode = INJ_EAGAIN;
    do_ldcr8(0x02C0, 'R');
    ck(d->asr733.tx_valid == 1, "pending before RSET");
    resetdev();
    ck(d->asr733.tx_valid == 0 && d->asr733.tx_canceled_on_reset == 1,
       "RSET explicitly cancels pending TX and records counter");
    inj_mode = INJ_OK;
    ck(asr733_poll_all() == 0 && inj_tx_len == 0, "canceled byte never replayed after RSET");
    ck(probe_tb(0x02C0, 11) == 1 && probe_tb(0x02C0, 13) == 1, "ready again after RSET");

    /* 7. Preserve verified DX10 RX sequence: TB15 -> TB12 -> SBO12 -> STCR7 */
    cur_case = "INJECTED-IO:dx10-rx-sequence";
    init_sim();
    inj_reset(77);
    d = setup_injected_asr(0, 0x02C0, 6, 77);
    inj_push_rx('!');
    inj_push_rx('\r');
    ck(asr733_poll_all() == 1 && chkinterrupt(6), "RX triggers IRQ6");
    ck(probe_tb(0x02DE, 0) == 1 && probe_tb(0x02C0, 12) == 1, "TB15 and TB12=1");
    do_sbo(0x02C0, 12); /* DSR733 clears RX latch BEFORE STCR 7! */
    ck(probe_tb(0x02C0, 12) == 0 && !chkinterrupt(6), "SBO 12 clears RX latch");
    uint16 c1 = do_stcr7(0x02C0);
    ck(c1 == '!', "STCR 7 reads intact '!' after SBO 12 (not discarded)");
    /* Second byte '\r' immediately queued & raises IRQ6 */
    ck(probe_tb(0x02DE, 0) == 1 && probe_tb(0x02C0, 12) == 1 && chkinterrupt(6),
       "second RX byte raises IRQ6");
    do_sbo(0x02C0, 12);
    uint16 c2 = do_stcr7(0x02C0);
    ck(c2 == '\r', "STCR 7 reads second byte '\\r' exact-once");
    ck(probe_tb(0x02C0, 12) == 0 && !chkinterrupt(6), "RX empty after drain");

    /* 8. IRQ 4 exclusion enforcement on both PRINTER and ASR733 */
    cur_case = "INJECTED-IO:irq4-exclusion";
    init_sim();
    inj_mode = INJ_PASSTHROUGH;
    inj_fd = -1;
    char cmd_lp[64];
    strcpy(cmd_lp, "p1 >180 4 NULL");
    attachdev(cmd_lp);
    ck(devcnt == 0 && strstr(view[0], "IRQ 4") != NULL, "PRINTER on IRQ 4 rejected");
    int mfd = -1, sfd = -1;
    char sname[128] = {0};
    if (openpty(&mfd, &sfd, sname, NULL, NULL) == 0) {
        char cmd_asr[256];
        snprintf(cmd_asr, sizeof(cmd_asr), "a1 >2C0 4 %s", sname);
        attachdev(cmd_asr);
        ck(devcnt == 0 && strstr(view[0], "IRQ 4") != NULL, "ASR733 on IRQ 4 rejected");
        close(mfd);
        close(sfd);
    }
}

static void test_real_pty_cases(void) {
    inj_mode = INJ_PASSTHROUGH;
    inj_fd = -1;

    /* 1. Real POSIX PTY backpressure saturation -> EAGAIN -> drain recovery exact-once */
    cur_case = "REAL-PTY:saturation-recovery-ordering";
    init_sim();
    int mfd = -1, sfd = -1;
    char sname[128] = {0};
    ck(openpty(&mfd, &sfd, sname, NULL, NULL) == 0, "openpty #1 succeeded");
    if (mfd < 0 || sfd < 0) return;

    struct termios tio;
    if (tcgetattr(sfd, &tio) == 0) { cfmakeraw(&tio); tcsetattr(sfd, TCSANOW, &tio); }
    fcntl(mfd, F_SETFL, O_NONBLOCK);

    char cmd[256];
    snprintf(cmd, sizeof(cmd), "a1 >2C0 6 %s", sname);
    attachdev(cmd);
    ck(devcnt == 1 && devices[0].type == ASR733, "attached real PTY to ASR01");
    Device *d = &devices[0];
    do_sbo(0x02C0, 14); /* enable IRQ 6 */

    /* Feed bytes without draining master fd until kernel PTY buffer triggers real EAGAIN */
    unsigned char expected[65536];
    size_t sent = 0;
    int hit_block = 0;
    while (sent < sizeof(expected)) {
        unsigned char b = (unsigned char)((sent * 73u + 17u) & 0xFFu);
        expected[sent] = b;
        do_ldcr8(0x02C0, b);
        sent++;
        if (d->asr733.tx_valid) {
            hit_block = 1;
            break;
        }
    }
    ck(hit_block == 1 && d->asr733.tx_blocked_count == 1,
       "real PTY kernel buffer saturated and triggered nonblocking tx_valid=1");
    ck(probe_tb(0x02C0, 11) == 0 && probe_tb(0x02C0, 13) == 0 && !chkinterrupt(6),
       "real PTY blocked: WRQ/XBRE=0 and no false IRQ6");

    /* Now drain master fd and poll adapter to recover the blocked final byte */
    unsigned char received[65536];
    size_t got = 0;
    for (int iter = 0; iter < 500 && (got < sent || d->asr733.tx_valid); iter++) {
        unsigned char tmp[4096];
        ssize_t n = read(mfd, tmp, sizeof(tmp));
        if (n > 0) {
            if (got + (size_t)n <= sizeof(received))
                memcpy(received + got, tmp, (size_t)n);
            got += (size_t)n;
        }
        (void)asr733_poll_all();
        if (n <= 0 && !d->asr733.tx_valid && got >= sent) break;
        usleep(1000);
    }
    ck(d->asr733.tx_valid == 0 && d->asr733.tx_total == sent, "real PTY recovered final blocked byte");
    ck(got == sent && memcmp(expected, received, sent) == 0,
       "real PTY exact-once byte-for-byte ordering verified");

    /* 2. Real PTY peer disconnect (close master fd -> EIO) + clean re-attach without stale replay */
    cur_case = "REAL-PTY:disconnect-and-reattach-no-replay";
    do_sbo(0x02C0, 13);
    close(mfd);
    mfd = -1;
    /* Linux PTY slave returns EIO when master is closed */
    do_ldcr8(0x02C0, 0x55);
    ck(d->asr733.tx_fault == 1 && d->asr733.tx_last_errno == EIO,
       "real PTY peer disconnect surfaces EIO tx_fault");
    ck(probe_tb(0x02C0, 11) == 0 && probe_tb(0x02C0, 14) == 0 && !chkinterrupt(6),
       "disconnected PTY clears WRQ/DSR and raises no false IRQ6");

    /* Re-attach ASR01 to a brand-new PTY #2; stale 0x55 must NOT replay into PTY #2 */
    int mfd2 = -1, sfd2 = -1;
    char sname2[128] = {0};
    ck(openpty(&mfd2, &sfd2, sname2, NULL, NULL) == 0, "openpty #2 succeeded");
    if (mfd2 >= 0 && sfd2 >= 0) {
        if (tcgetattr(sfd2, &tio) == 0) { cfmakeraw(&tio); tcsetattr(sfd2, TCSANOW, &tio); }
        fcntl(mfd2, F_SETFL, O_NONBLOCK);
        snprintf(cmd, sizeof(cmd), "a1 >2C0 6 %s", sname2);
        attachdev(cmd);
        ck(devcnt == 1 && devices[0].asr733.tx_valid == 0 && devices[0].asr733.tx_fault == 0,
           "re-attach cleanly resets pending/fault state");
        (void)asr733_poll_all();
        do_ldcr8(0x02C0, 0xAA);
        usleep(2000);
        unsigned char buf2[16];
        ssize_t n2 = read(mfd2, buf2, sizeof(buf2));
        ck(n2 == 1 && buf2[0] == 0xAA, "only new session byte 0xAA received on PTY #2 (0x55 never replayed)");
        asr733_close_dev(&devices[0]);
        close(mfd2);
        close(sfd2);
    }
    close(sfd);
}

int main(void) {
    test_injected_cases();
    test_real_pty_cases();
    printf("ASR733 TX LIFECYCLE & IRQ4 EXCLUSION: %u checks, %u failures\n", checks, failures);
    return failures ? 1 : 0;
}
