"""Generate readable notebooks; run_notebooks.py executes and preserves outputs."""
from pathlib import Path
import textwrap
import nbformat as nbf

HERE=Path(__file__).resolve().parent
BOOT='''
from pathlib import Path
import sys
import importlib
here = Path.cwd()
if (here / 'paper_reproduction' / 'repro.py').exists():
    here = here / 'paper_reproduction'
if not (here / 'repro.py').exists():
    raise RuntimeError('请从项目根目录或 paper_reproduction 启动 notebook')
sys.path.insert(0, str(here))
importlib.invalidate_caches()
import repro
if Path(repro.__file__).resolve() != (here / 'repro.py').resolve():
    raise RuntimeError(f'加载了其他目录的repro.py：{repro.__file__}，请重启内核并从当前项目运行。')
repro = importlib.reload(repro)
from repro import *
%matplotlib inline
print('Python:', sys.executable)
print('Helper:', repro.__file__)
print('Profile:', PROFILE, '| Local extension:', compute.__file__)
'''
CITE='''
参考：Seguí et al. (2025), *DASPack: Controlled Data Compression for Distributed Acoustic Sensing*，
[论文 DOI](https://doi.org/10.1093/gji/ggaf397)，[arXiv v2](https://arxiv.org/abs/2507.16390v2)。
原文通过用户 Zotero 获取：条目 `3VPJGQSF`，PDF `YBCYK53Q`，34 页。
来源与复现边界见 [README](README.md) 和 [方法对应表](references/paper_mapping.md)。
'''
COMMON='''
本实验使用当前目录源码编译的 DASPack。默认 quick 使用固定真实数据子集；`DASPACK_PROFILE=full` 使用全部本地数据。
quick 与 full 均不能代替论文全部 15 数据集、随机 5 分钟窗口的原始基准。
计时含 HDF5 写入/读取、量化、元数据与操作系统缓存 I/O；预热一次后取三次中位数，MB/s 使用十进制。
`compression_factor` 的分子是实际输入数组字节数；`paper_word_factor` 仅将分子按论文 16/32 位宽折算，不能视为严格复现值。
所有曲线来自实际编码、解码及断言，不使用虚构结果。图表英文标注便于跨平台显示，讲解使用中文。
'''

def md(s):return nbf.v4.new_markdown_cell(textwrap.dedent(s).strip())
def code(s):return nbf.v4.new_code_cell(textwrap.dedent(s).strip())
def write(name,title,body):
    nb=nbf.v4.new_notebook(cells=[md('# '+title+'\n\n'+CITE),md(COMMON),code(BOOT),*body])
    nb.metadata={'kernelspec':{'display_name':'DASPack reproduction (Python 3.11)', 'language':'python','name':'daspack-repro'},
                 'language_info':{'name':'python','version':'3.11'}}
    nbf.write(nb,HERE/name)

write('00_start_here.ipynb','论文复现导航、数据与环境审计',[
md('''
## 阅读顺序与论文范围
1. `01` 无损模式；`02` 固定精度量化（§3.2、图1）。
2. `03` 可逆小波；`04` LPC 与消融（§3.3–3.5、图2–5）；`05` 当前熵编码实现（§3.6）。
3. `06–10` 分别研究 gzip、zstd、JPEG2000、ZFP、H5TurboPFor，与 DASPack 比较。
4. `11` 重做真实事件的波形、误差图、频谱与 SNR 分析（图8–11、13）。
5. `12` 独立运行汇总，绘制效率—速度图、精度曲线和并行性能（图6–7、12）。
6. `13` 使用完整案例通道逐项比对论文数值，生成实测差异、数据范围敏感性和SNR对照报告。

## 严格区分三个层次
- **算法复现**：量化误差界、可逆小波、实际 DASCoder 往返、预测参数消融可验证。
- **应用案例复现**：配套真实数据中重做波形、频谱与误差图，记录子集和处理范围。
- **论文数值复现**：尚不具备全部 15 个数据集及相同实现；不能声称重现全部压缩倍数与速度。

论文中的六种编码器互相独立。用 DASPack 替代 gzip/ZFP 等会改变算法，因此各基线调用各自真实实现，
统一使用 DASPack 的量化语义和误差验证框架。H5TurboPFor使用本地构建的原作者插件；缺少构建产物时明确记录缺项。
'''),
code('''
print(pd.Series(available_codecs(), name='capability'))
records = [load_record(n) for n in ['athens','alboran','vinaroz','teide']]
display(pd.DataFrame([dict(name=r.name, shape=r.data.shape, dtype=str(r.data.dtype),
                           dt=r.dt, dx=r.dx, unit=r.unit, source=r.source) for r in records]))
save_results([], 'inventory', records)
'''),
md('''
## 数据核对结果
- Alboran、Vinaroz、Teide 文件轴向为 `(channel, time)`，本地 `data` 是 float64。
- Athens HDF5 是 `(time, channel)`，读取时转置。其元数据为 50 Hz、2 m 间距；论文表1写 200 Hz、7424 通道，
  配套文件有 12416 通道。quick 拼接 07:06:33 与 07:07:03 两段，覆盖 07:06:54 事件。
- Athens 的 `RawDataUnit` 是复合原始单位，未提供可确认的物理换算。2/8 的实验步长在本复现中是 **raw counts**，
  不冒充论文图8的 2/8 nstrain/s。精确重画图8、13需取得原始标定系数。
- `9G_P_20250606-115735_RAW.h5` 文件名与内部 2021-10-26 时间不同，以内部属性记录；
  论文图11的正文与图注也存在数据集14/15标号不一致，故使用地点 `teide` 命名。
- 缺少 Vinaroz 2023-07-20 原图2–4对应事件；这里只能用同站点 2023-06-09 配套事件演示机制。
'''),
code('''
for rec in records:
    print(rec.name, json.dumps(rec.metadata, ensure_ascii=False, indent=2))
source_excerpt('src/pybindings.rs', 'fn encode', 48)
'''),
md('''
## 源码与论文的关键差异
当前 `src/codec/blocks.rs` 默认调用 `compress_residuals_rice`；`extentropy` 特性中的算术/ANS 相关模块
没有接入 DASCoder 默认路径。打开该 feature 也不能将本实验自动变成论文编码器。
Python `.pyi` 内有已注释掉的函数声明，应以 `src/pybindings.rs` 和运行时导出为准。
本系列只调用实际存在的接口；LPC 中间结果从本地生成的可信码流提取。
''')])

