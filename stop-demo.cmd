@echo off
setlocal
python "%~dp0serve_mirror.py" stop
set "demo_exit=%errorlevel%"
pause
exit /b %demo_exit%
