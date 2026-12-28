#include "ti990_mmu.h"
#include <string.h>

void ti990_mmu_init(ti990_mmu_t *mmu, uint8_t *phys_ram, size_t phys_ram_size) {
    memset(mmu, 0, sizeof(*mmu));
    mmu->phys_ram = phys_ram;
    mmu->phys_ram_size = phys_ram_size;

    /* Default identity mapping for all 3 map files (TI-990 limit is ~limit: 0x0000 -> ~0 = 0xFFFF) */
    for (int m = 0; m < 3; m++) {
        mmu->maps[m].limit[0] = 0x0000u;
        mmu->maps[m].bias[0]  = 0x00000u;
        mmu->maps[m].limit[1] = 0x0000u;
        mmu->maps[m].bias[1]  = 0x00000u;
        mmu->maps[m].limit[2] = 0x0000u;
        mmu->maps[m].bias[2]  = 0x00000u;
    }
}

void ti990_mmu_attach(tms99000_cpu_t *cpu, ti990_mmu_t *mmu) {
    mmu->cpu = cpu;
    cpu->mem_read = ti990_mmu_read_byte;
    cpu->mem_write = ti990_mmu_write_byte;
    cpu->lmf_cb = ti990_mmu_lmf;
    cpu->ld_map_cb = ti990_mmu_set_override;
    cpu->mem_ctx = mmu;
}

void ti990_mmu_set_boot_rom(ti990_mmu_t *mmu, const uint8_t *rom, bool enable) {
    mmu->boot_rom = rom;
    mmu->boot_rom_enabled = enable && (rom != NULL);
}

void ti990_mmu_set_io(ti990_mmu_t *mmu, ti990_io_read_fn r, ti990_io_write_fn w, void *ctx) {
    mmu->io_read = r;
    mmu->io_write = w;
    mmu->io_ctx = ctx;
    memset(mmu->io_slots, 0, sizeof(mmu->io_slots));
    if (r || w) (void)ti990_mmu_add_io(mmu, TI990_TPCS_IO_BASE, 16u, r, w, ctx);
}

bool ti990_mmu_add_io(ti990_mmu_t *mmu, uint16_t base, uint16_t length,
                      ti990_io_read_fn r, ti990_io_write_fn w, void *ctx) {
    uint32_t end = (uint32_t)base + length;
    if (!mmu || (!r && !w) || (w && !r) || !length || (base & 1u) || (length & 1u) ||
        base < TI990_TPCS_IO_BASE || end > TI990_BOOT_ROM_BASE) return false;
    unsigned free_slot = TI990_IO_SLOTS;
    for (unsigned i = 0; i < TI990_IO_SLOTS; i++) {
        ti990_io_slot_t *slot = &mmu->io_slots[i];
        if (!slot->read && !slot->write) { if (free_slot == TI990_IO_SLOTS) free_slot = i; }
        else if (base <= slot->end && end > slot->base) return false;
    }
    if (free_slot == TI990_IO_SLOTS) return false;
    ti990_io_slot_t *slot = &mmu->io_slots[free_slot];
    slot->base = base; slot->end = (uint16_t)(end - 1u);
    slot->read = r; slot->write = w; slot->ctx = ctx;
    return true;
}

void ti990_mmu_set_phys_bus(ti990_mmu_t *mmu, ti990_phys_read_fn r, ti990_phys_write_fn w,
                            void *ctx, size_t total_size) {
    mmu->phys_read     = r;
    mmu->phys_write    = w;
    mmu->phys_ctx      = ctx;
    mmu->phys_ram_size = total_size;
}

