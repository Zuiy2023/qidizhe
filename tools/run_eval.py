"""固定评估集:同一问题/时刻/种子迭代前后对比,防表达退化。"""
import json, random, sys
from datetime import datetime
from pathlib import Path
sys.path.insert(0, str(Path(__file__).parent.parent))
import synth_model, yijing
BASE = Path(__file__).parent.parent / "docs/eval/eval_baseline_v21.json"
def main():
    base = json.loads(BASE.read_text(encoding="utf-8"))["cases"]
    rows = []
    for b in base:
        fact = yijing.cast_game(b["question"], datetime.fromisoformat(b["asked_at"]),
                                rng=random.Random(b["seed"]))["fact_sheet"]
        r = synth_model.synthesize_local(fact)
        rows.append({"id": b["id"], "question": b["question"],
                     "coin": fact["coin"]["hexagram"], "plum": fact["plum"]["hexagram"],
                     "score_before": b["score"], "score_after": r["score"],
                     "band_before": b["band"], "band_after": r["band"],
                     "text_after": r["text"]})
        print(b["id"], b["question"], f'{b["score"]}->{r["score"]}',
              f'{b["band"]}->{r["band"]}')
    out = BASE.parent / f'eval_after_v{synth_model.MODEL_VERSION.replace(".","")}.json'
    out.write_text(json.dumps({"version": synth_model.MODEL_VERSION, "cases": rows},
                              ensure_ascii=False, indent=1), encoding="utf-8")
    print("written", out)
if __name__ == "__main__":
    main()