write('01_daspack_lossless.ipynb','DASPack 无损模式与分块往返',[
md('''
## 原理与源码
无损指逐值、dtype、shape 均相同。当前 Python 无损入口只接受 int32；Athens 原始 int16 先无损提升到 int32，
HDF5 保存原始 dtype 并在读取时恢复。大小分子仍按原始 int16 的两个字节计算。
浮点数据舍入为整数后不属于对原始浮点的无损压缩。

`DASCoder.encode` 将参数、量化器种类、shape 与 body 写入自描述 `DASP` 码流；decode 从头部恢复这些信息。
块内的均值存为旁信息，分块并行不会改变精确还原要求。`levels=0, order=0` 仍包含默认去均值及旁信息，
不是完全裸 Rice 编码。
'''),code("source_excerpt('src/codec/dascoder.rs', 'pub fn encode', 45)\nsource_excerpt('src/codec/blocks.rs', 'fn remove_row_means', 23)"),
code('''
rec=load_record('athens')
rows=[]
for levels,order in [(0,0),(0,2),(1,0),(1,2),(2,2)]:
    row,out=benchmark(rec,step=None,levels=levels,order=order)
    assert out.dtype==rec.data.dtype
    np.testing.assert_array_equal(rec.data,out)
    rows.append(row)
df=save_results(rows,'lossless',[rec])
display(df[['levels','order','compression_factor','encode_MB_s','max_abs_error']])
fig,axes=plt.subplots(1,2,figsize=(10,4))
labels=[f'L{r.levels}/P{r.order}' for r in df.itertuples()]
axes[0].bar(labels,df.compression_factor);axes[0].set(ylabel='Input bytes / HDF5 bytes')
axes[1].bar(labels,df.encode_MB_s);axes[1].set(ylabel='Encode [MB/s]')
save_figure(fig,'lossless_ablation')
'''),md('''
## 如何解释
误差必须严格等于零。压缩比低于 1 表示文件比原数组大，并不是实验失败。
比较波形相关性与旁信息开销时，应观察完整码流大小，不只看残差方差。
论文 Athens 无损约 2.8×来自另一数据范围与实现，不能作为这张子集图的断言阈值。
''')])

write('02_controlled_quantization.ipynb','固定精度量化、误差界与噪声模型',[
md(r'''
## 论文式(1)、图1与§5.3
$\hat x=\Delta\,\mathrm{round}(x/\Delta)$，在有限数值且整数变换不溢出的条件下，
$|\hat x-x|\le\Delta/2$。误差近似均匀分布时，$\mathrm{Var}(e)\simeq\Delta^2/12$；
大步长、低振幅或强结构数据不必满足白噪声假设。

源码 `UniformQuantizer.step` 是 **f32**，故验证使用实际 `float32(step)`；Rust 的半整数舍入远离零，
与 NumPy 的 ties-to-even 不同。实验共享 `rust_round`，并检查整数动态范围，避免饱和导致误差界失效。
'''),code("source_excerpt('src/codec/lossy.rs','impl Quantizer for UniformQuantizer',38)"),
code('''
rec=load_record('alboran',event=True)
x=rec.data
ch=1700-rec.start_channel
t=np.arange(x.shape[1])*rec.dt
rows=[]; outputs=[]
for step in [.01,.1,.25,1.]:
    row,out=benchmark(rec,step=step)
    row['variance_over_delta2']=float(np.var(out-x))/float(np.float32(step))**2
    rows.append(row);outputs.append(out)
df=save_results(rows,'quantization',[rec]);display(df)
# The tie behavior is verified through the actual Rust codec.
ties=np.array([[-1.5,-.5,.5,1.5]],dtype=np.float64)
coder=DASCoder(threads=1)
y=coder.decode(coder.encode(ties,Quantizer.Uniform(1.),levels=0,order=0))
np.testing.assert_array_equal(y,rust_round(ties))
print('Rust ties:',y,'| NumPy ties:',np.round(ties))
fig,ax=plt.subplots(2,2,figsize=(12,7))
ax[0,0].plot(t[:1800],x[ch,:1800],label='original',c='black')
for step,out in zip([.01,.1,.25,1.],outputs):
    ax[0,0].plot(t[:1800],out[ch,:1800],alpha=.65,label=str(step))
ax[0,0].legend();ax[0,0].set(xlabel='Time [s]',ylabel='nstrain')
e=(outputs[1]-x)/float(np.float32(.1))
ax[0,1].hist(e.ravel(),bins=60,density=True);ax[0,1].set(xlabel='Error / effective step',ylabel='Density')
ax[1,0].loglog(df.effective_step,df.mse,'o-',label='Measured MSE')
ax[1,0].loglog(df.effective_step,df.effective_step**2/12,'--',label='Delta²/12')
ax[1,0].legend();ax[1,0].set(xlabel='Effective step',ylabel='MSE')
ax[1,1].semilogx(df.effective_step,df.compression_factor,'o-');ax[1,1].set(xlabel='Effective step',ylabel='Compression factor')
save_figure(fig,'quantization')
'''),md('''
## 结果边界
第一幅图沿用图1的量化对比形式，但本地文件窗口和原图取样位置未完全公开，不能逐像素对齐。
所有误差以原始数据为参照；先计算量化参考值再与解码输出严格比对，能够检测量化之后的编码链是否引入额外误差。
''')])

