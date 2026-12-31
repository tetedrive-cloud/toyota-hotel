@echo off
rem 豊田ホテル比較：35日分の料金を集めて GitHub に送る（タスク スケジューラから自動実行）
rem 手動で実行してもよい。ログは logs\collect.log
cd /d "%~dp0"
if not exist logs mkdir logs
set LOG=logs\collect.log
echo ==== START %date% %time% ==== > "%LOG%"

git -c http.sslBackend=schannel pull -q --rebase --autostash origin main >> "%LOG%" 2>&1

set DAYS=35
set CONCURRENCY=4
uv run --system-certs --no-project --with playwright python -I -X utf8 collect.py >> "%LOG%" 2>&1
if errorlevel 1 (
  echo ==== COLLECT FAILED - not uploaded ==== >> "%LOG%"
  exit /b 1
)

git add docs/data/prices.json
git diff --cached --quiet
if not errorlevel 1 (
  echo ==== NO CHANGE ==== >> "%LOG%"
  exit /b 0
)
git commit -q -m "Update prices %date% %time:~0,5%" >> "%LOG%" 2>&1
git -c http.sslBackend=schannel push -q origin main >> "%LOG%" 2>&1
if errorlevel 1 (
  echo ==== PUSH FAILED ==== >> "%LOG%"
  exit /b 1
)
echo ==== DONE %date% %time% ==== >> "%LOG%"
