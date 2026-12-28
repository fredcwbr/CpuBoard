#!/usr/bin/env python3
"""Stage19: one-go new checkpoint, internal full backup and disposable run-ready copy.
Default/help never boot. --prepare creates only new objects; --start-ready is a
separate, one-use, foreground-confirmed interactive launch, never automated SCI.
Frederico Carlos Wilhelms; TI; Dave Pitts/original contributors.
Academia Co-scientist/Academia.edu, GPT-6.1 Sol; remote headless Linux.
"""
import argparse
import datetime
import fcntl
import hashlib
import json
import os
from pathlib import Path
import shlex
import stat
import subprocess
import sys
import time
import types
sys.dont_write_bytecode=True
NAME='SYS300-Y2K-STAGE19-checkpoint.py'
CHECK17='SYS300-Y2K-STAGE17-postcommit-check.py'
CHECK18='SYS300-Y2K-STAGE18-destination-check.py'
SHA17='d863ef4bc8147d34a8df614877eca8bd8a4010a5e26607cc02482a7e871a3533'
SHA18='93bc0ae15d0845d9228e974066bbd0f99d2c4089f85dbedb99f8e1def8d52fc8'
BASELINE='aa35944e3b3720231da17bdcc5803f00c8cd34adadf31327d8f7aad4618d0018'
FINAL_SHA='2d38ebc8f4140098228dafc36de5a4d5a6a066fcedb129585066b37815a36276'
IMAGE_BYTES=238253328
HEADROOM=256*1024*1024
REQUIRED=3*IMAGE_BYTES+HEADROOM
TARGET='SYS300-checkpoint-post-Y2K-Migration-20261218'
PORTS=(24416,24417,24418,24419)
READY_STATUS='CHECKPOINT_BACKUP_AND_DISPOSABLE_RUN_COPY_READY_NOT_BOOT_TESTED'
FP_KEYS=('st_dev','st_ino','st_size','st_mtime_ns','st_ctime_ns','st_mode','st_uid','st_nlink')


def need(ok,message):
    if not ok:raise RuntimeError(message)


def utc():return datetime.datetime.now(datetime.timezone.utc).isoformat()
def digest(data):return hashlib.sha256(data).hexdigest()
def encoded(value):return (json.dumps(value,indent=2)+'\n').encode()


def full_write(fd,data):
    view=memoryview(data)
    while view:
        try:n=os.write(fd,view)
        except InterruptedError:continue
        need(n>0,'Zero/negative write; partial object preserved');view=view[n:]


def fp_stat(s,path,sha):
    return dict(path=str(path),sha256=sha,bytes=s.st_size,device=s.st_dev,inode=s.st_ino,
        mtime_ns=s.st_mtime_ns,ctime_ns=s.st_ctime_ns,uid=s.st_uid,mode=stat.S_IMODE(s.st_mode),links=s.st_nlink)


class NewDirectory:
    """All creations relative to a checked, held directory FD; no overwrite APIs."""
    def __init__(self,path,uid,device,expected=None):
        self.path=Path(path);self.uid=uid;self.device=device;self.fd=None
        need(self.path.resolve(strict=True)==self.path,'Aliased directory: '+str(path))
        fd=os.open(self.path,os.O_RDONLY|os.O_DIRECTORY|os.O_NOFOLLOW)
        try:
            s=os.fstat(fd)
            need(stat.S_ISDIR(s.st_mode) and s.st_uid==uid and s.st_dev==device and stat.S_IMODE(s.st_mode)==0o700,'Unsafe directory: '+str(path))
            self.identity=(s.st_dev,s.st_ino,s.st_uid,stat.S_IMODE(s.st_mode));self.fd=fd
            self.check()
            if expected is not None:need(self.record()==expected,'Parent differs from accepted authority')
        except BaseException:
            os.close(fd);self.fd=None;raise
    def check(self):
        need(self.path.resolve(strict=True)==self.path,'Directory pathname aliased')
        for s in (os.fstat(self.fd),self.path.lstat()):
            need(stat.S_ISDIR(s.st_mode) and (s.st_dev,s.st_ino,s.st_uid,stat.S_IMODE(s.st_mode))==self.identity,'Directory replaced or changed')
    def record(self):
        self.check();d,i,u,m=self.identity
        return dict(path=str(self.path),device=d,inode=i,uid=u,mode=m)
    def child(self,name):
        self.check();need(name not in ('','.','..') and '/' not in name,'Unsafe new component')
        os.mkdir(name,mode=0o700,dir_fd=self.fd);os.fsync(self.fd)
        return NewDirectory(self.path/name,self.uid,self.device)
    def open_new(self,name):
        self.check();need(name not in ('','.','..') and '/' not in name,'Unsafe file component')
        fd=os.open(name,os.O_WRONLY|os.O_CREAT|os.O_EXCL|os.O_NOFOLLOW,0o600,dir_fd=self.fd)
        try:
            s=os.fstat(fd)
            need(stat.S_ISREG(s.st_mode) and s.st_uid==self.uid and s.st_nlink==1 and s.st_dev==self.device and stat.S_IMODE(s.st_mode)==0o600,'Unsafe new file')
            self.check();return fd
        except BaseException:os.close(fd);raise
    def put(self,name,data,mode=0o400):
        fd=self.open_new(name)
        try:
            full_write(fd,data);os.fsync(fd);os.fchmod(fd,mode);os.fsync(fd)
        finally:os.close(fd)
        self.check();os.fsync(self.fd)
    def close(self):
        if self.fd is not None:os.close(self.fd);self.fd=None


