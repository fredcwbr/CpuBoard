#!/usr/bin/env python3
"""Stage21: promote the operator-assessed POST-BOOT stage19 image, no launch.
The closed used session is preserved, not reset to its preboot READY identity.
Frederico Carlos Wilhelms; TI; Dave Pitts/original contributors.
Academia Co-scientist / Academia.edu, GPT-6.1 Sol, remote headless Linux.
"""
import argparse
import ctypes
import datetime
import fcntl
import hashlib
import json
import os
from pathlib import Path
import stat
import sys
import types
sys.dont_write_bytecode=True
NAME='SYS300-Y2K-STAGE21-promote-assessed-main.py'
PREVIOUS='SYS300-Y2K-STAGE19-checkpoint.py'
PREVIOUS_SHA='f78873a7e53538a2e0b17754d1c628a436dadbcb194f54fef572d56fe84370df'
READY_SHA='746164b79fe36dbae8fc3b38c142e38d84ee51180d0da276567ba81faa93f3a3'
HELPER_SHA='aa163938849cf2ffc78223469b9d15bad7e8405923ee01c3a8758aef9c2337e7'
WRAPPER_SHA='1b5d108596d3a7bf62de2a3ed2677a4d3561adc8a5cd402d9add29101281920f'
CONFIG_SHA='7f56a34b54ec18d459c9932b68d2699ef67bbb445a6768d6c233a94e09285730'
OLD_SHA='d8f0bd7206450c7eb51f88fae615efc911b17782d5d17c69f52b731872f58dab'
FROZEN_SHA='2d38ebc8f4140098228dafc36de5a4d5a6a066fcedb129585066b37815a36276'
NEW_SHA='18a076f0b6075cb27b3f2863ba343b336bb51de2b735bd1144ca1d0022623f75'
SIZE=238253328
HEADROOM=256*1024*1024
FOLDER='baseline-promotion-assessed-Y2K-20261218'
OLD_FOLDER='baseline-promotion-post-Y2K-20261218'
MARKER='CURRENT-BASELINE.json'
SLOT='previous-main-system.dsk'
ASSESSED='assessed-postboot-system.dsk'
STATUS='ASSESSED_POSTBOOT_MAIN_INSTALLED_FROZEN_ASSESSED_COPY_AND_PREVIOUS_MAIN_PRESERVED_NO_LAUNCH'
ROLE_KEYS=('path','device','inode','bytes','uid','mode','links')


def need(ok,message):
    if not ok:raise RuntimeError(message)


def utc():return datetime.datetime.now(datetime.timezone.utc).isoformat()
def encoded(value):return (json.dumps(value,indent=2)+'\n').encode()
def sha(data):return hashlib.sha256(data).hexdigest()
def invariant(before,after,keys,message):need(all(before[k]==after[k] for k in keys),message)


def exchange(left_fd,left_name,right_fd,right_name):
    """Atomic EXCHANGE preserves both inodes. No destructive fallback."""
    for name in (left_name,right_name):need(name not in ('','.','..') and '/' not in name,'Unsafe exchange component')
    libc=ctypes.CDLL(None,use_errno=True);function=getattr(libc,'renameat2',None)
    need(function is not None,'libc renameat2 unavailable; no fallback')
    function.argtypes=[ctypes.c_int,ctypes.c_char_p,ctypes.c_int,ctypes.c_char_p,ctypes.c_uint];function.restype=ctypes.c_int
    if function(left_fd,os.fsencode(left_name),right_fd,os.fsencode(right_name),2)!=0:
        code=ctypes.get_errno();raise OSError(code,os.strerror(code))


def structure(c,folder):
    result={}
    for path in folder.rglob('*'):
        if path==c.marker or path==c.folder or c.folder in path.parents:continue
        s=path.lstat()
        result[str(path.relative_to(folder))]='link:'+os.readlink(path) if stat.S_ISLNK(s.st_mode) else ('directory' if stat.S_ISDIR(s.st_mode) else ('file' if stat.S_ISREG(s.st_mode) else 'other'))
    return result