uint32_t ti990_mmu_translate(const ti990_mmu_t *mmu, uint16_t logical_addr) {
    if (!mmu->map_enabled) {
        return (uint32_t)logical_addr;
    }
    uint8_t mf = mmu->override_active ? 2u
               : (mmu->cpu ? ((mmu->cpu->st & 0x0080u) ? 1u : 0u)
                           : ((mmu->active_map < 3u) ? mmu->active_map : 0u));
    const ti990_map_file_t *map = &mmu->maps[mf];

    for (int seg = 0; seg < 3; seg++) {
        /* TI-990/10 limit is one's-complemented (~limit & 0xFFE0) */
        if ((logical_addr & 0xFFE0u) <= ((uint16_t)(~map->limit[seg]) & 0xFFE0u)) {
            return (map->bias[seg] + (uint32_t)logical_addr) & 0x1FFFFFu;
        }
    }
    return (uint32_t)logical_addr;
}

static const ti990_io_slot_t *find_io(const ti990_mmu_t *mmu, uint16_t addr) {
    for (unsigned i = 0; i < TI990_IO_SLOTS; i++) {
        const ti990_io_slot_t *slot = &mmu->io_slots[i];
        if ((slot->read || slot->write) && addr >= slot->base && addr <= slot->end) return slot;
    }
    return NULL;
}

uint8_t ti990_mmu_read_byte(void *ctx, uint16_t addr) {
    ti990_mmu_t *mmu = (ti990_mmu_t *)ctx;
    uint32_t phys = ti990_mmu_translate(mmu, addr);
    bool is_io_space = (!mmu->map_enabled || !mmu->cpu || (mmu->cpu->st & 0x0080u) == 0u);

    /* Registered TILINE banks; user map addresses remain ordinary RAM. */
    const ti990_io_slot_t *slot = is_io_space ? find_io(mmu, addr) : NULL;
    if (slot && slot->read) {
        mmu->tiline_timeout = false;
        uint16_t w = slot->read(slot->ctx, (uint16_t)(addr & 0xFFFEu));
        return (addr & 1u) ? (uint8_t)(w & 0xFFu) : (uint8_t)(w >> 8);
    }

    /* Unpopulated TILINE slots assert timeout. */
    if (is_io_space && addr >= TI990_TPCS_IO_BASE && addr < TI990_BOOT_ROM_BASE) {
        mmu->tiline_timeout = true;
        return 0x00u;
    }

    /* Boot ROM overlay at 0xFC00..0xFFFF */
    if (is_io_space && mmu->boot_rom_enabled && mmu->boot_rom && addr >= TI990_BOOT_ROM_BASE) {
        return mmu->boot_rom[addr - TI990_BOOT_ROM_BASE];
    }

    if (mmu->phys_read) {
        return (phys < mmu->phys_ram_size) ? mmu->phys_read(mmu->phys_ctx, phys) : 0x00u;
    }
    if (mmu->phys_ram && phys < mmu->phys_ram_size) {
        return mmu->phys_ram[phys];
    }
    return 0x00u;
}

void ti990_mmu_write_byte(void *ctx, uint16_t addr, uint8_t val) {
    ti990_mmu_t *mmu = (ti990_mmu_t *)ctx;
    uint32_t phys = ti990_mmu_translate(mmu, addr);
    bool is_io_space = (!mmu->map_enabled || !mmu->cpu || (mmu->cpu->st & 0x0080u) == 0u);

    const ti990_io_slot_t *slot = is_io_space ? find_io(mmu, addr) : NULL;
    if (slot && slot->write) {
        uint16_t a = (uint16_t)(addr & 0xFFFEu);
        uint16_t cur = slot->read(slot->ctx, a);
        uint16_t nw = (addr & 1u)
            ? (uint16_t)((cur & 0xFF00u) | val)
            : (uint16_t)((cur & 0x00FFu) | ((uint16_t)val << 8));
        mmu->tiline_timeout = false;
        slot->write(slot->ctx, a, nw);
        return;
    }
    if (is_io_space && addr >= TI990_TPCS_IO_BASE && addr < TI990_BOOT_ROM_BASE) {
        mmu->tiline_timeout = true;
        return; /* An absent controller is not writable RAM. */
    }

    /* Boot ROM is read-only when enabled */
    if (is_io_space && mmu->boot_rom_enabled && mmu->boot_rom && addr >= TI990_BOOT_ROM_BASE) {
        return;
    }

    if (mmu->phys_write) {
        if (phys < mmu->phys_ram_size) mmu->phys_write(mmu->phys_ctx, phys, val);
        return;
    }
    if (mmu->phys_ram && phys < mmu->phys_ram_size) {
        mmu->phys_ram[phys] = val;
    }
}

