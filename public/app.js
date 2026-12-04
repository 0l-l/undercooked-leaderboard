/* Shared code for the TV board (index.html) and sign-up page (add.html). */

/* ==========================================================
   EDIT ME: settings
   ========================================================== */
const CONFIG = {
  rowsPerBoard: 10,       // most names per board (fewer if the screen is too short)
  refreshSeconds: 3,      // how often pages check for new scores
  newSeconds: 90,         // how long a fresh score glows with "NEW"
  bannerMinutes: 10,      // hide the "round just finished" banner after this long
  resetSeconds: 15,       // sign-up page clears itself this long after saving
  boards: [
    { players: 1, label: "1 Player" },
    { players: 2, label: "2 Players" },
    { players: 3, label: "3 Players" },
    { players: 4, label: "4 Players" },
  ],
  // dish art from the Unity project, matched against the level name the game sends
  dishArt: [
    { match: /ramen/i, src: "assets/ramen.png" },
    { match: /dorayaki/i, src: "assets/dorayaki.png" },
    { match: /.*/, src: "assets/takoyaki.png" },
  ],
};
/* ========================================================== */

const API = {
  // Demo mode: opened as a file or on GitHub Pages (no server.py). Scores are then kept
  // in this browser only. Anywhere else the page talks to server.py and never falls back,
  // so a server hiccup can't silently send scores to the wrong place.
  demo: location.protocol === "file:" || /github\.io$/.test(location.hostname),
  online: true,           // false while server.py can't be reached
  LOCAL_KEY: "undercooked-leaderboard-scores",

  async request(path, options = {}) {
    let res;
    try {
      res = await fetch(path, { cache: "no-store", headers: { "Content-Type": "application/json" }, ...options });
    } catch {
      this.online = false;
      throw new Error("Can't reach the leaderboard server. Is server.py running?");
    }
    this.online = true;
    const data = await res.json().catch(() => ({}));
    if (!res.ok) throw new Error(data.error || "Something went wrong. Try again.");
    return data;
  },

  readLocal() {
    try { return JSON.parse(localStorage.getItem(this.LOCAL_KEY)) || []; } catch { return []; }
  },
  writeLocal(scores) {
    try { localStorage.setItem(this.LOCAL_KEY, JSON.stringify(scores)); } catch { /* storage blocked */ }
  },

  async scores() {
    if (this.demo) return this.readLocal();
    return (await this.request("api/scores")).scores;
  },

  async rounds() {
    if (this.demo) return [];
    return (await this.request("api/rounds")).rounds;
  },

  async addScore(body) {
    if (!this.demo) return this.request("api/scores", { method: "POST", body: JSON.stringify(body) });
    const scores = this.readLocal();
    const entry = { id: Math.random().toString(16).slice(2, 12), name: body.name.trim().slice(0, 20),
      players: Number(body.players), dishes: Number(body.dishes), level: "", time: Date.now() };
    scores.push(entry);
    this.writeLocal(scores);
    return { entry, rank: rankOf(scores, entry) };
  },

  async deleteScore(id) {
    if (this.demo) { this.writeLocal(this.readLocal().filter((s) => s.id !== id)); return; }
    await this.request(`api/scores/${id}`, { method: "DELETE" });
  },

  async dismissRound(id) {
    await this.request(`api/rounds/${id}`, { method: "DELETE" });
  },
};

/* ranking: most dishes first; ties share a rank, earlier score listed first */
function boardFor(scores, players) {
  const board = scores.filter((s) => s.players === players).sort((a, b) => b.dishes - a.dishes || a.time - b.time);
  board.forEach((s, i) => { s.rank = i > 0 && board[i - 1].dishes === s.dishes ? board[i - 1].rank : i + 1; });
  return board;
}
function rankOf(scores, entry) {
  return 1 + scores.filter((s) => s.players === entry.players && s.dishes > entry.dishes).length;
}

function dishArt(level) {
  return CONFIG.dishArt.find((d) => d.match.test(level || "")).src;
}

/* chalk chef hat, drawn in code so it scales cleanly on any screen */
function chefHat() {
  return `<svg viewBox="0 0 32 32" aria-hidden="true"><path fill="currentColor" d="M9 19.5c-3.3-.4-5.5-3-5.2-6.1.3-3 3-5.2 6-4.9.9-2.8 3.4-4.7 6.2-4.7s5.3 1.9 6.2 4.7c3-.3 5.7 1.9 6 4.9.3 3.1-1.9 5.7-5.2 6.1V24H9z"/><rect x="9" y="25.5" width="14" height="3.5" rx="1.2" fill="currentColor"/></svg>`;
}
function hats(n) { return `<span class="hats" aria-hidden="true">${chefHat().repeat(n)}</span>`; }

function escapeHtml(text) {
  return String(text).replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
}

function timeAgo(ms) {
  const s = Math.max(0, Math.round((Date.now() - ms) / 1000));
  if (s < 60) return "just now";
  const m = Math.round(s / 60);
  return m < 60 ? `${m} min ago` : `${Math.round(m / 60)} h ago`;
}

function toast(message) {
  let el = document.querySelector(".toast");
  if (!el) { el = document.createElement("div"); el.className = "toast"; el.setAttribute("role", "status"); document.body.append(el); }
  el.textContent = message;
  el.classList.add("show");
  clearTimeout(toast.timer);
  toast.timer = setTimeout(() => el.classList.remove("show"), 3200);
}