def startup(c):
    helper=c.base/'LP01-F1 closure and printer pace handover/LP01-restart-isolated-spool.py'
    inputs={}
    for key,path,digest in [('wrapper',c.parent/'LP01-start-pristine.sh',WRAPPER_SHA),('config',c.parent/'host-reference.cfg',CONFIG_SHA),('helper',helper,HELPER_SHA)]:
        fp=c.h.fingerprint(path);need(fp['sha256']==digest,'Startup source changed: '+key);inputs[key]=fp
    need(b'a d0 >F800 13 system.dsk\n' in (c.parent/'host-reference.cfg').read_bytes(),'Startup does not select main disk')
    return dict(inputs=inputs,main_disk=str(c.parent/'system.dsk'),sources_unchanged=True,
        reason='Sealed existing startup opens root system.dsk dynamically, without a historical disk-hash pin.',
        existing_spool_mapped_ELF_ROM_guards_retained=True,launch_readiness_not_asserted=True)


def checked_json(c,path,expected_sha=None):
    fp=c.h.fingerprint(path)
    need(fp['mode']==0o400 and fp['bytes']<1048576,'Unsafe receipt/intent: '+str(path))
    if expected_sha is not None:need(fp['sha256']==expected_sha,'Historical receipt seal differs')
    data=json.loads(Path(path).read_bytes(),object_pairs_hook=c.a.d.unique)
    need(c.h.fingerprint(path)==fp,'Receipt changed while reading')
    return data,fp


def session_tree(c,r):
    """Capture actual used-session evidence without resetting or repinning READY."""
    result={};work=c.a.target/'run-ready'
    for path in [c.a.target,*sorted(c.a.target.rglob('*'))]:
        s=path.lstat();rel=str(path.relative_to(c.a.target))
        if stat.S_ISLNK(s.st_mode):
            need(path==work/'lp01.out' and os.readlink(path)==r['printer']['target'],'Unexpected session symlink')
            need(s.st_uid==c.uid and s.st_nlink==1,'Unsafe session link')
            result[rel]=dict(kind='symlink',path=str(path),target=os.readlink(path),device=s.st_dev,inode=s.st_ino,
                uid=s.st_uid,mode=stat.S_IMODE(s.st_mode),links=s.st_nlink,mtime_ns=s.st_mtime_ns,ctime_ns=s.st_ctime_ns)
        elif stat.S_ISDIR(s.st_mode):result[rel]=dict(kind='directory',identity=c.h.directory(path,c.uid))
        else:
            need(stat.S_ISREG(s.st_mode),'Special file in session evidence')
            fp=c.h.fingerprint(path)
            need(fp['uid']==c.uid and fp['links']==1 and fp['device']==c.device and fp['mode'] in (0o400,0o600),'Unsafe session evidence file')
            result[rel]=dict(kind='file',identity=fp)
    return result


