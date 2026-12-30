# -*- coding: utf-8 -*-
"""学习通题库交互式爬取：选课程 → 选类型（章节测验/作业/考试）→ 选具体项 → 抓全部重做记录并合并导出。

与 xxt 自带 --regular 的区别：
  * 不再把整门课一口气全爬，而是先列课程、再列类型、再列具体项，可以只挑自己想要的；
  * 某个作业/测验如果重做过多次（如“期末复习”），会去读作答记录（work/record-list），
    把第 1..N 次的作答详情（work/record-detail）都抓下来，按题干去重合并，尽量凑全题库。
"""
import argparse
import getpass
import re
import sys
import time
from pathlib import Path
from urllib.parse import parse_qs, urljoin, urlsplit

import requests

HERE = Path(__file__).resolve().parent
DEPS = HERE / '.deps'
if DEPS.is_dir() and str(DEPS) not in sys.path:
    sys.path.insert(0, str(DEPS))  # 没走 pip 时使用的本地依赖目录
if str(HERE) not in sys.path:
    sys.path.insert(0, str(HERE))

from main import (  # noqa: E402
    CrawlReport, RegularXXT, SUPPORTED_FORMATS, _print_crawl_report, parse_course_selection,
)
from models import CourseUnavailableError, SessionExpiredError, XXTError  # noqa: E402
from regular import (  # noqa: E402
    WORK_LIST, WORK_TASK, WORK_VIEW,
    CourseReviews, _content, _inputs, _nodes, _page, _remove_hidden, parse_review,
)
from xxt_parser import parse_attempt_numbers, parse_page_questions  # noqa: E402

SESSION_FILE = HERE / '.xxt_session.json'
RECORD_LIST = 'https://mooc1.chaoxing.com/mooc-ans/work/record-list'
RECORD_DETAIL = 'https://mooc1.chaoxing.com/mooc-ans/work/record-detail'
SUBMITTED_WORDS = ('已完成', '已提交', '已交', '已批阅', '待批阅', '批阅中', '已打分', '提交成功')


# ---------------------------------------------------------------- 登录

def ensure_login(client, args):
    if not getattr(args, 'relogin', False) and client.load_session(SESSION_FILE):
        print('已复用本地登录态：', SESSION_FILE)
        return True
    try:
        username = input('学习通手机号: ').strip()
        password = getpass.getpass('学习通密码: ')
    except (EOFError, KeyboardInterrupt):
        print()
        return False
    try:
        client.login(username, password)
        client.save_session(SESSION_FILE)
    except XXTError as error:
        print('登录失败：', error)
        return False
    except requests.RequestException as error:
        print('网络请求失败：', error)
        return False
    print('登录成功，已保存登录态：', SESSION_FILE)
    return True


# ---------------------------------------------------------------- 列表

def iter_homework_rows(reviews):
    """翻完作业列表所有页，产出 (标题, 状态文本, 行节点)。"""
    if '作业' not in reviews.menus:
        raise CourseUnavailableError('该课程未提供作业入口')
    params = dict(reviews.pc_params, enc=reviews.inputs.get('workEnc'))
    link = reviews.menus['作业']
    seen = set()
    while link and link not in seen:
        seen.add(link)
        query = parse_qs(urlsplit(link).query)
        remaining = {key: value for key, value in params.items() if key not in query}
        page = _page(reviews.client, WORK_LIST, link=link, params=remaining)
        _remove_hidden(page)
        for group in _nodes(page, 'bottomList'):
            for row in group.xpath('.//li'):
                yield _content(row, 'overHidden2'), _content(row, 'status'), row
        next_links = page.xpath('//*[@id="page"]//a[@rel="next" or normalize-space(.)="下一页"]/@href')
        if not next_links:
            break
        link = urljoin(WORK_LIST, next_links[0])


def _query_lower(url):
    out = {}
    for key, value in parse_qs(urlsplit(url).query).items():
        out[key.lower()] = value[0] if value else ''
    return out


