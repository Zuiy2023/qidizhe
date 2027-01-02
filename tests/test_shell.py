"""T-012.21:写实龟甲不挡投币动画。(语音测试已随 T-012.23 移除)"""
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


