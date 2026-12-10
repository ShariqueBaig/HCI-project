#!/usr/bin/env python3
"""Stamp ready-to-run AuraUI distribution packages for Study 1 (N = 36).

The app is now within-subjects: condition (C1/C2/C3) and time pressure belong
to each *block*, not to an installed exe. Stamping therefore just prepares a
folder per participant code; ``backend/study_design.py`` decides the schedule
when the facilitator starts a block in the Study tab.

    python tools/stamp_exe.py                                  # interactive
    python tools/stamp_exe.py --range P01-P36 --with-secrets    # one package each
    python tools/stamp_exe.py --range P01-P12 --update          # refresh exe only

Produces, per participant:

    dist/AuraUI_P01/
        AuraUI.exe                 (copy of the master build)
        aura_defaults.json
        lab_salt.txt               (shared lab salt -> joinable pseudonyms)
        secrets.json               (only with --with-secrets)
        firebase_config.json       (only with --with-secrets)
        settings.json              (pre-filled participant_code)
        data/
            consent.json           (consent pre-granted at the current version)

Stamping per code is optional: one master exe per station works too, because the
participant code is entered in the Study tab. ``--legacy-condition`` keeps the
old Study 0 behaviour of baking one condition into settings.json.
"""
import argparse
import hashlib
import json
import os
import re
import secrets
import shutil
import subprocess
import sys
import time

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
# Run from tools/, so the project root must be importable for backend.* modules.
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)
DIST = os.path.join(ROOT, 'dist')
MASTER_EXE = os.path.join(DIST, 'AuraUI.exe')
DEFAULTS_JSON = os.path.join(ROOT, 'aura_defaults.json')
SALT_FILE = os.path.join(ROOT, 'lab_salt.txt')
SECRETS_JSON = os.path.join(ROOT, 'secrets.json')
FIREBASE_JSON = os.path.join(ROOT, 'firebase_config.json')
BUILD_INFO = os.path.join(DIST, 'build_info.json')

# Same defaults as run.py. study_condition is deliberately absent: the block
# protocol sets it for every block from the pre-registered schedule.
APP_DEFAULTS = {
    'cov_weight':   0.65,
    'error_weight': 0.35,
    'smoothing':    0.18,
    'sensitivity':  1.0,
    'decay_speed':  1.0,
    'bright_calm':  80,
    'bright_mild':  65,
    'bright_elev':  50,
    'vol_calm':     70,
    'vol_mild':     55,
    'vol_elev':     35,
    'temp_calm':    6500,
    'temp_mild':    5000,
    'temp_elev':    3500,
    'baseline_cov': 0.0,
    'baseline_err': 0.0,
    'is_calibrated': 0,
    'ambient_enabled': False,
    'participant_code': '',
}


def ok(msg):   print('  [ok]   ' + msg)
def warn(msg): print('  [warn] ' + msg)
def bad(msg):  print('  [FAIL] ' + msg)


def parse_range(spec):
    m = re.match(r'^([A-Za-z]*)(\d+)\s*-\s*([A-Za-z]*)(\d+)$', spec.strip())
    if not m:
        raise ValueError('invalid range: {} (expected e.g. P01-P36)'.format(spec))
    prefix = m.group(1) or m.group(3)
    start, end = int(m.group(2)), int(m.group(4))
    width = max(len(m.group(2)), len(m.group(4)))
    if start > end:
        raise ValueError('range start ({}) > end ({})'.format(start, end))
    return ['{}{}'.format(prefix, str(i).zfill(width)) for i in range(start, end + 1)]


def parse_participant_input(raw):
    raw = (raw or '').strip()
    if not raw:
        return []
    if re.match(r'^[A-Za-z]*\d+\s*-\s*[A-Za-z]*\d+$', raw):
        return parse_range(raw)
    return [p.strip().upper() for p in re.split(r'[\s,;]+', raw) if p.strip()]


def existing_participant_folders():
    if not os.path.isdir(DIST):
        return []
    return [n[len('AuraUI_'):] for n in sorted(os.listdir(DIST))
            if os.path.isdir(os.path.join(DIST, n)) and n.startswith('AuraUI_')]


def pseudonym(code, salt):
    return hashlib.sha256((salt + code.strip().upper()).encode()).hexdigest()[:16]


