"""T-012.18 老道士语音:edge-tts 云健男声参数与 /api/tts 回落契约。"""
import app as appmod
import tts


def test_voice_params_are_taoist_male():
    assert tts.VOICE == "zh-CN-YunjianNeural"
    assert tts.RATE == "-15%" and tts.PITCH == "-20Hz"
    assert tts.clean_text("【结论】客官  请坐") == "。客官 请坐"


def test_tts_endpoint_returns_mp3(monkeypatch):
    monkeypatch.setattr(tts, "synthesize", lambda text: b"ID3fake-mp3")
    r = appmod.app.test_client().post("/api/tts", json={"text": "客官请坐"})
    assert r.status_code == 200 and r.mimetype == "audio/mpeg"
    assert r.data == b"ID3fake-mp3"


def test_tts_endpoint_503_for_frontend_fallback(monkeypatch):
    def boom(text):
        raise RuntimeError("offline")
    monkeypatch.setattr(tts, "synthesize", boom)
    r = appmod.app.test_client().post("/api/tts", json={"text": "客官请坐"})
    assert r.status_code == 503
    r = appmod.app.test_client().post("/api/tts", json={"text": ""})
    assert r.status_code in (400, 503)
