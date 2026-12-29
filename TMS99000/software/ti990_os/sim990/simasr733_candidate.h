/* Opt-in ASR 733 (TI-990 TTY/EIA 16-bit CRU) bidirectional PTY/TTY host adapter.
 * Included only by simio.c when SIM990_ASR733_CANDIDATE is defined.
 * Leaves default sim990 and SIM990_LP01_CANDIDATE builds and ABIs untouched.
 *
 * TX Ownership & Nonblocking Completion Semantics (ASR-TX-001):
 * - Single-byte TX holding register (tx_valid / tx_byte):
 *   - Guest readiness (TB 11 WRQ and TB 13 XBRE) is 1 iff pfd >= 0 && !tx_fault && !tx_valid.
 *   - LDCR transfers ownership of one byte to the adapter (tx_valid = 1, wrq_ready = 0,
 *     wrq_pending = 0) and performs one immediate nonblocking host write().
 *   - If host write() returns 1, the host kernel accepted the byte into the PTY/TTY buffer
 *     (note: host write acceptance does NOT prove delivery to a physical terminal). Ownership
 *     completes: tx_valid = 0, tx_total++, wrq_ready = 1, wrq_pending = 1 (+ IRQ if enabled).
 *   - If host write() returns 0 or -1 with EAGAIN/EWOULDBLOCK/EINTR, no busy-wait occurs;
 *     the adapter retains ownership (tx_valid = 1, wrq_ready = 0, wrq_pending = 0) and retries
 *     from the normal poll path (asr733_poll_all / status probes) until accepted, faulted,
 *     reset, or disconnected.
 *   - On hard error (EIO, EPIPE, EBADF, etc.), tx_fault = 1 and tx_last_errno = errno;
 *     wrq_ready/wrq_pending/DSR drop to 0 and NO false completion IRQ is generated.
 *   - Extra guest LDCR while tx_valid == 1 never overwrites tx_byte (tx_overrun_count++);
 *     LDCR while disconnected or faulted is rejected (tx_rejected_offline++).
 *   - Explicit policy on RSET (asr733_reset_dev) and close/re-attach (asr733_close_dev):
 *     pending unaccepted TX data is explicitly canceled (tx_canceled_on_reset /
 *     tx_canceled_on_disconnect) and NEVER silently replayed into another session.
 *
 * Credits: TI 990 TTY/733 ASR Interface & DX10 DSR733; Dave Pitts sim990;
 * Frederico Carlos Wilhelms Virtual_ASR733 & evidence.
 */

#if defined(UNIX)
#include <fcntl.h>
#include <termios.h>
#include <unistd.h>
#include <sys/select.h>
#endif

static int asr733_trace_enabled(void) {
    static int cached = -1;
    if (cached < 0) {
        const char *e = getenv("SIM990_ASR733_TRACE");
        cached = (e && e[0] && e[0] != '0') ? 1 : 0;
    }
    return cached;
}

static int asr733_rx_count(const Device *d) {
    unsigned h = d->asr733.rx_head;
    unsigned t = d->asr733.rx_tail;
    return (int)((h - t) & (ASR733_RX_BUF_SIZE - 1u));
}

static int asr733_rx_free(const Device *d) {
    return (int)(ASR733_RX_BUF_SIZE - 1u) - asr733_rx_count(d);
}

static int asr733_tx_ready_now(const Device *d) {
    if (!d || d->type != ASR733 || d->fd != DEV_ASR)
        return 0;
    return (d->asr733.pfd >= 0 && !d->asr733.tx_fault && !d->asr733.tx_valid) ? 1 : 0;
}

static int asr733_has_irq(const Device *d) {
    if (!d || d->type != ASR733 || d->fd != DEV_ASR || !d->intenabled)
        return 0;
    return (d->asr733.rrq_pending || d->asr733.wrq_pending) ? 1 : 0;
}

static void asr733_refresh(unsigned level) {
    int k;
    for (k = 0; k < devcnt; k++) {
        if (devices[k].type == ASR733 &&
            (unsigned)devices[k].intlvl == level &&
            asr733_has_irq(&devices[k])) {
            geninterrupt((uint16)level);
            return;
        }
    }
    /* Do not clear IRQ if a non-ASR device (e.g. CONIN/CO) shares this level. */
    for (k = 0; k < devcnt; k++) {
        if (devices[k].type != ASR733 &&
            devices[k].fd != NULL &&
            (unsigned)devices[k].intlvl == level &&
            devices[k].intenabled) {
            return;
        }
    }
    clrinterrupt((uint16)level);
}

