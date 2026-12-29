#include "tms99000.h"
#include "ti990_rgb.h"
#include <string.h>
#ifdef PICO_ON_DEVICE
#include <stdio.h>
#endif

/* ============================================================================
 * Memory & Workspace Register Helpers (Big-Endian)
 * ============================================================================ */

uint8_t tms99000_read_byte(tms99000_cpu_t *cpu, uint16_t addr) {
    if (cpu->mem_read) {
        return cpu->mem_read(cpu->mem_ctx, addr);
    }
    if (cpu->ram && addr < cpu->ram_size) {
        return cpu->ram[addr];
    }
    return 0x00u;
}

void tms99000_write_byte(tms99000_cpu_t *cpu, uint16_t addr, uint8_t val) {
    if (cpu->mem_write) {
        cpu->mem_write(cpu->mem_ctx, addr, val);
        return;
    }
    if (cpu->ram && addr < cpu->ram_size) {
        cpu->ram[addr] = val;
    }
}

uint16_t tms99000_read_word(tms99000_cpu_t *cpu, uint16_t addr) {
    uint16_t a = (uint16_t)(addr & 0xFFFEu);
    uint16_t hi = (uint16_t)tms99000_read_byte(cpu, a);
    uint16_t lo = (uint16_t)tms99000_read_byte(cpu, (uint16_t)(a + 1u));
    return (uint16_t)((hi << 8) | lo);
}

void tms99000_write_word(tms99000_cpu_t *cpu, uint16_t addr, uint16_t val) {
    uint16_t a = (uint16_t)(addr & 0xFFFEu);
    tms99000_write_byte(cpu, a, (uint8_t)(val >> 8));
    tms99000_write_byte(cpu, (uint16_t)(a + 1u), (uint8_t)(val & 0xFFu));
}

uint16_t tms99000_read_reg(tms99000_cpu_t *cpu, uint8_t reg) {
    uint16_t addr = (uint16_t)((cpu->wp & 0xFFFEu) + ((uint16_t)(reg & 0x0Fu) << 1));
    return tms99000_read_word(cpu, addr);
}

void tms99000_write_reg(tms99000_cpu_t *cpu, uint8_t reg, uint16_t val) {
    uint16_t addr = (uint16_t)((cpu->wp & 0xFFFEu) + ((uint16_t)(reg & 0x0Fu) << 1));
    tms99000_write_word(cpu, addr, val);
}

static uint16_t fetch_word(tms99000_cpu_t *cpu) {
    uint16_t w = tms99000_read_word(cpu, cpu->pc);
    cpu->pc = (uint16_t)((cpu->pc + 2u) & 0xFFFEu);
    return w;
}

/* ============================================================================
 * Status Flag Helpers
 * ============================================================================ */

static uint8_t odd_parity8(uint8_t v) {
    v ^= (uint8_t)(v >> 4);
    v ^= (uint8_t)(v >> 2);
    v ^= (uint8_t)(v >> 1);
    return (uint8_t)(v & 1u);
}

static void set_compare_word(tms99000_cpu_t *cpu, uint16_t a, uint16_t b) {
    cpu->st &= (uint16_t)~(TMS_ST_LGT | TMS_ST_AGT | TMS_ST_EQ);
    if (a > b) cpu->st |= TMS_ST_LGT;
    if ((int16_t)a > (int16_t)b) cpu->st |= TMS_ST_AGT;
    if (a == b) cpu->st |= TMS_ST_EQ;
}

static void set_compare_byte(tms99000_cpu_t *cpu, uint8_t a, uint8_t b) {
    cpu->st &= (uint16_t)~(TMS_ST_LGT | TMS_ST_AGT | TMS_ST_EQ | TMS_ST_OP);
    if (a > b) cpu->st |= TMS_ST_LGT;
    if ((int8_t)a > (int8_t)b) cpu->st |= TMS_ST_AGT;
    if (a == b) cpu->st |= TMS_ST_EQ;
    if (odd_parity8(a)) cpu->st |= TMS_ST_OP;
}

static void set_result_word(tms99000_cpu_t *cpu, uint16_t res) {
    set_compare_word(cpu, res, 0u);
}

static void set_result_byte(tms99000_cpu_t *cpu, uint8_t res) {
    set_compare_byte(cpu, res, 0u);
}

/* ============================================================================
 * Effective Address Resolution (Ts/Td: 00=Rn, 01=*Rn, 10=@addr(Rn), 11=*Rn+)
 * ============================================================================ */

static uint16_t resolve_ea(tms99000_cpu_t *cpu, uint8_t mode, uint8_t reg, bool byte_op) {
    uint16_t ea = 0;
    reg &= 0x0Fu;

    switch (mode & 0x03u) {
    case 0u: /* Register direct: Rn */
        ea = (uint16_t)((cpu->wp & 0xFFFEu) + ((uint16_t)reg << 1));
        break;
    case 1u: /* Register indirect: *Rn */
        ea = tms99000_read_reg(cpu, reg);
        break;
    case 2u: { /* Symbolic (reg == 0) or Indexed (reg != 0) */
        uint16_t disp = fetch_word(cpu);
        if (reg == 0u) {
            ea = disp;
        } else {
            ea = (uint16_t)(disp + tms99000_read_reg(cpu, reg));
        }
        break;
    }
    case 3u: /* Register indirect auto-increment: *Rn+ */
        ea = tms99000_read_reg(cpu, reg);
        tms99000_write_reg(cpu, reg, (uint16_t)(ea + (byte_op ? 1u : 2u)));
        break;
    }
    return ea;
}

