"""Measured comparisons with the paper, using every channel in public event files.

This module never fills missing paper values by digitizing or inventing them.
Athens bounded-error comparisons remain unpaired until physical calibration exists.
"""
from __future__ import annotations
from dataclasses import replace
from datetime import datetime, timezone
from pathlib import Path
import gc
import hashlib
import json
import time
import zipfile

import h5py
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
from IPython.display import Markdown, display
import repro as r

OUT = r.RESULTS / 'paper_comparison'
FIG = r.FIGURES / 'paper_comparison'
for folder in (OUT, FIG):
    folder.mkdir(exist_ok=True)
PAPER_URL = 'https://arxiv.org/html/2507.16390v2'
CASE_SETTINGS = {'alboran': (.1, 1.), 'vinaroz': (.1, 1.), 'teide': (.1, 4.),
                 'athens': (None, 2., 8.)}
PAPER_VALUES = [
    ('alboran', .1, 6.6, 'Fig.9', 'nstrain'), ('alboran', 1., 14.4, 'Fig.9', 'nstrain'),
    ('vinaroz', .1, 5.7, 'Fig.10', 'nstrain'), ('vinaroz', 1., 11.6, 'Fig.10', 'nstrain'),
    ('teide', .1, 6.1, 'Fig.11', 'nstrain'), ('teide', 4., 10.9, 'Fig.11', 'nstrain'),
    ('athens', 0., 2.8, 'Sec.4.2', 'lossless'),
    ('athens', 2., 6.1, 'Fig.8', 'nstrain/s'), ('athens', 8., 9.7, 'Fig.8', 'nstrain/s'),
]


def paper_values():
    return pd.DataFrame(PAPER_VALUES, columns=['dataset', 'requested_step', 'paper_cf', 'paper_source', 'paper_unit'])


def load_case(name):
    """All channels and the full time range in each float file; Athens: event 60 s."""
    if name != 'athens':
        filename, _ = r.FILES[name]
        path = r.DATA_ROOT / filename
        with h5py.File(path) as f:
            attrs = {**r._attrs(f), **r._attrs(f['data'])}
            x = np.ascontiguousarray(f['data'][:])
        dt = float(attrs.get('dt_s', 1/float(attrs.get('sampling_rate', 100))))
        attrs.update(selection='all channels, entire public float file', preprocessing='none; unfiltered raw',
                     unit_basis='paper case association; file has no explicit unit attribute')
        return r.Record(name, x, dt, float(attrs.get('dx_m', 10)), 'nstrain', str(path), 0, 0, attrs)
    archive = r.DATA_ROOT / 'Athens_50Hz_20210923-070000.zip'
    cache = r.HERE / '.cache' / 'athens'
    cache.mkdir(parents=True, exist_ok=True)
    arrays, metadata = [], []
    with zipfile.ZipFile(archive) as z:
        names = sorted(n for n in z.namelist() if '_070633.' in n or '_070703.' in n)
        if len(names) != 2:
            raise ValueError('Expected the two adjacent Athens event excerpts')
        for name in names:
            path = cache / Path(name).name
            if not path.exists() or path.stat().st_size != z.getinfo(name).file_size:
                pending = path.with_suffix('.extracting')
                pending.write_bytes(z.read(name))
                pending.replace(path)
            with h5py.File(path) as f:
                ds = f['Acquisition/Raw[0]/RawData']
                arrays.append(ds[:].T)
                metadata.append(dict(member=name, raw=r._attrs(f['Acquisition/Raw[0]']), data=r._attrs(ds)))
    x = np.ascontiguousarray(np.concatenate(arrays, axis=1))
    return r.Record('athens', x, .02, 2., 'raw counts', str(archive), 0, 0,
                    dict(selection='all 12416 channels; two event files, 60 s', members=metadata,
                         calibration='unavailable: no conversion to nstrain/s', preprocessing='none'))