write('03_reversible_wavelet.ipynb','整数 5/3 小波与可逆子带',[
md('''
## §3.4：为什么是整数 5/3
lifting 先预测奇数点并记录差值，再更新偶数点，最后以低频/高频分组排列。预测与更新只使用整数移位，
逆变换按相反顺序执行，能精确恢复。当前源码采用周期边界；这是复现时需要固定的实现细节。
二维变换先沿每行（时间）再沿每列（空间），低/高频组合成四个子带。

这里直接调用当前 Rust 导出的变换函数，不以 PyWavelets 的边界模式替代。
'''),code("source_excerpt('src/core/wavelets.rs','pub fn fwd_txfm_1d_inplace',33)"),
code('''
rec=load_record('vinaroz')
q,step=quantize(rec.data[:128,:512],.1)
w=compute.fwd_dwt_txfm_2d(q)
back=compute.inv_dwt_txfm_2d(w)
np.testing.assert_array_equal(q,back)
# Odd dimensions exercise the actual implementation, not a duplicate formula.
odd=q[:127,:511].copy()
np.testing.assert_array_equal(compute.inv_dwt_txfm_2d(compute.fwd_dwt_txfm_2d(odd)),odd)
fig,ax=plt.subplots(1,3,figsize=(14,4))
for a,data,title in zip(ax,[q,w,back-q],['Quantized input','Integer 5/3 coefficients','Reconstruction error']):
    lim=max(1,float(np.percentile(np.abs(data),98)))
    im=a.imshow(data,aspect='auto',cmap='RdBu_r',vmin=-lim,vmax=lim)
    a.set(title=title,xlabel='Time / coefficient index',ylabel='Channel / coefficient index')
    fig.colorbar(im,ax=a)
ax[1].axvline(q.shape[1]//2,c='k',lw=.7);ax[1].axhline(q.shape[0]//2,c='k',lw=.7)
save_figure(fig,'wavelet_subbands')
rows=[]
for levels in [0,1,2,3]:
    row,_=benchmark(rec,step=.1,levels=levels,order=2)
    rows.append(row)
df=save_results(rows,'wavelet',[rec]);display(df[['levels','compression_factor','encode_MB_s','max_abs_error']])
fig,ax=plt.subplots(figsize=(7,4));ax.plot(df.levels,df.compression_factor,'o-')
ax.set(xlabel='Wavelet levels',ylabel='Compression factor');save_figure(fig,'wavelet_levels')
'''),md('''
## 与论文结论对照
论文§5.4报告一级小波已去除多数冗余，多级未改善压缩效率。这是数据相关的观察，
本次曲线允许与论文趋势不同。量化后的整数往返必须严格成立，与压缩比高低无关。
''')])

