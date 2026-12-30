# -*- coding: utf-8 -*-
"""xxt-toolkit 新增模块的离线回归测试（不联网、不需要登录）。"""
import json
import unittest
from pathlib import Path

from models import Question
from xxt_dedupe import load_question_file, merge_files
from xxt_menu import merge_question_groups, pick_items
from xxt_parser import parse_attempt_numbers, parse_page_questions

WORK_VIEW_HTML = """
<div class="fanyaMarking TiMu">
  <div class="questionLi singleQuesId">
    <h3 class="mark_name colorDeep">1. <span class="colorShallow">(单选题)</span>
      <span class="qtContent workTextWrap"><p>从本地上传文件到远程ftp服务器的命令是():</p></span></h3>
    <ul class="mark_letter colorDeep qtDetail">
      <li class="workTextWrap">A. <p>get</p></li>
      <li class="workTextWrap">B. <p>put</p></li>
      <li class="workTextWrap">C. <p>dir</p></li>
      <li class="workTextWrap">D. <p>ls</p></li>
    </ul>
    <div class="mark_answer">
      <div class="mark_key clearfix">
        <span class="colorDeep"><i>我的答案:</i><span class="stuAnswerContent">A</span></span>
        <span class="element-invisible-hidden colorDeep">:get; </span>
        <span class="colorGreen"><i>正确答案:</i><span class="rightAnswerContent workTextWrap">B</span></span>
      </div>
    </div>
  </div>
</div>
"""

CHAPTER_HTML = """
<div class="TiMu newTiMu ans-cc singleQuesId">
  <div class="Zy_TItle clearfix">
    <i class="fl">1</i>
    <div class="clearfix fontLabel"><span class="newZy_TItle">【单选题】</span><p>操作系统的主要功能包括（ ）</p></div>
  </div>
  <ul class="Zy_ulTop qtDetail" aria-hidden="true">
    <li class="clearfix"><i class="fl">A、</i><a href="javascript:void(0)"><p>处理器管理</p></a></li>
    <li class="clearfix"><i class="fl">B、</i><a href="javascript:void(0)"><p>内存管理</p></a></li>
  </ul>
  <div class="newAnswerBx">
    <div class="myAnswerBx"><div class="myAnswer"><span class="answerFont fl">我的答案：</span>
      <div class="fl answerCon">A</div></div></div>
    <div class="correctAnswerBx"><div class="correctAnswer"><span class="answerFont fl">正确答案：</span>
      <div class="fl answerCon">B</div></div></div>
  </div>
</div>
"""

HIDDEN_ANSWER_HTML = """
<div class="questionLi fontLabel singleQuesId">
  <h3 class="mark_name">2. (多选题) 以下属于操作系统的是（ ）</h3>
  <ul class="workTextWrapList">
    <li class="workTextWrap">A. Windows</li>
    <li class="workTextWrap">B. Linux</li>
    <li class="workTextWrap">C. Word</li>
    <li class="workTextWrap">D. macOS</li>
  </ul>
  <div class="mark_answer">
    <div class="mark_key clearfix">
      <span class="colorDeep"><i>我的答案:</i><span class="stuAnswerContent">A</span></span>
      <span class="colorGreen"><i>正确答案:</i>
        <span class="rightAnswerContent workTextWrap" hidden>D</span>
        <span class="rightAnswerContent workTextWrap" style="display: none">C</span>
        <span class="rightAnswerContent workTextWrap" aria-hidden="true">B</span>
        <span class="rightAnswerContent workTextWrap">ABD</span>
      </span>
    </div>
  </div>
</div>
"""

RECORD_LIST_HTML = """
<ul class="recordList">
  <li><span class="viewNum">第1次</span><span class="viewScore">80分</span></li>
  <li><span class="viewNum">第2次</span><span class="viewScore">100分</span></li>
</ul>
"""


class ParserTests(unittest.TestCase):
    def test_work_view_layout(self):
        q, = parse_page_questions(WORK_VIEW_HTML, '作业')
        self.assertEqual('从本地上传文件到远程ftp服务器的命令是():', q.stem)
        self.assertEqual('single', q.question_type)
        self.assertEqual({'A': 'get', 'B': 'put', 'C': 'dir', 'D': 'ls'}, q.options)
        self.assertEqual('B', q.answer)
        self.assertEqual('A', q.my_answer)
        self.assertEqual('parsed', q.status)

    def test_chapter_layout_reads_aria_hidden_options(self):
        q, = parse_page_questions(CHAPTER_HTML, '章节测验')
        self.assertEqual('操作系统的主要功能包括（ ）', q.stem)
        self.assertEqual({'A': '处理器管理', 'B': '内存管理'}, q.options)
        self.assertEqual('B', q.answer)
        self.assertEqual('A', q.my_answer)

    def test_hidden_answers_are_ignored(self):
        q, = parse_page_questions(HIDDEN_ANSWER_HTML, '作业')
        self.assertEqual('multiple', q.question_type)
        self.assertEqual('ABD', q.answer)

    def test_parse_attempt_numbers(self):
        self.assertEqual([1, 2], parse_attempt_numbers(RECORD_LIST_HTML))
        self.assertEqual([], parse_attempt_numbers('暂无作答记录'))


