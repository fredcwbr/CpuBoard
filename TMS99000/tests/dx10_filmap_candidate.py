#!/usr/bin/env python3
"""EXPERIMENTAL MPF header/installation-year plan, not full FILMAP acceptance.

Extends checkpoint05 without changing its maintained tools. Native MPI only;
this module constructs an expected stream IN MEMORY, never writes guest media.
No epoch marker, bulk normalization, FDR formatter fix or deployment API.
Frederico Carlos Wilhelms; TI / Dave Pitts / original contributors.
Academia Co-scientist / Academia.edu, GPT-6.1 Sol; remote headless Linux.
"""
from functools import reduce
from operator import xor
import dx10_date_candidate as base
import dx10_epoch_candidate as epoch
from dx10_image import word

# Own 28-byte routine; independently assemble filmap_year_candidate.asm.
CODE = bytes.fromhex('ddb7c25104c83e202520c10906950606c2040695ca86fffc04601066')
CHANGES = [
    (0x25c4, 'ddb7ddb7ddb7c25104c83e202520c2090695ca86fffc04c004601066', CODE),
    (0x2562, '020724d71037', bytes.fromhex('04c010001038')),
    (0x24e4, '392e', bytes.fromhex('2e2e')),
    (0x2394, 'c0a600060992', bytes.fromhex('c0a01bae1000')),
    (0x23a8, '0002', bytes.fromhex('0004')),
    # Preserve the 80-column limit: 2+1+2+1+4 date ends at column80.
    # Last procedure/same flag begins at66; new date starts at71.
    (0x1d14, '0049', bytes.fromhex('0047')),
    (0x1d16, '004c', bytes.fromhex('004a')),
    (0x1d18, '004f', bytes.fromhex('004d')),
]
NEW_ADDRESS_WORDS = {0x25cc, 0x25de, 0x2396}


def plan(image, original_plan=epoch.plan):
    edits, expected, tasks = original_plan(image)
    edits, target, tasks = list(edits), bytearray(expected), dict(tasks)
    code, meta, bitmap = tasks['FILMAP']
    origin = meta['link_origin']
    incoming = []
    for off in range(0, len(code), 2):
        address, value = origin + off, word(code, off)
        if 0x25c4 <= address < 0x25e0:
            continue
        if base.flags(bitmap, off, 1)[0] and 0x25c4 <= value < 0x25e0:
            raise ValueError('Unexpected relocated pointer into FILMAP replacement')
        if 0x1000 <= value <= 0x1fff:
            displacement = (value & 255) - (256 if value & 128 else 0)
            destination = address + 2 + 2 * displacement
            if 0x25c4 <= destination < 0x25e0:
                incoming.append((address, value, destination))
    # >2534 is the >1050 operand of BL @>1050, not an instruction entry.
    # Keep it in the complete raw-candidate guard; only >2566 is a branch.
    if (incoming != [(0x2534, 0x1050, 0x25d6), (0x2566, 0x1037, 0x25d6)]
            or code[0x2532-origin:0x2536-origin] != bytes.fromhex('06a01050')):
        raise ValueError(f'Unexpected incoming FILMAP branches: {incoming}')
    # This unchanged helper explicitly clears return status on the dated path.
    if code[0x2632-origin:0x2638-origin] != bytes.fromhex('04c004601066'):
        raise ValueError('Unexpected month/day return contract')
    for address, old_hex, replacement in CHANGES:
        offset = address - origin
        old_full = bytes.fromhex(old_hex)
        if code[offset:offset + len(old_full)] != old_full or len(old_full) != len(replacement):
            raise ValueError('Unexpected FILMAP code/template boundary')
        pos = meta['first_record'] * 256 + offset
        if target[pos:pos + len(old_full)] != old_full:
            raise ValueError('Overlapping FILMAP edits')
        for start in range(0, len(replacement), 16):
            old, new = old_full[start:start + 16], replacement[start:start + 16]
            off, native = offset + start, address + start
            old_flags = base.flags(bitmap, off, len(new) // 2)
            new_flags = [native + 2 * i in NEW_ADDRESS_WORDS for i in range(len(new) // 2)]
            absolute = meta['first_record'] * 256 + off
            target[absolute:absolute + len(new)] = new
            for i, flag in enumerate(new_flags):
                bit = off // 2 + i
                p = meta['first_record'] * 256 + meta['length'] + bit // 8
                mask = 0x80 >> (bit % 8)
                target[p] = (target[p] | mask) if flag else (target[p] & ~mask)
            edits.append({'task': 'FILMAP', 'address': native, 'offset': off,
                          'old': old.hex(), 'new': new.hex(), 'old_relocation': old_flags,
                          'new_relocation': new_flags,
                          'checksum': reduce(xor, [word(new, i) for i in range(0, len(new), 2)], 0)})
    return edits, bytes(target), tasks
