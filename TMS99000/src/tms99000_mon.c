#include "tms99000_mon.h"
#include "ti990_ds1307.h"
#include "ti990_memstat.h"
#include "ti990_rgb.h"
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#ifdef PICO_ON_DEVICE
#include "pico/stdlib.h"
#include "ti990_sd.h"
#endif

static ti990_ds10_t  *mon_ds10  = NULL;
static ti990_exfat_t *mon_exfat = NULL;
static ti990_mux_t   *mon_mux   = NULL;
static ti990_rtc_t   *mon_rtc   = NULL;
static ti990_pager_t *mon_pager = NULL;

void tms99000_mon_attach_storage(ti990_ds10_t *ds10, ti990_exfat_t *exfat) {
    mon_ds10 = ds10;
    mon_exfat = exfat;
}

void tms99000_mon_attach_mux(ti990_mux_t *mux) {
    mon_mux = mux;
}

void tms99000_mon_attach_rtc(ti990_rtc_t *rtc) {
    mon_rtc = rtc;
}

void tms99000_mon_attach_pager(ti990_pager_t *pager) {
    mon_pager = pager;
}

void tms99000_mon_print_regs(tms99000_cpu_t *cpu) {
    printf("PC=%04X  WP=%04X  ST=%04X [", cpu->pc, cpu->wp, cpu->st);
    printf("%c%c%c%c%c%c %s IM=%X]  IDLE=%d\r\n",
           (cpu->st & TMS_ST_LGT) ? 'L' : '-',
           (cpu->st & TMS_ST_AGT) ? 'A' : '-',
           (cpu->st & TMS_ST_EQ)  ? 'E' : '-',
           (cpu->st & TMS_ST_C)   ? 'C' : '-',
           (cpu->st & TMS_ST_OV)  ? 'V' : '-',
           (cpu->st & TMS_ST_OP)  ? 'P' : '-',
           (cpu->st & TMS_ST_PRV) ? "USR" : "SUP",
           (unsigned)(cpu->st & TMS_ST_IM_MASK),
           cpu->idle ? 1 : 0);

    for (uint8_t i = 0; i < 16u; i++) {
        printf("R%-2u=%04X%s", (unsigned)i, tms99000_read_reg(cpu, i),
               ((i & 3u) == 3u) ? "\r\n" : "  ");
    }
}

void tms99000_mon_load_demo(tms99000_cpu_t *cpu) {
    /*
     * Built-in TMS99000 Demo:
     *   Reset vector: WP=0x0100, PC=0x0200
     *   Prints "TMS99000 OK\r\n" via CRU UART at R12=0x0080 (bit base 0x40),
     *   then executes IDLE.
     */
    tms99000_write_word(cpu, 0x0000u, 0x0100u); /* Reset WP */
    tms99000_write_word(cpu, 0x0002u, 0x0200u); /* Reset PC */

    uint16_t a = 0x0200u;
    /* LI R12, >0080 */
    tms99000_write_word(cpu, a, 0x020Cu); a += 2u;
    tms99000_write_word(cpu, a, 0x0080u); a += 2u;
    /* LI R1, >0220 (string pointer) */
    tms99000_write_word(cpu, a, 0x0201u); a += 2u;
    tms99000_write_word(cpu, a, 0x0220u); a += 2u;
    /* LOOP (0x0208): MOVB *R1+, R2 */
    tms99000_write_word(cpu, a, 0xD0B1u); a += 2u;
    /* JEQ DONE (+2 words -> 0x0210) */
    tms99000_write_word(cpu, a, 0x1302u); a += 2u;
    /* LDCR R2, 8 (send high byte of R2) */
    tms99000_write_word(cpu, a, 0x3202u); a += 2u;
    /* JMP LOOP (-4 words -> 0x0208) */
    tms99000_write_word(cpu, a, 0x10FCu); a += 2u;
    /* DONE (0x0210): IDLE */
    tms99000_write_word(cpu, a, 0x0340u);

    const char *msg = "TMS99000 OK\r\n";
    for (size_t i = 0; msg[i] != '\0'; i++) {
        tms99000_write_byte(cpu, (uint16_t)(0x0220u + i), (uint8_t)msg[i]);
    }
    tms99000_write_byte(cpu, (uint16_t)(0x0220u + strlen(msg)), 0x00u);

    tms99000_reset(cpu);
}

