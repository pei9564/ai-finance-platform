"""靜態網頁模板 + 來源 label — 由 server 動態渲染回應。

只保留 HTML template 與 SOURCE_LABELS；資料（日期清單、manifest、events）
皆由 server 直接查 PG 後組合，不再有靜態檔案生成。
"""
from __future__ import annotations

import os
from pathlib import Path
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


# Keep the existing single script scope and initialization order.
_PAGE_SCRIPTS = {
    "home": ('workspace', 'feeds', 'collections', 'pipeline', 'releases', 'cards', 'bookmarks', 'reading'),
    "briefing": ('workspace', 'preferences', 'editions', 'plans', 'feedback'),
    "tracking": ('workspace', 'categories', 'sources', 'editor', 'actions'),
}


def load_page(name: str) -> str:
    """Assemble local assets before substituting runtime settings."""
    page = Path(__file__).with_name("templates") / f"{name}.html"
    script = "".join(
        (page.parent / name / f"{part}.js").read_text(encoding="utf-8")
        for part in _PAGE_SCRIPTS[name]
    )
    return (
        page.read_text(encoding="utf-8")
        .replace("__PAGE_CSS__", page.with_suffix(".css").read_text(encoding="utf-8"))
        .replace("__PAGE_JS__", script)
    )


_HTML_TEMPLATE = load_page("home")
