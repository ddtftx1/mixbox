# -*- coding: utf-8 -*-
"""后端协议与可逆性测试。

验证每个后端：
  1. --describe 返回合法 JSON
  2. stdin/stdout 协议工作正常
  3. mix 再 unmix 逐像素无损
  4. 错误输入返回 {"error":...} 而不是堆栈
"""

import json
import os
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
ENGINES = ROOT / "engines"
sys.path.insert(0, str(ENGINES))

import numpy as np
from PIL import Image

fails = []


def check(name, cond, detail=""):
    print(f"  [{'OK' if cond else 'FAIL'}]   {name} {detail}")
    if not cond:
        fails.append(name)


def call(engine, req, timeout=180):
    """按协议调一次后端。"""
    proc = subprocess.run(
        [sys.executable, str(ENGINES / f"{engine}.py")],
        input=json.dumps(req, ensure_ascii=False),
        capture_output=True, text=True, timeout=timeout,
    )
    out = (proc.stdout or "").strip()
    if not out:
        return {"error": f"空输出，stderr={proc.stderr[:300]}"}, proc.returncode
    try:
        return json.loads(out.splitlines()[-1]), proc.returncode
    except json.JSONDecodeError:
        return {"error": f"非法 JSON: {out[:200]}"}, proc.returncode


# ---------------------------------------------------------------- 1. 自描述
print("== 1. 自描述协议 ==")
ENGINE_NAMES = ["tomato", "arnold", "picencrypt", "logistic"]
for eng in ENGINE_NAMES:
    proc = subprocess.run([sys.executable, str(ENGINES / f"{eng}.py"), "--describe"],
                          capture_output=True, text=True, timeout=60)
    check(f"{eng} --describe 退出码 0", proc.returncode == 0)
    try:
        spec = json.loads((proc.stdout or "").strip())
    except json.JSONDecodeError:
        check(f"{eng} 描述可解析", False, (proc.stdout or "")[:120])
        continue
    check(f"{eng} 描述可解析", True)
    for field in ("name", "label", "params", "reversible"):
        check(f"{eng}.{field} 存在", field in spec)
    check(f"{eng} 声明可逆", spec.get("reversible") is True)

# ---------------------------------------------------------------- 2. 造图
print()
print("== 2. 准备测试图 ==")
tmp = Path(tempfile.mkdtemp(prefix="mixbox_eng_"))
rng = np.random.default_rng(2024)
SIZES = [(32, 32), (40, 24), (17, 13), (64, 48)]

# picencrypt 的 block 子类型会改尺寸，测试时用能整除的块
srcs = []
for i, (w, h) in enumerate(SIZES):
    arr = rng.integers(0, 256, size=(h, w, 3), dtype=np.uint8)
    p = tmp / f"s{i}_{w}x{h}.png"
    Image.fromarray(arr).save(p)
    srcs.append((p, w, h, arr))
check(f"生成 {len(srcs)} 张测试图", len(srcs) == len(SIZES), str(tmp))

# ---------------------------------------------------------------- 3. 往返
print()
print("== 3. 往返（PNG 无损）==")

CASES = [
    ("tomato", {}, "key=1.0"),
    ("tomato", {"key": 1.3}, "key=1.3"),
    ("arnold", {"iterations": 7}, "iters=7"),
    ("arnold", {"iterations": 1}, "iters=1"),
    ("picencrypt", {"variant": "rowpixel", "key": "abc123"}, "rowpixel"),
    ("picencrypt", {"variant": "perpixel", "key": "abc123"}, "perpixel"),
    ("picencrypt", {"variant": "pecol", "key": "0.6"}, "pecol"),
    ("picencrypt", {"variant": "block", "key": "abc123",
                    "block_x": 8, "block_y": 8}, "block 8x8"),
    ("logistic", {}, "default"),
    ("logistic", {"x0": 0.777, "mu": 3.99, "skip": 500}, "x0=0.777"),
]

