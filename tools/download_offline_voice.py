"""下载离线老道士音色模型(Piper zh_CN-huayan-medium,约63MB,一次性联网)。

模型不随包分发(数据集许可未明);下载后合成完全离线,经 tts_offline
降调/低通/混响自调成苍老沉稳。另需 pip install piper-tts。
"""
import urllib.request
from pathlib import Path

BASES = [
    "https://huggingface.co/rhasspy/piper-voices/resolve/main/zh/zh_CN/huayan/medium/",
    "https://hf-mirror.com/rhasspy/piper-voices/resolve/main/zh/zh_CN/huayan/medium/",
]
FILES = ["zh_CN-huayan-medium.onnx", "zh_CN-huayan-medium.onnx.json"]
DEST = Path(__file__).parent.parent / "data" / "tts"


def main():
    DEST.mkdir(parents=True, exist_ok=True)
    for name in FILES:
        target = DEST / name
        if target.exists() and target.stat().st_size > 1000:
            print("已有", target); continue
        last = None
        for base in BASES:
            try:
                print("下载", base + name)
                urllib.request.urlretrieve(base + name, target)
                break
            except Exception as e:
                last = e
        else:
            raise SystemExit(f"下载失败 {name}: {last}")
        print("完成", target, target.stat().st_size)
    print("离线音色就绪。还需: pip install piper-tts")


if __name__ == "__main__":
    main()
