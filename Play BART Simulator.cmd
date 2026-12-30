@echo off
setlocal DisableDelayedExpansion
title BART Simulator

if not exist "%~dp0sim\package.json" (
    echo Extract the whole BART Simulator ZIP before running this launcher.
    pause
    exit /b 1
)

where node.exe >nul 2>&1
if errorlevel 1 goto :node_required
where npm.cmd >nul 2>&1
if errorlevel 1 goto :node_required
node -e "const [major, minor] = process.versions.node.split('.').map(Number); process.exit(major > 22 || (major === 22 && minor >= 12) ? 0 : 1)"
if errorlevel 1 goto :node_required

pushd "%~dp0sim"
if errorlevel 1 (
    pause
    exit /b 1
)

if not exist "node_modules\.bin\vite.cmd" goto :install
fc /b "package-lock.json" "node_modules\.bartsim-launcher-lock.json" >nul 2>&1
if errorlevel 1 goto :install
goto :play

:install
echo Installing BART Simulator dependencies. This can take a minute...
if exist "node_modules\.bartsim-launcher-lock.json" del "node_modules\.bartsim-launcher-lock.json"
call npm.cmd ci --include=dev
if errorlevel 1 goto :failed
copy /y "package-lock.json" "node_modules\.bartsim-launcher-lock.json" >nul
if errorlevel 1 goto :failed

:play
echo Starting BART Simulator. Keep this window open while playing.
call npm.cmd run dev -- --host 127.0.0.1 --no-strictPort --open
if errorlevel 1 goto :failed
popd
exit /b 0

:node_required
echo BART Simulator needs Node.js 22.12 or later with npm.
echo Install the LTS version from https://nodejs.org/ and reopen this launcher.
pause
exit /b 1

:failed
echo BART Simulator could not start. The error is shown above.
popd
pause
exit /b 1
