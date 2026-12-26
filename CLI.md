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

- 贴图时仅调用本机 POST /api/ocr，输入为含一张 Base64 图片的 images 数组。返回 editable（可编辑题面）、raw（OCR 原文）、lines（位置与置信度）、diagram（元件和连接）和 review（待核对项）。识别阶段不调用在线模型。
- 点检索才提交原图。Codex 使用 --image，agy 使用 [ACP 图片内容块](https://agentclientprotocol.com/protocol/content)。agy 若未声明图片能力、只读计划模式不可用或请求失败，按设置尝试备用服务。禁用云端图片后，原图和文字均保留在本机。
- 浏览器完整保留单张 3 MiB 以内、单边不超过 2400 像素且总像素不超过 450 万的 PNG 或 JPEG。较大图片会先缩放或转码，WebP 会转码，状态栏会标注。请核对反相横线、栅泡、交点与单位。
- 向 POST /api/answer 提交 pipeline=true、images、当前 q 和 image_input。未修改的填入结果用 prefilled，人工修改后用 edited。后端按当前文字重新解析，不附加旧识别值。启用在线读图需同时传 allow_cloud=true 和 allow_cloud_image=true。在线模型收到原图与当前题面，直接作答。没有在线服务时，本地 4B 只接收文字与连接，计算器执行公式。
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
