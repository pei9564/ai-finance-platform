
// ── LLM health check ──────────────────────────────────────────────────────
async function testLlm() {
  const btn = document.getElementById("llm-test-btn");
  const detail = document.getElementById("llm-test-detail");
  btn.disabled = true;
  btn.className = "llm-test-btn";
  btn.textContent = "🔌 測試中…";
  detail.textContent = "";
  try {
    const res = await fetch("/api/llm-health?" + Date.now());
    const j = await res.json();
    if (j.ok) {
      btn.classList.add("ok");
      btn.textContent = "✓ AI 連線正常";
    } else {
      btn.classList.add("fail");
      btn.textContent = "AI 暫時無法使用";
    }
    detail.textContent = j.base_url + "  / " + j.model;
  } catch (e) {
    btn.classList.add("fail");
    btn.textContent = "❌ 無法呼叫 API";
    detail.textContent = String(e);
  }
  btn.disabled = false;
}

// ── daily run / retry ─────────────────────────────────────────────────────
async function runToday() {
  updateStatusBar({ running: true, mode: "full" });
  try {
    const res = await fetch("/api/run", { method: "POST" });
    const j = await res.json();
    if (!res.ok) { updateStatusBar({ running: false, error: j.detail || j.error || "執行失敗" }); return; }
    startPolling();
  } catch {
    updateStatusBar({ running: false, error: "無法連線" });
  }
}

async function triggerStage(stage, date, source, feed_name, categoryId) {
  // stage = "translate" | "summarize" — 對應 /api/translate-day | /api/summarize-day
  const params = new URLSearchParams({ date });
  if (categoryId) params.set("category_id", categoryId);
  if (source) params.set("source", source);
  if (feed_name !== null && feed_name !== undefined) params.set("feed_name", feed_name);
  const scope = (categoryId ? "閱讀分類" : source || "all") + (feed_name ? "/" + feed_name : "");
  updateStatusBar({ running: true, date, mode: stage + ":" + scope });
  try {
    const res = await fetch("/api/" + stage + "-day?" + params.toString(),
      { method: "POST" });
    const j = await res.json();
    if (!res.ok) { updateStatusBar({ running: false, error: j.detail || j.error || (stage + " 失敗") }); return; }
    startPolling();
  } catch {
    updateStatusBar({ running: false, error: "無法連線" });
  }
}

// ── per-event STT (media 手動觸發) ────────────────────────────────────────
async function triggerStt(btn, uid) {
  btn.disabled = true;
  btn.textContent = "🎙️ 提交轉錄中…";
  try {
    const res = await fetch("/api/transcribe-event?uid=" + encodeURIComponent(uid),
      { method: "POST" });
    const j = await res.json().catch(() => ({}));
    if (!res.ok) {
      btn.textContent = "❌ " + (j.detail || "提交失敗");
      setTimeout(() => { btn.disabled = false; btn.textContent = "🎙️ 轉成文字"; }, 5000);
      return;
    }
    btn.textContent = "🎙️ 轉錄中…(可能數分鐘)";
    pollSttStatus(btn, uid);
  } catch {
    btn.textContent = "❌ 連線失敗";
    setTimeout(() => { btn.disabled = false; btn.textContent = "🎙️ 轉成文字"; }, 5000);
  }
}

