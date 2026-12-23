#!/usr/bin/env python3
"""Read-only bounded DX10 catalog reader. Python standard library only.

Frederico Carlos Wilhelms; developed with Academia Co-scientist / Academia.edu,
GPT-6.1 Sol, remote Linux. TI, Dave Pitts and original contributors retain their
respective authorship. FDR field reference: Raphael Nabet, MAME ti990hd.cpp
(BSD-3-Clause); new Python implementation, no vendor source copied.
Program-table layout follows the project's earlier dx10_packed_date_review.py.
Not a filesystem checker, disk editor, installer, or proof of tool readiness.
"""
import argparse
from collections import Counter
import gzip
import hashlib
import json
from pathlib import Path
import struct

LIMIT = 300_000_000

def sha(data):
    return hashlib.sha256(data).hexdigest()

def u16(data, p):
    if p < 0 or p + 2 > len(data):
        raise ValueError('word out of range')
    return int.from_bytes(data[p:p+2], 'big')

def u32(data, p):
    if p < 0 or p + 4 > len(data):
        raise ValueError('long word out of range')
    return int.from_bytes(data[p:p+4], 'big')

def name(data):
    s = data.rstrip(b' ')
    if not s or any(c < 33 or c > 126 or c == 46 for c in s):
        raise ValueError('invalid or unsupported name')
    return s.decode('ascii')

