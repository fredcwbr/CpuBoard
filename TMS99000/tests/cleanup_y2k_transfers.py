#!/usr/bin/env python3
"""SYS300 Y2K closeout: preview first, verified final evidence backup, exact purge.

No simulator, guest command, kill, chmod, recursive rm, restore or cache flush.
Use only the reviewed, SHA-pinned manifest. Concurrent uncooperative changes
are not supported; Alpha apply requires privileged fuser audits and idle media.
"""
import argparse
import gzip
import hashlib
import json
import os
from pathlib import Path
import shutil
import stat
import subprocess
import sys
import tarfile

SCHEMA = 'SYS300-Y2K-FINAL-CLOSEOUT-1'
ALPHA_UID = 1000
BASE = 'TI990 regen/host-reference-pristine-SYS300/'
CANDIDATE = BASE + 'SYS300-checkpoint-Y2K/'
RUN = BASE + 'SYS300-checkpoint-post-Y2K-Migration-20261218/run-ready/'
TOOLS = 'projectPurge/SYS300-Y2K-tools/'
OUT = 'co-scientist-outputs/Y2K date-format correction handover/'
EXPERIMENT = 'co-scientist-outputs/Discuss - Build a full-sector DX10 installation-media experiment/'
CLOUD_UPLOADS = {'system.dsk', 'ALPHA-Y2K-MAINTENANCE-CHECK-01.json', 'COMMITTED.json',
 'COMPLETE.json', 'CONVERTED-BEFORE-COMMIT.json', 'PREPARE-INTENT.json', 'PREPARE-RECEIPT.json',
 'PREPARED.json', 'R11GEN.native-text', 'R11GEN.txt', 'R11IMG.native-text', 'R11IMG.txt',
 'R11PRO.native-text', 'R11PRO.txt', 'R11SDS.native-text', 'R11SDS.txt', 'STOP(1).json', 'STOP.json',
 'Y2K-PREPATCH-INVENTORY.json', 'intent(1).json', 'intent.json', 'io(1).jsonl', 'io.jsonl',
 'operations(1).jsonl', 'operations(2).jsonl', 'operations(3).jsonl', 'operations.jsonl',
 'session(1).cfg', 'session.cfg', 'stage17Result.txt', 'stage18.lst'}
RECEIPT_DIRS = {'cloud': OUT + 'SYS300-Y2K-FINAL-CLOSEOUT-cloud',
                'alpha': 'projectPurge/SYS300-Y2K-FINAL-CLOSEOUT-alpha'}
SPOOLS = {
 'SYS300-phase-01-__bmf3o8', 'SYS300-phase-01-uhp1w8_v',
 'SYS300-phase-02-wqe3k9kt', 'SYS300-phase-01-ahwpghr8',
 'SYS300-phase-02-u6y9rhma', 'SYS300-phase-03-mmn_n0_8',
 'SYS300-phase-04-kj8mvx9o', 'SYS300-run-ready-7vp6pbel',
}

class Refuse(RuntimeError):
    pass

def need(ok, why):
    if not ok:
        raise Refuse(why)

def canonical(obj):
    return json.dumps(obj, sort_keys=True, separators=(',', ':'), ensure_ascii=True).encode()

def sha(data):
    return hashlib.sha256(data).hexdigest()

def stream_hash(stream):
    h = hashlib.sha256()
    while True:
        b = stream.read(1048576)
        if not b: return h.hexdigest()
        h.update(b)

def fingerprint(s):
    return [s.st_dev, s.st_ino, s.st_uid, s.st_gid, s.st_mode,
            s.st_nlink, s.st_size, s.st_mtime_ns, s.st_ctime_ns]

def safe_path(root, relative, must_exist=True):
    rel = Path(relative)
    need(relative and not rel.is_absolute() and '..' not in rel.parts
         and str(rel) == relative.rstrip('/'), 'unsafe relative path: ' + relative)
    path = root / rel
    # Do not resolve the leaf: permitted capture symlinks are unlinked, never followed.
    need(root.resolve(strict=True) == root and path.parent.resolve(strict=must_exist) == path.parent,
         'aliased root/parent: ' + relative)
    return path

