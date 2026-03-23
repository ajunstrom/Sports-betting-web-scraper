/* ===== Sports Aggregator PWA — app.js ===== */

// ---- State ----
let currentSport = "nfl";
let currentTab   = "projections";  // "projections" | "odds"
let projData     = [];
let oddsData     = [];
let gamesData    = {};   // id -> game
let sortCol      = null;
let sortAsc      = true;

// ---- DOM refs (populated after DOMContentLoaded) ----
let $content, $toastContainer;

// ---- Init ----
document.addEventListener("DOMContentLoaded", () => {
  $content        = document.getElementById("content");
  $toastContainer = document.getElementById("toasts");

  // Register service worker
  if ("serviceWorker" in navigator) {
    navigator.serviceWorker.register("/static/sw.js").catch(() => {});
  }

  // Bottom nav
  document.querySelectorAll(".nav-btn").forEach((btn) => {
    btn.addEventListener("click", () => {
      currentSport = btn.dataset.sport;
      setActiveNav(btn);
      sortCol = null; sortAsc = true;
      renderPage();
    });
  });

  // FAB — run scraper
  document.getElementById("fab-run").addEventListener("click", triggerScrape);
  // Mini FAB — download Excel
  document.getElementById("fab-dl").addEventListener("click", downloadExcel);

  loadAndRender();
  // Poll health every 60s
  setInterval(loadHealth, 60_000);
});

// ---- Data fetching ----
async function api(path) {
  const res = await fetch("/api" + path);
  if (!res.ok) throw new Error(await res.text());
  return res.json();
}

async function loadAndRender() {
  await Promise.all([loadProjections(), loadOdds(), loadGames()]);
  loadHealth();
  renderPage();
}

async function loadProjections() {
  try {
    projData = await api(`/projections?sport=${currentSport}&limit=500`);
  } catch { projData = []; }
}

async function loadOdds() {
  try {
    oddsData = await api(`/odds?sport=${currentSport}`);
  } catch { oddsData = []; }
}

async function loadGames() {
  try {
    const games = await api(`/games?sport=${currentSport}`);
    gamesData = Object.fromEntries(games.map((g) => [g.id, g]));
  } catch { gamesData = {}; }
}

async function loadHealth() {
  try {
    const h = await api("/health");
    updateHeader(h);
  } catch {}
}

// ---- Header status ----
function updateHeader(health) {
  const el = document.getElementById("header-status");
  if (!el) return;
  const last = health.last_projections_run
    ? "Proj: " + fmtTime(health.last_projections_run)
    : "No data yet";
  el.textContent = last;
}

// ---- Render ----
function renderPage() {
  const sport = currentSport.toUpperCase();
  document.getElementById("page-title").textContent = `${sport} — Sports Aggregator`;
  renderTabs();

  if (currentTab === "projections") {
    renderProjections();
  } else {
    renderOdds();
  }
}

function renderTabs() {
  $content.innerHTML = `
    <div class="tab-bar">
      <button class="tab-btn ${currentTab==="projections"?"active":""}" onclick="switchTab('projections')">📊 Projections</button>
      <button class="tab-btn ${currentTab==="odds"?"active":""}" onclick="switchTab('odds')">💰 Odds</button>
    </div>
    <div id="tab-content"></div>
  `;
}

function switchTab(tab) {
  currentTab = tab;
  sortCol = null; sortAsc = true;
  renderPage();
}

// ---- Projections ----
function renderProjections() {
  const tc = document.getElementById("tab-content");
  if (!projData.length) {
    tc.innerHTML = emptyState("📋", "No projections yet.<br>Tap ▶ to run the scraper.");
    return;
  }

  const sources = [...new Set(projData.map((r) => r.source))].sort();
  const positions = [...new Set(projData.map((r) => r.position))].sort();

  tc.innerHTML = `
    <div class="filter-row">
      <input class="search-input" id="search" type="text" placeholder="Search player…" oninput="applyFilters()">
      <select class="filter-select" id="f-pos" onchange="applyFilters()">
        <option value="">All Positions</option>
        ${positions.map((p) => `<option value="${p}">${p}</option>`).join("")}
      </select>
      <select class="filter-select" id="f-src" onchange="applyFilters()">
        <option value="">All Sources</option>
        ${sources.map((s) => `<option value="${s}">${s}</option>`).join("")}
      </select>
    </div>
    <div id="proj-table-wrap"></div>
  `;

  applyFilters();
}

