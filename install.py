#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
自制语言编程环境 - Termux 安装器
运行: python install1.py（或 install.py）
仓库: https://github.com/NOSLEEP468/nm-lang

v1.1.0 修复清单
 1. ensure_dirs 不再每次都把 version.txt 覆盖成当前版本（否则在线更新后版本号被打回旧值）
 2. 安装器把自己复制到 ~/.nm/install.py，修好原本必然失败的 nm install
 3. bash / python 路径改为安装时探测，不再硬编码 Termux 路径
 4. 远端地址仍是占位符时，nm ctv 直接说明未配置，不再空跑 curl
 5. nm ctv 下载后先做 py_compile 校验再执行，拒绝执行坏文件
 6. 自动更新模式不再执行 pkg update（慢且可能与远端更新冲突）
 7. nm new 改成分块流式写入，并有磁盘剩余空间与大小上限检查（原来 1gb 直接撑爆内存）
 8. nmlang 解释器用 AST 白名单求值，原 eval() 可执行任意代码
 9. 无参数 / --help / 输错参数都有正确退出码；input() 遇 EOF 不再抛栈
10. 所有 shell 调用都检查返回值并给出失败提示；.bashrc 读取容错非 UTF-8
"""

import os
import shutil
import subprocess
import sys
from pathlib import Path

HOME = Path.home()
NM_DIR = HOME / ".nm"
BIN_DIR = HOME / ".local" / "bin"
NM_LANG_DIR = NM_DIR / "lang"
NM_RUNNER = BIN_DIR / "nm"
NM_INSTALLER = NM_DIR / "install.py"
NEWFILE_PY = NM_DIR / "newfile.py"
RELEASES_PY = NM_DIR / "releases.py"
UPDATE_PY = NM_DIR / "update.py"
VERSION_FILE = NM_DIR / "version.txt"
CURRENT_VERSION = "1.4.2"

# 换成你自己的远程地址
REMOTE_VERSION_URL = "https://raw.githubusercontent.com/NOSLEEP468/nm-lang/main/version.txt"
REMOTE_UPDATE_URL = "https://raw.githubusercontent.com/NOSLEEP468/nm-lang/main/install.py"
# 地址里若还有 yourname 这类占位符，就视为没配置远程更新
REMOTE_CONFIGURED = "yourname" not in REMOTE_VERSION_URL

# 版本列表/历史版本下载（GitHub Releases）
RELEASES_API_URL = "https://api.github.com/repos/NOSLEEP468/nm-lang/releases"
RELEASES_DOWNLOAD_URL = "https://github.com/NOSLEEP468/nm-lang/releases/download"

NM_TEMPLATE = r'''#!@BASH@
# nm - 自制语言运行器（由 install1.py 生成）

NM_DIR="@NM_DIR@"
LANG_DIR="@LANG_DIR@"
INSTALLER="@INSTALLER@"
VERSION_FILE="@VERSION_FILE@"
CURRENT_VERSION="@VERSION@"
PY="@PY@"

usage() {
  echo "nm - 自制语言运行器"
  echo "用法:"
  echo "  nm python X.py                 运行 Python 文件"
  echo "  nm lang X.nm                   运行自制语言文件"
  echo "  nm new 文件 大小 [内容]        创建指定大小文件"
  echo "  nm --version                   显示版本"
  echo "  nm ctv                         检查并自动更新"
  echo "  nm versions                    列出所有已发布版本"
  echo "  nm install                     进入安装模式"
  echo "  nm install v1.2.0              切换到指定版本"
}

show_version() {
  if [ -f "$VERSION_FILE" ]; then
    echo "nm 版本: $(cat "$VERSION_FILE")"
  else
    echo "nm 版本: $CURRENT_VERSION"
  fi
}

# 确保能找到 python（安装时记下的路径失效时自动回退）
need_py() {
  if command -v "$PY" >/dev/null 2>&1; then
    return 0
  fi
  if command -v python3 >/dev/null 2>&1; then PY=python3
  elif command -v python >/dev/null 2>&1; then PY=python
  else
    echo "[nm] 找不到 python，请先 pkg install python"
    return 1
  fi
}

case "$1" in
  --version|-v)
    show_version
    ;;
  --help|-h)
    usage
    ;;
  "")
    usage
    exit 1
    ;;
  ctv|update)
    need_py || exit 1
    exec "$PY" "$NM_DIR/update.py" "$@"
    ;;
  new)
    shift
    need_py || exit 1
    "$PY" "$NM_DIR/newfile.py" "$@"
    ;;
  python)
    shift
    if [ $# -eq 0 ]; then
      echo "用法: nm python X.py"
      exit 1
    fi
    need_py || exit 1
    exec "$PY" "$@"
    ;;
  lang)
    shift
    if [ $# -eq 0 ]; then
      echo "用法: nm lang X.nm"
      exit 1
    fi
    need_py || exit 1
    exec "$PY" "$LANG_DIR/nmlang.py" "$@"
    ;;
  versions|ver|list)
    need_py || exit 1
    exec "$PY" "$NM_DIR/releases.py" list
    ;;
  install)
    shift
    if [ $# -eq 0 ]; then
      need_py || exit 1
      exec "$PY" "$INSTALLER"
    fi
    need_py || exit 1
    exec "$PY" "$NM_DIR/releases.py" install "$@"
    ;;
  *)
    usage
    exit 1
    ;;
esac
'''

NMLANG_SRC = r'''#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""自制语言 NMLang 最小解释器骨架

语法：
  print "文本"        打印字符串
  print 1 + 2 * 3     打印算术结果（只支持数字、字符串、四则与括号）
  # 开头为注释
"""

