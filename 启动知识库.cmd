@echo off
setlocal
chcp 65001 >nul
pushd "%~dp0" || exit /b 1
set "venv=.venv\Scripts\python.exe"
if exist "%venv%" goto setup
echo 正在准备本项目的 Python 3.12 虚拟环境...
py -3.12 -c "import struct,sys;sys.exit(struct.calcsize('P')!=8)" >nul 2>&1
if errorlevel 1 goto plain
py -3.12 -m venv .venv
if errorlevel 1 goto failed
goto setup
:plain
python -c "import struct,sys;sys.exit(sys.version_info[:2]!=(3,12) or struct.calcsize('P')!=8)" >nul 2>&1
if errorlevel 1 goto missing
python -m venv .venv
if errorlevel 1 goto failed
:setup
"%venv%" -B -X utf8 windows_setup.py
if errorlevel 1 goto failed
if /i "%~1"=="--prepare" goto success
"%venv%" -B -X utf8 run.py --open
if errorlevel 1 goto failed
:success
popd
exit /b 0
:missing
echo 需要安装 Python 3.12 64 位。安装后再双击本文件。
echo https://www.python.org/downloads/windows/
:failed
echo 启动未完成，请查看上方信息。请确认已完整解压项目，首次配置时需要联网。
popd
if not defined VLSI_NO_PAUSE pause
exit /b 1
