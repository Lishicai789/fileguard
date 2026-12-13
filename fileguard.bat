@echo off
setlocal
chcp 65001 >nul
set PYTHONIOENCODING=utf-8
pushd "%~dp0"
python -m fileguard %*
set RC=%errorlevel%
popd
if "%~1"=="" pause
exit /b %RC%
