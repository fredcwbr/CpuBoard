#!/usr/bin/env python3
"""Cloud-only native STOP01 recovery from an exact private uploaded-copy clone.
Only privileged-holder/dedicated-ext4 policies are explicit fixtures. Actual
FD/listener/mount proof, partial startup, native writes and closed checks real.
Not distributed as an Alpha tool. Frederico Carlos Wilhelms;TI,Dave Pitts;
Academia Co-scientist/Academia.edu,GPT-6.1 Sol,remote headless Linux.
"""
import argparse
import datetime
import gzip
import json
import os
from pathlib import Path
import subprocess
import tarfile
import tempfile
import recover_dx10_y2k_stop01 as recovery
import run_media_boot as boot
from rehearse_persistent_y2k import CloudSpool


def main():
    ap=argparse.ArgumentParser(description=__doc__)
    for name in ('partial','original','reader','rom','helper','evidence','records'):ap.add_argument('--'+name,type=Path,required=True)
    ap.add_argument('--base-port',type=int,default=29800)
    a=ap.parse_args();assert not a.evidence.exists() and not a.records.exists()
    directory=Path(__file__).absolute().parent;core=recovery.load_models(directory);rt=recovery.rt;r=recovery.r
    h=recovery.pinned(a.helper,recovery.PREFLIGHT_SHA,'cloud_recovery_readonly_primitives')
    assert boot.sha(a.partial)==recovery.PARTIAL_SHA and boot.sha(a.original)==r.COMPRESSED_SHA
    assert boot.sha(a.rom)==boot.ROM_SHA and boot.sha(a.reader)==r.READER_SHA
    inputs=[h.fingerprint(p.resolve()) for p in (a.partial,a.original,a.reader,a.rom,a.helper)]
    names=['recover_dx10_y2k_stop01.py','y2k_recovery_runtime.py','preflight_y2k_recovery.py','rehearse_y2k_stop01.py',
           'apply_dx10_recovered_y2k.py',*core.MODEL_PINS]
    fps={n:boot.sha(directory/n) for n in names}
    result=dict(success=False,scope='CLOUD_NATIVE_EXACT_UPLOADED_STOP01_RECOVERY_NOT_ALPHA',source_fingerprints=fps,
      input_fingerprints=inputs,holder_policy='EXPLICIT_CLOUD_FIXTURE_NOT_ALPHA_SUDO_FUSER',
      dedicated_ext4_policy='EXPLICIT_CLOUD_FIXTURE_NOT_ALPHA_BLOCK_MOUNT',actual_child_fd_listener_mount_proofs=True,
      alpha_modified=False,inputs_unchanged=None)
    engine=None
    try:
        with tempfile.TemporaryDirectory(prefix='y2k-stop01-native-') as tmp:
            root=Path(tmp);disk=root/'candidate.dsk';source=root/'pristine.dsk';primary=root/'primary-guard'
            rt.new_bytes(disk,a.partial.read_bytes())
            with gzip.open(a.original,'rb') as stream:data=stream.read(boot.DS300_BYTES+1)
            assert len(data)==boot.DS300_BYTES and r.digest(data)==r.IMAGE_SHA
            rt.new_bytes(source,data);del data;source.chmod(0o400)
            rt.new_bytes(primary,b'cloud primary sentinel,not Alpha')
            exe=root/'sim990';build=subprocess.run(['gcc','-DUNIX','-DLINUX','-DANSICRT','-DSIM990_LP01_CANDIDATE','-O0','-I',str(boot.VENDOR),
                *[str(boot.VENDOR/(n+'.c')) for n in boot.SOURCES],'-pthread','-o',str(exe)],capture_output=True,text=True)
            assert build.returncode==0,build.stderr[-1000:]
            result.update(build_returncode=build.returncode,legacy_warning_lines=len(build.stderr.splitlines()))
            spool=root/'spool';spool.mkdir(mode=0o700)
            protected=inputs+[h.fingerprint(p) for p in (source,primary,exe)]+[h.fingerprint((directory/n).resolve()) for n in fps]
            candidate=h.fingerprint(disk)
            before=dict(candidate=candidate,protected_records=[candidate,*protected],executable=h.fingerprint(exe),rom=h.fingerprint(a.rom.resolve()),
                        production_alpha_profile_used=False,retained_previous_mpi=1)
            p=dict(candidate=disk,source=source,primary=primary,capture=root/'maintenance-recovery-01',reader=a.reader.resolve(),reader_sha=r.READER_SHA,
                   spool=spool,spool_device=Path('/cloud-policy-fixture'),ports=tuple(range(a.base_port,a.base_port+20)),exe=exe,rom=a.rom.resolve())
            checks=[];credential_checks=[]
            def holders(paths,pid):
                for fp in protected:assert h.fingerprint(fp['path'])==fp
                checks.append(dict(paths=list(map(str,paths)),pid=pid,policy='CLOUD_FIXTURE'))
            engine=recovery.recovery_class(core)(p,h,CloudSpool(),before,lambda:datetime.datetime.now().astimezone(),holders=holders,
                credentials=lambda:credential_checks.append('CLOUD_SUDO_CREDENTIAL_FIXTURE_NO_ROOT_AUTH'))
            try:completed=engine.run()
            finally:
                if engine.capture.exists():
                    with tarfile.open(a.records,'x:gz',dereference=True) as archive:
                        for path in sorted(engine.capture.rglob('*')):
                            if path.is_file() and path.name!='candidate.dsk':archive.add(path,arcname=str(path.relative_to(engine.capture)),recursive=False)
            events=[json.loads(x) for x in (engine.capture/'operations.jsonl').read_bytes().splitlines()]
            acks=[e['value']['operation'] for e in events if e['kind']=='operation_acknowledged']
            mpi=[e for e in acks if e['kind']=='MPI'];mrf=[e for e in acks if e['kind']=='MRF']
            assert len(mpi)==23 and len(mrf)==242 and all(e['edit']['address']!=0x258a for e in mpi)
            assert not any(e['kind']=='STOP' for e in events)
            assert sum(e['kind'].startswith('actual_child_fd_route_') for e in events)==10
            assert sum(e['kind']=='native_current_local_clock_verified' for e in events)==4
            result.update(success=True,completed=completed,new_mpi=23,new_mrf=242,retained_prior_mpi=1,first_edit_replayed=False,
                native_operations=len(acks),journal_events=len(events),closed_media_observations=sum(e['kind']=='closed_media_observation' for e in events),
                actual_route_proofs=10,verified_current_local_clocks=4,holder_fixture_checks=len(checks),credential_fixture_validations=len(credential_checks),journal_sha256=boot.sha(engine.capture/'operations.jsonl'))
        result['owned_private_clone_source_and_executable_discarded']=True
    except BaseException as error:
        result.update(error_type=type(error).__name__,error=str(error));raise
    finally:
        result['inputs_unchanged']=all(h.fingerprint(fp['path'])==fp for fp in inputs)
        if a.records.exists():result.update(records_sha256=boot.sha(a.records),records_bytes=a.records.stat().st_size)
        if engine and engine.s and engine.s.process:result['last_child_returncode']=engine.s.process.poll()
        rt.new_json(a.evidence,result)


if __name__=='__main__':main()
