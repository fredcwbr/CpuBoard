#!/usr/bin/env python3
"""Narrowly scoped, format-validated, fail-closed DX10 S$PROGA/S$IMAGES installer
for the isolated experimental copy LP01-FFrmtrip-pristine/system.dsk ONLY.

- Refuses primary disk, recovery snapshot, or any unexpected path/inode/size.
- Validates exact S$PROGA and S$IMAGES FDRs, BKM, record-73 free-extent tables,
  and exact baseline module SHA-256 & hook bytes before any write.
- Allocates enlarged OQ$COPY (7 recs) and Option-A D300C (6 recs) strictly within
  pre-allocated spare sectors already owned by S$PROGA (18 spare) and S$IMAGES (33 spare).
- Independently re-reads the resulting disk with catalog.py and verifies all 168 other
  S$PROGA members and 39 other S$IMAGES members are byte-for-byte unchanged.
"""
import argparse
import datetime as dt
import hashlib
import json
import os
import stat
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
BASE = Path(os.environ.get('LP01_BASE', str(HERE)))
sys.path.insert(0, str(HERE))
import catalog
import patch
import option_a

EXPECTED_TARGET = BASE / 'TI990 regen/LP01-FFrmtrip-pristine/system.dsk'
PROTECTED_PATHS = [
    BASE / 'TI990 regen/host-reference-pristine-SYS300/system.dsk',
    BASE / 'TI990 regen/LP01-FFrmtrip-pristine/pre-experiment-recovery/system.dsk',
    BASE / 'SYS300-original-20261214T000941Z-mffavoso/master/SYS300-original-never-boot.DSK',
]
DISK_BYTES = 238253328


def utc():
    return dt.datetime.now(dt.timezone.utc).isoformat()


def sha256_bytes(b: bytes) -> str:
    return hashlib.sha256(b).hexdigest()


def check_target_safety(target: Path, allow_tmp_test=False):
    resolved = target.resolve(strict=True)
    if not allow_tmp_test:
        if resolved != EXPECTED_TARGET.resolve(strict=True):
            raise RuntimeError(f'REFUSED: target {resolved} is not {EXPECTED_TARGET}')
    st = target.lstat()
    if not stat.S_ISREG(st.st_mode) or st.st_nlink != 1 or st.st_uid != os.getuid() or st.st_size != DISK_BYTES:
        raise RuntimeError(f'REFUSED: target stat guard failed for {target}')
    for pp in PROTECTED_PATHS:
        if pp.exists():
            pst = pp.lstat()
            if (st.st_dev, st.st_ino) == (pst.st_dev, pst.st_ino):
                raise RuntimeError(f'REFUSED: target aliases protected file {pp}')
    # Ensure no sim990 running in /proc
    for p in Path('/proc').iterdir():
        if p.name.isdigit():
            try:
                if (p / 'comm').read_text().strip().lower().startswith('sim990'):
                    raise RuntimeError(f'REFUSED: sim990 running (PID {p.name})')
            except (FileNotFoundError, ProcessLookupError, PermissionError):
                continue


def locate_fdr_sector(disk: catalog.Disk, target_path: str):
    """Return the exact container sector number of target_path's unique 256-byte FDR."""
    fdr_bytes = disk.fdrs[target_path]
    matches = []
    raw = disk.data
    for s in range(disk.sectors):
        st = 16 + s * disk.stride
        if raw[st:st+disk.size] == fdr_bytes:
            matches.append(s)
    if len(matches) != 1:
        raise RuntimeError(f'FDR sector for {target_path} not unique: {matches}')
    return matches[0]