def list_homework_items(reviews):
    """列出作业：只要有作答记录（链接带 answerId）就列出来。

    注意：作业「重做中」时状态会变成“未交”，但它之前的作答记录仍在
    （record-list 照样能查到第 1..N 次），所以不再按状态文字过滤。
    """
    items = []
    index = {}
    for title, status, row in iter_homework_rows(reviews):
        href = row.get('data') or row.get('data-url') or ''
        if not href:
            continue
        link = urljoin(WORK_LIST, href)
        q = _query_lower(link)
        answer_id = q.get('answerid') or q.get('workanswerid') or ''
        if not (answer_id.isdigit() and int(answer_id) > 0):
            continue
        work_id = q.get('workid') or q.get('workrelationid') or ''
        key = work_id or ('title:' + title)
        it = index.get(key)
        if it is None:
            it = {'kind': '作业', 'title': title or '作业', 'work_id': work_id,
                  'links': [], 'status': status}
            index[key] = it
            items.append(it)
        if link not in it['links']:
            it['links'].append(link)
    return items


def list_quiz_items(reviews):
    items = []
    for label, item in reviews.quizzes():
        items.append({
            'kind': '章节测验',
            'title': str(item.get('title') or label),
            'label': label,
            'raw': item,
            'work_id': str(item.get('workId') or ''),
            'answer_id': str(item.get('workAnswerId') or ''),
        })
    return items


def list_exam_items(reviews):
    return [{'kind': '考试', 'title': title or '考试', 'ids': ids} for title, ids in reviews.exams()]


# ---------------------------------------------------------------- 多次作答（record-list / record-detail）

def fetch_attempt_numbers(client, course, work_id, answer_id):
    params = {
        'courseId': course.course_id, 'classId': course.class_id, 'cpi': course.cpi,
        'workId': work_id, 'workAnswerId': answer_id,
        'api': '1', 'mooc2': '1', 'ut': 's',
    }
    try:
        resp = client.get(RECORD_LIST, params=params)
    except requests.RequestException:
        return []
    if 'passport2.chaoxing.com' in (resp.url or ''):
        raise SessionExpiredError('登录状态已失效，请重新登录（可加 --relogin）')
    if resp.status_code >= 400:
        return []
    return parse_attempt_numbers(resp.text)


def _record_attempt_number(text):
    """页面标题里的「第N次作答」序号（取不到就返回 None）。"""
    m = re.search(r'第\s*(\d+)\s*次作答', text or '')
    return int(m.group(1)) if m else None


def fetch_attempt_detail(client, course, work_id, answer_id, number, category):
    """读取「第 number 次」（界面显示的 1 基编号）的作答详情。

    实测 record-detail 的 times 是 0 基：times=0 是「第1次作答」，times=1 是「第2次作答」……
    所以先按 0 基请求 times=number-1；若页面标题显示的「第N次作答」和 number 对不上，
    再用 1 基 times=number 兜底（兼容其他部署）。
    """
    for times in (number - 1, number):
        base = {
            'courseId': course.course_id, 'classId': course.class_id, 'cpi': course.cpi,
            'workId': work_id, 'workAnswerId': answer_id, 'times': str(times),
            'ut': 's', 'isdisplaytable': '0', 'firstHeader': '2',
            'workSystem': '0', 'api': '1', 'archive': 'false', 'mooc2': '1',
        }
        for is_work in ('false', 'true'):
            try:
                resp = client.get(RECORD_DETAIL, params=dict(base, isWork=is_work))
            except requests.RequestException:
                return []
            if 'passport2.chaoxing.com' in (resp.url or ''):
                raise SessionExpiredError('登录状态已失效，请重新登录（可加 --relogin）')
            if resp.status_code >= 400:
                continue
            qs = parse_page_questions(resp.text, category)
            if not qs:
                continue
            seen = _record_attempt_number(resp.text)
            if seen is not None and seen != number:
                break  # 取到的不是我们要的那一次（0 基/1 基差异），换另一种 times 再试
            return qs
    return []


def collect_attempts(client, course, work_id, answer_id, category, problems):
    groups = []
    if not (work_id and answer_id):
        return groups
    numbers = fetch_attempt_numbers(client, course, work_id, answer_id)
    if not numbers:
        return groups
    print(f'  · 作答记录：共 {len(numbers)} 次（第 {numbers[0]}~{numbers[-1]} 次），逐一读取 …')
    for n in numbers:
        qs = fetch_attempt_detail(client, course, work_id, answer_id, n, category)
        if qs:
            groups.append(qs)
            print(f'      第 {n} 次：{len(qs)} 题')
        else:
            problems.append(f'第 {n} 次作答详情未解析到题目')
        time.sleep(0.15)
    return groups


