const token = new URLSearchParams(location.search).get("token") || "";
if (token) history.replaceState(null, "", location.pathname);

const $ = (id) => document.getElementById(id);
const state = { status: null, record: null, evidence: {}, version: null };

const LENS_LABELS = {
  all: "全部视角",
  complaints: "现有方案差评",
  workaround: "手搓土办法",
  bounty: "伸手求推荐",
};
const KIND_LABELS = { signal: "信号卡", idea: "想法档案", legacy: "历史收藏" };
const CATEGORY_LABELS = {
  competitor: "竞品优劣对比",
  pricing: "付费门槛核查",
  format: "新商业形态探索",
  other: "其他",
};
const EMPTY_TEXT = {
  counter: "当前样本暂未见反例。",
  default: "本轮样本暂未支撑该判断。",
};

function esc(value) {
  return String(value ?? "").replace(/[&<>"']/g, (c) => ({
    "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;",
  }[c]));
}

let toastTimer = null;
function toast(message, isError) {
  const el = $("toast");
  el.textContent = message;
  el.className = "toast" + (isError ? " error" : "");
  clearTimeout(toastTimer);
  toastTimer = setTimeout(() => el.classList.add("hidden"), isError ? 5200 : 2600);
}

async function api(path, options = {}) {
  const res = await fetch(path, {
    method: options.method || "GET",
    headers: { "Content-Type": "application/json", "X-Session-Token": token },
    body: options.body ? JSON.stringify(options.body) : undefined,
  });
  let data = {};
  try { data = await res.json(); } catch (err) { data = {}; }
  if (!res.ok) throw new Error(data.error || "请求失败，请查看运行记录。");
  return data;
}

async function busy(button, label, task) {
  const original = button.textContent;
  button.disabled = true;
  button.textContent = label;
  try {
    await task();
  } catch (err) {
    toast(err.message, true);
  } finally {
    button.disabled = false;
    button.textContent = original;
  }
}

function fmtTime(value) {
  if (!value) return "";
  const date = typeof value === "number" ? new Date(value * 1000) : new Date(value);
  return isNaN(date.getTime()) ? "" : date.toLocaleString("zh-CN");
}

function shortId(id) {
  return String(id).slice(0, 6);
}

/* ---------- 证据与引用 ---------- */

function evidenceHtml(id, map) {
  const e = (map || state.evidence)[id];
  if (!e) {
    return `<div class="ref"><div class="meta">证据 ${esc(shortId(id))} 已不在本机证据库中。</div></div>`;
  }
  const isVideo = e.platform === "youtube" || e.platform === "tiktok";
  const link = e.url && e.url.startsWith("http")
    ? `<a href="${esc(e.url)}" target="_blank" rel="noopener noreferrer">${isVideo ? "打开原视频" : "打开原出处"}</a>`
    : `<span>来源待核对</span>`;
  const published = fmtTime(e.published);
  return `<div class="ref">
    <p class="quote">${esc(e.quote)}</p>
    <div class="meta">
      <span class="badge">${esc(e.platform || "unknown")}</span>
      ${e.title ? `<span>${esc(e.title)}</span>` : ""}
      ${e.context ? `<span>${esc(e.context)}</span>` : ""}
      ${published ? `<span>发布于 ${esc(published)}</span>` : ""}
      ${link}
    </div>
  </div>`;
}

/* 本轮覆盖了哪些渠道、哪些被跳过及原因——查不到就如实说，不含糊。 */
function coverageText(coverage) {
  const c = coverage || {};
  const searched = c.searched || [];
  const skipped = c.skipped || [];
  const parts = [];
  if (searched.length) parts.push("覆盖渠道：" + searched.join("、"));
  if (skipped.length) {
    parts.push("跳过：" + skipped.map((s) => `${s.channel}${s.action ? " " + s.action : ""}（${s.reason}）`).join("；"));
  }
  return parts.join(" · ");
}

function chipsHtml(refs, fresh) {
  return (refs || []).map((id) => {
    const isNew = fresh && fresh.has(id);
    return `<button class="chip${isNew ? " fresh" : ""}" data-ref="${esc(id)}">${isNew ? "本轮新" : "原话"} ${esc(shortId(id))}</button>`;
  }).join("");
}

function refsPanel(refs, map) {
  return `<div class="refs hidden">${(refs || []).map((id) => evidenceHtml(id, map)).join("")}</div>`;
}

