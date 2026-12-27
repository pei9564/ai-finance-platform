const DATA_PREFIX = "__DATA_PREFIX__";
// 來源 label — 從 /api/feeds 推出後備字典(實際 label 也由 server SOURCE_LABELS 帶)
const SOURCE_LABELS = {
  news: "📰 新聞",
  paper: "📄 論文",
  finance: "💰 財經",
  youtube_tech: "📺 YT 科技",
  youtube_fin: "📺 YT 財經",
  podcast_tech: "🎙️ Podcast 科技",
  podcast_fin: "🎙️ Podcast 財經",
  release: "📦 GitHub Release",
};
// sidebar 分群:三類 — 財經 / 科技 / 技術
const SOURCE_CATEGORY = {
  finance: "財經",
  youtube_fin: "財經",
  podcast_fin: "財經",
  news: "科技",
  youtube_tech: "科技",
  podcast_tech: "科技",
  paper: "技術",
  release: "技術",
};
// sidebar 每行的 source-type 標籤 — 同類型不同主題(財經/科技)共用同一 label,
// 因為點進去之後 event card 自帶 origin/feed_name 不用再在 sidebar 重複
const SOURCE_ROW_LABEL = {
  news: "新聞",
  finance: "新聞",
  youtube_tech: "YouTube",
  youtube_fin: "YouTube",
  podcast_tech: "Podcast",
  podcast_fin: "Podcast",
  paper: "研究論文",
  release: "專案更新",
};
// 每個分類的處理鏈 / 手動觸發說明 — 點 ⓘ 顯示
// 結構化的 source 說明 — 每個 source 統一四欄(來源/蒐集/流程/備註),
// 渲染時自動拼成「標籤 + 值」表格,前端只負責照 schema 畫。
const SOURCE_INFO_TEXT = {
  news: {
    title: "📰 新聞",
    rows: [
      ["來源", "HackerNews + RSS (TechCrunch / The Verge)"],
      ["蒐集", "自動補爬全文 <code>fetch_body</code>"],
      ["流程", "🌐 翻譯 → 📝 摘要"],
      ["備註", "LLM 失敗 fallback Google 翻譯"],
    ],
  },
  paper: {
    title: "📄 論文",
    rows: [
      ["來源", "arXiv + HuggingFace Daily Papers"],
      ["蒐集", "title + abstract (英文)"],
      ["流程", "🌐 翻譯 → 📝 摘要"],
    ],
  },
  finance: {
    title: "💰 財經",
    rows: [
      ["來源", "CNBC / Yahoo / MarketWatch / 經濟日報"],
      ["流程", "🌐 翻譯 → 📝 摘要"],
      ["備註", "中文 feed (經濟日報) 跳翻譯,直接摘要"],
    ],
  },
  media: {
    title: "📺 YouTube / 🎙️ Podcast",
    rows: [
      ["蒐集", "只取 link + title,body 為空"],
      ["流程", "🎙️ STT → 🌐 翻譯 → 📝 摘要"],
      ["STT", "每張卡片右上鈕單獨觸發 (可並行)"],
      ["備註", "中文頻道 STT 後跳翻譯;url 不重蒐集"],
    ],
  },
};

function buildInfoHtml(info) {
  const rows = info.rows.map(([k, v]) =>
    '<div class="info-row"><span class="info-label">' + k +
    '</span><span class="info-value">' + v + '</span></div>'
  ).join("");
  return '<div class="info-title">' + info.title + '</div>' + rows;
}

function infoKeyForSource(source) {
  if (source.startsWith("youtube_") || source.startsWith("podcast_")) return "media";
  return source;  // news / paper / finance
}

let _infoPopover = null;
function closeSourceInfo() {
  if (_infoPopover) { _infoPopover.remove(); _infoPopover = null; }
}
function toggleSourceInfo(ev, btn) {
  ev.stopPropagation();
  const wasOpen = _infoPopover && _infoPopover.dataset.forKey === btn.dataset.infoKey;
  closeSourceInfo();
  if (wasOpen) return;  // 點同一個再點 = 關閉
  const info = SOURCE_INFO_TEXT[btn.dataset.infoKey];
  if (!info) return;
  const pop = document.createElement("div");
  pop.className = "info-popover";
  pop.dataset.forKey = btn.dataset.infoKey;
  // ✕ 鈕本身不需要 onclick — 任何 click 都會觸發既有的 document close handler
  pop.innerHTML = '<button class="info-close" aria-label="關閉">✕</button>' + buildInfoHtml(info);
  document.body.appendChild(pop);
  const r = btn.getBoundingClientRect();
  // 預設貼右側,若會超出視窗就改成貼左側下方
  const popW = pop.offsetWidth;
  let left = r.right + 6;
  if (left + popW > window.innerWidth - 8) left = Math.max(8, r.left - popW - 6);
  pop.style.left = left + "px";
  pop.style.top = r.top + "px";
  _infoPopover = pop;
  // 下個 tick 才掛 click,避免 stopPropagation 後仍命中自己
  setTimeout(() => document.addEventListener("click", closeSourceInfo, { once: true }), 0);
}

