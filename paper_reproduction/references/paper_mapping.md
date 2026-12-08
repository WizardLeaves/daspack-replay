# 原文依据与复现对应

文献来自用户Zotero，条目`3VPJGQSF`，PDF`YBCYK53Q`；本次读取34页索引全文，版本标识arXiv:2507.16390v2 (2025-10-26)。不在仓库再分发原文全文/PDF。DOI：10.1093/gji/ggaf397。数据 DOI：10.20350/digitalCSIC/17586。

| 原文位置 | 本系列 | 可复现内容 | 差异/限制 |
|---|---|---|---|
| 表1，pp.4–5 | 00 | 本地shape/dtype/采样属性审计 | 仅4案例；Athens为50Hz配套段 |
| §3.2 式1、图1，pp.6–7 | 02 | 实际Uniform量化与最大误差 | 未知原图完整波形取样位置 |
| §3.3 图2，pp.8–9 | 01、04 | 分块、去均值、正逆链、码流 | 当前默认Rice |
| §3.4–3.5、图3–5，pp.10–12 | 03、04 | 小波、预测、残差与直方图 | 不同Vinaroz事件；API双轴同阶 |
| §3.6，pp.12–13 | 05 | 当前源码Rice往返、经验熵 | 非原文算术编码实现 |
| §4.1、图6–7，pp.13–16 | 06–10、12 | 六种真实后端的效率/速度/精度 | H5TurboPFor已接入；仍缺15数据集，使用固定选区 |
| §4.2、图8，pp.16、18 | 11 | Athens原始计数下波形/误差/PSD | 不能验证nstrain/s步长，非原物理量图 |
| 图9，p.19 | 11 | Alboran，Δ0.1/1 | 未复用未知原滤波、全通道窗口 |
| 图10，p.20 | 11 | Vinaroz，Δ0.1/1 | 同上 |
| 图11，p.21 | 11 | Teide记录La Palma事件，Δ0.1/4 | 论文正文和图注数据集14/15不一致 |
| §5.2、图12，pp.22–23 | 12 | 本地并行测量、实时通道包络估计 | 不是15数据集实时包络实测 |
| §5.3、图13，pp.24–25 | 11 | 明确窗口/dither定义后的SNR拟合 | 缺原窗口、标定与dither细节 |
| §5.4，pp.25–26 | 03、04、12 | 小波层数、LPC阶数、块大小消融 | Python API不能独立调两轴阶数 |

原论文基准：15数据集各随机5分钟片段、Apple M1 Pro单线程、块2000×2000、两个LPC系数。所有案例报告值由图注或正文录入`results/paper_reported_values.csv`，与本机实测分开。

当前源码依据：

- `src/pybindings.rs`：真实导出函数与f32步长、int32/float64输入约束。
- `src/codec/lossy.rs`：Rust round、i32饱和、f32参数序列化。
- `src/codec/dascoder.rs`：DASP v1自描述流。
- `src/codec/params.rs`：默认row_demean、8位系数、范围[-1.5,1.5]。
- `src/core/wavelets.rs`：整数lifting、周期边界。
- `src/core/prediction.rs`和`lpctool.rs`：逐行/列低通部分LPC、量化系数与逆序还原。
- `src/codec/blocks.rs`、`src/core/entropy.rs`：Rice实际调用链、旁信息与子带。
- `benchmark/compression_methods.py`：已有gzip/JPEG2000/ZFP策略的参考；本系列重新明确步长与误差预算，未修改原基准代码。