/* 样本厚度：几个独立来源在支撑这条判断。孤证单独标色，避免把单条吐槽读成普遍规律。 */
function supportHtml(item) {
  const s = item.support;
  if (!s || !s.label) return "";
  const weak = (s.sources || 0) < 2;
  return `<span class="support${weak ? " weak" : ""}" title="引用 ${s.refs || 0} 条证据，来自 ${s.sources || 0} 个独立来源">${esc(s.label)}</span>`;
}

function findingHtml(item, map, fresh) {
  const extra = [
    item.falsify ? `<div class="extra"><b>证伪条件：</b>${esc(item.falsify)}</div>` : "",
    item.next_step ? `<div class="extra"><b>最小验证：</b>${esc(item.next_step)}</div>` : "",
  ].join("");
  return `<div class="finding">
    <div class="text">${esc(item.text)}</div>
    ${extra}
    <div class="chips">${supportHtml(item)}${chipsHtml(item.refs, fresh)}</div>
    ${refsPanel(item.refs, map)}
  </div>`;
}

function cardHtml(card, map) {
  return `<div class="card">
    <div>${esc(card.text)}</div>
    ${card.pitch ? `<div class="pitch"><b>切入假设：</b>${esc(card.pitch)}</div>` : ""}
    <div class="chips" style="margin-top:10px">${supportHtml(card)}${chipsHtml(card.refs)}</div>
    ${refsPanel(card.refs, map)}
  </div>`;
}

/* ---------- 找灵感 ---------- */

function renderLenses() {
  const lenses = (state.status && state.status.lenses) || {};
  $("radarLens").innerHTML = Object.keys(lenses)
    .map((key) => `<option value="${esc(key)}">${esc(LENS_LABELS[key] || key)}</option>`).join("");
}

function renderRadar(record, evidence) {
  const data = record.data;
  const stats = data.stats || {};
  const meta = [];
  if (stats.calls != null) meta.push(`${stats.calls} 次调用`);
  if (stats.elapsed != null) meta.push(`耗时 ${stats.elapsed} 秒`);
  if (stats.cost != null) meta.push(`额度 ${stats.cost}`);
  if (stats.dropped) meta.push(`剔除软广 ${stats.dropped} 条`);
  const queries = (data.queries || []).length
    ? "实际提交的英文检索词：" + data.queries.map((q) => `<code>${esc(q)}</code>`).join(" ")
    : "";
  const coverage = coverageText(data.coverage);
  $("radarQueries").innerHTML = queries
    + (coverage ? `<div>${esc(coverage)}</div>` : "")
    + (meta.length ? `<div>本轮：${esc(meta.join(" · "))}</div>` : "");

  const notice = data.raw_only
    ? `<div class="notice">本轮只抓取并落库原话，未生成信号卡。配置模型密钥后重新检索即可得到信号卡。</div>`
    : "";
  const cards = (data.cards || []).map((c) => cardHtml(c, evidence)).join("");
  const raw = data.raw_only
    ? `<div class="card"><h4>本轮原话（${(data.evidence || []).length} 条）</h4>
        ${(data.evidence || []).map((id) => evidenceHtml(id, evidence)).join("")}</div>`
    : "";
  $("radarCards").innerHTML = notice + cards + raw;
}

/* ---------- 磨想法 ---------- */

