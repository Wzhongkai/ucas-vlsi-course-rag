# UCAS 超大规模集成电路 · 课程知识库

这是一份面向中国科学院大学（UCAS）《超大规模集成电路》课程的个人复习项目。输入一道题，点 **检索**，就能在同一页查看解答、公式代入和相关笔记。换掉题目中的参数或改问另一个量，程序会按新条件重新计算。

[快速启动](#快速启动) · [解题示例](docs/examples.md) · [接入 Codex 和 agy](CLI.md) · [运行检查](#运行检查) · [MIT 许可](LICENSE)

![公开笔记版的一阶 RC 题。左侧列出相关资料，右侧展示从符号公式到数值答案的步骤](docs/rc-example.jpg)

## 可以做什么

| 输入 | 工具会做什么 |
| --- | --- |
| “保持时间违例为什么不能靠降频解决？” | 用关键词与 512 维 BGE 向量查找相关方法，接入模型后结合资料生成解释 |
| “已知四级反相器链延时，求末端负载的动态功耗。” | 从功耗反推所需的负载电容，再根据延时求扇出，逐步写出公式和单位 |
| `Y=!(A+B&C)` | 绘制互补 CMOS 上拉和下拉网络，枚举输入验证逻辑等价性 |
| 题目截图或电路图 | 在可用的读图路径上提取文字、标注和连线，再检索与计算 |
| 带选项的计算题 | 先根据题干计算，再按原单位匹配选项。条件冲突或结果不唯一时提示核对 |

公开笔记版包含 **143 条专题推导、62 道例题、67 条补充推理**。67 条公式可按 **252 个方向** 正算或反求。检索与计算可独立在本机运行。网页支持 Markdown、LaTeX、SVG 电路图和真值表。

## 快速启动

推荐 Python 3.12。已在 Windows x64 和 Python 3.12 上运行验证。先克隆仓库，也可以从 GitHub 下载 ZIP 并进入解压后的目录。

```sh
git clone https://github.com/Wzhongkai/ucas-vlsi-course-rag.git
cd ucas-vlsi-course-rag
```

### Windows PowerShell

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe run.py --prepare
.\.venv\Scripts\python.exe run.py --open
```

### macOS 和 Linux

```sh
python3.12 -m venv .venv
.venv/bin/python -m pip install -r requirements.txt
.venv/bin/python run.py --prepare
.venv/bin/python run.py --open
```

第一次执行 `--prepare` 时，程序下载固定版本的 [BGE 检索模型和分词器](https://huggingface.co/Xenova/bge-small-zh-v1.5/tree/75c43b069aac4d136ba6bc1122f995fedcfd2781)，共约 95 MB。校验 SHA-256 后，用 [自编笔记](notes/) 建立本地向量库。这个步骤不下载大语言模型。

以后只需执行最后一条启动命令。打开 [http://127.0.0.1:18727](http://127.0.0.1:18727/)，服务运行时请保留终端窗口。如需指定其他端口，可在命令末尾加 `--port 18737`。

以下示例中的 `python` 指安装好依赖的虚拟环境解释器。

## 试一道题

> 一阶 RC 充电，R = 2 kΩ，C = 5 fF。从 20% 上升至 80% 需要多长时间？

先算出时间常数 $\tau=RC=10\,\mathrm{ps}$。对一阶充电响应，两个电平之间的时间为

$$
\Delta t=\tau\ln\frac{1-0.2}{1-0.8}=10\ln 4\,\mathrm{ps}\approx13.86294\,\mathrm{ps}.
$$

把电阻改成 4 kΩ，时间会翻倍。还可以试试 [从总延时反求功耗、反向求延时、绘制静态 CMOS 和多米诺逻辑电路](docs/examples.md)。

## 模型与图片

在[模型设置](http://127.0.0.1:18727/settings)中选择回答方式。首页始终使用同一个 **检索** 按钮。

- **Codex CLI / Antigravity CLI（agy）**　在本机完成 `codex login` 或 `agy login`，选择首选 CLI。可检查登录、读取型号、设置思考强度。两套 CLI 各自保存偏好，每题只使用一个首选 CLI。
- **在线 API**　支持 DeepSeek、OpenAI 和 Anthropic。CLI 关闭时可直接使用 API。CLI 启用后可设置失败时是否尝试 API。
- **本机处理**　断网时跳过在线服务。可连接本机 Ollama 或兼容接口。没有生成模型时仍可检索、计算和画图。
- **带图题**　Codex 支持附原图。agy 使用本机 OCR 和图中连接信息。带图题可单独设为仅用本机。请核对识别出的极性、反相标记、上下标和单位。

CLI 默认关闭。选择在线服务后，相应题目和检索摘录会交给所选服务。需要完全离线时请选 **仅用本机**。HTTP 请求格式、备用顺序及图片处理详见 [CLI 接入说明](CLI.md)。

## 使用自己的资料

公开仓库不含课程原始 PDF、作业原卷、教师答案、私有数据库、账号凭据和模型权重。公开笔记版请直接输入题干。下面两种方式都可以离线完成准备，任选其一即可。

| 已有文件 | 操作 |
| --- | --- |
| 匹配版本的 BGE 模型和分词器 | `python run.py --encoder-from "本机的 model 目录"` |
| 授权使用的 VLSI 知识库完整版 | `python run.py --import-local "已解压的 VLSI知识库 目录"` |

导入前请关闭当前目录中的服务。导入器只读取三个课程数据库和两个检索模型文件，不复制密钥。目标目录中已有私人库时会停止，避免误覆盖。Windows 上可使用当前用户的 DPAPI 加密保存在线 API 密钥，其他系统可用环境变量或临时密钥。

## 运行检查

先完成建库。下列检查使用模拟的模型响应和本地计算，不消耗在线账号额度。

```sh
python tests/test_cli_bridge.py
python tests/test_cli_routes.py
python tests/review_suite.py --recursive --report data/review_results.json
```

96 道回归题覆盖确定性计算、表达式画图、选项匹配、条件不足和多步反求。结果反映的是这些已测用例的程序行为，不能直接推算模型答新题的正确率。

已安装 Node.js 时，可附加运行网页测试。

```sh
node tests/test_cli_profile.js
node tests/test_image_routes.js
node tests/test_markdown.js
node tests/test_circuit.js
```

## 项目结构

| 位置 | 内容 |
| --- | --- |
| [run.py](run.py) | 环境准备、模型校验、索引构建与服务启动 |
| [notes](notes/) | 自编知识卡、术语和解题方法 |
| [pipeline.py](src/pipeline.py) | 题面整理、混合检索、计算与答案编排 |
| [backsolve.py](src/backsolve.py) 和 [compound.py](src/compound.py) | 公式反求、参数依赖与综合题求解 |
| [cli_bridge.py](src/cli_bridge.py) 和 [cli_routes.py](src/cli_routes.py) | 两套 CLI 协议与失败回退 |
| [web](web/) | 检索页面、设置、公式排版和电路绘制 |
| [tests](tests/) | 离线练习和自动化检查 |

## 许可与说明

本项目采用 [MIT 许可](LICENSE)，是个人学习项目。课程资料及第三方模型的使用范围由各自权利方的授权决定。网页使用的 KaTeX 许可见 [web/math/LICENSE](web/math/LICENSE)，markdown-it 的许可保留在 [web/viewer.js](web/viewer.js) 中。
