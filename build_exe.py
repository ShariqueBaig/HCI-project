#!/usr/bin/env python3
"""Build the single-file AuraUI.exe, including Aura Search and the camera stack.

    python build_exe.py            # -> dist/AuraUI.exe  (+ dist/build_info.json)

Study 1 needs face telemetry on every station, so the camera stack
(opencv + onnxruntime + numpy) and the ONNX models themselves are bundled:
the six or seven lab PCs never download anything and never need Python.

Config files (settings.json, secrets.json, firebase_config.json, lab_salt.txt)
are read from beside the exe at runtime; tools/stamp_exe.py copies them into
each participant package. Stamping is optional: one master exe per station plus
the participant code entered in Study works too.

If invoked with system Python while `.venv` exists, it re-launches itself with
`.venv` Python so all dependencies are guaranteed to be bundled.
"""
import hashlib
import importlib.util
import json
import os
import shutil
import subprocess
import sys
import time

_HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = _HERE if os.path.isfile(os.path.join(_HERE, 'run.py')) else os.path.dirname(_HERE)
SEP = ';' if os.name == 'nt' else ':'
SEARCH_UI_DIR = os.path.join(ROOT, 'search_ui')
SEARCH_UI_DIST = os.path.join(SEARCH_UI_DIR, 'dist', 'index.html')
FIXTURES_DIR = os.path.join(ROOT, 'search_fixtures')
MODELS_DIR = os.path.join(ROOT, 'data', 'models')
BUILD_INFO = os.path.join(ROOT, 'dist', 'build_info.json')

# The camera stack is a hard requirement for Study 1 (face telemetry).
VISION_MODULES = ['cv2', 'onnxruntime', 'numpy']
BASE_MODULES = ['PyInstaller', 'fastapi', 'uvicorn', 'pynput', 'pystray', 'PIL', 'spotipy']


def _reexec_into_venv():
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
    required = list(BASE_MODULES) + list(VISION_MODULES)
    if os.name == 'nt':
        required.append('pycaw')
    missing = [m for m in required if importlib.util.find_spec(m) is None]
    if missing:
        print('[warn] Missing Python packages in {}: {}'.format(sys.executable, ', '.join(missing)))
        req_file = os.path.join(ROOT, 'requirements.txt')
        if os.path.isfile(req_file):
            print('[env] Installing requirements.txt (includes the camera stack) ...')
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


def bundled_models():
    """The .onnx files that will ship inside the exe."""
    if not os.path.isdir(MODELS_DIR):
        return []
    return sorted(os.path.join(MODELS_DIR, n) for n in os.listdir(MODELS_DIR)
                  if n.endswith('.onnx') and os.path.getsize(os.path.join(MODELS_DIR, n)) > 100_000)


def ensure_vision_models():
    """Fetch/verify the ONNX models before packaging; the exe must ship them."""
    models = bundled_models()
    if models:
        print('[ok] bundling {} ONNX model(s) from data/models'.format(len(models)))
        return True
    print('[build] no ONNX models in data/models — fetching them now (one-off) ...')
    rc = subprocess.run([sys.executable, '-m', 'backend.vision.model_manager', 'prefetch'],
                        cwd=ROOT).returncode
    models = bundled_models()
    if rc != 0 or not models:
        print('[FAIL] Camera models are missing and could not be fetched. Study 1 face '
              'telemetry needs them; connect this build machine to the internet once, '
              'then rebuild.')
        return False
    print('[ok] fetched {} ONNX model(s)'.format(len(models)))
    return True


def sha256(path):
    h = hashlib.sha256()
    with open(path, 'rb') as f:
        for chunk in iter(lambda: f.read(1 << 20), b''):
            h.update(chunk)
    return h.hexdigest()


