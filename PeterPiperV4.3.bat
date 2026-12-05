@echo off
rem stand-in-for-peterpiper
rem PeterPiper 4.3's update message names this file. From 4.4 on the one file to
rem double-click is PeterPiper.bat: this file only starts it, and is removed when
rem PeterPiper has started once.
if not exist "%~dp0PeterPiper.bat" (
  echo PeterPiper.bat is not in this folder. Unpack the PeterPiper zip again.
  pause
  exit /b 1
)
start "" "%~dp0PeterPiper.bat" %*
