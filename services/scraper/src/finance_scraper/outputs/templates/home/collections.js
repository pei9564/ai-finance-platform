
async function initCollections() {
  try {
    const res = await fetch("/api/collections?" + Date.now());
    if (!res.ok) { renderCollectionEmpty("無法載入 collections"); return; }
    const data = await res.json();
    COLLECTIONS = data.collections || [];
    renderCollectionList();
    if (COLLECTIONS.length) {
      await selectCollection(COLLECTIONS.find(c => c.key === "bookmarks") || COLLECTIONS[0]);
    } else {
      renderCollectionEmpty("尚未設定任何 collection");
    }
  } catch (e) { renderCollectionEmpty("載入失敗：" + e.message); }
}

function renderCollectionList() {
  const list = document.getElementById("collection-list");
  list.innerHTML = "";
  COLLECTIONS.forEach(c => {
    const row = document.createElement("button");
    row.className = "collection-row month-row";
    row.dataset.key = c.key;
    row.textContent = c.label;
    row.onclick = () => selectCollection(c);
    list.appendChild(row);
  });
}

function renderCollectionMonthList() {
  const list = document.getElementById("collection-month-list");
  const label = document.getElementById("collection-month-label");
  list.innerHTML = "";
  const months = (currentCollection && currentCollection.months) || [];
  label.style.display = months.length ? "" : "none";
  months.forEach(m => {
    const row = document.createElement("button");
    row.className = "month-row";
    row.dataset.month = m;
    row.textContent = m;
    row.onclick = () => selectCollectionMonth(m);
    list.appendChild(row);
  });
}

async function selectCollection(c) {
  currentCollection = c;
  currentCollectionMonth = null;
  document.querySelectorAll(".collection-row").forEach(x =>
    x.classList.toggle("active", x.dataset.key === c.key));
  document.getElementById("collection-title").textContent = c.label;
  document.getElementById("collection-subtitle").textContent = _collectionSubtitle(c);
  renderCollectionActions();
  renderCollectionMonthList();
  if (c.type === "releases") {
    await loadReleases(currentReleasesDays);
    return;
  }
  if ((c.months || []).length) {
    await selectCollectionMonth(c.months[0]);
  } else {
    document.getElementById("collection-content").innerHTML = _collectionEmptyHtml(c);
  }
}

async function selectCollectionMonth(m) {
  currentCollectionMonth = m;
  document.querySelectorAll("#collection-month-list .month-row").forEach(x =>
    x.classList.toggle("active", x.dataset.month === m));
  try {
    const res = await fetch(`/api/collections/${currentCollection.key}/${m}?` + Date.now());
    if (!res.ok) { renderCollectionEmpty("載入失敗"); return; }
    const data = await res.json();
    const renderer = COLLECTION_RENDERERS[currentCollection.type];
    if (!renderer) { renderCollectionEmpty(`未知的 collection type: ${currentCollection.type}`); return; }
    renderer(data);
  } catch (e) { renderCollectionEmpty("載入失敗：" + e.message); }
}

function renderCollectionEmpty(msg) {
  document.getElementById("collection-content").innerHTML =
    `<div class="empty">${esc(msg)}</div>`;
}

function _collectionSubtitle(c) {
  if (c.key === "trending-repos") return "近半年內新建立、具 AI 相關 topic 的 repo，依 star 數排序";
  if (c.key === "bookmarks") return "你在日報上收藏的內容，依月份分組";
  if (c.key === "releases") return "追蹤 repo 的 release,依 repo 分組、近期在上";
  return "";
}

// 通用 rich empty 模板:大圖示 + 主標 + 副標 + 可選 CTA
function richEmptyHtml(opts) {
  const cta = opts.cta
    ? '<button class="empty-cta-btn" onclick="' + opts.cta.onclick + '">'
      + esc(opts.cta.label) + '</button>'
    : '';
  return '<div class="empty-rich">'
    + '<div class="empty-icon">' + opts.icon + '</div>'
    + '<div class="empty-title">' + esc(opts.title) + '</div>'
    + (opts.sub ? '<div class="empty-sub">' + esc(opts.sub) + '</div>' : '')
    + cta + '</div>';
}

function _collectionEmptyHtml(c) {
  if (c.key === "trending-repos") return richEmptyHtml({
    icon: "🚀", title: "尚無熱門 repo 資料",
    sub: "點右上「⚡ 更新本月熱門」開始第一次收集",
  });
  if (c.key === "bookmarks") return richEmptyHtml({
    icon: "⭐", title: "尚無收藏",
    sub: "在日報的卡片右上點 ★ 就會被收藏起來",
    cta: { label: "前往日報 →", onclick: "setMode('daily')" },
  });
  if (c.key === "releases") return richEmptyHtml({
    icon: "📦", title: "尚無 release 資料",
    sub: "點右上「⚡ 更新 releases」開始第一次收集",
  });
  return richEmptyHtml({ icon: "📭", title: "本 collection 尚無資料" });
}

function renderCollectionActions() {
  const el = document.getElementById("collection-actions");
  if (!currentCollection) { el.innerHTML = ""; return; }
  if (currentCollection.key === "trending-repos") {
    el.innerHTML = `<button class="collection-action-btn" id="run-monthly-btn"
      onclick="runMonthly()">⚡ 更新本月熱門</button>`;
  } else if (currentCollection.key === "releases") {
    const days = [30, 90, 180, 365];
    const opts = days.map(d => `<option value="${d}"${d === currentReleasesDays ? " selected" : ""}>近 ${d} 天</option>`).join("");
    el.innerHTML = `
      <select id="releases-days" class="collection-action-btn"
        onchange="changeReleasesDays(this.value)">${opts}</select>
      <button class="collection-action-btn" id="run-releases-btn"
        onclick="runReleases()">⚡ 更新 releases</button>`;
  } else {
    el.innerHTML = "";
  }
}

// ── collection renderers ──────────────────────────────────────────────────
function renderMonthlyRepos(data) {
  const el = document.getElementById("collection-content");
  if (!data.repos || !data.repos.length) {
    el.innerHTML = richEmptyHtml({
      icon: "🚀", title: "本月暫無熱門 repo 資料",
      sub: "點右上「⚡ 更新本月熱門」開始收集",
    });
    return;
  }
  const generated = data.generated_at
    ? `<div style="font-size:12px;color:#8b949e;margin-bottom:16px">
        共 ${data.count} 個 repo，涵蓋近 ${data.lookback_days} 天，
        更新於 ${data.generated_at.slice(0,16).replace("T"," ")} UTC
       </div>` : "";
  el.innerHTML = generated + data.repos.map(trendingCardHtml).join("");
}

function trendingCardHtml(r) {
  const topicBadges = (r.topics || []).slice(0, 4)
    .map(t => `<span class="badge">${esc(t)}</span>`).join("");
  const lang = r.language ? `<span class="badge lang">${esc(r.language)}</span>` : "";
  return `<div class="card">
    <div class="card-meta">
      <span class="badge rank">#${r.rank}</span>
      ${lang}
      <span>⭐ ${r.stars.toLocaleString()}</span>
      <span>🍴 ${r.forks.toLocaleString()}</span>
      <span style="color:#8b949e">建立 ${r.created_at}</span>
      ${topicBadges}
    </div>
    <div class="card-title"><a href="${esc(r.url)}" target="_blank">${esc(r.full_name)}</a></div>
    ${r.description ? `<div class="card-summary">${esc(r.description)}</div>` : ""}
  </div>`;
}