# ---------------------------------------------------------------- 合并去重

_PUNCT_MAP = str.maketrans('（）【】［］｛｝，。．：；！？、“”‘’　', '()[][]{},..:;!?,""\'\' ')


def _norm(text):
    """比较用的归一化：全角标点转半角、去掉所有空白。"""
    s = (text or '').translate(_PUNCT_MAP)
    return re.sub(r'\s+', '', s)


def _stem_key(text):
    """题干比较键：归一化后再去掉开头的题号（如 “1.”“第3题、”）。"""
    s = _norm(text)
    return re.sub(r'^第?\d+[题.、．:：)）]', '', s)


def merge_question_groups(groups):
    """把多次作答的题目合并去重：同题干+同选项 → 合并成一条，缺的答案/选项/解析互相补齐。

    用「题干键 → 条目列表」索引查找（O(n)，几十次作答、上千道题也不慢）；
    同题干但选项不同视为不同卷面版本，各自保留。
    """
    entries = []
    by_stem = {}
    dup = 0
    for qs in groups:
        for q in qs:
            stem_key = _stem_key(q.stem)
            if not stem_key:
                continue
            opts_sig = tuple(sorted(_norm(v) for v in q.options.values())) if q.options else ()
            target = None
            for e in by_stem.get(stem_key, ()):
                if e['opts'] and opts_sig and e['opts'] != opts_sig:
                    continue  # 同题干但选项不同：视为不同版本，各自保留
                target = e
                break
            if target is None:
                entry = {'stem': stem_key, 'opts': opts_sig, 'q': q}
                by_stem.setdefault(stem_key, []).append(entry)
                entries.append(entry)
                continue
            base = target['q']
            dup += 1
            if not base.answer and q.answer:
                base.answer = q.answer
                base.status = q.status
            if not base.options and q.options:
                base.options = q.options
                target['opts'] = opts_sig
            if not base.question_type and q.question_type:
                base.question_type = q.question_type
            if not base.category and q.category:
                base.category = q.category
            if not base.explanation and q.explanation:
                base.explanation = q.explanation
            if not base.my_answer and q.my_answer:
                base.my_answer = q.my_answer
    questions = [e['q'] for e in entries]
    for n, q in enumerate(questions, 1):
        q.number = n
    return questions, dup


# ---------------------------------------------------------------- 抓取单个项目

def _fetch_work_view(client, link):
    path = urlsplit(link).path
    if path.endswith('/work/view'):
        return _page(client, WORK_VIEW, link=link)
    return _page(client, WORK_TASK, WORK_VIEW, link=link)


def _export(client, title, work_id, source, groups, problems, args):
    questions, duplicates = merge_question_groups(groups)
    if not questions:
        print('  ✗ 没有解析到题目。' + ('；'.join(problems) if problems else ''))
        return False
    if not any(q.answer for q in questions):
        problems.append('没有取到任何正确答案：可能该作业正在重做 / 待批阅，平台暂不公布答案；交卷并批阅后再跑一次即可')
    report = CrawlReport(
        str(work_id or ''), title, questions,
        diagnostics=list(problems), output_files=[],
        source_counts={source: len(questions)}, word_count=None,
    )
    client._write_exports(report, args.output_dir, tuple(args.formats))
    print(f'  ✓ 合并 {len(groups)} 份作答，去重 {duplicates} 题，最终 {len(questions)} 题')
    _print_crawl_report(report)
    return True


