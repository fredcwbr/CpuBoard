#!/usr/bin/env python3
"""One-state READ-ONLY Alpha post-commit preservation snapshot; stdout JSON only.
No freeze/copy/boot/apply/repair/promotion modes. Access times may change.
Frederico Carlos Wilhelms; TI, Dave Pitts/original contributors.
Academia Co-scientist/Academia.edu, GPT-6.1 Sol; remote headless Linux.
"""
import argparse
import datetime
import fcntl
import hashlib
import json
import os
from pathlib import Path
import stat
import sys
import types
sys.dont_write_bytecode = True
HELPER_SHA = 'c35a80401c262393ad3c39b67be46dec0caddb213436c2ccdb97b4830e655038'
ASYNC_SHA = '318d425a2076ea1e463e09dbcc9edef8d5121db16337381d794f3e0e58525ae1'
FINAL_SHA = '2d38ebc8f4140098228dafc36de5a4d5a6a066fcedb129585066b37815a36276'
DELIVERY_NAME = 'SYS300-Y2K-STAGE17-postcommit-check.py'
CONTROL_PINS = {
 'COMMITTED.json': {'bytes':874,'sha256':'047ade83e0e020ab46a2010cbd7453ca80890f7cbeec939adfa0dba44910f6f9'},
 'COMPLETE.json': {'bytes':1758,'sha256':'b6eb6b8f54bf29e67de81adbbcb4ac61bc3e449d0e83f12937dd18f2ff45ace2'},
 'CONVERTED-BEFORE-COMMIT.json': {'bytes':887,'sha256':'521878a9802647b010af38ca7b400fab1e0c1b8a025bfeb0c0db593bc22ad616'},
 'intent.json': {'bytes':43576,'sha256':'e14e73d86d33ceae656faf4058b2e10f15a3860fc981621b0a9558be974b8c58'},
 'operations.jsonl': {'bytes':285061,'sha256':'facc4c3110deba7523a8ae7ba6c8cdd663ff40e3c643940bf7b7a6e0a3522189'},
 'PREPARED.json': {'bytes':870,'sha256':'0dc381aa0a68615db66aa5d1d044bf2b06ce7832e66c1c7b8a8a65ff8922a2f8'},
 'R11IMG.native-text': {'bytes':2412,'sha256':'2d298293ee589e253b7fbeefa5ff732018a379b92d06b6943d88c2ed4c1c066a'},
 'R11IMG.txt': {'bytes':4212,'sha256':'ae4ad1b9bc0157f0a4f2a02929cfd8eda9569f6527e111bdaa16f334dd20b860'},
 'R11PRO.native-text': {'bytes':10172,'sha256':'0737ab2b47158328b1c0aeb373ea4f6a0072e55dc806a36c0893a512dba7e47c'},
 'R11PRO.txt': {'bytes':14661,'sha256':'fa40835741ab8b30e83eb719725cfe3f0428c89edaf6a13b93608b0185515716'},
 'R11SDS.native-text': {'bytes':1870,'sha256':'ecf47b5f304309bcf03d6242f6e93a94f28b12840ed649e583be29e7908b647e'},
 'R11SDS.txt': {'bytes':3240,'sha256':'89e3519c5242c3b0b4637f2bb9c5f14494e9c76ef0819f0596784ab0b47390fa'},
 'R11GEN.native-text': {'bytes':492,'sha256':'3840b7a32bde318e058325ecf16c5ba13c68fede9bba965333f08f83d89a3da4'},
 'R11GEN.txt': {'bytes':1053,'sha256':'de5ce760b241543c598ecbeb4f8d971a257435527b0477d393047709dbb4dde6'}
}
PORTS = tuple(range(24400,24420))+tuple(range(24000,24020))+tuple(range(24200,24220))+(25000,)


def need(ok, message):
    if not ok: raise RuntimeError(message)


def digest(data): return hashlib.sha256(data).hexdigest()


def unique(pairs):
    result = {}
    for k,v in pairs:
        need(k not in result, 'Duplicate JSON key: '+k);result[k]=v
    return result


def profile():
    base=Path('/home/fred/co-scientist-outputs');root=base/'TI990 regen/host-reference-pristine-SYS300'
    tools=base/'projectPurge/SYS300-Y2K-tools';candidate_dir=root/'SYS300-checkpoint-Y2K'
    return dict(root=root,candidate_dir=candidate_dir,candidate=candidate_dir/'system.dsk',tools=tools,
                source=root/'SYS300-checkpoint-post-BASIC-COBOL-20261217/system-after-BASIC-COBOL.dsk',
                primary=root/'system.dsk',capture=candidate_dir/'maintenance-continuation-01',spool=base/'tmspool',
                spool_device=Path('/dev/mapper/vgSDD-tmspool'))


def phase_tree(count):
    return {f'phase-{i:02d}'+suffix for i in range(1,count+1)
            for suffix in ('','/candidate.dsk','/lp01.out','/session.cfg','/io.jsonl')}


