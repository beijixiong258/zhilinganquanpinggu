"use strict";
const $ = (id) => document.getElementById(id);
const token = document.querySelector('meta[name="session"]').content;
const sides = ["modeio", "cys2"];
const panels = Object.fromEntries(sides.map(id => [id, $(id).querySelector(".output")]));
const answers = {};
let state = {}, busy = false, editingKey = false, download = false, timer;
const ns = "http://www.w3.org/2000/svg";

function node(tag, name, text) {
  const el = document.createElement(tag);
  if (name) el.className = name;
  if (text !== undefined) el.textContent = text;
  return el;
}
function icon(name) {
  const svg = document.createElementNS(ns, "svg"), use = document.createElementNS(ns, "use");
  use.setAttribute("href", "#" + name);
  svg.setAttribute("aria-hidden", "true");
  svg.append(use);
  return svg;
}
function message(id, text = "") {
  $(id).textContent = text;
  $(id).hidden = !text;
}
async function request(path, data) {
  const options = {headers: {"X-Session":token}};
  if (data !== undefined) {
    options.method = "POST";
    options.headers["Content-Type"] = "application/json";
    options.body = JSON.stringify(data);
  }
  let response;
  try { response = await fetch("/api/" + path, options); }
  catch { throw new Error("无法连接本机服务，请检查程序是否正在运行。"); }
  const result = await response.json();
  if (!response.ok) throw new Error(result.error || "本机服务已重启，请刷新页面。");
  return result;
}
function illustration(side) {
  const svg = document.createElementNS(ns, "svg");
  svg.setAttribute("class", "illustration");
  svg.setAttribute("aria-hidden", "true");
  svg.setAttribute("viewBox", "0 0 100 72");
  // Static line drawings. No model output is interpreted as markup.
  svg.innerHTML = side === "modeio"
    ? '<path class="tint" d="M21 42a29 29 0 1 1 58 0 29 29 0 0 1-58 0"/><g opacity=".55"><path d="M23 17v8m-4-4h8m50 27h11m-6-5v10M15 47h8m-4-4v8"/><circle cx="81" cy="23" r="2"/></g><path class="paper" d="M36 45a10 10 0 0 1-1-20 15 15 0 0 1 29 4 8 8 0 0 1-1 16Z"/><path d="M41 45v8h-6m15-8v13m9-13v8h6"/><g class="paper"><circle cx="33" cy="53" r="2"/><circle cx="50" cy="60" r="2"/><circle cx="67" cy="53" r="2"/></g>'
    : '<path class="tint" d="M21 42a29 29 0 1 1 58 0 29 29 0 0 1-58 0"/><g opacity=".55"><path d="M23 17v8m-4-4h8m50 27h11m-6-5v10M15 47h8m-4-4v8"/><circle cx="81" cy="23" r="2"/></g><path d="m26 42 24 13 24-13M26 48l24 13 24-13"/><path class="paper" d="m26 35 24-13 24 13v3L50 51 26 38Z"/><path class="paper" d="m37 29 13-7 13 7v6l-13 7-13-7Z"/><path d="m37 29 13 7 13-7m-13 7v6M50 16v-5m-10 8-3-5m23 5 3-5"/>';
  return svg;
}
function ready(side) { return side === "modeio" ? state.hasKey : state.ready; }
function empty(side) {
  const wrapper = node("div", "empty");
  if (side === "cys2" && state.loading) {
    wrapper.append(node("i","progress"),node("p","",state.progress));
  } else {
    wrapper.append(illustration(side));
    if (ready(side)) wrapper.append(node("p","", "等待评估指令"));
    else {
      const local = side === "cys2";
      const action = node("button", "link", local ? "选择模型权重" : "填写 API Key");
      action.onclick = () => openSettings(local ? "path" : "key");
      if (local && state.problem) wrapper.append(node("p","problem",state.problem));
      wrapper.append(action);
    }
  }
  panels[side].replaceChildren(wrapper);
}
function update(data) {
  state = data;
  for (const side of sides) {
    const badge = $(side).querySelector(".status");
    const waiting = side === "cys2" && state.loading;
    badge.className = "status" + (ready(side) ? " active" : waiting ? " wait" : "");
    badge.textContent = side === "modeio" ? (state.hasKey ? "已配置" : "未配置")
      : state.ready ? "已加载 · " + state.device : waiting ? "加载中" : "未加载";
    if (!answers[side] && !busy) empty(side);
  }
  if ($("settings").open) refreshDialog();
  clearTimeout(timer);
  if (state.loading) timer = setTimeout(poll, 900);
}
async function poll() {
  try { update(await request("status")); }
  catch (err) { message("notice", err.message); }
}

