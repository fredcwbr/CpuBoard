#!/usr/bin/env python3
"""Cloud-only positive test of persistent Apply core, never an Alpha launcher.
Real private DS300, native writes, direct-child FD/port proof and retained IO.
Cloud lacks Alpha sudo/fuser and its dedicated ext4 block mount. ONLY those
platform policies use fixtures; the production CLI has NO override/test mode.
Frederico Carlos Wilhelms;TI,Dave Pitts/original contributors;
Academia Co-scientist/Academia.edu,GPT-6.1 Sol,remote headless Linux.
"""
import argparse
import datetime
import gzip
import hashlib
import json
import os
from pathlib import Path
import stat
import subprocess
import tarfile
import tempfile
import types
import apply_dx10_recovered_y2k as app
import dx10_recovered_y2k as r
import dx10_date_candidate as base
import run_media_boot as boot
import y2k_persistent_runtime as rt
from dx10_image import Image,word
from dx10_cutover_candidate import decode_listing
from run_dx10_filmap_candidate import listing_bytes
app.rt=rt;app.r=r;app.base=base;app.Image=Image;app.word=word;app.decode_listing=decode_listing;app.listing_bytes=listing_bytes


class CloudSpool:
    """Test fixture, NOT ext4/privileged Alpha attestation; not shipped in kit."""
    def create_link(self,capture,root,device):
        directory=Path(tempfile.mkdtemp(prefix='SYS300-cloud-',dir=root));target=directory/'lp01.out'
        rt.new_bytes(target,b'');os.symlink(str(target),capture/'lp01.out')
        return self.check_link(capture/'lp01.out',target,root,device)
    def check_link(self,link,target,root,device,empty=True):
        assert link.is_symlink() and os.readlink(link)==str(target)
        assert target.parent.parent==root and target.parent.stat().st_mode&0o777==0o700
        s=target.lstat();assert stat.S_ISREG(s.st_mode) and s.st_uid==os.getuid() and s.st_nlink==1 and s.st_mode&0o777==0o600
        if empty:assert s.st_size==0
        fd=os.open(target,os.O_RDONLY|os.O_NOFOLLOW)
        try:mid=rt.fdinfo('/proc/self/fdinfo/'+str(fd))['mount_id']
        finally:os.close(fd)
        return dict(target=str(target),target_identity=dict(device=s.st_dev,inode=s.st_ino,bytes=s.st_size,
                    mtime_ns=s.st_mtime_ns,ctime_ns=s.st_ctime_ns),mount=dict(mount_id=mid),
                    policy_scope='CLOUD_FIXTURE_NOT_ALPHA_EXT4_POLICY')


