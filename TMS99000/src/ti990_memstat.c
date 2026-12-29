#include "ti990_memstat.h"
#include <stdio.h>
#include <string.h>

#ifdef PICO_ON_DEVICE
#include <malloc.h>

#define TI990_STACK_SENTINEL 0xA5A55A5Au
#define TI990_STACK_GUARD    64u

extern uint32_t __StackOneTop; /* 0x20041000: bottom of SCRATCH_Y core0 stack */
extern uint32_t __StackTop;    /* 0x20042000: top of SCRATCH_Y core0 stack */
extern uint8_t  __end__;       /* Start of heap after .bss */
extern uint8_t  __HeapLimit;   /* 0x20040000: top of main RAM */

static bool g_memstat_painted = false;

static inline uintptr_t read_sp(void) {
    uintptr_t sp;
    __asm__ volatile ("mov %0, sp" : "=r" (sp));
    return sp;
}

void ti990_memstat_init(void) {
    uintptr_t bottom = (uintptr_t)&__StackOneTop;
    uintptr_t sp = read_sp();
    if (sp > bottom + TI990_STACK_GUARD) {
        uintptr_t limit = (sp - TI990_STACK_GUARD) & ~(uintptr_t)3u;
        for (volatile uint32_t *p = (volatile uint32_t *)bottom;
             (uintptr_t)p < limit; p++) {
            *p = TI990_STACK_SENTINEL;
        }
        g_memstat_painted = true;
    }
}

void ti990_memstat_sample(ti990_memstat_t *out) {
    if (!out) return;
    memset(out, 0, sizeof(*out));
    out->on_device = true;

    uintptr_t bottom = (uintptr_t)&__StackOneTop;
    uintptr_t top = (uintptr_t)&__StackTop;
    uintptr_t sp = read_sp();

    out->stack_total_bytes = (top > bottom) ? (uint32_t)(top - bottom) : 0u;
    out->stack_cur_bytes = (top > sp) ? (uint32_t)(top - sp) : out->stack_total_bytes;

    if (g_memstat_painted && top > bottom) {
        const volatile uint32_t *p = (const volatile uint32_t *)bottom;
        const volatile uint32_t *end = (const volatile uint32_t *)top;
        while (p < end && *p == TI990_STACK_SENTINEL) {
            p++;
        }
        uintptr_t lowest_touched = (uintptr_t)p;
        out->stack_hwm_bytes = (top > lowest_touched) ? (uint32_t)(top - lowest_touched) : 0u;
        if (out->stack_hwm_bytes < out->stack_cur_bytes) {
            out->stack_hwm_bytes = out->stack_cur_bytes;
        }
    } else {
        out->stack_hwm_bytes = out->stack_cur_bytes;
    }

    uintptr_t h_start = (uintptr_t)&__end__;
    uintptr_t h_end = (uintptr_t)&__HeapLimit;
    out->heap_total_bytes = (h_end > h_start) ? (uint32_t)(h_end - h_start) : 0u;

    struct mallinfo mi = mallinfo();
    out->heap_arena_bytes = (mi.arena > 0) ? (uint32_t)mi.arena : 0u;
    out->heap_used_bytes = (mi.uordblks > 0) ? (uint32_t)mi.uordblks : 0u;
    out->heap_free_bytes = (out->heap_total_bytes > out->heap_used_bytes)
        ? (out->heap_total_bytes - out->heap_used_bytes) : 0u;
}

void ti990_memstat_print(void) {
    ti990_memstat_t st;
    ti990_memstat_sample(&st);
    printf("  MEM : Stack cur=%lu / HWM=%lu / %lu B (SCRATCH_Y) | Heap live=%lu / arena=%lu / ceiling=%lu B (not heap live-HWM)\r\n",
           (unsigned long)st.stack_cur_bytes,
           (unsigned long)st.stack_hwm_bytes,
           (unsigned long)st.stack_total_bytes,
           (unsigned long)st.heap_used_bytes,
           (unsigned long)st.heap_arena_bytes,
           (unsigned long)st.heap_total_bytes);
}
#else
void ti990_memstat_init(void) {
}

void ti990_memstat_sample(ti990_memstat_t *out) {
    if (!out) return;
    memset(out, 0, sizeof(*out));
    out->on_device = false;
}

void ti990_memstat_print(void) {
    printf("  MEM : host build (RP2040 stack/heap HWM probe active on PICO_ON_DEVICE)\r\n");
}
#endif