def used_session(c,r,ready_fp):
    """Keep frozen preparation authority literal; accept only explicit assessed SHA.
    Closure JSON is checked on Alpha if present, never demanded as a cloud upload.
    Operator's normal-close/usability assessment + exact SHA is explicit authority
    even if a closure receipt was not produced. Contradictory evidence is refused.
    """
    a=c.a;h=c.h;work=a.target/'run-ready'
    actual,fp=checked_json(c,a.target/'READY-RECEIPT.json',READY_SHA)
    need(actual==r and fp==ready_fp,'Original preparation authority changed')
    need(r['status']==c.m.READY_STATUS and r['procedure']==a.own_fp and r['storage']==c.storage() and
        r['accepted_snapshot_digest']==c.m.BASELINE and r['destination']==str(a.target),'Wrong preparation lineage')
    a.d.validate_snapshot(r['preservation'])
    expected={'checkpoint':a.target/'system-after-Y2K-Migration.dsk',
        'internal_backup':a.target/'backup/system-after-Y2K-Migration.dsk','disposable_runtime':work/'system.dsk'}
    need(set(r['copies'])==set(expected),'Wrong preparation roles')
    for role,path in expected.items():
        original=r['copies'][role]
        need(original['path']==str(path) and original['bytes']==SIZE and original['sha256']==FROZEN_SHA and
            original['mode']==(0o600 if role=='disposable_runtime' else 0o400),'Wrong original preparation role')
        if role!='disposable_runtime':need(h.fingerprint(path)==original,'Frozen preboot copy changed: '+role)
    need(len({(x['device'],x['inode']) for x in r['copies'].values()})==3,'Aliased original copies')
    need({x['path'] for x in r['directories']}=={str(a.target),str(a.target/'backup'),str(work)} and len(r['directories'])==3,'Wrong preparation directory roles')
    for directory in r['directories']:need(h.directory(Path(directory['path']),c.uid)==directory,'Preparation directory changed')
    need(set(r['assets'])=={'CREATION-INTENT.json','INITIAL-SHA256SUMS.txt','run-ready/RUN-READY.md'},'Wrong preparation assets')
    for name,asset in r['assets'].items():
        need(asset['path']==str(a.target/name) and h.fingerprint(asset['path'])==asset,'Frozen preparation asset changed')
    need(r['configuration']['path']==str(work/'session.cfg') and h.fingerprint(work/'session.cfg')==r['configuration'] and
        (work/'session.cfg').read_bytes()==c.m.config_bytes(),'Session config changed')
    paths=[*expected.values(),Path(r['printer']['target'])]
    h.idle(paths);h.tools_and_ports(tuple(r['preservation']['checked_ports']))
    runtime=h.fingerprint(work/'system.dsk')
    invariant(r['copies']['disposable_runtime'],runtime,ROLE_KEYS,'Assessed runtime original identity differs')
    need(runtime['sha256']==NEW_SHA,'Source differs from operator-assessed postboot SHA; no automatic repin')
    printer=a.printer_check(work,r['printer'],empty=False)
    invariant(r['printer'],printer,('symlink','target','mount','inode_flags_hex','root'),'Used printer route changed')
    invariant(r['printer']['target_identity'],printer['target_identity'],('device','inode','uid','links','mode'),'Used printer inode changed')
    printer_fp=h.fingerprint(r['printer']['target'])
    start=None;closed=None
    if os.path.lexists(work/'START-INTENT.json'):
        intent,intent_fp=checked_json(c,work/'START-INTENT.json')
        need(intent['status']=='ONE_USE_INTERACTIVE_START_INTENT' and intent['cwd']==str(work) and
            intent['ready_receipt']==ready_fp and intent['disk']==r['copies']['disposable_runtime'] and
            intent['printer']==r['printer'] and intent['ports']==list(c.m.PORTS) and intent['automatic_guest_input'] is False,'Start intent contradicts preparation')
        for role in ('exe','rom'):need(h.fingerprint(intent[role]['path'])==intent[role],'Recorded launch input changed')
        start=intent_fp
    if os.path.lexists(work/'CLOSED-RECEIPT.json'):
        receipt,closed_fp=checked_json(c,work/'CLOSED-RECEIPT.json')
        need(receipt['status']=='INTERACTIVE_CAPTURE_CLOSED_NOT_AUTOMATIC_GUEST_ACCEPTANCE' and
            receipt['returncode']==0 and receipt['frozen_copies_preserved'] is True and
            receipt['original_preservation_digest']==c.m.BASELINE and receipt['primary_replaced'] is False and
            receipt['automatic_guest_input'] is False,'Closure contradicts operator-reported normal return')
        need(receipt['runtime']==runtime and receipt['printer']==printer,'Closed runtime/printer differs from assessed current state')
        need(set(receipt['capture_logs'])=={'input','output','timing'},'Wrong closure capture roles')
        for key,name in [('input','input.raw'),('output','output.raw'),('timing','timing.log')]:
            log=receipt['capture_logs'][key]
            need(log['path']==str(work/'capture-01'/name) and h.fingerprint(log['path'])==log,'Closed capture changed')
        closed=closed_fp
    tree=session_tree(c,r)
    h.idle([Path(item['identity']['path']) for item in tree.values() if item['kind']=='file']+[Path(printer_fp['path'])])
    need(h.fingerprint(work/'system.dsk')==runtime and h.fingerprint(printer_fp['path'])==printer_fp,'Assessed session changed while recording')
    return dict(runtime=runtime,printer=printer,printer_full_fingerprint=printer_fp,evidence_tree=tree,
        start_intent=start,closed_receipt=closed,
        authority='Frederico December18 17:40UTC: normal local boot/interactions/normal return; valid assessed image; explicitly use SHA '+NEW_SHA,
        operator_reported_boot_and_usability_assessed=True,cloud_boot_verified=False,
        closure_basis='Local receipt verified' if closed is not None else 'Operator assessment and exact source SHA; closure receipt absent and not fabricated')