uint8_t ti990_mmu_cru_read(const ti990_mmu_t *mmu, uint16_t bit_addr) {
    if (!mmu || bit_addr < TI990_MMU_CRU_BASE) return 0u;
    uint16_t off = (uint16_t)(bit_addr - TI990_MMU_CRU_BASE);
    if (off == 3u) return mmu->map_enabled ? 1u : 0u;
    return 0u;
}

void ti990_mmu_lmf(void *ctx, uint8_t map_file, uint16_t base_addr) {
    ti990_mmu_t *mmu = (ti990_mmu_t *)ctx;
    if (!mmu || map_file >= 3u) return;
    /* Load 6 words (L0, B0, L1, B1, L2, B2) from base_addr into map_file (bias << 5) */
    for (int seg = 0; seg < 3; seg++) {
        uint16_t a_lim = (uint16_t)(base_addr + seg * 4u);
        uint16_t a_bia = (uint16_t)(base_addr + seg * 4u + 2u);
        uint16_t lim = ((uint16_t)ti990_mmu_read_byte(mmu, a_lim) << 8) |
                       ti990_mmu_read_byte(mmu, (uint16_t)(a_lim + 1u));
        uint16_t bia = ((uint16_t)ti990_mmu_read_byte(mmu, a_bia) << 8) |
                       ti990_mmu_read_byte(mmu, (uint16_t)(a_bia + 1u));
        mmu->maps[map_file].limit[seg] = lim;
        mmu->maps[map_file].bias[seg]  = ((uint32_t)bia) << 5;
    }
}

void ti990_mmu_set_override(void *ctx, uint16_t map_addr, bool enable) {
    ti990_mmu_t *mmu = (ti990_mmu_t *)ctx;
    if (!mmu) return;
    if (!enable) {
        mmu->override_active = false;
        return;
    }
    /* LDS/LDD loads all 6 words (L1,B1,L2,B2,L3,B3) into Map File 2 */
    ti990_mmu_lmf(mmu, 2u, map_addr);
    mmu->override_active = true;
}

void ti990_mmu_cru_write(ti990_mmu_t *mmu, uint16_t bit_addr, uint8_t val) {
    if (!mmu || bit_addr < TI990_MMU_CRU_BASE) return;
    uint16_t off = (uint16_t)(bit_addr - TI990_MMU_CRU_BASE);
    if (off == 3u) {
        /* TI-990/10 MAP_ENABLE is CRU >1FA0 bit 3 (0x0008) */
        mmu->map_enabled = (val != 0u);
    } else if (off == 4u && val != 0u) {
        /* TI-990/10 MAP_RESET is CRU >1FA0 bit 4 (0x0010) */
        mmu->map_enabled = false;
    }
}

uint8_t ti990_mmu_dma_read_byte(const ti990_mmu_t *mmu, uint32_t phys_addr) {
    if (!mmu || phys_addr >= mmu->phys_ram_size) return 0x00u;
    if (mmu->phys_read) return mmu->phys_read(mmu->phys_ctx, phys_addr);
    if (mmu->phys_ram) return mmu->phys_ram[phys_addr];
    return 0x00u;
}

void ti990_mmu_dma_write_byte(ti990_mmu_t *mmu, uint32_t phys_addr, uint8_t val) {
    if (!mmu || phys_addr >= mmu->phys_ram_size) return;
    if (mmu->phys_write) {
        mmu->phys_write(mmu->phys_ctx, phys_addr, val);
        return;
    }
    if (mmu->phys_ram) mmu->phys_ram[phys_addr] = val;
}
