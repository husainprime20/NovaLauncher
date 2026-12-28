#!/usr/bin/env python3
"""Launcher for the desktop app.

Double-clickable on Windows (or through START-WINDOWS.cmd). It explains how to get
the GUI dependency instead of printing a traceback, because a missing PySide6 is the
one setup step a fresh machine can trip over.
"""

import os
import sys


def main() -> int:
    here = os.path.dirname(os.path.abspath(__file__))
    if here not in sys.path:
        sys.path.insert(0, here)
    try:
        from imagetool.qtgui import main as gui_main
    except ModuleNotFoundError as exc:
        if "PySide6" in str(exc):
            message = (
                "The desktop interface needs PySide6.\n\n"
                "Install it once with:\n\n    py -3 -m pip install PySide6-Essentials\n\n"
                "Then run START-WINDOWS.cmd again. (The command line tool works without it:\n"
                "    py -3 -m imagetool --help)"
            )
            if sys.platform.startswith("win"):
                try:
                    import tkinter
                    from tkinter import messagebox
                    root = tkinter.Tk()
                    root.withdraw()
                    messagebox.showerror("Armora Image Tool", message)
                    root.destroy()
                    return 1
                except Exception:
                    pass
            print(message)
            return 1
        raise
    return gui_main()


if __name__ == "__main__":
    raise SystemExit(main())
