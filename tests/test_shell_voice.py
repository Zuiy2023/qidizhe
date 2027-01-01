"""T-012.21:写实龟甲不挡投币动画 + 老道士音色确保不是女声。"""
from pathlib import Path

ROOT = Path(__file__).parent.parent
JS = (ROOT / "static/script.js").read_text(encoding="utf-8")
CSS = (ROOT / "static/style.css").read_text(encoding="utf-8")
HTML = (ROOT / "templates/index.html").read_text(encoding="utf-8")


def test_realistic_shell_image_and_pouring_clears_coins():
    assert (ROOT / "static/shell.svg").stat().st_size > 10_000
    assert (ROOT / "static/shell.png").stat().st_size > 10_000
    assert 'src="/static/shell.svg"' in HTML
    # 倾倒后龟甲退到左侧缩小,层级低于铜钱,落桌区不被遮挡
    assert ".shell.pouring" in CSS and "translate(-152px" in CSS
    assert "scale(.62)" in CSS
    assert ".coins{" in CSS and "z-index:3" in CSS
    # 铜钱从左侧壳口抛出,龟甲退开后才抛
    assert "-128 - dx" in JS and "等龟甲退开再抛币" in JS
    assert 'shell.classList.remove("pouring");\n  await sleep(140)' not in JS


def test_voice_selection_never_defaults_to_female():
    # 先判女声再判男声,避免 female 含 male 误判;名单覆盖云系/晓系等
    assert JS.index("FEMALE_HINTS.some") < JS.index("MALE_VOICES) if")
    for hint in ("yunjian", "kangkang", "云健", "康康"):
        assert hint in JS
    for hint in ("xiaoxiao", "huihui", "yaoyao", "晓晓", "慧慧", "瑶瑶", "female"):
        assert hint in JS
    # 只有一种老道士音色,无多档下拉;无确认男声时离线 Piper→云健男声,
    # 女声仅大幅压低兜底
    assert "ttsVoiceMode" not in JS and "ttsVoiceMode" not in HTML
    assert "ttsMode" not in JS
    assert 'for (const mode of ["offline", "edge"])' in JS
    assert 'pick.gender === "male"' in JS
    assert "female: {rate: .78, pitch: .32}" in JS
    assert "male: {rate: .82, pitch: .72}" in JS
    assert "unknown: {rate: .8, pitch: .5}" in JS


def test_voice_preview_button():
    assert 'id="ttsPreview"' in HTML and "试听老道士" in HTML
    assert '$("ttsPreview").addEventListener' in JS


def test_piper_postprocess_pitch_stronger():
    import tts_offline
    assert tts_offline.PITCH_FACTOR <= 0.62