function applyFilters() {
  const search = (document.getElementById("search")?.value || "").toLowerCase();
  const pos    = document.getElementById("f-pos")?.value || "";
  const src    = document.getElementById("f-src")?.value || "";

  let filtered = projData.filter((r) => {
    if (pos && r.position !== pos) return false;
    if (src && r.source !== src)   return false;
    if (search && !r.player_name.toLowerCase().includes(search)) return false;
    return true;
  });

  if (sortCol) {
    filtered = [...filtered].sort((a, b) => {
      const av = colValue(a, sortCol);
      const bv = colValue(b, sortCol);
      if (av < bv) return sortAsc ? -1 : 1;
      if (av > bv) return sortAsc ? 1 : -1;
      return 0;
    });
  }

  const wrap = document.getElementById("proj-table-wrap");
  if (!wrap) return;

  if (!filtered.length) {
    wrap.innerHTML = emptyState("🔍", "No players match your filters.");
    return;
  }

  // Determine stat columns to show based on current filter
  const statKeys = getStatKeys(filtered);

  const headerCells = ["Player", "Pos", "Team", "Source", ...statKeys]
    .map((h) => `<th class="sortable ${h===sortCol?(sortAsc?"sort-asc":"sort-desc"):""}" onclick="sortBy('${h}')">${h}</th>`)
    .join("");

  const rows = filtered.map((r) => {
    const stats = r.stats || {};
    const statCells = statKeys.map((k) => `<td>${fmtStat(stats[k])}</td>`).join("");
    return `<tr>
      <td><span class="player-name">${esc(r.player_name)}</span></td>
      <td><span class="pos-badge">${esc(r.position)}</span></td>
      <td><span class="team-badge">${esc(r.team)}</span></td>
      <td>${esc(r.source)}</td>
      ${statCells}
    </tr>`;
  }).join("");

  wrap.innerHTML = `
    <div class="table-wrap">
      <table><thead><tr>${headerCells}</tr></thead><tbody>${rows}</tbody></table>
    </div>
  `;
}

function getStatKeys(rows) {
  const seen = new Set();
  const keys = [];
  for (const r of rows) {
    for (const k of Object.keys(r.stats || {})) {
      if (!seen.has(k)) { seen.add(k); keys.push(k); }
    }
  }
  // Move fpts to the end
  const fpts = keys.indexOf("fpts");
  if (fpts !== -1) { keys.splice(fpts, 1); keys.push("fpts"); }
  return keys.slice(0, 12); // cap at 12 columns for readability
}

function colValue(row, col) {
  if (col === "Player") return row.player_name;
  if (col === "Pos")    return row.position;
  if (col === "Team")   return row.team;
  if (col === "Source") return row.source;
  return parseFloat(row.stats?.[col] || 0) || 0;
}

function sortBy(col) {
  if (sortCol === col) sortAsc = !sortAsc;
  else { sortCol = col; sortAsc = col === "Player"; }
  applyFilters();
}

// ---- Odds ----
function renderOdds() {
  const tc = document.getElementById("tab-content");
  if (!oddsData.length) {
    tc.innerHTML = emptyState("📉", "No odds data yet.<br>Tap ▶ to fetch odds.");
    return;
  }

  const bookmakers = [...new Set(oddsData.map((l) => l.bookmaker))].sort();
  const markets    = [...new Set(oddsData.map((l) => l.market_type))].sort();
  const gameIds    = [...new Set(oddsData.map((l) => l.game_id))];

  tc.innerHTML = `
    <div class="filter-row">
      <select class="filter-select" id="f-book" onchange="renderOddsTable()">
        <option value="">All Books</option>
        ${bookmakers.map((b) => `<option value="${b}">${b}</option>`).join("")}
      </select>
      <select class="filter-select" id="f-mkt" onchange="renderOddsTable()">
        <option value="">All Markets</option>
        ${markets.map((m) => `<option value="${m}">${m}</option>`).join("")}
      </select>
    </div>
    <div id="odds-table-wrap"></div>
  `;

  renderOddsTable();
}

