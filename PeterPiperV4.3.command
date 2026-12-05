#!/bin/bash
# stand-in-for-peterpiper
# PeterPiper 4.3's update message names this file. From 4.4 on the one file to
# double-click is PeterPiper.command: this file only starts it, and is removed when
# PeterPiper has started once.
HERE="$(cd "$(dirname "$0")" && pwd)"
if [ ! -f "$HERE/PeterPiper.command" ]; then
  echo "PeterPiper.command is not in this folder. Unpack the PeterPiper zip again."
  exit 1
fi
exec /bin/bash "$HERE/PeterPiper.command" "$@"
