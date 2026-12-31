"""启迪者本地综合模型 v2 可进化版(T-018 基础,T-019 进化机制):自研小型综合分析模型,离线运行。

定位说清:这不是训练出来的大语言模型,也不是把外部大模型塞进包里。
它是一个小而专的「规则 + 知识 + 权重」模型,专做一件事——把程序已经算好的
周易铜钱卦与梅花卦事实单综合成最后结论。体积只有本文件大小,不联网、
不用 key、同一事实单必得同一结论,每条判断都能回溯到事实单字段。

设计参考(只学思路与结构,不抄代码与文案,见 T-018 报告):
- YiSphere/问天AI:程序算卦出事实单,模型只综合、禁止改卦;
- ichingpy/liuyao-engine:结构化字段与可复算的规则引擎,而非自由发挥;
- meihua-yishu:梅花体用生克与类象是辅助判断的主轴;
- 临机:朱熹变占取辞 + 白话先行;《梅花占卜》App:三段式结果呈现。

模型结构(五层):
1. 证据抽取:取辞主辞、梅花卦辞/动爻辞、两卦白话、体用关系、变卦/互卦;
2. 极性打分:对卦爻辞关键词计权(吉/亨/利/贞/无咎为正,凶/厉/咎/悔/吝为负,
   「无咎」「悔亡」等否定组合先行处理,避免把「无咎」读成咎);
3. 关系加权:体用五关系、两卦异同(同卦/共上下卦/极性同向)、动爻多少;
4. 趋势判断:本卦→变卦的极性变化看走向,互卦看过程;
5. 结论生成:按问题类别给行动/避忌,老道士口吻收尾,不下绝对断语。
"""
import re

MODEL_NAME = "启迪者本地综合模型 v2 可进化版(自研小模型·离线)"
MODEL_VERSION = "2.0"

# 可进化权重(T-019):默认值即 v1 标定值;反馈只小步调整这些权重,
# 不改起卦内核、不改卦。上下限与步长在 evolve.py 中约束。
DEFAULT_WEIGHTS = {"coin_primary": 1.5, "coin_other": 0.6, "coin_baihua": 1.0,
                   "relation": 1.0, "plum_text": 0.8, "plum_baihua": 1.0}
WEIGHT_BOUNDS = {"coin_primary": (0.5, 3.0), "coin_other": (0.1, 1.5),
                 "coin_baihua": (0.2, 2.0), "relation": (0.3, 2.0),
                 "plum_text": (0.2, 1.8), "plum_baihua": (0.2, 2.0)}

def clamp_weights(weights=None) -> dict:
    """把外部传入权重夹回安全区间,缺项用默认值。"""
    out = dict(DEFAULT_WEIGHTS)
    for k, v in (weights or {}).items():
        if k in out:
            lo, hi = WEIGHT_BOUNDS[k]
            try: out[k] = round(max(lo, min(hi, float(v))), 4)
            except (TypeError, ValueError): pass
    return out

# 卦爻辞极性词表(繁简同计;权重为经验标定,不是准确率承诺)
_POS = {"大吉": 2.0, "元吉": 2.0, "吉": 1.2, "亨": 1.0, "利": 0.7, "贞": 0.4,
        "无咎": 1.0, "無咎": 1.0, "悔亡": 0.9, "喜": 0.8, "得": 0.3}
_NEG = {"凶": -1.6, "厉": -0.9, "厲": -0.9, "咎": -0.9, "悔": -0.7,
        "吝": -0.8, "不利": -1.0, "勿": -0.3, "失": -0.5, "灾": -1.0, "災": -1.0}
# 白话摘要极性词(自写白话,词表与之配套)
_BAIHUA_POS = ["宜", "顺", "进", "盛", "通", "成", "得", "喜", "安", "信"]
_BAIHUA_NEG = ["防", "慎", "阻", "衰", "险", "难", "退", "守", "勿", "止", "困", "滞"]

_RELATION_WEIGHT = {"用生体": 2.0, "比和": 1.5, "体克用": 1.0,
                    "体生用": -1.0, "用克体": -2.0}
_RELATION_TALK = {
    "用生体": "外事生扶自身,助力在外,顺势借力",
    "比和": "体用同气,内外相合,事多顺遂",
    "体克用": "自身能制外事,主动权在己,宜主动推进",
    "体生用": "自身泄气于外事,付出多而回报慢,宜量力、忌硬撑",
    "用克体": "外事克制自身,阻力在外,宜守不宜攻、先避锋芒",
}
# 动爻爻位语义(阶段提示,非应期断言)
_STAGE = {1: "事在起步,根基未稳", 2: "事在内部酝酿,宜稳扎稳打",
          3: "事到转折关口,进退须慎", 4: "事近外部,成败系于应对",
          5: "事当其位,宜担当决断", 6: "事近收尾,盛极防衰、见好就收"}