function renderOddsTable() {
  const book = document.getElementById("f-book")?.value || "";
  const mkt  = document.getElementById("f-mkt")?.value || "";

  let filtered = oddsData.filter((l) => {
    if (book && l.bookmaker !== book) return false;
    if (mkt  && l.market_type !== mkt) return false;
    return true;
  });

  const wrap = document.getElementById("odds-table-wrap");
  if (!wrap) return;

  if (!filtered.length) {
    wrap.innerHTML = emptyState("🔍", "No odds match your filters.");
    return;
  }

  const rows = filtered.map((l) => {
    const game = gamesData[l.game_id];
    const matchup = game ? `${game.away_team} @ ${game.home_team}` : l.game_id;
    const gtime   = game ? fmtTime(game.commence_time) : "";
    const price   = l.price > 0 ? `+${l.price}` : `${l.price}`;
    const point   = l.point !== null && l.point !== undefined ? ` (${l.point > 0 ? "+" : ""}${l.point})` : "";
    return `<tr>
      <td>${esc(matchup)}</td>
      <td>${gtime}</td>
      <td>${esc(l.bookmaker)}</td>
      <td>${esc(l.market_type)}</td>
      <td>${esc(l.label)}</td>
      <td style="font-weight:700;color:${priceColor(l.price)}">${price}${point}</td>
    </tr>`;
  }).join("");

  wrap.innerHTML = `
    <div class="table-wrap">
      <table>
        <thead><tr>
          <th>Matchup</th><th>Time</th><th>Book</th><th>Market</th><th>Label</th><th>Price</th>
        </tr></thead>
        <tbody>${rows}</tbody>
      </table>
    </div>
  `;
}

// ---- Job triggers ----
async function triggerScrape() {
  const fab = document.getElementById("fab-run");
  fab.classList.add("loading");
  toast("⏳ Scraper started…", "info");
  try {
    await fetch("/api/jobs/run?type=all", { method: "POST" });
    toast("✓ Scraper running in background", "success");
    // Reload data after a short delay
    setTimeout(async () => {
      await loadAndRender();
      fab.classList.remove("loading");
    }, 5000);
  } catch (e) {
    toast("✗ Failed to start scraper", "error");
    fab.classList.remove("loading");
  }
}

async function downloadExcel() {
  toast("⏳ Preparing Excel file…", "info");
  try {
    const a = document.createElement("a");
    a.href = "/api/export";
    a.download = "";
    document.body.appendChild(a);
    a.click();
    document.body.removeChild(a);
    toast("✓ Download started", "success");
  } catch {
    toast("✗ Export failed", "error");
  }
}

// ---- Nav helpers ----
function setActiveNav(btn) {
  document.querySelectorAll(".nav-btn").forEach((b) => b.classList.remove("active"));
  btn.classList.add("active");
  currentTab = "projections";
}

// ---- Toast ----
function toast(msg, type = "info") {
  const el = document.createElement("div");
  el.className = `toast ${type}`;
  el.textContent = msg;
  $toastContainer.appendChild(el);
  requestAnimationFrame(() => { requestAnimationFrame(() => el.classList.add("show")); });
  setTimeout(() => {
    el.classList.remove("show");
    setTimeout(() => el.remove(), 300);
  }, 3500);
}

// ---- Utilities ----
function esc(str) {
  return String(str || "")
    .replace(/&/g, "&amp;").replace(/</g, "&lt;").replace(/>/g, "&gt;");
}

function fmtStat(val) {
  if (val === null || val === undefined || val === "") return "—";
  const n = parseFloat(val);
  if (isNaN(n)) return esc(val);
  return n % 1 === 0 ? n : n.toFixed(1);
}

function fmtTime(iso) {
  if (!iso) return "";
  const d = new Date(iso);
  return d.toLocaleString("en-US", { month: "short", day: "numeric",
    hour: "numeric", minute: "2-digit", hour12: true });
}

function priceColor(price) {
  if (price >= 100)  return "#25a662";   // positive odds = underdog
  if (price >= -110) return "#e8edf3";
  return "#e67e22";
}

function emptyState(icon, msg) {
  return `<div class="empty-state"><div class="icon">${icon}</div><p>${msg}</p></div>`;
}