static void print_help(void) {
    printf("TMS99000 Monitor Commands:\r\n");
    printf("  r              Dump registers & workspace (R0-R15)\r\n");
    printf("  e <hex> [cnt]  Examine words at hex address\r\n");
    printf("  d <hex> <val>  Deposit 16-bit word at hex address\r\n");
    printf("  s [cnt]        Step 1 (or cnt) instructions\r\n");
    printf("  g [hex]        Go (run until IDLE, optional start PC)\r\n");
    printf("  ls             List exFAT SD files & mounted DS10 units\r\n");
    printf("  load <u> <lba> <addr> [cnt]\r\n");
    printf("                 Load cnt (def 1) 256B sectors from DS10 unit u to hex addr\r\n");
    printf("  boot [u|rom]   Boot DS10 unit u (def 0) or TI-990/10 Boot ROM @ F800\r\n");
    printf("  demo           Load & run built-in CRU UART demo\r\n");
    printf("  reset          Hardware reset (load WP/PC from 0000/0002)\r\n");
    printf("  mem            Stack/heap quantities and mux48 backpressure counters\r\n");
    printf("  q              Quit monitor\r\n");
}

static void select_panel_output(void) {
    if (mon_mux && mon_mux->tx_active_ch != 0u) {
        putchar(TI990_MUX_ESC);
        putchar('0');
        mon_mux->tx_active_ch = 0u;
    }
}

static bool read_line(char *buf, size_t maxlen) {
    size_t pos = 0;
    bool in_mux_esc = false;
    uint32_t epoch = mon_mux ? mon_mux->link_epoch : 0u;
    for (;;) {
        int c;
        if (mon_mux) {
            ti990_mux_poll_rx(mon_mux);
            if (epoch != mon_mux->link_epoch) {
                epoch = mon_mux->link_epoch;
                pos = 0; /* Never complete a command from a previous USB session. */
            }
            c = ti990_mux_receive(mon_mux, 0u);
            if (c < 0) continue;
            select_panel_output();
        } else {
            c = getchar();
        }
        if (c == EOF) {
            if (pos == 0) return false;
            buf[pos] = '\0';
            return true;
        }
        if (!mon_mux) {
            if (in_mux_esc) {
                in_mux_esc = false;
                if (c != TI990_MUX_ESC) continue; /* Legacy unmapped stdin fallback. */
            } else if (c == TI990_MUX_ESC) {
                in_mux_esc = true;
                continue;
            }
        }
        if (c == '\r' || c == '\n') {
            printf("\r\n");
            fflush(stdout);
            buf[pos] = '\0';
            return true;
        }
        if (c == 0x08 || c == 0x7F) {
            if (pos > 0) {
                pos--;
                printf("\b \b");
                fflush(stdout);
            }
            continue;
        }
        if (c >= 0x20 && c < 0x7F && pos + 1u < maxlen) {
            buf[pos++] = (char)c;
            putchar(c);
            fflush(stdout);
        }
    }
}

static void print_mmu_state(const tms99000_cpu_t *cpu) {
    if (!mon_ds10 || !mon_ds10->mmu) {
        printf("MMU: not attached\r\n");
        return;
    }
    const ti990_mmu_t *mmu = mon_ds10->mmu;
    unsigned mf = (cpu->st & TMS_ST_MF) ? 1u : 0u;
    uint32_t phys_pc = ti990_mmu_translate(mmu, cpu->pc);
    printf("MMU: EN=%d MF=%u ROM=%d  phys(PC=%04X)=%06lX\r\n",
           mmu->map_enabled ? 1 : 0, mf, mmu->boot_rom_enabled ? 1 : 0,
           cpu->pc, (unsigned long)(phys_pc & 0xFFFFFFu));
    for (int m = 0; m < 2; m++) {
        printf("  M%d: L0=%04X B0=%06lX  L1=%04X B1=%06lX  L2=%04X B2=%06lX\r\n",
               m,
               mmu->maps[m].limit[0], (unsigned long)(mmu->maps[m].bias[0] & 0xFFFFFFu),
               mmu->maps[m].limit[1], (unsigned long)(mmu->maps[m].bias[1] & 0xFFFFFFu),
               mmu->maps[m].limit[2], (unsigned long)(mmu->maps[m].bias[2] & 0xFFFFFFu));
    }
}

