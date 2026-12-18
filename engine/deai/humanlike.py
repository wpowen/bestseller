"""Human-calibrated statistical gate for chapter prose; no model calls.

Thresholds in data/humanlike_calibration.json come from public free chapters of
ranked web novels (Qidian, JJWXC, Fanqie; 19 chapters, statistics only) set
against MiniMax and Claude drafts. A chapter fails when its score reaches 15 or
when five or more features drift at once. Leave-one-out on the corpus (rules
v2.4): 2/19 human chapters fail, 14/14 MiniMax chapters fail.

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
    # v2.3: colloquial connectives (human narration uses them, MiniMax barely does) and stock body
    # reactions (human max 0.46 per 1000 chars). Rewritten after oh-story story-deslop (MIT).
    "x.colloquial-conn": r"但是|可是|不过|虽然|因为|所以|偏偏|干脆|其实|毕竟|竟然|居然|好在|幸好|倒也|哪知道|省得|免得|结果|反正|关键是|要不然|怪不得|难怪|只是|倒是|反倒|反而|索性|压根|谁知|谁料|原本|本来|终究|总归|哪怕|就算|只好|只得|愣是|硬是",
    "x.stock-reaction": r"(?:指尖|指腹|手指|指节|手背|掌心|拳头|袖口|衣角|下唇|嘴唇|唇角|嘴角|眉头|眼底|眸光|目光|视线|肩膀|呼吸)[^。！？!?\n]{0,16}(?:轻轻|微微|缓缓|慢慢|悄然|不自觉|无意识|下意识|攥紧|收紧|一紧|一顿|一僵|绷紧)"
    r"|(?:声音|嗓音|语气)[^。！？!?\n]{0,12}(?:放轻|压低|发紧|发颤|很轻|轻了些)|(?:喉结|喉头|喉咙)[^。！？!?\n]{0,10}(?:滚|动|紧|堵|发涩|发干)"
    r"|(?:眼眶|眼圈|鼻子)[^。！？!?\n]{0,8}(?:发红|红了|发热|发酸|一酸)|抿了?下唇|抿了?抿唇|心跳漏了?一拍",
    "x.dramatic-core": r"死寂|轰然|骇然|色变|倒吸",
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
    # v2.4: structural fingerprints that held in both rounds (MiniMax vs human, then a held-out book).
    "s.para_end_quote": ("段末落在台词上的段落占比", 6, "high"),
    "s.shortend_run": ("连续三段都用短句收尾（每百段）", 6, "high"),
    "s.sent_long45": ("45 字以上长句占比", 4, "low"),
    "s.adj_diff": ("相邻两句的长度差（均值）", 4, "low"),
}
# v2.4: low-side features that only feed the advice in gaps(); topping them up has no acceptance test.
GAP_ONLY = {
    "x.jiu-hen": ("叙述里“就/很”每千字", "low"),
    "x.particle": ("句末语气词（吧/呢/嘛/罢了）每千字", "low"),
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
    "x.stock-reaction": "套路身体反应（指尖微微、喉结滚动、眼眶发红）",
}
WARN_ONLY = {"x.simile-all"}
WEIGHT = {"x.simile-swap": 4}
OVERDO = {"x.le": "“了”", "x.zhe": "“着”", "x.de": "“的”", "x.jiu-hen": "“就/很”"}
NARRATION_ONLY = (
    "r.structure.not-but",
    "r.structure.not-but-loose",
    "x.colloquial-conn",
    "x.stock-reaction",
    "x.dramatic-core",
)
# v2.3 dry narration, advice only: connectives < 1 and “的” < 30 per 1000 chars
# (human 0/19, MiniMax 9/14, held-out book 3/6).
DRY = (1.0, 30.0)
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
    # v2.4 structural fingerprints
    values["s.para_end_quote"] = sum(p.rstrip().endswith(("”", "」")) for p in paras) / max(len(paras), 1)
    short_end = []
    for paragraph in paras:
        parts = [s for s in SENTENCE.split(re.sub(r"“[^”]*”", "", paragraph)) if han(s) > 1]
        short_end.append(bool(parts) and han(parts[-1]) <= 12)
    runs = sum(a and b and c for a, b, c in zip(short_end, short_end[1:], short_end[2:]))
    values["s.shortend_run"] = runs / max(len(paras), 1) * 100
    values["s.adj_diff"] = statistics.mean(abs(a - b) for a, b in zip(lengths, lengths[1:])) if len(lengths) > 1 else 0
    values["s.sent_long45"] = sum(x >= 45 for x in lengths) / len(lengths)
    values["x.jiu-hen"] = len(re.findall(r"就|很", narration)) / k
    values["x.particle"] = len(re.findall(r"(?:吧|呢|嘛|罢了|而已|呗|啊|呀)(?=[。！？，,”])", text)) / k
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
    if values.get("x.colloquial-conn", 99) < DRY[0] and values.get("x.de", 99) < DRY[1]:
        issues.append(
            dict(
                feature="x.dry-narration",
                name="干叙述（缺可是/不过/其实/竟然这类口语连接，“的”也少）",
                value=[round(values["x.colloquial-conn"], 2), round(values["x.de"], 2)],
                limit=list(DRY),
                penalty=0.0,
                hint="人物的盘算被抽掉了，只剩动作。在人物有判断、有意外的地方补回连接，不要逐句硬加。",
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
        if key not in values:
            continue
        name, direction = (BAND[key][0], BAND[key][2]) if key in BAND else GAP_ONLY[key]
        value = values[key]
        if median and (
            (direction == "low" and value < median * (1 - relative))
            or (direction == "high" and value > median * (1 + relative))
        ):
            out.append(dict(feature=key, name=name, value=round(value, 2), human_median=median))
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
