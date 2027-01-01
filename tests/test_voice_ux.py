"""T-012.22 语音交互体感:短开场白/状态机/实时字幕/打断/精华播报/重试引导。"""
from pathlib import Path
import yijing

ROOT = Path(__file__).parent.parent
JS = (ROOT / "static/script.js").read_text(encoding="utf-8")
CSS = (ROOT / "static/style.css").read_text(encoding="utf-8")
HTML = (ROOT / "templates/index.html").read_text(encoding="utf-8")


def test_short_opening():
    assert yijing.OPENING == "客官，请坐。心里有什么事，尽管问老道。"
    assert len(yijing.OPENING + yijing.OPENING_ASK) <= 30  # 语音10秒内
    assert yijing.OPENING in JS and yijing.OPENING_ASK in JS
    assert "尘世纷扰" not in JS


def test_voice_state_machine_and_caption():
    for s in ('"listening"', '"recognizing"', '"speaking"', "setVoiceState", "voiceCaption"):
        assert s in JS
    assert 'id="voiceCaption"' in HTML and "voice-caption" in CSS
    assert "聆听中" in JS and "识别中" in JS and "播报中" in JS
    assert "正在起卦，请稍候" in JS  # 说完自动起卦等待提示
    assert "min-height:60px" in CSS  # 大按钮


def test_interrupt_and_essence_and_retry():
    assert "点任意处可打断" in JS and "speakStartedAt" in JS
    assert "essenceOf(ai)" in JS and "speak(ai.text)" not in JS  # 只读精华不全篇
    assert "朗读结论精华" in JS
    assert "再说一次" in JS and "micRetry" in JS  # 失败重试引导
