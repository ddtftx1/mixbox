# -*- coding: utf-8 -*-
"""批量处理与进度显示。

需求文档第 4 步：「解混淆途中会有一个进度条告诉你，现在解析到了哪里，还剩多少进度」。
所以这里必须实时显示：当前文件、已完成/总数、百分比、剩余时间预估。

中止：Ctrl+C 中断，已完成的文件保持完整（不写半截文件）。
"""

import time
from pathlib import Path

import curses

from ui import ESC, Theme, put, hline, getkey
from executor import run_once, EngineGone

IMAGE_EXTS = {
    ".jpg", ".jpeg", ".jpe", ".jfif", ".png", ".webp",
    ".bmp", ".gif", ".tif", ".tiff", ".ppm", ".pgm",
}


def collect_images(paths, recursive=True):
    """把用户选的路径展开成图片文件列表（去重、保序）。"""
    out, seen = [], set()
    for p in paths:
        p = Path(p)
        if p.is_file():
            if p.suffix.lower() in IMAGE_EXTS:
                k = str(p.resolve())
                if k not in seen:
                    seen.add(k)
                    out.append(p)
            continue
        if not p.is_dir():
            continue
        it = p.rglob("*") if recursive else p.glob("*")
        for f in sorted(it):
            if f.is_file() and f.suffix.lower() in IMAGE_EXTS:
                k = str(f.resolve())
                if k not in seen:
                    seen.add(k)
                    out.append(f)
    return out


def plan_targets(files, out_dir, mode, fmt, suffix):
    """为每个源文件规划输出路径，处理重名与自覆盖。"""
    tasks = []
    used = set()
    ext = ".png" if fmt == "png" else ".jpg"

    for src in files:
        stem = src.stem + suffix
        base = Path(out_dir) if out_dir else src.parent
        dst = base / (stem + ext)

        # 绝不允许覆盖源文件
        try:
            if dst.resolve() == src.resolve():
                dst = dst.with_name(stem + "_out" + ext)
        except OSError:
            pass

        key = str(dst).lower()
        n = 1
        while key in used:
            dst = dst.with_name(f"{stem}_{n}{ext}")
            key = str(dst).lower()
            n += 1
        used.add(key)

        tasks.append({"src": src, "dst": dst})
    return tasks


def draw_progress(scr, done, total, cur, started, ok, fail, skip):
    scr.erase()
    h, w = scr.getmaxyx()
    put(scr, 1, 2, "正在处理……", Theme.c(Theme.TITLE) | curses.A_BOLD)
    hline(scr, 3)

    pct = done / total if total else 0.0
    bar_w = max(20, w - 18)
    filled = int(bar_w * pct)
    put(scr, 5, 2, "█" * filled + "░" * (bar_w - filled) + f"  {pct*100:5.1f}%",
        Theme.c(Theme.BAR))

    put(scr, 7, 2, f"进度： {done} / {total} 张", Theme.c(Theme.NORMAL))

    elapsed = time.time() - started
    if done > 0:
        rate = elapsed / done
        put(scr, 8, 2,
            f"已用： {elapsed:6.1f} 秒    预计剩余： {rate*(total-done):6.1f} 秒",
            Theme.c(Theme.NORMAL))
        put(scr, 9, 2, f"速度： {1/rate:5.2f} 张/秒", Theme.c(Theme.DIM))
    else:
        put(scr, 8, 2, "已用： 0.0 秒    预计剩余： 计算中…",
            Theme.c(Theme.NORMAL))

    put(scr, 11, 2, f"成功 {ok}    跳过 {skip}    失败 {fail}",
        Theme.c(Theme.OK))

    if cur:
        put(scr, 13, 2, "当前： " + cur, Theme.c(Theme.DIM))

    hline(scr, h - 3)
    put(scr, h - 2, 2, "Ctrl+C 可中断", Theme.c(Theme.DIM))
    scr.refresh()


def run_batch(scr, engine, mode, params, tasks, fmt="png",
              quality=95, png_level=6):
    """逐张调用后端并画进度。返回结果字典。"""
    total = len(tasks)
    ok = fail = skip = 0
    failures = []
    started = time.time()

    scr.timeout(0)
    try:
        for i, t in enumerate(tasks, 1):
            draw_progress(scr, i - 1, total, t["src"].name, started,
                          ok, fail, skip)

            # 允许在两张图之间中断
            ch = getkey(scr)
            if ch == "\x03":
                scr.timeout(-1)
                return {"ok": ok, "fail": fail, "skip": skip,
                        "failures": failures, "elapsed": time.time() - started,
                        "interrupted": True}

            if t["dst"].exists():
                skip += 1
                continue

            req = {
                "src": str(t["src"]),
                "dst": str(t["dst"]),
                "mode": mode,
                "params": params,
                "fmt": fmt,
                "quality": quality,
                "png_level": png_level,
            }

            try:
                resp = run_once(engine, req)
            except EngineGone as exc:
                fail += 1
                failures.append((t["src"].name, str(exc)))
                continue

            if resp.get("error"):
                fail += 1
                failures.append((t["src"].name, resp["error"]))
            else:
                ok += 1

        draw_progress(scr, total, total, "", started, ok, fail, skip)
    finally:
        scr.timeout(-1)

    return {"ok": ok, "fail": fail, "skip": skip, "failures": failures,
            "elapsed": time.time() - started, "interrupted": False}
