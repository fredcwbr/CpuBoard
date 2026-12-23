"""Real native instruction paths, with explicit synthetic supervisor/sink boundaries."""
import ctypes as C
import hashlib
import json
import os
from pathlib import Path
import subprocess
import tempfile
import unittest
import patch
from harness import CPU, Driver, Session, ROOT, WS


class CPUAdapter(unittest.TestCase):
    def test_branch_displacements_and_conditions(self):
        c=CPU();c.wp(0x2000)
        for bits in range(64):
            flags=[bool(bits&(1<<i)) for i in range(6)]
            lgt,agt,eq,carry,ov,parity=flags
            st=sum(v for on,v in zip(flags,[0x8000,0x4000,0x2000,0x1000,0x0800,0x0400]) if on)
            conditions=[True,not(agt or eq),(not lgt) or eq,eq,lgt or eq,agt,not eq,not carry,carry,not ov,not(lgt or eq),lgt and not eq,parity]
            for sub,take in enumerate(conditions):
                for disp in (-128,-7,-1,0,1,127):
                    c.ww(0x4000,0x1000|(sub<<8)|(disp&255));c.pc=0x4000
                    c.lib.h_setst(c.ptr,st);c.step()
                    self.assertEqual(c.pc,(0x4002+(2*disp if take else 0))&65535)


class PatchGuards(unittest.TestCase):
    def test_fixture_hashes(self):
        self.assertEqual(set(patch.load_fixtures()['modules']),{'OQCOPY','BCA','VCONC','D300C'})
    def test_shared_masks_match_finalizer_guard(self):
        f=patch.load_fixtures()['modules']['BCA'];b=bytes.fromhex(f['hex'])
        masks=[int.from_bytes(b[a-f['origin']:a-f['origin']+2],'big') for a in (0x0624,0x0626,0x062a,0x062c,0x062e)]
        self.assertEqual(masks,[0x2000,0x1000,0x0400,0x0200,0x0100])
        self.assertEqual(sum(masks),0x3700)
    def test_checked_in_review_packets_are_reproducible(self):
        for variant in ('VCONC','D300C'):
            self.assertEqual(json.loads((ROOT/'review'/(variant+'-offline-patch.json')).read_text()),patch.build(variant=variant))
            origin=patch.load_fixtures()['modules'][variant]['origin']
            self.assertEqual((ROOT/'review'/(variant+'-driver-extension.asm')).read_text(),patch.driver(0xa000,origin).source())
        self.assertEqual((ROOT/'review/worker-extension.asm').read_text(),patch.worker(0x9000).source())
    def test_defaults_disabled(self):
        for name in ('VCONC','D300C'):
            p=patch.build(variant=name)
            for k in ('worker','driver'):
                e=p[k];b=bytes.fromhex(e['extension_hex']);i=e['symbols']['ENABLE']-e['extension_base']
                self.assertEqual(b[i:i+2],b'\0\0')
            self.assertFalse(p['deployment_ready']);self.assertFalse(p['allocation_verified'])
    def test_digest_refusal(self):
        p=patch.build();f=patch.load_fixtures()['modules']['OQCOPY'];b=bytearray.fromhex(f['hex']);b[0]^=1
        with self.assertRaises(ValueError):patch.apply_in_memory(bytes(b),f['origin'],p['worker'])
    def test_expected_byte_refusal(self):
        p=patch.build();p['worker']['hooks'][0]['expected']='0000';f=patch.load_fixtures()['modules']['OQCOPY']
        with self.assertRaises(ValueError):patch.apply_in_memory(bytes.fromhex(f['hex']),f['origin'],p['worker'])
    def test_double_apply_refused(self):
        p=patch.build();f=patch.load_fixtures()['modules']['OQCOPY']
        b=patch.apply_in_memory(bytes.fromhex(f['hex']),f['origin'],p['worker'])
        with self.assertRaises(ValueError):patch.apply_in_memory(b,f['origin'],p['worker'])
    def test_layout_refusal(self):
        for w,d in [(0x640,0xa000),(0x9000,0x9000),(0x9001,0xa000),(0xfffe,0xa000)]:
            with self.subTest(w=w,d=d),self.assertRaises(ValueError):patch.build(w,d)
    def test_only_declared_native_bytes_change(self):
        p=patch.build();f=patch.load_fixtures()['modules']
        for key,name in [('worker','OQCOPY'),('driver','VCONC')]:
            before=bytes.fromhex(f[name]['hex']);after=patch.apply_in_memory(before,f[name]['origin'],p[key])
            allowed={h['address']-f[name]['origin']+i for h in p[key]['hooks'] for i in range(len(bytes.fromhex(h['expected'])))}
            self.assertTrue(all(i in allowed for i,(a,b) in enumerate(zip(before,after)) if a!=b))
            self.assertEqual(len(before),len(after))


