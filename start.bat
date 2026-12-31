@echo off
cd /d "%~dp0"
title 豊田ホテル比較ツール
echo 豊田ホテル比較ツールを起動しています…（初回は準備に1～2分かかります）
uv run --system-certs --no-project --with playwright python -I -X utf8 "%~dp0server.py"
pause
