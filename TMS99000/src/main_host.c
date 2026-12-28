#include "tms99000.h"
#include "tms99000_uart.h"
#include "tms99000_mon.h"
#include "ti990_mmu.h"
#include "ti990_ds10.h"
#include "ti990_exfat.h"
#include "ti990_rtc.h"
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

static uint8_t phys_ram[TI990_PHYS_RAM_SIZE];
static uint8_t mock_disk[64 * DS10_SECTOR_SIZE];
static char uart_capture[128];
static size_t uart_capture_len = 0;

bool mock_exfat_r(void *ctx, uint32_t lba512, uint8_t buf[512]) {
    if (lba512 >= 16u) return false;
    memcpy(buf, (const uint8_t *)ctx + lba512 * 512u, 512u);
    return true;
}

bool mock_exfat_w(void *ctx, uint32_t lba512, const uint8_t buf[512]) {
    if (lba512 >= 16u) return false;
    memcpy((uint8_t *)ctx + lba512 * 512u, buf, 512u);
    return true;
}

static void capture_tx(void *ctx, uint8_t ch) {
    (void)ctx;
    if (uart_capture_len + 1u < sizeof(uart_capture)) {
        uart_capture[uart_capture_len++] = (char)ch;
        uart_capture[uart_capture_len] = '\0';
    }
}

static void stdout_tx(void *ctx, uint8_t ch) {
    (void)ctx;
    putchar((int)ch);
    fflush(stdout);
}

#define CHECK(cond, msg) do { \
    if (!(cond)) { \
        fprintf(stderr, "FAIL: %s (line %d)\n", msg, __LINE__); \
        return 1; \
    } \
} while (0)