import ast
import operator
import sys

_BIN_OPS = {
    ast.Add: operator.add,
    ast.Sub: operator.sub,
    ast.Mult: operator.mul,
    ast.Div: operator.truediv,
    ast.FloorDiv: operator.floordiv,
    ast.Mod: operator.mod,
    ast.Pow: operator.pow,
}
_UNARY_OPS = {ast.UAdd: operator.pos, ast.USub: operator.neg}
_MAX_EXPONENT = 64
_MAX_REPEAT = 100000
_MAX_LEN = 200


def _eval(node):
    """只允许常量与四则运算，杜绝 eval() 执行任意代码。"""
    if isinstance(node, ast.Constant):
        if isinstance(node.value, (int, float, str, bool)):
            return node.value
        raise ValueError("不支持的常量类型")
    if isinstance(node, ast.BinOp):
        op = _BIN_OPS.get(type(node.op))
        if op is None:
            raise ValueError("不支持的运算符")
        left = _eval(node.left)
        right = _eval(node.right)
        if isinstance(node.op, ast.Pow) and abs(right) > _MAX_EXPONENT:
            raise ValueError("幂次过大")
        if isinstance(node.op, ast.Mult):
            if isinstance(left, str) and right > _MAX_REPEAT:
                raise ValueError("字符串重复次数过大")
            if isinstance(right, str) and left > _MAX_REPEAT:
                raise ValueError("字符串重复次数过大")
        return op(left, right)
    if isinstance(node, ast.UnaryOp):
        op = _UNARY_OPS.get(type(node.op))
        if op is None:
            raise ValueError("不支持的单目运算符")
        return op(_eval(node.operand))
    raise ValueError("不支持的语法")


def safe_eval(expr):
    if len(expr) > _MAX_LEN:
        raise ValueError("表达式过长")
    tree = ast.parse(expr, mode="eval")
    return _eval(tree.body)


def run_source(src):
    for lineno, line in enumerate(src.splitlines(), 1):
        line = line.strip()
        if not line or line.startswith("#"):
            continue
        if line.startswith("print ") or line == "print":
            arg = line[len("print"):].strip()
            if not arg:
                print()
                continue
            if (arg[0] == arg[-1]) and arg[0] in "\"'" and len(arg) >= 2:
                print(arg[1:-1])
                continue
            try:
                print(safe_eval(arg))
            except Exception:
                print(f"[NMLang] 第{lineno}行: 表达式无效 -> {arg}")
        else:
            print(f"[NMLang] 第{lineno}行: 未识别指令 -> {line}")


def main():
    if len(sys.argv) < 2:
        print("用法: nmlang <file.nm>")
        sys.exit(1)
    path = sys.argv[1]
    try:
        with open(path, "r", encoding="utf-8") as f:
            src = f.read()
    except OSError as e:
        print(f"[NMLang] 无法读取 {path}: {e}")
        sys.exit(1)
    run_source(src)


if __name__ == "__main__":
    main()
'''

UPDATE_SRC = r'''#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""nm ctv —— 带动画的自动更新（由 install1.py 生成）"""
import os
import re
import subprocess
import sys
import tempfile
import threading
import time
import unicodedata
import urllib.error
import urllib.request

VURL = "@RVURL@"
IURL = "@RUURL@"
CONFIGURED = "@CONFIGURED@" == "1"
NM_DIR = "@NM_DIR@"
VERSION_FILE = "@VERSION_FILE@"

TIMEOUT = 120
ATTEMPTS = 3
GLOBE = ("🌍", "🌎", "🌏", "🌎")
FULL, EMPTY = "█", "░"

TTY = sys.stdout.isatty() and os.environ.get("NM_ANIM", "1") != "0"
COLORS = {"reset": "\x1b[0m", "bold": "\x1b[1m", "dim": "\x1b[2m",
          "green": "\x1b[32m", "cyan": "\x1b[36m", "yellow": "\x1b[33m",
          "red": "\x1b[31m"}
