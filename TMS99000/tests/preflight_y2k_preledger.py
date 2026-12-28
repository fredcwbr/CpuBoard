"""Exact STOP02 code-complete/pre-ledger policy; read-only, no old check replay.
Frederico Carlos Wilhelms; TI, Dave Pitts/original contributors;
Academia Co-scientist / Academia.edu, GPT-6.1 Sol, remote headless Linux.
"""
import ast
import hashlib
import json
import os
from pathlib import Path
import shutil
from preflight_y2k_recovery import OLD_PINS, REPORT_SHA, PARTIAL_SHA, STABLE
import dx10_recovered_y2k as r
from dx10_image import Image

CURRENT_SHA = '2e0da535b92d36ed489b0c9d6bea575aa34f0c43790b5b55f3864d0808c4d12d'
RECOVERY_DRIVER_SHA = 'c952eb0897915b01cbf94d753f16de2b41ab988d2f49fe9b26d61aa3301c4111'
RECOVERY_PINS = {
    'operations.jsonl':'578a35382a0d6ed2279828e1802daac86759e80e452ad3730641c26d98a444d2',
    'STOP.json':'396be6f81c387bd79478df3cc7ff5f3a6f68de8ca34b16aba55063b8983fbb46',
    'phase-02/session.cfg':'5ae391f020cc45a82bfa758907876033c31eb5b02b3d860ea25bd1075dade149',
    'phase-02/io.jsonl':'94b0938734d0278a2e5b6ed92439d256905df52bd5c151df05f9a003be655f5f'}
STATUS = 'EXACT_CODE_COMPLETE_PRELEDGER_CHECK_NOT_LAUNCH'
RESERVED = {'SYS300.'+n for n in ('E76R11','E76CP11','J11SEED','R11IMG','R11PRO','R11SDS','R11GEN')}


def need(ok, message):
    if not ok:raise RuntimeError(message)


def journal(data, count, *, pending_expected=None):
    previous='0'*64;events=[];pending=None;ack=[]
    for index,line in enumerate(data.splitlines(keepends=True)):
        e=json.loads(line)
        need(e['sequence']==index and e['previous_sha256']==previous,'Broken retained journal')
        previous=hashlib.sha256(line).hexdigest();events.append(e)
        if e['kind']=='operation_pending':
            need(pending is None,'Overlapping retained operation');pending=e['value']
        if e['kind']=='operation_acknowledged':
            need(pending is not None and pending==e['value']['operation'],'Unpaired retained ACK')
            ack.append(pending);pending=None
    need(len(events)==count and pending==pending_expected,'Wrong retained journal length/pending')
    return events,ack


def content(image, reader):
    streams,cat=r.libraries(image,reader)
    plan=r.date_profile(streams,reader,'original-1900')
    need(sum(v['count'] for v in plan.values())==238 and
         sum(len(v['edits']) for v in plan.values())==129,'Wrong complete-code date profile')
    need(not RESERVED.intersection(e['path'] for e in cat['entries']),'Migration filename occupied')
    return streams,plan


def recovery_proof(events, ack, stop, edits):
    need(len(ack)==23 and ack==[dict(kind='MPI',edit=e) for e in edits[1:]],'Wrong completed MPI plan')
    need(events[62]['kind']=='STOP' and events[62]['value']==stop and
         stop['phase']==2 and stop['new_mpi_acknowledged']==23 and
         stop['retained_prior_mpi']==1 and stop['mrf_acknowledged']==0 and stop['pending'] is None,
         'Wrong retained STOP02')
    need(events[63]['kind']=='operator_requested_normal_close_after_STOP' and
         events[63]['value']['pid']==stop['child_pid'],'Wrong retained close request')
    need(events[53]['kind']=='normal_host_closure' and events[53]['value']['returncode']==0 and
         events[56]['kind']=='all_four_code_streams_verified' and
         events[56]['value']==dict(new_mpi=23,prior_mpi=1,proga_sha256=r.CODED_PROGA),
         'Missing retained closed full-code proof')


