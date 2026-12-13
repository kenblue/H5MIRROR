@echo off
setlocal
python "%~dp0serve_mirror.py" start
set "demo_exit=%errorlevel%"
if not "%demo_exit%"=="0" pause
exit /b %demo_exit%
