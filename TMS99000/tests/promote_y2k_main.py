#!/usr/bin/env python3
"""Stage20: ACTUAL post-Y2K main baseline installation, no launch or guest input.
Frozen per-process checkpoints retain replay/backup; the main working baseline
advances. Explicit --promote or --check-main required. No force/resume/rollback.
Frederico Carlos Wilhelms; TI; Dave Pitts/original contributors.
Academia Co-scientist/Academia.edu, GPT-6.1 Sol, remote headless Linux.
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
NAME='SYS300-Y2K-STAGE20-promote-main.py'
PREVIOUS='SYS300-Y2K-STAGE19-checkpoint.py'
PREVIOUS_SHA='f78873a7e53538a2e0b17754d1c628a436dadbcb194f54fef572d56fe84370df'
READY_SHA='746164b79fe36dbae8fc3b38c142e38d84ee51180d0da276567ba81faa93f3a3'
HELPER_SHA='aa163938849cf2ffc78223469b9d15bad7e8405923ee01c3a8758aef9c2337e7'
WRAPPER_SHA='1b5d108596d3a7bf62de2a3ed2677a4d3561adc8a5cd402d9add29101281920f'
CONFIG_SHA='7f56a34b54ec18d459c9932b68d2699ef67bbb445a6768d6c233a94e09285730'
OLD_SHA='d8f0bd7206450c7eb51f88fae615efc911b17782d5d17c69f52b731872f58dab'
NEW_SHA='2d38ebc8f4140098228dafc36de5a4d5a6a066fcedb129585066b37815a36276'
SIZE=238253328
HEADROOM=256*1024*1024
FOLDER='baseline-promotion-post-Y2K-20261218'
MARKER='CURRENT-BASELINE.json'
SLOT='previous-main-system.dsk'
STATUS='MAIN_BASELINE_POST_Y2K_INSTALLED_PREVIOUS_MAIN_PRESERVED_NO_LAUNCH'


def need(ok,message):
    if not ok:raise RuntimeError(message)


def utc():return datetime.datetime.now(datetime.timezone.utc).isoformat()
def encoded(value):return (json.dumps(value,indent=2)+'\n').encode()
def sha(data):return hashlib.sha256(data).hexdigest()


def exchange(left_fd,left_name,right_fd,right_name):
    """Linux atomic EXCHANGE: both existing single-link inodes survive, no gap.
    NO fallback to rename-overwrite, unlink, hardlink or destructive recovery.
    """
    for name in (left_name,right_name):need(name not in ('','.','..') and '/' not in name,'Unsafe exchange component')
    libc=ctypes.CDLL(None,use_errno=True)
    function=getattr(libc,'renameat2',None)
    need(function is not None,'libc renameat2 unavailable; preserve state, no fallback')
    function.argtypes=[ctypes.c_int,ctypes.c_char_p,ctypes.c_int,ctypes.c_char_p,ctypes.c_uint]
    function.restype=ctypes.c_int
    rc=function(left_fd,os.fsencode(left_name),right_fd,os.fsencode(right_name),2) # RENAME_EXCHANGE
    if rc!=0:
        code=ctypes.get_errno();raise OSError(code,os.strerror(code))


def invariant(before,after,keys,message):
    need(all(before[k]==after[k] for k in keys),message)


def structure(a,folder):
    """All historical root entries retained; only new promotion folder/marker excluded."""
    result={}
    for path in folder.rglob('*'):
        rel=path.relative_to(folder)
        if path==a.parent/MARKER or a.parent/FOLDER==path or a.parent/FOLDER in path.parents:continue
        s=path.lstat()
        result[str(rel)]='link:'+os.readlink(path) if stat.S_ISLNK(s.st_mode) else ('directory' if stat.S_ISDIR(s.st_mode) else 'file')
    return result


def startup(a):
    """Reconcile EXISTING main path without executing or editing any old launcher.
    Exact sealed helper reads RUN/system.dsk dynamically, not an old disk hash.
    """
    helper=a.base/'LP01-F1 closure and printer pace handover/LP01-restart-isolated-spool.py'
    paths={'wrapper':(a.parent/'LP01-start-pristine.sh',WRAPPER_SHA),
           'config':(a.parent/'host-reference.cfg',CONFIG_SHA),'helper':(helper,HELPER_SHA)}
    fps={}
    for key,(path,digest) in paths.items():
        fp=a.h.fingerprint(path);need(fp['sha256']==digest,'Existing startup source differs: '+key);fps[key]=fp
    config=(a.parent/'host-reference.cfg').read_bytes()
    need(b'a d0 >F800 13 system.dsk\n' in config,'Main startup does not attach the root working image')
    return dict(inputs=fps,main_disk=str(a.parent/'system.dsk'),existing_startup_reconciled=True,
        wrapper_and_config_left_unchanged=True,reason='Existing sealed launcher selects root system.dsk dynamically; replacing that working image updates its target without source repinning.',
        launch_readiness_not_asserted=True,spool='Existing empty-spool/mapped-device/ELF/ROM checks remain in force. No spool is opened for writing, cleared, or truncated by promotion.')


class Context:
    def __init__(self):
        need(os.getuid()==os.geteuid()==1000,'Run as reviewed fred, never sudo Python')
        self.base=Path('/home/fred/co-scientist-outputs');self.own=Path(__file__).absolute()
        need(self.own==self.base/'projectPurge'/NAME,'Wrong installed stage20 location')
        previous=self.base/'projectPurge'/PREVIOUS
        need(previous.resolve(strict=True)==previous,'Aliased stage19 module')
        s=previous.lstat();need(stat.S_ISREG(s.st_mode) and s.st_uid==1000 and s.st_nlink==1 and stat.S_IMODE(s.st_mode)==0o600,'Unsafe stage19 module')
        data=previous.read_bytes();need(sha(data)==PREVIOUS_SHA,'Stage19 seal differs; no redownload/repin')
        need(all(getattr(s,k)==getattr(previous.lstat(),k) for k in ('st_dev','st_ino','st_size','st_mtime_ns','st_ctime_ns','st_mode','st_uid','st_nlink')),'Stage19 changed while loading')
        self.m=types.ModuleType('stage20_sealed_stage19');self.m.__file__=str(previous)
        exec(compile(data,str(previous),'exec'),self.m.__dict__)
        self.a=self.m.Alpha();self.h=self.a.h;self.parent=self.a.parent;self.uid=self.a.uid;self.device=self.a.device
        self.own_fp=self.a.d.file_seal(self.own,self.uid)
        self.folder=self.parent/FOLDER;self.marker=self.parent/MARKER;self.start_lock=None
    def lock(self,create=False):
        self.a.lock()
        # Existing main launcher cooperates on THIS lock, not the stage19 dirs.
        path=self.base/'LP01-F1 closure and printer pace handover/.lp01-restart.lock'
        need(path.parent.resolve(strict=True)==path.parent and path.parent.stat().st_uid==self.uid,'Unsafe legacy startup-lock parent')
        if create:
            try:fd=os.open(path,os.O_RDWR|os.O_CREAT|os.O_EXCL|os.O_NOFOLLOW,0o600)
            except FileExistsError:fd=os.open(path,os.O_RDWR|os.O_NOFOLLOW|os.O_NONBLOCK)
        else:fd=os.open(path,os.O_RDWR|os.O_NOFOLLOW|os.O_NONBLOCK)
        self.start_lock=fd;s=os.fstat(fd)
        need(stat.S_ISREG(s.st_mode) and s.st_uid==self.uid and s.st_nlink==1 and stat.S_IMODE(s.st_mode)==0o600,'Unsafe main startup lock')
        fcntl.flock(fd,fcntl.LOCK_EX|fcntl.LOCK_NB)
        need((s.st_dev,s.st_ino)==(path.lstat().st_dev,path.lstat().st_ino) and path.resolve(strict=True)==path,'Main startup lock replaced')
        self.start_lock_fp=self.h.fingerprint(path)
    def close(self):
        if self.start_lock is not None:os.close(self.start_lock);self.start_lock=None
        self.a.close()
    def ready(self):
        r,storage,receipt=self.m.ready_check(self.a)
        need(receipt['sha256']==READY_SHA,'Stage19 completion receipt differs from accepted Alpha result')
        need(r['preservation']['primary']['sha256']==OLD_SHA and r['copies']['checkpoint']['sha256']==NEW_SHA,'Wrong baseline transition')
        return r,storage,receipt
    def seals(self):
        need(len(self.a.locks)==2 and self.start_lock is not None,'Continuous root/candidate/main-launcher exclusions missing')
        need(self.h.fingerprint(self.start_lock_fp['path'])==self.start_lock_fp,'Held main-startup lock pathname changed')
        need(self.a.d.file_seal(self.own,self.uid)==self.own_fp,'Promotion procedure changed')
        need(self.a.d.file_seal(self.a.own,self.uid)==self.a.own_fp,'Stage19 procedure changed')
        need(self.a.d.file_seal(self.a.p['tools'].parent/self.m.CHECK17,self.uid,self.m.SHA17)==self.a.c_fp,'Stage17 changed')
        need(self.a.d.file_seal(self.a.p['tools'].parent/self.m.CHECK18,self.uid,self.m.SHA18)==self.a.d_fp,'Stage18 changed')
    def capacity(self,required):return self.a.capacity(required)
    def storage(self):return self.a.storage()


def retained(c,r,storage,trees,new_primary,archive,started,ready_fp,marker_fp=None):
    """Verify REAL current fingerprints; never disguise new primary as old state.
    Exactly one original140 path transitions. Its old inode survives in archive.
    """
    a=c.a;h=c.h;primary=c.parent/'system.dsk';old=r['preservation'];c.seals()
    a.d.validate_snapshot(old)
    ready_path=a.target/'READY-RECEIPT.json'
    need(ready_fp['sha256']==READY_SHA and h.fingerprint(ready_path)==ready_fp,'Frozen stage19 completion receipt changed')
    need(json.loads(ready_path.read_bytes(),object_pairs_hook=a.d.unique)==r,'Historical stage19 authority differs from sealed ready receipt')
    need(c.storage()==storage,'Mapped coSci mount/device changed')
    need(startup(c)==started,'Existing startup inputs changed')
    paths=[Path(fp['path']) for fp in old['protected_records']]
    paths += [Path(fp['path']) for fp in r['copies'].values()]
    if archive is not None:paths.append(Path(archive['path']))
    h.idle(paths)
    h.tools_and_ports(tuple(old['checked_ports']))
    passed=0;changed=0
    for expected in old['protected_records']:
        actual=h.fingerprint(expected['path'])
        if expected['path']==str(primary):
            need(actual==new_primary,'Main working image changed during promotion');changed+=1
        else:need(actual==expected,'Unrelated protected file changed: '+expected['path']);passed+=1
    need(changed==1 and passed==139,'Wrong original transition inventory')
    for path,fp in old['directories'].items():need(h.directory(Path(path),c.uid)==fp,'Historical directory changed')
    for path,target in old['links'].items():need(Path(path).is_symlink() and os.readlink(path)==target,'Historical link changed')
    need(a.spool.check_root(a.p['spool'],a.p['spool_device'])==old['async_spool_root'],'Async spool root changed')
    for link,target in old['links'].items():
        if Path(link).name=='lp01.out':
            policy=a.spool.check_link(Path(link),Path(target),a.p['spool'],a.p['spool_device'])
            need(policy['root']==old['async_spool_root'] and policy['inode_flags_hex']=='0x80000','Closed printer policy changed')
    for fp in r['copies'].values():need(h.fingerprint(fp['path'])==fp,'Frozen checkpoint/backup/staged runtime changed')
    need(h.fingerprint(r['configuration']['path'])==r['configuration'],'Run-ready config changed')
    for fp in r['assets'].values():need(h.fingerprint(fp['path'])==fp,'Stage19 evidence changed')
    for fp in r['directories']:need(h.directory(Path(fp['path']),c.uid)==fp,'Stage19 directory changed')
    need(a.printer_check(a.target/'run-ready',r['printer'])==r['printer'],'Stage19 private printer changed')
    for path,tree in trees.items():need(structure(c,Path(path))==tree,'Historical inventory/link kind changed: '+path)
    if archive is not None:need(h.fingerprint(archive['path'])==archive,'Previous main archive changed')
    if marker_fp is None:need(not os.path.lexists(c.marker),'Current-baseline marker appeared unexpectedly')
    else:need(h.fingerprint(c.marker)==marker_fp,'Current-baseline marker changed')
    # Second real-file pass closes the interval of structure/policy queries.
    for expected in old['protected_records']:
        need(h.fingerprint(expected['path'])==(new_primary if expected['path']==str(primary) else expected),'Protected file changed on final pass')
    need(h.fingerprint(primary)==new_primary,'Main changed on final pass')
    c.seals();need(c.storage()==storage,'Mapped storage changed at final boundary')
    return dict(unaffected_original_full_fingerprints=passed,authorized_main_path_transitions=changed,
        all_frozen_checkpoints_and_runready_preserved=True,historical_directories_links_inventories_preserved=True,
        privileged_idle_and_listener_checks_passed=True,old_snapshot_not_claimed_unchanged=True)


def promote(c,state):
    dirs=[];primary=c.parent/'system.dsk'
    try:
        need(not os.path.lexists(c.folder) and not os.path.lexists(c.marker),'Promotion folder/marker exists; preserve all state, no retry')
        c.capacity(SIZE+HEADROOM)
        r,storage,ready_fp=c.ready();started=startup(c);c.seals()
        trees={path:structure(c,Path(path)) for path in r['preservation']['directories']}
        parent=c.m.NewDirectory(c.parent,c.uid,c.device,r['preservation']['directories'][str(c.parent)]);dirs.append(parent)
        folder=parent.child(FOLDER);dirs.append(folder);state['new_promotion_folder']=str(c.folder)
        before=r['preservation']['primary']
        intent=dict(status='MAIN_PROMOTION_INTENT_NOT_COMPLETE',utc=utc(),old_primary=before,
            source_checkpoint=r['copies']['checkpoint'],stage19_receipt=ready_fp,procedure=c.own_fp,
            exchange_plan='Before exchange previous-main-system.dsk is the verified NEW staged image; after atomic EXCHANGE it holds the ORIGINAL main inode. Only completed receipts establish roles.',
            authorized_changes=['root system.dsk pathname replaced by independent writable post-Y2K copy',
                'original main inode retained at previous-main-system.dsk, then frozen0400',
                'new CURRENT-BASELINE.json and new promotion evidence directory'],simulator_started=False)
        folder.put('PROMOTION-INTENT.json',encoded(intent))
        staged=c.m.copy_image(c.h,Path(r['copies']['checkpoint']['path']),r['copies']['checkpoint'],folder,SLOT,False)
        folder.put('STAGED.json',encoded(dict(status='NEW_IMAGE_STAGED_NOT_INSTALLED',staged=staged,old_primary=before)))
        # Fresh full old-state authority AFTER all staging; locks never released.
        r2,storage2,ready2=c.ready()
        need(r2==r and storage2==storage and ready2==ready_fp,'Accepted prepromotion state changed')
        retained(c,r,storage,trees,before,None,started,ready_fp)
        need(c.h.fingerprint(c.folder/SLOT)==staged,'Staged incoming image changed')
        parent.check();folder.check();c.capacity(HEADROOM)
        state['primary_switch_attempted']=True
        exchange(parent.fd,'system.dsk',folder.fd,SLOT)
        state['primary_switched']=True
        os.fsync(parent.fd);os.fsync(folder.fd)
        current=c.h.fingerprint(primary);previous=c.h.fingerprint(c.folder/SLOT)
        invariant(staged,current,('sha256','bytes','device','inode','mtime_ns','uid','mode','links'),'Installed main differs from staged image')
        invariant(before,previous,('sha256','bytes','device','inode','mtime_ns','uid','mode','links'),'Original main inode was not retained intact')
        need(current['sha256']==NEW_SHA and previous['sha256']==OLD_SHA,'Wrong main image transition')
        fd=os.open(c.folder/SLOT,os.O_RDONLY|os.O_NOFOLLOW)
        try:
            need((os.fstat(fd).st_dev,os.fstat(fd).st_ino)==(before['device'],before['inode']),'Archive inode changed before freeze')
            os.fchmod(fd,0o400);os.fsync(fd)
        finally:os.close(fd)
        previous=c.h.fingerprint(c.folder/SLOT);need(previous['mode']==0o400,'Archive freeze failed')
        checks=retained(c,r,storage,trees,current,previous,started,ready_fp)
        marker=dict(status='CURRENT_MAIN_BASELINE_POST_Y2K',promoted_utc=utc(),primary=current,
            frozen_source=r['copies']['checkpoint'],frozen_internal_backup=r['copies']['internal_backup'],
            previous_primary=previous,promotion_receipt=str(c.folder/'PROMOTION-RECEIPT.json'),
            startup=started,completion_requires_receipt=True,simulator_started=False,guest_input_sent=False,boot_test_passed=False)
        parent.put(MARKER,encoded(marker));marker_fp=c.h.fingerprint(c.marker)
        checks=retained(c,r,storage,trees,current,previous,started,ready_fp,marker_fp)
        result=dict(status=STATUS,utc=utc(),procedure=c.own_fp,primary=current,previous_primary=previous,
            checkpoint=r['copies']['checkpoint'],internal_backup=r['copies']['internal_backup'],
            current_baseline_marker=marker_fp,stage19_completion=ready_fp,storage=storage,startup=started,
            checks=checks,historical_stage19=r,historical_structures=trees,
            available_after=c.capacity(HEADROOM),simulator_started=False,guest_input_sent=False,
            main_baseline_actually_updated=True,boot_test_passed=False,
            old_stage17_stage19_checkers_now_historical=True,
            next='Main system.dsk is now the writable post-Y2K baseline for the next process. Frozen sources and prior main retained. Do not rerun promotion or repin/reuse old stage17/19 snapshots. No startup was executed.')
        folder.put('PROMOTION-RECEIPT.json',encoded(result))
        state['promotion_complete']=True
        return dict(result,promotion_receipt=c.h.fingerprint(c.folder/'PROMOTION-RECEIPT.json'))
    finally:
        for directory in reversed(dirs):directory.close()


def check_main(c):
    path=c.folder/'PROMOTION-RECEIPT.json';fp=c.h.fingerprint(path)
    need(fp['mode']==0o400 and fp['bytes']<1048576,'Unsafe promotion receipt')
    r=json.loads(path.read_bytes(),object_pairs_hook=c.a.d.unique)
    need(c.h.fingerprint(path)==fp,'Promotion receipt changed')
    need(r['status']==STATUS and r['procedure']==c.own_fp,'Wrong deployment lineage')
    need(r['primary']['path']==str(c.parent/'system.dsk') and r['primary']['sha256']==NEW_SHA and
        r['primary']['bytes']==SIZE and r['primary']['mode']==0o600,'Wrong installed baseline role')
    need(r['previous_primary']['path']==str(c.folder/SLOT) and r['previous_primary']['sha256']==OLD_SHA and
        r['previous_primary']['mode']==0o400,'Wrong previous-main role')
    checks=retained(c,r['historical_stage19'],r['storage'],r['historical_structures'],r['primary'],r['previous_primary'],r['startup'],r['stage19_completion'],r['current_baseline_marker'])
    return dict(status='PROMOTED_MAIN_BASELINE_VERIFIED_NO_LAUNCH',utc=utc(),primary=r['primary'],previous_primary=r['previous_primary'],
        promotion_receipt=fp,current_baseline_marker=r['current_baseline_marker'],checks=checks,simulator_started=False,
        limit='This verifies as-promoted state, not a general runtime checker after subsequent legitimate guest writes.')


def main():
    parser=argparse.ArgumentParser(description=__doc__);modes=parser.add_mutually_exclusive_group(required=True)
    modes.add_argument('--promote',action='store_true');modes.add_argument('--check-main',action='store_true');args=parser.parse_args()
    c=None;state=dict(promotion_complete=False,primary_switch_attempted=False,primary_switched=False,simulator_started=False)
    mask=os.umask(0o077)
    try:
        c=Context();c.lock(create=args.promote);result=promote(c,state) if args.promote else check_main(c);rc=0
    except (Exception,KeyboardInterrupt) as error:
        result=dict(status='STOP_MAIN_PROMOTION_PRESERVE_ALL_NO_RETRY',utc=utc(),error_type=type(error).__name__,error=str(error),progress=state,
            action='Primary may have switched if attempted. Preserve ALL original/new objects. No rerun/rollback/overwrite/delete/repin/launch/kill. Return full output.')
        rc=2
    finally:
        if c is not None:c.close()
        os.umask(mask)
    print(json.dumps(result,indent=2));return rc


if __name__=='__main__':raise SystemExit(main())