def ensure_salt(salt_path):
    if os.path.isfile(salt_path):
        with open(salt_path, encoding='utf-8') as f:
            salt = f.read().strip()
        if salt:
            return salt
    salt = secrets.token_hex(32)
    os.makedirs(os.path.dirname(salt_path) or '.', exist_ok=True)
    with open(salt_path, 'w', encoding='utf-8') as f:
        f.write(salt)
    ok('generated new lab salt: {}'.format(salt_path))
    return salt


def consent_version():
    try:
        from backend import research
        return research.CONSENT_VERSION
    except Exception:
        return '5.0'


def plan_for(code):
    """The pre-registered plan for a code, or None when it is not a Study 1 code."""
    try:
        from backend import study_design
    except Exception as exc:  # pragma: no cover - packaging environment problem
        print('  [FAIL] cannot import backend.study_design: {}'.format(exc))
        raise SystemExit(1)
    try:
        return study_design.plan_for(code)
    except ValueError:
        return None


def schedule_line(plan):
    blocks = '  '.join('{}{}/{}'.format(b['block_id'], b['condition'][:3], b['pressure'][:4])
                       for b in plan['blocks'])
    return '{} · {} · Form {} | {}'.format(plan['code'], plan['order_row'], plan['form'], blocks)


def build_stamp():
    try:
        with open(BUILD_INFO, encoding='utf-8') as f:
            return json.load(f)
    except Exception:
        return None


def stamp_participant(code, condition, salt, master_exe, defaults_json, update=False,
                      with_secrets=False):
    folder_name = 'AuraUI_{}'.format(code.upper())
    folder = os.path.join(DIST, folder_name)
    data_dir = os.path.join(folder, 'data')
    is_update = os.path.isdir(folder)
    os.makedirs(data_dir, exist_ok=True)

    dest_exe = os.path.join(folder, 'AuraUI.exe')
    if not is_update or update or not os.path.isfile(dest_exe):
        shutil.copy2(master_exe, dest_exe)

    if defaults_json and os.path.isfile(defaults_json):
        shutil.copy2(defaults_json, os.path.join(folder, 'aura_defaults.json'))

    with open(os.path.join(folder, 'lab_salt.txt'), 'w', encoding='utf-8') as f:
        f.write(salt)
    with open(os.path.join(data_dir, '.salt'), 'w', encoding='utf-8') as f:
        f.write(salt)

    settings_path = os.path.join(folder, 'settings.json')
    settings = dict(APP_DEFAULTS)
    if is_update and os.path.isfile(settings_path):
        try:
            with open(settings_path, encoding='utf-8') as f:
                existing = json.load(f)
            for key in ('baseline_cov', 'baseline_err', 'is_calibrated',
                        'cov_weight', 'error_weight', 'smoothing',
                        'sensitivity', 'decay_speed',
                        'camera_calibrated', 'camera_baseline_valence',
                        'camera_baseline_arousal', 'camera_baseline_attention'):
                if key in existing:
                    settings[key] = existing[key]
        except Exception:
            pass
    settings['participant_code'] = code.upper()
    if condition:
        settings['study_condition'] = condition
    with open(settings_path, 'w', encoding='utf-8') as f:
        json.dump(settings, f, indent=2)

    consent_path = os.path.join(data_dir, 'consent.json')
    if not os.path.isfile(consent_path) or update:
        with open(consent_path, 'w', encoding='utf-8') as f:
            json.dump({
                'granted': True,
                'granted_at': time.strftime('%Y-%m-%dT%H:%M:%S%z'),
                'pseudonym': pseudonym(code, salt),
                'version': consent_version(),
                'store_queries': True,
                'note': 'pre-registered by stamp_exe.py',
            }, f, indent=2)

    if with_secrets:
        for src, name in ((SECRETS_JSON, 'secrets.json'), (FIREBASE_JSON, 'firebase_config.json')):
            if os.path.isfile(src):
                shutil.copy2(src, os.path.join(folder, name))
            else:
                warn('{} missing at the project root - {} not copied'.format(name, name))

    return folder_name, ('updated' if is_update else 'created'), pseudonym(code, salt)


