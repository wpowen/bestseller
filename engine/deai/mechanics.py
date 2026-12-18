"""Mechanical defects that need a fix, not a rewrite; no model calls.

dup          an adjacent sentence repeated, as in 还没走完。”我这最后一步，还没走完。”
halfwidth    an ASCII comma, question mark, exclamation, colon or semicolon between Chinese characters
empty_quote  an empty “” pair (text missing; reported only, a person must fill it)

Generation residue (v2.3; rewritten after oh-story story-deslop's check-degeneration, MIT):
bold         **bold** left in the prose (fix strips the asterisks)
placeholder  未完待续, TODO, 待补充, （此处省略） and the like (reported only)
ai-self      the model talking about itself: 作为一个AI, 我无法继续创作 (reported only)
meta-word    pipeline terms leaking into prose: 细纲, 章首钩子, 字数目标 (reported only)
garbled      the U+FFFD replacement character (reported only)
truncated    the text does not end on closing punctuation (reported only)

ASCII full stops are left alone: transliterated names such as 莱恩.科斯 use them.
"""

import re

FULLWIDTH = {",": "，", "?": "？", "!": "！", ":": "：", ";": "；"}
HALFWIDTH = re.compile(r"(?<=[\u4e00-\u9fff”])([,?!:;])(?=[\u4e00-\u9fff“])")
SENTENCE = re.compile(r"[^。！？\n]*[。！？]”?")
BOLD = re.compile(r"\*\*([^*\n]{1,60})\*\*")
DEGENERATION = (
    ("bold", BOLD),
    (
        "placeholder",
        re.compile(
            r"未完待续|TODO|占位符|placeholder|待补充|此处待填|此处待补"
            r"|[（(](?:此处|以下|这里|下文|后续)?\s*(?:省略|略去|略过|下略)[^）)]{0,12}[）)]"
        ),
    ),
    (
        "ai-self",
        re.compile(
            r"作为(?:一个)?(?:AI|人工智能|大?语言模型|智能助手)"
            r"|我(?:无法|不能)(?:继续(?:写|创作|生成)|生成(?:内容|文本|正文)?|续写)"
        ),
    ),
    ("meta-word", re.compile(r"细纲|(?<!剧)情节点|卷纲|功能标签|目标情绪|字数目标|章首钩子|章尾钩子|排纲")),
    ("garbled", re.compile("\ufffd")),
)
CLOSING = re.compile(r"[。！？!?…”」』）)\-—~～*]$")
TAIL = re.compile(r"([^“”。！？]{6,}[。！？])”\s*([^“”。！？]{6,}[。！？])”$")


def _norm(value):
    return re.sub(r"[\s“”\"]", "", re.sub(r"[,，]", "，", value))


def scan(text, fix=False):
    """Return (issues, text). With fix, dup and halfwidth are repaired in the returned text."""
    issues, out = [], []
    for number, line in enumerate(text.split("\n"), 1):
        for match in re.finditer(r"“”", line):
            issues.append(
                dict(type="empty_quote", line=number, context=line[max(0, match.start() - 10) : match.end() + 10])
            )
        found = HALFWIDTH.findall(line)
        if found:
            issues.append(dict(type="halfwidth", line=number, count=len(found)))
            if fix:
                line = HALFWIDTH.sub(lambda m: FULLWIDTH[m.group(1)], line)
        rows = SENTENCE.findall(line)
        duplicated = False
        for first, second in zip(rows, rows[1:]):
            if len(_norm(first)) >= 6 and _norm(first).rstrip("”") == _norm(second).rstrip("”"):
                issues.append(dict(type="dup", line=number, text=second.strip()[:30]))
                duplicated = True
                if fix:
                    line = line.replace(second, "", 1)
        tail = TAIL.search(line)
        if tail and not duplicated and _norm(tail.group(1)) == _norm(tail.group(2)):
            issues.append(dict(type="dup", line=number, text=tail.group(2)[:30]))
            if fix:
                line = line[: tail.start(2)].rstrip()
        for kind, rx in DEGENERATION:
            for match in rx.finditer(line):
                issues.append(dict(type=kind, line=number, context=line[max(0, match.start() - 8) : match.end() + 8]))
        if fix:
            line = BOLD.sub(lambda m: m.group(1), line)
        out.append(line)
    tail = text.rstrip()
    if tail and not CLOSING.search(tail):
        issues.append(dict(type="truncated", line=tail.count("\n") + 1, context=tail[-20:]))
    return issues, "\n".join(out)
