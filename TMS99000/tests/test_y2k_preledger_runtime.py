"""Offline SCI guard tests; no simulator, Alpha, media writes or sockets.
Frederico Carlos Wilhelms; TI, Dave Pitts/original contributors;
Academia Co-scientist / Academia.edu, GPT-6.1 Sol, remote headless Linux.
"""
import datetime
import hashlib
import io
import json
from pathlib import Path
import types
import unittest
from unittest.mock import patch
import y2k_preledger_runtime as rt

SRC = Path(__file__).absolute().parent
from y2k_test_evidence import evidence_path, workspace_root
WORK = workspace_root()


def menu(value='', *, row=24, col=None):
    lines = ['']*24
    lines[:2] = rt.HEADERS
    lines[5] = rt.MENU_TITLE
    lines[7:12] = rt.GROUPS
    lines[23] = '[] '+value
    return ('\x1b[2J\x1b[1;1H'+'\r\n'.join(lines) +
            f'\x1b[{row};{col if col is not None else 4+len(value)}H').encode()


class Harness:
    def __init__(self, *, fragment=0, initial=b'', menu_response=None, echoes=None,
                 selected=None, prefix_delay=0):
        self.now = 0
        self.fragment = fragment
        self.queue = []
        self.sent = []
        self.states = []
        self.prefix = ''
        self.echoes = echoes or {}
        self.menu_response = menu() if menu_response is None else menu_response
        self.selected = selected
        self.prefix_delay = prefix_delay
        self.events = []
        self.s = rt.Session(Path('/tmp'), io.StringIO(),
                            types.SimpleNamespace(event=lambda *x:self.events.append(x)), 0)
        self.s.process = types.SimpleNamespace(poll=lambda:None)
        self.s.route_checked = True
        self.s.send = self.send
        self.s.pump = self.pump
        self.feed(initial)
    def feed(self, data):
        self.s.raw.extend(data)
        self.s.term.feed(data)
    def enqueue(self, data):
        n = self.fragment or max(1, len(data))
        self.queue.extend(data[i:i+n] for i in range(0, len(data), n))
    def send(self, data, **kwargs):
        self.states.append((data, self.s._sci_value()))
        self.sent.append(data)
        if data == b'\x1b[20~':
            self.enqueue(self.menu_response)
        elif data == b'\r':
            if self.selected is not None:self.enqueue(self.selected)
        else:
            self.prefix += data.decode()
            response = self.echoes.get(self.prefix, menu(self.prefix))
            self.queue.extend([None]*self.prefix_delay)
            self.enqueue(response)
    def pump(self, seconds):
        if self.queue:
            data = self.queue.pop(0)
            self.now += .00001 if data else .1
            if data:self.feed(data)
        else:
            self.now += .1


