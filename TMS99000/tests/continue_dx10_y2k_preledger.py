#!/usr/bin/env python3
"""ONE-USE STOP02 code-complete/pre-ledger continuation; ZERO MPI.
Default read-only --check. --continue-native needs fresh foreground local-clock
consent. No resume/repin/rollback/cleanup/primary/host-media-write option.
Frederico Carlos Wilhelms; TI, Dave Pitts and original contributors;
Academia Co-scientist / Academia.edu, GPT-6.1 Sol, remote headless Linux.
"""
import argparse
import datetime
import fcntl
import hashlib
import json
import os
from pathlib import Path
import signal
import subprocess
import sys
import types
sys.dont_write_bytecode=True
PREFLIGHT_SHA='c35a80401c262393ad3c39b67be46dec0caddb213436c2ccdb97b4830e655038'
CORE_SHA='017fecc0a883dc595183975eb082a158ba14846f674f23877c6ff149dc09c451'
PINS = {
 'apply_dx10_recovered_y2k.py':'017fecc0a883dc595183975eb082a158ba14846f674f23877c6ff149dc09c451',
 'dx10_cutover_candidate.py':'bceea2e96303cca9010e4ae8783449a053204540fa0ad997d11fb097fc4e00ed',
 'dx10_date_candidate.py':'5f35afec55c34d409ea50d56f143314e13f9b5af5610f7d6dd08b4aeb0aa76ea',
 'dx10_epoch_candidate.py':'0ebed078aad79c0557520d524a573c49e2421804a824acd8afcfb15cf4197fbe',
 'dx10_filmap_candidate.py':'0150b7ebbaf92cc063300b0b67c2fc774ab8aeb7885c4b0e2d5403e60c5ad6c8',
 'dx10_image.py':'54923347359fa4c7fcf854a21181f0ac3fec738347989bc31ce324da9354b66b',
 'dx10_mapdsc_candidate.py':'785062a83d5ceb280d0801678670ec9dab5ec4dda178a00dee4951dc55e820ba',
 'dx10_packed_date_review.py':'963f8859b2f5976257f36fccb5adad0e1ff2afbecef8d3072009fe58cc9bf06b',
 'dx10_recovered_y2k.py':'f6bc9c073cd28ba2f1575917f69dbf530fbd96f5faaa658abc61b4da9c741eb2',
 'preflight_y2k_recovery.py':'64edd525fe0990d764af1689b7ac23fccf585dad8b923f7d4ef3b3d0038ecc5f',
 'run_dx10_filmap_candidate.py':'457df4bcc34e68a73cffd54a28e9847388c2b4b928b4ea6ea70bae841bc74436',
 'run_media_boot.py':'b42e2620f0326c8480c3f0257868e5c009f0332d4438610a1dfa71fa8b304752',
 'y2k_persistent_runtime.py':'c8c2f476ba447026e4b4e858b54e85b88f81c3c4a7b7fc6afd35a9e82d4e7d32',
 'y2k_recovery_runtime.py':'6df3324081fd87ffe687f9f90dc83c0a7e906f8c74f3488fbc9af34e698c5d2b',
 'y2k_preledger_runtime.py':'5baffaea733f458f977b3e21336c6e42a8ea8776d8733f8632fbef31214185f0',
 'preflight_y2k_preledger.py':'5c2d74bec902c58aca92945a813dd89818d39aab54092f3a5f11cbfce4517950'}


def need(ok,message):
    if not ok:raise RuntimeError(message)


def pinned(path,sha,name):
    path=Path(path);data=path.read_bytes()
    need(hashlib.sha256(data).hexdigest()==sha,'Unreviewed source: '+str(path))
    module=types.ModuleType(name);module.__file__=str(path)
    exec(compile(data,str(path),'exec'),module.__dict__);return module


