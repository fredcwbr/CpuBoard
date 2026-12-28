#!/usr/bin/env python3
"""EXPERIMENTAL 1976 encoder/decoder plan, not a deployment or migration API.

Extends the reviewed IDT/TINFO candidate using three pinned immediate operands.
Original 228 descriptors are NOT normalized here. Mixed-format support and
FILMAP's literal-century display are NOT solved by this experiment.
Frederico Carlos Wilhelms; TI, Dave Pitts and original contributors.
Academia Co-scientist / Academia.edu, GPT-6.1 Sol; remote headless Linux.
"""
import dx10_date_candidate as base
from dx10_image import word

PINS = {
 'PF$LIN': (9, 0xc000, '125f52cd93f8aeac056c5af3b7b2f0ebe5fddcf7a5bb1bc3c8e50971f1a5d7d4',
            'a9c7f36755a3896f3873b833bdd224fcf7358cb69fc282bf8ee4db9803e14127'),
 'FILMAP': (56, 0x10e0, '6f4066c0e03e57fb106d603164c78ada1beffe3685713d7dcb2186aca2c8ce19',
            'e62fc67fdae932e4b8249d6238ab6b072974cbed2353e38d18ebca771845c15d')}
EXTRA = [('TINFO', 0x24fe, 0x07b9, 0x07b8),
         ('PF$LIN', 0xcdac, 0xf894, 0xf848),
         ('FILMAP', 0x2340, 0x076c, 0x07b8)]


def plan(image, original_plan=base.plan):
    edits, expected, tasks = original_plan(image)
    edits, target, tasks = list(edits), bytearray(expected), dict(tasks)
    records = image.records()
    for name, (ident, origin, sha, bitmap_sha) in PINS.items():
        code, meta = image.task(ident, sha)
        bitmap = base.relocation(records, meta)
        if meta['link_origin'] != origin or base.digest(bitmap) != bitmap_sha:
            raise ValueError('Unsupported epoch member origin/bitmap')
        tasks[name] = (code, meta, bitmap)
    for name, address, old, new in EXTRA:
        code, meta, bitmap = tasks[name]
        offset = address - meta['link_origin']
        if word(code, offset) != old:
            raise ValueError('Unexpected epoch operand')
        if base.flags(bitmap, offset, 1) != [False]:
            raise ValueError('Epoch immediate unexpectedly relocatable')
        pos = meta['first_record'] * 256 + offset
        if word(target, pos) != old:
            raise ValueError('Overlapping epoch edits')
        target[pos:pos + 2] = new.to_bytes(2, 'big')
        edits.append({'task': name, 'address': address, 'offset': offset,
                      'old': f'{old:04x}', 'new': f'{new:04x}',
                      'old_relocation': [False], 'new_relocation': [False],
                      'checksum': new})
    return edits, bytes(target), tasks


def inverse_target(current, edits, tasks):
    """In-memory exact inverse of CODE edits; keep private copied descriptors.

    Caller must guard the complete current closed library before native inverse.
    This is not safe rollback of date migration: revised dates would remain.
    """
    result = bytearray(current)
    for edit in reversed(edits):
        _, meta, _ = tasks[edit['task']]
        pos = meta['first_record'] * 256 + edit['offset']
        new = bytes.fromhex(edit['new'])
        if result[pos:pos + len(new)] != new:
            raise ValueError('Inverse epoch code guard failed')
        result[pos:pos + len(new)] = bytes.fromhex(edit['old'])
        for i, flag in enumerate(edit['old_relocation']):
            bit = edit['offset'] // 2 + i
            p = meta['first_record'] * 256 + meta['length'] + bit // 8
            mask = 0x80 >> (bit % 8)
            result[p] = (result[p] | mask) if flag else (result[p] & ~mask)
    return bytes(result)
