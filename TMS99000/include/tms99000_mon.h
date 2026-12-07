#ifndef TMS99000_MON_H
#define TMS99000_MON_H

#include "tms99000.h"
#include "ti990_ds10.h"
#include "ti990_exfat.h"
#include "ti990_mux.h"
#include "ti990_rtc.h"
#include "ti990_pager.h"

/*
 * Interactive Hex Monitor for TMS99000 (Host & RP2040 USB/UART).
 */
void tms99000_mon_attach_storage(ti990_ds10_t *ds10, ti990_exfat_t *exfat);
void tms99000_mon_attach_mux(ti990_mux_t *mux);
void tms99000_mon_attach_rtc(ti990_rtc_t *rtc);
void tms99000_mon_attach_pager(ti990_pager_t *pager);
void tms99000_mon_print_regs(tms99000_cpu_t *cpu);
void tms99000_mon_load_demo(tms99000_cpu_t *cpu);
void tms99000_mon_run(tms99000_cpu_t *cpu);

#endif /* TMS99000_MON_H */
