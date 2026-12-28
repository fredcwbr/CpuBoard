#!/usr/bin/env python3
"""Experimental IDT/TINFO native-edit plan. NO disk-write API or installer.

New 78-byte assembly is in tinfo_year_candidate.asm. Expected library bytes and
relocation metadata are changed IN MEMORY ONLY for independent closed readback.
Only the native MPI command is allowed to modify disposable guest media.
Frederico Carlos Wilhelms; TI / Dave Pitts / original contributors;
Academia Co-scientist / Academia.edu, GPT-6.1 Sol, remote headless Linux.
"""
import hashlib
from functools import reduce
from operator import xor
from dx10_image import word

PROGA_SHA = 'ad021936081a69196d2a238b914d937dcb5cb8eb0dda8657509d32b4ad8f4222'
PINS = {
    'IDT': (0x19, 0x10e0, 'e8d4f372cc668f6ed1bc84206a621a78c376ee3e4e2726415f3aaf33cb3b7008',
            'ffbfd2070009d0b410ceadaafd9ec056f38bd2dde43882015981882ae6d7317e'),
    'TINFO': (0x83, 0x1220, 'a88a2c94196d5ee819deb27003f8ee967b6aee4a7860a810b863dfe05956688e',
              'c188398fed561c0d36107966ede71966ecf31ed5bc46cb1e60980741f70a5b52')}
# Own new code, independently assembled with xas99 3.6.5, not vendor binary.
CODE = bytes.fromhex('dd97c020261a2fe0269402082698ddb8ddb8ddb8ddb80586c020261c2fe026940606'
                     'dda02626dda0263202082699962026261602058810fbddb80288269c1afcdda02633'
                     '6181060606c6d4460380')
# Native word addresses containing relocatable address values (including CI).
ADDRESS_WORDS = {0x258e, 0x2592, 0x2596, 0x25a4, 0x25a8, 0x25ae,
                 0x25b2, 0x25b6, 0x25ba, 0x25c6, 0x25cc}


def digest(data):
    return hashlib.sha256(data).hexdigest()


def relocation(records, meta):
    full = b''.join(records[meta['first_record']:])
    count = (meta['length'] + 15) // 16
    bitmap = full[meta['length']:meta['length'] + count]
    if len(bitmap) != count:
        raise ValueError('Missing relocation bitmap')
    return bitmap


def flags(bitmap, offset, count):
    if offset < 0 or offset % 2 or offset // 2 + count > len(bitmap) * 8:
        raise ValueError('Relocation range outside bitmap')
    return [bool(bitmap[(offset // 2 + i) // 8] & (0x80 >> ((offset // 2 + i) % 8))) for i in range(count)]


def plan(image):
    records = image.records()
    original = b''.join(records)
    if digest(original) != PROGA_SHA:
        raise ValueError('Unsupported complete original program file')
    tasks = {}
    for name, (task_id, origin, sha, bitmap_sha) in PINS.items():
        data, meta = image.task(task_id, sha)
        bitmap = relocation(records, meta)
        if meta['link_origin'] != origin or digest(bitmap) != bitmap_sha:
            raise ValueError('Unsupported link origin/relocation map')
        tasks[name] = (data, meta, bitmap)
    # Complete relocation-reference scan: no relocated pointers into interval.
    # All raw relative-branch candidates must reduce to the reviewed early JL.
    data, meta, bitmap = tasks['TINFO']
    incoming = []
    for off in range(0, len(data), 2):
        address, value = meta['link_origin'] + off, word(data, off)
        if 0x258a <= address < 0x25d8:
            continue
        if flags(bitmap, off, 1)[0] and 0x258a <= value < 0x25d8:
            raise ValueError('Unexpected relocated pointer into replacement')
        if 0x1000 <= value <= 0x1fff:
            disp = (value & 255) - (256 if value & 128 else 0)
            target = address + 2 + 2 * disp
            if 0x258a <= target < 0x25d8:
                incoming.append((address, value, target))
    if incoming != [(0x2500, 0x1a4e, 0x259e)]:
        raise ValueError('Unexpected incoming branch candidate')
    changes = [('TINFO', 0x258a, CODE), ('TINFO', 0x2500, bytes.fromhex('1a54')),
               ('IDT', 0x192e, bytes.fromhex('0833'))]
    expected = bytearray(original)
    edits = []
    for name, address, replacement in changes:
        data, meta, bitmap = tasks[name]
        offset = address - meta['link_origin']
        for start in range(0, len(replacement), 16):
            new = replacement[start:start + 16]
            pos, native = offset + start, address + start
            old = data[pos:pos + len(new)]
            old_flags = flags(bitmap, pos, len(new) // 2)
            new_flags = [native + 2 * i in ADDRESS_WORDS if name == 'TINFO' and address == 0x258a else False
                         for i in range(len(new) // 2)]
            absolute = meta['first_record'] * 256 + pos
            expected[absolute:absolute + len(new)] = new
            for i, flag in enumerate(new_flags):
                bit = (pos // 2 + i)
                byte_offset = meta['first_record'] * 256 + meta['length'] + bit // 8
                mask = 0x80 >> (bit % 8)
                expected[byte_offset] = (expected[byte_offset] | mask) if flag else (expected[byte_offset] & ~mask)
            edits.append({'task': name, 'address': native, 'offset': pos,
                          'old': old.hex(), 'new': new.hex(), 'old_relocation': old_flags,
                          'new_relocation': new_flags,
                          'checksum': reduce(xor, [word(new, i) for i in range(0, len(new), 2)], 0)})
    return edits, bytes(expected), tasks


def mpi_fields(edit, inverse=False, wrong_checksum=False):
    old, new = (edit['new'], edit['old']) if inverse else (edit['old'], edit['new'])
    bits = edit['old_relocation'] if inverse else edit['new_relocation']
    buf = bytes.fromhex(new)
    checksum = reduce(xor, [word(buf, i) for i in range(0, len(buf), 2)], 0)
    if wrong_checksum: checksum ^= 1
    value_list = lambda text: ','.join('>' + text[i:i + 4].upper() for i in range(0, len(text), 4))
    return ['SYS300.S$PROGA', 'ST01', 'T', edit['task'], f">{edit['address']:04X}",
            value_list(old), value_list(new), f'>{checksum:04X}', ','.join('YES' if bit else 'NO' for bit in bits)]


def fdr_date(fdr, offset):
    """TI 939153-9701 pp4-43/44: full year, day*2+seconds-high, seconds-low."""
    if offset not in (0x36, 0x3c) or len(fdr) < offset + 6:
        raise ValueError('Expected complete FDR and supported date offset')
    year, packed, low = [word(fdr, offset + i) for i in (0, 2, 4)]
    return {'year': year, 'day_of_year': packed >> 1, 'seconds': ((packed & 1) << 16) | low}
