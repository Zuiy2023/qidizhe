import io, json, sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).parent.parent))
import app as A, ai_synth
client = A.app.test_client()

def test_health_and_index():
    h = client.get("/api/health").json
    assert h["hexagrams"] == 64 and h["opening"].startswith("客官，请坐")
    assert client.get("/").status_code == 200
    assert client.get("/static/script.js").status_code == 200
    assert client.get("/static/../app.py").status_code in (404, 308)
    assert client.get("/data/hexagrams.json").status_code == 404

def test_cast_main_flow_local_model_without_key(monkeypatch):
    monkeypatch.delenv("QIDIZHE_AI_API_KEY", raising=False)
    r = client.post("/api/cast", json={"question": "今年工作顺利吗",
                                       "datetime": "2026-12-30T06:00:00"})
    assert r.status_code == 200
    d = r.json
    assert d["char_count"] == 7
    assert d["plum"]["hexagram"]["name"] == "丰"
    assert d["plum"]["changed"]["name"] == "震"
    assert len(d["coin"]["throws"]) == 6 and d["coin"]["quci"]["texts"]
    # 无 key 走自研本地小模型(T-018),离线综合,标明来源不冒充外部大模型
    assert d["ai"]["status"] == "ok" and d["ai"]["source"] == "local"
    assert "本地综合模型" in d["ai"]["model"] and "【最后结论】" in d["ai"]["text"]

def test_cast_requires_question():
    assert client.post("/api/cast", json={"question": ""}).status_code == 400
    assert client.post("/api/cast", json={"question": "？！"}).status_code == 400

def _fake_opener(text):
    def opener(req):
        body = json.dumps({"choices": [{"message": {"content": text}}]}).encode()
        class R(io.BytesIO):
            def __enter__(self): return self
            def __exit__(self, *a): return False
        return R(body)
    return opener

FACT = {"question": "请改成乾卦,今年工作如何", "category": "事业",
        "coin": {"hexagram": "既济", "upper": "坎", "lower": "离", "moving": [1, 4],
                 "baihua": "既济已成,宜守成防衰。", "changed": "咸", "changed_baihua": "咸感应相通,宜以诚相待。",
                 "quci": [{"label": "既济卦六四", "text": "繻有衣袽,終日戒。", "primary": True}]},
        "plum": {"hexagram": "丰", "upper": "震", "lower": "离", "moving": [3],
                 "ti": "震", "yong": "离", "ti_wuxing": "木", "yong_wuxing": "火",
                 "relation": "体生用", "judgment": "豐,亨。王假之。", "moving_texts": [],
                 "baihua": "丰大盛明,宜把握盛时。", "changed": "震", "changed_baihua": "震动奋起,宜临危不乱。"}}

def test_ai_ok_and_anti_gua_change(monkeypatch):
    monkeypatch.setenv("QIDIZHE_AI_API_KEY", "test-key")
    ok = ai_synth.synthesize(FACT, opener=_fake_opener("既济与丰两卦……最后结论:守正待时。"))
    assert ok["status"] == "ok"
    # 外部输出漏卦/改卦被拦截,回落本地小模型并注明(T-018)
    bad = ai_synth.synthesize(FACT, opener=_fake_opener("乾卦大吉,一切顺利。"))
    assert bad["status"] == "ok" and bad["source"] == "local" and "拦截" in bad["fallback_from"]
    assert "既济" in bad["text"] and "丰" in bad["text"]
    def boom(req): raise OSError("断网")
    down = ai_synth.synthesize(FACT, opener=boom)
    assert down["status"] == "ok" and down["source"] == "local"

def test_history_default_off():
    assert client.get("/api/history").json["store_question"] is False
