#!/usr/bin/env python3
"""Full ZERO-MPI continuation on a PRIVATE cloud code-complete clone.
Native23MPI preparation is separate, never Alpha. Production CLI/preflight
not overridden: this harness injects explicit cloud holder/sudo/ext4 fixtures
into the library engine only. No production override/test flag is provided.
Frederico Carlos Wilhelms;TI,Dave Pitts/original contributors;
Academia Co-scientist/Academia.edu,GPT-6.1 Sol,remote headless Linux.
"""
import argparse
import datetime
import fcntl
import gzip
import json
import os
from pathlib import Path
import subprocess
import tarfile
import tempfile
import types
import continue_dx10_y2k_preledger as app
import recover_dx10_y2k_stop01 as rec
import run_media_boot as boot
import y2k_preledger_runtime as guarded
from rehearse_persistent_y2k import CloudSpool


def main():
    ap=argparse.ArgumentParser(description=__doc__)
    for key in ('partial','original','reader','rom','helper','evidence','records'):ap.add_argument('--'+key,type=Path,required=True)
    ap.add_argument('--base-port',type=int,default=29600)
    a=ap.parse_args();assert not a.evidence.exists() and not a.records.exists()
    directory=Path(__file__).absolute().parent
    oldcore=rec.load_models(directory);oldrt=rec.rt;r=rec.r
    core=app.load_models(directory)
    h=app.pinned(a.helper,app.PREFLIGHT_SHA,'cloud_preledger_primitives')
    assert boot.sha(a.partial)==rec.PARTIAL_SHA and boot.sha(a.original)==r.COMPRESSED_SHA
    assert boot.sha(a.rom)==boot.ROM_SHA and boot.sha(a.reader)==r.READER_SHA
    inputs=[h.fingerprint(p.resolve()) for p in (a.partial,a.original,a.reader,a.rom,a.helper)]
    names={*app.PINS,'continue_dx10_y2k_preledger.py','recover_dx10_y2k_stop01.py','rehearse_y2k_preledger.py',
           'rehearse_persistent_y2k.py'}
    source=[h.fingerprint((directory/n).resolve()) for n in sorted(names)]
    assert all(boot.sha(directory/n)==sha for n,sha in app.PINS.items())
    result=dict(success=False,scope='CLOUD_NATIVE_ZERO_MPI_CONTINUATION_NOT_ALPHA',
        input_fingerprints=inputs,source_fingerprints=source,alpha_modified=False,
        privileged_policies='EXPLICIT_CLOUD_HOLDER_SUDO_DEDICATED_EXT4_FIXTURES_NOT_ALPHA_ATTESTATION',
        production_preflight_executed=False,actual_fd_listener_mount_proofs=True,
        exact_whole_2e0_Alpha_image_rehearsal=False)
    engine=None;prep=None
    class EvidenceTemp(tempfile.TemporaryDirectory):
        def __exit__(self,kind,error,tb):
            for item in (prep,engine):
                if item is not None and item.s is not None and item.s.process is not None:
                    assert item.s.process.poll() is not None,'Never archive/discard a live owned child'
            with tarfile.open(a.records,'x:gz',dereference=True) as archive:
                for name in ('preparation','continuation'):
                    cap=Path(self.name)/name
                    if cap.exists():
                        for path in sorted(cap.rglob('*')):
                            if path.is_file() and path.name!='candidate.dsk':
                                archive.add(path,arcname=name+'/'+str(path.relative_to(cap)),recursive=False)
            return super().__exit__(kind,error,tb)
    try:
        with EvidenceTemp(prefix='y2k-preledger-native-') as tmp:
            root=Path(tmp);disk=root/'candidate.dsk';frozen=root/'pristine.dsk';primary=root/'primary-guard';exe=root/'sim990'
            oldrt.new_bytes(disk,a.partial.read_bytes())
            with gzip.open(a.original,'rb') as stream:data=stream.read(boot.DS300_BYTES+1)
            assert len(data)==boot.DS300_BYTES and r.digest(data)==r.IMAGE_SHA
            oldrt.new_bytes(frozen,data);del data;frozen.chmod(0o400)
            oldrt.new_bytes(primary,b'Private cloud sentinel; not Alpha primary')
            build=subprocess.run(['gcc','-DUNIX','-DLINUX','-DANSICRT','-DSIM990_LP01_CANDIDATE','-O0','-I',str(boot.VENDOR),
                *[str(boot.VENDOR/(n+'.c')) for n in boot.SOURCES],'-pthread','-o',str(exe)],capture_output=True,text=True)
            assert build.returncode==0,build.stderr[-1000:]
            spool=root/'spool';spool.mkdir(mode=0o700)
            protected=inputs+source+[h.fingerprint(p) for p in (frozen,primary,exe)]
            initial=h.fingerprint(disk)
            before=dict(candidate=initial,protected_records=[initial,*protected],executable=h.fingerprint(exe),rom=h.fingerprint(a.rom.resolve()))
            p=dict(candidate=disk,source=frozen,primary=primary,capture=root/'preparation',reader=a.reader.resolve(),reader_sha=r.READER_SHA,
                   spool=spool,spool_device=Path('/cloud-ext4-fixture'),ports=tuple(range(a.base_port,a.base_port+8)),exe=exe,rom=a.rom.resolve())
            holder_calls=[];credential_calls=[]
            def holders(paths,pid):
                assert all(h.fingerprint(fp['path'])==fp for fp in protected)
                holder_calls.append(pid)
            prep=rec.recovery_class(oldcore)(p,h,CloudSpool(),before,lambda:datetime.datetime.now().astimezone(),
                holders=holders,credentials=lambda:credential_calls.append('CLOUD_FIXTURE'))
            prep.diskfd=os.open(disk,os.O_RDONLY|os.O_NOFOLLOW);fcntl.flock(prep.diskfd,fcntl.LOCK_EX|fcntl.LOCK_NB)
            prep.reader=h.checked_bytes(a.reader,r.READER_SHA);prep.capture.mkdir(mode=0o700)
            prep.j=oldrt.Journal(prep.capture/'operations.jsonl')
            try:
                original,_=r.libraries(rec.Image(frozen,r.IMAGE_SHA),prep.reader)
                edits,target,_=r.code_plan(rec.Image(frozen,r.IMAGE_SHA));coded=dict(original);coded[r.PATHS[1]]=target
                prep.start('PRIVATE PREPARATION: remaining23MPI, not Alpha',clock=False)
                for i,edit in enumerate(edits[1:]):
                    prep.mpi(edit)
                    if i%6==5:print('CLOUD PREP MPI',i+1,'/23',flush=True)
                prep.close();image=prep.observe('code-complete')
                assert r.libraries(image,prep.reader)[0]==coded
                composed=types.ModuleType('cloud_preparation_clock_guard');composed.__dict__.update(oldrt.__dict__);composed.Session=guarded.Session
                oldcore.rt=composed
                prep.start('PRIVATE PREPARATION: initialize current native clock')
                prep.close();image=prep.observe('initialized-code-complete')
                app.policy.content(image,prep.reader)
            finally:
                if prep.s is not None and prep.s.process is not None and prep.s.process.poll() is None:
                    try:prep.s.close()
                    except BaseException:prep.s.hold()
                if prep.trace is not None:prep.trace.close();prep.trace=None
                prep.j.close();prep.j=None;os.close(prep.diskfd);prep.diskfd=None
            protected += prep.closed_outputs+[h.fingerprint(prep.capture/'operations.jsonl')]
            candidate=h.fingerprint(disk)
            before=dict(status=app.policy.STATUS,planned_mpi=0,planned_mrf=242,candidate=candidate,
                protected_records=[candidate,*protected],executable=h.fingerprint(exe),rom=h.fingerprint(a.rom.resolve()),
                production_alpha_profile_used=False,operator_confirmation={'CLOUD_ONLY_CONSENT_FIXTURE':True})
            result['continuation_initial_candidate']=candidate
            p=dict(p,capture=root/'continuation',ports=tuple(range(a.base_port+20,a.base_port+40)))
            engine=app.continuation_class(core)(p,h,CloudSpool(),before,lambda:datetime.datetime.now().astimezone(),
                holders=holders,credentials=lambda:credential_calls.append('CLOUD_FIXTURE'))
            completed=engine.run()
            events=[json.loads(x) for x in (engine.capture/'operations.jsonl').read_bytes().splitlines()]
            ack=[e['value']['operation'] for e in events if e['kind']=='operation_acknowledged']
            assert len(ack)==250 and sum(x['kind']=='MRF' for x in ack)==242 and not any(x['kind']=='MPI' for x in ack)
            assert sum(e['kind']=='normal_host_closure' for e in events)==4
            assert sum(e['kind'].startswith('actual_child_fd_route_') for e in events)==8
            assert sum(e['kind']=='native_current_local_clock_verified' for e in events)==4
            result.update(success=True,completed=completed,preparation_native_mpi=23,native_mpi=0,native_mrf=242,native_operations=250,
                journal_events=len(events),closed_observations=4,normal_zero_exits=4,actual_route_proofs=8,verified_native_clocks=4,
                holder_fixture_checks=len(holder_calls),credential_fixture_calls=len(credential_calls),build_returncode=0,
                guarded_field_retries=sum(e['value']['verified_field_retries'] for e in events if e['kind']=='normal_host_closure'))
        result['private_clone_source_and_executable_discarded']=True
    except BaseException as error:
        result.update(error_type=type(error).__name__,error=str(error))
        raise
    finally:
        # On failure the engine itself retains any live child in STOP hold.
        # Archive only after no owned child remains; never implicitly HUP it.
        for item in (prep,engine):
            if item is not None and item.s is not None and item.s.process is not None:
                assert item.s.process.poll() is not None,'Owned child still live; preserve/hold'
        # EvidenceTemp archives both captures before private-clone disposal.
        result['inputs_unchanged']=all(h.fingerprint(fp['path'])==fp for fp in inputs+source)
        if a.records.exists():result.update(records_sha256=boot.sha(a.records),records_bytes=a.records.stat().st_size)
        oldrt.new_json(a.evidence,result)


if __name__=='__main__':main()
