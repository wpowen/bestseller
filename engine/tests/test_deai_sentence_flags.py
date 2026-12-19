"""Sentence-level AI tells (rules v2.5); pure functions, no model."""

from pathlib import Path

from deai import sentence_flags
from deai.humanlike_report import rows
from deai.rules import detect

BOOK = Path(__file__).parent / "fixtures/real_library/webui/c90a804f-9291-43aa-ad98-560a6dcfb16a"

# Self-written sentences in the shape of the MiniMax beats the rules target.
BEATS = "\n".join(
    [
        "白寄南眼神微微一变，随即抬手把她推开。",
        "拍卖师脸色一变。",
        "他沉默片刻：“你擦到它了。”",
        "头顶传来一声闷响。",
        "那不是灯，是一只眼睛。",
        "身后只剩风声，以及她一声极轻的笑。",
    ]
)
# Self-written narration in the shape of the human reference chapters.
PLAIN = (
    "老周把账本往柜台上一摔，说今天这批货要是再晚半个钟头到，他就得自己掏钱去补那三家的定金了。\n"
    "小伙计接了烟没点，夹在耳朵后头，低着头把散了一地的单子一张张捡起来，按日子排好。\n"
    "他忽然想起城东那家的电话打了三遍都没人接，怕是又换了号码。"
)


def test_each_stock_beat_is_flagged_once_per_rule():
    rules = {h["rule"] for h in sentence_flags.flag(BEATS)}
    assert {
        "beat.gaze-shift",
        "fill.time-jump",
        "beat.face-shift",
        "beat.silence",
        "fill.sound-beat",
        "shape.that-is-not",
        "shape.afterglow",
    } <= rules
    assert all(h["advice"] and h["type"] == "machine_beat" for h in sentence_flags.flag(BEATS))


def test_plain_narration_and_a_single_suddenly_are_not_flagged():
    assert sentence_flags.flag(PLAIN) == []


def test_tier_b_flags_only_the_overflow():
    text = "\n".join(f"第{i}个人忽然站起来。" for i in range(5))
    hits = [h for h in sentence_flags.flag(text) if h["rule"] == "soft.suddenly"]
    assert [h["sid"] for h in hits] == ["S4", "S5"]


def test_dialogue_is_masked_so_character_speech_is_kept():
    assert sentence_flags.flag("“那不是灯，是一只眼睛。”她说。") == []


def test_beat_runs_skip_onomatopoeia_and_dialogue():
    run = "他抬脚便踹。\n门没动。\n第二脚落下。\n他退了一步。"
    assert len(sentence_flags.beat_runs(run)) == 1
    assert sentence_flags.beat_runs("轰！\n砰！\n“走。”\n门开了。") == []


def test_detect_puts_sentence_flags_first_so_repair_reaches_them():
    hits = detect(BEATS)
    assert hits[0]["type"] == "machine_beat"
    assert {h["sid"] for h in hits if h["type"] == "machine_beat"} >= {"S1", "S2", "S3"}


def test_score_report_lists_suspect_sentences_on_a_real_chapter():
    table = rows(BOOK)
    assert all("flags" in row for row in table)
    assert sum(row["flags"]["count"] for row in table) >= 20
