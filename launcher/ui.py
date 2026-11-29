# -*- coding: utf-8 -*-
"""TUI 基础控件：按键解析、输入框、单选、确认、提示。

按键适配：Termux 的 terminfo 声明方向键为 ESC O A（应用模式），
但终端实际发 ESC [ A（普通模式），curses 认不出会拆成 3 个字符。
所以自己解析转义序列，不依赖 terminfo。
"""

import curses
import unicodedata

ESC = "\x1b"
_PUSHBACK = []


# ---------------------------------------------------------------- 按键
def getkey(scr, esc_delay=0.06):
    """读一个按键，自行处理方向键 / Home / End / PgUp / PgDn。"""
    if _PUSHBACK:
        return _PUSHBACK.pop(0)

    try:
        ch = scr.get_wch()
    except curses.error:
        return None

    if ch != ESC:
        return ch

    seq = ""
    scr.timeout(int(esc_delay * 1000))
    try:
        while len(seq) < 5:
            try:
                nxt = scr.get_wch()
            except curses.error:
                break
            if not isinstance(nxt, str):
                return nxt
            seq += nxt
            if len(seq) == 1 and seq not in ("[", "O"):
                _PUSHBACK.append(nxt)
                return ESC
            if len(seq) >= 2:
                last = seq[-1]
                if last == "~" or not last.isdigit():
                    break
    finally:
        scr.timeout(-1)

    if not seq:
        return ESC

    body = seq[1:] if seq[0] in ("[", "O") else seq
    simple = {
        "A": curses.KEY_UP, "B": curses.KEY_DOWN,
        "C": curses.KEY_RIGHT, "D": curses.KEY_LEFT,
        "H": curses.KEY_HOME, "F": curses.KEY_END,
    }
    if body in simple:
        return simple[body]
    if body.startswith("1") and body.endswith("~"):
        return curses.KEY_HOME
    if body.startswith("4") and body.endswith("~"):
        return curses.KEY_END
    tilde = {"5": curses.KEY_PPAGE, "6": curses.KEY_NPAGE,
             "3": curses.KEY_DC, "2": curses.KEY_IC}
    if body.endswith("~"):
        return tilde.get(body[:-1])
    return None


# ---------------------------------------------------------------- 宽度
def _dw(ch):
    if unicodedata.combining(ch):
        return 0
    return 2 if unicodedata.east_asian_width(ch) in ("W", "F") else 1


def swidth(s):
    return sum(_dw(c) for c in s)


def fit(s, width):
    """按显示宽度截断（东亚字符占两列）。"""
    if width <= 0:
        return ""
    out, w = [], 0
    for ch in str(s):
        cw = _dw(ch)
        if w + cw > width:
            break
        out.append(ch)
        w += cw
    return "".join(out)


# ---------------------------------------------------------------- 主题
class Theme:
    NORMAL = 1
    TITLE = 2
    SELECTED = 3
    DIM = 4
    OK = 5
    WARN = 6
    BAR = 7
    ERR = 8

    _ready = False

    @classmethod
    def init(cls):
        if cls._ready:
            return
        try:
            curses.start_color()
            curses.use_default_colors()
            curses.init_pair(cls.NORMAL, curses.COLOR_WHITE, -1)
            curses.init_pair(cls.TITLE, curses.COLOR_CYAN, -1)
            curses.init_pair(cls.SELECTED, curses.COLOR_BLACK, curses.COLOR_CYAN)
            curses.init_pair(cls.DIM, curses.COLOR_BLUE, -1)
            curses.init_pair(cls.OK, curses.COLOR_GREEN, -1)
            curses.init_pair(cls.WARN, curses.COLOR_YELLOW, -1)
            curses.init_pair(cls.BAR, curses.COLOR_GREEN, -1)
            curses.init_pair(cls.ERR, curses.COLOR_RED, -1)
        except Exception:
            pass
        cls._ready = True

    @classmethod
    def c(cls, pair):
        try:
            return curses.color_pair(pair)
        except Exception:
            return 0


# ---------------------------------------------------------------- 绘制
def put(win, y, x, text, attr=0):
    try:
        h, w = win.getmaxyx()
        if y < 0 or y >= h or x < 0 or x >= w:
            return
        win.addstr(y, x, fit(text, max(0, w - x - 1)), attr)
    except curses.error:
        pass


def hline(win, y, ch="─"):
    try:
        h, w = win.getmaxyx()
        if 0 <= y < h:
            win.addstr(y, 0, ch * max(0, w - 1))
    except curses.error:
        pass


# ---------------------------------------------------------------- 控件
def message(scr, text, wait=True):
    scr.erase()
    h, _w = scr.getmaxyx()
    for i, line in enumerate(str(text).splitlines()[:h - 5]):
        put(scr, 2 + i, 2, line, Theme.c(Theme.NORMAL))
    if wait:
        put(scr, h - 2, 2, "按任意键继续…", Theme.c(Theme.DIM))
    scr.refresh()
    if wait:
        getkey(scr)