CLEAR = "\x1b[2K\r" if TTY else ""
if not TTY:
    COLORS = {k: "" for k in COLORS}


def paint(text, color=""):
    if not color or not TTY:
        return text
    return COLORS[color] + text + COLORS["reset"]


def dwidth(text):
    w = 0
    for ch in text:
        w += 2 if unicodedata.east_asian_width(ch) in ("W", "F") else 1
    return w


def say(text=""):
    sys.stdout.write(text + "\n")
    sys.stdout.flush()


def live(text):
    sys.stdout.write(CLEAR + text)
    sys.stdout.flush()


def human(n):
    if not n or n <= 0:
        return "0 B"
    f = float(n)
    for unit in ("B", "KB", "MB", "GB"):
        if f < 1024 or unit == "GB":
            return ("%d %s" % (f, unit)) if unit == "B" else ("%.1f %s" % (f, unit))
        f /= 1024.0


def read_local():
    try:
        with open(VERSION_FILE, encoding="utf-8") as f:
            return f.read().strip()
    except OSError:
        return ""


def write_version(text):
    with open(VERSION_FILE, "w", encoding="utf-8") as f:
        f.write(text.strip() + "\n")


def fetch(url, on_chunk=None):
    last = None
    for attempt in range(ATTEMPTS):
        try:
            req = urllib.request.Request(url, headers={
                "Accept": "application/vnd.github+json",
                "User-Agent": "nm-updater",
                "Cache-Control": "no-cache",
            })
            with urllib.request.urlopen(req, timeout=TIMEOUT) as resp:
                total = int(resp.headers.get("Content-Length") or 0)
                buf = bytearray()
                reader = getattr(resp, "read1", resp.read)
                while True:
                    chunk = reader(8192)
                    if not chunk:
                        break
                    buf += chunk
                    if on_chunk:
                        on_chunk(len(buf), total)
                return bytes(buf)
        except urllib.error.HTTPError as exc:
            if 400 <= exc.code < 500:
                raise
            last = exc
        except Exception as exc:
            last = exc
        if attempt + 1 < ATTEMPTS:
            time.sleep(2)
    raise last


def signboard(title, lines):
    rows = [title] + list(lines)
    inner = max(dwidth(r) for r in rows) + 2
    say(paint("  ┌" + "─" * inner + "┐", "cyan"))
    for i, row in enumerate(rows):
        pad = inner - dwidth(row) - 1
        text = row + " " * max(0, pad)
        if i == 0:
            say(paint("  │ ", "cyan") + paint(text, "bold") + paint("│", "cyan"))
        else:
            say(paint("  │ ", "cyan") + text + paint("│", "cyan"))
    say(paint("  └" + "─" * inner + "┘", "cyan"))


def progress_line(tag, done, total, width=20):
    if total:
        frac = min(1.0, done / float(total))
        filled = int(frac * width)
        body = paint(FULL * filled, "cyan") + paint(EMPTY * (width - filled), "dim")
        right = "%3d%%  %s / %s" % (int(frac * 100), human(done), human(total))
    else:
        pos = int(done / 4096.0) % max(1, width - 4)
        cells = [EMPTY] * width
        for k in range(4):
            if 0 <= pos + k < width:
                cells[pos + k] = FULL
        body = paint("".join(cells), "cyan")
        right = "%s" % human(done)
    return "  %-9s [%s] %s" % (tag, body, paint(right, "dim"))


def done_line(tag, note="完成"):
    return "  %-9s [%s] %s" % (tag, paint(FULL * 20, "cyan"), paint(note, "dim"))


def _run_animated(label, fn, render):
    if not TTY:
        say("  %s ..." % label)
        return fn()
    box, done = {}, {"v": False}

    def runner():
        try:
            box["v"] = fn()
        except BaseException as exc:
            box["e"] = exc
        done["v"] = True

    threading.Thread(target=runner, daemon=True).start()
    start = time.time()
    i = 0
    while not done["v"]:
        live(render(i, time.time() - start, label))
        i += 1
        time.sleep(0.18)
    sys.stdout.write(CLEAR)
    sys.stdout.flush()
    if "e" in box:
        raise box["e"]
    return box["v"]


def spin(label, fn):
    def render(i, elapsed, _label):
        return "  %s  %s %s" % (GLOBE[i % len(GLOBE)], _label,
                                paint("%.1fs" % elapsed, "dim"))
    return _run_animated(label, fn, render)


