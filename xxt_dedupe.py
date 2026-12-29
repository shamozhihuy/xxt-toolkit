# -*- coding: utf-8 -*-
"""把 xxt 导出的多份 JSON 题库合并、去重成一份总题库。

用法（在 xxt 目录下）：
    python xxt_dedupe.py                             # 默认读 out\\*.json（跳过 qbank / 汇总文件）
    python xxt_dedupe.py --input-dir out
    python xxt_dedupe.py --files out\\a-latest.json out\\b-latest.json
    python xxt_dedupe.py --title 总题库 --format docx json txt xlsx --output-dir out

去重规则与菜单爬取时一致：归一化题干（去空白、全角标点转半角、去开头题号）+ 选项集合相同 → 同一题，
合并为一条；缺的答案/选项/题型/解析互相补齐。同题干但选项不同（同题不同卷面顺序）各自保留。
"""
import argparse
import json
import re
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
DEPS = HERE / '.deps'
if DEPS.is_dir() and str(DEPS) not in sys.path:
    sys.path.insert(0, str(DEPS))
if str(HERE) not in sys.path:
    sys.path.insert(0, str(HERE))

from main import CrawlReport, RegularXXT, SUPPORTED_FORMATS, _print_crawl_report  # noqa: E402
from models import Question  # noqa: E402
from xxt_menu import merge_question_groups  # noqa: E402

SKIP_MARKERS = ('qbank', '汇总')
DEFAULT_TITLE = '题库汇总'


def _options_from_list(values):
    out = {}
    for value in values:
        m = re.match(r'^\s*([A-Ha-h])\s*[.、．:：)）]\s*(.*)$', str(value), re.S)
        if m:
            out[m.group(1).upper()] = m.group(2).strip()
    return out


def load_question_file(path):
    """读取一份 xxt 导出的 JSON（Question 记录列表，或带 questions 的对象）。"""
    data = json.loads(Path(path).read_text(encoding='utf-8'))
    if isinstance(data, dict):
        data = data.get('questions') or []
    if not isinstance(data, list):
        return []
    questions = []
    for rec in data:
        if not isinstance(rec, dict):
            continue
        stem = rec.get('question') or rec.get('stem') or ''
        if not str(stem).strip():
            continue
        options = rec.get('options') or {}
        if isinstance(options, list):
            options = _options_from_list(options)
        if not isinstance(options, dict):
            options = {}
        answer = str(rec.get('answer') or '')
        questions.append(Question(
            number=int(rec.get('number') or len(questions) + 1),
            stem=str(stem),
            answer=answer,
            status=str(rec.get('status') or ('parsed' if answer else 'missing_answer')),
            options=dict(options),
            question_type=str(rec.get('question_type') or ''),
            category=str(rec.get('category') or ''),
            explanation=str(rec.get('explanation') or ''),
            my_answer=str(rec.get('my_answer') or ''),
        ))
    return questions


def discover_files(input_dir, files=None):
    """找出要合并的 JSON：默认扫目录；跳过 *.qbank.json 和汇总输出文件。"""
    candidates = []
    if files:
        for item in files:
            path = Path(item)
            if path.is_dir():
                candidates.extend(sorted(path.glob('*.json')))
            elif path.is_file():
                candidates.append(path)
            else:
                print('跳过不存在的文件：', path)
    else:
        candidates = sorted(Path(input_dir).glob('*.json'))
    chosen = []
    for path in candidates:
        name = path.name
        if name.lower().endswith('.qbank.json') or any(marker in name for marker in SKIP_MARKERS):
            continue
        chosen.append(path)
    return chosen


def merge_files(files, title=DEFAULT_TITLE, output_dir=None, formats=('docx', 'json', 'txt', 'xlsx'),
                verbose=True):
    output_dir = str(output_dir or (HERE / 'out'))
    all_questions = []
    used = []
    for path in files:
        try:
            questions = load_question_file(path)
        except (OSError, ValueError) as error:
            if verbose:
                print(f'跳过 {path}：{error}')
            continue
        if not questions:
            if verbose:
                print(f'跳过 {path}：没有可识别的题目记录')
            continue
        all_questions.extend(questions)
        used.append((path, len(questions)))

    if not all_questions:
        print('没有读入任何题目。')
        return None

    merged, duplicates = merge_question_groups([all_questions])
    merged.sort(key=lambda q: (q.category or '', q.question_type or ''))
    for index, question in enumerate(merged, 1):
        question.number = index

    client = RegularXXT()
    report = CrawlReport(
        'merged', title, merged,
        diagnostics=[], output_files=[],
        source_counts={'去重汇总': len(merged)}, word_count=None,
    )
    client._write_exports(report, output_dir, tuple(formats))

    if verbose:
        print('读入文件：')
        for path, count in used:
            print(f'  {path}（{count} 条）')
        print(f'读入 {len(all_questions)} 条 → 去重后 {len(merged)} 题（合并掉 {duplicates} 条重复）')
        _print_crawl_report(report)
    return report


def run_from_menu(args):
    """菜单里 [4] 汇总去重：扫描当前输出目录的 JSON 并合并。"""
    output_dir = getattr(args, 'output_dir', str(HERE / 'out'))
    files = discover_files(output_dir)
    if not files:
        print('输出目录里没有可合并的 JSON 导出：', output_dir)
        return None
    formats = getattr(args, 'formats', None) or ['docx', 'json', 'txt', 'xlsx']
    return merge_files(files, DEFAULT_TITLE, output_dir, formats)


def build_parser():
    parser = argparse.ArgumentParser(description='合并去重 xxt 导出的 JSON 题库，生成一份总题库')
    parser.add_argument('--input-dir', default=str(HERE / 'out'), help='默认扫描的目录（默认 out）')
    parser.add_argument('--files', nargs='+', help='指定要合并的 JSON 文件或目录')
    parser.add_argument('--title', default=DEFAULT_TITLE, help='输出文件名前缀，默认：题库汇总')
    parser.add_argument('--output-dir', default=str(HERE / 'out'), help='输出目录')
    parser.add_argument('--format', dest='formats', nargs='+',
                        default=['docx', 'json', 'txt', 'xlsx'], choices=list(SUPPORTED_FORMATS))
    return parser


def main(argv=None):
    args = build_parser().parse_args(argv)
    files = discover_files(args.input_dir, args.files)
    if not files:
        print('没有找到可合并的 JSON 文件。')
        return 1
    report = merge_files(files, args.title, args.output_dir, tuple(args.formats))
    return 0 if report is not None else 1


if __name__ == '__main__':
    raise SystemExit(main())