class Context:
    def __init__(self):
        need(os.getuid()==os.geteuid()==1000,'Run as reviewed fred, never sudo Python')
        self.base=Path('/home/fred/co-scientist-outputs');self.own=Path(__file__).absolute()
        need(self.own==self.base/'projectPurge'/NAME,'Wrong installed stage21 location')
        previous=self.base/'projectPurge'/PREVIOUS
        need(previous.resolve(strict=True)==previous,'Aliased stage19 module')
        s=previous.lstat();need(stat.S_ISREG(s.st_mode) and s.st_uid==1000 and s.st_nlink==1 and stat.S_IMODE(s.st_mode)==0o600,'Unsafe stage19 module')
        data=previous.read_bytes();need(sha(data)==PREVIOUS_SHA,'Stage19 source seal differs; no redownload/repin')
        need(all(getattr(s,k)==getattr(previous.lstat(),k) for k in ('st_dev','st_ino','st_size','st_mtime_ns','st_ctime_ns','st_mode','st_uid','st_nlink')),'Stage19 changed while loading')
        self.m=types.ModuleType('stage21_sealed_stage19');self.m.__file__=str(previous)
        exec(compile(data,str(previous),'exec'),self.m.__dict__)
        self.a=self.m.Alpha();self.h=self.a.h;self.parent=self.a.parent;self.uid=self.a.uid;self.device=self.a.device
        self.own_fp=self.a.d.file_seal(self.own,self.uid)
        self.folder=self.parent/FOLDER;self.marker=self.parent/MARKER;self.start_lock=None
    def lock(self,create=False):
        self.a.lock();path=self.base/'LP01-F1 closure and printer pace handover/.lp01-restart.lock'
        need(path.parent.resolve(strict=True)==path.parent and path.parent.stat().st_uid==self.uid,'Unsafe main-launcher lock parent')
        if create:
            try:fd=os.open(path,os.O_RDWR|os.O_CREAT|os.O_EXCL|os.O_NOFOLLOW,0o600)
            except FileExistsError:fd=os.open(path,os.O_RDWR|os.O_NOFOLLOW|os.O_NONBLOCK)
        else:fd=os.open(path,os.O_RDWR|os.O_NOFOLLOW|os.O_NONBLOCK)
        self.start_lock=fd;s=os.fstat(fd)
        need(stat.S_ISREG(s.st_mode) and s.st_uid==self.uid and s.st_nlink==1 and stat.S_IMODE(s.st_mode)==0o600,'Unsafe main-launcher lock')
        fcntl.flock(fd,fcntl.LOCK_EX|fcntl.LOCK_NB)
        need((s.st_dev,s.st_ino)==(path.lstat().st_dev,path.lstat().st_ino) and path.resolve(strict=True)==path,'Main-launcher lock replaced')
        self.start_lock_fp=self.h.fingerprint(path)
    def close(self):
        if self.start_lock is not None:os.close(self.start_lock);self.start_lock=None
        self.a.close()
    def ready(self):
        self.a.snapshot()
        r,fp=checked_json(self,self.a.target/'READY-RECEIPT.json',READY_SHA)
        need(r['preservation']['primary']['sha256']==OLD_SHA,'Unexpected old main authority')
        session=used_session(self,r,fp)
        return r,self.storage(),fp,session
    def seals(self):
        need(len(self.a.locks)==2 and self.start_lock is not None,'Continuous exclusions missing')
        need(self.h.fingerprint(self.start_lock_fp['path'])==self.start_lock_fp,'Held startup lock pathname changed')
        need(self.a.d.file_seal(self.own,self.uid)==self.own_fp,'Stage21 source changed')
        need(self.a.d.file_seal(self.a.own,self.uid)==self.a.own_fp,'Stage19 source changed')
        need(self.a.d.file_seal(self.a.p['tools'].parent/self.m.CHECK17,self.uid,self.m.SHA17)==self.a.c_fp,'Stage17 changed')
        need(self.a.d.file_seal(self.a.p['tools'].parent/self.m.CHECK18,self.uid,self.m.SHA18)==self.a.d_fp,'Stage18 changed')
    def capacity(self,required):return self.a.capacity(required)
    def storage(self):return self.a.storage()


