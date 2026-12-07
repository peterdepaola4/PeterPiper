"""
Developer tool (Windows, not shipped): fetch a REAL uv and its Python once, so that
the part "D real uv" of dev_tests/test_v40_launch.py runs on this computer instead of
being skipped.

    python dev_tests/get_real_uv.py

It downloads about 40 MB into _out/uvreal (git-ignored; nothing else on the computer
is touched: no registry entry, nothing on PATH):
  - the uv release pinned in PeterPiper.bat (about 15 MB, from uv's GitHub releases),
  - the Python that uv installs (about 25 MB, python-build-standalone).

Nothing here is written for the purpose: the helper .bat it runs is made of the real
launcher's own lines - the uv pin, :uvenv, :uvfind, :uvoffer and :trypy of
PeterPiper.bat - so the download, the SHA-256 check against the pin, the unpacking and
'uv python install' are exactly what a computer without Python gets. The packages
(pip, about 250 MB) are NOT installed: GitHub's "uv" jobs do the whole route on fresh
machines for every release (.github/workflows/launchers.yml).

Run it again after the pin in PeterPiper.bat changes (delete _out/uvreal first).
"""
from __future__ import annotations

import os
import re
import subprocess
import sys
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
HOME = REPO / "_out" / "uvreal"


def helper_text() -> str:
    b = (REPO / "PeterPiper.bat").read_bytes().decode("ascii")
    pins = [ln for ln in b.split("\r\n") if re.match(r'set "(PPUV_[A-Z0-9]+|UVEXE)=', ln)]
    if len(pins) != 5:
        raise SystemExit(f"the uv pin lines of PeterPiper.bat were not found (got {len(pins)})")
    body = b[b.index("\r\n:uvenv\r\n") + 2:b.index("\r\nrem ---- helper: pip install")]
    for label in (":uvenv", ":uvfind", ":uvoffer", ":trypy"):
        if label not in body:
            raise SystemExit(f"{label} was not found in PeterPiper.bat")
    head = ["@echo off", "setlocal DisableDelayedExpansion",
            f'set "HOME_DIR={HOME}"', *pins,
            'set "PETERPIPER_USE_UV=1"', 'set "PETERPIPER_UV="', 'set "PETERPIPER_UV_FILE="',
            'set "NOASK="', 'set "PY="', 'set "UVFAIL="',
            'if not exist "%HOME_DIR%" mkdir "%HOME_DIR%"',
            "call :uvoffer",
            "if defined UVFAIL (echo RESULT UVFAIL& exit /b 1)",
            "if not defined PY (echo RESULT NOPY& exit /b 1)",
            "echo RESULT PY=%PY%",
            "call %PY% --version",
            "exit /b 0", ""]
    return "\r\n".join(head) + "\r\n" + body + "\r\n"


def main() -> int:
    if os.name != "nt":
        print("Windows only: the check is for PeterPiper.bat.")
        return 0
    if (HOME / "uv" / "uv.exe").exists() and (HOME / "python").is_dir():
        print(f"Already there: {HOME}\n(delete that folder to fetch it again)")
        return 0
    for ch in "&()^%!":
        if ch in str(HOME):
            print(f"This folder's path has a '{ch}' in it; the helper is kept simple and "
                  f"does not handle that:\n{HOME}")
            return 1
    HOME.parent.mkdir(parents=True, exist_ok=True)
    hb = HOME.parent / "get_real_uv.bat"
    hb.write_bytes(helper_text().encode("mbcs"))
    sys32 = os.path.join(os.environ.get("SystemRoot", r"C:\Windows"), "System32")
    env = {k: v for k, v in os.environ.items() if not k.startswith(("PETERPIPER_", "UV_"))}
    env["PATH"] = sys32
    p = subprocess.run(["cmd.exe", "/d", "/c", "call", str(hb)], env=env,
                       stdin=subprocess.DEVNULL, capture_output=True, timeout=1800)
    out = (p.stdout + p.stderr).decode("mbcs", "replace")
    print(out)
    good = (p.returncode == 0 and "SHA-256 checked" in out and "RESULT PY=" in out
            and (HOME / "uv" / "uv.exe").exists() and (HOME / "python").is_dir())
    print("OK: 'D real uv' of dev_tests/test_v40_launch.py now runs here." if good
          else "FAILED: see the lines above; nothing was installed outside " + str(HOME))
    return 0 if good else 1


if __name__ == "__main__":
    sys.exit(main())