def copy_image(h,source,expected,directory,name,frozen,size=IMAGE_BYTES,sha=FINAL_SHA):
    """Stream ALL bytes (no links/reflinks/sparse-seek), fsync, then reread/hash.
    Only a freshly O_EXCL-created destination FD can be chmodded here.
    """
    need(expected['bytes']==size and expected['sha256']==sha,'Wrong copy authority')
    need(h.fingerprint(source)==expected,'Source differs before copy')
    src=os.open(source,os.O_RDONLY|os.O_NOFOLLOW|os.O_NONBLOCK);dst=None
    try:
        before=os.fstat(src)
        need(stat.S_ISREG(before.st_mode) and fp_stat(before,source,sha)==expected,'Source changed before open')
        fcntl.flock(src,fcntl.LOCK_SH|fcntl.LOCK_NB)
        dst=directory.open_new(name);s=os.fstat(dst)
        need((s.st_dev,s.st_ino)!=(before.st_dev,before.st_ino),'Copy aliases source')
        hashed=hashlib.sha256();count=0
        while True:
            chunk=os.read(src,1024*1024)
            if not chunk:break
            count+=len(chunk);need(count<=size,'Source grew during copy')
            hashed.update(chunk);full_write(dst,chunk)
        need(count==size and hashed.hexdigest()==sha,'Source copy stream size/hash mismatch')
        need(all(getattr(before,k)==getattr(os.fstat(src),k) for k in FP_KEYS),'Source metadata changed while copying')
        os.fsync(dst);os.fchmod(dst,0o400 if frozen else 0o600);os.fsync(dst)
        need(os.fstat(dst).st_blocks*512>=size,'Full copy allocation not established')
    finally:
        if dst is not None:os.close(dst)
        os.close(src)
    directory.check();os.fsync(directory.fd)
    need(h.fingerprint(source)==expected,'Source changed after copy')
    fp=h.fingerprint(directory.path/name)
    need((fp['bytes'],fp['sha256'],fp['mode'],fp['links'])==(size,sha,0o400 if frozen else 0o600,1),'Reread copy verification failed')
    return fp


def config_bytes():
    return (''.join(f'a v{i}/u >{0x100+i*0x20:X} 10 {port}\n' for i,port in enumerate(PORTS))+
        'a t0 >F980 11 NULL\na m0 >F880 9 NULL\na p >180 14 lp01.out\na d0 >F800 13 system.dsk\n').encode()


def launch_block(procedure,sha):
    body='\n'.join(['set -euo pipefail','sudo -v',
        'printf "%s  %s\\n" '+sha+' '+shlex.quote(str(procedure))+' | sha256sum -c -',
        'python3 -I -B '+shlex.quote(str(procedure))+' --start-ready'])
    return ('if bash --noprofile --norc -c '+shlex.quote(body)+'; then\n'
        '    printf "\\nRUN_CLOSED_EXIT_0\\n"\nelse\n'
        '    printf "\\nRUN_STOPPED; preserve all outputs.\\n"\nfi')


