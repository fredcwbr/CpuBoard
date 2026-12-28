"""Persistent coordinator safety tests; dummy children only, never Alpha."""
import contextlib
import hashlib
import importlib.util
import io
import json
import os
from pathlib import Path
import socket
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch
import apply_dx10_recovered_y2k as app
import y2k_persistent_runtime as rt
import dx10_recovered_y2k as model
import dx10_date_candidate as base
from dx10_image import Image,word
from dx10_cutover_candidate import decode_listing
from run_dx10_filmap_candidate import listing_bytes
app.rt=rt;app.r=model;app.base=base;app.Image=Image;app.word=word;app.decode_listing=decode_listing;app.listing_bytes=listing_bytes


class JournalTests(unittest.TestCase):
    def setUp(self):self.tmp=tempfile.TemporaryDirectory();self.root=Path(self.tmp.name)
    def tearDown(self):self.tmp.cleanup()
    def test_exclusive_no_truncation(self):
        p=self.root/'evidence';rt.new_bytes(p,b'keep')
        with self.assertRaises(FileExistsError):rt.new_bytes(p,b'overwrite')
        self.assertEqual(p.read_bytes(),b'keep')
    def test_symlink_no_write(self):
        p=self.root/'evidence';rt.new_bytes(p,b'keep');link=self.root/'alias';link.symlink_to(p)
        with self.assertRaises(OSError):rt.new_bytes(link,b'overwrite')
        self.assertEqual(p.read_bytes(),b'keep')
    def test_private_modes(self):
        p=self.root/'data';rt.new_bytes(p,b'foo');self.assertEqual(p.stat().st_mode&0o777,0o600)
    def test_partial_evidence_write(self):
        output=bytearray()
        def partial(fd,data):output.extend(data[:2]);return min(2,len(data))
        with patch.object(rt.os,'write',side_effect=partial):rt.write_all(123,b'abcdef')
        self.assertEqual(output,b'abcdef')
    def test_zero_evidence_write(self):
        with patch.object(rt.os,'write',return_value=0),self.assertRaisesRegex(RuntimeError,'Zero-length'):rt.write_all(123,b'x')
    def test_journal_chain_and_exclusive(self):
        p=self.root/'journal';j=rt.Journal(p);j.event('first',{});j.event('second',{});j.close()
        lines=p.read_bytes().splitlines(keepends=True);first,second=map(json.loads,lines)
        self.assertEqual(first['previous_sha256'],'0'*64)
        self.assertEqual(second['previous_sha256'],hashlib.sha256(lines[0]).hexdigest())
        self.assertEqual(second['sequence'],1)
        with self.assertRaises(FileExistsError):rt.Journal(p)
    def test_pending_durable_before_action(self):
        p=self.root/'journal';j=rt.Journal(p)
        def action():self.assertEqual(json.loads(p.read_bytes())['kind'],'operation_pending');return 'ACK'
        j.perform({'kind':'MPI'},action);j.close()
        self.assertEqual([json.loads(x)['kind'] for x in p.read_bytes().splitlines()],['operation_pending','operation_acknowledged'])
    def test_completion_storage_failure_keeps_pending(self):
        j=rt.Journal(self.root/'journal');calls=[];original=j.event
        def event(kind,value):
            if kind=='operation_acknowledged':raise OSError('storage failure')
            original(kind,value)
        j.event=event
        with self.assertRaises(OSError):j.perform({'kind':'MRF'},lambda:calls.append(1))
        self.assertIsNotNone(j.pending)
        with self.assertRaises(RuntimeError):j.perform({'kind':'MRF'},lambda:calls.append(2))
        self.assertEqual(calls,[1]);j.close()
    def test_266_uncertain_write_cutpoints_never_replayed(self):
        # Every fixed forward write position, including all code/ledger/date/state
        # operations. This is coordinator interruption behavior, NOT torn-media proof.
        kinds=['MPI']*24+['ledger MRF']*112+['date MRF']*129+['commit MRF']
        self.assertEqual(len(kinds),266)
        for cut in range(266):
            with self.subTest(cut=cut):
                j=rt.Journal(self.root/str(cut));submitted=[]
                for index in range(cut):j.perform(dict(index=index,kind=kinds[index]),lambda i=index:submitted.append(i))
                def uncertain():submitted.append(cut);raise RuntimeError('lost ACK')
                with self.assertRaisesRegex(RuntimeError,'lost ACK'):j.perform(dict(index=cut,kind=kinds[cut]),uncertain)
                with self.assertRaisesRegex(RuntimeError,'pending'):j.perform(dict(index=cut),lambda:submitted.append(cut))
                self.assertEqual(submitted,list(range(cut+1)));self.assertEqual(j.pending['index'],cut);j.close()
    def test_new_empty_printer_open_timestamp_change_allowed(self):
        before=dict(target='/private/lp01',mount={'mount_id':9},target_identity=dict(device=1,inode=2,bytes=0,mode=0o600,uid=os.getuid(),links=1,mtime_ns=3,ctime_ns=3))
        after=json.loads(json.dumps(before));after['target_identity'].update(mtime_ns=4,ctime_ns=4)
        self.assertTrue(rt.opened_empty_printer(before,after))
    def test_open_printer_drift_not_general_repin(self):
        before=dict(target='/private/lp01',mount={'mount_id':9},target_identity=dict(device=1,inode=2,bytes=0,mode=0o600,uid=os.getuid(),links=1,mtime_ns=3,ctime_ns=3))
        for key,value in [('device',2),('inode',3),('bytes',1),('mode',0o644),('uid',0),('links',2)]:
            after=json.loads(json.dumps(before));after['target_identity'][key]=value
            with self.subTest(key=key),self.assertRaises(RuntimeError):rt.opened_empty_printer(before,after)
        after=json.loads(json.dumps(before));after['mount']['mount_id']=10
        with self.assertRaises(RuntimeError):rt.opened_empty_printer(before,after)
    def test_normal_close_framing_works_at_initial_monitor(self):
        class Child:
            returncode=0;pid=99
            def poll(self):return 0 if sent else None
        class J:
            def event(self,*args):pass
        class Trace:
            def flush(self):pass
            def fileno(self):return fd
        class Dummy:
            process=Child();close_requested=False;journal=J();trace=Trace();field_retries=0
            def send(self,data,**kw):sent.append(data)
            def pump(self,*args):pass
            def release(self):pass
        sent=[];fd=os.open(self.root/'trace',os.O_WRONLY|os.O_CREAT,0o600)
        try:rt.Session.close(Dummy())
        finally:os.close(fd)
        self.assertEqual(sent,[b'\x05',b'\nq\n'])
    def test_no_normal_constructor_side_effects(self):
        s=rt.Session(self.root,io.StringIO(),None,24000)
        self.assertIsNone(s.process);self.assertEqual(list(self.root.iterdir()),[])
    def test_input_before_route_forbidden(self):
        s=rt.Session(self.root,io.StringIO(),None,24000)
        with self.assertRaisesRegex(RuntimeError,'before child FD'):s.send(b'b d0\n',monitor=True)
    def test_cannot_release_live_child(self):
        s=rt.Session(self.root,io.StringIO(),None,24000)
        class Child:
            def poll(self):return None
        s.process=Child()
        with self.assertRaisesRegex(RuntimeError,'live child'):s.release()
    def test_field_control_character_rejected(self):
        s=rt.Session(self.root,io.StringIO(),None,24000)
        for value in ('x\r','x\n','\x1b','x'*48,'é'):
            with self.subTest(value=value),self.assertRaisesRegex(RuntimeError,'Unreviewed field'):s.field('FIELD',value)
    def test_wrong_field_never_entered(self):
        class Form:
            field_retries=0
            def send(self,data,**kw):sent.append(data)
            def value(self,label):return ''
            def pump(self,seconds):pass
        sent=[];form=Form()
        with self.assertRaisesRegex(RuntimeError,'mismatched'):rt.Session.field(form,'FIELD','YES')
        self.assertEqual(form.field_retries,3);self.assertNotIn(b'\r',sent)
    def test_no_process_termination_or_image_write_api(self):
        source=Path(rt.__file__).read_text()+Path(app.__file__).read_text()
        for forbidden in ('.terminate(','.kill(','.unlink(','.rmtree(','.truncate('):self.assertNotIn(forbidden,source)
        self.assertNotIn('boot.Session',source)
    def test_empty_model_pin_development_refused(self):
        with patch.object(app,'MODEL_PINS',{}),self.assertRaisesRegex(RuntimeError,'Unsealed'):app.bootstrap()
    def test_native_counts_and_header_last_constants(self):
        offsets=[*range(256,1792,16),*range(16,256,16),0]
        self.assertEqual(len(offsets),112);self.assertEqual(offsets[-1],0)
        self.assertEqual(sorted(offsets),list(range(0,1792,16)))
        self.assertEqual(112+129+1,242)
    def test_five_disjoint_terminal_quartets(self):
        quartets=[set(range(24000+4*i,24004+4*i)) for i in range(5)]
        self.assertEqual(len(set.union(*quartets)),20)
        source=Path(app.__file__).read_text()
        self.assertIn("p['ports']=tuple(range(24000,24020))+(25000,)",source)
        self.assertIn("self.h.tools_and_ports(tuple(range(port,port+4)))",source)
        self.assertIn("port=self.p['ports'][0]+4*(self.phase-1)",source)
    def test_first_phase_never_sets_uncorrected_clock(self):
        source=Path(app.__file__).read_text()
        self.assertIn("self.start('24 native code edits',clock=False)",source)
        self.assertNotIn("['2026','JAN','1'",source)
    def test_start_rejects_changed_candidate(self):
        class Dummy:
            s=None;approved_day=__import__('datetime').date.today()
            def now(self):return __import__('datetime').datetime.now().astimezone()
            def unchanged(self):pass
            def candidate(self):return {'hash':'changed'}
            last={'hash':'old'}
        with self.assertRaisesRegex(RuntimeError,'between phases'):app.Apply.start(Dummy(),'test')