def load_models(directory):
    global core,rt,r,base,Image,ledger_bytes,listing_bytes,decode_listing,policy
    core=pinned(directory/'apply_dx10_recovered_y2k.py',CORE_SHA,'sealed_preledger_core')
    sys.path.insert(0,str(directory))
    import y2k_persistent_runtime as original_rt
    import y2k_preledger_runtime as guarded_rt
    import dx10_recovered_y2k as r
    import dx10_date_candidate as base
    import preflight_y2k_preledger as policy
    from dx10_image import Image,word
    from run_dx10_filmap_candidate import listing_bytes
    from dx10_cutover_candidate import decode_listing
    rt=types.ModuleType('isolated_preledger_transport')
    rt.__dict__.update(original_rt.__dict__);rt.Session=guarded_rt.Session
    core.rt=rt;core.r=r;core.base=base;core.Image=Image;core.word=word
    core.listing_bytes=listing_bytes;core.decode_listing=decode_listing
    ledger_bytes=core.ledger_bytes
    return core


def credentials_fresh():
    result=subprocess.run(['/usr/bin/sudo','-n','-v'],stdin=subprocess.DEVNULL,capture_output=True,timeout=10,
                          env={'LC_ALL':'C','PATH':'/usr/bin:/bin'})
    need(result.returncode==0 and not result.stdout and not result.stderr,
         'sudo credentials not fresh; STOP, no new native operation')


