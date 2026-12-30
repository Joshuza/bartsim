@echo off
setlocal DisableDelayedExpansion
title Download and Play BART Simulator

set "BARTSIM_INSTALL=%LOCALAPPDATA%\BART Simulator\Builds\%RANDOM%-%RANDOM%-%RANDOM%"
if exist "%BARTSIM_INSTALL%" goto :failed

echo Downloading the latest BART Simulator from GitHub...
powershell.exe -NoLogo -NoProfile -NonInteractive -Command ^
  "$ErrorActionPreference = 'Stop';" ^
  "$folder = $env:BARTSIM_INSTALL;" ^
  "New-Item -ItemType Directory -Path $folder | Out-Null;" ^
  "$zip = Join-Path $folder 'bartsim-main.zip';" ^
  "Invoke-WebRequest -UseBasicParsing -Uri 'https://github.com/Joshuza/bartsim/archive/refs/heads/main.zip' -OutFile $zip;" ^
  "Write-Host 'Extracting BART Simulator...';" ^
  "Expand-Archive -LiteralPath $zip -DestinationPath $folder;" ^
  "Remove-Item -LiteralPath $zip"
if errorlevel 1 goto :failed

if not exist "%BARTSIM_INSTALL%\bartsim-main\Play BART Simulator.cmd" goto :failed
echo Game folder: "%BARTSIM_INSTALL%\bartsim-main"
"%BARTSIM_INSTALL%\bartsim-main\Play BART Simulator.cmd"

:failed
echo The download or extraction did not finish. See the error above.
pause
exit /b 1
