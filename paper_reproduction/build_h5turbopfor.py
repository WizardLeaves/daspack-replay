"""Download pinned upstream sources and build the genuine filter locally.

Run with the Python environment whose HDF5 headers you want to use.
No conda environment, upstream source, or global plugin path is modified.
"""
from pathlib import Path
import argparse
import json
import os
import platform
import shutil
import subprocess
import sys

HERE = Path(__file__).resolve().parent
SOURCES = {
    'H5TurboPFor': ('https://github.com/BinDong314/H5TurboPFor.git', 'abeef6e31ff9c5c7059dafeda169ade0928a6ea5'),
    'TurboPFor-Integer-Compression': ('https://github.com/powturbo/TurboPFor-Integer-Compression.git', '1f646d98d65ee91befd3066f351f2cf386593442'),
}


def run(command, **kwargs):
    print(subprocess.list2cmdline([str(c) for c in command]), flush=True)
    subprocess.run([str(c) for c in command], check=True, **kwargs)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--hdf5-prefix', type=Path)
    parser.add_argument('--jobs', type=int, default=4)
    args = parser.parse_args()
    if sys.platform not in ('darwin', 'linux'):
        raise SystemExit('This build recipe is for macOS/Linux; upstream CMake supports other builds.')
    # A venv may inherit conda's headers via base_prefix.
    prefix = (args.hdf5_prefix or Path(sys.base_prefix)).resolve()
    if not (prefix / 'include' / 'hdf5.h').exists():
        raise SystemExit(f'HDF5 headers missing in {prefix}; supply --hdf5-prefix or install conda-forge hdf5.')
    vendor = HERE / 'vendor'
    vendor.mkdir(exist_ok=True)
    for name, (url, commit) in SOURCES.items():
        dest = vendor / name
        if not dest.exists():
            dest.mkdir()
            run(['git', 'init', dest])
            run(['git', '-C', dest, 'remote', 'add', 'origin', url])
        actual = subprocess.run(['git', '-C', dest, 'rev-parse', 'HEAD'], capture_output=True, text=True)
        if actual.returncode or actual.stdout.strip() != commit:
            if subprocess.check_output(['git', '-C', dest, 'status', '--porcelain'], text=True).strip():
                raise SystemExit(f'Preserving local modifications in {dest}; use a clean vendor checkout.')
            run(['git', '-C', dest, 'fetch', '--depth', '1', 'origin', commit])
            run(['git', '-C', dest, 'checkout', '--detach', commit])
    turbo = vendor / 'TurboPFor-Integer-Compression'
    compiler = os.environ.get('CC') or shutil.which('clang') or shutil.which('cc')
    if not compiler:
        raise SystemExit('C compiler missing: install Xcode command line tools or a Linux C compiler.')
    run(['make', f'-j{args.jobs}', f'CC={compiler}', 'libic.a'], cwd=turbo)
    out = HERE / 'plugins'
    out.mkdir(exist_ok=True)
    dest = out / ('libH5Zturbopfor.dylib' if sys.platform == 'darwin' else 'libH5Zturbopfor.so')
    # The filter calls no HDF5 functions; headers suffice and no second HDF5
    # library is loaded into h5py. MPI is unused by this serial filter source.
    run([compiler, '-O3', '-fPIC', '-dynamiclib' if sys.platform == 'darwin' else '-shared',
         '-I'+str(prefix/'include'), '-I'+str(turbo/'lib'/'include_'), '-I'+str(turbo/'include'),
         vendor/'H5TurboPFor'/'turbopfor_h5plugin.c', turbo/'libic.a', '-o', dest])
    run([sys.executable, HERE/'check_codecs.py', '--require-h5turbopfor'])
    (out/'build_manifest.json').write_text(json.dumps(dict(
        sources={k:dict(url=v[0], commit=v[1]) for k,v in SOURCES.items()},
        hdf5_prefix=str(prefix), python=sys.executable, architecture=platform.machine(),
        plugin=str(dest), note='Upstream filter unmodified; serial build without unused MPI dependency'), indent=2))


if __name__ == '__main__':
    main()
