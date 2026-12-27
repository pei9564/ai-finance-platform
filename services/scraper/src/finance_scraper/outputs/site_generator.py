"""靜態網頁模板 + 來源 label — 由 server 動態渲染回應。

只保留 HTML template 與 SOURCE_LABELS；資料（日期清單、manifest、events）
皆由 server 直接查 PG 後組合，不再有靜態檔案生成。
"""
from __future__ import annotations

import os
from html import escape

# 前端 fetch 每日 JSON 用的 URL 前綴；server 對應路徑 /output/weekly/<date>.json
DATA_URL_PREFIX = "/output/weekly/"

# 單一事實來源 — 新增 SourceType 時只需在這裡補一筆 label，tab 與徽章
# 顏色（CSS 端）也會自動套用。
SOURCE_LABELS: dict[str, str] = {
    "release": "📦 GitHub Release",
    "news": "📰 新聞",
    "paper": "📄 論文",
    "finance": "💰 財經",
    "youtube_tech": "📺 YT 科技",
    "youtube_fin": "📺 YT 財經",
    "podcast_tech": "🎙️ Podcast 科技",
    "podcast_fin": "🎙️ Podcast 財經",
}


def build_html() -> str:
    """以 DATA_URL_PREFIX 注入頁面 — 前端據此 fetch 日報 JSON 與 manifest。"""
    return _HTML_TEMPLATE.replace("__DATA_PREFIX__", DATA_URL_PREFIX).replace("__STT_PUBLIC_URL__", escape(os.getenv("STT_PUBLIC_URL", ""), quote=True))