def eligible(mode, p):
    if mode == 'cloud':
        return ((p.startswith('uploads/') and p[len('uploads/'):] in CLOUD_UPLOADS) or
                p in {EXPERIMENT + name for name in ('Y2K-comparison.md', 'Y2K-comparison-evidence.json',
                                                       'HANDOVER-1-dual-century-native-corrections.md')} or
                p.startswith(EXPERIMENT + 'y2k-traces/') or
                (p.startswith(OUT) and '/' not in p[len(OUT):]
                 and not any(x in p[len(OUT):] for x in ('FINAL', 'Technical-Paper', 'Documentary', 'CLOSEOUT', 'Artifact-Register'))))
    if mode != 'alpha': return False
    if p == TOOLS + 'SYS300-Y2K-prepatch.dsk.gz': return False
    return (p.startswith((CANDIDATE, RUN, TOOLS)) or
            (p.startswith('projectPurge/SYS300-Y2K-') and '/' not in p[len('projectPurge/'):]
             and not any(x in p for x in ('FINAL', 'CLOSEOUT', 'Technical-Paper', 'Documentary'))) or
            (p.startswith('tmspool/') and len(Path(p).parts) == 3 and Path(p).parts[1] in SPOOLS))

def purge_metadata_warnings(path, identity, kind='FILE'):
    warnings = []
    for label, actual, expected in [('OWNER', identity[2], os.getuid()),
                                     ('GROUP', identity[3], os.getgid())]:
        if actual != expected:
            warnings.append({'code': 'PURGE_' + label + '_MISMATCH', 'path': path,
                             'actual': actual, 'expected': expected, 'kind': kind})
    if kind != 'LINK' and identity[4] & 0o020:
        warnings.append({'code': 'GROUP_WRITABLE_PURGE_' + kind, 'path': path,
                         'mode': oct(stat.S_IMODE(identity[4]))})
    return warnings

def protected_metadata_warnings(path, identity):
    warnings = purge_metadata_warnings(path, identity)
    for warning in warnings:
        warning['code'] = warning['code'].replace('PURGE', 'PROTECTED')
    if identity[4] & 0o002:
        warnings.append({'code': 'WORLD_WRITABLE_PROTECTED_FILE', 'path': path,
                         'mode': oct(stat.S_IMODE(identity[4]))})
    if identity[5] != 1:
        warnings.append({'code': 'PROTECTED_LINK_COUNT', 'path': path,
                         'actual': identity[5], 'expected': 1})
    return warnings

def inspect(root, row, purge=False):
    p = safe_path(root, row['path'])
    before = p.lstat()
    need(stat.S_ISREG(before.st_mode), 'unsafe regular file: ' + row['path'])
    if purge:
        need(before.st_nlink == 1, 'unsafe regular file: ' + row['path'])
        need(not before.st_mode & 0o002, 'world-writable purge file: ' + row['path'])
    fd = os.open(p, os.O_RDONLY | os.O_NOFOLLOW)
    with os.fdopen(fd, 'rb') as stream:
        need(fingerprint(os.fstat(stream.fileno())) == fingerprint(before), 'open identity changed')
        digest = stream_hash(stream)
        need(fingerprint(os.fstat(stream.fileno())) == fingerprint(before), 'file changed while hashing')
    need(fingerprint(p.lstat()) == fingerprint(before), 'path identity changed')
    need(digest == row['sha256'], 'hash mismatch: ' + row['path'])
    return {'path': row['path'], 'sha256': digest, 'identity': fingerprint(before)}

