"""Check the actual Python/HDF5 environment and execute native filter roundtrips."""
from pathlib import Path
import argparse
import importlib.metadata
import json
import os
import sys
import tempfile

HERE = Path(__file__).resolve().parent


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--require-zfp',action='store_true')
    parser.add_argument('--require-h5turbopfor',action='store_true')
    args=parser.parse_args()
    import h5py
    import numpy as np
    folder=HERE/'plugins'
    if folder.exists():
        h5py.h5pl.prepend(os.fsencode(folder))
    report=dict(python=sys.executable,python_version=sys.version.split()[0],
                h5py=h5py.__version__,hdf5=h5py.version.hdf5_version,
                local_plugin_directory=str(folder),zfp=False,h5turbopfor=False)
    try:
        import hdf5plugin
        report['hdf5plugin']=importlib.metadata.version('hdf5plugin')
        report['hdf5plugin_path']=hdf5plugin.__file__
        report['zfp']=bool(h5py.h5z.filter_avail(32013))
    except ImportError:
        report['hdf5plugin']='not installed in this Python environment'
    report['h5turbopfor']=bool(h5py.h5z.filter_avail(62016))
    with tempfile.TemporaryDirectory() as td:
        path=Path(td)/'roundtrip.h5'
        if report['zfp']:
            x=np.linspace(-10,10,64*128).reshape(64,128)
            with h5py.File(path,'w') as f:
                f.create_dataset('x',data=x,**hdf5plugin.Zfp(accuracy=.05))
            with h5py.File(path) as f:y=f['x'][:]
            error=float(np.max(np.abs(x-y)))
            assert error<=.05
            report['zfp_max_abs_error']=error
        if report['h5turbopfor']:
            rng=np.random.default_rng(62016)
            for label,original in [('int16',rng.integers(-32768,32768,(65,131),dtype=np.int16)),
                                   ('int32_bit_pattern',rng.integers(-(2**31),2**31,(65,131),dtype=np.int32))]:
                words=original.view(np.int16).reshape(original.shape[0],-1)
                chunk=(32,64)
                with h5py.File(path,'w') as f:
                    f.create_dataset('x',data=words,chunks=chunk,compression=62016,
                                     compression_opts=(0,1,*chunk))
                with h5py.File(path) as f:
                    recovered=f['x'][:].view(original.dtype).reshape(original.shape)
                    np.testing.assert_array_equal(original,recovered)
                    assert f['x'].id.get_chunk_info(0).filter_mask==0
                report['h5turbopfor_'+label]='exact roundtrip, odd shape and partial chunks; filter applied'
    print(json.dumps(report,indent=2))
    if args.require_zfp and not report['zfp']:raise SystemExit('ZFP missing; install hdf5plugin in the printed Python environment')
    if args.require_h5turbopfor and not report['h5turbopfor']:raise SystemExit('H5TurboPFor filter 62016 missing')


if __name__=='__main__':main()
