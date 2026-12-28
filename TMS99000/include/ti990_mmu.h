#ifndef TI990_MMU_H
#define TI990_MMU_H

#include <stdint.h>
#include <stdbool.h>
#include <stddef.h>
#include "tms99000.h"

/*
 * TI-990/10A Memory Mapping Unit (MMU)
 *
 * - Physical RAM: 160 KB (163,840 bytes = 81,920 words) in RP2040 internal SRAM
 *   (64 KB pinned + 96 KB 16x3-way LRU pager cache when SD pager is active)
 * - 3 Map Files (M0, M1, M2), each with 3 Limit/Bias segment pairs:
 *     Segment 0: logical < L0  -> phys = B0 + logical
 *     Segment 1: logical < L1  -> phys = B1 + logical
 *     Segment 2: logical < L2  -> phys = B2 + logical
 * - Optional 1 KB boot ROM overlay at 0xFC00..0xFFFF
 * - Up to four nonoverlapping TILINE register ranges in 0xF800..0xFBFF
 */

#define TI990_PHYS_RAM_SIZE   (160u * 1024u)
#define TI990_MMU_CRU_BASE    0x0FD0u  /* CRU R12 = 0x1FA0 */
#define TI990_TPCS_IO_BASE    0xF800u  /* Standard TI-990/10 WD800/DS10 TPCS */
#define TI990_TPCS_IO_END     0xF80Fu
#define TI990_TILINE_IO_BASE  0xFF00u  /* Deprecated constant; NOT an I/O alias */
#define TI990_TILINE_IO_END   0xFF1Fu
#define TI990_IO_SLOTS        4u
#define TI990_BOOT_ROM_BASE   0xFC00u  /* 1 KB TI-990/10 Boot ROM (0xFC00..0xFFFF) */
#define TI990_BOOT_ROM_SIZE   0x0400u  /* 1 KB */

typedef uint16_t (*ti990_io_read_fn)(void *ctx, uint16_t addr);
typedef void     (*ti990_io_write_fn)(void *ctx, uint16_t addr, uint16_t val);
typedef uint8_t  (*ti990_phys_read_fn)(void *ctx, uint32_t phys_addr);
typedef void     (*ti990_phys_write_fn)(void *ctx, uint32_t phys_addr, uint8_t val);

typedef struct ti990_io_slot {
    uint16_t base, end;
    ti990_io_read_fn read;
    ti990_io_write_fn write;
    void *ctx;
} ti990_io_slot_t;

typedef struct ti990_map_file {
    uint16_t limit[3];  /* Upper logical byte limit for segments 0..2 */
    uint32_t bias[3];   /* Physical byte base offset for segments 0..2 */
} ti990_map_file_t;

typedef struct ti990_mmu {
    uint8_t         *phys_ram;
    size_t           phys_ram_size;

    const uint8_t   *boot_rom;
    bool             boot_rom_enabled;

    bool             map_enabled;
    uint8_t          active_map;       /* 0, 1, or 2 */
    bool             override_active;  /* One-shot LDS/LDD map override */
    uint32_t         override_bias;    /* Physical byte bias for next access */
    bool             tiline_timeout;   /* CRU 0x1FC0 bit 15 (empty TILINE slot) */
    const tms99000_cpu_t *cpu;         /* Attached CPU (for ST bit 8 GET_MAP) */
    ti990_map_file_t maps[3];

    /* TILINE memory-mapped I/O hook (e.g. DS10 disk controller) */
    ti990_io_read_fn  io_read;
    ti990_io_write_fn io_write;
    void             *io_ctx;
    ti990_io_slot_t   io_slots[TI990_IO_SLOTS];

    /* Optional paged physical RAM backend (e.g. 512 KB MicroSD pager) */
    ti990_phys_read_fn  phys_read;
    ti990_phys_write_fn phys_write;
    void               *phys_ctx;
} ti990_mmu_t;

void     ti990_mmu_init(ti990_mmu_t *mmu, uint8_t *phys_ram, size_t phys_ram_size);
void     ti990_mmu_attach(tms99000_cpu_t *cpu, ti990_mmu_t *mmu);
void     ti990_mmu_set_boot_rom(ti990_mmu_t *mmu, const uint8_t *rom, bool enable);
void     ti990_mmu_set_io(ti990_mmu_t *mmu, ti990_io_read_fn r, ti990_io_write_fn w, void *ctx);
bool     ti990_mmu_add_io(ti990_mmu_t *mmu, uint16_t base, uint16_t length,
                         ti990_io_read_fn r, ti990_io_write_fn w, void *ctx);
void     ti990_mmu_set_phys_bus(ti990_mmu_t *mmu, ti990_phys_read_fn r, ti990_phys_write_fn w,
                                void *ctx, size_t total_size);

uint32_t ti990_mmu_translate(const ti990_mmu_t *mmu, uint16_t logical_addr);
uint8_t  ti990_mmu_read_byte(void *ctx, uint16_t addr);
void     ti990_mmu_write_byte(void *ctx, uint16_t addr, uint8_t val);

/* Direct physical RAM access (used by TILINE DMA controllers like DS10) */
uint8_t  ti990_mmu_dma_read_byte(const ti990_mmu_t *mmu, uint32_t phys_addr);
void     ti990_mmu_dma_write_byte(ti990_mmu_t *mmu, uint32_t phys_addr, uint8_t val);

/* TI-990/10 CRU Memory Mapper control (CRU base 0x0FD0 / R12 = 0x1FA0) */
uint8_t  ti990_mmu_cru_read(const ti990_mmu_t *mmu, uint16_t bit_addr);
void     ti990_mmu_cru_write(ti990_mmu_t *mmu, uint16_t bit_addr, uint8_t val);
void     ti990_mmu_lmf(void *ctx, uint8_t map_file, uint16_t base_addr);
void     ti990_mmu_set_override(void *ctx, uint16_t map_addr, bool enable);

#endif /* TI990_MMU_H */
