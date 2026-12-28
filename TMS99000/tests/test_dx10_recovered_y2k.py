import datetime
import gzip
import json
from pathlib import Path
import tempfile
import unittest
import dx10_recovered_y2k as r
import dx10_date_candidate as base
import dx10_epoch_candidate as epoch
from dx10_image import Image,word
from y2k_test_evidence import evidence_path


class CalendarAndFields(unittest.TestCase):
    def test_unknown(self):self.assertEqual(r.reencode(0,'original-1900'),1)
    def test_pre1976_floor(self):self.assertEqual(r.reencode((50<<9)|1,'original-1900'),1)
    def test_1976_floor_date(self):self.assertEqual(r.reencode((76<<9)|1,'original-1900'),1)
    def test_three_dated_words(self):
        for old,new in [(0xb35a,0x1b5a),(0xb35e,0x1b5e),(0xb35f,0x1b5f)]:self.assertEqual(r.reencode(old,'original-1900'),new)
    def test_epoch_not_guessed(self):
        for authority in (None,'revised-1976','auto'):
            with self.assertRaises(ValueError):r.reencode(0,authority)
    def test_malformed_day(self):
        for value in (511,(89<<9),(89<<9)|366):
            with self.assertRaises(ValueError):r.reencode(value,'original-1900')
    def test_1900_not_leap(self):
        with self.assertRaises(ValueError):r.reencode(366,'original-1900')
    def test_1904_is_leap_and_floored(self):self.assertEqual(r.reencode((4<<9)|366,'original-1900'),1)
    def test_2000_is_leap(self):self.assertEqual(r.reencode((100<<9)|366,'original-1900'),(24<<9)|366)
    def test_all_supported_source_dates_preserve_or_floor(self):
        for year in range(1900,2028):
            for day in range(1,(datetime.date(year+1,1,1)-datetime.date(year,1,1)).days+1):
                raw=((year-1900)<<9)|day;new=r.reencode(raw,'original-1900')
                observed=datetime.date(1976+(new>>9),1,1)+datetime.timedelta(days=(new&511)-1)
                self.assertEqual(observed,max(datetime.date(1976,1,1),datetime.date(year,1,1)+datetime.timedelta(days=day-1)))
    def test_not_a_word(self):
        for value in (-1,65536,True,1.0,'0'):
            with self.assertRaises(ValueError):r.reencode(value,'original-1900')
    def test_nested_path_and_explicit_hex_byte_address(self):
        fields=r.mrf_fields(r.PATHS[3],9,22,b'\x00\x55\x00\x00',b'\x00\x55\x00\x01')
        self.assertEqual(fields,['ST01','>9','>16','>55,>0','>55,>1','>0054'])
    def test_bad_mrf_windows(self):
        for record,offset,old,new in [(-1,0,b'00',b'11'),(0,1,b'00',b'11'),(0,254,b'0000',b'1111'),(0,0,b'0',b'1'),(0,0,b'00',b'1111'),(True,0,b'00',b'11')]:
            with self.assertRaises(ValueError):r.mrf_fields(r.PATHS[0],record,offset,old,new)
    def test_bad_or_overlong_path(self):
        for path in ('S$SDS$','SYS300.BAD/NAME','SYS300.'+'X'*9,'SYS300.'+'.'.join(['ABCDEFGH']*6)):
            with self.assertRaises(ValueError):r.mrf_fields(path,0,0,b'00',b'11')
    def test_field_width_limit(self):
        with self.assertRaises(ValueError):r.mrf_fields(r.PATHS[0],0,0,b'\xff'*18,b'\xff'*18)
    def test_reader_hash_pin(self):
        with self.assertRaises(ValueError):r.reader_module(b'raise AssertionError("must not execute")')