class Environment:
    """Production read-only primitives; test fixtures are never CLI options."""
    def __init__(self,h,spool): self.h=h;self.spool=spool
    def uid(self): return os.getuid(),os.geteuid()
    def fingerprint(self,p): return self.h.fingerprint(p)
    def data(self,p,sha): return self.h.checked_bytes(p,sha)
    def directory(self,p): return self.h.directory(p,1000)
    def tree(self,p): return {str(x.relative_to(p)) for x in p.rglob('*')}
    def names(self,p): return {x.name for x in p.iterdir()}
    def link(self,p):
        need(p.is_symlink(),'Missing/non-symlink: '+str(p));return os.readlink(p)
    def idle(self,paths): self.h.idle(paths)
    def ports(self): return self.h.tools_and_ports(PORTS)
    def spool_root(self,p): return self.spool.check_root(p['spool'],p['spool_device'])
    def printer(self,link,target,p):
        return self.spool.check_link(link,target,p['spool'],p['spool_device'],empty=False)


def check(env):
    need(env.uid()==(1000,1000),'Run as reviewed fred, never sudo Python')
    p=profile();cap=p['capture'];need(len(CONTROL_PINS)==14,'Unsealed control manifest')
    env.idle([p[k] for k in ('candidate','source','primary')])
    records={};dirs={};links={}
    def preserve(path,expected=None,sha=None):
        path=Path(path);fp=env.fingerprint(path)
        if expected is not None: need(fp==expected,'Protected identity/content changed: '+str(path))
        if sha is not None: need(fp['sha256']==sha,'Content seal changed: '+str(path))
        if str(path) in records: need(records[str(path)]==fp,'Repeated input changed: '+str(path))
        records[str(path)]=fp;return fp
    def directory(path,expected=None):
        actual=env.directory(Path(path))
        if expected is not None: need(actual==expected,'Directory changed: '+str(path))
        dirs[str(path)]=actual;return actual
    def link(path,target):
        need(env.link(Path(path))==str(target),'Link changed: '+str(path));links[str(path)]=str(target)
    controls={}
    for name,pin in CONTROL_PINS.items():
        fp=preserve(cap/name,sha=pin['sha256'])
        need(fp['bytes']==pin['bytes'] and fp['mode']==0o600,'Control size/mode changed: '+name)
        controls[name]=env.data(cap/name,pin['sha256'])
    intent=json.loads(controls['intent.json'],object_pairs_hook=unique)
    complete=json.loads(controls['COMPLETE.json'],object_pairs_hook=unique)
    before=intent['before'];expected=complete['candidate']
    need(expected['path']==str(p['candidate']) and expected['sha256']==FINAL_SHA and
         expected['mtime_ns']==expected['ctime_ns']==1797599780684712767 and
         (expected['device'],expected['inode'],expected['bytes'],expected['uid'],expected['mode'],expected['links'])==
         (64781,132167,238253328,1000,0o600,1),'Wrong final candidate authority')
    candidate=preserve(p['candidate'],expected)
    need(complete['status']=='Y2K_CANDIDATE_NATIVE_COMMITTED_NOT_PRIMARY_ACCEPTANCE' and
         complete['native_mpi']==0 and complete['native_mrf']==242 and complete['native_operations']==250 and
         complete['converted_dates']==238 and complete['retained_completed_mpi']==24 and
         complete['primary_use_approved'] is False and complete['final_freeze_performed'] is False,'Wrong bounded completion')
    directory(cap);need(dirs[str(cap)]['mode']==0o700,'Capture directory protection changed')
    for fp in before['directories'].values(): directory(fp['path'],fp)
    need(len(before['protected_records'])==114 and len({fp['path'] for fp in before['protected_records']})==114,
         'Wrong protected inventory')
    for fp in before['protected_records']:
        preserve(fp['path'],expected if fp['path']==str(p['candidate']) else fp)
    events=[json.loads(line,object_pairs_hook=unique) for line in controls['operations.jsonl'].splitlines()]
    need(len(events)==545 and events[-1]['kind']=='forward_sequence_verified' and events[-1]['value']==complete,
         'Wrong sealed completion journal')
    launches=[e['value'] for e in events if e['kind']=='phase_launch_intent']
    closes=[e['value'] for e in events if e['kind']=='phase_capture_closed']
    need(len(launches)==len(closes)==4,'Wrong phase evidence')
    first_observed=[];printers=[]
    for index,(launch,closed) in enumerate(zip(launches,closes),1):
        work=cap/f'phase-{index:02d}';directory(work)
        need(dirs[str(work)]['mode']==0o700,'Phase protection changed')
        preserve(work/'session.cfg',launch['configuration'])
        fp=preserve(work/'io.jsonl');need(fp['mode']==0o600,'Raw IO protection changed')
        first_observed.append(fp['path'])
        link(work/'candidate.dsk',p['candidate'])
        printer=closed['printer'];target=Path(printer['target'])
        link(work/'lp01.out',target);directory(target.parent)
        actual=env.printer(work/'lp01.out',target,p)
        need(actual==printer,'Closed printer identity/mount/flags changed')
        fp=preserve(target)
        need(all(fp[k]==v for k,v in printer['target_identity'].items()) and fp['bytes']==0,
             'Closed printer contents/metadata changed')
        printers.append(fp)
    root=env.spool_root(p);need(root==before['async_spool_root'],'Async root/mount/flags changed')
    trees={cap:set(CONTROL_PINS)|phase_tree(4),
           p['candidate_dir']/'maintenance-apply-01':{'intent.json','operations.jsonl','STOP.json'}|phase_tree(1),
           p['candidate_dir']/'maintenance-recovery-01':{'intent.json','operations.jsonl','STOP.json'}|phase_tree(2)}
    bundles={}
    for name,count in [('continuation-after-stop-02',17),('recovery-after-stop-01',15),('persistent-apply',12)]:
        folder=p['tools']/name
        names={Path(fp['path']).name for fp in before['protected_records'] if Path(fp['path']).parent==folder}
        need(len(names)==count,'Wrong retained source inventory');bundles[folder]=names
    def recheck_structure():
        for folder,names in trees.items(): need(env.tree(folder)==names,'Capture tree changed: '+str(folder))
        for folder,names in bundles.items(): need(env.names(folder)==names,'Consumed source tree changed: '+str(folder))
        for folder,fp in dirs.items(): need(env.directory(Path(folder))==fp,'Directory changed during check: '+folder)
        for path,target in links.items(): need(env.link(Path(path))==target,'Link changed during check: '+path)
    recheck_structure();tools=env.ports();env.idle([Path(path) for path in records])
    for fp in list(records.values()): need(env.fingerprint(Path(fp['path']))==fp,'Input changed during check: '+fp['path'])
    need(env.spool_root(p)==root,'Async root changed during check');recheck_structure()
    return dict(status='EXACT_COMMITTED_POSTCHECK_PASS_NOT_FREEZE_OR_BOOT_AUTHORIZATION',
        utc=datetime.datetime.now(datetime.timezone.utc).isoformat(),candidate=candidate,
        source=before['source'],primary=before['primary'],protected_records=list(records.values()),
        directories=dirs,links=links,async_spool_root=root,closed_printers=printers,tools=tools,
        checked_ports=list(PORTS),first_observed_raw_io_not_historically_hash_attested=first_observed,
        candidate_and_original114_preserved=True,sealed14_controls_match=True,
        simulator_started=False,guest_input_sent=False,freeze_performed=False,copy_created=False,
        primary_use_approved=False,report_storage='stdout only',read_checks_may_update_access_times=True,
        point_in_time_not_reservation=True,next='Return complete JSON/refusal and shell return; no freeze/copy/boot/promotion commands yet')


