#include "ti990_ds10.h"
#include <stdlib.h>
#include <string.h>

/* Academia Co-scientist: dual-controller candidate; see DUAL-TILINE.md.
 * CPU IRQ delivery remains the core's pending-event model, not timed hardware.
 */
const ti990_disk_geometry_t ti990_geometry_wd500 = {150u, 4u, 32u, 256u, 0u};
const ti990_disk_geometry_t ti990_geometry_ds300 = {803u, 19u, 61u, 256u, 0u};

static bool valid_geometry(const ti990_disk_geometry_t *g) {
    return g && g->cylinders && g->cylinders <= 2047u && g->heads &&
           g->heads <= 31u && g->sectors && g->sectors <= 255u &&
           g->sector_bytes == DS10_SECTOR_SIZE && g->overhead == 0u;
}

void ti990_ds10_init(ti990_ds10_t *ds, const uint8_t *flash_base, size_t image_size, ti990_mmu_t *mmu) {
    memset(ds, 0, sizeof(*ds));
    ds->flash_base = flash_base;
    ds->image_size = image_size;
    ds->mmu = mmu;
    ds->io_base = TI990_TPCS_IO_BASE;
    ds->irq_level = 13u;
    for (unsigned u = 0; u < DS10_MAX_UNITS; u++) {
        ds->geometry[u] = ti990_geometry_wd500;
        ds->ready[u] = true; /* compatibility for existing external backends */
    }
    ds->regs[7] = DS10_STAT_IDLE | DS10_STAT_COMPLETE;
}

bool ti990_ds10_configure(ti990_ds10_t *ds, uint16_t base, uint8_t irq, bool one_hot) {
    if (!ds || base < TI990_TPCS_IO_BASE || base > 0xFBF0u ||
        (base & 15u) || irq < 2u || irq > 15u) return false;
    ds->io_base = base;
    ds->irq_level = irq;
    ds->one_hot_units = one_hot;
    return true;
}

void ti990_ds10_clear_cache(ti990_ds10_t *ds) {
    if (!ds || !ds->cache) return;
    memset(ds->cache, 0, DS10_DIRTY_CACHE_SLOTS * sizeof(ds10_dirty_slot_t));
    ds->cache_next = 0u;
}

void ti990_ds10_deinit(ti990_ds10_t *ds) {
    if (!ds) return;
    if (ds->cache && ds->cache_owned) {
        free(ds->cache);
    }
    ds->cache = NULL;
    ds->cache_owned = false;
    ds->cache_next = 0u;
}

void ti990_ds10_set_xip_cache(ti990_ds10_t *ds, ds10_dirty_slot_t *slots) {
    if (!ds) return;
    if (ds->cache && ds->cache_owned) {
        free(ds->cache);
    }
    ds->cache = slots;
    ds->cache_owned = false;
    ds->cache_next = 0u;
    if (ds->cache) {
        memset(ds->cache, 0, DS10_DIRTY_CACHE_SLOTS * sizeof(ds10_dirty_slot_t));
    }
}

bool ti990_ds10_set_unit(ti990_ds10_t *ds, uint8_t unit,
                        const ti990_disk_geometry_t *geometry, bool ready, bool read_only) {
    if (!ds || unit >= DS10_MAX_UNITS || !valid_geometry(geometry)) return false;
    ds->geometry[unit] = *geometry;
    ds->ready[unit] = ready;
    ds->read_only[unit] = read_only;
    /* A changed medium must never inherit an old cached sector. */
    ti990_ds10_clear_cache(ds);
    return true;
}

void ti990_ds10_set_cpu(ti990_ds10_t *ds, tms99000_cpu_t *cpu) { ds->cpu = cpu; }

void ti990_ds10_set_backend(ti990_ds10_t *ds, ds10_sector_read_fn r, ds10_sector_write_fn w, void *ctx) {
    ds->ext_read = r;
    ds->ext_write = w;
    ds->ext_ctx = ctx;
    if (r && ds->cache && ds->cache_owned) {
        free(ds->cache);
        ds->cache = NULL;
        ds->cache_owned = false;
        ds->cache_next = 0u;
    }
}

static uint32_t sector_count(const ti990_disk_geometry_t *g) {
    return (uint32_t)g->cylinders * g->heads * g->sectors;
}