def crawl_homework(client, course, item, args):
    title = item['title']
    category = title
    groups, problems = [], []
    primary = {}
    for link in item['links']:
        link_query = _query_lower(link)
        if not primary:
            primary = link_query
        try:
            page = _fetch_work_view(client, link)
        except XXTError as error:
            # 常见情况：刚点了「重做」，该作业状态变成未交，链接会跳到答题页（dowork）而不是回顾页。
            # 这时跳过作答页，仍用 link 里的 workId/answerId 去读作答记录（第 1..N 次）。
            problems.append(f'作答页读取失败（若正在重做可忽略）：{error}')
            continue
        values = _inputs(page)
        if not primary.get('workid') and values.get('workId'):
            primary['workid'] = values.get('workId')
        if not primary.get('answerid') and values.get('workAnswerId'):
            primary['answerid'] = values.get('workAnswerId')
        qs = parse_page_questions(page, category) or parse_review(page, category)
        if qs:
            groups.append(qs)
        else:
            problems.append('最新作答页未解析到题目')
    work_id = item.get('work_id') or primary.get('workid') or primary.get('workrelationid') or ''
    answer_id = primary.get('answerid') or primary.get('workanswerid') or ''
    groups.extend(collect_attempts(client, course, work_id, answer_id, category, problems))
    return _export(client, title, work_id, '作业', groups, problems, args)


def crawl_quiz(client, course, reviews, item, args):
    raw = item['raw']
    category = item['title']
    page = reviews.quiz_page(raw)
    values = _inputs(page)
    work_id = values.get('workId') or item.get('work_id') or ''
    answer_id = values.get('workAnswerId') or item.get('answer_id') or ''
    groups, problems = [], []
    qs = parse_page_questions(page, category) or parse_review(page, category)
    if qs:
        groups.append(qs)
    else:
        problems.append('章节测验回顾页未解析到题目')
    groups.extend(collect_attempts(client, course, work_id, answer_id, category, problems))
    return _export(client, item['title'], work_id, '章节测验', groups, problems, args)


def crawl_exam(client, course, reviews, item, args):
    title = item['title']
    page = reviews.exam_page(item['ids'])
    qs = parse_page_questions(page, title) or parse_review(page, title)
    problems = [] if qs else ['考试回顾页未解析到题目']
    return _export(client, title, item['ids'][0], '考试', [qs] if qs else [], problems, args)


# ---------------------------------------------------------------- 交互菜单

def _ask(prompt):
    try:
        return input(prompt).strip()
    except (EOFError, KeyboardInterrupt):
        print()
        return 'q'


def pick_items(selection, items):
    text = selection.strip()
    if text.lower() in ('a', 'all'):
        return list(items)
    out, seen = [], set()

    def add(i):
        if i not in seen:
            seen.add(i)
            out.append(items[i])

    for token in re.split(r'[,，\s]+', text):
        if not token:
            continue
        m = re.fullmatch(r'(\d+)-(\d+)', token)
        if m:
            a, b = int(m.group(1)), int(m.group(2))
            if a < 1 or b > len(items) or a > b:
                raise ValueError(f'序号范围无效：{token}')
            for i in range(a - 1, b):
                add(i)
            continue
        if token.isdigit():
            i = int(token)
            if 1 <= i <= len(items):
                add(i - 1)
            else:
                raise ValueError(f'序号超出范围：{token}')
            continue
        matched = [i for i, it in enumerate(items)
                   if token in (it.get('label') or it.get('title') or '')]
        if not matched:
            raise ValueError(f'找不到匹配的项：{token}')
        for i in matched:
            add(i)
    if not out:
        raise ValueError('没有选中任何项')
    return out


def run_item_menu(client, course, reviews, kind, args):
    try:
        if kind == '1':
            items, kind_name = list_quiz_items(reviews), '章节测验'
        elif kind == '2':
            items, kind_name = list_homework_items(reviews), '作业'
        else:
            items, kind_name = list_exam_items(reviews), '考试'
    except XXTError as error:
        print('读取列表失败：', error)
        return True
    except requests.RequestException as error:
        print('网络请求失败：', error)
        return True

    if not items:
        print(f'没有找到可爬的{kind_name}（需要已提交/已完成且能查看的）')
        return True

    while True:
        print(f'\n----- {kind_name}（共 {len(items)} 项）-----')
        for i, it in enumerate(items, 1):
            extra = f"  [{it['status']}]" if it.get('status') else ''
            print(f"  [{i}] {it.get('label') or it['title']}{extra}")
        print('  [b] 返回类型菜单    [q] 退出')
        sel = _ask('输入序号（1,3 或 1-3；a=本类全部；也可输入标题关键字）: ')
        low = sel.lower()
        if low in ('q', 'quit', 'exit'):
            return False
        if low in ('b', 'back'):
            return True
        if not sel:
            continue
        try:
            chosen = pick_items(sel, items)
        except ValueError as error:
            print('输入无效：', error)
            continue
        for it in chosen:
            print(f"\n>>> 正在爬取：{it.get('label') or it['title']}")
            try:
                if kind == '2':
                    crawl_homework(client, course, it, args)
                elif kind == '1':
                    crawl_quiz(client, course, reviews, it, args)
                else:
                    crawl_exam(client, course, reviews, it, args)
            except XXTError as error:
                print('  ✗ 失败：', error)
            except requests.RequestException as error:
                print('  ✗ 网络请求失败：', error)


