#!/usr/bin/env python3
"""Private-cloud SCI smoke trial, NOT an Alpha continuation/installation tool.
Prepare a clone by 23 native MPI (old stage15 field guard), close/readback all
code, then use the new ZERO-MPI SCI guard for SVS/IDT/SDT and four unopened-data
forms. No MRF or native file creation/copy is requested. Inputs never writable.
Only root/sudo/dedicated-ext4 policies are fixtures; direct-child route proofs
are real. A failure gets one owner-authorized normal HOST monitor close, never
kill/retry/guest data; a surviving child remains held. Private clone disposable.
Frederico Carlos Wilhelms; TI, Dave Pitts and original contributors;
Academia Co-scientist / Academia.edu, GPT-6.1 Sol, remote headless Linux.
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
import recover_dx10_y2k_stop01 as recovery
import run_media_boot as boot
import y2k_preledger_runtime as guarded
from rehearse_persistent_y2k import CloudSpool


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    for name in ('partial','original','reader','rom','helper','evidence','records'):
        ap.add_argument('--'+name, type=Path, required=True)
    ap.add_argument('--base-port', type=int, default=29400)
    a = ap.parse_args()
    assert not a.evidence.exists() and not a.records.exists()
    directory = Path(__file__).absolute().parent
    core = recovery.load_models(directory)
    oldrt, r = recovery.rt, recovery.r
    h = recovery.pinned(a.helper, recovery.PREFLIGHT_SHA, 'cloud_readonly_primitives')
    assert boot.sha(a.partial) == recovery.PARTIAL_SHA
    assert boot.sha(a.original) == r.COMPRESSED_SHA
    assert boot.sha(a.rom) == boot.ROM_SHA and boot.sha(a.reader) == r.READER_SHA
    inputs = [h.fingerprint(p.resolve()) for p in (a.partial,a.original,a.reader,a.rom,a.helper)]
    names = {'recover_dx10_y2k_stop01.py','preflight_y2k_recovery.py',
             'rehearse_y2k_sci_guard.py','y2k_preledger_runtime.py',
             'y2k_recovery_runtime.py','rehearse_persistent_y2k.py',
             'apply_dx10_recovered_y2k.py', *core.MODEL_PINS}
    source = [h.fingerprint((directory/n).resolve()) for n in sorted(names)]
    result = dict(success=False, scope='PRIVATE_CLOUD_NATIVE_SCI_SMOKE_NOT_ALPHA',
                  source_fingerprints=source,input_fingerprints=inputs,
                  privileged_policy='EXPLICIT_CLOUD_HOLDER_SUDO_DEDICATED_EXT4_FIXTURES',
                  actual_child_fd_listener_mount_proofs=True, alpha_modified=False,
                  full_242mrf_continuation_tested=False, deployable_kit=False)
    engine = None
    try:
        with tempfile.TemporaryDirectory(prefix='y2k-sci-native-') as tmp:
            root = Path(tmp); disk = root/'candidate.dsk'; frozen = root/'pristine.dsk'
            primary = root/'primary-guard'; exe = root/'sim990'
            oldrt.new_bytes(disk,a.partial.read_bytes())
            with gzip.open(a.original,'rb') as stream:data = stream.read(boot.DS300_BYTES+1)
            assert len(data) == boot.DS300_BYTES and r.digest(data) == r.IMAGE_SHA
            oldrt.new_bytes(frozen,data); del data; frozen.chmod(0o400)
            oldrt.new_bytes(primary,b'Private cloud sentinel, never Alpha')
            build = subprocess.run(['gcc','-DUNIX','-DLINUX','-DANSICRT','-DSIM990_LP01_CANDIDATE','-O0',
                '-I',str(boot.VENDOR),*[str(boot.VENDOR/(n+'.c')) for n in boot.SOURCES],
                '-pthread','-o',str(exe)],capture_output=True,text=True)
            assert build.returncode == 0,build.stderr[-1000:]
            result['build_returncode'] = build.returncode
            spool = root/'spool'; spool.mkdir(mode=0o700)
            protected = inputs+source+[h.fingerprint(p) for p in (frozen,primary,exe)]
            candidate = h.fingerprint(disk)
            before = dict(candidate=candidate,protected_records=[candidate,*protected],
                          executable=h.fingerprint(exe),rom=h.fingerprint(a.rom.resolve()))
            p = dict(candidate=disk,source=frozen,primary=primary,capture=root/'smoke',
                     reader=a.reader.resolve(),reader_sha=r.READER_SHA,spool=spool,
                     spool_device=Path('/cloud-ext4-fixture'),ports=tuple(range(a.base_port,a.base_port+8)),
                     exe=exe,rom=a.rom.resolve())
            def holders(paths,pid):
                assert all(h.fingerprint(fp['path'])==fp for fp in protected)
            engine = recovery.recovery_class(core)(p,h,CloudSpool(),before,
                lambda:datetime.datetime.now().astimezone(),holders=holders,
                credentials=lambda:None)
            engine.diskfd = os.open(disk,os.O_RDONLY|os.O_NOFOLLOW)
            fcntl.flock(engine.diskfd,fcntl.LOCK_EX|fcntl.LOCK_NB)
            engine.reader = h.checked_bytes(a.reader,r.READER_SHA)
            engine.capture.mkdir(mode=0o700)
            engine.j = oldrt.Journal(engine.capture/'operations.jsonl')
            try:
                original,_ = r.libraries(recovery.Image(frozen,r.IMAGE_SHA),engine.reader)
                edits,target,_ = r.code_plan(recovery.Image(frozen,r.IMAGE_SHA))
                coded = dict(original); coded[r.PATHS[1]] = target
                engine.start('PRIVATE clone: prepare complete code through remaining native MPI',clock=False)
                for index,edit in enumerate(edits[1:]):
                    engine.mpi(edit)
                    if index%6==5:print('CLOUD PREPARATION MPI',index+1,'/23',flush=True)
                engine.close()
                image = engine.observe('closed-code-preparation')
                assert r.libraries(image,engine.reader)[0] == coded
                engine.j.event('closed_full_code_target_verified',dict(proga_sha256=r.CODED_PROGA))
                # Isolated core namespace wiring, not an old module/guard edit.
                composed = types.ModuleType('private_cloud_guarded_runtime')
                composed.__dict__.update(oldrt.__dict__)
                composed.Session = guarded.Session
                core.rt = composed
                engine.start('SCI guard smoke: native identity and current clock')
                for code in ('MRF','MPF','CFREL','CC'):
                    engine.s.command(code,guarded.FORMS[code])
                    engine.j.event('empty_form_selection_verified_no_fields_submitted',dict(code=code))
                engine.close()
                image = engine.observe('closed-guarded-smoke')
                streams,cat = r.libraries(image,engine.reader)
                assert streams == coded
                plan = r.date_profile(streams,engine.reader,'original-1900')
                reserved = {'SYS300.'+n for n in (core.LEDGER,core.COPY,core.SEED,*core.OUTPUTS)}
                assert not reserved.intersection(e['path'] for e in cat['entries'])
                assert engine.mpi_count == 23 and engine.mrf_count == 0
                events = [json.loads(x) for x in (engine.capture/'operations.jsonl').read_bytes().splitlines()]
                io_rows = [json.loads(x) for x in (engine.capture/'phase-02/io.jsonl').read_bytes().splitlines()]
                verified = [e['value']['code'] for e in io_rows if e['kind']=='verified_sci_command']
                assert verified == ['SVS','IDT','SDT','MRF','MPF','CFREL','CC'],verified
                assert sum(e['kind']=='native_current_local_clock_verified' for e in events) == 1
                assert sum(e['kind']=='normal_host_closure' for e in events) == 2
                assert sum(e['kind'].startswith('actual_child_fd_route_') for e in events) == 4
                result.update(success=True,preparation_native_mpi=23,guarded_native_mpi=0,native_mrf=0,
                    guarded_commands=verified,original_member_dates=sum(v['count'] for v in plan.values()),
                    complete_code_streams_unchanged=True,reserved_native_files_absent=True,
                    actual_route_proofs=4,normal_zero_exits=2,current_local_clock_verified=True,
                    guarded_phase_field_retries=next(e['value']['verified_field_retries'] for e in reversed(events)
                                                      if e['kind']=='normal_host_closure'))
            except BaseException as error:
                engine.j.event('CLOUD_SMOKE_FAILED_NO_REPLAY',dict(error_type=type(error).__name__,error=str(error)))
                if engine.s is not None and engine.s.process is not None and engine.s.process.poll() is None:
                    try:engine.s.close()  # explicitly authorized private-test HOST close only
                    except BaseException:engine.s.hold()
                raise
            finally:
                if engine.s is not None and engine.s.process is not None:
                    assert engine.s.process.poll() is not None,'Never discard a live owned child'
                    result['last_child_returncode'] = engine.s.process.poll()
                    engine.s.release()
                if engine.trace is not None:engine.trace.close();engine.trace=None
                if engine.j is not None:engine.j.close();engine.j=None
                if engine.diskfd is not None:os.close(engine.diskfd);engine.diskfd=None
                with tarfile.open(a.records,'x:gz',dereference=True) as archive:
                    for path in sorted(engine.capture.rglob('*')):
                        if path.is_file() and path.name!='candidate.dsk':
                            archive.add(path,arcname=str(path.relative_to(engine.capture)),recursive=False)
        result['private_clone_source_and_executable_discarded'] = True
    except BaseException as error:
        result.update(error_type=type(error).__name__,error=str(error))
        raise
    finally:
        result['inputs_unchanged'] = all(h.fingerprint(fp['path'])==fp for fp in inputs+source)
        if a.records.exists():result.update(records_sha256=boot.sha(a.records),records_bytes=a.records.stat().st_size)
        oldrt.new_json(a.evidence,result)


if __name__=='__main__':main()
