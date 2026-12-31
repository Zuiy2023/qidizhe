"""启迪者核心算法(唯一实现,游戏定位·内核准确)。
主流程:提问 -> 三古币六投周易卦 + 提问时间(阴历)+问题字数梅花卦 -> AI 综合。
卦象表示:lines 为 6 位字符串,自初爻到上爻,1=阳 0=阴。
口径(T-016 定版):字数只计汉字与字母数字,标点空格不计;闰月按本月数计;
梅花上卦=(年支+阴历月+阴历日+时辰)%8,下卦=(总和+字数)%8,动爻=(总和+字数)%6,
余0按8/6计;先天八卦数乾1兑2离3震4巽5坎6艮7坤8;年支/时辰子1...亥12。
"""
import json, random
from datetime import datetime
from pathlib import Path

ROOT = Path(__file__).parent
DATA = json.loads((ROOT / "data/hexagrams.json").read_text(encoding="utf-8"))
BAIHUA = json.loads((ROOT / "data/baihua.json").read_text(encoding="utf-8"))
BY_LINES = {h["lines"]: h for h in DATA}
BY_NAME = {h["name"]: h for h in DATA}
TRIGRAMS = {  # 名: (爻自下而上, 五行, 自然象)
    "乾": ("111", "金", "天"), "兑": ("110", "金", "泽"), "离": ("101", "火", "火"),
    "震": ("100", "木", "雷"), "巽": ("011", "木", "风"), "坎": ("010", "水", "水"),
    "艮": ("001", "土", "山"), "坤": ("000", "土", "地")}
XIANTIAN = {1: "乾", 2: "兑", 3: "离", 4: "震", 5: "巽", 6: "坎", 7: "艮", 8: "坤"}
SHENG = {"木": "火", "火": "土", "土": "金", "金": "水", "水": "木"}
KE = {"木": "土", "土": "水", "水": "火", "火": "金", "金": "木"}
BRANCHES = ["子", "丑", "寅", "卯", "辰", "巳", "午", "未", "申", "酉", "戌", "亥"]
YAO_NAMES = {6: "老阴", 7: "少阳", 8: "少阴", 9: "老阳"}
OPENING = ("这位客官，尘世纷扰，您是否对前路满心疑惑？我这双阅尽沧桑的眼，"
           "能看穿表象，为您揭开命运的神秘面纱。我，以天地为卦，以阴阳为墨，"
           "解你心中迷茫，且看这命运罗盘如何转动。")
OPENING_ASK = "请说出您心中疑惑"

def count_chars(question: str) -> int:
    """字数口径:只计汉字与字母数字(isalnum),标点、空格不计。"""
    return sum(1 for c in question if c.isalnum())

def hexagram(lines: str) -> dict:
    return BY_LINES[lines]

def changed(lines: str, moving: list[int]) -> str:
    ls = list(lines)
    for i in moving:
        ls[i] = "0" if ls[i] == "1" else "1"
    return "".join(ls)

def mutual(lines: str) -> str:
    return lines[1:4] + lines[2:5]

def wuxing_relation(ti: str, yong: str) -> tuple[str, str]:
    t, y = TRIGRAMS[ti][1], TRIGRAMS[yong][1]
    if t == y: return ("比和", "吉")
    if SHENG[y] == t: return ("用生体", "吉")
    if KE[t] == y: return ("体克用", "吉")
    if SHENG[t] == y: return ("体生用", "泄气")
    return ("用克体", "凶")

def _throw(total: int) -> dict:
    return {"total": total, "yao": YAO_NAMES[total],
            "yang": total in (7, 9), "moving": total in (6, 9)}

def coin_from_totals(totals: list[int]) -> dict:
    """由六投总和(自下而上,每投6/7/8/9)成卦,供算例对拍。"""
    assert len(totals) == 6 and all(t in YAO_NAMES for t in totals)
    lines = "".join("1" if t in (7, 9) else "0" for t in totals)
    moving = [i for i, t in enumerate(totals) if t in (6, 9)]
    return {"throws": [_throw(t) for t in totals], "lines": lines, "moving": moving}

def coin_cast(rng: random.Random | None = None) -> dict:
    """三枚铜钱投六次:正面(字)为阴=2,背面为阳=3;6老阴动,7少阳,8少阴,9老阳动。"""
    rng = rng or random.SystemRandom()
    throws, lines, moving = [], [], []
    for pos in range(6):
        coins = [rng.choice([2, 3]) for _ in range(3)]
        total = sum(coins)
        lines.append("1" if total in (7, 9) else "0")
        if total in (6, 9): moving.append(pos)
        throws.append({"coins": ["阳" if c == 3 else "阴" for c in coins], **_throw(total)})
    return {"throws": throws, "lines": "".join(lines), "moving": moving}