class ActualRecoveredProfile(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        workspace=Path(__file__).resolve().parents[5]
        cls.archive=workspace/'uploads/SYS300-Y2K-prepatch.dsk.gz'
        if not cls.archive.exists():raise unittest.SkipTest('Private d8f0 image not present')
        cls.reader=(workspace/'co-scientist-outputs/TI-990 SYS300 software catalog recovery/sys300-catalog/catalog.py').read_bytes()
        cls.before_archive=r.digest(cls.archive.read_bytes());assert cls.before_archive==r.COMPRESSED_SHA
        cls.tmp=tempfile.TemporaryDirectory(prefix='recovered-y2k-tests-')
        path=Path(cls.tmp.name)/'private.dsk';path.write_bytes(gzip.decompress(cls.archive.read_bytes()))
        cls.image=Image(path,r.IMAGE_SHA);cls.original,cls.catalog=r.libraries(cls.image,cls.reader)
        cls.edits,cls.code_target,cls.tasks=r.code_plan(cls.image)
        cls.before=dict(cls.original);cls.before[r.PATHS[1]]=cls.code_target
        cls.plan=r.date_profile(cls.before,cls.reader,'original-1900')
        cls.after={p:cls.plan[p]['after'] for p in r.PATHS}
        cls.changes=[edit for path in r.PATHS for edit in cls.plan[path]['edits']]
        cls.prepared=r.ledger(cls.plan,1)
    @classmethod
    def tearDownClass(cls):
        assert r.digest(cls.archive.read_bytes())==cls.before_archive
        cls.tmp.cleanup()
    @staticmethod
    def apply(streams,edits):
        result={p:bytearray(v) for p,v in streams.items()}
        for edit in edits:
            pos=edit['record']*256+edit['byte_offset'];old,new=bytes.fromhex(edit['old']),bytes.fromhex(edit['new'])
            assert result[edit['path']][pos:pos+len(old)]==old
            result[edit['path']][pos:pos+len(new)]=new
        return {p:bytes(v) for p,v in result.items()}
    def test_catalog_equals_uploaded_inventory(self):
        workspace=Path(__file__).resolve().parents[5]
        uploaded=json.loads(evidence_path('uploads/Y2K-PREPATCH-INVENTORY.json').read_text())
        self.assertEqual(self.catalog,uploaded['catalog'])
    def test_original_guards_unchanged(self):
        self.assertEqual(base.PROGA_SHA,'ad021936081a69196d2a238b914d937dcb5cb8eb0dda8657509d32b4ad8f4222')
        with self.assertRaises(ValueError):base.plan(self.image)
    def test_24_code_edits_and_five_full_bitmap_guards(self):
        self.assertEqual(len(self.edits),24);self.assertEqual(set(self.tasks),{'IDT','TINFO','PF$LIN','FILMAP','MAPDSC'})
        self.assertEqual(r.digest(self.code_target),r.CODED_PROGA)
    def test_full_code_inverse(self):
        self.assertEqual(epoch.inverse_target(self.code_target,self.edits,self.tasks),self.original[r.PATHS[1]])
    def test_all_mpi_fields_bounded(self):
        for edit in self.edits:
            for inverse in (False,True):self.assertTrue(all(len(s)<=47 for s in base.mpi_fields(edit,inverse)))
    def test_all_source_stream_pins(self):
        self.assertEqual({p:r.digest(data) for p,data in self.original.items()},r.ORIGINAL_HASHES)
    def test_wrong_source_epoch_refused(self):
        with self.assertRaises(ValueError):r.date_profile(self.before,self.reader,'auto')
    def test_missing_or_extra_library_refused(self):
        for streams in ({p:v for p,v in self.before.items() if p!=r.PATHS[3]},{**self.before,'SYS300.EXTRA':b''}):
            with self.assertRaises(ValueError):r.date_profile(streams,self.reader,'original-1900')
    def test_changed_initial_stream_refused(self):
        streams=dict(self.before);streams[r.PATHS[2]]=streams[r.PATHS[2]][:-1]+b'X'
        with self.assertRaises(ValueError):r.date_profile(streams,self.reader,'original-1900')
    def test_no_double_initial_conversion(self):
        with self.assertRaises(ValueError):r.date_profile(self.after,self.reader,'original-1900')
    def test_all238_words_and_only238_bytes_change(self):
        self.assertEqual(sum(len(x['rows']) for x in self.plan.values()),238)
        self.assertEqual(sum(a!=b for p in r.PATHS for a,b in zip(self.before[p],self.after[p])),238)
    def test_all_payloads_unchanged_by_date_phase(self):
        reader=r.reader_module(self.reader)
        for p in r.PATHS:self.assertEqual(reader.program(p,self.before[p])['members'],reader.program(p,self.after[p])['members'])
    def test_all_original_nonzero_dates_preserved(self):
        pairs=[(x['old'],x['new']) for item in self.plan.values() for x in item['rows'] if x['old']]
        self.assertEqual(len(pairs),10)
        for old,new in pairs:self.assertEqual(old-new,76<<9)
    def test_group_projection_and_inverse(self):
        self.assertEqual(self.apply(self.before,self.changes),self.after)
        inverse=[dict(e,old=e['new'],new=e['old']) for e in reversed(self.changes)]
        self.assertEqual(self.apply(self.after,inverse),self.before)
    def test_all_native_windows_bounded_and_nested_included(self):
        self.assertTrue(any(e['path']==r.PATHS[3] for e in self.changes))
        for e in self.changes:
            fields=r.mrf_fields(e['path'],e['record'],e['byte_offset'],bytes.fromhex(e['old']),bytes.fromhex(e['new']))
            self.assertTrue(all(len(f)<=47 for f in fields));self.assertTrue(fields[1].startswith('>'));self.assertTrue(fields[2].startswith('>'))
    def test_seven_record_ledger_fullpaths_preimages_and_hash(self):
        data=self.prepared;self.assertEqual(len(data),1792);self.assertEqual(data[:8],r.MAGIC)
        self.assertEqual(data[24:56].hex(),r.digest(data[256:]));self.assertEqual(word(data,14),238);self.assertEqual(word(data,16),4)
        expected=b''.join(x['old'].to_bytes(2,'big') for p in r.PATHS for x in self.plan[p]['rows'])
        self.assertEqual(data[1280:1756],expected)
        for index,path in enumerate(r.PATHS):self.assertEqual(data[256+index*256:304+index*256].decode().rstrip(),path)
    def test_prepared_committed_rollback_original_states(self):
        self.assertEqual(r.assess(self.before,self.prepared,self.plan)['converted_dates'],0)
        commit=r.transition(self.after,self.prepared,self.plan,2);self.assertEqual(r.assess(self.after,commit,self.plan)['converted_dates'],238)
        reverse=r.transition(self.after,commit,self.plan,4)
        rolled=r.transition(self.before,reverse,self.plan,3)
        restored=r.transition(self.original,rolled,self.plan,5)
        self.assertEqual(r.assess(self.original,restored,self.plan)['state'],'ORIGINAL_CODE_RESTORED')
    def test_premature_commit_and_rollback_refused(self):
        with self.assertRaises(ValueError):r.transition(self.before,self.prepared,self.plan,2)
        with self.assertRaises(ValueError):r.transition(self.after,r.ledger(self.plan,4),self.plan,3)
    def test_duplicate_commit_refused(self):
        with self.assertRaises(ValueError):r.transition(self.after,r.ledger(self.plan,2),self.plan,2)
    def test_old_fragment_in_committed_detected(self):
        streams=dict(self.after);e=self.changes[0];streams=self.apply(streams,[dict(e,old=e['new'],new=e['old'])])
        with self.assertRaises(ValueError):r.assess(streams,r.ledger(self.plan,2),self.plan)
    def test_payload_flag_inactive_padding_drift_detected(self):
        p=r.PATHS[1]
        for pos in (0x20,0x54,9*256+16+2,len(self.before[p])-1):
            streams=dict(self.before);changed=bytearray(streams[p]);changed[pos]^=1;streams[p]=bytes(changed)
            with self.assertRaises(ValueError):r.assess(streams,self.prepared,self.plan)
    def test_foreign_date_fragment_detected(self):
        p=r.PATHS[0];row=self.plan[p]['rows'][0];streams=dict(self.before);data=bytearray(streams[p]);data[row['position']:row['position']+2]=b'\xff\xff';streams[p]=bytes(data)
        with self.assertRaises(ValueError):r.assess(streams,self.prepared,self.plan)
    def test_each_ledger_record_drift_and_truncation_refused(self):
        for record in range(7):
            changed=bytearray(self.prepared);changed[record*256]^=1
            with self.assertRaises(ValueError):r.assess(self.before,bytes(changed),self.plan)
        with self.assertRaises(ValueError):r.assess(self.before,self.prepared[:-1],self.plan)
    def test_wrong_state_and_unsupported_resume_refused(self):
        with self.assertRaises(ValueError):r.ledger(self.plan,6)
        with self.assertRaises(ValueError):r.resume_plan(self.after,r.ledger(self.plan,2),self.plan)
    def test_code_inverse_required_before_state5(self):
        with self.assertRaises(ValueError):r.transition(self.before,r.ledger(self.plan,3),self.plan,5)
    def test_every_forward_group_cutoff_resumes_exact_target(self):
        current=dict(self.before)
        for n in range(len(self.changes)+1):
            remaining=r.resume_plan(current,self.prepared,self.plan)
            self.assertEqual(self.apply(current,remaining),self.after)
            if n<len(self.changes):current=self.apply(current,[self.changes[n]])
    def test_every_inverse_group_cutoff_resumes_exact_preimages(self):
        current=dict(self.after);seal=r.ledger(self.plan,4)
        inverse=[dict(e,old=e['new'],new=e['old']) for e in reversed(self.changes)]
        for n in range(len(inverse)+1):
            self.assertEqual(self.apply(current,r.resume_plan(current,seal,self.plan)),self.before)
            if n<len(inverse):current=self.apply(current,[inverse[n]])


if __name__=='__main__':unittest.main()
