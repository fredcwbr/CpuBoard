#!/usr/bin/env python3
"""Disposable recovered d8f0 native rehearsal, NEVER an Alpha deployment tool.

MPI modifies guest code; MRF modifies guarded dates/ordinary ledger only.
Host library targets remain in memory. Every owned clone is discarded.
Frederico Carlos Wilhelms; TI, Dave Pitts/original contributors.
Academia Co-scientist/Academia.edu, GPT-6.1 Sol, remote headless Linux.
"""
import argparse
import datetime
import gzip
import json
from pathlib import Path
import re
import subprocess
import tempfile
import time
import dx10_recovered_y2k as r
import dx10_date_candidate as base
import dx10_cutover_candidate as old
import run_media_boot as boot
from dx10_image import Image,SIZE,word
from run_dx10_cutover_candidate import GuardedSession
from run_dx10_filmap_candidate import listing_bytes

LEDGER='E76R11'
COPY='E76CP11'
SEED='J11SEED'
OUTPUTS=('R11IMG','R11PRO','R11SDS','R11GEN')


class VerifiedSession(GuardedSession):
    """Exact visible readback before Enter; pace fallback only before submission."""
    def field(self,label,value):
        if len(value)>47 or not value.isascii():raise RuntimeError('Unreviewed native field')
        for attempt,pace in enumerate((.004,.015,.04)):
            self.send(b'\x1b[23~',delay=.06)
            deadline=time.monotonic()+3
            while self.value(label) and time.monotonic()<deadline:self.pump(.03)
            if self.value(label):raise RuntimeError('Native field did not clear')
            for char in value.encode('ascii'):self.send(bytes([char]),delay=pace)
            self.pump(.06)
            if self.value(label)==value:
                self.record('verified_field',dict(label=label,characters=len(value),attempt=attempt+1))
                self.send(b'\r',delay=.12);return
            self.field_retries+=1
        raise RuntimeError('Refuse submitting mismatched field: '+label)

    def command(self,code,title):
        for attempt in range(3):
            self.send(b'\x1b[20~',delay=.15)
            for char in code.encode('ascii'):self.send(bytes([char]),delay=.025)
            self.send(b'\r',delay=.2)
            deadline=time.monotonic()+1
            while time.monotonic()<deadline:
                if title in '\n'.join(self.term.text().splitlines()[:4]):return
                self.pump(.05)
        raise RuntimeError('Expected native form '+title)


def ledger_bytes(image,name=LEDGER):
    fdr=image.root_file(name);flags=word(fdr,16)
    r.need(word(fdr,18)==256 and word(fdr,20)==256 and flags in (0x0420,0x0428),'Unsupported ledger FDR')
    r.need(name!=LEDGER or flags==0x0428,'Ledger not forced-write')
    records=image.records(name);r.need(len(records)>=7,'Fewer than seven ordinary ledger records')
    return b''.join(records[:7])


def check_listing(data,path,plan,date=datetime.date(2026,1,1)):
    lines=old.decode_listing(data)
    r.need(lines and ('FILE MAP OF '+path) in lines[0],'Wrong native MPF pathname')
    header=f"{date.strftime('%A').upper()}, {date.strftime('%b').upper()} {date.day:02d}, {date.year}."
    r.need(any(header in line for line in lines[:4]),'Wrong native MPF full-year header')
    expected={(x['kind'],x['id_hex']):x for x in plan[path]['rows']};seen=set();kind=None;dates={}
    for line in lines:
        for label,value in [('TASKS:','task'),('PROCEDURES:','procedure'),('OVERLAYS:','overlay')]:
            if line.startswith(label):kind=value
        row=re.match(r'^[ *]([0-9A-F]{2})  (.{8})',line)
        if not row:continue
        key=(kind,row[1]);r.need(key in expected and key not in seen and expected[key]['name']==row[2].rstrip(),'Unexpected native MPF identity')
        parsed=re.fullmatch(r'\s*(\d{1,2})/\s*(\d{1,2})/(\d{4})',line[70:80]);r.need(parsed is not None,'Native date column/width mismatch')
        actual=datetime.date(int(parsed[3]),int(parsed[1]),int(parsed[2]));packed=expected[key]['new']
        wanted=datetime.date(1976+(packed>>9),1,1)+datetime.timedelta(days=(packed&511)-1)
        r.need(actual==wanted,'Native date calendar mismatch');seen.add(key);dates[str(actual)]=dates.get(str(actual),0)+1
    r.need(seen==set(expected),'Native MPF missing members')
    return dict(path=path,verified_members=len(seen),calendar_counts=dates,decoded_lines=len(lines),encoded_sha256=r.digest(data))


