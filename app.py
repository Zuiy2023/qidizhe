"""启迪者 Web 版(游戏定位·内核准确)。本地运行:python app.py -> http://127.0.0.1:5000
主流程:点老道士->开场白->输入问题->铜钱周易卦+时间字数梅花卦->AI综合->最后结论。
安全:debug 关、绑 127.0.0.1、静态仅 static/、CORS 仅本机;问题默认不存,
QIDIZHE_STORE_QUESTION=1 才存。AI 配置见 ai_synth.py(环境变量,key 不入库)。"""
import os, sqlite3
from datetime import datetime
from pathlib import Path
from flask import Flask, Response, jsonify, request, send_from_directory
from flask_cors import CORS
import uuid
import yijing, ai_synth, evolve, synth_model, tts, tts_offline, share

ROOT = Path(__file__).parent
app = Flask(__name__, static_folder=str(ROOT / "static"), static_url_path="/static")
CORS(app, origins=["http://127.0.0.1:5000", "http://localhost:5000"])
STORE = os.environ.get("QIDIZHE_STORE_QUESTION") == "1"
DB = ROOT / "data/history.db"
_CASTS = {}  # cast_id -> 结构化特征(内存,不含问题原文)

def _db():
    DB.parent.mkdir(exist_ok=True)
    c = sqlite3.connect(DB)
    c.execute("CREATE TABLE IF NOT EXISTS history(id INTEGER PRIMARY KEY, created_at TEXT,"
              " method TEXT, question TEXT, hexagram TEXT, changed TEXT)")
    return c

def _save(question, result):
    if not STORE: return
    with _db() as c:
        c.execute("INSERT INTO history(created_at,method,question,hexagram,changed) VALUES(?,?,?,?,?)",
                  (result["asked_at"], "game", question,
                   result["coin"]["hexagram"]["name"] + "/" + result["plum"]["hexagram"]["name"],
                   result["ai"]["status"]))

@app.get("/")
def index():
    return send_from_directory(ROOT / "templates", "index.html")

@app.get("/api/health")
def health():
    key, _, model = ai_synth._config()
    return jsonify(ok=True, hexagrams=len(yijing.DATA), store_question=STORE,
                   ai_configured=True, ai_mode=ai_synth._mode(),
                   ai_model=model if key else ai_synth.synth_model.MODEL_NAME, tts_edge=tts.available(), tts_offline=tts_offline.available(),
                   opening=yijing.OPENING, opening_ask=yijing.OPENING_ASK)

@app.post("/api/tts")
def tts_speak():
    """开源老道士语音(edge-tts 云健男声);失败 503,前端回落离线音色。"""
    body = request.get_json(silent=True) or {}
    offline = body.get("mode") == "offline"
    try:
        audio = (tts_offline if offline else tts).synthesize(body.get("text") or "")
    except ValueError as e:
        return jsonify(error=str(e)), 400
    except RuntimeError as e:
        return jsonify(error=str(e)), 503
    return Response(audio, mimetype="audio/wav" if offline else "audio/mpeg",
                    headers={"Cache-Control": "no-store"})

@app.post("/api/cast")
def cast():
    """一局:问题必填(字数入梅花卦);datetime 可选(测试/复算),默认服务端当前时刻。"""
    body = request.get_json(silent=True) or {}
    q = (body.get("question") or "").strip()[:200]
    if not q or yijing.count_chars(q) == 0:
        return jsonify(error="请先说出您心中疑惑(问题至少含一个汉字或字母数字)"), 400
    when = datetime.now()
    if body.get("datetime"):
        try: when = datetime.fromisoformat(body["datetime"])
        except ValueError: return jsonify(error="datetime 格式应为 ISO 时间"), 400
    result = yijing.cast_game(q, when)
    result["ai"] = ai_synth.synthesize(result["fact_sheet"])
    # 登记本局结构化特征供反馈进化(不存问题原文);外部模型时用本地影子分量学习
    local = result["ai"] if result["ai"].get("features") else \
        synth_model.synthesize_local(result["fact_sheet"], evolve.current_weights())
    cast_id = uuid.uuid4().hex[:12]
    _CASTS[cast_id] = {**local["features"], "band": local.get("band"),
                       "score": local.get("score")}
    if len(_CASTS) > 200: _CASTS.pop(next(iter(_CASTS)))
    result["cast_id"] = cast_id
    result["evolution"] = evolve.status()
    _save(q, result)
    return jsonify(result)

@app.post("/api/feedback")
def feedback():
    """反馈进化:准/不准/已应验/未应验/说不清,一局只能反馈一次。"""
    body = request.get_json(silent=True) or {}
    features = _CASTS.pop(body.get("cast_id", ""), None)
    if features is None:
        return jsonify(error="本局已反馈或已过期,请重新起卦后再反馈"), 400
    try:
        result = evolve.record_feedback(features, body.get("feedback", ""))
        # 回流界面默认开启(opt-out),取消勾选即不生成结构化记录,程序不自动上传(见数据与免责说明)
        if body.get("share_consent") is True:
            result["share_record"] = share.build_share_record(
                features, result["label"], rating=body.get("rating"),
                comment=body.get("comment", ""))
        return jsonify(result)
    except ValueError as e:
        _CASTS[body["cast_id"]] = features
        return jsonify(error=str(e)), 400

@app.get("/api/evolution")
def evolution_status():
    return jsonify(evolve.status())

@app.post("/api/evolution/rollback")
def evolution_rollback():
    return jsonify(evolve.rollback())

@app.post("/api/evolution/reset")
def evolution_reset():
    return jsonify(evolve.reset())

@app.get("/api/history")
def history():
    if not STORE or not DB.exists(): return jsonify(items=[], store_question=STORE)
    with _db() as c:
        rows = c.execute("SELECT id,created_at,method,question,hexagram,changed FROM history"
                         " ORDER BY id DESC LIMIT 50").fetchall()
    return jsonify(items=[dict(zip(["id","created_at","method","question","hexagram","changed"], r))
                          for r in rows], store_question=STORE)

@app.delete("/api/history/<int:item_id>")
def delete_history(item_id):
    if not STORE or not DB.exists(): return jsonify(ok=False), 404
    with _db() as c:
        cur = c.execute("DELETE FROM history WHERE id=?", (item_id,))
    return jsonify(ok=cur.rowcount > 0)

if __name__ == "__main__":
    app.run(host="127.0.0.1", port=5000, debug=False)
