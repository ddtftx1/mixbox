# -*- coding: utf-8 -*-
"""算法发现：扫描 engines/ 目录，用 --describe 问每个后端能做什么。

启动器**不知道**任何算法细节。它只从后端的自描述里读：
  name / label / group / reversible / needs_key / params

这样新增算法时，只要往 engines/ 丢一个符合协议的文件，
启动器不用改一行代码。
"""

import json
import os
import subprocess
import sys
from pathlib import Path

ENGINE_SUFFIXES = {".py", ".js", ".go", ".rs", ".sh", ".rb"}


def engines_dir() -> Path:
    """后端目录，允许用环境变量覆盖。"""
    env = os.environ.get("MIXBOX_ENGINES")
    if env:
        return Path(env).expanduser().resolve()
    return (Path(__file__).resolve().parent.parent / "engines").resolve()


def _runner(path: Path) -> list:
    """根据扩展名决定用什么解释器。

    这是启动器唯一需要“知道语言”的地方，且只用于起进程。
    """
    ext = path.suffix.lower()
    if ext == ".py":
        return [sys.executable, str(path)]
    if ext == ".js":
        return ["node", str(path)]
    if ext == ".sh":
        return ["bash", str(path)]
    if ext == ".rb":
        return ["ruby", str(path)]
    # 其余按可执行文件处理
    return [str(path)]


class Engine:
    """一个后端。"""

    def __init__(self, path: Path, spec: dict):
        self.path = path
        self.spec = spec
        self.name = spec.get("name") or path.stem
        self.label = spec.get("label") or self.name
        self.description = spec.get("description", "")
        self.group = spec.get("group", "其他")
        self.reversible = bool(spec.get("reversible", True))
        self.needs_key = bool(spec.get("needs_key", False))
        self.params = spec.get("params") or []
        self.notes = spec.get("notes") or []

    @property
    def cmd(self) -> list:
        return _runner(self.path)

    def default_params(self) -> dict:
        out = {}
        for p in self.params:
            out[p["name"]] = p.get("default")
        return out


def probe(path: Path, timeout=15) -> tuple:
    """问一个后端它能做什么。返回 (spec, 错误)。"""
    try:
        proc = subprocess.run(
            _runner(path) + ["--describe"],
            capture_output=True, text=True, timeout=timeout,
        )
    except FileNotFoundError:
        return None, f"解释器不存在：{_runner(path)[0]}"
    except subprocess.TimeoutExpired:
        return None, f"自描述超时（>{timeout}s）"
    except Exception as exc:
        return None, f"无法启动：{type(exc).__name__}: {exc}"

    if proc.returncode != 0:
        err = (proc.stderr or "").strip().splitlines()
        msg = err[-1][:120] if err else ""
        return None, f"退出码 {proc.returncode} {msg}"

    out = (proc.stdout or "").strip()
    if not out:
        return None, "无自描述输出"

    try:
        spec = json.loads(out.splitlines()[-1])
    except json.JSONDecodeError:
        return None, f"自描述不是合法 JSON：{out[:80]}"

    if not isinstance(spec, dict) or "name" not in spec:
        return None, "自描述缺少 name 字段"
    return spec, ""


def discover() -> tuple:
    """扫描后端目录。返回 (引擎列表, 失败列表)。

    单个后端坏掉不影响其他后端——这是多后端架构的基本要求。
    """
    root = engines_dir()
    if not root.is_dir():
        return [], [(root, "后端目录不存在")]

    # 公共库不当作后端
    skip = {"common", "__init__", "base", "_common"}

    engines, failures = [], []
    seen = set()

    for f in sorted(root.iterdir()):
        if not f.is_file():
            continue
        if f.suffix.lower() not in ENGINE_SUFFIXES:
            continue
        if f.stem.lower() in skip or f.stem.startswith("_"):
            continue

        spec, err = probe(f)
        if spec is None:
            failures.append((f, err))
            continue
        if spec["name"] in seen:
            failures.append((f, f"名称重复：{spec['name']}"))
            continue
        seen.add(spec["name"])
        engines.append(Engine(f, spec))

    order = {"置乱类": 0, "混沌类": 1, "其他": 2}
    engines.sort(key=lambda e: (order.get(e.group, 9), e.name))
    return engines, failures


def grouped(engines) -> list:
    """按分组整理成 [(分组名, [引擎...]), ...]。"""
    out = []
    cur = None
    for e in engines:
        if e.group != cur:
            cur = e.group
            out.append((cur, []))
        out[-1][1].append(e)
    return out