def run_cases():
    """32 fresh serial benchmarks: 9 case settings + six codecs at 4 reference settings."""
    rows, manifests = [], []
    source_snapshot = Path(__file__).read_bytes()
    (OUT/'measurement_source.py').write_bytes(source_snapshot)
    started = datetime.now(timezone.utc).isoformat()
    status = r.available_codecs()
    codecs = ['daspack', 'gzip', 'zstd', 'jpeg2000', 'zfp', 'h5turbopfor']
    missing = {k: status[k] for k in codecs if status[k].startswith('unavailable')}
    if missing:
        raise RuntimeError(f'Install required real codecs before running: {missing}')
    for name in CASE_SETTINGS:
        record = load_case(name)
        manifests.append(record.manifest())
        print(f'{name}: all-channel shape={record.data.shape}, dtype={record.data.dtype}', flush=True)
        local_rows = []
        refstep = None if name == 'athens' else 10**-1.5
        experiments = [('daspack', step) for step in CASE_SETTINGS[name]]
        if not any(codec == 'daspack' and step == refstep for codec, step in experiments):
            experiments.append(('daspack', refstep))
        experiments.extend((codec, refstep) for codec in codecs if codec != 'daspack')
        for codec, step in experiments:
            print(f'  {codec}, step={step}', flush=True)
            row, reconstructed = r.benchmark(record, codec=codec, step=step)
            del reconstructed
            row.update(data_scope='all_channels_public_event', profile='paper_case',
                       channels=record.data.shape[0], samples=record.data.shape[1],
                       duration_s=record.data.shape[1]*record.dt,
                       unit=record.unit, reference_setting=step == refstep,
                       nominal_encode_MB_s=record.data.size*(2 if name == 'athens' else 4)/1e6/row['encode_s'])
            rows.append(row); local_rows.append(row)
            pd.DataFrame(rows).to_csv(OUT / 'measurements_in_progress.csv', index=False)
            gc.collect()
        # Reuse the existing complete source/binary/environment audit machinery.
        r.save_results(local_rows, 'paper_case_'+name, [record])
        del record
        gc.collect()
    frame = pd.DataFrame(rows)
    assert len(frame) == 32 and frame.verified.all()
    frame.to_csv(OUT/'measurements.csv', index=False)
    pairs = pair_results(frame)
    pairs.to_csv(OUT/'paper_vs_measured.csv', index=False)
    manifest = dict(started_utc=started, finished_utc=datetime.now(timezone.utc).isoformat(),
                    scope='every local channel in event windows, not all 15 paper datasets',
                    case_settings=CASE_SETTINGS, repeats=r.REPEATS, block=r.BLOCK, levels=r.LEVELS, order=r.ORDER,
                    paper_url=PAPER_URL, baseline_filter='none',
                    reference_numerator='Athens 2 bytes/value; float cases 4 bytes/value (data remains float64)',
                    actual_numerator='actual source dtype bytes; full HDF5 container denominator',
                    records=manifests, helper_sha256=hashlib.sha256(source_snapshot).hexdigest(),
                    helper_source_snapshot='measurement_source.py',
                    raw_manifests=[f'../paper_case_{name}_{r.PROFILE}.json' for name in CASE_SETTINGS],
                    strict_reproduction=False)
    (OUT/'manifest.json').write_text(json.dumps(manifest, indent=2, ensure_ascii=False))
    (OUT/'measurements_in_progress.csv').unlink(missing_ok=True)
    return frame, pairs


def pair_results(frame):
    measured = frame[frame.codec == 'daspack'].copy()
    pairs = paper_values().merge(measured, on=['dataset','requested_step'], how='left', validate='one_to_one')
    assert pairs.verified.notna().all() and len(pairs) == 9
    pairs['comparable_error_budget'] = (pairs.dataset != 'athens') | (pairs.requested_step == 0)
    pairs['descriptive_gap_pct'] = np.where(pairs.comparable_error_budget,
                                            100*(pairs.paper_word_factor/pairs.paper_cf-1), np.nan)
    pairs['comparison_status'] = np.where(pairs.comparable_error_budget,
        'partial: data extent, filtering/backend not identical', 'unpaired: raw counts vs paper nstrain/s')
    return pairs


def save_plot(fig, filename):
    fig.tight_layout()
    fig.savefig(FIG/filename, dpi=150, bbox_inches='tight')
    plt.show()
    plt.close(fig)


