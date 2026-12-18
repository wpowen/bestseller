"""Human-calibrated statistical gate and mechanical fixes; pure functions, no model."""

from pathlib import Path

from deai import humanlike
from deai.__main__ import main
from deai.mechanics import scan

BOOK = Path(__file__).parent / "fixtures/real_library/webui/c90a804f-9291-43aa-ad98-560a6dcfb16a"

# Self-written samples. TELEGRAPHIC copies the clipped MiniMax rhythm; FLOWING the human median rhythm.
TELEGRAPHIC = "\n".join(
    ["他站起来。", "门开了。", "“走。”", "风很冷。", "她没说话。", "他像一把刀。", "雨落下来。", "“快。”"] * 60
)
FLOWING = "\n".join(
    [
        "老周把账本往柜台上一摔，说今天这批货要是再晚半个钟头到，他就得自己掏钱去补那三家的定金了，"
        "说完又觉得话说重了，掏出烟递过去一根，算是给自己找了个台阶。",
        "小伙计接了烟没点，夹在耳朵后头，低着头把散了一地的单子一张张捡起来，按日子排好，"
        "嘴里念叨着城东那家的电话打了三遍都没人接，怕是又换了号码。",
    ]
    * 25
)


def test_colon_then_quote_layout_is_one_tagged_line():
    text = "老人沉默片刻，开口道：\n“你回去吧。”"
    assert humanlike.join_colon_quote(text) == "老人沉默片刻，开口道：“你回去吧。”"
    assert humanlike.features(text)["x.zero-tag-dialogue"] == 0


def test_gate_separates_clipped_rhythm_from_flowing_prose():
    clipped, flowing = humanlike.evaluate(TELEGRAPHIC), humanlike.evaluate(FLOWING)
    assert not clipped["pass"] and clipped["breadth"] >= humanlike.BREADTH
    assert flowing["pass"], flowing["issues"][:3]


def test_simile_swap_words_are_penalised():
    swapped = FLOWING.replace("算是给自己找了个台阶", "好似给自己找了个台阶，恍如一场戏")
    issues = {x["feature"]: x for x in humanlike.evaluate(swapped)["issues"]}
    assert issues["x.simile-swap"]["penalty"] > 0


def test_compare_flags_regression_but_not_on_tiny_texts():
    assert humanlike.compare(FLOWING, TELEGRAPHIC)["regressed"]
    assert not humanlike.compare(FLOWING, FLOWING)["regressed"]
    assert not humanlike.compare("他走了。", "他走了。门开了。")["regressed"]


def test_real_minimax_chapter_fails_the_gate():
    result = humanlike.evaluate((BOOK / "chapter-001.body.md").read_text(encoding="utf-8"))
    assert not result["pass"] and result["score"] >= 15


def test_mechanics_fixes_duplicate_sentence_and_halfwidth_only():
    text = "“我这最后一步，还没走完。”我这最后一步,还没走完。”\n他问:你来了?莱恩.科斯点头。\n她喊了声“”。"
    issues, fixed = scan(text, fix=True)
    assert {i["type"] for i in issues} == {"dup", "halfwidth", "empty_quote"}
    assert fixed.split("\n")[0] == "“我这最后一步，还没走完。”"
    assert fixed.split("\n")[1] == "他问：你来了？莱恩.科斯点头。"
    assert "“”" in fixed


def test_score_command_reads_source_and_final(tmp_path, capsys):
    assert main(["score", str(BOOK)]) == 0
    out = capsys.readouterr().out
    assert "| 1 |" in out and "终稿通过" in out
    sample = tmp_path / "one.md"
    sample.write_text(TELEGRAPHIC, encoding="utf-8")
    assert main(["score", str(sample), "--strict"]) == 1


def _publish(root, polished):
    import json
    from types import SimpleNamespace

    from deai.flow import Result
    from deai.io import process

    source = root / "chapter-001.body.md"
    source.write_text(FLOWING.replace("\n", "\n\n"), encoding="utf-8")

    def client(*args, **kwargs):
        return SimpleNamespace(calls=[], estimate=lambda: 0)

    status = process(
        root, "001", source, None, "local", lambda text, ctx, llm: Result(polished, status="polished"), client
    )
    return status, json.loads((root / "final/chapter-001.deai.json").read_text())


