@echo off
chcp 65001 >nul
set PYTHONIOENCODING=utf-8
set PY=C:\Users\33219\.dsh\dsh-runtimes\dsh-primary-runtime\dependencies\python\python.exe
"%PY%" "D:\dsh\1\radar.py" %*
if errorlevel 1 pause