def bounce(label, fn):
    def render(i, elapsed, _label):
        width, span = 20, 6
        pos = int(i * 1.5) % (2 * (width - span))
        pos = pos if pos <= width - span else 2 * (width - span) - pos
        cells = [EMPTY] * width
        for k in range(span):
            if 0 <= pos + k < width:
                cells[pos + k] = FULL
        return "  %-9s [%s]" % (_label, paint("".join(cells), "cyan"))
    return _run_animated(label, fn, render)


def main():
    local = read_local()
    say()

    if not CONFIGURED:
        say(paint("  ✘ 还没配置远程更新地址", "red"))
        say("    改 install1.py 顶部的 REMOTE_VERSION_URL / REMOTE_UPDATE_URL，")
        say("    或设置镜像：export NM_UPDATE_BASE=https://你的镜像地址")
        return 1

    vurl, iurl = VURL, IURL
    base = os.environ.get("NM_UPDATE_BASE", "").strip().rstrip("/")
    if base:
        vurl = base + "/version.txt"
        iurl = base + "/install.py"
        say(paint("  使用镜像 %s" % base, "dim"))

    try:
        remote = spin("加载互联网，检查新版本",
                      lambda: fetch(vurl).decode("utf-8", "replace").strip())
    except Exception as exc:
        say(paint("  ✘ 检查更新失败：%s" % exc, "red"))
        say("    检查网络，或设置镜像：export NM_UPDATE_BASE=...")
        return 1

    if not remote:
        say(paint("  ✘ 远端版本号为空，放弃更新", "red"))
        return 1

    if local == remote:
        signboard("版本检查", ["当前版本  %s" % (local or "未知"),
                               "远端版本  %s" % remote])
        say("  " + paint("✔ 已是最新版本", "green"))
        say()
        return 0

    signboard("版本更新", ["本地版本  %s" % (local or "未知"),
                           "远端版本  %s" % remote])

    def on_chunk(done, total):
        live(progress_line("更新版本", done, total))

    try:
        blob = fetch(iurl, on_chunk=on_chunk if TTY else None)
    except Exception as exc:
        sys.stdout.write(CLEAR)
        say(paint("  ✘ 下载失败：%s" % exc, "red"))
        return 1
    if TTY:
        sys.stdout.write("\n")
        sys.stdout.flush()
    else:
        say(progress_line("更新版本", len(blob), len(blob)))
    say("  " + paint("✔ 已下载 %s" % human(len(blob)), "green"))

    text = blob.decode("utf-8", "replace")
    match = re.search(r'^CURRENT_VERSION = "([^"]+)"', text, re.M)
    if not match:
        say(paint("  ✘ 下载内容不是安装器，已放弃", "red"))
        return 1
    if match.group(1) != remote:
        say(paint("  ✘ 版本不一致：远端公布 %s，文件是 %s" % (remote, match.group(1)), "red"))
        say("    GitHub 的 CDN 可能还没刷新，过几分钟再试")
        return 1

    fd, tmp = tempfile.mkstemp(suffix=".py")
    os.close(fd)
    try:
        with open(tmp, "w", encoding="utf-8") as f:
            f.write(text)
        env = dict(os.environ, NM_AUTO_INSTALL="1")

        def do_install():
            return subprocess.run([sys.executable, tmp], env=env,
                                  stdout=subprocess.PIPE, stderr=subprocess.STDOUT)

        proc = bounce("安装新版本", do_install)
    finally:
        try:
            os.unlink(tmp)
        except OSError:
            pass

    if proc.returncode != 0:
        say(paint("  ✘ 安装失败（返回 %d）" % proc.returncode, "red"))
        lines = (proc.stdout or b"").decode("utf-8", "replace").strip().splitlines()[-6:]
        for line in lines:
            say("    " + line)
        return 1

    try:
        write_version(remote)
    except OSError as exc:
        say(paint("  ⚠ 写入版本号失败：%s" % exc, "yellow"))

    say(done_line("安装新版本"))
    say()
    if local:
        say("  " + paint("✔ 更新完成  %s → %s" % (local, remote), "green"))
    else:
        say("  " + paint("✔ 更新完成  %s" % remote, "green"))
    say("  " + paint("重开终端或执行 source ~/.bashrc", "dim"))
    say()
    return 0


if __name__ == "__main__":
    sys.exit(main())'''

RELEASES_SRC = r'''#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""nm versions / nm install <版本> 的实现（由 install1.py 生成）"""
import json
import os
import re
import subprocess
import sys
import tempfile
import time
import urllib.error
import urllib.request
from pathlib import Path

API = "@API@"
DOWNLOAD = "@DOWNLOAD@"
NM_DIR = Path("@NM_DIR@")
VERSION_FILE = Path("@VERSION_FILE@")
TIMEOUT = 120      # 移动网络下 GitHub 可能很慢
ATTEMPTS = 3


