"""Shared, auditable experiments for the accompanying Chinese notebooks.

Arrays use (channel, time). No synthetic substitution is made for missing data.
All compression factors count the complete HDF5 file and the actual input dtype.
"""
from __future__ import annotations

from dataclasses import dataclass, asdict
from pathlib import Path
import hashlib
import importlib.metadata
import json
import os
import platform
import re
import shutil
import subprocess
import sys
import tempfile
import time
import zipfile

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
sys.path.insert(0, str(HERE / '_native'))
os.environ.setdefault('MPLCONFIGDIR', str(HERE / '.cache' / 'matplotlib'))
os.environ.setdefault('XDG_CACHE_HOME', str(HERE / '.cache'))
import h5py
import matplotlib
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
from IPython.display import Markdown, display
from scipy import signal, optimize
from daspack import DASCoder, Quantizer, compute

RESULTS = HERE / 'results'
FIGURES = HERE / 'figures'
for folder in (RESULTS, FIGURES):
    folder.mkdir(exist_ok=True)
plt.rcParams.update({'figure.dpi': 110, 'axes.grid': True, 'grid.alpha': .2,
                     'axes.spines.top': False, 'axes.spines.right': False})
PROFILE = os.environ.get('DASPACK_PROFILE', 'quick')
if PROFILE not in ('quick', 'full'):
    raise ValueError('DASPACK_PROFILE must be quick or full')
REPEATS = 3
BLOCK = (2000, 2000)
LEVELS, ORDER = 1, 2
DATA_ROOT = Path(os.environ.get('DASPACK_DATA_DIR', ROOT / 'data' / 'share_digital_csic'))


@dataclass
class Record:
    name: str
    data: np.ndarray
    dt: float
    dx: float
    unit: str
    source: str
    start_channel: int
    start_sample: int
    metadata: dict

    def manifest(self):
        return dict(name=self.name, shape=list(self.data.shape), dtype=str(self.data.dtype),
                    dt=self.dt, dx=self.dx, unit=self.unit, source=self.source,
                    start_channel=self.start_channel, start_sample=self.start_sample,
                    sha256_selected_array=hashlib.sha256(self.data.tobytes()).hexdigest(),
                    metadata=self.metadata)


FILES = {'alboran': ('7M_S_20231005-214004_RAW.h5', 1700),
         'vinaroz': ('ZI_C_20230609-102630_RAW.h5', 900),
         'teide': ('9G_P_20250606-115735_RAW.h5', 1000)}


def _attrs(obj):
    def clean(v):
        if isinstance(v, (bytes, np.bytes_)):
            return v.decode(errors='replace')
        if isinstance(v, np.generic):
            return v.item()
        if isinstance(v, np.ndarray):
            return v.tolist()
        return v
    return {k: clean(v) for k, v in obj.attrs.items()}


