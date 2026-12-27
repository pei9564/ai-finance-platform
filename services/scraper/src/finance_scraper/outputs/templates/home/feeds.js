
async function initDaily() {
  try {
    const [res, categories] = await Promise.all([
      fetch("/api/feeds?" + Date.now()),
      fetch("/api/reading-categories", { cache: "no-store" }).catch(() => null),
    ]);
    if (!res.ok) throw new Error('load failed');
    const data = await res.json();
    FEEDS = data.feeds || [];
    if (categories?.ok) readingCategories = (await categories.json()).categories;
    if (currentFeed.category_id && !readingCategories.some(c => c.id === currentFeed.category_id)) {
      currentFeed = { source: null, feed_name: null, category_id: null };
    }
    renderFeedSidebar();
    // 預設選 currentFeed(初值是「全部」);polling 重跑後重入會保留當前選取
    await selectFeed(currentFeed.source, currentFeed.feed_name, currentFeed.category_id);
  } catch {
    document.getElementById('feed-content').setAttribute('aria-busy', 'false');
    document.getElementById('feed-content').innerHTML = richEmptyHtml({icon:'↻', title:'暫時無法載入內容', sub:'請確認服務連線後重試。', cta:{label:'重新載入',onclick:'initDaily()'}});
  }
}

function feedKey(source, feed_name) {
  // sidebar dataset key — 用來標 active
  return (source || "all") + "|" + (feed_name || "");
}

function feedDisplayLabel(source, feed_name) {
  if (source === null) return "今天，值得關注的事。";
  // 直接連結到特定 feed(legacy / 書籤)— 加上 feed_name
  if (feed_name) {
    return (SOURCE_LABELS[source] || source) + " · " + feed_name;
  }
  // sidebar source-level 點擊:顯示「category · source」
  const cat = SOURCE_CATEGORY[source];
  const sourceLabel = SOURCE_ROW_LABEL[source] || SOURCE_LABELS[source] || source;
  return cat ? cat + " · " + sourceLabel : sourceLabel;
}

// 統一資料流:看 stt/translate/summarize 各段卡多少。顏色 = 最重的那段
//   red    需 STT(主因)
//   yellow 需翻譯(主因)
//   blue   需摘要(主因)
//   green  全部完成
function feedHealth(f) {
  const count = f.count || 0;
  const stt = f.missing_body || 0;
  const tr  = f.needs_translate || 0;
  const su  = f.needs_summary || 0;
  if (!count) return { cls: "ok", title: "尚無資料" };
  if (stt === 0 && tr === 0 && su === 0) return { cls: "ok", title: "全部完成" };
  const parts = [];
  if (stt > 0) parts.push("STT " + stt);
  if (tr > 0)  parts.push("翻譯 " + tr);
  if (su > 0)  parts.push("摘要 " + su);
  const title = "卡關:" + parts.join(" / ") + " (共 " + count + ")";
  // 優先序:STT > 翻譯 > 摘要 — 越前面越紅,因為越後段才會卡
  if (stt >= tr && stt >= su && stt > 0) return { cls: "bad", title };
  if (tr >= su && tr > 0) return { cls: "warn", title };
  return { cls: "info", title };
}

