#ifndef TI990_DS1307_H
#define TI990_DS1307_H

#include <stdint.h>
#include <stdbool.h>

/*
 * HW-111 (DS1307) I2C Real-Time Clock Driver for RP2040
 *   Bus : I2C1 @ 100 kHz
 *   SDA : GP26
 *   SCL : GP27
 *   Addr: 0x68 (7-bit)
 */

#define TI990_DS1307_I2C_ADDR  0x68u
#define TI990_DS1307_PIN_SDA   26u
#define TI990_DS1307_PIN_SCL   27u

typedef struct ti990_datetime {
    uint16_t year;   /* 2000..2099 */
    uint8_t  month;  /* 1..12 */
    uint8_t  day;    /* 1..31 */
    uint8_t  dow;    /* 1..7 */
    uint8_t  hour;   /* 0..23 */
    uint8_t  min;    /* 0..59 */
    uint8_t  sec;    /* 0..59 */
} ti990_datetime_t;

bool ti990_ds1307_init(void);
bool ti990_ds1307_read(ti990_datetime_t *dt);
bool ti990_ds1307_write(const ti990_datetime_t *dt);

#endif /* TI990_DS1307_H */
