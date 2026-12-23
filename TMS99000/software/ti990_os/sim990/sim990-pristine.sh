#!/usr/bin/env bash
# Reusable SYS300 launcher v1.2: shared main-runtime capture + lprip; no autoboot.
# Frederico Carlos Wilhelms; Academia Co-scientist / Academia.edu, GPT-6.1 Sol.
# Prepared/tested on remote headless Linux, 2026-12-23. No Alpha execution.
# Existing TI, Dave Pitts, and original contributor credits/notices unchanged.
set -euo pipefail

usage() {
  printf '%s\n' \
    'Usage: bash sim990-pristine.sh [--launch|--check|--history|--help]' \
    'No argument: start lprip, then the recorded main-primary monitor; never autoboot.' \
    '--check: check the existing guard and collector prerequisites; start neither.' \
    '--history: show CURRENT-BASELINE.json and its prior_baseline_record chain.' \
    'Runtime is always ~/co-scientist-outputs/TI990 regen/host-reference-pristine-SYS300.' \
    'Per-session start/stop/end records and before/after fingerprints; no restore or purge.'
}
stop() { printf 'STOP: %s\n' "$*" >&2; exit 1; }
[[ $# -le 1 ]] || { usage >&2; exit 2; }
action="${1:---launch}"
case "$action" in
  --help|-h) usage; exit 0 ;;
  --launch|--check|--history) ;;
  *) usage >&2; exit 2 ;;
esac

: "${HOME:?HOME must identify the operator home directory}"
runtime="$HOME/co-scientist-outputs/TI990 regen/host-reference-pristine-SYS300"
helper="$HOME/co-scientist-outputs/LP01-F1 closure and printer pace handover/LP01-restart-isolated-spool.py"
readonly helper_sha256='26b48ca34ed97c4a4a737cd7e5762ef77e6faf79418ce008b908a334881f5ccb'
command -v python3 >/dev/null || stop 'python3 is required; nothing installed automatically.'

# Read data only. In particular, never source JSON, follow its disk path to a
# snapshot, compare the working disk with its historical hash, or rewrite it.
# The heredoc belongs only to this metadata child; the later exec retains the
# original terminal stdin/stdout for the interactive guarded helper.
python3 -I -B - "$runtime" "$action" <<'PY'
import json
import stat
import sys
from pathlib import Path

root = Path(sys.argv[1])
action = sys.argv[2]
maximum = 1024 * 1024

def stop(message):
    raise ValueError(message)

def load(path):
    path = path.resolve(strict=True)
    if not path.is_relative_to(root.resolve(strict=True)):
        stop('historical record resolves outside the primary directory: ' + str(path))
    if not stat.S_ISREG(path.stat().st_mode):
        stop('baseline record is not a regular file: ' + str(path))
    with path.open('rb') as stream:
        data = stream.read(maximum + 1)
    if len(data) > maximum:
        stop('baseline record exceeds 1 MiB: ' + str(path))
    record = json.loads(data)
    if not isinstance(record, dict):
        stop('baseline record must be a JSON object: ' + str(path))
    return path, record

def show(label, value):
    # Escape any control characters in metadata rather than emitting them.
    print(label + ': ' + json.dumps(value, ensure_ascii=True))

def summary(path, record):
    primary = record.get('primary', {})
    if not isinstance(primary, dict):
        stop('primary metadata must be a JSON object: ' + str(path))
    show('Record', str(path))
    show('Recorded UTC', record.get('utc', 'not recorded'))
    show('Recorded status', record.get('status', 'not recorded'))
    show('Historical primary SHA-256 (not a launch equality gate)',
         primary.get('sha256', 'not recorded'))

try:
    head, current = load(root / 'CURRENT-BASELINE.json')
    print('Runtime: ' + str(root))
    print('Working disk: ' + str(root / 'system.dsk'))
    print('Selection: current main working primary; never a frozen/history disk.')
    if action == '--history':
        entries, seen = [], set()
        path, record = head, current
        for _ in range(128):
            if path in seen:
                stop('cycle in prior_baseline_record history')
            seen.add(path)
            entries.append((path, record))
            prior = record.get('prior_baseline_record')
            if prior is None or prior == '':
                break
            if not isinstance(prior, str):
                stop('prior_baseline_record must be a path string')
            prior = Path(prior).expanduser()
            path, record = load(prior if prior.is_absolute() else path.parent / prior)
        else:
            stop('history exceeds 128 records')
        print('History: oldest to current, following explicit links (not mtime sorting).')
        for path, record in reversed(entries):
            print('\n' + ('CURRENT / DEFAULT' if path == head else 'HISTORICAL / NOT LAUNCHED'))
            summary(path, record)
    else:
        summary(head, current)
        print('Historical hashes describe promotion; normal use may change system.dsk.')
        protocol = current.get('lp01_wire_protocol')
        if current.get('lp01_option_a_enabled') is True and protocol == 'lp01-framed-eoj/1':
            print('LP01: Option A recorded; coordinated startup uses --native-mode framed-eoj.')
        elif current.get('lp01_option_a_enabled') is False:
            print('LP01: Option A recorded disabled; use the reviewed plain collector profile.')
        else:
            print('LP01: protocol not identified by this record; verify before collecting/printing.')
        print('Coordinated launch starts a fresh owned collector; --check/history starts neither process.')
        print('No boot key, image name, or guest command is sent.')
        startup = current.get('startup', {})
        if isinstance(startup, dict) and startup.get('launch_readiness_not_asserted') is True:
            print('Promotion excluded startup acceptance; the guarded preflight must still pass.')
except (OSError, ValueError, TypeError, RecursionError) as exc:
    print('STOP: baseline metadata/history: ' + str(exc), file=sys.stderr)
    sys.exit(1)
PY

[[ "$action" != --history ]] || exit 0
command -v sha256sum >/dev/null || stop 'sha256sum is required.'
[[ -f "$helper" && ! -L "$helper" ]] || stop 'reviewed restart helper missing or symlinked; no substitute.'
printf '%s  %s\n' "$helper_sha256" "$helper" | sha256sum --check --status - \
  || stop 'reviewed helper hash differs; no automatic repinning or direct-launch fallback.'
runner="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd -P)/session_runner.py"
[[ -f "$runner" && ! -L "$runner" ]] || stop 'keep session_runner.py beside this Bash entry point.'
cd -- "$runtime"
args=()
[[ "$action" != --check ]] || args=(--check)
# The coordinator uses the reviewed refactored helper and shared runtime capture,
# starts only its own lprip, and records current (not historical) fingerprints.
exec python3 -I -B "$runner" "${args[@]}"