def plot_cases(pairs):
    partial = pairs[pairs.comparable_error_budget].copy()
    labels = [f'{v.dataset}\n'+('lossless' if v.requested_step == 0 else f'step={v.requested_step:g}')
              for v in partial.itertuples()]
    pos = np.arange(len(partial))
    fig, ax = plt.subplots(1, 2, figsize=(15, 5))
    ax[0].bar(pos-.2, partial.paper_cf, .4, label='Paper reported')
    bars=ax[0].bar(pos+.2, partial.paper_word_factor, .4, label='Measured: nominal 16/32-bit numerator')
    ax[0].bar_label(bars, fmt='%.2f', fontsize=8, padding=3)
    ax[0].set_xticks(pos, labels, rotation=15)
    ax[0].set(ylabel='Compression factor', title='Partial comparisons: raw files, current Rice backend')
    ax[0].legend(fontsize=8)
    for name, group in pairs[pairs.dataset != 'athens'].groupby('dataset'):
        ax[1].plot(group.requested_step, group.max_abs_error, 'o-', label=name)
    steps=np.geomspace(.08, 5, 60)
    ax[1].plot(steps, steps/2, 'k--', label='Requested step / 2')
    ax[1].set_xscale('log'); ax[1].set_yscale('log')
    ax[1].set(xlabel='Quantization step [nstrain]', ylabel='Max absolute error [nstrain]', title='Bounds verified against the raw input')
    ax[1].legend(fontsize=8)
    save_plot(fig, 'paper_vs_measured.png')


def method_table(frame):
    reference=frame[frame.reference_setting].copy()
    assert len(reference) == 24
    reference.to_csv(OUT/'six_codecs_reference.csv', index=False)
    from matplotlib.lines import Line2D
    fig, axes=plt.subplots(1, 2, figsize=(13, 5.5))
    colors={name:plt.get_cmap('tab10')(i) for i,name in enumerate(reference.codec.unique())}
    markers={'alboran':'o','vinaroz':'s','teide':'^','athens':'o'}
    for ax, group, title in [(axes[0], reference[reference.dataset=='athens'], 'Athens: lossless, 60 s'),
                              (axes[1], reference[reference.dataset!='athens'], 'Strain: step=10^-1.5, all local channels')]:
        for codec, g in group.groupby('codec',sort=False):
            for index,v in enumerate(g.itertuples()):
                ax.scatter(v.nominal_encode_MB_s, v.paper_word_factor,
                           label=codec if index==0 else None, s=60,
                           color=colors[codec], marker=markers[v.dataset])
        ax.set(title=title,xlabel='Nominal 16/32-bit input throughput [MB/s]',ylabel='Nominal compression factor')
        ax.margins(x=.15,y=.2);ax.set_xlim(left=0);ax.legend(fontsize=7)
    codec_legend=axes[1].get_legend()
    axes[1].add_artist(codec_legend)
    axes[1].legend(handles=[Line2D([],[],marker=markers[name],color='black',linestyle='None',label=name)
                            for name in ('alboran','vinaroz','teide')],
                   loc='lower center',bbox_to_anchor=(.5,-.27),ncol=3,frameon=False,fontsize=8)
    save_plot(fig,'six_codecs_all_channels.png')
    return reference