def load_manifest(path, expected):
    blob = Path(path).read_bytes()
    need(sha(blob) == expected, 'manifest SHA256 mismatch')
    m = json.loads(blob)
    need(m['schema'] == SCHEMA and m['host'] in ('cloud', 'alpha'), 'manifest schema/host')
    need(m['receipt_directory'] == RECEIPT_DIRS[m['host']], 'unexpected final receipt directory')
    targets = [r['path'] for r in m['purge']]
    keeps = [r['path'] for r in m['keep']]
    need(len(targets) == len(set(targets)) and len(keeps) == len(set(keeps)), 'duplicate path')
    need(not set(targets) & set(keeps), 'PRE/FINAL keep and purge overlap')
    need(all(eligible(m['host'], p) for p in targets), 'out-of-scope purge path')
    need(all(r['evidence'] in (True, False) for r in m['purge']), 'evidence policy')
    for tree in m['trees']:
        need(eligible(m['host'], tree + '/sentinel') and not tree.startswith('tmspool/spoolripper'),
             'out-of-scope tree')
    return m

def make_plan(root, m):
    root = Path(root).absolute()
    need(root.resolve(strict=True) == root and root.is_dir(), 'unsafe root')
    need(all(eligible(m['host'], r['path']) for r in m['purge']), 'scope rejected')
    targets, warnings = [], []
    for row in m['purge']:
        p = safe_path(root, row['path'], must_exist=False)
        if not os.path.lexists(p):
            warnings.append({'code': 'MISSING_PURGE_FILE', 'path': row['path'],
                             'evidence_not_archived': row['evidence']})
        else:
            target = inspect(root, row, purge=True)
            targets.append(target)
            warnings.extend(purge_metadata_warnings(row['path'], target['identity']))
    # Protected content must match SHA; its metadata only warns. Never unlink keeps.
    keeps = []
    for row in m['keep']:
        kept = inspect(root, row)
        keeps.append(kept)
        warnings.extend(protected_metadata_warnings(row['path'], kept['identity']))
    known = {r['path'] for r in m['purge'] + m['keep']}
    links, dirs = [], []
    for tree in m['trees']:
        top = safe_path(root, tree, must_exist=False)
        if not os.path.lexists(top):
            warnings.append({'code': 'MISSING_PURGE_TREE', 'path': tree})
            continue
        need(top.is_dir() and not top.is_symlink(), 'non-directory/aliased purge tree')
        for current, subdirs, files in os.walk(top, followlinks=False):
            directory = Path(current)
            need(directory.resolve() == directory, 'aliased directory')
            ds = directory.lstat()
            need(not ds.st_mode & 0o002, 'world-writable tree directory')
            relative_dir = str(directory.relative_to(root))
            warnings.extend(purge_metadata_warnings(relative_dir, fingerprint(ds), 'DIRECTORY'))
            dirs.append(relative_dir)
            for name in list(subdirs) + files:
                p = directory / name
                rel = str(p.relative_to(root))
                st = p.lstat()
                if stat.S_ISLNK(st.st_mode):
                    need(eligible(m['host'], rel) and rel not in known,
                         'unexpected/protected link')
                    warnings.extend(purge_metadata_warnings(rel, fingerprint(st), 'LINK'))
                    links.append({'path': rel, 'target': os.readlink(p), 'identity': fingerprint(st)})
                    if name in subdirs: subdirs.remove(name)
                elif stat.S_ISDIR(st.st_mode):
                    continue
                else:
                    need(stat.S_ISREG(st.st_mode) and rel in known, 'unlisted/nonregular tree entry: ' + rel)
    need(len(dirs) == len(set(dirs)), 'overlapping purge trees')
    plan = {'schema': SCHEMA, 'host': m['host'], 'root': str(root), 'manifest_sha256': sha(canonical(m)),
            'purge': targets, 'keep': keeps, 'links': sorted(links, key=lambda x:x['path']),
            'directories': sorted(dirs, key=lambda x:(-x.count('/'), x)),
            'warnings': sorted(warnings, key=canonical),
            'purge_bytes': sum(r['identity'][6] for r in targets),
            'evidence_bytes': sum(t['identity'][6] for t in targets
                                  if next(r['evidence'] for r in m['purge'] if r['path'] == t['path']))}
    return plan, sha(canonical(plan))

def sync_dir(path):
    fd = os.open(path, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW)
    try: os.fsync(fd)
    finally: os.close(fd)

