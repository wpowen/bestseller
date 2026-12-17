"""Human-calibrated statistical gate for chapter prose; no model calls.

Thresholds in data/humanlike_calibration.json come from public free chapters of
ranked web novels (Qidian, JJWXC, Fanqie; 19 chapters, statistics only) set
against MiniMax and Claude drafts. A chapter fails when its score reaches 15 or
when five or more features drift at once. Leave-one-out on the corpus: 2/19
human chapters fail, 12/14 MiniMax chapters fail.

The gate measures surface texture only (wording, sentence and paragraph rhythm).
It says nothing about plot, character or facts, and a pass is not a reading.
"""

import json
from pathlib import Path
import re
import statistics

DATA = Path(__file__).resolve().parent / "data"
SHORT_LIMIT = 1500
WINDOW = 1500
PASS_SCORE = 15
BREADTH = 5
MIN_GATE_CHARS = 800  # below this the statistics are noise; the gate records but never rolls back

EXTRA = {
    "x.not-like-pair": r"不像[^，。！？\n]{1,12}[，,]\s*也不像",
    "x.not-x-also-not": r"不是[^，。！？\n]{1,12}[，,]\s*也不(?:是|像)",
    "x.first-look-then": r"先(?:看|望|扫)[^，。！？\n]{1,10}[，,]\s*再(?:看|望|扫)",
    "x.slowly": r"缓缓",
    "x.suddenly": r"猛地|猛然|骤然|陡然|蓦地",
    "x.one-word-para": r"(?m)^[\u4e00-\u9fff]{1,3}[。！？…]*$",
    "x.like": r"像(?!是)",
    "x.simile-all": r"像(?!是)|仿佛|宛如|犹如|宛若|恍若|好似|好像|恍如|如同|似的|一般(?=[，。！？])",
    "x.simile-swap": r"好比|好似|恍如|宛如",
    "x.press": r"压(?:在|着|住|低|下来)",
    "x.no-reply": r"没有(?:回答|说话|接话|回应|作声|出声)",
    "x.sound-only": r"(?m)^[\u4e00-\u9fff]{1,2}[。！]$",
    "x.colon-dialogue": r"[道说问喊笑]：“",
    "x.zero-tag-dialogue": r"(?m)^“[^”]*”$",
    "x.nod": r"点了点头|摇了摇头|点点头|摇摇头",
    "x.de": r"的",
    "x.le": r"了",
    "x.zhe": r"着",
    "x.di-adv": r"[\u4e00-\u9fff]地(?=[\u4e00-\u9fff])",
    "x.ellipsis": r"……|\.\.\.",
    "x.exclaim": r"[！!]",
    "x.question": r"[？?]",
    "x.semicolon": r"；",
    "x.quote-corner": r"「|」",
    "x.cheng-yu-4": r"(?:一字一顿|若有所思|不动声色|面无表情|若隐若现|如释重负)",
    "x.numbers": r"[0-9０-９]+|[一二三四五六七八九十百千万两]+(?:个|块|分钟|秒|点|天|年|次|步|名|人|米|里)",
}
# Rhythm bands: penalise only the side MiniMax and Claude drift to.
BAND = {
    "s.sent_mean": ("句子平均字数", 10, "low"),
    "s.comma_per_sent": ("每句逗号数", 10, "low"),
    "s.para_short_ratio": ("10字以内短段占比", 8, "high"),
    "s.para_mean": ("段落平均字数", 6, "low"),
    "x.de": ("“的”每千字", 6, "low"),
    "x.le": ("“了”每千字", 6, "low"),
    "x.di-adv": ("“X地”状语每千字", 6, "high"),
    "r.structure.simile-density": ("比喻词每千字", 6, "high"),
}
NAMES = {
    "x.like": "“像”每千字",
    "x.simile-swap": "好比/好似/恍如/宛如",
    "x.zero-tag-dialogue": "无说话人的整段对白",
    "x.one-word-para": "三字以内独立成段",
    "x.zhe": "“着”每千字",
    "x.press": "“压”字动作",
    "x.suddenly": "猛地/骤然类",
    "x.no-reply": "没有回答/没有说话",
    "x.semicolon": "分号",
    "x.slowly": "缓缓",
    "x.first-look-then": "先看…再看…",
    "x.not-like-pair": "不像…也不像…",
    "x.not-x-also-not": "不是…也不是…",
}
WARN_ONLY = {"x.simile-all"}
WEIGHT = {"x.simile-swap": 4}
OVERDO = {"x.le": "“了”", "x.zhe": "“着”", "x.de": "“的”"}
NARRATION_ONLY = ("r.structure.not-but", "r.structure.not-but-loose")
SENTENCE = re.compile(r"(?<=[。！？!?…])(?![”’」』])|(?<=[。！？!?…][”’」』])")