def map_file_record_to_container_offset(disk: catalog.Disk, fdr_bytes: bytes, rec_idx: int) -> int:
    """Map 256-byte logical record `rec_idx` of an unblocked program file to its exact byte offset in container."""
    prs = catalog.u16(fdr_bytes, 18)
    assert prs == 256 and disk.size == 256
    ext = [(catalog.u16(fdr_bytes, 22), catalog.u16(fdr_bytes, 24))]
    if catalog.u16(fdr_bytes, 28) == 70:
        for p in range(70, 134, 4):
            length, start = catalog.u16(fdr_bytes, p), catalog.u16(fdr_bytes, p + 2)
            if length == 0:
                break
            ext.append((length, start))
    cur = 0
    for length, start in ext:
        n_secs = length * disk.spa
        if cur <= rec_idx < cur + n_secs:
            sec_num = start * disk.spa + (rec_idx - cur)
            return 16 + sec_num * disk.stride
        cur += n_secs
    raise RuntimeError(f'Logical record {rec_idx} outside file allocation (total {cur})')


def write_logical_record(buf: bytearray, disk: catalog.Disk, fdr_bytes: bytes, rec_idx: int, rec256: bytes):
    assert len(rec256) == 256
    off = map_file_record_to_container_offset(disk, fdr_bytes, rec_idx)
    buf[off:off+256] = rec256


