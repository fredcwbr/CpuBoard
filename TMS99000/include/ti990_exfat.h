#ifndef TI990_EXFAT_H
#define TI990_EXFAT_H

#include <stdint.h>
#include <stdbool.h>
#include <stddef.h>
#include "ti990_ds10.h"

/*
 * Zero-Allocation exFAT Multi-Disk Abstraction for TI-990 TILINE DS10 / WD800
 *
 * Maps eight files DS10_0.DSK .. DS10_7.DSK to two four-unit banks.
 * W6 high-byte unit selects are controller-local, not global file indices.
 * Supports both MBR-partitioned and superfloppy exFAT volumes, and both
 * contiguous (NoFatChain) and FAT-chained files.
 */

#define TI990_EXFAT_MAX_UNITS  8u

typedef bool (*exfat_blk_read_fn)(void *ctx, uint32_t lba512, uint8_t buf[512]);
typedef bool (*exfat_blk_write_fn)(void *ctx, uint32_t lba512, const uint8_t buf[512]);

typedef struct ti990_exfat_file {
    bool     mounted;
    uint32_t first_cluster;
    uint64_t data_length;
    bool     no_fat_chain;
    uint16_t header_skip;
    ti990_disk_geometry_t geometry;
} ti990_exfat_file_t;

typedef struct ti990_exfat {
    bool               mounted;
    exfat_blk_read_fn  blk_read;
    exfat_blk_write_fn blk_write;
    void              *blk_ctx;

    uint32_t           part_lba;
    uint32_t           fat_lba;
    uint32_t           heap_lba;
    uint32_t           cluster_count;
    uint32_t           root_cluster;
    uint32_t           sectors_per_cluster; /* in 512-byte sectors */

    uint8_t           *io_buf;              /* Heap-allocated 512-byte sector I/O buffer */
    uint8_t           *fat_buf;             /* Heap-allocated 512-byte FAT traversal buffer */

    ti990_exfat_file_t units[TI990_EXFAT_MAX_UNITS];
} ti990_exfat_t;

typedef struct ti990_exfat_bank {
    ti990_exfat_t *fs;
    uint8_t first_unit;
} ti990_exfat_bank_t;

bool ti990_exfat_bind_bank(ti990_exfat_bank_t *bank, ti990_exfat_t *fs,
                           uint8_t first_unit, ti990_ds10_t *controller);
bool ti990_exfat_mount(ti990_exfat_t *fs, exfat_blk_read_fn r, exfat_blk_write_fn w, void *ctx);
void ti990_exfat_unmount(ti990_exfat_t *fs);
bool ti990_exfat_attach_unit(ti990_exfat_t *fs, uint8_t unit, const char *filename);
bool ti990_exfat_find_contiguous(const ti990_exfat_t *fs, const char *filename,
                                 uint32_t *out_start_lba512, uint64_t *out_size);
uint8_t ti990_exfat_auto_attach(ti990_exfat_t *fs);
void ti990_exfat_list_root(const ti990_exfat_t *fs);

/* DS10 multi-unit 256-byte sector callbacks */
bool ti990_exfat_ds10_read(void *ctx, uint8_t unit, uint32_t lba256, uint8_t out[DS10_SECTOR_SIZE]);
bool ti990_exfat_ds10_write(void *ctx, uint8_t unit, uint32_t lba256, const uint8_t in[DS10_SECTOR_SIZE]);

#endif /* TI990_EXFAT_H */