def _load():
    upstream = json.loads((DATA / "humanlike_rules.json").read_text(encoding="utf-8"))
    rules, severity, hints = {}, {}, {}
    for rule in upstream["rules"]:
        pattern = rule.get("pattern") or rule.get("match")
        if not pattern:
            continue
        key = "r." + rule["id"]
        try:
            rules[key] = re.compile(pattern, (re.M if rule.get("multiline") else 0) | re.M)
        except re.error:
            continue
        severity[key] = {"high": 3, "medium": 2, "low": 1}.get(rule.get("severity"), 1)
        hints[key] = rule.get("hint", "")
        NAMES.setdefault(key, rule.get("name") or key)
    rules.update({key: re.compile(value) for key, value in EXTRA.items()})
    calibration = json.loads((DATA / "humanlike_calibration.json").read_text(encoding="utf-8"))
    return rules, severity, hints, calibration


RULES, SEVERITY, HINTS, CALIBRATION = _load()


def han(text):
    return len(re.findall(r"[\u4e00-\u9fff]", text))


def prose(raw):
    """Body text without YAML front matter, headings or blank lines."""
    if raw.startswith("---"):
        parts = raw.split("---", 2)
        if len(parts) == 3:
            raw = parts[2]
    lines = [line.strip() for line in raw.splitlines()]
    return "\n".join(line for line in lines if line and not line.startswith("#"))


def join_colon_quote(text):
    """Join a paragraph ending in a colon with the quoted line that follows it."""
    return re.sub(r"([：:])[ \t\u3000]*\n+[ \t\u3000]*(“)", r"\1\2", text)


def sentences(text):
    return [s.strip() for p in text.split("\n") for s in SENTENCE.split(p) if han(s.strip())]


def features(text):
    text = join_colon_quote(text)
    n = max(han(text), 1)
    k = n / 1000
    narration = re.sub(r"“[^”]*”", "", text)
    values = {"chars": n}
    for name, rx in RULES.items():
        values[name] = len(rx.findall(narration if name in NARRATION_ONLY else text)) / k
    paras = [p for p in text.split("\n") if han(p)]
    rows = sentences(text)
    lengths = [han(s) for s in rows] or [0]
    sizes = [han(p) for p in paras] or [0]
    values["s.sent_mean"] = statistics.mean(lengths)
    values["s.para_mean"] = statistics.mean(sizes)
    values["s.para_short_ratio"] = sum(x <= 10 for x in sizes) / len(sizes)
    values["s.comma_per_sent"] = (text.count("，") + text.count(",")) / max(len(rows), 1)
    quoted = re.findall(r"“[^”]*”", text)
    values["s.dialogue_ratio"] = sum(han(x) for x in quoted) / n
    return values


def chunks(text, size):
    out, current, total = [], [], 0
    for paragraph in text.split("\n"):
        current.append(paragraph)
        total += han(paragraph)
        if total >= size:
            out.append("\n".join(current))
            current, total = [], 0
    if total >= size * 0.6:
        out.append("\n".join(current))
    return out


