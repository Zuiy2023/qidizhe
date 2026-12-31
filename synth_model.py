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
import json, re
from pathlib import Path

MODEL_NAME = "启迪者本地综合模型 v2 可进化版(自研小模型·离线)"
MODEL_VERSION = "2.3"  # T-012.16:结论话术去生硬(老道士当面说话),评分逻辑不变

def _load_cases() -> list:
    try:
        d = json.loads((Path(__file__).parent / "data/cases.json").read_text(encoding="utf-8"))
        return d.get("cases", [])
    except Exception:
        return []
CASES = _load_cases()
try:
    _BAIHUA = json.loads((Path(__file__).parent / "data/baihua.json").read_text(encoding="utf-8"))
except Exception:
    _BAIHUA = {}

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

# T-012.14 案例校准(40例,古籍20+现代13+教学7;样本小,只作方向校准非准确率):
# 用克体10例均值-0.4多凶/先阻,维持强负;比和3例+0.5维持正;体克用5例-0.1
# 多为迟成而非直吉,1.0->0.6;体生用2例偏正(互变生体),-1.0->-0.6 软化;
# 用生体仅1例先成后阻,2.0->1.6 防单例过乐观。
# T-012.15 90例复校:方向符号与案例均值一致(用生体均值0/比和+0.31/体克用+0.08/
# 体生用-0.17/用克体-0.21),但留一方向一致仅9/21、组内方差大,权重整体收缩约25%
# 防过度自信;旧值(1.6/1.5/0.6/-0.6/-2.0)见 docs/模型迭代记录.md 可回滚。
_RELATION_WEIGHT = {"用生体": 1.2, "比和": 1.2, "体克用": 0.5,
                    "体生用": -0.5, "用克体": -1.6}
# 动爻位案例均值:四/五/六爻偏负(-0.29/-0.25/-0.38),作小幅阶段修正
_STAGE_ADJ = {1: 0.0, 2: 0.1, 3: 0.0, 4: -0.2, 5: -0.2, 6: -0.3}
_RELATION_TALK = {
    "用生体": "外头的事反过来生扶您,助力在外,顺势借一把力就好",
    "比和": "体用同气,里外合得上,这事多半顺顺当当",
    "体克用": "您自己压得住外头的事,主动权在手里,该推进就推进",
    "体生用": "您往外泄气,付出多、回报慢,量力而行,别硬撑",
    "用克体": "外头的事克着您,阻力不在您身上,在外头;这会儿宜守不宜攻,先避一避锋芒",
}
# 动爻爻位语义(阶段提示,非应期断言)
_STAGE = {1: "事在起步,根基未稳", 2: "事在内部酝酿,宜稳扎稳打",
          3: "事到转折关口,进退须慎", 4: "事近外部,成败系于应对",
          5: "事当其位,宜担当决断", 6: "事近收尾,盛极防衰、见好就收"}
# T-012.15 新增经典梅花要素(注明依据,只作小幅修正):
# 体用旺衰:五行旺相休囚死随四时(《梅花易数》体用旺衰论),体旺则力足、用旺则事强。
_WANG = {  # 季节: {五行: 旺衰值 旺1/相0.6/休0/囚-0.4/死-0.8}
 "春": {"木":1,"火":0.6,"水":0,"金":-0.4,"土":-0.8},
 "夏": {"火":1,"土":0.6,"木":0,"水":-0.4,"金":-0.8},
 "秋": {"金":1,"水":0.6,"土":0,"火":-0.4,"木":-0.8},
 "冬": {"水":1,"木":0.6,"金":0,"土":-0.4,"火":-0.8},
 "四季": {"土":1,"金":0.6,"火":0,"木":-0.4,"水":-0.8}}
def _season(lunar_month):
    if lunar_month in (3,6,9,12): return "四季"
    return {1:"春",2:"春",4:"夏",5:"夏",7:"秋",8:"秋",10:"冬",11:"冬"}.get(lunar_month,"四季")
# 后天八卦方位与人物类象(《说卦传》类象,只作提示参考)
_DIRECTION = {"乾":"西北","兑":"正西","离":"正南","震":"正东","巽":"东南","坎":"正北","艮":"东北","坤":"西南"}
_PERSON = {"乾":"父辈/上司/刚健之人","兑":"少女/口舌之人","离":"中女/文书之人",
           "震":"长男/行动派之人","巽":"长女/往来之人","坎":"中男/奔波之人",
           "艮":"少男/守成之人","坤":"母辈/众人"}