write('04_lpc_and_pipeline.ipynb','LPC 预测、真实码流剖析与消融实验',[
md(r'''
## §3.5、图2–5：把可预测信息转为残差
线性预测以历史样本估计当前样本，保存 $r_t=x_t-\hat x_t$ 和量化后的系数。
解码用相同系数递推恢复数据。源码先求自相关与 Levinson–Durbin 系数，将其量化为8位，再计算整数预测残差。
因此系数被量化不意味着数据有额外损失：编码、解码使用同一组系数。

源码在每行的低通列范围做时间预测，再在每列的低通行范围做空间预测；逆序恢复。
`order` 同时作用于两个轴，Python API 不能独立指定时间/空间阶数，无法完整表达论文讨论中的非对称阶数组合。
`order+1` 包含首项，所以这里固定 `order=2`，将“两个 LPC 系数”解释为两个历史项；原文措辞有歧义，消融列出其他阶数。

`.pyi` 中 `predict_block` 在实际绑定里被注释；这里读取真实码流的残差段，避免调用不存在的接口或用 Python 模型冒充 Rust 模型。
'''),code("source_excerpt('src/core/prediction.rs','pub fn predict_diff',70)\nsource_excerpt('src/core/lpctool.rs','pub fn get_coefs_and_residuals',13)"),
code('''
rec=load_record('vinaroz')
q,_=quantize(rec.data[:128,:512],.1)
coder=DASCoder(threads=1)
s=coder.encode(q,Quantizer.Lossless(),blocksize=q.shape,levels=1,order=2)
np.testing.assert_array_equal(coder.decode(s),q)
parts=inspect_one_block(s)
demeaned=(q.astype(np.int64)-parts['dc'][:,None]).astype(np.int32)
w=compute.fwd_dwt_txfm_2d(demeaned)
residual=parts['residual']
print('Actual block sections [bytes]:',parts['sizes'])
fig,ax=plt.subplots(2,3,figsize=(14,7))
for j,(name,array) in enumerate([('Demeaned input',demeaned),('Wavelet',w),('Wavelet + LPC residual',residual)]):
    lim=max(1,float(np.percentile(np.abs(array),98)))
    im=ax[0,j].imshow(array,aspect='auto',cmap='RdBu_r',vmin=-lim,vmax=lim);fig.colorbar(im,ax=ax[0,j])
    ax[0,j].set(title=name,xlabel='Time / coefficient index',ylabel='Channel / coefficient index')
    ax[1,j].hist(array.ravel(),bins=100,density=True,log=True)
    ax[1,j].set(xlabel='Integer amplitude',ylabel='Density (log)',title=f'Variance={np.var(array):.2g}')
save_figure(fig,'pipeline_residuals')
rows=[]
for levels in [0,1]:
    for order in [0,1,2,3,4]:
        row,_=benchmark(rec,step=.1,levels=levels,order=order)
        rows.append(row)
df=save_results(rows,'lpc',[rec])
display(df[['levels','order','compression_factor','encode_MB_s']])
fig,ax=plt.subplots(1,2,figsize=(11,4))
for levels,g in df.groupby('levels'):
    ax[0].plot(g.order,g.compression_factor,'o-',label=f'levels={levels}')
    ax[1].plot(g.order,g.encode_MB_s,'o-',label=f'levels={levels}')
ax[0].set(xlabel='LPC order',ylabel='Compression factor');ax[1].set(xlabel='LPC order',ylabel='Encode [MB/s]')
for a in ax:a.legend()
save_figure(fig,'lpc_ablation')
'''),md('### f-k 频谱诊断\n额外关闭小波，仅比较LPC前后仍在通道—时间坐标中的数组，避免把子带索引误作时空坐标。'),code("# Fig.3-style f-k diagnostic: LPC only, so both arrays remain in channel-time coordinates.\nstream_lpc=coder.encode(q,Quantizer.Lossless(),blocksize=q.shape,levels=0,order=2)\nnp.testing.assert_array_equal(coder.decode(stream_lpc),q)\nlpc_only=inspect_one_block(stream_lpc)['residual']\nfreq=np.fft.fftshift(np.fft.fftfreq(q.shape[1],d=rec.dt))\nwave_number=np.fft.fftshift(np.fft.fftfreq(q.shape[0],d=rec.dx))\nfig,axes=plt.subplots(1,2,figsize=(12,4))\nfor ax,array,title in zip(axes,[demeaned,lpc_only],['Before LPC','LPC-only residual']):\n    spectrum=np.abs(np.fft.fftshift(np.fft.fft2(array)))**2\n    db=10*np.log10(np.maximum(spectrum,1e-20))\n    im=ax.imshow(db,aspect='auto',origin='lower',extent=[freq[0],freq[-1],wave_number[0],wave_number[-1]],\n                 cmap='magma',vmin=0,vmax=100)\n    ax.set(title=title,xlabel='Temporal frequency [Hz]',ylabel='Spatial frequency [cycles/m]')\n    fig.colorbar(im,ax=ax,label='Power [dB, reference=1]')\nsave_figure(fig,'lpc_fk_spectrum')"),md('''
## 结果解释
残差方差下降有利于编码，但并不保证完整文件更小：每个块还需保存均值、系数、shape与长度。
旁信息量随阶数、块数变化，实际压缩比是最终判据。图2–5所用原始事件并非本配套 Vinaroz 事件，
这里复现处理机理和图的分析方式，不能将该图标记为原论文图的数值重现。
''')])

write('05_entropy_coding.ipynb','熵编码：论文算术编码与当前 Golomb–Rice 路径',[
md(r'''
## §3.6 与代码版本差异
论文以每通道高斯概率模型进行算术编码并用 k-exponential Golomb 处理尾部；
当前 `BlockProcessor` 默认调用逐行 Golomb–Rice。Rice 将带符号整数映射为非负整数，
再以商的可变长度码与余数的 $k$ 位二进制表示编码。逐行选择参数 $k$，保存头部与长度。

因此本 notebook 验证**当前源码路径**，不能把它命名为论文算术编码的严格复现。
样本直方图的离散 Shannon 熵只是忽略顺序的经验下界，不能直接预测带元数据的文件大小。
'''),code("source_excerpt('src/core/entropy.rs','pub fn compress_residuals_rice',55)\nsource_excerpt('src/codec/blocks.rs','// 3. Compress residual sub-bands',12)"),
code('''
rec=load_record('vinaroz')
q,_=quantize(rec.data[:128,:512],.1)
coder=DASCoder(threads=1)
stream=coder.encode(q,Quantizer.Lossless(),blocksize=q.shape,levels=1,order=2)
p=inspect_one_block(stream)
rows=[]
for name,array in [('quantized',q),('demeaned',(q.astype(np.int64)-p['dc'][:,None]).astype(np.int32)),('actual_residual',p['residual'])]:
    packed=compute.compress_residuals(np.ascontiguousarray(array),0.)
    back=compute.decompress_residuals(packed)
    np.testing.assert_array_equal(back,array)
    _,counts=np.unique(array,return_counts=True);prob=counts/counts.sum()
    entropy=-np.sum(prob*np.log2(prob))
    rows.append(dict(stage=name,variance=float(np.var(array)),empirical_entropy_bpv=float(entropy),
                     rice_bpv=8*packed.nbytes/array.size,rice_bytes=packed.nbytes))
df=pd.DataFrame(rows);df.to_csv(RESULTS/f'entropy_{PROFILE}.csv',index=False);display(df)
fig,ax=plt.subplots(1,2,figsize=(11,4))
df.plot.bar(x='stage',y=['empirical_entropy_bpv','rice_bpv'],ax=ax[0],rot=15)
ax[0].set(ylabel='Bits / value')
ax[1].bar(p['sizes'].keys(),p['sizes'].values());ax[1].set(ylabel='Actual section bytes')
save_figure(fig,'entropy_and_side_information')
'''),md('''
## 注意
把全部残差作为一个 Rice 数组测量，是编码器教学诊断；真实 DASCoder 还会按子带分别编码，并保存其他旁信息。
两者大小不应相等。`compress_residuals` 中名为 `tail_cut` 的参数在当前绑定中被忽略，不可据此宣称启用了论文的尾部分布模型。
''')])