def score(values, calibration):
    issues = []
    total = 0.0
    for key, (low, high) in calibration["band"].items():
        value = values[key]
        name, weight, direction = BAND[key]
        span = max(high - low, 1e-6)
        if value < low and direction == "low":
            distance, side = (low - value) / span, "偏低"
        elif value > high and direction == "high":
            distance, side = (value - high) / span, "偏高"
        else:
            continue
        penalty = min(distance, 2.0) * weight
        total += penalty
        issues.append(
            dict(
                feature=key,
                name=name,
                value=round(value, 2),
                human_range=[low, high],
                side=side,
                penalty=round(penalty, 1),
            )
        )
    for key, cap in calibration["cap"].items():
        value = values.get(key, 0)
        if value > cap:
            weight = WEIGHT.get(key, SEVERITY.get(key, 2))
            penalty = 0.0 if key in WARN_ONLY else min((value - cap) * weight * 4, 15)
            total += penalty
            issues.append(
                dict(
                    feature=key,
                    name=NAMES.get(key, key),
                    value=round(value, 2),
                    cap=cap,
                    penalty=round(penalty, 1),
                    hint=HINTS.get(key, ""),
                )
            )
    for key, limit in calibration.get("overdo", {}).items():
        if values.get(key, 0) > limit:
            issues.append(
                dict(
                    feature=key,
                    name=OVERDO[key] + "每千字（改过头）",
                    value=round(values[key], 2),
                    human_p90=limit,
                    penalty=0.0,
                    hint="比九成人写章节都多，多半是改写时补多了。",
                )
            )
    issues.sort(key=lambda row: -row["penalty"])
    return min(100.0, round(total, 1)), issues


def breadth(issues):
    return sum(row["penalty"] > 0 for row in issues)


def grade(value, spread=0):
    if value >= PASS_SCORE:
        return "轻度AI味" if value < 35 else ("明显AI味" if value < 60 else "重度AI味")
    return "轻度AI味（多项偏离）" if spread >= BREADTH else "人写区间"


def gaps(values, calibration, relative=0.15):
    """Rhythm features still on the AI side of the human median; advice only."""
    out = []
    for key, median in calibration.get("median", {}).items():
        value, direction = values[key], BAND[key][2]
        if median and (
            (direction == "low" and value < median * (1 - relative))
            or (direction == "high" and value > median * (1 + relative))
        ):
            out.append(dict(feature=key, name=BAND[key][0], value=round(value, 2), human_median=median))
    return out


def evaluate(raw, calibration=None):
    """Score one chapter. Returns a JSON-safe dict; `pass` is the gate."""
    calibration = calibration or CALIBRATION
    text = prose(raw)
    values = features(text)
    short = values["chars"] < SHORT_LIMIT and "short" in calibration
    table = calibration["short"] if short else calibration
    total, issues = score(values, table)
    spread = breadth(issues)
    windows = []
    if not short and "win" in calibration and values["chars"] >= int(1.6 * WINDOW):
        for number, part in enumerate(chunks(text, WINDOW), 1):
            part_score, part_issues = score(features(part), calibration["win"])
            if part_score >= PASS_SCORE:
                windows.append(dict(window=number, score=part_score, top=[x["feature"] for x in part_issues[:3]]))
    return {
        "chars": values["chars"],
        "score": total,
        "breadth": spread,
        "grade": grade(total, spread),
        "pass": total < PASS_SCORE and spread < BREADTH and not windows,
        "short_text": short,
        "windows": windows,
        "gaps_to_median": gaps(values, table),
        "issues": issues,
    }


def compare(before_text, after_text, tolerance=5.0):
    """Gate a rewrite against its source: a rewrite must not read more machine-made."""
    before, after = evaluate(before_text), evaluate(after_text)
    regressed = min(before["chars"], after["chars"]) >= MIN_GATE_CHARS and (
        (before["pass"] and not after["pass"]) or after["score"] >= before["score"] + tolerance
    )
    return dict(before=_brief(before), after=_brief(after), regressed=regressed)


def _brief(row):
    keep = ("chars", "score", "breadth", "grade", "pass", "windows")
    return dict({k: row[k] for k in keep}, top=[x.get("name", x["feature"]) for x in row["issues"][:4]])
