#!/usr/bin/env python3
"""EXPERIMENTAL sealed-primary cutover model; no host disk-write API.

Only the pinned checkpoint07 code profile and its 228 ZERO dates are supported.
A normal relative-file header carries transaction identity, not reserved bits.
This is a closed-coordinator seal, NOT an OS-enforced general import firewall.
Frederico Carlos Wilhelms; TI, Dave Pitts and original contributors.
Academia Co-scientist / Academia.edu, GPT-6.1 Sol; remote headless Linux.
"""
from functools import reduce
from operator import xor
import re
import dx10_packed_date_review as review
from dx10_image import word

NAMES = tuple(review.LIBRARIES)
SOURCE_HASHES = dict(review.LIBRARIES, **{'S$PROGA': 'a143684ffc06ce12fc793bd333f4f1f1518982f920c51fcd6c74aabd2d303a5a'})
COUNTS = {'S$IMAGES': 40, 'S$PROGA': 169, 'S$SDS$': 19}
MAGIC = b'E76CUT01'
STATES = {1: 'PREPARED', 2: 'COMMITTED', 3: 'DATA_ROLLED_BACK', 4: 'ROLLING_BACK', 5: 'ORIGINAL_CODE_RESTORED'}


def numbers(data):
    if not data or len(data) % 2: raise ValueError('Expected nonempty whole words')
    # Short notation keeps the native SCI field within the proven47 characters.
    return ','.join('>' + format(word(data, n), 'X') if word(data, n) else '0' for n in range(0, len(data), 2))


def mrf_fields(library, record, byte_offset, old, new, wrong_checksum=False):
    if not re.fullmatch(r'[A-Z0-9$]{1,8}', library): raise ValueError('Unsupported root filename')
    if type(record) is not int or record < 0 or type(byte_offset) is not int or byte_offset < 0 or byte_offset % 2:
        raise ValueError('Expected aligned nonnegative physical byte address')
    if len(old) != len(new) or byte_offset + len(new) > 256: raise ValueError('MRF window outside256-byte physical record')
    before, after = numbers(old), numbers(new)
    if max(len(before), len(after)) > 47: raise ValueError('MRF expression exceeds proven SCI width')
    checksum = reduce(xor, (word(new, i) for i in range(0, len(new), 2)), 0) ^ int(wrong_checksum)
    return ['ST01', str(record), str(byte_offset), before, after, '>' + format(checksum, '04X')]


def profile(libraries, source_format, pins=SOURCE_HASHES, counts=COUNTS):
    if source_format != 'original-1900': raise ValueError('Explicit original-1900 authority required')
    if set(libraries) != set(NAMES): raise ValueError('Require exactly the three pinned root libraries')
    result = {}
    for name in NAMES:
        source = libraries[name]
        inv = review.inventory(source, pins[name])
        if len(inv['segments']) != counts[name] or inv['date_word_counts'] != {'0000': counts[name]}:
            raise ValueError('Only reviewed all-zero initial profile supported; no generic import')
        target = bytearray(source); changes = []
        for row in inv['segments']:
            descriptor_record = next(dr for kind, dr, *_ in review.TABLES if kind == row['kind'])
            pos = descriptor_record * 256 + row['id'] * 16 + 6
            target[pos:pos + 2] = review.plan_floor_migration(0, source_format).to_bytes(2, 'big')
            changes.append({'kind': row['kind'], 'id': row['id'], 'name': row['name'], 'position': pos})
        edits = []
        for row in sorted(changes, key=lambda x: x['position']):
            pos = row['position']; record, offset = divmod(pos, 256)
            # Include the unique first-image-record word before the date. Never
            # cross physical records or write other descriptor fields differently.
            start, end = record * 256 + offset - 2, pos + 2
            if edits and edits[-1]['record'] == record:
                prior = edits[-1]; lo = record * 256 + prior['byte_offset']
                old, new = source[lo:end], bytes(target[lo:end])
                if max(len(numbers(old)), len(numbers(new))) <= 47:
                    prior.update(old=old.hex(), new=new.hex()); prior['members'].append(row['name']); continue
            edits.append({'library': name, 'record': record, 'byte_offset': offset - 2,
                          'old': source[start:end].hex(), 'new': bytes(target[start:end]).hex(), 'members': [row['name']]})
        for edit in edits: mrf_fields(name, edit['record'], edit['byte_offset'], bytes.fromhex(edit['old']), bytes.fromhex(edit['new']))
        result[name] = {'before': source, 'after': bytes(target), 'rows': changes, 'edits': edits,
                        'before_sha256': review.digest(source), 'after_sha256': review.digest(target), 'count': len(changes)}
    return result


