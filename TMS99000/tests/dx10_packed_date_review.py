#!/usr/bin/env python3
"""Read-only original-SYS300 inventory and explicit-format date arithmetic.

No disk/descriptor write API or native installer. Only the three pinned root
program libraries and their observed 256-ID layout are supported by the CLI.
New-format arithmetic is a design model, not format detection or acceptance.
Frederico Carlos Wilhelms; TI, Dave Pitts and original contributors.
Academia Co-scientist / Academia.edu, GPT-6.1 Sol; remote headless Linux.
"""
import argparse
import calendar
from collections import Counter
import gzip
import hashlib
import json
from pathlib import Path
import tempfile

from dx10_image import Image, SIZE, word

COMPRESSED_SHA = 'a6d2267ecabb95d8258e86a02b47819888a8acdc2c50054d0ee7572e4d45e6dc'
IMAGE_SHA = '6e56c9aaca05839b4bd5cb1b5731c672a6ccf04b85b2dc4ad489ebe07ddd2046'
LIBRARIES = {
    'S$IMAGES': '379df7d497cc0fb82c2d263cb5b1a394fd2887209ee0bca07ca537ffbcdaa9b6',
    'S$PROGA': 'ad021936081a69196d2a238b914d937dcb5cb8eb0dda8657509d32b4ad8f4222',
    'S$SDS$': '9367525a98b2597613b437c7669cf075203d3dad8ab05245a492de42ce38688f',
}
FORMATS = {'original-1900': (1900, 2027), 'revised-1976': (1976, 2099)}
# kind, descriptor-record, name-record, occupancy-bitmap byte, unused flag mask
TABLES = [('task', 9, 1, 0x54, 0x001f),
          ('procedure', 33, 25, 0x74, 0xce8f),
          ('overlay', 57, 49, 0xb4, 0x6eff)]
LAYOUT = bytes.fromhex('ff000009ff000021ff00003902fd00000049')


def digest(data):
    return hashlib.sha256(data).hexdigest()


def integer(value):
    if type(value) is not int:
        raise ValueError('Expected integer, not implicit coercion')
    return value


def bounds(fmt):
    if fmt not in FORMATS:
        raise ValueError('Explicit known date format required; no automatic epoch')
    return FORMATS[fmt]


def encode_date(year, day, fmt):
    """Pure integer model only. None/None represents unknown (word zero)."""
    lo, hi = bounds(fmt)
    if year is None and day is None:
        return 0
    year, day = integer(year), integer(day)
    if not lo <= year <= hi:
        raise ValueError('Year outside format/support range')
    if not 1 <= day <= 365 + calendar.isleap(year):
        raise ValueError('Invalid day of year')
    return ((year - lo) << 9) | day


def decode_date(packed, fmt):
    lo, _ = bounds(fmt)
    packed = integer(packed)
    if not 0 <= packed <= 65535:
        raise ValueError('Expected unsigned word')
    if packed == 0:
        return None, None
    year, day = lo + (packed >> 9), packed & 511
    # Also checks that physically encodable 2100..2103 are NOT supported.
    encode_date(year, day, fmt)
    return year, day


def plan_date_conversion(packed, source_format, target_format):
    """Strict codec/inverse model, NOT the approved floor-migration policy."""
    bounds(target_format)
    year, day = decode_date(packed, source_format)
    return encode_date(year, day, target_format)


def apply_date_floor(year, day):
    """Approved calendar policy; pure model, not an FDR or media writer.

    None/None means unknown. Valid dates before 1976-01-01 and unknowns
    become 1976/day1. Later supported calendar dates retain their meaning.
    Malformed dates and years beyond 2099 are refused, never wrapped.
    """
    if year is None and day is None:
        return 1976, 1
    year, day = integer(year), integer(day)
    if not 1 <= year <= 2099 or not 1 <= day <= 365 + calendar.isleap(year):
        raise ValueError('Invalid/unsupported source calendar date')
    return (1976, 1) if year < 1976 else (year, day)


def plan_floor_migration(packed, source_format):
    """Approved policy to revised format; explicit source epoch still required.

    Zero is stamped, NOT preserved as unknown. No file/descriptor is written.
    """
    year, day = apply_date_floor(*decode_date(packed, source_format))
    return encode_date(year, day, 'revised-1976')