static void run_until_stop(tms99000_cpu_t *cpu) {
    unsigned long steps = 0;
#ifdef PICO_ON_DEVICE
    printf("Running (press Ctrl-C to break)...\r\n");
    unsigned consecutive_mids = 0u;
    uint32_t last_telem_ms = to_ms_since_boot(get_absolute_time());
    for (;;) {
        if (mon_rtc) ti990_rtc_service(mon_rtc, cpu);
        bool ran = tms99000_step(cpu);
        if (cpu->mid_trap) {
            if (mon_mux && mon_mux->tx_active_ch != 0u) {
                putchar(TI990_MUX_ESC);
                putchar('0');
                mon_mux->tx_active_ch = 0u;
            }
            print_mmu_state(cpu);
            if (++consecutive_mids >= 4u) {
                printf("\r\n[DOUBLE-FAULT: Recursive MID trap halted]");
                break;
            }
        } else {
            consecutive_mids = 0u;
        }
        if (!ran) {
            /* Only stop on IDLE if interrupts are masked (IM==0, e.g. crash/halt) */
            if (!cpu->idle || (cpu->st & 0x000Fu) == 0u) break;
        }
        steps++;
        if ((steps & 0x3FFu) == 0u) {
            if (mon_mux) {
                ti990_mux_poll_rx(mon_mux);
                ti990_mux_chan_t *c0 = &mon_mux->ch[0];
                bool brk = false;
                while (c0->rx_head != c0->rx_tail) {
                    uint8_t b = c0->rx_buf[c0->rx_tail];
                    c0->rx_tail = (uint8_t)((c0->rx_tail + 1u) % TI990_MUX_RX_BUF_SIZE);
                    if (b == 0x03u) { brk = true; break; }
                }
                if (brk) {
                    printf("\r\n^C Break");
                    break;
                }
            } else {
                int c = getchar_timeout_us(0);
                if (c == 0x03) {
                    printf("\r\n^C Break");
                    break;
                }
            }
        }
        if ((steps & 0xFFFu) == 0u) {
            uint32_t now_ms = to_ms_since_boot(get_absolute_time());
            if ((uint32_t)(now_ms - last_telem_ms) >= 5000u) {
                last_telem_ms = now_ms;
                /* Ensure LED telemetry always goes to Channel 0 (panel), never Channel 1 (VDT) */
                if (mon_mux && mon_mux->tx_active_ch != 0u) {
                    putchar(TI990_MUX_ESC);
                    putchar('0');
                    mon_mux->tx_active_ch = 0u;
                }
                /* Live Front Panel LED + MMU telemetry frame (0x1E = RS, hidden from console log) */
                if (mon_ds10 && mon_ds10->mmu) {
                    const ti990_mmu_t *mmu = mon_ds10->mmu;
                    unsigned flags = (mmu->map_enabled ? 1u : 0u)
                                   | (((cpu->st & TMS_ST_MF) ? 1u : 0u) << 1)
                                   | ((mmu->boot_rom_enabled ? 1u : 0u) << 2);
                    printf("\x1e%04X%04X%04X:%X:%04X,%04X,%04X,%06lX,%06lX,%06lX:%04X,%04X,%04X,%06lX,%06lX,%06lX\x1f",
                           cpu->pc, cpu->wp, cpu->st, flags,
                           mmu->maps[0].limit[0], mmu->maps[0].limit[1], mmu->maps[0].limit[2],
                           (unsigned long)(mmu->maps[0].bias[0] & 0xFFFFFFu),
                           (unsigned long)(mmu->maps[0].bias[1] & 0xFFFFFFu),
                           (unsigned long)(mmu->maps[0].bias[2] & 0xFFFFFFu),
                           mmu->maps[1].limit[0], mmu->maps[1].limit[1], mmu->maps[1].limit[2],
                           (unsigned long)(mmu->maps[1].bias[0] & 0xFFFFFFu),
                           (unsigned long)(mmu->maps[1].bias[1] & 0xFFFFFFu),
                           (unsigned long)(mmu->maps[1].bias[2] & 0xFFFFFFu));
                } else {
                    printf("\x1e%04X%04X%04X\x1f", cpu->pc, cpu->wp, cpu->st);
                }
                fflush(stdout);
            }
        }
    }
#else
    while (steps < 10000000ul && tms99000_step(cpu)) {
        steps++;
    }
#endif
    /* Ensure monitor output always returns to Channel 0 (panel), never Channel 1 (VDT) */
    if (mon_mux && mon_mux->tx_active_ch != 0u) {
        putchar(TI990_MUX_ESC);
        putchar('0');
        mon_mux->tx_active_ch = 0u;
    }
    printf("\r\nStopped after %lu steps.\r\n", steps);
    tms99000_mon_print_regs(cpu);
}

