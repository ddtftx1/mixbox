#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""小番茄 / Hilbert(Gilbert) 曲线置乱 —— 独立后端程序。

算法：
  offset = round((sqrt(5)-1)/2 * n * key)

PicEncrypt 原版（TomatoScramble.java）里 key 是乘进 offset 的：
    offset = (int) Math.round((Math.sqrt(5)-1)/2 * pixelCount * key);
所以 key=1.0 就是标准算法。区间 0 < key < 1.618（黄金分割比）。

曲线实现与 xfqtphx 的 Gilbert 曲线逐行对齐：
相对偏移 + 形状记忆化，避免重复递归。
"""

import math
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import common

NAME = "tomato"

SPEC = {
    "name": NAME,
    "label": "小番茄 / Hilbert 曲线",
    "description": "Gilbert 空间填充曲线 + 黄金分割循环移位",
    "group": "置乱类",
    "reversible": True,
    "needs_key": True,
    "params": [
        {
            "name": "key",
            "label": "密钥",
            "type": "float",
            "default": 1.0,
            "min": 0.0001,
            "max": 1.6179,
            "hint": "0 < key < 1.618；1.0 为标准算法",
        }
    ],
}


# ---------------------------------------------------------------- 曲线
_PATTERN_CACHE = {}


def _sgn(v):
    return (v > 0) - (v < 0)


def _pattern_np(ax, ay, bx, by):
    """Gilbert 曲线片段，返回相对起点的坐标偏移，形状 (n,2)。

    与原版 generate2d 逐行等价，只算相对偏移、平移交给加法，
    于是相同形状可命中缓存。
    """
    import numpy as np

    key = (ax, ay, bx, by)
    cached = _PATTERN_CACHE.get(key)
    if cached is not None:
        return cached

    w = abs(ax + ay)
    h = abs(bx + by)
    dax, day = _sgn(ax), _sgn(ay)
    dbx, dby = _sgn(bx), _sgn(by)

    if h == 1:
        i = np.arange(w, dtype=np.int64)
        res = np.empty((w, 2), dtype=np.int64)
        res[:, 0] = i * dax
        res[:, 1] = i * day
    elif w == 1:
        i = np.arange(h, dtype=np.int64)
        res = np.empty((h, 2), dtype=np.int64)
        res[:, 0] = i * dbx
        res[:, 1] = i * dby
    else:
        ax2, ay2 = int(math.floor(ax / 2)), int(math.floor(ay / 2))
        bx2, by2 = int(math.floor(bx / 2)), int(math.floor(by / 2))
        w2, h2 = abs(ax2 + ay2), abs(bx2 + by2)

        if 2 * w > 3 * h:
            if (w2 % 2) and (w > 2):
                ax2 += dax
                ay2 += day
            p1 = _pattern_np(ax2, ay2, bx, by)
            p2 = _pattern_np(ax - ax2, ay - ay2, bx, by) \
                + np.array((ax2, ay2), dtype=np.int64)
            res = np.concatenate((p1, p2), axis=0)
        else:
            if (h2 % 2) and (h > 2):
                bx2 += dbx
                by2 += dby
            p1 = _pattern_np(bx2, by2, ax2, ay2)
            p2 = _pattern_np(ax, ay, bx - bx2, by - by2) \
                + np.array((bx2, by2), dtype=np.int64)
            p3 = _pattern_np(-bx2, -by2, -(ax - ax2), -(ay - ay2)) + np.array(
                ((ax - dax) + (bx2 - dbx), (ay - day) + (by2 - dby)),
                dtype=np.int64,
            )
            res = np.concatenate((p1, p2, p3), axis=0)

    res.flags.writeable = False
    _PATTERN_CACHE[key] = res
    return res


def gilbert2d(width, height):
    if width >= height:
        return _pattern_np(width, 0, 0, height)
    return _pattern_np(0, height, width, 0)


def golden_offset(n, key=1.0):
    """与原版 JS 的 Math.round 对齐（Python 内置 round 是银行家舍入）。"""
    x = (math.sqrt(5) - 1) / 2 * n * key
    return int(math.floor(x + 0.5))


def curve_positions(width, height):
    import numpy as np
    curve = gilbert2d(width, height)
    n = width * height
    if curve.shape[0] != n:
        raise common.EngineError(
            f"曲线长度异常：{width}x{height} 期望 {n} 点，实际 {curve.shape[0]} 点"
        )
    return curve[:, 0] + curve[:, 1] * width


# ---------------------------------------------------------------- 置换
def build_perm(width, height, params, side):
    import numpy as np

    key = float(params.get("key", 1.0))
    if not (0 < key < 1.618):
        raise common.EngineError(f"密钥必须在 (0, 1.618) 内，收到 {key}")

    n = width * height
    pos = curve_positions(width, height)
    offset = golden_offset(n, key) % max(n, 1)

    idx = np.arange(n, dtype=np.int64)
    perm = pos[(idx + offset) % n]

    return common.invert_perm(perm) if side == "unmix" else perm


def handler(req):
    mode = req.get("mode") or req.get("side") or "mix"
    return common.process_one(req, NAME, mode, build_perm)


if __name__ == "__main__":
    sys.exit(common.run(SPEC, handler))