baselines=[
('06_gzip.ipynb','gzip','gzip：统一量化后的通用无损基线','''
gzip 在这里通过 HDF5 内置 DEFLATE level 6 运行，chunk 为最多 256×1024。\n
有损比较先使用与 DASPack 一样的 f32 步长和 Rust 舍入语义转为 int32，再无损 gzip，读取时逆量化。
这样比较的是同一个误差预算下的不同存储后端。Athens 无损先提升 int32，为所有整数后端提供同一输入；
这比专门按 int16 编码更保守，会影响 gzip 的成绩。使用明确可审计的 int32，避免依据最大绝对值选择 dtype 时的边界溢出。
'''),
('07_zstd.ipynb','zstd','zstd：统一量化后的字典压缩基线','''
使用真正的 `zstandard` level 3、`threads=0`（单线程）压缩 C-order int32 字节；结果及解码参数存入 HDF5。
论文没有在本摘录中给出可完全重建的 zstd 容器/等级设置，因此这是一项参数明确的基线复现。
不得将其替换为 gzip 或 Blosc 后仍标成 zstd。与 DASPack 共用量化、整数动态范围检查和逐值断言。
'''),
('08_jpeg2000.ipynb','jpeg2000','JPEG2000：可逆图像编码与外部量化','''
使用 `imagecodecs` 的真实 OpenJPEG 后端，`reversible=True, numthreads=1`。
有损只来自外部统一量化，JPEG2000 本身按可逆模式工作。这与库中 `benchmark/compression_methods.py` 的策略一致。
输入为带符号 int32，限定幅度避免 OpenJPEG 的有效精度限制；逐值往返会检测编码器是否截断。
图像编码关注二维相关性，但 DAS 的时间与空间相关性可能很不对称，速度与效率必须用真实数据测量。
'''),
('09_zfp.ipynb','zfp','ZFP：固定绝对误差与可逆基线','''
通过 `hdf5plugin.Zfp` 调用真实 ZFP 后端。无损使用 reversible 模式；有损将输入精确转为float64再压缩（ZFP固定绝对精度只适用于浮点）；无损int16先提升int32，
设 `accuracy=effective_step/2`，使其最大误差预算与 DASPack 的 Δ/2 对齐。
**ZFP accuracy 是误差容限，DASPack step 是量化间距，不能给两者传相同数值后声称误差预算相同。**
ZFP 内部实现不等于外部逐值量化，所以只要求原数据误差界，不要求与 DASPack 的量化格点逐点一致。
浮点保留本地 float64 输入，不能把所得大小与论文的 float32 结果直接等同。
依据：[ZFP官方FAQ Q17](https://zfp.readthedocs.io/en/release1.0.1/faq.html)：整数模式不支持fixed-accuracy，不能仅传accuracy后认为容限生效。
''')]
for fn,codec,title,desc in baselines:
    write(fn,title,[md('## 原理与实验协议\n'+desc),
        code(f"print('Capability:',available_codecs()['{codec}'])\nsource_excerpt('benchmark/compression_methods.py', 'class {dict(gzip='Gzip', jpeg2000='JPEG2000', zfp='Zfp').get(codec, 'Gzip')}', 33)" if codec!='zstd' else "source_excerpt('src/codec/lossy.rs','impl Quantizer for UniformQuantizer',25)"),
        md('共享实现位于 [repro.py](repro.py)：`write_file`/`read_file` 给出该方法的完整容器与解码路径。每次运行都会验证重建并导出结果。'),
        code(f"df=codec_experiment('{codec}')"),
        md('''
## 与 DASPack 对照
最后一个汇总 notebook 会在相同数据、步长、位宽分子和计时口径下对照全部已执行方法。
当某个依赖不可用时，本 notebook 明确输出缺失状态，绝不以其他编码器代替。
图中 Athens 使用 raw counts，其他事件使用论文案例对应的 nstrain 数值；两类横轴不能作物理量平均。
''')])