def write_docs():
    quick = """# Aura UI — Study 1 station quick start

1. Copy this whole folder to the station (USB is fine). One folder per station is
   enough: open AuraUI.exe, then in the **Study** tab type the participant code
   (P01…P36) the participant was allocated.
2. First run only: give consent in the Setup wizard (pre-granted in stamped
   packages), run the 30-second typing calibration, then **Camera check →
   Start camera check → Finish** (skippable, but face telemetry needs it).
3. In **Study**, the plan table shows the pre-registered R1–R6 schedule for that
   code: the next block is unlocked, later blocks are locked.
4. Click **Start B1** (or the highlighted block) — this applies condition, time
   pressure, task, isolate-search, the pinned model and yoked sync, and starts
   recording, all in one step.
5. Click **Start task**, let the participant search and answer, then **End block
   & continue**. SUS is asked automatically at B2, B4 and B6.
6. Show the participant the **report card** (what Aura sensed vs what they
   reported) and let them answer *Did Aura read you right?*.
7. Wrong session or withdrawal? **Study → Sessions → Delete**, type DELETE.

Do not open Lab Console during a blinded block. Everything else is automatic.
"""
    trouble = """# Aura UI — station troubleshooting

**Camera says unavailable / "no face"** — the exe bundles the camera stack and
the ONNX models. Check Windows camera privacy settings, close other apps using
the camera, and re-run **Camera check**. `python tools/lab_setup.py check`
prints model paths and camera readiness.

**Block button says "Start B… first"** — the schedule is enforced on purpose:
blocks must run in order. Use the highlighted block in Study.

**"No C2 trace found to replay"** — C3 yoked blocks replay a real C2 session.
The Study 1 schedule places each participant's C3 blocks after their own C2
blocks. Complete at least one search in C2, then retry the C3 block.

**"Consent on file belongs to a different participant code"** — re-run Setup and
give consent for this code, or start the correct code's package.

**SUS required** — blocks B2, B4 and B6 close an interface arm; submit the SUS
questionnaire before ending the block.

**Session missing from exports** — end the block with **End block & continue**
(the wrap-up ratings finalize it). Incomplete sessions are excluded by default.

**Nothing syncs to the database** — run `python tools/lab_setup.py sync-status`
or `python -m backend.firebase_sync --check`; without firebase_config.json each
station keeps data locally only.
"""
    os.makedirs(DIST, exist_ok=True)
    with open(os.path.join(DIST, 'QUICK_START.md'), 'w', encoding='utf-8') as f:
        f.write(quick)
    with open(os.path.join(DIST, 'TROUBLESHOOTING.md'), 'w', encoding='utf-8') as f:
        f.write(trouble)
    check_bat_src = os.path.join(ROOT, 'tools', 'requirements_check.bat')
    check_bat_dst = os.path.join(DIST, 'requirements_check.bat')
    if os.path.isfile(check_bat_src):
        shutil.copy2(check_bat_src, check_bat_dst)


def run_stamp(codes, condition_mode, salt_path, master_exe, update=False, with_secrets=False):
    if not os.path.isfile(master_exe):
        bad('master exe not found: {}'.format(master_exe))
        print('     Build it first:  python build_exe.py')
        return 1

    print()
    print('=' * 66)
    print('  Aura UI — Stamp Study 1 distribution packages')
    print('=' * 66)
    print('  master exe   : {} ({:.1f} MB)'.format(master_exe, os.path.getsize(master_exe) / 1e6))
    print('  participants : {} ({})'.format(len(codes), ', '.join(codes)))
    print('  mode         : {}'.format('update' if update else 'create'))
    print('  secrets      : {}'.format('copied into each package' if with_secrets else 'not copied'))

    info = build_stamp()
    if info:
        print('  build stamp  : {} · {} model(s) · sha256 {}…'.format(
            info.get('built_at'), len(info.get('models') or []), (info.get('sha256') or '')[:12]))
        if not info.get('vision_bundled'):
            warn('this exe was built WITHOUT the camera stack — rebuild with build_exe.py')

    salt = ensure_salt(salt_path)
    print('  salt         : {} ({}…)'.format(salt_path, salt[:12]))

    if condition_mode == 'counterbalance':
        conditions = ['intervention' if i % 2 == 0 else 'control' for i in range(len(codes))]
        print('  condition    : LEGACY counterbalanced (Study 0 only)')
    elif condition_mode:
        conditions = [condition_mode] * len(codes)
        print('  condition    : LEGACY fixed {} (Study 0 only)'.format(condition_mode))
    else:
        conditions = [None] * len(codes)
        print('  condition    : per block, from backend/study_design.py')

    defaults = DEFAULTS_JSON if os.path.isfile(DEFAULTS_JSON) else None
    if not defaults:
        warn('aura_defaults.json not found — packages will use built-in defaults')

    print()
    results = []
    for code, cond in zip(codes, conditions):
        plan = plan_for(code)
        if plan is None and not condition_mode:
            warn('{:<4s} is not a Study 1 code (P01–P36) — skipped'.format(code))
            continue
        folder_name, action, pseudo = stamp_participant(
            code, cond, salt, master_exe, defaults, update=update, with_secrets=with_secrets)
        ok('{:14s} {:8s} pseudo={}'.format(folder_name, action, pseudo))
        if plan:
            print('        ' + schedule_line(plan))
        results.append((folder_name, action))

    if update:
        for name, _action in results:
            packaged = os.path.join(DIST, name, 'AuraUI.exe')
            if os.path.isfile(packaged) and os.path.getmtime(packaged) < os.path.getmtime(master_exe):
                warn('{} carries an older exe than the master build'.format(name))

    write_docs()
    print()
    print('  {} folder(s) created/updated.'.format(len(results)))
    print('  Next: copy one folder (or just the master exe) per station, then open')
    print('        the Study tab and enter the participant code.')
    return 0