def retained(c,r,storage,trees,current,archive,started,ready_fp,session,assessed=None,marker_fp=None):
    c.seals();need(c.storage()==storage,'Mapped coSci storage changed')
    need(startup(c)==started,'Existing startup source changed')
    need(used_session(c,r,ready_fp)==session,'Assessed source/session evidence changed; no reset/repin')
    h=c.h;old=r['preservation'];primary=c.parent/'system.dsk'
    paths=[Path(fp['path']) for fp in old['protected_records']]
    if archive is not None:paths.append(Path(archive['path']))
    if assessed is not None:paths.append(Path(assessed['path']))
    h.idle(paths);h.tools_and_ports(tuple(old['checked_ports']))
    changed=0;passed=0
    for expected in old['protected_records']:
        actual=h.fingerprint(expected['path'])
        if expected['path']==str(primary):need(actual==current,'Main working image changed');changed+=1
        else:need(actual==expected,'Unrelated protected file changed: '+expected['path']);passed+=1
    need(changed==1 and passed==139,'Wrong original transition inventory')
    for path,fp in old['directories'].items():need(h.directory(Path(path),c.uid)==fp,'Historical directory changed')
    for path,target in old['links'].items():need(Path(path).is_symlink() and os.readlink(path)==target,'Historical link changed')
    a=c.a;need(a.spool.check_root(a.p['spool'],a.p['spool_device'])==old['async_spool_root'],'Async spool root changed')
    for link,target in old['links'].items():
        if Path(link).name=='lp01.out':
            policy=a.spool.check_link(Path(link),Path(target),a.p['spool'],a.p['spool_device'])
            need(policy['root']==old['async_spool_root'] and policy['inode_flags_hex']=='0x80000','Historical printer policy changed')
    for path,tree in trees.items():need(structure(c,Path(path))==tree,'Historical/session inventory changed')
    if archive is not None:need(h.fingerprint(archive['path'])==archive,'Previous main archive changed')
    if assessed is not None:need(h.fingerprint(assessed['path'])==assessed,'New frozen assessed checkpoint changed')
    if marker_fp is None:need(not os.path.lexists(c.marker),'Unexpected current-baseline marker')
    else:need(h.fingerprint(c.marker)==marker_fp,'Current-baseline marker changed')
    for expected in old['protected_records']:
        need(h.fingerprint(expected['path'])==(current if expected['path']==str(primary) else expected),'Original file changed on final pass')
    c.seals();need(c.storage()==storage,'Mapped storage changed at final boundary')
    return dict(unaffected_original_full_fingerprints=passed,authorized_main_path_transitions=changed,
        original_preboot_checkpoints_unchanged=True,assessed_source_and_used_session_preserved=True,
        actual_postboot_source_sha256=NEW_SHA,original_READY_not_repinned=True)


