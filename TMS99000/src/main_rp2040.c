#include "pico/stdlib.h"
#include "tms99000.h"
#include "tms99000_uart.h"
#include "tms99000_mon.h"
#include "ti990_mmu.h"
#include "ti990_bootrom.h"
#include "ti990_ds10.h"
#include "ti990_sd.h"
#include "ti990_exfat.h"
#include "ti990_pager.h"
#include "ti990_devtab.h"
#include "ti990_memstat.h"
#include "ti990_mux.h"
#include "ti990_rtc.h"
#include "ti990_ds1307.h"
#include "ti990_rgb.h"
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

/* 160 KB physical RAM in RP2040 internal SRAM (64 KB pinned + 96 KB 16x3-way LRU pager cache) */
static uint8_t phys_ram[TI990_PHYS_RAM_SIZE];

/* 15 MB QSPI Flash XIP window for DS10 DX10 disk pack (0x10100000..0x10FFFFFF) */
#define RP2040_DS10_FLASH_XIP_ADDR  0x10100000u
#define RP2040_DS10_FLASH_SIZE      (15u * 1024u * 1024u)

static tms99000_cpu_t  cpu;
static ti990_mmu_t     mmu;
static ti990_ds10_t    ds10;
static ti990_ds10_t    ds10_secondary;
static ti990_exfat_bank_t disk_banks[2];
static ti990_sd_t      sd;
static ti990_exfat_t   exfat;
static ti990_pager_t   pager;
static ti990_devtab_t  devtab;
static ti990_mux_t     mux;
static ti990_rtc_t     rtc;
static struct repeating_timer rtc_timer;

static void pico_tx(void *ctx, uint8_t ch) {
    (void)ctx;
    putchar_raw((int)ch);
}

static void pico_link_poll(void *ctx) {
    (void)ctx;
    static bool was_connected = true;
    bool connected = stdio_usb_connected();
    if (connected != was_connected) {
        ti990_mux_transport_reset(&mux); /* Never replay an old link's partial frame. */
        was_connected = connected;
    }
}

static int pico_rx(void *ctx) {
    (void)ctx;
    if (!stdio_usb_connected()) return -1;
    int c = getchar_timeout_us(0);
    return (c == PICO_ERROR_TIMEOUT) ? -1 : c;
}

static bool rtc_timer_cb(struct repeating_timer *t) {
    (void)t;
    rtc.tick_pending = true;
    return true;
}

static void rtc_ckon_cb(void *ctx, bool on) {
    ti990_rtc_t *r = (ti990_rtc_t *)ctx;
    if (on) {
        ti990_rtc_enable(r, true);
    } else {
        /* On TI-990/10, DX10 executes CKOF at 56B6 to acknowledge/clear the pending RTC tick */
        r->tick_pending = false;
    }
}