class SciTests(unittest.TestCase):
    def run_case(self, action, **kwargs):
        h = Harness(**kwargs)
        with patch.object(rt.time, 'monotonic', lambda:h.now):
            action(h)
        return h
    def test_exact_root_and_per_character_echo_then_one_enter(self):
        h=self.run_case(lambda h:h.s.submit_sci('SDT'))
        self.assertEqual(h.sent,[b'\x1b[20~',b'S',b'D',b'T',b'\r'])
        self.assertEqual([s for _,s in h.states[1:]],['','S','SD','SDT'])
        self.assertEqual(h.s.last_command_submit_offset,len(h.s.raw))
    def test_bytewise_menu_and_echo_fragmentation(self):
        h=self.run_case(lambda h:h.s.submit_sci('SDT'),fragment=1)
        self.assertEqual(h.sent[-1],b'\r')
    def test_delayed_echo_waits_before_next_character(self):
        h=self.run_case(lambda h:h.s.submit_sci('CFREL'),prefix_delay=8)
        self.assertGreater(h.now,3)
        self.assertEqual(h.sent,[b'\x1b[20~',b'C',b'F',b'R',b'E',b'L',b'\r'])
    def assert_refused(self, **kwargs):
        def action(h):
            with self.assertRaises(RuntimeError):h.s.submit_sci('SDT')
        return self.run_case(action,**kwargs)
    def test_no_menu_sends_only_one_f1(self):
        h=self.assert_refused(menu_response=b'')
        self.assertEqual(h.sent,[b'\x1b[20~'])
    def test_stale_correct_menu_and_new_cursor_are_not_fresh_menu(self):
        h=self.assert_refused(initial=menu(),menu_response=b'\x1b[24;4H')
        self.assertEqual(h.sent,[b'\x1b[20~'])
    def test_foreground_screen_not_command_ready(self):
        h=self.assert_refused(menu_response=b'\x1b[2JINITIALIZE DATE AND TIME\r\n== FOREGROUND COMMAND EXECUTING ==\x1b[24;4H')
        self.assertEqual(h.sent,[b'\x1b[20~'])
    def test_row25_clipping_cannot_forge_row24_readiness(self):
        h=self.assert_refused(menu_response=menu(row=25))
        self.assertEqual(h.sent,[b'\x1b[20~'])
        self.assertEqual((h.s.term.y,h.s.term.x),(23,3))
        self.assertFalse(h.s.term.address_valid)
    def test_partial_ansi_cannot_prove_ready(self):
        h=self.assert_refused(menu_response=menu()+b'\x1b[')
        self.assertEqual(h.sent,[b'\x1b[20~'])
    def test_missing_group_cannot_prove_ready(self):
        h=self.assert_refused(menu_response=menu().replace(b'/SOP   - DX10 OPERATION',b''))
        self.assertEqual(h.sent,[b'\x1b[20~'])
    def test_wrong_product_version_cannot_prove_ready(self):
        h=self.assert_refused(menu_response=menu().replace(b'3 . 7 . 0',b'3 . 6 . 0'))
        self.assertEqual(h.sent,[b'\x1b[20~'])
    def test_nonempty_command_is_never_cleared_or_entered(self):
        h=self.assert_refused(menu_response=menu('ST'))
        self.assertEqual(h.sent,[b'\x1b[20~'])
    def test_wrong_cursor_column(self):
        h=self.assert_refused(menu_response=menu(col=5))
        self.assertEqual(h.sent,[b'\x1b[20~'])
    def test_wrong_cursor_row(self):
        h=self.assert_refused(menu_response=menu(row=23))
        self.assertEqual(h.sent,[b'\x1b[20~'])
    def test_duplicate_prompt(self):
        h=self.assert_refused(menu_response=menu().replace(b'\r\n[] ',b'\r\n[]\r\n[] '))
        self.assertEqual(h.sent,[b'\x1b[20~'])
    def test_dropped_d_never_sends_t_or_enter(self):
        h=self.assert_refused(echoes={'SD':menu('S')})
        self.assertEqual(h.sent,[b'\x1b[20~',b'S',b'D'])
    def test_wrong_st_echo_never_sends_t_or_enter(self):
        h=self.assert_refused(echoes={'SD':menu('ST')})
        self.assertEqual(h.sent,[b'\x1b[20~',b'S',b'D'])
    def test_dropped_first_s_never_sends_d_or_enter(self):
        h=self.assert_refused(echoes={'S':menu()})
        self.assertEqual(h.sent,[b'\x1b[20~',b'S'])
    def test_unacknowledged_last_t_never_enters(self):
        h=self.assert_refused(echoes={'SDT':menu('SD')})
        self.assertEqual(h.sent,[b'\x1b[20~',b'S',b'D',b'T'])
    def test_native_error_never_enters(self):
        h=self.assert_refused(echoes={'SD':menu('SD')+b'\x1b[15;1HUNKNOWN COMMAND\x1b[24;6H'})
        self.assertNotIn(b'\r',h.sent)
    def test_forbidden_codes_and_mpi_replay_blocked_before_f1(self):
        h=Harness()
        for code in ('MPI','ST','sdT','SDT\r','SDT\x1b','', 'SDT ', '/SOP'):
            with self.subTest(code=code),self.assertRaises(RuntimeError):h.s.submit_sci(code)
        self.assertEqual(h.sent,[])
    def test_unreviewed_title_blocked_before_f1(self):
        h=Harness()
        with self.assertRaises(RuntimeError):h.s.command('IDT','SIMULATE TASK')
        self.assertEqual(h.sent,[])
    def test_form_selected_once_and_fresh_submit_offset(self):
        h=self.run_case(lambda h:h.s.command('IDT',rt.FORMS['IDT']),
                        selected=b'\x1b[2J\x1b[1;1HINITIALIZE DATE AND TIME\x1b[2;19H')
        self.assertEqual(h.sent.count(b'\r'),1)
        self.assertEqual(h.s.form_title,rt.FORMS['IDT'])
        self.assertIn(b'INITIALIZE DATE AND TIME',h.s.raw[h.s.last_command_submit_offset:])
    def test_wrong_form_after_enter_is_not_replayed(self):
        def action(h):
            with self.assertRaisesRegex(RuntimeError,'Wrong native form'):h.s.command('IDT',rt.FORMS['IDT'])
        h=self.run_case(action,selected=b'\x1b[2J\x1b[1;1HSIMULATE TASK\x1b[2;19H')
        self.assertEqual(h.sent.count(b'\r'),1)
        self.assertEqual(h.sent.count(b'\x1b[20~'),1)
    def test_form_timeout_is_not_replayed(self):
        def action(h):
            with self.assertRaisesRegex(RuntimeError,'form-selection timeout'):h.s.command('IDT',rt.FORMS['IDT'])
        h=self.run_case(action)
        self.assertEqual(h.sent.count(b'\r'),1)
        self.assertEqual(h.sent.count(b'\x1b[20~'),1)
    def test_no_live_verified_route_no_f1(self):
        for kind in ('unverified','exited','missing'):
            h=Harness()
            if kind=='unverified':h.s.route_checked=False
            elif kind=='exited':h.s.process.poll=lambda:0
            else:h.s.process=None
            with self.subTest(kind=kind),self.assertRaises(RuntimeError):h.s.submit_sci('SDT')
            self.assertEqual(h.sent,[])
    def test_fresh_echo_cannot_use_incomplete_or_offscreen_cursor(self):
        for response in (menu('SD')+b'\x1b[',menu('SD',row=25)):
            with self.subTest(response=response[-20:]):
                h=self.assert_refused(echoes={'SD':response})
                self.assertNotIn(b'\r',h.sent)
    def test_printed_prompt_without_explicit_cursor_is_not_focus_ack(self):
        data=menu()
        data=data[:data.rfind(b'\x1b[')]
        # Native frame cut exactly after printing '[] ' gives x=3, but no focus ACK.
        h=self.assert_refused(menu_response=data)
        self.assertEqual((h.s.term.y,h.s.term.x),(23,3))
        self.assertFalse(h.s.term.address_explicit)
        self.assertEqual(h.sent,[b'\x1b[20~'])


