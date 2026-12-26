@echo off
setlocal
chcp 65001 >nul
set "source=%~f1"
pushd "%~dp0" || exit /b 1
if not defined source goto help
if not "%~2"=="" goto help
if exist "data\textbooks.sqlite3" goto existing
if exist "runtime\python.exe" (
  "runtime\python.exe" -B -X utf8 "import_textbooks.py" "%source%"
) else if exist ".venv\Scripts\python.exe" (
  ".venv\Scripts\python.exe" -B -X utf8 "import_textbooks.py" "%source%"
) else (
  python -B -X utf8 "import_textbooks.py" "%source%"
)
set "result=%errorlevel%"
goto finish
:existing
echo 当前已有教材库，未覆盖。需要更新时请提供完整书单，按 TEXTBOOKS.md 的指引重建。
set "result=1"
goto finish
:help
echo 请拖入一个 PDF 或一个存放全部教材的文件夹。默认自动识别扫描页。
set "result=1"
:finish
popd
if not defined VLSI_NO_PAUSE pause
exit /b %result%
