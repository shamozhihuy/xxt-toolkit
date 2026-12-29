# -*- coding: utf-8 -*-
"""学习通多种回顾页版式的题目解析器。

覆盖：
  * 作业答案页 /mooc-ans/mooc2/work/view（新版 .fanyaMarking .questionLi + .mark_answer）
  * 旧版作业回顾页（.questionLi 里 .qtContent/.colorShallow/.mark_letter）
  * 章节测验回顾页（.TiMu + .Zy_TItle + .Zy_ulTop + .newAnswerBx）
  * 作答详情页 record-detail（.TiMu + 我的答案/正确答案 的 .answerCon）
  * 手机端自测回顾页（.Py-mian1）

统一返回 models.Question 列表。
"""
import re

from lxml import html

from models import Question, infer_heading_type

_TYPE_RE = re.compile(
    r'(单选题|单项选择题|单项选择|多选题|多项选择题|不定项选择题|判断题|是非题|填空题|'
    r'简答题|论述题|名词解释|计算题|材料题|分析题|主观题|问答题|其他)'
)
_OPTION_RE = re.compile(r'^\s*([A-Ha-h])\s*[.、．:：)）]\s*(.*)$', re.S)
_HIDDEN_CLASSES = {'element-invisible-hidden', 'element-invisible', 'hidden', 'hide', 'sr-only'}
_ANS_LABELS = ('我的答案', '正确答案', '参考答案')


# ---------------------------------------------------------------- helpers

def _ctext(node):
    if node is None:
        return ''
    return re.sub(r'\s+', ' ', ''.join(node.itertext()).replace('\xa0', ' ')).strip()


def _classes(node):
    return set((node.get('class') or '').split())


def _has_class(node, name):
    return name in _classes(node)


def _first(root, name):
    if root is None:
        return None
    hits = root.xpath(
        './/*[contains(concat(" ", normalize-space(@class), " "), " %s ")]' % name)
    return hits[0] if hits else None


def _all(root, name):
    if root is None:
        return []
    return root.xpath(
        './/*[contains(concat(" ", normalize-space(@class), " "), " %s ")]' % name)


def _first_text(root, name):
    return _ctext(_first(root, name))


def _is_hidden(node):
    if not isinstance(node.tag, str):
        return False
    if node.tag in ('script', 'style', 'template', 'noscript'):
        return True
    if 'hidden' in node.attrib:
        return True
    style = re.sub(r'\s+', '', (node.get('style') or '').lower())
    if 'display:none' in style or 'visibility:hidden' in style:
        return True
    return bool(_classes(node) & _HIDDEN_CLASSES)


def _aria_hidden(node, stop):
    """aria-hidden 只用于“答案节点里挑可见的那一个”，不能整块删
    （真实 record-detail 页面的选项 ul.Zy_ulTop 就带 aria-hidden="true"）。"""
    cur = node
    while cur is not None and cur is not stop:
        if (cur.get('aria-hidden') or '').strip().lower() == 'true':
            return True
        cur = cur.getparent()
    return False


def _first_visible(root, name):
    for el in _all(root, name):
        if not _aria_hidden(el, root):
            return el
    return None


def _first_visible_text(root, name):
    return _ctext(_first_visible(root, name))


def strip_hidden(root):
    """删掉脚本与隐藏节点（隐藏的重复答案、隐藏子文本等），避免读到脏数据。"""
    for node in list(root.iter('*')):
        if node is root:
            continue
        if node.getparent() is None:
            continue
        if _is_hidden(node):
            node.drop_tree()


def _strip_answer_label(text):
    s = re.sub(r'\s+', ' ', text or '').replace('\xa0', ' ').strip()
    return re.sub(r'^(我的答案|正确答案|参考答案)\s*[:：]?\s*', '', s).strip()


def _split_type_and_number(text, allow_type=True):
    """把“1. (单选题) 题干”拆成 (题号, 题型文本, 题干)。"""
    s = re.sub(r'\s+', ' ', text or '').replace('\xa0', ' ').strip()
    number = None
    qtype = ''
    m = re.match(r'^\s*(?:第\s*)?(\d+)\s*(?:题)?\s*[.、．:：)）]\s*(.*)$', s)
    if m:
        number = int(m.group(1))
        s = m.group(2).strip()
    else:
        m = re.match(r'^\s*第\s*(\d+)\s*题\s*[.、．:：]?\s*(.*)$', s)
        if m:
            number = int(m.group(1))
            s = m.group(2).strip()
    m2 = _TYPE_RE.search(s[:40]) if allow_type else None
    if m2:
        qtype = m2.group(1)
        a, b = m2.start(), m2.end()
        if a > 0 and s[a - 1] in '（(【[':
            a -= 1
        if b < len(s) and s[b] in '）)】]':
            b += 1
        s = (s[:a] + ' ' + s[b:]).strip()
        s = re.sub(r'^[.、．:：,，\s]+', '', s).strip()
    return number, qtype, s


# ---------------------------------------------------------------- options