def write_exclusive(path, obj):
    fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW, 0o600)
    with os.fdopen(fd, 'wb') as f:
        f.write(canonical(obj) + b'\n'); f.flush(); os.fsync(f.fileno())
    sync_dir(path.parent)

def holders(paths):
    need(shutil.which('sudo') and shutil.which('fuser'), 'sudo/fuser required')
    for offset in range(0, len(paths), 64):
        r = subprocess.run(['sudo', '-n', 'fuser', '-v', *[str(p) for p in paths[offset:offset+64]]],
                           capture_output=True, check=False, timeout=60)
        need(r.returncode == 1 and not r.stdout.strip() and not r.stderr.strip(),
             'holder audit busy/failed/diagnostic; status 1 alone is not idle evidence')

def mount_guard(root):
    for relative, expected in [('', '/dev/mapper/vgSDD-coSci'), ('tmspool', '/dev/mapper/vgSDD-tmspool')]:
        p = root / relative
        r = subprocess.run(['findmnt', '-n', '-o', 'SOURCE', '--target', str(p)],
                           capture_output=True, text=True, check=False, timeout=10)
        need(r.returncode == 0 and r.stdout.strip() == expected, 'mapped mount mismatch: ' + str(p))
    need(not os.statvfs(root / 'tmspool').f_flag & getattr(os, 'ST_SYNCHRONOUS', 16),
         'tmspool unexpectedly synchronous')