class Alpha:
    """No alternate host, target, UID, size, hash or policy options on the CLI."""
    def __init__(self):
        need(os.getuid()==os.geteuid()==1000,'Run as reviewed fred, never sudo Python')
        self.uid=1000;self.device=64781;self.locks=[]
        self.base=Path('/home/fred/co-scientist-outputs');purge=self.base/'projectPurge'
        self.own=Path(__file__).absolute();need(self.own==purge/NAME,'Wrong installed procedure location')
        # Load ONLY exact sealed read-only modules, never any consumed launcher.
        self.d=self.load(purge/CHECK18,SHA18,'stage19_sealed_destination')
        self.own_fp=self.d.file_seal(self.own,self.uid)
        self.c=self.load(purge/CHECK17,SHA17,'stage19_sealed_postcommit')
        self.c_fp=self.d.file_seal(purge/CHECK17,self.uid,SHA17)
        self.d_fp=self.d.file_seal(purge/CHECK18,self.uid,SHA18)
        self.p=self.c.profile();self.parent=self.p['root'];self.target=self.parent/TARGET
        helper=self.p['tools']/'preflight_y2k_maintenance.py'
        need(helper.resolve(strict=True)==helper,'Aliased pure helper')
        data=helper.read_bytes();need(digest(data)==self.c.HELPER_SHA,'Pure helper seal changed')
        self.h=types.ModuleType('stage19_sealed_primitives');self.h.__file__=str(helper)
        exec(compile(data,str(helper),'exec'),self.h.__dict__)
        self.spool=self.c.pinned(self.h,self.p['tools']/'async_spool.py',self.c.ASYNC_SHA,'stage19_sealed_async')
        self.env=self.c.Environment(self.h,self.spool)
    def load(self,path,sha,name):
        need(path.resolve(strict=True)==path,'Aliased sealed module')
        s=path.lstat();need(stat.S_ISREG(s.st_mode) and s.st_uid==self.uid and s.st_nlink==1 and stat.S_IMODE(s.st_mode)==0o600,'Unsafe sealed module')
        data=path.read_bytes();need(digest(data)==sha,'Sealed module source changed')
        t=path.lstat();need(all(getattr(s,k)==getattr(t,k) for k in FP_KEYS),'Module changed while reading')
        module=types.ModuleType(name);module.__file__=str(path)
        exec(compile(data,str(path),'exec'),module.__dict__);return module
    def lock(self):
        for path in (self.parent,self.p['candidate_dir']):
            before=self.h.directory(path,self.uid);fd=os.open(path,os.O_RDONLY|os.O_DIRECTORY|os.O_NOFOLLOW)
            self.locks.append(fd);fcntl.flock(fd,fcntl.LOCK_EX|fcntl.LOCK_NB)
            need((os.fstat(fd).st_dev,os.fstat(fd).st_ino)==(before['device'],before['inode']),'Lock directory changed')
    def close(self):
        for fd in reversed(self.locks):os.close(fd)
        self.locks=[]
    def snapshot(self):
        need(len(self.locks)==2,'Continuous cooperative exclusions missing')
        r=self.c.check(self.env)  # NOT c.main(): caller already holds both locks.
        need(self.d.file_seal(self.p['tools'].parent/CHECK17,self.uid,SHA17)==self.c_fp,'Stage17 checker changed')
        r['checker']=self.c_fp;self.d.validate_snapshot(r)
        need(self.d.file_seal(self.p['tools'].parent/CHECK18,self.uid,SHA18)==self.d_fp,'Stage18 checker changed')
        need(self.d.file_seal(self.own,self.uid)==self.own_fp,'New procedure changed')
        return r
    def storage(self):
        # The mapped block device + its mount are authority. NO /dev/sdX pin.
        block=Path('/dev/mapper/vgSDD-coSci').stat()
        need(stat.S_ISBLK(block.st_mode) and block.st_rdev==self.device,'Mapped coSci device differs')
        m=self.d.mount_record(self.parent,self.device,Path('/proc/self/mountinfo').read_text())
        return dict(mapped_device='/dev/mapper/vgSDD-coSci',mapped_rdev=block.st_rdev,mount=m)
    def capacity(self,required):
        v=os.statvfs(self.parent);need(not v.f_flag&os.ST_RDONLY,'coSci is read-only')
        free=v.f_bavail*v.f_frsize;need(free>=required,'Insufficient available coSci capacity')
        return free
    def absent(self):
        need(not os.path.lexists(self.target),'Destination exists; preserve it, no overwrite/resume: '+str(self.target))
    def printer_create(self,work):return self.spool.create_link(work,self.p['spool'],self.p['spool_device'])
    def printer_check(self,work,printer,empty=True):
        return self.spool.check_link(work/'lp01.out',Path(printer['target']),self.p['spool'],self.p['spool_device'],empty=empty)


