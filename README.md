# nm-lang

自制语言 **NMLang** 的运行环境，外加一个 `nm` 命令行工具。装到 Termux 里，几分钟搞定。
（Android 手机 + Termux，无需 root）

## 一键安装

```bash
pkg install -y curl
curl -fsSLO https://raw.githubusercontent.com/NOSLEEP468/nm-lang/main/install.sh
bash install.sh
source ~/.bashrc
nm --version
```

装完就有 `nm` 命令了。

也用 npm 装（需要先 `pkg install nodejs`）：

```bash
npm i -g nm-lang
nm-lang            # 没装过就安装；装过了就检查更新（等价 nm ctv）
nm-lang install    # 用包内自带的安装器重装
nm-lang doctor     # 看 python / nm 版本 / npm 包版本
```

> `nm-lang` 的行为是「装 / 更新」，所以不用每次手动 `npm i -g nm-lang@latest`；
> 真正决定装哪一版的是仓库里的 `version.txt`，不是 npm 包版本。

## 手动安装

```bash
pkg install python curl
curl -fsSLO https://raw.githubusercontent.com/NOSLEEP468/nm-lang/main/install.py
python install.py     # 选 4 全部安装
source ~/.bashrc
```

> 想把它叫 `nm_install.py` 也行，存成什么名字不影响使用：
> ```bash
> curl -fsSLO https://raw.githubusercontent.com/NOSLEEP468/nm-lang/main/install.py
> mv install.py nm_install.py && python nm_install.py
> ```
> 仓库和 Release 里固定叫 `install.py`，是因为 `nm ctv` 按这个名字下载新版；
> 改名会让已经在用的手机更新时 404，所以这里不动。

## 用法

```bash
nm python a.py                 # 用 Python 跑脚本
nm lang a.nm                   # 跑 NMLang 脚本
nm new a.txt 10kb hi           # 生成指定大小的文件（支持 b/kb/mb/gb）
nm --version                   # 版本
nm versions                    # 列出所有已发布版本
nm install v1.2.0              # 一键切换到某个版本
nm install latest              # 回到最新版
nm ctv                         # 检查并自动更新
nm install                     # 重新进入安装模式
```

### nm new 的几种写法

```bash
nm new a.txt 10kb hello            # 直接写内容
nm new a.txt 10kb "hello world"    # 有空格就加引号
nm new a.txt 10kb 'text("hi")'     # 老写法要保留也行，但必须整体加引号
nm new a.txt 10kb --text "hi"      # 显式指定
nm new a.txt 10kb --zeros          # 空文件（稀疏，不占空间）
```

> 别直接敲 `nm new a.txt 10kb text("hi")`：小括号是 bash 的语法符号，
> 不加引号会被 shell 拦下，报 `syntax error near unexpected token '('`。

## NMLang 语法

```
# 注释
print "你好"
print 1 + 2 * 3
```

只支持常量与四则运算（`+ - * / // % **`），字符串字面量，`print` 输出。
用 AST 白名单求值，不执行任意代码。

## 自更新

`nm ctv` 是带动画的：

```
  🌍  加载互联网，检查新版本 3.2s
  ┌─────────────────┐
  │ 版本更新        │
  │ 本地版本  1.4.1 │
  │ 远端版本  1.4.2 │
  └─────────────────┘
  更新版本   [████████░░░░░░░░░░░░]  40%  13.6 KB / 34.1 KB
  ✔ 已下载 34.1 KB
  安装新版本 [████████████████████] 完成
  ✔ 更新完成  1.4.1 → 1.4.2
```

关掉动画（适合写进脚本或重定向到文件）：

```bash
NM_ANIM=0 nm ctv
```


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

## 局域网网页 `nm lanw`

把手机变成一个局域网小网站，同一 WiFi 下的电脑/别的手机都能打开：

```bash
nm lanw cd /sdcard/Download/index.html    # 指定要显示的页面
nm lanw                                   # 启动，打印 http://192.168.x.x:8080
```

- 页面同目录的图片 / CSS / JS 会一起被提供
- `nm lanw port 9000` 换端口，`nm lanw url` 打印地址，`nm lanw stop` 停止
- 前台运行，Ctrl+C 也能停

## 看图片和视频 `nm pv`

```bash
nm pv al                              # 申请摄像头 + 存储（图片视频）权限
nm pv dp cd /sdcard/DCIM/a.jpg        # 终端里显示图片，看完自动清除
nm pv dp cd /sdcard/Download/a.mp4    # 终端里播放视频，播完自动清除
```