bool ti990_ds10_read_sector(const ti990_ds10_t *ds, uint8_t unit, uint32_t lba, uint8_t out[DS10_SECTOR_SIZE]) {
    if (!ds || unit >= DS10_MAX_UNITS || !ds->ready[unit] ||
        lba >= sector_count(&ds->geometry[unit])) return false;
    if (ds->ext_read) return ds->ext_read(ds->ext_ctx, unit, lba, out);
    /* The XIP fallback is ONE medium; never alias units 1..3 onto it. */
    if (unit != 0u) return false;
    if (ds->cache) {
        for (uint8_t i = 0; i < DS10_DIRTY_CACHE_SLOTS; i++) {
            if (ds->cache[i].valid && ds->cache[i].lba == lba) {
                memcpy(out, ds->cache[i].data, DS10_SECTOR_SIZE);
                return true;
            }
        }
    }
    size_t offset = (size_t)lba * DS10_SECTOR_SIZE;
    if (!ds->flash_base || offset + DS10_SECTOR_SIZE > ds->image_size) return false;
    memcpy(out, ds->flash_base + offset, DS10_SECTOR_SIZE);
    return true;
}

bool ti990_ds10_write_sector(ti990_ds10_t *ds, uint8_t unit, uint32_t lba, const uint8_t in[DS10_SECTOR_SIZE]) {
    if (!ds || unit >= DS10_MAX_UNITS || !ds->ready[unit] || ds->read_only[unit] ||
        lba >= sector_count(&ds->geometry[unit])) return false;
    if (ds->ext_write) return ds->ext_write(ds->ext_ctx, unit, lba, in);
    if (ds->ext_read || unit != 0u || !ds->flash_base ||
        (size_t)lba * DS10_SECTOR_SIZE + DS10_SECTOR_SIZE > ds->image_size) return false;
    if (!ds->cache) {
        ds->cache = (ds10_dirty_slot_t *)calloc(DS10_DIRTY_CACHE_SLOTS, sizeof(ds10_dirty_slot_t));
        if (!ds->cache) return false;
        ds->cache_owned = true;
        ds->cache_next = 0u;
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

static void fail_command(ti990_ds10_t *ds, uint16_t drive_status, uint16_t error) {
    ds->regs[0] |= drive_status;
    ds->regs[7] |= DS10_STAT_IDLE | DS10_STAT_COMPLETE | DS10_STAT_ERROR | error;
}

static bool selected_unit(const ti990_ds10_t *ds, uint8_t *unit) {
    unsigned select = (ds->regs[6] >> 8) & 15u;
    if (!ds->one_hot_units) {
        if (select >= DS10_MAX_UNITS) return false;
        *unit = (uint8_t)select;
        return true;
    }
    for (unsigned u = 0; u < DS10_MAX_UNITS; u++) {
        if (select == (8u >> u)) { *unit = (uint8_t)u; return true; }
    }
    return false; /* zero select or multiple select is not a unit */
}

static void execute_tpcs_command(ti990_ds10_t *ds) {
    unsigned cmd = (ds->regs[1] >> 8) & 7u;
    uint32_t head = ds->regs[1] & 63u;
    uint32_t sector = ds->regs[2] & 255u;
    uint32_t cyl = ds->regs[3];
    uint32_t length = ds->regs[4];
    uint32_t dma = ((uint32_t)(ds->regs[6] & 31u) << 16) | ds->regs[5];
    uint8_t unit = 0;
    ds->regs[0] = 0u;
    if (!selected_unit(ds, &unit) || !ds->ready[unit]) {
        fail_command(ds, 0x8001u, 1u); return;
    }
    const ti990_disk_geometry_t *g = &ds->geometry[unit];
    if (ds->read_only[unit]) ds->regs[0] |= 0x2000u;
    if (cmd != DS10_CMD_STORE_REGS && cmd != DS10_CMD_RESTORE) {
        if (cyl >= g->cylinders || (cmd != DS10_CMD_SEEK &&
            (head >= g->heads || sector >= g->sectors))) {
            fail_command(ds, 0x0400u, 1u); return;
        }
    }
    /* Only implemented operations may succeed; no fake formatting/ECC. */
    if (cmd == DS10_CMD_FORMAT || cmd == DS10_CMD_WRITE_UNFMT || cmd == DS10_CMD_READ_UNFMT) {
        fail_command(ds, 0u, 0x0100u); return;
    }
    if (cmd == DS10_CMD_SEEK || cmd == DS10_CMD_RESTORE) {
        ds->regs[7] |= DS10_STAT_IDLE | DS10_STAT_COMPLETE; return;
    }
    /* Legacy init retains its historical STORE_REGS length-zero convenience.
     * Configured hardware mode instead honors the explicit count. */
    if (cmd == DS10_CMD_STORE_REGS && !length && !ds->one_hot_units) length = 6u;
    uint32_t actual = cmd == DS10_CMD_STORE_REGS && length > 6u ? 6u : length;
    if ((dma & 1u) || (length & 1u) || !ds->mmu ||
        dma > ds->mmu->phys_ram_size || actual > ds->mmu->phys_ram_size - dma) {
        fail_command(ds, 0u, 0x0080u); return;
    }
    if (cmd == DS10_CMD_STORE_REGS) {
        uint16_t words[3] = {
            (uint16_t)((g->sectors * (g->sector_bytes + g->overhead)) >> 1),
            (uint16_t)((g->sectors << 8) | (g->overhead >> 1)),
            (uint16_t)((g->heads << 11) | g->cylinders)
        };
        for (uint32_t i = 0; i < actual; i++)
            ti990_mmu_dma_write_byte(ds->mmu, dma + i,
                (uint8_t)(words[i / 2] >> ((i & 1u) ? 0u : 8u)));
    } else {
        uint32_t lba = (cyl * g->heads + head) * g->sectors + sector;
        uint32_t count = (length + DS10_SECTOR_SIZE - 1u) / DS10_SECTOR_SIZE;
        if (count > sector_count(g) - lba) { fail_command(ds, 0x0400u, 1u); return; }
        if (cmd == DS10_CMD_WRITE && ds->read_only[unit]) { fail_command(ds, 0x2000u, 1u); return; }
        uint8_t buffer[DS10_SECTOR_SIZE];
        while (length) {
            uint32_t chunk = length < DS10_SECTOR_SIZE ? length : DS10_SECTOR_SIZE;
            if (cmd == DS10_CMD_READ) {
                if (!ti990_ds10_read_sector(ds, unit, lba, buffer)) { fail_command(ds, 0u, 0x0040u); return; }
                if (!(ds->regs[1] & 0x0800u)) {
                    for (uint32_t i = 0; i < chunk; i++) ti990_mmu_dma_write_byte(ds->mmu, dma + i, buffer[i]);
                    dma += chunk;
                }
                ds->read_count++;
            } else {
                memset(buffer, 0, sizeof(buffer)); /* reference short-write zero fill */
                for (uint32_t i = 0; i < chunk; i++) buffer[i] = ti990_mmu_dma_read_byte(ds->mmu, dma + i);
                if (!ti990_ds10_write_sector(ds, unit, lba, buffer)) { fail_command(ds, 0u, 0x0040u); return; }
                dma += chunk;
                ds->write_count++;
            }
            length -= chunk;
            lba++;
        }
    }
    ds->regs[7] |= DS10_STAT_IDLE | DS10_STAT_COMPLETE;
}

static unsigned register_index(const ti990_ds10_t *ds, uint16_t addr) {
    if ((addr & 1u) || addr < ds->io_base || addr > ds->io_base + 14u) return 8u;
    return (addr - ds->io_base) / 2u;
}

uint16_t ti990_ds10_io_read(void *ctx, uint16_t addr) {
    const ti990_ds10_t *ds = ctx;
    unsigned index = register_index(ds, addr);
    return index < 8u ? ds->regs[index] : 0u;
}

void ti990_ds10_io_write(void *ctx, uint16_t addr, uint16_t val) {
    ti990_ds10_t *ds = ctx;
    unsigned index = register_index(ds, addr);
    if (index >= 8u) return;
    ds->regs[index] = val;
    if (index == 7u && !(val & DS10_STAT_IDLE)) {
        bool interrupt = (val & DS10_STAT_INT_EN) != 0;
        execute_tpcs_command(ds);
        ds->regs[7] &= (uint16_t)~DS10_STAT_INT_EN;
        if (interrupt && ds->cpu) tms99000_set_irq(ds->cpu, ds->irq_level, true);
    } else if (index == 0u && (val & 15u)) {
        ds->regs[0] |= (uint16_t)((val & 15u) << 4);
        if (ds->cpu) tms99000_set_irq(ds->cpu, ds->irq_level, true);
    }
}