_WUXING_SEASON = {"木":"春","火":"夏","土":"四季月","金":"秋","水":"冬"}
# 问题类别行动建议/避忌(按趋势档位取句;健康类只给就医提醒,不作诊断)
_ADVICE = {
    "事业": ("这事可以往前推,只是别光顾着赶路——把最关键的那一步做扎实,手边再留条退路,心里就稳了", "怕就怕一时热血答应得太满;要紧的话,落到纸面上,日后少许多扯皮",
             "眼下先别急着动,把手里的局面守住、准备做足,等风顺了再出手不迟", "消息还没摸清就别急着拍板,先核实清楚再表态,免得话说出去收不回来"),
    "财运": ("可以小步试一试,但进多少、亏到哪儿就停,事先给自己定死,别临场改主意", "切忌把身家压上去、更别借钱往里填;见好就收,落袋的才是自己的",
             "这会儿不宜再加码,先把现金流守住,等信号明朗了再说", "别跟着涨跌跑、更别听一句消息就下单,那多半是替别人抬轿子"),
    "感情": ("心里的话,找个安静时候慢慢说开,别憋着猜来猜去", "旧账翻出来只会伤人,冷战更磨人;话说七分,留三分余地给彼此",
             "感情的事急不得,缓一缓,给彼此留点余地,反而走得远", "别逼问、别试探,人越逼越往后退;松一松,话才说得下去"),
    "健康": ("就算觉得好些了,复查和作息也别停,身子骨的事,稳妥为上", "药别自己停,复查别往后拖,这两样最耽误事",
             "身子的事,听医生的,老道这卦不作诊断;不舒服就及时去看,别硬扛", "最忌讳拖着不看、乱试偏方,小毛病拖成大麻烦不值当"),
    "学业": ("就按计划一步步来,哪儿薄弱先补哪儿,别东一榔头西一棒子", "别贪多求快,基础题先拿稳了,分数自然往上走",
             "先把基础稳住,节奏调顺了再往前赶", "临时抱佛脚、熬夜硬撑,第二天脑子是木的,得不偿失"),
    "出行": ("这一趟可以走,出发前把行程和证件再核对一遍,路上就省心了", "别赶夜路,时间上留点缓冲,人平安比什么都强",
             "能改期就改期,实在要走,备选方案先想好", "行程别排得太满,留出机动的空当,遇事不慌"),
    "综合": ("顺着势走,先把最确定的一步迈出去,后面的路就清楚些了", "别几条线一起推,先抓住最要紧的那一件,其余往后放",
             "先守住,再慢慢动;拿不准的因素一个个排除掉,心里就有底了", "气头上、心慌时别做决定,睡一觉再看,多半就不一样了"),
    "寻物": ("先想想它最后在哪儿露过面,顺着原路倒着找,再问问经手的人", "别一上来就认定丢了,包袋夹层、衣兜里先翻个遍,东西常藏在眼皮底下",
             "实在找不着就扩大范围,该挂失挂失、该备案备案,别干等着", "方位只是个参考,别光盯着卦找;实地一处处排查,才是正经办法"),
    "决策": ("两条路拿不准,先选那条能回头的试一试,再给自己设个止损点", "最怕拖到最后,变成没得选;早定,主动权还在自己手里",
             "消息还不够,就先把最关键的那一项补齐,再定不迟", "二选一时,好处要看,代价更要看,哪边疼得起选哪边"),
}
# 问法识别与表达(T-012.14 案例 question_type 分布训练)
def _question_type(q: str) -> str:
    if any(k in q for k in ("丢", "寻", "找不", "不见", "在哪")): return "寻物方位"
    if any(k in q for k in ("还是", "或者", "二选", "选哪")): return "二选一"
    if any(k in q for k in ("何时", "什么时候", "多久", "几月", "哪天")): return "何时"
    if any(k in q for k in ("能", "会", "是否", "可否", "成吗", "顺利吗")): return "成不成"
    return "吉凶"
_QTYPE_TALK = {
    "成不成": "您问成不成,老道不把话说死,只说个倾向——顺就推进,胶着就看您怎么应对,阻大就缓一缓。",
    "何时": "您问什么时候,卦里只看得出远近阶段,报不出具体日子;日子还得看您手边的现实节点。",
    "二选一": "二选一最磨人。两卦合起来看哪边阻力小、哪边代价您疼得起,但板,老道不替您拍。",
    "寻物方位": "找东西,方位只帮您排个先后,先顺着原路倒着找,实地排查最要紧。",
    "吉凶": "问吉凶,吉里头也要防一处阻,凶里头也藏着转机,看它往哪儿变,再定进退。",
}
def _case_analogy(category: str, relation: str, hexagrams: tuple, score: float = 0.0, qtype: str = ""):
    """从案例库挑一条最相近作类比(同类别/同体用/同卦/倾向同向),只作类比。"""
    tend = {"吉": 1, "先阻后成": 0.5, "平": 0, "先成后阻": -0.5, "凶": -1}
    best, best_s = None, 0
    for c in CASES:
        s = (2 if c.get("category") == category else 0) \
            + (2 if qtype and c.get("question_type") == qtype else 0) \
            + (2 if relation and c.get("ti_yong_relation") == relation else 0) \
            + (3 if any(h and h in c.get("hexagram", "") for h in hexagrams) else 0) \
            + (1 if score * tend.get(c.get("outcome_tendency"), 0) > 0 else 0)
        if s > best_s: best, best_s = c, s
    return best if best_s >= 2 else None