function renderFeedSidebar() {
  const list = document.getElementById("feed-list");
  list.innerHTML = "";

  // 全部
  const allRow = document.createElement("button");
  allRow.className = "feed-row active";
  allRow.dataset.key = feedKey(null, null);
  const totals = FEEDS.reduce((acc, f) => ({
    count: acc.count + (f.count || 0),
    missing_body: acc.missing_body + (f.missing_body || 0),
    needs_translate: acc.needs_translate + (f.needs_translate || 0),
    needs_summary: acc.needs_summary + (f.needs_summary || 0),
  }), { count: 0, missing_body: 0, needs_translate: 0, needs_summary: 0 });
  const allH = feedHealth(totals);
  allRow.title = allH.title;
  allRow.innerHTML =
    '<span class="feed-dot ' + allH.cls + '"></span>' +
    '<span class="feed-name">▤ 所有內容</span>' +
    '<span class="feed-count">' + totals.count + '</span>';
  allRow.onclick = () => selectFeed(null, null);
  list.appendChild(allRow);
  if (readingCategories.length) {
    const heading = document.createElement("div");
    heading.className = "feed-source-label";
    heading.textContent = "閱讀分類";
    list.appendChild(heading);
    for (const root of readingCategories.filter(c => !c.parent_id)) {
      for (const category of [root, ...readingCategories.filter(c => c.parent_id === root.id)]) {
        const row = document.createElement("button");
        row.className = "feed-row" + (category.parent_id ? " reading-category-child" : "");
        row.dataset.key = "category|" + category.id;
        row.textContent = category.name;
        row.onclick = () => selectFeed(null, null, category.id);
        row.ondragover = event => {
          if (!draggedEvent) return;
          event.preventDefault();
          event.dataTransfer.dropEffect = "move";
          row.classList.add("category-drop");
        };
        row.ondragleave = () => row.classList.remove("category-drop");
        row.ondrop = async event => {
          event.preventDefault();
          row.classList.remove("category-drop");
          const uid = event.dataTransfer.getData("application/x-reading-event");
          if (!uid || uid !== draggedEvent) return;
          try {
            await moveEventCategory(uid, category.id);
            await selectFeed(null, null, category.id);
          } catch (error) { window.alert(error.message); }
        };
        list.appendChild(row);
      }
    }
  }

  // 依 category 分群,組內再依 source 收斂(同 source 多 feeds 合併為一行)
  const groups = new Map();  // cat -> Map<source, [feeds]>
  for (const f of FEEDS) {
    const cat = SOURCE_CATEGORY[f.source] || f.source;
    if (!groups.has(cat)) groups.set(cat, new Map());
    const bySource = groups.get(cat);
    if (!bySource.has(f.source)) bySource.set(f.source, []);
    bySource.get(f.source).push(f);
  }
  for (const [cat, bySource] of groups) {
    const label = document.createElement("div");
    label.className = "feed-source-label";
    const firstSource = bySource.keys().next().value;
    const infoKey = infoKeyForSource(firstSource);
    label.innerHTML = '<span>' + escapeHtml(cat) + '</span>' +
      '<button class="feed-source-info" data-info-key="' + infoKey +
      '" onclick="toggleSourceInfo(event, this)" title="處理鏈與 fallback 說明">ⓘ</button>';
    list.appendChild(label);
    for (const [source, feeds] of bySource) {
      // aggregate counts + health 跨 feeds
      const agg = feeds.reduce((acc, f) => ({
        count: acc.count + (f.count || 0),
        missing_body: acc.missing_body + (f.missing_body || 0),
        needs_translate: acc.needs_translate + (f.needs_translate || 0),
        needs_summary: acc.needs_summary + (f.needs_summary || 0),
      }), { count: 0, missing_body: 0, needs_translate: 0, needs_summary: 0 });
      const row = document.createElement("button");
      row.className = "feed-row";
      row.dataset.key = feedKey(source, null);
      const name = SOURCE_ROW_LABEL[source] || source;
      const h = feedHealth(agg);
      row.title = h.title;
      row.innerHTML =
        '<span class="feed-dot ' + h.cls + '"></span>' +
        '<span class="feed-name">' + escapeHtml(name) + '</span>' +
        '<span class="feed-count">' + agg.count + '</span>';
      row.onclick = () => selectFeed(source, null);
      list.appendChild(row);
    }
  }
}