void tms99000_mon_run(tms99000_cpu_t *cpu) {
    char line[128];
    select_panel_output();
    printf("\r\n=== TI TMS99000 (TMS99105A) SoftCPU Monitor ===\r\n");
    printf("Type 'h' for help, 'demo' to run built-in CRU UART test.\r\n");

    for (;;) {
        printf("\r\n99000> ");
        fflush(stdout);
        if (!read_line(line, sizeof(line))) break;

        char cmd[16] = {0};
        unsigned a1 = 0, a2 = 0;
        int n = sscanf(line, "%15s %x %x", cmd, &a1, &a2);
        if (n <= 0) continue;

        if (strcmp(cmd, "h") == 0 || strcmp(cmd, "?") == 0) {
            print_help();
        } else if (strcmp(cmd, "r") == 0) {
            tms99000_mon_print_regs(cpu);
        } else if (strcmp(cmd, "mmu") == 0) {
            print_mmu_state(cpu);
        } else if (strcmp(cmd, "mem") == 0) {
#ifdef PICO_ON_DEVICE
            ti990_memstat_print();
#else
            printf("  MEM : host build (RP2040 stack/heap HWM probe active on PICO_ON_DEVICE)\r\n");
#endif
            if (mon_mux) {
                ti990_mux_queue_stats_t qs;
                ti990_mux_snapshot_queue_stats(mon_mux, &qs);
                printf("  MUX : %u endpoints, invalid selectors=%lu, link epoch=%lu\r\n",
                       (unsigned)TI990_MUX_CHANNELS,
                       (unsigned long)mon_mux->invalid_selectors,
                       (unsigned long)mon_mux->link_epoch);
                printf("  RXQ : shared-HOL episodes=%lu, wait_polls=%lu, stalled_now=%u%s",
                       (unsigned long)qs.hol_wait_episodes,
                       (unsigned long)qs.hol_wait_polls,
                       qs.rx_stalled_now ? 1u : 0u,
                       qs.rx_stalled_now ? "" : "\r\n");
                if (qs.rx_stalled_now) {
                    printf(" (held_ep=%u)\r\n", (unsigned)qs.held_rx_ch);
                }
                for (unsigned ep = 0u; ep < TI990_MUX_CHANNELS; ep++) {
                    if (qs.ep_wait_episodes[ep] || qs.ep_wait_polls[ep])
                        printf("  RX%u: wait_episodes=%lu wait_polls=%lu (held byte, no FIFO drop)\r\n",
                               ep,
                               (unsigned long)qs.ep_wait_episodes[ep],
                               (unsigned long)qs.ep_wait_polls[ep]);
                }
            }
        } else if (strcmp(cmd, "sd") == 0) {
            unsigned mhz = 0u;
            if (sscanf(line, "%*s %u", &mhz) == 1 && mhz >= 1u) {
#ifdef PICO_ON_DEVICE
                uint32_t actual = ti990_sd_set_baud_mhz(mhz);
                printf("SD SPI0 baudrate set to %lu Hz (%u MHz requested)\r\n",
                       (unsigned long)actual, mhz);
#else
                printf("SD SPI0 baudrate=%u MHz (host mode)\r\n", mhz);
#endif
            } else {
                printf("Usage: sd <4|8|12>  (MHz)\r\n");
            }
        } else if (strcmp(cmd, "rtc") == 0) {
            unsigned floor_val = 0u;
            if (mon_rtc && sscanf(line, "%*s %u", &floor_val) == 1) {
                mon_rtc->min_instrs = floor_val;
                printf("RTC pacing floor set to %lu instrs/IRQ\r\n",
                       (unsigned long)mon_rtc->min_instrs);
            } else if (mon_rtc) {
                printf("RTC pacing floor = %lu instrs/IRQ  (usage: rtc <instrs>)\r\n",
                       (unsigned long)mon_rtc->min_instrs);
            } else {
                printf("RTC: not attached\r\n");
            }
        } else if (strcmp(cmd, "e") == 0 && n >= 2) {
            unsigned cnt = (n >= 3) ? a2 : 8u;
            for (unsigned i = 0; i < cnt; i++) {
                uint16_t addr = (uint16_t)((a1 + i * 2u) & 0xFFFEu);
                if ((i & 7u) == 0u) printf("%04X: ", addr);
                printf("%04X%s", tms99000_read_word(cpu, addr),
                       ((i & 7u) == 7u || i + 1u == cnt) ? "\r\n" : " ");
            }
        } else if (strcmp(cmd, "d") == 0 && n >= 3) {
            tms99000_write_word(cpu, (uint16_t)a1, (uint16_t)a2);
            printf("[%04X] <- %04X\r\n", (unsigned)(a1 & 0xFFFEu), a2 & 0xFFFFu);
        } else if (strcmp(cmd, "s") == 0) {
            unsigned cnt = (n >= 2) ? a1 : 1u;
            for (unsigned i = 0; i < cnt; i++) {
                if (!tms99000_step(cpu)) break;
            }
            tms99000_mon_print_regs(cpu);
        } else if (strcmp(cmd, "g") == 0) {
            if (n >= 2) {
                cpu->pc = (uint16_t)(a1 & 0xFFFEu);
                cpu->idle = false;
            }
            run_until_stop(cpu);
        } else if (strcmp(cmd, "ls") == 0) {
            if (mon_exfat && mon_exfat->mounted) {
                ti990_exfat_list_root(mon_exfat);
            } else if (mon_ds10) {
                printf("DS10 active (raw/flash backend, no exFAT filesystem).\r\n");
            } else {
                printf("No storage attached.\r\n");
            }
        } else if (strcmp(cmd, "load") == 0) {
            unsigned unit = 0, lba = 0, addr = 0, cnt = 1;
            int ln = sscanf(line, "%15s %u %x %x %u", cmd, &unit, &lba, &addr, &cnt);
            if (ln < 4 || !mon_ds10) {
                printf("Usage: load <unit 0-3> <lba_hex> <addr_hex> [sectors]\r\n");
            } else {
                uint8_t sec[DS10_SECTOR_SIZE];
                unsigned ok = 0;
                for (unsigned i = 0; i < cnt; i++) {
                    if (!ti990_ds10_read_sector(mon_ds10, (uint8_t)unit, lba + i, sec)) {
                        printf("Read error on unit %u LBA %X\r\n", unit, lba + i);
                        break;
                    }
                    for (unsigned b = 0; b < DS10_SECTOR_SIZE; b++) {
                        tms99000_write_byte(cpu, (uint16_t)(addr + i * DS10_SECTOR_SIZE + b), sec[b]);
                    }
                    ok++;
                }
                printf("Loaded %u sector(s) (%u bytes) from Unit %u LBA %X -> %04X\r\n",
                       ok, ok * DS10_SECTOR_SIZE, unit, lba, addr & 0xFFFFu);
            }
        } else if (strcmp(cmd, "sw") == 0 && n >= 2) {
            if (mon_mux) {
                mon_mux->panel_switches = (uint16_t)(a1 & 0xFFFFu);
                printf("Front Panel SW <- %04X\r\n", (unsigned)mon_mux->panel_switches);
            }
        } else if (strcmp(cmd, "boot") == 0) {
            char arg[16] = {0};
            sscanf(line, "%15s %15s", cmd, arg);
            if (strcmp(arg, "rom") == 0) {
                if (mon_mux) ti990_mux_reset(mon_mux);
                cpu->wp = 0x0080u; /* Safe Boot ROM workspace (0x0080..0x009F, below 0x00A0 DMA) */
                cpu->pc = TI990_BOOT_ROM_BASE;
                cpu->st = 0x0000u;
                cpu->idle = false;
                uint16_t dev = (mon_mux && mon_mux->panel_switches) ? mon_mux->panel_switches : TI990_TPCS_IO_BASE;
                tms99000_write_reg(cpu, 0u, dev);
                printf("Booting TI-990/10 Boot ROM @ %04X (R0=%04X)...\r\n",
                       (unsigned)TI990_BOOT_ROM_BASE, (unsigned)dev);
                run_until_stop(cpu);
            } else if (mon_ds10) {
                unsigned unit = (arg[0] >= '0' && arg[0] <= '3') ? (unsigned)(arg[0] - '0') : 0u;
                uint8_t sec[DS10_SECTOR_SIZE];
                bool ok = true;
                if (mon_mux) ti990_mux_reset(mon_mux);
                /* Warm-reset MMU, Pager, VDT, DS10, RTC, and CPU flags to match cold boot */
                ti990_rgb_set_red(false);
                cpu->mid_trap = false;
                cpu->priv_violation = false;
                if (mon_mux && mon_mux->mmu) {
                    memset(mon_mux->mmu->maps, 0, sizeof(mon_mux->mmu->maps));
                    mon_mux->mmu->map_enabled = false;
                    mon_mux->mmu->override_active = false;
                    mon_mux->mmu->tiline_timeout = false;
                    mon_mux->mmu->boot_rom_enabled = true;
                }
                if (mon_pager) {
                    ti990_pager_reset(mon_pager);
                }
                if (mon_mux) {
                    ti990_mux_reset(mon_mux);
                }
                if (mon_rtc) {
                    mon_rtc->enabled = true;
                    mon_rtc->tick_pending = false;
                    mon_rtc->ticks = 0u;
                    mon_rtc->last_irq_instr = 0u;
                }
                ti990_rgb_set_red(false);
                if (mon_ds10) {
                    memset(mon_ds10->regs, 0, sizeof(mon_ds10->regs));
                    ti990_ds10_clear_cache(mon_ds10);
                    mon_ds10->regs[7] = DS10_STAT_IDLE;
                    mon_ds10->read_count = 0u;
                    mon_ds10->write_count = 0u;
                }
                /* 1) Load DX10 Volume Label (LBA 0 -> 0x0200, 1 sector) */
                if (!ti990_ds10_read_sector(mon_ds10, (uint8_t)unit, 0u, sec)) {
                    printf("Boot read error on Unit %u LBA 0\r\n", unit);
                    ok = false;
                } else {
                    for (unsigned b = 0; b < DS10_SECTOR_SIZE; b++) {
                        tms99000_write_byte(cpu, (uint16_t)(0x0200u + b), sec[b]);
                    }
                }
                /* 2) Load DX10 Stage-1 Loader (LBA 0x20 -> 0x00A0, 7 sectors) */
                for (unsigned i = 0; ok && i < 7u; i++) {
                    if (!ti990_ds10_read_sector(mon_ds10, (uint8_t)unit, 0x20u + i, sec)) {
                        printf("Boot read error on Unit %u LBA %X\r\n", unit, 0x20u + i);
                        ok = false;
                        break;
                    }
                    for (unsigned b = 0; b < DS10_SECTOR_SIZE; b++) {
                        tms99000_write_byte(cpu, (uint16_t)(0x00A0u + i * DS10_SECTOR_SIZE + b), sec[b]);
                    }
                }
                if (ok) {
                    cpu->wp = 0x0080u;
                    cpu->st = 0x0000u;
                    cpu->pc = 0x00A8u;
                    cpu->idle = false;
                    cpu->irq_pending = 0u;
                    printf("DX10 Stage-1 loaded from Unit %u (LBA 0->0200, LBA 20..26->00A0). Starting WP=%04X PC=%04X...\r\n",
                           unit, (unsigned)cpu->wp, (unsigned)cpu->pc);
                    run_until_stop(cpu);
                }
            }
        } else if (strcmp(cmd, "demo") == 0) {
            tms99000_mon_load_demo(cpu);
            unsigned steps = 0;
            while (steps < 1000u && tms99000_step(cpu)) steps++;
            printf("Demo completed in %u steps.\r\n", steps);
        } else if (strcmp(cmd, "date") == 0) {
            unsigned y = 0, mo = 0, d = 0, h = 0, mi = 0, s = 0;
            if (sscanf(line, "%*s %u-%u-%u %u:%u:%u", &y, &mo, &d, &h, &mi, &s) == 6) {
                ti990_datetime_t dt = { (uint16_t)y, (uint8_t)mo, (uint8_t)d, 1u,
                                        (uint8_t)h, (uint8_t)mi, (uint8_t)s };
                if (ti990_ds1307_write(&dt)) {
                    printf("HW-111 RTC set: %04u-%02u-%02u %02u:%02u:%02u\r\n", y, mo, d, h, mi, s);
                } else {
                    printf("HW-111 RTC write failed (I2C1 GP26/27).\r\n");
                }
            } else {
                ti990_datetime_t dt;
                if (ti990_ds1307_read(&dt)) {
                    printf("HW-111 RTC: %04u-%02u-%02u %02u:%02u:%02u\r\n",
                           (unsigned)dt.year, (unsigned)dt.month, (unsigned)dt.day,
                           (unsigned)dt.hour, (unsigned)dt.min, (unsigned)dt.sec);
                } else {
                    printf("HW-111 RTC not detected (I2C1 GP26/27). Usage: date [YYYY-MM-DD HH:MM:SS]\r\n");
                }
            }
        } else if (strcmp(cmd, "reset") == 0) {
            tms99000_reset(cpu);
            tms99000_mon_print_regs(cpu);
        } else if (strcmp(cmd, "q") == 0) {
            break;
        } else {
            printf("Unknown command '%s'. Type 'h' for help.\r\n", cmd);
        }
    }
}
