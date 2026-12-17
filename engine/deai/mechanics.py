"""Mechanical defects that need a fix, not a rewrite; no model calls.

dup          an adjacent sentence repeated, as in 还没走完。”我这最后一步，还没走完。”
halfwidth    an ASCII comma, question mark, exclamation, colon or semicolon between Chinese characters
empty_quote  an empty “” pair (text missing; reported only, a person must fill it)

ASCII full stops are left alone: transliterated names such as 莱恩.科斯 use them.
"""

import re

FULLWIDTH = {",": "，", "?": "？", "!": "！", ":": "：", ";": "；"}
HALFWIDTH = re.compile(r"(?<=[\u4e00-\u9fff”])([,?!:;])(?=[\u4e00-\u9fff“])")
SENTENCE = re.compile(r"[^。！？\n]*[。！？]”?")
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
        out.append(line)
    return issues, "\n".join(out)