def current_version():
    try:
        return VERSION_FILE.read_text(encoding="utf-8").strip()
    except OSError:
        return ""


def fetch(url, decode=True):
    last = None
    for i in range(ATTEMPTS):
        try:
            req = urllib.request.Request(url, headers={
                "Accept": "application/vnd.github+json",
                "User-Agent": "nm-version-tool",
            })
            with urllib.request.urlopen(req, timeout=TIMEOUT) as r:
                raw = r.read()
            return raw.decode("utf-8", "replace") if decode else raw
        except urllib.error.HTTPError as e:
            # 4xx 是确定性错误（版本不存在等），重试没意义
            if 400 <= e.code < 500:
                raise
            last = e
            if i + 1 < ATTEMPTS:
                print("[net] 第 %d 次失败：%s，重试..." % (i + 1, e))
                time.sleep(3)
        except Exception as e:
            last = e
            if i + 1 < ATTEMPTS:
                print("[net] 第 %d 次失败：%s，重试..." % (i + 1, e))
                time.sleep(3)
    raise last


def releases():
    data = json.loads(fetch(API))
    out = []
    for r in data:
        if r.get("draft"):
            continue
        out.append({
            "tag": r["tag_name"],
            "date": (r.get("published_at") or "")[:10],
            "prerelease": bool(r.get("prerelease")),
        })
    return out


def cmd_list():
    cur = current_version()
    print("当前版本: %s" % (cur or "未知"))
    try:
        rs = releases()
    except Exception as e:
        print("[versions] 无法获取版本列表: %s" % e)
        print("[versions] 需要能访问 api.github.com")
        return 1
    if not rs:
        print("[versions] 远端还没有发布任何版本")
        return 1
    print()
    for i, r in enumerate(rs):
        tags = []
        if i == 0 and not r["prerelease"]:
            tags.append("最新")
        if r["prerelease"]:
            tags.append("预发布")
        if r["tag"].lstrip("vV") == cur:
            tags.append("当前")
        print("  %-8s %-6s %s" % (r["tag"], r["date"], "  ".join(tags)))
    print()
    print("切换版本 : nm install v1.2.0")
    print("回到最新 : nm install latest")
    return 0


def resolve(tag):
    t = tag.strip()
    if t.lower() in ("latest", "newest", "last"):
        try:
            return json.loads(fetch(API + "/latest"))["tag_name"]
        except Exception as e:
            print("[install] 无法确定最新版本: %s" % e)
            return None
    return t if t.lower().startswith("v") else "v" + t


def cmd_install(tag):
    target = resolve(tag)
    if not target:
        return 1
    want = target.lstrip("vV")
    cur = current_version()
    if want == cur:
        print("[install] 当前已经是 %s 了。" % cur)
        return 0

    url = "%s/%s/install.py" % (DOWNLOAD, target)
    print("[install] 下载 %s ...（网络慢时可能要等一两分钟）" % target)
    try:
        text = fetch(url)
    except urllib.error.HTTPError as e:
        if e.code == 404:
            print("[install] 没有 %s 这个版本。" % target)
            try:
                tags = [r["tag"] for r in releases()]
                if tags:
                    print("[install] 可用版本: " + "  ".join(tags))
            except Exception:
                print("[install] 用 nm versions 查看可用版本")
            return 1
        print("[install] 下载失败: %s" % e)
        return 1
    except Exception as e:
        print("[install] 下载失败: %s" % e)
        print("[install] 需要能访问 github.com；也可以 nm versions 看看有哪些版本")
        return 1

    m = re.search(r'^CURRENT_VERSION = "([^"]+)"', text, re.M)
    if not m:
        print("[install] 下载到的不是安装器，已放弃")
        return 1
    if m.group(1) != want:
        print("[install] 版本不符：想要 %s，文件是 %s，已放弃" % (want, m.group(1)))
        return 1

    fd, tmp = tempfile.mkstemp(suffix=".py")
    os.close(fd)
    try:
        with open(tmp, "w", encoding="utf-8") as f:
            f.write(text)
        print("[install] 安装 %s ..." % target)
        r = subprocess.run([sys.executable, tmp],
                           env=dict(os.environ, NM_AUTO_INSTALL="1"))
        if r.returncode != 0:
            print("[install] 安装脚本失败，返回 %d" % r.returncode)
            return 1
    finally:
        try:
            os.unlink(tmp)
        except OSError:
            pass

    # 旧版安装器写版本号是“只升不降”，这里强制写回目标版本
    try:
        VERSION_FILE.write_text(want + "\n", encoding="utf-8")
    except OSError as e:
        print("[install] 写入版本号失败: %s" % e)

    print()
    print("[install] 已切换到 %s" % target)
    print("[install] nm --version 确认；nm ctv 会升回最新版")
    print("[install] 若切到了没有 nm versions 的旧版，可用：")
    print("[install]   python %s/releases.py install <版本>" % NM_DIR)
    return 0


