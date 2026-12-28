#include "ti990_pager.h"
#include "ti990_rgb.h"
#include <string.h>
#ifdef PICO_ON_DEVICE
#include <stdio.h>
#endif

#ifdef TI990_PAGER_DEBUG_CRC
static uint32_t page_hash32(const uint8_t *buf) {
    uint32_t h = 2166136261u;
    for (uint32_t i = 0u; i < TI990_PAGER_PAGE_SIZE; i++) {
        h ^= buf[i];
        h *= 16777619u;
    }
    return h;
}
#endif

static bool bm_test(const uint32_t bm[32], uint16_t page) {
    return (bm[page >> 5] & (1u << (page & 31u))) != 0u;
}

static void bm_set(uint32_t bm[32], uint16_t page) {
    bm[page >> 5] |= (1u << (page & 31u));
}

void ti990_pager_init(ti990_pager_t *p, uint8_t *sram_buf, uint32_t total_size,
                      uint32_t base_lba512, ti990_pager_read512_fn rd,
                      ti990_pager_write512_fn wr, void *ctx) {
    memset(p, 0, sizeof(*p));
    p->pinned_64k  = sram_buf;
    p->cache_mem   = sram_buf + TI990_PAGER_PINNED_SIZE;
    p->total_size  = (total_size > TI990_PAGER_MAX_SIZE) ? TI990_PAGER_MAX_SIZE : total_size;
    p->base_lba512 = base_lba512;
    p->read512     = rd;
    p->write512    = wr;
    p->io_ctx      = ctx;
    p->last_page   = 0xFFFFu;
    ti990_pager_reset(p);
}

void ti990_pager_reset(ti990_pager_t *p) {
    if (!p || !p->pinned_64k) return;
    memset(p->pinned_64k, 0, TI990_PAGER_PINNED_SIZE);
    memset(p->slots, 0, sizeof(p->slots));
    memset(p->written_bm, 0, sizeof(p->written_bm));
#ifdef TI990_PAGER_DEBUG_CRC
    memset(p->page_crc, 0, sizeof(p->page_crc));
#endif
    p->tick           = 0u;
    p->last_page      = 0xFFFFu;
    p->last_ptr       = NULL;
    p->page_faults    = 0u;
    p->page_evictions = 0u;
}

