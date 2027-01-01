"""离线老道士音色(T-012.19):开源 Piper 引擎 + 自调后处理,不联网。

选型:Piper(开源,ONNX/CPU)中文音色只有 huayan/xiao_ya/chaowen,以女声为
主且模型许可逐个不同(huayan 数据集许可未明),故模型不随包分发,由用户
运行 tools/download_offline_voice.py 自行下载(~63MB)到 data/tts/;合成后
降调(重采样)、放慢、低通与轻混响,调成苍老沉稳。Kokoro-82M(Apache-2.0)
有中文男声 zm_yunjian,但量化模型约 88MB+音色包、中文音色评级低,塞进
Win11 免安装包体积与兼容风险大,未采用。无 Piper 模型时前端默认用本机
中文男声离线自调(语速0.82/音调0.72,句间停顿);本机只有女声时前端自动改走云健男声/Piper,不拿女声当老道士。
"""
import io
import math
import struct
import wave
from pathlib import Path

ROOT = Path(__file__).parent
MODEL_DIR = ROOT / "data" / "tts"
PITCH_FACTOR = 0.60   # 降调(T-012.21 加大):huayan 女声基频压到老年男声区间,0.72 仍像女声
ECHO_DELAY_MS = 90
ECHO_GAIN = 0.12


def model_path():
    if MODEL_DIR.exists():
        for p in sorted(MODEL_DIR.glob("*.onnx")):
            return p
    return None


def available():
    if model_path() is None:
        return False
    try:
        import piper  # noqa: F401
        return True
    except Exception:
        return False


def postprocess_wav(wav_bytes, pitch_factor=PITCH_FACTOR):
    """WAV(16bit单声道)降调+低通+轻混响,返回 WAV bytes。纯标准库。"""
    with wave.open(io.BytesIO(wav_bytes), "rb") as w:
        rate, n, ch, width = w.getframerate(), w.getnframes(), w.getnchannels(), w.getsampwidth()
        raw = w.readframes(n)
    if width != 2:
        raise ValueError("仅支持16bit WAV")
    samples = list(struct.unpack("<%dh" % (len(raw) // 2), raw))
    if ch > 1:
        samples = samples[::ch]
    # 降调:按 pitch_factor 拉长重采样(同时放慢,合老道士语速)
    out_len = int(len(samples) / pitch_factor)
    out = []
    prev = 0.0
    for i in range(out_len):
        pos = i * pitch_factor
        j = int(pos)
        frac = pos - j
        a = samples[min(j, len(samples) - 1)]
        b = samples[min(j + 1, len(samples) - 1)]
        v = a + (b - a) * frac
        prev = prev + 0.42 * (v - prev)  # 一阶低通(T-012.21 加强),去尖亮、添沙哑厚重
        out.append(prev)
    delay = int(rate * ECHO_DELAY_MS / 1000)
    mixed = []
    for i, v in enumerate(out):
        echo = out[i - delay] * ECHO_GAIN if i >= delay else 0
        mixed.append(max(-32767, min(32767, int(v + echo))))
    buf = io.BytesIO()
    with wave.open(buf, "wb") as w:
        w.setnchannels(1); w.setsampwidth(2); w.setframerate(rate)
        w.writeframes(struct.pack("<%dh" % len(mixed), *mixed))
    return buf.getvalue()


def synthesize(text):
    """Piper 离线合成+自调,返回 WAV bytes;不可用抛 RuntimeError。"""
    from tts import clean_text
    clean = clean_text(text)
    if not clean:
        raise ValueError("朗读文本为空")
    path = model_path()
    if path is None:
        raise RuntimeError("离线音色模型未下载,请运行 tools/download_offline_voice.py")
    try:
        from piper import PiperVoice
        voice = PiperVoice.load(str(path))
        buf = io.BytesIO()
        with wave.open(buf, "wb") as w:
            voice.synthesize_wav(clean, w)
    except Exception as e:
        raise RuntimeError(f"离线语音合成失败:{e}") from e
    return postprocess_wav(buf.getvalue())
