export const main = document.querySelector("#main"),
  sheet = document.querySelector("#sheet"),
  pop = document.querySelector("#popover"),
  status = document.querySelector("#status");
const params = new URLSearchParams(location.hash.slice(1));
const token = params.get("token") || new URLSearchParams(location.search).get("token") || sessionStorage.getItem("workbench.session") || "";
if (token) {
  sessionStorage.setItem("workbench.session", token);
  history.replaceState(null, "", location.pathname);
}

export async function api(path, body, method) {
  const res = await fetch("/api/" + path, {
    method: method || (body === undefined ? "GET" : "POST"),
    headers: { "X-Session-Token": token, "Content-Type": "application/json" },
    body: body === undefined ? undefined : JSON.stringify(body),
  });
  if (!res.ok) {
    const err = await res.json().catch(() => ({}));
    throw Error(err.error || "本机请求失败：" + res.status);
  }
  return res.json();
}

export function el(tag, cls, ...children) {
  const n = document.createElement(tag);
  if (cls) n.className = cls;
  n.append(...children.filter((v) => v !== null && v !== undefined));
  return n;
}

let ticker;
export function msg(text, hold = false) {
  clearTimeout(ticker);
  if (!text) {
    status.classList.remove("show");
    return;
  }
  status.textContent = text;
  status.classList.add("show");
  if (!hold) ticker = setTimeout(() => status.classList.remove("show"), 5200);
}

export function btn(text, action, cls = "", title = "") {
  const b = el("button", cls, text);
  b.type = "button";
  b.title = title;
  b.onclick = async (e) => {
    e.stopPropagation();
    if (b.disabled) return;
    b.disabled = true;
    try {
      await action(e);
    } catch (err) {
      msg(err.message);
    } finally {
      b.disabled = false;
    }
  };
  return b;
}

export function input(place, type = "text", value = "") {
  const n = el("input", "apple-input");
  n.type = type;
  n.placeholder = place;
  n.value = value;
  n.setAttribute("aria-label", place);
  return n;
}

export function select(options, value) {
  const n = el("select");
  for (const [val, label] of options) {
    const o = el("option", "", label);
    o.value = val;
    n.append(o);
  }
  n.value = value;
  return n;
}

export const row = (...nodes) => el("div", "row", ...nodes);
export const actions = (...nodes) => el("div", "actions", ...nodes);

export function dialog(title, ...nodes) {
  sheet.replaceChildren(
    el("div", "modal-sheet-head", el("span", "modal-sheet-title", title), btn("×", () => sheet.close(), "circle-close-btn", "关闭")),
    ...nodes,
  );
  if (!sheet.open) sheet.showModal();
}

// 点击遮罩（弹窗外部暗色区域）即可关闭，解决「关不掉」的体验问题
sheet.addEventListener("click", (e) => {
  if (!sheet.open) return;
  const r = sheet.getBoundingClientRect();
  const inside = e.clientX >= r.left && e.clientX <= r.right && e.clientY >= r.top && e.clientY <= r.bottom;
  if (!inside) sheet.close();
});

export function ask(title, place, value, submit) {
  const field = input(place, "text", value);
  const submitBtn = btn("确认", async () => {
    if (!field.value.trim()) return;
    await submit(field.value.trim());
    sheet.close();
  }, "pill-btn pill-dark pill-sm");
  field.onkeydown = (e) => {
    if (e.key === "Enter" && !e.isComposing) submitBtn.click();
  };
  dialog(title, field, actions(btn("取消", () => sheet.close(), "pill-btn pill-light pill-sm"), submitBtn));
  field.focus();
}

export function link(e) {
  if (!e?.url?.startsWith("https://")) return null;
  const a = el("a", "ext-link", "原帖 ↗");
  a.href = e.url;
  a.target = "_blank";
  a.rel = "noopener noreferrer";
  return a;
}

export const platform = (e) =>
  ({ reddit: "Reddit", youtube: "YouTube", tiktok: "TikTok", official_manual: "官网" }[e?.platform] || "材料");

export function stamp(e) {
  const val = e?.published || e?.collected;
  if (!val) return "";
  const d = new Date(typeof val === "number" && val < 1e12 ? val * 1000 : val);
  return (e?.published ? "发布 " : "采集 ") + (isNaN(d) ? String(val) : d.toLocaleDateString());
}

export function excerpt(e) {
  return el(
    "div",
    "mini-source-card",
    el("div", "meta", el("span", "", platform(e) + " · " + stamp(e)), link(e)),
    el("p", "", e.quote),
    actions(btn("复制", () => navigator.clipboard.writeText(e.quote), "tiny-link-btn")),
  );
}

let closePop;
export function cite(id, map) {
  const e = map[id];
  if (!e) return null;
  const b = el("button", "cite-chip", "↗ " + platform(e) + " #" + (Object.keys(map).indexOf(id) + 1));
  b.type = "button";
  const show = () => {
    clearTimeout(closePop);
    pop.replaceChildren(excerpt(e));
    pop.classList.remove("hidden");
    const rect = b.getBoundingClientRect();
    pop.style.left = Math.max(8, Math.min(rect.left, innerWidth - 372)) + "px";
    pop.style.top = (rect.bottom + pop.offsetHeight < innerHeight ? rect.bottom + 6 : Math.max(4, rect.top - pop.offsetHeight - 6)) + "px";
  };
  const hide = () => {
    closePop = setTimeout(() => pop.classList.add("hidden"), 250);
  };
  b.onmouseenter = show;
  b.onmouseleave = hide;
  pop.onmouseenter = () => clearTimeout(closePop);
  pop.onmouseleave = hide;
  return b;
}

export function download(name, obj) {
  const u = URL.createObjectURL(new Blob([JSON.stringify(obj, null, 2)], { type: "application/json" }));
  const a = el("a");
  a.href = u;
  a.download = name;
  a.click();
  setTimeout(() => URL.revokeObjectURL(u), 1000);
}
