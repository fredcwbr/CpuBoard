#!/usr/bin/env python3
"""ONE-USE persistent SYS300 Y2K coordinator; default CHECK ONLY.
Only the accepted Alpha candidate may change, only through native MPI/MRF and
ordinary native file operations. No host image write, resume, rollback, delete,
force/repin, executable build or primary-promotion option.
Frederico Carlos Wilhelms; TI, Dave Pitts/original contributors.
Academia Co-scientist/Academia.edu, GPT-6.1 Sol; remote headless Linux.
Run installed kit with python3 -I -B; model hashes checked BEFORE importing.
"""
import argparse
import datetime
import fcntl
import hashlib
import json
import os
from pathlib import Path
import re
import signal
import sys
import time
import types
sys.dont_write_bytecode=True
PREFLIGHT_SHA='c35a80401c262393ad3c39b67be46dec0caddb213436c2ccdb97b4830e655038'
REPORT_SHA='d4184d87a37498584aa3fa5ad642acbe02ac5922c180e3671f120ae15ec3ca41'
# Updated only from reviewed maintained source before kit export, never on Alpha.
MODEL_PINS = {
    'dx10_cutover_candidate.py':'bceea2e96303cca9010e4ae8783449a053204540fa0ad997d11fb097fc4e00ed',
    'dx10_date_candidate.py':'5f35afec55c34d409ea50d56f143314e13f9b5af5610f7d6dd08b4aeb0aa76ea',
    'dx10_epoch_candidate.py':'0ebed078aad79c0557520d524a573c49e2421804a824acd8afcfb15cf4197fbe',
    'dx10_filmap_candidate.py':'0150b7ebbaf92cc063300b0b67c2fc774ab8aeb7885c4b0e2d5403e60c5ad6c8',
    'dx10_image.py':'54923347359fa4c7fcf854a21181f0ac3fec738347989bc31ce324da9354b66b',
    'dx10_mapdsc_candidate.py':'785062a83d5ceb280d0801678670ec9dab5ec4dda178a00dee4951dc55e820ba',
    'dx10_packed_date_review.py':'963f8859b2f5976257f36fccb5adad0e1ff2afbecef8d3072009fe58cc9bf06b',
    'dx10_recovered_y2k.py':'f6bc9c073cd28ba2f1575917f69dbf530fbd96f5faaa658abc61b4da9c741eb2',
    'run_dx10_filmap_candidate.py':'457df4bcc34e68a73cffd54a28e9847388c2b4b928b4ea6ea70bae841bc74436',
    'run_media_boot.py':'b42e2620f0326c8480c3f0257868e5c009f0332d4438610a1dfa71fa8b304752',
    'y2k_persistent_runtime.py':'c8c2f476ba447026e4b4e858b54e85b88f81c3c4a7b7fc6afd35a9e82d4e7d32'
}
LEDGER='E76R11';COPY='E76CP11';SEED='J11SEED'
OUTPUTS=('R11IMG','R11PRO','R11SDS','R11GEN')


def need(ok,message):
    if not ok:raise RuntimeError(message)


def load_pinned(path,sha,name):
    path=Path(path);data=path.read_bytes()
    need(hashlib.sha256(data).hexdigest()==sha,'Unreviewed helper: '+str(path))
    module=types.ModuleType(name);module.__file__=str(path)
    exec(compile(data,str(path),'exec'),module.__dict__)
    return module


