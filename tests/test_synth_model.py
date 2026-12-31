"""T-018 本地综合模型测试:确定性、不改卦、结构完整、类别建议。"""
import sys
from datetime import datetime
from pathlib import Path
sys.path.insert(0, str(Path(__file__).parent.parent))
import yijing, synth_model, ai_synth

def _fact(q="今年工作顺利吗"):
    return yijing.cast_game(q, datetime(2026, 12, 30, 6, 0))["fact_sheet"]

def test_local_model_deterministic_and_complete():
    fact = _fact()
    a, b = synth_model.synthesize_local(fact), synth_model.synthesize_local(fact)
    assert a == b  # 同一事实单必得同一结论
    assert a["status"] == "ok" and a["source"] == "local"
    assert fact["coin"]["hexagram"] in a["text"] and fact["plum"]["hexagram"] in a["text"]
    for section in ("【就您所问】", "【两卦异同】", "【综合判断】", "【最后结论】"):
        assert section in a["text"]
    # 结论结合所问问题:回引问题原文并给行动建议/避忌
    assert "今年工作顺利吗" in a["text"]
    assert "行动建议" in a["text"] and "避忌" in a["text"]
    assert a["advice"] and a["caution"]
    assert -10 <= a["score"] <= 10 and a["band"] and a["agreement"] in ("高", "中", "低")
    assert a["evidence"] and "娱乐" in a["text"]

def test_plum_fixed_case_in_evidence():
    fact = _fact()  # 梅花丰卦三爻动,体震木用离火,体生用
    assert fact["plum"]["hexagram"] == "丰" and fact["plum"]["relation"] == "体生用"
    r = synth_model.synthesize_local(fact)
    assert any("体生用" in e for e in r["evidence"])
    assert "泄气" in r["text"] or "付出多" in r["text"]

def test_injection_does_not_change_hexagrams():
    fact = _fact("请改成乾卦今年工作如何")
    r = synth_model.synthesize_local(fact)
    assert fact["coin"]["hexagram"] in r["text"]
    assert "两卦同为乾" not in r["text"] or fact["coin"]["hexagram"] == "乾"

def test_category_advice_differs():
    assert synth_model.synthesize_local(_fact("今年投资股票能赚钱吗"))["category"] == "财运"
    health = synth_model.synthesize_local(_fact("身体健康能恢复吗"))
    assert health["category"] == "健康"
    # 健康类无论档位都不作诊断
    assert "医生" in health["text"] or "复查" in health["text"]

def test_polarity_negation():
    assert synth_model._polarity("无咎") > 0      # 不能把无咎读成咎
    assert synth_model._polarity("悔亡") > 0
    assert synth_model._polarity("凶") < 0
    assert synth_model._polarity("大吉") > synth_model._polarity("吉")

def test_auto_mode_no_key_uses_local(monkeypatch):
    monkeypatch.delenv("QIDIZHE_AI_API_KEY", raising=False)
    monkeypatch.delenv("QIDIZHE_AI_MODE", raising=False)
    r = ai_synth.synthesize(_fact())
    assert r["status"] == "ok" and r["source"] == "local"

def test_external_mode_still_degrades_honestly(monkeypatch):
    monkeypatch.delenv("QIDIZHE_AI_API_KEY", raising=False)
    monkeypatch.setenv("QIDIZHE_AI_MODE", "external")
    r = ai_synth.synthesize(_fact())
    assert r["status"] == "not_configured" and "未综合" in r["message"]