def continuation_class(parent):
    class Continuation(parent.Apply):
        def __init__(self,*args,credentials=None,**kwargs):
            super().__init__(*args,**kwargs)
            self.credentials=credentials or credentials_fresh
            self.approved_offset=self.now().utcoffset()
        def mpi(self,*args,**kwargs):
            raise RuntimeError('MPI is forbidden in this continuation; no input')
        def operation(self,description,action):
            need(description.get('kind') in {'MRF','MPF','CFREL','CC'},'Forbidden continuation operation')
            self.credentials()
            return super().operation(description,action)
        def start(self,label,clock=True):
            need(self.phase<4,'No fifth continuation session')
            self.credentials()
            now=self.now()
            need(now.date()==self.approved_day and now.utcoffset()==self.approved_offset,
                 'Host reviewed date/timezone changed; STOP')
            super().start(label,clock=False)
            need(self.phase_clock.date()==self.approved_day and self.phase_clock.utcoffset()==self.approved_offset,
                 'Host date/timezone changed before native clock entry; STOP')
            if clock:self.s.clock(self.phase_clock)
        def mrf(self,path,record,offset,before,after):
            values=r.mrf_fields(path,record,offset,before,after)
            def action():
                self.s.command('MRF','MODIFY RELATIVE TO FILE');self.s.checked_fields([path,'NO']);self.s.checked_fields(values)
                raw=self.s.wait_raw(lambda z:any(t in z for t in (b'NEW DATA : CHECKSUM',b'VERIFICATION FAILED',b'CHECKSUM ERROR',b'CHECKSUM FAILED')),self.s.last_submit_offset)
                need(b'NEW DATA : CHECKSUM = '+values[-1][1:].encode() in raw and not any(t in raw for t in
                     (b'VERIFICATION FAILED',b'CHECKSUM ERROR',b'CHECKSUM FAILED')),'MRF refused/uncertain')
                return dict(native_checksum=values[-1],closed_media_validation_pending=True,fresh_after_final_enter=True)
            self.operation(dict(kind='MRF',path=path,record=record,byte_offset=offset,old=before.hex(),new=after.hex(),fields=values),action)
            self.mrf_count+=1
        def utility(self,code,title,values):
            def action():
                self.s.command(code,title);self.s.checked_fields(values)
                raw=self.s.wait_raw(lambda z:b'SELECT ONE OF THE FOLLOWING COMMAND GROUPS' in z and b'[]' in z,self.s.last_submit_offset)
                need(not any(t in raw for t in (b'ERROR',b'FAILED',b'UNKNOWN COMMAND',b'OUT OF RANGE')),
                     'Native utility error; STOP, no replay')
                return 'Fresh SCI-ready after final Enter; closed-media validation still required'
            self.operation(dict(kind=code,fields=values),action)
        def run(self):
            self.diskfd=os.open(self.p['candidate'],os.O_RDONLY|os.O_NOFOLLOW)
            try:
                fcntl.flock(self.diskfd,fcntl.LOCK_EX|fcntl.LOCK_NB)
                need(self.before['status']==policy.STATUS and self.before['planned_mpi']==0 and
                     self.before['planned_mrf']==242 and self.candidate()==self.initial,'Wrong/changed pre-ledger authority')
                self.holders([self.p[k] for k in ('candidate','source','primary')],os.getpid())
                self.reader=self.h.checked_bytes(self.p['reader'],self.p['reader_sha'])
                source=Image(self.p['source'],r.IMAGE_SHA)
                original,_=r.libraries(source,self.reader);edits,target,_=r.code_plan(source)
                coded=dict(original);coded[r.PATHS[1]]=target
                image=Image(self.p['candidate'],self.initial['sha256']);streams,plan=policy.content(image,self.reader)
                need(streams==coded and len(edits)==24,'Not exact complete code target')
                groups=[e for path in r.PATHS for e in plan[path]['edits']]
                need(len(groups)==129 and self.mpi_count==0,'Wrong zero-MPI plan')
                self.capture.mkdir(mode=0o700);rt.syncdir(self.capture.parent)
                self.j=rt.Journal(self.capture/'operations.jsonl')
                rt.new_json(self.capture/'intent.json',dict(status='EXPLICIT_CODE_COMPLETE_PRELEDGER_ZERO_MPI_INTENT',
                    before=self.before,operator_reviewed_host_day=str(self.approved_day),planned_mpi=0,retained_completed_mpi=24,
                    planned_mrf=242,planned_native_operations=250,no_automatic_resume_or_rollback=True,primary_use_approved=False))
                self.j.event('complete_code_verified_no_mpi_replay',dict(candidate=self.initial,
                    libraries={p:r.digest(v) for p,v in streams.items()},retained_completed_mpi=24,original_member_dates=238))
                self.start('create native forced-write ledger and seed; zero MPI')
                self.utility('MPF','MAP PROGRAM FILE',[r.PATHS[2],'SYS300.'+core.SEED])
                self.utility('CFREL','CREATE RELATIVE RECORD FILE',['SYS300.'+core.LEDGER,'>100','>100','>80','>1','NO','YES'])
                self.utility('CC','COPY/CONCATENATE',['SYS300.'+core.SEED,'SYS300.'+core.LEDGER,'YES','>100'])
                self.close();image=self.observe('ledger-seed')
                need(r.libraries(image,self.reader)[0]==coded,'Seed utilities changed complete code/date streams')
                seed=ledger_bytes(image);prepared=r.ledger(plan,1)
                self.start('112 native ledger writes; authority header last')
                for index,offset in enumerate([*range(256,1792,16),*range(16,256,16),0]):
                    record,byte=divmod(offset,256)
                    self.mrf('SYS300.'+core.LEDGER,record,byte,seed[offset:offset+16],prepared[offset:offset+16])
                    if index%16==15:print('LEDGER',index+1,'/112',flush=True)
                self.close();image=self.observe('prepared');self.snapshot('PREPARED',image,plan,1,0)
                self.start('129 native date groups')
                for index,e in enumerate(groups):
                    self.mrf(e['path'],e['record'],e['byte_offset'],bytes.fromhex(e['old']),bytes.fromhex(e['new']))
                    if index%20==19:print('DATES',index+1,'/129',flush=True)
                self.close();image=self.observe('converted-before-commit')
                current,seal=self.snapshot('CONVERTED-BEFORE-COMMIT',image,plan,1,238);r.transition(current,seal,plan,2)
                self.start('commit; four native maps and full seven-record ledger copy')
                self.mrf('SYS300.'+core.LEDGER,0,8,b'\x00\x01',b'\x00\x02')
                for path,name in zip(r.PATHS,core.OUTPUTS):self.utility('MPF','MAP PROGRAM FILE',[path,'SYS300.'+name])
                self.utility('CC','COPY/CONCATENATE',['SYS300.'+core.LEDGER,'SYS300.'+core.COPY,'YES','>100'])
                self.close();image=self.observe('committed');current,seal=self.snapshot('COMMITTED',image,plan,2,238)
                need(ledger_bytes(image,core.COPY)==seal,'Full seven-record native copy mismatch')
                maps=[]
                for path,name in zip(r.PATHS,core.OUTPUTS):
                    data=listing_bytes(image,name)[0];maps.append(core.listing_check(data,path,plan,self.phase_clock.date()))
                    rt.new_bytes(self.capture/(name+'.native-text'),data)
                    rt.new_bytes(self.capture/(name+'.txt'),('\n'.join(decode_listing(data))+'\n').encode())
                need(self.mpi_count==0 and self.mrf_count==242 and self.phase==4,'Unexpected executed continuation count')
                self.unchanged();need(self.candidate()==self.last,'Candidate changed after final observation')
                result=dict(status='Y2K_CANDIDATE_NATIVE_COMMITTED_NOT_PRIMARY_ACCEPTANCE',
                    continuation='EXPLICIT_STOP02_CODE_COMPLETE_PRELEDGER_ZERO_MPI',candidate=self.last,
                    native_mpi=0,retained_completed_mpi=24,native_mrf=242,native_operations=250,phases=4,converted_dates=238,
                    native_maps=maps,seven_record_native_binary_copy_verified=True,protected_inputs_unchanged=True,
                    guest_dismount_proven=False,powercut_or_torn_write_recovery_proven=False,primary_use_approved=False,
                    final_freeze_performed=False,source_format_authority='original-1900',operator_reviewed_host_day=str(self.approved_day),
                    credits='Frederico Carlos Wilhelms;TI,Dave Pitts/original contributors;Academia Co-scientist/Academia.edu,GPT-6.1 Sol,remote headless Linux')
                self.j.event('forward_sequence_verified',result);rt.new_json(self.capture/'COMPLETE.json',result)
                print('ZERO-MPI CANDIDATE COMMITTED ONLY. Preserve all captures; upload NEW COMPLETE.json and operations.jsonl. No promotion.',flush=True)
                return result
            except BaseException as error:
                if self.j is not None:
                    stop=dict(status='STOP_PRESERVE_NO_REPLAY',error_type=type(error).__name__,error=str(error),phase=self.phase,
                        native_mpi=self.mpi_count,retained_completed_mpi=24,mrf_acknowledged=self.mrf_count,pending=self.j.pending,
                        child_pid=self.s.process.pid if self.s and self.s.process else None,
                        action='Preserve all captures/media/spools. No replay/resume/repin/rollback/kill/delete/promotion.')
                    try:self.j.event('STOP',stop);rt.new_json(self.capture/'STOP.json',stop)
                    except Exception as evidence_error:print('STOP evidence write failed:',evidence_error,flush=True)
                if self.s is not None:
                    for sig in (signal.SIGINT,signal.SIGTERM,signal.SIGHUP):signal.signal(sig,signal.SIG_IGN)
                    self.s.hold()
                raise
            finally:
                if self.trace is not None:self.trace.close()
                if self.j is not None:self.j.close()
                if self.diskfd is not None:os.close(self.diskfd)
    return Continuation