def check_floor_listing(data, library, plan, date):
    lines = decode_listing(data)
    if ('FILE MAP OF SYS300.' + library) not in lines[0]: raise ValueError('Native MPF pathname mismatch')
    header = f"{date.strftime('%A').upper()}, {date.strftime('%b').upper()} {date.day:02d}, {date.year}."
    if not any(header in line for line in lines[:4]): raise ValueError('Native MPF header mismatch')
    expected = {(r['kind'], r['id']): r['name'] for r in plan[library]['rows']}
    seen = set(); kind = None
    for line in lines:
        for title, value in [('TASKS:', 'task'), ('PROCEDURES:', 'procedure'), ('OVERLAYS:', 'overlay')]:
            if line.startswith(title): kind = value
        row = re.match(r'^[ *]([0-9A-F]{2})  (.{8})', line)
        if row:
            key = (kind, int(row[1], 16))
            if key in seen or expected.get(key) != row[2].rstrip(): raise ValueError('Unexpected/duplicate native MPF member')
            if not re.fullmatch(r' *1/ *1/1976', line[70:80]): raise ValueError('Native MPF floor date/column mismatch')
            seen.add(key)
    if seen != set(expected): raise ValueError('Missing native MPF active members')
    return {'library': library, 'verified_members': len(seen), 'decoded_lines': len(lines),
            'encoded_sha256': review.digest(data), 'header': header, 'date': '1976-01-01'}


def ledger(plan, state):
    if state not in STATES: raise ValueError('Unknown cutover state')
    header = bytearray(256); header[:8] = MAGIC
    for offset, value in [(8, state), (10, 1900), (12, 1976), (14, sum(plan[n]['count'] for n in NAMES))]:
        header[offset:offset + 2] = value.to_bytes(2, 'big')
    for index, name in enumerate(NAMES):
        p = 16 + index * 80; item = plan[name]
        header[p:p + 8] = name.encode().ljust(8, b' ')
        header[p + 8:p + 10] = item['count'].to_bytes(2, 'big')
        header[p + 12:p + 44] = bytes.fromhex(item['before_sha256'])
        header[p + 44:p + 76] = bytes.fromhex(item['after_sha256'])
    return bytes(header)


def assess(libraries, header, plan, original_hashes=review.LIBRARIES):
    if not isinstance(header, bytes) or len(header) != 256: raise ValueError('Missing/truncated authoritative ledger header')
    state = word(header, 8)
    if header != ledger(plan, state): raise ValueError('Foreign/damaged ledger or unsupported profile')
    if set(libraries) != set(NAMES): raise ValueError('Missing/extra library')
    done, total = 0, 0
    for name in NAMES:
        data = libraries[name]; item = plan[name]
        if state == 5:
            if review.digest(data) != original_hashes[name]: raise ValueError('Original-code rollback hash mismatch')
            total += item['count']; continue
        if len(data) != len(item['before']): raise ValueError('Changed library extent/length')
        projected = bytearray(data)
        for row in item['rows']:
            pos = row['position']; value = word(data, pos)
            if value not in (0, 1): raise ValueError('Unexpected date; no automatic source-epoch inference')
            done += value; total += 1; projected[pos:pos + 2] = b'\0\0'
        if bytes(projected) != item['before']: raise ValueError('Changed code/name/flags/bitmap/inactive/reserved/padding bytes')
        if state == 2 and data != item['after']: raise ValueError('Committed seal rejects restored/mixed/changed library')
        if state == 3 and data != item['before']: raise ValueError('Data rollback incomplete')
    return {'state': STATES[state], 'converted_dates': done, 'total_dates': total,
            'sealed_cutover_complete': state == 2, 'primary_use_approved': False,
            'resume_direction': 'forward' if state == 1 else ('rollback' if state == 4 else None)}


