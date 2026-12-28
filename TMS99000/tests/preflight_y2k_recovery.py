"""Fixed STOP01 recovery preflight; no launch/write/override/old-check replay.
Uses only hash-pinned stage14 primitives; accepts exactly the independently
reviewed 3607492b one-edit transition, never changes the old h.check guards.
Frederico Carlos Wilhelms;TI,Dave Pitts/original contributors;
Academia Co-scientist/Academia.edu,GPT-6.1 Sol,remote headless Linux.
"""
import hashlib
import json
import os
from pathlib import Path
import shutil

PARTIAL_SHA='3607492bd66c1a4ea3057ec110e58b56fc23a8851a640eb050f463a0f95d0456'
OLD_PINS={'intent.json':'027a31c1a218bde477ff8d4ac01c87731116059c847dba6639a505c79c57cb2f',
 'operations.jsonl':'1c175fe4d3894444c2f18148c6a423834377e08a116a2d2cd7ed2f738e71e7e4',
 'STOP.json':'f866ddc67cdcd57f59763ce2e9f2c5c0b466daf9140efbefbec632bcd7000888',
 'phase-01/session.cfg':'8ca9405b5212b011c2c72f2f85960e64c1af9b2e694432623a644ca8cd55481c',
 'phase-01/io.jsonl':'5360b5b0018d6959c1ed6c6660a205257196b35101f492cc403437ac6bb5dc38'}
REPORT_SHA='d4184d87a37498584aa3fa5ad642acbe02ac5922c180e3671f120ae15ec3ca41'
STABLE=('path','bytes','device','inode','uid','mode','links')


def need(ok,message):
    if not ok:raise RuntimeError(message)