def bootstrap():
    directory=Path(__file__).absolute().parent
    need(directory.resolve(strict=True)==directory,'Kit directory alias')
    need(MODEL_PINS,'Unsealed development source is not a runnable Alpha kit')
    for name,sha in MODEL_PINS.items():
        path=directory/name
        need(path.resolve(strict=True)==path and path.is_file() and path.stat().st_uid==os.getuid() and
             not path.stat().st_mode&0o022 and path.stat().st_nlink==1,'Unsafe model file: '+name)
        need(hashlib.sha256(path.read_bytes()).hexdigest()==sha,'Model hash changed: '+name)
    sys.path.insert(0,str(directory))
    global rt,r,base,Image,word,listing_bytes,decode_listing
    import y2k_persistent_runtime as rt
    import dx10_recovered_y2k as r
    import dx10_date_candidate as base
    from dx10_image import Image,word
    from run_dx10_filmap_candidate import listing_bytes
    from dx10_cutover_candidate import decode_listing
    preflight=directory.parent/'preflight_y2k_maintenance.py'
    h=load_pinned(preflight,PREFLIGHT_SHA,'persistent_verified_preflight')
    p=h.profile()
    # Five disjoint reviewed quartets avoid TCP TIME_WAIT between fresh IPLs.
    # The fresh helper audits ALL twenty ports plus the existing25000 guard.
    p['ports']=tuple(range(24000,24020))+(25000,)
    need(directory==p['tools_dir']/'persistent-apply','Install only in the reviewed persistent-apply subdirectory')
    need(os.getuid()==os.geteuid()==1000,'Run as fred, never sudo Python')
    return h,p


def ledger_bytes(image,name=LEDGER):
    fdr=image.root_file(name);flags=word(fdr,16)
    need(word(fdr,18)==256 and word(fdr,20)==256 and flags==(0x0428 if name==LEDGER else 0x0420),'Wrong ordinary ledger shape/flags')
    records=image.records(name);need(len(records)>=7,'Fewer than seven ordinary ledger records')
    return b''.join(records[:7])


def listing_check(data,path,plan,day):
    lines=decode_listing(data)
    need(lines and 'FILE MAP OF '+path in lines[0],'Wrong native MPF path')
    header=f"{day.strftime('%A').upper()}, {day.strftime('%b').upper()} {day.day:02d}, {day.year}."
    need(any(header in line for line in lines[:4]),'Wrong current full-year MPF header')
    expected={(x['kind'],x['id_hex']):x for x in plan[path]['rows']};seen=set();kind=None;dates={}
    for line in lines:
        for label,value in [('TASKS:','task'),('PROCEDURES:','procedure'),('OVERLAYS:','overlay')]:
            if line.startswith(label):kind=value
        row=re.match(r'^[ *]([0-9A-F]{2})  (.{8})',line)
        if not row:continue
        key=(kind,row[1]);need(key in expected and key not in seen and expected[key]['name']==row[2].rstrip(),'Unexpected MPF member')
        date=re.fullmatch(r'\s*(\d{1,2})/\s*(\d{1,2})/(\d{4})',line[70:80]);need(date is not None,'MPF date width/column')
        actual=datetime.date(int(date[3]),int(date[1]),int(date[2]));packed=expected[key]['new']
        wanted=datetime.date(1976+(packed>>9),1,1)+datetime.timedelta(days=(packed&511)-1)
        need(actual==wanted,'Wrong native member calendar date');seen.add(key);dates[str(actual)]=dates.get(str(actual),0)+1
    need(seen==set(expected),'Missing native MPF members')
    return dict(path=path,members=len(seen),calendar_counts=dates,encoded_sha256=r.digest(data))