class AlphaReplayTests(unittest.TestCase):
    def test_actual_stop02_foreground_interval_cannot_send_any_sdt_character(self):
        path=evidence_path('uploads/io(1).jsonl')
        raw=path.read_bytes()
        self.assertEqual(hashlib.sha256(raw).hexdigest(),
                         '94b0938734d0278a2e5b6ed92439d256905df52bd5c151df05f9a003be655f5f')
        rows=[json.loads(x) for x in raw.splitlines()]
        h=Harness(menu_response=b'')
        for r in rows[:271]:
            if r['kind']=='terminal_rx':h.feed(bytes.fromhex(r['hex']))
        for r in rows[272:280]:
            if r['kind']=='terminal_rx':h.enqueue(bytes.fromhex(r['hex']))
        with patch.object(rt.time,'monotonic',lambda:h.now):
            with self.assertRaisesRegex(RuntimeError,'SCI readiness/echo timeout'):h.s.submit_sci('SDT')
        self.assertEqual(h.sent,[b'\x1b[20~'])
    def test_real_alpha_ready_menu_geometry_is_supported(self):
        rows=[json.loads(x) for x in evidence_path('uploads/io(1).jsonl').read_bytes().splitlines()]
        h=Harness()
        for r in rows[:68]:
            if r['kind']=='terminal_rx':h.feed(bytes.fromhex(r['hex']))
        self.assertEqual(h.s._sci_value(),'')