static void asr733_close_dev(Device *d) {
    if (!d) return;
    if (d->asr733.tx_valid) {
        d->asr733.tx_canceled_on_disconnect++;
        d->asr733.tx_valid = 0;
    }
    d->asr733.wrq_ready = 0;
    d->asr733.wrq_pending = 0;
    d->asr733.rrq_pending = 0;
#if defined(UNIX)
    if (d->asr733.pfd >= 0) {
        close(d->asr733.pfd);
        d->asr733.pfd = -1;
    }
#endif
}

static int asr733_open_path(const char *path) {
#if defined(UNIX)
    int fd = open(path, O_RDWR | O_NOCTTY | O_NONBLOCK);
    if (fd < 0) return -1;
    if (isatty(fd)) {
        struct termios tio;
        if (tcgetattr(fd, &tio) == 0) {
            cfmakeraw(&tio);
            tio.c_cc[VMIN] = 0;
            tio.c_cc[VTIME] = 0;
            (void)tcsetattr(fd, TCSANOW, &tio);
        }
    }
    return fd;
#else
    (void)path;
    errno = ENOSYS;
    return -1;
#endif
}

/* Single nonblocking TX drain attempt (no busy-wait or sleep).
 * Returns 1 if a pending byte was accepted by the host descriptor, 0 otherwise. */
static int asr733_try_drain_tx(Device *d, int is_initial) {
    if (!d || d->type != ASR733 || d->fd != DEV_ASR || !d->asr733.tx_valid)
        return 0;

    if (d->asr733.pfd < 0 || d->asr733.tx_fault) {
        d->asr733.wrq_ready = 0;
        d->asr733.wrq_pending = 0;
        asr733_refresh(d->intlvl);
        return 0;
    }

#if defined(UNIX)
    errno = 0;
    ssize_t r = write(d->asr733.pfd, &d->asr733.tx_byte, 1);
    if (r == 1) {
        d->asr733.tx_valid = 0;
        d->asr733.tx_total++;
        d->asr733.tx_armed = 1;
        d->asr733.wrq_ready = 1;
        d->asr733.wrq_pending = 1;
        asr733_refresh(d->intlvl);
        return 1;
    }
    if (r == 0 || (r < 0 && (errno == EAGAIN || errno == EWOULDBLOCK || errno == EINTR))) {
        if (is_initial) d->asr733.tx_blocked_count++;
        else d->asr733.tx_retry_count++;
        d->asr733.wrq_ready = 0;
        d->asr733.wrq_pending = 0;
        asr733_refresh(d->intlvl);
        return 0;
    }
    /* Hard write error (EIO, EPIPE, EBADF, etc.): explicit fault, never fabricate completion. */
    d->asr733.tx_fault = 1;
    d->asr733.tx_last_errno = errno;
    d->asr733.tx_fault_count++;
    d->asr733.wrq_ready = 0;
    d->asr733.wrq_pending = 0;
    if (asr733_trace_enabled()) {
        fprintf(stderr, "[ASR733 %s >%04X] TX FAULT errno=%d (byte=0x%02X unaccepted)\n",
                d->dev, d->devaddr, d->asr733.tx_last_errno, d->asr733.tx_byte);
    }
    asr733_refresh(d->intlvl);
    return 0;
#else
    (void)is_initial;
    d->asr733.tx_fault = 1;
    d->asr733.tx_last_errno = ENOSYS;
    d->asr733.tx_fault_count++;
    d->asr733.wrq_ready = 0;
    d->asr733.wrq_pending = 0;
    asr733_refresh(d->intlvl);
    return 0;
#endif
}

/* Pull any available bytes from the non-blocking PTY/TTY into the RX ring.
 * Returns 1 if an RX interrupt condition is now active. */
static int asr733_poll_rx_dev(Device *d) {
#if defined(UNIX)
    if (!d || d->type != ASR733 || d->fd != DEV_ASR || d->asr733.pfd < 0)
        return 0;

    if (!d->asr733.rx_valid && asr733_rx_count(d) > 0) {
        d->asr733.rx_byte = d->asr733.rx_buf[d->asr733.rx_tail];
        d->asr733.rx_tail = (d->asr733.rx_tail + 1u) & (ASR733_RX_BUF_SIZE - 1u);
        d->asr733.rx_valid = 1;
        d->asr733.rrq_pending = 1;
    }

    int space = asr733_rx_free(d);
    if (space > 0) {
        unsigned char tmp[256];
        size_t want = (size_t)(space < (int)sizeof(tmp) ? space : (int)sizeof(tmp));
        ssize_t n = read(d->asr733.pfd, tmp, want);
        if (n > 0) {
            for (ssize_t idx = 0; idx < n; idx++) {
                d->asr733.rx_buf[d->asr733.rx_head] = tmp[idx];
                d->asr733.rx_head = (d->asr733.rx_head + 1u) & (ASR733_RX_BUF_SIZE - 1u);
                d->asr733.rx_total++;
            }
            if (asr733_trace_enabled()) {
                fprintf(stderr, "[ASR733 %s >%04X] PTY RX %zd byte(s): first=0x%02X\n",
                        d->dev, d->devaddr, n, tmp[0]);
            }
        }
    }

    if (!d->asr733.rx_valid && asr733_rx_count(d) > 0) {
        d->asr733.rx_byte = d->asr733.rx_buf[d->asr733.rx_tail];
        d->asr733.rx_tail = (d->asr733.rx_tail + 1u) & (ASR733_RX_BUF_SIZE - 1u);
        d->asr733.rx_valid = 1;
        d->asr733.rrq_pending = 1;
    }

    if (asr733_has_irq(d)) {
        geninterrupt(d->intlvl);
        return 1;
    }
    return 0;
#else
    (void)d;
    return 0;
#endif
}