def promote(c,state):
    dirs=[];primary=c.parent/'system.dsk'
    try:
        need(not any(os.path.lexists(p) for p in (c.folder,c.marker,c.parent/OLD_FOLDER)),'Promotion target/marker/old stage20 folder exists; preserve, no retry')
        c.capacity(2*SIZE+HEADROOM)
        r,storage,ready_fp,session=c.ready();started=startup(c);c.seals()
        trees={path:structure(c,Path(path)) for path in r['preservation']['directories']}
        parent=c.m.NewDirectory(c.parent,c.uid,c.device,r['preservation']['directories'][str(c.parent)]);dirs.append(parent)
        folder=parent.child(FOLDER);dirs.append(folder);state['new_promotion_folder']=str(c.folder)
        before=r['preservation']['primary']
        intent=dict(status='ASSESSED_MAIN_PROMOTION_INTENT_NOT_COMPLETE',utc=utc(),previous_primary=before,source=session['runtime'],
            source_authority=session['authority'],stage19_preparation_receipt=ready_fp,procedure=c.own_fp,
            original_preboot_sha256=FROZEN_SHA,assessed_postboot_sha256=NEW_SHA,
            slot_phase='Before EXCHANGE previous-main-system.dsk is incoming NEW main; only after EXCHANGE does it hold original main inode.',
            simulator_started=False)
        folder.put('PROMOTION-INTENT.json',encoded(intent))
        assessed=c.m.copy_image(c.h,Path(session['runtime']['path']),session['runtime'],folder,ASSESSED,True,size=SIZE,sha=NEW_SHA)
        staged=c.m.copy_image(c.h,Path(assessed['path']),assessed,folder,SLOT,False,size=SIZE,sha=NEW_SHA)
        folder.put('STAGED.json',encoded(dict(status='ASSESSED_COPY_FROZEN_AND_NEW_MAIN_STAGED_NOT_INSTALLED',assessed=assessed,staged=staged)))
        r2,storage2,ready2,session2=c.ready()
        need((r2,storage2,ready2,session2)==(r,storage,ready_fp,session),'Accepted closed-session state changed during staging')
        retained(c,r,storage,trees,before,None,started,ready_fp,session,assessed)
        need(c.h.fingerprint(c.folder/SLOT)==staged,'Staged main changed');parent.check();folder.check();c.capacity(HEADROOM)
        state['primary_switch_attempted']=True;exchange(parent.fd,'system.dsk',folder.fd,SLOT);state['primary_switched']=True
        os.fsync(parent.fd);os.fsync(folder.fd)
        current=c.h.fingerprint(primary);previous=c.h.fingerprint(c.folder/SLOT)
        invariant(staged,current,('sha256','bytes','device','inode','mtime_ns','uid','mode','links'),'Installed main differs from staged assessed image')
        invariant(before,previous,('sha256','bytes','device','inode','mtime_ns','uid','mode','links'),'Original main inode not preserved')
        need(current['sha256']==NEW_SHA and previous['sha256']==OLD_SHA,'Wrong main transition')
        fd=os.open(c.folder/SLOT,os.O_RDONLY|os.O_NOFOLLOW)
        try:
            need((os.fstat(fd).st_dev,os.fstat(fd).st_ino)==(before['device'],before['inode']),'Archive inode changed before freeze')
            os.fchmod(fd,0o400);os.fsync(fd)
        finally:os.close(fd)
        previous=c.h.fingerprint(c.folder/SLOT);need(previous['mode']==0o400,'Archive freeze failed')
        checks=retained(c,r,storage,trees,current,previous,started,ready_fp,session,assessed)
        marker=dict(status='CURRENT_MAIN_BASELINE_OPERATOR_ASSESSED_POSTBOOT_Y2K',utc=utc(),primary=current,
            frozen_assessed_checkpoint=assessed,previous_primary=previous,assessed_original_source=session['runtime'],
            original_preboot_checkpoint=r['copies']['checkpoint'],startup=started,
            promotion_receipt=str(c.folder/'PROMOTION-RECEIPT.json'),completion_requires_receipt=True,
            operator_reported_boot_and_usability_assessed=True,cloud_boot_verified=False,simulator_started=False)
        parent.put(MARKER,encoded(marker));marker_fp=c.h.fingerprint(c.marker)
        checks=retained(c,r,storage,trees,current,previous,started,ready_fp,session,assessed,marker_fp)
        result=dict(status=STATUS,utc=utc(),procedure=c.own_fp,primary=current,previous_primary=previous,
            frozen_assessed_checkpoint=assessed,assessed_session=session,current_baseline_marker=marker_fp,
            stage19_completion=ready_fp,storage=storage,startup=started,checks=checks,
            historical_stage19=r,historical_structures=trees,available_after=c.capacity(HEADROOM),
            main_baseline_actually_updated=True,operator_reported_boot_and_usability_assessed=True,
            cloud_boot_verified=False,simulator_started=False,guest_input_sent=False,
            next='Root main now contains the explicitly assessed18a076f0 postboot state. Frozen2d38 originals and used-session evidence are unchanged; new frozen assessed18a copy and old main retained. No old checker repin, no automatic launch, no rerun.')
        folder.put('PROMOTION-RECEIPT.json',encoded(result));state['promotion_complete']=True
        return dict(result,promotion_receipt=c.h.fingerprint(c.folder/'PROMOTION-RECEIPT.json'))
    finally:
        for directory in reversed(dirs):directory.close()


