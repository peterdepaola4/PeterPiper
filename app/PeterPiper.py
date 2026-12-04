"""
Starts PeterPiper.

The launcher in the PeterPiper folder (Windows: the .bat file, Mac: the .command
file - the same zip, the same program) calls this file with PeterPiper's private
Python. It can also be run directly with any Python that has the packages in
requirements.txt installed.

    PeterPiper.py --selftest [folder]   checks this installation start to finish
                                        (peterpiper/selftest.py) and exits
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))


if __name__ == "__main__":
    # the tracker's worker processes are started with 'spawn': they import this
    # file again, so everything that starts the program stays under this line
    import multiprocessing
    multiprocessing.freeze_support()
    if "--selftest" in sys.argv:
        from peterpiper.selftest import main as selftest
        i = sys.argv.index("--selftest")
        raise SystemExit(selftest(sys.argv[i + 1:i + 3]))
    from peterpiper.app import main
    raise SystemExit(main())
