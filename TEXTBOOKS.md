# 在本机导入 PDF 教材

首次执行 `python run.py --prepare` 已经还原随仓库提供的三本教材。下面的步骤用于自建书单。导入时只用本机程序，不要求安装聊天模型或 Qwen3-VL。请使用有权使用的 PDF。自己创建的教材库包含整本 PDF，注意保护个人资料。

## 首次导入

在独立目录用 `python run.py --prepare --notes-only` 准备好检索模型后运行。可以一次指定多本 PDF，也可以指定文件夹，程序只读取该层的 PDF。扫描页比较慢，已处理的页面会保存进度。中断后再次运行相同命令即可。

~~~sh
python import_textbooks.py "imports"
~~~

在 Windows 便携包内，把命令开头的 python 换成 .\runtime\python.exe 即可。安装依赖后也可把存放教材的文件夹拖到“导入教材.cmd”上。请把导入文件放在 imports 或项目目录以外。

导入成功后重启该目录的服务。首页可选“参考教材”或指定书名。按“检索”后，左栏展示匹配资料，右侧的解题依据能打开原页、翻页、放大和展开提取文字。默认混合检索会优先保留课程方法，教材为概念题提供补充来源。若想仅查一本书的内容，先点该书，再输入问题。可输入以下形式。

| 输入 | 结果 |
| --- | --- |
| 教材 时钟偏斜 | 用中文查找中英文教材中的相关内容 |
| 选中一本书后输入 PDF P25 | 打开 PDF 的第 25 页 |
| 选中一本书后输入 书页12 | 根据页码差定位书内第 12 页。无法推断页码差时请使用 PDF 页码 |
| 指定书名或别名，后接检索词 | 在指定教材中找知识点 |

## 给教材设置别名

可用 UTF-8 编码的本地清单，例如 imports/textbooks.local.json。路径相对于清单本身。下方为虚构示例，不指向任何附带的教材。

~~~json
[
  {
    "path": "digital-logic.pdf",
    "title": "数字逻辑参考书",
    "author": "Example Author",
    "aliases": ["逻辑参考书"],
    "offset": 8,
    "mode": "auto"
  }
]
~~~

~~~sh
python import_textbooks.py --manifest "imports/textbooks.local.json"
~~~

只有 path 必填。offset 是 PDF 页码减去书内阿拉伯数字页码，默认从页眉页脚估算。前言、附录、合订书或漏扫页会造成偏差，以 PDF 原页为准。有书签时自动使用目录。也可以给没有书签的 PDF 指定 outline 数组，元素格式为 [层级, "章节标题", PDF页码]。章节和页码从 1 开始。默认书名取文件名，不自动上传任何书目信息。

## 重建和清理

- 更新书单时，请先停止服务。使用完整书单运行原命令并加 --replace，旧教材库会在新库校验通过后整体替换。课件、作业、个人设置和密钥保持不变。
- data/textbooks.sqlite3 保存原 PDF、逐页文字、目录、分段、向量和全文索引。导入成功后可断开原文件所在磁盘。只要使用相同的检索模型，就可以把这一个数据库放到另一份知识库的 data 目录。停服后把它移出即可移除教材。
- data/book_cache 是可删除的本机中间缓存，保留可加快重建。切换 OCR 数据版本时可用 --cache 指定新目录。请勿将清单、缓存、教材库或原书提交到公开仓库。
- 本机检索和本机模型可离线运行。选择在线 API 或 CLI 作答时，题目和命中的短摘录可能作为模型上下文提交。整本 PDF 不会随请求上传。需要保密时请在设置中选“仅用本机”并关闭外部 CLI。
- 文字识别可能漏掉根号、反号、上下标、表格和图中接线。查看教材条目时优先核对原页。书中例题数值不会直接写入题目计算参数。

## 扫描页选项

默认先提取文字层，文字稀少的页调用本机 RapidOCR。--mode native 仅用文字层，--mode force 逐页使用 RapidOCR。可用 --workers 2 --threads 2 调整进程数与单进程线程数。内存不足时将两项都设为 1。

可选的 --mode zh 和 --mode eng 通过 PyMuPDF 调用本机 Tesseract 识别扫描页。需要用 --tessdata 指向含 eng.traineddata 的语言数据目录，中文模式还需要 chi_sim.traineddata。可使用 [Tesseract 的语言数据](https://github.com/tesseract-ocr/tessdata_fast)。导入程序不会联网下载语言数据。

要求 Python 3.11 或更高版本，SQLite 需要支持 FTS5。项目测试使用 Python 3.12。
