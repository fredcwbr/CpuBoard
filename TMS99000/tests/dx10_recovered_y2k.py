#!/usr/bin/env python3
"""Fixed d8f0 recovered-SYS300 Y2K model; NO host image write/deployment API.

Reuses the reviewed code transforms with an isolated, fixed full-library pin.
Original modules/default guards remain unchanged. Four-library date/ledger
models are host checks only until independently exercised through native I/O.
Frederico Carlos Wilhelms; TI, Dave Pitts/original contributors.
Academia Co-scientist/Academia.edu, GPT-6.1 Sol, remote headless Linux.
"""
import datetime
import hashlib
import re
import types
from functools import reduce
from operator import xor
import dx10_date_candidate as base
import dx10_epoch_candidate as epoch
import dx10_filmap_candidate as filmap
import dx10_mapdsc_candidate as mapdsc
from dx10_image import word

IMAGE_SHA = 'd8f0bd7206450c7eb51f88fae615efc911b17782d5d17c69f52b731872f58dab'
COMPRESSED_SHA = '2db5469830d2c7cc02fda7dd45c6c834b13b6a260359e9313bd07858da2d5718'
READER_SHA = '0f84c542a5f9c30223eb40315930175db0ea1f3526061384812336cbc2fd9fe4'
PATHS = ('SYS300.S$IMAGES', 'SYS300.S$PROGA', 'SYS300.S$SDS$', 'SYS300.S$SYSGEN.DXCMO.S$COMGEN')
ORIGINAL_HASHES = dict(zip(PATHS, (
    '379df7d497cc0fb82c2d263cb5b1a394fd2887209ee0bca07ca537ffbcdaa9b6',
    'd2d2bb6551d369c9b6e17b7d12c989cea9b1b0bf7e3293df6bbb52698c5260a5',
    '531580eecb0a2738984557c2abfc07ab43f94359f3ae27b26a0dd7e5328451f7',
    '31c0da41d65d6ab5ed265348975e011599c0c71e3acece6a97e35ed7ea1281ea')))
CODED_PROGA = '7b244e8a971514660efaf51b5c23871e54c3902c77feb3a207b40fcd2fcc356b'
COUNTS = dict(zip(PATHS, (40, 169, 28, 1)))
MAGIC = b'E76R1101'
STATES = {1:'PREPARED', 2:'COMMITTED', 3:'DATA_ROLLED_BACK', 4:'ROLLING_BACK', 5:'ORIGINAL_CODE_RESTORED'}


def need(ok, message):
    if not ok: raise ValueError(message)


def digest(data): return hashlib.sha256(data).hexdigest()


def reader_module(source):
    need(digest(source) == READER_SHA, 'Unreviewed catalog reader')
    module = types.ModuleType('verified_recovered_y2k_catalog')
    exec(compile(source, 'verified-catalog.py', 'exec'), module.__dict__)
    return module


def libraries(image, source):
    reader = reader_module(source); disk = reader.Disk(image.data); report = disk.report()
    need(report['label'] == 'SYS300' and not report['errors'] and report['supported_catalog_walk_complete'], 'Incomplete catalog')
    need({p['path'] for p in report['program_files']} == set(PATHS), 'Extra/missing allocated program library')
    return {path:disk.file_records(disk.fdrs[path]) for path in PATHS}, report


def code_plan(image):
    need(image.sha256 == IMAGE_SHA and digest(image.data) == IMAGE_SHA, 'Wrong recovered image')
    # A fresh function namespace, NOT a global monkeypatch or arbitrary repin.
    # The only changed binding is this exact recovered whole-PROGA hash; all
    # original task, bitmap, incoming-branch and replacement guards still run.
    namespace = dict(base.plan.__globals__)
    namespace['PROGA_SHA'] = ORIGINAL_HASHES[PATHS[1]]
    recovered_base = types.FunctionType(base.plan.__code__, namespace, 'fixed_recovered_base_plan')
    edits, target, tasks = mapdsc.plan(image, original_plan=lambda im:
        filmap.plan(im, original_plan=lambda inner:epoch.plan(inner, original_plan=recovered_base)))
    need(len(edits) == 24 and digest(target) == CODED_PROGA, 'Unexpected recovered code target')
    return edits, target, tasks


