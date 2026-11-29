#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""PicEncrypt 系列（块 / 行像素 / 逐像素 / 行列）—— 独立后端程序。

四种变体共用同一密钥派生（BasePixelScramble.shuffle）：

    for i = length-1 downto 1:
        md5  = MD5(key + str(i))
        rand = int(hex(md5)[0:7], 16) mod (i+1)
        swap(arr[rand], arr[i])

与原版 Java 逐行对齐，保证能与 PicEncrypt App 互通。

| 变体 | 置换对象 | 说明 |
|---|---|---|
| block | 块 | 不足整块会补齐画布（与原版一致）|
| rowpixel | 行内像素 | 只用 xArray=shuffle(宽)，每行内部二维置换 |
| perpixel | 每个像素 | xArray + yArray 双置换 |
| pecol | 行 + 列 | Logistic 序列，先行后列，x 跨行延续 |
"""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import common

NAME = "picencrypt"

SPEC = {
    "name": NAME,
    "label": "PicEncrypt 系列",
    "description": "块 / 行像素 / 逐像素 / Logistic 行列，与原版 App 互通",
    "group": "置乱类",
    "reversible": True,
    "needs_key": True,
    "params": [
        {
            "name": "variant",
            "label": "子类型",
            "type": "choice",
            "default": "rowpixel",
            "choices": ["rowpixel", "perpixel", "pecol", "block"],
            "choices_label": {
                "rowpixel": "行像素混淆",
                "perpixel": "逐像素混淆",
                "pecol": "Logistic 行列混淆",
                "block": "块混淆（默认 32×32 块）",
            },
        },
        {
            "name": "key",
            "label": "密钥",
            "type": "str",
            "default": "123456",
            "hint": "前三个用任意字符串；pecol 需 0<key<1",
        },
        {
            "name": "block_x",
            "label": "块列数",
            "type": "int",
            "default": 32,
            "min": 1,
            "max": 512,
            "hint": "仅 block 生效",
        },
        {
            "name": "block_y",
            "label": "块行数",
            "type": "int",
            "default": 32,
            "min": 1,
            "max": 512,
            "hint": "仅 block 生效",
        },
    ],
    "notes": [
        "block 子类型若尺寸不能被块数整除，会把画布补齐（补黑边），与原版一致",
    ],
}


# ---------------------------------------------------------------- 密钥派生
def md5_shuffle(key, length):
    """原版 shuffle 的直译。必须逐位对齐，否则与原版无法互通。"""
    import hashlib

    arr = list(range(length))
    if length <= 1:
        return arr

    for i in range(length - 1, 0, -1):
        digest = hashlib.md5((str(key) + str(i)).encode("utf-8")).digest()
        hexs = format(int.from_bytes(digest, "big"), "x")
        if len(hexs) < 32:
            hexs = "0" * (32 - len(hexs)) + hexs
        # Java: Integer.parseInt(hex.substring(0,7), 16) % (i+1)
        rand = int(hexs[:7], 16) % (i + 1)
        arr[rand], arr[i] = arr[i], arr[rand]
    return arr


def logistic_sorted(x0, n):
    """原版 generateLogistic + getSortedPositions 的直译。"""
    vals = []
    x = float(x0)
    for i in range(n):
        if i == 0:
            vals.append((x, 0))
        else:
            x = 3.9999999 * x * (1.0 - x)
            vals.append((x, i))
    vals.sort(key=lambda t: t[0])
    return [idx for _v, idx in vals]


def _advance(x, steps):
    for _ in range(max(1, steps)):
        x = 3.9999999 * x * (1.0 - x)
    return x


# ---------------------------------------------------------------- 画布补齐
def block_canvas(w, h, bx, by):
    """block 子类型补齐后的画布尺寸（原版 newWidth/newHeight 的逻辑）。"""
    bx = max(1, int(bx))
    by = max(1, int(by))
    nw = w + (bx - w % bx) if w % bx > 0 else w
    nh = h + (by - h % by) if h % by > 0 else h
    return nw, nh


# ---------------------------------------------------------------- 四个变体
def _perm_block(w, h, key, bx, by):
    import numpy as np

    bx = max(1, int(bx))
    by = max(1, int(by))

    new_w, new_h = block_canvas(w, h, bx, by)
    bw = new_w // bx
    bh = new_h // by

    xa = np.asarray(md5_shuffle(key, bx), dtype=np.int64)
    ya = np.asarray(md5_shuffle(key, by), dtype=np.int64)

    yi, xi = np.mgrid[0:new_h, 0:new_w]
    yi = yi.astype(np.int64)
    xi = xi.astype(np.int64)

    n = yi.copy()
    m = (xa[(n // bh) % bx] * bw + xi) % new_w
    m = xa[m // bw] * bw + m % bw
    n = (ya[(m // bw) % by] * bh + n) % new_h
    n = ya[n // bh] * bh + n % bh

    return ((n % h) * w + (m % w)).ravel()


def _perm_rowpixel(w, h, key):
    import numpy as np

    xa = np.asarray(md5_shuffle(key, w), dtype=np.int64)
    yi, xi = np.mgrid[0:h, 0:w]
    yi = yi.astype(np.int64)
    xi = xi.astype(np.int64)

    m = xa[(xa[yi % w] + xi) % w] % w
    return (yi * w + m).ravel()


def _perm_perpixel(w, h, key):
    import numpy as np

    xa = np.asarray(md5_shuffle(key, w), dtype=np.int64)
    ya = np.asarray(md5_shuffle(key, h), dtype=np.int64)

    yi, xi = np.mgrid[0:h, 0:w]
    yi = yi.astype(np.int64)
    xi = xi.astype(np.int64)

    m = xa[(xa[yi % w] + xi) % w] % w
    n = ya[(ya[m % h] + yi) % h] % h
    return (n * w + m).ravel()


def _perm_pecol(w, h, key):
    """先行内置换，再列内置换。两者串联，解密顺序要反过来。"""
    import numpy as np

    k = float(key)
    n = w * h

    row_perm = np.empty(n, dtype=np.int64)
    x = k
    for j in range(h):
        pos = logistic_sorted(x, w)
        base = j * w
        for i in range(w):
            row_perm[base + i] = base + pos[i]
        x = _advance(x, max(1, w - 1))

    col_perm = np.empty(n, dtype=np.int64)
    x = k
    for i in range(w):
        pos = logistic_sorted(x, h)
        for j in range(h):
            col_perm[i + j * w] = i + pos[j] * w
        x = _advance(x, max(1, h - 1))

    return col_perm[row_perm]


def build_perm(width, height, params, side):
    variant = str(params.get("variant", "rowpixel")).lower()
    key = params.get("key", "123456")
    bx = int(params.get("block_x", 32))
    by = int(params.get("block_y", 32))
    inverse = (side == "unmix")

    if variant == "pecol":
        try:
            kv = float(key)
        except (TypeError, ValueError):
            raise common.EngineError(
                f"pecol 子类型的密钥必须是数字，收到 {key!r}"
            )
        if not (0 < kv < 1):
            raise common.EngineError(
                f"pecol 子类型的密钥必须在 (0,1) 内，收到 {kv}"
            )

    if variant == "block":
        src = _perm_block(width, height, key, bx, by)
    elif variant == "rowpixel":
        src = _perm_rowpixel(width, height, key)
    elif variant == "perpixel":
        src = _perm_perpixel(width, height, key)
    elif variant == "pecol":
        src = _perm_pecol(width, height, key)
    else:
        raise common.EngineError(f"未知子类型：{variant}")

    return common.invert_perm(src) if inverse else src


def handler(req):
    """picencrypt 专用处理器。

    与通用 process_one 的区别：block 子类型可能把画布补齐到块尺寸的整数倍。
    原版 Java 就是这么做的，所以这是正确行为。
    """
    import numpy as np

    src = req.get("src")
    if not src:
        raise common.EngineError("请求缺少 src")

    mode = req.get("mode") or req.get("side") or "mix"
    params = req.get("params") or {}
    fmt = req.get("fmt") or "png"
    variant = str(params.get("variant", "rowpixel")).lower()
    bx = int(params.get("block_x", 32))
    by = int(params.get("block_y", 32))

    arr = common.load_rgb(src)
    h, w = arr.shape[0], arr.shape[1]
    orig_w, orig_h = w, h

    # block 补齐：只在加密时做；解密时输入本来就是补齐后的尺寸
    if variant == "block" and mode == "mix":
        nw, nh = block_canvas(w, h, bx, by)
        if nw != w or nh != h:
            canvas = np.zeros((nh, nw, arr.shape[2]), dtype=arr.dtype)
            canvas[:h, :w] = arr
            arr = canvas
            h, w = nh, nw

    perm = build_perm(w, h, params, mode)
    out = common.apply_permutation(arr, perm)

    dst = req.get("dst")
    if not dst:
        p = Path(src)
        ext = ".png" if fmt == "png" else ".jpg"
        dst = str(p.with_name(p.stem + f"_{mode}" + ext))

    common.save_rgb(out, dst, fmt=fmt,
                    quality=int(req.get("quality", 95)),
                    png_level=int(req.get("png_level", 6)))

    return {
        "ok": True,
        "dst": str(dst),
        "width": int(out.shape[1]),
        "height": int(out.shape[0]),
        "source_width": int(orig_w),
        "source_height": int(orig_h),
        "padded": bool(int(out.shape[1]) != orig_w
                       or int(out.shape[0]) != orig_h),
    }


if __name__ == "__main__":
    sys.exit(common.run(SPEC, handler))
