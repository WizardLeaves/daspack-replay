# DASPack论文复现与实测对照

本轮完成32组全通道事件窗口实测，其中9组对应论文应用案例设置；四个共同参考设置下比较六种真实编码器，共24组（与9组中的Athens无损重叠1组）。所有测量均通过往返/误差界检查。

结论：当前DASPack的固定精度与可逆链得到验证；压缩率可与论文报告值作条件受限的数值对照，尚未完成全15数据集的严格数值复现。SNR拟合未重现论文结果。

在误差预算可对齐、但其他条件尚未完全一致的7条对照中，6条描述性差异为+1.95%至+4.79%；最大偏差是teide在Δ=0.1时的-28.87%。这些数字不是预设的复现合格阈值，也不表示性能改进。

## 实验设置与可比性

- Alboran：5984通道×6000样本，100Hz、60秒；Vinaroz：3488×12000，100Hz、120秒；Teide：2176×12000，100Hz、120秒。三个文件均保留本地float64原值，不添加未知滤波。
- Athens：12416通道×3000样本，50Hz、60秒，拼接07:06:33和07:07:03两段；保留int16。物理单位换算未确认，有损2/8仅为raw counts。
- Teide案例按9G文件内部2021-10-26时间和2176通道与图11关联；文件名含2025年，仍需作者确认完整来源及通道映射。
- DASCoder：单线程、2000×2000块、一级小波、order=2；预热一次后三次计时中位数。order表示两个历史项；论文“两个LPC系数”的措辞仍有解释空间。
- 分母包含完整HDF5文件。实际压缩比按实际dtype；参考压缩比按Athens16位、浮点案例32位的分子折算，但输入不改为float32。参考吞吐量也按相同位宽折算。
- 时间含量化、编码、HDF5容器与缓存I/O；原始文件读取在计时外，无fsync。不是裸算法速度，也不是持久化磁盘带宽。
- 基线沿用repro.py的明确参数：gzip6、zstd3单线程、可逆JPEG2000、ZFP accuracy=Δ/2、原始H5TurboPFor filter62016。相同最大误差预算不等于各方法实际误差完全相同。

## 与论文图8–11的数值对照

| 案例 | Δ（0=无损） | 论文倍数 | 本机16/32位参考倍数 | 本机实际dtype倍数 | 描述性差异% | 最大误差 |
| --- | --- | --- | --- | --- | --- | --- |
| alboran | 0.100 | 6.600 | 6.848 | 13.696 | 3.755 | 0.050 |
| alboran | 1.000 | 14.400 | 15.069 | 30.137 | 4.644 | 0.500 |
| vinaroz | 0.100 | 5.700 | 5.811 | 11.623 | 1.954 | 0.050 |
| vinaroz | 1.000 | 11.600 | 12.082 | 24.164 | 4.155 | 0.500 |
| teide | 0.100 | 6.100 | 4.339 | 8.678 | -28.866 | 0.050 |
| teide | 4.000 | 10.900 | 11.382 | 22.765 | 4.426 | 2.000 |
| athens | 0.000 | 2.800 | 2.934 | 2.934 | 4.794 | 0.000 |

**描述性差异% = (本机参考压缩比/论文压缩比−1)×100，仅描述两个报告数的差异，不是复现误差或改进率。** 原图过滤/显示流程及其与编码的先后关系、通道/时间范围和熵编码后端尚未完全确认，不能据正差值宣称超过论文方法，也不能单独把差异归因于过滤。

Athens有损的论文单位为nstrain/s，本机为raw counts，下面并列展示但不计算差异百分比：

| dataset | requested_step | paper_cf | paper_unit | paper_word_factor | unit | max_abs_error |
| --- | --- | --- | --- | --- | --- | --- |
| athens | 2.000 | 6.100 | nstrain/s | 3.508 | raw counts | 1.000 |
| athens | 8.000 | 9.700 | nstrain/s | 5.293 | raw counts | 4.000 |

![案例压缩比与误差界](figures/paper_comparison/paper_vs_measured.png)

## 数据范围的敏感性：256通道子集与全通道

| dataset | requested_step | paper_word_factor | quick_subset_cf | full_vs_quick_pct |
| --- | --- | --- | --- | --- |
| alboran | 0.100 | 6.848 | 7.767 | -11.839 |
| alboran | 1.000 | 15.069 | 17.204 | -12.410 |
| vinaroz | 0.100 | 5.811 | 7.154 | -18.772 |
| vinaroz | 1.000 | 12.082 | 16.008 | -24.524 |
| teide | 0.100 | 4.339 | 5.130 | -15.421 |
| teide | 4.000 | 11.382 | 15.662 | -27.324 |
| athens | 0.000 | 2.934 | 3.370 | -12.939 |
| athens | 2.000 | 3.508 | 4.100 | -14.456 |
| athens | 8.000 | 5.293 | 6.306 | -16.068 |

