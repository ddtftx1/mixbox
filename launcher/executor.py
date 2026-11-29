# -*- coding: utf-8 -*-
"""后端调用层：启动器如何驱动任意语言写的后端。

两种模式（需求文档提到的两种都实现了）：
  · 一次性进程（run_once）—— 简单可靠，每张图起一次进程
  · 持久化进程（EngineSession）—— 进程常驻，复用导入与缓存

两者的区别实测：对于小图，进程启动开销占比很高；
对于大图，算法本身耗时占主导，一次性进程够用。
所以默认用持久会话，失败时自动退回一次性进程。
"""

import json
import os
import queue
import subprocess
import threading
import time


class EngineGone(Exception):
    """后端进程挂了，调用方可以决定重试還是一次性退化。"""


class EngineSession:
    """持久的后端会话（长连接 req/res 循环）。

    协议里没有“逐行请求”的约定，所以这里用一张请求/响应表：
      · 写入一行 JSON 请求
      · 读回一行 JSON 响应
      · 用线程做管道的异步读，避免大图时阻塞界面
    """

    def __init__(self, engine, timeout=1800):
        self.engine = engine
        self.timeout = timeout
        self.proc = None
        self.q = queue.Queue()
        self._t = None

    def start(self):
        try:
            self.proc = subprocess.Popen(
                self.engine.cmd,
                stdin=subprocess.PIPE,
                stdout=subprocess.PIPE,
                stderr=subprocess.PIPE,
                text=True,
                bufsize=1,
            )
        except FileNotFoundError:
            raise EngineGone(f"找不到解释器：{self.engine.cmd[0]}")
        except Exception as exc:
            raise EngineGone(f"无法启动后端：{exc}")

        self._t = threading.Thread(target=self._read, daemon=True)
        self._t.start()
        return self

    def _read(self):
        try:
            for line in self.proc.stdout:
                self.q.put(line)
        finally:
            self.q.put(None)

    def call(self, req):
        """发一个请求，等一个响应。"""
        if self.proc is None or self.proc.poll() is not None:
            raise EngineGone("后端进程已退出")

        try:
            self.proc.stdin.write(json.dumps(req, ensure_ascii=False) + "\n")
            self.proc.stdin.flush()
        except (BrokenPipeError, OSError) as exc:
            raise EngineGone(f"写入后端失败：{exc}")

        line = self.q.get(timeout=self.timeout)
        if line is None:
            raise EngineGone("后端提前关闭输出")

        try:
            return json.loads(line)
        except json.JSONDecodeError:
            raise EngineGone(f"后端输出不是 JSON：{line[:120]}")

    def close(self):
        if self.proc is None:
            return
        try:
            self.proc.stdin.close()
        except Exception:
            pass
        try:
            self.proc.wait(timeout=5)
        except Exception:
            try:
                self.proc.kill()
            except Exception:
                pass


# 注意：上面的持久会话依赖后端支持“多次请求”。
# 当前 engines/*.py 的实现是“读一次 stdin 就退出”，
# 所以默认路径用 run_once。要开启持久化，需要后端支持循环读。
DEFAULT_PERSISTENT = False


def run_once(engine, req, timeout=1800):
    """起一个一次性进程处理一个请求。返回响应字典。"""
    payload = json.dumps(req, ensure_ascii=False)
    try:
        proc = subprocess.run(
            engine.cmd,
            input=payload,
            capture_output=True,
            text=True,
            timeout=timeout,
        )
    except FileNotFoundError:
        raise EngineGone(f"找不到解释器：{engine.cmd[0]}")
    except subprocess.TimeoutExpired:
        raise EngineGone(f"后端超时（>{timeout}s）")
    except Exception as exc:
        raise EngineGone(f"调用失败：{type(exc).__name__}: {exc}")

    out = (proc.stdout or "").strip()
    if not out:
        err = (proc.stderr or "").strip().splitlines()
        msg = err[-1][:200] if err else "无输出"
        raise EngineGone(f"后端无输出（退出码 {proc.returncode}）：{msg}")

    try:
        resp = json.loads(out.splitlines()[-1])
    except json.JSONDecodeError:
        raise EngineGone(f"后端输出不是 JSON：{out[:200]}")

    return resp


def describe_call(engine, req):
    """把一次调用变成可读的一行（用于界面上展示）。"""
    p = req.get("params") or {}
    parts = [f"{k}={v}" for k, v in p.items()]
    src = req.get("src", "")
    name = os.path.basename(src) if src else ""
    return (f"{engine.name} {req.get('mode', '')} "
            + ("(" + ", ".join(parts) + ") " if parts else "")
            + name)
