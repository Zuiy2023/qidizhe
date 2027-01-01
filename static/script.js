"use strict";
const $ = id => document.getElementById(id);
const esc = s => String(s ?? "").replace(/[&<>"]/g, c =>
  ({"&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;"}[c]));
const OPENING = "客官，请坐。心里有什么事，尽管问老道。";  // T-012.22 短开场白,语音10秒内
const ASK = "说说，您想问什么？";
const countChars = q => [...q].filter(c => /[\p{L}\p{N}]/u.test(c)).length;
const sleep = ms => new Promise(r => setTimeout(r, ms));

// T-012.22 结论播报只读精华:结论档位+行动建议+避忌,不全篇朗读
function essenceOf(ai) {
  if (!ai) return "";
  if (ai.band || ai.advice || ai.short_term) {
    const bits = [`客官，这一卦属${ai.band || "胶着"}。`];
    if (ai.short_term || ai.advice) bits.push(`老道的建议是：${ai.short_term || ai.advice}。`);
    if (ai.caution) bits.push(`避忌一句：${ai.caution}。`);
    bits.push("细的都在页面上，您慢慢看。");
    return bits.join("");
  }
  const m = String(ai.text || "").match(/【最后结论】([\s\S]*)$/);
  return (m ? m[1] : String(ai.text || "")).slice(0, 220);
}
// ===== 语音交互(T-012.17 识别+播报;T-012.18 老道士音色) =====
// 只有一种老道士音色(T-012.21 用户定):低沉苍老、慢速停顿。离线优先——
// 本机确认男声压低放慢 → 开源 Piper 离线降调 → 云健男声(联网)→ 未标注/女声大幅压低兜底。
const SR = window.SpeechRecognition || window.webkitSpeechRecognition;
const TTS_OK = "speechSynthesis" in window;
let ttsOn = localStorage.getItem("qidizhe-tts") !== "off";
let ttsAudio = null, ttsSeq = 0, speakStartedAt = 0;
// T-012.22 语音状态机:idle/listening/recognizing/speaking,按钮与状态文案同步
let voiceState = "idle";
function setVoiceState(state, msg) {
  voiceState = state;
  document.body.dataset.voiceState = state;
  const mic = $("micBtn"), stop = $("ttsStop");
  if (mic) {
    mic.classList.toggle("listening", state === "listening");
    mic.classList.toggle("recognizing", state === "recognizing");
    mic.textContent = state === "listening" ? "● 聆听中…点此说完"
      : state === "recognizing" ? "识别中…"
      : state === "speaking" ? "语音提问" : mic.dataset.label || "🎙 语音提问";
    mic.disabled = state === "recognizing";
    mic.setAttribute("aria-pressed", String(state === "listening"));
  }
  if (stop) { stop.hidden = state !== "speaking"; stop.textContent = "⏹ 停止播报"; }
  if (msg != null) voiceStatus(msg);
}
function voiceCaption(text) {
  const c = $("voiceCaption"); if (!c) return;
  c.textContent = text || ""; c.hidden = !text;
}
// 男声/女声名单(T-012.21):微软云系男声/晓系女声、Windows 康康/慧慧瑶瑶、
// Apple 李牧/玉树男声与婷婷/美佳/善怡女声、港台云哲/曉臻等。先判女声再判男声,
// 避免 "female" 含 "male" 误判;旧逻辑在本机只有女声时也会选女声,是女声播报的根源。
const MALE_VOICES = [
  ["yunjian", 60], ["yunyang", 58], ["yunfeng", 56], ["yunhao", 54],
  ["kangkang", 52], ["yunxi", 48], ["yunye", 46], ["yunjhe", 44],
  ["wanlung", 42], ["danny", 40], ["li-mu", 44], ["limu", 44],
  ["yu-shu", 42], ["yushu", 42], ["yunxia", 30],
  ["云健", 60], ["云扬", 58], ["云枫", 56], ["云皓", 54], ["康康", 52],
  ["云希", 48], ["云野", 46], ["云哲", 44], ["云夏", 30],
  ["男声", 50], ["男性", 50], [" male", 50], ["_male", 50], ["-male", 50]];
const FEMALE_HINTS = ["xiaoxiao", "xiaoyi", "xiaochen", "xiaohan", "xiaomeng",
  "xiaomo", "xiaorui", "xiaoshuang", "xiaoxuan", "xiaoyan", "xiaoyou",
  "xiaozhen", "xiaobei", "xiaoni", "xiaoya", "huayan", "hsiaochen",
  "hsiaoyu", "yating", "hiugaai", "hiumaan", "tingting", "ting-ting",
  "meijia", "mei-jia", "sinji", "sin-ji", "huihui", "yaoyao", "female",
  "晓晓", "晓伊", "晓辰", "晓涵", "晓梦", "晓墨", "晓睿", "晓双", "晓萱",
  "晓颜", "晓悠", "晓甄", "晓北", "晓妮", "小雅", "花颜", "婷婷", "美佳",
  "善怡", "慧慧", "瑶瑶", "女声", "女性", "女"];
function classifyVoice(v) {
  const n = (v.name + " " + (v.voiceURI || "")).toLowerCase();
  if (FEMALE_HINTS.some(h => n.includes(h))) return {gender: "female", score: -100};
  let best = 0;
  for (const [hint, sc] of MALE_VOICES) if (n.includes(hint)) best = Math.max(best, sc);
  if (best) return {gender: "male", score: best};
  return {gender: "unknown", score: 0};
}
// 返回 {voice, gender}:优先确认男声,其次未标注性别;只有女声时 gender=female,
// 调用方改走云健男声/Piper,绝不直接拿女声当老道士。
function pickTaoistVoice() {
  const voices = TTS_OK ? speechSynthesis.getVoices() : [];
  const zh = voices.filter(v => /^zh/i.test(v.lang))
    .map(v => ({voice: v, ...classifyVoice(v),
      cn: /zh[-_]cn/i.test(v.lang) ? 5 : 0,
      natural: /neural|natural|online/i.test(v.name) ? 2 : 0}));
  if (!zh.length) return {voice: null, gender: "none"};
  const males = zh.filter(x => x.gender === "male")
    .sort((a, b) => (b.score + b.cn + b.natural) - (a.score + a.cn + a.natural));
  if (males.length) return males[0];
  const unknown = zh.filter(x => x.gender === "unknown")
    .sort((a, b) => (b.cn + b.natural) - (a.cn + a.natural));
  if (unknown.length) return unknown[0];
  return {voice: null, gender: "female", femaleName: zh[0].voice.name};
}
function ttsLabel() {
  $("ttsToggle").textContent = `语音播报:${ttsOn ? "开" : "关"}`;
  $("ttsToggle").setAttribute("aria-pressed", String(ttsOn));
  const pick = pickTaoistVoice();
  $("ttsVoiceNote").textContent = "老道士音色(只有一种):" + (
    pick.gender === "male"
      ? `本机男声「${pick.voice.name}」压低放慢、句间停顿,离线朗读。`
      : pick.gender === "unknown"
      ? `本机音色「${pick.voice.name}」未标注性别,优先离线 Piper 降调/云健男声,确保不是女声。`
      : pick.gender === "female"
      ? `本机只有女声「${pick.femaleName}」,已避开,改用离线 Piper 降调/云健男声。`
      : "本机未找到中文音色,改用离线 Piper 降调/云健男声。")
    + "点「试听」可验证。";
}
function stopSpeak() {
  ttsSeq++;
  if (ttsAudio) { ttsAudio.pause(); ttsAudio.removeAttribute("src"); ttsAudio = null; }
  if (TTS_OK) speechSynthesis.cancel();
  if (voiceState === "speaking") setVoiceState("idle", "");
}
// T-012.22 播报可随时打断:播报中点页面任意处(启动后600ms内与播报按钮除外)即停
document.addEventListener("click", e => {
  if (voiceState !== "speaking" || Date.now() - speakStartedAt < 600) return;
  if (e.target.closest("#ttsPreview,#speakBtn,#ttsToggle,#taoist")) return;
  stopSpeak(); voiceStatus("已停止播报。");
}, true);
// 老年男声调参(参考公开声学特征):基频低、语速0.8~0.9、句间停顿300~500ms、
// 气声/沙哑靠降调与慢速模拟。确认男声 pitch0.72/rate0.82;未标注 pitch0.5;
// 女声仅作全链失败的最后兜底 pitch0.32,确保听感不是女声。
const TAOIST_PARAMS = {male: {rate: .82, pitch: .72},
  unknown: {rate: .8, pitch: .5}, female: {rate: .78, pitch: .32}};
function speakBrowser(text, taoist, pick) {
  if (!TTS_OK || !text) return false;
  const seq = ttsSeq;
  const clean = String(text).replace(/【[^】]*】/g, "。").replace(/\s+/g, " ");
  const parts = clean.split(/(?<=[。！？；，、：])/).filter(x => x.trim());
  const chosen = taoist ? (pick || pickTaoistVoice())
    : {voice: speechSynthesis.getVoices().find(v => /^zh/i.test(v.lang)), gender: "unknown"};
  const voice = chosen.voice ||
    speechSynthesis.getVoices().find(v => /^zh/i.test(v.lang));
  if (!voice || !parts.length) return false;
  const params = taoist ? (TAOIST_PARAMS[chosen.gender] || TAOIST_PARAMS.unknown)
    : {rate: 1, pitch: 1};
  let i = 0;
  const next = () => {
    if (seq !== ttsSeq) return;
    if (i >= parts.length) { if (voiceState === "speaking") setVoiceState("idle", ""); return; }
    const part = parts[i++].trim();
    const u = new SpeechSynthesisUtterance(part);
    u.lang = "zh-CN"; u.rate = params.rate; u.pitch = params.pitch;
    if (voice) u.voice = voice;
    u.onend = u.onerror = () => {
      const pause = /[。！？]$/.test(part) ? 300 : /[；：]$/.test(part) ? 200 : 90;  // T-012.22 停顿更自然
      setTimeout(next, taoist ? pause : 60);
    };
    speechSynthesis.speak(u);
  };
  next();
  return true;
}
async function speakViaServer(text, mode, seq) {
  const r = await fetch("/api/tts", {method: "POST",
    headers: {"Content-Type": "application/json"},
    body: JSON.stringify({text: String(text).slice(0, 1200), mode})});
  if (!r.ok) throw new Error("tts " + r.status);
  const url = URL.createObjectURL(await r.blob());
  if (seq !== ttsSeq || !ttsOn) { URL.revokeObjectURL(url); return true; }
  ttsAudio = new Audio(url);
  ttsAudio.onended = () => { URL.revokeObjectURL(url); if (voiceState === "speaking") setVoiceState("idle", ""); };
  await ttsAudio.play();
  return true;
}
async function speak(text) {
  if (!ttsOn || !text) return;
  stopSpeak();
  speakStartedAt = Date.now();
  setVoiceState("speaking", "老道士播报中…点任意处可打断。");
  const seq = ttsSeq;
  const pick = pickTaoistVoice();
  if (pick.gender === "male") { speakBrowser(text, true, pick); return; }
  // 无确认男声:离线 Piper 降调优先,其次云健男声(联网,保证男声),
  // 全失败才用未标注/女声大幅压低兜底——默认听感绝不是女声。
  for (const mode of ["offline", "edge"]) {
    try { await speakViaServer(text, mode, seq); return; }
    catch (e) { /* 继续下一档回落 */ }
    if (seq !== ttsSeq || !ttsOn) return;
  }
  if (!speakBrowser(text, true, pick)) setVoiceState("idle", "");
}
$("ttsToggle").addEventListener("click", () => {
  ttsOn = !ttsOn; localStorage.setItem("qidizhe-tts", ttsOn ? "on" : "off");
  if (!ttsOn) stopSpeak();
  ttsLabel(); if (ttsOn) speak("客官，老道在此。");
});
$("ttsStop").addEventListener("click", stopSpeak);
$("ttsPreview").addEventListener("click", () => {
  if (!ttsOn) { ttsOn = true; localStorage.setItem("qidizhe-tts", "on"); ttsLabel(); }
  speak("客官，请坐。心里有什么事，尽管问老道。");
});
if (TTS_OK) speechSynthesis.onvoiceschanged = ttsLabel;
ttsLabel();

let recog = null, listening = false, silenceTimer = null;
function voiceStatus(msg) { $("voiceStatus").textContent = msg; }
function stopListening() {
  listening = false; clearTimeout(silenceTimer);
  if (voiceState === "listening" || voiceState === "recognizing") setVoiceState("idle");
}
function micRetry(msg) {  // 识别失败:明确重试引导,按钮变「再说一次」
  stopListening(); voiceCaption("");
  $("micBtn").dataset.label = "🎙 再说一次";
  setVoiceState("idle", msg + " 点「再说一次」重试，或直接打字。");
  $("question").focus();
}
$("micBtn").addEventListener("click", () => {
  if (!SR) { voiceStatus("此浏览器不支持语音识别,请打字提问(Chrome/Edge 支持较好)。"); $("question").focus(); return; }
  if (listening) { setVoiceState("recognizing", "识别中…"); recog && recog.stop(); return; }
  stopSpeak();
  $("micBtn").dataset.label = "🎙 语音提问";
  setVoiceState("listening", "正在启动麦克风…");  // 立即反馈,启动快
  voiceCaption("…");
  recog = new SR();
  recog.lang = "zh-CN"; recog.interimResults = true; recog.maxAlternatives = 1;
  recog.continuous = false;
  let finalText = "", heard = false;
  const armSilence = () => { clearTimeout(silenceTimer);
    silenceTimer = setTimeout(() => { if (listening && !heard) recog.stop(); }, 6000); };
  recog.onstart = () => { listening = true;
    setVoiceState("listening", "● 聆听中，请说话…说完停顿即可，或点按钮结束。"); armSilence(); };
  recog.onresult = e => {
    heard = true; armSilence();
    let interim = "";
    finalText = "";
    for (const r of e.results) { if (r.isFinal) finalText += r[0].transcript; else interim += r[0].transcript; }
    const text = (finalText + interim).trim();
    if (text) { voiceCaption(text);  // 实时字幕
      $("question").value = text.slice(0, 200);
      $("question").dispatchEvent(new Event("input")); }
  };
  recog.onerror = e => {
    if (e.error === "aborted") { stopListening(); return; }
    micRetry(e.error === "not-allowed" || e.error === "service-not-allowed"
      ? "麦克风权限被拒,请在浏览器设置里允许麦克风。"
      : e.error === "no-speech" ? "没听清，刚才太安静了。"
      : e.error === "network" ? "语音识别服务连不上(需联网)。"
      : "语音识别出错。");
  };
  recog.onend = () => {
    const q = finalText.trim(), was = listening;
    clearTimeout(silenceTimer); listening = false;
    if (q && countChars(q) > 0) {
      voiceCaption(q);
      setVoiceState("recognizing", `听清了：「${q}」正在起卦，请稍候…`);
      cast().finally(() => { voiceCaption(""); if (voiceState === "recognizing") setVoiceState("idle", ""); });
    } else if (was && voiceState !== "idle") micRetry("没听清。");
  };
  try { recog.start(); } catch (e) { micRetry("语音识别启动失败。"); }
});

let openingDone = false;
async function openScene() {
  if (openingDone || !$("panel").hidden) return;
  openingDone = true;
  $("hint").hidden = true;
  $("bubble").hidden = false;
  $("taoist").classList.add("speaking");
  speak(OPENING + ASK);
  $("ask").textContent = ASK;
  $("panel").hidden = false;  // T-012.22 面板立即可用,不等开场白播完
  const o = $("opening"); o.textContent = "";
  for (const ch of OPENING) { o.textContent += ch; await sleep(45); }
  $("taoist").classList.remove("speaking");
  if (!SR && voiceState !== "speaking") voiceStatus("提示:此浏览器不支持语音识别,可打字提问;语音播报仍可用。");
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
  stopSpeak();
  voiceStatus("");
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
  $("castBtn").disabled = true; voiceStatus("老道士摇卦中，请稍候…");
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
         <div class="btns"><button type="button" id="speakBtn">朗读结论精华</button></div></div>`
      : `<div class="card conclusion"><h2>③ AI 综合 · 最后结论</h2><p>${esc(ai.message)}</p></div>`;
    if (ai.status === "ok") {
      speak(essenceOf(ai));  // 只读精华段
      $("speakBtn").addEventListener("click", () => {
        if (!TTS_OK) { /* 无浏览器语音时走服务端男声,仍可朗读 */ }
        if (!ttsOn) { ttsOn = true; localStorage.setItem("qidizhe-tts", "on"); ttsLabel(); }
        speak(essenceOf(ai));
      });
    }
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
