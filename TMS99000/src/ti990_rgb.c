#include "ti990_rgb.h"
#include <stdint.h>

#ifdef PICO_ON_DEVICE
#include "pico/stdlib.h"
#include "hardware/sync.h"

static bool rgb_r = false;
static bool rgb_g = false;
static bool rgb_b = false;

/* ~0.4us / ~0.8us WS2812 bit timing at 125 MHz RP2040 clock */
static inline void ws2812_delay(uint32_t n) {
    while (n--) {
        __asm volatile ("nop");
    }
}

static void ws2812_push(uint8_t g, uint8_t r, uint8_t b) {
    uint32_t grb = ((uint32_t)g << 16) | ((uint32_t)r << 8) | (uint32_t)b;
    uint32_t irq = save_and_disable_interrupts();
    for (int i = 23; i >= 0; i--) {
        if ((grb >> i) & 1u) {
            gpio_put(TI990_RGB_PIN, 1);
            ws2812_delay(18);
            gpio_put(TI990_RGB_PIN, 0);
            ws2812_delay(8);
        } else {
            gpio_put(TI990_RGB_PIN, 1);
            ws2812_delay(7);
            gpio_put(TI990_RGB_PIN, 0);
            ws2812_delay(18);
        }
    }
    restore_interrupts(irq);
}

static void rgb_update(void) {
    /* Moderate brightness (0x18) so combined R/G/B colors are clear and comfortable */
    ws2812_push(rgb_g ? 0x18u : 0x00u,
                rgb_r ? 0x18u : 0x00u,
                rgb_b ? 0x18u : 0x00u);
}

void ti990_rgb_init(void) {
    gpio_init(TI990_RGB_PIN);
    gpio_set_dir(TI990_RGB_PIN, GPIO_OUT);
    gpio_put(TI990_RGB_PIN, 0);
    rgb_r = rgb_g = rgb_b = false;
    rgb_update();
}

void ti990_rgb_set_red(bool on) {
    if (rgb_r != on) {
        rgb_r = on;
        rgb_update();
    }
}

void ti990_rgb_set_green(bool on) {
    if (rgb_g != on) {
        rgb_g = on;
        rgb_update();
    }
}

void ti990_rgb_toggle_blue(void) {
    rgb_b = !rgb_b;
    rgb_update();
}
#else
void ti990_rgb_init(void) {}
void ti990_rgb_set_red(bool on) { (void)on; }
void ti990_rgb_set_green(bool on) { (void)on; }
void ti990_rgb_toggle_blue(void) {}
#endif