两列都采用相同16/32位参考分子。quick浮点事件为目标通道附近256通道、完整时间轴；Athens也为相同60秒内的256通道。全通道后的倍数变化表明，子集结果不能直接替代整段文件结果；差异同时涉及信号统计和块/旁信息结构，不能只归因于通道数。

## 六种方法的本地参考设置对比

| 案例 | 最高参考压缩比方法 | 参考倍数 | 最高参考吞吐量方法 | 参考MB每秒 |
| --- | --- | --- | --- | --- |
| alboran | daspack | 5.092 | zfp | 297.408 |
| vinaroz | daspack | 4.476 | zfp | 282.725 |
| teide | daspack | 3.540 | zfp | 248.448 |
| athens | jpeg2000 | 2.988 | h5turbopfor | 432.750 |

以上结论只适用于本地四个固定事件窗口。浮点参考Δ=10^-1.5，Athens为无损；不跨不同步长平均后排名。H5TurboPFor为本机新编译的原作者插件，版本、chunk与半字布局未必与论文相同。
本轮三个浮点案例均由DASPack取得最高压缩比，ZFP取得最高参考吞吐量；Athens无损则JPEG2000压缩比略高、H5TurboPFor吞吐量最高。本轮未完全重现论文的算法排序，不能把不同实现与数据条件下的排名变化解释成对原论文结论的直接否定。

![六方法全通道实测](figures/paper_comparison/six_codecs_all_channels.png)

## 量化、小波、LPC与熵编码机制

- 量化最大误差均满足有效f32步长Δ/2。MSE相对Δ²/12的最大偏离为0.200%。
- Vinaroz教学子集从量化整数到实际预测残差，方差下降76.08%；该结果含去均值、小波与LPC，不能把全部收益单归因于LPC。
- 本次层数消融中最高压缩比对应levels=1；LPC消融最高配置为{'levels': 0, 'order': 3}。这是此子集实测，不证明所有数据的全局最优。
- 当前源码默认Golomb–Rice，而论文使用算术编码和尾部Golomb；本次未实现论文的历史算术后端。这是限制绝对倍数对齐的重要实现差异。

## SNR拟合对照：尚未复现

| dataset | k | r2 | unit | signal_window | noise_window | paper_k | paper_r2 | status |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| teide | 0.091 | 0.193 | nstrain | (25.0, 50.0) | (0.0, 10.0) | 0.013 | 0.950 | not reproduced: raw signal and different windows/dither |
| athens | 0.095 | 0.574 | raw counts | (25.0, 45.0) | (0.0, 15.0) | 0.034 | 0.870 | not comparable: uncalibrated counts and different windows/dither |

Teide的原始信号、信号/噪声窗口及subtractive uniform dither规则与原文未对齐，拟合水平不同，不能把k差异解释为编码器性能差异。Athens还缺物理标定。全数组重建SNR也不能替代论文图13的窗功率SNR。

## 仍需补齐的条件

其余11个基准数据集及原文随机5分钟选区、图2–5的确切Vinaroz事件、图9–11的精确过滤与显示范围、Athens标定和通道映射、图13窗口/dither细节、历史熵编码后端与运行环境。未从图6–7散点估读缺失数值，也未虚构速度逐点基准。

## 结果与运行

- [全通道数值对照notebook](13_paper_result_comparison.ipynb)
- [32组原始测量](results/paper_comparison/measurements.csv)
- [9组论文配对表](results/paper_comparison/paper_vs_measured.csv)
- [24组六方法共同参考设置](results/paper_comparison/six_codecs_reference.csv)
- [数据选区、hash与运行清单](results/paper_comparison/manifest.json)
- [SNR对照](results/paper_comparison/snr_fit_comparison.csv)

从项目根目录执行：`paper_reproduction/.venv/bin/python paper_reproduction/run_notebooks.py "13_*.ipynb"`。13会重跑全通道实验；机制对照需先运行02–05与11。

原文来源：[Seguí et al., arXiv v2](https://arxiv.org/html/2507.16390v2)，§3.2、§4.1–4.2、§5.3–5.4及图8–13；DOI:10.1093/gji/ggaf397。论文值与实测值在CSV中分列保存。