def check_main(c):
    r,fp=checked_json(c,c.folder/'PROMOTION-RECEIPT.json')
    need(r['status']==STATUS and r['procedure']==c.own_fp,'Wrong stage21 deployment lineage')
    need(r['primary']['path']==str(c.parent/'system.dsk') and r['primary']['sha256']==NEW_SHA and r['primary']['bytes']==SIZE and r['primary']['mode']==0o600,'Wrong installed assessed main')
    need(r['previous_primary']['path']==str(c.folder/SLOT) and r['previous_primary']['sha256']==OLD_SHA and r['previous_primary']['mode']==0o400,'Wrong previous main role')
    assessed=r['frozen_assessed_checkpoint'];need(assessed['path']==str(c.folder/ASSESSED) and assessed['sha256']==NEW_SHA and assessed['bytes']==SIZE and assessed['mode']==0o400,'Wrong frozen assessed role')
    checks=retained(c,r['historical_stage19'],r['storage'],r['historical_structures'],r['primary'],r['previous_primary'],r['startup'],r['stage19_completion'],r['assessed_session'],assessed,r['current_baseline_marker'])
    return dict(status='ASSESSED_MAIN_AS_PROMOTED_STATE_VERIFIED_NO_LAUNCH',utc=utc(),primary=r['primary'],frozen_assessed_checkpoint=assessed,
        promotion_receipt=fp,checks=checks,simulator_started=False,limit='As-promoted state only, before subsequent legitimate guest writes.')


def main():
    parser=argparse.ArgumentParser(description=__doc__);modes=parser.add_mutually_exclusive_group(required=True)
    modes.add_argument('--promote',action='store_true');modes.add_argument('--check-main',action='store_true');args=parser.parse_args()
    c=None;state=dict(promotion_complete=False,primary_switch_attempted=False,primary_switched=False,simulator_started=False)
    mask=os.umask(0o077)
    try:
        c=Context();c.lock(create=args.promote);result=promote(c,state) if args.promote else check_main(c);rc=0
    except (Exception,KeyboardInterrupt) as error:
        result=dict(status='STOP_ASSESSED_MAIN_PROMOTION_PRESERVE_ALL_NO_RETRY',utc=utc(),error_type=type(error).__name__,error=str(error),progress=state,
            action='Primary may have switched if attempted. Preserve all old/new media/session/receipts. No rerun, rollback, overwrite, delete, reset, repin, signal or launch. Return full output.')
        rc=2
    finally:
        if c is not None:c.close()
        os.umask(mask)
    print(json.dumps(result,indent=2));return rc


if __name__=='__main__':raise SystemExit(main())