class UtilityReadyTests(unittest.TestCase):
    def check_response(self,response,*,success):
        ready=b'SELECT ONE OF THE FOLLOWING COMMAND GROUPS []'
        class Native:
            def __init__(self):self.raw=bytearray(ready);self.commands=0
            def command(self,*args):self.commands+=1
            def checked_fields(self,*args):self.raw.extend(response)
            def wait_raw(self,predicate,offset):
                data=bytes(self.raw[offset:])
                if not predicate(data):raise RuntimeError('No fresh SCI ready')
                return data
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp);obj=app.Apply.__new__(app.Apply);obj.s=Native();obj.j=rt.Journal(root/'journal')
            with (root/'trace').open('w') as trace:
                obj.trace=trace
                if success:
                    obj.utility('CC','COPY/CONCATENATE',['SOURCE','TARGET']);self.assertIsNone(obj.j.pending)
                else:
                    with self.assertRaises(RuntimeError):obj.utility('CC','COPY/CONCATENATE',['SOURCE','TARGET'])
                    self.assertIsNotNone(obj.j.pending)
                    with self.assertRaisesRegex(RuntimeError,'pending'):obj.utility('CC','COPY/CONCATENATE',['SOURCE','TARGET'])
                    self.assertEqual(obj.s.commands,1)
            obj.j.close()
    def test_fresh_ready_required(self):self.check_response(b'SELECT ONE OF THE FOLLOWING COMMAND GROUPS []',success=True)
    def test_old_ready_is_not_ack(self):self.check_response(b'',success=False)
    def test_error_plus_menu_remains_pending(self):self.check_response(b'SVC ERROR SELECT ONE OF THE FOLLOWING COMMAND GROUPS []',success=False)


