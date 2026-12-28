#include "ti990_exfat.h"
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

static uint16_t rd16le(const uint8_t *p) {
    return (uint16_t)p[0] | ((uint16_t)p[1] << 8);
}

static uint32_t rd32le(const uint8_t *p) {
    return (uint32_t)p[0] | ((uint32_t)p[1] << 8) |
           ((uint32_t)p[2] << 16) | ((uint32_t)p[3] << 24);
}

static uint64_t rd64le(const uint8_t *p) {
    return (uint64_t)rd32le(p) | ((uint64_t)rd32le(p + 4) << 32);
}

static char to_upper_ascii(char c) {
    return (c >= 'a' && c <= 'z') ? (char)(c - 'a' + 'A') : c;
}

static uint32_t cluster_to_lba(const ti990_exfat_t *fs, uint32_t cluster) {
    return fs->heap_lba + (cluster - 2u) * fs->sectors_per_cluster;
}

static uint32_t next_cluster(const ti990_exfat_t *fs, uint32_t cluster) {
    if (!fs || !fs->fat_buf) return 0xFFFFFFFFu;
    uint32_t fat_sec = fs->fat_lba + (cluster / 128u);
    uint32_t idx = (cluster % 128u) * 4u;
    uint8_t *blk = fs->fat_buf;
    if (!fs->blk_read(fs->blk_ctx, fat_sec, blk)) return 0xFFFFFFFFu;
    return rd32le(blk + idx);
}

void ti990_exfat_unmount(ti990_exfat_t *fs) {
    if (!fs) return;
    free(fs->io_buf);
    free(fs->fat_buf);
    fs->io_buf = NULL;
    fs->fat_buf = NULL;
    fs->mounted = false;
}

bool ti990_exfat_mount(ti990_exfat_t *fs, exfat_blk_read_fn r, exfat_blk_write_fn w, void *ctx) {
    if (!fs) return false;
    memset(fs, 0, sizeof(*fs));
    fs->blk_read = r;
    fs->blk_write = w;
    fs->blk_ctx = ctx;
    if (!r) return false;

    fs->io_buf = (uint8_t *)malloc(512u);
    fs->fat_buf = (uint8_t *)malloc(512u);
    if (!fs->io_buf || !fs->fat_buf) {
        ti990_exfat_unmount(fs);
        return false;
    }

    uint8_t *blk = fs->io_buf;
    if (!r(ctx, 0u, blk)) {
        ti990_exfat_unmount(fs);
        return false;
    }

    uint32_t vbr_lba = 0u;
    if (memcmp(blk + 3, "EXFAT   ", 8) != 0) {
        /* Check MBR partition table for exFAT/NTFS (type 0x07) */
        if (blk[510] != 0x55u || blk[511] != 0xAAu) {
            ti990_exfat_unmount(fs);
            return false;
        }
        bool found = false;
        for (int p = 0; p < 4; p++) {
            const uint8_t *ent = blk + 446 + p * 16;
            if (ent[4] == 0x07u) {
                vbr_lba = rd32le(ent + 8);
                found = true;
                break;
            }
        }
        if (!found || !r(ctx, vbr_lba, blk)) {
            ti990_exfat_unmount(fs);
            return false;
        }
        if (memcmp(blk + 3, "EXFAT   ", 8) != 0) {
            ti990_exfat_unmount(fs);
            return false;
        }
    }

    uint8_t bps_shift = blk[108];
    uint8_t spc_shift = blk[109];
    if (bps_shift != 9u || spc_shift > 16u) { /* Require 512-byte sectors */
        ti990_exfat_unmount(fs);
        return false;
    }

    fs->part_lba = vbr_lba;
    fs->fat_lba = vbr_lba + rd32le(blk + 80);
    fs->heap_lba = vbr_lba + rd32le(blk + 88);
    fs->cluster_count = rd32le(blk + 92);
    fs->root_cluster = rd32le(blk + 96);
    fs->sectors_per_cluster = 1u << spc_shift;
    fs->mounted = true;
    return true;
}

