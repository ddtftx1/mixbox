# -*- coding: utf-8 -*-
"""启动器测试：发现、参数校验、路径规划、批量执行、进度渲染。"""

import os
import sys
import tempfile
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "launcher"))
sys.path.insert(0, str(ROOT / "engines"))

import numpy as np
from PIL import Image

import registry
import batch as B
from panel import _parse, ParamError, _display

fails = []


def check(name, cond, detail=""):
    print(f"  [{'OK' if cond else 'FAIL'}]   {name} {detail}")
    if not cond:
        fails.append(name)


# ---------------------------------------------------------------- 1. 发现
print("== 1. 后端发现 ==")
engines, failures = registry.discover()
check("至少 3 个后端", len(engines) >= 3, f"{len(engines)} 个")
check("没有加载失败", not failures,
      str([(f.name, w) for f, w in failures]) if failures else "")

names = sorted(e.name for e in engines)
print(f"    已发现：{names}")
for required in ("tomato", "arnold", "picencrypt", "logistic"):
    check(f"包含 {required}", required in names)

for e in engines:
    check(f"{e.name} 有参数定义", isinstance(e.params, list))
    check(f"{e.name} 声明可逆", e.reversible is True)
    dp = e.default_params()
    check(f"{e.name} 有默认参数", len(dp) == len(e.params),
          str(list(dp.keys())))

# 分组
print()
print("== 2. 分组 ==")
groups = registry.grouped(engines)
for g, items in groups:
    print(f"    {g}: {[i.name for i in items]}")
check("有置乱类", any(g == "置乱类" for g, _ in groups))
check("有混沌类", any(g == "混沌类" for g, _ in groups))

# ---------------------------------------------------------------- 3. 参数校验
print()
print("== 3. 参数校验（由后端声明驱动）==")
CASES = [
    ({"name": "key", "label": "密钥", "type": "float",
      "min": 0.0001, "max": 1.6179}, "1.0", 1.0, True),
    ({"name": "key", "label": "密钥", "type": "float",
      "min": 0.0001, "max": 1.6179}, "1.7", None, False),
    ({"name": "key", "label": "密钥", "type": "float",
      "min": 0.0001, "max": 1.6179}, "abc", None, False),
    ({"name": "it", "label": "迭代", "type": "int",
      "min": 1, "max": 100}, "10", 10, True),
    ({"name": "it", "label": "迭代", "type": "int",
      "min": 1, "max": 100}, "0", None, False),
    ({"name": "s", "label": "密钥", "type": "str"}, "abc", "abc", True),
    ({"name": "s", "label": "密钥", "type": "str"}, "", None, False),
]
for spec, raw, want, should_ok in CASES:
    try:
        got = _parse(spec, raw)
        if should_ok:
            check(f"{spec['type']} '{raw}' 接受", got == want, f"got={got}")
        else:
            check(f"{spec['type']} '{raw}' 拒绝", False, f"不该接受 {got}")
    except ParamError as exc:
        if should_ok:
            check(f"{spec['type']} '{raw}' 接受", False, f"不该拒绝：{exc}")
        else:
            check(f"{spec['type']} '{raw}' 拒绝", True, str(exc))

# choice 显示中文标签
spec = {"name": "v", "type": "choice", "choices": ["a", "b"],
        "choices_label": {"a": "选项甲", "b": "选项乙"}}
check("choice 显示中文标签", _display(spec, "a") == "选项甲")

# ---------------------------------------------------------------- 4. 路径规划
print()
print("== 4. 输出路径规划 ==")
tmp = Path(tempfile.mkdtemp(prefix="mixbox_l_"))
files = [tmp / "a.png", tmp / "b.png", tmp / "a.png"]
tasks = B.plan_targets(files, None, "mix", "png", "_enc")
names = [t["dst"].name for t in tasks]
check("重名自动加序号", len(set(names)) == len(names), str(names))
check("后级正确", all("_enc" in n for n in names), str(names))

