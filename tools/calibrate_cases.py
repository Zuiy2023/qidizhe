"""案例方向校准:留一法看体用关系权重符号与案例倾向是否同向。
样本小且古籍事后记录/现代自述,只作方向参考,不是准确率。"""
import json, sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).parent.parent))
import synth_model
TEND = {"吉":1,"先阻后成":0.5,"平":0,"先成后阻":-0.5,"凶":-1}
def main():
    cases = synth_model.CASES
    known = [c for c in cases if c.get("ti_yong_relation") in synth_model._RELATION_WEIGHT]
    agree = total = 0; rows = []
    for c in known:  # 留一:用其余案例同关系均值符号预测本例倾向符号
        others = [TEND[o["outcome_tendency"]] for o in known
                  if o is not c and o["ti_yong_relation"] == c["ti_yong_relation"]]
        if not others: continue
        pred = sum(others)/len(others); actual = TEND[c["outcome_tendency"]]
        if pred == 0 or actual == 0: continue
        total += 1; agree += (pred > 0) == (actual > 0)
    for rel, w in synth_model._RELATION_WEIGHT.items():
        vals = [TEND[c["outcome_tendency"]] for c in known if c["ti_yong_relation"] == rel]
        rows.append({"relation": rel, "n": len(vals),
                     "mean_tendency": round(sum(vals)/len(vals),3) if vals else None,
                     "weight": w})
    print(json.dumps({"cases_total": len(cases), "relation_known": len(known),
                      "loo_direction_agree": f"{agree}/{total}",
                      "by_relation": rows,
                      "note": "样本小,只作方向校准,不是准确率"}, ensure_ascii=False, indent=1))
if __name__ == "__main__":
    main()