class MergeTests(unittest.TestCase):
    def test_dedupes_whitespace_punctuation_and_numbering(self):
        q1 = Question(1, '下列关于 DNS 的说法（ ）', 'A', 'parsed', {'A': '对', 'B': '错'})
        q2 = Question(2, '1. 下列关于DNS的说法()', 'A', 'parsed', {'A': '对', 'B': '错'})
        q3 = Question(3, '全新题目', 'B', 'parsed', {'A': 'x', 'B': 'y'})
        merged, dup = merge_question_groups([[q1, q2], [q3]])
        self.assertEqual(2, len(merged))
        self.assertEqual(1, dup)
        self.assertEqual([1, 2], [q.number for q in merged])

    def test_fills_missing_answer_and_keeps_versions(self):
        q1 = Question(1, '同一道题', '', 'missing_answer', {'A': '甲', 'B': '乙'})
        q2 = Question(2, '同一道题', 'A', 'parsed', {'A': '甲', 'B': '乙'})
        q3 = Question(3, '同一道题', 'B', 'parsed', {'A': '甲', 'B': '丙'})  # 选项不同 → 另一版本
        merged, dup = merge_question_groups([[q1], [q2], [q3]])
        self.assertEqual(2, len(merged))
        self.assertEqual(1, dup)
        self.assertEqual('A', merged[0].answer)
        self.assertEqual('B', merged[1].answer)


class MenuHelperTests(unittest.TestCase):
    def test_pick_items(self):
        items = [{'title': '第1章 小测'}, {'title': '第2章 小测'}, {'title': '期末复习题'}]
        self.assertEqual(['第1章 小测', '期末复习题'],
                         [i['title'] for i in pick_items('1,3', items)])
        self.assertEqual(['第1章 小测', '第2章 小测'],
                         [i['title'] for i in pick_items('1-2', items)])
        self.assertEqual(3, len(pick_items('a', items)))
        self.assertEqual(['期末复习题'], [i['title'] for i in pick_items('期末', items)])
        with self.assertRaises(ValueError):
            pick_items('9', items)


class DedupeTests(unittest.TestCase):
    def test_merge_files_dedupes_across_exports(self):
        import shutil
        tmp_path = Path(__file__).resolve().parent / '_tmp_dedupe'
        shutil.rmtree(tmp_path, ignore_errors=True)
        tmp_path.mkdir(parents=True, exist_ok=True)
        try:
            (tmp_path / 'a-latest.json').write_text(json.dumps([
                {'number': 1, 'question': '题目一', 'options': {'A': '1', 'B': '2'},
                 'answer': 'A', 'status': 'parsed'},
                {'number': 2, 'question': '题目二', 'options': {'A': '甲', 'B': '乙'},
                 'answer': 'B', 'status': 'parsed'},
            ], ensure_ascii=False), encoding='utf-8')
            (tmp_path / 'b-latest.json').write_text(json.dumps([
                {'number': 1, 'question': '题目一 ', 'options': {'A': '1', 'B': '2'},
                 'answer': 'A', 'status': 'parsed'},
                {'number': 2, 'question': '题目三', 'options': {'A': 'x', 'B': 'y'},
                 'answer': 'B', 'status': 'parsed'},
            ], ensure_ascii=False), encoding='utf-8')

            loaded = load_question_file(tmp_path / 'a-latest.json')
            self.assertEqual(2, len(loaded))

            report = merge_files([tmp_path / 'a-latest.json', tmp_path / 'b-latest.json'],
                                 '题库汇总', tmp_path, ['json'], verbose=False)
            self.assertEqual(3, report.total_questions)
            out = json.loads((tmp_path / '题库汇总(merged)-latest.json').read_text(encoding='utf-8'))
            self.assertEqual(3, len(out))
        finally:
            shutil.rmtree(tmp_path, ignore_errors=True)


class AttemptTimesTests(unittest.TestCase):
    def test_record_detail_times_is_zero_based(self):
        from xxt_menu import fetch_attempt_detail

        seen = []

        class FakeResponse:
            status_code = 200
            url = 'https://mooc1.chaoxing.com/x'

            def __init__(self, text):
                self.text = text

        class FakeClient:
            def get(self, url, **kwargs):
                times = int(kwargs['params']['times'])
                seen.append(times)
                return FakeResponse('<h3 class="viewMenuTit">第%d次作答</h3>' % (times + 1) + CHAPTER_HTML)

        course = type('Course', (), {'course_id': '1', 'class_id': '2', 'cpi': '3'})()
        qs1 = fetch_attempt_detail(FakeClient(), course, '9', '8', 1, 't')  # 第1次 → times=0
        qs2 = fetch_attempt_detail(FakeClient(), course, '9', '8', 2, 't')  # 第2次 → times=1
        self.assertEqual([0, 1], seen)
        self.assertEqual(1, len(qs1))
        self.assertEqual(1, len(qs2))


if __name__ == '__main__':
    unittest.main()
