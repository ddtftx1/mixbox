# -*- coding: utf-8 -*-
"""文件/目录浏览器。

按键：
  空格        选定 / 取消（文件夹也可选）
  空格两次    进入目录（1.2 秒内）
  回车        确认已选项（带 y/n 提示）
  退格 / h    上一级
  j/k / 上下  移动
  q / Esc     取消整个选择
"""

import os
import time
from pathlib import Path

import curses

from ui import (ESC, Theme, put, hline, getkey, ask_yes_no)

IMAGE_EXTS = {
    ".jpg", ".jpeg", ".jpe", ".jfif", ".png", ".webp",
    ".bmp", ".gif", ".tif", ".tiff", ".ppm", ".pgm",
}


class Browser:
    def __init__(self, start, mode="any", title="选择"):
        self.cur_dir = Path(start)
        self.mode = mode            # any | dir | file
        self.title = title
        self.entries = []
        self.idx = 0
        self.offset = 0
        self.marked = set()
        self._last = None
        self._last_t = 0.0
        self._load()

    def _load(self):
        items = []
        if self.cur_dir.parent != self.cur_dir:
            items.append({"name": "..", "path": self.cur_dir.parent, "is_dir": True})

        try:
            names = sorted(
                os.listdir(self.cur_dir),
                key=lambda s: (not os.path.isdir(os.path.join(self.cur_dir, s)), s.lower()),
            )
        except OSError:
            names = []

        for n in names:
            if n.startswith("."):
                continue
            p = self.cur_dir / n
            is_dir = p.is_dir()
            if self.mode == "dir" and not is_dir:
                continue
            if self.mode == "file" and is_dir and n != "..":
                continue
            if not is_dir and p.suffix.lower() not in IMAGE_EXTS:
                continue
            items.append({"name": n, "path": p, "is_dir": is_dir})

        self.entries = items
        self.idx = 0
        self.offset = 0

    def _enter(self, e):
        if e["is_dir"]:
            self.cur_dir = Path(e["path"])
            self._load()

    def _draw(self, scr):
        scr.erase()
        h, w = scr.getmaxyx()
        put(scr, 1, 2, self.title, Theme.c(Theme.TITLE) | curses.A_BOLD)

        p = str(self.cur_dir)
        while len(p) > max(10, w - 10):
            p = "…" + p[2:]
        put(scr, 2, 2, "路径: " + p, Theme.c(Theme.DIM))
        hline(scr, 3)

        list_h = max(1, h - 8)
        if self.idx < self.offset:
            self.offset = self.idx
        if self.idx >= self.offset + list_h:
            self.offset = self.idx - list_h + 1

        y = 4
        for i in range(self.offset, min(len(self.entries), self.offset + list_h)):
            e = self.entries[i]
            cur = (i == self.idx)
            mark = "*" if str(e["path"]) in self.marked else " "
            icon = "[D]" if e["is_dir"] else "   "
            name = e["name"] + ("/" if e["is_dir"] and e["name"] != ".." else "")
            line = f" {mark} {icon} {name}"
            if cur:
                attr = Theme.c(Theme.SELECTED)
            elif str(e["path"]) in self.marked:
                attr = Theme.c(Theme.OK)
            else:
                attr = Theme.c(Theme.NORMAL)
            put(scr, y, 1, line, attr)
            y += 1

        if not self.entries:
            put(scr, 4, 3, "（此目录内没有可选项）", Theme.c(Theme.DIM))

        hline(scr, h - 3)
        put(scr, h - 2, 1,
            "空格选定  空格×2 进目录  回车确认  退格上一级  ↑↓移动  q取消",
            Theme.c(Theme.DIM))
        put(scr, h - 1, 1, f"已选 {len(self.marked)} 项",
            Theme.c(Theme.OK) | curses.A_BOLD)
        scr.refresh()

    def run(self, scr):
        while True:
            self._draw(scr)
            ch = getkey(scr)

            if ch in (curses.KEY_UP, "k"):
                self.idx = max(0, self.idx - 1)
                self._last = None
            elif ch in (curses.KEY_DOWN, "j"):
                self.idx = min(max(0, len(self.entries) - 1), self.idx + 1)
                self._last = None
            elif ch == curses.KEY_NPAGE:
                self.idx = min(max(0, len(self.entries) - 1), self.idx + 10)
            elif ch == curses.KEY_PPAGE:
                self.idx = max(0, self.idx - 10)
            elif ch in (curses.KEY_BACKSPACE, "\x7f", "\b", "h"):
                self._last = None
                if self.cur_dir.parent != self.cur_dir:
                    self.cur_dir = self.cur_dir.parent
                    self._load()
            elif ch == "l":
                self._last = None
                if 0 <= self.idx < len(self.entries):
                    self._enter(self.entries[self.idx])
            elif ch == " ":
                if not self.entries:
                    continue
                e = self.entries[self.idx]
                if e["name"] == "..":
                    self.cur_dir = Path(e["path"])
                    self._load()
                    continue

                now = time.time()
                key = str(e["path"])
                if self._last == key and now - self._last_t < 1.2 and e["is_dir"]:
                    self._enter(e)
                    self._last = None
                    continue

                if self.mode == "dir" and not e["is_dir"]:
                    continue

                if key in self.marked:
                    self.marked.discard(key)
                else:
                    self.marked.add(key)
                self._last = key
                self._last_t = now

            elif ch in ("\n", "\r", curses.KEY_ENTER):
                self._last = None
                if not self.marked:
                    if 0 <= self.idx < len(self.entries):
                        e = self.entries[self.idx]
                        if e["is_dir"] and e["name"] != "..":
                            self._enter(e)
                            continue
                        if self.mode == "dir":
                            self.marked.add(str(e["path"]))
                        else:
                            return [e["path"]]
                    continue

                shown = sorted(self.marked)
                ok = ask_yes_no(
                    scr,
                    f"确认选择这 {len(shown)} 项吗？",
                    "\n".join(str(p) for p in shown[:8])
                    + ("\n……" if len(shown) > 8 else ""),
                    default_yes=True,
                )
                if ok:
                    return [Path(p) for p in shown]

            elif ch in ("q", ESC):
                return None