def mechanisms():
    q=pd.read_csv(r.RESULTS/f'quantization_{r.PROFILE}.csv')
    wave=pd.read_csv(r.RESULTS/f'wavelet_{r.PROFILE}.csv')
    lpc=pd.read_csv(r.RESULTS/f'lpc_{r.PROFILE}.csv')
    entropy=pd.read_csv(r.RESULTS/f'entropy_{r.PROFILE}.csv')
    snr=pd.read_csv(r.RESULTS/f'window_snr_{r.PROFILE}.csv')
    assert (q.max_abs_error <= q.effective_step/2+1e-9).all()
    q['theory_mse']=q.effective_step**2/12
    q['mse_theory_ratio']=q.mse/q.theory_mse
    q.to_csv(OUT/'quantization_vs_theory.csv',index=False)
    fits=snr.groupby('dataset',sort=False).first().reset_index()[['dataset','k','r2','unit','signal_window','noise_window']]
    fits['paper_k']=fits.dataset.map({'teide':.013,'athens':.034})
    fits['paper_r2']=fits.dataset.map({'teide':.95,'athens':.87})
    fits['status']=fits.dataset.map({'teide':'not reproduced: raw signal and different windows/dither',
                                    'athens':'not comparable: uncalibrated counts and different windows/dither'})
    fits.to_csv(OUT/'snr_fit_comparison.csv',index=False)
    quantized=float(entropy.loc[entropy.stage=='quantized','variance'].iloc[0])
    residual=float(entropy.loc[entropy.stage=='actual_residual','variance'].iloc[0])
    summary=dict(quantization_bound_passed=True, max_mse_theory_relative_difference_pct=float(100*np.max(np.abs(q.mse_theory_ratio-1))),
                 residual_variance_reduction_pct=100*(1-residual/quantized),
                 best_wavelet_levels=int(wave.loc[wave.compression_factor.idxmax(),'levels']),
                 best_lpc_configuration={k:int(lpc.loc[lpc.compression_factor.idxmax(),k]) for k in ['levels','order']},
                 snr_paper_fit_reproduced=False,
                 note='Mechanism experiments use the separately documented quick subsets; not the all-channel measurements.')
    (OUT/'mechanism_checks.json').write_text(json.dumps(summary,indent=2))
    return q, fits, summary


def markdown_table(frame):
    """No optional tabulate dependency needed."""
    def fmt(v):
        if v is None or (isinstance(v,(float,np.floating)) and not np.isfinite(v)):
            return '—'
        if isinstance(v,(float,np.floating)):
            return f'{v:.3f}'
        return str(v).replace('|','/').replace('\n',' ')
    header='| '+' | '.join(frame.columns)+' |'
    rule='| '+' | '.join('---' for _ in frame.columns)+' |'
    rows=['| '+' | '.join(fmt(v) for v in row)+' |' for row in frame.itertuples(index=False,name=None)]
    return '\n'.join([header,rule,*rows])