def check(h,p,spool,bundle,*,quiet=None,runtime=None):
    quiet=quiet or h.idle;runtime=runtime or h.tools_and_ports
    need(os.getuid()==os.geteuid()==p['uid'],'Run as fred, never sudo Python')
    need(p['candidate']==p['candidate_dir']/'system.dsk' and p['candidate_dir'].parent==p['root'] and
         p['old_capture']==p['candidate_dir']/'maintenance-apply-01' and
         p['recovery_capture']==p['candidate_dir']/'maintenance-recovery-01' and
         p['capture']==p['candidate_dir']/'maintenance-continuation-01','Wrong continuation placement')
    dirs={k:h.directory(p[k],p['uid']) for k in
          ('root','candidate_dir','tools_dir','continuation_dir','old_capture','recovery_capture','recovery_dir')}
    need(not os.path.lexists(p['capture']),'Continuation capture exists; preserve/no replay')
    media=[p[k] for k in ('candidate','source','primary')];quiet(media)
    records={}
    def preserve(path,expected=None,sha=None):
        fp=h.fingerprint(path)
        if expected is not None:need(fp==expected,'Protected identity changed: '+str(path))
        if sha is not None:need(fp['sha256']==sha,'Protected content changed: '+str(path))
        if fp['path'] in records:need(records[fp['path']]==fp,'Repeated input changed')
        records[fp['path']]=fp;return fp
    old=p['old_capture'];rec=p['recovery_capture']
    old_names={*OLD_PINS,'phase-01','phase-01/candidate.dsk','phase-01/lp01.out'}
    rec_names={'intent.json','operations.jsonl','STOP.json'}|{
        f'phase-{i:02d}'+suffix for i in (1,2) for suffix in ('','/candidate.dsk','/lp01.out','/session.cfg','/io.jsonl')}
    need({str(x.relative_to(old)) for x in old.rglob('*')}==old_names,'Old capture tree changed')
    need({str(x.relative_to(rec)) for x in rec.rglob('*')}==rec_names,'Recovery capture tree changed')
    for cap,phases in ((old,(1,)),(rec,(1,2))):
        for phase in phases:h.directory(cap/f'phase-{phase:02d}',p['uid'])
    for name,sha in OLD_PINS.items():
        need(preserve(old/name,sha=sha)['mode']==0o600,'Old control mode changed')
    intent=h.load_json(old/'intent.json',OLD_PINS['intent.json']);before=intent['before']
    need(intent['status']=='PERSISTENT_CANDIDATE_ONLY_FORWARD_INTENT' and
         intent['planned_mpi']==24 and intent['planned_mrf']==242,'Wrong original intent')
    oldset={fp['path']:fp for fp in before['protected_records']}
    need(len(before['protected_records'])==len(oldset)==67,'Wrong original protected set')
    for fp in oldset.values():
        if fp['path']!=str(p['candidate']):preserve(fp['path'],fp)
    candidate=preserve(p['candidate'],sha=CURRENT_SHA)
    need(all(candidate[k]==before['candidate'][k] for k in STABLE) and
         (candidate['device'],candidate['inode'],candidate['bytes'],candidate['uid'],candidate['mode'],candidate['links'])==
         (64781,132167,238253328,1000,0o600,1) and
         candidate['mtime_ns']==candidate['ctime_ns']==1797560044667775163,'Candidate identity/shape/timestamps changed')
    source,primary=(records[str(p[k])] for k in ('source','primary'))
    need(source==before['source'] and primary==before['primary'] and
         source['sha256']==primary['sha256']==h.IMAGE_SHA and source['mode']==0o400 and primary['mode']==0o600 and
         len({(x['device'],x['inode']) for x in (source,primary,candidate)})==3,'Original media protection failed')
    prepared=h.load_json(p['prepare'],h.PREPARE_SHA);promoted=h.load_json(p['promotion'],h.PROMOTION_SHA)
    need(prepared['clone']==before['candidate'] and prepared['inputs']['source']==source and
         prepared['inputs']['primary']==primary and promoted['frozen']==source and promoted['source']==primary and
         len(promoted['preserved'])==44,'Wrong retained lineage')
    preserve(p['tools_dir']/'ALPHA-Y2K-MAINTENANCE-CHECK-01.json',sha=REPORT_SHA)
    oldstop=h.load_json(old/'STOP.json',OLD_PINS['STOP.json'])
    oldevents,oldack=journal((old/'operations.jsonl').read_bytes(),11,pending_expected=oldstop['pending'])
    need(len(oldack)==1 and oldack[0]['kind']=='MPI' and oldevents[9]['value']==oldstop and
         oldevents[9]['kind']=='STOP' and oldstop['phase']==1 and oldstop['mpi_acknowledged']==1 and
         oldstop['mrf_acknowledged']==0 and oldevents[10]['kind']=='operator_requested_normal_close_after_STOP',
         'Wrong original STOP01')
    for name,sha in RECOVERY_PINS.items():
        need(preserve(rec/name,sha=sha)['mode']==0o600,'Recovery control mode changed')
    events,ack=journal((rec/'operations.jsonl').read_bytes(),64)
    stop=h.load_json(rec/'STOP.json',RECOVERY_PINS['STOP.json'])
    reader=h.checked_bytes(p['reader'],p['reader_sha'])
    original=Image(p['source'],r.IMAGE_SHA);edits,_,_=r.code_plan(original)
    need(oldack==[dict(kind='MPI',edit=edits[0])] and oldstop['pending']==dict(kind='MPI',edit=edits[1]),
         'Wrong retained first/pending second MPI provenance')
    recovery_proof(events,ack,stop,edits)
    source_manifest=h.checked_bytes(p['recovery_dir']/'recover_dx10_y2k_stop01.py',RECOVERY_DRIVER_SHA)
    pins=ast.literal_eval(next(n.value for n in ast.parse(source_manifest).body if isinstance(n,ast.Assign)
         and any(isinstance(t,ast.Name) and t.id=='PINS' for t in n.targets)))
    need(len(pins)==14 and {x.name for x in p['recovery_dir'].iterdir()}==set(pins)|{'recover_dx10_y2k_stop01.py'},
         'Consumed recovery bundle tree changed')
    for name,sha in {**pins,'recover_dx10_y2k_stop01.py':RECOVERY_DRIVER_SHA}.items():
        fp=preserve(p['recovery_dir']/name,sha=sha);need(not fp['mode']&0o022,'Unsafe consumed source mode')
    # These two unuploaded controls are first-observed/preserved, not claimed
    # independently historically hash-pinned. They are never execution authority.
    for name in ('intent.json','phase-01/io.jsonl'):
        need(preserve(rec/name)['mode']==0o600,'Recovery capture protection changed')
    recovery_intent=json.loads((rec/'intent.json').read_bytes(),object_pairs_hook=h.pairs_unique)
    rb=recovery_intent['before']
    need(recovery_intent['status']=='EXPLICIT_STOP01_NATIVE_RECOVERY_NOT_AUTOMATIC_RESUME' and
         recovery_intent['retained_prior_mpi']==1 and recovery_intent['planned_new_mpi']==23 and
         recovery_intent['planned_new_mrf']==242 and recovery_intent['primary_use_approved'] is False and
         recovery_intent['no_automatic_resume_or_rollback'] is True and
         recovery_intent['operator_reviewed_host_day']=='2026-12-17','Wrong recovery intent')
    need(rb['candidate']==events[1]['value']['candidate'] and rb['candidate']['sha256']==PARTIAL_SHA and
         rb['source']==source and rb['primary']==primary and rb['async_spool_root']==before['async_spool_root'],
         'Recovery intent inconsistent with pinned provenance')
    # Preserve its full recorded set (incl. old targets and all consumed code).
    rbset={fp['path']:fp for fp in rb['protected_records']}
    need(len(rbset)==len(rb['protected_records']) and all(rbset.get(k)==v for k,v in oldset.items()
         if k!=str(p['candidate'])),'Recovery protection set lost original inputs')
    known=set(records)|{str(p['spool']/'SYS300-phase-01-__bmf3o8/lp01.out')}
    # Exclude newly-created recovery capture files: absent when intent was made.
    known={x for x in known if not x.startswith(str(rec)+'/')}
    need(set(rbset)==known,'Unexpected recovery protection inventory')
    for fp in rbset.values():
        if fp['path']!=str(p['candidate']):preserve(fp['path'],fp)
    launches=[events[i]['value'] for i in (1,57)]
    for phase,launch in zip((1,2),launches):
        preserve(rec/f'phase-{phase:02d}/session.cfg',launch['configuration'])
    for cap,phase,launch in [(old,1,oldevents[1]['value']),*[(rec,i,v) for i,v in zip((1,2),launches)]]:
        link=cap/f'phase-{phase:02d}/candidate.dsk'
        need(link.is_symlink() and os.readlink(link)==str(p['candidate']),'Retained disk link changed')
        printer=launch['printer'];target=Path(printer['target'])
        checked=spool.check_link(cap/f'phase-{phase:02d}/lp01.out',target,p['spool'],p['spool_device'],empty=False)
        need(all(checked['target_identity'][k]==printer['target_identity'][k] for k in
                 ('device','inode','uid','mode','links')),'Retained private spool replaced/reshaped')
        preserve(target)
    image=Image(p['candidate'],CURRENT_SHA);streams,plan=content(image,reader)
    for fp in bundle:preserve(fp['path'],fp)
    root=spool.check_root(p['spool'],p['spool_device'])
    need(root==before['async_spool_root'],'Async root identity/mount/flags changed')
    need(shutil.disk_usage(p['root']).free>=64*1024*1024,'Insufficient capture space; nothing purged')
    tools=runtime(p['ports']);quiet(media)
    need(not os.path.lexists(p['capture']),'Continuation capture appeared; no replay')
    need(all(h.directory(p[k],p['uid'])==v for k,v in dirs.items()),'Directory changed during check')
    need(all(h.fingerprint(fp['path'])==fp for fp in records.values()),'Protected input changed during check')
    return dict(status=STATUS,candidate=candidate,source=source,primary=primary,directories=dirs,protected_records=list(records.values()),
        executable=records[str(p['exe'])],rom=records[str(p['rom'])],async_spool_root=root,tools=tools,
        planned_mpi=0,retained_completed_mpi=24,planned_mrf=242,planned_native_operations=250,
        libraries={k:r.digest(v) for k,v in streams.items()},original_member_dates=238,date_groups=129,
        old_journal_sha256=OLD_PINS['operations.jsonl'],recovery_journal_sha256=RECOVERY_PINS['operations.jsonl'],
        first_observed_not_historically_hash_attested=['maintenance-recovery-01/intent.json','maintenance-recovery-01/phase-01/io.jsonl'])
