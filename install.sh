#!/data/data/com.termux/files/usr/bin/bash
# nm-lang 一键安装（Termux）
# 用法: bash install.sh
set -u

BASE="${NM_UPDATE_BASE:-https://raw.githubusercontent.com/NOSLEEP468/nm-lang/main}"
TMP="$HOME/.nm_install.py"

echo "[1/3] 检查 python 和 curl ..."
command -v python >/dev/null 2>&1 || pkg install -y python || { echo "python 安装失败"; exit 1; }
command -v curl   >/dev/null 2>&1 || pkg install -y curl   || { echo "curl 安装失败"; exit 1; }

echo "[2/3] 下载安装器 ..."
curl -fsSL --max-time 180 "$BASE/install.py?u=$(date +%s)" -o "$TMP" || {
  echo "下载失败，检查网络；国内可设置镜像：export NM_UPDATE_BASE=你的镜像地址"
  rm -f "$TMP"; exit 1
}
python -m py_compile "$TMP" >/dev/null 2>&1 || { echo "下载内容无效"; rm -f "$TMP"; exit 1; }

echo "[3/3] 安装 ..."
NM_AUTO_INSTALL=1 python "$TMP"
RC=$?
rm -f "$TMP"
if [ $RC -ne 0 ]; then
  echo "安装失败（$RC）"
  exit $RC
fi
echo
echo "完成。新开一个 Termux 窗口，或执行：source ~/.bashrc"
echo "然后输入 nm --version 检查，nm ctv 检查更新。"
