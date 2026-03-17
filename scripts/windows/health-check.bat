@echo off
setlocal

for %%I in ("%~dp0..\..") do set "PROJECT_ROOT=%%~fI"
cd /d "%PROJECT_ROOT%"

python -c "import json,sys,urllib.request; health=json.load(urllib.request.urlopen('http://127.0.0.1:8000/api/health')); runtime=json.load(urllib.request.urlopen('http://127.0.0.1:8000/api/ops/runtime')); print('=== A-Share Runtime Health ==='); print('service_status:', health.get('status')); print('latest_trade_date:', health.get('latest_trade_date') or '-'); print('today_recommendation_count:', health.get('today_recommendation_count', 0)); print('today_push_batch_count:', health.get('today_push_batch_count', 0)); print('recent_error:', health.get('recent_error') or '-'); print('--- jobs ---'); [print(f'{item.get(\"job_label\")}: {item.get(\"label\")} (trade_date={item.get(\"trade_date\") or \"-\"}, updated_at={item.get(\"updated_at\") or \"-\"})') for item in runtime.get('today_jobs', [])]"
if errorlevel 1 (
  echo 健康检查失败，请先确认 Web 服务已启动：python scripts\run_web.py
  exit /b 1
)

endlocal
