"""`python -m deai score`: the human-calibrated gate for a chapter file or a whole book."""

import json
from pathlib import Path
import re

from .humanlike import evaluate
from .mechanics import scan
from .sentence_flags import report as sentence_report


def _chapters(book):
    found = {}
    for path in sorted(Path(book).iterdir()):
        match = re.fullmatch(r"chapter-(\d{3,})(\.body)?\.md", path.name)
        if match and path.is_file() and (match[1] not in found or match[2]):
            found[match[1]] = path
    return sorted(found.items(), key=lambda item: int(item[0]))


def rows(target):
    """One row per chapter: the source draft and, when present, the de-AI final."""
    target = Path(target)
    pairs = [("001", target)] if target.is_file() else _chapters(target)
    out = []
    for number, source in pairs:
        final = None if target.is_file() else target / "final" / f"chapter-{number}.md"
        raw = source.read_text(encoding="utf-8")
        row = dict(
            chapter=number, file=source.name, source=evaluate(raw), mechanics=scan(raw)[0], flags=sentence_report(raw)
        )
        if final is not None and final.is_file():
            text = final.read_text(encoding="utf-8")
            row.update(final=evaluate(text), final_mechanics=scan(text)[0], final_flags=sentence_report(text))
        out.append(row)
    return out


def _cell(result):
    if not result:
        return "—"
    mark = "通过" if result["pass"] else ("不通过（局部窗口超标）" if result["windows"] else "不通过")
    return f"{result['score']} / {result['breadth']}项 {mark}"


def markdown(table, title):
    lines = [
        f"# {title}：人写统计门槛",
        "",
        "分数 <15 且偏离项 <5 且没有超标的 1500 字窗口才算通过。门槛只看用词与节奏，不看情节和人物。",
        "可疑句是逐句查的模型套话（人写章节约 0.1 处/千字），整章通过也可能还有。",
        "",
        "| 章 | 原稿 分/偏离 | 终稿 分/偏离 | 终稿主要问题 | 机械缺陷 原→终 | 可疑句 原→终 |",
        "|---|---|---|---|---|---|",
    ]
    for row in table:
        shown = row.get("final") or row["source"]
        top = "、".join(x.get("name", x["feature"]) for x in shown["issues"][:3] if x["penalty"] > 0) or "—"
        mech = (
            f"{len(row['mechanics'])}→{len(row['final_mechanics'])}" if "final" in row else str(len(row["mechanics"]))
        )
        flags = (
            f"{row['flags']['count']}→{row['final_flags']['count']}" if "final" in row else str(row["flags"]["count"])
        )
        lines.append(
            f"| {int(row['chapter'])} | {_cell(row['source'])} | {_cell(row.get('final'))} | {top} | {mech} | {flags} |"
        )
    finals = [row["final"] for row in table if "final" in row]
    if finals:
        lines += ["", f"终稿通过 {sum(r['pass'] for r in finals)}/{len(finals)} 章。"]
    advice = [
        f"- 第{int(row['chapter'])}章："
        + "；".join(f"{g['name']} {g['value']}→{g['human_median']}" for g in shown["gaps_to_median"])
        for row in table
        if (shown := row.get("final") or row["source"])["gaps_to_median"]
    ]
    listed = [
        f"- 第{int(row['chapter'])}章「{x['match']}」{x['text'][:40]}"
        for row in table
        for x in (row.get("final_flags") or row["flags"])["sentences"][:5]
    ]
    if listed:
        lines += ["", "可疑句（每章最多列 5 句）：", *listed]
    if advice:
        lines += ["", "离人写中位数还差（不扣分，不要为追中位数改掉人物的说话方式）：", *advice]
    return "\n".join(lines) + "\n"


def main(args):
    table = rows(args.target)
    if args.json:
        for row in table:
            print(json.dumps(row, ensure_ascii=False))
    else:
        report = markdown(table, Path(args.target).stem)
        print(report, end="")
        if args.write and Path(args.target).is_dir():
            out = Path(args.target) / "final" / "HUMANLIKE.md"
            out.parent.mkdir(parents=True, exist_ok=True)
            out.write_text(report, encoding="utf-8")
    shown = [row.get("final") or row["source"] for row in table]
    return int(args.strict and not all(r["pass"] for r in shown))
