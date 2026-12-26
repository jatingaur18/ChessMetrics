@echo off
rem Double-click or run from a terminal: start.cmd [-Procs 4] [-Stop] [-NoBrowser]
powershell.exe -NoProfile -ExecutionPolicy Bypass -File "%~dp0start.ps1" %*
