#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Logistic 混沌驱动的全图置乱 —— 独立后端程序。

重要区分：Logistic 映射本身**不是**像素置换算法，
它是伪随机序列发生器。用法是：

  1. x = mu * x * (1 - x) 迭代 n 次，得到长度 n 的实数序列
  2. 序列按大小排序，取排序后的原下标作为置换索引
  3. 对全图像素做一次性重排

这与 PicEncrypt 的“行列混淆”不同：那边是逐行/逐列分别置换，
这里是全图一次性置换，视觉上更像整片噪声。

参数：
  x0   初始值，0 < x0 < 1。对初始条件极敏感
  mu   控制参数，常用 3.57 ~ 4.0，越接近 4 越混沌
  skip 丢弃前 skip 个值，避开初始瞬态

还原必须用完全相同的三个参数。由于依赖浮点运算一致性，
跨平台/跨语言实现可能出现细微差异。
"""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import common

NAME = "logistic"

SPEC = {
    "name": NAME,
    "label": "Logistic 混沌置乱",
    "description": "混沌序列驱动全图置换",
    "group": "混沌类",
    "reversible": True,
    "needs_key": True,
    "params": [
        {
            "name": "x0",
            "label": "初始值 x0",
            "type": "float",
            "default": 0.54321,
            "min": 0.000001,
            "max": 0.999999,
            "hint": "0 < x0 < 1，极端敏感",
        },
        {
            "name": "mu",
            "label": "控制参数 mu",
            "type": "float",
            "default": 3.9999,
            "min": 3.57,
            "max": 4.0,
            "hint": "3.57 ~ 4.0，越接近 4 越混沌",
        },
        {
            "name": "skip",
            "label": "丢弃前 N 个值",
            "type": "int",
            "default": 200,
            "min": 0,
            "max": 100000,
            "hint": "避开初始瞬态，建议 100~1000",
        },
    ],
}


def sequence(x0, mu, n, skip):
    """生成 n 个混沌序列值（跳过前 skip 个）。"""
    x = float(x0)
    for _ in range(max(0, int(skip))):
        x = mu * x * (1.0 - x)

    vals = []
    for _ in range(n):
        x = mu * x * (1.0 - x)
        vals.append(x)
    return vals


def build_perm(width, height, params, side):
    import numpy as np

    x0 = float(params.get("x0", 0.54321))
    mu = float(params.get("mu", 3.9999))
    skip = int(params.get("skip", 200))

    if not (0 < x0 < 1):
        raise common.EngineError(f"x0 必须在 (0,1) 内，收到 {x0}")
    if not (3.0 <= mu <= 4.0):
        raise common.EngineError(f"mu 必须在 3.57~4.0 附近，收到 {mu}")

    n = width * height
    if n <= 1:
        return np.arange(n, dtype=np.int64)

    vals = sequence(x0, mu, n, skip)

    # 值相同时按下标排序，保证跨平台可重现
    order = sorted(range(n), key=lambda i: (vals[i], i))
    perm = np.asarray(order, dtype=np.int64)

    return common.invert_perm(perm) if side == "unmix" else perm


def handler(req):
    mode = req.get("mode") or req.get("side") or "mix"
    return common.process_one(req, NAME, mode, build_perm)


if __name__ == "__main__":
    sys.exit(common.run(SPEC, handler))