def cmd_here():
    print(current_version())
    return 0


def main():
    args = sys.argv[1:]
    if not args or args[0] in ("list", "ls", "versions"):
        return cmd_list()
    if args[0] == "current":
        return cmd_here()
    if args[0] == "install":
        if len(args) < 2:
            print("用法: nm install <版本>，例如 nm install v1.2.0 / nm install latest")
            return 1
        return cmd_install(args[1])
    print("用法: nm versions | nm install <版本>")
    return 1


if __name__ == "__main__":
    sys.exit(main())
'''

NEWFILE_SRC = r'''#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
nm new 文件名 大小 [内容]
大小支持 b/kb/mb/gb，不区分大小写。
不给内容则创建稀疏空文件；给 --zeros 效果相同。
"""
import os
import re
import shutil
import sys

MAX_SIZE = 4 * 1024 ** 3   # 单个文件上限 4GB
CHUNK = 1024 * 1024        # 每次写 1MB，避免把整个文件塞进内存

USAGE = """用法: nm new 文件名 大小 [内容]
  大小: b / kb / mb / gb，例如 10kb、2mb
  内容: 直接写，多个词自动用空格连起来

示例:
  nm new a.txt 10kb hello
  nm new a.txt 10kb "hello world"
  nm new a.txt 10kb 'text("hello")'   <- 带括号时必须加引号
  nm new a.txt 10kb --text "hello"
  nm new a.txt 10kb --zeros           <- 生成空文件

