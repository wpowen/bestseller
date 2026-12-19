"""Sentence-level AI tells that the chapter gate averages away (rules v2.5); no model calls.

The chapter gate scores a whole chapter, so a chapter can pass while single
sentences still read as machine-written. `flag` lists those sentences on the same
rows the polish step repairs, and `detect` in rules.py adds them ahead of the
older patterns so the repair budget reaches them first. Rules and their
measurements live in data/sentence_flags.yaml.
"""

import re
from pathlib import Path

import yaml

from .text import count, paragraphs, sentences

DATA = Path(__file__).resolve().parent / "data"
SPEC = yaml.safe_load((DATA / "sentence_flags.yaml").read_text())
QUOTED = re.compile(r'“[^”]*”|「[^」]*」|"[^"\n]*"')
ONOMATOPOEIA = re.compile(r"^[“\"]?(?:[\u4e00-\u9fff]{1,3}[！!…]+|([\u4e00-\u9fff])\1?。)[”\"]?$")
TYPE = "machine_beat"


def _compile(spec):
    rules = []
    for item in spec["rules"]:
        regex = item["regex"].replace("{look}", spec["look"]).replace("{face}", spec["face"])
        rules.append(dict(item, pattern=re.compile(regex, re.MULTILINE)))
    return rules


RULES = _compile(SPEC)


def _mask(text):
    return QUOTED.sub(lambda m: " " * len(m[0]), text)


def flag(text, rows=None):
    """Hits in the rule detector's shape: one per flagged sentence row and rule."""
    rows = sentences(text) if rows is None else rows
    seen = {}
    out = []
    for row in rows:
        view = _mask(row["text"]).rstrip()
        for rule in RULES:
            found = list(rule["pattern"].finditer(view))
            if not found:
                continue
            if rule["tier"] == "B":
                seen[rule["id"]] = seen.get(rule["id"], 0) + len(found)
                if seen[rule["id"]] <= rule.get("limit", 2):
                    continue
            out.append(
                dict(
                    row,
                    type=TYPE,
                    rule=rule["id"],
                    tier=rule["tier"],
                    severity=2 if rule["tier"] == "A" else 1,
                    source="rule",
                    match=found[0][0],
                    advice=rule["advice"],
                )
            )
    return out


def beat_runs(text):
    """Runs of three or more one-sentence narration paragraphs of twelve Han or fewer.

    Reported, not repaired: fixing a run means merging paragraphs, which the
    sentence-level repair step is not allowed to do.
    """
    spec = SPEC["beat_run"]
    runs, current = [], []
    for p in paragraphs(text):
        body = p["text"].strip()
        short = (
            not body.startswith(("“", "「", '"', "『", "#"))
            and count(body) <= spec["max_han"]
            and len(sentences(body)) == 1
            and not ONOMATOPOEIA.match(body)
        )
        if short:
            current.append(p)
            continue
        if len(current) >= spec["min_run"]:
            runs.append(current)
        current = []
    if len(current) >= spec["min_run"]:
        runs.append(current)
    return [dict(pids=[p["pid"] for p in run], text=[p["text"].strip() for p in run]) for run in runs]


def report(text):
    """Chapter summary for `python -m deai score`."""
    hits = flag(text)
    runs = beat_runs(text)
    n = count(text)
    total = len({h["sid"] for h in hits}) + len(runs)
    return dict(
        count=total,
        per_1000=round(1000 * total / n, 2) if n else 0.0,
        tier_a=sum(h["tier"] == "A" for h in hits) + len(runs),
        sentences=list(
            {
                h["sid"]: dict(sid=h["sid"], rule=h["rule"], match=h["match"], text=h["text"]) for h in reversed(hits)
            }.values()
        )[::-1],
        beat_runs=runs,
    )
