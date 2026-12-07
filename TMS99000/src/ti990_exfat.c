#include "ti990_exfat.h"
#include <stdio.h>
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
    uint32_t fat_sec = fs->fat_lba + (cluster / 128u);
    uint32_t idx = (cluster % 128u) * 4u;
    uint8_t blk[512];
    if (!fs->blk_read(fs->blk_ctx, fat_sec, blk)) return 0xFFFFFFFFu;
    return rd32le(blk + idx);
}

bool ti990_exfat_mount(ti990_exfat_t *fs, exfat_blk_read_fn r, exfat_blk_write_fn w, void *ctx) {
    memset(fs, 0, sizeof(*fs));
    fs->blk_read = r;
    fs->blk_write = w;
    fs->blk_ctx = ctx;
    if (!r) return false;

    uint8_t blk[512];
    if (!r(ctx, 0u, blk)) return false;

    uint32_t vbr_lba = 0u;
    if (memcmp(blk + 3, "EXFAT   ", 8) != 0) {
        /* Check MBR partition table for exFAT/NTFS (type 0x07) */
        if (blk[510] != 0x55u || blk[511] != 0xAAu) return false;
        bool found = false;
        for (int p = 0; p < 4; p++) {
            const uint8_t *ent = blk + 446 + p * 16;
            if (ent[4] == 0x07u) {
                vbr_lba = rd32le(ent + 8);
                found = true;
                break;
            }
        }
        if (!found || !r(ctx, vbr_lba, blk)) return false;
        if (memcmp(blk + 3, "EXFAT   ", 8) != 0) return false;
    }

    uint8_t bps_shift = blk[108];
    uint8_t spc_shift = blk[109];
    if (bps_shift != 9u || spc_shift > 16u) return false; /* Require 512-byte sectors */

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
    if (!fs || !fs->mounted || !filename || !out) return false;

    size_t target_len = strlen(filename);
    uint32_t cluster = fs->root_cluster;
    uint8_t blk[512];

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
                        if (ch > 0x7Fu || to_upper_ascii((char)ch) != to_upper_ascii(filename[name_pos])) {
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

bool ti990_exfat_attach_unit(ti990_exfat_t *fs, uint8_t unit, const char *filename) {
    if (!fs || unit >= TI990_EXFAT_MAX_UNITS) return false;
    return find_root_file(fs, filename, &fs->units[unit]);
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
        "DS10_0.DSK", "DS10_1.DSK", "DS10_2.DSK", "DS10_3.DSK"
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
    if (!fs || !fs->mounted) {
        printf("exFAT not mounted.\r\n");
        return;
    }
    printf("exFAT Root Directory:\r\n");
    uint32_t cluster = fs->root_cluster;
    uint8_t blk[512];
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
    if (!fs || !fs->mounted || unit >= TI990_EXFAT_MAX_UNITS) return false;
    const ti990_exfat_file_t *f = &fs->units[unit];

    /* Auto-skip 16-byte sim990 .dsk header if present */
    uint64_t hdr_skip = (f->data_length >= 16u && (f->data_length % 256u) == 16u) ? 16u : 0u;
    uint64_t byte_off = hdr_skip + (uint64_t)lba256 * DS10_SECTOR_SIZE;
    if (byte_off + DS10_SECTOR_SIZE > f->data_length) return false;

    uint32_t lba512 = 0, off_in_blk = 0;
    if (!resolve_byte_lba512(fs, f, byte_off, &lba512, &off_in_blk)) return false;

    uint8_t blk[512];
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
    if (!fs || !fs->mounted || !fs->blk_write || unit >= TI990_EXFAT_MAX_UNITS) return false;
    const ti990_exfat_file_t *f = &fs->units[unit];

    uint64_t hdr_skip = (f->data_length >= 16u && (f->data_length % 256u) == 16u) ? 16u : 0u;
    uint64_t byte_off = hdr_skip + (uint64_t)lba256 * DS10_SECTOR_SIZE;
    if (byte_off + DS10_SECTOR_SIZE > f->data_length) return false;

    uint32_t lba512 = 0, off_in_blk = 0;
    if (!resolve_byte_lba512(fs, f, byte_off, &lba512, &off_in_blk)) return false;

    uint8_t blk[512];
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