def prepare(a,state):
    opened=[];began=utc();t=time.monotonic()
    try:
        a.absent();storage=a.storage();free=a.capacity(REQUIRED)
        before=a.snapshot();a.absent()
        parent=NewDirectory(a.parent,a.uid,a.device,before['directories'][str(a.parent)]);opened.append(parent)
        need(a.storage()==storage,'Mapped storage/mount changed before creation');a.capacity(REQUIRED)
        target=parent.child(TARGET);opened.append(target)
        state.update(destination_created=True,partial_destination=str(a.target))
        intent=dict(status='EXCLUSIVE_CREATION_INTENT_NOT_COMPLETE',utc=began,source=before['candidate'],
            baseline_digest=BASELINE,procedure=a.own_fp,storage=storage,available_before=free,required_bytes=REQUIRED,
            roles={'checkpoint':'system-after-Y2K-Migration.dsk','internal_backup':'backup/system-after-Y2K-Migration.dsk',
                   'disposable_runtime':'run-ready/system.dsk'},simulator_started=False,guest_input_sent=False)
        target.put('CREATION-INTENT.json',encoded(intent))
        backup=target.child('backup');opened.append(backup)
        work=target.child('run-ready');opened.append(work)
        roles={}
        for role,folder,name,frozen in [('checkpoint',target,'system-after-Y2K-Migration.dsk',True),
                ('internal_backup',backup,'system-after-Y2K-Migration.dsk',True),('disposable_runtime',work,'system.dsk',False)]:
            a.capacity(HEADROOM+IMAGE_BYTES*(3-len(roles)))
            roles[role]=copy_image(a.h,a.p['candidate'],before['candidate'],folder,name,frozen)
            state['completed_copy_roles']=list(roles)
        need(len({(fp['device'],fp['inode']) for fp in roles.values()})==3,'New copies share an inode')
        oldids={(fp['device'],fp['inode']) for fp in before['protected_records']}
        need(not oldids&{(fp['device'],fp['inode']) for fp in roles.values()},'New copy aliases protected input')
        work.put('session.cfg',config_bytes());config=a.h.fingerprint(work.path/'session.cfg')
        # This policy ONLY creates a new unique private spool; no existing spool is touched.
        printer=a.printer_create(work.path);state['new_private_printer']=printer
        need(a.printer_check(work.path,printer)==printer,'New printer changed')
        os.fsync(work.fd)
        spool_dir=os.open(Path(printer['target']).parent,os.O_RDONLY|os.O_DIRECTORY|os.O_NOFOLLOW)
        try:
            printer_fd=os.open(printer['target'],os.O_RDONLY|os.O_NOFOLLOW)
            try:os.fsync(printer_fd)
            finally:os.close(printer_fd)
            os.fsync(spool_dir)
        finally:os.close(spool_dir)
        root_fd=os.open(a.p['spool'],os.O_RDONLY|os.O_DIRECTORY|os.O_NOFOLLOW)
        try:os.fsync(root_fd)
        finally:os.close(root_fd)
        runtime_note=(f'# Run-ready handoff — NOT a boot-test result\n\n'
            f'This is a separate writable full copy, never the frozen checkpoint or backup.\n'
            f'Fresh launch command (new procedure only, one use, foreground consent):\n\n'
            f'```bash\n{launch_block(a.own,a.own_fp["sha256"])}\n```\n\n'
            f'No guest input is automated. The initial emulator monitor and terminal ports '
            f'{PORTS} are private for this run. LP01 target: `{printer["target"]}` on async tmspool.\n'
            f'Config attaches ONLY `run-ready/system.dsk` at >F800, never any preserved medium.\n'
            f'Launch refreshes all protected-state, mapped-storage, copy and route checks, then '
            f'asks for a current-local-clock confirmation. Do not start an old launcher.\n'
            f'Use the normal monitor :q to close. Guest identity/IDT/SDT and broader boot '
            f'acceptance remain operator work, not established by preparation.\n'
            f'If START-INTENT.json or capture-01 exists, STOP; no replay/resume/cleanup.\n'
            f'Credits: Frederico Carlos Wilhelms; TI; Dave Pitts; Academia Co-scientist / '
            f'Academia.edu, GPT-6.1 Sol, remote headless Linux.\n').encode()
        work.put('RUN-READY.md',runtime_note)
        manifest=''.join(FINAL_SHA+'  '+str(Path(fp['path']).relative_to(a.target))+'\n' for fp in roles.values())
        target.put('INITIAL-SHA256SUMS.txt',manifest.encode())
        after=a.snapshot()  # source FDs CLOSED, both cooperative locks STILL held.
        need(a.storage()==storage,'Mapped storage/mount changed during copying')
        a.capacity(HEADROOM);need(a.printer_check(work.path,printer)==printer,'Printer changed before ready')
        a.h.idle([Path(fp['path']) for fp in roles.values()]+[Path(printer['target'])])
        for fp in roles.values():need(a.h.fingerprint(fp['path'])==fp,'New copy changed before completion')
        need(a.h.fingerprint(config['path'])==config,'New config changed')
        for d in opened:d.check();os.fsync(d.fd)
        assets={str(path.relative_to(a.target)):a.h.fingerprint(path) for path in
            [a.target/'CREATION-INTENT.json',a.target/'INITIAL-SHA256SUMS.txt',work.path/'RUN-READY.md']}
        result=dict(status=READY_STATUS,started_utc=began,completed_utc=utc(),elapsed_seconds=round(time.monotonic()-t,6),
            destination=str(a.target),procedure=a.own_fp,storage=storage,required_bytes=REQUIRED,
            available_before=free,available_after=a.capacity(HEADROOM),copies=roles,configuration=config,printer=printer,
            directories=[d.record() for d in opened[1:]],assets=assets,preservation=after,accepted_snapshot_digest=BASELINE,
            preparation_complete=True,copy_created=True,freeze_new_copies_only=True,
            all140_original_fingerprints_preserved=True,new_only_frozen_modes={'checkpoint':'0400','internal_backup':'0400','disposable_runtime':'0600'},
            same_filesystem_backup_not_independent=True,complete_full_copies_not_links_reflinks_or_sparse=True,
            simulator_started=False,guest_input_sent=False,primary_replaced=False,primary_use_approved=False,
            ready_for_separate_foreground_launch=True,boot_test_passed=False,
            warning='Read-only mode is not immutable media/power-cut assurance. Advisory locks exclude cooperating tools, not arbitrary noncooperating writers.',
            next='Preparation COMPLETE. Optional --start-ready is a separate one-use foreground launch of ONLY the disposable run-ready copy; fresh checks and typed consent included. No prior output-review gate required before choosing that launch.')
        # Completion anchor is O_EXCL, fsynced, frozen, and created LAST.
        target.put('READY-RECEIPT.json',encoded(result))
        state.update(preparation_complete=True)
        return dict(result,receipt=a.h.fingerprint(a.target/'READY-RECEIPT.json'))
    finally:
        for d in reversed(opened):d.close()


