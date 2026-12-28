#ifndef TI990_SD_H
#define TI990_SD_H

#include <stdint.h>
#include <stdbool.h>
#include "ti990_ds10.h"

/*
 * RP2040 SPI0 MicroSD Card Driver for TI-990 DS10 Disk Mapping
 *
 * Default Wiring (Arduino 6-pin MicroSD Module -> Raspberry Pi Pico):
 *   VCC  -> VBUS (5V, Pin 40)   [module has onboard 3.3V LDO]
 *   GND  -> GND  (Pin 23 / 38)
 *   MISO -> GP16 (SPI0 RX,  Pin 21)
 *   CS   -> GP17 (SPI0 CSn, Pin 22)
 *   SCK  -> GP18 (SPI0 SCK, Pin 24)
 *   MOSI -> GP19 (SPI0 TX,  Pin 25)
 *
 * Sector Mapping:
 *   Each 512-byte SD block holds 2 x 256-byte TI-990 DS10 sectors:
 *     SD block = ds10_lba >> 1
 *     offset   = (ds10_lba & 1) ? 256 : 0
 *   (A raw 5 MB / 10 MB DS10 image written with `dd` to sector 0 of the SD card
 *    maps 1:1 with zero filesystem overhead.)
 */

#define TI990_SD_PIN_MISO  16u
#define TI990_SD_PIN_CS    17u
#define TI990_SD_PIN_SCK   18u
#define TI990_SD_PIN_MOSI  19u

typedef struct ti990_sd {
    bool     initialized;
    bool     sdhc;
    uint8_t *blk_buf; /* Lazy heap-allocated 512-byte buffer for raw DS10 I/O */
} ti990_sd_t;

bool ti990_sd_init(ti990_sd_t *sd);
void ti990_sd_deinit(ti990_sd_t *sd);
uint32_t ti990_sd_set_baud_mhz(uint32_t mhz);
bool ti990_sd_read_block512(const ti990_sd_t *sd, uint32_t block, uint8_t buf[512]);
bool ti990_sd_write_block512(const ti990_sd_t *sd, uint32_t block, const uint8_t buf[512]);

/* Raw 512-byte block callbacks (for exFAT layer) */
bool ti990_sd_blk_read(void *ctx, uint32_t lba512, uint8_t buf[512]);
bool ti990_sd_blk_write(void *ctx, uint32_t lba512, const uint8_t buf[512]);

/* DS10 256-byte sector callbacks backed by raw MicroSD */
bool ti990_sd_ds10_read(void *ctx, uint8_t unit, uint32_t lba, uint8_t out[DS10_SECTOR_SIZE]);
bool ti990_sd_ds10_write(void *ctx, uint8_t unit, uint32_t lba, const uint8_t in[DS10_SECTOR_SIZE]);

#endif /* TI990_SD_H */
