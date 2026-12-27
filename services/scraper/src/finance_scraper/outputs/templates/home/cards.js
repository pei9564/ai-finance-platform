
// ── shared utils ──────────────────────────────────────────────────────────
function esc(s) {
  return (s || "").replace(/[&<>"]/g, c =>
    ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;" }[c]));
}

function sttWorkspaceUrl(jobId) {
  try {
    const config = document.getElementById('sttWorkspace').dataset.url;
    const url = config ? new URL(config, location.href) : new URL(location.origin);
    if (!config) {
      url.port = '8001';
      url.pathname = '/';
    }
    if (!['http:', 'https:'].includes(url.protocol)) return '';
    if (jobId) url.searchParams.set('job', jobId);
    return url.href;
  } catch {
    return '';
  }
}
const sttEntry = document.getElementById('sttWorkspace'),
  sttTarget = sttWorkspaceUrl();
if (sttTarget) sttEntry.href = sttTarget;
else sttEntry.hidden = true;
function processingDetailsHtml(e) {
  const data = e.processing || {};
  const rows = [];
  if (data.stt) {
    const model = (data.stt.model_config || {}).model;
    rows.push('轉錄' + (model ? ' · ' + model : '') + (data.stt.finished_at ? ' · ' + new Date(data.stt.finished_at).toLocaleString('zh-TW') : ''));
  }
  for (const [key,label] of [['translation','翻譯'],['summary','摘要']]) {
    const stage = data[key];
    if (!stage) continue;
    const method = stage.method === 'original_text_fallback' ? '使用原文，尚未產生 AI 摘要' :
      stage.method === 'google_translate_fallback' ? 'Google 翻譯' : stage.model || 'AI 處理';
    let detail = label + ' · ' + method;
    if (stage.generated_at) detail += ' · ' + new Date(stage.generated_at).toLocaleString('zh-TW');
    if (stage.input_truncated) detail += ' · 內容已截斷' + (stage.input_chars ? '，使用前 ' + stage.input_chars + ' 字' : '');
    if (stage.output_truncated) detail += ' · 回覆達到長度上限';
    rows.push(detail);
  }
  if (!rows.length) return '';
  return '<details class="provenance"><summary>來源與處理紀錄</summary><div style="padding-top:8px;line-height:1.9">' +
    rows.map(row => '<p>' + esc(row) + '</p>').join('') + '</div></details>';
}

function readingCategoryLabel(category) {
  const parent = readingCategories.find(c => c.id === category.parent_id);
  return parent ? parent.name + " / " + category.name : category.name;
}

async function moveEventCategory(uid, categoryId) {
  const response = await fetch("/api/reading-categories/events/" + encodeURIComponent(uid), {
    method: "PUT", headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ category_id: categoryId }),
  });
  if (!response.ok) throw new Error((await response.json()).detail || "無法移動文章。");
}

function chooseEventCategory(button) {
  categoryEvent = button.dataset.eventCategoryUid;
  const select = document.getElementById("event-category-select");
  const options = [new Option("依來源分類", ""), ...readingCategories.map(c =>
    new Option(readingCategoryLabel(c), c.id)
  )];
  select.replaceChildren(...options);
  select.value = button.dataset.eventCategory || "";
  document.getElementById("event-category-error").hidden = true;
  document.getElementById("event-category-dialog").showModal();
}

document.getElementById("event-category-cancel").onclick = () => document.getElementById("event-category-dialog").close();
document.getElementById("event-category-form").onsubmit = async event => {
  event.preventDefault();
  const select = document.getElementById("event-category-select");
  const errorBox = document.getElementById("event-category-error");
  const save = document.getElementById("event-category-save");
  save.disabled = true;
  try {
    await moveEventCategory(categoryEvent, select.value || null);
    document.getElementById("event-category-dialog").close();
    await reloadCurrentFeed();
  } catch (error) {
    errorBox.textContent = error.message;
    errorBox.hidden = false;
  } finally {
    save.disabled = false;
  }
};
document.addEventListener("dragstart", event => {
  const item = event.target.closest("[data-event-category-uid]");
  if (!item) return;
  draggedEvent = item.dataset.eventCategoryUid;
  event.dataTransfer.setData("application/x-reading-event", draggedEvent);
  event.dataTransfer.effectAllowed = "move";
});
document.addEventListener("dragend", () => {
  draggedEvent = null;
  document.querySelectorAll(".category-drop").forEach(row => row.classList.remove("category-drop"));
});