def ready_check(a):
    """One-use prelaunch validation: no alteration of the ready copies/assets."""
    a.snapshot();storage=a.storage();receipt_path=a.target/'READY-RECEIPT.json'
    receipt_fp=a.h.fingerprint(receipt_path)
    need(receipt_fp['mode']==0o400 and receipt_fp['bytes']<1048576,'Unsafe completion receipt')
    r=json.loads(receipt_path.read_bytes(),object_pairs_hook=a.d.unique)
    need(a.h.fingerprint(receipt_path)==receipt_fp,'Ready receipt changed')
    need(r['status']==READY_STATUS and r['procedure']==a.own_fp and r['storage']==storage and r['accepted_snapshot_digest']==BASELINE,'Wrong ready lineage')
    need(str(a.target)==r['destination'] and a.d.baseline(r['preservation'])==BASELINE,'Wrong preservation receipt')
    expected_paths={'checkpoint':a.target/'system-after-Y2K-Migration.dsk',
        'internal_backup':a.target/'backup/system-after-Y2K-Migration.dsk','disposable_runtime':a.target/'run-ready/system.dsk'}
    need(set(r['copies'])==set(expected_paths),'Wrong copy role set')
    for role,path in expected_paths.items():
        fp=r['copies'][role]
        need(fp['path']==str(path) and fp['sha256']==FINAL_SHA and fp['bytes']==IMAGE_BYTES and
            fp['mode']==(0o600 if role=='disposable_runtime' else 0o400),'Wrong ready copy role/identity')
        need(a.h.fingerprint(path)==fp,'Ready copy changed; no reset/restore: '+role)
    need(len({(fp['device'],fp['inode']) for fp in r['copies'].values()})==3,'Aliased ready copies')
    need(len(r['directories'])==3 and {x['path'] for x in r['directories']}==
        {str(a.target),str(a.target/'backup'),str(a.target/'run-ready')},'Wrong ready directory inventory')
    for directory in r['directories']:
        need(directory['device']==a.device and directory['uid']==a.uid and directory['mode']==0o700 and
            a.h.directory(Path(directory['path']),a.uid)==directory,'Ready directory changed')
    for name,fp in r['assets'].items():
        need(name in {'CREATION-INTENT.json','INITIAL-SHA256SUMS.txt','run-ready/RUN-READY.md'} and fp['path']==str(a.target/name),'Unexpected ready asset')
        need(a.h.fingerprint(fp['path'])==fp,'Ready asset changed')
    need(set(r['assets'])=={'CREATION-INTENT.json','INITIAL-SHA256SUMS.txt','run-ready/RUN-READY.md'},'Missing ready assets')
    work=a.target/'run-ready';need(r['configuration']['path']==str(work/'session.cfg'),'Wrong config role')
    need(a.h.fingerprint(work/'session.cfg')==r['configuration'] and (work/'session.cfg').read_bytes()==config_bytes(),'Ready config changed')
    need(a.printer_check(work,r['printer'])==r['printer'],'Ready private printer changed')
    need({str(x.relative_to(a.target)) for x in a.target.rglob('*')}=={
        'CREATION-INTENT.json','INITIAL-SHA256SUMS.txt','READY-RECEIPT.json','system-after-Y2K-Migration.dsk',
        'backup','backup/system-after-Y2K-Migration.dsk','run-ready','run-ready/system.dsk','run-ready/session.cfg',
        'run-ready/lp01.out','run-ready/RUN-READY.md'},'Ready tree changed or already used; preserve it')
    a.h.idle([*expected_paths.values(),Path(r['printer']['target'])]);a.capacity(HEADROOM)
    return r,storage,receipt_fp