def lunar_info(when: datetime) -> dict:
    from lunardate import LunarDate
    lunar = LunarDate.from_solar_date(when.year, when.month, when.day)
    year_branch = (lunar.year - 4) % 12 + 1
    shichen_idx = ((when.hour + 1) // 2) % 12
    return {"year": lunar.year, "month": lunar.month, "day": lunar.day,
            "is_leap_month": bool(getattr(lunar, "is_leap_month", False)),
            "year_branch": BRANCHES[year_branch - 1], "year_branch_num": year_branch,
            "shichen": BRANCHES[shichen_idx], "shichen_num": shichen_idx + 1}

def plum_cast(when: datetime, char_count: int) -> dict:
    """梅花(原则公式):上卦=(年支+月+日+时)%8,下卦=(总和+字数)%8,动爻=(总和+字数)%6。
    闰月按本月数计。"""
    li = lunar_info(when)
    total = li["year_branch_num"] + li["month"] + li["day"] + li["shichen_num"]
    upper_num, lower_num = total % 8 or 8, (total + char_count) % 8 or 8
    moving_num = (total + char_count) % 6 or 6
    upper, lower = XIANTIAN[upper_num], XIANTIAN[lower_num]
    lines = TRIGRAMS[lower][0] + TRIGRAMS[upper][0]
    ti, yong = (upper, lower) if moving_num <= 3 else (lower, upper)
    rel, tend = wuxing_relation(ti, yong)
    return {"lines": lines, "moving": [moving_num - 1], "upper": upper, "lower": lower,
            "ti": ti, "yong": yong, "relation": rel, "tendency": tend,
            "lunar": li, "char_count": char_count,
            "derivation": {"year_branch_num": li["year_branch_num"], "month": li["month"],
                           "day": li["day"], "shichen_num": li["shichen_num"],
                           "total": total, "upper_num": upper_num, "lower_num": lower_num,
                           "moving_num": moving_num}}

def _yao_label(h: dict, pos: int) -> str:
    yang = h["lines"][pos] == "1"
    if pos == 0: return "初九" if yang else "初六"
    if pos == 5: return "上九" if yang else "上六"
    return f"{'九' if yang else '六'}{['二','三','四','五'][pos-1]}"

def quci(lines: str, moving: list[int]) -> dict:
    """朱熹变占取辞七条。返回 {rule, primary, texts:[{label,text,primary}]}。"""
    h = hexagram(lines)
    ch = hexagram(changed(lines, moving)) if moving else None
    def guaci(x): return {"label": f"{x['name']}卦卦辞", "text": x["judgment"]}
    def yaoci(x, p): return {"label": f"{x['name']}卦{_yao_label(x, p)}", "text": x["yaoci"][p]}
    n = len(moving)
    if n == 0:
        rule, texts, primary = "无动爻,取本卦卦辞", [guaci(h)], 0
    elif n == 1:
        rule, texts, primary = "一爻动,取本卦动爻辞", [yaoci(h, moving[0])], 0
    elif n == 2:
        rule = "两爻动,取两动爻辞,以上爻为主"
        texts, primary = [yaoci(h, p) for p in moving], 1
    elif n == 3:
        rule = "三爻动,取本卦与变卦卦辞,以本卦为主"
        texts, primary = [guaci(h), guaci(ch)], 0
    elif n == 4:
        still = [p for p in range(6) if p not in moving]
        rule = "四爻动,取变卦两不变爻辞,以下爻为主"
        texts, primary = [yaoci(ch, p) for p in still], 0
    elif n == 5:
        still = [p for p in range(6) if p not in moving][0]
        rule, texts, primary = "五爻动,取变卦不变爻辞", [yaoci(ch, still)], 0
    elif h["name"] == "乾":
        rule = "六爻全动,乾卦用用九"
        texts, primary = [{"label": "乾卦用九", "text": "見群龍无首，吉。"}], 0
    elif h["name"] == "坤":
        rule = "六爻全动,坤卦用用六"
        texts, primary = [{"label": "坤卦用六", "text": "利永貞。"}], 0
    else:
        rule, texts, primary = "六爻全动,取变卦卦辞", [guaci(ch)], 0
    for i, t in enumerate(texts):
        t["primary"] = i == primary
        t["text_simplified"] = simplify(t["text"])
    return {"rule": rule, "texts": texts}

def simplify(text: str) -> str:
    try:
        from zhconv import convert
        return convert(text, "zh-cn")
    except Exception:
        return text

def describe(lines: str, moving: list[int]) -> dict:
    h = hexagram(lines)
    return {"hexagram": h, "lines": lines, "moving": moving,
            "changed": hexagram(changed(lines, moving)) if moving else None,
            "mutual": hexagram(mutual(lines)),
            "baihua": BAIHUA.get(h["name"], ""),
            "judgment_simplified": simplify(h["judgment"]),
            "moving_texts": [{"position": i + 1, "label": _yao_label(h, i),
                              "text": h["yaoci"][i], "text_simplified": simplify(h["yaoci"][i])}
                             for i in moving]}

CATEGORIES = {
    "事业": ["工作", "事业", "升职", "跳槽", "创业", "项目", "生意"],
    "财运": ["财", "钱", "投资", "股票", "收入", "买卖"],
    "感情": ["感情", "恋爱", "婚姻", "对象", "喜欢", "分手"],
    "健康": ["健康", "身体", "病", "手术", "恢复"],
    "学业": ["考试", "学习", "升学", "成绩", "考研"],
    "出行": ["出行", "旅行", "出差", "搬家", "远行"],
    "寻物": ["丢", "寻物", "找不", "不见了", "遗失"],
    "决策": ["还是", "二选一", "选哪", "要不要"],
}
def classify(question: str) -> str:
    for cat, kws in CATEGORIES.items():
        if any(k in question for k in kws): return cat
    return "综合"

def cast_game(question: str, when: datetime | None = None,
              rng: random.Random | None = None) -> dict:
    """一局完整内核:铜钱周易卦 + 时间字数梅花卦 + 事实单(AI 只综合不改卦)。"""
    when = when or datetime.now()
    chars = count_chars(question)
    coin = coin_cast(rng)
    plum = plum_cast(when, chars)
    coin_d, plum_d = describe(coin["lines"], coin["moving"]), describe(plum["lines"], plum["moving"])
    coin_q = quci(coin["lines"], coin["moving"])
    fact = {
        "question": question, "asked_at": when.isoformat(timespec="seconds"),
        "char_count": chars, "category": classify(question),
        "coin": {"throws": coin["throws"], "hexagram": coin_d["hexagram"]["name"],
                 "number": coin_d["hexagram"]["number"], "upper": coin_d["hexagram"]["upper"],
                 "lower": coin_d["hexagram"]["lower"], "moving": [m + 1 for m in coin["moving"]],
                 "changed": coin_d["changed"]["name"] if coin_d["changed"] else None,
                 "mutual": coin_d["mutual"]["name"], "quci_rule": coin_q["rule"],
                 "baihua": coin_d["baihua"],
                 "changed_baihua": BAIHUA.get(coin_d["changed"]["name"], "") if coin_d["changed"] else None,
                 "quci": [{"label": t["label"], "text": t["text"], "primary": t["primary"]}
                          for t in coin_q["texts"]]},
        "plum": {"lunar": plum["lunar"], "derivation": plum["derivation"],
                 "hexagram": plum_d["hexagram"]["name"], "number": plum_d["hexagram"]["number"],
                 "upper": plum["upper"], "lower": plum["lower"],
                 "moving": [m + 1 for m in plum["moving"]],
                 "changed": plum_d["changed"]["name"] if plum_d["changed"] else None,
                 "mutual": plum_d["mutual"]["name"], "ti": plum["ti"], "yong": plum["yong"],
                 "ti_wuxing": TRIGRAMS[plum["ti"]][1], "yong_wuxing": TRIGRAMS[plum["yong"]][1],
                 "relation": plum["relation"], "tendency": plum["tendency"],
                 "judgment": plum_d["hexagram"]["judgment"], "baihua": plum_d["baihua"],
                 "changed_baihua": BAIHUA.get(plum_d["changed"]["name"], "") if plum_d["changed"] else None,
                 "moving_texts": [{"label": t["label"], "text": t["text"]}
                                  for t in plum_d["moving_texts"]]},
    }
    return {"question": question, "asked_at": fact["asked_at"], "char_count": chars,
            "category": fact["category"],
            "coin": {"throws": coin["throws"], **coin_d, "quci": coin_q},
            "plum": {**plum, **plum_d}, "fact_sheet": fact}