def _option_from_item(item):
    text = _ctext(item)
    m = _OPTION_RE.match(text)
    if m and m.group(2).strip():
        return m.group(1).upper(), m.group(2).strip()

    # <span class="num_option" data="A"> + <div class="answer_p">text</div>
    letter = ''
    lab = item.xpath('.//*[contains(concat(" ", normalize-space(@class), " "), " num_option ")]')
    if lab:
        letter = (lab[0].get('data') or _ctext(lab[0])).strip()
    body = ''
    val = item.xpath('.//*[contains(concat(" ", normalize-space(@class), " "), " answer_p ")]')
    if val:
        body = _ctext(val[0])
    if not letter:
        fl = item.xpath('./*[contains(concat(" ", normalize-space(@class), " "), " fl ")]')
        if fl:
            mm = re.match(r'^\s*([A-Ha-h])\s*[.、．:：、)）]?\s*$', _ctext(fl[0]))
            if mm:
                letter = mm.group(1)
    if not letter:
        mm = re.match(r'^\s*([A-Ha-h])[\s、.．:：)）]+', text)
        if mm:
            letter = mm.group(1)
    letter = re.sub(r'[^A-Ha-h]', '', letter).upper()
    if not body:
        rest = re.sub(r'^\s*[A-Ha-h]\s*[.、．:：、)）]?\s*', '', text)
        body = rest.strip()
    if letter and body:
        return letter, body
    return None


def _extract_options(block):
    items = []
    for xpath in (
        './/li[contains(concat(" ", normalize-space(@class), " "), " workTextWrap ")]',
        './/*[contains(concat(" ", normalize-space(@class), " "), " judgmentOptions ")]/li',
        './/*[contains(concat(" ", normalize-space(@class), " "), " Zy_ulTop ")]/li',
        './/*[contains(concat(" ", normalize-space(@class), " "), " Cy_ulTop ")]/li',
        './/*[contains(concat(" ", normalize-space(@class), " "), " mark_letter ")]/li',
        './/*[contains(concat(" ", normalize-space(@class), " "), " answerList ")]/li',
        './/*[contains(concat(" ", normalize-space(@class), " "), " stem_answer ")]//*[contains(concat(" ", normalize-space(@class), " "), " answerBg ")]',
        './/*[contains(concat(" ", normalize-space(@class), " "), " answerBg ")]',
    ):
        found = block.xpath(xpath)
        if found:
            items = found
            break
    options = {}
    for item in items:
        pair = _option_from_item(item)
        if pair and pair[0] not in options:
            options[pair[0]] = pair[1]
    return options


# ---------------------------------------------------------------- answers

def _labeled_value(scope, class_name):
    el = _first_visible(scope, class_name)
    if el is None:
        return ''
    cons = [c for c in _all(el, 'answerCon') if not _aria_hidden(c, el)]
    text = _ctext(cons[0]) if cons else _ctext(el)
    return _strip_answer_label(text)


def _extract_answers(block):
    my = correct = explanation = ''

    bx = _first(block, 'newAnswerBx')
    if bx is not None:
        my = _labeled_value(bx, 'myAnswer')
        correct = _labeled_value(bx, 'correctAnswer')

    ma = _first(block, 'mark_answer')
    if ma is not None:
        if not my:
            my = _strip_answer_label(_first_visible_text(ma, 'stuAnswerContent'))
        if not correct:
            correct = _strip_answer_label(_first_visible_text(ma, 'rightAnswerContent'))
        if not correct:
            mm = re.search(r'(?:正确答案|参考答案)\s*[:：]\s*([^\s]+)', _ctext(ma))
            if mm:
                correct = mm.group(1)

    if not my:
        my = _strip_answer_label(_first_visible_text(block, 'stuAnswerContent'))
    if not correct:
        correct = _strip_answer_label(_first_visible_text(block, 'rightAnswerContent'))

    # 手机端自测（Py-mian1）的 <div class="answer"><em>我的答案：…</em>…</div>
    answer_box = _first(block, 'answer')
    if answer_box is not None and (not my or not correct):
        for em in answer_box.xpath('.//em'):
            t = _ctext(em)
            if t.startswith('我的答案') and not my:
                my = _strip_answer_label(t)
            elif ('正确答案' in t or '参考答案' in t) and not correct:
                correct = _strip_answer_label(t)
    if answer_box is not None and not my and not correct:
        t = _ctext(answer_box)
        mm = re.search(r'我的答案\s*[:：]\s*([^\s]+)', t)
        if mm:
            my = mm.group(1)
        mm = re.search(r'(?:正确答案|参考答案)\s*[:：]\s*([^\s]+)', t)
        if mm:
            correct = mm.group(1)

    # 作答详情（record-detail）变体：标签 span 后面跟 .answerCon
    if not my or not correct:
        for con in _all(block, 'answerCon'):
            if _aria_hidden(con, block):
                continue
            val = _ctext(con)
            if not val:
                continue
            label = ''
            prev = con.getprevious()
            while prev is not None:
                t = _ctext(prev)
                if t:
                    label = t
                    break
                prev = prev.getprevious()
            if not label:
                p = con.getparent()
                while p is not None and p is not block:
                    if _has_class(p, 'myAnswer'):
                        label = '我的答案'
                        break
                    if _has_class(p, 'correctAnswer'):
                        label = '正确答案'
                        break
                    p = p.getparent()
            if not label:
                p = con.getparent()
                while p is not None and p is not block:
                    if _has_class(p, 'newAnswerBx'):
                        label = _ctext(p)
                        break
                    p = p.getparent()
            val = _strip_answer_label(val)
            if not val:
                continue
            if '我的答案' in label and not my:
                my = val
            elif ('正确答案' in label or '参考答案' in label) and not correct:
                correct = val

    for name in ('qtAnalysis', 'mark_analysis', 'analysis', 'answer-analysis', 'answerContent'):
        explanation = explanation or _first_visible_text(block, name)

    return my, correct, explanation


