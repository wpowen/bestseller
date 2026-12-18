"""Complete-proposition check: conditions, prohibitions, hedges and never-claims must survive a rewrite."""

from deai.propositions import lost

# Self-written sample in the human median rhythm, long enough for the statistical gate to run.
FLOWING = "\n".join(
    [
        "老周把账本往柜台上一摔，说今天这批货要是再晚半个钟头到，他就得自己掏钱去补那三家的定金了，"
        "说完又觉得话说重了，掏出烟递过去一根，算是给自己找了个台阶。",
        "小伙计接了烟没点，夹在耳朵后头，低着头把散了一地的单子一张张捡起来，按日子排好，"
        "嘴里念叨着城东那家的电话打了三遍都没人接，怕是又换了号码。",
    ]
    * 25
)


def kinds(source, rewrite):
    return [item["kind"] for item in lost(source, rewrite)]


def test_dropped_hedge_turns_a_guess_into_a_fact():
    source = "镜光一闪就灭了。被认错的，或许不是眼前这一面。"
    assert kinds(source, "镜光一闪就灭了。被认错的，不是眼前这一面。") == ["hedge"]
    assert kinds(source, "镜光一闪就灭了。") == ["hedge"]
    assert kinds(source, "镜光一闪就灭了。被认错的，说不定不是眼前这一面。") == []


def test_neighbouring_hedge_does_not_stand_in_for_a_dropped_one():
    source = "她或许想把残片从旧案里摘出去，或许另有缘故，他不知道。"
    assert kinds(source, "她想把残片从旧案里摘出去，或许另有缘故，他不知道。") == ["hedge"]


def test_bare_prohibition_is_tied_to_its_speaker():
    source = "顾曜庭道：“不许！”"
    assert kinds(source, "“不许！”顾曜庭喝道。") == []
    assert kinds(source, "顾曜庭喝了一声。") == ["modal"]


def test_reworded_condition_and_false_modal_pass():
    assert kinds("旧钟一旦鸣响，馆里的人都会醒。", "旧钟一响，馆里的人都会醒。") == []
    assert kinds("他舍不得走。", "他不想走。") == []
    assert kinds("只要船能靠岸，我就替你送信。", "船靠岸了，我替你送信。") == []
    assert kinds("你绝不能碰那口钟。", "你别碰那口钟。") == ["modal"]
    assert kinds("我从没见过这个人。", "我没见过这个人。") == ["never"]


def test_external_editor_retains_source_when_a_hedge_is_dropped(tmp_path):
    from deai.io import process

    source = FLOWING.replace("\n", "\n\n").replace("怕是又换了号码", "说不定又换了号码")
    (tmp_path / "chapter-001.body.md").write_text(source, encoding="utf-8")
    (tmp_path / "rewrites").mkdir()
    (tmp_path / "rewrites/chapter-001.md").write_text(source.replace("说不定又换了号码", "又换了号码"), encoding="utf-8")
    status = process(tmp_path, "001", tmp_path / "chapter-001.body.md", None, "local", None, None, editor="external")
    assert status == "retained" and (tmp_path / "final/chapter-001.md").read_text() == source
    report = (tmp_path / "final/chapter-001.deai.json").read_text(encoding="utf-8")
    assert "proposition_lost:hedge" in report