class Disk:
    def __init__(self, data):
        self.data = data
        if len(data) < 272:
            raise ValueError('short container')
        c, h, packed, size = struct.unpack('>4I', data[:16])
        overhead, sectors = packed >> 8, packed & 255
        if not (1 <= c <= 2047 and 1 <= h <= 31 and sectors and size in (256, 288, 512)):
            raise ValueError('unsupported geometry')
        self.size, self.stride = size, size + overhead
        self.sectors = c*h*sectors
        if len(data) != 16 + self.sectors*self.stride:
            raise ValueError('container length/geometry mismatch')
        self.geometry = dict(cylinders=c, heads=h, sectors_per_track=sectors,
                             sector_bytes=size, sector_overhead=overhead)
        sc0 = self.sector(0)
        self.label = name(sc0[:8])
        self.spa = u16(sc0, 68)
        self.prs = u16(sc0, 66)
        self.root = u16(sc0, 64)*self.spa
        if self.spa < 1 or not 134 <= self.prs <= size:
            raise ValueError('unsupported root record geometry')
        self.rows, self.dirs, self.errors, self.programs = [], [], [], []
        self.visited = set()
        self.fdrs = {}

    def sector(self, n):
        if not 0 <= n < self.sectors:
            raise ValueError('sector outside container')
        start = 16 + n*self.stride
        return self.data[start:start+self.size]

    def allocation(self, f):
        # Supported FDRs use the inline SAT at byte 70, or no SAT.
        if u16(f, 28) not in (0, 70):
            raise ValueError('unsupported secondary-table offset')
        ext = [(u16(f, 22), u16(f, 24))]
        if u16(f, 28) == 70:
            ended = False
            for p in range(70, 134, 4):
                length, start = u16(f, p), u16(f, p+2)
                if length == 0:
                    if start:
                        raise ValueError('nonzero empty secondary extent')
                    ended = True
                else:
                    if ended:
                        raise ValueError('secondary extent after terminator')
                    ext.append((length, start))
        intervals, parts = [], []
        for length, start in ext:
            lo, hi = start*self.spa, (start+length)*self.spa
            if not length or lo < 1 or hi > self.sectors:
                raise ValueError('extent outside container or empty')
            if any(lo < b and a < hi for a, b in intervals):
                raise ValueError('overlapping file extents')
            intervals.append((lo, hi))
            parts.extend(self.sector(s) for s in range(lo, hi))
        return b''.join(parts)

    def file_records(self, f):
        prs = u16(f, 18)
        if prs < 1 or prs > 32768:
            raise ValueError('unsupported physical record size')
        data = self.allocation(f)
        # For unblocked program files the physical EOM is recorded in BKM.
        n, tail = u32(f, 36), u16(f, 40)
        if tail > prs:
            raise ValueError('invalid partial-record offset')
        count = n + bool(tail)
        if not count or count*prs > len(data):
            raise ValueError('record count exceeds allocation')
        return data[:count*prs]

    def error(self, path, stage, e):
        self.errors.append(dict(path=path, stage=stage, error=str(e)))

    def walk(self, base=None, path=None, parent_fdr=None, ancestors=()):
        base = self.root if base is None else base
        path = self.label if path is None else path
        try:
            if len(ancestors) > 24 or base in ancestors or base in self.visited:
                raise ValueError('directory cycle, shared directory, or depth limit')
            self.visited.add(base)
            data = self.allocation(parent_fdr) if parent_fdr else None
            def rec(i):
                if data is None:
                    return self.sector(base+i)
                p = i*self.size
                if p+self.size > len(data):
                    raise ValueError('directory record outside allocation')
                return data[p:p+self.size]
            dor = rec(0)
            capacity, used, free, temporary = (u16(dor, p) for p in (0,2,4,6))
            if not 0 < capacity <= 10000:
                raise ValueError('invalid directory capacity')
            dn = name(dor[8:16])
            if dn != ('VCATALOG' if parent_fdr is None else path.split('.')[-1]):
                raise ValueError('directory overhead name mismatch')
            self.dirs.append(dict(path=path, sector=base, capacity=capacity,
                                  reported_used=used, reported_free=free,
                                  temporary=temporary, observed=0))
            directory = self.dirs[-1]
            local = {}
            for i in range(1, capacity+1):
                f = rec(i)
                if f[4:12] == b' '*8 or f[4:12] == b'\0'*8:
                    continue
                try:
                    nm = name(f[4:12]); flags = u16(f, 16)
                    usage = flags >> 14
                    kind = ('CHANNEL' if flags & 1 else 'ALIAS' if flags & 16 else
                            {1:'DIR',2:'PRO',3:'IMG'}.get(usage,
                            {0:'UNKNOWN',1:'SEQ',2:'REL',3:'KIF'}[(flags >> 9) & 3]))
                    row = dict(path=path+'.'+nm, parent=path, name=nm, kind=kind,
                               directory_record=i, flags=f'{flags:04X}',
                               physical_record_size=u16(f,18), logical_record_size=u16(f,20),
                               eom_records=u32(f,32), eom_blocks=u32(f,36),
                               partial_offset=u16(f,40), fdr_sha256=sha(f))
                    if nm in local:
                        raise ValueError('duplicate directory name')
                    local[nm] = (row, f)
                    self.rows.append(row); self.fdrs[row['path']] = f
                    directory['observed'] += 1
                except ValueError as e:
                    self.error(path+f'.<record-{i}>', 'descriptor', e)
            alias_count = sum(r['kind'] in ('ALIAS','CHANNEL') for r,f in local.values())
            directory['alias_channel_count'] = alias_count
            if directory['observed'] - alias_count != used:
                self.error(path, 'directory-count', f'used={used}, primary observed={directory["observed"]-alias_count}')
            if used + alias_count + free + temporary != capacity:
                self.error(path, 'directory-count', 'primary+aliases+free+temporary differs from capacity')
            by_record = {r['directory_record']:(r,f) for r,f in local.values()}
            for row, f in local.values():
                try:
                    if row['kind'] in ('ALIAS','CHANNEL'):
                        ident = u16(f,32)
                        if ident not in by_record:
                            raise ValueError('alias/channel target missing')
                        target, _ = by_record[ident]
                        if target['kind'] in ('ALIAS','CHANNEL'):
                            raise ValueError('alias chain unsupported')
                        row['target'] = target['path']
                    elif row['kind'] == 'DIR':
                        child = u16(f,24)*self.spa
                        if path == self.label and row['name'] == 'VCATALOG' and child == self.root:
                            row['root_self_reference'] = True
                        else:
                            if not 134 <= u16(f,18) <= self.size:
                                raise ValueError('unsupported directory record size')
                            self.walk(child, row['path'], f, ancestors+(base,))
                    elif row['kind'] == 'PRO':
                        self.programs.append(program(row['path'], self.file_records(f)))
                except ValueError as e:
                    self.error(row['path'], 'member-map' if row['kind']=='PRO' else 'traversal', e)
        except ValueError as e:
            self.error(path, 'directory', e)

    def report(self):
        self.walk()
        return dict(scope='Allocated catalog entries and supported program-member tables; no deleted/unallocated recovery, no execution.',
                    sha256=sha(self.data), bytes=len(self.data), label=self.label,
                    geometry=self.geometry, sectors_per_adu=self.spa,
                    directory_count=len(self.dirs), entry_counts=dict(Counter(r['kind'] for r in self.rows)),
                    directories=self.dirs, entries=self.rows, program_files=self.programs,
                    errors=self.errors, supported_catalog_walk_complete=not self.errors)


