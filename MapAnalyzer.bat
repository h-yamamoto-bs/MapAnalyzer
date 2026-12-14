@echo off
setlocal
chcp 65001 >nul
pushd "%~dp0" || exit /b 1
if defined PYTHON (
  "%PYTHON%" -I -X utf8 src\start.py %*
) else (
  where py >nul 2>nul
  if errorlevel 1 (
    python -I -X utf8 src\start.py %*
  ) else (
    py -3 -I -X utf8 src\start.py %*
  )
)
set "EXITCODE=%ERRORLEVEL%"
popd
if not "%EXITCODE%"=="0" pause
exit /b %EXITCODE%