function renderBoard() {
  const rec = state.record;
  const head = $("boardHead");
  if (!rec || rec.kind !== "idea") {
    head.innerHTML = "";
    $("boardGrid").innerHTML = "";
    $("leads").innerHTML = "";
    $("topics").innerHTML = "";
    return;
  }
  const data = rec.data;
  const versions = data.versions || [];
  const current = versions.find((v) => v.v === state.version) || versions[versions.length - 1];
  state.version = current ? current.v : null;
  const sections = (state.status && state.status.sections) || {};
  if (!current) {
    $("boardGrid").innerHTML = "";
    $("leads").innerHTML = "";
    $("topics").innerHTML = "";
    return;
  }
  const fresh = new Set(current.fresh || []);
  const changed = new Set(current.changed || []);

  const revision = current.v === 1
    ? "首轮建档"
    : changed.size
      ? "本轮修订：" + [...changed].map((k) => sections[k] || k).join("、")
      : "本轮各格判断未变";
  const freshNote = fresh.size ? `本轮新增证据 ${fresh.size} 条` : "未新增证据";
  const coverage = coverageText(current.coverage);

  head.innerHTML = `
    <span class="title">${esc(rec.title)}</span>
    <span class="meta">${esc(data.question || "")}</span>
    <select id="versionSel">${versions.map((v) =>
      `<option value="${v.v}" ${v.v === state.version ? "selected" : ""}>v${v.v} · ${esc(v.note || "")} · ${esc(fmtTime(v.created))}</option>`
    ).join("")}</select>
    <button class="ghost" id="btnReanalyze">只用已有证据重算</button>
    <button class="ghost" id="btnFlag">${rec.saved ? "取消收藏" : "收藏"}</button>
    <button class="ghost" id="btnExport">导出 Markdown</button>
    <button class="ghost" id="btnDelete">删除</button>
    <div class="revision">${esc(revision)} · ${esc(freshNote)}${coverage ? ` · ${esc(coverage)}` : ""}</div>`;

  $("boardGrid").innerHTML = Object.keys(sections).map((key) => {
    const items = (current.sections || {})[key] || [];
    const empty = EMPTY_TEXT[key] || EMPTY_TEXT.default;
    return `<div class="cell${changed.has(key) ? " changed" : ""}">
      <h4>${esc(sections[key])}${changed.has(key) ? `<span class="tag">本轮修订</span>` : ""}</h4>
      ${items.length ? items.map((f) => findingHtml(f, null, fresh)).join("") : `<div class="empty">${esc(empty)}</div>`}
    </div>`;
  }).join("");

  const leads = current.leads || [];
  $("leads").innerHTML = leads.length
    ? `<span class="label">待深挖线索：</span>` + leads.map((l) =>
        `<button class="lead" data-q="${esc(l.text)}" title="${esc((l.support && l.support.label) || "")}">${esc(l.text)}</button>`).join("")
    : "";

  const topics = data.topics || [];
  $("topics").innerHTML = topics.map((t) => {
    const scope = t.scope || {};
    const budget = scope.budget || {};
    const total = ["search", "comments", "transcript"].reduce((sum, k) => sum + (budget[k] || 0), 0);
    const meta = [fmtTime(t.created), `新增证据 ${(t.evidence || []).length} 条`];
    if (scope.calls != null) meta.push(`调用 ${scope.calls}${total ? " / " + total : ""} 次`);
    if ((scope.channels || []).length) meta.push(`覆盖 ${scope.channels.join("、")}`);
    if (scope.dropped) meta.push(`剔除软广 ${scope.dropped} 条`);
    if (scope.stop) meta.push(scope.stop);
    const skipped = (scope.skipped || []).map((s) => `${s.channel}${s.action ? " " + s.action : ""}（${s.reason}）`).join("；");
    return `<details class="topic">
      <summary><span class="tag">${esc(CATEGORY_LABELS[t.category] || CATEGORY_LABELS.other)}</span>深挖专题卡 · ${esc(t.question)}</summary>
      <div class="body">
        <div class="meta">${esc(meta.filter(Boolean).join(" · "))}</div>
        ${(t.queries || []).length ? `<div class="meta">实际检索词：${t.queries.map(esc).join(" / ")}</div>` : ""}
        ${skipped ? `<div class="meta">跳过渠道：${esc(skipped)}</div>` : ""}
        ${(t.summary || []).length
          ? t.summary.map((f) => findingHtml(f)).join("")
          : `<div class="empty">本轮未形成可追溯的小结。</div>`}
        ${(t.gaps || []).length ? `<div class="gaps"><b>仍缺资料：</b>${t.gaps.map(esc).join("；")}</div>` : ""}
      </div>
    </details>`;
  }).join("");
}

/* ---------- 灵感池 ---------- */

function renderVault() {
  const records = (state.status && state.status.records) || [];
  $("vaultList").innerHTML = records.length ? records.map((r) => `
    <div class="item">
      <div>
        <div class="name">${esc(r.title)}</div>
        <div class="meta">${esc(KIND_LABELS[r.kind] || r.kind)} · ${esc(fmtTime(r.touched))}${r.saved ? " · 已收藏" : ""}</div>
      </div>
      <div class="spacer"></div>
      <button class="ghost" data-open="${esc(r.id)}">打开</button>
      <button class="ghost" data-flag="${esc(r.id)}" data-saved="${r.saved ? "1" : "0"}">${r.saved ? "取消收藏" : "收藏"}</button>
      <button class="ghost" data-drop="${esc(r.id)}">删除</button>
    </div>`).join("") : `<div class="empty">还没有档案。先去「找灵感」或「磨想法」跑一轮。</div>`;
}

