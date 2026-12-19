#!/bin/zsh
set -eu
cd -- "${0:A:h}"
if [[ ! -x ../.venv/bin/python ]]; then
  echo '请先运行上级目录的启动工作台.command 安装依赖。'
  exit 1
fi
echo '本机试用地址 http://127.0.0.1:8796/   退出请按 Ctrl+C'
exec ../.venv/bin/python serve.py
