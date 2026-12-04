# mixbox — image mix toolbox

多算法图片混淆/还原**启动器**。终端界面（TUI），敲入 `mixbox` 就能用。

中文可称「混图盒子」或「图混工具箱」。**v0.3.0**

---

## 一、安装与依赖

### 依赖清单

| 依赖 | 版本 | 用途 |
|---|---|---|
| Python | **>= 3.9** | 内置泛型注解（`list[int]`）；3.9 以下会 SyntaxError |
| Pillow | >= 9.0.0 | 图片解码/编码 |
| numpy | >= 1.20.0 | 像素置换（fancy indexing）|
| curses | 标准库 | TUI。Linux / macOS / Termux 自带 |

除了以上三个，**其余全部是 Python 标准库**（`json` / `hashlib` / `subprocess` /
`pathlib` / `queue` / `tempfile` / `unicodedata` …）。启动器本身不需要 Pillow 和 numpy，
它们是算法后端需要的——而因为后端就在本仓库里，所以算运行时依赖。

### 安装方式

**方式一：包管理器（推荐，Termux / Debian）**

```bash
# Termux (Android)
pkg install python python-pillow python-numpy

# Debian / Ubuntu
sudo apt install python3-pil python3-numpy
```

**方式二：pip**

```bash
python3 -m pip install -r requirements.txt
```

**方式三：作为包安装（同时提供 `mixbox` 命令）**

```bash
python3 -m pip install .
```

依赖声明在两处，内容一致：

- `pyproject.toml` — 现代标准（PEP 621），带 `requires-python` 与 `mixbox` 入口点
- `requirements.txt` — 给不用 PEP 517 的环境，带注释说明每个包用在哪

### 装完先自检

```bash
./mixbox --doctor
```

输出示例：

```
mixbox 环境自检
==================================================================
[OK  ] Python       3.14.10                需要 >=3.9
[OK  ] Pillow       13.0.0                 需要 >=9.0.0
[OK  ] numpy        2.5.5                  需要 >=1.20.0
[OK  ] curses       可用                     需要 标准库
[OK  ] 交互终端         是                      需要 tty
[OK  ] 算法后端         4 个可用                  需要 >=1
==================================================================
全部通过。
```

**为什么需要这个命令**：缺依赖时后端 `--describe` 会失败，界面会**静默少显示算法**，
看起来就像“这个工具只支持小番茄”。详见第八节。

启动 TUI 时也会自动检查这四个硬依赖，缺了直接拦下并告诉你要装什么，
不会让你对着一个残缺的算法列表困惑。

---

## 二、定位

mixbox 不绑定单一算法，也不绑定单一编程语言。它是一个启动器：

```
mixbox → 选混淆/解混淆 → 选算法 → 该算法的参数面板 → 选文件 → 执行
```

每个算法是一个**独立可执行程序**（后端），通过统一 JSON 协议与启动器通信。
后端可以用 Python / Rust / Go / Node.js 任意语言写，启动器不关心。

---

## 三、快速开始

```bash
./mixbox               # 进入 TUI
./mixbox --doctor      # 环境自检（依赖 / 终端 / 后端）
./mixbox --list        # 列出算法与参数
./mixbox --selftest    # 自检：验证每个后端可往返
./mixbox -v            # 版本
```

安装为全局命令：

```bash
export PATH="$PWD:$PATH"     # 直接用仓库里的 ./mixbox
# 或者
python3 -m pip install .     # 安装后可直接敲 mixbox
```

---

## 四、算法清单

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

## 五、算法细节

### 5.1 小番茄 / Hilbert 曲线

```
offset = round((sqrt(5)-1)/2 x 宽 x 高 x key)
```

Gilbert 空间填充曲线把 w×h 串成一维路径，再沿路径循环移位。

**key 是乘进 offset 的**，来自 PicEncrypt 原版：

```java
offset = (int) Math.round((Math.sqrt(5) - 1) / 2 * pixelCount * key);
```

所以 `key=1.0` 就是标准算法。

### 5.2 Arnold 猫脸变换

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

