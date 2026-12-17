"""Publish rewrites made outside the engine, such as by the de-AI skill, through the engine's own guards.

The rewrite for chapter NNN is read from `rewrites/chapter-NNN.md` in the book directory. No model is
called. Hard contracts from the sentence editor still apply: character names, body sides, knowledge
versus attitude and the word band, with numbers checked by the looser rule below, and every condition,
prohibition, hedge and never-claim in the source must survive (propositions.py). Paragraph count may
change, because the skill merges clipped beats and splits run-on paragraphs. The human-calibrated gate
and the mechanical fixes in io.process then run on the result, as for every editor.
"""

from collections import Counter
from pathlib import Path
import re

from .adoption import entities
from .flow import Result
from .io import read_text
from .propositions import lost as lost_propositions
from .text import count, invariant

LAYOUT = {"paragraph_structure", "paragraph_count", "numbers"}
# The sentence editor's number check counts 一/两 before a short list of measure words, so a rewrite that
# says 一个人 for 一人 or 四个 for 四名 trips it. Here a source number other than a bare 一 must survive;
# a rewrite may add only the article-like 一/两/半; any other new number is treated as an invented fact.
NUMBER = re.compile(
    r"\d+(?:[./:：．点]\d+)*|[零〇一二三四五六七八九十百千万亿两]{2,}"
    r"|[一二三四五六七八九十两半](?=[个只口件条张人年月日号斤块角元丈步米寸成分秒天圈名位遍下层回次声把间根双对页家辆匹头台本份枚颗粒座栋篇句行趟拳刀枪]"
    r"|[一二三四五六七八九十两半]成)"
)


def numbers(old, new):
    before, after = Counter(NUMBER.findall(old)), Counter(NUMBER.findall(new))
    lost = {k: v for k, v in (before - after).items() if k != "一"}
    added = {k: v for k, v in (after - before).items() if k not in ("一", "两", "半")}
    return [f"number_lost:{k}" for k in lost] + [f"number_added:{k}" for k in added]


def rewrite_path(root, number):
    return Path(root) / "rewrites" / f"chapter-{number}.md"


def polish_from(root, number):
    path = rewrite_path(root, number)

    def polish(text, ctx, llm):
        if not path.is_file():
            return Result(text, status="unchanged", warnings=[dict(external="no_rewrite")])
        rewrite = read_text(path)
        if not rewrite.strip():
            return Result(text, status="retained", warnings=[dict(external="empty_rewrite")])
        names = entities(ctx, {})
        reasons = [r for r in invariant(text, rewrite, ctx, names, True) if r not in LAYOUT] + numbers(text, rewrite)
        reasons += [f"proposition_lost:{item['kind']}:{item['clause']}" for item in lost_propositions(text, rewrite)]
        checks = dict(external=dict(rewrite=path.name, original_chars=count(text), rewrite_chars=count(rewrite)))
        if reasons:
            checks["failure"] = dict(stage="external", reason=",".join(reasons))
            return Result(text, status="retained", warnings=[dict(rollback="external", reasons=reasons)], checks=checks)
        status = "polished" if rewrite != text else "unchanged"
        return Result(rewrite, status=status, checks=checks)

    return polish