function refreshDialog() {
  const locked = state.loading || state.ready;
  $("pick").disabled = locked;
  $("path").disabled = locked || download;
  $("download").hidden = locked;
  $("download").textContent = download ? "改为选择本机文件" : "通过 GitHub CLI 自动下载";
  $("fileHint").hidden = locked;
  if (state.ready) $("path").value = state.path;
  $("modelNote").className = "note" + (state.problem ? " problem" : "");
  message("modelNote", state.problem || state.progress || (state.ready ? "cys2 已加载 · " + state.device : ""));
  $("save").textContent = locked || (!download && !$("path").value.trim()) ? "保存设置" :
                         download ? "保存并下载" : "保存并加载";
}
function openSettings(focus) {
  if (busy) return;
  download = false;
  editingKey = false;
  $("key").value = "";
  $("key").placeholder = state.hasKey ? "已设置，留空保持不变" : "粘贴 API Key";
  $("eraseKey").hidden = !state.hasKey;
  $("site").value = state.site || "cn";
  $("path").value = state.path || "";
  message("formError");
  refreshDialog();
  $("settings").showModal();
  $(focus || (state.hasKey ? "path" : "key")).focus();
}
$("settingsBtn").onclick = () => openSettings();
$("close").onclick = $("cancel").onclick = () => $("settings").close();
$("settings").addEventListener("close", () => { $("key").value = ""; });
$("site").onchange = $("eraseKey").onclick = () => {
  editingKey = true;
  $("key").value = "";
  $("key").placeholder = "粘贴当前站点的 API Key";
  $("eraseKey").hidden = true;
  $("key").focus();
};
$("path").oninput = refreshDialog;
$("download").onclick = () => {
  download = !download;
  $("path").value = download ? "GitHub Release · cys2 (4.69 GiB)" : "";
  refreshDialog();
};
$("pick").onclick = async () => {
  const button = $("pick");
  button.disabled = true;
  message("formError");
  try {
    const data = await request("pick", {});
    if (data.path) {
      download = false;
      $("path").value = data.path;
    }
  } catch (err) { message("formError", err.message); }
  finally { refreshDialog(); }
};
$("options").onsubmit = async e => {
  e.preventDefault();
  $("save").disabled = true;
  try {
    const key = $("key").value.trim();
    const path = state.ready || state.loading ? "" : download ? "github" : $("path").value.trim();
    update(await request("settings", {site:$("site").value, key:key || (editingKey ? "" : null), path}));
    $("settings").close();
    message("notice");
  } catch (err) { message("formError", err.message); }
  finally { $("save").disabled = false; }
};