def apply_plan(root, m, plan, token, audit=holders):
    need(os.getuid() == os.geteuid() and os.getuid() != 0, 'ordinary owner only, not root')
    need(m['receipt_directory'] == RECEIPT_DIRS[m['host']], 'unexpected final receipt directory')
    fresh, fresh_token = make_plan(root, m)
    need(fresh == plan and fresh_token == token, 'confirmation/identity changed; preview again')
    root = Path(root)
    evidence_paths = {r['path'] for r in m['purge'] if r['evidence']}
    active_evidence = [r for r in plan['purge'] if r['path'] in evidence_paths]
    audit_paths = ([root/r['path'] for r in plan['purge'] + plan['keep']]
                   + [root/t for t in plan['directories']])
    if m['host'] == 'alpha':
        need(root == Path.home() / 'co-scientist-outputs' and os.getuid() == ALPHA_UID, 'Alpha root/account')
        mount_guard(root)
        audit(audit_paths)
    need(shutil.disk_usage(root).free > plan['evidence_bytes'] + 10485760, 'insufficient evidence-backup space')
    final = safe_path(root, m['receipt_directory'], must_exist=False)
    need(not os.path.lexists(final) and final.parent.is_dir(), 'closeout directory exists/parent missing; preserve and stop')
    os.mkdir(final, 0o700); sync_dir(final.parent)
    write_exclusive(final / 'PLAN.json', {'plan': plan, 'token': token, 'manifest': m})
    archive = final / 'FINAL-EVIDENCE.tar.gz'
    fd = os.open(archive, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW, 0o600)
    with os.fdopen(fd, 'wb') as raw:
        with gzip.GzipFile(filename='', mode='wb', fileobj=raw, mtime=0) as gz:
            with tarfile.open(fileobj=gz, mode='w|') as tar:
                for r in active_evidence:
                    p = safe_path(root, r['path'])
                    info = tarfile.TarInfo(r['path']); info.size = p.stat().st_size; info.mode = 0o600
                    with p.open('rb') as f: tar.addfile(info, f)
        raw.flush(); os.fsync(raw.fileno())
    expected = {r['path']:r['sha256'] for r in active_evidence}
    seen = {}
    with tarfile.open(archive, 'r:gz') as tar:
        for member in tar:
            need(member.isfile() and member.name in expected and member.name not in seen, 'unexpected backup member')
            with tar.extractfile(member) as f: seen[member.name] = stream_hash(f)
    need(seen == expected, 'final evidence archive readback failed; no purge performed')
    with archive.open('rb') as stream:
        archive_sha256 = stream_hash(stream)
    write_exclusive(final / 'PRESERVED.json', {'members': seen, 'links': plan['links'],
                    'warnings': plan['warnings'],
                    'archive_sha256': archive_sha256, 'bytes': archive.stat().st_size})
    fresh, fresh_token = make_plan(root, m)
    need(fresh == plan and fresh_token == token, 'inputs changed while backing up; no purge')
    if m['host'] == 'alpha':
        audit(audit_paths)
    journal = final / 'PURGE-JOURNAL.jsonl'
    fd = os.open(journal, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW, 0o600)
    removed, removed_dirs = [], []
    def event(obj):
        data = memoryview(canonical(obj) + b'\n')
        while data:
            n = os.write(fd, data); need(n > 0, 'short journal write'); data = data[n:]
        os.fsync(fd)
    try:
        sync_dir(final)
        for row in plan['purge']:
            need(inspect(root, row, purge=True) == row, 'final regular-file identity changed')
            p = safe_path(root, row['path'])
            event({'intent_unlink': row})
            p.unlink(); sync_dir(p.parent)
            removed.append(row['path']); event({'unlinked': row['path']})
        for row in plan['links']:
            p = safe_path(root, row['path'])
            need(fingerprint(p.lstat()) == row['identity'] and os.readlink(p) == row['target'], 'capture link changed')
            event({'intent_unlink_link': row})
            p.unlink(); sync_dir(p.parent)
            removed.append(row['path']); event({'unlinked_link': row['path']})
        for rel in plan['directories']:
            p = safe_path(root, rel, must_exist=False)
            # Keep a directory containing an explicitly retained PRE file. Never chmod or rmtree.
            if any(r['path'].startswith(rel + '/') for r in m['keep']): continue
            event({'intent_rmdir': rel})
            try:
                p.rmdir()
            except FileNotFoundError:
                # Storage-backed workspaces may already discard an emptied directory.
                # Only accept absence of this exact planned directory, after file purge.
                need(not os.path.lexists(p), 'rmdir failed but planned directory still exists')
                removed_dirs.append(rel); event({'already_absent_planned_directory': rel})
                continue
            sync_dir(p.parent)
            removed_dirs.append(rel); event({'removed_directory': rel})
        for row in plan['keep']:
            need(inspect(root, row) == row, 'protected PRE/FINAL/dependency changed')
        result = {'schema': SCHEMA, 'status': 'COMPLETE_WITH_WARNINGS' if plan['warnings'] else 'COMPLETE',
                  'warnings': plan['warnings'], 'removed_files_and_links': removed,
                  'removed_directories': removed_dirs, 'preserved_evidence_members': len(expected),
                  'purge_logical_bytes': plan['purge_bytes'], 'archive_bytes': archive.stat().st_size,
                  'no_guest_operations': True, 'protected_fingerprints_unchanged': True,
                  'receipt_directory': str(final.relative_to(root))}
        write_exclusive(final / 'COMPLETE.json', result)
        return result
    finally:
        os.close(fd)

def main(argv=None):
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--manifest', required=True)
    p.add_argument('--manifest-sha256', required=True)
    p.add_argument('--root', required=True)
    p.add_argument('--apply', metavar='PREVIEW_PLAN_SHA256')
    a = p.parse_args(argv)
    m = load_manifest(a.manifest, a.manifest_sha256)
    root = Path(a.root).absolute()
    if m['host'] == 'alpha':
        need(root == Path.home()/'co-scientist-outputs' and os.getuid() == ALPHA_UID, 'reviewed Alpha root/account only')
        mount_guard(root)
    plan, token = make_plan(root, m)
    for warning in plan['warnings']:
        print('WARNING: ' + json.dumps(warning, sort_keys=True), file=sys.stderr)
    result = ({'preview_only': True, 'no_files_removed': True, 'plan_sha256': token, 'plan': plan}
              if a.apply is None else apply_plan(root, m, plan, a.apply))
    print(json.dumps(result, indent=2, sort_keys=True))

if __name__ == '__main__':
    try: main()
    except (Refuse, OSError, ValueError, KeyError, subprocess.SubprocessError, tarfile.TarError) as error:
        print('REFUSE: ' + str(error), file=sys.stderr); sys.exit(2)