function renderRuns() {
  const runs = (state.status && state.status.runs) || [];
  $("runs").innerHTML = runs.length ? runs.map((r) => `
    <div class="run">
      <div><b>${esc(KIND_LABELS[r.kind] || r.kind)}</b> · ${esc(r.title || "")} <span class="state-${esc(r.state)}">${esc(r.state)}</span></div>
      <div class="meta">${esc(fmtTime(r.started))}${r.elapsed != null ? ` · 耗时 ${esc(r.elapsed)} 秒` : ""} · ${esc(r.message || "")}</div>
      ${(r.queries || []).length ? `<div class="meta">检索词：${r.queries.map(esc).join(" / ")}</div>` : ""}
      ${(r.channels || []).length ? `<div class="meta">覆盖渠道：${r.channels.map(esc).join("、")}</div>` : ""}
    </div>`).join("") : `<div class="empty">暂无运行记录。</div>`;
}

function renderKeyState() {
  const keys = (state.status && state.status.keys) || {};
  $("stMonid").textContent = keys.monid ? "已配置" : "未配置";
  $("stMonid").className = "state " + (keys.monid ? "ok" : "no");
  $("stModel").textContent = keys.model ? "已配置" : "未配置";
  $("stModel").className = "state " + (keys.model ? "ok" : "no");
  const model = (state.status && state.status.model) || {};
  $("modelInfo").textContent = `当前模型：${model.provider || ""} / ${model.name || ""}（在 config/research.json 中修改）`;
  const channels = (state.status && state.status.channels) || [];
  $("channelInfo").textContent = `数据源渠道：${channels.join("、") || "未配置"}（各渠道地位相同，在 config/research.json 中修改）`;
}

/* ---------- 通用动作 ---------- */

async function refresh() {
  state.status = await api("/api/status");
  renderLenses();
  renderVault();
  renderRuns();
  renderKeyState();
}

function showRecord(record, evidence) {
  state.record = record;
  state.evidence = evidence || {};
  state.version = null;
  if (record.kind === "signal") {
    renderRadar(record, state.evidence);
    switchTab("radar");
  } else if (record.kind === "idea") {
    renderBoard();
    switchTab("board");
  } else {
    $("radarQueries").innerHTML = "";
    $("radarCards").innerHTML = `<div class="card"><div class="notice">历史示例材料，来源待核对。</div><pre style="white-space:pre-wrap">${esc(record.data.text || "")}</pre></div>`;
    switchTab("radar");
  }
}

function switchTab(name) {
  document.querySelectorAll("#tabs button").forEach((b) => b.classList.toggle("on", b.dataset.tab === name));
  document.querySelectorAll(".tab").forEach((t) => t.classList.toggle("on", t.id === "tab-" + name));
}

function saveBlob(blob, name) {
  const url = URL.createObjectURL(blob);
  const a = document.createElement("a");
  a.href = url;
  a.download = name;
  a.click();
  URL.revokeObjectURL(url);
}

function quoteLines(refs, indent) {
  return (refs || []).flatMap((id) => {
    const e = state.evidence[id];
    return e
      ? [`${indent}> ${e.quote}`, `${indent}> — ${e.platform} ${e.url || "来源待核对"}`]
      : [`${indent}> 证据 ${id}`];
  });
}

function supportNote(item) {
  return item.support && item.support.label ? `（${item.support.label}）` : "";
}

