import {
  main, api, el, btn, input, select, actions, dialog, ask, msg, cite, excerpt, link, stamp, platform, download,
} from "./common.js";

const S = {
  tab: "radar", library: [], status: { keys: {}, sections: {} }, hot: null, prev: null, search: null,
  active: null, v: 0, section: null, pool: null, expanded: "", filter: "", working: false, lens: "all",
};
const record = (id) => api("records/" + encodeURIComponent(id));
const change = (p) => api("workspace", p);
const version = () => S.active?.record.data.versions[S.v - 1];
const live = () => S.v === S.active?.record.data.versions.length;
const currentDeck = () => S.search || S.hot;
let rotation = Number(sessionStorage.hotRotation || 0);
const labels = { radar: "找灵感", board: "磨想法", pool: "灵感池" };

const svg = (inner, w = 15) => {
  const s = document.createElementNS("http://www.w3.org/2000/svg", "svg");
  s.setAttribute("viewBox", "0 0 24 24");
  s.setAttribute("class", "sf-icon");
  s.style.width = w + "px";
  s.style.height = w + "px";
  s.innerHTML = inner;
  return s;
};
const ICON = {
  search: `<circle cx="11" cy="11" r="7"></circle><line x1="20" y1="20" x2="16.2" y2="16.2"></line>`,
  refresh: `<path d="M21 12a9 9 0 0 0-15.4-6.4L3 8"></path><polyline points="3 3 3 8 8 8"></polyline><path d="M3 12a9 9 0 0 0 15.4 6.4L21 16"></path><polyline points="16 16 21 16 21 21"></polyline>`,
  chevL: `<polyline points="15 18 9 12 15 6"></polyline>`,
  chevR: `<polyline points="9 18 15 12 9 6"></polyline>`,
  send: `<polygon points="12 2 2 7 12 12 22 7 12 2"></polygon><polyline points="2 17 12 22 22 17"></polyline><polyline points="2 12 12 17 22 12"></polyline>`,
  plus: `<line x1="12" y1="5" x2="12" y2="19"></line><line x1="5" y1="12" x2="19" y2="12"></line>`,
  bookmark: `<path d="M19 21l-7-5-7 5V5a2 2 0 0 1 2-2h10a2 2 0 0 1 2 2z"></path>`,
};

async function library() {
  S.library = await api("library");
}
function navigate(t) {
  S.tab = t;
  render();
}
function render() {
  document.querySelectorAll(".seg-item").forEach((b) => b.classList.toggle("active", b.dataset.tab === S.tab));
  const count = document.getElementById("poolCount");
  if (count) count.textContent = S.library.filter((x) => x.saved).length;
  const dot = document.getElementById("apiDot");
  if (dot) dot.classList.toggle("online", !!(S.status.keys?.monid && S.status.keys?.model));
  const qp = document.getElementById("quotaPill");
  if (qp) {
    const q = S.status.quota || {};
    if (typeof q.remaining === "number") {
      qp.textContent = "额度 " + q.remaining;
      qp.classList.toggle("low", q.remaining <= 20);
      qp.title = `Monid 免费额度：今日已用 ${q.today_used} / ${q.daily}，剩余 ${q.remaining}；过去 1 小时 ${q.hour_used} / ${q.hourly}`;
    } else {
      qp.textContent = "";
      qp.title = "";
    }
  }
  if (S.tab === "radar") radar();
  else if (S.tab === "board") board();
  else pool();
}

