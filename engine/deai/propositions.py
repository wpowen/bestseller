"""Complete-proposition check for rewrites, ported from the de-AI skill v2.2 (scripts/propositions.py).

A rewrite may reword, merge or split paragraphs, but four kinds of clause carry plot facts. Dropping the
marker turns a guess into a fact or a conditional promise into an unconditional one, and a length or
style gate cannot see it. Each source clause with one of these markers must reappear in the rewrite with
a marker of the same kind attached to the same content words; a reworded condition may instead keep 75%
of its content words. The idea comes from the complete-proposition rule in deepseek-harness'
dsh-prose-standard skill.
"""

import re

MARKERS = {
    "condition": r"如果|假如|要是|只要|除非|一旦|否则|不然的话|只有(?=.{0,12}才)|等(?=.{1,10}再)",
    "modal": r"必须|一定要|不能|不准|不许|(?<![舍怪巴恨顾由免记])不得|千万|绝不|决不|只能|非得",
    "hedge": r"也许|或许|可能|大概|似乎|恐怕|说不定|不一定|未必",
    "never": r"从没|从来不|从来没|并没有|根本没|一次也没",
}
STOP = set("的了着是在他她我你它们这那个有和就也都说道上下来去到过地得把被还又会看一不没")
SPLIT = re.compile(r"[，。！？；：、\n“”…—]+")


def core(text):
    return {c for c in text if "\u4e00" <= c <= "\u9fff" and c not in STOP}


def clauses(text):
    return [c.strip() for c in SPLIT.split(text) if c.strip()]


def inventory(text):
    out = []
    parts = clauses(text)
    for i, part in enumerate(parts):
        for kind, rx in MARKERS.items():
            if not re.search(rx, part):
                continue
            # A condition usually spans two clauses: 只要船能靠岸，我就替你送信.
            span = part + (parts[i + 1] if kind == "condition" and i + 1 < len(parts) else "")
            anchor = core(re.sub(rx, "", part))
            # A bare 不许！ has no content words of its own, so the clause before it (the speaker) stands in.
            if len(core(re.sub(rx, "", span))) < 2 and i > 0:
                span = parts[i - 1] + span
            out.append(dict(kind=kind, clause=span, anchor=anchor))
    return out


def survives(item, parts, threshold=0.5, plain=0.75):
    rx = MARKERS[item["kind"]]
    want = core(re.sub(rx, "", item["clause"]))
    if not want:
        return True
    if len(want) <= 6:
        threshold = min(threshold, 0.4)
    windows = [[p] for p in parts] + [list(w) for w in zip(parts, parts[1:])]
    windows += [list(w) for w in zip(parts, parts[1:], parts[2:])]
    anchor = item["anchor"]
    for window in windows:
        overlap = len(want & core("".join(window))) / len(want)
        if item["kind"] == "condition" and overlap >= plain:
            return True
        if overlap < threshold:
            continue
        # The marker must sit on this proposition's own words, so a neighbouring 或许 cannot stand in for it.
        for part in window:
            if re.search(rx, part) and (len(anchor) <= 2 or len(anchor & core(part)) >= 0.5 * len(anchor)):
                return True
    return False


def lost(source, rewrite):
    parts = clauses(rewrite)
    return [item for item in inventory(source) if not survives(item, parts)]
