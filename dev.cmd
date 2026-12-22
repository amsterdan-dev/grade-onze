@echo off
setlocal
cd /d "%~dp0" || exit /b 1
for /f "delims=" %%i in ('git --exec-path') do set "GIT_EXEC=%%i"
if not exist "%GIT_EXEC%/../../../bin/sh.exe" (
  echo Abra o Git Bash e execute ./dev
  exit /b 1
)
"%GIT_EXEC%/../../../bin/sh.exe" ./dev "%~1" "%~2"
exit /b %ERRORLEVEL%
