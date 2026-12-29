/* Focused regression for TMS99000 PC-relative jump signed-shift semantics
 * (src/tms99000.c:532). Exercises every 8-bit signed displacement -128..+127
 * and 16-bit PC wraparound under strict -fsanitize=undefined.
 */
#include <stdio.h>
#include <stdint.h>
#include <string.h>
#include "tms99000.h"

static uint8_t ram[65536];

int main(void) {
    unsigned checks = 0u, failures = 0u;
    tms99000_cpu_t cpu;
    tms99000_init(&cpu, ram, sizeof(ram));

    /* Test all 256 signed 8-bit displacements for unconditional JMP (0x10xx) */
    for (int d = -128; d <= 127; d++) {
        uint16_t base_pcs[3] = { 0x1000u, 0x0002u, 0xFFFEu };
        for (int k = 0; k < 3; k++) {
            uint16_t pc0 = base_pcs[k];
            uint16_t op = (uint16_t)(0x1000u | ((uint8_t)(int8_t)d));
            ram[pc0] = (uint8_t)(op >> 8);
            ram[(uint16_t)(pc0 + 1u)] = (uint8_t)(op & 0xFFu);
            cpu.pc = pc0;
            cpu.wp = 0x0100u;
            cpu.st = 0x0000u;
            cpu.idle = false;
            tms99000_step(&cpu);
            uint16_t expected = (uint16_t)((pc0 + 2u) + (uint16_t)((int32_t)d * 2));
            checks++;
            if (cpu.pc != expected) {
                failures++;
                fprintf(stderr, "FAIL: pc0=%04X disp=%d got=%04X exp=%04X\n",
                        pc0, d, cpu.pc, expected);
            }
        }
    }

    /* Also exercise DIVS (0x0182 = DIVS R2) with negative high word R0 = 0xFFFF (-1) and INT32_MIN / -1 */
    {
        uint16_t pc0 = 0x2000u;
        uint16_t op = 0x0182u; /* DIVS R2 */
        ram[pc0] = (uint8_t)(op >> 8);
        ram[pc0 + 1u] = (uint8_t)(op & 0xFFu);
        cpu.pc = pc0;
        cpu.wp = 0x0100u;
        cpu.st = 0x0000u;
        cpu.idle = false;
        /* -100 / 7 = -14 rem -2 (0xFFFF:0xFF9C / 7) */
        tms99000_write_reg(&cpu, 0u, 0xFFFFu);
        tms99000_write_reg(&cpu, 1u, 0xFF9Cu);
        tms99000_write_reg(&cpu, 2u, 0x0007u);
        tms99000_step(&cpu);
        checks++;
        if ((int16_t)tms99000_read_reg(&cpu, 0u) != -14 ||
            (int16_t)tms99000_read_reg(&cpu, 1u) != -2 ||
            (cpu.st & TMS_ST_OV) != 0u) {
            failures++;
            fprintf(stderr, "FAIL: DIVS -100/7 q=%d r=%d ov=%u\n",
                    (int16_t)tms99000_read_reg(&cpu, 0u),
                    (int16_t)tms99000_read_reg(&cpu, 1u),
                    (unsigned)(cpu.st & TMS_ST_OV));
        }
        /* INT32_MIN / -1 must set OV without UB */
        cpu.pc = pc0;
        cpu.st = 0x0000u;
        tms99000_write_reg(&cpu, 0u, 0x8000u);
        tms99000_write_reg(&cpu, 1u, 0x0000u);
        tms99000_write_reg(&cpu, 2u, 0xFFFFu);
        tms99000_step(&cpu);
        checks++;
        if ((cpu.st & TMS_ST_OV) == 0u) {
            failures++;
            fprintf(stderr, "FAIL: DIVS INT32_MIN/-1 expected OV\n");
        }
    }
    printf("CPU JMP & DIVS UBSAN SUITE: %u checks, %u failures\n", checks, failures);
    return failures ? 1 : 0;
}
