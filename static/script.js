"use strict";
const $ = id => document.getElementById(id);
const esc = s => String(s ?? "").replace(/[&<>"]/g, c =>
  ({"&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;"}[c]));
const OPENING = "客官，请坐。心里有什么事，尽管问老道。";  // T-012.22 短开场白
const ASK = "说说，您想问什么？";
const countChars = q => [...q].filter(c => /[\p{L}\p{N}]/u.test(c)).length;
const sleep = ms => new Promise(r => setTimeout(r, ms));
function castStatus(msg) { const el = $("castStatus"); if (el) el.textContent = msg; }

// T-012.23 语音交互已移除(用户定:等有好的skill能做好语音交互时再加),只保留文字提问
let openingDone = false;
async function openScene() {
  if (openingDone || !$("panel").hidden) return;
  openingDone = true;
  $("hint").hidden = true;
  $("bubble").hidden = false;
  $("taoist").classList.add("speaking");
  $("ask").textContent = ASK;
  $("panel").hidden = false;  // T-012.22 面板立即可用,不等开场白播完
  const o = $("opening"); o.textContent = "";
  for (const ch of OPENING) { o.textContent += ch; await sleep(45); }
  $("taoist").classList.remove("speaking");
  $("panel").scrollIntoView({behavior: "smooth", block: "nearest"});
  $("question").focus();
}
$("taoist").addEventListener("click", openScene);
// #taoist 为透明 <button>,Enter/空格由浏览器原生触发 click,键盘可达
$("question").addEventListener("input", e => {
  $("charMeta").textContent = `字数参与梅花起卦:共 ${countChars(e.target.value)} 字(只计汉字与字母数字)`;
});
$("question").addEventListener("keydown", e => { if (e.key === "Enter") cast(); });
$("castBtn").addEventListener("click", cast);
$("againBtn").addEventListener("click", () => {
  castStatus("");
  $("stage").innerHTML = ""; $("result").innerHTML = "";
  $("question").value = ""; $("charMeta").textContent = "字数参与梅花起卦:共 0 字(只计汉字与字母数字)";
  $("againBtn").hidden = true; $("panel").hidden = false;
  $("coinStage").hidden = true; $("coins").innerHTML = ""; $("yaoBuild").innerHTML = "";
  $("hexNav").hidden = true;
  ["navCoin", "navMain", "navAux"].forEach(id => $(id).setAttribute("aria-expanded", "false"));
  $("scene").scrollIntoView({behavior: "smooth"}); $("question").focus();
  window.scrollTo({top: 0, behavior: "smooth"});
});

// 开元通宝写实图(T-012.16 生成图,四字上开下元右通左宝/背面素背月纹):
// 3D 双面结构,翻滚中正反交替,落定面与后端 throws 一致(阳=背面,阴=字面)
const REDUCED = matchMedia("(prefers-reduced-motion: reduce)").matches;
function coinHtml(face, still) {
  const back = face === "阳";
  return `<span class="coin3d${still ? " still" : ""}" role="img" aria-label="开元通宝${back ? "背面" : "字面"}">
    <span class="coin-inner" style="transform:rotateY(${back ? 180 : 0}deg)">
      <img class="coin-side" src="/static/coin-face.svg" alt="" draggable="false">
      <img class="coin-side coin-side-back" src="/static/coin-back.svg" alt="" draggable="false">
    </span></span>`;
}
// 真实感投币:龟壳摇晃(三币在壳内)→倾倒抛出→3D翻滚抛物线→落桌回弹→落定
async function animateThrow(coins) {
  const zone = $("coins"), shell = $("shell"), shadows = [...$("coinShadows").children];
  zone.innerHTML = coins.map(c => coinHtml(c)).join("");
  const els = [...zone.children];
  if (REDUCED) { shell.classList.remove("shaking", "pouring"); return; }
  shell.classList.remove("pouring"); shell.classList.add("shaking");
  els.forEach(el => el.style.opacity = "0");
  shadows.forEach(sh => sh.style.opacity = "0");
  await sleep(620);                       // 摇壳
  // 倾倒后龟甲退到左侧缩小(T-012.21),铜钱路径与落桌区完整露出,不再被壳挡住
  shell.classList.remove("shaking"); shell.classList.add("pouring");
  await sleep(300);                       // 等龟甲退开再抛币
  const jobs = els.map((el, i) => {
    const back = coins[i] === "阳";
    const turns = 3 + i;                  // 整圈数,落定面由 back 决定
    const endY = (turns * 360 + (back ? 180 : 0));
    const dx = (i - 1) * 14, dy = [-8, 4, -3][i], rot = [-16, 7, 20][i];
    el.style.opacity = "1";
    const inner = el.querySelector(".coin-inner");
    inner.animate([
      {transform: "rotateY(0deg) rotateX(0deg)"},
      {transform: `rotateY(${endY * .55}deg) rotateX(160deg)`, offset: .55},
      {transform: `rotateY(${endY}deg) rotateX(360deg)`}],
      {duration: 780, delay: i * 110, easing: "cubic-bezier(.25,.6,.35,1)", fill: "forwards"});
    const flight = el.animate([
      {transform: `translate(${-128 - dx}px,-92px) rotate(${-rot * 2}deg) scale(.78)`, opacity: 0},
      {transform: `translate(${-52 + dx * .4}px,-126px) rotate(${rot}deg) scale(1.04)`, opacity: 1, offset: .34},
      {transform: `translate(${dx}px,${dy + 5}px) rotate(${rot * .4}deg) scale(1)`, offset: .72},
      {transform: `translate(${dx}px,${dy - 11}px) rotate(${rot * .2}deg)`, offset: .85},
      {transform: `translate(${dx}px,${dy + 2}px) rotate(${rot * .12}deg)`, offset: .94},
      {transform: `translate(${dx}px,${dy}px) rotate(0deg)`}],
      {duration: 820, delay: i * 110, easing: "cubic-bezier(.3,.7,.4,1)", fill: "forwards"});
    shadows[i].animate([
      {transform: "scale(.35)", opacity: 0},
      {transform: "scale(.55)", opacity: .25, offset: .38},
      {transform: "scale(1.05)", opacity: .55, offset: .72},
      {transform: "scale(.8)", opacity: .4, offset: .85},
      {transform: "scale(1)", opacity: .5}],
      {duration: 820, delay: i * 110, easing: "ease-out", fill: "forwards"});
    return flight.finished.catch(() => {});
  });
  await Promise.all(jobs);
  // 龟甲留在左侧不回中间,落定三币完整可见;下一投开始时才回位摇晃
  await sleep(160);                       // 落定停顿,看清正反
}
function miniYaoHtml(lines, moving) {
  return [...lines].map((b, i) => ({b, i})).reverse().map(({b, i}) =>
    `<span class="mini-row${moving.includes(i) ? " moving" : ""}">${b === "1" ? "<i></i>" : "<i></i><i></i>"}</span>`).join("");
}
// 第二/三/四页默认隐藏,点古币/主卦/辅卦展开,再点收起
function togglePage(pageId, btnId) {
  const page = $(pageId), btn = $(btnId);
  if (!page) return;
  page.hidden = !page.hidden;
  btn.setAttribute("aria-expanded", String(!page.hidden));
  if (!page.hidden) page.scrollIntoView({behavior: "smooth", block: "nearest"});
}
$("navCoin").addEventListener("click", () => togglePage("pageThrow", "navCoin"));
$("navMain").addEventListener("click", () => togglePage("pageZhouyi", "navMain"));
$("navAux").addEventListener("click", () => togglePage("pageMeihua", "navAux"));

function yaoHtml(lines, moving) {
  return [...lines].map((b, i) => ({b, i})).reverse().map(({b, i}) =>
    `<div class="yao-row${moving.includes(i) ? " moving" : ""}"><span class="yao-bars">${
      b === "1" ? "<i></i>" : "<i></i><i></i>"}</span><span class="yao-mark">${
      moving.includes(i) ? "○动" : ""}</span></div>`).join("");
}
function hexCard(title, d, extra) {
  const h = d.hexagram;
  let html = `<div class="card"><h2>${title}</h2><h3>第${h.number}卦 ${esc(h.name)}卦</h3>
    <div class="yao">${yaoHtml(h.lines, d.moving)}</div>
    <p>上卦${esc(h.upper)} · 下卦${esc(h.lower)}</p>
    <p><b>卦辞:</b>${esc(h.judgment)}<br><span class="simp">${esc(d.judgment_simplified)}</span></p>
    <p><b>白话:</b>${esc(d.baihua)}</p>`;
  if (d.moving_texts.length)
    html += d.moving_texts.map(m =>
      `<p><b>动爻 ${esc(m.label)}:</b>${esc(m.text)}<br><span class="simp">${esc(m.text_simplified)}</span></p>`).join("");
  if (d.changed) html += `<p><b>变卦:</b>第${d.changed.number}卦 ${esc(d.changed.name)}卦 —— ${esc(d.changed.judgment)}</p>`;
  html += `<p><b>互卦:</b>第${d.mutual.number}卦 ${esc(d.mutual.name)}卦</p>${extra || ""}</div>`;
  return html;
}

async function cast() {
  const q = $("question").value.trim();
  if (!q || countChars(q) === 0) { $("charMeta").textContent = "请先说出您心中疑惑(至少一个汉字或字母数字)"; return; }
  $("castBtn").disabled = true; castStatus("老道士摇卦中，请稍候…");
  $("stage").innerHTML = ""; $("result").innerHTML = ""; $("againBtn").hidden = true;
  try {
    const resp = await fetch("/api/cast", {method: "POST", headers: {"Content-Type": "application/json"},
      body: JSON.stringify({question: q})});
    const data = await resp.json();
    if (!resp.ok) throw new Error(data.error || "请求失败");
    // 开元通宝逐投动画:正反面与后端 throws 逐投一致,同一局只算一次
    // 第二页(投币结果)默认隐藏,点场景古币展开
    $("stage").innerHTML = `<div class="card" id="pageThrow" hidden><h2>三枚开元通宝投六次</h2><div id="throws"></div>
      <p class="meta">所问:${esc(data.question)} · 共 ${data.char_count} 字 · ${esc(data.asked_at.replace("T", " "))}</p></div>`;
    $("scene").scrollIntoView({behavior: "smooth"});
    $("hexNav").hidden = true;
    $("coinStage").hidden = false; $("yaoBuild").innerHTML = "";
    for (let i = 0; i < data.coin.throws.length; i++) {
      const t = data.coin.throws[i];
      await animateThrow(t.coins);
      // 落定成爻:自下而上逐爻堆出卦象,动爻标红
      const yang = t.yang;
      $("yaoBuild").innerHTML += `<div class="yao-line${t.moving ? " moving" : ""}">${
        yang ? "<i></i>" : "<i></i><i></i>"}</div>`;
      $("throws").innerHTML += `<span class="throw">第${i + 1}投 ${t.coins.map(c => c === "阳" ? "背" : "字").join(" ")} ${esc(t.yao)}${t.moving ? "·动" : ""}</span>`;
      await sleep(380);
    }
    const quci = `<p><b>变占取辞:</b>${esc(data.coin.quci.rule)}</p>` +
      data.coin.quci.texts.map(t =>
        `<p>${t.primary ? "<b>★主辞</b> " : ""}${esc(t.label)}:${esc(t.text)}<br><span class="simp">${esc(t.text_simplified)}</span></p>`).join("");
    const coinCard = hexCard("① 周易结果(铜钱卦)", data.coin, quci);
    const dv = data.plum.derivation, lu = data.plum.lunar;
    const rem = (n, m, take) => { const r = n % m; return r === 0 ? `余0→取${take}` : `余${r}`; };
    const plumExtra = `<p><b>梅花推导:</b>阴历${lu.year}年${lu.is_leap_month ? "闰" : ""}${lu.month}月${lu.day}日 ${esc(lu.shichen)}时;
      年支${dv.year_branch_num}+月${dv.month}+日${dv.day}+时${dv.shichen_num}=${dv.total},
      上卦${dv.total}÷8${rem(dv.total, 8, 8)}→${esc(data.plum.upper)},下卦(${dv.total}+字数${data.char_count})÷8${rem(dv.total + data.char_count, 8, 8)}→${esc(data.plum.lower)},
      动爻(${dv.total}+${data.char_count})÷6${rem(dv.total + data.char_count, 6, 6)}→第${dv.moving_num}爻</p>
      <p><b>体用五行:</b>体${esc(data.plum.ti)}、用${esc(data.plum.yong)},${esc(data.plum.relation)}(${esc(data.plum.tendency)})</p>`;
    // 起卦后场景区并排:古币 + 主卦(下标主) + 辅卦(下标辅,梅花在右)
    $("coinStage").hidden = true;
    const lastThrow = data.coin.throws[data.coin.throws.length - 1];
    $("navCoins").innerHTML = lastThrow.coins.map(c => coinHtml(c, true)).join("");
    $("navMainYao").innerHTML = miniYaoHtml(data.coin.hexagram.lines, data.coin.moving);
    $("navAuxYao").innerHTML = miniYaoHtml(data.plum.hexagram.lines, data.plum.moving);
    ["navCoin", "navMain", "navAux"].forEach(id => $(id).setAttribute("aria-expanded", "false"));
    $("hexNav").hidden = false;
    $("hint").textContent = "点古币看投币 · 点主卦看周易 · 点辅卦看梅花";
    $("hint").hidden = false;
    // 第三页(周易)/第四页(梅花)默认隐藏,点主卦/辅卦展开;AI 结论与反馈常显
    $("result").innerHTML = `<div id="pageZhouyi" hidden>${coinCard}</div>` +
      `<div id="pageMeihua" hidden>${hexCard("② 梅花辅助结果(时间+字数)", data.plum, plumExtra)}</div>`;
    await sleep(600);
    const ai = data.ai;
    $("result").innerHTML += ai.status === "ok"
      ? `<div class="card conclusion"><h2>③ AI 综合 · 最后结论</h2><p class="ai">${esc(ai.text)}</p>
         <p class="meta">模型:${esc(ai.model)}${ai.band ? ` · 综合:${esc(ai.band)}(${ai.score}/10,两卦一致度${esc(ai.agreement)})` : ""};只综合不改卦。仅供娱乐参考。</p>
</div>`
      : `<div class="card conclusion"><h2>③ AI 综合 · 最后结论</h2><p>${esc(ai.message)}</p></div>`;
    // 反馈进化入口(T-019):一局一次,只调综合权重,不存问题原文
    $("result").innerHTML += `<div class="card" id="feedbackCard"><h3>这一卦准不准?</h3>
      <p class="meta">反馈只会小步调整综合权重,让模型慢慢贴合您;不改卦,不保存问题原文。
      当前进化代数 ${data.evolution.generation},已收反馈 ${data.evolution.feedback_count} 条。</p>
      <p class="meta">整体评价:
        <label><input type="radio" name="rating" value="好">好</label>
        <label><input type="radio" name="rating" value="一般">一般</label>
        <label><input type="radio" name="rating" value="不好">不好</label></p>
      <p><input id="fbComment" maxlength="80" placeholder="一句话评价(可选,请勿填个人信息)"></p>
      <p class="meta"><label><input type="checkbox" id="shareConsent" checked>
        反馈回流默认开启:把本局结构化信息(类别/卦象/动爻/体用/档位/准不准/整体评价/一句话评价)
        回流用于迭代分析模型;不含问题原文与个人信息,生成后由我手动提交(不自动上传)。不同意请取消勾选,随时可关。
        详见《数据与免责说明》。</label></p>
      <div class="btns">
        <button data-fb="accurate">准</button><button data-fb="inaccurate">不准</button>
        <button data-fb="fulfilled">已应验</button><button data-fb="not_fulfilled">未应验</button>
        <button data-fb="neutral">说不清</button>
      </div><p class="meta" id="fbMsg"></p>
      <div class="btns"><button id="rollbackBtn">回滚上一版权重</button>
      <button id="resetEvoBtn">重置进化</button></div></div>`;
    document.querySelectorAll("[data-fb]").forEach(b => b.addEventListener("click", async () => {
      document.querySelectorAll("[data-fb]").forEach(x => x.disabled = true);
      try {
        const r = await (await fetch("/api/feedback", {method: "POST",
          headers: {"Content-Type": "application/json"},
          body: JSON.stringify({cast_id: data.cast_id, feedback: b.dataset.fb,
            share_consent: $("shareConsent").checked,
            rating: (document.querySelector('input[name="rating"]:checked') || {}).value || null,
            comment: $("fbComment").value})})).json();
        $("fbMsg").textContent = r.ok
          ? `已记下「${r.label}」,权重小步调整,进化代数 ${r.generation}。`
          : (r.error || "反馈失败");
        if (r.ok && r.share_record) {
          const rec = JSON.stringify(r.share_record, null, 2);
          $("fbMsg").innerHTML += `<br>回流记录已生成(未自动上传):` +
            `<br><textarea readonly rows="6" style="width:100%">${esc(rec)}</textarea>` +
            `<br><button id="dlShare">导出反馈文件</button> ` +
            `<a target="_blank" rel="noopener" href="https://github.com/Zuiy2023/qidizhe/issues/new?template=feedback.yml&title=${encodeURIComponent("[反馈回流] " + r.share_record.fingerprint)}&body=${encodeURIComponent(rec)}">去 GitHub 手动提交</a>`;
          $("dlShare").addEventListener("click", () => {
            const a = document.createElement("a");
            a.href = URL.createObjectURL(new Blob([rec], {type: "application/json"}));
            a.download = "qidizhe-feedback.json"; a.click();
          });
        }
      } catch (e) { $("fbMsg").textContent = "反馈失败:" + e.message; }
    }));
    const evoAction = async (path, okMsg) => {
      const r = await (await fetch(path, {method: "POST"})).json();
      $("fbMsg").textContent = r.message || okMsg;
    };
    $("rollbackBtn").addEventListener("click", () => evoAction("/api/evolution/rollback"));
    $("resetEvoBtn").addEventListener("click", () => evoAction("/api/evolution/reset"));
    $("againBtn").hidden = false;
    loadHistory();
  } catch (e) {
    $("result").innerHTML = `<div class="card">请求失败:${esc(e.message)}</div>`;
  } finally { $("castBtn").disabled = false; }
}

async function loadHistory() {
  try {
    const data = await (await fetch("/api/history")).json();
    if (!data.store_question) { $("historyBox").innerHTML = ""; return; }
    $("historyBox").innerHTML = `<div class="card"><h3>历史记录</h3>` +
      (data.items.map(it => `<p>${esc(it.created_at)} ${esc(it.question)} → ${esc(it.hexagram)}
        <button data-del="${it.id}">删除</button></p>`).join("") || "<p>暂无</p>") + "</div>";
    document.querySelectorAll("[data-del]").forEach(b => b.addEventListener("click", async () => {
      await fetch(`/api/history/${b.dataset.del}`, {method: "DELETE"}); loadHistory();
    }));
  } catch (e) { /* 历史为外围,失败不挡主流程 */ }
}
loadHistory();
