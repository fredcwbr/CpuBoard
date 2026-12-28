#!/usr/bin/env python3
"""Bounded READ-ONLY DX10 DS300 inspection; not a general filesystem driver.

Supports the retained 256-byte-record S$PROGA layout only. No write API,
extraction CLI, payloads, or host-image correction mechanism is provided.
FDR allocation fields cross-checked with Raphael Nabet's BSD-3-Clause MAME
 ti990hd.cpp; implementation is new, not copied vendor code.
Frederico Carlos Wilhelms; Dave Pitts / original contributors.
Academia Co-scientist / Academia.edu, GPT-6.1 Sol, remote headless Linux.
"""
import hashlib
from pathlib import Path

HEADER = bytes.fromhex('00000323000000130000003d00000100')
SIZE = 238253328


def word(data, offset):
    if offset < 0 or offset + 2 > len(data):
        raise ValueError('Word outside buffer')
    return int.from_bytes(data[offset:offset + 2], 'big')


class Image:
    def __init__(self, path, expected_sha256, expected_label='SYS300'):
        # A closed, immutable in-memory snapshot; never opens source for writing.
        self.data = Path(path).read_bytes()
        self.sha256 = hashlib.sha256(self.data).hexdigest()
        if self.sha256 != expected_sha256:
            raise ValueError('Image SHA256 mismatch')
        if len(self.data) != SIZE or self.data[:16] != HEADER:
            raise ValueError('Unsupported DS300 container')
        control = self.sector(0)
        if control[:8].decode('ascii').strip() != expected_label:
            raise ValueError('Volume label mismatch')
        self.spa = word(control, 68)
        if self.spa != 15:
            raise ValueError('Unsupported allocation geometry')
        self.root = word(control, 64) * self.spa
        self.adu = 256 * self.spa

    def sector(self, number):
        if number < 0 or 16 + (number + 1) * 256 > len(self.data):
            raise ValueError('Sector outside image')
        start = 16 + number * 256
        return self.data[start:start + 256]

    def root_file(self, name):
        count = word(self.sector(self.root), 0)
        if not 0 < count < 10000:
            raise ValueError('Unsupported directory size')
        found = []
        for index in range(1, count + 1):
            fdr = self.sector(self.root + index)
            if fdr[4:12].rstrip(b' ') == name.encode('ascii'):
                found.append(fdr)
        if len(found) != 1:
            raise ValueError('Missing or ambiguous root member')
        return found[0]

    def records(self, name='S$PROGA'):
        fdr = self.root_file(name)
        if word(fdr, 18) != 256 or fdr[66] != 1 or fdr[67] != 15:
            raise ValueError('Unsupported program-file record allocation')
        extents = [(word(fdr, 22), word(fdr, 24))]
        ended = False
        for pos in range(70, 134, 4):
            length, start = word(fdr, pos), word(fdr, pos + 2)
            if length == 0:
                ended = True
                if start:
                    raise ValueError('Malformed empty extent')
                continue
            if ended:
                raise ValueError('Non-contiguous extent table')
            extents.append((length, start))
        intervals, chunks = [], []
        for length, start in extents:
            lo, hi = 16 + start * self.adu, 16 + (start + length) * self.adu
            if not length or lo < 16 or hi > len(self.data):
                raise ValueError('Extent outside image')
            if any(lo < b and a < hi for a, b in intervals):
                raise ValueError('Overlapping file extents')
            intervals.append((lo, hi))
            chunks.append(self.data[lo:hi])
        allocated = b''.join(chunks)
        eof = int.from_bytes(fdr[36:40], 'big')
        partial = word(fdr, 40)
        if partial > 256:
            raise ValueError('Invalid partial record')
        count = eof + bool(partial)
        if not count or count * 256 > len(allocated):
            raise ValueError('Record count outside allocation')
        return [allocated[i * 256:(i + 1) * 256] for i in range(count)]

    def task(self, task_id, expected_sha256=None):
        if not isinstance(task_id, int) or not 0 <= task_id <= 255:
            raise ValueError('Task ID outside supported descriptor table')
        records = self.records()
        record = 9 + task_id // 16
        if record >= len(records):
            raise ValueError('Descriptor outside file')
        pos = (task_id % 16) * 16
        descriptor = records[record][pos:pos + 16]
        length, first = word(descriptor, 0), word(descriptor, 4)
        if not length or first < 25 or first + (length + 255) // 256 > len(records):
            raise ValueError('Task extent outside program file')
        image = b''.join(records[first:first + (length + 255) // 256])[:length]
        digest = hashlib.sha256(image).hexdigest()
        if expected_sha256 is not None and digest != expected_sha256:
            raise ValueError('Task SHA256 mismatch')
        return image, {'task_id': task_id, 'length': length, 'sha256': digest,
                       'descriptor_hex': descriptor.hex(), 'first_record': first,
                       'link_origin': word(descriptor, 8)}


def bounded_words(data, offset, count):
    if offset % 2 or count < 1 or count > 32:
        raise ValueError('Expected aligned 1..32-word inspection')
    return [f'{word(data, offset + 2 * i):04X}' for i in range(count)]
