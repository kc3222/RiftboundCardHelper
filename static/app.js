/* Shared by every page: helpers, the card row, and the saved collection. */
const $ = (s) => document.querySelector(s);
const esc = (s) => String(s ?? "").replace(/[&<>"']/g, (c) => ({"&":"&amp;","<":"&lt;",">":"&gt;",'"':"&quot;","'":"&#39;"}[c]));
const plural = (n, word) => `${n} ${word}${n === 1 ? "" : "s"}`;
const total = (cards) => cards.reduce((n, c) => n + c.quantity, 0);
const notice = (html) => `<div class="notice">${html}</div>`;
const empty = (html) => `<div class="empty">${html}</div>`;
const OFFLINE = "Can't reach the app. Make sure it's still running, then try again.";

async function post(url, body) {
  let res;
  try {
    res = await fetch(url, {method: "POST", headers: {"Content-Type": "application/json"}, body: JSON.stringify(body)});
  } catch { throw new Error(OFFLINE); }
  const data = await res.json().catch(() => ({}));
  if (!res.ok) throw new Error(data.error || "Something went wrong. Try again.");
  return data;
}

/* text, under and end are HTML; callers escape */
function cardRow({image, text, under = "", end, key = ""}) {
  const art = image ? `<img class="thumb" loading="lazy" alt="" src="${esc(image)}?w=160&fm=webp" data-full="${esc(image)}">`
                    : `<span class="thumb"></span>`;
  return `<div class="card" data-key="${esc(key)}">${art}<div class="text">${text}${under ? `<div class="muted small">${under}</div>` : ""}</div>
    <div class="end">${end}</div></div>`;
}
const groupRow = (left, right = "") => `<div class="group"><span>${left}</span><span>${right}</span></div>`;

async function copyText(button, text) {
  const label = button.dataset.label ??= button.textContent;
  try { await navigator.clipboard.writeText(text); button.textContent = "Copied"; }
  catch { button.textContent = "Couldn't copy"; }
  setTimeout(() => { button.textContent = label; }, 1500);
}

/* ---- Saved collection: [{key, name, type, image, quantity, suggestions?}] ---- */
const listText = (cards) => cards.map((c) => `${c.quantity} ${c.name}`).join("\n");
const loadCards = () => JSON.parse(localStorage.getItem("deckCheck.cards") || "[]");
function saveCards(cards) {
  cards = [...cards].sort((a, b) => a.name.localeCompare(b.name));
  localStorage.setItem("deckCheck.cards", JSON.stringify(cards));
  return cards;
}
function mergeCards(cards, added) {
  const byKey = new Map(cards.map((c) => [c.key, c]));
  for (const c of added)
    if (c.quantity) byKey.set(c.key, {...c, quantity: c.quantity + (byKey.get(c.key)?.quantity ?? 0)});
  return [...byKey.values()];
}
/* Bring in a list saved by the first version of the app, which stored plain text. */
async function importOldCards() {
  const text = localStorage.getItem("deckCheck.have");
  if (!text) return;
  const {cards} = await post("/api/read-cards", {text});
  saveCards(mergeCards(loadCards(), cards));
  localStorage.removeItem("deckCheck.have");
}

/* ---- Full card on hover ---- */
document.addEventListener("mouseover", (e) => {
  const img = e.target.closest?.("img.thumb"), box = $("#preview");
  if (!img || !matchMedia("(hover: hover)").matches) { box.hidden = true; return; }
  const wide = img.naturalWidth > img.naturalHeight, r = img.getBoundingClientRect();
  const w = wide ? 340 : 260, h = wide ? 244 : 364;
  box.className = wide ? "wide" : "";
  box.src = `${img.dataset.full}?w=680&fm=webp`;
  box.style.left = Math.min(r.right + 12, innerWidth - w - 12) + "px";
  box.style.top = Math.max(12, Math.min(r.top - h / 2, innerHeight - h - 12)) + "px";
  box.hidden = false;
});
document.addEventListener("scroll", () => { $("#preview").hidden = true; }, true);