function pollSttStatus(btn, uid) {
  const timer = setInterval(async () => {
    // 按鈕已被重繪移除就停止輪詢
    if (!document.body.contains(btn)) { clearInterval(timer); return; }
    try {
      const r = await fetch("/api/transcribe-event/status?uid=" + encodeURIComponent(uid));
      const s = await r.json();
      const stages = {queued:'排隊中',starting:'準備中',downloading:'下載中',validating:'驗證中',transcribing:'轉錄中',saving:'儲存中',resuming:'恢復查詢中'};
      if (s.status === 'running') btn.textContent = '🎙️ ' + (stages[s.stage] || '轉錄中') + (s.progress == null ? '…' : ' ' + s.progress + '%');
      btn.title = s.job_id ? '轉錄工作 ' + s.job_id : '';
      if (s.status === "done") {
        clearInterval(timer);
        btn.textContent = "✅ 已轉錄 (" + (s.length || 0) + " 字)";
        // 重抓當前 feed 讓卡片更新(body 出現 → STT 按鈕消失)
        if (currentFeed) selectFeed(currentFeed.source, currentFeed.feed_name, currentFeed.category_id);
      } else if (s.status === "error") {
        clearInterval(timer);
        btn.textContent = "❌ " + (s.error || "失敗");
        btn.title = (s.retry_hint || "請檢查服務後重試") + (s.job_id ? " · 工作 " + s.job_id : "");
        setTimeout(() => { btn.disabled = false; btn.textContent = "🎙️ 轉成文字"; }, 6000);
      }
    } catch {}
  }, 2000);
}

// ── daily status polling ──────────────────────────────────────────────────
async function runMonthly() {
  updateMonthlyStatus({ running: true });
  try {
    const res = await fetch("/api/run-monthly", { method: "POST" });
    const j = await res.json();
    if (!res.ok) { updateMonthlyStatus({ running: false, error: j.error || "失敗" }); return; }
    startMonthlyPolling();
  } catch {
    updateMonthlyStatus({ running: false, error: "無法連線" });
  }
}

// ── daily status polling ──────────────────────────────────────────────────
async function pollStatus() {
  try {
    const res = await fetch("/api/status");
    if (!res.ok) return;
    const s = await res.json();
    updateStatusBar(s);
    if (s.running) startPolling();
  } catch {}
}

function startPolling() {
  if (pollTimer) return;
  pollTimer = setInterval(async () => {
    try {
      const s = await (await fetch("/api/status")).json();
      updateStatusBar(s);
      if (!s.running) {
        stopPolling();
        // 重新拉 sidebar(數字更新)與當前 feed
        await initDaily();
      }
    } catch { stopPolling(); }
  }, 2000);
}

function stopPolling() {
  if (pollTimer) { clearInterval(pollTimer); pollTimer = null; }
}

function updateStatusBar(s) {
  const el = document.getElementById("pipeline-status");
  const panel = document.getElementById("pipeline-progress");
  const btns = document.querySelectorAll(".stage-btn, .run-today-btn");
  if (s.running) {
    let label = "蒐集中";
    if (s.mode && s.mode.startsWith("translate:")) label = `翻譯 ${s.mode.split(":")[1]}`;
    else if (s.mode && s.mode.startsWith("summarize:")) label = `摘要 ${s.mode.split(":")[1]}`;
    document.getElementById("run-today-btn").textContent = "處理中…";
    el.className = "running"; el.textContent = `⚡ ${label} ${s.date || ""}`;
    btns.forEach(b => b.disabled = true);
    renderProgressPanel(s);
  } else {
    if (s.error) { el.className = "error"; el.textContent = `❌ ${s.error}`; }
    else { el.className = ""; el.textContent = ""; }
    document.getElementById("run-today-btn").textContent = "＋ 蒐集今天";
    btns.forEach(b => b.disabled = false);
    // 不在跑時收起並清空
    panel.hidden = true;
    panel.innerHTML = "";
  }
}

let progressPanelOpen = false;
function toggleProgressPanel() {
  const panel = document.getElementById("pipeline-progress");
  const el = document.getElementById("pipeline-status");
  if (el.className !== "running") return;  // 沒在跑就不展開
  progressPanelOpen = !progressPanelOpen;
  panel.hidden = !progressPanelOpen;
}

