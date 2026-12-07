#ifndef TI990_RGB_H
#define TI990_RGB_H

#include <stdbool.h>

/*
 * YD-RP2040 Onboard WS2812 RGB LED (GP23) Status Signaling:
 *   GREEN : Pager MicroSD RD/WR active
 *   RED   : MID (Illegal Opcode / Privilege) trap latched (cleared on boot)
 *   BLUE  : 120 Hz RTC heartbeat (toggled every 60 ticks = 0.5 s)
 */

#define TI990_RGB_PIN  23u

void ti990_rgb_init(void);
void ti990_rgb_set_red(bool on);
void ti990_rgb_set_green(bool on);
void ti990_rgb_toggle_blue(void);

#endif /* TI990_RGB_H */
