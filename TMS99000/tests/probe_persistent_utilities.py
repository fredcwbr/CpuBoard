#!/usr/bin/env python3
"""Cloud-only final utility-ready/failed-operation probe, not an Alpha tool.
No MPI/MRF/date conversion. Eight ordinary utilities, then deliberate missing
source refusal. Actual native host, exact FINAL Apply.utility implementation.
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
import subprocess
import tempfile
from rehearse_persistent_y2k import app,r,rt,boot,CloudSpool


def main():
    ap=argparse.ArgumentParser(description=__doc__)
    for key in ('image','rom','reader','evidence'):ap.add_argument('--'+key,type=Path,required=True)
    a=ap.parse_args();assert not a.evidence.exists()
    assert boot.sha(a.image)==r.COMPRESSED_SHA and boot.sha(a.rom)==boot.ROM_SHA and boot.sha(a.reader)==r.READER_SHA
    result=dict(success=False,scope='FINAL_NATIVE_FILE_UTILITY_READY_AND_ERROR_STOP_NOT_DATE_CONVERSION',
                driver_sha256=boot.sha(Path(app.__file__)),runtime_sha256=boot.sha(Path(rt.__file__)),
                probe_source_sha256=boot.sha(Path(__file__)),alpha_modified=False,native_mpi=0,native_mrf=0)
    with tempfile.TemporaryDirectory(prefix='persistent-utility-probe-') as tmp:
        root=Path(tmp);disk=root/'candidate.dsk'
        with gzip.open(a.image,'rb') as src:data=src.read(boot.DS300_BYTES+1)
        assert len(data)==boot.DS300_BYTES and r.digest(data)==r.IMAGE_SHA
        rt.new_bytes(disk,data);del data
        before=r.libraries(app.Image(disk,r.IMAGE_SHA),a.reader.read_bytes())[0]
        exe=root/'sim990'
        build=subprocess.run(['gcc','-DUNIX','-DLINUX','-DANSICRT','-DSIM990_LP01_CANDIDATE','-O0','-I',str(boot.VENDOR),
             *[str(boot.VENDOR/(n+'.c')) for n in boot.SOURCES],'-pthread','-o',str(exe)],capture_output=True,text=True)
        assert build.returncode==0
        work=root/'phase';work.mkdir(mode=0o700);spool=root/'spool';spool.mkdir(mode=0o700)
        os.symlink(str(disk),work/'candidate.dsk');policy=CloudSpool();private=policy.create_link(work,spool,None)
        cfg=''.join(f'a v{i}/u >{0x100+i*0x20:X} 10 {29600+i}\n' for i in range(4))
        cfg+='a t0 >F980 11 NULL\na m0 >F880 9 NULL\na p >180 14 lp01.out\na d0 >F800 13 candidate.dsk\n'
        rt.new_bytes(work/'session.cfg',cfg.encode());journal=rt.Journal(work/'operations.jsonl')
        with (work/'io.jsonl').open('w') as trace:
            session=rt.Session(work,trace,journal,29600)
            def attachments():rt.opened_empty_printer(private,policy.check_link(work/'lp01.out',Path(private['target']),spool,None))
            session.launch(exe,a.rom.resolve(),disk,private,rt.child_routes,attachments)
            session.send(b'b d0\n',monitor=True,delay=.4)
            session.wait_raw(lambda z:b'SYSTEM IPL' in z and b'DX10 "D300 ' in z)
            session.send(b'\x1b[21~',delay=.2);session.send(b'!',delay=.4)
            # This probe uses ORIGINAL, uncorrected IDT/TINFO, not Y2K code.
            # A valid historical clock is a fixture for file-utility readiness
            # ONLY; production still uses operator-reviewed CURRENT host time.
            session.clock(datetime.datetime(1989,12,17,12,30,tzinfo=datetime.timezone.utc))
            result['historical_clock_fixture_not_production']='1989-12-17T12:30:00+00:00'
            engine=app.Apply.__new__(app.Apply);engine.s=session;engine.trace=trace;engine.j=journal
            try:
                engine.utility('MPF','MAP PROGRAM FILE',[r.PATHS[2],'SYS300.'+app.SEED])
                engine.utility('CFREL','CREATE RELATIVE RECORD FILE',['SYS300.'+app.LEDGER,'>100','>100','>80','>1','NO','YES'])
                engine.utility('CC','COPY/CONCATENATE',['SYS300.'+app.SEED,'SYS300.'+app.LEDGER,'YES','>100'])
                for path,name in zip(r.PATHS,app.OUTPUTS):engine.utility('MPF','MAP PROGRAM FILE',[path,'SYS300.'+name])
                engine.utility('CC','COPY/CONCATENATE',['SYS300.'+app.LEDGER,'SYS300.'+app.COPY,'YES','>100'])
                assert journal.pending is None
                try:engine.utility('CC','COPY/CONCATENATE',['SYS300.NOFILE','SYS300.NEVER','YES','>100'])
                except RuntimeError as error:
                    assert journal.pending is not None
                    result['expected_failed_utility_error']=str(error)
                    journal.event('EXPECTED_ERROR_STOP_NO_REPLAY',dict(error=str(error),pending=journal.pending))
                    session.hold() # Explicit cloud-operator CLOSE-MONITOR line on stdin.
                else:raise AssertionError('Missing-source operation incorrectly acknowledged')
                assert session.process.returncode==0
            except BaseException:
                session.hold();raise
        journal.close()
        after=r.libraries(app.Image(disk,boot.sha(disk)),a.reader.read_bytes())[0]
        assert before==after
        events=[json.loads(x) for x in (work/'operations.jsonl').read_bytes().splitlines()]
        acks=[e for e in events if e['kind']=='operation_acknowledged']
        assert len(acks)==8 and all('Fresh native SCI-ready' in e['value']['observation'] for e in acks)
        result.update(success=True,native_file_utilities_explicitly_ready=8,missing_source_remains_pending=True,
                      no_failed_operation_replay=True,all_four_original_program_streams_unchanged=True,
                      normal_child_returncode=0,automatic_process_signals=False,
                      io_jsonl=(work/'io.jsonl').read_text(),journal_jsonl=(work/'operations.jsonl').read_text())
    result['owned_cloud_clone_and_executable_discarded']=True
    rt.new_json(a.evidence,result)
    print('PASS:all8 final native utility-ready guards; missing-source STOP remains pending; normal operator close; four original streams unchanged.')


if __name__=='__main__':main()
