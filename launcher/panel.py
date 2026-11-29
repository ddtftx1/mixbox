# -*- coding: utf-8 -*-
"""算法参数面板。

关键设计（对应需求文档第七条“密钥语义不统一”）：
  · 每个算法的参数定义来自它自己的 --describe，不是通用表单
  · 小番茄是数值区间密钥，块混淆是字符串密钥，Logistic 是初始值+控制参数
  · 校验规则（min/max/type）也由后端声明，启动器只负责执行

这样新增算法时，参数面板自动适应，不用改启动器的界面代码。
"""

import curses

from ui import (ESC, Theme, put, hline, getkey, choose, input_box, message)


class ParamError(Exception):
    pass


def _parse(spec, raw):
    """把用户输入转成参数值，按后端声明的规则校验。"""
    label = spec.get("label", spec["name"])
    t = spec.get("type", "str")

    if t == "float":
        try:
            v = float(raw)
        except ValueError:
            raise ParamError(f"{label} 必须是数字")
        lo, hi = spec.get("min"), spec.get("max")
        if lo is not None and v < lo:
            raise ParamError(f"{label} 不能小于 {lo}")
        if hi is not None and v > hi:
            raise ParamError(f"{label} 不能大于 {hi}")
        return v

    if t == "int":
        try:
            v = int(raw)
        except ValueError:
            raise ParamError(f"{label} 必须是整数")
        lo, hi = spec.get("min"), spec.get("max")
        if lo is not None and v < lo:
            raise ParamError(f"{label} 不能小于 {lo}")
        if hi is not None and v > hi:
            raise ParamError(f"{label} 不能大于 {hi}")
        return v

    if t == "str":
        if not str(raw):
            raise ParamError(f"{label} 不能为空")
        return str(raw)

    return raw


def _display(spec, value):
    """参数值在界面上的显示文本（choice 类型显示中文标签）。"""
    if spec.get("type") == "choice":
        labels = spec.get("choices_label") or {}
        return labels.get(value, str(value))
    return str(value)


def edit_params(scr, engine, params):
    """编辑算法参数。返回 (params, True) 或 (params, False)。

    操作：
      回车   编辑当前项（choice 弹列表，其他弹输入框）
      d      全部恢复默认
      n / Tab  继续下一步（这是之前缺失的关键按键）
      Esc    返回上一步
    """
    specs = list(engine.params)
    if not specs:
        return params, True

    idx = 0
    scroll = 0

    while True:
        scr.erase()
        h, w = scr.getmaxyx()
        put(scr, 1, 2, f"{engine.label} — 参数", Theme.c(Theme.TITLE) | curses.A_BOLD)
        put(scr, 2, 2, "回车编辑   d 恢复默认   n/Tab 继续   Esc 返回",
            Theme.c(Theme.DIM))
        hline(scr, 3)

        # 每项占两行（名称+值、提示）
        list_top = 5
        list_h = max(2, h - list_top - 5)
        per_item = 2
        visible = max(1, list_h // per_item)

        if idx < scroll:
            scroll = idx
        if idx >= scroll + visible:
            scroll = idx - visible + 1

        y = list_top
        for i in range(scroll, min(len(specs), scroll + visible)):
            sp = specs[i]
            cur = (i == idx)
            label = sp.get("label", sp["name"])
            val = params.get(sp["name"], sp.get("default"))
            line = f"{label}:  {_display(sp, val)}"
            attr = Theme.c(Theme.SELECTED) if cur else Theme.c(Theme.NORMAL)
            put(scr, y, 2, ("❯ " if cur else "  ") + line, attr)
            y += 1

            hint = sp.get("hint", "")
            if hint:
                put(scr, y, 5, hint, Theme.c(Theme.DIM))
            y += 1

        # 算法自带的提示
        if engine.notes:
            ny = max(y + 1, h - 5 - min(3, len(engine.notes)))
            for note in engine.notes[:3]:
                if ny < h - 4:
                    put(scr, ny, 2, "· " + note, Theme.c(Theme.WARN))
                    ny += 1

        hline(scr, h - 3)
        put(scr, h - 2, 2, "↑↓ 移动   回车编辑   n 继续   Esc 返回",
            Theme.c(Theme.DIM))
        scr.refresh()

        ch = getkey(scr)

        if ch in (curses.KEY_UP, "k"):
            idx = (idx - 1) % len(specs)
        elif ch in (curses.KEY_DOWN, "j"):
            idx = (idx + 1) % len(specs)
        elif ch == "d":
            for sp in specs:
                params[sp["name"]] = sp.get("default")
            message(scr, "已全部恢复默认值")
        elif ch in ("n", "\t"):
            return params, True
        elif ch == ESC or ch == "q":
            return params, False
        elif ch in ("\n", "\r", curses.KEY_ENTER):
            sp = specs[idx]
            name = sp["name"]
            cur_val = params.get(name, sp.get("default"))

            if sp.get("type") == "choice":
                opts = sp.get("choices") or []
                if not opts:
                    continue
                labels = sp.get("choices_label") or {}
                items = [(labels.get(o, str(o)), "") for o in opts]
                cur_i = opts.index(cur_val) if cur_val in opts else 0
                got = choose(scr, sp.get("label", name), items,
                            sp.get("hint", ""), cur_i)
                if got is not None:
                    params[name] = opts[got]
                continue

            # 数值 / 字符串：输入框
            raw = input_box(
                scr,
                sp.get("label", name),
                sp.get("hint", ""),
                str(cur_val),
            )
            if raw is None:
                continue
            try:
                params[name] = _parse(sp, raw)
            except ParamError as exc:
                message(scr, str(exc))