function toMarkdown(rec) {
  const d = rec.data;
  const lines = [`# ${rec.title}`, ""];
  if (rec.kind === "signal") {
    lines.push(`- 话题：${d.topic}`, `- 检索词：${(d.queries || []).join(" / ")}`, "");
    (d.cards || []).forEach((c, i) => {
      lines.push(`## 信号 ${i + 1}`, "", c.text + supportNote(c), "");
      if (c.pitch) lines.push(`**切入假设：**${c.pitch}`, "");
      lines.push(...quoteLines(c.refs, ""), "");
    });
  } else if (rec.kind === "idea") {
    const sections = (state.status && state.status.sections) || {};
    (d.versions || []).forEach((v) => {
      const changed = (v.changed || []).map((k) => sections[k] || k);
      const revision = v.v === 1 ? "首轮建档" : changed.length ? `本轮修订：${changed.join("、")}` : "本轮各格判断未变";
      const cover = coverageText(v.coverage);
      lines.push(`## v${v.v} · ${v.note || ""}（${fmtTime(v.created)}）`, "",
        `- ${revision} · 本轮新增证据 ${(v.fresh || []).length} 条${cover ? ` · ${cover}` : ""}`, "");
      Object.keys(sections).forEach((key) => {
        lines.push(`### ${sections[key]}`, "");
        ((v.sections || {})[key] || []).forEach((f) => {
          lines.push(`- ${f.text}${supportNote(f)}`);
          if (f.falsify) lines.push(`  - 证伪条件：${f.falsify}`);
          if (f.next_step) lines.push(`  - 最小验证：${f.next_step}`);
          lines.push(...quoteLines(f.refs, "  "));
        });
        lines.push("");
      });
    });
    (d.topics || []).forEach((t) => {
      const scope = t.scope || {};
      lines.push(`## 深挖：${t.question}`, "",
        `- 归档：${CATEGORY_LABELS[t.category] || CATEGORY_LABELS.other}`,
        `- 已查范围：${(t.queries || []).join(" / ") || "无"}${scope.calls != null ? ` · 调用 ${scope.calls} 次` : ""}${scope.stop ? ` · ${scope.stop}` : ""}`,
        "");
      (t.summary || []).forEach((f) => lines.push(`- ${f.text}${supportNote(f)}`, ...quoteLines(f.refs, "  ")));
      if ((t.gaps || []).length) lines.push("", `**仍缺资料：**${t.gaps.join("；")}`);
      lines.push("");
    });
  } else {
    lines.push(d.text || "");
  }
  return lines.join("\n");
}

/* ---------- 事件 ---------- */