# ---------------------------------------------------------------- blocks

def _find_blocks(doc):
    """按文档顺序收集单题块：questionLi，或内部不再嵌套其它题目块的 TiMu（叶子）。"""
    blocks = doc.xpath(
        '//*[contains(concat(" ", normalize-space(@class), " "), " questionLi ") '
        'or (contains(concat(" ", normalize-space(@class), " "), " TiMu ") '
        'and not(.//*[contains(concat(" ", normalize-space(@class), " "), " TiMu ") '
        'or contains(concat(" ", normalize-space(@class), " "), " questionLi ") '
        'or contains(concat(" ", normalize-space(@class), " "), " Py-mian1 ")]))]')
    if not blocks:
        blocks = doc.xpath(
            '//*[contains(concat(" ", normalize-space(@class), " "), " Py-mian1 ")]')
    return blocks


def _extract_question(block, category, index):
    qtype_text = (block.get('typename') or '').strip()
    typename = qtype_text
    stem = ''
    number = None

    py_title = _first(block, 'Py-m1-title')
    qt = _first(block, 'qtContent')
    zy = _first(block, 'Zy_TItle')
    mark = block if _has_class(block, 'mark_name') else _first(block, 'mark_name')

    if py_title is not None:
        stem = _first_text(py_title, 'workTextWrap') or _ctext(py_title)
        qtype_text = _first_text(py_title, 'quesType') or qtype_text
    elif qt is not None:
        stem = _ctext(qt)
        qtype_text = _first_text(block, 'colorShallow') or qtype_text
    elif zy is not None:
        qt_label = _first_text(zy, 'q_type') or _first_text(zy, 'newZy_TItle')
        if qt_label:
            qtype_text = qt_label
        for num_el in zy.xpath('./i'):
            num_el.drop_tree()  # 学习通新结构：题号是 .Zy_TItle 的直接子元素 <i>
        s = _ctext(zy)
        if qt_label:
            s = s.replace(qt_label, ' ', 1)
        number, extra_type, stem = _split_type_and_number(s, allow_type=not qt_label)
        if extra_type and not qtype_text:
            qtype_text = extra_type
    elif mark is not None:
        number, t2, stem = _split_type_and_number(_ctext(mark))
        if t2:
            qtype_text = t2

    if not stem:
        # 兜底：有些页面把题干放在 questionLi 的正文里（去掉选项和答案区）
        return None

    if not qtype_text:
        qtype_text = typename

    options = _extract_options(block)
    my, correct, explanation = _extract_answers(block)

    qtype = infer_heading_type(qtype_text)
    if not qtype:
        qtype = infer_heading_type(stem[:24])

    answer = (correct or '').strip()
    status = 'parsed' if answer else 'missing_answer'
    if options and qtype in ('single', 'multiple'):
        letters = re.sub(r'[,，、;\s]', '', answer.upper())
        if letters and not set(letters).issubset(options):
            status = 'invalid_answer'
        elif qtype == 'single' and len(letters) > 1:
            status = 'invalid_answer'

    return Question(
        number=number or index,
        stem=stem,
        answer=answer,
        status=status,
        options=options,
        question_type=qtype,
        category=category,
        explanation=explanation,
        my_answer=my,
    )


def parse_page_questions(page, category=''):
    """解析页面（lxml 节点或 HTML 字符串）为 Question 列表；题目按顺序重新编号。"""
    if isinstance(page, str):
        page = html.document_fromstring(page)
    strip_hidden(page)
    blocks = _find_blocks(page)
    questions = []
    for idx, block in enumerate(blocks, 1):
        try:
            q = _extract_question(block, category, idx)
        except Exception:
            q = None
        if q is not None:
            questions.append(q)
    for n, q in enumerate(questions, 1):
        q.number = n
    return questions


def parse_attempt_numbers(text):
    """从 record-list 页面里解析“第N次”作答序号。"""
    text = text or ''
    nums = re.findall(r'viewNum[^>]*>\s*第\s*(\d+)\s*次', text)
    if not nums:
        nums = re.findall(r'第\s*(\d+)\s*次', text)
    return sorted({int(n) for n in nums})