static uint8_t *pager_fetch_page(ti990_pager_t *p, uint16_t page, bool is_write) {
    if (page == p->last_page && p->last_ptr) {
        if (is_write) {
            uint32_t idx = (uint32_t)(p->last_ptr - p->cache_mem) >> TI990_PAGER_PAGE_SHIFT;
            p->slots[idx].dirty = true;
        }
        return p->last_ptr;
    }

    uint32_t set_base = ((uint32_t)page & (TI990_PAGER_SETS - 1u)) * TI990_PAGER_WAYS;
    uint32_t victim   = set_base;
    uint32_t oldest   = 0xFFFFFFFFu;

    for (uint32_t w = 0u; w < TI990_PAGER_WAYS; w++) {
        uint32_t idx = set_base + w;
        if (p->slots[idx].valid && p->slots[idx].page_id == page) {
            p->slots[idx].lru_tick = ++p->tick;
            if (is_write) p->slots[idx].dirty = true;
            p->last_page = page;
            p->last_ptr  = p->cache_mem + (idx << TI990_PAGER_PAGE_SHIFT);
            return p->last_ptr;
        }
        if (!p->slots[idx].valid) {
            victim = idx;
            oldest = 0u;
        } else if (oldest != 0u && p->slots[idx].lru_tick < oldest) {
            oldest = p->slots[idx].lru_tick;
            victim = idx;
        }
    }

    /* Cache miss: evict victim if dirty */
    uint8_t *slot_mem = p->cache_mem + (victim << TI990_PAGER_PAGE_SHIFT);
    if (p->slots[victim].valid && p->slots[victim].dirty) {
        uint32_t ev_lba = p->base_lba512 + ((uint32_t)p->slots[victim].page_id << 2);
        if (p->write512) {
            ti990_rgb_set_green(true);
            for (uint32_t s = 0u; s < 4u; s++) {
                if (!p->write512(p->io_ctx, ev_lba + s, slot_mem + s * 512u) &&
                    !p->write512(p->io_ctx, ev_lba + s, slot_mem + s * 512u)) {
#ifdef PICO_ON_DEVICE
                    printf("\r\n[PAGER WR FAIL page=%u lba=%lu]\r\n",
                           (unsigned)p->slots[victim].page_id, (unsigned long)(ev_lba + s));
                    fflush(stdout);
#endif
                }
            }
            ti990_rgb_set_green(false);
        }
#ifdef TI990_PAGER_DEBUG_CRC
        if (p->slots[victim].page_id < 512u) {
            p->page_crc[p->slots[victim].page_id] = page_hash32(slot_mem);
        }
#endif
        bm_set(p->written_bm, p->slots[victim].page_id);
        p->page_evictions++;
    }

    /* Load requested page from SD if ever written, else zero-on-demand */
    if (bm_test(p->written_bm, page) && p->read512) {
        uint32_t rd_lba = p->base_lba512 + ((uint32_t)page << 2);
        ti990_rgb_set_green(true);
        for (int attempt = 0; attempt < 2; attempt++) {
            for (uint32_t s = 0u; s < 4u; s++) {
                if (!p->read512(p->io_ctx, rd_lba + s, slot_mem + s * 512u) &&
                    !p->read512(p->io_ctx, rd_lba + s, slot_mem + s * 512u)) {
#ifdef PICO_ON_DEVICE
                    printf("\r\n[PAGER RD FAIL page=%u lba=%lu]\r\n",
                           (unsigned)page, (unsigned long)(rd_lba + s));
                    fflush(stdout);
#endif
                }
            }
#ifdef TI990_PAGER_DEBUG_CRC
            if (page >= 512u) break;
            uint32_t got = page_hash32(slot_mem);
            if (got == p->page_crc[page]) break;
#ifdef PICO_ON_DEVICE
            printf("\r\n[PAGER CRC ERR page=%u try=%d got=%08lX exp=%08lX]\r\n",
                   (unsigned)page, attempt + 1, (unsigned long)got, (unsigned long)p->page_crc[page]);
            fflush(stdout);
#endif
#else
            (void)attempt;
            break;
#endif
        }
        ti990_rgb_set_green(false);
    } else {
        memset(slot_mem, 0, TI990_PAGER_PAGE_SIZE);
    }

    p->slots[victim].page_id  = page;
    p->slots[victim].valid    = true;
    p->slots[victim].dirty    = is_write;
    p->slots[victim].lru_tick = ++p->tick;
    p->last_page              = page;
    p->last_ptr               = slot_mem;
    p->page_faults++;
    return slot_mem;
}

uint8_t ti990_pager_read_byte(void *ctx, uint32_t phys_addr) {
    ti990_pager_t *p = (ti990_pager_t *)ctx;
    if (!p || phys_addr >= p->total_size) return 0x00u;
    if (phys_addr < TI990_PAGER_PINNED_SIZE) {
        return p->pinned_64k[phys_addr];
    }
    uint16_t page = (uint16_t)(phys_addr >> TI990_PAGER_PAGE_SHIFT);
    uint8_t *mem  = pager_fetch_page(p, page, false);
    return mem[phys_addr & (TI990_PAGER_PAGE_SIZE - 1u)];
}

void ti990_pager_write_byte(void *ctx, uint32_t phys_addr, uint8_t val) {
    ti990_pager_t *p = (ti990_pager_t *)ctx;
    if (!p || phys_addr >= p->total_size) return;
    if (phys_addr < TI990_PAGER_PINNED_SIZE) {
        p->pinned_64k[phys_addr] = val;
        return;
    }
    uint16_t page = (uint16_t)(phys_addr >> TI990_PAGER_PAGE_SHIFT);
    uint8_t *mem  = pager_fetch_page(p, page, true);
    mem[phys_addr & (TI990_PAGER_PAGE_SIZE - 1u)] = val;
}