def main():
    _reexec_into_venv()

    print('=' * 60)
    print('  Aura UI — Standalone EXE Build (Study 1)')
    print('=' * 60)
    print('  python : {}'.format(sys.executable))

    _check_python_deps()
    has_search_ui = ensure_search_ui()
    if not ensure_vision_models():
        return 2

    cmd = [
        sys.executable, '-m', 'PyInstaller', '--noconfirm', '--onefile', '--noconsole',
        '--name', 'AuraUI',
        '--add-data', 'aura_defaults.json' + SEP + '.',
    ]
    secrets_bundled = False
    for extra in ('secrets.json', 'firebase_config.json', 'lab_salt.txt'):
        if os.path.isfile(os.path.join(ROOT, extra)):
            cmd += ['--add-data', extra + SEP + '.']
            print('[ok] bundling {} into exe'.format(extra))
            if extra == 'secrets.json':
                secrets_bundled = True

    if has_search_ui:
        cmd += ['--add-data', os.path.join('search_ui', 'dist') + SEP + os.path.join('search_ui', 'dist')]

    if os.path.isdir(FIXTURES_DIR):
        cmd += ['--add-data', 'search_fixtures' + SEP + 'search_fixtures']

    if os.path.isdir(MODELS_DIR):
        cmd += ['--add-data', 'data/models' + SEP + os.path.join('data', 'models')]

    # Runtime data files read from backend/ by path (not importable modules).
    runtime_assets = ['backend/fitted_stress_model.json']
    for asset in runtime_assets:
        if os.path.isfile(os.path.join(ROOT, asset)):
            cmd += ['--add-data', asset + SEP + os.path.dirname(asset)]
        else:
            print('[warn] {} missing — Fitted stress mode will fall back to the formula'.format(asset))

    cmd += [
        # FastAPI / Starlette / Uvicorn for Aura Search local server
        '--hidden-import', 'fastapi',
        '--collect-submodules', 'fastapi',
        '--collect-submodules', 'starlette',
        '--collect-submodules', 'uvicorn',
        '--hidden-import', 'backend.search.server',
        '--hidden-import', 'backend.search.window',
        '--hidden-import', 'backend.study_design',
        # exact Windows system volume for the no-Spotify audio fallback (lab stations)
        '--hidden-import', 'pycaw', '--hidden-import', 'comtypes',
        # camera affect sensor: bundled, not optional
        '--collect-all', 'onnxruntime',
        '--collect-all', 'cv2',
        '--collect-all', 'numpy',
        '--collect-submodules', 'backend.vision',
        '--hidden-import', 'backend.vision.model_manager',
        '--hidden-import', 'backend.vision.sensor',
        '--hidden-import', 'backend.vision.vision_engine',
        '--hidden-import', 'backend.vision.affective_engine',
    ]
    for mod in (
        'matplotlib', 'torch', 'torchvision', 'torchaudio',
        'tensorflow', 'keras', 'tensorboard',
        'scipy', 'pandas', 'sklearn', 'pytest',
        'IPython', 'jupyter', 'notebook', 'sympy', 'transformers', 'cv2.typing',
    ):
        cmd += ['--exclude-module', mod]
    if importlib.util.find_spec('pywebview') is not None:
        # One uniform window on every station (Edge app mode / browser as fallback).
        cmd += ['--hidden-import', 'pywebview', '--collect-all', 'pywebview']
        print('[ok] pywebview will be bundled for a uniform window')
    else:
        print('[warn] pywebview not installed — stations fall back to Edge app mode')
    cmd += ['run.py']

    print('\n[build] ' + ' '.join(cmd))
    subprocess.run(cmd, cwd=ROOT, check=True)
    exe = os.path.join(ROOT, 'dist', 'AuraUI.exe' if os.name == 'nt' else 'AuraUI')
    digest = sha256(exe)
    info = {
        'built_at': time.strftime('%Y-%m-%dT%H:%M:%S'),
        'size_mb': round(os.path.getsize(exe) / 1e6, 1),
        'sha256': digest,
        'models': [os.path.basename(m) for m in bundled_models()],
        'vision_bundled': True,
        'camera_default_on': True,
        'secrets_bundled': secrets_bundled,
        'search_ui': bool(has_search_ui),
    }
    os.makedirs(os.path.dirname(BUILD_INFO), exist_ok=True)
    with open(BUILD_INFO, 'w', encoding='utf-8') as f:
        json.dump(info, f, indent=2)

    print('\n[ok] built {} ({:.1f} MB)'.format(exe, info['size_mb']))
    print('     sha256 {}'.format(digest[:16]))
    print('     models {}'.format(', '.join(info['models']) or 'none'))
    print('     Next: python tools/stamp_exe.py --range P01-P36 --with-secrets')
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
