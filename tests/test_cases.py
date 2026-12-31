"""T-012.14 案例库与模型校准测试。"""
import json, sys
from datetime import datetime
from pathlib import Path
sys.path.insert(0, str(Path(__file__).parent.parent))
import synth_model, yijing

CASES = json.loads((Path(__file__).parent.parent / "data/cases.json")
                   .read_text(encoding="utf-8"))["cases"]

def test_case_db_schema_and_coverage():
    assert 80 <= len(CASES) <= 120
    fields = {"id", "title", "method", "category", "question_type", "hexagram",
               "changed", "moving_lines", "ti_yong_relation", "judgment_points",
               "outcome", "outcome_tendency", "source_url", "source_type",
               "credibility"}
    for c in CASES:
        assert fields <= set(c), c["title"]
        assert c["source_url"].startswith("http")
        assert len(c["judgment_points"]) <= 80  # 摘要不复制原文
        assert all(1 <= m <= 6 for m in c["moving_lines"])
    cats = {c["category"] for c in CASES}
    assert {"事业", "财运", "感情", "健康", "寻物"} <= cats
    assert {c["source_type"] for c in CASES} >= {"古籍", "现代案例"}

def test_relation_calibration_direction():
    # 案例校准:用克体强负保留,体克用/体生用软化,用生体防过乐观
    w = synth_model._RELATION_WEIGHT
    assert w["用克体"] < w["体生用"] < 0 < w["体克用"] < w["比和"] <= w["用生体"]
    assert w["体克用"] < 1.0 and w["用生体"] < 2.0

def test_question_type_and_case_analogy():
    fact = yijing.cast_game("今年跳槽还是留守好", datetime(2026, 12, 30, 6, 0))["fact_sheet"]
    r = synth_model.synthesize_local(fact)
    assert r["question_type"] == "二选一" and "二选一" in r["text"]
    fact2 = yijing.cast_game("手机丢了在哪能找到吗", datetime(2026, 12, 30, 6, 0))["fact_sheet"]
    r2 = synth_model.synthesize_local(fact2)
    assert r2["question_type"] == "寻物方位"
    if r2["case_ref"]:
        assert "案例类比" in r2["text"] and "只作类比" in r2["text"]

def test_v22_features_and_structure():
    fact = yijing.cast_game("手机丢了在哪能找到吗", datetime(2027, 1, 1, 10, 0))["fact_sheet"]
    r = synth_model.synthesize_local(fact)
    assert r["model_version"] == "2.3"  # T-012.16 话术去生硬
    assert "客官" in r["text"] and "老道" in r["text"]  # 当面说话口吻
    assert "方位" in r["text"] and "短期" in r["text"] and "长期" in r["text"]
    assert "风险提示" in r["text"] and r["hints"]
    assert abs(r["features"]["wang_adj"]) <= 0.45
    assert abs(r["features"]["trend_adj"]) <= 0.6
    # 旺衰表完整:每季五五行齐全
    for season, table in synth_model._WANG.items():
        assert set(table) == {"木", "火", "土", "金", "水"}, season