function escapeHtml(s) {
  return (s || "").replace(/[&<>"]/g, c =>
    ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;" }[c]));
}

async function selectFeed(source, feed_name, category_id = null) {
  const request = ++feedRequest;
  document.getElementById('feed-content').setAttribute('aria-busy', 'true');
  currentFeed = { source, feed_name, category_id };
  document.querySelectorAll(".feed-row").forEach(x =>
    x.classList.toggle("active", x.dataset.key === (category_id ? "category|" + category_id : feedKey(source, feed_name))));

  const params = new URLSearchParams();
  if (category_id) params.set("category_id", category_id);
  if (source !== null) params.set("source", source);
  if (feed_name !== null) params.set("feed_name", feed_name);
  const linkedEvent = new URL(location.href).searchParams.get("event");
  if (source === null && feed_name === null && !category_id && linkedEvent) params.set("event_uid", linkedEvent);
  params.set("_", Date.now());
  try {
    const res = await fetch("/api/feeds/events?" + params.toString());
    if (!res.ok) throw new Error('load failed');
    const data = await res.json();
    if (request !== feedRequest) return;
    currentFeedData = data;
    renderFeedView();
  } catch {
    if (request !== feedRequest) return;
    document.getElementById('feed-content').innerHTML = richEmptyHtml({icon:'↻',title:'暫時無法載入內容',sub:'請確認服務連線，稍後重新整理。',cta:{label:'重新載入',onclick:'initDaily()'}});
  } finally {
    if (request === feedRequest) document.getElementById('feed-content').setAttribute('aria-busy', 'false');
  }
}

function renderFeedView() {
  saveReadingView();
  const header = document.getElementById("feed-header");
  const content = document.getElementById("feed-content");
  if (!currentFeedData) { content.innerHTML = ""; return; }
  const allGroups = currentFeedData.groups || [];
  const events = allGroups.flatMap(g => g.events);
  const total = events.length;
  const ready = events.filter(e => (e.ai_summary || '').trim()).length;
  const category = readingCategories.find(c => c.id === currentFeedData.category_id);
  const title = category ? readingCategoryLabel(category) :
    feedDisplayLabel(currentFeedData.source, currentFeedData.feed_name);
  header.innerHTML = '<p class="eyebrow">YOUR READING SPACE</p><h2>' + escapeHtml(title) + '</h2>' +
    '<p class="sub">把財經、科技與研究，整理成一份專屬於你的閱讀清單。</p>' +
    '<div class="overview">' + [[total,'已蒐集內容','▤'],[total-ready,'等待處理','◷'],[ready,'可以開始閱讀','✓']].map(([n,label,icon]) =>
      '<div class="overview-item"><span class="stat-icon" aria-hidden="true">'+icon+'</span><div><div class="stat-label">'+label+'</div><div class="stat-value">'+n+'<span style="font-size:11px;font-weight:400;color:var(--muted);margin-left:6px">篇</span></div></div></div>').join('') + '</div>';
  const query = searchQuery.trim().toLocaleLowerCase();
  const groups = allGroups.map(g => ({...g, events:g.events.filter(e => {
    const hasSummary = !!(e.ai_summary || '').trim();
    const matches = !query || [e.title,e.url,e.feed_name,e.body,e.ai_summary,SOURCE_LABELS[e.source]].some(v => (v||'').toLocaleLowerCase().includes(query));
    const linked = new URL(location.href).searchParams.get('event');
    if (linked === e.uid) return true;
    const state=readingStates[e.uid]||{};
    const readingMatch=readingFilter==='hidden'?state.hidden:!state.hidden&&(readingFilter==='all'||(readingFilter==='unread'?!state.read:readingFilter==='read'?state.read:state.later));
    return readingMatch && matches && (contentFilter === 'all' || (contentFilter === 'ready' ? hasSummary : !hasSummary));
  })})).filter(g => g.events.length);
  const visible = groups.reduce((sum,g) => sum + g.events.length, 0);
  document.getElementById('result-caption').textContent = total ?
    '顯示 ' + visible + ' / ' + total + ' 篇內容 · 依發佈日期排列' +
    ((query || contentFilter !== 'all' || readingFilter !== 'all') ? ' · 清除篩選後可使用當日批次處理' : '') : '你的閱讀清單，從這裡開始';
  if (!total) {
    content.innerHTML = richEmptyHtml({icon:'▤',title:'建立你的第一份資訊日報',
      sub:'將關注的新聞、影片與研究集中在這裡。先蒐集今天的內容，再選擇想深入閱讀的文章。',
      cta:{label:'＋ 蒐集今天的內容',onclick:'runToday()'}});
    content.querySelector('.empty-cta-btn').classList.add('run-today-btn');
    content.querySelector('.empty-rich').insertAdjacentHTML('beforeend', '<div class="welcome-steps">' +
      [['01','蒐集關注的來源','一次整理財經、科技新聞與影音內容。'],['02','把內容變得好讀','影片轉文字，外文翻譯，再整理成摘要。'],['03','留下重要的觀點','收藏值得回看的文章，或匯出留存。']].map(([n,t,d]) =>
        '<div class="welcome-step"><span>'+n+'</span><h3>'+t+'</h3><p>'+d+'</p></div>').join('') + '</div>');
    return;
  }
  if (!groups.length) {
    content.innerHTML = richEmptyHtml({icon:'⌕',title:'沒有符合條件的內容',sub:'試試其他關鍵字，或清除篩選查看全部內容。',cta:{label:'清除篩選',onclick:'clearContentFilters()'}});
    return;
  }
  content.innerHTML = groups.map((g,i) => dateGroupHtml(g,i===0 || !!query || contentFilter !== 'all' || readingFilter !== 'all')).join('');
  // event delegation:翻譯/摘要兩種 stage 鈕共用同一 handler,從 data-stage 區分
  content.onclick = (e) => {
    const btn = e.target.closest(".stage-btn[data-stage]");
    if (!btn) return;
    e.preventDefault();
    e.stopPropagation();
    triggerStage(
      btn.dataset.stage,
      btn.dataset.date,
      currentFeedData.source,
      currentFeedData.feed_name,
      currentFeedData.category_id,
    );
  };
}

function dateGroupHtml(g, isFirst) {
  // 統一資料流:每個 date-group 上兩個 stage 鈕。
  //   翻譯(黃):body 有但 body_lang ≠ 'zh' 的數量(g.needs_translate)
  //   摘要(藍):body_lang='zh' 但無 ai_summary 的數量(g.needs_summary)
  // 都是 0 就 hidden。全部視圖(source=null)也顯示:點下去 = 那一天、所有來源
  // 一起翻譯/摘要(後端 by-day 已序列+節流,避免一次塞爆 LLM)。範圍仍限單日。
  const scoped = currentFeedData && g.events.length > 0 && !searchQuery.trim() && contentFilter === 'all' && readingFilter === 'all' && !Object.values(readingStates).some(s=>s.hidden);
  const nT = g.needs_translate || 0;
  const nS = g.needs_summary || 0;
  const btns = scoped
    ? '<button class="stage-btn translate" data-stage="translate" data-date="' + g.date + '"'
        + (nT > 0 ? '' : ' hidden')
        + ' title="把 ' + nT + ' 篇外文內容翻成中文">🌐 翻譯 ' + nT + '</button>'
      + '<button class="stage-btn summarize" data-stage="summarize" data-date="' + g.date + '"'
        + (nS > 0 ? '' : ' hidden')
        + ' title="對 ' + nS + ' 篇中文內容產生摘要">📝 摘要 ' + nS + '</button>'
    : '';
  const cards = g.events.map(cardHtml).join("");
  return '<details class="date-group"' + (isFirst ? ' open' : '') + '>'
    + '<summary>'
    +   '<span class="date-text">📅 ' + g.date + '</span>'
    +   '<span class="date-count">' + g.events.length + ' 筆</span>'
    +   btns
    + '</summary>'
    + '<div class="cards">' + cards + '</div>'
    + '</details>';
}

async function reloadCurrentFeed() {
  if (!currentFeedData) return;
  await selectFeed(currentFeedData.source, currentFeedData.feed_name, currentFeedData.category_id);
}