注意: 不要直接敲 text("x")，不加引号 bash 会在程序启动前就报
      syntax error near unexpected token `('
"""

TEXT_RE = re.compile(r"^text\s*\((.*)\)$", re.S)


def parse_size(size):
    m = re.match(r"^(\d+)\s*(b|kb|mb|gb)?$", str(size).strip().lower())
    if not m:
        raise ValueError("大小格式错误: %s" % size)
    num = int(m.group(1))
    mult = {"b": 1, "kb": 1024, "mb": 1024 ** 2, "gb": 1024 ** 3}[m.group(2) or "b"]
    return num * mult


def _strip_quotes(raw):
    if len(raw) >= 2 and raw[0] == raw[-1] and raw[0] in "\"'":
        return raw[1:-1]
    if raw[:1] in ("'", '"') or raw[-1:] in ("'", '"'):
        raise ValueError("引号没有成对: %s" % raw)
    return raw


def _unwrap_text(raw):
    m = TEXT_RE.match(raw)
    if m:
        return m.group(1).strip()
    if raw.startswith("text(") or raw.startswith("text ("):
        raise ValueError("text() 括号没闭合；也可以直接写内容，例如: nm new a.txt 10kb hello")
    return raw


def parse_content(args):
    """返回 (content, zeros)。

    支持:
      内容                     多个词自动连起来
      "内容" / '内容'          去掉外层引号
      text("内容") / text(内容) 去掉 text() 包装（要加 shell 引号）
      --text 内容 / -t 内容     显式指定
      --zeros / -z             空文件
    """
    argv = list(args)
    explicit = None
    zeros = False
    rest = []
    i = 0
    while i < len(argv):
        a = argv[i]
        if a in ("--zeros", "-z"):
            zeros = True
            i += 1
            continue
        if a in ("--text", "-t"):
            if i + 1 >= len(argv):
                raise ValueError("--text 后面缺少内容")
            explicit = argv[i + 1]
            i += 2
            continue
        rest.append(a)
        i += 1

    if explicit is not None:
        return explicit, zeros
    raw = " ".join(rest).strip()
    if not raw:
        return "", zeros
    return _strip_quotes(_unwrap_text(raw)), zeros


def free_bytes(directory):
    try:
        return shutil.disk_usage(directory or ".").free
    except OSError:
        return None


def write_filled(path, total, content):
    """流式写入：内容循环填充到 total 字节。"""
    unit = (content + "\n").encode("utf-8") if content else b""
    with open(path, "wb") as f:
        if not unit:
            f.truncate(total)
            return
        block = (unit * (CHUNK // len(unit) + 1))[:CHUNK]
        written = 0
        while written < total:
            piece = block[: total - written]
            f.write(piece)
            written += len(piece)


def main():
    if len(sys.argv) < 3:
        print(USAGE)
        sys.exit(1)
    fname = sys.argv[1]
    size_str = sys.argv[2]

    try:
        content, zeros = parse_content(sys.argv[3:])
    except ValueError as e:
        print("[new] %s" % e)
        sys.exit(1)
    if zeros and content:
        print("[new] --zeros 和内容不能同时给")
        sys.exit(1)

    try:
        total = parse_size(size_str)
    except ValueError as e:
        print("[new] %s" % e)
        sys.exit(1)
    if total > MAX_SIZE:
        print("[new] 大小超过上限 4GB")
        sys.exit(1)

    target_dir = os.path.dirname(os.path.abspath(fname))
    if not os.path.isdir(target_dir):
        print("[new] 目录不存在: %s" % target_dir)
        sys.exit(1)
    free = free_bytes(target_dir)
    if free is not None and free < total + 1024 * 1024:
        print("[new] 空间不足：需要 %d 字节，可用 %d 字节" % (total, free))
        sys.exit(1)

    try:
        write_filled(fname, total, content)
    except OSError as e:
        print("[new] 写入失败: %s" % e)
        sys.exit(1)

    print("[new] 已创建 %s，大小 %d 字节" % (fname, os.path.getsize(fname)))
    if not content and not zeros:
        print("[new] 提示: 想填内容就写成 nm new %s %s hello" % (fname, size_str))


if __name__ == "__main__":
    main()
'''


# ---------- 基础工具 ----------

def is_termux():
    prefix = os.environ.get("PREFIX", "")
    if "com.termux" in prefix:
        return True
    return Path("/data/data/com.termux/files/usr").is_dir()


def python_cmd():
    for name in ("python3", "python"):
        p = shutil.which(name)
        if p:
            return p
    return sys.executable or "python3"


def bash_cmd():
    # Termux 的 bash 在 /usr/bin/env 之外，优先用它自己的绝对路径
    termux_bash = "/data/data/com.termux/files/usr/bin/bash"
    if is_termux() and Path(termux_bash).exists():
        return termux_bash
    p = shutil.which("bash")
    if p:
        return p
    if is_termux():
        return termux_bash
    return "/bin/bash"


def run(cmd, check=False):
    print(f"[执行] {cmd}")
    try:
        r = subprocess.run(cmd, shell=True, check=check)
        if r.returncode != 0:
            print(f"[警告] 命令返回 {r.returncode}")
            return False
        return True
    except subprocess.CalledProcessError as e:
        print(f"[失败] 命令失败，返回 {e.returncode}")
        return False


def banner():
    print("=" * 46)
    print("        自制语言编程 - 安装模式")
    print(f"        版本 {CURRENT_VERSION}")
    print("=" * 46)
    print("  1. 安装/更新环境")
    print("  2. 安装自制语言解释器")
    print("  3. 安装 nm 命令")
    print("  4. 全部安装")
    print("  0. 退出")
    print("=" * 46)


# ---------- 版本号 ----------

def read_version():
    try:
        return VERSION_FILE.read_text(encoding="utf-8").strip()
    except OSError:
        return ""


def parse_ver(text):
    parts = []
    for piece in str(text).strip().lstrip("v").split("."):
        try:
            parts.append(int(piece))
        except ValueError:
            return None
    return tuple(parts) if parts else None


def write_version():
    """只升不降：不会被旧安装器把新版本号改回旧值。"""
    cur = parse_ver(CURRENT_VERSION)
    old = parse_ver(read_version())
    if old is not None and cur is not None and old > cur:
        print(f"[提示] 保留已安装的更高版本 {read_version()}")
        return
    try:
        VERSION_FILE.write_text(CURRENT_VERSION + "\n", encoding="utf-8")
    except OSError as e:
        print(f"[警告] 写入版本号失败: {e}")


# ---------- 安装步骤 ----------

def ensure_dirs():
    # 只建目录：版本文件单独交给 write_version() 管理
    for d in (NM_DIR, BIN_DIR, NM_LANG_DIR):
        d.mkdir(parents=True, exist_ok=True)
    print(f"[OK] 目录已创建: {NM_DIR}")


def install_deps():
    print("\n--- 安装依赖 ---")
    if os.environ.get("NM_AUTO_INSTALL") == "1":
        print("[跳过] 自动更新模式不重装依赖")
        return True
    if not is_termux():
        print("[跳过] 当前不是 Termux 环境，不执行 pkg update")
        return shutil.which("python3") is not None or shutil.which("python") is not None
    ok1 = run("pkg update -y")
    ok2 = run("pkg install -y python git nano curl")
    if not (ok1 and ok2):
        print("[警告] 部分依赖没装上，可稍后手动执行: pkg install python git nano curl")
        return False
    print("[OK] 依赖安装完成")
    return True


def install_lang():
    print("\n--- 安装自制语言解释器 ---")
    ensure_dirs()

    lang_py = NM_LANG_DIR / "nmlang.py"
    lang_py.write_text(NMLANG_SRC, encoding="utf-8")
    lang_py.chmod(0o755)

    sample = NM_LANG_DIR / "hello.nm"
    if not sample.exists():
        sample.write_text('print "Hello NMLang!"\nprint 1 + 2\n', encoding="utf-8")

    write_version()
    print(f"[OK] 解释器: {lang_py}")
    print(f"[OK] 示例:   {sample}")
    return True


def install_self():
    """把安装器本体复制到 ~/.nm/install.py，让 nm install 真的能用。"""
    try:
        src = Path(__file__).resolve()
    except (NameError, OSError):
        print("[警告] 无法定位安装脚本自身，跳过复制")
        return False
    try:
        if NM_INSTALLER.exists() and src.samefile(NM_INSTALLER):
            print(f"[OK] 安装脚本已在位: {NM_INSTALLER}")
            return True
    except OSError:
        pass
    try:
        shutil.copyfile(src, NM_INSTALLER)
        NM_INSTALLER.chmod(0o755)
        print(f"[OK] 安装脚本已复制: {NM_INSTALLER}")
        return True
    except OSError as e:
        print(f"[警告] 复制安装脚本失败: {e}")
        return False


def write_bashrc_path():
    shell_rc = HOME / ".bashrc"
    path_line = f'export PATH="{BIN_DIR}:$PATH"'
    try:
        if shell_rc.exists():
            content = shell_rc.read_text(encoding="utf-8", errors="replace")
            if str(BIN_DIR) in content:
                return True
            with open(shell_rc, "a", encoding="utf-8") as f:
                f.write("\n" + path_line + "\n")
        else:
            shell_rc.write_text(path_line + "\n", encoding="utf-8")
        return True
    except OSError as e:
        print(f"[警告] 写入 ~/.bashrc 失败: {e}")
        return False


def install_nm():
    print("\n--- 安装 nm 命令 ---")
    ensure_dirs()

    script = NM_TEMPLATE
    tokens = {
        "@BASH@": bash_cmd(),
        "@NM_DIR@": str(NM_DIR),
        "@INSTALLER@": str(NM_INSTALLER),
        "@LANG_DIR@": str(NM_LANG_DIR),
        "@VERSION_FILE@": str(VERSION_FILE),
        "@VERSION@": CURRENT_VERSION,
        "@PY@": python_cmd(),
        "@RVURL@": REMOTE_VERSION_URL,
        "@RUURL@": REMOTE_UPDATE_URL,
        "@CONFIGURED@": "1" if REMOTE_CONFIGURED else "0",
        "@API@": RELEASES_API_URL,
        "@DOWNLOAD@": RELEASES_DOWNLOAD_URL,
    }
    for token, value in tokens.items():
        script = script.replace(token, value)

    script_releases = RELEASES_SRC
    for token, value in tokens.items():
        script_releases = script_releases.replace(token, value)

    NM_RUNNER.write_text(script, encoding="utf-8")
    NM_RUNNER.chmod(0o755)
    print(f"[OK] nm 命令已安装: {NM_RUNNER}")

    NEWFILE_PY.write_text(NEWFILE_SRC, encoding="utf-8")
    NEWFILE_PY.chmod(0o755)
    print(f"[OK] nm new 解析器: {NEWFILE_PY}")

    RELEASES_PY.write_text(script_releases, encoding="utf-8")
    RELEASES_PY.chmod(0o755)
    print(f"[OK] 版本管理: {RELEASES_PY}")

    script_update = UPDATE_SRC
    for token, value in tokens.items():
        script_update = script_update.replace(token, value)

    UPDATE_PY.write_text(script_update, encoding="utf-8")
    UPDATE_PY.chmod(0o755)
    print(f"[OK] 更新器: {UPDATE_PY}")

    install_self()
    write_version()
    write_bashrc_path()
    print("[提示] 执行 source ~/.bashrc 或重开 Termux 生效")
    return True


# ---------- 入口 ----------

def main():
    if os.environ.get("NM_AUTO_INSTALL") == "1":
        print("[自动] 非交互更新模式")
        install_deps()
        install_lang()
        install_nm()
        print("[完成] 自动安装完成。")
        return 0

    banner()
    try:
        choice = input("请选择: ").strip()
    except (EOFError, KeyboardInterrupt):
        print("\n已取消")
        return 1

    if choice == "1":
        install_deps()
    elif choice == "2":
        install_lang()
    elif choice == "3":
        install_nm()
    elif choice == "4":
        install_deps()
        install_lang()
        install_nm()
        print("\n[完成] 全部安装完成！")
        print("重开 Termux 或执行: source ~/.bashrc")
    elif choice == "0":
        print("退出")
        return 0
    else:
        print("无效选择")
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