# 自覆盖保护
src = tmp / "x.png"
Image.fromarray(np.zeros((8, 8, 3), dtype=np.uint8)).save(src)
t2 = B.plan_targets([src], None, "mix", "png", "")
check("不覆盖源文件", t2[0]["dst"] != src, str(t2[0]["dst"].name))

# ---------------------------------------------------------------- 5. 收集图片
print()
print("== 5. 图片收集 ==")
d = tmp / "nest"
(d / "sub").mkdir(parents=True)
for p in (d / "1.png", d / "sub" / "2.jpg", d / "note.txt"):
    if p.suffix in (".png", ".jpg"):
        Image.fromarray(np.zeros((6, 6, 3), dtype=np.uint8)).save(p)
    else:
        p.write_text("x")

rec = B.collect_images([d], True)
check("递归收集 2 张", len(rec) == 2, f"{len(rec)}")
nonrec = B.collect_images([d], False)
check("非递归 1 张", len(nonrec) == 1, f"{len(nonrec)}")

# ---------------------------------------------------------------- 6. 真实批量执行
print()
print("== 6. 批量执行（真实调用后端）==")
imgdir = tmp / "imgs"
imgdir.mkdir()
rng = np.random.default_rng(3)
for i in range(3):
    Image.fromarray(rng.integers(0, 256, (32, 48, 3), dtype=np.uint8)).save(
        imgdir / f"p{i}.png")


class FakeScr:
    """最简屏幕桩，用于进度条渲染。"""
    def __init__(self):
        self.buf = {}
        self._timeout = -1

    def getmaxyx(self):
        return (24, 80)

    def erase(self):
        self.buf = {}

    def refresh(self):
        pass

    def addstr(self, y, x, t, a=0):
        self.buf[y] = self.buf.get(y, "") + str(t)

    def timeout(self, v):
        self._timeout = v

    def get_wch(self):
        import curses
        raise curses.error("none")


scr = FakeScr()
engine = next(e for e in engines if e.name == "tomato")
srcs = sorted(imgdir.glob("*.png"))
tasks = B.plan_targets(srcs, tmp / "out", "mix", "png", "_enc")
res = B.run_batch(scr, engine, "mix", engine.default_params(), tasks, fmt="png")
check("3 张全部成功", res["ok"] == 3, f"ok={res['ok']} fail={res['fail']}")
check("无失败", res["fail"] == 0,
      str(res["failures"]) if res["failures"] else "")
produced = sorted((tmp / "out").glob("*.png"))
check("产出 3 个文件", len(produced) == 3, f"{len(produced)}")

# 进度条内容
rendered = "".join(scr.buf.values())
check("进度条含百分比", "%" in rendered)
check("进度条含剩余时间", "预计剩余" in rendered)
check("进度条含张数", "3 / 3" in rendered or "0 / 3" in rendered)

# 再跑一遍应跳过（已存在）
tasks2 = B.plan_targets(srcs, tmp / "out", "mix", "png", "_enc")
res2 = B.run_batch(scr, engine, "mix", engine.default_params(), tasks2, fmt="png")
check("已存在文件被跳过", res2["skip"] == 3, f"skip={res2['skip']}")

# ---------------------------------------------------------------- 7. 错误传播
print()
print("== 7. 错误传播 ==")
bad_tasks = [{"src": tmp / "nope.png", "dst": tmp / "o.png"}]
res3 = B.run_batch(scr, engine, "mix", engine.default_params(), bad_tasks,
                   fmt="png")
check("缺失文件记为失败而非崩溃", res3["fail"] == 1, f"fail={res3['fail']}")
if res3["failures"]:
    msg = res3["failures"][0][1]
    check("错误信息可读", "Traceback" not in msg, msg[:60])

print()
if fails:
    print(f"FAILED ({len(fails)}): {fails[:10]}")
    sys.exit(1)
print("全部通过")