static bool find_root_file(const ti990_exfat_t *fs, const char *filename, ti990_exfat_file_t *out) {
    if (!fs || !fs->mounted || !fs->io_buf || !filename || !out) return false;

    size_t target_len = strlen(filename);
    uint32_t cluster = fs->root_cluster;
    uint8_t *blk = fs->io_buf;

    bool in_file = false;
    uint8_t name_len = 0;
    uint8_t name_pos = 0;
    uint32_t cand_cluster = 0;
    uint64_t cand_size = 0;
    bool cand_no_fat = false;
    bool name_match = false;

    while (cluster >= 2u && cluster < 0xFFFFFFF8u) {
        uint32_t base_lba = cluster_to_lba(fs, cluster);
        for (uint32_t s = 0; s < fs->sectors_per_cluster; s++) {
            if (!fs->blk_read(fs->blk_ctx, base_lba + s, blk)) return false;

            for (uint32_t off = 0; off < 512u; off += 32u) {
                const uint8_t *e = blk + off;
                uint8_t type = e[0];

                if (type == 0x00u) return false; /* End of directory */

                if (type == 0x85u) { /* File Directory Entry */
                    in_file = true;
                    name_len = 0;
                    name_pos = 0;
                    name_match = false;
                } else if (type == 0xC0u && in_file) { /* Stream Extension */
                    cand_no_fat = (e[1] & 0x02u) != 0u;
                    name_len = e[3];
                    cand_cluster = rd32le(e + 20);
                    cand_size = rd64le(e + 24);
                    name_match = (name_len == target_len);
                } else if (type == 0xC1u && in_file) { /* File Name (UTF-16LE, 15 chars) */
                    for (int i = 0; i < 15 && name_pos < name_len; i++, name_pos++) {
                        uint16_t ch = rd16le(e + 2 + i * 2);
                        if (name_pos >= target_len || ch > 0x7Fu ||
                            to_upper_ascii((char)ch) != to_upper_ascii(filename[name_pos])) {
                            name_match = false;
                        }
                    }
                    if (name_pos >= name_len) {
                        if (name_match && cand_cluster >= 2u) {
                            out->mounted = true;
                            out->first_cluster = cand_cluster;
                            out->data_length = cand_size;
                            out->no_fat_chain = cand_no_fat;
                            return true;
                        }
                        in_file = false;
                    }
                } else {
                    in_file = false;
                }
            }
        }
        cluster = next_cluster(fs, cluster);
    }
    return false;
}

static uint32_t rd32be(const uint8_t *p) {
    return ((uint32_t)p[0] << 24) | ((uint32_t)p[1] << 16) | ((uint32_t)p[2] << 8) | p[3];
}

bool ti990_exfat_attach_unit(ti990_exfat_t *fs, uint8_t unit, const char *filename) {
    if (!fs || unit >= TI990_EXFAT_MAX_UNITS) return false;
    ti990_exfat_file_t *f = &fs->units[unit];
    memset(f, 0, sizeof(*f));
    if (!find_root_file(fs, filename, f)) return false;
    f->geometry = ti990_geometry_wd500; /* legacy raw 256-byte images */
    f->header_skip = 0u;
    if (f->data_length % 256u == 16u) {
        uint8_t *block = fs->io_buf;
        if (!block || !fs->blk_read(fs->blk_ctx, cluster_to_lba(fs, f->first_cluster), block)) goto reject;
        uint32_t c = rd32be(block), h = rd32be(block + 4), s = rd32be(block + 8), b = rd32be(block + 12);
        /* Reject unsupported full-sector/overhead media instead of truncating. */
        if (!c || c > 2047u || !h || h > 31u || !s || s > 255u || b != 256u ||
            f->data_length != 16u + (uint64_t)c * h * s * b) goto reject;
        f->geometry = (ti990_disk_geometry_t){(uint16_t)c, (uint16_t)h, (uint16_t)s, 256u, 0u};
        f->header_skip = 16u;
    } else if (!f->data_length || f->data_length % 256u) goto reject;
    return true;
reject:
    memset(f, 0, sizeof(*f));
    return false;
}

bool ti990_exfat_find_contiguous(const ti990_exfat_t *fs, const char *filename,
                                 uint32_t *out_start_lba512, uint64_t *out_size) {
    ti990_exfat_file_t f;
    memset(&f, 0, sizeof(f));
    if (!find_root_file(fs, filename, &f)) return false;
    if (!f.no_fat_chain) return false; /* Require truly contiguous exFAT allocation */
    if (out_start_lba512) *out_start_lba512 = cluster_to_lba(fs, f.first_cluster);
    if (out_size) *out_size = f.data_length;
    return true;
}

