#!/bin/bash
# 班级学情分析系统 v5.0 — Linux/macOS 一键部署

echo "==============================================="
echo "  班级学情分析系统 v5.0 — 一键部署"
echo "==============================================="
echo

if ! command -v python3 &> /dev/null; then
    echo "[ERROR] 未找到 Python3，请先安装 Python 3.11+"
    exit 1
fi

echo "[INFO] Python 已检测到"
python3 --version

if [ ! -d "venv" ]; then
    echo "[INFO] 创建虚拟环境..."
    python3 -m venv venv
fi

source venv/bin/activate

echo "[INFO] 安装依赖..."
pip install -r requirements.txt

mkdir -p data/exports data/logs data/browser_states

echo
echo "[SUCCESS] 安装完成！"
echo
echo "启动：streamlit run app.py"
