#ifndef TI990_PAGER_H
#define TI990_PAGER_H

#include <stdint.h>
#include <stddef.h>
#include <stdbool.h>

/*
 * TI-990/10A Virtual Physical RAM Pager for RP2040
 *
 * Uses the 160 KB internal SRAM buffer:
 *   - 0x00000..0x0FFFF ( 64 KB): Permanently pinned Bank 0 (kernel, vectors, workspaces)
 *   - 0x10000..top     ( 96 KB): 48 x 2 KB (16 sets x 3 ways) LRU cache
 *                                backed by a contiguous RAM*.BIN on MicroSD.
 *
 * Zero-on-demand bitmap avoids SD reads for never-written pages during DX10 IPL RAM sizing.
 */

#define TI990_PAGER_TOTAL_SIZE   (1024u * 1024u)       /* Default 1 MB */
#define TI990_PAGER_MAX_SIZE     (2048u * 1024u)       /* Max 2 MB (1024 x 2 KB pages) */
#define TI990_PAGER_PINNED_SIZE  (64u * 1024u)
#define TI990_PAGER_PAGE_SIZE    2048u
#define TI990_PAGER_PAGE_SHIFT   11u
#define TI990_PAGER_SETS         16u
#define TI990_PAGER_WAYS         3u
#define TI990_PAGER_SLOTS        (TI990_PAGER_SETS * TI990_PAGER_WAYS) /* 48 slots = 96 KB */
#define TI990_PAGER_CACHE_SIZE   (TI990_PAGER_SLOTS * TI990_PAGER_PAGE_SIZE)

typedef bool (*ti990_pager_read512_fn)(void *ctx, uint32_t lba512, uint8_t *buf512);
typedef bool (*ti990_pager_write512_fn)(void *ctx, uint32_t lba512, const uint8_t *buf512);

typedef struct ti990_pager_slot {
    uint16_t page_id;   /* Physical page index (32..1023) */
    bool     valid;
    bool     dirty;
    uint32_t lru_tick;
} ti990_pager_slot_t;

typedef struct ti990_pager {
    uint8_t                 *pinned_64k;       /* First 64 KB of 160 KB SRAM */
    uint8_t                 *cache_mem;        /* Remaining 96 KB (48 x 2 KB) */
    uint32_t                 total_size;       /* Active paged RAM size (512 KB / 1 MB / 2 MB) */
    ti990_pager_slot_t       slots[TI990_PAGER_SLOTS];
    uint32_t                 written_bm[32];   /* 1024-bit bitmap: page ever written to SD */
#ifdef TI990_PAGER_DEBUG_CRC
    uint32_t                 page_crc[512];    /* Optional diagnostic FNV-1a hash per 2KB page */
#endif
    uint32_t                 tick;
    uint16_t                 last_page;
    uint8_t                 *last_ptr;
    uint32_t                 base_lba512;      /* Starting 512B LBA of RAM*.BIN */
    ti990_pager_read512_fn   read512;
    ti990_pager_write512_fn  write512;
    void                    *io_ctx;
    uint32_t                 page_faults;
    uint32_t                 page_evictions;
} ti990_pager_t;

void    ti990_pager_init(ti990_pager_t *p, uint8_t *sram_buf, uint32_t total_size,
                         uint32_t base_lba512, ti990_pager_read512_fn rd,
                         ti990_pager_write512_fn wr, void *ctx);
void    ti990_pager_reset(ti990_pager_t *p);
uint8_t ti990_pager_read_byte(void *ctx, uint32_t phys_addr);
void    ti990_pager_write_byte(void *ctx, uint32_t phys_addr, uint8_t val);

#endif /* TI990_PAGER_H */