def bootstrap():
    directory=Path(__file__).absolute().parent
    need(directory.resolve(strict=True)==directory and PINS,'Unsealed/aliased continuation install')
    need({x.name for x in directory.iterdir()}==set(PINS)|{Path(__file__).name},'Continuation bundle tree changed')
    for name,sha in PINS.items():
        path=directory/name;s=path.lstat()
        need(path.resolve(strict=True)==path and path.is_file() and s.st_uid==os.getuid() and
             s.st_nlink==1 and not s.st_mode&0o022,'Unsafe continuation source: '+name)
        need(hashlib.sha256(path.read_bytes()).hexdigest()==sha,'Continuation source changed: '+name)
    h=pinned(directory.parent/'preflight_y2k_maintenance.py',PREFLIGHT_SHA,'original_preflight_primitives')
    p=h.profile();p.update(continuation_dir=directory,recovery_dir=p['tools_dir']/'recovery-after-stop-01',
        old_capture=p['capture'],recovery_capture=p['candidate_dir']/'maintenance-recovery-01',
        capture=p['candidate_dir']/'maintenance-continuation-01',
        ports=tuple(range(24400,24420))+tuple(range(24000,24020))+tuple(range(24200,24220))+(25000,))
    need(directory==p['tools_dir']/'continuation-after-stop-02','Install only in reviewed continuation-after-stop-02 directory')
    load_models(directory)
    bundle=[h.fingerprint(Path(__file__).absolute())]+[h.fingerprint(directory/name) for name in PINS]
    spool=pinned(p['async_module'],h.ASYNC_SHA,'original_async_spool_policy')
    return h,p,spool,bundle


