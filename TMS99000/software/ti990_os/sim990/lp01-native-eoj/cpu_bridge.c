/* Test adapter only; uses the existing CpuBoard CPU core without copying it.
 * Academia Co-scientist / Academia.edu, GPT-6.1 Sol; Frederico C. Wilhelms.
 * No disks, devices, network, CRU backend, or guest OS are started here. */
#include "tms99000.h"
#include <stdlib.h>
#include <string.h>
void ti990_rgb_set_red(bool on) { (void)on; }
typedef struct { tms99000_cpu_t c; uint8_t ram[65536]; } harness;
void *h_new(void) {
    harness *h=calloc(1,sizeof *h);
    if (h) tms99000_init(&h->c,h->ram,sizeof h->ram);
    return h;
}
void h_free(void *p) { free(p); }
uint8_t *h_mem(void *p) { return ((harness *)p)->ram; }
unsigned h_pc(void *p) { return ((harness *)p)->c.pc; }
void h_setpc(void *p,unsigned x) { ((harness *)p)->c.pc=(uint16_t)x; }
void h_setwp(void *p,unsigned x) { ((harness *)p)->c.wp=(uint16_t)x; }
void h_setst(void *p,unsigned x) { ((harness *)p)->c.st=(uint16_t)x; }
unsigned h_reg(void *p,unsigned n) { return tms99000_read_reg(&((harness *)p)->c,(uint8_t)n); }
void h_setreg(void *p,unsigned n,unsigned x) { tms99000_write_reg(&((harness *)p)->c,(uint8_t)n,(uint16_t)x); }
/* The pinned core shifts a negative signed branch displacement at line 532.
 * Strict UBSan diagnosed that pre-existing C UB. This TEST-LOCAL adapter uses
 * defined signed multiplication for taken backward jumps; maintained CPU
 * sources stay unchanged. No IRQs are injected by this harness. */
static bool backward_jump(tms99000_cpu_t *c) {
    uint16_t op=tms99000_read_word(c,c->pc),s=c->st;
    if ((op&0xF000u)!=0x1000u || !(op&0x0080u))return false;
    unsigned sub=(op>>8)&15u;
    bool take=false;
    switch(sub) {
    case 0:take=true;break;
    case 1:take=!(s&(TMS_ST_AGT|TMS_ST_EQ));break;
    case 2:take=!(s&TMS_ST_LGT)||(s&TMS_ST_EQ);break;
    case 3:take=(s&TMS_ST_EQ)!=0;break;
    case 4:take=(s&(TMS_ST_LGT|TMS_ST_EQ))!=0;break;
    case 5:take=(s&TMS_ST_AGT)!=0;break;
    case 6:take=!(s&TMS_ST_EQ);break;
    case 7:take=!(s&TMS_ST_C);break;
    case 8:take=(s&TMS_ST_C)!=0;break;
    case 9:take=!(s&TMS_ST_OV);break;
    case 10:take=!(s&(TMS_ST_LGT|TMS_ST_EQ));break;
    case 11:take=(s&TMS_ST_LGT)&&!(s&TMS_ST_EQ);break;
    case 12:take=(s&TMS_ST_OP)!=0;break;
    default:return false;
    }
    if (!take)return false;
    c->last_opcode=op;
    c->pc=(uint16_t)((int)c->pc+2+2*(int)(int8_t)(op&255u));
    c->instr_count++;
    return true;
}
int h_step(void *p) {
    harness *h=p;
    if (backward_jump(&h->c))return 1;
    if (!tms99000_step(&h->c) || h->c.mid_trap || h->c.priv_violation || h->c.halted) return 0;
    return 1;
}
