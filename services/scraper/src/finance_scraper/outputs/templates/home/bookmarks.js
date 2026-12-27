
async function toggleBookmark(btn, uid) {
  // 從目前 feed 資料(各日期 group)中扁平化找事件 — 避免把 JSON 塞 HTML attribute
  const allEvents = ((currentFeedData && currentFeedData.groups) || [])
    .flatMap(g => g.events);
  const event = allEvents.find(e => e.uid === uid);
  if (!event) return;
  btn.disabled = true;
  const turningOn = !BOOKMARKED_UIDS.has(uid);
  try {
    if (turningOn) {
      const res = await fetch("/api/bookmarks", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify(event),
      });
      if (res.ok) {
        BOOKMARKED_UIDS.add(uid);
        btn.classList.add("on");
        btn.title = "取消收藏";
      }
    } else {
      const res = await fetch(`/api/bookmarks/${encodeURIComponent(uid)}`,
        { method: "DELETE" });
      if (res.ok) {
        BOOKMARKED_UIDS.delete(uid);
        btn.classList.remove("on");
        btn.title = "收藏";
      }
    }
  } catch {}
  btn.disabled = false;
}

function renderBookmarks(data) {
  const el = document.getElementById("collection-content");
  const items = data.items || [];
  if (!items.length) {
    el.innerHTML = richEmptyHtml({
      icon: "⭐", title: "本月尚無收藏",
      sub: "在日報的卡片右上點 ★ 就會被收藏起來",
      cta: { label: "前往日報 →", onclick: "setMode('daily')" },
    });
    return;
  }
  // 依 source 分組，每組組內已是新→舊（server 已 ORDER BY bookmarked_at DESC）
  const groups = {};
  items.forEach(it => {
    const k = it.source || "other";
    (groups[k] = groups[k] || []).push(it);
  });
  const order = ["news", "paper", "finance", "youtube_tech", "youtube_fin",
                 "podcast_tech", "podcast_fin", "other"];
  const sections = order.filter(k => groups[k]).map(k => {
    const label = SOURCE_LABELS[k] || k;
    const cards = groups[k].map(bookmarkCardHtml).join("");
    return `<h3 style="font-size:13px;color:#8b949e;margin:18px 0 8px">${label} (${groups[k].length})</h3>${cards}`;
  }).join("");
  el.innerHTML = `
    <div style="font-size:12px;color:#8b949e;margin-bottom:8px">
      ${data.month}：共 ${data.count} 筆
    </div>
    <div id="digest-area" style="margin-bottom:16px"></div>
    ${sections}`;
  // 載入已快取的摘要（不阻塞渲染）
  refreshDigest(data.month);
}

async function refreshDigest(month) {
  try {
    const res = await fetch(`/api/collections/bookmarks/${month}/digest?` + Date.now());
    if (!res.ok) return;
    const d = await res.json();
    renderDigestArea(month, d);
  } catch {}
}

function renderDigestArea(month, d) {
  const el = document.getElementById("digest-area");
  if (!el) return;
  const hasDigest = d && d.digest;
  const btnLabel = hasDigest ? "🪄 重新產生回顧" : "🪄 用 LLM 產生本月回顧";
  const meta = hasDigest && d.generated_at
    ? `<span style="font-size:11px;color:#6e7681;margin-left:8px">
        產生於 ${d.generated_at} · ${d.source_count || 0} 筆</span>`
    : "";
  const body = hasDigest
    ? `<div class="card" style="white-space:pre-wrap;line-height:1.7">${esc(d.digest)}</div>`
    : "";
  el.innerHTML = `
    <div style="display:flex;align-items:center;gap:8px;margin-bottom:8px">
      <button class="collection-action-btn" id="digest-btn"
        onclick="generateDigest('${month}')">${btnLabel}</button>
      ${meta}
    </div>
    ${body}`;
}

async function generateDigest(month) {
  const btn = document.getElementById("digest-btn");
  if (!btn) return;
  btn.disabled = true;
  btn.textContent = "🪄 產生中…可能需要幾秒";
  try {
    const res = await fetch(`/api/collections/bookmarks/${month}/digest`, { method: "POST" });
    if (!res.ok) {
      const j = await res.json().catch(() => ({}));
      btn.textContent = `❌ 失敗：${j.error || res.status}`;
      btn.disabled = false;
      return;
    }
    const d = await res.json();
    renderDigestArea(month, d);
  } catch (e) {
    btn.textContent = `❌ ${e.message}`;
    btn.disabled = false;
  }
}

function bookmarkCardHtml(b) {
  const publishedDate = (b.event_created_at || "").slice(0, 10);
  const meta = [
    `<span class="badge src-${b.source}">${b.source}</span>`,
    b.origin ? `<span>${esc(b.origin)}</span>` : "",
    publishedDate ? `<span style="color:#8b949e">📅 ${publishedDate}</span>` : "",
    b.classification ? `<span class="badge">${esc(b.classification)}</span>` : "",
    `<span style="color:#6e7681">收藏於 ${(b.bookmarked_at || "").slice(0,10)}</span>`,
    `<button class="bookmark-btn on" data-uid="${esc(b.event_uid)}"
      title="取消收藏" onclick="unbookmarkInList(this, '${esc(b.event_uid)}')">★</button>`,
  ].filter(Boolean).join("");
  const summary = b.ai_summary
    ? `<div class="card-summary">${esc(b.ai_summary)}</div>` : "";
  return `<div class="card">
    <div class="card-meta">${meta}</div>
    <div class="card-title"><a href="${esc(b.url)}" target="_blank" rel="noopener noreferrer">${esc(b.title)}</a></div>
    ${summary}
  </div>`;
}

async function unbookmarkInList(btn, uid) {
  btn.disabled = true;
  try {
    const res = await fetch(`/api/bookmarks/${encodeURIComponent(uid)}`, { method: "DELETE" });
    if (res.ok) {
      BOOKMARKED_UIDS.delete(uid);
      // 重新拉這個月份；若該月已空 reload collections manifest
      await selectCollectionMonth(currentCollectionMonth);
    }
  } catch {}
  btn.disabled = false;
}

document.addEventListener('keydown', event => {
  if (event.key === 'Escape') {
    if (document.getElementById('sidebar').classList.contains('open')) closeMobileSidebar();
    document.querySelectorAll('.card-menu[open]').forEach(menu => {menu.open = false; menu.querySelector('summary').focus();});
  }
  if (event.key === 'Tab' && document.getElementById('sidebar').classList.contains('open')) {
    const items = [...document.querySelectorAll('#sidebar button, #sidebar summary, #sidebar a')].filter(el => el.getClientRects().length && !el.disabled);
    if (event.shiftKey && document.activeElement === items[0]) { event.preventDefault(); items.at(-1).focus(); }
    else if (!event.shiftKey && document.activeElement === items.at(-1)) { event.preventDefault(); items[0].focus(); }
  }
});
document.addEventListener('click', event => {
  document.querySelectorAll('.card-menu[open]').forEach(menu => {if (!menu.contains(event.target)) menu.open = false;});
});
