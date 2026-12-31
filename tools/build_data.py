"""从原包《易经64卦释义.txt》(ctext 通行本繁体) 解析卦辞/爻辞/大象，
与原 yijing.db 交叉核对后生成 data/hexagrams.json。不编造：解析不到的报错。"""
import json, re, sqlite3, sys
from pathlib import Path
ROOT = Path(__file__).resolve().parent.parent
SRC = ROOT.parent / "original/qg/易经64卦释义.txt"
DB = ROOT.parent / "original/qg/data/yijing.db"

# 文王卦序: (卦名, 上卦, 下卦)
ORDER = """乾乾乾 坤坤坤 屯坎震 蒙艮坎 需坎乾 讼乾坎 师坤坎 比坎坤 小畜巽乾 履乾兑 泰坤乾 否乾坤 同人乾离 大有离乾 谦坤艮 豫震坤 随兑震 蛊艮巽 临坤兑 观巽坤 噬嗑离震 贲艮离 剥艮坤 复坤震 无妄乾震 大畜艮乾 颐艮震 大过兑巽 坎坎坎 离离离 咸兑艮 恒震巽 遯乾艮 大壮震乾 晋离坤 明夷坤离 家人巽离 睽离兑 蹇坎艮 解震坎 损艮兑 益巽震 夬兑乾 姤乾巽 萃兑坤 升坤巽 困兑坎 井坎巽 革兑离 鼎离巽 震震震 艮艮艮 渐巽艮 归妹震兑 丰震离 旅离艮 巽巽巽 兑兑兑 涣巽坎 节坎兑 中孚巽兑 小过震艮 既济坎离 未济离坎""".split()
TRI = {"乾":"111","兑":"110","离":"101","震":"100","巽":"011","坎":"010","艮":"001","坤":"000"}  # 自下而上
# 繁体卦名(文本中) -> 简体
TRAD = {"訟":"讼","師":"师","臨":"临","觀":"观","噬嗑":"噬嗑","賁":"贲","剝":"剥","復":"复","无妄":"无妄","頤":"颐","大過":"大过","恆":"恒","遯":"遯","大壯":"大壮","晉":"晋","蹇":"蹇","損":"损","夬":"夬","姤":"姤","萃":"萃","升":"升","兌":"兑","渙":"涣","節":"节","歸妹":"归妹","豐":"丰","巽":"巽","謙":"谦","隨":"随","蠱":"蛊","離":"离","漸":"渐","既濟":"既济","未濟":"未济","小畜":"小畜","履":"履","泰":"泰","否":"否","同人":"同人","大有":"大有","豫":"豫","大畜":"大畜","咸":"咸","明夷":"明夷","家人":"家人","睽":"睽","解":"解","益":"益","困":"困","井":"井","革":"革","鼎":"鼎","震":"震","艮":"艮","旅":"旅","中孚":"中孚","小過":"小过","乾":"乾","坤":"坤","屯":"屯","蒙":"蒙","需":"需","比":"比","坎":"坎"}
LINE_RE = re.compile(r"^(初[九六]|[九六][二三四五]|上[九六])[：，](.+)$")

text = SRC.read_text(encoding="utf-8")
sections = re.split(r"\n《[䷀-䷿]([^》\s]+) - [^》]+》", text)
# sections: [pre, name1, body1, name2, body2, ...]
parsed = {}
for i in range(1, len(sections), 2):
    name_t, body = sections[i], sections[i+1]
    name = TRAD.get(name_t, name_t)
    lines = [l.strip() for l in body.splitlines() if l.strip()]
    judgment = image = None; yaoci = {}
    for idx, l in enumerate(lines):
        if judgment is None and idx>0 and re.search(r"[一-鿿]", l) and "Jump" not in l and "傳" not in l:
            judgment = l[len(name_t)+1:].strip() if l.startswith(name_t+"：") else l
        m = LINE_RE.match(l)
        if m and m.group(1) not in yaoci:
            yaoci[m.group(1)] = m.group(2).strip()
        if image is None and "象傳" in l and idx+1 < len(lines):
            # 大象在彖傳之后第一个象傳; 取下一行中文
            nxt = lines[idx+1]
            if re.search(r"[一-鿿]", nxt) and "Xiang" not in nxt:
                image = nxt
    parsed[name] = {"judgment": judgment, "image": image, "yaoci": yaoci}

out, problems = [], []
for n, item in enumerate(ORDER, 1):
    name, upper, lower = item[0:-2] if len(item)>3 else item[0], None, None
    # item 形如 乾乾乾 / 小畜巽乾 / 噬嗑离震
    upper, lower = item[-2], item[-1]; name = item[:-2]
    p = parsed.get(name)
    if not p: problems.append(f"{n} {name} 未解析到"); continue
    if len(p["yaoci"]) != 6: problems.append(f"{n} {name} 爻辞{len(p['yaoci'])}条 {list(p['yaoci'])}")
    if not p["judgment"]: problems.append(f"{n} {name} 无卦辞")
    out.append({"number":n,"name":name,"upper":upper,"lower":lower,
                "lines":TRI[lower]+TRI[upper],  # 初爻..上爻, 1阳0阴
                "judgment":p["judgment"],"image":p["image"],
                "yaoci":[p["yaoci"].get(k) for k in
                         [f"初{'九' if TRI[lower][0]=='1' else '六'}",
                          f"{'九' if TRI[lower][1]=='1' else '六'}二",
                          f"{'九' if TRI[lower][2]=='1' else '六'}三",
                          f"{'九' if TRI[upper][0]=='1' else '六'}四",
                          f"{'九' if TRI[upper][1]=='1' else '六'}五",
                          f"上{'九' if TRI[upper][2]=='1' else '六'}"]]})
print("卦数", len(out), "爻辞", sum(len([y for y in h['yaoci'] if y]) for h in out))
print("问题:", problems)

# 与原库交叉核对卦辞(63卦)
c = sqlite3.connect(f"file:{DB}?mode=ro", uri=True)
db = {r[0]:(r[1],r[2]) for r in c.execute("select name,number,judgment from hexagrams")}
diff = []
for h in out:
    if h["name"] in db:
        num, jud = db[h["name"]]
        if num != h["number"]: diff.append(f"{h['name']} 卦序 库{num} vs {h['number']}")
        if jud and h["judgment"] and jud.replace("。","") not in h["judgment"].replace("。",""):
            diff.append(f"{h['name']} 卦辞不一致 库:{jud[:30]} 文:{h['judgment'][:30]}")
    else:
        diff.append(f"{h['name']} 原库缺失(第{h['number']}卦)")
print("交叉核对差异:", diff)
(ROOT/"data/hexagrams.json").write_text(json.dumps(out, ensure_ascii=False, indent=1), encoding="utf-8")
(ROOT/"docs/数据核对记录.md").write_text(
 "# 数据核对记录\n\n- 来源:原包《易经64卦释义.txt》为 ctext 通行本《周易》繁体卦辞/爻辞/大象,程序解析生成 data/hexagrams.json。\n"
 f"- 解析结果:{len(out)} 卦,爻辞 {sum(len([y for y in h['yaoci'] if y]) for h in out)} 条。\n"
 f"- 解析问题:{problems or '无'}\n- 与原 yijing.db(63卦)交叉核对差异:{diff or '无'}\n"
 "- 注:卦辞爻辞保留繁体原文,不自行改写;简繁对照仅用于卦名匹配。\n", encoding="utf-8")