def show_status():
    print()
    print('  Current dist/ status:')
    if os.path.isfile(MASTER_EXE):
        print('    Master EXE : {} ({:.1f} MB)'.format(MASTER_EXE, os.path.getsize(MASTER_EXE) / 1e6))
    else:
        print('    Master EXE : NOT BUILT (run: python build_exe.py)')
    info = build_stamp()
    if info:
        print('    Build      : {} · models: {}'.format(
            info.get('built_at'), ', '.join(info.get('models') or []) or 'none'))
    print('    Secrets    : {} / {}'.format(
        'secrets.json OK' if os.path.isfile(SECRETS_JSON) else 'secrets.json MISSING',
        'firebase OK' if os.path.isfile(FIREBASE_JSON) else 'firebase MISSING'))
    print('    Lab salt   : {}'.format('set' if os.path.isfile(SALT_FILE) else 'not set yet'))

    existing = existing_participant_folders()
    if not existing:
        print('    Packages   : (none yet)')
        return
    print('    Packages   : {} folder(s)'.format(len(existing)))
    for code in existing:
        sp = os.path.join(DIST, 'AuraUI_' + code, 'settings.json')
        cond, cal = 'plan', ''
        if os.path.isfile(sp):
            try:
                with open(sp, encoding='utf-8') as f:
                    d = json.load(f)
                cond = d.get('study_condition', 'plan')
                cal = ' | typing cal' if d.get('is_calibrated') else ''
                cal += ' | camera cal' if d.get('camera_calibrated') else ''
            except Exception:
                pass
        print('      - AuraUI_{:<6s} condition={}{}'.format(code, cond, cal))


def print_banner_and_hints():
    print()
    print('=' * 66)
    print('  AURA UI — Study 1 package builder (N = 36)')
    print('=' * 66)
    print('  CODE HINTS:')
    print('    Rebuild master exe        :  python build_exe.py')
    print('    Stamp all 36 packages     :  python tools/stamp_exe.py --range P01-P36 --with-secrets')
    print('    Refresh exe in packages   :  python tools/stamp_exe.py --range P01-P36 --update')
    print('    Legacy Study 0 condition  :  --legacy-condition control')
    print('=' * 66)
    show_status()