def load_record(name='alboran', event=False):
    """Read a deterministic hyperslab; full profile selects all channels/samples.

    Athens quick mode joins two adjacent files containing the 07:06:54 event.
    The raw-to-physical scale is not supplied; its units remain raw ADC counts.
    """
    full = PROFILE == 'full'
    if name == 'athens':
        archive = DATA_ROOT / 'Athens_50Hz_20210923-070000.zip'
        if not archive.exists():
            raise FileNotFoundError(f'Paper data missing: {archive}')
        cache = HERE / '.cache' / 'athens'
        cache.mkdir(parents=True, exist_ok=True)
        with zipfile.ZipFile(archive) as z:
            names = sorted(n for n in z.namelist() if n.endswith('.h5'))
            # All files for full; event is at the boundary of excerpts 13 and 14.
            selected = names if full else [n for n in names if '_070633.' in n or '_070703.' in n]
            if not selected:
                raise ValueError('Expected Athens event excerpts were not found')
            arrays = []
            for n in selected:
                dest = cache / Path(n).name
                if not dest.exists() or dest.stat().st_size != z.getinfo(n).file_size:
                    # Atomic replacement also makes interrupted extraction safe to rerun.
                    with tempfile.NamedTemporaryFile(dir=cache, delete=False) as handle:
                        handle.write(z.read(n))
                        pending = Path(handle.name)
                    pending.replace(dest)
                with h5py.File(dest) as f:
                    ds = f['Acquisition/Raw[0]/RawData']
                    center = 3000  # Paper specifies 6000 m; local spacing is 2 m.
                    lo = 0 if full else center - 128
                    hi = ds.shape[1] if full else center + 128
                    arrays.append(ds[:, lo:hi].T)
                    meta = {'raw_group': _attrs(f['Acquisition/Raw[0]']),
                            'data': _attrs(ds),
                            'user': _attrs(f['Acquisition/Custom/UserSettings'])}
            x = np.ascontiguousarray(np.concatenate(arrays, axis=1))
        meta['archive_members'] = selected
        meta['scale_status'] = 'Unknown physical scale; no conversion to nstrain/s'
        return Record(name, x, 1 / 50, 2., 'raw counts', str(archive.relative_to(ROOT))
                      if archive.is_relative_to(ROOT) else str(archive), lo, 0, meta)
    fn, channel = FILES[name]
    path = DATA_ROOT / fn
    if not path.exists():
        raise FileNotFoundError(f'Paper data missing: {path}')
    with h5py.File(path) as f:
        ds = f['data']
        lo = 0 if full else max(0, channel - 128)
        hi = ds.shape[0] if full else lo + 256
        stop = ds.shape[1] if full or event else min(ds.shape[1], 4096)
        x = np.ascontiguousarray(ds[lo:hi, :stop])
        attrs = {**_attrs(f), **_attrs(ds)}
        dt = float(attrs.get('dt_s', 1 / float(attrs.get('sampling_rate', 100))))
        dx = float(attrs.get('dx_m', 10))
    attrs['unit_basis'] = 'nstrain according to paper case study; not a unit attribute'
    return Record(name, x, dt, dx, 'nstrain', str(path.relative_to(ROOT))
                  if path.is_relative_to(ROOT) else str(path), lo, 0, attrs)


def source_excerpt(path, marker, lines=34):
    text = (ROOT / path).read_text().splitlines()
    start = next(i for i, line in enumerate(text) if marker in line)
    excerpt = '\n'.join(f'{i+1:4}: {text[i]}' for i in range(start, min(len(text), start+lines)))
    display(Markdown(f'**`{path}`，第 {start+1} 行起：**\n```rust\n{excerpt}\n```'))


def rust_round(x):
    """Rust f64::round: halfway cases away from zero (NumPy uses ties-to-even)."""
    x = np.asarray(x, dtype=np.float64)
    return np.copysign(np.floor(np.abs(x) + .5), x)


def quantize(x, step):
    effective = float(np.float32(step))
    if not np.isfinite(effective) or effective <= 0 or not np.isfinite(x).all():
        raise ValueError('Finite data and positive float32-representable step required')
    q = rust_round(np.asarray(x, dtype=np.float64) / effective)
    # Also leave headroom for differences and lifting transforms in the i32 backend.
    if np.max(np.abs(q)) > 2**27:
        raise OverflowError('Quantized values leave insufficient i32 transform headroom')
    return np.ascontiguousarray(q, dtype=np.int32), effective


def input_array(x, step):
    if step is None:
        if not np.issubdtype(x.dtype, np.integer):
            raise TypeError('Float data cannot be claimed lossless via integer rounding')
        if x.min() < np.iinfo(np.int32).min or x.max() > np.iinfo(np.int32).max:
            raise OverflowError('Input outside int32')
        return np.ascontiguousarray(x, dtype=np.int32), 0.
    return quantize(x, step)


def available_codecs():
    status = {'daspack': 'available', 'gzip': 'available'}
    for codec, module in [('zstd', 'zstandard'), ('jpeg2000', 'imagecodecs'), ('zfp', 'hdf5plugin')]:
        try:
            mod = __import__(module)
            if codec == 'jpeg2000' and not mod.JPEG2K.available:
                raise ImportError('OpenJPEG encoder unavailable')
            if codec == 'zfp' and not h5py.h5z.filter_avail(mod.ZFP_ID):
                raise ImportError('hdf5plugin imported, but ZFP filter 32013 is unavailable')
            status[codec] = 'available'
        except ImportError as e:
            status[codec] = f'unavailable: {e}'
    plugin_dir = HERE / 'plugins'
    if plugin_dir.exists():
        encoded = os.fsencode(plugin_dir)
        if encoded not in [h5py.h5pl.get(i) for i in range(h5py.h5pl.size())]:
            h5py.h5pl.prepend(encoded)
    status['h5turbopfor'] = ('available: external adapter' if os.environ.get('H5TURBOPFOR_ADAPTER')
                           else 'available: native HDF5 filter 62016' if h5py.h5z.filter_avail(62016)
                           else 'unavailable: build native filter with build_h5turbopfor.py')
    return status