write('10_h5turbopfor.ipynb','H5TurboPFor：原作者插件的下载、编译与真实基准',[
md('\n## 原作者实现与安装\n已找到 [原作者H5TurboPFor](https://github.com/BinDong314/H5TurboPFor) 及其\n[TurboPFor依赖](https://github.com/powturbo/TurboPFor-Integer-Compression)。本机ARM64已编译原始插件，HDF5 filter ID为62016。\n完整安装/下载和conda排查见 [INSTALL_CODECS.md](INSTALL_CODECS.md)。\n\n```bash\nconda activate das-n2n-py11\nconda install -c conda-forge hdf5plugin\npython paper_reproduction/build_h5turbopfor.py\npython paper_reproduction/check_codecs.py --require-zfp --require-h5turbopfor\n```\n\nZFP使用hdf5plugin提供的filter32013，H5TurboPFor则使用本地编译的filter62016，两者均不要求有同名Python模块。\n`repro.available_codecs()` 会把项目plugins目录加入h5py搜索路径。缺编译产物时保留明确未执行状态，不替换算法。\n\n## 参数、数据类型与源码\n按[作者示例](https://github.com/BinDong314/H5TurboPFor/blob/main/py-example.py)使用\n`compression_opts=(0,1,chunk_rows,chunk_cols)`，即16位数据、zigzag预处理和块大小。\n原插件仅实现16位路径，Athens无损直接编码原始int16；其他输入统一量化为int32，再将每个32位字按位\n重解释为两个16位字。解码恢复两个半字，保留原shape、dtype、步长和字节序，绝不以强制int16转换截断数据。\n这对应论文32→两个16位字的思路；具体布局、chunk和依赖版本仍可能与原论文不同。\n\n构建使用固定上游提交，不改插件源码；当前串行源文件没有调用MPI，因而构建脚本无需旧CMake所要求的MPI。\n默认以进程内HDF5插件计时；若用户显式设置H5TURBOPFOR_ADAPTER，保留旧的外部程序适配接口，\n其进程启动开销计入时间，应与进程内路径区分。\n'),code("print(pd.Series(available_codecs()))\ndf=codec_experiment('h5turbopfor')"),
md('\n## 验证与复现边界\n每次测量都执行shape/dtype与无损逐值检查，或固定步长误差界和参考量化格点检查。\n独立check_codecs.py还验证完整int16/int32随机位模式、奇数shape、非整块边界，并检查filter确实被应用。\n所用提交：H5TurboPFor abeef6e31ff9c5c7059dafeda169ade0928a6ea5；\nTurboPFor 1f646d98d65ee91befd3066f351f2cf386593442。构建清单和二进制hash会进入结果JSON。\n成功安装不消除历史参数与15数据集缺失的问题，不将本机曲线等同于论文全量结果。\n')])

write('11_event_examples_and_snr.ipynb','真实事件波形、误差图、频谱与 SNR',[
md('''
## 图8–11：精度与压缩的权衡
本实验在原始数据上压缩，绘制目标通道波形、最大振幅附近局部图、Welch PSD 和误差时空图。
论文图9–11显示过滤后的信号，但没有足以逐点重建的完整滤波与窗口参数。
这里保留原始数据，不自行添加不明滤波；PSD 也是对论文局部 DFT 图的扩展，因此不能宣称逐图完全匹配。
各误差图固定色标为 ±Δ/2。quick 保留目标通道附近256通道，并读取完整时间段。

Alboran 与 Vinaroz 用 Δ=0.1/1；Teide 用 Δ=0.1/4。
Athens 原始单位未标定，Δ=2/8仅表示 raw counts，与图8的物理量步长不相同。
'''),code('''
event_frames=[]
for name,steps in [('alboran',[.1,1.]),('vinaroz',[.1,1.]),('teide',[.1,4.]),('athens',[2.,8.])]:
    rec=load_record(name,event=True)
    event_frames.append(event_plot(rec,steps,'event_'+name))
'''),md(r'''
## 图13：SNR 与量化噪声
论文拟合 $10\log_{10}[P_s/(P_n+k\Delta^2)]$，并仅在 SNR 评价中使用 dithering。
原论文信号/噪声窗口和 dither 具体形式未完整公开。以下固定可审计窗口与随机种子，
使用 **subtractive uniform dither**：编码前加 $U(-\Delta/2,\Delta/2)$，解码后减去同一序列。
该评价不能作为正常 DASPack 压缩流程；dither 序列未存入流，故不报告此评价的压缩率。

窗口均是相对所加载数据起点的秒数。$P_s$ 固定为原信号窗的均方功率，$P_n$ 为原噪声窗的均方功率；
测量曲线分母取加 dither 量化再减 dither 后的噪声窗功率。
论文 k=0.013/0.034 是原作者报告值，下面独立拟合自己的 k 和 R²，允许不同。
'''),code('''
windows={'teide':((25.,50.),(0.,10.)), 'athens':((25.,45.),(0.,15.))}
snr_rows=[]
fig,axes=plt.subplots(1,2,figsize=(12,4))
for ax,(name,(sigwin,noisewin)) in zip(axes,windows.items()):
    rec=load_record(name,event=True)
    target=1000 if name=='teide' else 3000
    trace=rec.data[target-rec.start_channel].astype(float)
    ss=slice(int(sigwin[0]/rec.dt),int(sigwin[1]/rec.dt))
    ns=slice(int(noisewin[0]/rec.dt),int(noisewin[1]/rec.dt))
    ps=float(np.mean(trace[ss]**2));pn=float(np.mean(trace[ns]**2))
    steps=np.linspace(0,10,21); measured=[]
    rng=np.random.default_rng(20251105)
    for step in steps:
        if step==0:
            reconstructed=trace.copy()
        else:
            dither=rng.uniform(-step/2,step/2,size=trace.shape)
            data=np.ascontiguousarray((trace+dither)[None,:],dtype=np.float64)
            coder=DASCoder(threads=1)
            restored=coder.decode(coder.encode(data,Quantizer.Uniform(float(step)),levels=0,order=0))[0]
            reconstructed=restored-dither
        value=10*np.log10(ps/np.mean(reconstructed[ns]**2))
        measured.append(value)
    model=lambda d,k:10*np.log10(ps/(pn+k*d*d))
    fitted,_=optimize.curve_fit(model,steps,np.asarray(measured),p0=[1/12],bounds=(0,np.inf))
    pred=model(steps,fitted[0])
    r2=1-np.sum((measured-pred)**2)/np.sum((measured-np.mean(measured))**2)
    for d,y,yfit in zip(steps,measured,pred):
        snr_rows.append(dict(dataset=name,step=d,measured_snr_db=y,fitted_snr_db=yfit,k=fitted[0],r2=r2,
                             unit=rec.unit,signal_window=str(sigwin),noise_window=str(noisewin)))
    ax.plot(steps,measured,'o',label='Measured (evaluation dither)')
    ax.plot(steps,pred,'--',label=f'Fit: k={fitted[0]:.4f}, R²={r2:.3f}')
    ax.set(title=name,xlabel=f'Step [{rec.unit}]',ylabel='Window SNR [dB]');ax.legend(fontsize=8)
pd.DataFrame(snr_rows).to_csv(RESULTS/f'window_snr_{PROFILE}.csv',index=False)
save_figure(fig,'window_snr')
'''),md('''
## 防止混淆两种 SNR
其他 notebook 的 `reconstruction_snr_db` 使用全数组原始功率/重建误差功率，
不是图13的信号窗/噪声窗 SNR。二者不能混在同一条曲线上解释。
SNR 不能单独证明走时拾取、弱事件检测等下游任务完全无损，论文也未提供这种通用保证。
''')])