document.addEventListener("click", async (event) => {
  const chip = event.target.closest(".chip");
  if (chip) {
    const panel = chip.parentElement.nextElementSibling;
    if (panel) panel.classList.toggle("hidden");
    return;
  }
  const lead = event.target.closest(".lead");
  if (lead) {
    $("followQ").value = lead.dataset.q;
    $("followGo").click();
    return;
  }
  const tab = event.target.closest("#tabs button");
  if (tab) { switchTab(tab.dataset.tab); return; }

  const open = event.target.closest("[data-open]");
  if (open) {
    try {
      const data = await api("/api/records/" + open.dataset.open);
      showRecord(data.record, data.evidence);
    } catch (err) { toast(err.message, true); }
    return;
  }
  const flag = event.target.closest("[data-flag]");
  if (flag) {
    try {
      await api("/api/records/" + flag.dataset.flag + "/flag", {
        method: "POST", body: { saved: flag.dataset.saved !== "1" },
      });
      await refresh();
    } catch (err) { toast(err.message, true); }
    return;
  }
  const drop = event.target.closest("[data-drop]");
  if (drop) {
    if (!confirm("删除后本机档案不可恢复，确定删除？")) return;
    try {
      await api("/api/records/" + drop.dataset.drop, { method: "DELETE" });
      if (state.record && state.record.id === drop.dataset.drop) {
        state.record = null;
        renderBoard();
        $("radarCards").innerHTML = "";
        $("radarQueries").innerHTML = "";
      }
      await refresh();
      toast("已删除。");
    } catch (err) { toast(err.message, true); }
    return;
  }
  if (event.target.id === "btnFlag" && state.record) {
    try {
      await api("/api/records/" + state.record.id + "/flag", {
        method: "POST", body: { saved: !state.record.saved },
      });
      state.record.saved = !state.record.saved;
      renderBoard();
      await refresh();
    } catch (err) { toast(err.message, true); }
    return;
  }
  if (event.target.id === "btnExport" && state.record) {
    saveBlob(new Blob([toMarkdown(state.record)], { type: "text/markdown" }),
      state.record.title.replace(/[\\/:*?"<>|]/g, "_") + ".md");
    return;
  }
  if (event.target.id === "btnReanalyze" && state.record) {
    await busy(event.target, "重算中…", async () => {
      const data = await api("/api/reanalyze", { method: "POST", body: { id: state.record.id } });
      showRecord(data.record, data.evidence);
      await refresh();
      toast("已基于已有证据重算，未消耗检索额度。");
    });
    return;
  }
  if (event.target.classList.contains("save")) {
    const name = event.target.dataset.key;
    const input = name === "monid" ? $("keyMonid") : $("keyModel");
    await busy(event.target, "保存中…", async () => {
      await api("/api/keys", { method: "POST", body: { name, value: input.value } });
      input.value = "";
      await refresh();
      toast("已写入 macOS 钥匙串。");
    });
    return;
  }
  if (event.target.classList.contains("forget")) {
    const name = event.target.dataset.key;
    await busy(event.target, "清除中…", async () => {
      await api("/api/keys/" + name, { method: "DELETE" });
      await refresh();
      toast("已清除。");
    });
  }
});

document.addEventListener("change", (event) => {
  if (event.target.id === "versionSel") {
    state.version = Number(event.target.value);
    renderBoard();
  }
});

$("radarGo").addEventListener("click", (event) => busy(event.target, "检索中…", async () => {
  const data = await api("/api/radar", {
    method: "POST",
    body: { topic: $("radarTopic").value, lens: $("radarLens").value },
  });
  showRecord(data.record, data.evidence);
  await refresh();
  const d = data.record.data;
  toast(d.raw_only ? `已抓取 ${d.evidence.length} 条原话，未生成信号卡。` : `找到 ${d.cards.length} 条信号。`);
}));

$("ideaGo").addEventListener("click", (event) => busy(event.target, "建档中…", async () => {
  const data = await api("/api/idea", {
    method: "POST",
    body: { title: $("ideaTitle").value, question: $("ideaQuestion").value },
  });
  showRecord(data.record, data.evidence);
  await refresh();
  toast("已生成 v1 主白板。");
}));

$("followGo").addEventListener("click", (event) => busy(event.target, "深挖中…", async () => {
  if (!state.record || state.record.kind !== "idea") { toast("请先打开或生成一个想法档案。", true); return; }
  const before = (state.record.data.versions || []).length;
  const official = $("officialUrl").value.trim()
    ? { url: $("officialUrl").value.trim(), title: $("officialTitle").value.trim(), quote: $("officialQuote").value.trim() }
    : null;
  const data = await api("/api/follow", {
    method: "POST",
    body: { id: state.record.id, question: $("followQ").value, official },
  });
  $("followQ").value = "";
  showRecord(data.record, data.evidence);
  await refresh();
  const after = (data.record.data.versions || []).length;
  toast(after > before
    ? `已生成深挖专题卡，主白板升至 v${after}。`
    : "本轮没有新增独立材料，已记录已查范围，主白板未改动。");
}));

$("btnSettings").addEventListener("click", () => $("settings").classList.remove("hidden"));
$("settingsClose").addEventListener("click", () => $("settings").classList.add("hidden"));
$("exampleClose").addEventListener("click", () => $("example").classList.add("hidden"));

$("btnExample").addEventListener("click", async () => {
  try {
    const ex = await api("/api/example");
    const map = ex.evidence || {};
    $("exampleBody").innerHTML = `
      <div class="notice">${esc(ex.notice || "历史示例材料，来源待核对。")}</div>
      <h3>信号卡示例</h3>
      <div class="cards">${(ex.signal.cards || []).map((c) => cardHtml(c, map)).join("")}</div>
      <h3>四格主白板示例</h3>
      <div class="board-grid">${Object.keys(ex.board.sections || {}).map((key) => `
        <div class="cell"><h4>${esc(key)}</h4>
          ${(ex.board.sections[key] || []).map((f) => findingHtml(f, map)).join("") || `<div class="empty">示例未覆盖。</div>`}
        </div>`).join("")}</div>`;
    $("example").classList.remove("hidden");
  } catch (err) { toast(err.message, true); }
});

$("btnBackup").addEventListener("click", async () => {
  try {
    const res = await fetch("/api/backup", { headers: { "X-Session-Token": token } });
    if (!res.ok) throw new Error("导出失败。");
    saveBlob(await res.blob(), "idea-workbench-backup.json");
  } catch (err) { toast(err.message, true); }
});

$("fileRestore").addEventListener("change", async (event) => {
  const file = event.target.files[0];
  if (!file) return;
  try {
    const bundle = JSON.parse(await file.text());
    const data = await api("/api/restore", { method: "POST", body: { bundle } });
    await refresh();
    toast(`已恢复 ${data.imported} 份档案。`);
  } catch (err) { toast(err.message || "备份文件无效。", true); }
  event.target.value = "";
});

$("fileLegacy").addEventListener("change", async (event) => {
  const file = event.target.files[0];
  if (!file) return;
  try {
    const parsed = JSON.parse(await file.text());
    const entries = Array.isArray(parsed) ? parsed : parsed.entries;
    const data = await api("/api/legacy", { method: "POST", body: { entries } });
    await refresh();
    toast(`已导入 ${data.imported} 条旧版收藏。`);
  } catch (err) { toast(err.message || "文件无效。", true); }
  event.target.value = "";
});

refresh().catch((err) => toast(err.message, true));
