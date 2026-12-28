#ifndef TI990_DS10_H
#define TI990_DS10_H

#include <stdint.h>
#include <stdbool.h>
#include <stddef.h>
#include "ti990_mmu.h"

/*
 * TI-990 TILINE DS10 / WD800 TPCS Disk Controller Emulation
 *
 * Exact TI-990/10 TPCS Register Layout (8 x 16-bit words at 0xF800..0xF80F):
 *   W0 (+0):  Drive status / seek attention
 *   W1 (+2):  High byte bits 0..2 = Command; Low byte bits 0..5 = Head
 *   W2 (+4):  Low byte = Sector
 *   W3 (+6):  Cylinder
 *   W4 (+8):  Transfer Length (bytes)
 *   W5 (+10): DMA Physical Address (low 16 bits)
 *   W6 (+12): High-byte low nibble = unit select, low byte = DMA address high
 *             Configured mode: one-hot 8/4/2/1 = units 0/1/2/3.
 *             Legacy init-only mode retains binary 0/1/2/3 for compatibility.
 *   W7 (+14): Controller status/control. Write IDLE=0 to start a command.
 * Configurable 16-byte register bank and IRQ; no alias in boot ROM space.
 */

#define DS10_SECTOR_SIZE        256u
#define DS10_SECTORS_PER_TRACK  32u
#define DS10_HEADS              4u
#define DS10_CYLINDERS          150u
#define DS10_DIRTY_CACHE_SLOTS  16u
#define DS10_MAX_UNITS          4u

typedef struct ti990_disk_geometry {
    uint16_t cylinders, heads, sectors, sector_bytes, overhead;
} ti990_disk_geometry_t;
extern const ti990_disk_geometry_t ti990_geometry_wd500;
extern const ti990_disk_geometry_t ti990_geometry_ds300;

/* TI-990 TPCS Commands (W1 high byte & 0x07, verified against sim990/simdsk.c) */
#define DS10_CMD_STORE_REGS     0u
#define DS10_CMD_FORMAT         1u
#define DS10_CMD_READ           2u
#define DS10_CMD_WRITE          3u
#define DS10_CMD_READ_UNFMT     4u
#define DS10_CMD_WRITE_UNFMT    5u
#define DS10_CMD_SEEK           6u
#define DS10_CMD_RESTORE        7u

/* TI-990 TPCS W7 controller status/control flags */
#define DS10_STAT_IDLE          0x8000u
#define DS10_STAT_COMPLETE      0x4000u
#define DS10_STAT_ERROR         0x2000u
#define DS10_STAT_INT_EN        0x1000u
#define DS10_STAT_LOCKOUT       0x0800u

typedef struct ds10_dirty_slot {
    bool     valid;
    uint32_t lba;
    uint8_t  data[DS10_SECTOR_SIZE];
} ds10_dirty_slot_t;

typedef bool (*ds10_sector_read_fn)(void *ctx, uint8_t unit, uint32_t lba, uint8_t out[DS10_SECTOR_SIZE]);
typedef bool (*ds10_sector_write_fn)(void *ctx, uint8_t unit, uint32_t lba, const uint8_t in[DS10_SECTOR_SIZE]);

typedef struct ti990_ds10 {
    const uint8_t    *flash_base;
    size_t            image_size;
    ti990_mmu_t      *mmu;
    tms99000_cpu_t   *cpu;
    uint16_t          io_base;
    uint8_t           irq_level;
    bool              one_hot_units;
    ti990_disk_geometry_t geometry[DS10_MAX_UNITS];
    bool              ready[DS10_MAX_UNITS];
    bool              read_only[DS10_MAX_UNITS];

    ds10_sector_read_fn  ext_read;
    ds10_sector_write_fn ext_write;
    void                *ext_ctx;

    uint16_t          regs[8];
    uint32_t          read_count;
    uint32_t          write_count;

    ds10_dirty_slot_t *cache;
    bool               cache_owned;
    uint8_t            cache_next;
} ti990_ds10_t;

void     ti990_ds10_init(ti990_ds10_t *ds, const uint8_t *flash_base, size_t image_size, ti990_mmu_t *mmu);
void     ti990_ds10_deinit(ti990_ds10_t *ds);
void     ti990_ds10_set_xip_cache(ti990_ds10_t *ds, ds10_dirty_slot_t *slots);
void     ti990_ds10_clear_cache(ti990_ds10_t *ds);
bool     ti990_ds10_configure(ti990_ds10_t *ds, uint16_t base, uint8_t irq, bool one_hot);
bool     ti990_ds10_set_unit(ti990_ds10_t *ds, uint8_t unit,
                            const ti990_disk_geometry_t *geometry, bool ready, bool read_only);
void     ti990_ds10_set_cpu(ti990_ds10_t *ds, tms99000_cpu_t *cpu);
void     ti990_ds10_set_backend(ti990_ds10_t *ds, ds10_sector_read_fn r, ds10_sector_write_fn w, void *ctx);
uint16_t ti990_ds10_io_read(void *ctx, uint16_t addr);
void     ti990_ds10_io_write(void *ctx, uint16_t addr, uint16_t val);
bool     ti990_ds10_read_sector(const ti990_ds10_t *ds, uint8_t unit, uint32_t lba, uint8_t out[DS10_SECTOR_SIZE]);
bool     ti990_ds10_write_sector(ti990_ds10_t *ds, uint8_t unit, uint32_t lba, const uint8_t in[DS10_SECTOR_SIZE]);

#endif /* TI990_DS10_H */