- 用 `▀` 半块字符 + 真彩色渲染，按终端宽度自适应
- 图片默认停留 3 秒（`--hold 5`），`--keep` 不清屏，`--open` 用系统看图器
- 视频 `--fps 12` 调帧率、`--limit 20` 只放 20 秒
- 需要 ffmpeg：`pkg install ffmpeg`；没装会自动退回系统查看器

## 删除与卸载 `nm rm`

```bash
nm rm 文件.txt             # 删当前目录的文件（会问一次）
nm rm cd /sdcard/DCIM/x.jpg  # 删指定路径的文件
nm rm -y 文件.txt           # 跳过确认
nm rm -n 文件.txt           # 只显示会删什么，不真删
nm rm                       # 卸载 nm 本身
```

安全规则：

- **只删文件**，遇到目录直接拒绝
- `/`、家目录、`~/.nm`、`nm` 命令本体、`~/.bashrc` 一律拒绝删除
- 默认逐条确认，删除前显示大小和修改时间
- 卸载会删 `~/.nm`、`~/.local/bin/nm`，并清掉 `~/.bashrc` 里那行 PATH；
  你写的 `.nm` 脚本和 `nm new` 生成的文件不动

## 版本切换

```bash
nm versions              # 看有哪些版本
nm install v1.2.0        # 切过去
nm install latest        # 切回最新
```

切换后 `nm --version` 显示的就是目标版本。**注意**：切到旧版后别跑 `nm ctv`，
它会把你升回最新版。

如果切到的旧版本身还没有 `nm versions`（v1.4.0 之前的版本都没有），用这个兜底：

```bash
python ~/.nm/releases.py install v1.4.0
```

## 历史版本

每个版本都是一个 GitHub Release，`install.py` 作为附件可以直接下载：

| 版本 | 内容 |
|---|---|
| **v1.4.7**（最新） | 新增 `nm rm`：删文件 / 卸载 nm |
| v1.4.6 | 安装器脚本名统一为 `nm_install.py` |
| v1.4.5 | 新增 `nm lanw` 局域网网页、`nm pv` 权限申请与终端内看图看视频 |
| v1.4.2 | `nm ctv` 换成动画版：转地球检查版本 → 告示牌 → 进度条 → 绿色「更新完成」 |
| v1.4.1 | 版本不存在时给出可用版本列表；4xx 不再无谓重试 |
| v1.4.0 | 新增 `nm versions` 列版本、`nm install v1.2.0` 一键切换 |
| **v1.3.2**（最新） | 修补：`nm new` 不再要求写 `text("...")`（那个括号不加引号会让 bash 报 `syntax error near unexpected token '('`） |
| v1.3.1 | 更新前校验远端版本与下载内容一致，避免 CDN 缓存装错版本 |
| v1.3.0 | `NM_UPDATE_BASE` 镜像开关、下载超时放宽到 180s |
| v1.2.0 | 首个可用版本，修复原安装器的 11 个缺陷 |

全部版本：https://github.com/NOSLEEP468/nm-lang/releases

**装回某个历史版本**（例如 v1.2.0）：

```bash
curl -fsSLO https://github.com/NOSLEEP468/nm-lang/releases/download/v1.2.0/install.py
python install.py     # 选 4 全部安装
```

装回旧版后不要马上跑 `nm ctv`，否则会被自动更新回最新版。

## 常见问题

**`nm ctv` 提示"无法获取远程版本"**
国内容易连不上 `raw.githubusercontent.com`。设一个镜像即可，不用改代码：

```bash
export NM_UPDATE_BASE=https://你的镜像地址
```

镜像目录里需要放同样的 `version.txt` 和 `install.py`。

**更新后版本号没变**
GitHub 的 raw 有约 5 分钟 CDN 缓存，刚推的版本可能还取不到。脚本检测到"下载到的版本 ≠ 远端公布的版本"会拒绝安装，过几分钟再 `nm ctv` 即可。

**卸载**

```bash
rm -rf ~/.nm ~/.local/bin/nm
# 再把 ~/.bashrc 里那行 export PATH=... 删掉
```

## 说明

- 安装位置：`~/.nm/`（解释器在 `~/.nm/lang/`），命令在 `~/.local/bin/nm`
- 不会读取手机里的任何个人文件，只写上述几个目录，以及 `~/.bashrc` 里加一行 PATH
- 许可证：MIT