static int asr733_poll_all(void) {
    int any = 0;
    for (int k = 0; k < devcnt; k++) {
        if (devices[k].type == ASR733 && devices[k].fd == DEV_ASR) {
            if (asr733_try_drain_tx(&devices[k], 0))
                any = 1;
            if (asr733_poll_rx_dev(&devices[k]))
                any = 1;
        }
    }
    return any;
}

static void asr733_reset_dev(Device *d) {
    if (!d || d->type != ASR733) return;
    if (d->asr733.tx_valid) {
        d->asr733.tx_canceled_on_reset++;
        d->asr733.tx_valid = 0;
    }
    d->intenabled = FALSE;
    d->asr733.rx_head = 0;
    d->asr733.rx_tail = 0;
    d->asr733.rx_valid = 0;
    d->asr733.rrq_pending = 0;
    d->asr733.tx_byte = 0;
    d->asr733.tx_fault = 0;
    d->asr733.tx_last_errno = 0;
    d->asr733.tx_armed = 0;
    d->asr733.wrq_ready = (d->asr733.pfd >= 0) ? 1u : 0u;
    d->asr733.wrq_pending = 0;
    d->asr733.xmit_enable = 0;
    d->asr733.ctl_bits = 0;
    asr733_refresh(d->intlvl);
}

static void asr733_tb_bit(Device *d, unsigned bit) {
    /* Make nonblocking TX/RX progress on status probes without busy-waiting. */
    if (bit == 11 || bit == 13 || bit == 15) {
        (void)asr733_try_drain_tx(d, 0);
    }
    if (bit == 12 || bit == 15) {
        (void)asr733_poll_rx_dev(d);
    }

    CLR_EQ;
    switch (bit) {
    case 0:  /* TTYI / Mark (1 = idle, 0 = break) */
        SET_EQ;
        break;
    case 8:  /* Parity error (0 = OK) */
    case 9:  /* Overrun error (0 = OK) */
    case 10: /* Framing error (0 = OK) */
        break;
    case 11: /* WRQ: Write Request (TX buffer empty / ready) */
        if (asr733_tx_ready_now(d)) SET_EQ;
        break;
    case 12: /* RRQ: Receive Request (RX interrupt flag RBRL) */
        if (d->asr733.rrq_pending) SET_EQ;
        break;
    case 13: /* XBRE / DCD: TX holding register empty & online */
        if (asr733_tx_ready_now(d)) SET_EQ;
        break;
    case 14: /* DSR: Data Set Ready (online and not faulted) */
        if (d->asr733.pfd >= 0 && !d->asr733.tx_fault) SET_EQ;
        break;
    case 15: /* INT: Shared-IRQ6 PCM probe bit (base + >001E, TB 0 / JNE PCM30) */
        if (asr733_has_irq(d)) SET_EQ;
        break;
    default:
        break;
    }

    if (asr733_trace_enabled()) {
        fprintf(stderr, "[ASR733 %s >%04X] TB %u -> %d (ie=%d rrq=%u wrq_p=%u txv=%u flt=%u)\n",
                d->dev, d->devaddr, bit, IS_EQ ? 1 : 0,
                d->intenabled, d->asr733.rrq_pending,
                d->asr733.wrq_pending, d->asr733.tx_valid, d->asr733.tx_fault);
    }
}

