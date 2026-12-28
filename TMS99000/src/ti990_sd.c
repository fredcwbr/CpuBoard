#include "ti990_sd.h"
#include "pico/stdlib.h"
#include "hardware/spi.h"
#include <stdlib.h>
#include <string.h>
#include <stdio.h>

#define SD_SPI spi0

static inline void cs_select(void)   { gpio_put(TI990_SD_PIN_CS, 0); }
static inline void cs_deselect(void) { gpio_put(TI990_SD_PIN_CS, 1); }

static uint8_t spi_xfer(uint8_t tx) {
    uint8_t rx = 0xFFu;
    spi_write_read_blocking(SD_SPI, &tx, &rx, 1);
    return rx;
}

static bool wait_ready(uint32_t timeout_ms) {
    absolute_time_t deadline = make_timeout_time_ms(timeout_ms);
    while (!time_reached(deadline)) {
        if (spi_xfer(0xFFu) == 0xFFu) return true;
    }
    return false;
}

static uint8_t send_cmd(uint8_t cmd, uint32_t arg, uint8_t crc) {
    cs_deselect();
    spi_xfer(0xFFu);
    cs_select();
    if (!wait_ready(100)) {
        cs_deselect();
        return 0xFFu;
    }

    uint8_t pkt[6] = {
        (uint8_t)(0x40u | cmd),
        (uint8_t)(arg >> 24),
        (uint8_t)(arg >> 16),
        (uint8_t)(arg >> 8),
        (uint8_t)(arg & 0xFFu),
        crc
    };
    spi_write_blocking(SD_SPI, pkt, 6);

    uint8_t r = 0xFFu;
    for (int i = 0; i < 16; i++) {
        r = spi_xfer(0xFFu);
        if ((r & 0x80u) == 0u) break;
    }
    return r;
}

bool ti990_sd_init(ti990_sd_t *sd) {
    memset(sd, 0, sizeof(*sd));

    spi_init(SD_SPI, 400 * 1000); /* 400 kHz for SD init */
    gpio_set_function(TI990_SD_PIN_MISO, GPIO_FUNC_SPI);
    gpio_set_function(TI990_SD_PIN_SCK,  GPIO_FUNC_SPI);
    gpio_set_function(TI990_SD_PIN_MOSI, GPIO_FUNC_SPI);
    gpio_pull_up(TI990_SD_PIN_MISO);

    gpio_init(TI990_SD_PIN_CS);
    gpio_set_dir(TI990_SD_PIN_CS, GPIO_OUT);
    cs_deselect();

    /* Send >= 74 dummy clock cycles with CS high */
    for (int i = 0; i < 10; i++) spi_xfer(0xFFu);

    /* CMD0: Enter SPI idle state */
    if (send_cmd(0u, 0u, 0x95u) != 0x01u) {
        cs_deselect();
        return false;
    }
    cs_deselect();

    /* CMD8: Check SDv2 voltage range */
    uint8_t r8 = send_cmd(8u, 0x000001AAu, 0x87u);
    bool v2 = false;
    if (r8 == 0x01u) {
        uint8_t ocr[4];
        for (int i = 0; i < 4; i++) ocr[i] = spi_xfer(0xFFu);
        v2 = (ocr[2] == 0x01u && ocr[3] == 0xAAu);
    }
    cs_deselect();

    /* ACMD41: Initialize card */
    absolute_time_t deadline = make_timeout_time_ms(1000);
    bool ready = false;
    while (!time_reached(deadline)) {
        send_cmd(55u, 0u, 0x01u);
        cs_deselect();
        uint8_t r = send_cmd(41u, v2 ? 0x40000000u : 0u, 0x01u);
        cs_deselect();
        if (r == 0x00u) {
            ready = true;
            break;
        }
        sleep_ms(10);
    }
    if (!ready) return false;

    /* CMD58: Read OCR to detect SDHC/SDXC block addressing */
    if (v2 && send_cmd(58u, 0u, 0x01u) == 0x00u) {
        uint8_t ocr[4];
        for (int i = 0; i < 4; i++) ocr[i] = spi_xfer(0xFFu);
        sd->sdhc = (ocr[0] & 0x40u) != 0u;
    }
    cs_deselect();

    if (!sd->sdhc) {
        /* Force 512-byte block length for SDSC */
        send_cmd(16u, 512u, 0x01u);
        cs_deselect();
    }

    /* Switch to 4 MHz for reliable jumper-wire SPI reads/writes */
    spi_set_baudrate(SD_SPI, 4 * 1000 * 1000);
    sd->initialized = true;
    return true;
}

uint32_t ti990_sd_set_baud_mhz(uint32_t mhz) {
    if (mhz < 1u) mhz = 1u;
    if (mhz > 25u) mhz = 25u;
    return spi_set_baudrate(SD_SPI, mhz * 1000000u);
}

