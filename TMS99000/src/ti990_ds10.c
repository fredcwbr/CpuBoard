#include "ti990_ds10.h"
#include <string.h>
#ifdef PICO_ON_DEVICE
#include <stdio.h>
#endif

void ti990_ds10_init(ti990_ds10_t *ds, const uint8_t *flash_base, size_t image_size, ti990_mmu_t *mmu) {
    memset(ds, 0, sizeof(*ds));
    ds->flash_base = flash_base;
    ds->image_size = image_size;
    ds->mmu = mmu;
    ds->regs[0] = 0x0000u;                    /* W0: Drive Status = Online & Ready */
    ds->regs[7] = DS10_STAT_IDLE | DS10_STAT_COMPLETE; /* W7: Controller IDLE | COMP */
}

void ti990_ds10_set_cpu(ti990_ds10_t *ds, tms99000_cpu_t *cpu) {
    ds->cpu = cpu;
}

void ti990_ds10_set_backend(ti990_ds10_t *ds, ds10_sector_read_fn r, ds10_sector_write_fn w, void *ctx) {
    ds->ext_read = r;
    ds->ext_write = w;
    ds->ext_ctx = ctx;
}

bool ti990_ds10_read_sector(const ti990_ds10_t *ds, uint8_t unit, uint32_t lba, uint8_t out[DS10_SECTOR_SIZE]) {
    if (ds->ext_read) {
        return ds->ext_read(ds->ext_ctx, unit, lba, out);
    }
    (void)unit;
    for (uint8_t i = 0; i < DS10_DIRTY_CACHE_SLOTS; i++) {
        if (ds->cache[i].valid && ds->cache[i].lba == lba) {
            memcpy(out, ds->cache[i].data, DS10_SECTOR_SIZE);
            return true;
        }
    }
    size_t offset = (size_t)lba * DS10_SECTOR_SIZE;
    if (!ds->flash_base || offset + DS10_SECTOR_SIZE > ds->image_size) {
        memset(out, 0, DS10_SECTOR_SIZE);
        return false;
    }
    memcpy(out, ds->flash_base + offset, DS10_SECTOR_SIZE);
    return true;
}

bool ti990_ds10_write_sector(ti990_ds10_t *ds, uint8_t unit, uint32_t lba, const uint8_t in[DS10_SECTOR_SIZE]) {
    if (ds->ext_write) {
        return ds->ext_write(ds->ext_ctx, unit, lba, in);
    }
    (void)unit;
    size_t offset = (size_t)lba * DS10_SECTOR_SIZE;
    if (offset + DS10_SECTOR_SIZE > ds->image_size) {
        return false;
    }
    for (uint8_t i = 0; i < DS10_DIRTY_CACHE_SLOTS; i++) {
        if (ds->cache[i].valid && ds->cache[i].lba == lba) {
            memcpy(ds->cache[i].data, in, DS10_SECTOR_SIZE);
            return true;
        }
    }
    ds10_dirty_slot_t *slot = &ds->cache[ds->cache_next];
    ds->cache_next = (uint8_t)((ds->cache_next + 1u) % DS10_DIRTY_CACHE_SLOTS);
    slot->valid = true;
    slot->lba = lba;
    memcpy(slot->data, in, DS10_SECTOR_SIZE);
    return true;
}

