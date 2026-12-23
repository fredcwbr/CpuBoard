"""Shared capture + refactored helper tests: synthetic paths/processes only.
Never execute a real simulator, native-media preflight, Alpha or original helper.
Academia Co-scientist / Academia.edu, GPT-6.1 Sol; Frederico Carlos Wilhelms.
"""
import ast
import contextlib
import hashlib
import importlib.util
import io
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

HERE = Path(__file__).parent


def load(name, path):
    spec = importlib.util.spec_from_file_location(name, path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


c = load('capture_under_test', HERE/'sys300_capture.py')
h = load('helper_under_test', HERE/'LP01-restart-isolated-spool.py')


class CaptureTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(prefix='sc-')
        self.addCleanup(self.tmp.cleanup)
        self.runtime = Path(self.tmp.name)/"main SYS300 'quoted"
        self.runtime.mkdir()
        self.script = shutil.which('script')
        self.assertIsNotNone(self.script)

    def run_capture(self, argv=None, directory=None):
        cap = c.MonitorCapture(self.runtime, directory)
        with contextlib.redirect_stdout(io.StringIO()):
            cap.start(argv or [sys.executable, '-c', "print('DUMMY SHARED MONITOR')"],
                      {'caller': 'synthetic test'}, script=self.script)
            rc = cap.wait()
        return cap, rc

    def test_default_records_under_main_directory(self):
        cap, rc = self.run_capture()
        self.assertEqual(rc, 0)
        self.assertEqual(cap.directory.parent, self.runtime/'sessions')
        for name in ['monitor.input','monitor.output','monitor.timing','pre-launch.json',
                     'capture-start.json','capture-exit.json','monitor-command.json','command.txt']:
            self.assertTrue((cap.directory/name).is_file(), name)
            self.assertEqual((cap.directory/name).stat().st_mode & 0o777, 0o600)
        self.assertIn(b'DUMMY SHARED MONITOR', (cap.directory/'monitor.output').read_bytes())
        receipt = json.loads((cap.directory/'pre-launch.json').read_text())
        self.assertEqual(receipt['caller'], 'synthetic test')
        self.assertEqual(receipt['cwd'], str(self.runtime))
        self.assertEqual(receipt['guest_exit'], None)
        self.assertEqual(json.loads((cap.directory/'capture-exit.json').read_text())['script_returncode'], 0)

    def test_receipt_argument_not_mutated(self):
        receipt = {'status':'CALLER', 'argv':['unchanged']}
        cap = c.MonitorCapture(self.runtime)
        with contextlib.redirect_stdout(io.StringIO()):
            cap.start([sys.executable,'-c','pass'], receipt, script=self.script)
            self.assertEqual(cap.wait(), 0)
        self.assertEqual(receipt, {'status':'CALLER','argv':['unchanged']})

    def test_two_callers_get_distinct_logs_in_one_main_runtime(self):
        one, _ = self.run_capture()
        before = (one.directory/'monitor.output').read_bytes()
        two, _ = self.run_capture()
        self.assertNotEqual(one.directory, two.directory)
        self.assertEqual(before, (one.directory/'monitor.output').read_bytes())
        self.assertEqual(len(list((self.runtime/'sessions').iterdir())), 2)

    def test_coordinator_reserved_directory_is_reused_without_new_session(self):
        reserved = c.session_directory(self.runtime)
        cap, _ = self.run_capture(directory=reserved)
        self.assertEqual(cap.directory, reserved)
        self.assertEqual(list((self.runtime/'sessions').iterdir()), [reserved])

    def test_existing_capture_not_overwritten_or_extended(self):
        cap, _ = self.run_capture()
        before = {p.name:p.read_bytes() for p in cap.directory.iterdir()}
        another = c.MonitorCapture(self.runtime, cap.directory)
        with self.assertRaises(ValueError):
            another.start([sys.executable,'-c','pass'], {}, script=self.script)
        self.assertEqual(before, {p.name:p.read_bytes() for p in cap.directory.iterdir()})

    def test_external_directory_is_not_a_capture_override(self):
        outside = Path(self.tmp.name)/'outside'
        outside.mkdir(mode=0o700)
        with self.assertRaises(ValueError):
            c.MonitorCapture(self.runtime, outside)
        self.assertEqual(list(outside.iterdir()), [])

    def test_symlink_session_parent_refused(self):
        elsewhere = Path(self.tmp.name)/'elsewhere'
        elsewhere.mkdir(mode=0o700)
        (self.runtime/'sessions').symlink_to(elsewhere, target_is_directory=True)
        with self.assertRaises(ValueError):
            c.session_directory(self.runtime)
        self.assertEqual(list(elsewhere.iterdir()), [])

    def test_unsafe_parent_mode_not_chmodded(self):
        parent = self.runtime/'sessions'
        parent.mkdir(mode=0o700)
        parent.chmod(0o755)
        with self.assertRaises(ValueError):
            c.session_directory(self.runtime)
        self.assertEqual(parent.stat().st_mode & 0o777, 0o755)

    def test_exit_before_start_is_not_success(self):
        cap = c.MonitorCapture(self.runtime)
        with self.assertRaises(ValueError):cap.finish()
        self.assertFalse((cap.directory/'capture-exit.json').exists())

    def test_wait_before_start_refused(self):
        cap = c.MonitorCapture(self.runtime)
        with self.assertRaises(ValueError):cap.wait()

    def test_start_failure_keeps_receipt_without_exit_claim(self):
        cap = c.MonitorCapture(self.runtime)
        with contextlib.redirect_stdout(io.StringIO()), self.assertRaises(FileNotFoundError):
            cap.start([sys.executable,'-c','pass'], {}, script='/nonexistent/synthetic-script')
        self.assertTrue((cap.directory/'pre-launch.json').exists())
        self.assertTrue((cap.directory/'capture-start-failure.json').exists())
        self.assertFalse((cap.directory/'capture-start.json').exists())
        self.assertFalse((cap.directory/'capture-exit.json').exists())

    def test_monitor_nonzero_exit_preserved(self):
        cap, rc = self.run_capture([sys.executable,'-c','raise SystemExit(7)'])
        self.assertEqual(rc, 7)
        self.assertEqual(json.loads((cap.directory/'capture-exit.json').read_text())['script_returncode'], 7)

    def test_command_arguments_are_quoted_not_interpreted(self):
        sentinel = self.runtime/'MUST-NOT-EXIST'
        value = "argument 'quoted'; touch " + str(sentinel)
        cap, rc = self.run_capture([sys.executable,'-c','import sys;print(sys.argv[1])',value])
        self.assertEqual(rc, 0)
        self.assertFalse(sentinel.exists())
        self.assertIn(value.encode(), (cap.directory/'monitor.output').read_bytes())

    def test_recorder_does_not_supply_input(self):
        cap, _ = self.run_capture()
        timing = (cap.directory/'monitor.timing').read_text().splitlines()
        self.assertFalse(any(row.startswith('I ') for row in timing))

    def test_invalid_command_refused(self):
        cap = c.MonitorCapture(self.runtime)
        for argv, script in [([],self.script), (['bad\0arg'],self.script), (['ok'],'relative-script')]:
            with self.assertRaises(ValueError):cap.start(argv, {}, script=script)
        self.assertEqual(list(cap.directory.iterdir()), [])


class RefactoredHelperTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(prefix='rh-')
        self.addCleanup(self.tmp.cleanup)
        self.runtime = Path(self.tmp.name)/'active-main'
        self.runtime.mkdir()
        self.old_output = Path(self.tmp.name)/'old-handover'
        self.old_output.mkdir()
        (self.runtime/'sys300_capture.py').write_bytes((HERE/'sys300_capture.py').read_bytes())
        self.disk = self.runtime/'system.dsk'
        self.disk.write_bytes(b'SYNTHETIC FILE; NOT A TI IMAGE')
        self.receipt = dict(inputs={}, current_working_disk_before_restart=h.fingerprint(self.disk,1024),
                            spool={'DUMMY':'metadata only'}, tools={'script':shutil.which('script')},
                            argv=[sys.executable,'-c',"print('SAFE DUMMY; NO SIM990')"], cwd=str(self.runtime))
        for p in [patch.object(h,'RUN',self.runtime), patch.object(h,'OUTPUT',self.old_output)]:
            p.start();self.addCleanup(p.stop)

    def invoke(self, *args):
        out = io.StringIO()
        with patch.object(sys,'argv',['synthetic-helper',*args]), \
             patch.object(h,'preflight',return_value=self.receipt.copy()), \
             patch.object(h,'no_simulator'), \
             patch.object(h,'tools_and_ports',return_value=self.receipt['tools']), \
             patch.object(h,'check_spool',return_value=self.receipt['spool']), \
             patch.object(h.os,'isatty',return_value=True), \
             contextlib.redirect_stdout(out), contextlib.redirect_stderr(out):
            return h.main(), out.getvalue()

    def test_original_guards_and_constants_are_ast_identical(self):
        functions=set('need utc identity fingerprint mount_entry check_spool no_simulator tools_and_ports preflight'.split())
        constants=set('HOME BASE RUN SPOOL PRINTER TARGET DEVICE EXE ROM MASTER OUTPUT PROC PINS DISK_BYTES'.split())
        tree=ast.parse((HERE/'LP01-restart-isolated-spool.py').read_text())
        nodes=[n for n in tree.body if (isinstance(n,ast.FunctionDef) and n.name in functions)
               or (isinstance(n,ast.Assign) and any(isinstance(t,ast.Name) and t.id in constants for t in n.targets))]
        self.assertEqual(len(nodes),23)
        digest=hashlib.sha256(ast.dump(ast.Module(body=nodes,type_ignores=[]),include_attributes=False).encode()).hexdigest()
        # Independently obtained from historical helper aa163938...; no old file required.
        self.assertEqual(digest,'c3eb8adc99b0f267768fd97481d42022fdbbb3fc901f6d224e238dff732d511e')

    def test_checked_import_is_from_main_even_if_cwd_has_other_module(self):
        fake = Path(self.tmp.name)/'sys300_capture.py'
        fake.write_text('raise RuntimeError("CWD MODULE MUST NOT EXECUTE")')
        previous = Path.cwd()
        try:
            os.chdir(self.tmp.name)
            lib = h.load_capture_library()
        finally:
            os.chdir(previous)
        self.assertEqual(Path(lib.__file__), self.runtime/'sys300_capture.py')
        self.assertEqual(lib.CAPTURE_API, 1)

    def test_delivered_component_pins_match_exact_source_bytes(self):
        helper_sha = hashlib.sha256((HERE/'LP01-restart-isolated-spool.py').read_bytes()).hexdigest()
        for name in ['sim990-pristine.sh','session_runner.py']:
            self.assertIn(helper_sha, (HERE/name).read_text(), name)
        module_sha = hashlib.sha256((HERE/'sys300_capture.py').read_bytes()).hexdigest()
        self.assertEqual(module_sha, h.CAPTURE_SHA)
        self.assertIn(module_sha, (HERE/'session_runner.py').read_text())

    def test_missing_module_refuses_without_fallback(self):
        (self.runtime/'sys300_capture.py').unlink()
        with self.assertRaises(FileNotFoundError):h.load_capture_library()

    def test_modified_module_is_not_executed(self):
        marker = self.runtime/'MUST-NOT-EXECUTE'
        (self.runtime/'sys300_capture.py').write_text('from pathlib import Path\nPath('+repr(str(marker))+').touch()')
        with self.assertRaises(h.Stop):h.load_capture_library()
        self.assertFalse(marker.exists())

    def test_symlink_module_refused(self):
        path = self.runtime/'sys300_capture.py'
        target = self.runtime/'other.py'
        path.rename(target)
        path.symlink_to(target)
        with self.assertRaises(OSError):h.load_capture_library()

    def test_group_writable_module_refused(self):
        (self.runtime/'sys300_capture.py').chmod(0o660)
        with self.assertRaises(h.Stop):h.load_capture_library()

    def test_check_only_creates_no_capture_or_old_output_files(self):
        rc, out = self.invoke()
        self.assertEqual(rc, 0, out)
        self.assertEqual(json.loads(out)['capture_module']['sha256'],h.CAPTURE_SHA)
        self.assertFalse((self.runtime/'sessions').exists())
        self.assertEqual(list(self.old_output.iterdir()), [])

    def test_standalone_launch_uses_shared_capture_in_main_not_handover(self):
        before = self.disk.read_bytes()
        rc, out = self.invoke('--launch')
        self.assertEqual(rc, 0, out)
        directories = list((self.runtime/'sessions').iterdir())
        self.assertEqual(len(directories), 1)
        self.assertTrue((directories[0]/'pre-launch.json').exists())
        self.assertTrue((directories[0]/'capture-exit.json').exists())
        self.assertIn(b'SAFE DUMMY', (directories[0]/'monitor.output').read_bytes())
        self.assertEqual([p.name for p in self.old_output.iterdir()], ['.lp01-restart.lock'])
        self.assertEqual(before, self.disk.read_bytes())

    def test_standalone_and_coordinator_share_one_record_directory(self):
        directory = c.session_directory(self.runtime)
        rc, out = self.invoke('--launch','--capture-directory',str(directory))
        self.assertEqual(rc, 0, out)
        self.assertEqual(list((self.runtime/'sessions').iterdir()), [directory])
        self.assertTrue((directory/'capture-start.json').exists())

    def test_capture_directory_cannot_select_another_runtime(self):
        outside = Path(self.tmp.name)/'not-the-runtime'
        outside.mkdir(mode=0o700)
        rc, _ = self.invoke('--launch','--capture-directory',str(outside))
        self.assertEqual(rc, 1)
        self.assertEqual(list(outside.iterdir()), [])

    def test_record_directory_requires_launch(self):
        rc, _ = self.invoke('--capture-directory',str(self.runtime))
        self.assertEqual(rc, 1)
        self.assertFalse((self.runtime/'sessions').exists())


if __name__ == '__main__':
    unittest.main(verbosity=2)
