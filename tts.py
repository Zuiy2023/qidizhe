"""老道士语音(T-012.18):开源 edge-tts 客户端合成沉稳男声。

选型:edge-tts 为开源客户端(LGPL-3.0/MIT),调用微软 Edge 在线语音服务,
音色 zh-CN-YunjianNeural(云健,沉稳男声),语速 -15%、音调 -20Hz 营造
苍老沉稳感。需联网,朗读文本会发到微软语音服务;连不上/未装时抛
RuntimeError,由前端回落浏览器离线调参音色。Piper 中文音色以女声为主
(huayan/xiao_ya,chaowen 由 xiao_ya 微调),Kokoro 中文男声模型 88-310MB
且中文音色评级低,均不适合塞进 Win11 免安装包,故未采用(见 README)。
"""
import asyncio
import re

VOICE = "zh-CN-YunjianNeural"  # 云健:沉稳男声
RATE = "-15%"
PITCH = "-20Hz"
MAX_CHARS = 1200


def available():
    try:
        import edge_tts  # noqa: F401
        return True
    except Exception:
        return False


def clean_text(text):
    clean = re.sub(r"【[^】]*】", "。", str(text or ""))
    clean = re.sub(r"\s+", " ", clean).strip()
    return clean[:MAX_CHARS]


async def _synth(text):
    import edge_tts
    communicate = edge_tts.Communicate(text, VOICE, rate=RATE, pitch=PITCH)
    chunks = []
    async for chunk in communicate.stream():
        if chunk.get("type") == "audio" and chunk.get("data"):
            chunks.append(chunk["data"])
    return b"".join(chunks)


def synthesize(text):
    """返回 mp3 bytes;不可用/失败抛 RuntimeError(前端回落离线音色)。"""
    clean = clean_text(text)
    if not clean:
        raise ValueError("朗读文本为空")
    if not available():
        raise RuntimeError("edge-tts 未安装")
    try:
        audio = asyncio.run(asyncio.wait_for(_synth(clean), timeout=30))
    except Exception as e:
        raise RuntimeError(f"开源语音合成失败:{e}") from e
    if not audio:
        raise RuntimeError("开源语音合成无音频返回")
    return audio