function cardHtml(e) {
  let origin = "";
  if (e.source === "paper") origin = esc((e.categories || []).slice(0, 2).join(", "));
  else origin = esc(e.feed_name || "");  // news / finance / youtube_* / podcast_* 都用 feed_name
  const isMedia = e.source && (e.source.startsWith("youtube_") || e.source.startsWith("podcast_"));
  const hasBody = !!(e.body && e.body.trim());
  const isZh = e.body_lang === "zh";
  const hasSummary = !!(e.ai_summary && e.ai_summary.trim());
  // 卡片狀態徽章 — 對應統一流程「卡在哪一段」:
  //   無 body → 需 STT(媒體)/ 內文空
  //   有 body 但非中文 → 需翻譯
  //   中文 body 但無摘要 → 需摘要
  let stageBadge = "";
  if (!hasBody) {
    stageBadge = isMedia
      ? '<span class="badge stage-stt">🎙️ 待轉錄</span>'
      : '<span class="badge stage-empty">內文空</span>';
  } else if (!isZh) {
    stageBadge = '<span class="badge stage-translate">🌐 需翻譯</span>';
  } else if (!hasSummary) {
    stageBadge = '<span class="badge stage-summarize">📝 需摘要</span>';
  }
  const sttBtn = (isMedia && !hasBody && e.uid)
    ? `<button class="stt-btn" data-stt-uid="${esc(e.uid)}"
        onclick="triggerStt(this, '${esc(e.uid)}')">🎙️ 轉成文字</button>`
    : "";
  // 媒體類專用:複製 STT 逐字稿(body)到剪貼簿;只在有 body 時顯示
  const copyBtn = (isMedia && hasBody && e.uid)
    ? `<button class="copy-transcript-btn" data-uid="${esc(e.uid)}"
        title="複製逐字稿"
        onclick="copyTranscript(this, '${esc(e.uid)}')">📋</button>`
    : "";
  const isOn = e.uid && BOOKMARKED_UIDS.has(e.uid);
  const star = e.uid
    ? `<button class="bookmark-btn ${isOn ? "on" : ""}" data-uid="${esc(e.uid)}"
        title="${isOn ? "取消收藏" : "收藏"}"
        onclick="toggleBookmark(this, '${esc(e.uid)}')">★</button>`
    : "";
  // classification 與 source 同名(e.g. finance/Finance)時不重複顯示
  const showClass = e.classification &&
    e.classification.toLowerCase() !== (e.source || "").toLowerCase();
  // 破壞性動作放入次要選單，執行前確認。
  const deleteBtn = e.uid
    ? `<button class="card-delete-btn" data-uid="${esc(e.uid)}"
        title="刪除這篇內容" onclick="deleteEvent(this, '${esc(e.uid)}')">刪除這篇內容</button>`
    : "";
  // 日期由 date-group header 提供,卡片內不再重複顯示
  const leftMeta = [
    `<span class="badge src-${e.source}">${esc((SOURCE_LABELS[e.source] || e.source).replace(/^\S+ /, ""))}</span>`,
    origin ? `<span>${origin}</span>` : "",
    showClass ? `<span class="badge">${esc(e.classification)}</span>` : "",
    (e.impact_level === "Breaking" || e.impact_level === "High")
      ? `<span class="badge impact-${e.impact_level}">${e.impact_level}</span>` : "",
    e.score ? `<span>▲ ${e.score}</span>` : "",
    stageBadge,
  ].filter(Boolean).join("");
  const exports = e.uid ? `<details class="card-menu"><summary aria-label="更多文章操作" title="更多操作">⋯</summary><div class="card-menu-panel">
    <a href="/api/events/${encodeURIComponent(e.uid)}/export?format=markdown">下載 Markdown</a>
    <a href="/api/events/${encodeURIComponent(e.uid)}/export?format=json">下載 JSON</a>${deleteBtn}</div></details>` : '';
  const move = e.uid && readingCategories.length ?
    `<button class="quiet-btn event-category-move" draggable="true"
      data-event-category-uid="${esc(e.uid)}" data-event-category="${esc(e.reading_category_id || "")}"
      title="拖曳至側欄分類，或點擊選擇" onclick="chooseEventCategory(this)">移動分類</button>` : "";
  const rightActions = [sttBtn, copyBtn, star, move, exports].filter(Boolean).join('');
  const tags = (e.tags || []).length
    ? `<div class="card-tags">${e.tags.map(t => "#" + esc(t)).join(" ")}</div>` : "";
  let summary = e.ai_summary
    ? `<div class="card-summary">${esc(e.ai_summary)}</div>`
    : e.body ? `<div class="card-summary card-body-preview">${esc(e.body.slice(0, 300))}…</div>` : "";
  if (e.ai_summary && e.ai_summary.length > 420) {
    summary = `<div class="card-summary">${esc(e.ai_summary.slice(0, 260))}…</div><details class="summary-expand"><summary>閱讀完整摘要</summary><div class="card-summary">${esc(e.ai_summary)}</div></details>`;
  }
  const reading = readingStates[e.uid] || {};
  return `<div class="card" data-reading-uid="${esc(e.uid)}">
    <div class="card-meta">
      <div class="card-meta-left">${leftMeta}</div>
      ${rightActions ? `<div class="card-meta-actions">${rightActions}</div>` : ""}
    </div>
    <div class="card-title"><a href="${esc(e.url)}" target="_blank" rel="noopener noreferrer">${esc(e.title)}</a></div>
    <div class="reading-actions" style="display:flex;gap:8px;flex-wrap:wrap;margin:10px 0"><button data-reading-action="read" ${readingReady?'':'disabled'} aria-pressed="${!!reading.read}">${reading.read?'已讀 · 標為未讀':'標為已讀'}</button><button data-reading-action="later" ${readingReady?'':'disabled'} aria-pressed="${!!reading.later}">${reading.later?'已加入稍後閱讀':'稍後閱讀'}</button><button data-reading-action="hidden" ${readingReady?'':'disabled'}>${reading.hidden?'取消隱藏':'隱藏內容'}</button></div>
    ${summary}${tags}
    ${(e.processing || {}).stt?.job_id && sttWorkspaceUrl(e.processing.stt.job_id) ? '<a class="transcript-link" href="' + esc(sttWorkspaceUrl(e.processing.stt.job_id)) + '">開啟對應逐字稿 ↗</a>' : ''}
    ${processingDetailsHtml(e)}
  </div>`;
}