def check(h,p,spool,bundle,*,quiet=None,runtime=None):
    quiet=quiet or h.idle;runtime=runtime or h.tools_and_ports
    need(os.getuid()==os.geteuid()==p['uid'],'Run as fred,never sudo Python')
    directories={key:h.directory(p[key],p['uid']) for key in ('root','candidate_dir','tools_dir','recovery_dir','stopped_capture')}
    need(p['candidate_dir'].parent==p['root'] and p['candidate']==p['candidate_dir']/'system.dsk','Wrong recovery placement')
    need(p['capture']==p['candidate_dir']/'maintenance-recovery-01' and not os.path.lexists(p['capture']),
         'Recovery capture exists/incorrect; preserve and STOP,no replay')
    media=[p[k] for k in ('candidate','source','primary')];quiet(media)
    records={}
    def preserve(path,expected=None,sha=None):
        fp=h.fingerprint(path)
        if expected is not None:need(fp==expected,'Protected identity changed: '+str(path))
        if sha is not None:need(fp['sha256']==sha,'Protected content changed: '+str(path))
        if fp['path'] in records:need(records[fp['path']]==fp,'Inconsistent repeated input')
        records[fp['path']]=fp;return fp
    old=p['stopped_capture'];old_records={}
    expected_paths={*OLD_PINS,'phase-01','phase-01/candidate.dsk','phase-01/lp01.out'}
    need({str(x.relative_to(old)) for x in old.rglob('*')}==expected_paths,'Old capture tree differs; preserve/review')
    h.directory(old/'phase-01',p['uid'])
    for name,sha in OLD_PINS.items():
        old_records[name]=preserve(old/name,sha=sha)
        need(old_records[name]['mode']==0o600,'Old capture protection changed')
    intent=h.load_json(old/'intent.json',OLD_PINS['intent.json']);before=intent['before']
    need(intent['status']=='PERSISTENT_CANDIDATE_ONLY_FORWARD_INTENT' and intent['planned_mpi']==24 and intent['planned_mrf']==242,
         'Wrong stopped intent')
    need(len(before['protected_records'])==67 and len({x['path'] for x in before['protected_records']})==67,
         'Wrong stopped protection set')
    previous=before['candidate']
    need(previous['path']==str(p['candidate']) and previous['sha256']==h.IMAGE_SHA,'Wrong original candidate provenance')
    # Preserve ALL old 67 identities except the one reviewed disk transition.
    for fp in before['protected_records']:
        if fp['path']!=str(p['candidate']):preserve(fp['path'],fp)
    candidate=preserve(p['candidate'],sha=PARTIAL_SHA)
    need(all(candidate[k]==previous[k] for k in STABLE),'Candidate identity/shape changed,not reviewed transition')
    need(candidate['mode']==0o600 and candidate['bytes']==p['size'],'Wrong partial disk protection/size')
    source,primary=(records[str(p[k])] for k in ('source','primary'))
    need(source==before['source'] and primary==before['primary'] and source['sha256']==primary['sha256']==h.IMAGE_SHA,
         'Frozen/primary protection failed')
    need(source['mode']==0o400 and primary['mode']==0o600 and
         len({(x['device'],x['inode']) for x in (source,primary,candidate)})==3,'Media independence/protection failed')
    prepared=h.load_json(p['prepare'],h.PREPARE_SHA);promoted=h.load_json(p['promotion'],h.PROMOTION_SHA)
    need(prepared['clone']==previous and prepared['inputs']['source']==source and prepared['inputs']['primary']==primary and
         promoted['frozen']==source and promoted['source']==primary and len(promoted['preserved'])==44,'Wrong retained lineage')
    preserve(p['tools_dir']/'ALPHA-Y2K-MAINTENANCE-CHECK-01.json',sha=REPORT_SHA)
    stop=h.load_json(old/'STOP.json',OLD_PINS['STOP.json'])
    events=[];previous_hash='0'*64
    for index,line in enumerate((old/'operations.jsonl').read_bytes().splitlines(keepends=True)):
        event=json.loads(line,object_pairs_hook=h.pairs_unique)
        need(event['sequence']==index and event['previous_sha256']==previous_hash,'Broken old journal')
        previous_hash=hashlib.sha256(line).hexdigest();events.append(event)
    need(len(events)==11 and events[9]['kind']=='STOP' and events[9]['value']==stop and
         events[10]['kind']=='operator_requested_normal_close_after_STOP' and stop['phase']==1 and
         stop['mpi_acknowledged']==1 and stop['mrf_acknowledged']==0,'Wrong STOP/closure provenance')
    need(events[1]['value']['candidate']==before['candidate'],'Wrong launched candidate')
    # Old links are preserved,never followed as another writable attachment.
    link=old/'phase-01/candidate.dsk'
    need(link.is_symlink() and os.readlink(link)==str(p['candidate']),'Old disk link changed')
    printer=events[1]['value']['printer'];target=Path(printer['target'])
    need(target==p['spool']/'SYS300-phase-01-__bmf3o8/lp01.out','Wrong old private printer target')
    checked=spool.check_link(old/'phase-01/lp01.out',target,p['spool'],p['spool_device'],empty=False)
    need(all(checked['target_identity'][k]==printer['target_identity'][k] for k in ('device','inode','uid','mode','links')),
         'Old private printer replaced/reshaped')
    preserve(target)
    for fp in bundle:preserve(fp['path'],fp)
    root=spool.check_root(p['spool'],p['spool_device']);need(root==before['async_spool_root'],'Async root identity/policy changed')
    need(shutil.disk_usage(p['root']).free>=64*1024*1024,'Capture space insufficient;nothing purged')
    tools=runtime(p['ports']);quiet(media)
    need(not os.path.lexists(p['capture']),'Recovery capture appeared')
    need(all(h.directory(p[k],p['uid'])==fp for k,fp in directories.items()),'Directory identity/policy changed')
    need(all(h.fingerprint(fp['path'])==fp for fp in records.values()),'Input changed during recovery checks')
    return dict(status='EXACT_STOP01_ONE_EDIT_RECOVERY_CHECK_NOT_LAUNCH',candidate=candidate,source=source,primary=primary,
        protected_records=list(records.values()),executable=records[str(p['exe'])],rom=records[str(p['rom'])],
        async_spool_root=root,tools=tools,old_journal_sha256=OLD_PINS['operations.jsonl'],
        retained_previous_mpi=1,remaining_mpi=23,planned_mrf=242,old_pending_resolved_by_exact_uploaded_state=True)