class WorkerExecution(unittest.TestCase):
    def good(self,s):
        s.run();self.assertEqual(s.marks(),1)
        outs=[op for side,op in s.calls if side=='output']
        self.assertEqual(outs[-2:],[13,1])
        self.assertEqual([d for k,d in s.events if k=='marker'],[b'\n'+patch.MARKER])
        self.assertTrue(s.c.rw(0x05a4)&0x4000) # native worker completion state
        return s
    def test_normal_eof_and_page_option_independence(self):
        for page in (False,True):
            for variant in ('VCONC','D300C'):
                with self.subTest(page=page,variant=variant):
                    s=self.good(Session([b'FIRST',b'LAST'],page=page,variant=variant))
                    self.assertEqual(bool(s.c.rw(0x05a4)&0x40),page)
                    data=[d for k,d in s.events if k=='data']
                    self.assertTrue(data[0].startswith(b'\r\x0c' if page else b'\r\n'))
    def test_empty_input(self):
        for page in (False,True):
            with self.subTest(page=page):self.good(Session([],page=page))
    def test_intermediate_eof_recheck(self):
        s=self.good(Session([b'LINE']))
        self.assertEqual(s.reads,3) # one record + EOF + terminating repeated EOF
    def test_ansi_and_existing_controls(self):
        for rec,ansi in [(b'1NEW PAGE',True),(b'\x0cNATIVE PAGE',False),(b'LINE\tWITH TAB',False)]:
            with self.subTest(rec=rec,ansi=ansi):self.good(Session([rec],ansi=ansi))
    def test_page_count_pagination(self):
        s=self.good(Session([b'LINE']*65))
        self.assertTrue(any(b'\x0c' in d for k,d in s.events if k=='data'))
        self.assertEqual(s.marks(),1)
    def test_open_read_write_errors_do_not_mark(self):
        cases=[dict(input_open_error=True),dict(output_open_error=True),dict(read_error=0),dict(read_error=1),dict(write_error=0)]
        for opts in cases:
            with self.subTest(opts=opts):
                s=Session([b'A',b'B'],**opts).run();self.assertEqual(s.marks(),0)
                if not opts.get('output_open_error'):self.assertIn(('output',1),s.calls)
    def test_input_close_error_is_not_lost(self):
        s=Session([b'LINE'],input_close_error=True).run()
        self.assertEqual(s.marks(),0);self.assertTrue(s.c.rw(0x05a4)&0x2000)
        self.assertIn(('output',1),s.calls)
    def test_stop_and_control_shared_return_do_not_mark(self):
        for flag in (0x0100,0x0200):
            with self.subTest(flag=flag):
                s=Session([b'A',b'B']).run(until=0x0ae2)
                s.c.ww(0x05a4,s.c.rw(0x05a4)|flag)
                s.run()
                self.assertEqual(s.marks(),0);self.assertEqual(s.c.rw(s.p['worker']['symbols']['SEEN']),0)
                self.assertIn(0x0b00,s.trace)
    def test_eof_with_disqualifying_state_does_not_mark(self):
        for flag in (0x2000,0x1000,0x0400,0x0200,0x0100):
            with self.subTest(flag=flag):
                s=Session([])
                s.run(until=s.p['worker']['symbols']['FINAL'])
                s.c.ww(0x05a4,s.c.rw(0x05a4)|flag)
                s.run();self.assertEqual(s.marks(),0)
                self.assertNotEqual(s.c.rw(s.p['worker']['symbols']['SEEN']),0)
    def test_worker_disabled_or_wrong_luno(self):
        for opts in [dict(enabled=False),dict(target_luno=0x43)]:
            with self.subTest(opts=opts):self.assertEqual(Session([b'A'],**opts).run().marks(),0)
    def test_marker_failure_no_retry_and_cleanup(self):
        s=Session([b'A'],marker_error=True).run()
        self.assertEqual(s.marks(),1);self.assertTrue(s.c.rw(0x05a4)&0x1000)
        self.assertEqual(s.events[-1][0],'close')
        s.repeat_finalizer();self.assertEqual(s.marks(),1)
    def test_finalizer_reentry_does_not_duplicate_end(self):
        s=self.good(Session([b'A']));s.repeat_finalizer();self.assertEqual(s.marks(),1)
    def test_activation_resets_private_state(self):
        self.good(Session([b'A'],stale=True))
        s=Session([b'A'],stale=True,read_error=0).run()
        self.assertEqual(s.c.rw(s.p['worker']['symbols']['SEEN']),0)
        self.assertEqual(s.c.rw(s.p['worker']['symbols']['TRIED']),0)
    def test_relocated_extensions(self):
        for wb,db in [(0x8000,0xb000),(0x9400,0xc000),(0xd000,0xe000)]:
            for variant in ('VCONC','D300C'):
                with self.subTest(wb=wb,db=db,variant=variant):
                    self.good(Session([b'RELOCATED'],worker_base=wb,driver_base=db,variant=variant))
    def test_disabled_worker_matches_unmodified_native_data(self):
        for page,ansi,records in [(False,False,[b'A',b'B']),(True,False,[b'A']),(False,True,[b'1PAGE']),(False,False,[b'\x0cPAGE'])]:
            with self.subTest(page=page,ansi=ansi):
                original=Session(records,page=page,ansi=ansi,patched=False).run()
                disabled=Session(records,page=page,ansi=ansi,enabled=False).run()
                self.assertEqual(original.calls,disabled.calls)
                self.assertEqual(original.native(),disabled.native())
    def test_output_close_failure_cannot_revoke_prior_marker(self):
        s=Session([b'A'],output_close_error=True).run()
        self.assertEqual(s.marks(),1)
        self.assertEqual(s.c.m[0x08e9],5)
        self.assertEqual(s.events[-1][0],'close')
    def test_existing_transient_reopen_path(self):
        s=self.good(Session([b'A'],write_error=0,write_error_status=6))
        self.assertEqual(s.calls.count(('output',0)),2)
        self.assertEqual(len([d for k,d in s.events if k=='data']),1)
    def test_two_jobs_two_ends(self):
        for page in (False,True):self.good(Session([b'JOB'],page=page))
    def test_native_close_tail_is_visible_not_hidden(self):
        s=self.good(Session([b'LAST']))
        self.assertTrue(s.native().endswith(patch.MARKER+b'\r\r'))
        # Integration blocker: the seven-byte marker is NOT the last native byte.
        self.assertEqual(s.events[-1],('close',b'\r\r'))


