# -*- coding: utf-8 -*-
"""算法后端公共库：图片读写、置换应用、JSON 协议框架。

设计约定（与启动器 launcher/ 解耦）：
  · 每个后端是**独立可执行程序**，互不依赖
  · 协议：stdin 收一行 JSON 请求，stdout 回一行 JSON 响应
  · `--describe` 打印自身能力描述，启动器据此生成参数面板
  · 退出码：0 成功，非 0 失败（响应里同时给 error 字段）

这样后端可以用任意语言重写——只要遵守协议，启动器不需要知道。
"""

import json
import sys
import traceback
from pathlib import Path


class EngineError(Exception):
    """后端可预期的错误，会被转成 {"error": ...} 而不是堆栈。"""


# ---------------------------------------------------------------- 图片 IO
def load_rgb(path):
    """读图为 uint8 RGB 数组。

    透明图按黑底合成——置换算法不处理 alpha，直接抛弃会让透明区变白。
    同时应用 EXIF 方向，保证与图片查看器看到的一致。
    """
    import numpy as np
    from PIL import Image, ImageOps

    p = Path(path)
    if not p.is_file():
        raise EngineError(f"文件不存在：{p}")

    try:
        with Image.open(p) as im:
            im = ImageOps.exif_transpose(im)
            if im.mode == "P":
                im = im.convert("RGBA" if "transparency" in im.info else "RGB")
            elif im.mode == "LA":
                im = im.convert("RGBA")
            elif im.mode not in ("RGB", "RGBA", "L"):
                im = im.convert("RGB")

            if im.mode == "RGBA":
                bg = Image.new("RGB", im.size, (0, 0, 0))
                bg.paste(im, mask=im.split()[-1])
                im = bg
            elif im.mode == "L":
                im = im.convert("RGB")

            arr = np.asarray(im, dtype=np.uint8)
    except EngineError:
        raise
    except Exception as exc:
        raise EngineError(f"无法读取 {p.name}：{exc}") from exc

    if arr.ndim != 3 or arr.shape[2] != 3:
        raise EngineError(f"不支持的图片格式：{p.name}")
    return arr


def save_rgb(arr, dst, fmt="png", quality=95, png_level=6):
    """写图。默认 PNG，因为混淆图是有损压缩的受害者。"""
    import numpy as np
    from PIL import Image

    p = Path(dst)
    p.parent.mkdir(parents=True, exist_ok=True)
    img = Image.fromarray(np.ascontiguousarray(arr, dtype=np.uint8), mode="RGB")

    fmt = (fmt or "png").lower()
    try:
        if fmt in ("png",):
            img.save(p, format="PNG", compress_level=int(png_level))
        else:
            img.save(p, format="JPEG", quality=int(quality),
                     subsampling=0, optimize=False)
    except Exception as exc:
        raise EngineError(f"无法写入 {p.name}：{exc}") from exc


# ---------------------------------------------------------------- 置换
def apply_permutation(arr, perm):
    """按置换表重排像素。

    语义约定（全后端统一）：**out[perm[k]] = src[k]**
    即 perm[k] 表示「源像素 k 应移动到哪个位置」。
    逆变换就是 argsort(perm)。
    """
    import numpy as np

    flat = arr.reshape(-1, arr.shape[2])
    n = flat.shape[0]
    if len(perm) != n:
        raise EngineError(f"置换表长度 {len(perm)} 与像素数 {n} 不匹配")

    out = np.empty_like(flat)
    out[perm] = flat
    return out.reshape(arr.shape)


def invert_perm(perm):
    """置换表取逆。"""
    import numpy as np
    return np.argsort(perm, kind="stable").astype(np.int64)


def dims(arr):
    """返回 (宽, 高)。"""
    return arr.shape[1], arr.shape[0]


# ---------------------------------------------------------------- 协议
def describe(spec):
    """打印能力描述（单行 JSON）。"""
    print(json.dumps(spec, ensure_ascii=False))


def run(spec, handler):
    """协议主循环。

    spec    能力描述字典
    handler 函数(request_dict) -> response_dict
    """
    argv = sys.argv[1:]
    if "--describe" in argv:
        describe(spec)
        return 0

    raw = sys.stdin.read().strip()
    if not raw:
        _fail("没有收到请求（stdin 为空）")
        return 1

    try:
        req = json.loads(raw)
    except json.JSONDecodeError as exc:
        _fail(f"请求不是合法 JSON：{exc}")
        return 1

    try:
        resp = handler(req)
    except EngineError as exc:
        _fail(str(exc))
        return 1
    except Exception as exc:
        _fail(f"内部错误：{type(exc).__name__}: {exc}",
              detail=traceback.format_exc())
        return 1

    print(json.dumps(resp, ensure_ascii=False))
    return 0


def _fail(msg, detail=None):
    out = {"error": msg}
    if detail:
        out["detail"] = detail
    print(json.dumps(out, ensure_ascii=False))


# ---------------------------------------------------------------- 通用处理
def process_one(req, name, side, build_perm, default_ext=".png"):
    """标准的单图处理流程，绝大多数后端可以直接复用。

    req 里约定字段：
      src    输入路径
      dst    输出路径（可选，缺省则按 side 生成）
      params 算法参数
      fmt    输出格式（png / jpeg）
    """
    src = req.get("src")
    if not src:
        raise EngineError("请求缺少 src")

    params = req.get("params") or {}
    fmt = req.get("fmt") or "png"

    arr = load_rgb(src)
    w, h = dims(arr)

    perm = build_perm(w, h, params, side)
    if perm is None:
        raise EngineError(f"{name} 未能构造置换表")

    out = apply_permutation(arr, perm)

    dst = req.get("dst")
    if not dst:
        p = Path(src)
        ext = ".png" if fmt == "png" else ".jpg"
        dst = str(p.with_name(p.stem + f"_{side}" + ext))

    save_rgb(out, dst, fmt=fmt,
             quality=int(req.get("quality", 95)),
             png_level=int(req.get("png_level", 6)))

    return {
        "ok": True,
        "dst": str(dst),
        "width": int(out.shape[1]),
        "height": int(out.shape[0]),
    }