/* ============================================================================
 * Context Switch & Traps (BLWP, Interrupts, MID, Privilege Violation)
 * ============================================================================ */

static void context_switch(tms99000_cpu_t *cpu, uint16_t new_wp, uint16_t new_pc) {
    uint16_t old_wp = cpu->wp;
    uint16_t old_pc = cpu->pc;
    uint16_t old_st = cpu->st;

    cpu->wp = (uint16_t)(new_wp & 0xFFFEu);
    cpu->pc = (uint16_t)(new_pc & 0xFFFEu);
    tms99000_write_reg(cpu, 13u, old_wp);
    tms99000_write_reg(cpu, 14u, old_pc);
    tms99000_write_reg(cpu, 15u, old_st);
}

static void trigger_mid_trap(tms99000_cpu_t *cpu, bool is_priv) {
    ti990_rgb_set_red(true);
#ifdef PICO_ON_DEVICE
    uint16_t op_at_pc = tms99000_read_word(cpu, (uint16_t)(cpu->pc - 2u));
    printf("\r\n[MID priv=%u PC=%04X OP=%04X WP=%04X ST=%04X]\r\n",
           is_priv ? 1u : 0u, (unsigned)(cpu->pc - 2u), (unsigned)op_at_pc,
           (unsigned)cpu->wp, (unsigned)cpu->st);
    fflush(stdout);
#endif
    cpu->mid_trap = true;
    cpu->priv_violation = is_priv;
    /* Enter supervisor mode & Map File 0 BEFORE fetching MID vector (0x0008) */
    uint16_t old_st = cpu->st;
    cpu->st &= (uint16_t)~(TMS_ST_PRV | TMS_ST_MF);
    uint16_t new_wp = tms99000_read_word(cpu, TMS_VEC_MID);
    uint16_t new_pc = tms99000_read_word(cpu, (uint16_t)(TMS_VEC_MID + 2u));
    context_switch(cpu, new_wp, new_pc);
    tms99000_write_reg(cpu, 15u, old_st);
}

static bool check_priv(tms99000_cpu_t *cpu) {
    if (cpu->st & TMS_ST_PRV) {
        trigger_mid_trap(cpu, true);
        return false;
    }
    return true;
}

/* ============================================================================
 * CRU Helpers
 * ============================================================================ */

static uint8_t cru_read_bit(tms99000_cpu_t *cpu, uint16_t bit_addr) {
    if (cpu->cru_read) {
        return cpu->cru_read(cpu->cru_ctx, (uint16_t)(bit_addr & 0x0FFFu)) ? 1u : 0u;
    }
    return 0u;
}

static void cru_write_bit(tms99000_cpu_t *cpu, uint16_t bit_addr, uint8_t val) {
    if (cpu->cru_write) {
        cpu->cru_write(cpu->cru_ctx, (uint16_t)(bit_addr & 0x0FFFu), val ? 1u : 0u);
    }
}

/* ============================================================================
 * Lifecycle & Interrupts
 * ============================================================================ */

void tms99000_init(tms99000_cpu_t *cpu, uint8_t *ram, size_t ram_size) {
    memset(cpu, 0, sizeof(*cpu));
    cpu->ram = ram;
    cpu->ram_size = ram_size;
}

void tms99000_reset(tms99000_cpu_t *cpu) {
    cpu->st = 0x0000u; /* Supervisor mode, interrupt mask = 0 */
    cpu->wp = (uint16_t)(tms99000_read_word(cpu, TMS_VEC_RESET) & 0xFFFEu);
    cpu->pc = (uint16_t)(tms99000_read_word(cpu, (uint16_t)(TMS_VEC_RESET + 2u)) & 0xFFFEu);
    cpu->idle = false;
    cpu->halted = false;
    cpu->priv_violation = false;
    cpu->mid_trap = false;
    cpu->irq_pending = 0u;
    cpu->instr_count = 0u;
}

void tms99000_set_irq(tms99000_cpu_t *cpu, uint8_t level, bool active) {
    if (level < 1u || level > 15u) return;
    if (active) {
        cpu->irq_pending |= (uint16_t)(1u << level);
    } else {
        cpu->irq_pending &= (uint16_t)~(1u << level);
    }
}

static bool service_interrupts(tms99000_cpu_t *cpu) {
    if (!cpu->irq_pending) return false;
    uint8_t mask = (uint8_t)(cpu->st & TMS_ST_IM_MASK);
    for (uint8_t lvl = 1u; lvl <= mask; lvl++) {
        if (cpu->irq_pending & (uint16_t)(1u << lvl)) {
            cpu->irq_pending &= (uint16_t)~(1u << lvl);
            cpu->idle = false;
            uint16_t old_st = cpu->st;
            /* TI-990/10 hardware IRQ switches to Supervisor + Map File 0 before vector fetch */
            cpu->st = (uint16_t)((cpu->st & ~(TMS_ST_PRV | 0x0080u | TMS_ST_IM_MASK)) | (lvl - 1u));
            uint16_t vec = (uint16_t)(lvl << 2);
            uint16_t new_wp = tms99000_read_word(cpu, vec);
            uint16_t new_pc = tms99000_read_word(cpu, (uint16_t)(vec + 2u));
            context_switch(cpu, new_wp, new_pc);
            tms99000_write_reg(cpu, 15u, old_st);
            return true;
        }
    }
    return false;
}

