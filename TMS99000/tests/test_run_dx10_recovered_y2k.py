import datetime
import types
import unittest
from unittest.mock import patch
import dx10_recovered_y2k as r
import run_dx10_recovered_y2k as runner
from test_dx10_cutover_candidate import encoded


def fixture():
    path=r.PATHS[3]
    rows=[dict(kind='task',id_hex='01',name='COMGEN',new=1),dict(kind='task',id_hex='02',name='COBOL',new=0x1b5e)]
    plan={path:dict(rows=rows)}
    lines=['     FILE MAP OF '+path,' TODAY IS 20:30:01 THURSDAY, JAN 01, 2026.','TASKS: MAXIMUM POSSIBLE = 255']
    for row in rows:
        packed=row['new'];day=datetime.date(1976+(packed>>9),1,1)+datetime.timedelta(days=(packed&511)-1)
        lines.append(f" {row['id_hex']}  {row['name']:<8}".ljust(70)+f'{day.month:2}/{day.day:2}/{day.year:04}')
    return path,plan,lines


class NativeListingChecks(unittest.TestCase):
    def test_floor_and_dated_rows(self):
        path,plan,lines=fixture();result=runner.check_listing(encoded(lines),path,plan)
        self.assertEqual(result['calendar_counts'],{'1976-01-01':1,'1989-12-16':1})
    def test_wrong_century_refuses(self):
        path,plan,lines=fixture();lines[-1]=lines[-1].replace('1989','2065')
        with self.assertRaises(ValueError):runner.check_listing(encoded(lines),path,plan)
    def test_wrong_filename_refuses(self):
        path,plan,lines=fixture();lines[0]='FILE MAP OF SYS300.S$COMGEN'
        with self.assertRaises(ValueError):runner.check_listing(encoded(lines),path,plan)
    def test_wrong_header_year_refuses(self):
        path,plan,lines=fixture();lines[1]=lines[1].replace('2026','1926')
        with self.assertRaises(ValueError):runner.check_listing(encoded(lines),path,plan)
    def test_missing_member_refuses(self):
        path,plan,lines=fixture()
        with self.assertRaises(ValueError):runner.check_listing(encoded(lines[:-1]),path,plan)
    def test_duplicate_member_refuses(self):
        path,plan,lines=fixture();lines.append(lines[-1])
        with self.assertRaises(ValueError):runner.check_listing(encoded(lines),path,plan)
    def test_wrong_name_refuses(self):
        path,plan,lines=fixture();lines[-1]=lines[-1].replace('COBOL','OTHER')
        with self.assertRaises(ValueError):runner.check_listing(encoded(lines),path,plan)
    def test_date_column_refuses(self):
        path,plan,lines=fixture();lines[-1]=lines[-1][:70]+'X'+lines[-1][70:]
        with self.assertRaises(ValueError):runner.check_listing(encoded(lines),path,plan)


class FieldSubmissionChecks(unittest.TestCase):
    def fake(self,drop_attempts=0,unclear=False):
        s=runner.VerifiedSession.__new__(runner.VerifiedSession)
        s.field_retries=0;s.observed='OLD';s.sends=[];s.records=[];s.attempt=0
        def send(data,delay=0):
            s.sends.append((data,delay))
            if data==b'\x1b[23~':
                s.attempt+=1
                if not unclear:s.observed=''
            elif data!=b'\r' and s.attempt>drop_attempts:s.observed+=data.decode()
        s.send=send;s.pump=lambda seconds:None;s.value=lambda label:s.observed
        s.record=lambda kind,data:s.records.append((kind,data))
        return s
    def test_exact_visible_echo_before_enter(self):
        s=self.fake();s.field('FIELD','>B35E')
        self.assertEqual(s.observed,'>B35E');self.assertEqual(sum(data==b'\r' for data,_ in s.sends),1)
        self.assertEqual(s.records[0][0],'verified_field');self.assertEqual(s.field_retries,0)
    def test_lost_input_is_cleared_and_retyped_before_one_enter(self):
        s=self.fake(drop_attempts=1);s.field('FIELD','ABC')
        self.assertEqual(s.observed,'ABC');self.assertEqual(s.field_retries,1)
        self.assertEqual(sum(data==b'\r' for data,_ in s.sends),1)
    def test_repeated_mismatch_never_enters(self):
        s=self.fake(drop_attempts=3)
        with self.assertRaises(RuntimeError):s.field('FIELD','ABC')
        self.assertEqual(sum(data==b'\r' for data,_ in s.sends),0)
    def test_uncleared_field_never_enters(self):
        s=self.fake(unclear=True)
        with patch.object(runner.time,'monotonic',side_effect=[0,4]):
            with self.assertRaises(RuntimeError):s.field('FIELD','ABC')
        self.assertEqual(sum(data==b'\r' for data,_ in s.sends),0)
    def test_empty_field_still_verified(self):
        s=self.fake();s.field('FIELD','');self.assertEqual(s.observed,'');self.assertEqual(s.records[0][1]['characters'],0)
    def test_width_and_ascii_refuse(self):
        for value in ('X'*48,'\u00e9'):
            s=self.fake()
            with self.assertRaises(RuntimeError):s.field('FIELD',value)
            self.assertEqual(s.sends,[])


class LedgerReadChecks(unittest.TestCase):
    def image(self,flags=0x428,count=7):
        fdr=bytearray(256)
        for pos,value in [(16,flags),(18,256),(20,256)]:fdr[pos:pos+2]=value.to_bytes(2,'big')
        return types.SimpleNamespace(root_file=lambda name:fdr,records=lambda name:[bytes([n])*256 for n in range(count)])
    def test_seven_records(self):self.assertEqual(len(runner.ledger_bytes(self.image())),1792)
    def test_source_requires_forced_write(self):
        with self.assertRaises(ValueError):runner.ledger_bytes(self.image(flags=0x420))
    def test_normal_copy_allowed(self):self.assertEqual(len(runner.ledger_bytes(self.image(flags=0x420),runner.COPY)),1792)
    def test_short_file_refused(self):
        with self.assertRaises(ValueError):runner.ledger_bytes(self.image(count=6))


if __name__=='__main__':unittest.main()
