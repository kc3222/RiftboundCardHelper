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

/* Read the saved cards again, so names saved before the app knew them ("Ahri, Alluring - Alt Art")
   join their card, and new names and images from refreshed card data show up. Returns the list. */
async function refreshCards() {
  await importOldCards();
  const saved = localStorage.getItem("deckCheck.cards"), cards = loadCards();
  if (!cards.length) return cards;
  const {cards: fresh} = await post("/api/read-cards", {text: listText(cards)});
  // Keep the saved copy if it can't be read the same way, or another tab changed it meanwhile.
  if (total(fresh) !== total(cards) || localStorage.getItem("deckCheck.cards") !== saved) return loadCards();
  return saveCards(fresh);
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

/* ---- Inventory: saved decks, the To buy list, and where each card is ----
   My cards (above) is the inventory. Decks share its copies: a card sits in the deck
   played most recently, so "Mark as played" moves shared copies into that deck.

   Deck:      {id, name, text, cards: [{key, name, type, image, quantity}], lastPlayed: ISO|null, added: ISO}
   To buy:    {key, name, type, image, quantity, decks: [deck name]}                                   */
const loadDecks = () => JSON.parse(localStorage.getItem("inventory.decks") || "[]");
const saveDecks = (decks) => { localStorage.setItem("inventory.decks", JSON.stringify(decks)); return decks; };
const loadToBuy = () => JSON.parse(localStorage.getItem("inventory.toBuy") || "[]");
function saveToBuy(items) {
  items = items.filter((i) => i.quantity > 0).sort((a, b) => a.name.localeCompare(b.name));
  localStorage.setItem("inventory.toBuy", JSON.stringify(items));
  return items;
}
/* Set how many of each card a deck is missing (0 when it has them all now). Each card remembers
   what every deck asked for in `wants`. Decks share copies, so the amount to buy is the largest
   of those rather than their sum, plus any copies added by hand. Adding a deck again replaces
   its old amounts, so cards you got since then aren't bought again. */
const DECK_CHECK = "Deck check";
function addToBuy(items, added, deckName = DECK_CHECK) {
  const byKey = new Map(items.map((i) => [i.key, i]));
  const most = (wants) => Math.max(0, ...Object.values(wants));
  for (const c of added) {
    const old = byKey.get(c.key);
    if (!c.quantity && !old?.wants?.[deckName]) continue;
    // Lists saved before `wants` only know which decks asked (none: Deck check): keep their amount for those.
    const wants = !old ? {} : old.wants ? {...old.wants}
      : Object.fromEntries((old.decks?.length ? old.decks : [DECK_CHECK]).map((d) => [d, old.quantity]));
    const byHand = old ? Math.max(0, old.quantity - most(wants)) : 0;
    if (c.quantity) wants[deckName] = c.quantity; else delete wants[deckName];
    const decks = Object.keys(wants).filter((d) => d !== DECK_CHECK);
    byKey.set(c.key, {key: c.key, name: c.name, type: c.type, image: c.image,
                      quantity: most(wants) + byHand, decks, wants});
  }
  return [...byKey.values()];
}
/* Where every owned copy is. See cart_helper/inventory.py for the answer's shape. */
const getLocations = (owned = loadCards(), decks = loadDecks()) => post("/api/inventory/locations", {
  owned: owned.map(({key, quantity}) => ({key, quantity})),
  decks: decks.map(({id, name, lastPlayed, cards}) => ({id, name, last_played: lastPlayed,
    cards: cards.map(({key, quantity}) => ({key, quantity}))})),
});
const newId = () => Date.now().toString(36) + Math.random().toString(36).slice(2, 7);
const ago = (iso) => {
  if (!iso) return "Never played";
  const days = Math.floor((Date.now() - new Date(iso)) / 864e5);
  return days < 1 ? "Played today" : days === 1 ? "Played yesterday" : `Played ${days} days ago`;
};
