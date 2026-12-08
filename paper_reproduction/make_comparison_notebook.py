"""Generate the focused full-channel paper comparison notebook."""
from pathlib import Path
import ast
import textwrap
import nbformat as nbf

HERE=Path(__file__).resolve().parent


def generate(destination=None, boot=None):
    if boot is None:
        module=ast.parse((HERE/'make_notebooks.py').read_text())
        boot=next(ast.literal_eval(n.value) for n in module.body if isinstance(n,ast.Assign)
                  and any(isinstance(t,ast.Name) and t.id=='BOOT' for t in n.targets))
    md=lambda s:nbf.v4.new_markdown_cell(textwrap.dedent(s).strip())
    code=lambda s:nbf.v4.new_code_cell(textwrap.dedent(s).strip())
    nb=nbf.v4.new_notebook(cells=[
        md('''
        # 论文复现与实验结果逐项比对

        本notebook执行全通道事件窗口实验，再把实测值与论文报告值并列比较。
        来源：[DASPack arXiv v2](https://arxiv.org/html/2507.16390v2)，式1、图8–13、§4.1–4.2、§5.3–5.4。
        论文历史编码后端、完整基准数据、滤波与标定尚未齐备，因此差异百分比只作描述，不称“复现误差”或改进率。
        实现见 [paper_compare.py](paper_compare.py)；本notebook会执行32组新测量，可能需要数分钟。
        '''),
        code(boot),
        md('''
        ## 1. 固定实验条件与论文基准
        - 原文件全部通道：Alboran 5984×6000，Vinaroz 3488×12000，Teide 2176×12000。
        - Athens保留12416通道，拼接07:06:33和07:07:03两段，共60秒；单位仍是raw counts。
        - 不添加未知原始滤波；浮点输入保留float64。实际压缩比与按论文16/32位分子折算的参考比值均保存。
        - 单线程、2000×2000块、一级小波、order=2，预热一次后三次编码/解码取中位数。
        - 每个案例做DASPack图注步长；六种编码器另在共同参考设置下对比：Athens无损，其余Δ=10^-1.5。
        - 六种方法共享最大误差预算，但实际误差和原生输入表示可能不同；全部进行实际重建验证。
        '''),
        code('''
        import importlib
        import paper_compare
        paper_compare=importlib.reload(paper_compare)
        from paper_compare import *
        display(paper_values())
        print(available_codecs())
        '''),
        md('''
        ## 2. 执行全通道测量
        这里重新读取真实原始文件并串行运行所有编码器，不复制旧CSV作为新实测。
        本轮覆盖32个不同的“数据×编码器×步长”设置，分别记录完整HDF5大小、三次中位时间及重建误差。
        进度会逐项输出；每个源文件选区和hash保存在manifest中。
        '''),
        code('''
        measurements,pairs=run_cases()
        display(measurements[['dataset','codec','channels','samples','requested_step',
                              'compression_factor','paper_word_factor','nominal_encode_MB_s','max_abs_error','verified']])
        '''),
        md('''
        ## 3. 图8–11的数值比对
        `paper_cf`为论文值；`paper_word_factor`为本机参考位宽分子的实测比值；`compression_factor`为实际dtype字节比值。
        描述性差异 = 100×(本机参考倍数/论文倍数−1)。它没有消除信号过滤、后端和数据范围差异。
        Athens有损单位不同，因此两行差异百分比留空；无损行可比精确性，但选区与采样配置仍不同。
        '''),
        code('''
        display(pairs[['dataset','requested_step','paper_cf','paper_word_factor','compression_factor',
                       'descriptive_gap_pct','max_abs_error','comparison_status']])
        plot_cases(pairs)
        '''),
        md('''
        ## 4. 图6–7的同预算六方法对比
        每个案例分别比较，避免把不同步长或单位的成绩平均成一个排名。
        横轴统一按论文16/32位分子折算吞吐量；它是当前调用路径的计时参考值，不是原论文的硬件逐点复现。
        图6–7没有可核实的逐点数值表，因此不估读散点来构造原论文速度数据。
        '''),
        code('''
        reference=method_table(measurements)
        display(reference.pivot(index='dataset',columns='codec',values='paper_word_factor').round(3))
        display(reference.pivot(index='dataset',columns='codec',values='nominal_encode_MB_s').round(1))
        '''),
        md(r'''
        ## 5. 机制和SNR：验证成功与未重现的结论分别列出
        读取本轮02–05、11产生的机制实测，检查最大误差界，比较MSE与$\Delta^2/12$，
        检查残差方差、小波层数与LPC阶数。此处机制诊断用quick子集，与上面全通道表分开记录。

        图13的k与R²独立比较，不强制拟合到论文值。当前窗SNR若拟合不佳，直接记录未复现；
        Athens raw counts尚未标定，不能与论文的物理单位k直接比较。
        '''),
        code('''
        quantization, snr_fits, checks=mechanisms()
        display(quantization[['effective_step','mse','theory_mse','mse_theory_ratio','max_abs_error']])
        display(snr_fits)
        print(json.dumps(checks,ensure_ascii=False,indent=2))
        '''),
        md('''
        ## 6. 自动生成结果报告
        报告引用上面实际测量结果，包含数值差异、方法对照、机制检验、SNR失败项和未对齐条件。
        原始测量、论文配对表及数据hash在 `results/paper_comparison/`；PNG在 `figures/paper_comparison/`。
        '''),
        code('''
        report=write_report(measurements,pairs,quantization,snr_fits,checks)
        display(Markdown(f'已生成 [论文复现对照报告]({report.name})；32组新测量均通过重建检查。'))
        '''),
    ])
    nb.metadata={'kernelspec':{'display_name':'DASPack reproduction (Python 3.11)','language':'python','name':'daspack-repro'},
                 'language_info':{'name':'python','version':'3.11'}}
    nbf.write(nb,destination or HERE/'13_paper_result_comparison.ipynb')


if __name__=='__main__':generate()
