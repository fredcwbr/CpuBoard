#include "ti990_rtc.h"
#include "ti990_rgb.h"

void ti990_rtc_init(ti990_rtc_t *rtc) {
    rtc->enabled = false;
    rtc->tick_pending = false;
    rtc->ticks = 0u;
    rtc->min_instrs = TI990_RTC_MIN_INSTRS;
    rtc->last_irq_instr = 0u;
}

void ti990_rtc_enable(ti990_rtc_t *rtc, bool enable) {
    rtc->enabled = enable;
}

void ti990_rtc_tick(ti990_rtc_t *rtc, tms99000_cpu_t *cpu) {
    rtc->ticks++;
    if ((rtc->ticks % 60u) == 0u) {
        ti990_rgb_toggle_blue();
    }
    if (rtc->enabled && cpu) {
        tms99000_set_irq(cpu, TI990_RTC_IRQ_LEVEL, true);
    }
}

void ti990_rtc_service(ti990_rtc_t *rtc, tms99000_cpu_t *cpu) {
    if (!rtc || !rtc->tick_pending) return;
    if (cpu && !cpu->idle && rtc->min_instrs > 0u &&
        cpu->instr_count >= rtc->last_irq_instr &&
        (cpu->instr_count - rtc->last_irq_instr) < rtc->min_instrs) {
        return; /* Defer IRQ until at least min_instrs have executed */
    }
    rtc->tick_pending = false;
    if (cpu) rtc->last_irq_instr = cpu->instr_count;
    ti990_rtc_tick(rtc, cpu);
}
