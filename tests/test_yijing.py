import random, sys
from datetime import datetime
from pathlib import Path
sys.path.insert(0, str(Path(__file__).parent.parent))
import yijing as Y

def test_data_complete():
    assert len(Y.DATA) == 64
    assert sum(len(h["yaoci"]) for h in Y.DATA) == 384
    assert all(all(h["yaoci"]) and h["judgment"] for h in Y.DATA)
    assert len({h["lines"] for h in Y.DATA}) == 64
    assert len(Y.BAIHUA) == 64 and all(Y.BAIHUA[h["name"]] for h in Y.DATA)

def test_trigram_mapping():
    assert Y.BY_NAME["泰"]["lines"] == "111000"
    assert Y.BY_NAME["否"]["lines"] == "000111"
    assert Y.BY_NAME["鼎"]["lines"] == "011101"
    assert Y.BY_NAME["既济"]["lines"] == "101010"
    assert Y.BY_NAME["未济"]["lines"] == "010101"
    for h in Y.DATA:
        assert h["lines"][:3] == Y.TRIGRAMS[h["lower"]][0]
        assert h["lines"][3:] == Y.TRIGRAMS[h["upper"]][0]

def test_changed_and_mutual():
    qian = Y.BY_NAME["乾"]["lines"]
    assert Y.hexagram(Y.changed(qian, [0]))["name"] == "姤"
    assert Y.hexagram(Y.changed(qian, [5]))["name"] == "夬"
    assert Y.hexagram(Y.mutual(Y.BY_NAME["既济"]["lines"]))["name"] == "未济"
    assert Y.hexagram(Y.mutual(Y.BY_NAME["泰"]["lines"]))["name"] == "归妹"

def test_wuxing_all():
    assert Y.wuxing_relation("乾", "坤") == ("用生体", "吉")
    assert Y.wuxing_relation("乾", "震") == ("体克用", "吉")
    assert Y.wuxing_relation("乾", "兑") == ("比和", "吉")
    assert Y.wuxing_relation("乾", "坎") == ("体生用", "泄气")
    assert Y.wuxing_relation("乾", "离") == ("用克体", "凶")

def test_count_chars():
    # B3 口径:只计汉字与字母数字
    assert Y.count_chars("今年工作顺利吗？") == 7
    assert Y.count_chars("abc 工作！") == 5
    assert Y.count_chars("？！。 ") == 0

def test_coin_fixed_example():
    # B1 算例:六投总和自下而上 9,8,7,6,7,8 -> 既济,动初/四,变咸
    cast = Y.coin_from_totals([9, 8, 7, 6, 7, 8])
    assert cast["lines"] == "101010" and cast["moving"] == [0, 3]
    assert Y.hexagram(cast["lines"])["name"] == "既济"
    assert Y.hexagram(Y.changed(cast["lines"], cast["moving"]))["name"] == "咸"
    # 四种总和全覆盖
    assert [Y.coin_from_totals([t] * 6)["throws"][0]["yao"] for t in (6, 7, 8, 9)] == \
        ["老阴", "少阳", "少阴", "老阳"]

def test_coin_random_consistent():
    cast = Y.coin_cast(random.Random(42))
    for i, t in enumerate(cast["throws"]):
        assert cast["lines"][i] == ("1" if t["total"] in (7, 9) else "0")
        assert (i in cast["moving"]) == (t["total"] in (6, 9))
        assert sum(3 if c == "阳" else 2 for c in t["coins"]) == t["total"]

def test_plum_fixed_example():
    # B2 算例:2026-12-30 06:00「今年工作顺利吗」7字,阴历丙午年十一月廿二卯时
    # 年支午7+月11+日22+时4=44 上卦44%8=4震;44+7=51 下卦51%8=3离 动51%6=3
    cast = Y.plum_cast(datetime(2026, 12, 30, 6, 0), Y.count_chars("今年工作顺利吗"))
    assert (cast["upper"], cast["lower"], cast["moving"]) == ("震", "离", [2])
    assert Y.hexagram(cast["lines"])["name"] == "丰"
    # 注:计划稿曾写变颐互中孚,经爻象手算纠正:丰101100三爻动->100100震;互011110大过
    assert Y.hexagram(Y.changed(cast["lines"], cast["moving"]))["name"] == "震"
    assert Y.hexagram(Y.mutual(cast["lines"]))["name"] == "大过"
    # B6:三爻动在下卦,用=离火 体=震木,木生火=体生用
    assert (cast["ti"], cast["yong"], cast["relation"]) == ("震", "离", "体生用")
    assert cast["derivation"]["total"] == 44

def test_plum_boundaries():
    # 余0按8/6:找 total+chars %8==0 且 %6==0 的字数(44+4=48)
    cast = Y.plum_cast(datetime(2026, 12, 30, 6, 0), 4)
    assert cast["lower"] == "坤" and cast["moving"] == [5]
    # 子时 23:30 属子时;春节前后年支切换
    assert Y.lunar_info(datetime(2026, 12, 30, 23, 30))["shichen"] == "子"
    assert Y.lunar_info(datetime(2026, 2, 16, 12))["year"] == 2025
    assert Y.lunar_info(datetime(2026, 2, 17, 12))["year"] == 2026
    # 闰月按本月数计:2025-07-25 阴历闰六月初一,月数仍6
    li = Y.lunar_info(datetime(2025, 7, 25, 12))
    assert li["is_leap_month"] and li["month"] == 6

def test_quci_seven_rules():
    qian, kun = Y.BY_NAME["乾"]["lines"], Y.BY_NAME["坤"]["lines"]
    assert Y.quci(qian, [])["rule"].startswith("无动爻")
    r = Y.quci(qian, [0]); assert r["texts"][0]["label"] == "乾卦初九"
    # B1 算例两爻动:既济初九、六四,以上爻(六四)为主
    r = Y.quci(Y.BY_NAME["既济"]["lines"], [0, 3])
    assert [t["label"] for t in r["texts"]] == ["既济卦初九", "既济卦六四"]
    assert r["texts"][1]["primary"] is True
    r = Y.quci(qian, [0, 1, 2]); assert r["rule"].startswith("三爻动") and r["texts"][0]["primary"]
    r = Y.quci(qian, [0, 1, 2, 3]); assert r["rule"].startswith("四爻动") and r["texts"][0]["primary"]
    r = Y.quci(qian, [0, 1, 2, 3, 4]); assert r["rule"].startswith("五爻动")
    assert "用九" in Y.quci(qian, list(range(6)))["texts"][0]["label"]
    assert "用六" in Y.quci(kun, list(range(6)))["texts"][0]["label"]
    r = Y.quci(Y.BY_NAME["泰"]["lines"], list(range(6)))
    assert r["rule"].startswith("六爻全动") and "否" in r["texts"][0]["label"]

def test_cast_game_fact_sheet():
    r = Y.cast_game("今年工作顺利吗", datetime(2026, 12, 30, 6, 0), random.Random(1))
    assert r["char_count"] == 7 and r["plum"]["hexagram"]["name"] == "丰"
    f = r["fact_sheet"]
    assert f["coin"]["hexagram"] == r["coin"]["hexagram"]["name"]
    assert f["plum"]["hexagram"] == "丰" and f["plum"]["moving"] == [3]
    assert f["coin"]["quci"] and f["plum"]["relation"] == "体生用"

def test_opening_verbatim():
    assert Y.OPENING == "客官，请坐。心里有什么事，尽管问老道。"  # T-012.22 短开场白
    assert len(Y.OPENING) <= 20
    assert Y.OPENING_ASK == "说说，您想问什么？"
