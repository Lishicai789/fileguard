@echo off
REM Integrity check. Double-click safe: window stays open (pause).
REM ASCII-only content on purpose: cmd misreads non-ASCII lines in code page 65001.
setlocal
chcp 65001 >nul
set PYTHONIOENCODING=utf-8
pushd "%~dp0"
python -m fileguard verify %*
set RC=%errorlevel%
echo.
pause
popd
exit /b %RC%