def pinned(h,path,sha,name):
    data=h.checked_bytes(path,sha);m=types.ModuleType(name);m.__file__=str(path)
    exec(compile(data,str(path),'exec'),m.__dict__);return m


def main():
    parser=argparse.ArgumentParser(description=__doc__);parser.add_argument('--check',action='store_true');parser.parse_args()
    locks=[]
    try:
        need(os.getuid()==os.geteuid()==1000,'Run as reviewed fred, never sudo Python')
        p=profile();own=Path(__file__).absolute()
        need(own==p['tools'].parent/DELIVERY_NAME and own.resolve(strict=True)==own,'Wrong/aliased diagnostic location')
        s=own.lstat();need(stat.S_ISREG(s.st_mode) and s.st_uid==1000 and s.st_nlink==1 and
                         stat.S_IMODE(s.st_mode)==0o600,'Diagnostic must be owned, single-link, plain0600')
        helper=p['tools']/'preflight_y2k_maintenance.py';data=helper.read_bytes()
        need(helper.resolve(strict=True)==helper and digest(data)==HELPER_SHA,'Original read-only primitive helper changed')
        h=types.ModuleType('sealed_postcommit_primitives');h.__file__=str(helper)
        exec(compile(data,str(helper),'exec'),h.__dict__)
        for path in [p['root'],p['candidate_dir']]:
            h.directory(path,1000);fd=os.open(path,os.O_RDONLY|os.O_DIRECTORY|os.O_NOFOLLOW)
            locks.append(fd);fcntl.flock(fd,fcntl.LOCK_EX|fcntl.LOCK_NB)
        spool=pinned(h,p['tools']/'async_spool.py',ASYNC_SHA,'sealed_postcommit_async_policy')
        own_fp=h.fingerprint(own)
        report=check(Environment(h,spool))
        need(h.fingerprint(own)==own_fp,'Diagnostic changed during check')
        report['checker']=own_fp;rc=0
    except Exception as error:
        report=dict(status='STOP_POSTCOMMIT_NO_ACTION',error_type=type(error).__name__,error=str(error),
                    simulator_started=False,guest_input_sent=False,freeze_performed=False,copy_created=False,
                    action='Preserve everything; no repin/cleanup/replay/boot. Return complete output.')
        rc=2
    finally:
        for fd in reversed(locks):os.close(fd)
    print(json.dumps(report,indent=2));return rc


if __name__=='__main__':raise SystemExit(main())