def reencode(value, source_format):
    need(source_format == 'original-1900', 'Explicit original-1900 authority required')
    need(type(value) is int and 0 <= value <= 65535, 'Not a date word')
    if value == 0: return 1
    year, day = 1900 + (value >> 9), value & 511
    need(1 <= day <= (datetime.date(year+1,1,1)-datetime.date(year,1,1)).days, 'Malformed source calendar date')
    when = datetime.date(year,1,1) + datetime.timedelta(days=day-1)
    when = max(when, datetime.date(1976,1,1))
    need(1976 <= when.year <= 2099, 'Unsupported target date')
    return ((when.year-1976) << 9) | when.timetuple().tm_yday


def numbers(data):
    need(data and len(data) % 2 == 0, 'Expected complete words')
    return ','.join(f'>{word(data,i):X}' for i in range(0,len(data),2))


def mrf_fields(path, record, byte_offset, old, new):
    need(isinstance(path,str) and len(path) <= 47 and re.fullmatch(r'SYS300(?:\.[A-Z0-9$]{1,8})+',path), 'Unsupported full pathname')
    need(type(record) is int and record >= 0 and type(byte_offset) is int and byte_offset >= 0 and byte_offset % 2 == 0, 'Bad physical byte address')
    need(len(old) == len(new) and byte_offset + len(new) <= 256, 'MRF window crosses record')
    before, after = numbers(old), numbers(new)
    need(max(len(before),len(after)) <= 47, 'MRF field exceeds reviewed width')
    checksum = reduce(xor,(word(new,i) for i in range(0,len(new),2)),0)
    return ['ST01',f'>{record:X}',f'>{byte_offset:X}',before,after,f'>{checksum:04X}']


def date_profile(streams, reader_source, source_format):
    need(source_format == 'original-1900', 'Explicit original-1900 authority required')
    need(set(streams) == set(PATHS), 'Require all four exact libraries')
    reader = reader_module(reader_source); result = {}
    for path in PATHS:
        source = streams[path]
        pin = CODED_PROGA if path == PATHS[1] else ORIGINAL_HASHES[path]
        need(digest(source) == pin, 'Unsupported full source stream: '+path)
        report = reader.program(path, source); rows = []; target = bytearray(source)
        need(sum(report['counts'].values()) == COUNTS[path], 'Unexpected member count')
        for member in report['members']:
            header = {'task':212,'procedure':216,'overlay':220}[member['kind']]
            pos = word(source,header+2)*256 + int(member['id_hex'],16)*16 + 6
            before = word(source,pos); after = reencode(before,source_format)
            need(before != after, 'Unexpected already-converted/mixed initial date')
            target[pos:pos+2] = after.to_bytes(2,'big')
            rows.append(dict(kind=member['kind'],id_hex=member['id_hex'],name=member['name'],position=pos,
                             old=before,new=after,payload_sha256=member['payload_sha256']))
        edits = []
        for row in sorted(rows,key=lambda r:r['position']):
            pos = row['position']; record, offset = divmod(pos,256)
            start, end = pos-2, pos+2  # Preserve/check the first-image record word.
            if edits and edits[-1]['record'] == record:
                previous = edits[-1]; lo = record*256 + previous['byte_offset']
                if max(len(numbers(source[lo:end])),len(numbers(target[lo:end]))) <= 47:
                    previous.update(old=source[lo:end].hex(),new=target[lo:end].hex());continue
            edits.append(dict(path=path,record=record,byte_offset=offset-2,old=source[start:end].hex(),new=target[start:end].hex()))
        for edit in edits:mrf_fields(path,edit['record'],edit['byte_offset'],bytes.fromhex(edit['old']),bytes.fromhex(edit['new']))
        result[path] = dict(before=source,after=bytes(target),rows=rows,edits=edits,
                            before_sha256=digest(source),after_sha256=digest(target),count=len(rows))
    return result


