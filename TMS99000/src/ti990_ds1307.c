#include "ti990_ds1307.h"

#ifdef PICO_ON_DEVICE
#include "pico/stdlib.h"
#include "hardware/i2c.h"

static uint8_t bcd_to_bin(uint8_t v) {
    return (uint8_t)(((v >> 4) * 10u) + (v & 0x0Fu));
}

static uint8_t bin_to_bcd(uint8_t v) {
    return (uint8_t)(((v / 10u) << 4) | (v % 10u));
}

bool ti990_ds1307_init(void) {
    i2c_init(i2c1, 100u * 1000u);
    gpio_set_function(TI990_DS1307_PIN_SDA, GPIO_FUNC_I2C);
    gpio_set_function(TI990_DS1307_PIN_SCL, GPIO_FUNC_I2C);
    gpio_pull_up(TI990_DS1307_PIN_SDA);
    gpio_pull_up(TI990_DS1307_PIN_SCL);

    uint8_t reg = 0x00u;
    uint8_t sec = 0x00u;
    int wr = i2c_write_timeout_us(i2c1, TI990_DS1307_I2C_ADDR, &reg, 1, true, 5000);
    if (wr != 1) return false;
    int rd = i2c_read_timeout_us(i2c1, TI990_DS1307_I2C_ADDR, &sec, 1, false, 5000);
    if (rd != 1) return false;

    /* Clear Clock Halt (CH, bit 7 of reg 0x00) if oscillator was stopped */
    if (sec & 0x80u) {
        uint8_t buf[2] = { 0x00u, (uint8_t)(sec & 0x7Fu) };
        (void)i2c_write_timeout_us(i2c1, TI990_DS1307_I2C_ADDR, buf, 2, false, 5000);
    }
    return true;
}

bool ti990_ds1307_read(ti990_datetime_t *dt) {
    if (!dt) return false;
    uint8_t reg = 0x00u;
    uint8_t raw[7];
    if (i2c_write_timeout_us(i2c1, TI990_DS1307_I2C_ADDR, &reg, 1, true, 5000) != 1) {
        return false;
    }
    if (i2c_read_timeout_us(i2c1, TI990_DS1307_I2C_ADDR, raw, 7, false, 5000) != 7) {
        return false;
    }
    dt->sec   = bcd_to_bin((uint8_t)(raw[0] & 0x7Fu));
    dt->min   = bcd_to_bin((uint8_t)(raw[1] & 0x7Fu));
    if (raw[2] & 0x40u) {
        /* 12-hour mode */
        uint8_t h = bcd_to_bin((uint8_t)(raw[2] & 0x1Fu));
        if (raw[2] & 0x20u) {
            dt->hour = (h == 12u) ? 12u : (uint8_t)(h + 12u);
        } else {
            dt->hour = (h == 12u) ? 0u : h;
        }
    } else {
        dt->hour = bcd_to_bin((uint8_t)(raw[2] & 0x3Fu));
    }
    dt->dow   = bcd_to_bin((uint8_t)(raw[3] & 0x07u));
    dt->day   = bcd_to_bin((uint8_t)(raw[4] & 0x3Fu));
    dt->month = bcd_to_bin((uint8_t)(raw[5] & 0x1Fu));
    dt->year  = (uint16_t)(2000u + bcd_to_bin(raw[6]));
    return true;
}

bool ti990_ds1307_write(const ti990_datetime_t *dt) {
    if (!dt) return false;
    uint8_t buf[8];
    buf[0] = 0x00u;
    buf[1] = (uint8_t)(bin_to_bcd((uint8_t)(dt->sec % 60u)) & 0x7Fu); /* CH=0 */
    buf[2] = bin_to_bcd((uint8_t)(dt->min % 60u));
    buf[3] = bin_to_bcd((uint8_t)(dt->hour % 24u));                   /* 24h mode */
    buf[4] = bin_to_bcd((uint8_t)((dt->dow >= 1u && dt->dow <= 7u) ? dt->dow : 1u));
    buf[5] = bin_to_bcd((uint8_t)((dt->day >= 1u && dt->day <= 31u) ? dt->day : 1u));
    buf[6] = bin_to_bcd((uint8_t)((dt->month >= 1u && dt->month <= 12u) ? dt->month : 1u));
    uint16_t y = (dt->year >= 2000u) ? (uint16_t)(dt->year - 2000u) : 0u;
    buf[7] = bin_to_bcd((uint8_t)(y % 100u));
    return i2c_write_timeout_us(i2c1, TI990_DS1307_I2C_ADDR, buf, 8, false, 5000) == 8;
}
#else
bool ti990_ds1307_init(void) { return false; }
bool ti990_ds1307_read(ti990_datetime_t *dt) { (void)dt; return false; }
bool ti990_ds1307_write(const ti990_datetime_t *dt) { (void)dt; return false; }
#endif
