"""Build this checkout's Rust extension without installing a different DASPack."""
from pathlib import Path
import os
import shutil
import subprocess
import sys
import sysconfig

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent

if __name__ == '__main__':
    env = os.environ.copy()
    env['PYO3_PYTHON'] = sys.executable
    if sys.platform == 'darwin':
        env['RUSTFLAGS'] = (env.get('RUSTFLAGS', '') +
                            ' -C link-arg=-undefined -C link-arg=dynamic_lookup').strip()
    subprocess.run(['cargo', 'build', '--release', '--locked'], cwd=ROOT, env=env, check=True)
    lib = ('compute.dll' if sys.platform == 'win32' else
           'libcompute.dylib' if sys.platform == 'darwin' else 'libcompute.so')
    dest = HERE / '_native' / 'daspack'
    dest.mkdir(parents=True, exist_ok=True)
    shutil.copy2(ROOT / 'daspack' / '__init__.py', dest / '__init__.py')
    target = dest / ('compute' + sysconfig.get_config_var('EXT_SUFFIX'))
    # Remove stale builds with another ABI so imports cannot select an older binary.
    for old in dest.glob('compute*'):
        old.unlink()
    shutil.copy2(ROOT / 'target' / 'release' / lib, target)
    print(target)