def program(path, data):
    # Derive each name/descriptor table from the header, not a fixed 256-ID assumption.
    if len(data)%256 or len(data)<256:
        raise ValueError('unsupported program-file record size')
    rows = []; occupied = []
    for kind, p, bitmap in [('task',212,0x54),('procedure',216,0x74),('overlay',220,0xb4)]:
        maximum, descriptor_record = data[p], u16(data,p+2)
        if data[p+1] != 0:
            raise ValueError('unsupported program-table header flags')
        if not 1 <= maximum <= 255 or descriptor_record < 1:
            raise ValueError('unsupported program-table header')
        name_records = (8*(maximum+1)+255)//256
        nr = descriptor_record-name_records
        if nr < 1 or (descriptor_record*256+(maximum+1)*16)>len(data):
            raise ValueError('program-table bounds')
        if not data[bitmap]&0x80:
            raise ValueError('reserved member-zero bitmap missing')
        if any(data[descriptor_record*256:descriptor_record*256+16]):
            raise ValueError('nonempty reserved member zero')
        for ident in range(1,maximum+1):
            dp = descriptor_record*256+ident*16
            desc = data[dp:dp+16]
            active = bool(u16(desc,2)&0x100)
            mapped = bool(data[bitmap+ident//8]&(0x80>>(ident%8)))
            if active != mapped:
                raise ValueError('program occupancy mismatch')
            if not active:
                continue
            length, first = u16(desc,0), u16(desc,4)
            end = first+(length+255)//256
            table_end = max(u16(data,x+2)+(data[x]+1+15)//16 for x in (212,216,220))
            if not length or first<table_end or end*256>len(data):
                raise ValueError('member payload outside program file or overlaps tables')
            if any(first<b and a<end for a,b in occupied):
                raise ValueError('overlapping program-member payloads')
            occupied.append((first,end))
            nm = name(data[nr*256+ident*8:nr*256+(ident+1)*8])
            rows.append(dict(kind=kind, id_hex=f'{ident:02X}', name=nm,
                             length=length, first_record=first,
                             flags=f'{u16(desc,2):04X}',
                             payload_sha256=sha(data[first*256:first*256+length])))
    return dict(path=path, stream_sha256=sha(data), records=len(data)//256,
                counts=dict(Counter(r['kind'] for r in rows)), members=rows)


def decode_text(disk, path):
    """Decode supported BS SEQ length-framed text; no implicit raw-string fallback."""
    f = disk.fdrs[path]
    if u16(f,16) & 0xF600 != 0x1200:
        raise ValueError('not a supported BS SEQ text file')
    prs = u16(f,18)
    data = disk.file_records(f)
    rows = []; pending = False
    for off in range(0,len(data),prs):
        block = data[off:off+prs]; flags = u16(block,0)
        if flags & 0x3fff or bool(flags & 0x8000) != pending:
            raise ValueError('invalid text continuation flags')
        pos = 2; first = True; fragments = 0
        while pos+2 <= len(block):
            if len(block)-pos < 6:
                break
            n = u16(block,pos)
            if not n:
                break
            padded = (n+1)&~1
            if pos+4+padded>len(block) or u16(block,pos+2+padded)!=n:
                raise ValueError('text fragment length/trailer mismatch')
            fragment = block[pos+2:pos+2+padded]
            if first and pending:
                if not rows:
                    raise ValueError('missing continuation predecessor')
                rows[-1] += fragment
            else:
                rows.append(fragment)
            first = False; fragments += 1; pos += 4+padded
        pending = bool(flags & 0x4000)
        if pending and not fragments:
            raise ValueError('empty continuing record')
    if pending:
        raise ValueError('unfinished continuation')
    result = []
    for row in rows:
        pos = 0; text = bytearray()
        while pos < len(row):
            if pos+2 > len(row):
                raise ValueError('short blank-run pair')
            blanks,literals = row[pos:pos+2]; pos += 2
            if pos+2*literals>len(row):
                raise ValueError('blank-run literal overflow')
            text.extend(b'  '*blanks); text.extend(row[pos:pos+2*literals]); pos += 2*literals
            if len(text)>32768:
                raise ValueError('oversized logical line')
        if any(c<32 or c>126 for c in text):
            raise ValueError('non-ASCII text')
        result.append(text.decode('ascii').rstrip())
    return result


def load(path):
    p = Path(path)
    with p.open('rb') as stream:
        source = stream.read(LIMIT+1)
    if len(source)>LIMIT:
        raise ValueError('source exceeds safety size limit')
    if source[:2] == b'\x1f\x8b':
        with gzip.open(p,'rb') as stream:
            data = stream.read(LIMIT+1)
    else:
        data = source
    if len(data)>LIMIT:
        raise ValueError('expanded image exceeds safety size limit')
    return data, sha(source)


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument('--image',required=True)
    ap.add_argument('--expect-sha256',required=True,help='Expanded image hash; explicit identity required')
    ap.add_argument('--output',required=True,help='New JSON report; never overwrite')
    args = ap.parse_args()
    if Path(args.output).exists():
        ap.error('output exists')
    data, source_hash = load(args.image)
    if sha(data)!=args.expect_sha256:
        ap.error('expanded image SHA256 mismatch')
    d = Disk(data); result = d.report()
    result['source'] = str(args.image); result['source_sha256'] = source_hash
    result['reader_sha256'] = sha(Path(__file__).read_bytes())
    # Re-read identity, not merely mtime/size. Requires a closed/offline snapshot.
    again, after = load(args.image)
    if after != source_hash or sha(again)!=sha(data):
        ap.error('source changed during inspection')
    result['source_recheck_passed'] = True
    with Path(args.output).open('x') as out:
        json.dump(result,out,indent=2); out.write('\n')
    print(json.dumps({k:result[k] for k in ('label','directory_count','entry_counts','supported_catalog_walk_complete','errors')},indent=2))
    if result['errors']:
        raise SystemExit(2)

if __name__=='__main__':
    main()