async function work(label, fn) {
  if (S.working) { msg("当前任务进行中"); return; }
  S.working = true;
  msg(label, true);
  try { await fn(); msg(""); } finally { S.working = false; }
}
function useDraft(b) {
  S.active = b;
  S.v = b.record.data.versions.length;
  S.section = null;
  sessionStorage.activeDraft = b.record.id;
  navigate("board");
}
async function apply(p) {
  const b = await change({ id: S.active.record.id, v: S.v, ...p });
  S.active = b;
  S.v = b.record.data.versions.length;
  await library();
  render();
}
async function create(title, source, index) {
  await work("建立草稿…", async () => {
    const b = await change({ op: "new", title, source, index });
    await library();
    useDraft(b);
    if (S.status.keys.monid && S.status.keys.model) {
      msg("收集首轮证据…", true);
      await apply({ op: "initial" });
    }
  });
}
function deck(b, query = "") {
  const d = b.record.data;
  const cards = d.cards?.length ? d.cards : (d.evidence || []).map((id) => ({ text: "", pitch: "", refs: [id] }));
  return { b, query, cards, i: 0 };
}
async function loadDeck(query = "", lens = "all") {
  await work(query ? "检索中…" : "正在收集热门讨论…", async () => {
    const hotIndex = query ? null : rotation++;
    if (!query) sessionStorage.hotRotation = rotation;
    const b = await api("radar", { topic: query, lens, hotIndex });
    if (query) S.search = deck(b, query);
    else {
      S.prev = S.hot;
      S.hot = deck(b);
      S.search = null;
      sessionStorage.hotBatch = b.record.id;

    }
    render();
  });
}
function flip(i) {
  const d = currentDeck();
  if (d) { d.i = Math.min(d.cards.length - 1, Math.max(0, i)); render(); }
}
function goCard() {
  const d = currentDeck(), c = d?.cards[d.i];
  if (c && !d.example) return create(c.pitch || c.text || d.b.record.title, d.b.record.id, d.i);
}
async function showExample() {
  const x = await api("example");
  const b = { record: { title: "退换货", data: { ...x.signal, queries: [] } }, evidence: x.evidence };
  S.search = { ...deck(b, "示例"), example: true };
  render();
}

function searchPill(inputEl, extraSelect) {
  const box = el("div", "search-pill-box", svg(ICON.search, 14));
  box.querySelector("svg").style.color = "var(--text-muted)";
  box.append(inputEl);
  if (extraSelect) box.append(extraSelect);
  return box;
}