def main():
    ap=argparse.ArgumentParser(description=__doc__)
    for key in ('image','rom','reader','evidence'):ap.add_argument('--'+key,type=Path,required=True)
    ap.add_argument('--source-format',choices=['original-1900'],required=True)
    ap.add_argument('--base-port',type=int,default=28600)
    a=ap.parse_args()
    if a.evidence.exists() or boot.PROJECT.parent.resolve() in a.evidence.resolve().parents:ap.error('Evidence must be new and outside source checkout')
    if not 1024<=a.base_port<=65380:ap.error('Port outside reviewed range')
    if boot.sha(a.image)!=r.COMPRESSED_SHA or boot.sha(a.rom)!=boot.ROM_SHA or a.rom.stat().st_size!=1024:ap.error('Input/ROM guard failed')
    reader=a.reader.read_bytes();r.reader_module(reader)
    result=dict(success=False,scope='DISPOSABLE_RECOVERED_IMAGE_NATIVE_REHEARSAL_NOT_ALPHA_DEPLOYMENT',input_sha256=boot.sha(a.image),rom_sha256=boot.sha(a.rom),
                phases=[],native_mpi=[],native_mrf=[],snapshots=[],alpha_modified=False,source_format=a.source_format,
                guest_ledger=LEDGER,ledger_magic=r.MAGIC.decode(),runtime_os_import_firewall=False)
    s=None
    def checkpoint():
        a.evidence.parent.mkdir(parents=True,exist_ok=True)
        a.evidence.write_text(json.dumps(result,indent=2)+'\n')
    try:
        with tempfile.TemporaryDirectory(prefix='recovered-y2k-native-') as tmp:
            work=Path(tmp);disk=work/'working.dsk'
            with gzip.open(a.image,'rb') as source:data=source.read(SIZE+1)
            r.need(len(data)==SIZE and r.digest(data)==r.IMAGE_SHA,'Wrong expanded input')
            disk.write_bytes(data);del data
            original=Image(disk,r.IMAGE_SHA);source_libs,catalog=r.libraries(original,reader)
            reserved={LEDGER,COPY,SEED,*OUTPUTS}
            r.need(not any(e['path'] in {'SYS300.'+name for name in reserved} for e in catalog['entries']),'Private names occupied')
            edits,code_target,tasks=r.code_plan(original)
            coded=dict(source_libs);coded[r.PATHS[1]]=code_target
            plan=r.date_profile(coded,reader,a.source_format);groups=[e for p in r.PATHS for e in plan[p]['edits']]
            result.update(planned_code_edits=len(edits),date_words=238,groups_per_direction=len(groups),
                          profile={p:{k:plan[p][k] for k in ('before_sha256','after_sha256','count')} for p in r.PATHS},
                          source_commit=subprocess.check_output(['git','-C',str(boot.PROJECT),'rev-parse','HEAD'],text=True).strip(),
                          source_sha256={name:boot.sha(Path(__file__).with_name(name)) for name in
                             ('run_dx10_recovered_y2k.py','dx10_recovered_y2k.py','run_dx10_cutover_candidate.py','dx10_cutover_candidate.py',
                              'dx10_date_candidate.py','dx10_epoch_candidate.py','dx10_filmap_candidate.py','dx10_mapdsc_candidate.py',
                              'dx10_image.py','run_media_boot.py','run_dx10_filmap_candidate.py')},reader_sha256=r.digest(reader))
            exe=work/'sim990'
            build=subprocess.run(['gcc','-DUNIX','-DLINUX','-DANSICRT','-DSIM990_LP01_CANDIDATE','-O0','-I',str(boot.VENDOR),
                                  *[str(boot.VENDOR/(name+'.c')) for name in boot.SOURCES],'-pthread','-o',str(exe)],capture_output=True,text=True)
            result.update(build_returncode=build.returncode,legacy_warning_lines=len(build.stderr.splitlines()))
            if build.returncode:raise RuntimeError('Simulator build failed: '+build.stderr[-1000:])
            result['executable_sha256']=boot.sha(exe);checkpoint()
            with (work/'private-trace.jsonl').open('w') as trace:
                def close():
                    nonlocal s
                    if s is not None:
                        result['verified_field_retries']=result.get('verified_field_retries',0)+s.field_retries
                        try:s.close()
                        finally:
                            if s.process.poll() is None:s.process.terminate();s.process.wait(timeout=4)
                            s=None
                def closed():
                    if s is not None:raise RuntimeError('Refuse open-media inspection')
                    return Image(disk,boot.sha(disk))
                def libs(image):return r.libraries(image,reader)[0]
                def snapshot(label,state):
                    image=closed();streams=libs(image);seal=ledger_bytes(image);observed=r.assess(streams,seal,plan)
                    r.need(observed['state']==r.STATES[state],'Unexpected state at snapshot')
                    result['snapshots'].append(dict(label=label,**observed,ledger_sha256=r.digest(seal),
                                                     libraries={p:r.digest(v) for p,v in streams.items()}));checkpoint()
                    return image,streams,seal
                def start(label):
                    nonlocal s
                    s=VerifiedSession(exe,a.rom.resolve(),work,0,a.base_port+4*len(result['phases']),trace)
                    s.send(b'b d0\n',monitor=True,delay=.4);s.wait_raw(lambda z:b'SYSTEM IPL' in z and b'DX10 "D300 ' in z)
                    s.send(b'\x1b[21~',delay=.2);s.send(b'!',delay=.4)
                    begin=len(s.raw);s.command('SVS','SHOW VOLUME STATUS');s.checked_fields(['SYS300','','ST01','NO'])
                    s.wait_raw(lambda z:all(t in z for t in (b'VOLUME NAME: SYS300',b'DEVICE NAME: DS01',b'TILINE ADDRESS :     F800')),begin)
                    result['phases'].append(dict(phase=label,native_identity_verified=True))
                    if len(result['phases'])>1:s.initialize_clock();result['phases'][-1]['clock_2026_verified']=True
                    print('PHASE',len(result['phases']),label,flush=True);checkpoint()
                def mpi(edit,inverse=False):
                    begin=len(s.raw);s.command('MPI','MODIFY PROGRAM IMAGE');s.checked_fields(base.mpi_fields(edit,inverse))
                    raw=s.wait_raw(lambda z:any(t in z for t in (b'NEW IMAGE:',b'VERIFICATION ERROR',b'CHECKSUM ERROR')),begin)
                    r.need(b'NEW IMAGE:' in raw and b'VERIFICATION ERROR' not in raw and b'CHECKSUM ERROR' not in raw,'Native MPI refused')
                    result['native_mpi'].append(dict(task=edit['task'],address=edit['address'],inverse=inverse));checkpoint()
                def mrf(path,record,offset,before,after,expected='success',wrong_checksum=False):
                    values=r.mrf_fields(path,record,offset,before,after)
                    if wrong_checksum:values[-1]=f'>{int(values[-1][1:],16)^1:04X}'
                    s.command('MRF','MODIFY RELATIVE TO FILE');s.checked_fields([path,'NO'])
                    begin=len(s.raw);s.checked_fields(values)
                    raw=s.wait_raw(lambda z:any(t in z for t in (b'NEW DATA : CHECKSUM',b'VERIFICATION FAILED',b'CHECKSUM ERROR',b'CHECKSUM FAILED')),begin)
                    if expected=='verification':r.need(b'VERIFICATION FAILED' in raw and b'NEW DATA : CHECKSUM' not in raw,'Missing old-data refusal')
                    elif expected=='checksum':r.need(re.search(rb'CHECKSUM (?:ERROR|FAILED|FAILURE)',raw) is not None,'Missing checksum refusal')
                    else:r.need(b'NEW DATA : CHECKSUM = '+values[-1][1:].encode() in raw and b'VERIFICATION FAILED' not in raw,'Native MRF checksum mismatch')
                    result['native_mrf'].append(dict(path=path,record=record,byte_offset=offset,bytes=len(after),expected=expected,checksum=values[-1]));checkpoint()
                def apply(edit):mrf(edit['path'],edit['record'],edit['byte_offset'],bytes.fromhex(edit['old']),bytes.fromhex(edit['new']))
                def state(before,after):mrf('SYS300.'+LEDGER,0,8,before.to_bytes(2,'big'),after.to_bytes(2,'big'))
                try:
                    start('native24-edit recovered code transform')
                    for edit in edits:mpi(edit)
                    close();r.need(libs(closed())==coded,'Closed code target mismatch')
                    result['all_four_code_phase_streams_match']=True
                    start('native logical ledger seed and two refusal controls')
                    s.command('MPF','MAP PROGRAM FILE');s.checked_fields([r.PATHS[2],'SYS300.'+SEED]);s.pump(1)
                    s.command('CFREL','CREATE RELATIVE RECORD FILE');s.checked_fields(['SYS300.'+LEDGER,'>100','>100','>80','>1','NO','YES']);s.pump(.5)
                    s.command('CC','COPY/CONCATENATE');s.checked_fields(['SYS300.'+SEED,'SYS300.'+LEDGER,'YES','>100']);s.pump(1)
                    e=groups[0];before,after=bytes.fromhex(e['old']),bytes.fromhex(e['new']);wrong=bytes([before[0]^1])+before[1:]
                    mrf(e['path'],e['record'],e['byte_offset'],wrong,after,expected='verification')
                    mrf(e['path'],e['record'],e['byte_offset'],before,after,expected='checksum',wrong_checksum=True)
                    close();image=closed();r.need(libs(image)==coded,'Refusal control changed a stream')
                    seed=ledger_bytes(image);prepared=r.ledger(plan,1)
                    result.update(native_refusal_controls_preserve_all_four_streams=True,ledger_seed_records=len(image.records(LEDGER)),
                                  ledger_fdr_flags=f'{word(image.root_file(LEDGER),16):04X}')
                    start('native seven-record ledger; publish PREPARED header last')
                    # Immutable body first, then remaining header, then magic/state
                    # first16bytes LAST. No date edit before a closed full verify.
                    for offset in [*range(256,1792,16),*range(16,256,16),0]:
                        record,byte=divmod(offset,256);mrf('SYS300.'+LEDGER,record,byte,seed[offset:offset+16],prepared[offset:offset+16])
                    close();snapshot('complete PREPARED seven-record ledger',1)
                    split=len(groups)//2
                    start('forward date conversion first half')
                    for index,e in enumerate(groups[:split]):
                        apply(e)
                        if index%20==19:print('FORWARD',index+1,'/',len(groups),flush=True)
                    close();_,streams,seal=snapshot('clean stop mid-forward',1)
                    count=r.assess(streams,seal,plan)['converted_dates'];r.need(0<count<238,'Not a partial forward state')
                    remaining=r.resume_plan(streams,seal,plan);r.need(len(remaining)==len(groups)-split,'Wrong forward resume length')
                    start('fresh IPL forward resume from actual snapshot')
                    for index,e in enumerate(remaining,split):
                        apply(e)
                        if index%20==19:print('FORWARD',index+1,'/',len(groups),flush=True)
                    close();_,streams,seal=snapshot('all238 dates converted before COMMIT',1);r.transition(streams,seal,plan,2)
                    start('commit; native all-four MPF and binary ledger copy')
                    state(1,2)
                    for path,output in zip(r.PATHS,OUTPUTS):
                        s.command('MPF','MAP PROGRAM FILE');s.checked_fields([path,'SYS300.'+output]);s.pump(1)
                    s.command('CC','COPY/CONCATENATE');s.checked_fields(['SYS300.'+LEDGER,'SYS300.'+COPY,'YES','>100']);s.pump(1)
                    close();image,streams,seal=snapshot('COMMITTED complete four-library seal',2)
                    listings=[(p,listing_bytes(image,name)[0]) for p,name in zip(r.PATHS,OUTPUTS)]
                    r.need(ledger_bytes(image,COPY)==seal,'Native ledger copy altered first seven records')
                    result.update(native_binary_copy_preserves_all_seven_records=True,ledger_copy_flags=f'{word(image.root_file(COPY),16):04X}')
                    try:r.transition(streams,seal,plan,2)
                    except ValueError:result['duplicate_conversion_refused_without_writes']=True
                    else:raise RuntimeError('Duplicate commit accepted')
                    start('old-date fragment injection for committed-seal refusal')
                    e=groups[0];apply(dict(e,old=e['new'],new=e['old']));close();image=closed()
                    try:r.assess(libs(image),ledger_bytes(image),plan)
                    except ValueError:result['native_old_fragment_detected']=True
                    else:raise RuntimeError('Old fragment not detected')
                    start('repair injected fragment and begin ROLLING_BACK')
                    apply(groups[0]);state(2,4);close();snapshot('ROLLING_BACK before inverse',4)
                    reverse=[dict(e,old=e['new'],new=e['old']) for e in reversed(groups)]
                    start('inverse date conversion first half')
                    for index,e in enumerate(reverse[:split]):
                        apply(e)
                        if index%20==19:print('INVERSE',index+1,'/',len(groups),flush=True)
                    close();_,streams,seal=snapshot('clean stop mid-inverse',4)
                    r.need(0<r.assess(streams,seal,plan)['converted_dates']<238,'Not a partial inverse state')
                    remaining=r.resume_plan(streams,seal,plan);r.need(len(remaining)==len(groups)-split,'Wrong inverse resume length')
                    start('fresh IPL inverse resume from exact preimages')
                    for index,e in enumerate(remaining,split):
                        apply(e)
                        if index%20==19:print('INVERSE',index+1,'/',len(groups),flush=True)
                    close();_,streams,seal=snapshot('all238 exact source words restored',4);r.transition(streams,seal,plan,3)
                    start('DATA_ROLLED_BACK and native24-edit code inverse')
                    state(4,3)
                    for edit in reversed(edits):mpi(edit,True)
                    state(3,5);close();image,streams,seal=snapshot('original recovered code/data restored',5)
                    r.need(streams==source_libs,'Original full library inverse mismatch')
                    for name,(payload,meta,bitmap) in tasks.items():
                        _,now=image.task(meta['task_id'],r.digest(payload));r.need(base.relocation(image.records(),now)==bitmap,'Bitmap inverse mismatch')
                    result.update(all_four_original_streams_and_five_images_bitmaps_restored=True,
                                  native_date_maps=[check_listing(data,path,plan) for path,data in listings],
                                  rollback_limit='Four full source library streams/five images+bitmaps restored. Seven private ordinary files and allocation/FDR/other native metadata remain until disposable clone removal, NOT whole-media restoration.',success=True)
                except Exception:
                    if s is not None:result['failure_screen']=s.term.text()
                    raise
                finally:close()
            result['private_trace_sha256']=boot.sha(work/'private-trace.jsonl')
        result['private_clone_discarded']=True
    except Exception as error:result.update(error_type=type(error).__name__,error_summary=str(error).splitlines()[0][:300],private_clone_discarded=True)
    finally:
        result.update(input_sha256_after=boot.sha(a.image),rom_sha256_after=boot.sha(a.rom))
        if result['input_sha256_after']!=result['input_sha256'] or result['rom_sha256_after']!=result['rom_sha256']:result.update(success=False,error_summary='Private input changed')
        checkpoint()
    print(json.dumps(dict(success=result['success'],error=result.get('error_summary'))),flush=True)
    return 0 if result['success'] else 1


if __name__=='__main__':raise SystemExit(main())
