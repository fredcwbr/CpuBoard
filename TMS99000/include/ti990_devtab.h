#ifndef TI990_DEVTAB_H
#define TI990_DEVTAB_H

#include <stdint.h>
#include <stdbool.h>
#include <stddef.h>

/*
 * TI-990/10A Target Device Capacity Registry (W1 — MAX_DEVICES = 48)
 *
 * Split-descriptor representation for RP2040 SRAM efficiency:
 *   - Immutable identity tuple (board, dev_id, dev_class, unit, func), bus window,
 *     default IRQ/flags, and name live in Flash .rodata via `const ti990_dev_desc_t`.
 *   - Each mutable SRAM slot (`ti990_dev_slot_t`) holds only a pointer to the
 *     constant descriptor plus 4 bytes of runtime binding/flags (8 bytes/slot on
 *     32-bit ARM -> 384 bytes total for all 48 slots).
 *
 * Strictly distinct from W2 mux channel limits (`mux_ep` is decoupled: -1 or 0..47)
 * and from W3 guest shared-IRQ14 decoder/REGEN.
 */

#define TI990_MAX_DEVICES       48u
#define TI990_MAX_MUX_ENDPOINTS 48u
#define TI990_DEV_NO_MUX_EP     ((int8_t)-1)

typedef enum ti990_dev_class {
    TI990_DEV_NONE = 0,
    TI990_DEV_PANEL,
    TI990_DEV_MMU,
    TI990_DEV_RTC,
    TI990_DEV_V911,
    TI990_DEV_LP,
    TI990_DEV_EIA_UART,
    TI990_DEV_ASR733,
    TI990_DEV_DS10_CTRL,
    TI990_DEV_MT_CTRL,
    TI990_DEV_SYNTHETIC
} ti990_dev_class_t;

typedef enum ti990_bus_type {
    TI990_BUS_INTERNAL = 0,
    TI990_BUS_CRU,
    TI990_BUS_TILINE
} ti990_bus_type_t;

/* Descriptor & runtime slot flag bits */
#define TI990_DEVF_ACTIVE       0x01u
#define TI990_DEVF_IMPLICIT     0x02u  /* Implicit/core platform entry counted in 48 slots */
#define TI990_DEVF_RESERVED     0x04u  /* Protected against detach */
#define TI990_DEVF_RAW_8BIT     0x08u  /* Opt-in full-byte (8-bit) transport/printer mode */
#define TI990_DEVF_READ_ONLY    0x10u

typedef enum ti990_dev_err {
    TI990_DEV_OK = 0,
    TI990_DEV_ERR_ARG,
    TI990_DEV_ERR_FULL,
    TI990_DEV_ERR_DUP_ID,
    TI990_DEV_ERR_COLLISION,
    TI990_DEV_ERR_RANGE,
    TI990_DEV_ERR_PROTECTED,
    TI990_DEV_ERR_EMPTY
} ti990_dev_err_t;

/* Immutable identity/address descriptor — stored in Flash .rodata (0 B SRAM) */
typedef struct ti990_dev_desc {
    uint8_t     board;
    uint8_t     dev_id;
    uint8_t     dev_class;     /* ti990_dev_class_t */
    uint8_t     unit;
    uint8_t     func;
    uint8_t     bus_type;      /* ti990_bus_type_t */
    uint8_t     irq_level;     /* 0 = none, 1..15 */
    uint8_t     default_flags; /* TI990_DEVF_* */
    uint16_t    base_addr;     /* CRU bit base (R12 >> 1) or TILINE address */
    uint16_t    addr_len;      /* Window width in CRU bits or TILINE bytes */
    const char *name;          /* Static label in Flash .rodata (e.g. "ST01", "LP01", "PR") */
} ti990_dev_desc_t;

/* Compact runtime slot in SRAM (8 bytes on 32-bit RP2040 -> 384 B for 48 slots) */
typedef struct ti990_dev_slot {
    const ti990_dev_desc_t *desc;
    int8_t                  mux_ep;     /* -1 = none, 0..47 = logical mux endpoint */
    uint8_t                 state_idx;  /* Index into typed peripheral pool */
    uint8_t                 flags;      /* TI990_DEVF_* */
    uint8_t                 reserved;
} ti990_dev_slot_t;

typedef struct ti990_devtab {
    ti990_dev_slot_t slots[TI990_MAX_DEVICES];
    uint8_t          active_count;
} ti990_devtab_t;

void          ti990_devtab_init(ti990_devtab_t *tab);
uint8_t       ti990_devtab_count(const ti990_devtab_t *tab);
ti990_dev_err_t ti990_devtab_attach(ti990_devtab_t *tab, const ti990_dev_desc_t *desc,
                                    int8_t mux_ep, uint8_t state_idx, uint8_t *out_slot);
ti990_dev_err_t ti990_devtab_replace(ti990_devtab_t *tab, uint8_t slot_idx,
                                     const ti990_dev_desc_t *new_desc,
                                     int8_t mux_ep, uint8_t state_idx);
ti990_dev_err_t ti990_devtab_detach(ti990_devtab_t *tab, uint8_t slot_idx);
int           ti990_devtab_find_by_name(const ti990_devtab_t *tab, const char *name);
int           ti990_devtab_find_cru(const ti990_devtab_t *tab, uint16_t bit_addr);
int           ti990_devtab_find_tiline(const ti990_devtab_t *tab, uint16_t addr);
bool          ti990_devtab_parse_lp_selector(const char *selector, char out_name[8], uint8_t *out_unit);

/* Default Flash-.rodata board descriptors for the current RP2040 baseline */
extern const ti990_dev_desc_t ti990_rp2040_baseline_descs[];
extern const size_t           ti990_rp2040_baseline_desc_count;
ti990_dev_err_t ti990_devtab_load_rp2040_baseline(ti990_devtab_t *tab);

#endif /* TI990_DEVTAB_H */
