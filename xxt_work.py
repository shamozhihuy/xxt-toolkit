# -*- coding: utf-8 -*-
"""只导出单个学习通 work/view 回顾页（作业答案页）的题目。

与 xxt_menu.py 的关系：
  * xxt_menu.py 走交互菜单（选课程 → 选类型 → 选具体项），会自动抓历次作答并合并去重；
  * 本脚本用于“手里已经有一条 work/view 链接”的场景，只抓这一条链接（最新一次作答）。

用法（在项目目录下执行）：
    python xxt_work.py --url "<work/view 完整链接>"
    python xxt_work.py --url "..." --title 期末理论复习题
    python xxt_work.py --url "..." --relogin --format docx json
"""
import argparse
import getpass
import sys
from pathlib import Path

import requests

HERE = Path(__file__).resolve().parent
if str(HERE) not in sys.path:
    sys.path.insert(0, str(HERE))

from main import CrawlReport, RegularXXT  # noqa: E402
from models import XXTError  # noqa: E402
from regular import WORK_VIEW, _page, parse_review  # noqa: E402
from xxt_parser import parse_page_questions  # noqa: E402

SESSION_FILE = HERE / '.xxt_session.json'


def main(argv=None):
    parser = argparse.ArgumentParser(description='只导出单个学习通 work/view 回顾页的题目')
    parser.add_argument('--url', required=True, help='work/view 回顾页完整链接（浏览器地址栏里复制）')
    parser.add_argument('--title', default='学习通题库', help='用作文件名与分组标题，默认：学习通题库')
    parser.add_argument('--format', dest='formats', nargs='+',
                        default=['docx', 'json', 'txt', 'xlsx'],
                        choices=['docx', 'qbank', 'json', 'txt', 'xlsx'])
    parser.add_argument('--output-dir', default=str(HERE / 'out'))
    parser.add_argument('--relogin', action='store_true')
    args = parser.parse_args(argv)

    client = RegularXXT()
    try:
        if not args.relogin and client.load_session(SESSION_FILE):
            print('已复用本地登录态：', SESSION_FILE)
        else:
            username = input('学习通手机号: ').strip()
            password = getpass.getpass('学习通密码: ')
            client.login(username, password)
            client.save_session(SESSION_FILE)
            print('登录成功，已保存登录态：', SESSION_FILE)
    except XXTError as error:
        print('登录失败：', error)
        return 1
    except requests.RequestException as error:
        print('网络请求失败：', error)
        return 1

    try:
        # _page 只做只读 GET；_request 会校验这一跳正是 work/view 回顾页
        page = _page(client, WORK_VIEW, link=args.url.strip())
        questions = parse_page_questions(page, args.title) or parse_review(page, args.title)
    except XXTError as error:
        print('读取失败：', error)
        print('如果提示登录状态失效，请加 --relogin 重新登录；'
              '如果提示链接/页面问题，请在浏览器重新打开该作业后复制最新地址栏链接。')
        return 1

    if not questions:
        print('页面里没有解析到题目：链接可能已过期（enc/answerId 是动态的），'
              '或该作业未公布答案、页面结构有变。')
        return 1

    report = CrawlReport('work', args.title, questions)
    client._write_exports(report, args.output_dir, tuple(args.formats))
    print(f'解析到 {len(questions)} 题：完整 {report.complete_questions} 题，'
          f'待人工检查 {report.incomplete_questions} 题')
    for message in report.diagnostics:
        print('提示：', message)
    for path in report.output_files:
        print('输出文件：', Path(path).resolve())
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