class DriverExecution(unittest.TestCase):
    def test_only_write_eof_changes(self):
        for variant in ('VCONC','D300C'):
            d=Driver(patch.build(variant=variant))
            self.assertEqual(d.control(13),b'\n'+patch.MARKER)
            for op,expected in [(0,b'\r\r'),(1,b'\r\r'),(2,b'\r\x0c'),(14,b'\r\x0c')]:
                with self.subTest(variant=variant,op=op):self.assertEqual(d.control(op),expected)
    def test_disabled_or_other_control_block_keeps_legacy_eof(self):
        for variant in ('VCONC','D300C'):
            for enabled,cb in [(False,0x3000),(True,0x3100)]:
                with self.subTest(variant=variant,enabled=enabled,cb=cb):
                    d=Driver(patch.build(variant=variant),enabled)
                    self.assertEqual(d.control(13,cb),b'\r\x0c')
    def test_worker_enabled_driver_disabled_is_not_successful_integration(self):
        s=Session([b'A'],driver_enabled=False).run()
        self.assertEqual(s.marks(),1);self.assertNotIn(patch.MARKER,s.native())


class ActualHostParser(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp=tempfile.TemporaryDirectory(prefix='native-eoj-parser-')
        src=Path(os.environ.get('EOJ_LPRIP_SRC', str(WS/'co-scientist-outputs/LP spooler ripper design for SIM990/lprip/src')))
        deps=patch.load_fixtures()['parser_dependencies']
        for name,digest in deps.items():
            if hashlib.sha256((src/name).read_bytes()).hexdigest()!=digest:raise RuntimeError('parser dependency changed')
        so=Path(cls.tmp.name)/'parser.so'
        san=['-fsanitize=undefined','-fno-sanitize-recover=all'] if os.environ.get('EOJ_UBSAN')=='1' else []
        subprocess.run(['cc','-shared','-fPIC','-std=c11','-Wall','-Wextra','-Werror','-I'+str(src),str(ROOT/'parser_bridge.c'),str(src/'protocol.c'),*san,'-o',str(so)],check=True)
        cls.lib=C.CDLL(str(so));cls.lib.p_new.argtypes=[C.c_int];cls.lib.p_new.restype=C.c_void_p
        for name in ('p_free','p_cuts','p_pending','p_records'):getattr(cls.lib,name).argtypes=[C.c_void_p]
        cls.lib.p_free.restype=None;cls.lib.p_pending.restype=C.c_size_t
        cls.lib.p_feed.argtypes=[C.c_void_p,C.c_char_p,C.c_size_t]
    @classmethod
    def tearDownClass(cls):cls.tmp.cleanup()
    def parse(self,chunks,plain=False):
        p=self.lib.p_new(plain)
        try:
            rc=0
            for b in chunks:
                rc=self.lib.p_feed(p,b,len(b))
                if rc:break
            return rc,self.lib.p_cuts(p),self.lib.p_records(p),self.lib.p_pending(p)
        finally:self.lib.p_free(p)
    def test_framed_fixture_fragmentation(self):
        # Explicitly an ALREADY-FRAMED wire fixture, NOT a native bridge claim.
        stream=b' HELLO\n'+patch.MARKER+b' NEXT\n'+patch.MARKER
        for i in range(len(stream)+1):
            with self.subTest(split=i):self.assertEqual(self.parse([stream[:i],stream[i:]])[:3],(0,2,2))
    def test_bytewise_and_embedded_six_ff_payload(self):
        stream=b' '+b'\x0c'*6+b'\n'+patch.MARKER
        self.assertEqual(self.parse([bytes([v]) for v in stream])[:3],(0,1,1))
    def test_partial_marker_does_not_cut(self):
        for n in range(1,len(patch.MARKER)):
            with self.subTest(n=n):self.assertEqual(self.parse([patch.MARKER[:n]])[1],0)
    def test_passive_plain_mode_still_does_not_cut(self):
        self.assertEqual(self.parse([b' HELLO\n'+patch.MARKER],plain=True)[1],0)
    def test_native_stream_is_not_framed_wire(self):
        s=Session([b'HELLO']).run()
        self.assertNotEqual(self.parse([s.native()])[0],0)
    def test_close_tail_remains_pending_after_framed_end(self):
        rc,cuts,recs,pending=self.parse([b' LAST\n'+patch.MARKER+b'\r\r'])
        self.assertEqual((rc,cuts,recs,pending),(0,1,1,2))


if __name__=='__main__':unittest.main(verbosity=2)
