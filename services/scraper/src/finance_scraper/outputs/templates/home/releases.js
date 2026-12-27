
// ── releases: data flow ───────────────────────────────────────────────────
async function loadReleases(days) {
  try {
    const res = await fetch(`/api/collections/releases?days=${days}&_=${Date.now()}`);
    if (!res.ok) { renderCollectionEmpty("載入失敗"); return; }
    renderReleases(await res.json());
  } catch (e) { renderCollectionEmpty("載入失敗:" + e.message); }
}

function changeReleasesDays(v) {
  currentReleasesDays = parseInt(v, 10) || 180;
  loadReleases(currentReleasesDays);
}

function renderReleases(data) {
  const el = document.getElementById("collection-content");
  const items = data.items || [];
  if (!items.length) {
    el.innerHTML = richEmptyHtml({
      icon: "📦", title: `近 ${data.days} 天無 release`,
      sub: "點右上「⚡ 更新 releases」重新收集,或選更長時間範圍",
    });
    return;
  }
  // 依 repo 分組,組內已是 published_at 倒序
  const groups = new Map();
  for (const it of items) {
    if (!groups.has(it.repo)) groups.set(it.repo, []);
    groups.get(it.repo).push(it);
  }
  const header = `<div style="font-size:12px;color:#8b949e;margin-bottom:16px">
    共 ${items.length} 筆 release,涵蓋 ${groups.size} 個 repo,近 ${data.days} 天
  </div>`;
  const parts = [];
  for (const [repo, rels] of groups.entries()) {
    parts.push(`<details class="release-group">
      <summary>📦 <a href="https://github.com/${esc(repo)}" target="_blank"
        onclick="event.stopPropagation()">${esc(repo)}</a>
        <span class="release-count">${rels.length} 個</span></summary>
      ${rels.map(releaseCardHtml).join("")}
    </details>`);
  }
  el.innerHTML = header + parts.join("");
}

function releaseCardHtml(r) {
  const date = (r.published_at || "").slice(0, 10);
  const pre = r.is_prerelease ? `<span class="badge" style="background:#f8514933;color:#ff7b72">pre-release</span>` : "";
  const tag = r.tag ? `<span class="badge">${esc(r.tag)}</span>` : "";
  const summary = r.ai_summary
    ? `<div class="card-summary">${esc(r.ai_summary)}</div>`
    : r.body ? `<div class="card-summary card-body-preview">${esc(r.body.slice(0, 280))}…</div>` : "";
  return `<div class="card">
    <div class="card-meta">
      ${tag}
      ${pre}
      <span style="color:#8b949e">📅 ${date}</span>
    </div>
    <div class="card-title"><a href="${esc(r.url)}" target="_blank">${esc(r.name)}</a></div>
    ${summary}
  </div>`;
}

// ── releases: run & polling ───────────────────────────────────────────────
async function runReleases() {
  updateReleasesStatus({ running: true, lookback: currentReleasesDays });
  try {
    const res = await fetch(`/api/run-releases?lookback=${currentReleasesDays}`, { method: "POST" });
    const j = await res.json();
    if (!res.ok) { updateReleasesStatus({ running: false, error: j.error || "失敗" }); return; }
    startReleasesPolling();
  } catch {
    updateReleasesStatus({ running: false, error: "無法連線" });
  }
}

async function pollReleasesStatus() {
  try {
    const res = await fetch("/api/releases-status");
    if (!res.ok) return;
    const s = await res.json();
    updateReleasesStatus(s);
    if (s.running) startReleasesPolling();
  } catch {}
}

function startReleasesPolling() {
  if (releasesPollTimer) return;
  releasesPollTimer = setInterval(async () => {
    try {
      const s = await (await fetch("/api/releases-status")).json();
      updateReleasesStatus(s);
      if (!s.running) {
        stopReleasesPolling();
        if (currentCollection && currentCollection.key === "releases") {
          await loadReleases(currentReleasesDays);
        }
      }
    } catch { stopReleasesPolling(); }
  }, 3000);
}

function stopReleasesPolling() {
  if (releasesPollTimer) { clearInterval(releasesPollTimer); releasesPollTimer = null; }
}

function updateReleasesStatus(s) {
  const el = document.getElementById("collection-status");
  const btn = document.getElementById("run-releases-btn");
  if (s.running) {
    el.className = "running"; el.textContent = `⚡ 收集 releases (近 ${s.lookback || "?"} 天)...`;
    if (btn) btn.disabled = true;
  } else if (s.error) {
    el.className = "error"; el.textContent = `❌ 失敗:${s.error}`;
    if (btn) btn.disabled = false;
  } else {
    if (btn) btn.disabled = false;
    if (el.textContent.startsWith("⚡ 收集 releases")) {
      el.className = ""; el.textContent = "";
    }
  }
}
