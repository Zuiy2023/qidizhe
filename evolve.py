"""启迪者可进化机制 v2(T-019):交互反馈小步更新综合权重。

参照开源可进化小模型的通用机制(在线学习小步更新、经验试用/淘汰、版本回滚),
只学机制思路,代码自写。边界:
- 进化只调 synth_model 的综合权重,不改起卦内核、不改卦、不改卦爻辞;
- 单次反馈步长有上限、权重有上下限,防一次反馈带偏;
- 每条反馈形成的权重调整先作「经验」试用,后续同类反馈验证:
  试用满 3 次评估且命中率 < 40% 则淘汰并撤销其调整,>= 60% 转正式保留;
- 可回滚到上一版权重,也可重置回 v1 默认权重;
- 状态存本地 data/evolution.json,默认不存问题原文,
  只存卦名/类别/体用关系/档位/反馈等结构化信息。
"""
import json, os, threading, uuid
from datetime import datetime
from pathlib import Path

import synth_model

ROOT = Path(__file__).parent
_lock = threading.Lock()
STEP = 0.02            # 单次反馈基础步长
MAX_DELTA = 0.03       # 单个权重单次最大调整
TRIAL_EVALS = 3        # 经验试用评估次数
ELIMINATE_RATE = 0.4   # 命中率低于此淘汰
PROMOTE_RATE = 0.6     # 命中率达到此转正式
FEEDBACK_VALUES = {"accurate": 1, "fulfilled": 1, "inaccurate": -1,
                   "not_fulfilled": -1, "neutral": 0}
FEEDBACK_LABELS = {"accurate": "准", "fulfilled": "已应验", "inaccurate": "不准",
                   "not_fulfilled": "未应验", "neutral": "说不清"}


def state_path() -> Path:
    env = os.environ.get("QIDIZHE_EVOLUTION_FILE", "").strip()
    return Path(env) if env else ROOT / "data" / "evolution.json"


def _default_state() -> dict:
    return {"version": 2, "generation": 0,
            "weights": dict(synth_model.DEFAULT_WEIGHTS),
            "prev_weights": None, "feedback_count": 0, "experiences": []}


def load_state() -> dict:
    p = state_path()
    try:
        data = json.loads(p.read_text(encoding="utf-8"))
        state = _default_state()
        state.update({k: data[k] for k in state if k in data})
        state["weights"] = synth_model.clamp_weights(state["weights"])
        if state.get("prev_weights"):
            state["prev_weights"] = synth_model.clamp_weights(state["prev_weights"])
        return state
    except Exception:
        return _default_state()


def _save(state: dict) -> None:
    p = state_path()
    p.parent.mkdir(parents=True, exist_ok=True)
    tmp = p.with_suffix(".tmp")
    tmp.write_text(json.dumps(state, ensure_ascii=False, indent=1), encoding="utf-8")
    tmp.replace(p)  # 原子替换,防写一半损坏


def current_weights() -> dict:
    return load_state()["weights"]


def status() -> dict:
    s = load_state()
    exps = s["experiences"]
    return {"generation": s["generation"], "feedback_count": s["feedback_count"],
            "weights": s["weights"], "default_weights": synth_model.DEFAULT_WEIGHTS,
            "can_rollback": s.get("prev_weights") is not None,
            "experiences": {"total": len(exps),
                            "trial": sum(e["status"] == "trial" for e in exps),
                            "active": sum(e["status"] == "active" for e in exps),
                            "eliminated": sum(e["status"] == "eliminated" for e in exps)},
            "store_question": False}


