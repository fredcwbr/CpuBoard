#!/usr/bin/env python3
"""Stage18: READ ONLY destination/capacity/topology + fresh preservation check.
No mkdir/copy/chmod/freeze/boot/promotion mode. JSON stdout only.
Frederico Carlos Wilhelms; TI; Dave Pitts/original contributors.
Academia Co-scientist/Academia.edu, GPT-6.1 Sol; remote headless Linux.
"""
import argparse
import datetime
import hashlib
import json
import os
from pathlib import Path
import stat
import subprocess
import sys
sys.dont_write_bytecode=True
NAME='SYS300-Y2K-STAGE18-destination-check.py'
CHECKER_NAME='SYS300-Y2K-STAGE17-postcommit-check.py'
CHECKER_SHA='d863ef4bc8147d34a8df614877eca8bd8a4010a5e26607cc02482a7e871a3533'
BASELINE_SHA='aa35944e3b3720231da17bdcc5803f00c8cd34adadf31327d8f7aad4618d0018'
IMAGE_BYTES=238253328
HEADROOM=256*1024*1024
REQUIRED=2*IMAGE_BYTES+HEADROOM
FIELDS=('candidate','source','primary','directories','links','async_spool_root','closed_printers',
        'tools','checked_ports','checker','first_observed_raw_io_not_historically_hash_attested')


def need(ok,message):
    if not ok:raise RuntimeError(message)


def unique(pairs):
    result={}
    for k,v in pairs:
        need(k not in result,'Duplicate JSON key: '+k);result[k]=v
    return result


def digest(data):return hashlib.sha256(data).hexdigest()


def baseline(report):
    value={k:report[k] for k in FIELDS}
    value['protected_records']=sorted(report['protected_records'],key=lambda x:x['path'])
    return digest(json.dumps(value,sort_keys=True,separators=(',',':')).encode())


def validate_snapshot(report):
    need(report['status']=='EXACT_COMMITTED_POSTCHECK_PASS_NOT_FREEZE_OR_BOOT_AUTHORIZATION','Fresh preservation check did not pass')
    need(len(report['protected_records'])==140 and len({x['path'] for x in report['protected_records']})==140,'Wrong record inventory')
    need(baseline(report)==BASELINE_SHA,'Fresh preservation snapshot differs from accepted13:49:52 state; no repin')
    need(all(report[k] is False for k in ('simulator_started','guest_input_sent','freeze_performed','copy_created','primary_use_approved')),'Unexpected action flags')
    need(all(report[k] is True for k in ('candidate_and_original114_preserved','sealed14_controls_match','point_in_time_not_reservation')),'Missing preservation assertions')


def file_seal(path,uid,sha=None):
    need(path.resolve(strict=True)==path,'Aliased helper path: '+str(path))
    s=path.lstat();need(stat.S_ISREG(s.st_mode) and s.st_uid==uid and s.st_nlink==1 and stat.S_IMODE(s.st_mode)==0o600,'Unsafe helper identity: '+str(path))
    data=path.read_bytes();t=path.lstat()
    need((s.st_dev,s.st_ino,s.st_size,s.st_mtime_ns,s.st_ctime_ns)==(t.st_dev,t.st_ino,t.st_size,t.st_mtime_ns,t.st_ctime_ns),'Helper changed while reading')
    need(len(data)==s.st_size and (sha is None or digest(data)==sha),'Helper seal changed: '+str(path))
    return dict(path=str(path),device=s.st_dev,inode=s.st_ino,bytes=s.st_size,mtime_ns=s.st_mtime_ns,
                ctime_ns=s.st_ctime_ns,uid=s.st_uid,mode=stat.S_IMODE(s.st_mode),links=s.st_nlink,sha256=digest(data))


def destination(parent,target,uid,device):
    """Portable unit-testable primitive; production paths are fixed in main."""
    need(target.parent==parent and parent.is_absolute(),'Destination must be a direct absolute child')
    need(parent.resolve(strict=True)==parent,'Aliased destination parent')
    s=parent.lstat();need(stat.S_ISDIR(s.st_mode) and s.st_uid==uid and stat.S_IMODE(s.st_mode)==0o700 and s.st_dev==device,'Wrong destination parent identity/protection/device')
    try:target.lstat()
    except FileNotFoundError:pass
    else:raise RuntimeError('Destination already exists (including symlink); preserve it, do not overwrite: '+str(target))
    v=os.statvfs(parent);need(not v.f_flag&os.ST_RDONLY,'Destination filesystem is read-only')
    free=v.f_bavail*v.f_frsize;need(free>=REQUIRED,'Insufficient currently available filesystem capacity')
    return dict(target=str(target),target_absent=True,parent=dict(path=str(parent),device=s.st_dev,
        inode=s.st_ino,uid=s.st_uid,mode=stat.S_IMODE(s.st_mode)),available_bytes=free,required_bytes=REQUIRED,
        two_image_bytes=2*IMAGE_BYTES,headroom_bytes=HEADROOM)


