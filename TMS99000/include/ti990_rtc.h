#ifndef TI990_RTC_H
#define TI990_RTC_H

#include <stdint.h>
#include <stdbool.h>
#include "tms99000.h"

/*
 * TI-990 Line-Frequency Real-Time Clock (120 Hz, IRQ Level 5)
 */

#define TI990_RTC_IRQ_LEVEL  5u
#define TI990_RTC_MIN_INSTRS 4000u  /* Min CPU instructions between RTC IRQs (prevents SD-stall flooding) */

typedef struct ti990_rtc {
    bool          enabled;
    volatile bool tick_pending;
    uint32_t      ticks;
    uint32_t      min_instrs;
    uint64_t      last_irq_instr;
} ti990_rtc_t;

void ti990_rtc_init(ti990_rtc_t *rtc);
void ti990_rtc_enable(ti990_rtc_t *rtc, bool enable);
void ti990_rtc_tick(ti990_rtc_t *rtc, tms99000_cpu_t *cpu);
void ti990_rtc_service(ti990_rtc_t *rtc, tms99000_cpu_t *cpu);

#endif /* TI990_RTC_H */