def _propose_delta(features: dict, value: int) -> dict:
    """按两线贡献占比分配小步调整:反馈为正强化贡献大的分量,为负削弱之。
    每项调整不超过 MAX_DELTA。"""
    if value == 0:
        return {}
    coin = abs(features.get("coin_score", 0.0))
    plum = abs(features.get("plum_score", 0.0))
    total = coin + plum or 1.0
    delta = {}
    for keys, share in ((("coin_primary", "coin_other", "coin_baihua"), coin / total),
                        (("relation", "plum_text", "plum_baihua"), plum / total)):
        for k in keys:
            d = round(value * STEP * share, 4)
            if d:
                delta[k] = max(-MAX_DELTA, min(MAX_DELTA, d))
    return delta


def _apply(weights: dict, delta: dict, sign: int = 1) -> dict:
    return synth_model.clamp_weights(
        {k: weights[k] + sign * delta.get(k, 0.0) for k in weights})


def _evaluate_trials(state: dict, features: dict, value: int) -> list:
    """用本次反馈评估既往试用经验:同类别或同体用关系才算一次评估,
    反馈方向与该经验形成时一致记命中,相反记未中。"""
    changed = []
    if value == 0:
        return changed
    for e in state["experiences"]:
        if e["status"] != "trial":
            continue
        if e["category"] != features.get("category") and e["relation"] != features.get("relation"):
            continue
        e["evals"] += 1
        if (value > 0) == (e["value"] > 0):
            e["hits"] += 1
        if e["evals"] >= TRIAL_EVALS:
            rate = e["hits"] / e["evals"]
            if rate < ELIMINATE_RATE:
                state["weights"] = _apply(state["weights"], e["delta"], sign=-1)
                e["status"] = "eliminated"
                changed.append({"id": e["id"], "action": "eliminated", "hit_rate": round(rate, 2)})
            elif rate >= PROMOTE_RATE:
                e["status"] = "active"
                changed.append({"id": e["id"], "action": "promoted", "hit_rate": round(rate, 2)})
    return changed


def record_feedback(features: dict, feedback: str) -> dict:
    """记录一次反馈并小步进化。features 只含结构化信息,不含问题原文。"""
    if feedback not in FEEDBACK_VALUES:
        raise ValueError("feedback 应为 accurate/fulfilled/inaccurate/not_fulfilled/neutral")
    value = FEEDBACK_VALUES[feedback]
    with _lock:
        state = load_state()
        evaluated = _evaluate_trials(state, features, value)
        delta = _propose_delta(features, value)
        if delta:
            state["prev_weights"] = dict(state["weights"])
            state["weights"] = _apply(state["weights"], delta)
            state["generation"] += 1
        exp = {"id": uuid.uuid4().hex[:8],
               "created_at": datetime.now().isoformat(timespec="seconds"),
               "category": features.get("category", "综合"),
               "coin_hexagram": features.get("coin_hexagram", ""),
               "plum_hexagram": features.get("plum_hexagram", ""),
               "relation": features.get("relation", ""),
               "band": features.get("band", ""), "score": features.get("score"),
               "feedback": feedback, "value": value, "delta": delta,
               "status": "trial" if delta else "active", "evals": 0, "hits": 0}
        state["experiences"].append(exp)
        state["feedback_count"] += 1
        _save(state)
        return {"ok": True, "feedback": feedback, "label": FEEDBACK_LABELS[feedback],
                "delta": delta, "generation": state["generation"],
                "weights": state["weights"], "evaluated": evaluated,
                "experience_id": exp["id"], "status": status()}


def rollback() -> dict:
    """回滚到上一版权重(最近一次调整之前)。"""
    with _lock:
        state = load_state()
        if not state.get("prev_weights"):
            return {"ok": False, "message": "没有可回滚的上一版权重"}
        state["weights"], state["prev_weights"] = state["prev_weights"], None
        state["generation"] += 1
        _save(state)
        return {"ok": True, "message": "已回滚到上一版权重", "status": status()}


def reset() -> dict:
    """重置进化:权重回 v1 默认,经验清空。"""
    with _lock:
        _save(_default_state())
        return {"ok": True, "message": "已重置为默认权重,进化经验已清空", "status": status()}