def ledger(plan, state):
    """PROPOSED seven ordinary256-byte records; not native/torn-write proof.

    Record0 alone is the state authority and hashes immutable records1..6.
    Records1..4:full path,count,original/code-only/converted stream hashes.
    Records5..6:all238 exact old words in the source-bound ordered profile.
    No reserved DX10 flags/metadata or existing three-slot format are reused.
    """
    need(state in STATES and set(plan) == set(PATHS), 'Unknown state/profile')
    body = bytearray(1536); preimages = bytearray()
    for index,path in enumerate(PATHS):
        item = plan[path]; offset = index*256; label = path.encode('ascii')
        need(len(label) <= 48 and item['count'] == COUNTS[path], 'Foreign ledger profile')
        body[offset:offset+48] = label.ljust(48,b' ')
        body[offset+48:offset+50] = item['count'].to_bytes(2,'big')
        for p,h in [(52,ORIGINAL_HASHES[path]),(84,item['before_sha256']),(116,item['after_sha256'])]:
            body[offset+p:offset+p+32] = bytes.fromhex(h)
        for row in item['rows']:preimages.extend(row['old'].to_bytes(2,'big'))
    need(len(preimages) == 476, 'Unexpected preimage count')
    body[1024:1024+len(preimages)] = preimages
    header = bytearray(256);header[:8] = MAGIC
    for offset,value in [(8,state),(10,1900),(12,1976),(14,238),(16,4),(18,238)]:header[offset:offset+2] = value.to_bytes(2,'big')
    header[20:24] = len(body).to_bytes(4,'big');header[24:56] = bytes.fromhex(digest(body));header[56:88] = bytes.fromhex(IMAGE_SHA)
    return bytes(header+body)


def assess(streams, seal, plan):
    need(isinstance(seal,bytes) and len(seal) == 1792, 'Missing/truncated proposed seven-record ledger')
    state = word(seal,8)
    need(seal == ledger(plan,state), 'Foreign/damaged ledger or preimages')
    need(set(streams) == set(PATHS), 'Extra/missing stream')
    total = 0
    if state == 5:
        need(all(digest(streams[p]) == ORIGINAL_HASHES[p] for p in PATHS), 'Original code/data not restored')
        return dict(state=STATES[state],converted_dates=0,total=238)
    for path in PATHS:
        data, item = streams[path],plan[path]
        need(len(data) == len(item['before']), 'Changed stream extent')
        normalized = bytearray(data)
        for row in item['rows']:
            pos = row['position']; observed = word(data,pos)
            need(observed in (row['old'],row['new']), 'Foreign/malformed date fragment')
            total += observed == row['new'];normalized[pos:pos+2] = row['old'].to_bytes(2,'big')
        need(bytes(normalized) == item['before'], 'Changed code/bitmap/name/flag/padding/inactive descriptor')
    need(state != 2 or total == 238, 'Committed seal has restored/old dates')
    need(state != 3 or total == 0, 'Rollback state still has converted dates')
    return dict(state=STATES[state],converted_dates=total,total=238)


def transition(streams, seal, plan, new_state):
    need(len(seal) == 1792, 'Truncated ledger')
    state = word(seal,8)
    need(seal == ledger(plan,state), 'Damaged ledger')
    need(new_state in {1:{2},2:{4},4:{3},3:{5},5:set()}[state], 'Invalid/duplicate transition')
    if new_state == 5:
        need(all(digest(streams[p]) == ORIGINAL_HASHES[p] for p in PATHS) and set(streams) == set(PATHS), 'Code inverse not complete')
    else:
        status = assess(streams,seal,plan)
        need(new_state != 2 or status['converted_dates'] == 238, 'Premature commit')
        need(new_state != 3 or status['converted_dates'] == 0, 'Premature rollback completion')
    return ledger(plan,new_state)


def resume_plan(streams, seal, plan):
    status = assess(streams,seal,plan);state = word(seal,8)
    need(state in (1,4), 'Not a resumable direction')
    edits = [edit for path in PATHS for edit in plan[path]['edits']]
    if state == 4:edits.reverse()
    remaining = []
    for edit in edits:
        lo = edit['record']*256 + edit['byte_offset'];size = len(bytes.fromhex(edit['old']))
        current = streams[edit['path']][lo:lo+size]
        desired = bytes.fromhex(edit['new' if state == 1 else 'old'])
        if current != desired:
            resumed = dict(edit,old=current.hex(),new=desired.hex())
            mrf_fields(edit['path'],edit['record'],edit['byte_offset'],current,desired);remaining.append(resumed)
    return remaining
