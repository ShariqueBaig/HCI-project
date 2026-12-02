#!/usr/bin/env python3
"""Build the single-file AuraUI.exe, including Aura Search.

    python build_exe.py            # -> dist/AuraUI.exe

This is the *developer / quick-test* build script.  It produces a single
self-contained exe you can double-click to launch Aura UI.  Config files
(settings.json, secrets.json, lab_salt.txt …) are read from beside the exe
at runtime, so drop whatever you need next to it.

If invoked with system Python while `.venv` exists, it automatically
re-launches itself with `.venv` Python so all dependencies (fastapi,
uvicorn, pycaw, pyinstaller) are guaranteed to be bundled.

For producing ready-to-run per-participant distribution packages, use:
    python tools/stamp_exe.py --help
"""
import importlib.util
import os
import shutil
import subprocess
import sys

_HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = _HERE if os.path.isfile(os.path.join(_HERE, 'run.py')) else os.path.dirname(_HERE)
SEP = ';' if os.name == 'nt' else ':'
SEARCH_UI_DIR = os.path.join(ROOT, 'search_ui')
SEARCH_UI_DIST = os.path.join(SEARCH_UI_DIR, 'dist', 'index.html')
FIXTURES_DIR = os.path.join(ROOT, 'search_fixtures')


def _reexec_into_venv():
    """If .venv exists and we are not running inside it, switch to .venv Python."""
    venv_py = os.path.join(ROOT, '.venv', 'Scripts' if os.name == 'nt' else 'bin',
                           'python.exe' if os.name == 'nt' else 'python')
    if not os.path.isfile(venv_py):
        return
    if os.path.normcase(os.path.abspath(sys.executable)) == os.path.normcase(os.path.abspath(venv_py)):
        return
    print('[env] Switching to .venv Python: {}'.format(venv_py))
    rc = subprocess.call([venv_py, os.path.abspath(__file__)] + sys.argv[1:], cwd=ROOT)
    raise SystemExit(rc)


def _check_python_deps():
    """Ensure required build & runtime packages exist in the active interpreter."""
    required = ['PyInstaller', 'fastapi', 'uvicorn', 'pynput', 'pystray', 'PIL', 'spotipy']
    if os.name == 'nt':
        required.append('pycaw')
    missing = [m for m in required if importlib.util.find_spec(m) is None]
    if missing:
        print('[warn] Missing Python packages in {}: {}'.format(sys.executable, ', '.join(missing)))
        req_file = os.path.join(ROOT, 'requirements.txt')
        if os.path.isfile(req_file):
            print('[env] Installing requirements.txt ...')
            subprocess.run([sys.executable, '-m', 'pip', 'install', '-r', req_file], cwd=ROOT, check=True)
        still = [m for m in required if importlib.util.find_spec(m) is None]
        if still:
            sys.exit('[FAIL] Still missing packages: {}'.format(', '.join(still)))


def _newest_mtime(folder):
    latest = 0.0
    for dirpath, _, filenames in os.walk(folder):
        for fn in filenames:
            try:
                t = os.path.getmtime(os.path.join(dirpath, fn))
                if t > latest:
                    latest = t
            except OSError:
                pass
    return latest


def ensure_search_ui():
    """Build search_ui if its dist/ is missing or older than src/."""
    src_dir = os.path.join(SEARCH_UI_DIR, 'src')
    needs_build = not os.path.isfile(SEARCH_UI_DIST)
    if not needs_build and os.path.isdir(src_dir):
        if _newest_mtime(src_dir) > os.path.getmtime(SEARCH_UI_DIST):
            print('[build] search_ui/src has newer changes — rebuilding search_ui/dist ...')
            needs_build = True

    if not needs_build:
        print('[ok] search_ui/dist is up to date')
        return True

    if not os.path.isfile(os.path.join(SEARCH_UI_DIR, 'package.json')):
        print('[warn] search_ui/package.json not found — building without search UI')
        return False

    npm = shutil.which('npm')
    if not npm:
        print('[warn] npm not found on PATH — building without search UI')
        return os.path.isfile(SEARCH_UI_DIST)

    if not os.path.isdir(os.path.join(SEARCH_UI_DIR, 'node_modules')):
        print('[build] npm install (search_ui)')
        subprocess.run([npm, 'install'], cwd=SEARCH_UI_DIR, check=True)
    print('[build] npm run build (search_ui)')
    subprocess.run([npm, 'run', 'build'], cwd=SEARCH_UI_DIR, check=True)

    if not os.path.isfile(SEARCH_UI_DIST):
        print('[warn] search_ui build did not produce dist/index.html — continuing without it')
        return False
    print('[ok] search_ui built')
    return True


def main():
    _reexec_into_venv()

    print('=' * 60)
    print('  Aura UI — Standalone EXE Build (dev / test)')
    print('=' * 60)
    print('  python : {}'.format(sys.executable))

    _check_python_deps()
    has_search_ui = ensure_search_ui()

    cmd = [
        sys.executable, '-m', 'PyInstaller', '--noconfirm', '--onefile', '--noconsole',
        '--name', 'AuraUI',
        '--add-data', 'aura_defaults.json' + SEP + '.',
    ]

    if has_search_ui:
        cmd += ['--add-data', os.path.join('search_ui', 'dist') + SEP + os.path.join('search_ui', 'dist')]

    if os.path.isdir(FIXTURES_DIR):
        cmd += ['--add-data', 'search_fixtures' + SEP + 'search_fixtures']

    cmd += [
        # FastAPI / Starlette / Uvicorn for Aura Search local server
        '--hidden-import', 'fastapi',
        '--collect-submodules', 'fastapi',
        '--collect-submodules', 'starlette',
        '--collect-submodules', 'uvicorn',
        '--hidden-import', 'backend.search.server',
        '--hidden-import', 'backend.search.window',
        # exact Windows system volume for the no-Spotify audio fallback (lab stations)
        '--hidden-import', 'pycaw', '--hidden-import', 'comtypes',
        # optional, heavy: camera support stays out of the exe
        '--exclude-module', 'cv2',
        '--exclude-module', 'onnxruntime',
        '--exclude-module', 'backend.vision.vision_engine',
        '--exclude-module', 'backend.vision.model_manager',
        '--exclude-module', 'backend.vision.affective_engine',
        '--exclude-module', 'matplotlib',
        'run.py',
    ]
    print('\n[build] ' + ' '.join(cmd))
    subprocess.run(cmd, cwd=ROOT, check=True)
    exe = os.path.join(ROOT, 'dist', 'AuraUI.exe' if os.name == 'nt' else 'AuraUI')
    print('\n[ok] built {} ({:.1f} MB)'.format(exe, os.path.getsize(exe) / 1e6))
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
