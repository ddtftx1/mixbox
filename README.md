# mixbox — image mix toolbox

多算法图片混淆/还原**启动器**。终端界面（TUI），敲入 `mixbox` 就能用。

中文可称「混图盒子」或「图混工具箱」。

**v0.3.0**

---

## 一、定位

mixbox 不绑定单一算法，也不绑定单一编程语言。它是一个启动器：

```
mixbox → 选混淆/解混淆 → 选算法 → 该算法的参数面板 → 选文件 → 执行
```

每个算法是一个**独立可执行程序**（后端），通过统一 JSON 协议与启动器通信。
后端可以用 Python / Rust / Go / Node.js 任意语言写，启动器不关心。

---

## 二、快速开始

```bash
./mixbox               # 进入 TUI
./mixbox --list        # 列出算法与参数
./mixbox --selftest    # 自检：验证每个后端可往返
./mixbox -v            # 版本
```

安装为命令：

```bash
chmod +x mixbox
export PATH="$PWD:$PATH"
```

依赖：`python3` + `pillow` + `numpy`（后端需要）。启动器本身只用标准库。

---

## 三、算法清单

| 算法 | 分组 | 密钥 | 参数 |
|---|---|---|---|
| 小番茄 / Hilbert 曲线 | 置乱类 | 数值 `0<key<1.618` | — |
| Arnold 猫脸变换 | 置乱类 | 无 | 迭代次数 |
| PicEncrypt 行像素 | 置乱类 | 任意字符串 | — |
| PicEncrypt 逐像素 | 置乱类 | 任意字符串 | — |
| PicEncrypt 块混淆 | 置乱类 | 任意字符串 | 块列数/块行数 |
| PicEncrypt 行列（Logistic） | 置乱类 | 数值 `0<key<1` | — |
| Logistic 混沌置乱 | 混沌类 | 数值 | x0 / mu / skip |

全部可逆。PicEncrypt 四种变体与原版 Java 实现逐行对齐。

---

## 四、算法细节

### 4.1 小番茄 / Hilbert 曲线

```
offset = round((sqrt(5)-1)/2 × 宽 × 高 × key)
```

Gilbert 空间填充曲线把 w×h 串成一维路径，再沿路径循环移位。

**key 是乘进 offset 的**，来自 PicEncrypt 原版：

```java
offset = (int) Math.round((Math.sqrt(5) - 1) / 2 * pixelCount * key);
```

所以 `key=1.0` 就是标准算法。

### 4.2 Arnold 猫脸变换

```
[x']   [1 1] [x]
[y'] = [1 2] [y]  mod N
```

**周期性是最重要的性质。** 实测周期：

| N | 4 | 8 | 16 | 32 | 64 | 100 | 128 |
|---|---|---|---|---|---|---|---|
| 周期 | 3 | 6 | 12 | 24 | 48 | 150 | 96 |

迭代次数不是越大越安全：超过周期就白做，恰好等于周期会完全回到原图。

非正方形图按 `min(宽,高)` 切块，每块独立变换。

### 4.3 PicEncrypt 系列

共用密钥派生（MD5 驱动的 Fisher-Yates）：

```
for i = length-1 downto 1:
    md5  = MD5(key + str(i))
    rand = int(hex(md5)[0:7], 16) mod (i+1)
    swap(arr[rand], arr[i])
```

| 变体 | 置换对象 |
|---|---|
| rowpixel | 行内像素，只用 `xArray=shuffle(宽)` |
| perpixel | 每个像素，`xArray` + `yArray` 双置换 |
| pecol | 先行后列，Logistic 序列，x 跨行延续 |
| block | 块，`xArray=shuffle(块列数)` + `yArray=shuffle(块行数)` |

**block 会改变尺寸**：不足整块会把画布补齐（补黑边），与原版一致。

### 4.4 Logistic 混沌置乱

```
x ← mu·x·(1-x)      mu 常用 3.57 ~ 4.0
```

混沌序列本身不是置换，而是伪随机序列发生器：生成 n 个值后按大小排序，
取排序后的原下标作为置换索引，对全图重排。

还原必须用完全相同的 x0/mu/skip，差一点就完全解不出。

---

## 五、后端协议

### 自描述

```bash
<python3 / 解释器> <后端> --describe
```

输出一行 JSON：

