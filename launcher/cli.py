#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""mixbox — image mix toolbox / 多算法图片混淆启动器。

用法：
  mixbox              进入 TUI
  mixbox --list       列出后端与参数
  mixbox --version
  mixbox --selftest   自检（不进入界面）
"""

import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
if str(HERE) not in sys.path:
    sys.path.insert(0, str(HERE))

VERSION = "0.3.0"
TITLE = "mixbox — image mix toolbox"


def cmd_list():
    import registry

    engines, failures = registry.discover()

    print(f"{TITLE}  v{VERSION}")
    print("=" * 68)
    print(f"后端目录：{registry.engines_dir()}")
    print()

    if not engines:
        print("没有可用的算法后端。")
    else:
        for group, items in registry.grouped(engines):
            print(f"[{group}]")
            for e in items:
                key = "需密钥" if e.needs_key else "无密钥"
                rev = "可逆" if e.reversible else "不可逆"
                print(f"  {e.name:12s} {e.label}")
                print(f"  {'':12s} {key} / {rev}   {e.description}")
                for p in e.params:
                    t = p.get("type", "str")
                    d = p.get("default")
                    extra = ""
                    if t in ("float", "int"):
                        lo, hi = p.get("min"), p.get("max")
                        if lo is not None or hi is not None:
                            extra = f"  范围 [{lo}, {hi}]"
                    elif t == "choice":
                        extra = f"  可选 {p.get('choices')}"
                    print(f"  {'':14s} - {p.get('label', p['name'])}: {d}{extra}")
                print()

    if failures:
        print("后端加载失败：")
        for f, why in failures:
            print(f"  {f.name:20s} {why}")
        print()

    return 0 if engines else 1


def cmd_selftest():
    """不进入界面，直接验证后端可调用。"""
    import json
    import subprocess
    import tempfile

    import numpy as np
    from PIL import Image

    import registry

    engines, failures = registry.discover()
    if not engines:
        print("没有可用后端")
        for f, why in failures:
            print(f"  {f.name}: {why}")
        return 1

    tmp = Path(tempfile.mkdtemp(prefix="mixbox_self_"))
    rng = np.random.default_rng(7)
    src = tmp / "t.png"
    orig = rng.integers(0, 256, (48, 64, 3), dtype=np.uint8)
    Image.fromarray(orig).save(src)

    ok_all = True
    for e in engines:
        params = e.default_params()
        # block 子类型默认 32x32 块，64x48 会被补齐，这里改成能整除的值
        if e.name == "picencrypt":
            params["variant"] = "rowpixel"

        mp = tmp / f"{e.name}_mix.png"
        bp = tmp / f"{e.name}_back.png"
        worst = None

        for stage, inp, outp in (("mix", src, mp), ("unmix", mp, bp)):
            req = json.dumps({"src": str(inp), "dst": str(outp),
                              "mode": stage, "params": params, "fmt": "png"})
            proc = subprocess.run(e.cmd, input=req, capture_output=True,
                                  text=True, timeout=300)
            out = (proc.stdout or "").strip()
            if not out:
                print(f"  [FAIL] {e.name} {stage} 无输出")
                ok_all = False
                break
            resp = json.loads(out.splitlines()[-1])
            if resp.get("error"):
                print(f"  [FAIL] {e.name} {stage}: {resp['error'][:60]}")
                ok_all = False
                break
        else:
            back = np.asarray(Image.open(bp).convert("RGB"), dtype=np.int16)
            hh = min(back.shape[0], orig.shape[0])
            ww = min(back.shape[1], orig.shape[1])
            worst = int(np.abs(back[:hh, :ww] - orig[:hh, :ww].astype(np.int16)).max())
            status = "OK" if worst == 0 else "FAIL"
            print(f"  [{status}] {e.name:12s} 往返 maxdiff={worst}")
            if worst != 0:
                ok_all = False

    if failures:
        print()
        print("加载失败的后端：")
        for f, why in failures:
            print(f"  {f.name}: {why}")

    return 0 if ok_all else 1


def main(argv=None):
    import argparse

    ap = argparse.ArgumentParser(
        prog="mixbox",
        description="多算法图片混淆/还原启动器",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="不带参数直接进入 TUI。",
    )
    ap.add_argument("--list", action="store_true", help="列出算法后端与参数")
    ap.add_argument("--selftest", action="store_true", help="自检：验证每个后端可往返")
    ap.add_argument("--doctor", action="store_true",
                    help="环境自检（依赖、终端、后端）")
    ap.add_argument("-v", "--version", action="version",
                    version=f"{TITLE} v{VERSION}")
    args = ap.parse_args(argv)

    if args.doctor:
        import doctor
        return 0 if doctor.report() else 1

    if args.list:
        return cmd_list()
    if args.selftest:
        return cmd_selftest()

    if not (sys.stdin and sys.stdin.isatty() and sys.stdout.isatty()):
        sys.stderr.write("mixbox 需要交互式终端。\n")
        sys.stderr.write("非交互环境可用 --list 或 --selftest。\n")
        return 2

    # 启动前检查依赖。缺 Pillow/numpy 时后端会 --describe 失败，
    # 界面上会静默少显示算法，容易让人以为工具不支持。
    # 所以在进界面之前先把这类问题拦住。
    import doctor
    checks = doctor.run_checks()
    hard = [c for c in checks
            if not c["ok"] and c["name"] in ("Python", "Pillow", "numpy", "curses")]
    if hard:
        sys.stderr.write("\nmixbox 缺少必需依赖，无法运行：\n\n")
        doctor.report(checks, stream=sys.stderr)
        sys.stderr.write("\n安装依赖：\n")
        sys.stderr.write("  pip:    python3 -m pip install -r requirements.txt\n")
        sys.stderr.write("  Termux: pkg install python python-pillow python-numpy\n")
        return 1

    from app import run_tui
    return run_tui()


if __name__ == "__main__":
    try:
        sys.exit(main())
    except KeyboardInterrupt:
        sys.stderr.write("\n已取消。\n")
        sys.exit(130)
    except Exception:
        sys.stderr.write("\nmixbox 遇到未预期的错误：\n")
        import traceback
        traceback.print_exc()
        sys.exit(1)
