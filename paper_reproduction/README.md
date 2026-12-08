# DASPack 论文 Jupyter 复现

中文讲解、真实编码实验、源码片段与结果绘图。入口是 [00_start_here.ipynb](00_start_here.ipynb)，方法汇总在 [12_paper_summary.ipynb](12_paper_summary.ipynb)，逐项论文数值对照见 [13_paper_result_comparison.ipynb](13_paper_result_comparison.ipynb) 和 [实验对照报告](PAPER_COMPARISON_REPORT.md)。

原文：Seguí et al. (2025), *DASPack: Controlled Data Compression for Distributed Acoustic Sensing*，DOI [10.1093/gji/ggaf397](https://doi.org/10.1093/gji/ggaf397)，arXiv:2507.16390v2（2025-10-26，34页）。通过 Zotero 条目 `3VPJGQSF`、附件 `YBCYK53Q` 读取。引用见 [references/daspack.bib](references/daspack.bib)。

已执行14个 notebook、48个代码单元，无错误：quick方法汇总96组测量，新增全通道事件窗口32组测量，均通过重建检查。保存24张PNG和31份CSV（含论文参考表及派生对照表）。H5TurboPFor原始插件已在ARM64本机编译验证。全通道案例不等于论文15数据集完整基准；Athens全部10分钟的full模式未运行。机器可读检查记录见 [results/verification.json](results/verification.json)。

## Notebook 索引

| 文件 | 内容 | 论文对应 |
|---|---|---|
| [00_start_here](00_start_here.ipynb) | 数据、环境、API与复现边界 | 表1、§2–4 |
| [01_daspack_lossless](01_daspack_lossless.ipynb) | 无损、分块、dtype与逐值验证 | §3.1、3.3 |
| [02_controlled_quantization](02_controlled_quantization.ipynb) | 量化、误差上界、舍入规则、噪声模型 | 式1、图1、§5.3 |
| [03_reversible_wavelet](03_reversible_wavelet.ipynb) | 整数5/3小波、奇数维往返、层数消融 | §3.4、图4 |
| [04_lpc_and_pipeline](04_lpc_and_pipeline.ipynb) | 真实码流残差、LPC、旁信息与阶数消融 | §3.5、图2–5 |
| [05_entropy_coding](05_entropy_coding.ipynb) | 当前Rice编码与论文算术编码差异 | §3.6 |
| [06_gzip](06_gzip.ipynb) | 真实gzip与统一量化 | 图6–7 |
| [07_zstd](07_zstd.ipynb) | 真实zstd与统一量化 | 图6–7 |
| [08_jpeg2000](08_jpeg2000.ipynb) | OpenJPEG可逆编码 | 图6–7 |
| [09_zfp](09_zfp.ipynb) | ZFP可逆与固定误差，Δ/2预算 | 图6–7 |
| [10_h5turbopfor](10_h5turbopfor.ipynb) | 原作者插件的下载、编译、真实基准 | §4.1 |
| [11_event_examples_and_snr](11_event_examples_and_snr.ipynb) | 四个事件、波形、PSD、误差图、窗SNR | 图8–11、13 |
| [12_paper_summary](12_paper_summary.ipynb) | 方法对照、精度曲线、块与线程、实时包络估计 | 图6–7、12、§5 |
| [13_paper_result_comparison](13_paper_result_comparison.ipynb) | 全通道实测与论文数值配对、差异及机制/SNR对照报告 | 图8–13、§4–5 |

## 两种编码器的下载与安装

ZFP在复现`.venv`中已可用，conda环境需要单独安装`hdf5plugin`；H5TurboPFor是本地HDF5动态插件。原作者源码已下载并编译，方案、固定提交和检查命令见 [INSTALL_CODECS.md](INSTALL_CODECS.md)。

## 环境与运行

需要 Rust/Cargo、Python 3.11–3.13。本仓库 PyO3 0.25 与 Python 3.14 的兼容性不作为本复现前提。本机已在目录内创建 Python 3.11 的 `.venv`，未替换已有 Python 环境。换机器时重新建环境并编译本地扩展，不应复制 `.venv` 或 `_native` 二进制。

从项目根目录运行：

```bash
python3.11 -m venv paper_reproduction/.venv
source paper_reproduction/.venv/bin/activate
python -m pip install -r paper_reproduction/requirements.txt
# 本机验证过的确切版本见 paper_reproduction/requirements-tested.txt
python paper_reproduction/build_local.py
# 可选：接入原始H5TurboPFor以运行第六种编码器
python paper_reproduction/build_h5turbopfor.py
python -m ipykernel install --sys-prefix --name daspack-repro --display-name 'DASPack reproduction (Python 3.11)'
python paper_reproduction/run_notebooks.py
jupyter lab paper_reproduction
```

IDE中选择 `paper_reproduction/.venv/bin/python`；Jupyter内核选择 `DASPack reproduction (Python 3.11)`。`run_notebooks.py` 每个文件都用全新内核，自上而下执行，失败即停，保留执行输出。`make_notebooks.py` 是可维护的 notebook 源文件生成器：**它会清空既有输出**，编辑后需重新执行。`build_local.py` 使用当前 checkout 编译，放在 `_native/daspack`，不从 PyPI 下载同名 DASPack 替代本地源码。

仅运行部分 notebook：

```bash
python paper_reproduction/run_notebooks.py '02_*.ipynb' '12_*.ipynb'
```

默认 quick 模式读取真实数据固定子集：浮点数据目标通道附近256通道、前4096时间样本；事件图保留完整时间轴。Athens取6000m附近256通道，拼接07:06:33与07:07:03两段。全部源数据保持原样。

```bash
DASPACK_PROFILE=full python paper_reproduction/run_notebooks.py
```

full 读取全部本地通道/时间（Athens20个文件），可能需大量内存与较长运行时间；**full只表示全部本地数据，不代表论文15数据集完整复现**。大数组与多份解码/转换副本需要足够内存，建议先看 quick。自定义数据目录用 `DASPACK_DATA_DIR=/path/to/share_digital_csic`；Athens只解压所需文件到本目录 `.cache`。

## 实验协议

- 所有数据统一为 `(channel, time)`；元数据和实际选区SHA256写入结果JSON。
- 默认DASPack：单线程、2000×2000块、一级小波、`order=2`；阶数解释与论文措辞歧义见04。
- 无损要求shape、原始dtype、每个值都一致；不将浮点舍入冒称无损。
- 有损最大误差直接对原数据验证。统一使用实际f32步长，最大误差为Δ/2加机器精度项；DASPack与外部量化基线还要求严格等于参考量化结果。
- gzip/zstd/JPEG2000使用共同int32量化输入；ZFP有损将输入精确转为float64（固定绝对精度仅适用于浮点），无损int16提升int32，accuracy=Δ/2。依据[官方FAQ Q17](https://zfp.readthedocs.io/en/release1.0.1/faq.html)。后端实现差异会影响公平性，因此记录全部dtype/参数并明确算法路径。
- gzip level6、chunk≤256×1024；zstd level3单线程；JPEG2000 reversible单线程；ZFP使用HDF5插件。原论文未公开的细节不冒称相同。
- 压缩比计入完整HDF5文件和元数据。`compression_factor`分子为源数组实际字节；`paper_word_factor`只按Athens16位、其他32位折算分子，数据仍按实际dtype处理。
- 时间为一次预热后三次HDF5编码/写入及读取/解码中位数，包含转换和缓存I/O，不包含原始文件读取；没有fsync，不是持久化磁盘带宽测试。吞吐量为实际源字节/秒、十进制MB/s。
- `results/*_quick.csv`与`*_full.csv`分离，JSON记录数据、源码、二进制hash和环境。重新执行同profile会覆盖同名结果。
- 绘图PNG在 `figures/`，同时嵌入已执行notebook。论文报告值单独保存，不填入实测表。

## 严格复现的已知缺口

1. 论文默认算术编码＋尾部Golomb，当前DASCoder默认是Golomb–Rice。启用`extentropy`不会自动切换DASCoder链。
2. 本地是四个应用案例，不包括论文15个基准数据集；缺图2–5的确切Vinaroz事件。
3. Athens本地50Hz、12416通道与表1描述不同，且未有可靠物理标定；本实验使用raw counts，不能声称重现图8/13的物理量结果。
4. 图9–11原始滤波参数、精确窗口和图13信号/噪声窗及dither规范不足以逐点复建；本系列明确选择了自己的诊断协议。
5. 本地浮点HDF5存float64，论文讨论32位。位宽折算列只是参考，不能消除底层表示、转换和误差差异。
6. H5TurboPFor已找到原作者实现并在本机编译验证；当前TurboPFor依赖、分块/半字布局和历史版本仍可能与论文不同，不能视为严格数值一致。
7. 本机系统、源码后端、容器与计时口径不同，不强行要求达到论文的压缩率和750MB/s。

这些缺口不影响验证当前DASPack的可逆性与误差界，但限制“完整论文数值已复现”的结论。详见 [论文对应表](references/paper_mapping.md)。


## 论文实验结果的逐项对照

新增 [13_paper_result_comparison.ipynb](13_paper_result_comparison.ipynb)，执行全通道事件窗口的32组新测量，并生成 [PAPER_COMPARISON_REPORT.md](PAPER_COMPARISON_REPORT.md)。其中9组对应论文图8–11/正文设置，24组为六方法共同参考设置，Athens无损重叠1组。原始结果和选区hash在 `results/paper_comparison/`。

13固定读取三个浮点文件的全部通道/时间，以及Athens事件附近两个文件的全部通道，共60秒；该范围不随quick切换为256通道。它也不等于论文15个基准数据集。比较表区分实际dtype压缩比与16/32位参考分子比值，Athens有损缺物理标定的两行不计算差异百分比。报告同时记录SNR拟合未重现的结果。

先运行机制和事件notebook，再运行逐项对照：

```bash
paper_reproduction/.venv/bin/python paper_reproduction/run_notebooks.py '02_*.ipynb' '03_*.ipynb' '04_*.ipynb' '05_*.ipynb' '11_*.ipynb' '13_*.ipynb'
```

`paper_compare.py`是实验与报告源码，`make_comparison_notebook.py`是13的生成器；主生成器也会生成13。完整案例实验需要数GB工作内存，运行时间取决于磁盘与编码器速度。描述性差异不是严格复现误差或改进率。