```json
{"name": "tomato", "label": "小番茄", "group": "置乱类",
 "reversible": true, "needs_key": true,
 "params": [{"name":"key","label":"密钥","type":"float",
             "default":1.0,"min":0.0001,"max":1.6179}]}
```

### 执行

stdin 收一行 JSON：

```json
{"src": "/path/in.png", "dst": "/path/out.png",
 "mode": "mix", "params": {"key": 1.0}, "fmt": "png"}
```

stdout 回一行 JSON：

```json
{"ok": true, "dst": "/path/out.png", "width": 640, "height": 480}
```

出错时：

```json
{"error": "可读的错误说明"}
```

退出码 0 成功，非 0 失败。启动器捕获一切异常，不会让 traceback 溢到终端。

---

## 六、新增一个算法

1. 在 `engines/` 放一个可执行脚本（任意语言）
2. 支持 `--describe` 输出能力描述
3. 从 stdin 读请求、往 stdout 写响应

不用改启动器任何代码。`registry.py` 会自动发现它。

如需自定义后端目录：

```bash
export MIXBOX_ENGINES=/path/to/my/engines
```

---

## 七、TUI 操作

| 步骤 | 内容 |
|---|---|
| 1 | 混淆 / 解混淆 |
| 2 | 选算法（按分组，标注需密钥/可逆）|
| 3 | 参数面板（算法专属，`d` 恢复默认，`n`/`Tab` 继续）|
| 4 | 选图片（输入路径 或 界面浏览）|
| 5 | 输出位置 + 输出格式（格式直接回车）|
| 6 | 汇总确认 → 进度条 + 速度 + 剩余时间 |

### 浏览界面按键

| 按键 | 作用 |
|---|---|
| 空格一次 | 选定 / 取消 |
| **空格两次** | 进入目录（1.2 秒内）|
| 回车 | 确认已选项（带 y/n）|
| 退格 | 上一级 |
| ↑↓ / jk | 移动 |
| q / Esc | 取消 |

### 输入框

预填的默认路径处于「全选」状态——**直接打字就会整体替换**，不必先清空。
也支持 `Ctrl+U` / `Ctrl+W` 清空。

### 终端兼容性

Termux 的 terminfo 声明方向键为 `ESC O A`（应用模式），终端实际发 `ESC [ A`
（普通模式），curses 认不出会拆成 3 个字符。本项目自己解析转义序列，
不依赖 terminfo，已覆盖方向键/Home/End/PgUp/PgDn/Delete 共 14 种。

---

## 八、可逆性实测

全部算法在 4 种尺寸（含奇数、非正方形）上做 PNG 无损往返：`maxdiff = 0`。

```bash
python3 tests/test_engines.py    # 后端协议 + 可逆性 + 错误处理
python3 tests/test_launcher.py   # 发现 + 参数校验 + 批量 + 进度
python3 tests/test_e2e.py        # 真实图片完整链路
python3 tests/test_input.py      # 输入框行为
```

**JPEG 输出有损失**：实测随机噪声图 JPEG 4:4:4 往返 PSNR 约 32.8 dB。
要无损存档必须用 PNG。

---

## 九、文件结构

```
mixbox/
├── mixbox              启动入口（符号链接到 launcher/cli.py）
├── launcher/
│   ├── cli.py          入口与 --list / --selftest
│   ├── app.py          主流程编排
│   ├── registry.py     后端发现（--describe 探测）
│   ├── panel.py        参数面板（由后端声明驱动）
│   ├── batch.py        批量处理与进度条
│   ├── executor.py     后端调用协议
│   ├── ui.py           基础控件
│   └── browser.py      文件浏览器
├── engines/
│   ├── common.py       后端公共库（图片 IO、置换、协议框架）
│   ├── tomato.py
│   ├── arnold.py
│   ├── picencrypt.py
│   └── logistic.py
└── tests/
```

---

## 十、已知限制

1. **block 子类型改变尺寸**：不足整块会补齐画布，还原时黑边保留。
2. **Logistic 跨平台**：依赖浮点运算一致性，同设备内往返已验证无损。
3. **进度条按张计数**：单张大图内部无进度反馈。
4. **无并发**：单线程逐张处理，中断时已完成文件都完整。
5. **持久会话未启用**：`executor.py` 里实现了 `EngineSession`，但当前后端是
   「读一次 stdin 就退出」的形态，所以默认走一次性进程。要启用持久化需后端支持循环读。

---

## 许可证

Apache License 2.0，见 [LICENSE](LICENSE)。