def interactive_mode():
    print_banner_and_hints()

    while True:
        print()
        print('  What would you like to do?')
        print('    [1] Create / stamp participant folders (P01…P36)')
        print('    [2] Update existing folders with the latest AuraUI.exe')
        print('    [3] Rebuild master AuraUI.exe (runs build_exe.py)')
        print('    [4] Refresh / show current dist/ status')
        print('    [q] Quit')
        choice = input('\n  Enter choice [1/2/3/4/q]: ').strip().lower()

        if choice in ('q', 'quit', 'exit'):
            break
        if choice == '4':
            show_status()
            continue
        if choice == '3':
            print('\n  Running build_exe.py ...')
            subprocess.run([sys.executable, os.path.join(ROOT, 'build_exe.py')], cwd=ROOT)
            continue
        if choice not in ('1', '2'):
            print('  Invalid choice. Enter 1, 2, 3, 4, or q.')
            continue

        is_update = (choice == '2')
        if not os.path.isfile(MASTER_EXE):
            ans = input('\n  Master AuraUI.exe is missing. Build it now? [Y/n]: ').strip().lower()
            if ans in ('', 'y', 'yes'):
                rc = subprocess.run([sys.executable, os.path.join(ROOT, 'build_exe.py')], cwd=ROOT).returncode
                if rc != 0 or not os.path.isfile(MASTER_EXE):
                    bad('Build failed — cannot stamp without master exe.')
                    continue
            else:
                continue

        existing = existing_participant_folders()
        if is_update and existing:
            hint = 'Enter for all existing ({}) or a range'.format(', '.join(existing))
        else:
            hint = 'e.g. P01-P36  or  P01 P02 P03'
        raw_codes = input('\n  Participants ({}): '.format(hint)).strip()
        if not raw_codes and is_update and existing:
            codes = existing
        else:
            try:
                codes = parse_participant_input(raw_codes)
            except ValueError as e:
                bad(str(e))
                continue
        if not codes:
            bad('No participant codes entered.')
            continue

        legacy = input('\n  Bake a fixed condition (Study 0 only)? [y/N]: ').strip().lower()
        cond_mode = None
        if legacy in ('y', 'yes'):
            print('    [1] Counterbalanced   [2] All intervention   [3] All control')
            c_choice = input('  Choose [1/2/3, default=1]: ').strip() or '1'
            cond_mode = {'1': 'counterbalance', '2': 'intervention', '3': 'control'}.get(c_choice)
            if cond_mode is None:
                bad('Invalid condition choice.')
                continue

        copy_secrets = input('\n  Copy secrets.json + firebase_config.json into packages? [Y/n]: ').strip().lower()
        with_secrets = copy_secrets in ('', 'y', 'yes')

        salt_in = input('\n  Lab salt path [Enter for default: {}]: '.format(SALT_FILE)).strip()
        salt_path = salt_in or SALT_FILE

        print('\n  Ready to {} {} package(s): {}'.format(
            'update' if is_update else 'create', len(codes), ', '.join(codes)))
        if input('  Proceed? [Y/n]: ').strip().lower() not in ('', 'y', 'yes'):
            print('  Cancelled.')
            continue

        run_stamp(codes, cond_mode, salt_path, MASTER_EXE, update=is_update,
                  with_secrets=with_secrets)

        if input('\n  Do something else? [y/N]: ').strip().lower() not in ('y', 'yes'):
            break

    return 0


def main():
    if len(sys.argv) == 1:
        return interactive_mode()

    ap = argparse.ArgumentParser(
        prog='stamp_exe.py',
        description='Stamp AuraUI packages for Study 1. Condition is set per block '
                    'from the pre-registered schedule, so packages only carry the code.',
        epilog='Examples:\n'
               '  python tools/stamp_exe.py --range P01-P36 --with-secrets\n'
               '  python tools/stamp_exe.py --range P01-P12 --update\n'
               '  python tools/stamp_exe.py --range P01-P12 --legacy-condition control',
        formatter_class=argparse.RawDescriptionHelpFormatter)
    group = ap.add_mutually_exclusive_group(required=True)
    group.add_argument('--participants', nargs='+', metavar='CODE',
                       help='explicit participant codes (e.g. P01 P02 P03)')
    group.add_argument('--range', metavar='P01-P36', dest='code_range',
                       help='range shorthand (e.g. P01-P36)')
    ap.add_argument('--with-secrets', action='store_true',
                    help='copy secrets.json and firebase_config.json so the pinned model '
                         'and the shared database work with no per-PC setup')
    ap.add_argument('--legacy-condition', choices=['intervention', 'control'],
                    help='Study 0 only: bake one fixed condition into settings.json')
    ap.add_argument('--counterbalance', action='store_true',
                    help='Study 0 only: alternate conditions by list order')
    ap.add_argument('--salt', metavar='PATH',
                    help='shared lab_salt.txt (default: project root)')
    ap.add_argument('--update', action='store_true',
                    help='refresh exe in existing folders, keeping calibration and data')
    ap.add_argument('--exe', metavar='PATH', help='path to master AuraUI.exe')

    args = ap.parse_args()

    codes = parse_range(args.code_range) if args.code_range else [c.strip().upper() for c in args.participants]
    if not codes:
        bad('no participant codes')
        return 1

    cond_mode = 'counterbalance' if args.counterbalance else args.legacy_condition
    return run_stamp(codes, cond_mode, args.salt or SALT_FILE, args.exe or MASTER_EXE,
                     update=args.update, with_secrets=args.with_secrets)


if __name__ == '__main__':
    raise SystemExit(main())
