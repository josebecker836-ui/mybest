@echo off
setlocal

for %%I in ("%~dp0..\..") do set "PROJECT_ROOT=%%~fI"
cd /d "%PROJECT_ROOT%"

echo [1/3] 安装项目依赖...
python -m pip install -e .
if errorlevel 1 (
  echo 依赖安装失败，请先确认 Python 和 pip 可用。
  exit /b 1
)

if not exist ".env" (
  echo [2/3] 检测到 .env 不存在，正在从 .env.example 复制...
  copy ".env.example" ".env" >nul
) else (
  echo [2/3] 已存在 .env，跳过复制。
)

echo [3/3] Bootstrap 完成。
echo.
echo 下一步建议：
echo   1. 编辑 .env，填入 FEISHU_WEBHOOK 和 TUSHARE_TOKEN
echo   2. 确认 data\market\local_stock_data.db 与 data\app\app_state.db 已准备好
echo   3. 执行 scripts\windows\run-web.bat 启动服务
echo   4. 执行 scripts\windows\health-check.bat 检查运行状态

endlocal