/* ---------- 闪卡：稀有度 / 卡名 / 镭射倾斜 ---------- */
function heatCount(text) {
  const m = String(text || "").match(/(\d[\d,.]*)\s*(万)?\s*(条评论|次播放|赞|upvotes?|comments?)/i);
  if (!m) return 0;
  return parseFloat(m[1].replace(/,/g, "")) * (m[2] ? 10000 : 1);
}
const rarityOf = (heat) => { const n = heatCount(heat); return n >= 300 ? "SSR" : n >= 100 ? "SR" : "R"; };
function cardName(c, fallback) {
  const t = String(c?.pitch || c?.text || fallback || "灵感").replace(/^(示例假设|示例)[:：]\s*/, "");
  const head = t.split(/[，,。；;：:（(]/)[0].trim();
  return head.length > 14 ? head.slice(0, 13) + "…" : head || "灵感";
}
function ago(e) {
  const v = e?.published;
  if (!v) return "";
  const d = new Date(typeof v === "number" && v < 1e12 ? v * 1000 : v);
  if (isNaN(d)) return "";
  const h = (Date.now() - d) / 3600000;
  return h < 1 ? "刚刚" : h < 24 ? Math.round(h) + "h" : h < 24 * 60 ? Math.round(h / 24) + "d" : d.toLocaleDateString();
}
function holo(cls, ...children) {
  const card = el("div", "tcard " + cls, ...children, el("div", "foil"), el("div", "glare"));
  return card;
}
document.addEventListener("mousemove", (ev) => {
  const card = ev.target.closest?.(".tcard, .ccard");
  document.querySelectorAll(".tilting").forEach((c) => { if (c !== card) { c.classList.remove("tilting"); c.style.transform = ""; } });
  if (!card) return;
  const r = card.getBoundingClientRect(), x = (ev.clientX - r.left) / r.width, y = (ev.clientY - r.top) / r.height;
  const k = card.classList.contains("ccard") ? .6 : 1;
  card.classList.add("tilting");
  card.style.transform = `rotateY(${(x - .5) * 22 * k}deg) rotateX(${(.5 - y) * 18 * k}deg)`;
  for (const [n, v] of [["--px", x], ["--py", y], ["--gx", x], ["--gy", y]]) card.style.setProperty(n, v * 100 + "%");
});
function flash(node) {
  const r = node.getBoundingClientRect(), f = el("div", "flash");
  f.style.setProperty("--fx", r.left + r.width / 2 + "px");
  f.style.setProperty("--fy", r.top + r.height / 2 + "px");
  document.body.append(f);
  setTimeout(() => f.remove(), 800);
}
let lastShown = "";

function radar() {
  const d = currentDeck(), c = d?.cards[d.i], map = d?.b.evidence || {}, e = map[c?.refs[0]];
  const q = input("输入话题，定向抽卡…", "text", S.search?.example ? "" : S.search?.query || "");
  q.className = "search-pill-input";
  const lens = select([["all", "综合"], ["complaints", "差评"], ["workaround", "手动流程"], ["bounty", "求推荐"]], S.lens || "all");
  lens.className = "persp-select";
  lens.onchange = () => (S.lens = lens.value);
  const go = btn("搜索", () => loadDeck(q.value.trim(), lens.value), "pill-btn pill-light pill-sm");
  q.onkeydown = (ev) => { if (ev.key === "Enter" && !ev.isComposing) go.click(); };

  const left = el("div", "radar-left-controls", searchPill(q, lens), go);
  if (S.search) left.append(btn((S.search.example ? "示例" : "搜索：" + S.search.query) + "  ×", () => { S.search = null; render(); }, "active-query-tag"));
  const toolbar = el("div", "radar-toolbar", left, el("span", "muted", "← → 翻卡"));
  main.replaceChildren(el("div", "radar-wrap", toolbar));
  const wrap = main.querySelector(".radar-wrap");

  const redraw = () => loadDeck();
  const undo = S.prev ? btn("撤回", () => { S.hot = S.prev; S.prev = null; S.search = null; sessionStorage.hotBatch = S.hot.b.record.id; render(); }, "pill-btn pill-light pill-sm") : null;
  const again = btn("", redraw, "pill-btn pill-white pill-sm", "换一批");
  again.append(svg(ICON.refresh, 13.5), document.createTextNode(" 再抽一次"));
  const deckEl = el("div", "deck", el("div"), el("div"), el("div"));
  deckEl.title = "换一批";
  deckEl.onclick = () => redraw().catch((e2) => msg(e2.message));

  if (!c) {
    const ready = S.status.keys.monid;
    wrap.append(el("div", "pool-empty-state", deckEl,
      el("div", "", ready ? "卡池还空着" : "尚未配置 Monid"),
      el("div", "muted", ready ? "点牌堆或「再抽一次」获取热门讨论" : "右上角「设置」里填入 Monid API Key"),
      el("div", "actions", ready ? again : null, btn("看示例", showExample, "pill-btn pill-light pill-sm"))));
    return;
  }

  d.seen = d.seen || new Set();
  d.seen.add(d.i);
  const data = d.b.record.data;
  if (data.raw_only) wrap.append(el("p", "raw-note", "本轮仅展示原话 · " + (data.analysis_note || "未生成分析")));
  const heat = data.coverage?.heat?.[e?.source] || "";
  const r = rarityOf(heat);
  const key = (d.b.record.id || "ex") + ":" + d.i;

  const quote = el("p", "", "“" + (e?.quote || "暂无摘录") + "”");
  (c.refs || []).forEach((id) => { const cte = cite(id, map); if (cte) quote.append(cte); });
  const skills = [];
  if (c.text) skills.push(el("div", "t-skill", el("div", "k", el("span", "", "⚔ 痛点")), el("p", "", c.text)));
  if (c.pitch) skills.push(el("div", "t-skill idea", el("div", "k", el("span", "", "✦ 构想")), el("p", "", c.pitch)));
  const typeLine = el("div", "t-type", el("span", "", [platform(e), e?.context, ago(e)].filter(Boolean).join(" · ").toUpperCase()), link(e));
  const stats = el("div", "t-stats", el("span", "", "🔥 " + (heatCount(heat) || "—")), el("span", "", "🧾 证据 " + (c.refs || []).length), el("span", "", "# " + ((data.queries || [])[0] || d.query || "热门")));
  const card = holo("r-" + r + (lastShown !== key ? " reveal" : ""),
    el("div", "tin", el("div", "t-top", el("span", "t-name", cardName(c, d.b.record.title)), el("span", "t-rare", r)), typeLine, el("div", "t-art", quote), ...skills, stats));
  lastShown = key;
  card.draggable = !d.example;
  card.ondragstart = (ev) => { card.style.transform = ""; ev.dataTransfer.setData("text/plain", "idea:" + d.b.record.id + ":" + d.i); setTimeout(() => card.classList.add("is-dragging"), 0); };
  card.ondragend = () => card.classList.remove("is-dragging");

  const prev = btn("", () => flip(d.i - 1), "glass-arrow-btn l", "上一张 ←");
  prev.append(svg(ICON.chevL, 20));
  const next = btn("", () => flip(d.i + 1), "glass-arrow-btn r", "下一张 →");
  next.append(svg(ICON.chevR, 20));
  prev.disabled = !d.i;
  next.disabled = d.i >= d.cards.length - 1;

  const fuseCore = el("div", "airdrop-core", svg(ICON.send, 28), el("span", "airdrop-label", "拖入磨想法"), el("small", "", "FUSION"));
  const drop = el("div", "airdrop-zone", fuseCore);
  const fuse = () => { flash(drop); return Promise.resolve(goCard()); };
  if (!d.example) {
    drop.onclick = () => fuse().catch((e2) => msg(e2.message));
    drop.ondragover = (ev) => { ev.preventDefault(); drop.classList.add("drag-over"); };
    drop.ondragleave = () => drop.classList.remove("drag-over");
    drop.ondrop = (ev) => { ev.preventDefault(); drop.classList.remove("drag-over"); if (ev.dataTransfer.getData("text/plain") === "idea:" + d.b.record.id + ":" + d.i) fuse().catch((e2) => msg(e2.message)); };
  }

  const pager = el("div", "dot-pager", ...d.cards.map((_, i) => btn(String(i + 1), () => flip(i), "pager-dot " + (i === d.i ? "active" : d.seen.has(i) ? "seen" : ""))));
  const sideL = el("div", "side l", deckEl,
    el("div", "deck-info", "当前卡池", el("b", "", (d.cards.length - d.seen.size) + " / " + d.cards.length), "张未翻开"),
    el("div", "row", undo, again));
  const sideR = el("div", "side",
    el("div", "got", "// CARD " + String(d.i + 1).padStart(2, "0") + " OF " + String(d.cards.length).padStart(2, "0")),
    el("div", "got-title", "抽到一张", el("br"), el("span", "big " + (r === "R" ? "chrome-t" : "holo-t"), r), " ", el("span", "chrome-t", "痛点")),
    pager,
    d.example
      ? el("span", "muted", "历史示例 · 仅作演示")
      : el("div", "row", btn("去磨想法 →", () => fuse(), "pill-btn pill-dark"), btn("★ 收入卡册", () => saveDialog(d.b, d.i), "pill-btn pill-white")),
    d.example ? null : drop);
  wrap.append(el("div", "stage", sideL, el("div", "card-col", el("div", "rays " + r), prev, el("div", "tilt", card), next), sideR));
}

function bullets(rows, map, section, editable) {
  const ul = el("ul", "bento-bullets");
  for (const [i, f] of (rows || []).entries()) {
    const li = el("li", "bento-bullet-item");
    const text = el("span", "", f.text);
    if (editable) {
      const edit = () => ask("修改结论", "结论", f.text, (val) => apply({ op: "edit", section, index: i, text: val }));
      text.style.cursor = "pointer";
      text.title = "修改结论";
      text.onclick = (ev) => { ev.stopPropagation(); edit(); };
      const tools = el("span", "hover-edit-actions", btn("编辑", edit, "tiny-link-btn"), btn("删除", () => apply({ op: "remove", section, index: i }), "tiny-link-btn danger"));
      li.append(text, tools);
    } else {
      li.append(text);
    }
    (f.refs || []).forEach((id) => { const cte = cite(id, map); if (cte) li.append(cte); });
    if (f.support?.label) li.append(el("span", "sample-tag", f.support.label));
    if (f.falsify) li.append(el("div", "muted", "证伪条件 · " + f.falsify));
    if (f.next_step) li.append(el("div", "muted", "验证 · " + f.next_step));
    ul.append(li);
  }
  return ul;
}

function grid(v, map, editing = false) {
  const g = el("div", "bento-grid");
  for (const [k, rows] of Object.entries(v.sections)) {
    const label = (v.labels || S.status.sections)[k] || k;
    const focus = () => { S.section = k; render(); };
    const card = el("article", "bento-card " + (editing && S.section === k ? "focused" : ""),
      el("div", "bento-card-head",
        el("div", "bento-title-row", el("span", "bento-icon-box", ({ pain: "😤", alternatives: "⚔️", counter: "🧊", hypotheses: "🚀" })[k] || "✦"), el("span", "", label)),
        editing ? btn(S.section === k ? "深挖中" : "深挖 →", focus, "deep-link-action") : null),
      rows.length
        ? bullets(rows, map, k, editing)
        : el("p", "muted", k === "counter" ? "当前样本暂未见反例" : "暂无结论"));
    card.dataset.k = k;
    if (editing) card.onclick = focus;
    g.append(card);
  }
  return g;
}

function board() {
  const drafts = S.library.filter((x) => !x.saved && x.kind === "idea");
  const tabs = el("div", "draft-tabs-bar", el("div", "", ...drafts.map((d) => {
    const tab = el("div", "draft-tab-pill " + (d.id === S.active?.record.id ? "active" : ""));
    tab.append(el("span", "draft-tab-title", d.title));
    tab.append(btn("×", async () => {
      await change({ op: "close", id: d.id });
      await library();
      if (S.active?.record.id === d.id) {
        S.active = null;
        const nxt = S.library.find((x) => !x.saved && x.kind === "idea");
        if (nxt) useDraft(await record(nxt.id));
      }
      render();
    }, "draft-tab-close", "关闭草稿"));
    tab.onclick = async () => useDraft(await record(d.id));
    return tab;
  })));
  tabs.append(btn("+ 新想法", () => ask("新想法", "输入想法", "", (v) => create(v)), "pill-btn pill-white pill-sm"));

  main.replaceChildren(el("div", "", tabs));
  if (!S.active) {
    main.append(el("div", "pool-empty-state", el("div", "empty-icon-circle", svg(ICON.plus, 20)), el("div", "", "暂无草稿")));
    return;
  }

  const b = S.active, v = version();
  const title = input("想法名称", "text", b.record.title);
  title.className = "editorial-title-input";
  title.readOnly = !live();
  title.onchange = () => apply({ op: "rename", title: title.value }).catch((e) => msg(e.message));

  const versions = select(b.record.data.versions.map((x) => [String(x.v), "v" + x.v]), String(v.v));
  versions.className = "version-pill-select";
  versions.onchange = () => { S.v = Number(versions.value); S.section = null; render(); };

  const head = el("div", "wb-header-bar",
    el("div", "wb-title-group", el("div", "wb-eyebrow", live() ? "// DECK BUILDING · 草稿" : "// 历史版本 · 只读"), title, versions),
    btn("★ 收入卡册", () => saveDialog(b), "pill-btn pill-dark", "收入灵感池"));

  const left = el("div", "bento-main-col", grid(v, b.evidence, live()));
  if (live()) {
    left.append(btn("", () => ask("新增卡片", "维度名称", "", (val) => apply({ op: "dimension", title: val })), "add-bento-trigger", "新增卡片"));
    left.lastChild.prepend(svg(ICON.plus, 14));
    left.lastChild.append(document.createTextNode(" 新增卡片"));
    if (!Object.values(v.sections).some((a) => a.length) && !S.working) {
      left.append(btn("首轮收集", () => work("收集首轮证据…", () => apply({ op: "initial" })), "pill-btn pill-light pill-sm"));
    }
  }
  const cols = el("div", "bento-workspace", left);
  if (S.section && live()) cols.append(drawer(v, b, S.section));
  main.append(head, cols);
}

function drawer(v, b, k) {
  const label = (v.labels || S.status.sections)[k] || k, rows = v.sections[k] || [];
  const refs = [...new Set([...(v.cardEvidence?.[k] || []), ...rows.flatMap((r) => r.refs || [])])];
  const leads = v.cardLeads?.[k] || (v.leads || []).filter((l) => l.refs?.some((id) => refs.includes(id))).slice(0, 3);
  const question = input("追查问题");
  question.className = "inspector-ask-input";
  const submit = (q) => work("定向补查中…", () => apply({ op: "collect", section: k, question: q }));
  const go = btn("", () => question.value.trim() && submit(question.value.trim()), "inspector-submit-circle", "补查");
  go.append(svg(ICON.chevR, 14));
  question.onkeydown = (e2) => { if (e2.key === "Enter" && !e2.isComposing) go.click(); };

  const official = btn("补录官网", () => {
    const url = input("https://", "text");
    const quote = el("textarea");
    quote.placeholder = "原文摘录";
    quote.className = "apple-input";
    quote.rows = 3;
    dialog("补录官方资料", url, quote, actions(
      btn("取消", () => document.querySelector("#sheet").close(), "pill-btn pill-light pill-sm"),
      btn("保存", async () => {
        await apply({ op: "official", section: k, official: { url: url.value, quote: quote.value } });
        document.querySelector("#sheet").close();
      }, "pill-btn pill-dark pill-sm")));
  }, "pill-btn pill-light pill-sm");

  const sources = el("div", "inspector-sources-list");
  refs.filter((id) => b.evidence[id]).forEach((id) => sources.append(excerpt(b.evidence[id])));

  return el("aside", "inspector-drawer",
    el("div", "inspector-head", el("span", "modal-sheet-title", label), btn("×", () => { S.section = null; render(); }, "circle-close-btn")),
    el("div", "", el("div", "inspector-section-label", "推荐补查"),
      el("div", "suggest-pills-stack", ...leads.map((l) => btn(l.text, () => submit(l.text), "suggest-pill-btn")))),
    el("div", "inspector-ask-bar", question, go),
    actions(btn("重算", () => work("分析已有证据…", () => apply({ op: "reanalyze", section: k, question: question.value || label })), "pill-btn pill-light pill-sm"), official),
    el("div", "", el("div", "inspector-section-label", "关联证据 (" + refs.length + ")"), sources));
}

async function saveDialog(b, index = 0) {
  const idea = b.record.kind === "idea", card = idea ? null : deck(b).cards[index];
  const origin = idea ? (b.record.data.origin || b.record.id) : "signal:" + card.refs[0];
  const dup = S.library.filter((r) => r.saved && r.kind === b.record.kind && r.origin === origin);
  const title = input("主题名称", "text", idea ? b.record.title : card.pitch || card.text || b.record.title);
  const note = input("一句话备注", "text");
  const targets = select(dup.map((r) => [r.id, r.title]), dup[0]?.id);
  targets.className = "apple-input";
  const save = async (target) => {
    await change({ op: "archive", id: b.record.id, index, v: idea ? S.v : undefined, title: title.value, note: note.value, target });
    await library();
    document.querySelector("#sheet").close();
    render();
    msg("已收入卡册");
    const pc = document.getElementById("poolCount"); pc?.classList.remove("bump"); void pc?.offsetWidth; pc?.classList.add("bump");
  };
  const nodes = [el("label", "", "主题名称", title), el("label", "", "备注（选填）", note)];
  if (dup.length) {
    nodes.push(targets, actions(
      btn("取消", () => document.querySelector("#sheet").close(), "pill-btn pill-light pill-sm"),
      btn("另存为新", () => save(), "pill-btn pill-light pill-sm"),
      btn("更新原条目", () => save(targets.value), "pill-btn pill-dark pill-sm")));
  } else {
    nodes.push(actions(
      btn("取消", () => document.querySelector("#sheet").close(), "pill-btn pill-light pill-sm"),
      btn("确认收藏", () => save(), "pill-btn pill-dark pill-sm")));
  }
  dialog("收入卡册", ...nodes);
}

function markdown(b) {
  const r = b.record, d = r.data, lines = ["# " + r.title, d.note || ""];
  for (const [k, rows] of Object.entries(d.versions?.at(-1)?.sections || {})) {
    lines.push("## " + (d.versions.at(-1).labels?.[k] || S.status.sections[k] || k));
    for (const f of rows) lines.push("- " + f.text + " " + (f.refs || []).map((i) => "[" + i + "]").join(" "));
  }
  for (const c of d.cards || []) lines.push(c.text, c.pitch);
  if (d.text) lines.push(d.text);
  for (const [id, e] of Object.entries(b.evidence)) lines.push("[" + id + "] " + platform(e) + " " + stamp(e), "> " + e.quote, e.url);
  return lines.join("\n\n");
}

function pool() {
  const query = input("搜索收藏...", "search", S.filter);
  query.className = "search-pill-input";
    query.oninput = () => { S.filter = query.value; list(); };

  const importer = input("导入", "file");
  importer.accept = ".json";
  importer.style.display = "none";
  importer.onchange = async () => {
    try {
      const data = JSON.parse(await importer.files[0].text());
      const res = Array.isArray(data) ? await api("legacy", { entries: data }) : await api("restore", { bundle: data });
      await library();
      render();
      msg("导入 " + res.imported + " 条");
    } catch (e) { msg(e.message); }
  };

  const strip = el("div", "pool-header-strip",
    el("div", "search-pill-box", svg(ICON.search, 14), query),
    actions(btn("导入", () => importer.click(), "pill-btn pill-white pill-sm"), btn("导出", async () => download("灵感工作台备份.json", await api("backup")), "pill-btn pill-white pill-sm"), btn("全部收起", () => { S.expanded = ""; render(); }, "pill-btn pill-light pill-sm")));

  const wrap = el("div", "pool-wrap", strip);
  const albumBox = el("div", "");
  wrap.append(importer, albumBox);
  main.replaceChildren(wrap);

  function list() {
    const saved = S.library.filter((r) => r.saved);
    const items = saved.filter((r) => (r.title + " " + r.note).toLowerCase().includes(S.filter.toLowerCase())).sort((a, b) => Number(b.pinned) - Number(a.pinned));
    const tier = (r) => (r.links >= 6 ? "SSR" : r.links >= 3 ? "SR" : "R");
    const counts = saved.reduce((m, r) => ((m[tier(r)] = (m[tier(r)] || 0) + 1), m), {});
    const head = el("div", "album-head", el("h2", "chrome-t", "我的卡册"),
      el("span", "stat", "SSR ", el("b", "", String(counts.SSR || 0)), " · SR ", el("b", "", String(counts.SR || 0)), " · R ", el("b", "", String(counts.R || 0))));
    if (!items.length) {
      albumBox.replaceChildren(head, el("div", "pool-empty-state",
        el("div", "empty-icon-circle", svg(ICON.bookmark, 20)),
        el("div", "", S.filter ? "无匹配条目" : "暂无收藏")));
      return;
    }
    const sel = items.find((r) => r.id === S.expanded && S.pool?.record.id === r.id);
    const binder = el("div", "binder");
    for (const r of items) {
      const t = tier(r);
      const toggle = async () => { if (S.expanded === r.id) S.expanded = ""; else { S.pool = await record(r.id); S.expanded = r.id; } render(); };
      const kind = r.kind === "idea" ? "方案" : r.kind === "signal" ? "单卡" : "历史";
      const card = el("div", "ccard r-" + t,
        el("div", "tin",
          el("div", "top", el("span", "", kind), el("i", "", t)),
          el("div", "art", el("b", "", r.title)),
          r.note ? el("div", "note", r.note) : null,
          el("div", "foot", el("span", "", r.cards + " 卡"), el("span", "", r.links + " 链接"))),
        el("div", "foil"), el("div", "glare"));
      const pocket = el("div", "pocket" + (sel?.id === r.id ? " sel" : ""), r.pinned ? el("span", "pin-tag", "PIN") : null, card);
      pocket.title = r.title;
      pocket.onclick = () => toggle().catch((e) => msg(e.message));
      binder.append(pocket);
    }
    const album = el("div", "album" + (sel ? " open" : ""), binder);
    if (sel) album.append(detail(sel, tier(sel)));
    albumBox.replaceChildren(head, album);
  }

  function detail(r, t) {
    const b = S.pool, d = b.record.data;
    const close = () => { S.expanded = ""; render(); };
    const resume = async () => { const draft = await change({ op: "resume", id: r.id }); await library(); useDraft(draft); };
    const panel = el("aside", "detail-panel",
      el("div", "dt-top",
        el("div", "", el("div", "ey", "// " + t + " · " + (r.kind === "idea" ? "方案" : r.kind === "signal" ? "单卡" : "历史")), el("h3", "", r.title)),
        btn("×", close, "circle-close-btn", "收起")));
    if (d.note) panel.append(el("div", "dt-note", d.note));
    if (d.versions?.length) {
      const g = el("div", "pool-bento-summary");
      for (const [k, rows] of Object.entries(d.versions.at(-1).sections)) {
        if (!rows.length) continue;
        const mini = el("div", "pool-mini-bento", el("b", "", (d.versions.at(-1).labels?.[k] || S.status.sections[k] || k)));
        rows.forEach((f) => { const line = el("div", "", f.text); (f.refs || []).forEach((id) => { const cte = cite(id, b.evidence); if (cte) line.append(cte); }); mini.append(line); });
        g.append(mini);
      }
      if (g.childNodes.length) panel.append(g);
    }
    for (const c of d.cards || []) panel.append(el("div", "pool-mini-bento", el("b", "", "⚔ 痛点"), el("div", "", c.text || ""), c.pitch ? el("b", "", "✦ 构想") : null, c.pitch ? el("div", "", c.pitch) : null));
    if (d.text) panel.append(el("pre", "excerpt", d.text));
    panel.append(el("div", "pool-links-box", el("span", "pool-links-toggle", "可追溯原始链接 · " + r.links), ...Object.values(b.evidence).map(excerpt)));
    panel.append(actions(
      r.kind !== "legacy" ? btn("继续磨 →", resume, "pill-btn pill-dark pill-sm") : null,
      btn(r.pinned ? "取消置顶" : "置顶", async () => { await change({ op: "pin", id: r.id }); await library(); render(); }, "pill-btn pill-light pill-sm"),
      btn("复制全文", async () => { await navigator.clipboard.writeText(markdown(b)); msg("已复制"); }, "pill-btn pill-light pill-sm"),
      btn("删除", async () => { if (!confirm("删除这份收藏？")) return; await api("records/" + r.id, undefined, "DELETE"); await library(); S.expanded = ""; render(); }, "tiny-link-btn danger")));
    return panel;
  }
  list();
}

function quotaBox() {
  const box = el("div", "quota-box");
  const num = (v) => (typeof v === "number" ? String(v) : "…");
  function draw() {
    const q = S.status.quota || {};
    box.replaceChildren(
      el("div", "quota-grid",
        el("div", "quota-cell",
          el("span", "quota-label", "今日已用"), el("b", "", num(q.today_used)),
          el("span", "quota-sub", "每日上限 " + (q.daily ?? 200))),
        el("div", "quota-cell",
          el("span", "quota-label", "今日剩余"), el("b", "", num(q.remaining)),
          el("span", "quota-sub", q.source === "remote" ? "已同步上游" : "本地统计")),
        el("div", "quota-cell",
          el("span", "quota-label", "过去 1 小时"), el("b", "", num(q.hour_used)),
          el("span", "quota-sub", "每小时上限 " + (q.hourly ?? 50)))),
      el("p", "muted", "Monid 免费额度：每天 200 次、每小时 50 次，00:00 UTC 重置。"),
      el("div", "actions",
        btn("刷新余额", async () => {
          try { S.status.quota = await api("quota"); } catch (e) { msg(e.message); }
          draw();
        }, "pill-btn pill-light pill-sm")));
  }
  draw();
  return box;
}

async function settings() {
  const m = await api("model-settings");
  const mon = input("Monid API Key", "password");
  const modelKey = input("模型 API Key", "password");
  const base = select([
    ["https://api.deepseek.com/v1", "DeepSeek · api.deepseek.com/v1"],
    ["https://api.openai.com/v1", "OpenAI · api.openai.com/v1"],
    ["https://openrouter.ai/api/v1", "OpenRouter · openrouter.ai/api/v1"],
  ], m.base);
  base.className = "apple-input";
  const name = input("模型名", "text", m.name);
  mon.placeholder = S.status.keys.monid ? "已保存 · 输入以替换" : "Monid API Key";
  modelKey.placeholder = S.status.keys.model ? "已保存 · 输入以替换" : "模型 API Key";
  base.onchange = () => { name.value = ({ "https://api.deepseek.com/v1": "deepseek-chat", "https://api.openai.com/v1": "gpt-4o-mini", "https://openrouter.ai/api/v1": "openai/gpt-4o-mini" })[base.value]; };

  const result = el("p", "muted");
  async function save() {
    await api("configure", { base: base.value, model: name.value, monidKey: mon.value, modelKey: modelKey.value });
    mon.value = ""; modelKey.value = "";
    S.status = await api("status");
  }
  dialog("接口设置", quotaBox(),
    el("label", "", "Monid API Key", mon),
    el("div", "", el("span", "field-caption", "模型接口"), base),
    modelKey, name, result,
    actions(
      btn("测试连接", async () => { await save(); result.textContent = "检测中…"; result.textContent = (await api("connectivity", {})).message; }, "pill-btn pill-light pill-sm"),
      btn("保存", async () => { await save(); document.querySelector("#sheet").close(); render(); msg("已保存"); }, "pill-btn pill-dark pill-sm")));
}

document.querySelector("#settings").onclick = () => settings().catch((e) => msg(e.message));
document.querySelectorAll(".seg-item").forEach((b) => { b.onclick = () => navigate(b.dataset.tab); });

document.addEventListener("keydown", (e) => {
  if (S.tab !== "radar" || e.target.closest("input,textarea,select")) return;
  const d = currentDeck();
  if (d && ["ArrowLeft", "ArrowRight"].includes(e.key)) { e.preventDefault(); flip(d.i + (e.key === "ArrowLeft" ? -1 : 1)); }
});

async function boot() {
  S.status = await api("status");
  await library();
  const draft = S.library.find((x) => !x.saved && x.id === sessionStorage.activeDraft) || S.library.find((x) => !x.saved && x.kind === "idea");
  if (draft) { S.active = await record(draft.id); S.v = S.active.record.data.versions.length; }
  if (sessionStorage.hotBatch) { try { S.hot = deck(await record(sessionStorage.hotBatch)); } catch { sessionStorage.removeItem("hotBatch"); } }
  if (S.hot && (!S.hot.b.record.data.coverage?.heat || Date.now() - Date.parse(S.hot.b.record.data.created) > 6 * 3600000)) S.hot = null;
  render();
  if (!S.hot && S.status.keys.monid) await loadDeck();
}
boot().catch((e) => { render(); msg(e.message); });