uint8_t ti990_exfat_auto_attach(ti990_exfat_t *fs) {
    static const char *const names[TI990_EXFAT_MAX_UNITS] = {
        "DS10_0.DSK", "DS10_1.DSK", "DS10_2.DSK", "DS10_3.DSK",
        "DS10_4.DSK", "DS10_5.DSK", "DS10_6.DSK", "DS10_7.DSK"
    };
    uint8_t count = 0;
    for (uint8_t u = 0; u < TI990_EXFAT_MAX_UNITS; u++) {
        if (ti990_exfat_attach_unit(fs, u, names[u])) {
            count++;
        }
    }
    return count;
}

void ti990_exfat_list_root(const ti990_exfat_t *fs) {
    if (!fs || !fs->mounted || !fs->io_buf) {
        printf("exFAT not mounted.\r\n");
        return;
    }
    printf("exFAT Root Directory:\r\n");
    uint32_t cluster = fs->root_cluster;
    uint8_t *blk = fs->io_buf;
    bool in_file = false;
    uint8_t name_len = 0, name_pos = 0;
    uint64_t fsize = 0;
    char fname[64];

    while (cluster >= 2u && cluster < 0xFFFFFFF8u) {
        uint32_t base_lba = cluster_to_lba(fs, cluster);
        for (uint32_t s = 0; s < fs->sectors_per_cluster; s++) {
            if (!fs->blk_read(fs->blk_ctx, base_lba + s, blk)) return;
            for (uint32_t off = 0; off < 512u; off += 32u) {
                const uint8_t *e = blk + off;
                uint8_t type = e[0];
                if (type == 0x00u) goto done;
                if (type == 0x85u) {
                    in_file = true;
                    name_len = 0;
                    name_pos = 0;
                    fname[0] = '\0';
                } else if (type == 0xC0u && in_file) {
                    name_len = e[3];
                    fsize = rd64le(e + 24);
                } else if (type == 0xC1u && in_file) {
                    for (int i = 0; i < 15 && name_pos < name_len; i++, name_pos++) {
                        uint16_t ch = rd16le(e + 2 + i * 2);
                        if (name_pos + 1u < sizeof(fname)) {
                            fname[name_pos] = (ch < 0x7Fu) ? (char)ch : '?';
                        }
                    }
                    if (name_pos >= name_len) {
                        fname[(name_pos < sizeof(fname)) ? name_pos : sizeof(fname) - 1u] = '\0';
                        printf("  %-24s %lu bytes\r\n", fname, (unsigned long)fsize);
                        in_file = false;
                    }
                } else {
                    in_file = false;
                }
            }
        }
        cluster = next_cluster(fs, cluster);
    }
done:
    printf("Mounted DS10 Units:\r\n");
    for (uint8_t u = 0; u < TI990_EXFAT_MAX_UNITS; u++) {
        if (fs->units[u].mounted) {
            printf("  Unit %u: %lu bytes (cl=%lu, %s)\r\n",
                   (unsigned)u,
                   (unsigned long)fs->units[u].data_length,
                   (unsigned long)fs->units[u].first_cluster,
                   fs->units[u].no_fat_chain ? "contiguous" : "FAT-chain");
        }
    }
}

static bool resolve_byte_lba512(const ti990_exfat_t *fs, const ti990_exfat_file_t *f,
                                uint64_t byte_off, uint32_t *out_lba512, uint32_t *out_off_in_blk) {
    if (!f->mounted || byte_off >= f->data_length) return false;

    uint32_t sec512 = (uint32_t)(byte_off >> 9);
    uint32_t cl_idx = sec512 / fs->sectors_per_cluster;
    uint32_t sec_in_cl = sec512 % fs->sectors_per_cluster;

    uint32_t cluster = f->first_cluster;
    if (f->no_fat_chain) {
        cluster += cl_idx;
    } else {
        for (uint32_t i = 0; i < cl_idx; i++) {
            cluster = next_cluster(fs, cluster);
            if (cluster < 2u || cluster >= 0xFFFFFFF8u) return false;
        }
    }
    *out_lba512 = cluster_to_lba(fs, cluster) + sec_in_cl;
    *out_off_in_blk = (uint32_t)(byte_off & 511u);
    return true;
}