class Apply:
    """Fixed forward-only sequence. Tests inject platform policy, never CLI overrides.
    A stopped capture is deliberately not resumable by this program.
    """
    def __init__(self,p,helper,spool,before,clock,*,holders=None,route=None):
        self.p=p;self.h=helper;self.spool=spool;self.before=before;self.now=clock
        self.holders=holders or rt.root_holders;self.route=route or rt.child_routes
        self.s=None;self.trace=None;self.j=None;self.phase=0;self.mpi_count=0;self.mrf_count=0
        self.closed_outputs=[];self.approved_day=clock().date();self.capture=p['capture']
        self.diskfd=None;self.protected=[x for x in before['protected_records'] if x['path']!=str(p['candidate'])]
        self.initial=before['candidate'];self.last=self.initial
    def unchanged(self):
        for fp in self.protected+self.closed_outputs:
            need(self.h.fingerprint(fp['path'])==fp,'Protected identity changed: '+fp['path'])
    def candidate(self):
        current=self.h.fingerprint(self.p['candidate'])
        for key in ('path','bytes','device','inode','uid','mode','links'):
            need(current[key]==self.initial[key],'Candidate replaced/reshaped: '+key)
        st=os.fstat(self.diskfd)
        need((st.st_dev,st.st_ino)==(current['device'],current['inode']),'Locked candidate pathname replaced')
        return current
    def observe(self,label):
        need(self.s is None,'Closed-media inspection requires normal host closure')
        os.fsync(self.diskfd);fp=self.candidate();image=Image(self.p['candidate'],fp['sha256'])
        need(r.digest(image.data)==fp['sha256'] and self.h.fingerprint(self.p['candidate'])==fp,'Media changed during closed inspection')
        self.last=fp;self.unchanged()
        self.j.event('closed_media_observation',dict(label=label,candidate=fp,protected_inputs_unchanged=True))
        return image
    def start(self,label,clock=True):
        need(self.s is None,'Another session still owned')
        need(self.now().date()==self.approved_day,'Host date crossed operator-reviewed day; STOP')
        self.unchanged();need(self.candidate()==self.last,'Candidate changed between phases')
        self.holders([self.p[k] for k in ('candidate','source','primary')],os.getpid())
        self.phase+=1;work=self.capture/f'phase-{self.phase:02d}'
        port=self.p['ports'][0]+4*(self.phase-1)
        need(self.phase<=5,'No unplanned additional session')
        self.h.tools_and_ports(tuple(range(port,port+4)))
        work.mkdir(mode=0o700);rt.syncdir(self.capture)
        private=self.spool.create_link(work,self.p['spool'],self.p['spool_device'])
        os.symlink(str(self.p['candidate']),work/'candidate.dsk')
        config=''.join(f'a v{i}/u >{0x100+i*0x20:X} 10 {port+i}\n' for i in range(4))
        config+='a t0 >F980 11 NULL\na m0 >F880 9 NULL\na p >180 14 lp01.out\na d0 >F800 13 candidate.dsk\n'
        rt.new_bytes(work/'session.cfg',config.encode());config_fp=self.h.fingerprint(work/'session.cfg')
        self.trace=open(work/'io.jsonl','x',opener=lambda path,flags:os.open(path,flags,0o600))
        self.j.event('phase_launch_intent',dict(phase=self.phase,label=label,configuration=config_fp,printer=private,
                     candidate=self.last,exe=self.before['executable'],rom=self.before['rom']))
        def attachments():
            need(self.h.fingerprint(work/'session.cfg')==config_fp,'Configuration changed')
            need((work/'candidate.dsk').is_symlink() and os.readlink(work/'candidate.dsk')==str(self.p['candidate']),'Disk link changed')
            rt.opened_empty_printer(private,self.spool.check_link(work/'lp01.out',Path(private['target']),self.p['spool'],self.p['spool_device']))
            need(self.candidate()==self.last,'Candidate changed before guest input')
        self.s=rt.Session(work,self.trace,self.j,port)
        self.s.launch(self.p['exe'],self.p['rom'],self.p['candidate'],private,self.route,attachments)
        self.private=private;self.work=work;self.closed_outputs.append(config_fp)
        # No guest key, including boot, occurs before actual FD route proof.
        self.s.send(b'b d0\n',monitor=True,delay=.4)
        self.s.wait_raw(lambda z:b'SYSTEM IPL' in z and b'DX10 "D300 ' in z)
        self.s.send(b'\x1b[21~',delay=.2);self.s.send(b'!',delay=.4)
        begin=len(self.s.raw);self.s.command('SVS','SHOW VOLUME STATUS');self.s.checked_fields(['SYS300','','ST01','NO'])
        self.s.wait_raw(lambda z:all(t in z for t in (b'VOLUME NAME: SYS300',b'DEVICE NAME: DS01',b'TILINE ADDRESS :     F800')),begin)
        self.j.event('native_volume_identity_verified',dict(phase=self.phase,volume='SYS300',device='DS01',tiline='>F800'))
        self.phase_clock=self.now()
        if clock:self.s.clock(self.phase_clock)
        print('PHASE',self.phase,label,flush=True)
    def close(self):
        self.s.close();self.trace.close();self.trace=None;self.s=None
        after=self.spool.check_link(self.work/'lp01.out',Path(self.private['target']),self.p['spool'],self.p['spool_device'],empty=False)
        need(all(after['target_identity'][key]==self.private['target_identity'][key] for key in ('device','inode')),'Printer replaced')
        for path in (self.work/'io.jsonl',Path(self.private['target'])):self.closed_outputs.append(self.h.fingerprint(path))
        self.j.event('phase_capture_closed',dict(phase=self.phase,printer=after))
    def operation(self,description,action):
        def acknowledged():
            value=action();self.trace.flush();os.fsync(self.trace.fileno());return value
        return self.j.perform(description,acknowledged)
    def mpi(self,edit):
        def action():
            begin=len(self.s.raw);self.s.command('MPI','MODIFY PROGRAM IMAGE');self.s.checked_fields(base.mpi_fields(edit,False))
            raw=self.s.wait_raw(lambda z:any(t in z for t in (b'NEW IMAGE:',b'VERIFICATION ERROR',b'CHECKSUM ERROR')),begin)
            need(b'NEW IMAGE:' in raw and b'VERIFICATION ERROR' not in raw and b'CHECKSUM ERROR' not in raw,'MPI refused/uncertain')
            return 'Native NEW IMAGE observed; closed-code validation still required'
        self.operation(dict(kind='MPI',edit=edit),action);self.mpi_count+=1
    def mrf(self,path,record,offset,before,after):
        values=r.mrf_fields(path,record,offset,before,after)
        def action():
            self.s.command('MRF','MODIFY RELATIVE TO FILE');self.s.checked_fields([path,'NO'])
            begin=len(self.s.raw);self.s.checked_fields(values)
            raw=self.s.wait_raw(lambda z:any(t in z for t in (b'NEW DATA : CHECKSUM',b'VERIFICATION FAILED',b'CHECKSUM ERROR',b'CHECKSUM FAILED')),begin)
            need(b'NEW DATA : CHECKSUM = '+values[-1][1:].encode() in raw and b'VERIFICATION FAILED' not in raw and b'CHECKSUM ERROR' not in raw,'MRF refused/uncertain')
            return dict(native_checksum=values[-1],closed_media_validation_pending=True)
        self.operation(dict(kind='MRF',path=path,record=record,byte_offset=offset,old=before.hex(),new=after.hex(),fields=values),action)
        self.mrf_count+=1
    def utility(self,code,title,values):
        def action():
            self.s.command(code,title);begin=len(self.s.raw)
            self.s.checked_fields(values)
            raw=self.s.wait_raw(lambda z:b'SELECT ONE OF THE FOLLOWING COMMAND GROUPS' in z and b'[]' in z,begin)
            need(not any(token in raw for token in (b'ERROR',b'FAILED',b'UNKNOWN COMMAND',b'OUT OF RANGE')),
                 'Native file utility reported error; STOP, no replay')
            return 'Fresh native SCI-ready menu observed; result still requires closed-media validation'
        self.operation(dict(kind=code,fields=values),action)
    def snapshot(self,label,image,plan,state,converted):
        streams=r.libraries(image,self.reader)[0];seal=ledger_bytes(image)
        observed=r.assess(streams,seal,plan)
        need(observed['state']==r.STATES[state] and observed['converted_dates']==converted,'Wrong closed ledger/date state')
        need(seal==r.ledger(plan,state),'Closed seven-record ledger mismatch')
        report=dict(label=label,**observed,ledger_sha256=r.digest(seal),candidate=self.last,
                    libraries={p:r.digest(v) for p,v in streams.items()})
        rt.new_json(self.capture/(label+'.json'),report);self.j.event('closed_state_verified',report)
        return streams,seal
    def run(self):
        # Lock is advisory cooperation, not an OS firewall. No host write access.
        self.diskfd=os.open(self.p['candidate'],os.O_RDONLY|os.O_NOFOLLOW)
        try:
            fcntl.flock(self.diskfd,fcntl.LOCK_EX|fcntl.LOCK_NB)
            need(self.candidate()==self.initial,'Candidate changed after preflight')
            self.holders([self.p[k] for k in ('candidate','source','primary')],os.getpid())
            self.reader=self.h.checked_bytes(self.p['reader'],self.p['reader_sha'])
            image=Image(self.p['candidate'],self.initial['sha256']);streams,catalog=r.libraries(image,self.reader)
            reserved={LEDGER,COPY,SEED,*OUTPUTS}
            need(not any(x['path'] in {'SYS300.'+n for n in reserved} for x in catalog['entries']),'Private native filename occupied')
            edits,code_target,tasks=r.code_plan(image);coded=dict(streams);coded[r.PATHS[1]]=code_target
            plan=r.date_profile(coded,self.reader,'original-1900');groups=[e for p in r.PATHS for e in plan[p]['edits']]
            need(len(edits)==24 and len(groups)==129,'Unexpected fixed native plan')
            self.capture.mkdir(mode=0o700);rt.syncdir(self.capture.parent)
            self.j=rt.Journal(self.capture/'operations.jsonl')
            rt.new_json(self.capture/'intent.json',dict(status='PERSISTENT_CANDIDATE_ONLY_FORWARD_INTENT',before=self.before,
                operator_reviewed_host_day=str(self.approved_day),planned_mpi=24,planned_mrf=242,
                no_automatic_resume_or_rollback=True,primary_use_approved=False,guest_ledger=LEDGER))
            self.j.event('prepared_host_intent',dict(profile={p:{k:plan[p][k] for k in ('before_sha256','after_sha256','count')} for p in r.PATHS}))
            self.start('24 native code edits',clock=False)
            for index,edit in enumerate(edits):
                self.mpi(edit)
                if index%6==5:print('CODE',index+1,'/24',flush=True)
            self.close();image=self.observe('code-only')
            need(r.libraries(image,self.reader)[0]==coded,'Closed four-library code target mismatch')
            self.j.event('all_four_code_streams_verified',dict(proga_sha256=r.CODED_PROGA,
                original_tasks={name:dict(task_id=meta['task_id'],payload_sha256=r.digest(payload))
                                for name,(payload,meta,bitmap) in tasks.items()}))
            self.start('create native forced-write ledger and seed')
            self.utility('MPF','MAP PROGRAM FILE',[r.PATHS[2],'SYS300.'+SEED])
            self.utility('CFREL','CREATE RELATIVE RECORD FILE',['SYS300.'+LEDGER,'>100','>100','>80','>1','NO','YES'])
            self.utility('CC','COPY/CONCATENATE',['SYS300.'+SEED,'SYS300.'+LEDGER,'YES','>100'])
            self.close();image=self.observe('ledger-seed')
            need(r.libraries(image,self.reader)[0]==coded,'Seed operations changed protected program streams')
            seed=ledger_bytes(image);prepared=r.ledger(plan,1)
            self.start('112 native ledger writes; authority header last')
            for index,offset in enumerate([*range(256,1792,16),*range(16,256,16),0]):
                record,byte=divmod(offset,256)
                self.mrf('SYS300.'+LEDGER,record,byte,seed[offset:offset+16],prepared[offset:offset+16])
                if index%16==15:print('LEDGER',index+1,'/112',flush=True)
            self.close();image=self.observe('prepared');self.snapshot('PREPARED',image,plan,1,0)
            self.start('129 native date groups')
            for index,e in enumerate(groups):
                self.mrf(e['path'],e['record'],e['byte_offset'],bytes.fromhex(e['old']),bytes.fromhex(e['new']))
                if index%20==19:print('DATES',index+1,'/',len(groups),flush=True)
            self.close();image=self.observe('converted-before-commit');current,seal=self.snapshot('CONVERTED-BEFORE-COMMIT',image,plan,1,238)
            r.transition(current,seal,plan,2)
            self.start('commit; four native maps and complete binary ledger copy')
            self.mrf('SYS300.'+LEDGER,0,8,b'\x00\x01',b'\x00\x02')
            for path,name in zip(r.PATHS,OUTPUTS):self.utility('MPF','MAP PROGRAM FILE',[path,'SYS300.'+name])
            self.utility('CC','COPY/CONCATENATE',['SYS300.'+LEDGER,'SYS300.'+COPY,'YES','>100'])
            self.close();image=self.observe('committed');current,seal=self.snapshot('COMMITTED',image,plan,2,238)
            need(ledger_bytes(image,COPY)==seal,'Native full seven-record ledger copy mismatch')
            maps=[]
            for path,name in zip(r.PATHS,OUTPUTS):
                data=listing_bytes(image,name)[0];maps.append(listing_check(data,path,plan,self.phase_clock.date()))
                rt.new_bytes(self.capture/(name+'.native-text'),data)
                rt.new_bytes(self.capture/(name+'.txt'),('\n'.join(decode_listing(data))+'\n').encode())
            need(self.mpi_count==24 and self.mrf_count==242,'Unexpected executed write count')
            self.unchanged();need(self.candidate()==self.last,'Candidate changed after final observation')
            result=dict(status='Y2K_CANDIDATE_NATIVE_COMMITTED_NOT_PRIMARY_ACCEPTANCE',candidate=self.last,
                native_mpi=24,native_mrf=242,phases=5,converted_dates=238,native_maps=maps,
                seven_record_native_binary_copy_verified=True,protected_inputs_unchanged=True,
                guest_dismount_proven=False,powercut_or_torn_write_recovery_proven=False,
                primary_use_approved=False,final_freeze_performed=False,
                source_format_authority='original-1900',operator_reviewed_host_day=str(self.approved_day),
                credits='Frederico Carlos Wilhelms;TI,Dave Pitts/original contributors;Academia Co-scientist/Academia.edu,GPT-6.1 Sol,remote headless Linux')
            self.j.event('forward_sequence_verified',result);rt.new_json(self.capture/'COMPLETE.json',result)
            print('CANDIDATE COMMITTED ONLY. Preserve capture; upload COMPLETE.json and operations.jsonl. No promotion.',flush=True)
            return result
        except BaseException as error:
            if self.j is not None:
                stop=dict(status='STOP_PRESERVE_NO_REPLAY',error_type=type(error).__name__,error=str(error),
                          phase=self.phase,mpi_acknowledged=self.mpi_count,mrf_acknowledged=self.mrf_count,
                          pending=self.j.pending,child_pid=self.s.process.pid if self.s and self.s.process else None,
                          action='Preserve all files. No retry/resume/rollback/delete/promotion. Return STOP and journal for review.')
                try:self.j.event('STOP',stop);rt.new_json(self.capture/'STOP.json',stop)
                except Exception as evidence_error:print('STOP evidence write failed:',evidence_error,flush=True)
            if self.s is not None:
                # Once stopped, signals must not accidentally close a live PTY.
                for sig in (signal.SIGINT,signal.SIGTERM,signal.SIGHUP):signal.signal(sig,signal.SIG_IGN)
                self.s.hold()
            raise
        finally:
            if self.trace is not None:self.trace.close()
            if self.j is not None:self.j.close()
            if self.diskfd is not None:os.close(self.diskfd)


