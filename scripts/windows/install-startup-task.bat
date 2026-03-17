@echo off
setlocal

for %%I in ("%~dp0..\..") do set "PROJECT_ROOT=%%~fI"
set "TASK_NAME=A-Share-Daily-Recommendation-Web"
set "TASK_TARGET=%PROJECT_ROOT%\scripts\windows\run-web.bat"

echo 正在创建或更新开机自启任务：%TASK_NAME%
schtasks /Create /F /SC ONSTART /RL HIGHEST /TN "%TASK_NAME%" /TR "\"%TASK_TARGET%\""
if errorlevel 1 (
  echo 任务注册失败，请用管理员身份重新执行此脚本。
  exit /b 1
)

echo 已创建任务：%TASK_NAME%
echo 你可以在 Windows Task Scheduler 中搜索该名称进行确认。

endlocal
