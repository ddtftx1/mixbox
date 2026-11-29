# -*- coding: utf-8 -*-
"""主流程：一级模式 → 二级算法 → 三级参数 → 文件 → 输出 → 执行。

流程对应需求文档第二节：
  1. 启动 mixbox → 主界面
  2. 一级选择：混淆 / 解混淆
  3. 二级选择：算法列表（按组分组，标注需密钥/可逆）
  4. 三级界面：该算法的参数与文件选择
  5. 执行、预览、保存
"""

import os
import sys
import traceback
from pathlib import Path

import curses

import registry
import batch as B
from ui import (ESC, Theme, put, hline, getkey, choose, message,
                ask_yes_no, input_box)
from panel import edit_params
from browser import Browser

TITLE = "mixbox — image mix toolbox"
VERSION = "0.3.0"


def home_dir():
    for cand in (Path("/storage/emulated/0"), Path.home()):
        if cand.is_dir():
            return cand
    return Path.cwd()


# ---------------------------------------------------------------- 启动画面
def splash(scr):
    scr.erase()
    h, w = scr.getmaxyx()
    put(scr, max(1, h // 3), 2, TITLE,
        Theme.c(Theme.TITLE) | curses.A_BOLD)
    put(scr, max(2, h // 3 + 1), 2,
        f"v{VERSION}  多算法图片混淆启动器", Theme.c(Theme.DIM))
    put(scr, max(4, h // 3 + 3), 2, "按任意键开始…", Theme.c(Theme.NORMAL))
    scr.refresh()
    getkey(scr)


# ---------------------------------------------------------------- 第 1 步
def pick_mode(scr):
    i = choose(scr, "第 1 步 / 共 5 步：要做什么",
               [("混淆（mix）", "把原图打乱成看不清的混淆图"),
                ("解混淆（unmix）", "把混淆图还原成原始画面")],
               "Esc 退出",
               0)
    if i is None:
        return None
    return ("mix", "unmix")[i]


# ---------------------------------------------------------------- 第 2 步
def pick_engine(scr):
    engines, failures = registry.discover()

    if not engines:
        msg = ["没有找到任何可用的算法后端。", "", "后端目录："]
        msg.append(f"  {registry.engines_dir()}")
        if failures:
            msg += ["", "发现但无法使用："]
            for f, why in failures[:8]:
                msg.append(f"  {f.name} — {why}")
        msg += ["", "新增算法：向后端目录放一个可执行脚本，",
                "支持 --describe，并遵循 stdin/stdout JSON 协议。"]
        message(scr, "\n".join(msg))
        return None

    items = []
    index = []
    for group, group_engines in registry.grouped(engines):
        items.append((f"──── {group} ────", ""))
        index.append(None)
        for e in group_engines:
            marks = []
            marks.append("需密钥" if e.needs_key else "无密钥")
            marks.append("可逆" if e.reversible else "不可逆")
            desc = f"{' / '.join(marks)}"
            if e.description:
                desc += "  " + e.description
            items.append((e.label, desc))
            index.append(e)

    hint = f"共 {len(engines)} 个算法"
    if failures:
        hint += f"（{len(failures)} 个后端加载失败）"

    # 默认落在第一个真实算法上
    default = 1 if index and index[0] is None else 0

    while True:
        i = choose(scr, "第 2 步 / 共 5 步：选择算法", items, hint, default)
        if i is None:
            return None
        if index[i] is not None:
            return index[i]
        default = i + 1 if i + 1 < len(items) else i


# ---------------------------------------------------------------- 第 3 步
def pick_input(scr):
    root = home_dir()

    while True:
        i = choose(scr, "第 3 步 / 共 5 步：选择要处理的图片",
                   [("直接输入路径", "手动输入文件或文件夹路径"),
                    ("在界面里浏览选择", "空格选定 / 空格两次进目录 / 回车确认")],
                   "Esc 返回",
                   0)
        if i is None:
            return None

        if i == 0:
            p = input_box(scr, "请输入文件或文件夹路径", "支持 ~ 开头", str(root))
            if p is None:
                continue
            p = Path(os.path.expanduser(p.strip().strip("'\"")))
            if not p.exists():
                message(scr, f"路径不存在：\n\n{p}")
                continue

            if p.is_dir():
                ans = ask_yes_no(
                    scr,
                    f"「{p.name}」是文件夹，要处理其中所有图片吗？",
                    f"路径：{p}\n会包含子文件夹里的图片。\n\n"
                    f"选 n 可进入界面逐个挑选。",
                    default_yes=True,
                )
                if ans is None:
                    continue
                if ans:
                    files = B.collect_images([p], recursive=True)
                    if not files:
                        message(scr, "这个文件夹里没有找到图片。")
                        continue
                    ok = ask_yes_no(scr, f"确认处理这 {len(files)} 张吗？",
                                    f"来源：{p}", default_yes=True)
                    if ok:
                        return files, True
                else:
                    br = Browser(p, mode="file", title="挑选图片")
                    got = br.run(scr)
                    if got:
                        files = B.collect_images([Path(x) for x in got], False)
                        if files:
                            return files, False
            else:
                if p.suffix.lower() not in B.IMAGE_EXTS:
                    message(scr, f"不是支持的图片格式：\n{p.name}")
                    continue
                ok = ask_yes_no(scr, "确认处理这个文件吗？", str(p),
                                default_yes=True)
                if ok:
                    return [p], False
        else:
            br = Browser(root, mode="file", title="挑选图片")
            got = br.run(scr)
            if got:
                files = B.collect_images([Path(x) for x in got], False)
                if files:
                    return files, False


# ---------------------------------------------------------------- 第 4 步
def pick_output(scr, files):
    """返回 (out_dir|None, fmt, suffix) 或 None。"""
    i = choose(scr, "第 4 步 / 共 5 步：结果放在哪里",
               [("输出到图片所在的原目录", "文件名加后缀区分"),
                ("直接输入输出文件夹路径", "不存在会自动创建"),
                ("在界面里浏览选择", "空格两次进目录 / 回车确认")],
               f"共 {len(files)} 张待处理",
               0)
    if i is None:
        return None

    if i == 0:
        out_dir = None
    elif i == 1:
        base = files[0].parent if files and files[0].parent.exists() else home_dir()
        p = input_box(scr, "请输入输出文件夹路径", "不存在会自动创建", str(base))
        if p is None:
            return None
        out_dir = Path(os.path.expanduser(p.strip().strip("'\"")))
        ok = ask_yes_no(scr, "确认使用这个输出位置吗？",
                        f"{out_dir}\n\n不存在会自动创建。", default_yes=True)
        if not ok:
            return None
    else:
        br = Browser(home_dir(), mode="dir", title="选择输出文件夹")
        got = br.run(scr)
        if not got:
            return None
        out_dir = Path(got[0])

    # 格式：直接回车确认，不弹 y/n
    fi = choose(scr, "输出格式",
                [("PNG", "无损，往返可完全还原（推荐）"),
                 ("JPEG", "体积小，但有损失，往返不能完全还原")],
                "回车直接确认",
                0)
    if fi is None:
        return None

    return out_dir, ("png" if fi == 0 else "jpeg"), None


# ---------------------------------------------------------------- 主循环
def main_flow(scr):
    curses.curs_set(0)
    Theme.init()
    try:
        scr.keypad(True)
    except Exception:
        pass

    splash(scr)

    while True:
        mode = pick_mode(scr)
        if mode is None:
            return

        engine = pick_engine(scr)
        if engine is None:
            continue

        # 参数面板
        params = engine.default_params()
        params, ok = edit_params(scr, engine, params)
        if not ok:
            continue

        got = pick_input(scr)
        if not got:
            continue
        files, recursive = got

        picked = pick_output(scr, files)
        if picked is None:
            continue
        out_dir, fmt, _ = picked

        suffix = "_enc" if mode == "mix" else "_dec"
        tasks = B.plan_targets(files, out_dir, mode, fmt, suffix)
        if not tasks:
            message(scr, "没有可处理的任务。")
            continue

        # 最后一次确认
        param_lines = "\n".join(
            f"  {p.get('label', p['name'])} = "
            f"{(p.get('choices_label') or {}).get(params.get(p['name']), params.get(p['name']))}"
            for p in engine.params
        )
        detail = (
            f"算法：{engine.label}（{engine.name}）\n"
            f"操作：{'混淆' if mode == 'mix' else '解混淆'}\n"
            + (param_lines + "\n" if param_lines else "")
            + f"数量：{len(tasks)} 张\n"
            f"输出：{out_dir if out_dir else '各图原目录'}\n"
            f"格式：{'PNG' if fmt == 'png' else 'JPEG'}\n\n"
            f"示例：{tasks[0]['src'].name}  →  {tasks[0]['dst'].name}"
        )
        go = ask_yes_no(scr, "第 5 步 / 共 5 步：确认开始处理", detail,
                        default_yes=True)
        if not go:
            continue

        if out_dir:
            try:
                Path(out_dir).mkdir(parents=True, exist_ok=True)
            except OSError as exc:
                message(scr, f"无法创建输出目录：\n{out_dir}\n\n{exc}")
                continue

        res = B.run_batch(scr, engine, mode, params, tasks, fmt=fmt)

        lines = [
            "处理完成！" if not res["interrupted"] else "已中断。",
            "",
            f"  成功：{res['ok']} 张",
            f"  跳过：{res['skip']} 张",
            f"  失败：{res['fail']} 张",
            f"  耗时：{res['elapsed']:.1f} 秒",
        ]
        if res["ok"]:
            lines.append(f"  平均：{res['elapsed']/res['ok']*1000:.0f} 毫秒/张")
        if out_dir:
            lines.append(f"  输出：{out_dir}")
        if res["failures"]:
            lines += ["", "失败明细："]
            for nm, why in res["failures"][:10]:
                lines.append(f"  {nm} — {why[:60]}")
        message(scr, "\n".join(lines))

        again = ask_yes_no(scr, "要继续处理别的吗？", "选 n 退出 mixbox",
                           default_yes=True)
        if not again:
            return


def run_tui():
    try:
        curses.wrapper(main_flow)
        return 0
    except KeyboardInterrupt:
        return 130
    except Exception:
        sys.stderr.write("\nmixbox 界面出现异常：\n")
        traceback.print_exc()
        return 1