def main():
    ap=argparse.ArgumentParser(description=__doc__)
    mode=ap.add_mutually_exclusive_group();mode.add_argument('--check',action='store_true');mode.add_argument('--apply',action='store_true')
    args=ap.parse_args();locks=[]
    try:
        h,p=bootstrap()
        # Directory locks do not introduce lock files or create a stopped capture.
        for path in (p['root'],p['candidate_dir']):
            fd=os.open(path,os.O_RDONLY|os.O_DIRECTORY|os.O_NOFOLLOW);locks.append(fd)
            fcntl.flock(fd,fcntl.LOCK_EX|fcntl.LOCK_NB)
        report=p['tools_dir']/'ALPHA-Y2K-MAINTENANCE-CHECK-01.json'
        accepted=h.load_json(report,REPORT_SHA)
        current=h.check(p)
        need(accepted['protected_records']==current['protected_records'] and accepted['candidate']==current['candidate'],
             'State differs from accepted stage13 report; review, do not repin')
        bundle=[h.fingerprint(Path(__file__).absolute()),h.fingerprint(report)]
        bundle.extend(h.fingerprint(Path(__file__).with_name(name).absolute()) for name in MODEL_PINS)
        if not args.apply:
            print(json.dumps(dict(status='PERSISTENT_APPLY_CHECK_ONLY_NO_LAUNCH',current=current,bundle=bundle),indent=2));return 0
        need(os.isatty(0) and os.isatty(1),'Apply requires a foreground ordinary TTY')
        now=datetime.datetime.now().astimezone()
        need(1976<=now.year<=2099,'Host clock outside supported range')
        token='APPLY SYS300 Y2K '+now.strftime('%Y-%m-%d %H:%M')
        print('HOST LOCAL CLOCK:',now.isoformat(),flush=True)
        print('Only SYS300-checkpoint-Y2K/system.dsk may change. No primary, pristine or SD/flash changes.',flush=True)
        need(input('Review the current date/time, then type exactly '+repr(token)+': ')==token,'No exact operator confirmation; no capture created')
        need(0<=(datetime.datetime.now().astimezone()-now).total_seconds()<120,'Clock confirmation expired; no capture created')
        # Fresh privileged closure/port checks occur AFTER confirmation, before lock FD/child.
        fresh=h.check(p);need(fresh['protected_records']==current['protected_records'],'Inputs changed during clock review')
        after_checks=datetime.datetime.now().astimezone()
        need(after_checks.date()==now.date() and 0<=(after_checks-now).total_seconds()<120,
             'Clock/date changed or confirmation expired during fresh checks; no capture created')
        fresh['operator_confirmation']=dict(confirmed=True,exact_token=token,reviewed_host_local=now.isoformat(),
                                             fresh_checks_completed_host_local=after_checks.isoformat())
        fresh['protected_records'].extend(bundle)
        for fp in bundle:need(h.fingerprint(fp['path'])==fp,'Kit/report changed during confirmation')
        spool=load_pinned(p['async_module'],p['async_sha'],'persistent_verified_async')
        def stop_signal(signum,frame):raise RuntimeError('Coordinator signal '+str(signum)+'; STOP, no replay')
        for sig in (signal.SIGINT,signal.SIGTERM,signal.SIGHUP):signal.signal(sig,stop_signal)
        engine=Apply(p,h,spool,fresh,lambda:datetime.datetime.now().astimezone())
        # Bind to the original operator-reviewed date, not a later re-sample.
        engine.approved_day=now.date()
        engine.run();return 0
    except BaseException as error:
        print('STOP:',type(error).__name__,str(error),'\nPreserve everything; no old launcher, repin or retry.',file=sys.stderr)
        return 2
    finally:
        for fd in reversed(locks):os.close(fd)


if __name__=='__main__':raise SystemExit(main())