def run_course_menu(client, course, reviews, args):
    name = course.name + (f'（{course.class_name}）' if course.class_name else '')
    while True:
        print(f'\n===== 课程：{name} =====')
        print('  [1] 章节测验')
        print('  [2] 作业')
        print('  [3] 考试（仅最新一次）')
        print('  [4] 汇总去重（把输出目录里的 JSON 导出合并成一份总题库）')
        print('  [b] 返回课程列表    [q] 退出')
        choice = _ask('请选择要爬取的内容类型: ')
        low = choice.lower()
        if low in ('q', 'quit', 'exit'):
            return False
        if low in ('b', 'back'):
            return True
        if low == '4':
            try:
                import xxt_dedupe
                xxt_dedupe.run_from_menu(args)
            except (XXTError, OSError, ValueError) as error:
                print('汇总去重失败：', error)
            continue
        if low not in ('1', '2', '3'):
            print('请输入 1 / 2 / 3 / 4（或 b / q）')
            continue
        if run_item_menu(client, course, reviews, low, args) is False:
            return False


def run(args):
    client = RegularXXT()
    if not ensure_login(client, args):
        return 1
    while True:
        try:
            courses = client.list_unique_courses()
        except SessionExpiredError:
            print('本地登录态已失效，请重新登录。')
            args.relogin = True
            if not ensure_login(client, args):
                return 1
            continue
        except XXTError as error:
            print('获取课程列表失败：', error)
            return 1
        except requests.RequestException as error:
            print('网络请求失败：', error)
            return 1
        if not courses:
            print('没有找到可访问的课程。')
            return 1
        print('\n===== 我的课程 =====')
        for i, (key, label) in enumerate(courses, 1):
            print(f'  [{i}] {label}  ({key})')
        choice = _ask('\n输入课程序号（1,3 或 1-3；a=全部；q=退出）: ')
        low = choice.lower()
        if low in ('q', 'quit', 'exit'):
            return 0
        if not choice:
            continue
        try:
            selected = parse_course_selection(choice, courses)
        except ValueError as error:
            print('输入无效：', error)
            continue
        stop = False
        for key, _label in selected:
            try:
                course = client.catalog.resolve(key)
            except XXTError as error:
                print('解析课程失败：', error)
                continue
            try:
                reviews = CourseReviews(client, course)
            except XXTError as error:
                print(f'《{course.name}》课程页读取失败：{error}')
                continue
            except requests.RequestException as error:
                print('网络请求失败：', error)
                continue
            if run_course_menu(client, course, reviews, args) is False:
                stop = True
                break
        if stop:
            return 0


def build_parser():
    parser = argparse.ArgumentParser(
        description='学习通题库交互式爬取：选课程 → 选类型（章节测验/作业/考试）→ 选具体项；自动合并多次作答。')
    parser.add_argument('--format', dest='formats', nargs='+', default=['docx', 'json', 'txt', 'xlsx'],
                        choices=list(SUPPORTED_FORMATS), help='导出格式，默认 docx json txt xlsx')
    parser.add_argument('--output-dir', default=str(HERE / 'out'), help='导出目录')
    parser.add_argument('--relogin', action='store_true', help='忽略本地登录态，强制重新登录')
    return parser


def main(argv=None):
    args = build_parser().parse_args(argv)
    try:
        return run(args)
    except XXTError as error:
        print('操作失败：', error)
        return 1
    except requests.RequestException as error:
        print('网络请求失败：', error)
        return 1
    except (KeyboardInterrupt, EOFError):
        print()
        return 0


if __name__ == '__main__':
    raise SystemExit(main())