static uint16_t sd_crc16_ccitt(const uint8_t *data, size_t len) {
    uint16_t crc = 0x0000u;
    for (size_t i = 0; i < len; i++) {
        crc ^= (uint16_t)data[i] << 8;
        for (int b = 0; b < 8; b++) {
            if (crc & 0x8000u) crc = (uint16_t)((crc << 1) ^ 0x1021u);
            else               crc = (uint16_t)(crc << 1);
        }
    }
    return crc;
}

bool ti990_sd_read_block512(const ti990_sd_t *sd, uint32_t block, uint8_t buf[512]) {
    if (!sd || !sd->initialized) return false;
    uint32_t addr = sd->sdhc ? block : (block * 512u);

    for (int attempt = 0; attempt < 3; attempt++) {
        if (send_cmd(17u, addr, 0x01u) != 0x00u) {
            cs_deselect();
            continue;
        }

        absolute_time_t deadline = make_timeout_time_ms(200);
        uint8_t token = 0xFFu;
        while (!time_reached(deadline)) {
            token = spi_xfer(0xFFu);
            if (token != 0xFFu) break;
        }
        if (token != 0xFEu) {
            cs_deselect();
            continue;
        }

        spi_read_blocking(SD_SPI, 0xFFu, buf, 512);
        uint8_t crc_hi = spi_xfer(0xFFu);
        uint8_t crc_lo = spi_xfer(0xFFu);
        cs_deselect();
        spi_xfer(0xFFu);

        uint16_t got_crc = (uint16_t)(((uint16_t)crc_hi << 8) | crc_lo);
        uint16_t exp_crc = sd_crc16_ccitt(buf, 512u);
        if (got_crc == exp_crc) {
            return true;
        }
#ifdef PICO_ON_DEVICE
        printf("\r\n[SD CRC ERR blk=%lu got=%04X exp=%04X try=%d]\r\n",
               (unsigned long)block, got_crc, exp_crc, attempt + 1);
        fflush(stdout);
#endif
    }
    return false;
}

bool ti990_sd_write_block512(const ti990_sd_t *sd, uint32_t block, const uint8_t buf[512]) {
    if (!sd || !sd->initialized) return false;
    uint32_t addr = sd->sdhc ? block : (block * 512u);

    if (send_cmd(24u, addr, 0x01u) != 0x00u) {
        cs_deselect();
        return false;
    }

    spi_xfer(0xFFu);
    spi_xfer(0xFEu); /* Data start token */
    spi_write_blocking(SD_SPI, buf, 512);
    spi_xfer(0xFFu); /* Dummy CRC */
    spi_xfer(0xFFu);

    uint8_t resp = spi_xfer(0xFFu);
    bool ok = ((resp & 0x1Fu) == 0x05u) && wait_ready(500);
    cs_deselect();
    spi_xfer(0xFFu);
    return ok;
}

bool ti990_sd_blk_read(void *ctx, uint32_t lba512, uint8_t buf[512]) {
    return ti990_sd_read_block512((const ti990_sd_t *)ctx, lba512, buf);
}

bool ti990_sd_blk_write(void *ctx, uint32_t lba512, const uint8_t buf[512]) {
    return ti990_sd_write_block512((const ti990_sd_t *)ctx, lba512, buf);
}

void ti990_sd_deinit(ti990_sd_t *sd) {
    if (!sd) return;
    free(sd->blk_buf);
    sd->blk_buf = NULL;
    sd->initialized = false;
}

static uint8_t *sd_ensure_blk_buf(ti990_sd_t *sd) {
    if (!sd) return NULL;
    if (!sd->blk_buf) {
        sd->blk_buf = (uint8_t *)malloc(512u);
    }
    return sd->blk_buf;
}

bool ti990_sd_ds10_read(void *ctx, uint8_t unit, uint32_t lba, uint8_t out[DS10_SECTOR_SIZE]) {
    if (unit != 0u) return false; /* raw card is one medium, not four aliases */
    ti990_sd_t *sd = (ti990_sd_t *)ctx;
    uint8_t *blk = sd_ensure_blk_buf(sd);
    if (!blk || !ti990_sd_read_block512(sd, lba >> 1, blk)) return false;
    memcpy(out, blk + ((lba & 1u) ? 256u : 0u), DS10_SECTOR_SIZE);
    return true;
}

bool ti990_sd_ds10_write(void *ctx, uint8_t unit, uint32_t lba, const uint8_t in[DS10_SECTOR_SIZE]) {
    if (unit != 0u) return false;
    ti990_sd_t *sd = (ti990_sd_t *)ctx;
    uint8_t *blk = sd_ensure_blk_buf(sd);
    if (!blk) return false;
    uint32_t b = lba >> 1;
    if (!ti990_sd_read_block512(sd, b, blk)) return false;
    memcpy(blk + ((lba & 1u) ? 256u : 0u), in, DS10_SECTOR_SIZE);
    return ti990_sd_write_block512(sd, b, blk);
}
