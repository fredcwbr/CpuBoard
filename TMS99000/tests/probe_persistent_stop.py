#!/usr/bin/env python3
"""Cloud-only real native initial-monitor STOP/close probe; not in Alpha kit.
No boot or guest writes. Uses an owned cloud test ELF and a separate new clone.
Frederico Carlos Wilhelms;TI,Dave Pitts/original contributors;
Academia Co-scientist/Academia.edu,GPT-6.1 Sol,remote headless Linux.
"""
import argparse
import gzip
import hashlib
import json
import os
from pathlib import Path
import tempfile
import y2k_persistent_runtime as rt
import dx10_recovered_y2k as r


def main():
    ap=argparse.ArgumentParser(description=__doc__)
    for key in ('exe','image','rom','evidence'):ap.add_argument('--'+key,type=Path,required=True)
    a=ap.parse_args();assert not a.evidence.exists()
    assert a.exe.resolve().is_relative_to(Path('/tmp')),'Only an owned temporary CLOUD test executable'
    assert hashlib.sha256(a.image.read_bytes()).hexdigest()==r.COMPRESSED_SHA
    result=dict(scope='CLOUD_REAL_INITIAL_MONITOR_STOP_CLOSE_NOT_ALPHA',success=False,
                source_sha256=hashlib.sha256(Path(__file__).read_bytes()).hexdigest(),
                runtime_sha256=hashlib.sha256(Path(rt.__file__).read_bytes()).hexdigest(),
                executable_sha256=hashlib.sha256(a.exe.read_bytes()).hexdigest())
    with tempfile.TemporaryDirectory(prefix='persistent-stop-probe-') as tmp:
        root=Path(tmp);disk=root/'candidate.dsk'
        with gzip.open(a.image,'rb') as src:data=src.read(238253329)
        assert len(data)==238253328 and hashlib.sha256(data).hexdigest()==r.IMAGE_SHA
        rt.new_bytes(disk,data);del data
        target=root/'lp01.out';rt.new_bytes(target,b'')
        cfg=''.join(f'a v{i}/u >{0x100+i*0x20:X} 10 {29200+i}\n' for i in range(4))
        cfg+='a t0 >F980 11 NULL\na m0 >F880 9 NULL\na p >180 14 lp01.out\na d0 >F800 13 candidate.dsk\n'
        rt.new_bytes(root/'session.cfg',cfg.encode())
        journal=rt.Journal(root/'operations.jsonl')
        with (root/'io.jsonl').open('w') as trace:
            s=rt.Session(root,trace,journal,29200)
            def refuse(*args):raise RuntimeError('Deliberate cloud route-proof refusal; no boot authorized')
            try:
                s.launch(a.exe.resolve(),a.rom.resolve(),disk,dict(target=str(target),mount={'mount_id':-1}),refuse,lambda:None)
            except RuntimeError as error:
                assert 'No child route proof' in str(error)
                journal.event('EXPECTED_STOP_BEFORE_INPUT',dict(error=str(error)))
                # Explicit test-operator CLOSE-MONITOR line is supplied on stdin;
                # this tests the exact production foreground STOP handler.
                s.hold()
            else:raise AssertionError('Missing route refusal')
            assert s.process.returncode==0
        journal.close()
        assert hashlib.sha256(disk.read_bytes()).hexdigest()==r.IMAGE_SHA
        io=(root/'io.jsonl').read_text();events=[json.loads(x) for x in io.splitlines()]
        assert not any(x['kind'] in ('monitor_tx','terminal_tx') for x in events)
        close=[x for x in events if x['kind']=='operator_monitor_close']
        assert len(close)==1 and close[0]['hex']==b'\x05\nq\n'.hex()
        result.update(success=True,no_boot_or_guest_input=True,native_mpi=0,native_mrf=0,
                      candidate_sha256_unchanged=r.IMAGE_SHA,normal_child_returncode=0,automatic_process_signals=False,
                      io_jsonl=io,journal_jsonl=(root/'operations.jsonl').read_text())
    result['owned_private_probe_clone_discarded']=True
    rt.new_json(a.evidence,result);print('PASS:missing route blocked ALL guest input; explicit initial-monitor close exited normally,zero image change.')


if __name__=='__main__':main()
