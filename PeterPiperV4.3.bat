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
rem Not with "start" (that window would stay open as an empty prompt after
rem PeterPiper is closed) and not with "call": this line hands this window over to
rem PeterPiper.bat for good, so this file can be removed while PeterPiper runs.
"%~dp0PeterPiper.bat" %*