def start_ready(a,state):
    """A NEW foreground launcher, not an old native-maintenance entrypoint.
    No guest keystrokes, boot command, IDT/SDT, monitor command or signal sent.
    """
    need(sys.stdin.isatty() and sys.stdout.isatty(),'Launch requires a foreground terminal; do not pipe stdin')
    r,storage,receipt_fp=ready_check(a)
    now=datetime.datetime.now().astimezone();need(1976<=now.year<=2099,'Unsupported current host clock')
    token='START Y2K RUN '+now.strftime('%Y-%m-%d %H:%M')
    print('\nONLY the disposable run-ready/system.dsk will be writable. No automatic guest input.')
    print('Current host LOCAL clock: '+now.isoformat())
    answer=input('To start a captured interactive simulator, type exactly '+repr(token)+': ')
    need(answer==token,'Launch not confirmed; no child started')
    need(0<=(datetime.datetime.now().astimezone()-now).total_seconds()<=180,'Consent expired; no child started')
    # Fresh check again AFTER potentially slow human confirmation, locks held throughout.
    again,storage2,fp2=ready_check(a)
    need(again==r and storage2==storage and fp2==receipt_fp,'Ready state changed after confirmation')
    need((datetime.datetime.now().astimezone()-now).total_seconds()<=180,'Consent expired during final checks')
    opened=[];child=None
    try:
        work=NewDirectory(a.target/'run-ready',a.uid,a.device);opened.append(work)
        capture=work.child('capture-01');opened.append(capture)
        state.update(new_capture=str(capture.path))
        paths={key:capture.path/name for key,name in [('input','input.raw'),('output','output.raw'),('timing','timing.log')]}
        for path in paths.values():capture.put(path.name,b'',0o600)
        hp=a.h.profile();exe,rom=hp['exe'],hp['rom']
        command=shlex.join(['exec',str(exe),'-m','10A','-s','512K','-r',str(rom),'-c','session.cfg'])
        # 'exec' must be shell syntax, not a quoted executable command token.
        need(command.startswith('exec '),'Bad launch shell command')
        intent=dict(status='ONE_USE_INTERACTIVE_START_INTENT',utc=utc(),ready_receipt=receipt_fp,
            current_local_confirmed=now.isoformat(),cwd=str(work.path),exe=a.h.fingerprint(exe),rom=a.h.fingerprint(rom),
            disk=r['copies']['disposable_runtime'],printer=r['printer'],ports=list(PORTS),automatic_guest_input=False)
        work.put('START-INTENT.json',encoded(intent))
        script=r['preservation']['tools']['script']
        argv=[script,'--quiet','--return','--flush','--log-in',str(paths['input']),'--log-out',str(paths['output']),
            '--log-timing',str(paths['timing']),'--command',command]
        print('Starting NEW interactive capture. Monitor :q closes normally. No automatic boot/guest input.',flush=True)
        environment=dict(os.environ,SHELL='/bin/sh')
        for key in ('ENV','BASH_ENV','LD_PRELOAD','LD_LIBRARY_PATH'):environment.pop(key,None)
        child=subprocess.Popen(argv,cwd=work.path,close_fds=True,env=environment)
        state.update(simulator_started=True,capture_process_pid=child.pid)
        rc=child.wait()  # No timeout/kill/terminate/replay; operator controls the session.
        state['capture_returncode']=rc
        need(rc==0,'Capture/simulator returned nonzero; preserve all outputs, do not restart')
        after=a.snapshot();need(a.storage()==storage,'Mapped storage changed during run')
        for role in ('checkpoint','internal_backup'):
            need(a.h.fingerprint(r['copies'][role]['path'])==r['copies'][role],'Frozen preservation copy changed')
        runtime=a.h.fingerprint(work.path/'system.dsk')
        for k in ('path','device','inode','bytes','uid','mode','links'):
            need(runtime[k]==r['copies']['disposable_runtime'][k],'Runtime identity changed unexpectedly')
        printer=a.printer_check(work.path,r['printer'],empty=False)
        need(all(printer[k]==r['printer'][k] for k in ('symlink','target','mount','inode_flags_hex','root')),'Printer route changed')
        for k in ('device','inode','uid','links','mode'):
            need(printer['target_identity'][k]==r['printer']['target_identity'][k],'Printer target identity changed')
        logs={k:a.h.fingerprint(path) for k,path in paths.items()}
        result=dict(status='INTERACTIVE_CAPTURE_CLOSED_NOT_AUTOMATIC_GUEST_ACCEPTANCE',utc=utc(),returncode=rc,
            runtime=runtime,printer=printer,capture_logs=logs,original_preservation_digest=a.d.baseline(after),
            frozen_copies_preserved=True,automatic_guest_input=False,guest_input_may_have_been_entered_by_operator=True,
            boot_test_passed=False,primary_replaced=False,next='Return capture/receipt for interpretation. No automatic reuse, cleanup, guest acceptance or checkpoint alteration.')
        work.put('CLOSED-RECEIPT.json',encoded(result));return result
    except BaseException:
        if child is not None:state['capture_process_may_still_be_live']=child.poll() is None
        raise
    finally:
        for d in reversed(opened):d.close()


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    modes=parser.add_mutually_exclusive_group(required=True)
    modes.add_argument('--prepare',action='store_true');modes.add_argument('--start-ready',action='store_true')
    args=parser.parse_args();a=None;state=dict(preparation_complete=False,simulator_started=False)
    old_umask=os.umask(0o077)
    try:
        a=Alpha();a.lock()
        result=prepare(a,state) if args.prepare else start_ready(a,state);rc=0
    except (Exception,KeyboardInterrupt) as error:
        result=dict(status='STOP_PRESERVE_ALL_NO_REPLAY_OR_CLEANUP',utc=utc(),error_type=type(error).__name__,error=str(error),
            observed_progress=state,destination_may_be_partial=True,
            action='Preserve original AND all new partial/complete objects and captures. Do not delete, overwrite, chmod old files, repin, retry, resume or kill. Return full output.')
        rc=2
    finally:
        if a is not None:a.close()
        os.umask(old_umask)
    print(json.dumps(result,indent=2));return rc


if __name__=='__main__':raise SystemExit(main())