_HTML_TEMPLATE = """<!DOCTYPE html>
<html lang="zh-Hant">
<head>
<meta charset="UTF-8">
<meta name="viewport" content="width=device-width, initial-scale=1.0">
<title>Finance Brief · 個人資訊工作台</title>
<style>
  :root { --bg:#f5f7f5; --surface:#fff; --ink:#20352d; --muted:#66786f; --line:#e0e7e1; --green:#22694f; --soft:#eaf3ed; --amber:#906419; }
  * { box-sizing:border-box; margin:0; padding:0; }
  body { font-family:Inter,-apple-system,"Segoe UI","Noto Sans TC","Noto Sans CJK TC",sans-serif; background:var(--bg); color:var(--ink); display:flex; min-height:100vh; font-size:14px; line-height:1.6; }
  button,input { font:inherit; }
  button,a,input,summary { -webkit-tap-highlight-color:transparent; }
  button,summary { cursor:pointer; }
  button:disabled { opacity:.5; cursor:wait; }
  button:focus-visible,a:focus-visible,summary:focus-visible,input:focus-visible { outline:3px solid #79ac92; outline-offset:3px; }
  a { color:var(--green); text-decoration:none; }
  a:hover { text-decoration:underline; }
  [hidden] { display:none!important; }
  .skip-link { position:fixed; top:-80px; left:20px; z-index:300; padding:12px; background:white; }
  .skip-link:focus { top:12px; }
  #sidebar { width:244px; flex-shrink:0; height:100dvh; position:sticky; top:0; display:flex; flex-direction:column; background:#edf2ee; border-right:1px solid var(--line); }
  .brand { display:flex; align-items:center; gap:12px; padding:30px 22px 26px; }
  .brand-mark { flex-shrink:0; display:grid; place-items:center; width:36px; height:36px; border-radius:11px; background:var(--green); color:white; font-size:23px; }
  .brand h1 { font-size:17px; line-height:1.3; letter-spacing:-.4px; }
  .brand p { color:var(--muted); font-size:9px; letter-spacing:.9px; margin-top:3px; white-space:nowrap; }
  #sidebar-scroll { flex:1; overflow-y:auto; padding:0 12px 20px; }
  .nav-label,.feed-source-label,.collection-section-label { color:var(--muted); font-size:11px; font-weight:650; letter-spacing:1.2px; padding:22px 14px 8px; display:flex; gap:6px; align-items:center; }
  .nav-label { padding-top:4px; }
  .feed-row,.month-row,.bookmarks-toggle-btn { width:100%; border:0; background:transparent; text-align:left; padding:11px 13px; border-radius:9px; color:#496054; display:flex; align-items:center; gap:10px; margin-bottom:4px; font-size:13px; }
  .feed-row:hover,.month-row:hover,.bookmarks-toggle-btn:hover { background:#e2ebe4; }
  .feed-row.active,.month-row.active,.bookmarks-toggle-btn.active { color:#1d6247; background:#dcebe0; font-weight:650; }
  .feed-name { flex:1; white-space:nowrap; overflow:hidden; text-overflow:ellipsis; }
  .feed-count { font-size:11px; border-radius:5px; min-width:24px; text-align:center; background:#ffffff80; padding:1px 5px; }
  .feed-dot { width:6px; height:6px; border-radius:50%; flex-shrink:0; background:#a0b4a7; }
  .feed-dot.ok { background:#43876a; }.feed-dot.warn { background:#ba8a30; }.feed-dot.bad { background:#bd765d; }.feed-dot.info { background:#6c8fa9; }
  #sidebar-footer { padding:18px 22px; border-top:1px solid var(--line); color:var(--muted); font-size:12px; }
  #sidebar-footer details>summary { list-style:none; padding:5px 0; }
  #sidebar-footer details>summary::after { content:'＋'; float:right; }
  #sidebar-footer details[open]>summary::after { content:'−'; }
  .llm-test-btn { width:100%; padding:8px; margin-top:12px; border:1px solid #bccdc1; background:transparent; color:#3e6452; border-radius:7px; }
  .llm-test-btn.ok { color:#22694f; }.llm-test-btn.fail { color:#a1433a; }
  #llm-test-detail { overflow-wrap:anywhere; font-size:11px; padding-top:5px; }
  .sidebar-note { font-size:11px; color:#76867c; margin-top:12px; }
  #main { flex:1; min-width:0; width:100%; max-width:1280px; margin:0 auto; padding:0 48px 64px; }
  .workspace-bar { height:92px; display:flex; align-items:center; justify-content:space-between; gap:20px; border-bottom:1px solid var(--line); margin-bottom:36px; }
  .workspace-date { color:var(--muted); font-size:12px; }
  .workspace-title { font-size:13px; font-weight:600; margin-bottom:2px; }
  .workspace-actions { display:flex; align-items:center; gap:10px; }
  .run-today-btn,.empty-cta-btn { color:white; background:var(--green); border:1px solid var(--green); border-radius:9px; padding:11px 18px; font-size:13px; font-weight:600; box-shadow:0 2px 2px #153f2010; }
  .run-today-btn:hover:not(:disabled),.empty-cta-btn:hover { background:#18533d; text-decoration:none; }
  .quiet-btn { border:1px solid var(--line); color:var(--muted); background:white; border-radius:9px; padding:10px 13px; font-size:13px; }
  .quiet-btn:hover { border-color:#acbfb1; color:var(--ink); }
  .eyebrow { color:var(--green); font-size:10px; font-weight:700; letter-spacing:2px; margin-bottom:9px; }
  #feed-header h2 { font-size:30px; line-height:1.4; letter-spacing:-.9px; font-weight:700; }
  #feed-header .sub { color:var(--muted); font-size:13px; margin-top:9px; }
  .overview { display:grid; grid-template-columns:repeat(3,1fr); gap:14px; margin:28px 0; }
  .overview-item { background:white; border:1px solid var(--line); border-radius:12px; padding:18px 20px; display:flex; align-items:center; gap:15px; }
  .stat-icon { width:39px; height:39px; display:grid; place-items:center; background:#f0f4f0; border-radius:10px; color:#668273; font-size:19px; }
  .overview-item:nth-child(2) .stat-icon { background:#faf4e6; color:#ac843a; }
  .overview-item:nth-child(3) .stat-icon { background:#e9f3ed; color:#3e8060; }
  .stat-label { font-size:11px; color:var(--muted); }.stat-value { font-size:23px; font-weight:650; line-height:1.3; }
  .library-toolbar { display:flex; gap:12px; align-items:center; flex-wrap:wrap; margin:0 0 16px; }
  .search-box { flex:1; min-width:200px; background:white; border:1px solid var(--line); border-radius:9px; display:flex; align-items:center; gap:10px; padding:0 13px; color:var(--muted); }
  .search-box input { min-width:0; width:100%; padding:11px 0; background:transparent; border:0; color:var(--ink); font-size:13px; }
  .search-box input::placeholder { color:#88968d; }
  .filter-tabs { display:flex; padding:4px; border:1px solid var(--line); background:#edf1ed; border-radius:9px; gap:3px; }
  .filter-tabs button { padding:7px 12px; background:transparent; border:0; color:var(--muted); border-radius:6px; font-size:12px; white-space:nowrap; }
  .filter-tabs button[aria-pressed=true] { background:white; color:var(--green); font-weight:600; box-shadow:0 1px 4px #1a3e2010; }
  #result-caption { font-size:11px; color:var(--muted); margin:0 0 14px; }
  .date-group { margin:0 0 24px; }
  .date-group>summary { list-style:none; display:flex; align-items:center; gap:9px; padding:9px 0 14px; flex-wrap:wrap; }
  .date-group>summary::-webkit-details-marker { display:none; }
  .date-group>summary::before { content:'›'; color:#7b9082; font-size:18px; display:inline-block; }
  .date-group[open]>summary::before { transform:rotate(90deg); }
  .date-text { font-size:12px; font-weight:600; }.date-count { font-size:11px; color:var(--muted); margin-right:auto; }
  .stage-btn,.stt-btn { font-size:11px; padding:6px 10px; border:1px solid #d5e1d8; background:#edf5f0; color:var(--green); border-radius:7px; }
  .stage-btn.translate,.stt-btn { color:#8b641f; background:#fbf5e8; border-color:#eddfbd; }
  .stage-btn:hover,.stt-btn:hover { filter:brightness(.97); }
  .card { background:white; border:1px solid var(--line); border-radius:12px; padding:23px 25px; margin-bottom:12px; transition:border-color .15s,box-shadow .15s; }
  #reading-filter{font:inherit;font-size:13px;padding:8px 12px;margin-left:8px;border:1px solid var(--line);border-radius:8px;background:white;color:var(--ink);max-width:100%}
  .reading-actions button{font:inherit;font-size:12px;padding:6px 10px;border:1px solid var(--line);background:white;border-radius:8px;color:var(--muted);cursor:pointer}.reading-actions button[aria-pressed="true"]{background:var(--green-soft,#eaf3ed);color:var(--green)}.reading-actions button:disabled{opacity:.5;cursor:wait}
  .card:hover { border-color:#c2d1c5; box-shadow:0 4px 18px #1d3b2610; }
  .card-meta { display:flex; align-items:center; gap:10px; margin-bottom:14px; font-size:11px; color:var(--muted); flex-wrap:wrap; }
  .card-meta-left { flex:1; display:flex; align-items:center; gap:8px; flex-wrap:wrap; min-width:0; }
  .card-meta-actions { display:flex; align-items:center; gap:6px; margin-left:auto; }
  .badge { display:inline-block; border-radius:5px; padding:3px 7px; font-size:10px; color:#637569; background:#eef2ef; }
  .badge.stage-stt,.badge.stage-translate { background:#fcf3de; color:#876124; }.badge.stage-summarize { background:#eaf1f7; color:#476d8a; }
  .badge.impact-High,.badge.impact-Breaking { color:#aa4f33; background:#fcece6; }
  .badge.src-finance,.badge.src-youtube_fin,.badge.src-podcast_fin { color:#33765c; background:#e8f3ec; }
  .badge.src-paper,.badge.src-release { color:#6e6396; background:#f0edf7; }
  .card-title { font-size:18px; font-weight:650; line-height:1.65; margin-bottom:10px; letter-spacing:-.3px; }
  .card-title a { color:var(--ink); }.card-title a:hover { color:var(--green); }
  .card-summary { font-size:14px; color:#53675b; line-height:1.95; white-space:pre-wrap; overflow-wrap:anywhere; }
  .card-body-preview { color:#77867c; }.card-tags { color:#87938b; font-size:11px; margin-top:15px; }
  .bookmark-btn,.copy-transcript-btn { border:0; background:transparent; color:#84938a; padding:8px; border-radius:7px; font-size:16px; line-height:1; min-width:32px; min-height:32px; }
  .bookmark-btn:hover,.copy-transcript-btn:hover { background:#f1f5f1; color:var(--green); }.bookmark-btn.on { color:#b48b30; background:#fcf6e9; }
  .card-menu { position:relative; }.card-menu>summary { list-style:none; font-size:18px; padding:2px 10px; border-radius:6px; color:var(--muted); }.card-menu>summary::-webkit-details-marker { display:none; }
  .card-menu[open]>summary { background:var(--soft); }
  .card-menu-panel { position:absolute; right:0; top:34px; width:185px; z-index:20; padding:6px; border:1px solid var(--line); border-radius:10px; background:white; box-shadow:0 10px 30px #253d2520; }
  .card-menu-panel a,.card-menu-panel button { display:block; width:100%; padding:10px; text-align:left; background:transparent; border:0; border-radius:5px; font-size:12px; color:var(--muted); }
  .card-menu-panel a:hover,.card-menu-panel button:hover { background:var(--bg); text-decoration:none; }
  .card-menu-panel .card-delete-btn { color:#a3493c; border-top:1px solid var(--line); border-radius:0; margin-top:5px; }
  .provenance { border-top:1px solid #edf1ec; margin-top:16px; padding-top:12px; font-size:11px; color:var(--muted); }.provenance pre { overflow-wrap:anywhere; white-space:pre-wrap; background:var(--bg); padding:12px; margin-top:8px; }
  .summary-expand>summary { margin-top:9px; font-size:12px; color:var(--green); }.summary-expand .card-summary { margin-top:10px; }
  .empty-rich { text-align:center; padding:50px 24px; color:var(--muted); background:white; border:1px solid var(--line); border-radius:16px; }
  .empty-icon { display:grid; place-items:center; background:#eef4ee; color:#45785a; height:58px; width:58px; margin:0 auto 20px; border-radius:17px; font-size:25px; }
  .empty-title { color:var(--ink); font-size:21px; font-weight:650; letter-spacing:-.4px; margin-bottom:9px; }.empty-sub { font-size:13px; line-height:1.9; max-width:410px; margin:0 auto 23px; }
  .welcome-steps { display:grid; grid-template-columns:repeat(3,1fr); gap:25px; max-width:660px; margin:36px auto 0; padding-top:25px; border-top:1px solid var(--line); text-align:left; }
  .welcome-step span { color:#89a28f; font-size:10px; font-weight:700; letter-spacing:1px; }.welcome-step h3 { font-size:13px; color:#4b6254; margin:5px 0; }.welcome-step p { font-size:11px; line-height:1.8; }
  .empty { text-align:center; padding:40px; color:var(--muted); }
  #pipeline-status { border:0; background:transparent; color:var(--muted); font-size:12px; padding:0; text-align:left; }
  #pipeline-status:empty { display:none; }#pipeline-status.running { color:var(--green); padding:10px 0; }#pipeline-status.error { color:#a4483b; padding:10px 0; }
  #pipeline-progress { background:white; padding:16px; border:1px solid var(--line); border-radius:10px; margin-bottom:20px; color:var(--muted); font-size:12px; }
  #pipeline-progress .row,#pipeline-progress .src-row { display:flex; justify-content:space-between; gap:12px; padding:2px 0; }#pipeline-progress .val { overflow-wrap:anywhere; text-align:right; }
  #pipeline-progress .bar { height:5px; background:var(--soft); border-radius:4px; overflow:hidden; margin:8px 0; }#pipeline-progress .bar>div { background:var(--green); height:100%; }
  #collection-header { display:flex; align-items:center; justify-content:space-between; gap:15px; margin-bottom:24px; flex-wrap:wrap; }#collection-header h2 { font-size:28px; }.collection-action-btn { border:1px solid var(--line); background:white; color:var(--green); padding:10px 14px; border-radius:8px; }
  .feed-source-info { border:0; background:transparent; color:#809387; font-size:13px; }.info-popover { position:fixed; max-width:320px; padding:18px; background:white; border:1px solid var(--line); border-radius:12px; box-shadow:0 5px 20px #20392b20; z-index:150; font-size:12px; color:var(--muted); }.info-title { color:var(--green); font-weight:600; margin-bottom:10px; }.info-close { float:right; border:0; background:transparent; padding:3px; }.info-row { display:flex; gap:12px; margin-top:6px; }.info-label { flex-shrink:0; }
  #toast { position:fixed; bottom:24px; left:50%; transform:translateX(-50%); background:#233e30; color:white; border-radius:10px; padding:12px 20px; z-index:220; box-shadow:0 8px 24px #20392b30; max-width:90vw; font-size:13px; }
  #mobile-topbar,#sidebar-backdrop,.drawer-close { display:none; }
  @media (min-width:1500px) { #main { padding-left:70px; padding-right:70px; } }
  @media (max-width:1100px) { #main { padding:0 28px 40px; }#sidebar { width:220px; }.overview-item { padding:16px 14px; gap:10px; }.stat-icon { width:30px; height:34px; } }
  @media (max-width:900px) {
    body { display:block; }#main { padding:0 24px 40px; }.workspace-bar { height:80px; margin-bottom:25px; }
    #mobile-topbar { display:flex; justify-content:space-between; align-items:center; padding:12px 20px; background:#edf2ee; border-bottom:1px solid var(--line); }
    .hamburger,.drawer-close { border:1px solid #c6d4c9; border-radius:7px; background:transparent; color:var(--green); padding:7px 11px; }
    #sidebar { position:fixed; top:0; left:0; z-index:100; width:285px; max-width:88vw; transform:translateX(-100%); visibility:hidden; transition:transform .2s; }#sidebar.open { transform:translateX(0); visibility:visible; }
    .drawer-close { display:block; position:absolute; right:12px; top:12px; font-size:12px; }.brand { padding-top:54px; }
    #sidebar-backdrop.show { display:block; position:fixed; inset:0; z-index:99; background:#1e362d70; backdrop-filter:blur(2px); }
  }
  @media (max-width:600px) {
    #main { padding:0 16px 32px; }.workspace-title { display:none; }.workspace-bar { gap:8px; }.workspace-actions { gap:6px; }.workspace-date { font-size:10px; }.quiet-btn { padding:9px 10px; }.run-today-btn { padding:10px 12px; font-size:12px; }
    #feed-header h2 { font-size:25px; }.overview { gap:7px; margin:23px 0; }.overview-item { display:block; padding:12px; }.stat-icon { display:none; }.stat-value { font-size:22px; margin-top:3px; }.stat-label { font-size:10px; }
    .library-toolbar { gap:10px; }.search-box { flex-basis:100%; }.filter-tabs { width:100%; }.filter-tabs button { flex:1; padding:8px; }
    .empty-rich { padding:32px 18px; }.empty-title { font-size:19px; }.empty-sub { font-size:12px; }.welcome-steps { grid-template-columns:1fr; gap:18px; margin-top:28px; padding-top:20px; }.welcome-step { display:grid; grid-template-columns:30px 1fr; column-gap:6px; }.welcome-step span { grid-row:span 2; padding-top:5px; }.welcome-step h3 { margin:0 0 3px; }
    .card { padding:18px 16px; }.card-title { font-size:16px; }.card-summary { font-size:13px; }.card-meta { gap:6px; }.card-meta-left { flex-basis:60%; }.badge { font-size:9px; }.stage-btn { padding:6px 8px; font-size:10px; }
  }
  @media (max-width:380px) { .workspace-bar { height:auto; flex-wrap:wrap; padding:15px 0; gap:10px; }.workspace-actions { width:100%; justify-content:space-between; } }
  @media (prefers-reduced-motion:reduce) { * { transition:none!important; scroll-behavior:auto!important; } }
  .reading-source-edit { display:block; margin-bottom:8px; text-decoration:none; }
  .reading-category-child { padding-left:26px; }
  .feed-row.category-drop { outline:2px dashed var(--green); outline-offset:-2px; }
  .event-category-move { cursor:grab; }
  #event-category-dialog { border:1px solid var(--line); border-radius:12px; padding:20px; max-width:min(90vw,420px); }
  #event-category-dialog::backdrop { background:rgba(0,0,0,.32); }
  #event-category-dialog select { display:block; width:100%; padding:8px; margin:8px 0 16px; }
  #event-category-dialog form { margin:0; }
</style>
</head>
<body>
<a class="skip-link" href="#main">跳到主要內容</a>
<div id="mobile-topbar">
  <span class="title">Finance Brief</span>
  <button class="hamburger" onclick="toggleSidebar()" aria-label="開啟側欄" aria-expanded="false" aria-controls="sidebar">☰</button>
</div>
<div id="sidebar-backdrop" onclick="closeMobileSidebar()"></div>
<aside id="sidebar" aria-label="來源導覽">
  <button class="drawer-close" onclick="closeMobileSidebar()" aria-label="關閉側欄">✕</button>
  <a id="sttWorkspace" data-url="__STT_PUBLIC_URL__" style="display:block;padding:12px;color:var(--green)" href="#">開啟 Voice Notes ↗</a>
  <div class="brand"><span class="brand-mark" aria-hidden="true">▤</span><div><h1>Finance Brief</h1><p>PERSONAL INTELLIGENCE</p></div></div>
  <div id="sidebar-scroll">
    <div class="nav-label">我的資訊庫</div>
    <button class="bookmarks-toggle-btn" id="bookmarks-toggle-btn" onclick="toggleBookmarksMode()">⭐ 我的收藏</button>
    <a class="bookmarks-toggle-btn" href="/tracking">今日待讀</a>
    <a class="bookmarks-toggle-btn reading-source-edit" href="/tracking/sources">閱讀來源編輯</a>
    <nav id="daily-sidebar" aria-label="資訊來源"><div id="feed-list"></div></nav>
    <div id="collections-sidebar" style="display:none">
      <div id="collection-list"></div>
      <div class="collection-section-label" id="collection-month-label">月份</div>
      <div id="collection-month-list"></div>
    </div>
  </div>
  <div id="sidebar-footer">
    <details><summary>服務與連線</summary>
      <button class="llm-test-btn" id="llm-test-btn" onclick="testLlm()">檢查 AI 連線</button>
      <div id="llm-test-detail" role="status"></div>
    </details>
    <p class="sidebar-note">蒐集、閱讀，留下值得回看的觀點。</p>
  </div>
</aside>
<main id="main" tabindex="-1">
  <header class="workspace-bar">
    <div><div class="workspace-title">個人資訊工作台</div><div id="workspace-date" class="workspace-date"></div></div>
    <div class="workspace-actions">
      <button class="quiet-btn" onclick="refreshWorkspace(this)" aria-label="重新整理內容">↻ 重新整理</button>
      <button class="run-today-btn" id="run-today-btn" onclick="runToday()">＋ 蒐集今天</button>
    </div>
  </header>
  <button id="pipeline-status" onclick="toggleProgressPanel()" aria-live="polite" aria-controls="pipeline-progress"></button>
  <div id="pipeline-progress" hidden></div>
  <section id="daily-view" aria-label="資訊日報">
    <div id="feed-header"></div>
    <div class="library-toolbar">
      <label class="search-box"><span aria-hidden="true">⌕</span><input id="feed-search" type="search" placeholder="搜尋標題、來源或內容…" aria-label="搜尋目前來源" oninput="searchQuery=this.value;renderFeedView()"></label>
      <div class="filter-tabs" role="group" aria-label="處理狀態篩選">
        <button data-filter="all" aria-pressed="true" onclick="setContentFilter('all')">全部內容</button>
        <button data-filter="pending" aria-pressed="false" onclick="setContentFilter('pending')">待處理</button>
        <button data-filter="ready" aria-pressed="false" onclick="setContentFilter('ready')">已有摘要</button>
      </div>
    </div>
    <label style="display:block;margin-bottom:14px;color:var(--muted)">閱讀篩選 <select id="reading-filter" aria-label="閱讀篩選" onchange="readingFilter=this.value;renderFeedView()"><option value="all">全部（不含隱藏）</option><option value="unread">未讀</option><option value="read">已讀</option><option value="later">稍後閱讀</option><option value="hidden">已隱藏</option></select></label>
    <p id="reading-status" role="status" style="font-size:12px;color:var(--muted)"></p><div id="result-caption" role="status"></div>
    <div id="feed-content" aria-busy="true"><div class="empty">正在載入你的資訊庫…</div></div>
  </section>
  <section id="collection-view" style="display:none" aria-label="我的收藏">
    <div id="collection-header"><div><p class="eyebrow">SAVED FOR LATER</p><h2 id="collection-title"></h2><div id="collection-subtitle" class="sub"></div></div></div>
    <div id="collection-actions"></div>
    <div id="collection-status"></div>
    <div id="collection-content"></div>
  </section>
</main>
<dialog id="event-category-dialog" aria-labelledby="event-category-title">
  <form id="event-category-form">
    <h2 id="event-category-title">移動文章</h2>
    <label>閱讀分類<select id="event-category-select"></select></label>
    <div role="alert" id="event-category-error" hidden></div>
    <button class="quiet-btn" type="button" id="event-category-cancel">取消</button>
    <button class="quiet-btn" type="submit" id="event-category-save">儲存</button>
  </form>
</dialog>
<div id="toast" role="status" hidden></div>

<script>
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
    `<span class="badge src-${e.source}">${esc((SOURCE_LABELS[e.source] || e.source).replace(/^\\S+ /, ""))}</span>`,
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
const readingKey = 'finance.reading.v1';
async function loadReadingStates() {
  try {
    const r = await fetch('/api/reading');
    if (!r.ok) throw new Error();
    readingStates = await r.json();
    readingReady = true;
    document.getElementById('reading-status').textContent = '';
  } catch {
    readingReady = false;
    document.getElementById('reading-status').textContent =
      '閱讀狀態暫時無法載入，請重新整理後再修改。';
  }
}
async function updateReading(uid, field, button) {
  if (!readingReady) return;
  const card = button?.closest('[data-reading-uid]');
  if (card) card.querySelectorAll('[data-reading-action]').forEach((b) => (b.disabled = true));
  try {
    const r = await fetch('/api/events/' + encodeURIComponent(uid) + '/reading', {
      method: 'PATCH',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ [field]: !(readingStates[uid] || {})[field] }),
      keepalive: true,
    });
    if (!r.ok) throw new Error();
    readingStates[uid] = await r.json();
    renderFeedView();
  } catch {
    showToast('閱讀狀態儲存失敗，請重試。');
    if (card) card.querySelectorAll('[data-reading-action]').forEach((b) => (b.disabled = false));
  }
}
document.getElementById('feed-content').addEventListener('click', (e) => {
  const card = e.target.closest('[data-reading-uid]');
  if (!card) return;
  const button = e.target.closest('[data-reading-action]');
  if (button) {
    e.preventDefault();
    updateReading(card.dataset.readingUid, button.dataset.readingAction, button);
  } else if (
    e.target.closest('.card-title a') &&
    !(readingStates[card.dataset.readingUid] || {}).read
  ) {
    updateReading(card.dataset.readingUid, 'read');
  }
});
function saveReadingView() {
  if (!restoredPosition) return;
  try {
    const old = JSON.parse(localStorage.getItem(readingKey) || '{}');
    localStorage.setItem(
      readingKey,
      JSON.stringify({
        ...old,
        source: currentFeed.source,
        feed: currentFeed.feed_name,
        category: currentFeed.category_id,
        query: searchQuery,
        filter: contentFilter,
        reading: readingFilter,
      }),
    );
  } catch {}
}
function restoreReadingView() {
  try {
    const state = JSON.parse(localStorage.getItem(readingKey) || '{}');
    if (!state || typeof state !== 'object') return;
    if (new URL(location.href).searchParams.has('event')) return;
    if (state.source === null || typeof state.source === 'string')
      currentFeed = {
        source: state.source,
        category_id: state.category || null,
        feed_name: typeof state.feed === 'string' ? state.feed : null,
      };
    if (typeof state.query === 'string') {
      searchQuery = state.query;
      document.getElementById('feed-search').value = searchQuery;
    }
    if (['all', 'pending', 'ready'].includes(state.filter)) contentFilter = state.filter;
    if (['all', 'unread', 'read', 'later', 'hidden'].includes(state.reading)) {
      readingFilter = state.reading;
      document.getElementById('reading-filter').value = readingFilter;
    }
    document
      .querySelectorAll('[data-filter]')
      .forEach((b) => b.setAttribute('aria-pressed', String(b.dataset.filter === contentFilter)));
  } catch {}
}
function restoreReadingPosition() {
  try {
    const state = JSON.parse(localStorage.getItem(readingKey) || '{}');
    const card = [...document.querySelectorAll('[data-reading-uid]')].find(
      (c) => c.dataset.readingUid === (new URL(location.href).searchParams.get('event') || state.uid),
    );
    if (card) {
      const group = card.closest('details');
      if (group) group.open = true;
      window.scrollTo(
        0,
        Math.max(
          0,
          window.scrollY + card.getBoundingClientRect().top - (Number(state.offset) || 0),
        ),
      );
    }
  } catch {}
  restoredPosition = true;
}
window.addEventListener(
  'scroll',
  () => {
    if (!restoredPosition) return;
    clearTimeout(readingSaveTimer);
    readingSaveTimer = setTimeout(() => {
      const cards = [...document.querySelectorAll('#feed-content [data-reading-uid]')].filter(
        (c) => c.getBoundingClientRect().height > 0,
      );
      const card = cards.find((c) => c.getBoundingClientRect().bottom > 0);
      if (card)
        try {
          const state = JSON.parse(localStorage.getItem(readingKey) || '{}');
          localStorage.setItem(
            readingKey,
            JSON.stringify({
              ...state,
              uid: card.dataset.readingUid,
              offset: card.getBoundingClientRect().top,
            }),
          );
        } catch {}
    }, 150);
  },
  { passive: true },
);
init();
</script>
</body>
</html>
"""