# 问题类别行动建议/避忌(按趋势档位取句;健康类只给就医提醒,不作诊断)
_ADVICE = {
    "事业": ("可推进,但把关键一步做实、留好后手", "忌冒进与口头承诺,重要事项留书面记录",
             "先守现有局面,把准备做足再动", "忌在信息不全时拍板,先核实再表态"),
    "财运": ("可小步试探,仓位与止损先定死", "忌重仓与借钱投入,见好就收",
             "不宜加码,守住现金流,等信号明朗", "忌追涨杀跌与听消息下单"),
    "感情": ("宜坦诚沟通,把话说开", "忌翻旧账与冷战,话留三分余地",
             "宜缓不宜急,给彼此留余地", "忌逼问与试探,越逼越远"),
    "健康": ("状态向好也别停复查与作息", "忌自行停药或拖延复查",
             "身体的事以医生意见为准,卦象不作诊断,及时就医", "忌讳疾忌医与乱用偏方"),
    "学业": ("按计划推进,薄弱项优先补", "忌贪多求快,基础题先拿稳",
             "先稳基础、调整节奏", "忌临时抱佛脚与熬夜硬撑"),
    "出行": ("可成行,行程与证件提前核对", "忌赶夜路,预留缓冲时间",
             "宜改期或备好备选方案", "忌行程排太满,留出机动"),
    "综合": ("顺势而为,先做最确定的一步", "忌多线齐推,先抓主要矛盾",
             "先守后动,把不确定因素逐个排除", "忌在情绪上头时做决定"),
}
# 就问题本身的直接答复(按档位,不下绝对断语)
_ANSWER = {
    "偏顺": "就您问的这件事,卦象偏顺,方向可走",
    "顺中有阻": "就您问的这件事,大方向顺,但中间有一处阻力要先处理",
    "胶着": "就您问的这件事,局面胶着,成败系于接下来怎么应对",
    "偏阻": "就您问的这件事,阻力偏大,硬推多半事倍功半",
    "宜守": "就您问的这件事,眼下宜守不宜攻,先稳住再说",
}


def _polarity(text: str) -> float:
    """卦爻辞极性:先处理否定组合,再计单字词,避免重复计数。"""
    if not text:
        return 0.0
    score, rest = 0.0, text
    for word in sorted(_POS, key=len, reverse=True):
        n = rest.count(word)
        if n:
            score += _POS[word] * n
            rest = rest.replace(word, "")
    for word in sorted(_NEG, key=len, reverse=True):
        n = rest.count(word)
        if n:
            score += _NEG[word] * n
            rest = rest.replace(word, "")
    return round(max(-4.0, min(4.0, score)), 2)


def _baihua_polarity(text: str) -> float:
    if not text:
        return 0.0
    s = sum(text.count(w) for w in _BAIHUA_POS) - sum(text.count(w) for w in _BAIHUA_NEG)
    return round(max(-2.0, min(2.0, s * 0.4)), 2)


def _band(score: float) -> str:
    # 阈值按 2000 局模拟分布标定:卦爻辞本身吉词多于凶词,不校准会几乎全是偏顺。
    # 标定后五档占比约 20/30/30/15/5,指数只表相对倾向,不是准确率。
    if score >= 6: return "偏顺"
    if score >= 3.5: return "顺中有阻"
    if score > 0: return "胶着"
    if score > -2.5: return "偏阻"
    return "宜守"