def install(target: Path, enable_worker: int, worker_luno: int, enable_driver: int, driver_cb: int,
            dry_run: bool, allow_tmp_test: bool, update_installed: bool = False, receipt_path: Path = None):
    check_target_safety(target, allow_tmp_test=allow_tmp_test)
    orig_raw = target.read_bytes()
    orig_sha = sha256_bytes(orig_raw)
    d = catalog.Disk(orig_raw)
    d.walk()
    if d.errors:
        raise RuntimeError(f'Pre-install catalog errors: {d.errors}')

    # Snapshot every member's hash before changes
    before_members = {}
    for pf in d.programs:
        before_members[pf['path']] = {
            (m['kind'], m['id_hex'], m['name']): m['payload_sha256']
            for m in pf['members']
        }

    # --- 1. Validate S$PROGA & build enlarged OQ$COPY (worker_option_a) ---
    proga_fdr = d.fdrs['SYS300.S$PROGA']
    proga_fdr_sec = locate_fdr_sector(d, 'SYS300.S$PROGA')
    proga_data = d.file_records(proga_fdr)
    proga_task_desc_rec = catalog.u16(proga_data, 214)
    oq_desc_off = proga_task_desc_rec * 256 + 0x0D * 16
    oq_desc = proga_data[oq_desc_off : oq_desc_off + 16]

    if update_installed:
        assert len(proga_data) == 4609 * 256, f'Expected already-installed S$PROGA 4609 recs, got {len(proga_data)//256}'
        oq_orig = bytes.fromhex(patch.load_fixtures()['modules']['OQCOPY']['hex'])
    else:
        assert len(proga_data) == 4602 * 256, f'Unexpected S$PROGA records: {len(proga_data)//256}'
        assert len(d.allocation(proga_fdr)) >= 4609 * 256, 'Insufficient spare allocated records in S$PROGA'
        rec73_proga = proga_data[73*256 : 73*256 + 10]
        assert rec73_proga == bytes.fromhex('0002103e000111faee05'), f'Unexpected S$PROGA rec 73: {rec73_proga.hex()}'
        assert oq_desc == bytes.fromhex('05de1900017c00010640000202040c1e'), f'Unexpected OQ$COPY desc: {oq_desc.hex()}'
        oq_orig = proga_data[380*256 : 380*256 + 1502]

    w_pkt = option_a.build_worker_option_a(base=0x0C1E, enable=enable_worker, luno=worker_luno)
    oq_patched_core = patch.apply_in_memory(oq_orig, 0x0640, w_pkt)
    oq_new = oq_patched_core + bytes.fromhex(w_pkt['extension_hex'])
    assert len(oq_new) <= 7 * 256  # fits in 7 records (1792 B)

    # --- 2. Validate S$IMAGES & build enlarged Option-A D300C ---
    img_fdr = d.fdrs['SYS300.S$IMAGES']
    img_fdr_sec = locate_fdr_sector(d, 'SYS300.S$IMAGES')
    img_data = d.file_records(img_fdr)
    img_ovly_desc_rec = catalog.u16(img_data, 222)
    d3_desc_off = img_ovly_desc_rec * 256 + 0x23 * 16
    d3_desc = img_data[d3_desc_off : d3_desc_off + 16]

    if update_installed:
        assert len(img_data) == 1083 * 256, f'Expected already-installed S$IMAGES 1083 recs, got {len(img_data)//256}'
        d3_orig = bytes.fromhex(patch.load_fixtures()['modules']['D300C']['hex'])
    else:
        assert len(img_data) == 1077 * 256, f'Unexpected S$IMAGES records: {len(img_data)//256}'
        assert len(d.allocation(img_fdr)) >= 1083 * 256, 'Insufficient spare allocated records in S$IMAGES'
        rec73_img = img_data[73*256 : 73*256 + 6]
        assert rec73_img == bytes.fromhex('00010435fbca'), f'Unexpected S$IMAGES rec 73: {rec73_img.hex()}'
        assert d3_desc == bytes.fromhex('043e0100041f00015f00220300000000'), f'Unexpected D300C desc: {d3_desc.hex()}'
        d3_orig = img_data[1055*256 : 1055*256 + 1086]

    d3_pkt = option_a.build_d300c_option_a(base=0x633E, enable=enable_driver, cb=driver_cb)
    d3_new = option_a.apply_d300c_option_a(d3_orig, d3_pkt)
    assert len(d3_new) == 1322  # >052A, 6 records

    # --- 3. Apply all mutations in memory first ---
    buf = bytearray(orig_raw)

    # S$PROGA: write 7 records at [4602..4609)
    oq_padded = oq_new + b'\x00' * (7 * 256 - len(oq_new))
    for i in range(7):
        write_logical_record(buf, d, proga_fdr, 4602 + i, oq_padded[i*256:(i+1)*256])
    # S$PROGA: update OQ$COPY descriptor (length, first_rec >11FA, top_addr)
    oq_desc_rec = oq_desc_off // 256
    oq_desc_in_rec = oq_desc_off % 256
    rec_buf = bytearray(proga_data[oq_desc_rec*256:(oq_desc_rec+1)*256])
    oq_top = 0x0640 + len(oq_new)
    rec_buf[oq_desc_in_rec:oq_desc_in_rec+16] = (
        len(oq_new).to_bytes(2, 'big')
        + bytes.fromhex('190011fa0001064000020204')
        + oq_top.to_bytes(2, 'big')
    )
    write_logical_record(buf, d, proga_fdr, oq_desc_rec, bytes(rec_buf))
    # S$PROGA: update rec 73 free-extent table: 3 extents ([017C, 6], [103E, 1], [1201, EDFE])
    r73p = bytearray(256)
    r73p[0:14] = bytes.fromhex('0003017c0006103e00011201edfe')
    write_logical_record(buf, d, proga_fdr, 73, bytes(r73p))
    # S$PROGA: update FDR BKM (offset 36: -> 4609)
    pfdr_off = 16 + proga_fdr_sec * d.stride
    buf[pfdr_off+36:pfdr_off+40] = (4609).to_bytes(4, 'big')

    # S$IMAGES: write 6 records at [1077..1083)
    d3_padded = d3_new + b'\x00' * (6 * 256 - len(d3_new))
    for i in range(6):
        write_logical_record(buf, d, img_fdr, 1077 + i, d3_padded[i*256:(i+1)*256])
    # S$IMAGES: update D300C descriptor (length >052A, first_rec >0435)
    d3_desc_rec = d3_desc_off // 256
    d3_desc_in_rec = d3_desc_off % 256
    irec_buf = bytearray(img_data[d3_desc_rec*256:(d3_desc_rec+1)*256])
    irec_buf[d3_desc_in_rec:d3_desc_in_rec+16] = bytes.fromhex('052a0100043500015f00220300000000')
    write_logical_record(buf, d, img_fdr, d3_desc_rec, bytes(irec_buf))
    # S$IMAGES: update rec 73 free-extent table: 2 extents ([041F, 5], [043B, FBC4])
    r73i = bytearray(256)
    r73i[0:10] = bytes.fromhex('0002041f0005043bfbc4')
    write_logical_record(buf, d, img_fdr, 73, bytes(r73i))
    # S$IMAGES: update FDR BKM (offset 36: 1077 -> 1083)
    ifdr_off = 16 + img_fdr_sec * d.stride
    buf[ifdr_off+36:ifdr_off+40] = (1083).to_bytes(4, 'big')

    # --- 4. Independently validate the resulting disk image with catalog.py BEFORE writing! ---
    new_raw = bytes(buf)
    d2 = catalog.Disk(new_raw)
    d2.walk()
    if d2.errors:
        raise RuntimeError(f'Post-mutation catalog validation FAILED: {d2.errors}')

    changed_members = []
    preserved_count = 0
    for pf in d2.programs:
        before_map = before_members[pf['path']]
        assert len(pf['members']) == len(before_map), f'Member count changed in {pf["path"]}'
        for m in pf['members']:
            key = (m['kind'], m['id_hex'], m['name'])
            if m['payload_sha256'] != before_map[key]:
                changed_members.append((pf['path'], key, m['length'], m['first_record'], m['payload_sha256']))
            else:
                preserved_count += 1

    expected_changed = {
        ('SYS300.S$PROGA', ('task', '0D', 'OQ$COPY')),
        ('SYS300.S$IMAGES', ('overlay', '23', 'D300C')),
    }
    actual_changed = {(p, k) for p, k, *_ in changed_members}
    if (not actual_changed.issubset(expected_changed)) if update_installed else (actual_changed != expected_changed):
        raise RuntimeError(f'Unexpected changed members: {actual_changed}')

    if not dry_run:
        target.write_bytes(new_raw)
        # Re-read from disk to verify persistence
        assert sha256_bytes(target.read_bytes()) == sha256_bytes(new_raw)

    receipt = {
        'schema': 'lp01-ffrmtrip-installer-receipt-v1',
        'utc': utc(),
        'dry_run': dry_run,
        'target': str(target),
        'before_disk_sha256': orig_sha,
        'after_disk_sha256': sha256_bytes(new_raw),
        'worker_config': {
            'origin': '>0640', 'extension_base': '>0C1E', 'new_length': len(oq_new),
            'first_record': 4602, 'records': 7,
            'enable': f'>{enable_worker:04X}', 'luno': f'>{worker_luno:04X}',
            'payload_sha256': sha256_bytes(oq_new),
        },
        'driver_config': {
            'variant': 'D300C', 'protocol': 'lp01-framed-eoj/1',
            'origin': '>5F00', 'extension_base': '>633E', 'new_length': len(d3_new),
            'first_record': 1077, 'records': 6,
            'enable': f'>{enable_driver:04X}', 'cb': f'>{driver_cb:04X}',
            'payload_sha256': sha256_bytes(d3_new),
        },
        'catalog_recheck_errors': d2.errors,
        'unrelated_members_preserved': preserved_count,
    }
    if receipt_path:
        receipt_path.write_text(json.dumps(receipt, indent=2) + '\n')
    print(json.dumps(receipt, indent=2))


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument('--target', type=Path, default=EXPECTED_TARGET)
    ap.add_argument('--apply', action='store_true', help='Actually write the validated image (default: dry-run)')
    ap.add_argument('--enable-worker', type=lambda x: int(x, 0), default=0)
    ap.add_argument('--worker-luno', type=lambda x: int(x, 0), default=0xFFFF)
    ap.add_argument('--enable-driver', type=lambda x: int(x, 0), default=0)
    ap.add_argument('--driver-cb', type=lambda x: int(x, 0), default=0x09F6)
    ap.add_argument('--allow-tmp-test', action='store_true')
    ap.add_argument('--update-installed', action='store_true')
    ap.add_argument('--receipt', type=Path, default=None)
    args = ap.parse_args()
    install(
        args.target,
        enable_worker=args.enable_worker,
        worker_luno=args.worker_luno,
        enable_driver=args.enable_driver,
        driver_cb=args.driver_cb,
        dry_run=not args.apply,
        allow_tmp_test=args.allow_tmp_test,
        update_installed=args.update_installed,
        receipt_path=args.receipt,
    )


if __name__ == '__main__':
    main()