class ClockTests(unittest.TestCase):
    def check_clock(self, when, *, good=True, wrong_form=False):
        h=Harness(initial=menu())
        calls=[]
        h.s.command=lambda *x:calls.append(('command',x))
        h.s.checked_fields=lambda values:calls.append(('fields',values))
        calendar=(f"{when.strftime('%A').upper()}, {when.strftime('%b').upper()} "
                  f"{when.day:02d}, {when.year} ({when.timetuple().tm_yday})").encode()
        valid=calendar+f' {when.hour}:{when.minute}:30'.encode()
        h.s.raw.extend(valid)  # stale matching clock must not authorize this request
        def submit(code):
            calls.append(('submit',code))
            h.s.last_command_submit_offset=len(h.s.raw)
            h.s.raw.extend(valid if good else b'WRONG DATE 00:00:00')
            if wrong_form:h.s.term.feed(b'\x1b[2J\x1b[1;1HSIMULATE TASK\x1b[2;19H')
        h.s.submit_sci=submit
        def wait(predicate,offset):
            self.assertEqual(offset,h.s.last_command_submit_offset)
            if not predicate(bytes(h.s.raw[offset:])):raise RuntimeError('No fresh matching clock')
        h.s.wait_raw=wait
        if good and not wrong_form:h.s.clock(when)
        else:
            with self.assertRaises(RuntimeError):h.s.clock(when)
        return h,calls
    def test_guarded_sdt_path_current_local_calendar_and_fresh_ack(self):
        when=datetime.datetime(2026,12,18,7,20,tzinfo=datetime.timezone(datetime.timedelta(hours=-3)))
        h,calls=self.check_clock(when)
        self.assertEqual(calls,[('command',('IDT',rt.FORMS['IDT'])),
                               ('fields',['2026','DEC','18','7','20']),('submit','SDT')])
        self.assertEqual(len(h.events),1)
    def test_stale_correct_calendar_cannot_mask_current_wrong_calendar(self):
        h,_=self.check_clock(datetime.datetime(2026,12,18,7,20,tzinfo=datetime.timezone.utc),good=False)
        self.assertEqual(h.events,[])
    def test_wrong_simulation_form_is_not_clock_success(self):
        h,_=self.check_clock(datetime.datetime(2026,12,18,7,20,tzinfo=datetime.timezone.utc),wrong_form=True)
        self.assertEqual(h.events,[])
    def test_leap_and_last_supported_calendar(self):
        for year,month,day in ((1976,2,29),(2000,2,29),(2099,12,31)):
            with self.subTest(year=year):self.check_clock(datetime.datetime(year,month,day,tzinfo=datetime.timezone.utc))
    def test_invalid_clock_rejected_before_idt(self):
        h=Harness()
        for value in (datetime.datetime(2026,12,18),datetime.datetime(2100,1,1,tzinfo=datetime.timezone.utc)):
            with self.subTest(value=value),self.assertRaises(RuntimeError):h.s.clock(value)
        self.assertEqual(h.sent,[])
    def test_constructor_has_no_side_effects(self):
        h=rt.Session(Path('/tmp'),io.StringIO(),None,0)
        self.assertIsNone(h.process)
        self.assertFalse(h.route_checked)


if __name__=='__main__':unittest.main()
