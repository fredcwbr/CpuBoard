#ifndef TI990_MEMSTAT_H
#define TI990_MEMSTAT_H

#include <stdint.h>
#include <stdbool.h>

/*
 * RP2040 Runtime Stack & Heap High-Water-Mark (HWM) Measurement Probe
 *
 * On RP2040 (PICO_ON_DEVICE):
 *   - Paints unused core0 SCRATCH_Y stack (__StackOneTop..SP-64) with 0xA5A55A5A
 *     at early startup so ti990_memstat_sample() measures the exact runtime
 *     stack peak (HWM) out of the 4,096-byte SCRATCH_Y bank.
 *   - Reports live heap allocation (uordblks), peak sbrk arena (heap HWM), and
 *     total linker heap capacity (__HeapLimit - __end__).
 *
 * On host builds: provides a portable zero-overhead stub.
 */

typedef struct ti990_memstat {
    bool     on_device;
    uint32_t stack_total_bytes;   /* SCRATCH_Y core0 stack bank (4096 B on RP2040) */
    uint32_t stack_cur_bytes;     /* Current SP depth from __StackTop */
    uint32_t stack_hwm_bytes;     /* Measured peak stack depth via watermark scan */
    uint32_t heap_total_bytes;    /* __HeapLimit - __end__ */
    uint32_t heap_arena_bytes;    /* sbrk'd heap arena (heap HWM) */
    uint32_t heap_used_bytes;     /* Currently allocated (mallinfo.uordblks) */
    uint32_t heap_free_bytes;     /* Free inside arena + unallocated above arena */
} ti990_memstat_t;

void ti990_memstat_init(void);
void ti990_memstat_sample(ti990_memstat_t *out);
void ti990_memstat_print(void);

#endif /* TI990_MEMSTAT_H */
