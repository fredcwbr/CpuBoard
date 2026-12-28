#include "ti990_devtab.h"
#include <string.h>

#if UINTPTR_MAX == 0xFFFFFFFFu
typedef char ti990_dev_slot_size_check[(sizeof(ti990_dev_slot_t) == 8u) ? 1 : -1];
#endif

static bool same_identity(const ti990_dev_desc_t *a, const ti990_dev_desc_t *b) {
    if (!a || !b) return false;
    if (a->name && b->name && strcmp(a->name, b->name) == 0) return true;
    return a->board == b->board &&
           a->dev_id == b->dev_id &&
           a->dev_class == b->dev_class &&
           a->unit == b->unit &&
           a->func == b->func;
}

static bool windows_overlap(const ti990_dev_desc_t *a, const ti990_dev_desc_t *b) {
    if (!a || !b) return false;
    if (a->bus_type == TI990_BUS_INTERNAL || b->bus_type == TI990_BUS_INTERNAL) return false;
    if (a->bus_type != b->bus_type) return false;
    if (a->addr_len == 0u || b->addr_len == 0u) return false;
    uint32_t a0 = a->base_addr;
    uint32_t a1 = a0 + a->addr_len;
    uint32_t b0 = b->base_addr;
    uint32_t b1 = b0 + b->addr_len;
    return (a0 < b1) && (b0 < a1);
}

static ti990_dev_err_t validate_desc(const ti990_dev_desc_t *desc, int8_t mux_ep) {
    if (!desc || !desc->name || desc->name[0] == '\0') return TI990_DEV_ERR_ARG;
    if (desc->dev_class == TI990_DEV_NONE) return TI990_DEV_ERR_ARG;
    if (desc->irq_level > 15u) return TI990_DEV_ERR_RANGE;
    if (mux_ep < TI990_DEV_NO_MUX_EP || mux_ep >= (int8_t)TI990_MAX_MUX_ENDPOINTS) {
        return TI990_DEV_ERR_RANGE;
    }
    if (desc->bus_type == TI990_BUS_CRU) {
        if (desc->addr_len == 0u || (uint32_t)desc->base_addr + desc->addr_len > 0x1000u) {
            return TI990_DEV_ERR_RANGE;
        }
    } else if (desc->bus_type == TI990_BUS_TILINE) {
        if (desc->addr_len == 0u || (uint32_t)desc->base_addr + desc->addr_len > 0x10000u) {
            return TI990_DEV_ERR_RANGE;
        }
    }
    return TI990_DEV_OK;
}

void ti990_devtab_init(ti990_devtab_t *tab) {
    if (!tab) return;
    memset(tab, 0, sizeof(*tab));
    for (uint8_t i = 0u; i < TI990_MAX_DEVICES; i++) {
        tab->slots[i].mux_ep = TI990_DEV_NO_MUX_EP;
    }
}

uint8_t ti990_devtab_count(const ti990_devtab_t *tab) {
    return tab ? tab->active_count : 0u;
}

ti990_dev_err_t ti990_devtab_attach(ti990_devtab_t *tab, const ti990_dev_desc_t *desc,
                                    int8_t mux_ep, uint8_t state_idx, uint8_t *out_slot) {
    if (!tab) return TI990_DEV_ERR_ARG;
    ti990_dev_err_t verr = validate_desc(desc, mux_ep);
    if (verr != TI990_DEV_OK) return verr;

    /* Pre-mutation validation: identity, bidirectional address collision, and capacity */
    int free_idx = -1;
    for (uint8_t i = 0u; i < TI990_MAX_DEVICES; i++) {
        const ti990_dev_slot_t *s = &tab->slots[i];
        if (s->flags & TI990_DEVF_ACTIVE) {
            if (same_identity(s->desc, desc)) return TI990_DEV_ERR_DUP_ID;
            if (windows_overlap(s->desc, desc)) return TI990_DEV_ERR_COLLISION;
        } else if (free_idx < 0) {
            free_idx = (int)i;
        }
    }
    if (free_idx < 0 || tab->active_count >= TI990_MAX_DEVICES) {
        return TI990_DEV_ERR_FULL;
    }

    ti990_dev_slot_t *dst = &tab->slots[free_idx];
    dst->desc = desc;
    dst->mux_ep = mux_ep;
    dst->state_idx = state_idx;
    dst->flags = (uint8_t)(desc->default_flags | TI990_DEVF_ACTIVE);
    dst->reserved = 0u;
    tab->active_count++;
    if (out_slot) *out_slot = (uint8_t)free_idx;
    return TI990_DEV_OK;
}