static void asr733_sbo_bit(Device *d, unsigned bit) {
    if (asr733_trace_enabled()) {
        fprintf(stderr, "[ASR733 %s >%04X] SBO %u (ie=%d rrq=%u wrq_p=%u txv=%u)\n",
                d->dev, d->devaddr, bit,
                d->intenabled, d->asr733.rrq_pending, d->asr733.wrq_pending, d->asr733.tx_valid);
    }
    if (bit < 16) d->asr733.ctl_bits |= (1u << bit);
    switch (bit) {
    case 8: /* XMIT enable */
        d->asr733.xmit_enable = 1;
        break;
    case 12: /* RX interrupt acknowledge: keep rx_byte intact until STCR reads it */
        d->asr733.rrq_pending = 0;
        asr733_refresh(d->intlvl);
        break;
    case 13: /* TX / WRQ interrupt acknowledge */
        d->asr733.wrq_pending = 0;
        asr733_refresh(d->intlvl);
        break;
    case 14: /* INTEN = 1 */
        d->intenabled = TRUE;
        (void)asr733_try_drain_tx(d, 0);
        (void)asr733_poll_rx_dev(d);
        if (asr733_tx_ready_now(d) && d->asr733.tx_armed) {
            d->asr733.wrq_pending = 1;
        }
        asr733_refresh(d->intlvl);
        break;
    case 15: /* Clear interrupt flags */
        d->asr733.wrq_pending = 0;
        d->asr733.rrq_pending = 0;
        asr733_refresh(d->intlvl);
        break;
    default:
        break;
    }
}

static void asr733_sbz_bit(Device *d, unsigned bit) {
    if (asr733_trace_enabled()) {
        fprintf(stderr, "[ASR733 %s >%04X] SBZ %u (ie=%d rrq=%u wrq_p=%u txv=%u)\n",
                d->dev, d->devaddr, bit,
                d->intenabled, d->asr733.rrq_pending, d->asr733.wrq_pending, d->asr733.tx_valid);
    }
    if (bit < 16) d->asr733.ctl_bits &= ~(1u << bit);
    switch (bit) {
    case 8: /* XMIT disable */
        d->asr733.xmit_enable = 0;
        break;
    case 12: /* Clear RRQ / RX acknowledge: keep rx_byte intact until STCR */
        d->asr733.rrq_pending = 0;
        asr733_refresh(d->intlvl);
        break;
    case 13: /* Clear WRQ pending */
        d->asr733.wrq_pending = 0;
        asr733_refresh(d->intlvl);
        break;
    case 14: /* INTEN = 0 */
        d->intenabled = FALSE;
        asr733_refresh(d->intlvl);
        break;
    case 15: /* Clear pending interrupt latch */
        d->asr733.wrq_pending = 0;
        d->asr733.rrq_pending = 0;
        asr733_refresh(d->intlvl);
        break;
    default:
        break;
    }
}

static void asr733_ldcr(Device *d, unsigned cnt, uint16 dat) {
    unsigned char ch = (unsigned char)((cnt == 7u) ? (dat & 0x7Fu) : (dat & 0xFFu));
    if (asr733_trace_enabled()) {
        fprintf(stderr, "[ASR733 %s >%04X] LDCR cnt=%u dat=>%04X (ch=0x%02X '%c')\n",
                d->dev, d->devaddr, cnt, dat, ch,
                (ch >= 0x20 && ch <= 0x7E) ? (char)ch : '.');
    }
    /* Offline or faulted descriptor: explicitly reject without fabricating completion. */
    if (d->asr733.pfd < 0 || d->asr733.tx_fault) {
        d->asr733.tx_rejected_offline++;
        d->asr733.wrq_ready = 0;
        d->asr733.wrq_pending = 0;
        asr733_refresh(d->intlvl);
        return;
    }
    /* Capacity exhausted (unaccepted byte already owned): do NOT overwrite tx_byte. */
    if (d->asr733.tx_valid) {
        d->asr733.tx_overrun_count++;
        d->asr733.wrq_ready = 0;
        d->asr733.wrq_pending = 0;
        asr733_refresh(d->intlvl);
        return;
    }
    /* Take ownership of byte and perform one immediate nonblocking write attempt. */
    d->asr733.tx_byte = ch;
    d->asr733.tx_valid = 1;
    d->asr733.tx_armed = 1;
    d->asr733.wrq_ready = 0;
    d->asr733.wrq_pending = 0;
    (void)asr733_try_drain_tx(d, 1);
}

static uint16 asr733_stcr(Device *d, unsigned cnt) {
    (void)asr733_poll_rx_dev(d);
    uint16 val = (cnt == 7u) ? (uint16)(d->asr733.rx_byte & 0x7Fu) : (uint16)d->asr733.rx_byte;
    if (asr733_trace_enabled()) {
        fprintf(stderr, "[ASR733 %s >%04X] STCR cnt=%u -> 0x%02X ('%c')\n",
                d->dev, d->devaddr, cnt, val,
                (val >= 0x20 && val <= 0x7E) ? (char)val : '.');
    }
    d->asr733.rx_valid = 0;
    d->asr733.rrq_pending = 0;
    /* Advance next queued byte if any so continuous playback streams smoothly. */
    (void)asr733_poll_rx_dev(d);
    asr733_refresh(d->intlvl);
    return val;
}