def main():
    ap=argparse.ArgumentParser(description=__doc__)
    for key in ('image','reader','rom','helper','evidence','records'):ap.add_argument('--'+key,type=Path,required=True)
    ap.add_argument('--base-port',type=int,default=28800)
    a=ap.parse_args();assert not a.evidence.exists() and not a.records.exists()
    assert boot.sha(a.image)==r.COMPRESSED_SHA and boot.sha(a.rom)==boot.ROM_SHA and r.digest(a.reader.read_bytes())==r.READER_SHA
    h=app.load_pinned(a.helper,app.PREFLIGHT_SHA,'cloud_preflight_readonly_primitives')
    source_fps={name:boot.sha(Path(__file__).with_name(name)) for name in
        ['apply_dx10_recovered_y2k.py','y2k_persistent_runtime.py','rehearse_persistent_y2k.py',*app.MODEL_PINS]}
    assert app.MODEL_PINS and all(source_fps[name]==sha for name,sha in app.MODEL_PINS.items())
    inputs=[h.fingerprint(p.resolve()) for p in (a.image,a.reader,a.rom,a.helper)]
    result=dict(success=False,scope='CLOUD_NATIVE_PERSISTENT_CORE_NOT_ALPHA_APPLY',
                source_fingerprints=source_fps,input_fingerprints=inputs,
                alpha_privileged_holder_policy='FIXTURE ONLY:cloud has no fuser/sudo audit',
                alpha_dedicated_ext4_policy='FIXTURE ONLY:cloud has no Alpha block mount',
                actual_direct_child_fd_routes_verified=True,actual_native_guest_operations=True,
                alpha_modified=False,inputs_unchanged=None,source_git_parent=subprocess.check_output(['git','-C',str(boot.PROJECT),'rev-parse','HEAD'],text=True).strip())
    engine=None
    try:
        with tempfile.TemporaryDirectory(prefix='persistent-y2k-core-') as tmp:
            root=Path(tmp);disk=root/'candidate.dsk'
            with gzip.open(a.image,'rb') as src:data=src.read(boot.DS300_BYTES+1)
            assert len(data)==boot.DS300_BYTES and r.digest(data)==r.IMAGE_SHA
            disk.write_bytes(data);del data
            exe=root/'sim990'
            build=subprocess.run(['gcc','-DUNIX','-DLINUX','-DANSICRT','-DSIM990_LP01_CANDIDATE','-O0','-I',str(boot.VENDOR),
                *[str(boot.VENDOR/(n+'.c')) for n in boot.SOURCES],'-pthread','-o',str(exe)],capture_output=True,text=True)
            result.update(build_returncode=build.returncode,legacy_warning_lines=len(build.stderr.splitlines()))
            assert build.returncode==0,build.stderr[-1000:]
            source=root/'source-guard';primary=root/'primary-guard'
            rt.new_bytes(source,b'cloud frozen-role sentinel');source.chmod(0o400)
            rt.new_bytes(primary,b'cloud primary-role sentinel')
            spool=root/'spool';spool.mkdir(mode=0o700)
            protected=inputs+[h.fingerprint(p) for p in (source,primary,exe)]+[
                h.fingerprint(Path(__file__).with_name(name).resolve()) for name in source_fps]
            fp=h.fingerprint(disk)
            before=dict(candidate=fp,protected_records=[fp,*protected],executable=h.fingerprint(exe),rom=h.fingerprint(a.rom.resolve()),
                        production_alpha_profile_used=False)
            p=dict(candidate=disk,source=source,primary=primary,capture=root/'maintenance-apply-01',
                   reader=a.reader.resolve(),reader_sha=r.READER_SHA,spool=spool,spool_device=Path('/cloud-fixture-not-block-device'),
                   ports=tuple(range(a.base_port,a.base_port+4)),exe=exe,rom=a.rom.resolve())
            holder_checks=[]
            def holders(paths,pid):
                # No pretend privileged audit: only prove sentinel identity stays
                # fixed and that no owned simulation remains between phases.
                for fp in protected:assert h.fingerprint(fp['path'])==fp
                holder_checks.append(dict(paths=list(map(str,paths)),owner_pid=pid,scope='CLOUD_FIXTURE'))
            engine=app.Apply(p,h,CloudSpool(),before,lambda:datetime.datetime.now().astimezone(),holders=holders)
            try:
                completed=engine.run()
            finally:
                if engine.capture.exists():
                    with tarfile.open(a.records,'x:gz',dereference=True) as archive:
                        for path in sorted(engine.capture.rglob('*')):
                            if path.is_file() and path.name!='candidate.dsk':
                                archive.add(path,arcname=str(path.relative_to(engine.capture)),recursive=False)
                    result['records_archive_sha256']=boot.sha(a.records)
                    result['records_archive_bytes']=a.records.stat().st_size
            result.update(success=True,completed=completed,holder_fixture_checks=len(holder_checks),
                          real_clock_source='datetime.now().astimezone,not Jan1 lab clock',
                          journal_sha256=boot.sha(engine.capture/'operations.jsonl'))
            events=[json.loads(x) for x in (engine.capture/'operations.jsonl').read_bytes().splitlines()]
            result.update(journal_events=len(events),route_proofs=sum(x['kind'].startswith('actual_child_fd_route_') for x in events),
                          verified_native_clocks=sum(x['kind']=='native_current_local_clock_verified' for x in events),
                          native_operation_pending=sum(x['kind']=='operation_pending' for x in events),
                          native_operation_acknowledged=sum(x['kind']=='operation_acknowledged' for x in events),
                          closed_media_observations=sum(x['kind']=='closed_media_observation' for x in events))
            assert result['route_proofs']==10 and result['verified_native_clocks']==4
            assert not any(x['kind']=='STOP' for x in events)
            # Evidence archive above retains successes AND failures, without
            # any candidate medium, executable or ROM.
        result['owned_cloud_clone_and_executable_discarded']=True
        result['inputs_unchanged']=all(h.fingerprint(fp['path'])==fp for fp in inputs)
        assert result['inputs_unchanged']
    except BaseException as error:
        result.update(error_type=type(error).__name__,error=str(error))
        if engine and engine.capture.exists():
            # Preserve failed test evidence before disposing its owned clone.
            result['capture_path_during_test']=str(engine.capture)
        raise
    finally:
        try:result['inputs_unchanged']=all(h.fingerprint(fp['path'])==fp for fp in inputs)
        except Exception as error:result['inputs_check_error']=str(error)
        if engine and engine.s and engine.s.process:
            result['last_stopped_child_returncode']=engine.s.process.poll()
        if a.records.exists():
            with tarfile.open(a.records) as archive:
                stream=archive.extractfile('operations.jsonl')
                events=[json.loads(line) for line in stream] if stream else []
            result['actual_route_proof_events']=sum(x['kind'].startswith('actual_child_fd_route_') for x in events)
            result['mpi_acknowledged']=sum(x['kind']=='operation_acknowledged' and x['value']['operation']['kind']=='MPI' for x in events)
            result['mrf_acknowledged']=sum(x['kind']=='operation_acknowledged' and x['value']['operation']['kind']=='MRF' for x in events)
        rt.new_json(a.evidence,result)
    return 0


if __name__=='__main__':raise SystemExit(main())