def mount_record(parent,device,text):
    def unescape(s):
        import re
        return re.sub(r'\\([0-7]{3})',lambda m:chr(int(m.group(1),8)),s)
    matches=[]
    for line in text.splitlines():
        before,after=line.split(' - ',1);a=before.split();b=after.split();point=unescape(a[4])
        if Path(point)==parent or Path(point) in parent.parents:
            matches.append(dict(mount_id=int(a[0]),device=a[2],root=unescape(a[3]),mount_point=point,
                mount_options=a[5].split(','),filesystem=b[0],source=unescape(b[1]),super_options=b[2].split(',')))
    need(bool(matches),'No containing mount found');m=max(matches,key=lambda x:len(x['mount_point']))
    need(m['device']==f'{os.major(device)}:{os.minor(device)}' and m['filesystem']=='ext4' and
         m['source']=='/dev/mapper/vgSDD-coSci' and 'rw' in m['mount_options'] and 'ro' not in m['mount_options'] and 'ro' not in m['super_options'],'Unexpected coSci mount/device/filesystem')
    return m


def topology(parent_device):
    tool=Path('/usr/bin/lsblk');need(tool.is_file(),'Missing /usr/bin/lsblk; stop and report, do not install/change anything')
    r=subprocess.run([str(tool),'--bytes','--json','--paths','--inverse','--output','NAME,TYPE,MAJ:MIN,MODEL,SIZE','/dev/mapper/vgSDD-coSci'],capture_output=True,text=True,timeout=30)
    need(r.returncode==0,'Read-only lsblk failed: '+r.stderr.strip())
    result=json.loads(r.stdout,object_pairs_hook=unique);roots=result['blockdevices']
    need(len(roots)==1 and roots[0]['maj:min']==f'{os.major(parent_device)}:{os.minor(parent_device)}','Block topology does not start at reviewed coSci device')
    return result


def main():
    parser=argparse.ArgumentParser(description=__doc__);parser.add_argument('--check',action='store_true');parser.parse_args()
    try:
        need(os.getuid()==os.geteuid()==1000,'Run as reviewed fred, never sudo Python')
        base=Path('/home/fred/co-scientist-outputs');parent=base/'TI990 regen/host-reference-pristine-SYS300'
        target=parent/'SYS300-checkpoint-post-Y2K-Migration-20261218';own=Path(__file__).absolute()
        need(own==base/'projectPurge'/NAME,'Wrong diagnostic location')
        own_fp=file_seal(own,1000);checker=base/'projectPurge'/CHECKER_NAME
        checker_fp=file_seal(checker,1000,CHECKER_SHA)
        first=destination(parent,target,1000,64781)
        m=mount_record(parent,64781,Path('/proc/self/mountinfo').read_text());blocks=topology(64781)
        fresh=subprocess.run([sys.executable,'-I','-B',str(checker),'--check'],capture_output=True,text=True)
        need(fresh.returncode==0,'Fresh preservation check refused/failed; preserve everything. stdout='+fresh.stdout+' stderr='+fresh.stderr)
        need(not fresh.stderr,'Unexpected preservation-check stderr: '+fresh.stderr)
        report=json.loads(fresh.stdout,object_pairs_hook=unique);validate_snapshot(report)
        second=destination(parent,target,1000,64781)
        need(second['parent']==first['parent']==report['directories'][str(parent)],'Destination parent changed')
        need(mount_record(parent,64781,Path('/proc/self/mountinfo').read_text())==m,'Containing mount changed')
        need(topology(64781)==blocks,'Block topology changed during check')
        need(file_seal(checker,1000,CHECKER_SHA)==checker_fp and checker_fp==report['checker'],'Preservation checker changed')
        need(file_seal(own,1000)==own_fp,'Destination checker changed')
        result=dict(status='EXACT_DESTINATION_READY_NOT_COPY_FREEZE_OR_PROMOTION_AUTHORIZATION',
            utc=datetime.datetime.now(datetime.timezone.utc).isoformat(),destination=second,available_bytes_before=first['available_bytes'],
            mount=m,block_topology=blocks,checker=own_fp,fresh_preservation_check=report,
            accepted_snapshot_digest=BASELINE_SHA,all140_fingerprints_and_four_raw_logs_match_accepted_snapshot=True,
            backup_inside_checkpoint_is_same_filesystem_not_independent=True,destination_created=False,copy_created=False,
            freeze_performed=False,simulator_started=False,primary_use_approved=False,point_in_time_not_reservation=True,
            next='Return complete output/footer; preserve all media; no mkdir/copy/chmod-media/boot/promotion yet')
        rc=0
    except Exception as error:
        result=dict(status='STOP_DESTINATION_READINESS_NO_ACTION',error_type=type(error).__name__,error=str(error),
            destination_created=False,copy_created=False,freeze_performed=False,simulator_started=False,
            action='Preserve everything, including any existing destination; no repin/delete/overwrite. Return complete output.')
        rc=2
    print(json.dumps(result,indent=2));return rc


if __name__=='__main__':raise SystemExit(main())
