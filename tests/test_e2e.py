# -*- coding: utf-8 -*-
"""端到端：真实图片走启动器完整链路（所有算法 × 混淆/还原 × 像素比对）。"""

import os
import sys
import tempfile
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "launcher"))

import numpy as np
from PIL import Image

import registry
import batch as B

fails = []


def check(name, cond, detail=""):
    print(f"  [{'OK' if cond else 'FAIL'}]   {name} {detail}")
    if not cond:
        fails.append(name)


class QuietScr:
    def getmaxyx(self):
        return (24, 80)
    def erase(self):
        pass
    def refresh(self):
        pass
    def addstr(self, *a, **k):
        pass
    def timeout(self, v):
        pass
    def get_wch(self):
        import curses
        raise curses.error("none")


engines, failures = registry.discover()
check("后端可用", bool(engines), f"{len(engines)} 个")

# 造图：混合尺寸，含奇数与非正方形
tmp = Path(tempfile.mkdtemp(prefix="mixbox_e2e_"))
src_dir = tmp / "src"
src_dir.mkdir()
rng = np.random.default_rng(99)
SIZES = [(64, 64), (48, 32), (37, 23), (100, 75)]

originals = {}
for i, (w, h) in enumerate(SIZES):
    arr = rng.integers(0, 256, (h, w, 3), dtype=np.uint8)
    p = src_dir / f"img{i}.png"
    Image.fromarray(arr).save(p)
    originals[p.name] = arr

print(f"测试图 {len(SIZES)} 张（{src_dir}）")

scr = QuietScr()

# 每个算法的测试配置
CONFIGS = {
    "tomato": [{}],
    "arnold": [{"iterations": 5}],
    "logistic": [{}],
    "picencrypt": [
        {"variant": "rowpixel"},
        {"variant": "perpixel"},
        {"variant": "pecol", "key": "0.6"},
    ],
}

for engine in engines:
    configs = CONFIGS.get(engine.name, [{}])
    print()
    print(f"[{engine.name}] {engine.label}")

    for cfg in configs:
        params = engine.default_params()
        params.update(cfg)
        tag = cfg.get("variant") or ",".join(f"{k}={v}" for k, v in cfg.items()) or "default"

        mix_dir = tmp / f"{engine.name}_{tag}_mix".replace(",", "_")
        srcs = sorted(src_dir.glob("*.png"))
        tasks = B.plan_targets(srcs, mix_dir, "mix", "png", "_enc")
        r1 = B.run_batch(scr, engine, "mix", params, tasks, fmt="png")

        if r1["fail"]:
            check(f"{tag} 混淆", False,
                  str(r1["failures"][:1]))
            continue

        back_dir = tmp / f"{engine.name}_{tag}_back".replace(",", "_")
        mixed = sorted(mix_dir.glob("*.png"))
        bt = B.plan_targets(mixed, back_dir, "unmix", "png", "_dec")
        r2 = B.run_batch(scr, engine, "unmix", params, bt, fmt="png")

        if r2["fail"]:
            check(f"{tag} 还原", False, str(r2["failures"][:1]))
            continue

        worst = 0
        compared = 0
        for b in sorted(back_dir.glob("*.png")):
            stem = b.stem.replace("_enc", "").replace("_dec", "")
            orig_name = stem + ".png"
            if orig_name not in originals:
                continue
            a1 = originals[orig_name]
            a2 = np.asarray(Image.open(b).convert("RGB"), dtype=np.int16)
            hh = min(a1.shape[0], a2.shape[0])
            ww = min(a1.shape[1], a2.shape[1])
            worst = max(worst, int(np.abs(a1[:hh, :ww].astype(np.int16)
                                     - a2[:hh, :ww]).max()))
            compared += 1

        check(f"{tag} {compared} 张往返",
              compared == len(SIZES) and worst == 0,
              f"maxdiff={worst}")

# ---------------------------------------------------------------- JPEG 有损对比
print()
print("== JPEG 输出（有损，记录 PSNR）==")
tomato = next((e for e in engines if e.name == "tomato"), None)
if tomato:
    jd = tmp / "jpg"
    tasks = B.plan_targets(sorted(src_dir.glob("*.png")), jd, "mix", "jpeg", "_enc")
    rm = B.run_batch(scr, tomato, "mix", tomato.default_params(), tasks, fmt="jpeg")
    check("JPEG 混淆成功", rm["ok"] == len(SIZES), f"{rm['ok']}")

    bd = tmp / "jpg_back"
    bt = B.plan_targets(sorted(jd.glob("*.jpg")), bd, "unmix", "jpeg", "_dec")
    rb = B.run_batch(scr, tomato, "unmix", tomato.default_params(), bt, fmt="jpeg")
    check("JPEG 还原成功", rb["ok"] == len(SIZES), f"{rb['ok']}")

    psnrs = []
    for b in sorted(bd.glob("*.jpg")):
        stem = b.stem.replace("_enc", "").replace("_dec", "")
        if stem + ".png" not in originals:
            continue
        a1 = originals[stem + ".png"].astype(np.float64)
        a2 = np.asarray(Image.open(b).convert("RGB"), dtype=np.float64)
        hh = min(a1.shape[0], a2.shape[0])
        ww = min(a1.shape[1], a2.shape[1])
        mse = np.mean((a1[:hh, :ww] - a2[:hh, :ww]) ** 2)
        if mse > 0:
            psnrs.append(10 * np.log10(255 ** 2 / mse))

    if psnrs:
        print(f"    PSNR 平均 {np.mean(psnrs):.1f} dB")
        check("JPEG 有损但可用", np.mean(psnrs) > 25, f"{np.mean(psnrs):.1f} dB")

print()
if fails:
    print(f"FAILED ({len(fails)}): {fails[:10]}")
    sys.exit(1)
print("全部通过")