int main(void) {
    ti990_memstat_init();
    stdio_init_all();
    stdio_set_translate_crlf(&stdio_usb, false);
    ti990_rgb_init();

    /* Wait for USB CDC terminal connection so boot banner is always visible */
    while (!stdio_usb_connected()) {
        sleep_ms(100);
    }
    sleep_ms(200);

    memset(phys_ram, 0, sizeof(phys_ram));
    tms99000_init(&cpu, phys_ram, sizeof(phys_ram));

    /* Attach TI-990/10A 160 KB MMU + Official TI-990/10 Boot ROM @ 0xF800 */
    ti990_mmu_init(&mmu, phys_ram, sizeof(phys_ram));
    ti990_mmu_set_boot_rom(&mmu, ti990_10_boot_rom, true);
    ti990_mmu_attach(&cpu, &mmu);

    /* Load Flash-.rodata baseline descriptors into the 48-slot target device registry */
    if (ti990_devtab_load_rp2040_baseline(&devtab) != TI990_DEV_OK) {
        panic("Invalid RP2040 target device registry baseline");
    }

    /* Attach TILINE DS10 Disk Controller:
     *   1. MicroSD SPI0 with exFAT multi-disk (DS10_0.DSK .. DS10_7.DSK)
     *   2. Raw MicroSD SPI0 (if no exFAT filesystem)
     *   3. 15 MB QSPI Flash XIP fallback (if no MicroSD card)
     */
    ti990_ds10_init(&ds10, (const uint8_t *)RP2040_DS10_FLASH_XIP_ADDR,
                    RP2040_DS10_FLASH_SIZE, &mmu);
    ti990_ds10_set_cpu(&ds10, &cpu);
    (void)ti990_ds10_configure(&ds10, 0xF800u, 13u, true);
    ti990_ds10_init(&ds10_secondary, NULL, 0u, &mmu);
    ti990_ds10_set_cpu(&ds10_secondary, &cpu);
    (void)ti990_ds10_configure(&ds10_secondary, 0xF820u, 12u, true);
    for (uint8_t u = 0; u < DS10_MAX_UNITS; u++) {
        (void)ti990_ds10_set_unit(&ds10, u, &ti990_geometry_wd500, u == 0u, false);
        (void)ti990_ds10_set_unit(&ds10_secondary, u, &ti990_geometry_ds300, false, false);
    }
    bool sd_ok = false;
    unsigned sd_tries = 0;
    for (sd_tries = 1u; sd_tries <= 3u; sd_tries++) {
        if (ti990_sd_init(&sd)) {
            sd_ok = true;
            break;
        }
        sleep_ms(50);
    }
    bool exfat_ok = false;
    bool exfat_dirty = false;
    bool pager_ok = false;
    bool sd_rw_ok = false;
    uint32_t pager_total_size = 0;
    const char *pager_file = NULL;
    uint8_t exfat_units = 0;
    if (sd_ok) {
        if (ti990_exfat_mount(&exfat, ti990_sd_blk_read, ti990_sd_blk_write, &sd)) {
            exfat_ok = true;
            {
                uint8_t *vbr = (uint8_t *)malloc(512u);
                if (vbr) {
                    if (ti990_sd_blk_read(&sd, exfat.part_lba, vbr)) {
                        uint16_t vflags = (uint16_t)vbr[106] | ((uint16_t)vbr[107] << 8);
                        exfat_dirty = (vflags & 0x0002u) != 0u;
                    }
                    free(vbr);
                }
            }
            exfat_units = ti990_exfat_auto_attach(&exfat);
            if (!ti990_exfat_bind_bank(&disk_banks[0], &exfat, 0u, &ds10) ||
                !ti990_exfat_bind_bank(&disk_banks[1], &exfat, 4u, &ds10_secondary)) {
                panic("Invalid dual-controller exFAT bank configuration");
            }

            static const struct { const char *name; uint32_t size; } swap_candidates[] = {
                /* Cap 1 MB swap files at 960 KB (0xF0000) to stay strictly below TILINE I/O (0xF8000..0xFFFFF) */
                { "RAM1M.BIN",     960u * 1024u },
                { "RAM1MB.BIN",    960u * 1024u },
                { "RAM1024K.BIN",  960u * 1024u },
                { "RAM512K.BIN",   512u * 1024u },
            };
            uint32_t swap_lba = 0;
            uint64_t swap_size = 0;
            for (unsigned i = 0; i < (unsigned)(sizeof(swap_candidates) / sizeof(swap_candidates[0])); i++) {
                if (ti990_exfat_find_contiguous(&exfat, swap_candidates[i].name, &swap_lba, &swap_size) &&
                    swap_size >= swap_candidates[i].size) {
                    pager_file = swap_candidates[i].name;
                    pager_total_size = swap_candidates[i].size;
                    break;
                }
            }
            if (pager_file != NULL) {
                /* 1-block SD write/readback self-test on swap file (heap-allocated to protect SCRATCH_Y stack) */
                uint8_t *wb = (uint8_t *)malloc(512u);
                uint8_t *rb = (uint8_t *)malloc(512u);
                if (wb && rb) {
                    for (unsigned i = 0; i < 512u; i++) wb[i] = (uint8_t)(0xA5u ^ i);
                    bool wr_ok = ti990_sd_blk_write(&sd, swap_lba, wb);
                    bool rd_ok = wr_ok && ti990_sd_blk_read(&sd, swap_lba, rb);
                    sd_rw_ok = rd_ok && (memcmp(wb, rb, 512u) == 0);
                    memset(wb, 0, 512u);
                    ti990_sd_blk_write(&sd, swap_lba, wb);
                }
                free(rb);
                free(wb);

                ti990_pager_init(&pager, phys_ram, pager_total_size, swap_lba,
                                 ti990_sd_blk_read, ti990_sd_blk_write, &sd);
                ti990_mmu_set_phys_bus(&mmu, ti990_pager_read_byte, ti990_pager_write_byte,
                                       &pager, pager_total_size);
                pager_ok = true;
            }
        } else {
            ti990_ds10_set_backend(&ds10, ti990_sd_ds10_read, ti990_sd_ds10_write, &sd);
        }
    }
    ti990_mmu_set_io(&mmu, ti990_ds10_io_read, ti990_ds10_io_write, &ds10);
    if (!ti990_mmu_add_io(&mmu, 0xF820u, 16u,
                         ti990_ds10_io_read, ti990_ds10_io_write, &ds10_secondary)) {
        panic("Overlapping TILINE controller address");
    }

    /* Attach mux48 transport; retain the ten-endpoint guest map (no W3 expansion). */
    ti990_mux_init(&mux, pico_tx, pico_rx, NULL);
    mux.link_poll = pico_link_poll; /* Observe disconnect even under RX backpressure. */
    ti990_mux_set_mmu(&mux, &mmu);
    ti990_mux_attach(&cpu, &mux);

    /* Initialize & enable 120 Hz Line-Frequency RTC (Level 5 IRQ; CPU IM masks it until OS lowers IM >= 5) */
    ti990_rtc_init(&rtc);
    ti990_rtc_enable(&rtc, true);
    cpu.ckon_cb = rtc_ckon_cb;
    cpu.ckon_ctx = &rtc;
    add_repeating_timer_us(-8333, rtc_timer_cb, NULL, &rtc_timer);

    /* Probe HW-111 (DS1307 I2C RTC on I2C1 GP26=SDA, GP27=SCL) */
    bool ds1307_ok = ti990_ds1307_init();
    ti990_datetime_t dt;
    bool ds1307_valid = ds1307_ok && ti990_ds1307_read(&dt);

    printf("\r\nTI-990/10A (TMS99000) RP2040 Platform Ready:\r\n");
    if (pager_ok) {
        printf("  RAM : %u KB paged (64 KB pinned + %u KB LRU cache via %s, SD RW: %s)\r\n",
               (unsigned)(pager_total_size / 1024u),
               (unsigned)(TI990_PAGER_CACHE_SIZE / 1024u),
               pager_file, sd_rw_ok ? "PASS" : "FAIL");
    } else {
        printf("  RAM : %u KB mapped (3 map files; add RAM1M.BIN or RAM512K.BIN on SD)\r\n",
               (unsigned)(TI990_PHYS_RAM_SIZE / 1024u));
    }
    printf("  DEV : %u/%u target slots active (Flash-const descriptors)\r\n",
           (unsigned)ti990_devtab_count(&devtab), (unsigned)TI990_MAX_DEVICES);
    ti990_memstat_print();
    if (exfat_ok) {
        printf("  DISK: MicroSD exFAT (%u/8 units mounted, try=%u, dirty=%s)\r\n",
               (unsigned)exfat_units, sd_tries, exfat_dirty ? "YES" : "no");
    } else if (sd_ok) {
        printf("  DS10: MicroSD SPI0 (%s, raw 256B/sector mapped)\r\n", sd.sdhc ? "SDHC/SDXC" : "SDSC");
    } else {
        printf("  DS10: 15 MB QSPI Flash XIP @ 0x%08X (no SD detected)\r\n", (unsigned)RP2040_DS10_FLASH_XIP_ADDR);
    }
    printf("  TPCS: C0 >F800 IRQ13; C1 >F820 IRQ12; four units per controller\r\n");
    if (ds1307_valid) {
        printf("  RTC : 120 Hz IRQ5 + HW-111 DS1307 (I2C1 GP26/27: %04u-%02u-%02u %02u:%02u:%02u)\r\n",
               (unsigned)dt.year, (unsigned)dt.month, (unsigned)dt.day,
               (unsigned)dt.hour, (unsigned)dt.min, (unsigned)dt.sec);
    } else {
        printf("  RTC : 120 Hz IRQ5 (HW-111 DS1307 I2C1 GP26/27: not detected)\r\n");
    }

    tms99000_mon_attach_storage(&ds10, exfat_ok ? &exfat : NULL);
    tms99000_mon_attach_mux(&mux);
    tms99000_mon_attach_rtc(&rtc);
    tms99000_mon_attach_pager(pager_ok ? &pager : NULL);
    tms99000_mon_load_demo(&cpu);
    tms99000_mon_run(&cpu);

    while (true) {
        tight_loop_contents();
    }
    return 0;
}