for eng, params, tag in CASES:
    worst = 0
    okcnt = 0
    for src, w, h, orig in srcs:
        mp = tmp / f"{eng}_{tag}_{src.stem}_mix.png"
        r1, rc1 = call(eng, {"src": str(src), "dst": str(mp),
                             "mode": "mix", "params": params, "fmt": "png"})
        if r1.get("error"):
            check(f"{eng}/{tag} mix", False, r1["error"][:90])
            break

        bp = tmp / f"{eng}_{tag}_{src.stem}_back.png"
        r2, rc2 = call(eng, {"src": str(mp), "dst": str(bp),
                             "mode": "unmix", "params": params, "fmt": "png"})
        if r2.get("error"):
            check(f"{eng}/{tag} unmix", False, r2["error"][:90])
            break

        back = np.asarray(Image.open(bp).convert("RGB"), dtype=np.int16)
        if back.shape != orig.shape:
            # block 子类型会把画布补齐（补黑边），裁回原尺寸再比
            bh, bw = back.shape[0], back.shape[1]
            oh, ow = orig.shape[0], orig.shape[1]
            if bh >= oh and bw >= ow:
                back = back[:oh, :ow]
            else:
                check(f"{eng}/{tag} 尺寸", False,
                      f"{back.shape} vs {orig.shape}")
                break
        worst = max(worst, int(np.abs(back - orig.astype(np.int16)).max()))
        okcnt += 1
    else:
        check(f"{eng}/{tag} {okcnt} 张往返", worst == 0, f"maxdiff={worst}")

# ---------------------------------------------------------------- 4. 混淆有效
print()
print("== 4. 混淆确实改变像素 ==")
for eng, params, tag in CASES:
    src = srcs[0][0]
    mp = tmp / f"chk_{eng}_{tag}.png"
    r, _ = call(eng, {"src": str(src), "dst": str(mp),
                      "mode": "mix", "params": params, "fmt": "png"})
    if r.get("error"):
        continue
    a = np.asarray(Image.open(src).convert("RGB"))
    b = np.asarray(Image.open(mp).convert("RGB"))
    same = int((a == b).all(axis=2).sum())
    ratio = same / (a.shape[0] * a.shape[1])
    check(f"{eng}/{tag} 混淆有效", ratio < 0.5, f"未变 {ratio*100:.0f}%")

# ---------------------------------------------------------------- 5. 错误处理
print()
print("== 5. 错误处理（返回 error 而非堆栈）==")
ERR_CASES = [
    ("tomato", {"src": "/nonexistent/x.png", "params": {}}, "文件不存在"),
    ("tomato", {"src": str(srcs[0][0]), "params": {"key": 5.0}}, "密钥越界"),
    ("logistic", {"src": str(srcs[0][0]), "params": {"x0": 2.0}}, "x0 越界"),
    ("logistic", {"src": str(srcs[0][0]), "params": {"mu": 1.0}}, "mu 越界"),
    ("picencrypt", {"src": str(srcs[0][0]),
                    "params": {"variant": "pecol", "key": "abc"}}, "pecol 非数字密钥"),
    ("picencrypt", {"src": str(srcs[0][0]),
                    "params": {"variant": "nosuch"}}, "未知子类型"),
]
for eng, req, label in ERR_CASES:
    req.setdefault("mode", "mix")
    r, rc = call(eng, req)
    has_err = "error" in r
    no_trace = "Traceback" not in json.dumps(r, ensure_ascii=False)
    check(f"{label}", has_err and no_trace and rc != 0,
          f"rc={rc} msg={str(r.get('error'))[:50]}")

# 空输入
print()
proc = subprocess.run([sys.executable, str(ENGINES / "tomato.py")],
                      input="", capture_output=True, text=True, timeout=30)
check("空 stdin 不崩溃", proc.returncode != 0 and "error" in (proc.stdout or ""),
      (proc.stdout or "").strip()[:60])

# 非法 JSON
proc = subprocess.run([sys.executable, str(ENGINES / "tomato.py")],
                      input="{not json}", capture_output=True, text=True, timeout=30)
check("非法 JSON 不崩溃", proc.returncode != 0 and "error" in (proc.stdout or ""),
      (proc.stdout or "").strip()[:60])

print()
if fails:
    print(f"FAILED ({len(fails)}): {fails[:10]}")
    sys.exit(1)
print("全部通过")