function renderProgressPanel(s) {
  const panel = document.getElementById("pipeline-progress");
  const p = s.progress;
  if (!p) {
    panel.innerHTML = '<div class="row"><span class="key">尚未取得進度…</span></div>';
    return;
  }
  // retry 模式:有 total/done/updated/failed/current
  // pipeline 模式:有 kind="pipeline" + phase + sources_done/current_source/processed
  let html = "";
  if (p.kind === "pipeline") {
    const phaseLabel = {
      collect: "🌐 收集中", filter: "🔍 過濾", classify: "🏷️ 分類",
      process: "✍️ 處理(摘要/翻譯)", summarize: "📋 日報", output: "📤 輸出",
      done: "✅ 完成",
    }[p.phase] || p.phase;
    html += '<div class="row"><span class="key">階段</span>'
      + '<span class="val">' + escapeHtml(phaseLabel) + '</span></div>';
    if (p.current_source) {
      html += '<div class="row"><span class="key">目前</span>'
        + '<span class="val">' + escapeHtml(p.current_source) + '</span></div>';
    }
    if (p.total_raw != null) {
      html += '<div class="row"><span class="key">原始事件</span>'
        + '<span class="val">' + p.total_raw + '</span></div>';
    }
    if (p.processed != null && p.total_classified != null) {
      const pct = p.total_classified ? Math.round(p.processed * 100 / p.total_classified) : 0;
      html += '<div class="row"><span class="key">處理</span>'
        + '<span class="val">' + p.processed + ' / ' + p.total_classified + '</span></div>';
      html += '<div class="bar"><div style="width:' + pct + '%"></div></div>';
    }
    const sd = p.sources_done || {};
    const keys = Object.keys(sd);
    if (keys.length) {
      html += '<div class="key" style="margin-top:6px">已收集</div>';
      for (const k of keys) {
        const v = sd[k];
        const isErr = typeof v === "string" && v.startsWith("error");
        html += '<div class="src-row' + (isErr ? ' error' : '') + '">'
          + '<span class="src-name">' + escapeHtml(k) + '</span>'
          + '<span>' + (isErr ? "失敗" : v + " 筆") + '</span></div>';
      }
    }
  } else if (p.total != null) {
    // retry
    const pct = p.total ? Math.round(p.done * 100 / p.total) : 0;
    html += '<div class="row"><span class="key">進度</span>'
      + '<span class="val">' + (p.done || 0) + ' / ' + p.total + '</span></div>';
    html += '<div class="bar"><div style="width:' + pct + '%"></div></div>';
    html += '<div class="row"><span class="key">成功 / 失敗</span>'
      + '<span class="val">' + (p.updated || 0) + ' / ' + (p.failed || 0) + '</span></div>';
    if (p.current) {
      html += '<div class="row"><span class="key">當前</span>'
        + '<span class="val" title="' + escapeHtml(p.current) + '">'
        + escapeHtml(p.current) + '</span></div>';
    }
  } else {
    html = '<div class="row"><span class="key">尚未取得進度…</span></div>';
  }
  panel.innerHTML = html;
}

// ── shared utils ──────────────────────────────────────────────────────────
async function pollMonthlyStatus() {
  try {
    const res = await fetch("/api/monthly-status");
    if (!res.ok) return;
    const s = await res.json();
    updateMonthlyStatus(s);
    if (s.running) startMonthlyPolling();
  } catch {}
}

function startMonthlyPolling() {
  if (monthlyPollTimer) return;
  monthlyPollTimer = setInterval(async () => {
    try {
      const s = await (await fetch("/api/monthly-status")).json();
      updateMonthlyStatus(s);
      if (!s.running) {
        stopMonthlyPolling();
        // 收集完成 — 重新拉 collections manifest 並回到 trending-repos
        await initCollections();
      }
    } catch { stopMonthlyPolling(); }
  }, 3000);
}

function stopMonthlyPolling() {
  if (monthlyPollTimer) { clearInterval(monthlyPollTimer); monthlyPollTimer = null; }
}

function updateMonthlyStatus(s) {
  const el = document.getElementById("collection-status");
  const btn = document.getElementById("run-monthly-btn");
  if (s.running) {
    el.className = "running"; el.textContent = `⚡ 收集中 ${s.month || ""}...`;
    if (btn) btn.disabled = true;
  } else if (s.error) {
    el.className = "error"; el.textContent = `❌ 失敗：${s.error}`;
    if (btn) btn.disabled = false;
  } else {
    el.className = ""; el.textContent = "";
    if (btn) btn.disabled = false;
  }
}
