# -*- coding: utf-8 -*-
"""\u73af\u5883\u81ea\u68c0\uff1a\u5728\u771f\u6b63\u5904\u7406\u56fe\u7247\u4e4b\u524d\u628a\u4f9d\u8d56\u95ee\u9898\u66b4\u9732\u51fa\u6765\u3002

\u4e3a\u4ec0\u4e48\u9700\u8981\u8fd9\u4e2a\uff1a\n  \u4ed3\u5e93\u91cc\u6709 4 \u4e2a\u7b97\u6cd5\u540e\u7aef\uff0c\u5b83\u4eec\u90fd\u9700\u8981 Pillow + numpy\u3002\n  \u5982\u679c\u73af\u5883\u7f3a\u4f9d\u8d56\uff0c`--list` \u4f1a\u56e0\u4e3a --describe \u5931\u8d25\u800c\u53ea\u5269\u4e0b\u80fd\u8dd1\u7684\u90a3\u51e0\u4e2a\uff0c\n  \u7528\u6237\u4f1a\u8bef\u4ee5\u4e3a\u201c\u8fd9\u4e2a\u5de5\u5177\u53ea\u652f\u6301\u5c0f\u756a\u8304\u201d\u3002\u8fd9\u6b63\u662f\u4e4b\u524d\u53d1\u751f\u7684\u60c5\u51b5\u3002

\u6240\u4ee5 doctor \u4e13\u95e8\u628a\u8fd9\u7c7b\u95ee\u9898\u5355\u72ec\u62a5\u544a\u3002
"""

import os
import shutil
import subprocess
import sys
from pathlib import Path


REQUIRED = [
    ("Pillow", "PIL", "9.0.0"),
    ("numpy", "numpy", "1.20.0"),
]


def _ver_tuple(s):
    out = []
    for part in str(s).split("."):
        num = ""
        for ch in part:
            if ch.isdigit():
                num += ch
            else:
                break
        if num == "":
            break
        out.append(int(num))
    return tuple(out or [0])


def check_python():
    """Python \u7248\u672c\u3002\u4ee3\u7801\u7528\u4e86\u5185\u5efa\u6cdb\u578b\u6ce8\u89e3\uff08list[int]\uff09\uff0c\u9700\u8981 3.9+\u3002"""
    v = sys.version_info
    ok = (v.major, v.minor) >= (3, 9)
    return {
        "name": "Python",
        "ok": ok,
        "found": f"{v.major}.{v.minor}.{v.micro}",
        "need": ">=3.9",
        "hint": "" if ok else "\u5347\u7ea7 Python \u5230 3.9 \u4ee5\u4e0a",
    }


def check_module(display, module, min_ver):
    try:
        mod = __import__(module)
    except ImportError:
        return {
            "name": display,
            "ok": False,
            "found": "\u672a\u5b89\u88c5",
            "need": f">={min_ver}",
            "hint": install_hint(module),
        }

    found = getattr(mod, "__version__", None) or getattr(mod, "VERSION", "?")
    if isinstance(found, tuple):
        found = ".".join(str(x) for x in found)
    found = str(found)

    if found in ("?", ""):
        return {"name": display, "ok": True, "found": "\u672a\u77e5",
                "need": f">={min_ver}", "hint": ""}

    ok = _ver_tuple(found) >= _ver_tuple(min_ver)
    return {
        "name": display,
        "ok": ok,
        "found": found,
        "need": f">={min_ver}",
        "hint": "" if ok else f"\u7248\u672c\u8fc7\u4f4e\uff0c\u5347\u7ea7\u5230 >={min_ver}",
    }


def install_hint(module):
    pkg = {"PIL": "Pillow", "numpy": "numpy"}.get(module, module)
    in_termux = "com.termux" in os.environ.get("PREFIX", "")
    if in_termux:
        return f"pkg install python-{pkg.lower() if pkg != 'Pillow' else 'pillow'}"
    return f"python3 -m pip install '{pkg}" + "'"


def check_curses():
    """\u7ec8\u7aef\u754c\u9762\u4f9d\u8d56 curses\u3002Windows \u6ca1\u6709\u6807\u51c6\u5e93 curses\u3002"""
    try:
        import curses  # noqa: F401
        return {"name": "curses", "ok": True, "found": "\u53ef\u7528",
                "need": "\u6807\u51c6\u5e93", "hint": ""}
    except ImportError:
        return {"name": "curses", "ok": False, "found": "\u7f3a\u5931",
                "need": "\u6807\u51c6\u5e93",
                "hint": "Windows \u9700\u8981 windows-curses\uff1b\u672c\u9879\u76ee\u672a\u9002\u914d Windows"}


def check_terminal():
    """TUI \u9700\u8981\u771f\u7ec8\u7aef\u3002\u7ba1\u9053\u91cc\u8dd1\u4f1a\u65e0\u6cd5\u753b\u754c\u9762\u3002"""
    ok = bool(sys.stdout.isatty())
    return {
        "name": "\u4ea4\u4e92\u7ec8\u7aef",
        "ok": ok,
        "found": "\u662f" if ok else "\u5426\uff08\u7ba1\u9053\uff09",
        "need": "tty",
        "hint": "" if ok else "TUI \u9700\u8981 tty\uff1b\u975e\u4ea4\u4e92\u73af\u5883\u53ea\u80fd\u7528 --list / --selftest",
    }


def check_backends():
    """\u540e\u7aef\u76ee\u5f55\u4e0e\u53d1\u73b0\u60c5\u51b5\u3002"""
    import registry
    root = registry.engines_dir()
    engines, failures = registry.discover()
    return {
        "name": "\u7b97\u6cd5\u540e\u7aef",
        "ok": bool(engines),
        "found": f"{len(engines)} \u4e2a\u53ef\u7528" + (
            f"\uff0c{len(failures)} \u4e2a\u5931\u8d25" if failures else ""),
        "need": ">=1",
        "hint": "" if engines else f"\u540e\u7aef\u76ee\u5f55\u4e3a\u7a7a\u6216\u4e0d\u5b58\u5728\uff1a{root}",
        "detail": [(f.name, why) for f, why in failures],
    }


def run_checks():
    results = [check_python()]
    for display, module, min_ver in REQUIRED:
        results.append(check_module(display, module, min_ver))
    results.append(check_curses())
    results.append(check_terminal())
    results.append(check_backends())
    return results


def report(results=None, stream=None):
    """\u6253\u5370\u81ea\u68c0\u62a5\u544a\u3002\u8fd4\u56de True \u8868\u793a\u5168\u90e8\u901a\u8fc7\u3002"""
    stream = stream or sys.stdout
    results = results if results is not None else run_checks()

    stream.write("mixbox \u73af\u5883\u81ea\u68c0\n")
    stream.write("=" * 66 + "\n")

    all_ok = True
    for r in results:
        mark = "OK  " if r["ok"] else "FAIL"
        if not r["ok"]:
            all_ok = False
        stream.write(f"[{mark}] {r['name']:<12} {r['found']:<22} \u9700\u8981 {r['need']}\n")
        if not r["ok"] and r.get("hint"):
            stream.write(f"       \u2192 {r['hint']}\n")
        for fname, why in (r.get("detail") or []):
            stream.write(f"       \u2192 {fname}: {why}\n")

    stream.write("=" * 66 + "\n")
    if all_ok:
        stream.write("\u5168\u90e8\u901a\u8fc7\u3002\n")
    else:
        stream.write("\u6709\u9879\u76ee\u672a\u901a\u8fc7\uff0c\u6309\u4e0a\u9762\u7684\u63d0\u793a\u5904\u7406\u3002\n")
    return all_ok