class CliTests(unittest.TestCase):
    def exercise(self,mode='--apply',*,token_ok=True,initial_drift=False,after_seconds=2,review_seconds=1,next_day=False):
        import datetime as dt
        import types
        from copy import deepcopy
        base_time=dt.datetime(2026,12,17,23,58,tzinfo=dt.timezone.utc)
        moments=iter([base_time,base_time+dt.timedelta(seconds=review_seconds),
                      base_time+dt.timedelta(seconds=after_seconds,days=int(next_day))])
        class Clock(dt.datetime):
            @classmethod
            def now(cls,tz=None):
                value=next(moments,base_time)
                return value.astimezone(tz) if tz else value
        state={'runs':0,'engines':[],'loaded':0}
        accepted={'protected_records':[],'candidate':{'sha256':'original'}}
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp);candidate_dir=root/'candidate';candidate_dir.mkdir()
            p=dict(root=root,candidate_dir=candidate_dir,tools_dir=root,async_module=root/'async_spool.py',async_sha='fixture')
            class Helper:
                @staticmethod
                def load_json(*args):return deepcopy(accepted)
                @staticmethod
                def check(*args):
                    value=deepcopy(accepted)
                    if initial_drift:value['candidate']['sha256']='drift'
                    return value
                @staticmethod
                def fingerprint(path):return dict(path=str(path),sha256='fixture')
            class Engine:
                def __init__(self,p,h,spool,before,clock):
                    self.before=before;self.approved_day=None;state['engines'].append(self)
                def run(self):state['runs']+=1
            def answer(prompt):return 'APPLY SYS300 Y2K 2026-12-17 23:58' if token_ok else 'NO'
            with patch.object(app,'bootstrap',return_value=(Helper(),p)),patch.object(app,'Apply',Engine),\
                 patch.object(app,'load_pinned',return_value=object()) as load,\
                 patch.object(app.datetime,'datetime',Clock),patch.object(app.os,'isatty',return_value=True),\
                 patch.object(app.signal,'signal'),patch('builtins.input',side_effect=answer),\
                 patch.object(sys,'argv',['apply',mode]),contextlib.redirect_stdout(io.StringIO()),contextlib.redirect_stderr(io.StringIO()):
                state['rc']=app.main();state['loaded']=load.call_count
            self.assertEqual(list(root.iterdir()),[candidate_dir],'CLI itself must not create a capture before engine.run')
        return state,base_time
    def test_check_never_launches(self):
        state,_=self.exercise('--check');self.assertEqual(state['rc'],0);self.assertEqual(state['runs'],0);self.assertEqual(state['loaded'],0)
    def test_wrong_confirmation_never_launches(self):
        state,_=self.exercise(token_ok=False);self.assertEqual(state['rc'],2);self.assertEqual(state['runs'],0)
    def test_initial_drift_never_prompts_or_launches(self):
        state,_=self.exercise(initial_drift=True);self.assertEqual(state['rc'],2);self.assertEqual(state['runs'],0)
    def test_clock_review_expiration_before_preflight(self):
        state,_=self.exercise(review_seconds=120);self.assertEqual(state['rc'],2);self.assertEqual(state['runs'],0)
    def test_clock_review_expiration_during_preflight(self):
        state,_=self.exercise(after_seconds=121);self.assertEqual(state['rc'],2);self.assertEqual(state['runs'],0)
    def test_midnight_during_preflight_not_silently_reapproved(self):
        state,_=self.exercise(next_day=True);self.assertEqual(state['rc'],2);self.assertEqual(state['runs'],0)
    def test_full_clock_confirmation_is_retained(self):
        state,clock=self.exercise();self.assertEqual(state['rc'],0);self.assertEqual(state['runs'],1)
        engine=state['engines'][0];confirmation=engine.before['operator_confirmation']
        self.assertEqual(confirmation['reviewed_host_local'],clock.isoformat())
        self.assertEqual(confirmation['exact_token'],'APPLY SYS300 Y2K 2026-12-17 23:58')
        self.assertIs(confirmation['confirmed'],True);self.assertEqual(engine.approved_day,clock.date())