static int run_self_tests(void) {
    tms99000_cpu_t  cpu;
    ti990_mmu_t     mmu;
    ti990_ds10_t    ds10;
    ti990_rtc_t     rtc;
    tms99000_uart_t uart;

    memset(phys_ram, 0, sizeof(phys_ram));
    memset(mock_disk, 0, sizeof(mock_disk));
    tms99000_init(&cpu, phys_ram, sizeof(phys_ram));
    ti990_mmu_init(&mmu, phys_ram, sizeof(phys_ram));
    ti990_mmu_attach(&cpu, &mmu);
    ti990_ds10_init(&ds10, mock_disk, sizeof(mock_disk), &mmu);
    ti990_mmu_set_io(&mmu, ti990_ds10_io_read, ti990_ds10_io_write, &ds10);
    tms99000_uart_init(&uart, TMS_UART_DEFAULT_CRU_BASE, capture_tx, NULL, NULL);
    tms99000_uart_attach(&cpu, &uart);
    ti990_rtc_init(&rtc);

    /* 1. Reset + Demo CRU UART test */
    uart_capture_len = 0;
    uart_capture[0] = '\0';
    tms99000_mon_load_demo(&cpu);
    int steps = 0;
    while (steps < 1000 && tms99000_step(&cpu)) steps++;
    CHECK(cpu.idle, "Demo should end in IDLE");
    CHECK(strcmp(uart_capture, "TMS99000 OK\r\n") == 0, "CRU UART output mismatch");

    /* 2. Signed MPYS & DIVS (TMS99000 extensions) */
    memset(phys_ram, 0, sizeof(phys_ram));
    tms99000_write_word(&cpu, 0x0000u, 0x0100u);
    tms99000_write_word(&cpu, 0x0002u, 0x0200u);
    tms99000_reset(&cpu);
    tms99000_write_word(&cpu, 0x0200u, 0x0200u);
    tms99000_write_word(&cpu, 0x0202u, 0xFF9Cu);
    tms99000_write_word(&cpu, 0x0204u, 0x0202u);
    tms99000_write_word(&cpu, 0x0206u, 0x0019u);
    tms99000_write_word(&cpu, 0x0208u, 0x01C2u); /* MPYS R2 */
    tms99000_write_word(&cpu, 0x020Au, 0x0203u);
    tms99000_write_word(&cpu, 0x020Cu, 0xFFF9u);
    tms99000_write_word(&cpu, 0x020Eu, 0x0183u); /* DIVS R3 */
    tms99000_step(&cpu);
    tms99000_step(&cpu);
    tms99000_step(&cpu);
    CHECK(tms99000_read_reg(&cpu, 0u) == 0xFFFFu, "MPYS high word");
    CHECK(tms99000_read_reg(&cpu, 1u) == 0xF63Cu, "MPYS low word (-2500)");
    tms99000_step(&cpu);
    tms99000_step(&cpu);
    CHECK(tms99000_read_reg(&cpu, 0u) == 357u, "DIVS quotient (357)");
    CHECK(tms99000_read_reg(&cpu, 1u) == 0xFFFFu, "DIVS remainder (-1)");

    /* 3. BLSK (TMS99000 Branch Immediate and Push Link to Stack) */
    tms99000_write_reg(&cpu, 10u, 0x0400u);
    tms99000_write_word(&cpu, 0x0210u, 0x00BAu);
    tms99000_write_word(&cpu, 0x0212u, 0x0300u);
    tms99000_step(&cpu);
    CHECK(cpu.pc == 0x0300u, "BLSK target PC");
    CHECK(tms99000_read_reg(&cpu, 10u) == 0x03FEu, "BLSK decremented SP");
    CHECK(tms99000_read_word(&cpu, 0x03FEu) == 0x0214u, "BLSK pushed return PC");

    /* 4. Privilege Violation Trap */
    tms99000_write_word(&cpu, 0x0008u, 0x0500u);
    tms99000_write_word(&cpu, 0x000Au, 0x0600u);
    cpu.st |= TMS_ST_PRV;
    tms99000_write_word(&cpu, 0x0300u, 0x0340u);
    tms99000_step(&cpu);
    CHECK(cpu.priv_violation && cpu.mid_trap, "PRV violation should trap to MID");
    CHECK(cpu.wp == 0x0500u && cpu.pc == 0x0600u, "MID trap vector WP/PC");
    CHECK((cpu.st & TMS_ST_PRV) == 0u, "MID trap should re-enter Supervisor mode");

    /* 5. TI-990/10A 192 KB MMU Mapping Test (~limit = 0x7FFF -> limit = 0x8000) */
    mmu.maps[1].limit[0] = 0x8000u;
    mmu.maps[1].bias[0]  = 0x20000u; /* Map logical 0x0000..0x7FFF -> physical 128 KB..160 KB */
    cpu.st |= 0x0080u; /* ST_MAP = 1 selects Map File 1 */
    mmu.map_enabled = true;
    tms99000_write_word(&cpu, 0x1000u, 0xCAFEu);
    CHECK(phys_ram[0x21000u] == 0xCAu && phys_ram[0x21001u] == 0xFEu, "MMU Map 1 translation");
    mmu.map_enabled = false;
    cpu.st &= (uint16_t)~0x0080u;
    CHECK(tms99000_read_word(&cpu, 0x1000u) == 0x0000u, "Unmapped RAM isolated from Map 1");

    /* 6. TILINE DS10 TPCS Disk DMA Read & Write + Dirty Cache Test (at 0xF800) */
    mock_disk[0] = 0xDEu;
    mock_disk[1] = 0xADu;
    mock_disk[2] = 0xBEu;
    mock_disk[3] = 0xEFu;
    /* Program TPCS at 0xF800: Read 256 bytes from Unit 0 LBA 0 -> phys 0x10000 */
    tms99000_write_word(&cpu, 0xF802u, (uint16_t)(DS10_CMD_READ << 8)); /* W1: READ, Head 0 */
    tms99000_write_word(&cpu, 0xF804u, 0x0000u); /* W2: Sector 0 */
    tms99000_write_word(&cpu, 0xF806u, 0x0000u); /* W3: Cyl 0 */
    tms99000_write_word(&cpu, 0xF808u, 256u);    /* W4: 256 bytes */
    tms99000_write_word(&cpu, 0xF80Au, 0x0000u); /* W5: DMA low */
    tms99000_write_word(&cpu, 0xF80Cu, 0x0001u); /* W6: Unit 0, DMA high = 1 -> 0x10000 */
    tms99000_write_word(&cpu, 0xF80Eu, 0x0000u); /* W7: GO (IDLE=0) */
    CHECK((tms99000_read_word(&cpu, 0xF80Eu) & DS10_STAT_COMPLETE) != 0u, "DS10 READ complete");
    CHECK(phys_ram[0x10000u] == 0xDEu && phys_ram[0x10003u] == 0xEFu, "DS10 DMA read into 64KB+");

    /* Write back modified sector to LBA 1 via DS10 dirty cache and verify */
    phys_ram[0x10000u] = 0x99u;
    tms99000_write_word(&cpu, 0xF802u, (uint16_t)(DS10_CMD_WRITE << 8)); /* W1: WRITE, Head 0 */
    tms99000_write_word(&cpu, 0xF804u, 0x0001u); /* W2: Sector 1 */
    tms99000_write_word(&cpu, 0xF80Eu, 0x0000u); /* W7: GO */
    CHECK((tms99000_read_word(&cpu, 0xF80Eu) & DS10_STAT_COMPLETE) != 0u, "DS10 WRITE complete");
    uint8_t verify_sec[DS10_SECTOR_SIZE];
    CHECK(ti990_ds10_read_sector(&ds10, 0u, 1u, verify_sec) && verify_sec[0] == 0x99u, "DS10 dirty cache readback");

    /* 7. exFAT Multi-Disk Abstraction Test (Unit 0 = DS10_0.DSK, Unit 1 = DS10_1.DSK) */
    static uint8_t mock_exfat[16 * 512];
    memset(mock_exfat, 0, sizeof(mock_exfat));
    /* Superfloppy exFAT VBR at sector 0: FAT @ sec 2, Heap @ sec 4, Root @ cl 2, 1 sec/cl */
    memcpy(mock_exfat + 3, "EXFAT   ", 8);
    mock_exfat[80] = 2u;   /* fat_offset = 2 */
    mock_exfat[84] = 2u;   /* fat_length = 2 */
    mock_exfat[88] = 4u;   /* cluster_heap_offset = 4 */
    mock_exfat[92] = 10u;  /* cluster_count = 10 */
    mock_exfat[96] = 2u;   /* first_cluster_of_root = 2 */
    mock_exfat[108] = 9u;  /* 512 bytes/sector */
    mock_exfat[109] = 0u;  /* 1 sector/cluster */
    /* Root dir at cluster 2 (sector 4): DS10_0.DSK (cl 3, 512B), DS10_1.DSK (cl 4, 512B) */
    uint8_t *rd = mock_exfat + 4 * 512;
    const char *fnames[2] = { "DS10_0.DSK", "DS10_1.DSK" };
    for (int f = 0; f < 2; f++) {
        uint8_t *e = rd + f * 96;
        e[0] = 0x85u; /* File entry */
        e[32] = 0xC0u; e[33] = 0x02u; /* Stream ext, NoFatChain=1 */
        e[35] = 10u; /* name_len */
        e[32 + 20] = (uint8_t)(3 + f); /* first_cluster = 3, 4 */
        e[32 + 25] = 2u; /* data_length = 512 (0x0200) */
        e[64] = 0xC1u; /* File name */
        for (int c = 0; c < 10; c++) e[64 + 2 + c * 2] = (uint8_t)fnames[f][c];
    }
    mock_exfat[5 * 512 + 0] = 0xA1u; /* Unit 0 (cl 3 -> sec 5) signature */
    mock_exfat[6 * 512 + 0] = 0xB2u; /* Unit 1 (cl 4 -> sec 6) signature */

    /* Local static lambdas via helper functions */
    ti990_exfat_t exfat;
    /* Use direct block access through mock_exfat */
    extern bool mock_exfat_r(void *ctx, uint32_t lba512, uint8_t buf[512]);
    extern bool mock_exfat_w(void *ctx, uint32_t lba512, const uint8_t buf[512]);
    CHECK(ti990_exfat_mount(&exfat, mock_exfat_r, mock_exfat_w, mock_exfat), "exFAT mount");
    CHECK(ti990_exfat_auto_attach(&exfat) == 2u, "exFAT auto-attach 2 DS10 units");
    ti990_ds10_set_backend(&ds10, ti990_exfat_ds10_read, ti990_exfat_ds10_write, &exfat);

    /* TILINE DS10 TPCS DMA Read Unit 0 (W6 hi = 0) and Unit 1 (W6 hi = 1) */
    tms99000_write_word(&cpu, 0xF802u, (uint16_t)(DS10_CMD_READ << 8));
    tms99000_write_word(&cpu, 0xF804u, 0x0000u);
    tms99000_write_word(&cpu, 0xF806u, 0x0000u);
    tms99000_write_word(&cpu, 0xF808u, 256u);
    tms99000_write_word(&cpu, 0xF80Au, 0x0000u);
    tms99000_write_word(&cpu, 0xF80Cu, 0x0001u); /* Unit 0, DMA 0x10000 */
    tms99000_write_word(&cpu, 0xF80Eu, 0x0000u); /* W7: GO */
    CHECK(phys_ram[0x10000u] == 0xA1u, "exFAT DS10 Unit 0 DMA read");

    tms99000_write_word(&cpu, 0xF80Cu, 0x0101u); /* Unit 1, DMA 0x10000 */
    tms99000_write_word(&cpu, 0xF80Eu, 0x0000u); /* W7: GO */
    CHECK(phys_ram[0x10000u] == 0xB2u, "exFAT DS10 Unit 1 DMA read");

    /* 7b. exFAT DS10 Write + Readback Test (256B sector write & verify) */
    for (unsigned i = 0; i < 256u; i++) phys_ram[0x10200u + i] = (uint8_t)(0x5Au ^ i);
    tms99000_write_word(&cpu, 0xF802u, 0x0300u); /* W1: DS10_CMD_WRITE */
    tms99000_write_word(&cpu, 0xF804u, 0x0001u); /* W2: LBA 1 (offset 256 in 512B block) */
    tms99000_write_word(&cpu, 0xF806u, 0x0000u);
    tms99000_write_word(&cpu, 0xF808u, 256u);
    tms99000_write_word(&cpu, 0xF80Au, 0x0200u);
    tms99000_write_word(&cpu, 0xF80Cu, 0x0001u); /* Unit 0, DMA 0x10200 */
    tms99000_write_word(&cpu, 0xF80Eu, 0x0000u); /* W7: GO */
    CHECK((tms99000_read_word(&cpu, 0xF80Eu) & DS10_STAT_ERROR) == 0u, "exFAT DS10 Unit 0 DMA write status");
    memset(&phys_ram[0x10400u], 0, 256u);
    tms99000_write_word(&cpu, 0xF802u, 0x0200u); /* W1: DS10_CMD_READ */
    tms99000_write_word(&cpu, 0xF804u, 0x0001u); /* W2: LBA 1 */
    tms99000_write_word(&cpu, 0xF80Au, 0x0400u);
    tms99000_write_word(&cpu, 0xF80Cu, 0x0001u); /* Unit 0, DMA 0x10400 */
    tms99000_write_word(&cpu, 0xF80Eu, 0x0000u); /* W7: GO */
    CHECK(memcmp(&phys_ram[0x10200u], &phys_ram[0x10400u], 256u) == 0, "exFAT DS10 Unit 0 write/readback");

    /* 8. RTC Level 5 Interrupt Test */
    tms99000_write_word(&cpu, 0x0014u, 0x0700u); /* Level 5 WP */
    tms99000_write_word(&cpu, 0x0016u, 0x0800u); /* Level 5 PC */
    cpu.st = 0x0005u; /* Enable interrupts up to level 5 */
    cpu.idle = false;
    ti990_rtc_enable(&rtc, true);
    ti990_rtc_tick(&rtc, &cpu);
    tms99000_step(&cpu);
    CHECK(cpu.wp == 0x0700u && cpu.pc == 0x0800u, "RTC Level 5 IRQ vector");

    ti990_exfat_unmount(&exfat);
    ti990_ds10_deinit(&ds10);
    printf("ALL TMS99000 + TI-990/10A (MMU / DS10 / RTC) SELF-TESTS PASSED!\n");
    return 0;
}

int main(int argc, char **argv) {
    if (argc > 1 && strcmp(argv[1], "--mon") == 0) {
        tms99000_cpu_t  cpu;
        ti990_mmu_t     mmu;
        ti990_ds10_t    ds10;
        tms99000_uart_t uart;
        memset(phys_ram, 0, sizeof(phys_ram));
        tms99000_init(&cpu, phys_ram, sizeof(phys_ram));
        ti990_mmu_init(&mmu, phys_ram, sizeof(phys_ram));
        ti990_mmu_attach(&cpu, &mmu);
        ti990_ds10_init(&ds10, mock_disk, sizeof(mock_disk), &mmu);
        ti990_mmu_set_io(&mmu, ti990_ds10_io_read, ti990_ds10_io_write, &ds10);
        tms99000_uart_init(&uart, TMS_UART_DEFAULT_CRU_BASE, stdout_tx, NULL, NULL);
        tms99000_uart_attach(&cpu, &uart);
        tms99000_mon_load_demo(&cpu);
        tms99000_mon_run(&cpu);
        ti990_ds10_deinit(&ds10);
        return 0;
    }
    return run_self_tests();
}