bool ti990_exfat_ds10_read(void *ctx, uint8_t unit, uint32_t lba256, uint8_t out[DS10_SECTOR_SIZE]) {
    const ti990_exfat_t *fs = (const ti990_exfat_t *)ctx;
    if (!fs || !fs->mounted || !fs->io_buf || unit >= TI990_EXFAT_MAX_UNITS) return false;
    const ti990_exfat_file_t *f = &fs->units[unit];

    /* Header was parsed and validated at attachment; never guess per I/O. */
    uint64_t byte_off = f->header_skip + (uint64_t)lba256 * DS10_SECTOR_SIZE;
    if (byte_off + DS10_SECTOR_SIZE > f->data_length) return false;

    uint32_t lba512 = 0, off_in_blk = 0;
    if (!resolve_byte_lba512(fs, f, byte_off, &lba512, &off_in_blk)) return false;

    uint8_t *blk = fs->io_buf;
    if (!fs->blk_read(fs->blk_ctx, lba512, blk)) return false;

    uint32_t first = 512u - off_in_blk;
    if (first >= DS10_SECTOR_SIZE) {
        memcpy(out, blk + off_in_blk, DS10_SECTOR_SIZE);
    } else {
        memcpy(out, blk + off_in_blk, first);
        uint32_t lba512_2 = 0, off2 = 0;
        if (!resolve_byte_lba512(fs, f, byte_off + first, &lba512_2, &off2)) return false;
        if (!fs->blk_read(fs->blk_ctx, lba512_2, blk)) return false;
        memcpy(out + first, blk, DS10_SECTOR_SIZE - first);
    }
    return true;
}

bool ti990_exfat_ds10_write(void *ctx, uint8_t unit, uint32_t lba256, const uint8_t in[DS10_SECTOR_SIZE]) {
    const ti990_exfat_t *fs = (const ti990_exfat_t *)ctx;
    if (!fs || !fs->mounted || !fs->io_buf || !fs->blk_write || unit >= TI990_EXFAT_MAX_UNITS) return false;
    const ti990_exfat_file_t *f = &fs->units[unit];

    uint64_t byte_off = f->header_skip + (uint64_t)lba256 * DS10_SECTOR_SIZE;
    if (byte_off + DS10_SECTOR_SIZE > f->data_length) return false;

    uint32_t lba512 = 0, off_in_blk = 0;
    if (!resolve_byte_lba512(fs, f, byte_off, &lba512, &off_in_blk)) return false;

    uint8_t *blk = fs->io_buf;
    if (!fs->blk_read(fs->blk_ctx, lba512, blk)) return false;

    uint32_t first = 512u - off_in_blk;
    if (first >= DS10_SECTOR_SIZE) {
        memcpy(blk + off_in_blk, in, DS10_SECTOR_SIZE);
        return fs->blk_write(fs->blk_ctx, lba512, blk);
    } else {
        memcpy(blk + off_in_blk, in, first);
        if (!fs->blk_write(fs->blk_ctx, lba512, blk)) return false;
        uint32_t lba512_2 = 0, off2 = 0;
        if (!resolve_byte_lba512(fs, f, byte_off + first, &lba512_2, &off2)) return false;
        if (!fs->blk_read(fs->blk_ctx, lba512_2, blk)) return false;
        memcpy(blk, in + first, DS10_SECTOR_SIZE - first);
        return fs->blk_write(fs->blk_ctx, lba512_2, blk);
    }
}

static bool bank_read(void *ctx, uint8_t unit, uint32_t lba, uint8_t out[DS10_SECTOR_SIZE]) {
    ti990_exfat_bank_t *bank = ctx;
    return unit < DS10_MAX_UNITS && ti990_exfat_ds10_read(bank->fs, bank->first_unit + unit, lba, out);
}

static bool bank_write(void *ctx, uint8_t unit, uint32_t lba, const uint8_t in[DS10_SECTOR_SIZE]) {
    ti990_exfat_bank_t *bank = ctx;
    return unit < DS10_MAX_UNITS && ti990_exfat_ds10_write(bank->fs, bank->first_unit + unit, lba, in);
}

bool ti990_exfat_bind_bank(ti990_exfat_bank_t *bank, ti990_exfat_t *fs,
                           uint8_t first_unit, ti990_ds10_t *controller) {
    if (!bank || !fs || !fs->mounted || !controller ||
        (first_unit != 0u && first_unit != 4u)) return false;
    bank->fs = fs; bank->first_unit = first_unit;
    for (uint8_t u = 0; u < DS10_MAX_UNITS; u++) {
        const ti990_exfat_file_t *f = &fs->units[first_unit + u];
        const ti990_disk_geometry_t *g = f->mounted ? &f->geometry : &ti990_geometry_wd500;
        if (!ti990_ds10_set_unit(controller, u, g, f->mounted, fs->blk_write == NULL)) return false;
    }
    ti990_ds10_set_backend(controller, bank_read, bank_write, bank);
    return true;
}