class HolderTests(unittest.TestCase):
    def run_audit(self,rc,stdout=b'',stderr=b''):
        with patch.object(rt.subprocess,'run',return_value=subprocess.CompletedProcess([],rc,stdout,stderr)):
            rt.root_holders([Path('/candidate')],123)
    def test_empty_clean(self):self.run_audit(1)
    def test_self_only(self):self.run_audit(0,b' 123',b'/candidate: ')
    def test_other_holder(self):
        with self.assertRaisesRegex(RuntimeError,'Other media'):self.run_audit(0,b' 123 456',b'/candidate: ')
    def test_usage_error_not_idle(self):
        with self.assertRaises(RuntimeError):self.run_audit(1,b'',b'Usage: fuser')
    def test_bad_pid(self):
        with self.assertRaises(RuntimeError):self.run_audit(0,b' 123x',b'/candidate: ')
    def test_bad_status(self):
        with self.assertRaises(RuntimeError):self.run_audit(2)
    def test_no_fuser_double_dash(self):
        with patch.object(rt.subprocess,'run',return_value=subprocess.CompletedProcess([],1,b'',b'')) as run:
            rt.root_holders([Path('/candidate')],123)
        argv=run.call_args.args[0];self.assertEqual(argv[-2:],['/usr/bin/fuser','/candidate'])


