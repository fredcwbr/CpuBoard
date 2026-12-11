#!/usr/bin/env python3
"""Read-only, streaming USB mirror validator. No replay or serial-device access."""
import argparse
import base64
from datetime import datetime
import hashlib
import json
from pathlib import Path
import re

DIRECTIONS = ('rp2040_to_host', 'host_to_rp2040')
SCHEMA = 'ti990.usbmirror.v1'


def validate(paths, manifests=()):
    issues, sources, sessions, streams = [], [], {}, {}
    selected = []
    manifest_paths = [Path(p) for p in manifests]
    def issue(kind, source, detail):
        issues.append(dict(kind=kind, source=str(source), detail=str(detail)))
    for path in map(Path, paths):
        if path.is_dir():
            selected.extend(path.glob('mirror_*.jsonl'))
            manifest_paths.extend(path.glob('session_*.json'))
        else:
            selected.append(path)
    def order(p):
        m = re.fullmatch(r'mirror_(\d+)\.jsonl', p.name)
        return (str(p.parent), int(m.group(1)) if m else -1, p.name)
    selected = sorted(set(selected), key=order)
    names = {p.name for p in selected}
    if len(names) != len(selected):
        issue('duplicate_names', 'selection', 'different directories contain the same segment filename; validate separately')
    for path in selected:
        if not path.is_file():
            issue('not_regular_file', path, 'missing or not a regular file; not opened'); continue
        digest = hashlib.sha256()
        source = dict(file=path.name, sha256='', event_count=0, byte_count=0, size=0, session_ids=[])
        file_segments = {}
        try:
            with path.open('rb') as f:
                for lineno, raw in enumerate(f, 1):
                    digest.update(raw); source['size'] += len(raw)
                    if not raw.strip(): continue
                    where=f'{path.name}:{lineno}'
                    try:
                        r=json.loads(raw)
                        if not isinstance(r,dict): raise ValueError('record is not an object')
                    except Exception as e:
                        issue('invalid_json',where,e); continue
                    source['event_count']+=1
                    if not raw.endswith(b'\n'): issue('unterminated_line',where,'record has no final newline')
                    if r.get('schema')!=SCHEMA: issue('schema',where,'unexpected schema')
                    sid=r.get('session_id'); seq=r.get('seq'); seg=r.get('segment_index'); ev=r.get('event')
                    if not isinstance(sid,str) or not sid or any(type(x)!=int or x<0 for x in (seq,seg)):
                        issue('identity',where,'session_id and nonnegative integer seq/segment_index required'); continue
                    if sid not in source['session_ids']: source['session_ids'].append(sid)
                    st=sessions.setdefault(sid,dict(last_seq=None,segment=None,last_file=None,offsets={},session_start=False,clean_end=False,files=[],last_mono=None,expected_next=None,saw_segment_end=False,saw_segment_start=False))
                    if sid in file_segments and file_segments[sid]!=seg: issue('segment',where,'one file claims multiple segment indices')
                    file_segments[sid]=seg
                    if st['last_seq'] is not None and seq!=st['last_seq']+1: issue('sequence',where,f"expected {st['last_seq']+1}, observed {seq}")
                    if st['last_seq'] is None and ev!='session_start': issue('partial_session',where,'first selected event is not session_start')
                    if st['segment'] is not None and seg!=st['segment']:
                        if seg!=st['segment']+1: issue('segment',where,f"expected segment {st['segment']+1}, observed {seg}")
                        if not st['saw_segment_end']: issue('boundary',where,'preceding segment has no segment_end')
                        if not st['saw_segment_start']: issue('boundary',where,'preceding segment has no segment_start')
                        if st['expected_next'] not in (None,path.name): issue('linkage',where,'preceding next_segment differs from this file')
                        if ev!='segment_start': issue('boundary',where,'new segment does not begin with segment_start')
                        st['saw_segment_end']=False
                        st['saw_segment_start']=False
                    if st['segment']==seg and st['last_file'] not in (None,path.name): issue('segment_collision',where,'same segment index in different files')
                    if path.name not in st['files']: st['files'].append(path.name)
                    st.update(last_seq=seq,segment=seg,last_file=path.name)
                    try:
                        dt=datetime.fromisoformat(r['timestamp_utc'].replace('Z','+00:00'))
                        if dt.utcoffset() is None or dt.utcoffset().total_seconds()!=0: raise ValueError('timestamp must be UTC')
                        mono=r['monotonic_ns']
                        if type(mono)!=int or mono<0: raise ValueError('invalid monotonic_ns')
                        if st['last_mono'] is not None and mono<st['last_mono']: issue('clock',where,'monotonic timestamp moved backward')
                        st['last_mono']=mono
                    except Exception as e: issue('timestamp',where,e)
                    if ev=='session_start':
                        st['session_start']=True
                        if seq!=0: issue('session_start',where,'session start sequence is not zero')
                    if ev=='session_end': st['clean_end']=r.get('clean') is True
                    if ev in ('recording_error','gap','error'): issue('recording_gap',where,r.get('message',ev))
                    if ev=='segment_start': st['saw_segment_start']=True
                    if ev=='segment_start' and r.get('previous_segment'):
                        prev=r['previous_segment']
                        if len(st['files'])<2 or st['files'][-2]!=prev: issue('linkage',where,'previous_segment differs from selected predecessor')
                    if ev in ('segment_end','rotation'):
                        st['saw_segment_end']=True
                        st['expected_next']=r.get('next_segment')
                        if r.get('next_segment') and r['next_segment'] not in names:
                            issue('linkage',where,'next_segment not selected')
                    if ev!='data': continue
                    d=r.get('direction'); offset=r.get('byte_offset'); count=r.get('byte_count')
                    try:
                        if d not in DIRECTIONS: raise ValueError('invalid direction')
                        if type(offset)!=int or offset<0 or type(count)!=int or count<0: raise ValueError('invalid offset/count')
                        b=base64.b64decode(r['payload_b64'],validate=True)
                        if base64.b64encode(b).decode()!=r['payload_b64']: raise ValueError('noncanonical Base64')
                        if len(b)!=count: raise ValueError('Base64 length differs from byte_count')
                    except Exception as e: issue('payload',where,e); continue
                    expected=st['offsets'].get(d,0)
                    if offset!=expected: issue('offset',where,f'{d}: expected {expected}, observed {offset}')
                    st['offsets'][d]=offset+count
                    source['byte_count']+=count
                    stream=streams.setdefault((sid,d),dict(hash=hashlib.sha256(),byte_count=0))
                    stream['hash'].update(b); stream['byte_count']+=count
        except OSError as e: issue('read',path,e)
        source['sha256']=digest.hexdigest(); sources.append(source)
        if source['event_count']==0: issue('empty_segment',path,'no valid JSON records in selected segment')
    if not sources: issue('empty_selection','selection','no readable mirror segments selected')
    for sid,st in sessions.items():
        if not st['session_start']: issue('partial_session',sid,'no session_start selected')
        if not st['clean_end']: issue('incomplete_session',sid,'no clean session_end selected')
        if not st['saw_segment_end']: issue('boundary',sid,'last selected segment has no segment_end')
        if not st['saw_segment_start']: issue('boundary',sid,'last selected segment has no segment_start')
    verified=set()
    for path in sorted(set(manifest_paths)):
        if not path.is_file(): issue('manifest',path,'not a regular file'); continue
        try:
            m=json.loads(path.read_text())
            if not isinstance(m,dict) or not isinstance(m.get('segments'),list): raise ValueError('manifest segments array required')
            if m.get('complete') is not True or m.get('error'): issue('manifest_incomplete',path,m.get('error') or 'manifest incomplete')
            sid=m.get('session_id'); listed=[]
            for entry in m['segments']:
                name=entry['file']; listed.append(name)
                ss=[s for s in sources if s['file']==name and sid in s['session_ids']]
                if not ss: issue('manifest_missing',path,f'{name} not selected for session {sid}'); continue
                s=ss[0]; verified.add((sid,name))
                if not entry.get('sha256') or s['sha256']!=entry['sha256']: issue('hash',name,'segment hash missing or different')
                for field in ('event_count','byte_count'):
                    if field in entry and entry[field]!=s[field]: issue('manifest_count',name,field+' differs')
            observed=sessions.get(sid,{}).get('files',[])
            if [n for n in listed if n in observed]!=observed: issue('manifest_order',path,'manifest segment order/membership differs from selection')
        except Exception as e: issue('manifest',path,e)
    for s in sources:
        for sid in s['session_ids']:
            if (sid,s['file']) not in verified: issue('unverified_hash',s['file'],'no applicable manifest entry; computed SHA-256 is identity only')
    return dict(schema='ti990.usbmirror.validation.v1',issues=issues,sources=sources,
                streams=[dict(session_id=sid,direction=d,byte_count=v['byte_count'],sha256=v['hash'].hexdigest()) for (sid,d),v in streams.items()],
                notice='Host-side structural checks only. Accepted host writes are not firmware ACKs. No pairing, replay, or machine-success judgment.')


def main():
    ap=argparse.ArgumentParser(description=__doc__)
    ap.add_argument('paths',nargs='+',help='Directories or selected mirror JSONL files')
    ap.add_argument('--manifest',action='append',default=[],help='Optional session manifest; repeatable')
    ap.add_argument('--output',help='Write validation JSON to this new file, instead of stdout')
    a=ap.parse_args(); result=validate(a.paths,a.manifest)
    text=json.dumps(result,indent=2)+'\n'
    if a.output:
        with open(a.output,'x') as f: f.write(text)
    else: print(text,end='')
    return 1 if result['issues'] else 0

if __name__=='__main__':
    raise SystemExit(main())