def write_file(codec, x, path, step, threads=1, levels=LEVELS, order=ORDER, block=BLOCK):
    """Persist all decoding metadata; HDF5 overhead is included in measured size."""
    if codec == 'h5turbopfor' and os.environ.get('H5TURBOPFOR_ADAPTER'):
        adapter = os.environ['H5TURBOPFOR_ADAPTER']
        with tempfile.TemporaryDirectory(dir=RESULTS / 'tmp') as temp:
            src = Path(temp) / 'input.npy'
            np.save(src, x)
            subprocess.run([adapter, 'encode', str(src), str(path),
                            'lossless' if step is None else str(float(np.float32(step)))], check=True)
        return
    if codec == 'h5turbopfor':
        ints, effective = input_array(x, step)
        # The original filter supports only signed 16-bit words. Reinterpret both
        # halves of int32 bit-for-bit; never truncate quantized values to int16.
        native16 = step is None and x.dtype == np.int16
        words = np.ascontiguousarray(x, dtype=np.int16) if native16 else ints.view(np.int16).reshape(ints.shape[0], -1)
        chunk = (min(256, words.shape[0]), min(1024, words.shape[1]))
        with h5py.File(path, 'w') as f:
            f.attrs.update(codec=codec, step=effective, source_dtype=x.dtype.str,
                           source_shape=x.shape, word_layout='int16' if native16 else 'int32-as-two-int16',
                           word_byteorder=sys.byteorder)
            f.create_dataset('words', data=words, chunks=chunk, compression=62016,
                             compression_opts=(0, 1, *chunk))
        return
    # ZFP uses its own bounded-error transform, not external uniform quantization.
    if codec == 'zfp':
        import hdf5plugin
        kwargs = hdf5plugin.Zfp(reversible=True) if step is None else hdf5plugin.Zfp(accuracy=float(np.float32(step)) / 2)
        # ZFP fixed-accuracy is defined only for floating-point input (official FAQ Q17).
        data = (np.ascontiguousarray(x, dtype=np.float64) if step is not None
                else x.astype(np.int32) if x.dtype == np.int16 else x)
        with h5py.File(path, 'w') as f:
            f.create_dataset('data', data=data, **kwargs)
            f.attrs['codec'] = codec
            f.attrs['source_dtype'] = x.dtype.str
            f.attrs['lossless'] = step is None
        return
    ints, effective = input_array(x, step)
    with h5py.File(path, 'w') as f:
        f.attrs['codec'] = codec
        f.attrs['step'] = effective
        f.attrs['source_dtype'] = x.dtype.str
        f.attrs['shape'] = x.shape
        if codec == 'daspack':
            coder = DASCoder(threads=threads)
            data = ints if step is None else np.ascontiguousarray(x, dtype=np.float64)
            q = Quantizer.Lossless() if step is None else Quantizer.Uniform(effective)
            payload = coder.encode(data, q, blocksize=block, levels=levels, order=order)
            f.create_dataset('payload', data=np.frombuffer(payload, dtype=np.uint8))
        elif codec == 'gzip':
            f.create_dataset('ints', data=ints, compression='gzip', compression_opts=6,
                             chunks=(min(256, x.shape[0]), min(1024, x.shape[1])))
        elif codec == 'zstd':
            import zstandard
            payload = zstandard.ZstdCompressor(level=3, threads=0).compress(ints.tobytes())
            f.create_dataset('payload', data=np.frombuffer(payload, dtype=np.uint8))
        elif codec == 'jpeg2000':
            import imagecodecs
            # OpenJPEG is limited to <=31 signed bits; headroom checked above.
            if np.max(np.abs(ints.astype(np.int64))) >= 2**30:
                raise OverflowError('OpenJPEG signed precision limit')
            payload = imagecodecs.jpeg2k_encode(ints, reversible=True, numthreads=1)
            f.create_dataset('payload', data=np.frombuffer(payload, dtype=np.uint8))
        else:
            raise ValueError(codec)