def inventory(data, expected_sha=None):
    if expected_sha is not None and digest(data) != expected_sha:
        raise ValueError('Program-library SHA256 mismatch')
    if len(data) % 256 or len(data) < 85 * 256:
        raise ValueError('Unsupported/truncated record allocation')
    if data[212:230] != LAYOUT:
        raise ValueError('Unsupported program-library directory layout')
    # 765 holes, two-byte count, starting record73, offset0 => first image85.
    rows, hits, occupied = [], [], []
    for kind, dr, nr, bitmap, unused_mask in TABLES:
        if not data[bitmap] & 0x80:
            raise ValueError('Reserved ID-zero occupancy bit missing')
        if any(data[dr * 256:dr * 256 + 16]):
            raise ValueError('Nonempty ID-zero descriptor')
        for ident in range(1, 256):
            pos = dr * 256 + ident * 16
            desc = data[pos:pos + 16]
            flags = word(desc, 2)
            active = bool(flags & 0x0100)
            mapped = bool(data[bitmap + ident // 8] & (0x80 >> (ident % 8)))
            if active != mapped:
                raise ValueError('Occupancy bitmap/descriptor disagreement')
            if not active:
                continue
            name = data[nr * 256 + ident * 8:nr * 256 + (ident + 1) * 8]
            if not name.strip(b' ') or any(c < 32 or c > 126 for c in name):
                raise ValueError('Unsupported active segment name')
            length, first = word(desc, 0), word(desc, 4)
            end = first + (length + 255) // 256
            if not length or first < 85 or end > len(data) // 256:
                raise ValueError('Segment image outside supported library')
            if any(first < b and a < end for a, b in occupied):
                raise ValueError('Overlapping active segment image records')
            occupied.append((first, end))
            code = data[first * 256:first * 256 + length]
            row = {'kind': kind, 'id': ident, 'name': name.decode().rstrip(),
                   'date_word': f'{word(desc, 6):04X}', 'flags': f'{flags:04X}',
                   'unused_flags_set': f'{flags & unused_mask:04X}',
                   'length': length, 'first_record': first,
                   'link_origin': word(desc, 8), 'image_sha256': digest(code)}
            rows.append(row)
            for p in range(0, len(code) - 3, 2):
                op, value = word(code, p), word(code, p + 2)
                if 0x0220 <= op <= 0x022f and value in (1900, 65536 - 1900):
                    # Opcode-shaped matches are leads, not execution/callgraph proof.
                    hits.append({'kind': kind, 'id': ident, 'name': row['name'],
                                 'offset': p, 'linked_address': word(desc, 8) + p,
                                 'words': [f'{op:04X}', f'{value:04X}'],
                                 'following_word': f'{word(code, p + 4):04X}'
                                 if p + 6 <= len(code) else None})
    return {'sha256': digest(data), 'records': len(data) // 256,
            'active_counts': dict(Counter(r['kind'] for r in rows)),
            'date_word_counts': dict(Counter(r['date_word'] for r in rows)),
            'unused_flag_nonzero_count': sum(r['unused_flags_set'] != '0000' for r in rows),
            'record_zero_reserved_nonzero_offsets':
                [p for p in list(range(2, 20)) + list(range(230, 256)) if data[p]],
            'segments': rows, 'epoch_arithmetic_candidates': hits}


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument('--input', type=Path, required=True, help='Pinned original DS10_0.DSK.gz')
    ap.add_argument('--evidence', type=Path, required=True, help='New JSON report; refuses overwrite')
    args = ap.parse_args()
    if args.evidence.exists():
        ap.error('Evidence already exists')
    if digest(args.input.read_bytes()) != COMPRESSED_SHA:
        ap.error('Original compressed input SHA256 mismatch')
    with tempfile.TemporaryDirectory(prefix='dx10-packed-review-') as temp:
        with gzip.open(args.input, 'rb') as stream:
            data = stream.read(SIZE + 1)
        if len(data) != SIZE or digest(data) != IMAGE_SHA:
            ap.error('Expanded original input size/SHA256 mismatch')
        path = Path(temp) / 'original.dsk'
        path.write_bytes(data)  # byte-identical private copy, never a correction
        image = Image(path, IMAGE_SHA)
        result = {name: inventory(b''.join(image.records(name)), sha)
                  for name, sha in LIBRARIES.items()}
    if digest(args.input.read_bytes()) != COMPRESSED_SHA:
        ap.error('Original input changed during read-only inventory')
    report = {'scope': 'Read-only original SYS300, three ROOT program libraries only; not a migration or native acceptance',
              'compressed_sha256_before_and_after': COMPRESSED_SHA,
              'expanded_sha256': IMAGE_SHA,
              'selected_revised_epoch': '1976-01-01',
              'format_marker_selected': False, 'native_migration_implemented': False,
              'libraries': result,
              'candidate_scan_limit': 'Aligned AI Rn,+/-1900 shapes only; includes unrelated conversions and may miss other readers/writers. Not an exhaustive callgraph.',
              'unknown_date_limit': 'Zero observed and preserved by model; complete native sentinel semantics still require verification.',
              'source_sha256': {n: digest(Path(__file__).with_name(n).read_bytes())
                                for n in ['dx10_packed_date_review.py', 'dx10_image.py']}}
    args.evidence.parent.mkdir(parents=True, exist_ok=True)
    with args.evidence.open('x') as output:
        json.dump(report, output, indent=2)
        output.write('\n')
    print(json.dumps({n: {'active_counts': r['active_counts'],
                         'date_word_counts': r['date_word_counts']}
                      for n, r in result.items()}, indent=2))


if __name__ == '__main__':
    main()