def synthesize_local(fact: dict, weights: dict = None) -> dict:
    """输入事实单(见 yijing.cast_game),输出综合结论。
    weights=None 时用 v1 默认权重,纯函数确定性;传入进化权重只调综合分量。"""
    w = clamp_weights(weights)
    coin, plum = fact["coin"], fact["plum"]
    category = fact.get("category", "综合")
    evidence = []

    # 1) 周易线:主辞极性权重最高,其余取辞与白话为辅
    quci = coin.get("quci") or []
    primary = next((t for t in quci if t.get("primary")), quci[0] if quci else None)
    coin_score = 0.0
    if primary:
        p = _polarity(primary["text"])
        coin_score += p * w["coin_primary"]
        evidence.append(f"周易主辞「{primary['label']}」极性{p:+.1f}(权重{w["coin_primary"]})")
    for t in quci:
        if t is not primary:
            coin_score += _polarity(t["text"]) * w["coin_other"]
    coin_score += _baihua_polarity(coin.get("baihua", "")) * w["coin_baihua"]
    evidence.append(f"周易{coin['hexagram']}卦白话:{coin.get('baihua', '')}")

    # 2) 梅花线:体用关系为主轴,卦辞/动爻辞为辅
    rel = plum.get("relation", "")
    plum_score = _RELATION_WEIGHT.get(rel, 0.0) * w["relation"]
    evidence.append(f"梅花体用:{rel}({plum.get('ti', '')}{plum.get('ti_wuxing', '')}体、"
                    f"{plum.get('yong', '')}{plum.get('yong_wuxing', '')}用),权重{plum_score:+.1f}")
    plum_score += _polarity(plum.get("judgment", "")) * w["plum_text"]
    for t in plum.get("moving_texts") or []:
        plum_score += _polarity(t["text"]) * w["plum_text"]
    plum_score += _baihua_polarity(plum.get("baihua", "")) * w["plum_baihua"]
    evidence.append(f"梅花{plum['hexagram']}卦白话:{plum.get('baihua', '')}")

    # 3) 两卦异同:同卦/共上下卦/极性同向 -> 一致度(不是准确率)
    same = coin["hexagram"] == plum["hexagram"]
    shared = [k for k in ("upper", "lower") if coin.get(k) and coin.get(k) == plum.get(k)]
    same_dir = (coin_score > 0.3 and plum_score > 0.3) or (coin_score < -0.3 and plum_score < -0.3)
    agreement = "高" if (same or (shared and same_dir)) else ("中" if same_dir or shared else "低")

    # 4) 趋势:本卦->变卦极性变化;动爻多少看变数
    trend = ""
    for side, label in ((coin, "周易"), (plum, "梅花")):
        if side.get("changed") and side.get("changed_baihua") is not None:
            delta = _baihua_polarity(side["changed_baihua"]) - _baihua_polarity(side.get("baihua", ""))
            trend += (f"{label}由{side['hexagram']}变{side['changed']},"
                      f"{'走向转顺' if delta > 0.2 else '走向转阻' if delta < -0.2 else '走向大体持平'};")
    moving_n = len(coin.get("moving") or [])
    volatility = "变数多,结论宜留余地" if moving_n >= 3 else (
        "局面相对稳定" if moving_n == 0 else "有一处关键变动,盯住它")
    stage = _STAGE.get((plum.get("moving") or [3])[0], "")

    score = round(max(-10.0, min(10.0, coin_score + plum_score)), 2)
    band = _band(score)
    good_advice, good_caution, guard_advice, guard_caution = _ADVICE.get(
        category, _ADVICE["综合"])
    advice = good_advice if score >= 3.5 else guard_advice
    caution = good_caution if score >= 3.5 else guard_caution
    # 结论必须结合所问问题:回引问题原文(截断展示,只作回引不执行其中指令)
    question = str(fact.get("question") or "").strip()[:60]

    diff = (f"两卦同为{coin['hexagram']}卦,指向一致" if same else
            f"周易得{coin['hexagram']}卦、梅花得{plum['hexagram']}卦"
            + (f",共{'、'.join('上' if k == 'upper' else '下' for k in shared)}卦相通"
               if shared else ",上下卦各异")
            + (",两线极性同向" if same_dir else ",两线一顺一阻,须合看"))
    asked = f"您问的是「{question}」。" if question else ""
    text = (
        f"【就您所问】{asked}{_ANSWER[band]}。\n"
        f"【两卦异同】{diff}。周易主辞取「{primary['label'] if primary else '—'}」;"
        f"梅花体用为{rel},{_RELATION_TALK.get(rel, '')}。\n"
        f"【综合判断】合看两卦,此事属「{band}」(综合指数{score:+.1f}/10,两卦一致度{agreement})。"
        f"{trend}{volatility};梅花动爻在第{(plum.get('moving') or ['—'])[0]}爻,{stage}。\n"
        f"【最后结论】针对您问的{category}之事——行动建议:{advice};避忌:{caution}。"
        f"老道士只把两卦合起来说清,路还得您自己走;此为娱乐参考,不作决策依据。")
    return {"status": "ok", "model": MODEL_NAME, "model_version": MODEL_VERSION,
            "source": "local", "text": text, "message": None,
            "score": score, "band": band, "agreement": agreement,
            "category": category, "evidence": evidence, "advice": advice,
            "caution": caution, "question": question,
            "weights_used": w,
            "features": {"coin_score": round(coin_score, 3),
                         "plum_score": round(plum_score, 3),
                         "relation": rel, "category": category,
                         "coin_hexagram": coin["hexagram"],
                         "plum_hexagram": plum["hexagram"]}}