write('12_paper_summary.ipynb','综合复现：方法对比、论文结论与未覆盖项',[
md('''
## 汇总协议：图6–7的结构复现
独立运行本 notebook 会重跑六种可用真实编码器（H5TurboPFor需先运行本地构建脚本）。环境缺失时明确显示能力状态。
与原文相同的方向包括：压缩因子—吞吐量散点、随量化间距变化的压缩曲线、受控误差、块大小和线程分析。
数据窗口固定，全部已通过解码断言。原文全15数据集的排名与总体均值，在当前数据条件下不能重新验证。
'''),code('''
frames=[]
for codec in ['daspack','gzip','zstd','jpeg2000','zfp','h5turbopfor']:
    frame=codec_experiment(codec)
    if not frame.empty: frames.append(frame)
summary=pd.concat(frames,ignore_index=True)
summary.to_csv(RESULTS/f'all_methods_{PROFILE}.csv',index=False)
print('Verified measurements:',len(summary),'| Codecs:',summary.codec.unique())
assert summary.verified.all()
'''),code('''
# Float datasets at the paper reference step; Athens is a separate raw-count panel.
ref=summary[(summary.dataset!='athens') & np.isclose(summary.requested_step,10**-1.5)]
athens=summary[(summary.dataset=='athens') & (summary['mode']=='lossless')]
fig,axes=plt.subplots(1,2,figsize=(12,4))
for ax,frame,title in [(axes[0],athens,'Athens: lossless, local excerpt'),(axes[1],ref,'Strain: step=10^-1.5, local excerpts')]:
    for codec,g in frame.groupby('codec'):
        ax.scatter(g.encode_MB_s,g.paper_word_factor,label=codec,s=55)
        for r in g.itertuples():
            offset={'alboran':(4,7),'vinaroz':(4,-11),'teide':(4,3),'athens':(4,3)}[r.dataset]
            ax.annotate(r.dataset,(r.encode_MB_s,r.paper_word_factor),xytext=offset,
                        textcoords='offset points',fontsize=7)
        ax.margins(x=.15,y=.12)
    ax.set(title=title,xlabel='Encode [actual input MB/s]',ylabel='Paper-word numerator / HDF5 bytes')
    ax.legend(fontsize=8)
save_figure(fig,'summary_efficiency_speed')
fig,axes=plt.subplots(1,4,figsize=(18,4))
for ax,(name,group) in zip(axes,summary.groupby('dataset',sort=True)):
    for codec,g in group.groupby('codec'):
        ax.plot(g.requested_step,g.paper_word_factor,'o-',label=codec)
    ax.set_xscale('symlog',linthresh=.01)
    ax.set(title=name,xlabel='Step (Athens: counts)',ylabel='Paper-word compression factor')
axes[-1].legend(fontsize=7);save_figure(fig,'summary_accuracy_curves')
'''),md('''
## 分块与线程：对应§5.2、§5.4和图12
线程数不是独立编码算法；完整文件包含所有旁信息。下面用同一数据与步长比较块大小、线程数。
quick 数据较小，多线程可能因线程池和任务调度开销而变慢。不能将其吞吐量外推成论文750 MB/s。
图12用15数据集实际采样率与通道数定义实时包络；这里仅根据本地案例的实测吞吐量计算理论可支持的通道数。
'''),code('''
rec=load_record('alboran')
rows=[]
for block in [(256,256),(512,512),(1000,1000),(2000,2000)]:
    row,_=benchmark(rec,step=.1,block=block);row['experiment']='block';rows.append(row)
for threads in [1,2,4,8]:
    row,_=benchmark(rec,step=.1,threads=threads);row['experiment']='threads';rows.append(row)
perf=save_results(rows,'performance',[rec])
display(perf[['experiment','block','threads','compression_factor','encode_MB_s','decode_MB_s']])
fig,axes=plt.subplots(1,3,figsize=(16,4))
b=perf[perf.experiment=='block'];p=perf[perf.experiment=='threads']
axes[0].plot([256,512,1000,2000],b.compression_factor,'o-')
axes[0].set(xlabel='Square tile side',ylabel='Actual input compression factor')
axes[1].plot(p.threads,p.encode_MB_s,'o-',label='encode');axes[1].plot(p.threads,p.decode_MB_s,'o-',label='decode')
axes[1].set(xlabel='Threads',ylabel='Actual input MB/s');axes[1].legend()
fs=np.geomspace(10,10000,100)
# Compute equivalent throughput for a 4-byte source word; avoid the float64 numerator factor of two.
for r in p.itertuples():
    bytes_per_second=rec.data.size*4/r.encode_s
    axes[2].loglog(fs,bytes_per_second/(4*fs),label=f'{r.threads} threads')
axes[2].set(xlabel='Sampling rate [Hz]',ylabel='Theoretical sustainable channels',title='Compute/I-O timing envelope estimate')
axes[2].legend();save_figure(fig,'summary_performance')
'''),md('''
## 论文报告值与本次结果分别展示
以下只记录图注/正文明确给出的数字，绝不将原文值写进实测数据文件。
图8的 Athens 物理单位未标定；图9–11原滤波参数与完整通道窗口也未完全复现，
故不计算“复现误差百分比”这种容易误导的指标。
'''),code('''
paper=pd.DataFrame([
 {'case':'Athens','paper_step':'lossless','paper_cf':2.8,'source':'§4.2'},
 {'case':'Athens','paper_step':'2 nstrain/s','paper_cf':6.1,'source':'Fig.8'},
 {'case':'Athens','paper_step':'8 nstrain/s','paper_cf':9.7,'source':'Fig.8'},
 {'case':'Alboran','paper_step':'0.1 nstrain','paper_cf':6.6,'source':'Fig.9'},
 {'case':'Alboran','paper_step':'1 nstrain','paper_cf':14.4,'source':'Fig.9'},
 {'case':'Vinaroz','paper_step':'0.1 nstrain','paper_cf':5.7,'source':'Fig.10'},
 {'case':'Vinaroz','paper_step':'1 nstrain','paper_cf':11.6,'source':'Fig.10'},
 {'case':'Teide/La Palma event','paper_step':'0.1 nstrain','paper_cf':6.1,'source':'Fig.11'},
 {'case':'Teide/La Palma event','paper_step':'4 nstrain','paper_cf':10.9,'source':'Fig.11'},
])
paper.to_csv(RESULTS/'paper_reported_values.csv',index=False)
display(paper)
measured=summary.groupby('codec').agg(measurements=('verified','size'),
    median_factor=('paper_word_factor','median'),median_encode_MB_s=('encode_MB_s','median'))
display(measured)
# A subset average mixes different step budgets; this table is descriptive only, not an algorithm ranking.
print('上表中位数跨多个步长，仅描述本次测量集合；算法结论请读取同数据、同步长的散点与曲线。')

for name,g in pd.concat([athens,ref]).groupby('dataset'):
    efficient=g.loc[g.paper_word_factor.idxmax()]
    fastest=g.loc[g.encode_MB_s.idxmax()]
    display(Markdown(f"本次 **{name}** 固定子集、相同误差预算下，最高参考压缩比来自 "
                     f"**{efficient.codec}**（{efficient.paper_word_factor:.2f}×），最高编码吞吐量来自 "
                     f"**{fastest.codec}**（{fastest.encode_MB_s:.1f} MB/s）。该结论只适用于此子集与本实验协议。"))
print('全部实测最大误差已通过对应预算断言；H5TurboPFor状态：',available_codecs()['h5turbopfor'])

'''),md('''
## 可检验结论与未覆盖项
- 无损、shape/dtype 恢复、固定精度最大误差界由断言逐次检查，任何失败都会中止执行。
- 小波与低阶 LPC 的收益以真实码流消融判断；方差与完整文件大小分别展示。
- 误差噪声与 SNR 关系来自所选窗口，不能强制拟合到原论文的 k。
- 当前默认 Rice 后端、数据位宽、容器和计时范围不同；本机排名允许与论文不同。
- H5TurboPFor 已接入原作者插件，但历史依赖/参数仍可能不同；其余11个论文基准数据集未提供；图2–5的确切事件、应用图原滤波参数、
  Athens 物理标定、图13原窗口与 dither 规范仍需补齐，才能做更严格的数值复现。

结果保存在 [results](results/) 与 [figures](figures/)，每个基准 CSV 对应 JSON 记录环境、源码/二进制 hash、
实际数据子集 hash、来源路径、轴向与采样参数。切换源码或 profile 后应重新执行全部 notebook。
''')])
# Keep the focused all-channel comparison and navigation links reproducible.
from make_comparison_notebook import generate as generate_comparison
generate_comparison(HERE / '13_paper_result_comparison.ipynb', BOOT)
for _name in ['02_controlled_quantization.ipynb','12_paper_summary.ipynb']:
    _path=HERE/_name
    _nb=nbf.read(_path,as_version=4)
    _nb.cells[-1].source+='\n\n全通道案例与论文报告值的逐项数值对照见 [13_paper_result_comparison.ipynb](13_paper_result_comparison.ipynb)，执行后生成 [PAPER_COMPARISON_REPORT.md](PAPER_COMPARISON_REPORT.md)。'
    nbf.write(_nb,_path)
print('Generated',len(list(HERE.glob('*.ipynb'))),'notebooks')