/* ============================================================================
 * Instruction Execution
 * ============================================================================ */

static bool exec_opcode(tms99000_cpu_t *cpu, uint16_t op, uint8_t depth);

bool tms99000_step(tms99000_cpu_t *cpu) {
    if (cpu->halted) return false;
    /* TI-990/10A & TMS99000: interrupts are inhibited between LDS/LDD and the next instruction */
    if (!cpu->lds_active && !cpu->ldd_active) {
        if (service_interrupts(cpu)) return true;
    }
    if (cpu->idle) return false;

    cpu->priv_violation = false;
    cpu->mid_trap = false;

    uint16_t op = fetch_word(cpu);
    cpu->last_opcode = op;
    cpu->instr_count++;
    return exec_opcode(cpu, op, 0u);
}

static bool exec_opcode(tms99000_cpu_t *cpu, uint16_t op, uint8_t depth) {
    uint8_t top4 = (uint8_t)(op >> 12);

    /* ------------------------------------------------------------------
     * Format I: Dual-Operand Instructions (top4 = 4..F)
     * ------------------------------------------------------------------ */
    if (top4 >= 4u) {
        uint8_t td = (uint8_t)((op >> 10) & 0x03u);
        uint8_t d  = (uint8_t)((op >> 6) & 0x0Fu);
        uint8_t ts = (uint8_t)((op >> 4) & 0x03u);
        uint8_t s  = (uint8_t)(op & 0x0Fu);
        bool byte_op = (top4 & 1u) != 0u;

        uint16_t sea = resolve_ea(cpu, ts, s, byte_op);
        uint16_t dea = resolve_ea(cpu, td, d, byte_op);
        bool use_lds = cpu->lds_active;
        bool use_ldd = cpu->ldd_active;
        uint16_t ld_addr = cpu->ld_map_addr;
        cpu->lds_active = false;
        cpu->ldd_active = false;

        if (!byte_op) {
            if (use_lds && cpu->ld_map_cb) cpu->ld_map_cb(cpu->mem_ctx, ld_addr, true);
            uint16_t sv = tms99000_read_word(cpu, sea);
            if (use_lds && cpu->ld_map_cb) cpu->ld_map_cb(cpu->mem_ctx, 0u, false);

            if (use_ldd && cpu->ld_map_cb) cpu->ld_map_cb(cpu->mem_ctx, ld_addr, true);
            uint16_t dv = tms99000_read_word(cpu, dea);
            uint16_t res = 0;

            switch (top4) {
            case 0x4u: /* SZC */
                res = (uint16_t)(dv & ~sv);
                tms99000_write_word(cpu, dea, res);
                set_result_word(cpu, res);
                break;
            case 0x6u: { /* S: dv - sv */
                uint32_t diff = (uint32_t)dv + (uint32_t)(uint16_t)(~sv) + 1u;
                res = (uint16_t)diff;
                tms99000_write_word(cpu, dea, res);
                set_result_word(cpu, res);
                cpu->st &= (uint16_t)~(TMS_ST_C | TMS_ST_OV);
                if (diff > 0xFFFFu || sv == 0u) cpu->st |= TMS_ST_C;
                if (((dv ^ sv) & (dv ^ res) & 0x8000u) != 0u) cpu->st |= TMS_ST_OV;
                break;
            }
            case 0x8u: /* C */
                set_compare_word(cpu, sv, dv);
                break;
            case 0xAu: { /* A: dv + sv */
                uint32_t sum = (uint32_t)dv + (uint32_t)sv;
                res = (uint16_t)sum;
                tms99000_write_word(cpu, dea, res);
                set_result_word(cpu, res);
                cpu->st &= (uint16_t)~(TMS_ST_C | TMS_ST_OV);
                if (sum > 0xFFFFu) cpu->st |= TMS_ST_C;
                if (((~(dv ^ sv)) & (dv ^ res) & 0x8000u) != 0u) cpu->st |= TMS_ST_OV;
                break;
            }
            case 0xCu: /* MOV */
                tms99000_write_word(cpu, dea, sv);
                set_result_word(cpu, sv);
                break;
            case 0xEu: /* SOC */
                res = (uint16_t)(dv | sv);
                tms99000_write_word(cpu, dea, res);
                set_result_word(cpu, res);
                break;
            }
            if (use_ldd && cpu->ld_map_cb) cpu->ld_map_cb(cpu->mem_ctx, 0u, false);
        } else {
            if (use_lds && cpu->ld_map_cb) cpu->ld_map_cb(cpu->mem_ctx, ld_addr, true);
            uint8_t sv = tms99000_read_byte(cpu, sea);
            if (use_lds && cpu->ld_map_cb) cpu->ld_map_cb(cpu->mem_ctx, 0u, false);

            if (use_ldd && cpu->ld_map_cb) cpu->ld_map_cb(cpu->mem_ctx, ld_addr, true);
            uint8_t dv = tms99000_read_byte(cpu, dea);
            uint8_t res = 0;

            switch (top4) {
            case 0x5u: /* SZCB */
                res = (uint8_t)(dv & ~sv);
                tms99000_write_byte(cpu, dea, res);
                set_result_byte(cpu, res);
                break;
            case 0x7u: { /* SB */
                uint16_t diff = (uint16_t)dv + (uint16_t)(uint8_t)(~sv) + 1u;
                res = (uint8_t)diff;
                tms99000_write_byte(cpu, dea, res);
                set_result_byte(cpu, res);
                cpu->st &= (uint16_t)~(TMS_ST_C | TMS_ST_OV);
                if (diff > 0xFFu || sv == 0u) cpu->st |= TMS_ST_C;
                if (((dv ^ sv) & (dv ^ res) & 0x80u) != 0u) cpu->st |= TMS_ST_OV;
                break;
            }
            case 0x9u: /* CB */
                set_compare_byte(cpu, sv, dv);
                break;
            case 0xBu: { /* AB */
                uint16_t sum = (uint16_t)dv + (uint16_t)sv;
                res = (uint8_t)sum;
                tms99000_write_byte(cpu, dea, res);
                set_result_byte(cpu, res);
                cpu->st &= (uint16_t)~(TMS_ST_C | TMS_ST_OV);
                if (sum > 0xFFu) cpu->st |= TMS_ST_C;
                if (((~(dv ^ sv)) & (dv ^ res) & 0x80u) != 0u) cpu->st |= TMS_ST_OV;
                break;
            }
            case 0xDu: /* MOVB */
                tms99000_write_byte(cpu, dea, sv);
                set_result_byte(cpu, sv);
                break;
            case 0xFu: /* SOCB */
                res = (uint8_t)(dv | sv);
                tms99000_write_byte(cpu, dea, res);
                set_result_byte(cpu, res);
                break;
            }
            if (use_ldd && cpu->ld_map_cb) cpu->ld_map_cb(cpu->mem_ctx, 0u, false);
        }
        return true;
    }

    /* ------------------------------------------------------------------
     * Format III & IX: COC, CZC, XOR, XOP, LDCR, STCR, MPY, DIV (top4 = 2..3)
     * ------------------------------------------------------------------ */
    if (top4 == 2u || top4 == 3u) {
        uint8_t sub = (uint8_t)((op >> 10) & 0x0Fu);
        uint8_t d   = (uint8_t)((op >> 6) & 0x0Fu);
        uint8_t ts  = (uint8_t)((op >> 4) & 0x03u);
        uint8_t s   = (uint8_t)(op & 0x0Fu);

        switch (sub) {
        case 0x8u: { /* COC */
            uint16_t sv = tms99000_read_word(cpu, resolve_ea(cpu, ts, s, false));
            uint16_t dv = tms99000_read_reg(cpu, d);
            if ((sv & dv) == sv) cpu->st |= TMS_ST_EQ;
            else cpu->st &= (uint16_t)~TMS_ST_EQ;
            return true;
        }
        case 0x9u: { /* CZC */
            uint16_t sv = tms99000_read_word(cpu, resolve_ea(cpu, ts, s, false));
            uint16_t dv = tms99000_read_reg(cpu, d);
            if ((sv & ~dv) == sv) cpu->st |= TMS_ST_EQ;
            else cpu->st &= (uint16_t)~TMS_ST_EQ;
            return true;
        }
        case 0xAu: { /* XOR */
            uint16_t sv = tms99000_read_word(cpu, resolve_ea(cpu, ts, s, false));
            uint16_t dv = tms99000_read_reg(cpu, d);
            uint16_t res = (uint16_t)(sv ^ dv);
            tms99000_write_reg(cpu, d, res);
            set_result_word(cpu, res);
            return true;
        }
        case 0xBu: { /* XOP */
            uint16_t sea = resolve_ea(cpu, ts, s, false);
            uint16_t old_st = cpu->st;
            /* TI-990/10 XOP switches to Supervisor + Map File 0 (clears ST_PRV and ST_MAP) */
            cpu->st = (uint16_t)((cpu->st & ~(TMS_ST_PRV | 0x0080u)) | TMS_ST_XOP);
            uint16_t vec = (uint16_t)(0x0040u + ((uint16_t)d << 2));
            uint16_t new_wp = tms99000_read_word(cpu, vec);
            uint16_t new_pc = tms99000_read_word(cpu, (uint16_t)(vec + 2u));
            context_switch(cpu, new_wp, new_pc);
            tms99000_write_reg(cpu, 15u, old_st);
            tms99000_write_reg(cpu, 11u, sea);
            return true;
        }
        case 0xCu: { /* LDCR */
            if (!check_priv(cpu)) return true;
            uint8_t count = (d == 0u) ? 16u : d;
            bool byte_op = (count <= 8u);
            uint16_t sea = resolve_ea(cpu, ts, s, byte_op);
            uint16_t val = byte_op ? (uint16_t)tms99000_read_byte(cpu, sea)
                                   : tms99000_read_word(cpu, sea);
            uint16_t base = (uint16_t)(tms99000_read_reg(cpu, 12u) >> 1);
            for (uint8_t i = 0; i < count; i++) {
                cru_write_bit(cpu, (uint16_t)(base + i), (uint8_t)((val >> i) & 1u));
            }
            if (byte_op) set_result_byte(cpu, (uint8_t)val);
            else set_result_word(cpu, val);
            return true;
        }
        case 0xDu: { /* STCR */
            if (!check_priv(cpu)) return true;
            uint8_t count = (d == 0u) ? 16u : d;
            bool byte_op = (count <= 8u);
            uint16_t dea = resolve_ea(cpu, ts, s, byte_op);
            uint16_t base = (uint16_t)(tms99000_read_reg(cpu, 12u) >> 1);
            uint16_t val = 0;
            for (uint8_t i = 0; i < count; i++) {
                if (cru_read_bit(cpu, (uint16_t)(base + i))) {
                    val |= (uint16_t)(1u << i);
                }
            }
            if (byte_op) {
                tms99000_write_byte(cpu, dea, (uint8_t)val);
                set_result_byte(cpu, (uint8_t)val);
            } else {
                tms99000_write_word(cpu, dea, val);
                set_result_word(cpu, val);
            }
            return true;
        }
        case 0xEu: { /* MPY (unsigned 16x16 -> 32) */
            uint16_t sv = tms99000_read_word(cpu, resolve_ea(cpu, ts, s, false));
            uint16_t dv = tms99000_read_reg(cpu, d);
            uint32_t prod = (uint32_t)dv * (uint32_t)sv;
            tms99000_write_reg(cpu, d, (uint16_t)(prod >> 16));
            tms99000_write_reg(cpu, (uint8_t)((d + 1u) & 0x0Fu), (uint16_t)(prod & 0xFFFFu));
            return true;
        }
        case 0xFu: { /* DIV (unsigned 32/16 -> 16q, 16r) */
            uint16_t sv = tms99000_read_word(cpu, resolve_ea(cpu, ts, s, false));
            uint16_t hi = tms99000_read_reg(cpu, d);
            uint16_t lo = tms99000_read_reg(cpu, (uint8_t)((d + 1u) & 0x0Fu));
            if (sv == 0u || hi >= sv) {
                cpu->st |= TMS_ST_OV;
            } else {
                uint32_t num = ((uint32_t)hi << 16) | (uint32_t)lo;
                cpu->st &= (uint16_t)~TMS_ST_OV;
                tms99000_write_reg(cpu, d, (uint16_t)(num / sv));
                tms99000_write_reg(cpu, (uint8_t)((d + 1u) & 0x0Fu), (uint16_t)(num % sv));
            }
            return true;
        }
        }
    }

    /* ------------------------------------------------------------------
     * Format II: Jumps & Single-Bit CRU (top4 = 1)
     * ------------------------------------------------------------------ */
    if (top4 == 1u) {
        uint8_t sub = (uint8_t)((op >> 8) & 0x0Fu);
        int8_t disp = (int8_t)(op & 0xFFu);
        bool take = false;

        switch (sub) {
        case 0x0u: take = true; break; /* JMP */
        case 0x1u: take = ((cpu->st & (TMS_ST_AGT | TMS_ST_EQ)) == 0u); break; /* JLT */
        case 0x2u: take = ((cpu->st & TMS_ST_LGT) == 0u || (cpu->st & TMS_ST_EQ) != 0u); break; /* JLE */
        case 0x3u: take = ((cpu->st & TMS_ST_EQ) != 0u); break; /* JEQ */
        case 0x4u: take = ((cpu->st & (TMS_ST_LGT | TMS_ST_EQ)) != 0u); break; /* JHE */
        case 0x5u: take = ((cpu->st & TMS_ST_AGT) != 0u); break; /* JGT */
        case 0x6u: take = ((cpu->st & TMS_ST_EQ) == 0u); break; /* JNE */
        case 0x7u: take = ((cpu->st & TMS_ST_C) == 0u); break; /* JNC */
        case 0x8u: take = ((cpu->st & TMS_ST_C) != 0u); break; /* JOC */
        case 0x9u: take = ((cpu->st & TMS_ST_OV) == 0u); break; /* JNO */
        case 0xAu: take = ((cpu->st & (TMS_ST_LGT | TMS_ST_EQ)) == 0u); break; /* JL */
        case 0xBu: take = ((cpu->st & TMS_ST_LGT) != 0u && (cpu->st & TMS_ST_EQ) == 0u); break; /* JH */
        case 0xCu: take = ((cpu->st & TMS_ST_OP) != 0u); break; /* JOP */
        case 0xDu: /* SBO */
            if (!check_priv(cpu)) return true;
            cru_write_bit(cpu, (uint16_t)((tms99000_read_reg(cpu, 12u) >> 1) + disp), 1u);
            return true;
        case 0xEu: /* SBZ */
            if (!check_priv(cpu)) return true;
            cru_write_bit(cpu, (uint16_t)((tms99000_read_reg(cpu, 12u) >> 1) + disp), 0u);
            return true;
        case 0xFu: /* TB */
            if (!check_priv(cpu)) return true;
            if (cru_read_bit(cpu, (uint16_t)((tms99000_read_reg(cpu, 12u) >> 1) + disp))) {
                cpu->st |= TMS_ST_EQ;
            } else {
                cpu->st &= (uint16_t)~TMS_ST_EQ;
            }
            return true;
        }
        if (take) {
            cpu->pc = (uint16_t)(cpu->pc + (uint16_t)((uint16_t)(int16_t)disp << 1));
        }
        return true;
    }

    /* ------------------------------------------------------------------
     * top4 == 0: Shifts, Single-Operand, Immediate, Control, TMS99000 Ext
     * ------------------------------------------------------------------ */

    /* Shifts: 0x0800..0x0BFF */
    if ((op & 0xFC00u) == 0x0800u) {
        uint8_t sub = (uint8_t)((op >> 8) & 0x03u);
        uint8_t cnt = (uint8_t)((op >> 4) & 0x0Fu);
        uint8_t reg = (uint8_t)(op & 0x0Fu);
        if (cnt == 0u) {
            cnt = (uint8_t)(tms99000_read_reg(cpu, 0u) & 0x0Fu);
            if (cnt == 0u) cnt = 16u;
        }
        uint16_t val = tms99000_read_reg(cpu, reg);
        uint16_t carry = 0;
        bool ov = false;

        switch (sub) {
        case 0u: { /* SRA */
            int16_t sv = (int16_t)val;
            carry = (uint16_t)((val >> (cnt - 1u)) & 1u);
            val = (uint16_t)(sv >> cnt);
            break;
        }
        case 1u: /* SRL */
            carry = (uint16_t)((val >> (cnt - 1u)) & 1u);
            val = (cnt == 16u) ? 0u : (uint16_t)(val >> cnt);
            break;
        case 2u: /* SLA */
            for (uint8_t i = 0; i < cnt; i++) {
                uint16_t msb = (uint16_t)(val & 0x8000u);
                carry = (msb != 0u) ? 1u : 0u;
                val = (uint16_t)(val << 1);
                if ((val & 0x8000u) != msb) ov = true;
            }
            break;
        case 3u: /* SRC */
            carry = (uint16_t)((val >> (cnt - 1u)) & 1u);
            val = (cnt == 16u) ? val : (uint16_t)((val >> cnt) | (val << (16u - cnt)));
            break;
        }
        tms99000_write_reg(cpu, reg, val);
        set_result_word(cpu, val);
        cpu->st &= (uint16_t)~TMS_ST_C;
        if (carry) cpu->st |= TMS_ST_C;
        if (sub == 2u) {
            cpu->st &= (uint16_t)~TMS_ST_OV;
            if (ov) cpu->st |= TMS_ST_OV;
        }
        return true;
    }

    /* Single-Operand (Format VI): 0x0400..0x07FF */
    if ((op & 0xFC00u) == 0x0400u) {
        uint8_t sub = (uint8_t)((op >> 6) & 0x0Fu);
        uint8_t ts  = (uint8_t)((op >> 4) & 0x03u);
        uint8_t s   = (uint8_t)(op & 0x0Fu);
        uint16_t ea = resolve_ea(cpu, ts, s, false);

        switch (sub) {
        case 0x0u: /* BLWP */
            context_switch(cpu, tms99000_read_word(cpu, ea),
                           tms99000_read_word(cpu, (uint16_t)(ea + 2u)));
            return true;
        case 0x1u: /* B */
            cpu->pc = (uint16_t)(ea & 0xFFFEu);
            return true;
        case 0x2u: { /* X (Execute target opcode at EA) */
            if (depth >= 4u) {
                trigger_mid_trap(cpu, false);
                return true;
            }
            uint16_t target_op = tms99000_read_word(cpu, ea);
            return exec_opcode(cpu, target_op, (uint8_t)(depth + 1u));
        }
        case 0x3u: /* CLR */
            if ((cpu->lds_active || cpu->ldd_active) && cpu->ld_map_cb) {
                cpu->lds_active = false; cpu->ldd_active = false;
                cpu->ld_map_cb(cpu->mem_ctx, cpu->ld_map_addr, true);
                tms99000_write_word(cpu, ea, 0u);
                cpu->ld_map_cb(cpu->mem_ctx, 0u, false);
            } else {
                tms99000_write_word(cpu, ea, 0u);
            }
            return true;
        case 0x4u: { /* NEG */
            uint16_t v = tms99000_read_word(cpu, ea);
            uint16_t res = (uint16_t)(0u - v);
            tms99000_write_word(cpu, ea, res);
            set_result_word(cpu, res);
            cpu->st &= (uint16_t)~(TMS_ST_C | TMS_ST_OV);
            if (v == 0u) cpu->st |= TMS_ST_C;
            if (v == 0x8000u) cpu->st |= TMS_ST_OV;
            return true;
        }
        case 0x5u: { /* INV */
            uint16_t res = (uint16_t)~tms99000_read_word(cpu, ea);
            tms99000_write_word(cpu, ea, res);
            set_result_word(cpu, res);
            return true;
        }
        case 0x6u: { /* INC */
            uint16_t v = tms99000_read_word(cpu, ea);
            uint16_t res = (uint16_t)(v + 1u);
            tms99000_write_word(cpu, ea, res);
            set_result_word(cpu, res);
            cpu->st &= (uint16_t)~(TMS_ST_C | TMS_ST_OV);
            if (v == 0xFFFFu) cpu->st |= TMS_ST_C;
            if (v == 0x7FFFu) cpu->st |= TMS_ST_OV;
            return true;
        }
        case 0x7u: { /* INCT */
            uint16_t v = tms99000_read_word(cpu, ea);
            uint16_t res = (uint16_t)(v + 2u);
            tms99000_write_word(cpu, ea, res);
            set_result_word(cpu, res);
            cpu->st &= (uint16_t)~(TMS_ST_C | TMS_ST_OV);
            if (v >= 0xFFFEu) cpu->st |= TMS_ST_C;
            if (v == 0x7FFEu || v == 0x7FFFu) cpu->st |= TMS_ST_OV;
            return true;
        }
        case 0x8u: { /* DEC */
            uint16_t v = tms99000_read_word(cpu, ea);
            uint16_t res = (uint16_t)(v - 1u);
            tms99000_write_word(cpu, ea, res);
            set_result_word(cpu, res);
            cpu->st &= (uint16_t)~(TMS_ST_C | TMS_ST_OV);
            if (v != 0u) cpu->st |= TMS_ST_C;
            if (v == 0x8000u) cpu->st |= TMS_ST_OV;
            return true;
        }
        case 0x9u: { /* DECT */
            uint16_t v = tms99000_read_word(cpu, ea);
            uint16_t res = (uint16_t)(v - 2u);
            tms99000_write_word(cpu, ea, res);
            set_result_word(cpu, res);
            cpu->st &= (uint16_t)~(TMS_ST_C | TMS_ST_OV);
            if (v >= 2u) cpu->st |= TMS_ST_C;
            if (v == 0x8000u || v == 0x8001u) cpu->st |= TMS_ST_OV;
            return true;
        }
        case 0xAu: /* BL */
            tms99000_write_reg(cpu, 11u, cpu->pc);
            cpu->pc = (uint16_t)(ea & 0xFFFEu);
            return true;
        case 0xBu: { /* SWPB */
            uint16_t v = tms99000_read_word(cpu, ea);
            tms99000_write_word(cpu, ea, (uint16_t)((v >> 8) | (v << 8)));
            return true;
        }
        case 0xCu: /* SETO */
            tms99000_write_word(cpu, ea, 0xFFFFu);
            return true;
        case 0xDu: { /* ABS */
            uint16_t v = tms99000_read_word(cpu, ea);
            uint16_t res = ((int16_t)v < 0) ? (uint16_t)(0u - v) : v;
            tms99000_write_word(cpu, ea, res);
            set_compare_word(cpu, v, 0u);
            cpu->st &= (uint16_t)~(TMS_ST_C | TMS_ST_OV);
            if (v == 0x8000u) cpu->st |= TMS_ST_OV;
            return true;
        }
        case 0xEu: /* LDS (TMS99000 privileged) */
            if (!check_priv(cpu)) return true;
            cpu->lds_active = true;
            cpu->ld_map_addr = ea;
            return true;
        case 0xFu: /* LDD (TMS99000 privileged) */
            if (!check_priv(cpu)) return true;
            cpu->ldd_active = true;
            cpu->ld_map_addr = ea;
            return true;
        }
    }

    /* Immediate & Control (Format VII / VIII): 0x0200..0x03FF */
    if ((op & 0xFE00u) == 0x0200u) {
        uint8_t sub = (uint8_t)((op >> 5) & 0x0Fu);
        uint8_t reg = (uint8_t)(op & 0x0Fu);

        switch (sub) {
        case 0x0u: { /* LI */
            uint16_t imm = fetch_word(cpu);
            tms99000_write_reg(cpu, reg, imm);
            set_result_word(cpu, imm);
            return true;
        }
        case 0x1u: { /* AI */
            uint16_t imm = fetch_word(cpu);
            uint16_t dv = tms99000_read_reg(cpu, reg);
            uint32_t sum = (uint32_t)dv + (uint32_t)imm;
            uint16_t res = (uint16_t)sum;
            tms99000_write_reg(cpu, reg, res);
            set_result_word(cpu, res);
            cpu->st &= (uint16_t)~(TMS_ST_C | TMS_ST_OV);
            if (sum > 0xFFFFu) cpu->st |= TMS_ST_C;
            if (((~(dv ^ imm)) & (dv ^ res) & 0x8000u) != 0u) cpu->st |= TMS_ST_OV;
            return true;
        }
        case 0x2u: { /* ANDI */
            uint16_t imm = fetch_word(cpu);
            uint16_t res = (uint16_t)(tms99000_read_reg(cpu, reg) & imm);
            tms99000_write_reg(cpu, reg, res);
            set_result_word(cpu, res);
            return true;
        }
        case 0x3u: { /* ORI */
            uint16_t imm = fetch_word(cpu);
            uint16_t res = (uint16_t)(tms99000_read_reg(cpu, reg) | imm);
            tms99000_write_reg(cpu, reg, res);
            set_result_word(cpu, res);
            return true;
        }
        case 0x4u: { /* CI */
            uint16_t imm = fetch_word(cpu);
            set_compare_word(cpu, tms99000_read_reg(cpu, reg), imm);
            return true;
        }
        case 0x5u: /* STWP */
            tms99000_write_reg(cpu, reg, cpu->wp);
            return true;
        case 0x6u: /* STST */
            tms99000_write_reg(cpu, reg, cpu->st);
            return true;
        case 0x7u: /* LWPI */
            cpu->wp = (uint16_t)(fetch_word(cpu) & 0xFFFEu);
            return true;
        case 0x8u: /* LIMI (Privileged on TMS99000) */
            if (!check_priv(cpu)) return true;
            cpu->st = (uint16_t)((cpu->st & ~TMS_ST_IM_MASK) | (fetch_word(cpu) & TMS_ST_IM_MASK));
            return true;
        case 0x9u: { /* LMF Rn, M (Load Map File, Privileged on TI-990/10 & TMS99000) */
            if (!check_priv(cpu)) return true;
            uint8_t mf = (uint8_t)((op >> 4) & 0x01u);
            uint16_t base = tms99000_read_reg(cpu, reg);
            if (cpu->lmf_cb) {
                cpu->lmf_cb(cpu->mem_ctx, mf, base);
            }
            return true;
        }
        case 0xAu: /* IDLE (Privileged) */
            if (!check_priv(cpu)) return true;
            cpu->idle = true;
            return true;
        case 0xBu: /* RSET (Privileged) */
            if (!check_priv(cpu)) return true;
            cpu->st &= (uint16_t)~TMS_ST_IM_MASK;
            return true;
        case 0xCu: { /* RTWP */
            uint16_t new_wp = (uint16_t)(tms99000_read_reg(cpu, 13u) & 0xFFFEu);
            uint16_t new_pc = (uint16_t)(tms99000_read_reg(cpu, 14u) & 0xFFFEu);
            uint16_t new_st = tms99000_read_reg(cpu, 15u);
            cpu->wp = new_wp;
            cpu->pc = new_pc;
            cpu->st = new_st;
            return true;
        }
        case 0xDu: /* CKON (Privileged) */
            if (!check_priv(cpu)) return true;
            if (cpu->ckon_cb) cpu->ckon_cb(cpu->ckon_ctx, true);
            return true;
        case 0xEu: /* CKOF (Privileged) */
            if (!check_priv(cpu)) return true;
            if (cpu->ckon_cb) cpu->ckon_cb(cpu->ckon_ctx, false);
            return true;
        case 0xFu: /* LREX (Privileged) */
            if (!check_priv(cpu)) return true;
            return true;
        }
    }

    /* ------------------------------------------------------------------
     * TMS99000 Extended Instructions (0x0000..0x01FF)
     * ------------------------------------------------------------------ */

    /* BIND (0x0140..0x017F): Branch Indirect */
    if ((op & 0xFFC0u) == 0x0140u) {
        uint16_t ea = resolve_ea(cpu, (uint8_t)((op >> 4) & 0x03u), (uint8_t)(op & 0x0Fu), false);
        cpu->pc = (uint16_t)(tms99000_read_word(cpu, ea) & 0xFFFEu);
        return true;
    }

    /* DIVS (0x0180..0x01BF): Signed 32/16 Divide (R0:R1 / src -> R0=q, R1=r) */
    if ((op & 0xFFC0u) == 0x0180u) {
        int16_t sv = (int16_t)tms99000_read_word(cpu, resolve_ea(cpu, (uint8_t)((op >> 4) & 0x03u), (uint8_t)(op & 0x0Fu), false));
        int32_t num = (int32_t)(((uint32_t)tms99000_read_reg(cpu, 0u) << 16) | (uint32_t)tms99000_read_reg(cpu, 1u));
        if (sv == 0 || (num == INT32_MIN && sv == -1)) {
            cpu->st |= TMS_ST_OV;
        } else {
            int32_t q = num / sv;
            int32_t r = num % sv;
            if (q < -32768 || q > 32767) {
                cpu->st |= TMS_ST_OV;
            } else {
                cpu->st &= (uint16_t)~TMS_ST_OV;
                tms99000_write_reg(cpu, 0u, (uint16_t)(int16_t)q);
                tms99000_write_reg(cpu, 1u, (uint16_t)(int16_t)r);
                set_result_word(cpu, (uint16_t)(int16_t)q);
            }
        }
        return true;
    }

    /* MPYS (0x01C0..0x01FF): Signed 16x16 Multiply (R0 * src -> R0:R1) */
    if ((op & 0xFFC0u) == 0x01C0u) {
        int16_t sv = (int16_t)tms99000_read_word(cpu, resolve_ea(cpu, (uint8_t)((op >> 4) & 0x03u), (uint8_t)(op & 0x0Fu), false));
        int16_t r0 = (int16_t)tms99000_read_reg(cpu, 0u);
        int32_t prod = (int32_t)r0 * (int32_t)sv;
        tms99000_write_reg(cpu, 0u, (uint16_t)((uint32_t)prod >> 16));
        tms99000_write_reg(cpu, 1u, (uint16_t)((uint32_t)prod & 0xFFFFu));
        set_result_word(cpu, (uint16_t)((uint32_t)prod >> 16));
        if (prod != 0) cpu->st &= (uint16_t)~TMS_ST_EQ;
        return true;
    }

    /* LST (0x0080..0x008F): Load Status Register from Rn */
    if ((op & 0xFFF0u) == 0x0080u) {
        uint16_t val = tms99000_read_reg(cpu, (uint8_t)(op & 0x0Fu));
        if (cpu->st & TMS_ST_PRV) {
            /* User mode cannot clear PRV or modify IM/MF */
            cpu->st = (uint16_t)((cpu->st & (TMS_ST_PRV | TMS_ST_MF | TMS_ST_IM_MASK)) |
                                 (val & ~(TMS_ST_PRV | TMS_ST_MF | TMS_ST_IM_MASK)));
        } else {
            cpu->st = val;
        }
        return true;
    }

    /* LWP (0x0090..0x009F): Load Workspace Pointer from Rn */
    if ((op & 0xFFF0u) == 0x0090u) {
        cpu->wp = (uint16_t)(tms99000_read_reg(cpu, (uint8_t)(op & 0x0Fu)) & 0xFFFEu);
        return true;
    }

    /* BLSK (0x00B0..0x00BF): Branch Immediate and Push Link to Stack (Rn) */
    if ((op & 0xFFF0u) == 0x00B0u) {
        uint8_t reg = (uint8_t)(op & 0x0Fu);
        uint16_t target = fetch_word(cpu);
        uint16_t sp = (uint16_t)(tms99000_read_reg(cpu, reg) - 2u);
        tms99000_write_reg(cpu, reg, sp);
        tms99000_write_word(cpu, sp, cpu->pc);
        cpu->pc = (uint16_t)(target & 0xFFFEu);
        return true;
    }

    /* Unimplemented opcode -> MID (Macro Instruction Detect) Trap */
    trigger_mid_trap(cpu, false);
    return true;
}
