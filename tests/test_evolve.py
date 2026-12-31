"""T-019 可进化机制测试:小步更新/上下限/试用淘汰/回滚重置/不存原文。"""
import json, sys
from datetime import datetime
from pathlib import Path
sys.path.insert(0, str(Path(__file__).parent.parent))
import pytest
import yijing, synth_model, evolve

@pytest.fixture(autouse=True)
def _tmp_state(tmp_path, monkeypatch):
    monkeypatch.setenv("QIDIZHE_EVOLUTION_FILE", str(tmp_path / "evolution.json"))
    monkeypatch.delenv("QIDIZHE_AI_API_KEY", raising=False)
    return tmp_path

def _features(q="今年工作顺利吗"):
    fact = yijing.cast_game(q, datetime(2026, 12, 30, 6, 0))["fact_sheet"]
    r = synth_model.synthesize_local(fact)
    return {**r["features"], "band": r["band"], "score": r["score"]}

def test_small_step_and_bounds():
    before = evolve.current_weights()
    r = evolve.record_feedback(_features(), "accurate")
    assert r["ok"] and r["generation"] == 1
    for k, d in r["delta"].items():
        assert abs(d) <= evolve.MAX_DELTA  # 单次反馈带不偏
        lo, hi = synth_model.WEIGHT_BOUNDS[k]
        assert lo <= r["weights"][k] <= hi
    assert r["weights"] != before
    # 连刷 200 次正反馈也夹在上下限内
    for _ in range(200):
        evolve.record_feedback(_features(), "accurate")
    for k, v in evolve.current_weights().items():
        lo, hi = synth_model.WEIGHT_BOUNDS[k]
        assert lo <= v <= hi

def test_neutral_no_weight_change():
    before = evolve.current_weights()
    r = evolve.record_feedback(_features(), "neutral")
    assert r["delta"] == {} and evolve.current_weights() == before

def test_trial_eliminate_and_promote():
    # 先形成一条正向经验,再用 3 次同类负反馈评估 -> 命中率 0,淘汰并撤销
    evolve.record_feedback(_features(), "accurate")
    w_after_first = evolve.current_weights()
    for _ in range(3):
        evolve.record_feedback(_features(), "inaccurate")
    st = evolve.status()
    assert st["experiences"]["eliminated"] >= 1
    # 淘汰撤销后权重不应停留在第一次强化后的值
    assert evolve.current_weights() != w_after_first
    # 同向反馈评估 -> 转正式
    evolve.reset()
    evolve.record_feedback(_features(), "accurate")
    for _ in range(3):
        evolve.record_feedback(_features(), "accurate")
    assert evolve.status()["experiences"]["active"] >= 1

def test_rollback_and_reset():
    evolve.record_feedback(_features(), "accurate")
    changed = evolve.current_weights()
    assert changed != synth_model.DEFAULT_WEIGHTS
    r = evolve.rollback()
    assert r["ok"] and evolve.current_weights() == synth_model.DEFAULT_WEIGHTS
    assert evolve.rollback()["ok"] is False  # 无上一版时明示
    evolve.record_feedback(_features(), "inaccurate")
    evolve.reset()
    assert evolve.current_weights() == synth_model.DEFAULT_WEIGHTS
    assert evolve.status()["feedback_count"] == 0

def test_no_question_text_stored(_tmp_state):
    q = "我的秘密问题不要存下来"
    evolve.record_feedback(_features(q), "accurate")
    raw = (_tmp_state / "evolution.json").read_text(encoding="utf-8")
    assert q not in raw and "秘密" not in raw
    data = json.loads(raw)
    assert data["experiences"][0]["coin_hexagram"]  # 只存结构化信息

def test_evolution_does_not_change_hexagrams():
    fact = yijing.cast_game("今年工作顺利吗", datetime(2026, 12, 30, 6, 0))["fact_sheet"]
    base = synth_model.synthesize_local(fact)
    evolved = synth_model.synthesize_local(fact, {k: v * 2 for k, v in synth_model.DEFAULT_WEIGHTS.items()})
    assert fact["coin"]["hexagram"] in evolved["text"]
    assert fact["plum"]["hexagram"] in evolved["text"]
    assert base["features"]["coin_hexagram"] == evolved["features"]["coin_hexagram"]

def test_feedback_api_once_per_cast():
    import app as A
    client = A.app.test_client()
    d = client.post("/api/cast", json={"question": "今年工作顺利吗",
                                       "datetime": "2026-12-30T06:00:00"}).json
    assert d["cast_id"] and d["evolution"]["store_question"] is False
    r = client.post("/api/feedback", json={"cast_id": d["cast_id"], "feedback": "accurate"})
    assert r.status_code == 200 and r.json["ok"]
    again = client.post("/api/feedback", json={"cast_id": d["cast_id"], "feedback": "accurate"})
    assert again.status_code == 400  # 一局只能反馈一次,防刷
    assert client.get("/api/evolution").json["feedback_count"] == 1
    assert client.post("/api/evolution/rollback").json["ok"]
    assert client.post("/api/evolution/reset").json["ok"]
    assert client.get("/api/evolution").json["feedback_count"] == 0
