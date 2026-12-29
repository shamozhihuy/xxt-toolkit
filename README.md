# xxt-toolkit · 学习通题库导出工具

在 [notnotype/xxt](https://github.com/notnotype/xxt) 的基础上扩展而来的**交互式**学习通（超星）题库导出工具：
**选课程 → 选类型（章节测验 / 作业 / 考试）→ 选具体哪一项**，自动把该项历次重做的作答记录全部抓下来，
按「题干 + 选项」合并去重后，导出 Word / JSON / TXT / Excel。

> 仅用于整理**本人账号**下已完成的作业与测验，方便期末复习。请遵守所在学校与平台的规定，不要用于作弊或他人账号。

---

## 目录

- [功能特性](#功能特性)
- [环境要求](#环境要求)
- [安装](#安装)
- [快速开始](#快速开始)
- [菜单说明](#菜单说明)
- [命令行参数](#命令行参数)
- [汇总去重工具](#汇总去重工具)
- [单链接导出工具](#单链接导出工具)
- [导出文件与 JSON 字段](#导出文件与-json-字段)
- [去重规则](#去重规则)
- [常见问题](#常见问题)
- [项目结构](#项目结构)
- [致谢](#致谢)
- [许可](#许可)

---

## 功能特性

- **交互式三层菜单**：课程 → 内容类型（章节测验 / 作业 / 考试）→ 具体项。
  - 支持课程序号、`1,3`、`1-3`、`a`（全部）、`q`（退出）；
  - 具体项支持序号、范围、`a`（本类全部），也可以直接输入**标题关键字**（如 `期末`）。
- **多次作答全抓**：同一份作业/测验重做过多次时，会读作答记录列表（第 1…N 次）并逐次读取作答详情，
  全部合并进同一份题库——适合「期末复习」这类可以反复做的题。
- **自动去重**：题干归一化（去空白、全半角标点统一、去开头题号）+ 选项集合相同 → 同一题；
  缺的答案 / 选项 / 题型 / 解析互相补齐；同题干但选项不同视为不同卷面版本，各自保留，避免答案错配。
- **独立汇总去重**：`xxt_dedupe.py` 可以把输出目录里历次导出的多份 JSON 合并成一份总题库。
- **多版式兼容**：新版/旧版作业答案页（`mooc2/work/view`）、章节测验回顾页、作答详情页（`record-detail`）、
  手机端自测页（`Py-mian1`）。
- **导出格式**：`docx`（带正确答案、解析、配图）、`json`、`txt`、`xlsx`，以及 `qbank`。
- **只读**：全程只发 GET 请求，不会提交答案，也不会改动你的作业。

## 环境要求

- Python **3.10 及以上**（Windows / macOS / Linux 均可）
- 能访问 `mooc1.chaoxing.com`、`mooc2-ans.chaoxing.com`、`stat2-ans.chaoxing.com`
- 依赖见 `requirements.txt`：`requests`、`lxml`、`loguru`、`pycryptodome`、`openpyxl`、`python-docx`、`Pillow`

## 安装

```bash
git clone https://github.com/shamozhihuy/xxt-toolkit
cd xxt-toolkit
python -m pip install -r requirements.txt
```

> Windows 上如果 `python` 不可用，把命令里的 `python` 换成 `py`。
> macOS / Linux 一般用 `python3` 和 `pip3`。

## 快速开始

### Windows（cmd）

```bat
cd /d D:\path\to\xxt-toolkit
run_xxt_menu.bat
```

也可以直接：

```bat
python xxt_menu.py
```

> 如果 `run_xxt_menu.bat` 提示找不到 `python`，把命令里的 `python` 换成 `py`（即 `py xxt_menu.py`）再试。

### macOS / Linux

```bash
cd /path/to/xxt-toolkit
sh run_menu.sh
# 或
python3 xxt_menu.py
```

首次运行会提示输入**学习通手机号**和**密码**（密码输入时不回显），登录态保存在项目目录的 `.xxt_session.json`，
之后直接复用。登录态过期或想换账号时，加 `--relogin`。

## 菜单说明

```
===== 我的课程 =====
  [1] 高等数学（…）  (1234789:123456789)
  ...
  [9] 示例课程（一班）  (123456789:987654321)
输入课程序号（1,3 或 1-3；a=全部；q=退出）: 9

===== 课程：示例课程 =====
  [1] 章节测验
  [2] 作业
  [3] 考试（仅最新一次）
  [4] 汇总去重（把输出目录里的 JSON 导出合并成一份总题库）
  [b] 返回课程列表    [q] 退出
请选择要爬取的内容类型: 2

----- 作业（共 12 项）-----
  [1] 期末理论复习题  [已完成]
  [2] 活动目录服务的概念  [已完成]
  ...
输入序号（1,3 或 1-3；a=本类全部；也可输入标题关键字）: 期末

>>> 正在爬取：期末理论复习题
  · 作答记录：共 3 次（第 1~3 次），逐一读取 …
      第 1 次：40 题
      第 2 次：38 题
      第 3 次：40 题
  ✓ 合并 4 份作答，去重 90 题，最终 92 题
作业 92 题
共读取 92 题，Word 收录 92 道带答案的题。
输出文件：…\out\期末理论复习题(12345678)-latest.docx
```


| 输入                   | 含义                                                       |
| ---------------------- | ---------------------------------------------------------- |
| `1`、`1,3`、`1-3`      | 按序号选择（可多选、可范围）                               |
| `a`                    | 本层全部（课程层 = 全部课程；类型层 = 本类全部项目）       |
| 标题关键字（如`期末`） | 只匹配标题包含该关键字的项目                               |
| `b`                    | 返回上一层菜单                                             |
| `q`                    | 退出程序                                                   |
| `4`（类型菜单）        | 执行「汇总去重」，把输出目录里的 JSON 导出合并成一份总题库 |

爬取时依次做四件事：

1. 打开该项的作答页（`work/view`、章节测验回顾页或考试回顾页）；
2. 查作答记录（`mooc-ans/work/record-list`），拿到「第 1…N 次」的作答序号；
3. 逐次读作答详情（`mooc-ans/work/record-detail`）；
4. 把每次的题目按「题干 + 选项」合并去重，导出到 `out/`。

## 命令行参数

### `xxt_menu.py`（交互菜单）

```bash
python xxt_menu.py [--format ...] [--output-dir DIR] [--relogin]
```


| 参数                          | 说明                                                               |
| ----------------------------- | ------------------------------------------------------------------ |
| `--format docx json txt xlsx` | 导出格式，可选`docx`、`json`、`txt`、`xlsx`、`qbank`，默认四种全出 |
| `--output-dir DIR`            | 输出目录，默认`out/`                                               |
| `--relogin`                   | 忽略本地登录态，重新登录                                           |
| `-h` / `--help`               | 查看帮助                                                           |

### 其他入口脚本


| 系统          | 菜单               | 汇总去重             | 单链接导出                     |
| ------------- | ------------------ | -------------------- | ------------------------------ |
| Windows       | `run_xxt_menu.bat` | `run_xxt_dedupe.bat` | `run_xxt_work.bat --url "..."` |
| macOS / Linux | `sh run_menu.sh`   | `sh run_dedupe.sh`   | `sh run_work.sh --url "..."`   |

## 汇总去重工具

把输出目录里历次导出的多份 JSON（例如不同作业、不同学期、不同次运行）合并成一份总题库：

```bash
python xxt_dedupe.py
# 或 Windows: run_xxt_dedupe.bat
```

默认扫描 `out\*.json`（自动跳过 `*.qbank.json` 和以前生成的汇总文件），
输出 `out\题库汇总(merged)-latest.docx / .json / .txt / .xlsx`，并打印：

```text
读入文件：
  out\期末理论复习题(12345678)-latest.json（40 条）
  out\随堂测试1(56016793)-latest.json（5 条）
读入 45 条 → 去重后 42 题（合并掉 3 条重复）
```

参数：


| 参数                          | 说明                             |
| ----------------------------- | -------------------------------- |
| `--input-dir DIR`             | 默认扫描目录，默认`out`          |
| `--files a.json b.json`       | 只合并指定的文件（也可以给目录） |
| `--title 总题库`              | 输出文件名前缀，默认`题库汇总`   |
| `--output-dir DIR`            | 输出目录，默认`out`              |
| `--format docx json txt xlsx` | 导出格式                         |

菜单里的 **`[4] 汇总去重`** 等价于执行一次 `xxt_dedupe.py`。

## 单链接导出工具

手里已经有一条 `work/view` 链接时，可以只导出这一页（不抓历次作答）：

```bash
python xxt_work.py --url "https://mooc1.chaoxing.com/mooc-ans/mooc2/work/view?courseId=...&classId=...&cpi=...&workId=...&answerId=...&enc=..."
python xxt_work.py --url "..." --title 期末复习题 --format docx json
```

> 链接里的 `enc`、`answerId` 是动态的，过期会打不开；过期时在浏览器里重新打开该作业，复制地址栏最新链接。
> 想要**自动合并多次作答**，请用 `xxt_menu.py` 的菜单方式。

参数：`--url`（必填）、`--title`、`--format`、`--output-dir`、`--relogin`。

## 导出文件与 JSON 字段

`out/` 目录下，每个项目一组文件（`<标题>(<workId>)` 为文件名前缀）：


| 文件                 | 内容                                  |
| -------------------- | ------------------------------------- |
| `<前缀>-latest.docx` | 复习题库 Word：带正确答案、解析、配图 |
| `<前缀>-latest.json` | 全部题目记录（最全）                  |
| `<前缀>-latest.txt`  | 纯文本版                              |
| `<前缀>-latest.xlsx` | Excel 表格（选项分列）                |
| `<前缀>-<时间>.xxx`  | 同一内容的带时间戳留档副本            |

JSON 每条记录的字段：


| 字段            | 说明                                                                                                                        |
| --------------- | --------------------------------------------------------------------------------------------------------------------------- |
| `number`        | 题号（导出时重新顺序编号）                                                                                                  |
| `question`      | 题干                                                                                                                        |
| `options`       | 选项，如`{"A": "…", "B": "…"}`；非选择题为 `{}`                                                                           |
| `answer`        | 正确答案（字母或文字，如`BC`、`对`）                                                                                        |
| `status`        | `parsed` 已取到答案 / `missing_answer` 页面未公布答案 / `invalid_answer` 答案与选项对不上 / `incomplete_content` 内容不完整 |
| `category`      | 来源标题（如`期末理论复习题`）                                                                                              |
| `question_type` | `single` / `multiple` / `judgment` / `fill` / `big`                                                                         |
| `my_answer`     | 你自己当时提交的答案                                                                                                        |
| `explanation`   | 解析（如页面提供）                                                                                                          |

## 去重规则

两次作答 / 两份导出里的同一道题，按下面的规则判断并合并（`xxt_menu.py` 爬取时与 `xxt_dedupe.py` 汇总时一致）：

1. **题干归一化**：全角标点转半角、去掉所有空白、去掉开头的题号（`1.`、`第3题、`）；
2. **题干相同 + 选项集合相同** → 视为同一题，只保留一条；
3. 合并时用后来记录补齐缺失的 `answer`、`options`、`question_type`、`explanation`、`my_answer`、`category`；
4. **同题干但选项不同** → 视为不同卷面版本，各自保留（防止“同题不同选项顺序”把答案错配）；
5. 题号在合并后重新按 1…N 编号。

## 常见问题

**Q：登录失败 / 提示要验证码？**
账号密码登录被验证码拦截时，可以先在浏览器登录学习通，然后 F12 → Network → 任意一个对 `mooc1.chaoxing.com` 的请求 →
复制 Request Headers 里 `Cookie:` 后面那整串，转成一个 JSON 对象（键 = cookie 名，值 = cookie 值，例如
`{"_uid": "...", "UID": "...", "vc3": "..."}`），保存为项目目录下的 `.xxt_session.json`，再运行脚本。

**Q：提示“登录状态已失效”？**
运行 `python xxt_menu.py --relogin`（Windows 也可 `run_xxt_menu.bat --relogin`）重新登录。

**Q：怎么只爬“期末复习”那一份？**
菜单：`2`（作业）或 `1`（章节测验）→ 输入关键字 `期末`（或对应序号）。

**Q：期末复习这种可以做好几遍的，能凑全题库吗？**
可以。选中该项后会自动读作答记录（第 1…N 次），把各次作答的题目都抓下来合并去重；
你之后又重做了几次，再跑一次就会把新增的并进来。

**Q：为什么作答记录只显示 1 次？**
平台记录的“第 N 次”就是你实际提交过的次数（打开但没提交的不算）。重做过才会有第 2 次、第 3 次。

**Q：列表里没有我想爬的作业？**
作业列表只列“已提交 / 已完成 / 已批阅 / 待批阅”且有作答记录的项；未完成、未开放或没有权限的不会列出。
考试需要已截止且允许查看。

**Q：Word 里的题比 JSON 少？**
Word 只收录能确认答案的题（`status` 为 `parsed`）；其余题目（未公布答案、内容不完整）请用 `--format json` 查看。

**Q：图片题 / 公式题？**
题干、选项、答案里的图片在 Word 里会尽量带上；下载失败或图片题会被跳过并在“提示”里列题号；
复杂公式按文本保留，建议对照原页面核对。

**Q：同一道题在多个作业里都出现，会重复吗？**
用「汇总去重」（菜单 `4` 或 `xxt_dedupe.py`）合并 `out/` 里的 JSON 即可去重。

**Q：`.xxt_session.json` 可以上传 / 分享吗？**
不要。它保存的是你的登录 Cookie，只留在本机；`.gitignore` 已经把它和 `out/` 一起排除。

## 项目结构

```text
xxt-toolkit/
├── xxt_menu.py          # 交互式主程序：选课程 → 选类型 → 选具体项，抓多次作答合并去重
├── xxt_parser.py        # 多版式题目解析器（作业页/章节页/作答详情页/手机端自测页）
├── xxt_dedupe.py        # 汇总去重：多份 JSON 导出 → 一份总题库
├── xxt_work.py          # 单链接导出（--url）
├── main.py              # 上游原有：登录、自测导出、导出格式写入（_write_exports）等
├── models.py            # 上游原有：Question 等数据模型
├── regular.py           # 上游原有：普通课程回顾（章节测验/作业/考试页抓取）
├── word_export.py       # 上游原有：Word 导出
├── run_xxt_menu.bat     # Windows 启动脚本
├── run_xxt_dedupe.bat
├── run_xxt_work.bat
├── run_menu.sh          # macOS / Linux 启动脚本
├── run_dedupe.sh
├── run_work.sh
├── tests/               # 离线单元测试（不联网、不需要登录）
├── requirements.txt
├── LICENSE              # GPL-3.0（沿用上游）
└── README.md
```

## 致谢

- 上游项目：[notnotype/xxt](https://github.com/notnotype/xxt)（登录、自测、导出与普通课程回顾的基础实现，GPL-3.0）。
- 作答记录接口与页面版式的参考：
  - [Samueli924/chaoxing](https://github.com/Samueli924/chaoxing)（`work/record-list`、`work/record-detail` 的用法）
  - [yijunjie07/studia](https://github.com/yijunjie07/studia)（作答记录解析的观察记录）
  - [JisekolKing/xxt-question-bank](https://github.com/JisekolKing/xxt-question-bank)（新版作业答案页的 DOM 结构样本）

## 许可

本项目沿用上游的 [GNU General Public License v3.0](LICENSE)。