def read_file(codec, path, threads=1):
    if codec == 'h5turbopfor' and os.environ.get('H5TURBOPFOR_ADAPTER'):
        with tempfile.TemporaryDirectory(dir=RESULTS / 'tmp') as temp:
            dest = Path(temp) / 'output.npy'
            subprocess.run([os.environ['H5TURBOPFOR_ADAPTER'], 'decode', str(path), str(dest)], check=True)
            return np.load(dest, allow_pickle=False)
    with h5py.File(path) as f:
        if codec == 'h5turbopfor':
            words = f['words'][:]
            if f.attrs['word_layout'] == 'int16':
                return words.astype(np.dtype(f.attrs['source_dtype']))
            byteorder = '<' if f.attrs['word_byteorder'] == 'little' else '>'
            ints = words.astype(byteorder+'i2').view(byteorder+'i4').reshape(tuple(f.attrs['source_shape']))
            step = float(f.attrs['step'])
            return ints.astype(float)*step if step else ints.astype(np.dtype(f.attrs['source_dtype']))
        if codec == 'zfp':
            out = f['data'][:]
            return out.astype(np.dtype(f.attrs['source_dtype'])) if f.attrs['lossless'] else out
        step = float(f.attrs['step'])
        if codec == 'daspack':
            out = DASCoder(threads=threads).decode(f['payload'][:].tobytes())
        elif codec == 'gzip':
            out = f['ints'][:]
        else:
            payload = f['payload'][:].tobytes()
            if codec == 'zstd':
                import zstandard
                raw = zstandard.ZstdDecompressor().decompress(payload)
                out = np.frombuffer(raw, dtype=np.int32).reshape(tuple(f.attrs['shape']))
            else:
                import imagecodecs
                out = imagecodecs.jpeg2k_decode(payload, numthreads=1)
        if codec != 'daspack' and step:
            out = out.astype(np.float64) * step
        if not step:
            out = out.astype(np.dtype(f.attrs['source_dtype']))
        return out


def metrics(x, y):
    if y.shape != x.shape:
        raise AssertionError('Reconstruction shape mismatch')
    e = y.astype(np.float64) - x.astype(np.float64)
    mse = float(np.mean(e * e))
    power = float(np.mean(x.astype(np.float64)**2))
    return dict(max_abs_error=float(np.max(np.abs(e))), rmse=np.sqrt(mse), mse=mse,
                reconstruction_snr_db=10*np.log10(power/mse) if mse > 0 and power > 0 else None)


def benchmark(record, codec='daspack', step=.1, *, threads=1, levels=LEVELS,
              order=ORDER, block=BLOCK, repeats=REPEATS):
    x = record.data
    if available_codecs()[codec].startswith('unavailable'):
        raise RuntimeError(available_codecs()[codec])
    tmp = RESULTS / 'tmp'
    tmp.mkdir(exist_ok=True)
    times_e, times_d = [], []
    with tempfile.TemporaryDirectory(dir=tmp) as td:
        path = Path(td) / 'compressed.h5'
        # One warmup and repeated timed HDF5 write/read calls, using the OS page cache.
        for rep in range(repeats+1):
            t = time.perf_counter()
            write_file(codec, x, path, step, threads, levels, order, block)
            enc = time.perf_counter()-t
            t = time.perf_counter()
            out = read_file(codec, path, threads)
            dec = time.perf_counter()-t
            if rep:
                times_e.append(enc)
                times_d.append(dec)
        size = path.stat().st_size
    m = metrics(x, out)
    if step is None:
        assert out.dtype == x.dtype and np.array_equal(x, out), 'Lossless check failed'
    else:
        effective = float(np.float32(step))
        tolerance = effective/2 + 32*np.finfo(float).eps*max(1, float(np.max(np.abs(x))))
        assert m['max_abs_error'] <= tolerance, (codec, m['max_abs_error'], tolerance)
        if codec != 'zfp' and not (codec == 'h5turbopfor' and os.environ.get('H5TURBOPFOR_ADAPTER')):
            qi, eff = quantize(x, step)
            np.testing.assert_array_equal(out, qi.astype(float)*eff)
    em, dm = float(np.median(times_e)), float(np.median(times_d))
    row = dict(dataset=record.name, codec=codec, profile=PROFILE, mode='lossless' if step is None else 'bounded',
               requested_step=0 if step is None else step, effective_step=0 if step is None else float(np.float32(step)),
               source_dtype=str(x.dtype), source_bytes=x.nbytes, file_bytes=size,
               compression_factor=x.nbytes/size,
               # Reference-sized numerator only; data is not silently recast to float32/int16.
               paper_word_factor=x.size*(2 if record.name=='athens' else 4)/size,
               encode_s=em, decode_s=dm, encode_min_s=min(times_e), encode_max_s=max(times_e),
               encode_MB_s=x.nbytes/1e6/em, decode_MB_s=x.nbytes/1e6/dm,
               threads=threads, levels=levels, order=order, block=str(block), repeats=repeats,
               verified=True, **m)
    return row, out