ti990_dev_err_t ti990_devtab_replace(ti990_devtab_t *tab, uint8_t slot_idx,
                                     const ti990_dev_desc_t *new_desc,
                                     int8_t mux_ep, uint8_t state_idx) {
    if (!tab || slot_idx >= TI990_MAX_DEVICES) return TI990_DEV_ERR_ARG;
    if (!(tab->slots[slot_idx].flags & TI990_DEVF_ACTIVE)) return TI990_DEV_ERR_EMPTY;
    ti990_dev_err_t verr = validate_desc(new_desc, mux_ep);
    if (verr != TI990_DEV_OK) return verr;

    /* Validate against all OTHER slots before mutating target slot */
    for (uint8_t i = 0u; i < TI990_MAX_DEVICES; i++) {
        if (i == slot_idx) continue;
        const ti990_dev_slot_t *s = &tab->slots[i];
        if (!(s->flags & TI990_DEVF_ACTIVE)) continue;
        if (same_identity(s->desc, new_desc)) return TI990_DEV_ERR_DUP_ID;
        if (windows_overlap(s->desc, new_desc)) return TI990_DEV_ERR_COLLISION;
    }

    ti990_dev_slot_t *dst = &tab->slots[slot_idx];
    dst->desc = new_desc;
    dst->mux_ep = mux_ep;
    dst->state_idx = state_idx;
    dst->flags = (uint8_t)(new_desc->default_flags | TI990_DEVF_ACTIVE);
    dst->reserved = 0u;
    return TI990_DEV_OK;
}

ti990_dev_err_t ti990_devtab_detach(ti990_devtab_t *tab, uint8_t slot_idx) {
    if (!tab || slot_idx >= TI990_MAX_DEVICES) return TI990_DEV_ERR_ARG;
    ti990_dev_slot_t *s = &tab->slots[slot_idx];
    if (!(s->flags & TI990_DEVF_ACTIVE)) return TI990_DEV_ERR_EMPTY;
    if (s->flags & (TI990_DEVF_IMPLICIT | TI990_DEVF_RESERVED)) return TI990_DEV_ERR_PROTECTED;

    s->desc = NULL;
    s->mux_ep = TI990_DEV_NO_MUX_EP;
    s->state_idx = 0u;
    s->flags = 0u;
    s->reserved = 0u;
    if (tab->active_count > 0u) tab->active_count--;
    return TI990_DEV_OK;
}

int ti990_devtab_find_by_name(const ti990_devtab_t *tab, const char *name) {
    if (!tab || !name) return -1;
    for (uint8_t i = 0u; i < TI990_MAX_DEVICES; i++) {
        const ti990_dev_slot_t *s = &tab->slots[i];
        if ((s->flags & TI990_DEVF_ACTIVE) && s->desc && s->desc->name &&
            strcmp(s->desc->name, name) == 0) {
            return (int)i;
        }
    }
    return -1;
}

int ti990_devtab_find_cru(const ti990_devtab_t *tab, uint16_t bit_addr) {
    if (!tab) return -1;
    for (uint8_t i = 0u; i < TI990_MAX_DEVICES; i++) {
        const ti990_dev_slot_t *s = &tab->slots[i];
        if (!(s->flags & TI990_DEVF_ACTIVE) || !s->desc) continue;
        if (s->desc->bus_type != TI990_BUS_CRU || s->desc->addr_len == 0u) continue;
        if (bit_addr >= s->desc->base_addr &&
            (uint32_t)bit_addr < (uint32_t)s->desc->base_addr + s->desc->addr_len) {
            return (int)i;
        }
    }
    return -1;
}

int ti990_devtab_find_tiline(const ti990_devtab_t *tab, uint16_t addr) {
    if (!tab) return -1;
    for (uint8_t i = 0u; i < TI990_MAX_DEVICES; i++) {
        const ti990_dev_slot_t *s = &tab->slots[i];
        if (!(s->flags & TI990_DEVF_ACTIVE) || !s->desc) continue;
        if (s->desc->bus_type != TI990_BUS_TILINE || s->desc->addr_len == 0u) continue;
        if (addr >= s->desc->base_addr &&
            (uint32_t)addr < (uint32_t)s->desc->base_addr + s->desc->addr_len) {
            return (int)i;
        }
    }
    return -1;
}

bool ti990_devtab_parse_lp_selector(const char *selector, char out_name[8], uint8_t *out_unit) {
    if (!selector || (selector[0] != 'p' && selector[0] != 'P')) return false;
    if (selector[1] == '\0') {
        if (out_name) {
            out_name[0] = 'P'; out_name[1] = 'R'; out_name[2] = '\0';
        }
        if (out_unit) *out_unit = 0u;
        return true;
    }
    /* Strict 1- or 2-digit positive printer number: p1/p01 .. p99 */
    unsigned val = 0u;
    size_t digits = 0u;
    for (const char *p = selector + 1; *p != '\0'; p++) {
        if (*p < '0' || *p > '9') return false;
        digits++;
        if (digits > 2u) return false;
        val = val * 10u + (unsigned)(*p - '0');
    }
    if (val < 1u || val > 99u) return false;
    if (out_name) {
        out_name[0] = 'L';
        out_name[1] = 'P';
        out_name[2] = (char)('0' + (val / 10u));
        out_name[3] = (char)('0' + (val % 10u));
        out_name[4] = '\0';
    }
    if (out_unit) *out_unit = (uint8_t)val;
    return true;
}

/*
 * Static Flash-.rodata baseline descriptors for the current RP2040 target.
 * Keeps all immutable identity tuples and strings in QSPI Flash (0 B SRAM).
 */