async function deleteEvent(btn, uid) {
  if (!window.confirm('確定刪除這篇內容？對應的收藏也會一併移除，無法復原。')) return;
  btn.disabled = true;
  try {
    const res = await fetch("/api/events/" + encodeURIComponent(uid) + "?remove_bookmark=true",
      { method: "DELETE" });
    if (!res.ok) { btn.disabled = false; showToast('刪除失敗，請稍後再試'); return; }
    // 移除整張卡 + 從 currentFeedData 拿掉,避免下次 render 又出現
    const card = btn.closest(".card");
    if (card) card.remove();
    if (currentFeedData && currentFeedData.groups) {
      currentFeedData.groups.forEach(g => {
        g.events = (g.events || []).filter(ev => ev.uid !== uid);
      });
    }
    // 後端會連同 bookmarks 一起刪,前端同步狀態(★ 亮著的卡會被一起拿掉)
    BOOKMARKED_UIDS.delete(uid);
    renderFeedView();
    showToast('已刪除內容');
  } catch {
    btn.disabled = false;
    showToast('連線失敗，請稍後再試');
  }
}

async function copyTranscript(btn, uid) {
  // 從目前 feed 資料找出該事件 — 與 toggleBookmark 同套作法
  const allEvents = ((currentFeedData && currentFeedData.groups) || [])
    .flatMap(g => g.events);
  const event = allEvents.find(e => e.uid === uid);
  if (!event || !event.body) return;
  try {
    await navigator.clipboard.writeText(event.body);
    btn.classList.add("ok");
    btn.textContent = "✓";
    setTimeout(() => {
      btn.classList.remove("ok");
      btn.textContent = "📋";
    }, 1500);
  } catch {
    // navigator.clipboard 不可用(非 https 或舊瀏覽器),fallback 用 textarea
    const ta = document.createElement("textarea");
    ta.value = event.body;
    ta.style.position = "fixed"; ta.style.opacity = "0";
    document.body.appendChild(ta);
    ta.select();
    try { document.execCommand("copy"); } catch {}
    document.body.removeChild(ta);
  }
}
