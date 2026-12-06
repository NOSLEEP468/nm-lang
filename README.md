# nm-lang

自制语言 **NMLang** 的最小编译/解释环境，以及 `nm` 命令行工具。全部由 `install.py` 一键安装到 Termux。

## 安装

```bash
pkg install python curl
curl -fsSLO https://raw.githubusercontent.com/NOSLEEP468/nm-lang/main/install.py
python install.py     # 选 4 全部安装
source ~/.bashrc
```

## 用法

```bash
nm python a.py                 # 用 Python 跑脚本
nm lang a.nm                   # 跑 NMLang 脚本
nm new a.txt 10kb text("hi")   # 生成指定大小的文件（支持 b/kb/mb/gb）
nm --version                   # 版本
nm ctv                         # 检查并自动更新
nm install                     # 重新进入安装模式
```

## NMLang 语法

```
# 注释
print "你好"
print 1 + 2 * 3
```

只支持常量与四则运算（`+ - * / // % **`），字符串字面量，`print` 输出。
用 AST 白名单求值，不执行任意代码。

## 自更新

`nm ctv` 会读取本仓库的 `version.txt`，发现新版本就下载 `install.py`，先用
`py_compile` 校验，通过后才执行。更新完脚本会立刻退出（避免 bash 读到被重写的自身）。

如果手机访问不了 `raw.githubusercontent.com`，可以换镜像，不用改代码：

```bash
export NM_UPDATE_BASE=https://某个镜像地址     # 临时
# 或写进 ~/.bashrc 永久生效
nm ctv
```

镜像目录里需要同样有 `version.txt` 和 `install.py`。

安装位置：`~/.nm/`（解释器在 `~/.nm/lang/`），命令在 `~/.local/bin/nm`。
