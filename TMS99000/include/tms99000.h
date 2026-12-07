#ifndef TMS99000_H
#define TMS99000_H

#include <stdint.h>
#include <stdbool.h>
#include <stddef.h>

/*
 * TI TMS99000 (TMS99105A / TMS99110A) 16-bit Microprocessor SoftCPU
 * Clean-room, zero-allocation C99 implementation for RP2040 and host.
 *
 * Bit numbering follows TI convention: bit 0 = MSB (0x8000), bit 15 = LSB (0x0001).
 * Byte order is Big-Endian.
 */

/* Status Register (ST) bits */
#define TMS_ST_LGT      0x8000u  /* Bit 0: Logical Greater Than */
#define TMS_ST_AGT      0x4000u  /* Bit 1: Arithmetic Greater Than */
#define TMS_ST_EQ       0x2000u  /* Bit 2: Equal */
#define TMS_ST_C        0x1000u  /* Bit 3: Carry */
#define TMS_ST_OV       0x0800u  /* Bit 4: Overflow */
#define TMS_ST_OP       0x0400u  /* Bit 5: Odd Parity (byte ops) */
#define TMS_ST_XOP      0x0200u  /* Bit 6: Extended Operation in progress */
#define TMS_ST_PRV      0x0100u  /* Bit 7: Privilege (0 = Supervisor, 1 = User) */
#define TMS_ST_MF       0x0080u  /* Bit 8: Map File select */
#define TMS_ST_OVF      0x0040u  /* Bit 9: Arithmetic Overflow Interrupt Enable */
#define TMS_ST_IM_MASK  0x000Fu  /* Bits 12-15: Interrupt Mask (0..15) */

/* Interrupt / Trap Vectors (Word addresses in RAM) */
#define TMS_VEC_RESET   0x0000u  /* Level 0: Reset (WP @ 0000, PC @ 0002) */
#define TMS_VEC_IRQ1    0x0004u  /* Level 1: External IRQ 1 */
#define TMS_VEC_MID     0x0008u  /* Level 2: Macro Instruction Detect / Priv Violation */

/* Memory & CRU HAL Callbacks */
typedef uint8_t (*tms_mem_read_fn)(void *ctx, uint16_t addr);
typedef void    (*tms_mem_write_fn)(void *ctx, uint16_t addr, uint8_t val);
typedef uint8_t (*tms_cru_read_fn)(void *ctx, uint16_t bit_addr);
typedef void    (*tms_cru_write_fn)(void *ctx, uint16_t bit_addr, uint8_t val);
typedef void    (*tms_lmf_fn)(void *ctx, uint8_t map_file, uint16_t base_addr);
typedef void    (*tms_ld_map_fn)(void *ctx, uint16_t map_addr, bool enable);
typedef void    (*tms_ckon_fn)(void *ctx, bool on);

typedef struct tms99000_cpu {
    /* Core on-chip registers */
    uint16_t pc;
    uint16_t wp;
    uint16_t st;

    /* Execution state */
    bool     idle;
    bool     halted;
    bool     priv_violation;
    bool     mid_trap;
    uint16_t last_opcode;
    uint16_t irq_pending;      /* Bitmask of pending IRQs (bits 1..15) */
    uint32_t instr_count;

    /* Internal flat 64 KB RAM (used when mem_read/mem_write are NULL) */
    uint8_t *ram;
    size_t   ram_size;

    /* Optional external memory HAL (e.g. TIM99610 mapper / external SRAM) */
    tms_mem_read_fn  mem_read;
    tms_mem_write_fn mem_write;
    tms_lmf_fn       lmf_cb;
    tms_ld_map_fn    ld_map_cb;
    tms_ckon_fn      ckon_cb;
    void            *ckon_ctx;
    void            *mem_ctx;

    /* One-instruction LDS / LDD map override state */
    bool             lds_active;
    bool             ldd_active;
    uint16_t         ld_map_addr;

    /* Optional CRU (Communications Register Unit) bit-addressable I/O HAL */
    tms_cru_read_fn  cru_read;
    tms_cru_write_fn cru_write;
    void            *cru_ctx;
} tms99000_cpu_t;

/* Core lifecycle */
void     tms99000_init(tms99000_cpu_t *cpu, uint8_t *ram, size_t ram_size);
void     tms99000_reset(tms99000_cpu_t *cpu);

/* Execute a single instruction (or service highest-priority pending IRQ) */
bool     tms99000_step(tms99000_cpu_t *cpu);

/* Assert or clear an external interrupt level (1..15) */
void     tms99000_set_irq(tms99000_cpu_t *cpu, uint8_t level, bool active);

/* Big-endian memory & workspace register helpers */
uint8_t  tms99000_read_byte(tms99000_cpu_t *cpu, uint16_t addr);
void     tms99000_write_byte(tms99000_cpu_t *cpu, uint16_t addr, uint8_t val);
uint16_t tms99000_read_word(tms99000_cpu_t *cpu, uint16_t addr);
void     tms99000_write_word(tms99000_cpu_t *cpu, uint16_t addr, uint16_t val);

uint16_t tms99000_read_reg(tms99000_cpu_t *cpu, uint8_t reg);
void     tms99000_write_reg(tms99000_cpu_t *cpu, uint8_t reg, uint16_t val);

#endif /* TMS99000_H */