def ask_yes_no(scr, question, detail="", default_yes=True):
    """y/n 确认。返回 True / False / None（Esc）。"""
    while True:
        scr.erase()
        h, _w = scr.getmaxyx()
        put(scr, 2, 2, question, Theme.c(Theme.TITLE) | curses.A_BOLD)
        for i, line in enumerate(str(detail).splitlines()[:h - 8]):
            put(scr, 4 + i, 2, line, Theme.c(Theme.NORMAL))
        hline(scr, h - 3)
        tail = "(Y/n)" if default_yes else "(y/N)"
        put(scr, h - 2, 2, f"确认 {tail}    Esc 取消", Theme.c(Theme.WARN))
        scr.refresh()

        ch = getkey(scr)
        if ch in ("y", "Y"):
            return True
        if ch in ("n", "N"):
            return False
        if ch in ("\n", "\r", curses.KEY_ENTER):
            return default_yes
        if ch == ESC:
            return None


def choose(scr, title, items, hint="", default=0):
    """垂直单选。items 为 [(标题, 说明), ...]。返回下标或 None。"""
    if not items:
        return None

    idx = min(max(0, default), len(items) - 1)
    top = 0

    while True:
        scr.erase()
        h, w = scr.getmaxyx()
        put(scr, 1, 2, title, Theme.c(Theme.TITLE) | curses.A_BOLD)
        if hint:
            put(scr, 2, 2, hint, Theme.c(Theme.DIM))
        hline(scr, 3)

        list_top = 5
        list_h = max(1, h - list_top - 4)
        if idx < top:
            top = idx
        if idx >= top + list_h:
            top = idx - list_h + 1

        y = list_top
        for i in range(top, min(len(items), top + list_h)):
            label, desc = items[i]
            cur = (i == idx)
            prefix = "❯ " if cur else "  "
            attr = Theme.c(Theme.SELECTED) if cur else Theme.c(Theme.NORMAL)
            put(scr, y, 2, prefix + label, attr)
            if desc and y + 1 < list_top + list_h:
                put(scr, y + 1, 5, desc, Theme.c(Theme.DIM))
                y += 1
            y += 1

        hline(scr, h - 3)
        put(scr, h - 2, 2, "↑↓ 选择   回车确认   Esc 返回", Theme.c(Theme.DIM))
        scr.refresh()

        ch = getkey(scr)
        if ch in (curses.KEY_UP, "k"):
            idx = (idx - 1) % len(items)
        elif ch in (curses.KEY_DOWN, "j"):
            idx = (idx + 1) % len(items)
        elif ch == curses.KEY_PPAGE:
            idx = max(0, idx - list_h)
        elif ch == curses.KEY_NPAGE:
            idx = min(len(items) - 1, idx + list_h)
        elif ch in ("\n", "\r", curses.KEY_ENTER):
            return idx
        elif ch == ESC or ch == "q":
            return None


def input_box(scr, title, hint="", default="", allow_empty=False):
    """单行输入框。回车确认，Esc 取消。"""
    buf = list(str(default))
    pos = len(buf)
    # 预填的默认值处于“全选”状态：
    # 用户直接打第一个字符就整体替换，
    # 不必先按 Ctrl+U（那个组合键在部分终端会被拦截）。
    pristine = bool(default)
    curses.curs_set(1)
    try:
        while True:
            scr.erase()
            h, w = scr.getmaxyx()
            put(scr, 1, 2, title, Theme.c(Theme.TITLE) | curses.A_BOLD)
            if hint:
                put(scr, 2, 2, hint, Theme.c(Theme.DIM))
            hline(scr, 4)

            y = 6
            put(scr, y, 2, "> ", Theme.c(Theme.OK) | curses.A_BOLD)
            shown = "".join(buf)
            field_w = max(10, w - 6)
            while swidth(shown) > field_w:
                shown = shown[1:]
            put(scr, y, 4, shown, Theme.c(Theme.NORMAL))

            hline(scr, h - 3)
            put(scr, h - 2, 2, "回车确认   Esc 取消   Ctrl+U 清空",
                Theme.c(Theme.DIM))

            cx = 4 + swidth("".join(buf[:pos]))
            try:
                scr.move(y, min(cx, w - 2))
            except curses.error:
                pass
            scr.refresh()

            ch = getkey(scr)
            if ch in ("\n", "\r", curses.KEY_ENTER):
                val = "".join(buf).strip()
                if not val and not allow_empty:
                    continue
                return val
            if ch == ESC:
                return None
            if ch in (curses.KEY_BACKSPACE, "\x7f", "\b"):
                if pos > 0:
                    pos -= 1
                    buf.pop(pos)
                pristine = False
            elif ch == curses.KEY_DC:
                if pos < len(buf):
                    buf.pop(pos)
            elif ch == curses.KEY_LEFT:
                pos = max(0, pos - 1)
            elif ch == curses.KEY_RIGHT:
                pos = min(len(buf), pos + 1)
            elif ch in ("\x15", "\x17"):   # Ctrl+U / Ctrl+W
                buf.clear()
                pos = 0
                pristine = False
            elif ch == "\x01":
                pos = 0
            elif ch == "\x05":
                pos = len(buf)
            elif isinstance(ch, str) and ch.isprintable():
                if pristine:
                    buf.clear()
                    pos = 0
                    pristine = False
                buf.insert(pos, ch)
                pos += 1
    finally:
        curses.curs_set(0)
