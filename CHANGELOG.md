# 更新记录

## v1.0.0

基于 [notnotype/xxt](https://github.com/notnotype/xxt) 的扩展首版。

### 新增

- **交互式菜单 `xxt_menu.py`**：选课程 → 选类型（章节测验 / 作业 / 考试）→ 选具体项；
  支持序号、`1,3`、`1-3`、`a` 全部、标题关键字；考试为最新一次。
- **多版式解析器 `xxt_parser.py`**：兼容新版/旧版作业答案页、章节测验回顾页、
  作答详情页（`record-detail`）、手机端自测页（`Py-mian1`），能正确跳过隐藏的重复答案/隐藏子文本。
- **多次作答抓取与合并去重**：通过 `mooc-ans/work/record-list` 读“第 1…N 次”作答记录，
  逐次读 `mooc-ans/work/record-detail`，按「题干 + 选项」合并去重，缺的字段互补。
- **汇总去重工具 `xxt_dedupe.py`**：把 `out/` 里历次导出的多份 JSON 合并成一份总题库
  （`题库汇总(merged)-latest.*`），自动跳过 `*.qbank.json` 与汇总输出文件。
- **菜单项 `[4] 汇总去重`**：菜单内一键执行汇总去重。
- **单链接导出 `xxt_work.py`**：`--url` 直接导出某一条 `work/view` 链接。
- **跨平台启动脚本**：Windows `run_xxt_menu.bat` / `run_xxt_dedupe.bat` / `run_xxt_work.bat`，
  macOS/Linux `run_menu.sh` / `run_dedupe.sh` / `run_work.sh`。
- **离线单元测试 `tests/test_xxt_tools.py`**：解析器、去重合并、选择器、汇总去重的回归测试。
- 新增 `README.md`、`CHANGELOG.md`。

### 沿用上游

- `main.py`、`models.py`、`regular.py`、`word_export.py` 及上游 `tests/` 原样保留。