def test_pipeline_rolls_back_a_rewrite_that_reads_more_machine_made(tmp_path):
    original = FLOWING.replace("\n", "\n\n")
    status, report = _publish(tmp_path, original.replace("，", "。"))
    gate = report["checks"]["humanlike"]
    assert gate["regressed"] and gate["after"]["score"] >= gate["before"]["score"] + 5
    assert status == "retained" and (tmp_path / "final/chapter-001.md").read_text() == original
    assert (
        dict(rollback="humanlike", before=gate["before"]["score"], after=gate["after"]["score"]) in report["warnings"]
    )


def test_pipeline_keeps_a_neutral_rewrite_and_fixes_mechanics(tmp_path):
    original = FLOWING.replace("\n", "\n\n")
    status, report = _publish(tmp_path, original.replace("算是给自己", "算是给自己,"))
    assert status == "polished" and not report["checks"]["humanlike"]["regressed"]
    assert report["mechanics"] and "," not in (tmp_path / "final/chapter-001.md").read_text()


def test_external_rewrite_is_published_through_the_same_guards(tmp_path):
    from deai.io import process

    source = FLOWING.replace("\n", "\n\n")
    (tmp_path / "chapter-001.body.md").write_text(source, encoding="utf-8")
    (tmp_path / "rewrites").mkdir()
    rewrite = tmp_path / "rewrites/chapter-001.md"

    def run():
        return process(tmp_path, "001", tmp_path / "chapter-001.body.md", None, "local", None, None, editor="external")

    final = tmp_path / "final/chapter-001.md"
    assert run() == "unchanged" and final.read_text() == source
    rewrite.write_text(source.replace("三家", "五家", 1), encoding="utf-8")  # an invented number
    assert run() == "retained" and final.read_text() == source
    rewrite.write_text(source.replace("老周", "老周头", 1).replace("小伙计接了烟", "小伙计接过烟", 1), encoding="utf-8")
    assert run() == "polished" and "接过烟" in final.read_text()
    assert run() == "cached"
    rewrite.write_text(source.replace("，", "。"), encoding="utf-8")  # reads more machine-made
    assert run() == "retained" and final.read_text() == source


def test_v24_structure_features_follow_their_definitions():
    text = "他走进门，屋里没人。\n“谁？”\n他回头。\n灯灭了。\n风停了。"
    values = humanlike.features(text)
    assert values["s.para_end_quote"] == 1 / 5
    assert values["s.shortend_run"] == 1 / 5 * 100  # only paragraphs 3-5; a dialogue-only paragraph has no narration
    assert values["s.sent_long45"] == 0
    flowing = humanlike.features(FLOWING)
    assert flowing["s.sent_long45"] > 0.5 and flowing["s.adj_diff"] > humanlike.features(TELEGRAPHIC)["s.adj_diff"]


def test_clipped_rhythm_trips_the_new_structure_bands():
    flagged = {x["feature"] for x in humanlike.evaluate(TELEGRAPHIC)["issues"]}
    assert {"s.sent_long45", "s.adj_diff", "s.shortend_run"} <= flagged


def test_jiu_hen_and_particles_are_advice_only():
    plain = FLOWING.replace("就", "便").replace("很", "极")
    result = humanlike.evaluate(plain)
    advice = {x["feature"] for x in result["gaps_to_median"]}
    assert {"x.jiu-hen", "x.particle"} <= advice
    assert not any(x["feature"] in ("x.jiu-hen", "x.particle") and x["penalty"] for x in result["issues"])


def test_stock_reaction_counts_in_narration_only():
    narrated = FLOWING.replace("算是给自己找了个台阶", "喉结滚了滚，指尖微微发颤，眼眶发红")
    spoken = FLOWING.replace("算是给自己找了个台阶", "说“我喉结滚了滚，指尖微微发颤，眼眶发红”")
    assert humanlike.features(narrated)["x.stock-reaction"] > humanlike.CALIBRATION["cap"]["x.stock-reaction"]
    assert humanlike.features(spoken)["x.stock-reaction"] == 0


def test_dry_narration_is_a_hint_without_penalty():
    issues = {x["feature"]: x for x in humanlike.evaluate(TELEGRAPHIC)["issues"]}
    assert issues["x.dry-narration"]["penalty"] == 0


def test_mechanics_reports_generation_residue_and_strips_bold():
    text = "他说**好**。\n（此处省略三百字）\n作为一个AI，我无法继续创作。\n细纲写着他走了"
    issues, fixed = scan(text, fix=True)
    assert {"bold", "placeholder", "ai-self", "meta-word", "truncated"} <= {i["type"] for i in issues}
    assert fixed.split("\n")[0] == "他说好。"
    assert not scan(FLOWING)[0]
