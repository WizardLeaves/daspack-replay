# ZFP 与 H5TurboPFor 下载、编译和环境排查

本机检查结论（2026-11-05）：

| Python | ZFP/HDF5 filter 32013 | H5TurboPFor/filter 62016 |
|---|---|---|
| `paper_reproduction/.venv/bin/python` | 已有 `hdf5plugin`，通过实际压缩验证 | 本次已编译，能加载并逐值往返 |
| conda `das-n2n-py11` | 已安装 `hdf5plugin 7.1.0`，通过实际压缩验证 | 本地插件已验证能通过h5py加载 |

`.venv` 继承了 conda 环境的基础包，但安装在 `.venv` 中的新包不会反向出现在 conda 环境中。使用 notebook 的 `sys.executable` 确认真正运行哪个解释器。后续排查已将hdf5plugin 7.1.0安装到conda `das-n2n-py11`，未升级其他依赖。

## 1. ZFP：本项目安装 hdf5plugin 即可

本项目通过 `h5py + hdf5plugin.Zfp` 调用 ZFP，不要求存在名为 `zfp` 的 Python 模块。
官方提供 PyPI 和 conda-forge 预编译包：[hdf5plugin安装文档](https://hdf5plugin.readthedocs.io/en/latest/install.html)。

在终端执行：

```bash
conda activate das-n2n-py11
conda install -c conda-forge hdf5plugin
python paper_reproduction/check_codecs.py --require-zfp
```

若希望使用 pip 安装到当前 conda 环境，也可以选择以下途径，不必同时执行两种安装：

```bash
conda activate das-n2n-py11
python -m pip install hdf5plugin
python paper_reproduction/check_codecs.py --require-zfp
```

直接在 notebook 中安装可使用 `%pip install hdf5plugin`，随后重启内核。不要在错误环境下运行裸 `pip`。

若需要 ZFP 命令行/C库，官方途径是 `conda install -c conda-forge zfp`；若要直接使用 Python 的 `compress_numpy` 接口，则是 `python -m pip install zfpy`。
这两项都不是当前 notebook 的必要依赖，且只安装 `zfp` C库不会自动安装 HDF5 filter。[ZFP官方安装文档](https://zfp.readthedocs.io/en/develop/installation.html)。

## 2. H5TurboPFor：原作者源码编译

原作者地址 `dbinlbl/H5TurboPFor` 当前重定向到 [BinDong314/H5TurboPFor](https://github.com/BinDong314/H5TurboPFor)。
依赖是 [powturbo/TurboPFor-Integer-Compression](https://github.com/powturbo/TurboPFor-Integer-Compression)。
原作者安装方式是源码编译，接口为HDF5 filter `62016`，不需要 `import h5turbopfor`。
不能以普通 bitpacking 或其他整数压缩器替代这个插件。

本次已下载原始源码到 `vendor/`，编译到 `plugins/libH5Zturbopfor.dylib`，并固定：

- H5TurboPFor：`abeef6e31ff9c5c7059dafeda169ade0928a6ea5`
- TurboPFor：`1f646d98d65ee91befd3066f351f2cf386593442`

重复构建（从项目根目录执行）：

```bash
conda activate das-n2n-py11
python paper_reproduction/build_h5turbopfor.py
python paper_reproduction/check_codecs.py --require-h5turbopfor
```

编译要求：Git、make、C编译器，以及与运行环境匹配的HDF5开发头文件。macOS的C编译器可通过 `xcode-select --install` 安装；Linux使用系统C编译器与make。
若当前环境没有HDF5头文件，可安装 `conda install -c conda-forge hdf5`，或显式指定：

```bash
python paper_reproduction/build_h5turbopfor.py --hdf5-prefix /path/to/hdf5/prefix
```

脚本将所有源码和产物放在项目目录，不运行全局 `make install`。原插件源码不修改；只编译当前使用的串行滤波器及静态TurboPFor库，因此不使用其旧CMake中额外要求、但此源文件并未调用的MPI依赖。
当前TurboPFor的头文件已移至 `lib/include_`，脚本已处理；Apple Silicon使用原生ARM64构建，不安装x86二进制。
上游旧README建议HDF5 1.10，这不等于当前环境必须降级；本机已用HDF5 2.0.0头文件编译并通过实际加载/读写验证。换机器后仍需重跑检查。

## 3. Notebook和h5py如何找到插件

本项目的 `repro.available_codecs()` 自动把 `paper_reproduction/plugins` 加入h5py插件搜索路径，故新进程启动时不要求设置全局环境变量。
独立h5py程序也可这样加载：

```python
from pathlib import Path
import h5py
import numpy as np

plugin_dir = Path('paper_reproduction/plugins').resolve()
h5py.h5pl.prepend(str(plugin_dir).encode())
assert h5py.h5z.filter_avail(62016)

x = np.arange(64 * 128, dtype=np.int16).reshape(64, 128)
with h5py.File('h5turbopfor_test.h5', 'w') as f:
    f.create_dataset('data', data=x, chunks=(32, 64),
                     compression=62016, compression_opts=(0, 1, 32, 64))
with h5py.File('h5turbopfor_test.h5') as f:
    np.testing.assert_array_equal(x, f['data'][:])
```

`compression_opts=(0,1,rows,cols)` 分别表示16位类型、zigzag预处理、块行数、块列数，源自[作者Python示例](https://github.com/BinDong314/H5TurboPFor/blob/main/py-example.py)。
不要直接将int32强制转为int16；本框架将int32的两个16位字按位重解释并恢复，避免截断，文件内保存布局、源dtype、shape和字节序。
当前实现及依赖版本未必与论文的历史二进制完全相同，因此即便成功安装也不能直接宣称数值严格一致。

## 4. 一次性确认与重新运行

```bash
# 当前使用的环境：检查两种真实编码器并做读写断言
python paper_reproduction/check_codecs.py --require-zfp --require-h5turbopfor

# 使用已准备好的复现环境执行相关notebook
paper_reproduction/.venv/bin/python paper_reproduction/run_notebooks.py '00_*.ipynb' '10_*.ipynb' '12_*.ipynb'
```

IDE中也可直接选择 `paper_reproduction/.venv/bin/python`，该环境中ZFP已经可用。如果继续选择conda `das-n2n-py11`，先按第1节把hdf5plugin安装到该环境并重启内核。

## 已安装但仍显示旧结果

若仍看到 `original H5TurboPFor adapter not configured`，这是旧版本repro模块或旧单元输出；当前版本会检测本地filter62016。
在IDE中重启内核（Restart Kernel），然后从00第一个代码单元开始运行。该单元现会打印Python和repro.py的绝对路径，并重新加载当前模块。