// FEEDS 由 /api/feeds 注入
let FEEDS = [];
let searchQuery = '';
let contentFilter = 'all';
let readingStates = {}, readingFilter = 'all', readingReady = false, restoredPosition = false, readingSaveTimer;
let feedRequest = 0;
let toastTimer;
function showToast(message) {
  const toast = document.getElementById('toast');
  toast.textContent = message; toast.hidden = false;
  clearTimeout(toastTimer); toastTimer = setTimeout(() => toast.hidden = true, 4000);
}
function setContentFilter(filter) {
  contentFilter = filter;
  document.querySelectorAll('[data-filter]').forEach(b => b.setAttribute('aria-pressed', String(b.dataset.filter === filter)));
  renderFeedView();
}
function clearContentFilters() {
  searchQuery = ''; readingFilter='all'; document.getElementById('reading-filter').value='all'; document.getElementById('feed-search').value = ''; setContentFilter('all');
}
async function refreshWorkspace(btn) {
  btn.disabled = true;
  try { await loadReadingStates(); await loadBookmarkUids(); await initDaily(); await initCollections(); await pollStatus(); }
  finally { btn.disabled = false; }
}
document.getElementById('workspace-date').textContent = new Intl.DateTimeFormat('zh-TW', {month:'long', day:'numeric', weekday:'long'}).format(new Date());

// COLLECTIONS 由 /api/collections 注入；每筆含 key/label/type/months
let COLLECTIONS = [];
// type → render function；新增 collection type 時在這裡多加一筆
const COLLECTION_RENDERERS = {
  "monthly-list": renderMonthlyRepos,
  "bookmarks": renderBookmarks,
  "releases": renderReleases,
};
// releases 時間範圍下拉的當前值;切換 collection 時保留
let currentReleasesDays = 180;
// 已收藏 UID 集合 — 載入後決定每張卡的 ⭐ 是否實心
let BOOKMARKED_UIDS = new Set();
let mode = "daily";
// currentFeed: {source, feed_name} 或 {source:null, feed_name:null} 表全部
let currentFeed = { source: null, feed_name: null, category_id: null };
let readingCategories = [];
let draggedEvent = null;
let categoryEvent = null;
// currentFeedData: {source, feed_name, groups: [{date, events, missing}]}
let currentFeedData = null;
let currentCollection = null;       // collection 物件
let currentCollectionMonth = null;  // 'YYYY-MM'
let pollTimer = null;
let monthlyPollTimer = null;
let releasesPollTimer = null;

// ── mobile drawer ─────────────────────────────────────────────────────────
function toggleSidebar() {
  const sb = document.getElementById('sidebar');
  const bd = document.getElementById('sidebar-backdrop');
  const isOpen = sb.classList.toggle('open');
  bd.classList.toggle('show', isOpen);
  document.querySelector('.hamburger').setAttribute('aria-expanded', String(isOpen));
  if (isOpen) document.querySelector('.drawer-close').focus();
}
function closeMobileSidebar() {
  if (!window.matchMedia('(max-width: 900px)').matches) return;
  document.getElementById('sidebar').classList.remove('open');
  document.getElementById('sidebar-backdrop').classList.remove('show');
  document.querySelector('.hamburger').setAttribute('aria-expanded', 'false');
  document.querySelector('.hamburger').focus();
}
// 點 sidebar 內任何「選擇類」項目就自動關抽屜 — 避免每個 select 函式都要 patch
// script 在 body 尾,DOM 已就緒,直接綁
document.getElementById('sidebar').addEventListener('click', (ev) => {
  if (ev.target.closest('.feed-row, .month-row')) {
    closeMobileSidebar();
  }
});

// ── mode toggle ───────────────────────────────────────────────────────────
function setMode(m) {
  mode = m;
  document.getElementById("daily-sidebar").style.display = m === "daily" ? "" : "none";
  document.getElementById("collections-sidebar").style.display = m === "collections" ? "" : "none";
  document.getElementById("daily-view").style.display = m === "daily" ? "" : "none";
  document.getElementById("collection-view").style.display = m === "collections" ? "" : "none";
  // run-today 只在 daily 有意義;pipeline-status 留下來 — 蒐集/翻譯/摘要的進度
  // 跨 mode 也該被看到,不然切到 collections 就以為任務消失了
  document.getElementById("run-today-btn").style.display = m === "daily" ? "" : "none";
  // 收藏切換鈕的 active 狀態 + 文字隨 mode 變化
  const btn = document.getElementById("bookmarks-toggle-btn");
  if (btn) {
    btn.classList.toggle("active", m === "collections");
    btn.textContent = m === "collections" ? "← 回到日報" : "⭐ 我的收藏";
  }
}

function toggleBookmarksMode() {
  closeMobileSidebar();
  initCollections();
  setMode(mode === "collections" ? "daily" : "collections");
}

// ── init ──────────────────────────────────────────────────────────────────
async function init() {
  restoreReadingView(); await loadReadingStates();
  await loadBookmarkUids();
  await initDaily();
  await initCollections();
  pollStatus(); restoreReadingPosition();
}

async function loadBookmarkUids() {
  try {
    const res = await fetch("/api/bookmarks/uids");
    if (!res.ok) return;
    const data = await res.json();
    BOOKMARKED_UIDS = new Set(data.uids || []);
  } catch {}
}
