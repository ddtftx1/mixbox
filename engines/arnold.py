#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Arnold 猫脸变换（Arnold Cat Map）—— 独立后端程序。

    [x']   [1 1] [x]
    [y'] = [1 2] [y]  mod N

逆映射：
    [x]   [ 2 -1] [x']
    [y] = [-1  1] [y']  mod N

**周期性**是最重要的性质：迭代一定次数后图像必然回到原图，
周期范围约 3N 以内。所以迭代次数不是越大越安全。

实测周期（本实现）：N=8→6, 16→12, 32→24, 64→48, 100→150, 128→96

非正方形图按 min(宽,高) 切块，每块独立变换。
不采用「拉伸成正方形再变回来」的做法——那会损失边缘像素。
"""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import common

NAME = "arnold"

SPEC = {
    "name": NAME,
    "label": "Arnold 猫脸变换",
    "description": "二维保面积一一映射，具周期性",
    "group": "置乱类",
    "reversible": True,
    "needs_key": False,
    "params": [
        {
            "name": "iterations",
            "label": "迭代次数",
            "type": "int",
            "default": 10,
            "min": 1,
            "max": 100000,
            "hint": "建议 1~3N；超过周期会回到原图",
        }
    ],
}


# ---------------------------------------------------------------- 周期
_PERIOD_CACHE = {}


def period(n):
    """最小的 k 使 A^k ≡ I mod n。

    从 A^1 开始，每轮先判断再乘，第 k 轮判断的就是 A^k，
    命中时返回 k（这里很容易写成少算一次的 off-by-one）。
    """
    if n <= 1:
        return 1
    cached = _PERIOD_CACHE.get(n)
    if cached is not None:
        return cached

    a, b, c, d = 1, 1, 1, 2
    k = 1
    for _ in range(6 * n + 30):
        if (a % n, b % n, c % n, d % n) == (1, 0, 0, 1):
            _PERIOD_CACHE[n] = k
            return k
        a, b, c, d = ((a + b) % n, (a + 2 * b) % n,
                      (c + d) % n, (c + 2 * d) % n)
        k += 1

    _PERIOD_CACHE[n] = 3 * n
    return 3 * n


# ---------------------------------------------------------------- 置换
def _square_src(size, iters, inverse):
    """正方形 size×size 的置换表（超界保护后返回新位置）。"""
    import numpy as np

    ys, xs = np.mgrid[0:size, 0:size]
    ys = ys.ravel().astype(np.int64)
    xs = xs.ravel().astype(np.int64)

    per = period(size)
    steps = int(iters) % per if per > 0 else int(iters)

    for _ in range(steps):
        nx = (xs + ys) % size
        ny = (xs + 2 * ys) % size
        xs, ys = nx, ny

    perm = ys * size + xs
    return common.invert_perm(perm) if inverse else perm


def build_perm(width, height, params, side):
    import numpy as np

    iters = int(params.get("iterations", 10))
    if iters < 1:
        raise common.EngineError("迭代次数必须 >= 1")

    inverse = (side == "unmix")
    n = width * height

    side_len = min(width, height)
    if side_len < 2:
        return np.arange(n, dtype=np.int64)

    local = _square_src(side_len, iters, inverse)
    lx = local % side_len
    ly = local // side_len

    perm = np.arange(n, dtype=np.int64)
    nx_blocks = width // side_len
    ny_blocks = height // side_len

    for by in range(ny_blocks):
        for bx in range(nx_blocks):
            ox = bx * side_len
            oy = by * side_len
            src = (ly + oy) * width + (lx + ox)
            dst = np.arange(side_len * side_len, dtype=np.int64)
            dst = ((dst // side_len) + oy) * width + ((dst % side_len) + ox)
            perm[dst] = src

    return perm


def handler(req):
    mode = req.get("mode") or req.get("side") or "mix"
    return common.process_one(req, NAME, mode, build_perm)


if __name__ == "__main__":
    sys.exit(common.run(SPEC, handler))
