import io, struct, wave
import share, tts_offline


def test_share_whitelist_and_rating():
    feats = {"category": "事业", "coin_hexagram": "丰", "plum_hexagram": "随",
             "relation": "体生用", "band": "胶着", "score": 1.2, "moving": [4],
             "question": "我的秘密问题", "name": "张三", "ip": "1.2.3.4"}
    rec = share.build_share_record(feats, "准", rating="好",
                                   comment="挺准,电话13800138000别外传")
    assert rec["rating"] == "好" and rec["moving"] == [4]
    assert "question" not in rec and "name" not in rec and "ip" not in rec
    assert "13800138000" not in rec["comment"] and "***" in rec["comment"]
    assert rec["fingerprint"]


def test_share_rejects_bad_rating():
    try:
        share.build_share_record({}, "准", rating="五星")
        assert False
    except ValueError:
        pass


def test_offline_postprocess_pitch_down():
    buf = io.BytesIO()
    with wave.open(buf, "wb") as w:
        w.setnchannels(1); w.setsampwidth(2); w.setframerate(22050)
        w.writeframes(struct.pack("<2205h", *([1000] * 2205)))
    out = tts_offline.postprocess_wav(buf.getvalue())
    with wave.open(io.BytesIO(out), "rb") as w:
        assert w.getnframes() > 2205  # 降调拉长
        assert w.getframerate() == 22050


def test_feedback_no_consent_no_share():
    import app as appmod
    c = appmod.app.test_client()
    r = c.post("/api/cast", json={"question": "今年工作顺利吗",
                                  "datetime": "2026-12-30T06:00:00"}).get_json()
    fb = c.post("/api/feedback", json={"cast_id": r["cast_id"],
                                       "feedback": "accurate"}).get_json()
    assert fb["ok"] and "share_record" not in fb
    r2 = c.post("/api/cast", json={"question": "今年工作顺利吗",
                                   "datetime": "2026-12-30T06:00:00"}).get_json()
    fb2 = c.post("/api/feedback", json={"cast_id": r2["cast_id"],
                                        "feedback": "accurate",
                                        "share_consent": True, "rating": "一般",
                                        "comment": "还行"}).get_json()
    assert fb2["share_record"]["rating"] == "一般"
    assert fb2["share_record"]["comment"] == "还行"


def test_share_consent_default_checked_opt_out():
    js = open("static/script.js", encoding="utf-8").read()
    assert 'id="shareConsent" checked' in js
    assert "不同意请取消勾选" in js
    doc = open("数据与免责说明.md", encoding="utf-8").read()
    assert "默认开启" in doc and "不同意" in doc