def write_report(frame, pairs, q, fits, checks):
    partial=pairs[pairs.comparable_error_budget].copy()
    numeric=partial[['dataset','requested_step','paper_cf','paper_word_factor','compression_factor','descriptive_gap_pct','max_abs_error']].copy()
    numeric.columns=['案例','Δ（0=无损）','论文倍数','本机16/32位参考倍数','本机实际dtype倍数','描述性差异%','最大误差']
    positive=partial[partial.descriptive_gap_pct>=0]
    largest=partial.loc[partial.descriptive_gap_pct.abs().idxmax()]
    findings=(f'在误差预算可对齐、但其他条件尚未完全一致的{len(partial)}条对照中，'
              f'{len(positive)}条描述性差异为+{positive.descriptive_gap_pct.min():.2f}%至'
              f'+{positive.descriptive_gap_pct.max():.2f}%；最大偏差是'
              f'{largest.dataset}在Δ={largest.requested_step:g}时的{largest.descriptive_gap_pct:.2f}%。'
              '这些数字不是预设的复现合格阈值，也不表示性能改进。')
    quick_frames=[pd.read_csv(r.RESULTS/f'event_{name}_{r.PROFILE}.csv') for name in CASE_SETTINGS]
    quick_methods=pd.read_csv(r.RESULTS/f'all_methods_{r.PROFILE}.csv')
    quick_frames.append(quick_methods[(quick_methods.dataset=='athens') & (quick_methods.codec=='daspack') &
                                     (quick_methods['mode']=='lossless')])
    quick=pd.concat(quick_frames,ignore_index=True)[['dataset','requested_step','paper_word_factor']]
    quick=quick.rename(columns={'paper_word_factor':'quick_subset_cf'})
    extent=pairs[['dataset','requested_step','paper_word_factor']].merge(quick,on=['dataset','requested_step'],
                                                                      validate='one_to_one')
    extent['full_vs_quick_pct']=100*(extent.paper_word_factor/extent.quick_subset_cf-1)
    extent.to_csv(OUT/'extent_sensitivity.csv',index=False)
    reference=frame[frame.reference_setting]
    winners=[]
    for name,g in reference.groupby('dataset',sort=False):
        best=g.loc[g.paper_word_factor.idxmax()];fast=g.loc[g.nominal_encode_MB_s.idxmax()]
        winners.append(dict(案例=name,最高参考压缩比方法=best.codec,参考倍数=best.paper_word_factor,
                            最高参考吞吐量方法=fast.codec,参考MB每秒=fast.nominal_encode_MB_s))
    winner_frame=pd.DataFrame(winners)
    table=frame[['dataset','codec','requested_step','paper_word_factor','nominal_encode_MB_s','max_abs_error']].copy()
    table.to_csv(OUT/'report_measurements.csv',index=False)
    lines=[
        '# DASPack论文复现与实测对照',
        '',
        '本轮完成32组全通道事件窗口实测，其中9组对应论文应用案例设置；四个共同参考设置下比较六种真实编码器，共24组（与9组中的Athens无损重叠1组）。所有测量均通过往返/误差界检查。',
        '',
        '结论：当前DASPack的固定精度与可逆链得到验证；压缩率可与论文报告值作条件受限的数值对照，尚未完成全15数据集的严格数值复现。SNR拟合未重现论文结果。',
        '', findings,
        '',
        '## 实验设置与可比性',
        '',
        '- Alboran：5984通道×6000样本，100Hz、60秒；Vinaroz：3488×12000，100Hz、120秒；Teide：2176×12000，100Hz、120秒。三个文件均保留本地float64原值，不添加未知滤波。',
        '- Athens：12416通道×3000样本，50Hz、60秒，拼接07:06:33和07:07:03两段；保留int16。物理单位换算未确认，有损2/8仅为raw counts。',
        '- Teide案例按9G文件内部2021-10-26时间和2176通道与图11关联；文件名含2025年，仍需作者确认完整来源及通道映射。',
        '- DASCoder：单线程、2000×2000块、一级小波、order=2；预热一次后三次计时中位数。order表示两个历史项；论文“两个LPC系数”的措辞仍有解释空间。',
        '- 分母包含完整HDF5文件。实际压缩比按实际dtype；参考压缩比按Athens16位、浮点案例32位的分子折算，但输入不改为float32。参考吞吐量也按相同位宽折算。',
        '- 时间含量化、编码、HDF5容器与缓存I/O；原始文件读取在计时外，无fsync。不是裸算法速度，也不是持久化磁盘带宽。',
        '- 基线沿用repro.py的明确参数：gzip6、zstd3单线程、可逆JPEG2000、ZFP accuracy=Δ/2、原始H5TurboPFor filter62016。相同最大误差预算不等于各方法实际误差完全相同。',
        '',
        '## 与论文图8–11的数值对照',
        '',
        markdown_table(numeric),
        '',
        '**描述性差异% = (本机参考压缩比/论文压缩比−1)×100，仅描述两个报告数的差异，不是复现误差或改进率。** 原图过滤/显示流程及其与编码的先后关系、通道/时间范围和熵编码后端尚未完全确认，不能据正差值宣称超过论文方法，也不能单独把差异归因于过滤。',
        '',
        'Athens有损的论文单位为nstrain/s，本机为raw counts，下面并列展示但不计算差异百分比：',
        '',
        markdown_table(pairs[~pairs.comparable_error_budget][['dataset','requested_step','paper_cf','paper_unit','paper_word_factor','unit','max_abs_error']]),
        '',
        '![案例压缩比与误差界](figures/paper_comparison/paper_vs_measured.png)',
        '', '## 数据范围的敏感性：256通道子集与全通道', '',
        markdown_table(extent), '',
        '两列都采用相同16/32位参考分子。quick浮点事件为目标通道附近256通道、完整时间轴；Athens也为相同60秒内的256通道。全通道后的倍数变化表明，子集结果不能直接替代整段文件结果；差异同时涉及信号统计和块/旁信息结构，不能只归因于通道数。',
        '',
        '## 六种方法的本地参考设置对比',
        '',
        markdown_table(winner_frame),
        '',
        '以上结论只适用于本地四个固定事件窗口。浮点参考Δ=10^-1.5，Athens为无损；不跨不同步长平均后排名。H5TurboPFor为本机新编译的原作者插件，版本、chunk与半字布局未必与论文相同。',
        '本轮三个浮点案例均由DASPack取得最高压缩比，ZFP取得最高参考吞吐量；Athens无损则JPEG2000压缩比略高、H5TurboPFor吞吐量最高。本轮未完全重现论文的算法排序，不能把不同实现与数据条件下的排名变化解释成对原论文结论的直接否定。',
        '',
        '![六方法全通道实测](figures/paper_comparison/six_codecs_all_channels.png)',
        '',
        '## 量化、小波、LPC与熵编码机制',
        '',
        f'- 量化最大误差均满足有效f32步长Δ/2。MSE相对Δ²/12的最大偏离为{checks["max_mse_theory_relative_difference_pct"]:.3f}%。',
        f'- Vinaroz教学子集从量化整数到实际预测残差，方差下降{checks["residual_variance_reduction_pct"]:.2f}%；该结果含去均值、小波与LPC，不能把全部收益单归因于LPC。',
        f'- 本次层数消融中最高压缩比对应levels={checks["best_wavelet_levels"]}；LPC消融最高配置为{checks["best_lpc_configuration"]}。这是此子集实测，不证明所有数据的全局最优。',
        '- 当前源码默认Golomb–Rice，而论文使用算术编码和尾部Golomb；本次未实现论文的历史算术后端。这是限制绝对倍数对齐的重要实现差异。',
        '',
        '## SNR拟合对照：尚未复现',
        '',
        markdown_table(fits),
        '',
        'Teide的原始信号、信号/噪声窗口及subtractive uniform dither规则与原文未对齐，拟合水平不同，不能把k差异解释为编码器性能差异。Athens还缺物理标定。全数组重建SNR也不能替代论文图13的窗功率SNR。',
        '',
        '## 仍需补齐的条件',
        '',
        '其余11个基准数据集及原文随机5分钟选区、图2–5的确切Vinaroz事件、图9–11的精确过滤与显示范围、Athens标定和通道映射、图13窗口/dither细节、历史熵编码后端与运行环境。未从图6–7散点估读缺失数值，也未虚构速度逐点基准。',
        '',
        '## 结果与运行',
        '',
        '- [全通道数值对照notebook](13_paper_result_comparison.ipynb)',
        '- [32组原始测量](results/paper_comparison/measurements.csv)',
        '- [9组论文配对表](results/paper_comparison/paper_vs_measured.csv)',
        '- [24组六方法共同参考设置](results/paper_comparison/six_codecs_reference.csv)',
        '- [数据选区、hash与运行清单](results/paper_comparison/manifest.json)',
        '- [SNR对照](results/paper_comparison/snr_fit_comparison.csv)',
        '',
        '从项目根目录执行：`paper_reproduction/.venv/bin/python paper_reproduction/run_notebooks.py "13_*.ipynb"`。13会重跑全通道实验；机制对照需先运行02–05与11。',
        '',
        f'原文来源：[Seguí et al., arXiv v2]({PAPER_URL})，§3.2、§4.1–4.2、§5.3–5.4及图8–13；DOI:10.1093/gji/ggaf397。论文值与实测值在CSV中分列保存。',
        '',
    ]
    report=r.HERE/'PAPER_COMPARISON_REPORT.md'
    report.write_text('\n'.join(lines))
    verification=dict(measurements=32, paper_cases=9, same_error_budget_partial_pairs=7,
                      unpaired_unit_mismatch_cases=2, six_codecs_reference_measurements=24,
                      all_roundtrips_and_bounds_verified=bool(frame.verified.all()),
                      strict_reproduction=False, report=str(report), checked_utc=datetime.now(timezone.utc).isoformat())
    (OUT/'verification.json').write_text(json.dumps(verification,indent=2))
    return report