def main():
    ap=argparse.ArgumentParser(description=__doc__);mode=ap.add_mutually_exclusive_group()
    mode.add_argument('--check',action='store_true');mode.add_argument('--continue-native',action='store_true')
    args=ap.parse_args();locks=[]
    try:
        h,p,spool,bundle=bootstrap()
        for path in (p['root'],p['candidate_dir']):
            fd=os.open(path,os.O_RDONLY|os.O_DIRECTORY|os.O_NOFOLLOW);locks.append(fd);fcntl.flock(fd,fcntl.LOCK_EX|fcntl.LOCK_NB)
        current=policy.check(h,p,spool,bundle)
        if not args.continue_native:print(json.dumps(current,indent=2));return 0
        need(os.isatty(0) and os.isatty(1),'Continuation requires ordinary foreground TTY')
        now=datetime.datetime.now().astimezone();need(1976<=now.year<=2099,'Unsupported current host year')
        token='CONTINUE SYS300 Y2K ZERO-MPI '+now.strftime('%Y-%m-%d %H:%M')
        print('HOST LOCAL CLOCK:',now.isoformat(),flush=True)
        print('Retain ALL24code edits; ZERO MPI. Candidate-only ledger/date work; both prior captures/primary/pristine preserved.',flush=True)
        need(input('Review date/time and type exactly '+repr(token)+': ')==token,'No exact continuation consent')
        need(0<=(datetime.datetime.now().astimezone()-now).total_seconds()<120,'Consent expired')
        fresh=policy.check(h,p,spool,bundle);after=datetime.datetime.now().astimezone()
        need(fresh['protected_records']==current['protected_records'] and fresh['candidate']==current['candidate'] and
             fresh['directories']==current['directories'],
             'Inputs changed during consent')
        need(after.date()==now.date() and after.utcoffset()==now.utcoffset() and 0<=(after-now).total_seconds()<120,
             'Consent expired/date/timezone changed')
        fresh['operator_confirmation']=dict(exact_token=token,reviewed_host_local=now.isoformat(),fresh_checks_completed_host_local=after.isoformat())
        for fp in bundle:need(h.fingerprint(fp['path'])==fp,'Continuation bundle changed during consent')
        def stop_signal(signum,frame):raise RuntimeError('Signal '+str(signum)+'; STOP,no replay')
        for sig in (signal.SIGINT,signal.SIGTERM,signal.SIGHUP):signal.signal(sig,stop_signal)
        engine=continuation_class(core)(p,h,spool,fresh,lambda:datetime.datetime.now().astimezone());engine.approved_day=now.date()
        engine.run();return 0
    except BaseException as error:
        print('STOP:',type(error).__name__,str(error),'\nPreserve everything;no retry/repin/old launcher.',file=sys.stderr);return 2
    finally:
        for fd in reversed(locks):os.close(fd)


if __name__=='__main__':raise SystemExit(main())