### 5.3 PicEncrypt 系列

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

### 5.4 Logistic 混沌置乱

```
x <- mu*x*(1-x)      mu 常用 3.57 ~ 4.0
```

混沌序列本身不是置换，而是伪随机序列发生器：生成 n 个值后按大小排序，
取排序后的原下标作为置换索引，对全图重排。

还原必须用完全相同的 x0/mu/skip，差一点就完全解不出。

---

## 六、后端协议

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

## 七、新增一个算法

1. 在 `engines/` 放一个可执行脚本（任意语言）
2. 支持 `--describe` 输出能力描述
3. 从 stdin 读请求、往 stdout 写响应

不用改启动器任何代码，`registry.py` 会自动发现它。

自定义后端目录：

```bash
export MIXBOX_ENGINES=/path/to/my/engines
```

---

## 八、只看到一个算法？先跑 --doctor

这是最容易被误判的一点：**缺 Pillow 或 numpy 时，只有能跑的后端会出现在列表里。**

原因：启动器通过 `--describe` 探测后端。后端启动时会 `import numpy`，
import 失败 → 进程退出 → `--describe` 失败 → 启动器把它列为“加载失败”，不显示。
所以**列表缺项不等于功能不支持**。

| 场景 | 现象 | 处理 |
|---|---|---|
| 从旧版本升级 | 旧版只有一个后端，看着正常 | 见下方「版本区分」 |
| 缺 Pillow / numpy | 只显示能 import 成功的后端 | `./mixbox --doctor` 看哪个 FAIL |

### 版本区分

早期版本（v0.2.0）架构不同：它**不内置后端**，只扫描磁盘上的 `mixbox.json`
发现外部工具。当时仓库里只有 `xfqtphx`，所以列表里只有小番茄——那是那版的正常表现。

v0.3.0 起改为内置 `engines/` 目录，4 个算法随仓库一起走。

确认自己跑的是哪一版：

```bash
./mixbox -v        # v0.3.0 = 新版（4 个算法）
                   # v0.2.0 = 旧版（只有外部工具）
```

查看后端为什么没加载：

```bash
./mixbox --list     # 末尾会打印「后端加载失败」及原因
```

---

## 九、TUI 操作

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
不依赖 terminfo，已覆盖方向键 / Home / End / PgUp / PgDn / Delete 共 14 种。

---

## 十、可逆性实测

全部算法在 4 种尺寸（含奇数、非正方形）上做 PNG 无损往返：`maxdiff = 0`。

```bash
python3 tests/test_engines.py    # 后端协议 + 可逆性 + 错误处理
python3 tests/test_launcher.py   # 发现 + 参数校验 + 批量 + 进度
python3 tests/test_e2e.py        # 真实图片完整链路
python3 tests/test_input.py      # 输入框行为
python3 tests/test_doctor.py     # 环境自检
```

**JPEG 输出有损失**：实测随机噪声图 JPEG 4:4:4 往返 PSNR 约 32.8 dB。
要无损存档必须用 PNG。

---

## 十一、文件结构

```
mixbox/
├── pyproject.toml      依赖声明（PEP 621）+ mixbox 入口点
├── requirements.txt    依赖声明（pip 直装）
├── mixbox              启动入口
├── launcher/
│   ├── cli.py          入口，--doctor / --list / --selftest
│   ├── doctor.py       环境自检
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

## 十二、已知限制

1. **block 子类型改变尺寸**：不足整块会补齐画布，还原时黑边保留。
2. **Logistic 跨平台**：依赖浮点运算一致性，同设备内往返已验证无损。
3. **进度条按张计数**：单张大图内部无进度反馈。
4. **无并发**：单线程逐张处理，中断时已完成文件都完整。
5. **持久会话未启用**：`executor.py` 里实现了 `EngineSession`，但当前后端是
   「读一次 stdin 就退出」的形态，所以默认走一次性进程。
6. **未适配 Windows**：依赖标准库 `curses`，Windows 需要 `windows-curses`，未测试。

---

## 许可证

Apache License 2.0，见 [LICENSE](LICENSE)。
