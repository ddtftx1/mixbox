# -*- coding: utf-8 -*-
"""\u73af\u5883\u81ea\u68c0\u6d4b\u8bd5\u3002"""

import io
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "launcher"))

import doctor

fails = []


def check(name, cond, detail=""):
    ok = "OK" if cond else "FAIL"
    print(f"  [{ok:4s}] {name} {detail}")
    if not cond:
        fails.append(name)


print("== 1. \u7248\u672c\u6bd4\u8f83 ==")
for a, b, want in [
    ("13.0.0", "9.0.0", True),
    ("9.0.0", "9.0.0", True),
    ("8.4.0", "9.0.0", False),
    ("1.20.0", "1.20.0", True),
    ("1.19.9", "1.20.0", False),
    ("2.5.5", "1.20.0", True),
]:
    got = doctor._ver_tuple(a) >= doctor._ver_tuple(b)
    check(f"{a} >= {b}", got == want, f"got={got}")

print()
print("== 2. \u771f\u5b9e\u73af\u5883\u68c0\u67e5 ==")
py = doctor.check_python()
check("Python \u68c0\u67e5\u8fd4\u56de\u5b57\u5178", isinstance(py, dict))
check("Python \u7248\u672c\u5408\u6cd5", py["ok"] is True, py["found"])

for display, module, min_ver in doctor.REQUIRED:
    r = doctor.check_module(display, module, min_ver)
    check(f"{display} \u5df2\u5b89\u88c5", r["ok"], r["found"])

cur = doctor.check_curses()
check("curses \u53ef\u7528", cur["ok"], cur["found"])

print()
print("== 3. \u7f3a\u4f9d\u8d56\u65f6\u7684\u5ba1\u544a ==")
orig = doctor.check_module


def missing(display, module, min_ver):
    if module == "numpy":
        return {"name": "numpy", "ok": False, "found": "\u672a\u5b89\u88c5",
                "need": f">={min_ver}", "hint": doctor.install_hint("numpy")}
    return orig(display, module, min_ver)


doctor.check_module = missing
try:
    results = doctor.run_checks()
    buf = io.StringIO()
    ok = doctor.report(results, stream=buf)
    text = buf.getvalue()
    check("\u68c0\u51fa\u7f3a\u5931", ok is False)
    check("\u62a5\u544a\u542b FAIL", "[FAIL]" in text)
    check("\u62a5\u544a\u542b\u5b89\u88c5\u5efa\u8bae", "numpy" in text and "\u2192" in text)
    print()
    for line in text.splitlines():
        print("    " + line)
finally:
    doctor.check_module = orig

print()
print("== 4. \u540e\u7aef\u68c0\u67e5 ==")
b = doctor.check_backends()
check("\u540e\u7aef\u81f3\u5c11 1 \u4e2a", b["ok"], b["found"])
check("\u65e0\u5931\u8d25\u8be6\u60c5", not b.get("detail"),
      str(b.get("detail")) if b.get("detail") else "")

print()
print("== 5. \u5b8c\u6574\u62a5\u544a\u6e32\u67d3 ==")
buf = io.StringIO()
doctor.report(doctor.run_checks(), stream=buf)
text = buf.getvalue()
check("\u542b\u6807\u9898", "mixbox \u73af\u5883\u81ea\u68c0" in text)
check("\u542b\u5206\u9694\u7ebf", "=" * 10 in text)
for kw in ("Python", "Pillow", "numpy", "curses", "\u7b97\u6cd5\u540e\u7aef"):
    check(f"\u62a5\u544a\u542b {kw}", kw in text)

print()
if fails:
    print(f"FAILED ({len(fails)}): {fails}")
    sys.exit(1)
print("\u5168\u90e8\u901a\u8fc7")