def save_results(rows, stem, records=()):
    frame = pd.DataFrame(rows)
    frame.to_csv(RESULTS / f'{stem}_{PROFILE}.csv', index=False)
    versions = {}
    for package in ['numpy','scipy','h5py','pandas','matplotlib','hdf5plugin','imagecodecs','zstandard','nbclient']:
        try:
            versions[package] = importlib.metadata.version(package)
        except importlib.metadata.PackageNotFoundError:
            versions[package] = None
    sources = {str(p.relative_to(ROOT)): hashlib.sha256(p.read_bytes()).hexdigest()
               for p in (ROOT/'src').rglob('*.rs')}
    (RESULTS / f'{stem}_{PROFILE}.json').write_text(json.dumps(
        dict(profile=PROFILE, python=sys.version, machine=platform.machine(), platform=platform.platform(),
             cpu=platform.processor(), cpu_count=os.cpu_count(), versions=versions,
             native_path=str(compute.__file__), native_sha256=hashlib.sha256(Path(compute.__file__).read_bytes()).hexdigest(),
             source_sha256=sources, records=[r.manifest() for r in records],
             helper_sha256=hashlib.sha256(Path(__file__).read_bytes()).hexdigest(),
             h5turbopfor_build=(json.loads((HERE/'plugins'/'build_manifest.json').read_text())
                               if (HERE/'plugins'/'build_manifest.json').exists() else None),
             plugin_sha256={p.name:hashlib.sha256(p.read_bytes()).hexdigest()
                            for p in (HERE/'plugins').glob('libH5Zturbopfor.*')},
             timing='median of warmed HDF5 write/read; includes conversion, metadata and OS cached I/O; decimal MB/s',
             created_utc=time.strftime('%Y-%m-%dT%H:%M:%SZ', time.gmtime())),
        indent=2, ensure_ascii=False, default=str))
    return frame


def save_figure(fig, name):
    fig.tight_layout()
    fig.savefig(FIGURES / f'{name}_{PROFILE}.png', dpi=150, bbox_inches='tight')
    plt.show()
    plt.close(fig)


def codec_experiment(codec):
    records = [load_record(n) for n in ('athens','alboran','vinaroz','teide')]
    rows, skipped = [], []
    availability = available_codecs()[codec]
    if availability.startswith('unavailable'):
        display(Markdown(f'**未执行 `{codec}`：{availability}。不生成模拟基准。**'))
        pd.DataFrame([dict(codec=codec, status=availability)]).to_csv(RESULTS/f'{codec}_status_{PROFILE}.csv',index=False)
        return pd.DataFrame()
    for rec in records:
        steps = [None, 2., 8., 32.] if rec.name=='athens' else [.01, 10**-1.5, .1, 1.]
        for step in steps:
            row, _ = benchmark(rec, codec, step)
            rows.append(row)
    df = save_results(rows, codec, records)
    display(df[['dataset','mode','requested_step','compression_factor','paper_word_factor','encode_MB_s','max_abs_error']])
    fig, axes = plt.subplots(1,2,figsize=(11,4))
    for name, group in df.groupby('dataset',sort=False):
        axes[0].plot(group.requested_step, group.compression_factor, 'o-', label=name)
        axes[1].scatter(group.encode_MB_s,group.compression_factor,label=name)
    axes[0].set_xscale('symlog',linthresh=.01)
    axes[0].set(xlabel='Quantization step (Athens: raw counts)',ylabel='Input bytes / HDF5 bytes')
    axes[1].set(xlabel='Encode throughput [MB/s]',ylabel='Input bytes / HDF5 bytes')
    axes[0].legend(); axes[1].legend()
    save_figure(fig, codec+'_benchmark')
    return df