def resume_plan(libraries, header, plan):
    status = assess(libraries, header, plan)
    if status['resume_direction'] is None: raise ValueError('Not a resumable prepared/rollback transaction')
    desired_key = 'after' if status['resume_direction'] == 'forward' else 'before'
    edits = []
    for name in NAMES:
        for edit in plan[name]['edits']:
            lo = edit['record'] * 256 + edit['byte_offset']; length = len(bytes.fromhex(edit['old']))
            current = libraries[name][lo:lo + length]; desired = plan[name][desired_key][lo:lo + length]
            if current != desired: edits.append(dict(edit, old=current.hex(), new=desired.hex()))
    return edits


def transition(libraries, header, plan, target_state, original_hashes=review.LIBRARIES):
    status = assess(libraries, header, plan, original_hashes)
    source = word(header, 8)
    if (source, target_state) not in {(1, 2), (2, 4), (4, 3), (3, 5)}: raise ValueError('Refused state transition/double migration')
    if target_state == 2 and status['converted_dates'] != status['total_dates']: raise ValueError('Cannot commit incomplete conversion')
    if target_state == 3 and status['converted_dates']: raise ValueError('Cannot finish incomplete rollback')
    if target_state == 5:
        # The caller must separately verify native code inverse, then assess the
        # resulting state5 against the original full hashes before accepting it.
        pass
    return ledger(plan, target_state)


def decode_listing(data, size=768):
    """Bounded native blank-suppressed80-column records, including continuations."""
    rows = []; pending = False
    if not data or size != 768: raise ValueError('Unsupported native text record size')
    for off in range(0, len(data), size):
        block = data[off:off + size]
        if len(block) < 2: raise ValueError('Truncated physical text header')
        flags = word(block, 0)
        if flags & 0x3fff or bool(flags & 0x8000) != pending: raise ValueError('Invalid physical continuation chain')
        p = 2; first = True; fragments = 0
        while p + 2 <= len(block):
            # Native full physical buffers can retain 2/4 stale trailing bytes:
            # no nonempty framed fragment fits(length+>=1byte+pad+trailer=6).
            # This is NOT permission to ignore malformed complete fragments or
            # a truncated partial final physical record.
            if len(block) == size and len(block) - p < 6: break
            n = word(block, p)
            if not n: break
            padded = (n + 1) & ~1
            if p + 4 + padded > len(block) or word(block, p + 2 + padded) != n: raise ValueError('Invalid text subrecord length/trailer')
            fragment = block[p + 2:p + 2 + padded]
            if first and pending:
                if not rows: raise ValueError('Continuation without logical predecessor')
                rows[-1] += fragment
            else: rows.append(fragment)
            if len(rows[-1]) > 192: raise ValueError('Oversized encoded text row')
            first = False; fragments += 1; p += 4 + padded
        pending = bool(flags & 0x4000)
        if pending and not fragments: raise ValueError('Empty continuing physical record')
    if pending: raise ValueError('Unterminated logical row')
    result = []
    for row in rows:
        text = bytearray(); p = 0
        while p < len(row):
            if p + 2 > len(row): raise ValueError('Truncated blank-run pair')
            blanks, literals = row[p:p + 2]; p += 2
            if p + 2 * literals > len(row): raise ValueError('Literal run exceeds logical row')
            text.extend(b'  ' * blanks); text.extend(row[p:p + 2 * literals]); p += 2 * literals
            if len(text) > 80: raise ValueError('Logical output exceeds80columns')
        if any(c < 32 or c > 126 for c in text): raise ValueError('Nontext logical output')
        result.append(text.decode('ascii').ljust(80))
    return result