const ti990_dev_desc_t ti990_rp2040_baseline_descs[] = {
    /* Implicit/core platform devices (counted in the 48-slot cap) */
    { 0u,  0u, TI990_DEV_PANEL,     0u, 0u, TI990_BUS_CRU,      0u, TI990_DEVF_IMPLICIT | TI990_DEVF_RESERVED, 0x0FF0u, 0x0010u, "PANEL" },
    { 0u,  1u, TI990_DEV_MMU,       0u, 0u, TI990_BUS_CRU,      0u, TI990_DEVF_IMPLICIT | TI990_DEVF_RESERVED, 0x0FD0u, 0x0010u, "MMU"   },
    { 0u,  2u, TI990_DEV_RTC,       0u, 0u, TI990_BUS_INTERNAL, 5u, TI990_DEVF_IMPLICIT | TI990_DEVF_RESERVED, 0x0000u, 0x0000u, "RTC"   },
    /* Dual TILINE DS10 controllers (4 units each) */
    { 0u,  3u, TI990_DEV_DS10_CTRL, 0u, 0u, TI990_BUS_TILINE,  13u, 0u, 0xF800u, 0x0010u, "DS10C0" },
    { 0u,  4u, TI990_DEV_DS10_CTRL, 1u, 0u, TI990_BUS_TILINE,  12u, 0u, 0xF820u, 0x0010u, "DS10C1" },
    /* Active TI-911 VDTs (ST01..ST04, CRU R12=0x0100..0x0160 -> bit_base 0x0080..0x00B0) */
    { 0u,  5u, TI990_DEV_V911,      0u, 0u, TI990_BUS_CRU,     10u, 0u, 0x0080u, 0x0010u, "ST01"  },
    { 0u,  6u, TI990_DEV_V911,      1u, 0u, TI990_BUS_CRU,     10u, 0u, 0x0090u, 0x0010u, "ST02"  },
    { 0u,  7u, TI990_DEV_V911,      2u, 0u, TI990_BUS_CRU,     10u, 0u, 0x00A0u, 0x0010u, "ST03"  },
    { 0u,  8u, TI990_DEV_V911,      3u, 0u, TI990_BUS_CRU,     10u, 0u, 0x00B0u, 0x0010u, "ST04"  },
    /* Line Printer LP01 (CRU R12=0x0180 -> bit_base 0x00C0, IRQ14) */
    { 0u,  9u, TI990_DEV_LP,        1u, 0u, TI990_BUS_CRU,     14u, 0u, 0x00C0u, 0x0010u, "LP01"  },
    /* Retained EIA TMS9902 slots (ST05..ST08 baseline, CRU R12=0x1700..0x17C0 -> bit_base 0x0B80..0x0BE0) */
    { 0u, 10u, TI990_DEV_EIA_UART,  0u, 0u, TI990_BUS_CRU,      8u, 0u, 0x0B80u, 0x0020u, "EIA0"  },
    { 0u, 11u, TI990_DEV_EIA_UART,  1u, 0u, TI990_BUS_CRU,      8u, 0u, 0x0BA0u, 0x0020u, "EIA1"  },
    { 0u, 12u, TI990_DEV_EIA_UART,  2u, 0u, TI990_BUS_CRU,      8u, 0u, 0x0BC0u, 0x0020u, "EIA2"  },
    { 0u, 13u, TI990_DEV_EIA_UART,  3u, 0u, TI990_BUS_CRU,      8u, 0u, 0x0BE0u, 0x0020u, "EIA3"  }
};

const size_t ti990_rp2040_baseline_desc_count =
    sizeof(ti990_rp2040_baseline_descs) / sizeof(ti990_rp2040_baseline_descs[0]);

ti990_dev_err_t ti990_devtab_load_rp2040_baseline(ti990_devtab_t *tab) {
    if (!tab) return TI990_DEV_ERR_ARG;
    ti990_devtab_init(tab);
    static const int8_t baseline_mux_ep[] = {
        0,                  /* PANEL */
        TI990_DEV_NO_MUX_EP,/* MMU */
        TI990_DEV_NO_MUX_EP,/* RTC */
        TI990_DEV_NO_MUX_EP,/* DS10C0 */
        TI990_DEV_NO_MUX_EP,/* DS10C1 */
        1, 2, 3, 4,         /* ST01..ST04 */
        9,                  /* LP01 */
        5, 6, 7, 8          /* EIA0..EIA3 */
    };
    static const uint8_t baseline_state_idx[] = {
        0u, 0u, 0u,
        0u, 1u,
        0u, 1u, 2u, 3u,
        0u,
        5u, 6u, 7u, 8u
    };
    for (size_t i = 0u; i < ti990_rp2040_baseline_desc_count; i++) {
        ti990_dev_err_t err = ti990_devtab_attach(
            tab, &ti990_rp2040_baseline_descs[i],
            baseline_mux_ep[i], baseline_state_idx[i], NULL);
        if (err != TI990_DEV_OK) return err;
    }
    return TI990_DEV_OK;
}