def event_plot(record, steps, stem):
    x = record.data
    target = {'alboran':1700,'vinaroz':900,'teide':1000,'athens':3000}[record.name]
    ch = target-record.start_channel
    t = np.arange(x.shape[1])*record.dt
    rows, outputs = [], []
    for step in steps:
        row, out = benchmark(record, 'daspack', step)
        rows.append(row); outputs.append(out)
    df=save_results(rows,stem,[record])
    fig, ax=plt.subplots(2,3,figsize=(15,8))
    ax[0,0].plot(t,x[ch],color='black',lw=1,label='original')
    for step,out in zip(steps,outputs):
        ax[0,0].plot(t,out[ch],lw=.7,alpha=.7,label=f'step={step}')
    ax[0,0].set(xlabel='Time [s]',ylabel=record.unit,title=f'{record.name}: channel index {target}')
    ax[0,0].legend()
    center=int(np.argmax(np.abs(x[ch]-np.mean(x[ch]))))
    win=slice(max(0,center-150), min(x.shape[1],center+150))
    ax[0,1].plot(t[win],x[ch,win],color='black',label='original')
    for step,out in zip(steps,outputs):
        ax[0,1].plot(t[win],out[ch,win],'.-',ms=2,label=str(step))
    ax[0,1].set(xlabel='Time [s]',title='Zoom at largest excursion')
    for label,trace in [('original',x[ch]), *[(f'step={s}',out[ch]) for s,out in zip(steps,outputs)]]:
        f,p=signal.welch(trace,fs=1/record.dt,nperseg=min(1024,len(trace)))
        ax[0,2].semilogy(f,np.maximum(p,1e-25),label=label)
    ax[0,2].set(xlabel='Frequency [Hz]',ylabel='PSD [unit²/Hz]',title='Welch spectrum (extension of paper DFT)')
    ax[0,2].legend()
    vmax=max(float(np.percentile(np.abs(x),99)),1e-10)
    extent=[t[0],t[-1],record.start_channel+x.shape[0],record.start_channel]
    for col,data in enumerate([x,*[out.astype(float)-x for out in outputs]]):
        lim=vmax if col==0 else float(np.float32(steps[col-1]))/2
        im=ax[1,col].imshow(data,aspect='auto',cmap='RdBu_r',vmin=-lim,vmax=lim,extent=extent)
        ax[1,col].set(xlabel='Time [s]',ylabel='Channel index',title='Original' if col==0 else f'Error, step={steps[col-1]}')
        fig.colorbar(im,ax=ax[1,col],label=record.unit)
    save_figure(fig,stem)
    display(df[['requested_step','compression_factor','paper_word_factor','rmse','max_abs_error','reconstruction_snr_db']])
    return df


def inspect_one_block(stream):
    """Read a trusted, locally encoded, single-block DASP v1 stream for teaching.

    This is a format inspector, not a general decoder for untrusted inputs.
    Reconstruction is always verified through the real Rust decoder.
    """
    import struct
    def u32(off):
        return struct.unpack_from('<I', stream, off)[0]
    assert stream[:5] == b'DASP\x01'
    plen = u32(5)
    params = stream[9:9+plen]
    off = 9 + plen + 1
    qlen = u32(off)
    off += 4+qlen
    height, width, body_len = struct.unpack_from('<III',stream,off)
    off += 12
    assert u32(off) == 1, 'Teaching inspector expects one block'
    off += 4
    block_len = u32(off)
    off += 4
    sizes = struct.unpack_from('<IIII',stream,off)
    off += 16
    sections=[]
    for length in sizes:
        sections.append(stream[off:off+length]); off += length
    encoded, means, rows, cols = sections
    subbands=[]
    pos=0
    while pos < len(encoded):
        length = struct.unpack_from('<I',encoded,pos)[0]; pos+=4
        packed=np.frombuffer(encoded[pos:pos+length],dtype=np.uint8).copy();pos+=length
        subbands.append(compute.decompress_residuals(packed))
    residual=(np.block([[subbands[0],subbands[1]],[subbands[2],subbands[3]]])
              if len(subbands)==4 else subbands[0])
    dc=(np.cumsum(compute.decompress_residuals(np.frombuffer(means,dtype=np.uint8).copy())[:,0],dtype=np.int64)*16
        if means else np.zeros(height,dtype=np.int64))
    return dict(residual=residual, dc=dc, sizes=dict(zip(['residuals','means','row_coefs','col_coefs'],sizes)),
                row_symbols=np.frombuffer(rows,dtype=np.uint8), col_symbols=np.frombuffer(cols,dtype=np.uint8),
                shape=(height,width), params=list(params), block_len=block_len, body_len=body_len)
