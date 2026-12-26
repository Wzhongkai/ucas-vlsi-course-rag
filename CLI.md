# 用 Codex CLI 或 agy CLI 解答 VLSI 题目

## 在网页中使用

1. 用运行知识库的同一个系统账户登录所需的命令行工具。Codex 使用 `codex login`，Antigravity 使用 `agy login`。每次只需选其中一个作为首选。
2. 打开[模型设置](http://127.0.0.1:18727/settings)，选择 **在线优先**，再从 **首选 CLI** 选择 Codex CLI 或 Antigravity CLI (agy)。初次安装或旧配置升级时，首选 CLI 默认关闭。
3. 点 **检查登录** 可确认登录状态。**读取模型列表** 从当前安装的 CLI 获取可见的型号。可以在模型框里挑选、直接填写模型 ID，或留空让 CLI 选择默认型号。可见型号仍以账号实际权限为准。
4. 可选 **思考强度**。如果 agy 的型号已带 `-low`、`-medium`、`-high`、`-xhigh` 或 `-max`，新档位会替换型号后缀。选择“跟随 CLI”保留原型号。
5. **测试连接** 仅向所选 CLI 发送一次“只回复 OK”。会使用少量账号额度。读取设置、保存设置和预览资料都不会发起解答请求。
6. 点 **保存并返回**。首页输入题干或附图，点一次 **检索**。模型配置随浏览器和本机端口保存，两个 CLI 各自记住型号和思考强度。

## 选择顺序

| 场景 | 实际处理 |
| --- | --- |
| 已选择首选 CLI | 先使用这一个 CLI，失败后尝试已启用并已配置的在线 API，再尝试本机备用模型 |
| 关闭“CLI 失败时尝试下方在线 API” | 跳过在线 API，CLI 失败后直接尝试本机备用 |
| 关闭首选 CLI | 沿用在线 API 和本机备用设置 |
| 仅用本机、浏览器检测到离线 | 跳过两种 CLI 和所有在线 API |
| 带图题仅用本机 | 整道带图题在本机处理，原图和提取的文字都不发往在线服务 |
| 没有可用模型 | 已有的计算结果、条件冲突提示和本机检索资料仍可用 |

每道新题重新尝试首选服务。CLI 成功时不会消耗备用 API 的一次性密钥。浏览器只保存型号、档位、选择策略等非敏感设置。CLI 登录凭证由各自客户端管理，知识库不会要求粘贴登录令牌。

## 图像与计算

- Codex 路径可附原始 PNG 或 JPEG。服务尽量先在本机提取题干、连接和标注，再把图与检索依据交给 CLI。缺少本机视觉组件时可能先在线转录再生成答案，同一道题可能调用两次。所选型号需支持图片。
- agy 适配器使用文字协议。它接收本机 OCR、可识别的电路拓扑和相关资料。需要读图而缺少关键图示时，交给获准读图的备用模型。未配置可用读图模型时，请切换 Codex 或配置本机视觉模型。
- 单次处理一张不超过 3 MiB 的题图。浏览器会在提交前缩放。请核对识别出的负号、上标、栅泡、交叉线和使能极性。
- 程序先做本地检索、条件检查、公式绑定和计算，再由模型撰写答案。已经校验的综合题按程序数值排版，模型补充思路。矛盾条件会先提示核对。
- 在线解答会提交相应题目和相关摘录。CLI 在临时工作目录中运行，知识库通过标准输入传递内容，不在命令行参数中拼接题目。客户端自身的联网、日志及会话记录由其配置和服务策略决定。

## 从本机程序调用

服务只监听回环地址。默认地址为 `http://127.0.0.1:18727`。JSON POST 请求使用 `Content-Type: application/json`。

| 方法 | 路径 | 用途 |
| --- | --- | --- |
| GET | `/api/settings` | `cli` 字段提供可用的 CLI、检测结果、思考档位和读图方式 |
| POST | `/api/cli/status` | 传 `{"provider":"codex"}` 或 `{"provider":"agy"}`，只返回登录状态 |
| POST | `/api/cli/models` | 同上，返回模型 ID 和可选思考强度 |
| POST | `/api/cli/test` | 传 `{"provider":"codex","allow_cloud":true}`，可附 `model`、`thinking`，测试内容固定 |
| POST | `/api/answer` | 检索并生成解答，使用下方 JSON 格式 |
| POST | `/api/pipeline` | 只执行本机预处理、检索与复算，不调用 CLI 生成正文 |

也可以使用 `/api/codex/{status,models,test}` 和 `/api/antigravity/{status,models,test}`。后者接受 `/api/agy/` 别名。测试请求仍需显式允许在线调用。

### 最小文字请求

```json
{
  "q": "一阶 RC 充电从 20% 到 80% 需要多少个时间常数？",
  "provider": "codex",
  "pipeline": true,
  "allow_cloud": true,
  "use_4b": false
}
```

将 `provider` 改成 `antigravity` 或 `agy` 即可切换。可选 `model` 和 `thinking`。提交题图时，在同一请求中加入 `"images":["纯 Base64 图片数据"]` 和 `"allow_cloud_image":true`，图片不带 data URL 前缀。

### 启用两级备用的文字请求

```json
{
  "q": "为什么降低频率不能修复保持时间违例？",
  "provider": "agy",
  "allow_cloud": true,
  "api_fallback": {"provider":"deepseek","model":"deepseek-flash","thinking":"off"},
  "fallback": {"provider":"ollama","model":"已安装的本机模型名"}
}
```

备用在线 API 使用已有环境变量或本机已保存的密钥。也可在同一网页会话中通过备用对象里的 `use_temporary` 使用临时密钥。不要把密钥、可执行文件路径或任意命令写进 CLI 请求。

返回值中 `answer` 是 Markdown 正文，`provider` 为实际作答方，`generated` 表示模型是否生成了正文，`references` 与 `calculations` 提供依据。回退时检查 `fallback_from` 和可选的 `fallback_chain`。图片输入方式见 `image_mode`。

## 常见问题

- **未检测到命令**　确认终端里能运行 `codex --version` 或 `agy --version`，然后重启知识库。可在启动知识库前设置 `CODEX_CLI_PATH`、`AGY_CLI_PATH` 或 `ANTIGRAVITY_CLI_PATH`。使用绝对路径，Windows 指向原生 exe 文件。标准 npm 安装的 Codex 也可通过 Node 启动。
- **登录成功但调用失败**　检查网络、模型权限和额度，清空型号再试。检查登录与读取列表都不能替代一次实际连通性测试。Codex 新版执行时会隔离用户项目配置，建议选择 CLI 返回的完整型号。
- **只出现本机资料**　核对浏览器是否离线、是否启用了仅本机模式，以及备用模型是否可用。只看题号时需有本机完整作业库。
- **发布源码**　只使用单独的源码目录。私人知识库目录、轻量版压缩包、课件、作业 PDF、SQLite、密钥和登录文件都应留在本机。