class RealFdTests(unittest.TestCase):
    @contextlib.contextmanager
    def child(self,*,readonly=False,synchronous=False,extra=False):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp);disk=root/'disk';printer=root/'lp01';other=root/'other'
            for p in (disk,printer,other):p.write_bytes(b'')
            fd1=os.open(disk,os.O_RDWR);fd2=os.open(printer,(os.O_RDONLY if readonly else os.O_RDWR)|(os.O_SYNC if synchronous else 0))
            fds=[fd1,fd2]
            if extra:fds.append(os.open(other,os.O_RDWR))
            script="import socket; s=socket.socket();s.bind(('127.0.0.1',0));s.listen();print(s.getsockname()[1],flush=True);input()"
            p=subprocess.Popen([sys.executable,'-I','-B','-c',script],pass_fds=fds,stdin=subprocess.PIPE,stdout=subprocess.PIPE,stderr=subprocess.PIPE,text=True)
            try:
                port=int(p.stdout.readline());mount=rt.fdinfo('/proc/self/fdinfo/'+str(fd2))['mount_id']
                yield p,Path(sys.executable).resolve(),disk,printer,mount,port
            finally:
                p.communicate('\n',timeout=5)
                for fd in fds:os.close(fd)
    def test_real_child_route(self):
        with self.child() as args:
            proof=rt.child_routes(*args);self.assertEqual(set(proof['roles']),{'candidate','printer'})
    def test_wrong_executable(self):
        with self.child() as args:
            values=list(args);values[1]=Path('/bin/true')
            with self.assertRaisesRegex(RuntimeError,'executable'):rt.child_routes(*values)
    def test_wrong_printer_inode(self):
        with self.child() as args:
            values=list(args);values[3]=Path('/dev/null')
            with self.assertRaisesRegex(RuntimeError,'Unexpected writable|missing'):rt.child_routes(*values)
    def test_wrong_mount(self):
        with self.child() as args:
            values=list(args);values[4]=-1
            with self.assertRaisesRegex(RuntimeError,'wrong mount'):rt.child_routes(*values)
    def test_wrong_listener(self):
        with self.child() as args:
            values=list(args);values[5]=1
            with self.assertRaisesRegex(RuntimeError,'listener'):rt.child_routes(*values)
    def test_unexpected_writable_file(self):
        with self.child(extra=True) as args:
            with self.assertRaisesRegex(RuntimeError,'Unexpected writable'):rt.child_routes(*args)
    def test_readonly_printer(self):
        with self.child(readonly=True) as args:
            with self.assertRaisesRegex(RuntimeError,'wrong-mode'):rt.child_routes(*args)
    def test_sync_child_fd(self):
        with self.child(synchronous=True) as args:
            with self.assertRaisesRegex(RuntimeError,'Synchronous'):rt.child_routes(*args)


if __name__=='__main__':unittest.main()
