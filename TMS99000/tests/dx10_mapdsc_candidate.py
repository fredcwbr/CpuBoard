#!/usr/bin/env python3
"""EXPERIMENTAL active MD/MAPDSC formatter extending the checkpoint06 plan.

Expected bytes IN MEMORY ONLY; native MPI is the sole executable-edit route.
No bulk migration, epoch marker, standalone installer or deployment acceptance.
Frederico Carlos Wilhelms; TI / Dave Pitts / original contributors.
Academia Co-scientist / Academia.edu, GPT-6.1 Sol; remote headless Linux.
"""
from functools import reduce
from operator import xor
import dx10_date_candidate as base
import dx10_filmap_candidate as mpf
from dx10_image import word

PIN = (0x22, 0x10e0, 'ddb0e0d6c64dd38ecfda2a351699e33576102a4bc40bb19ddb6ca10b7f5f6951',
       '884c4929b39e0df7df1296e606891eb35660738886ea6867f50266235fd50be6')
CODE = bytes.fromhex('ddb7c25104c83e202ae4c10906950606c2040695ca86fffc04601066')
CHANGES = [
    (0x2b88, 'ddb7ddb7ddb7c25104c83e202ae4c2090695ca86fffc04c004601066', CODE),
    (0x2b26, '02072a9b1037', bytes.fromhex('04c010001038')),
    (0x2aa8, '392e', bytes.fromhex('2e2e')),
    # Full FDR year already in R2: replace modulo100 with width4, not a pivot.
    (0x2c56, '3c602c00', bytes.fromhex('02030004')),
]
NEW_ADDRESS_WORDS = {0x2b90, 0x2ba2}
FDR_UPDATE = 0x36
FDR_CREATION = 0x3c


def fdr_dates(fdr):
    """TI939153-9701 pp4-43/44, verified against an asymmetric native rewrite."""
    return {'update': base.fdr_date(fdr, FDR_UPDATE), 'creation': base.fdr_date(fdr, FDR_CREATION)}


def plan(image, original_plan=mpf.plan):
    edits, expected, tasks = original_plan(image)
    edits, target, tasks = list(edits), bytearray(expected), dict(tasks)
    ident, origin, sha, bitmap_sha = PIN
    code, meta = image.task(ident, sha)
    bitmap = base.relocation(image.records(), meta)
    if meta['link_origin'] != origin or base.digest(bitmap) != bitmap_sha:
        raise ValueError('Unsupported MAPDSC origin/bitmap')
    tasks['MAPDSC'] = (code, meta, bitmap)
    incoming = []
    for off in range(0, len(code), 2):
        address, value = origin + off, word(code, off)
        if 0x2b88 <= address < 0x2ba4: continue
        if base.flags(bitmap, off, 1)[0] and 0x2b88 <= value < 0x2ba4:
            raise ValueError('Unexpected MAPDSC relocated pointer')
        if 0x1000 <= value <= 0x1fff:
            displacement = (value & 255) - (256 if value & 128 else 0)
            destination = address + 2 + 2 * displacement
            if 0x2b88 <= destination < 0x2ba4: incoming.append((address, value, destination))
    if (incoming != [(0x2af8, 0x1050, 0x2b9a), (0x2b2a, 0x1037, 0x2b9a)]
            or code[0x2af6-origin:0x2afa-origin] != bytes.fromhex('06a01050')):
        raise ValueError(f'Unreviewed MAPDSC incoming branch candidate: {incoming}')
    checks = [(0x2bf6, '04c004601066'), (0x2850, '06a02c06'), (0x29e6, '06a02c06'),
              (0x2840, '0201003d'), (0x29cc, '02010035')]
    for address, expected_hex in checks:
        if code[address-origin:address-origin + len(bytes.fromhex(expected_hex))] != bytes.fromhex(expected_hex):
            raise ValueError('MAPDSC caller/status/80-column guard failed')
    for address, old_hex, replacement in CHANGES:
        offset = address - origin; old_full = bytes.fromhex(old_hex)
        if len(old_full) != len(replacement) or code[offset:offset + len(old_full)] != old_full:
            raise ValueError('Unexpected MAPDSC replacement boundary')
        pos = meta['first_record'] * 256 + offset
        if target[pos:pos + len(old_full)] != old_full: raise ValueError('Overlapping MAPDSC edits')
        for start in range(0, len(replacement), 16):
            old, new = old_full[start:start + 16], replacement[start:start + 16]
            off, native = offset + start, address + start
            old_flags = base.flags(bitmap, off, len(new) // 2)
            flags = [native + i * 2 in NEW_ADDRESS_WORDS for i in range(len(new) // 2)]
            absolute = meta['first_record'] * 256 + off
            target[absolute:absolute + len(new)] = new
            for i, flag in enumerate(flags):
                bit = off // 2 + i; p = meta['first_record'] * 256 + meta['length'] + bit // 8
                mask = 0x80 >> (bit % 8)
                target[p] = (target[p] | mask) if flag else (target[p] & ~mask)
            edits.append({'task': 'MAPDSC', 'address': native, 'offset': off, 'old': old.hex(), 'new': new.hex(),
                          'old_relocation': old_flags, 'new_relocation': flags,
                          'checksum': reduce(xor, [word(new, i) for i in range(0, len(new), 2)], 0)})
    return edits, bytes(target), tasks
