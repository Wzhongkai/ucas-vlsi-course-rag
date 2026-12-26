@echo off
setlocal
chcp 65001 >nul
pushd "%~dp0" || exit /b 1
if "%~1"=="" goto help
if exist "runtime\python.exe" (
  "runtime\python.exe" -B -X utf8 "read_circuit.py" "%~1" --save
) else if exist ".venv\Scripts\python.exe" (
  ".venv\Scripts\python.exe" -B -X utf8 "read_circuit.py" "%~1" --save
) else (
  python -B -X utf8 "read_circuit.py" "%~1" --save
)
set "result=%errorlevel%"
goto finish
:help
echo 请将 PNG、JPG 或 WebP 图片拖到本脚本上。结果会保存在原图旁。
set "result=1"
:finish
popd
if not defined VLSI_NO_PAUSE pause
exit /b %result%
