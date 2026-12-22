@echo off
setlocal
cd /d "%~dp0" || exit /b 1
for /f "delims=" %%i in ('git --exec-path') do set "GIT_EXEC=%%i"
if not exist "%GIT_EXEC%/../../../bin/sh.exe" (
  echo Abra o Git Bash e execute ./dev
  exit /b 1
)
if not "%~4"=="" exit /b 2
if not "%~3"=="" (
  "%GIT_EXEC%/../../../bin/sh.exe" ./dev "%~1" "%~2" "%~3"
) else if not "%~2"=="" (
  "%GIT_EXEC%/../../../bin/sh.exe" ./dev "%~1" "%~2"
) else (
  "%GIT_EXEC%/../../../bin/sh.exe" ./dev "%~1"
)
exit /b %ERRORLEVEL%