static void execute_tpcs_command(ti990_ds10_t *ds) {
    uint8_t  cmd      = (uint8_t)((ds->regs[1] >> 8) & 0x07u);
    uint32_t head     = (uint32_t)(ds->regs[1] & 0x3Fu);
    uint32_t sector   = (uint32_t)(ds->regs[2] & 0xFFu);
    uint32_t cyl      = (uint32_t)(ds->regs[3] & 0x03FFu);
    if (cyl >= DS10_CYLINDERS) cyl = 0u;
    uint32_t byte_len = (uint32_t)ds->regs[4];
    uint32_t dma_addr = (((uint32_t)(ds->regs[6] & 0x00FFu)) << 16) | (uint32_t)ds->regs[5];
    uint8_t  unit     = (uint8_t)((ds->regs[6] >> 8) & 0x03u);
    uint32_t lba      = (cyl * DS10_HEADS + head) * DS10_SECTORS_PER_TRACK + sector;
    uint8_t  sec_buf[DS10_SECTOR_SIZE];

    ds->regs[0] = 0x0000u; /* W0: Drive Status = Online & Ready */

    switch (cmd) {
    case DS10_CMD_STORE_REGS: {
        /* Write 3 DS10 geometry words to DMA addr (matching sim990/simdsk.c) */
        uint16_t geom[3] = {
            (uint16_t)((DS10_SECTORS_PER_TRACK * DS10_SECTOR_SIZE) >> 1),
            (uint16_t)((DS10_SECTORS_PER_TRACK << 8) | 0x08u),
            (uint16_t)((DS10_HEADS << 11) | DS10_CYLINDERS)
        };
        uint32_t slen = (byte_len == 0u) ? 6u : byte_len;
        for (uint32_t i = 0; i < 3u && (i * 2u) < slen; i++) {
            ti990_mmu_dma_write_byte(ds->mmu, dma_addr + i * 2u, (uint8_t)(geom[i] >> 8));
            ti990_mmu_dma_write_byte(ds->mmu, dma_addr + i * 2u + 1u, (uint8_t)(geom[i] & 0xFFu));
        }
        ds->regs[7] |= DS10_STAT_IDLE | DS10_STAT_COMPLETE;
        break;
    }
    case DS10_CMD_RESTORE:
    case DS10_CMD_SEEK:
    case DS10_CMD_FORMAT:
        ds->regs[7] |= DS10_STAT_IDLE | DS10_STAT_COMPLETE;
        break;
    case DS10_CMD_READ:
    case DS10_CMD_READ_UNFMT: {
        uint32_t remaining = byte_len;
        uint32_t cur_lba = lba;
        uint32_t cur_dma = dma_addr;
        while (remaining > 0u) {
            if (!ti990_ds10_read_sector(ds, unit, cur_lba, sec_buf)) {
#ifdef PICO_ON_DEVICE
                printf("\r\n[DS10 RD FAIL unit=%u lba=%lu dma=%06lX]\r\n",
                       (unsigned)unit, (unsigned long)cur_lba, (unsigned long)cur_dma);
                fflush(stdout);
#endif
                ds->regs[7] |= DS10_STAT_IDLE | DS10_STAT_COMPLETE | DS10_STAT_ERROR;
                return;
            }
            uint32_t chunk = (remaining < DS10_SECTOR_SIZE) ? remaining : DS10_SECTOR_SIZE;
            for (uint32_t i = 0; i < chunk; i++) {
                ti990_mmu_dma_write_byte(ds->mmu, cur_dma + i, sec_buf[i]);
            }
            cur_lba++;
            cur_dma += chunk;
            remaining -= chunk;
            ds->read_count++;
        }
        ds->regs[7] |= DS10_STAT_IDLE | DS10_STAT_COMPLETE;
        break;
    }
    case DS10_CMD_WRITE: {
        uint32_t remaining = byte_len;
        uint32_t cur_lba = lba;
        uint32_t cur_dma = dma_addr;
        while (remaining > 0u) {
            memset(sec_buf, 0, sizeof(sec_buf));
            uint32_t chunk = (remaining < DS10_SECTOR_SIZE) ? remaining : DS10_SECTOR_SIZE;
            for (uint32_t i = 0; i < chunk; i++) {
                sec_buf[i] = ti990_mmu_dma_read_byte(ds->mmu, cur_dma + i);
            }
            if (!ti990_ds10_write_sector(ds, unit, cur_lba, sec_buf)) {
#ifdef PICO_ON_DEVICE
                printf("\r\n[DS10 WR FAIL unit=%u lba=%lu dma=%06lX]\r\n",
                       (unsigned)unit, (unsigned long)cur_lba, (unsigned long)cur_dma);
                fflush(stdout);
#endif
                ds->regs[7] |= DS10_STAT_IDLE | DS10_STAT_COMPLETE | DS10_STAT_ERROR;
                return;
            }
            cur_lba++;
            cur_dma += chunk;
            remaining -= chunk;
            ds->write_count++;
        }
        ds->regs[7] |= DS10_STAT_IDLE | DS10_STAT_COMPLETE;
        break;
    }
    default:
        ds->regs[7] |= DS10_STAT_IDLE | DS10_STAT_COMPLETE;
        break;
    }
}

static uint16_t ds10_reg_idx(uint16_t addr) {
    if (addr >= TI990_TPCS_IO_BASE && addr <= TI990_TPCS_IO_END) {
        return (uint16_t)((addr - TI990_TPCS_IO_BASE) >> 1);
    }
    return (uint16_t)((addr - TI990_TILINE_IO_BASE) >> 1);
}

uint16_t ti990_ds10_io_read(void *ctx, uint16_t addr) {
    const ti990_ds10_t *ds = (const ti990_ds10_t *)ctx;
    uint16_t idx = ds10_reg_idx(addr);
    if (idx < 8u) return ds->regs[idx];
    return 0u;
}

void ti990_ds10_io_write(void *ctx, uint16_t addr, uint16_t val) {
    ti990_ds10_t *ds = (ti990_ds10_t *)ctx;
    uint16_t idx = ds10_reg_idx(addr);
    if (idx < 8u) {
        ds->regs[idx] = val;
        /* TI-990 TPCS triggers command when W7 (0xF80E) is written with IDLE (0x8000) == 0 */
        if (idx == 7u && (val & DS10_STAT_IDLE) == 0u) {
            bool int_en = (val & DS10_STAT_INT_EN) != 0u;
            execute_tpcs_command(ds);
            ds->regs[7] &= (uint16_t)~DS10_STAT_INT_EN;
            if (int_en && ds->cpu) {
                tms99000_set_irq(ds->cpu, 13u, true); /* TI-990/10 DS10 IRQ Level 13 */
            }
        } else if (idx == 0u && (val & 0x000Fu) != 0u) {
            /* W0 low nibble (0x0008..0x0001) enables Seek-Complete Attention (W0 bits 7..4: 0x0080..0x0010) */
            ds->regs[0] |= (uint16_t)((val & 0x000Fu) << 4);
            if (ds->cpu) {
                tms99000_set_irq(ds->cpu, 13u, true);
            }
        }
    }
}