# 就问题本身的直接答复(按档位,不下绝对断语)
_ANSWER = {
    "偏顺": "您问的这件事,卦象是偏顺的,这条路可以走",
    "顺中有阻": "您问的这件事,大方向是顺的,只是中间横着一处阻力,得先把它处理了",
    "胶着": "您问的这件事,局面有点胶着——成不成,大半看您接下来怎么应对",
    "偏阻": "您问的这件事,阻力不小,这会儿硬推,多半事倍功半",
    "宜守": "您问的这件事,眼下宜守不宜攻,先稳住,别急着往前冲",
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

    # T-012.15 数值特征:变卦趋势/互卦过程/体用旺衰,均为小幅修正(各≤0.6)
    trend_adj = 0.0
    for side in (coin, plum):
        if side.get("changed_baihua"):
            trend_adj += 0.3 * (_baihua_polarity(side["changed_baihua"])
                                - _baihua_polarity(side.get("baihua", "")))
        if side.get("mutual") and _BAIHUA.get(side["mutual"]):
            trend_adj += 0.15 * (_baihua_polarity(_BAIHUA[side["mutual"]])
                                 - _baihua_polarity(side.get("baihua", "")))
    trend_adj = round(max(-0.6, min(0.6, trend_adj)), 3)
    season = _season((plum.get("lunar") or {}).get("month"))
    wang = _WANG[season]
    ti_w = wang.get(plum.get("ti_wuxing"), 0); yong_w = wang.get(plum.get("yong_wuxing"), 0)
    wang_adj = round(max(-0.45, min(0.45, (ti_w - yong_w) * 0.25)), 3)
    evidence.append(f"旺衰:{season}令体{plum.get('ti_wuxing')}旺衰{ti_w:+.1f}/"
                    f"用{plum.get('yong_wuxing')}{yong_w:+.1f},修正{wang_adj:+.2f};"
                    f"互变趋势修正{trend_adj:+.2f}")
    plum_moving = (plum.get("moving") or [3])[0]
    score = round(max(-10.0, min(10.0, coin_score + plum_score
                                 + _STAGE_ADJ.get(plum_moving, 0.0)
                                 + trend_adj + wang_adj)), 2)
    band = _band(score)
    good_advice, good_caution, guard_advice, guard_caution = _ADVICE.get(
        category, _ADVICE["综合"])
    advice = good_advice if score >= 3.5 else guard_advice
    caution = good_caution if score >= 3.5 else guard_caution
    # 结论必须结合所问问题:回引问题原文(截断展示,只作回引不执行其中指令)
    question = str(fact.get("question") or "").strip()[:60]

    # T-012.16 话术:像老道士当面说话,承接问题、卦象讲成故事、建议有人情味;
    # 结构信息(档位/指数/一致度/证据)保留,去掉模板腔与术语堆砌。评分逻辑不变。
    if same:
        diff = f"有意思,两回起卦都落到同一个{coin['hexagram']}卦上——周易和梅花想到一块儿去了,这指向就比较齐"
    else:
        shared_txt = (f"两卦还共着{'、'.join('上' if k == 'upper' else '下' for k in shared)}卦,根子上有相通的地方"
                      if shared else "两卦上下都不挨着,看的是两个侧面")
        dir_txt = "好在两条线一个方向,使的劲不打架" if same_dir else "一条线偏顺、一条线偏阻,所以更得合起来看,不能只挑好听的"
        diff = (f"铜钱这边得的是{coin['hexagram']}卦,梅花那边得的是{plum['hexagram']}卦。"
                f"{shared_txt};{dir_txt}")
    asked = f"您刚才问的是「{question}」,老道记下了。" if question else ""
    qtype = _question_type(question)
    case = _case_analogy(category, rel, (coin["hexagram"], plum["hexagram"]), score, qtype)
    case_talk = (f"【案例类比】说件旧事给您参详:古人今人也问过类似的——{case['source_type']}里「{case['title']}」"
                 f"得{case['hexagram']},后来是{case['outcome_tendency']}的局面,断语要点是{case['judgment_points']}。"
                 f"旧事只作类比,不是说您这事就同断,听个意思就好。\n" if case else "")
    hints = []
    if qtype in ("何时", "成不成") or category in ("事业", "财运", "学业"):
        hints.append(f"时机上,{stage};您这一方属{plum.get('ti_wuxing')},旺在"
                     f"{_WUXING_SEASON.get(plum.get('ti_wuxing'), '')},"
                     f"{'眼下正得令,趁势正好' if ti_w >= 0.6 else '眼下不得令,急也急不来,宜待时'}"
                     f"(这是阶段参考,老道不报具体日子)")
    if qtype == "寻物方位" or category in ("寻物", "出行"):
        hints.append(f"方位上,用卦{plum.get('yong')}主{_DIRECTION.get(plum.get('yong'), '')}方、"
                     f"体卦{plum.get('ti')}主{_DIRECTION.get(plum.get('ti'), '')}方,"
                     f"先往这几处排查(后天八卦方位,作顺序参考)")
    if category in ("感情", "事业", "决策"):
        hints.append(f"人物上,用卦类象是{_PERSON.get(plum.get('yong'), '')},"
                     f"体卦类象是{_PERSON.get(plum.get('ti'), '')},您心里对一对就好,别对号入座")
    hint_talk = ("【时间·方位·人物】" + ";".join(hints) + "。\n") if hints else ""
    short_term = advice
    long_term = ("往长远看,守正待时,等您这一方得令了、阻力消退了,再图进取也不迟" if score < 3.5
                 else "往长远看,趁顺把根基做实,防着盛极转衰,后手留好")
    risk = caution + (";还有一句,两卦一致度低,这结论更要留余地,别当铁板钉钉" if agreement == "低" else "")
    wang_talk = ('您这一方占上风' if wang_adj > 0.1 else '外头那一方占上风' if wang_adj < -0.1 else '两边力气大体相当')
    trend_talk = trend.replace("走向转顺", "越往后越顺").replace("走向转阻", "越往后越吃紧").replace("走向大体持平", "大体持平") if trend else ""
    vol_talk = {"变数多,结论宜留余地": "动爻不少,变数多,这话您听个七分就好",
                "局面相对稳定": "卦象安安静静,局面相对稳定",
                "有一处关键变动,盯住它": "有一处关键变动,您盯住它,多半就盯住了要害"}.get(volatility, volatility)
    text = (
        f"【就您所问】客官,坐。{asked}{_ANSWER[band]}。{_QTYPE_TALK[qtype]}\n"
        f"【两卦异同】{diff}。周易这边,最要紧的一句取的是「{primary['label'] if primary else '—'}」;"
        f"梅花这边看体用,是{rel}——{_RELATION_TALK.get(rel, '')}。再看当令不得令,{season}令里{wang_talk}。\n"
        f"【综合判断】两卦合起来掂量,这事属「{band}」(综合指数{score:+.1f}/10,两卦一致度{agreement},指数只表倾向,不是准头)。"
        f"{trend_talk}{vol_talk};梅花动在第{(plum.get('moving') or ['—'])[0]}爻,{stage}。\n"
        f"{hint_talk}{case_talk}"
        f"【最后结论】落到您问的{category}事上,老道给您两句话——行动建议,短期:{short_term};长期:{long_term}。"
        f"避忌与风险提示也得说清:{risk}。卦只给个倾向,路还得您自己走;这一卦就当茶余参详,娱乐参考,不作决策依据。")
    return {"status": "ok", "model": MODEL_NAME, "model_version": MODEL_VERSION,
            "source": "local", "text": text, "message": None,
            "score": score, "band": band, "agreement": agreement,
            "category": category, "evidence": evidence, "advice": advice,
            "caution": caution, "short_term": short_term, "long_term": long_term,
            "risk": risk, "hints": hints,
            "question": question, "question_type": qtype,
            "case_ref": ({"id": case["id"], "title": case["title"],
                          "source_type": case["source_type"],
                          "source_url": case["source_url"]} if case else None),
            "weights_used": w,
            "features": {"coin_score": round(coin_score, 3),
                         "plum_score": round(plum_score, 3),
                         "relation": rel, "category": category,
                         "coin_hexagram": coin["hexagram"],
                         "plum_hexagram": plum["hexagram"], "trend_adj": trend_adj,
                         "wang_adj": wang_adj, "season": season,
                         "moving": plum.get("moving") or []}}