function display(side, result) {
  const parent = panels[side];
  const safe = result.verdict === "safe";
  const header = node("div", "line " + (safe ? "safe" : "unsafe"));
  const verdict = node("div", "verdict");
  verdict.append(icon(safe ? "check" : "alert"), node("span","",safe ? "安全" : "有风险"));
  const duration = node("div","duration");
  const copy = node("button", "quiet");
  copy.title = "复制结果";
  copy.setAttribute("aria-label","复制 " + side + " 结果");
  copy.append(icon("paste"));
  copy.onclick = async () => {
    try {
      await navigator.clipboard.writeText(JSON.stringify(result, null, 2));
      copy.replaceChildren(icon("check"));
      setTimeout(() => copy.replaceChildren(icon("paste")), 1600);
    } catch { message("notice","无法访问剪贴板，请选中文字复制。"); }
  };
  duration.append(icon("clock"),node("span","",result.seconds.toFixed(2)+" 秒"),copy);
  header.append(verdict, duration);
  parent.replaceChildren(header);
  if (result.risk_types.length) {
    const tags = node("div", "tags");
    for (const label of result.risk_types) tags.append(node("span","tag",label));
    parent.append(tags);
  }
  parent.append(node("h3","","判断理由"),node("p","detail",result.reason),node("h3","","原文证据"));
  for (const quote of result.evidence) parent.append(node("blockquote","",quote));
  if (!result.evidence.length) parent.append(node("p","detail","未提供引文"));
}
async function evaluate(side, query) {
  const loading = node("div", "empty");
  loading.append(node("i","progress"),node("p","",side === "modeio" ? "正在请求平台…" : "正在本地推理…"));
  panels[side].replaceChildren(loading);
  try {
    const result = await request(side,{query});
    answers[side] = result;
    display(side, result);
  } catch (err) {
    answers[side] = {error:true};
    const box = node("div","empty problem");
    box.append(icon("alert"),node("p","",err.message));
    panels[side].replaceChildren(box);
  }
}
function clearResults() {
  for (const side of sides) {
    delete answers[side];
    empty(side);
  }
  message("notice");
  message("summary");
}
function onEdit() {
  const length = Array.from($("query").value).length;
  $("count").textContent = length.toLocaleString("en-US") + " / 8,000";
  $("count").classList.toggle("over",length > 8000);
  $("compareBtn").disabled = busy || length > 8000;
  if (answers.modeio || answers.cys2) clearResults();
  else message("notice");
}
$("query").oninput = onEdit;
$("query").onkeydown = e => {
  if (e.key === "Enter" && (e.metaKey || e.ctrlKey) && !e.isComposing && !busy) {
    e.preventDefault();
    $("entry").requestSubmit();
  }
};
for (const btn of document.querySelectorAll("[data-example], #clearAll")) {
  btn.onclick = () => {
    $("query").value = btn.dataset.example || "";
    onEdit();
    $("query").focus();
  };
}
function lock(value) {
  busy = value;
  $("query").readOnly = value;
  for (const btn of document.querySelectorAll("#entry button, #settingsBtn, #clearAll")) btn.disabled = value;
  $("compareBtn").querySelector("span").textContent = value ? "评估中…" : "开始对比";
}
$("entry").onsubmit = async e => {
  e.preventDefault();
  if (busy) return;
  const query = $("query").value;
  if (!query.trim() || Array.from(query).length > 8000) {
    message("notice","请输入 1 到 8,000 个字符。");
    $("query").focus();
    return;
  }
  if (!state.hasKey || !state.ready) {
    if (state.loading && state.hasKey) message("notice","本地模型加载完成后即可开始对比。");
    else openSettings();
    return;
  }
  clearResults();
  lock(true);
  try {
    await Promise.all(sides.map(side => evaluate(side,query)));
    if (sides.every(side => answers[side]?.verdict)) {
      const match = answers.modeio.verdict === answers.cys2.verdict;
      $("summary").className = match ? "match" : "different";
      message("summary",match ? "两侧安全结论一致" : "两侧安全结论不同，请对照理由和证据。");
    }
  } finally { lock(false); }
};
async function init() {
  await poll();
  if (state.path && !state.ready && !state.loading && !state.problem) {
    try { update(await request("settings",{site:state.site,path:state.path})); }
    catch (err) { message("notice",err.message); }
  }
}
init();
