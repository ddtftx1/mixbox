# -*- coding: utf-8 -*-
"""\u9a8c\\u8bc1\u8f93\u5165\u6846\u884c\u4e3a\uff1a\u9884\\u586b\\u503c\\u53ef\\u76f4\\u63a5\\u88ab\\u6253\\u5b57\\u66ff\\u6362\u3002"""

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "launcher"))

import curses
from unittest.mock import patch
import ui

fails = []


def check(name, cond, detail=""):
    print(f"  [{'OK' if cond else 'FAIL'}]   {name} {detail}")
    if not cond:
        fails.append(name)


class ScriptedScr:
    """\u6309\u9884\u5b9a\u5e8f\u5217\u56de\u653e\u6309\u952e\u3002"""
    def __init__(self, keys):
        self.keys = list(keys)
        self.buf = {}

    def getmaxyx(self):
        return (24, 80)

    def erase(self):
        self.buf = {}

    def refresh(self):
        pass

    def addstr(self, y, x, t, a=0):
        self.buf[y] = self.buf.get(y, "") + str(t)

    def move(self, y, x):
        pass

    def timeout(self, v):
        pass

    def get_wch(self):
        if not self.keys:
            raise curses.error("done")
        return self.keys.pop(0)


curses.curs_set = lambda *a, **k: None

print("== \u9884\\u586b\\u503c\\u884c\\u4e3a ==")

# \u76f4\\u63a5\\u6253\\u5b57\\u5e94\\u8be5\\u66ff\\u6362\\u6574\\u4e2a\\u9ed8\\u8ba4\\u503c
scr = ScriptedScr(["n", "e", "w", "\r"])
got = ui.input_box(scr, "t", "", "/storage/emulated/0/very/long/default")
check("\u76f4\\u63a5\\u6253\\u5b57\\u66ff\\u6362\\u9884\\u586b\\u503c", got == "new", f"got={got!r}")

# \u5148\\u9000\\u683c\\u518d\\u6253\\u5b57\\uff0c\\u4e0d\\u5e94\\u518d\\u6574\\u4f53\\u66ff\\u6362
scr = ScriptedScr(["\x7f", "\x7f", "x", "\r"])
got = ui.input_box(scr, "t", "", "abc")
check("\u9000\\u683c\\u540e\\u53d8\\u4e3a\\u666e\\u901a\\u8f93\\u5165", got == "ax", f"got={got!r}")

# Ctrl+U \u4ecd\\u7136\\u53ef\\u7528
scr = ScriptedScr(["\x15", "z", "\r"])
got = ui.input_box(scr, "t", "", "abc")
check("Ctrl+U \u6e05\\u7a7a", got == "z", f"got={got!r}")

# Ctrl+W \u4e5f\\u53ef\\u7528
scr = ScriptedScr(["\x17", "w", "\r"])
got = ui.input_box(scr, "t", "", "abc")
check("Ctrl+W \u6e05\\u7a7a", got == "w", f"got={got!r}")

# \u65e0\\u9ed8\\u8ba4\\u503c\\u65f6\\u6b63\\u5e38\\u8f93\\u5165
scr = ScriptedScr(["h", "i", "\r"])
got = ui.input_box(scr, "t", "", "")
check("\u7a7a\\u9ed8\\u8ba4\\u503c\\u6b63\\u5e38\\u8f93\\u5165", got == "hi", f"got={got!r}")

# Esc \u53d6\\u6d88
scr = ScriptedScr(["\x1b"])
got = ui.input_box(scr, "t", "", "abc")
check("Esc \u8fd4\\u56de None", got is None, f"got={got!r}")

print()
if fails:
    print(f"FAILED: {fails}")
    sys.exit(1)
print("\u5168\\u90e8\\u901a\\u8fc7")
