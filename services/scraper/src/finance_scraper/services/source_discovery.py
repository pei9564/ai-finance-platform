"""Bounded discovery of public RSS, channel and single-page sources."""

from __future__ import annotations

import ipaddress
import re
import socket
import time
from html.parser import HTMLParser
from urllib.parse import parse_qs, urljoin, urlsplit, urlunsplit

import feedparser
import httpx
import trafilatura


class DiscoveryError(ValueError):
    pass


def normalize_url(value: str) -> str:
    value = value.strip()
    if value.startswith("@"):
        value = "https://www.youtube.com/" + value
    elif re.fullmatch(r"UC[\w-]{22}", value):
        value = "https://www.youtube.com/channel/" + value
    elif "://" not in value:
        value = "https://" + value
    try:
        parts = urlsplit(value)
        port = parts.port
    except ValueError as exc:
        raise DiscoveryError("網址格式不正確，請貼上完整網址。") from exc
    if (
        parts.scheme not in ("http", "https")
        or not parts.hostname
        or parts.username
        or parts.password
    ):
        raise DiscoveryError("請使用不含帳號密碼的 http 或 https 網址。")
    if port is not None and port not in (80, 443):
        raise DiscoveryError("請使用一般網站的網址（http 或 https）。")
    try:
        host = parts.hostname.lower().encode("idna").decode()
    except UnicodeError as exc:
        raise DiscoveryError("網站名稱格式不正確，請重新複製網址。") from exc
    if host in ("localhost", "localhost.localdomain") or host.endswith(
        (".local", ".internal", ".localhost")
    ):
        raise DiscoveryError("請使用公開網站網址。")
    try:
        address = ipaddress.ip_address(host)
    except ValueError:
        address = None
    if address is not None and not address.is_global:
        raise DiscoveryError("請使用公開網站網址。")
    return urlunsplit(
        (
            parts.scheme,
            (f"[{host}]" if ":" in host else host) + (f":{port}" if port else ""),
            parts.path or "/",
            parts.query,
            "",
        )
    )


def _public_address(url: str) -> None:
    host = urlsplit(url).hostname
    try:
        addresses = socket.getaddrinfo(host, None, type=socket.SOCK_STREAM)
    except OSError as exc:
        raise DiscoveryError("找不到這個網站，請確認網址拼字。") from exc
    if not addresses or any(not ipaddress.ip_address(item[4][0]).is_global for item in addresses):
        raise DiscoveryError("這個網址無法作為公開追蹤來源。")


def fetch_public(url: str) -> tuple[bytes, str]:
    url = normalize_url(url)
    deadline = time.monotonic() + 20
    with httpx.Client(
        timeout=8, trust_env=False, headers={"User-Agent": "FinanceBrief/1.0 (RSS reader)"}
    ) as client:
        for _ in range(4):
            _public_address(url)
            if time.monotonic() > deadline:
                raise DiscoveryError("網站回應較慢，請稍後重新檢查。")
            try:
                with client.stream("GET", url) as response:
                    if response.status_code in (301, 302, 303, 307, 308):
                        url = normalize_url(urljoin(url, response.headers.get("location", "")))
                        continue
                    if response.status_code >= 400:
                        raise DiscoveryError(
                            "網站目前無法讀取，可能需要登入或暫時限制存取。請稍後重試或使用 RSS 網址。"
                        )
                    data = bytearray()
                    for chunk in response.iter_bytes():
                        data.extend(chunk)
                        if len(data) > 2 * 1024 * 1024:
                            raise DiscoveryError("內容太大，請使用該網站的 RSS 網址。")
                        if time.monotonic() > deadline:
                            raise DiscoveryError("網站回應較慢，請稍後重新檢查。")
                    return bytes(data), str(response.url)
            except httpx.HTTPError as exc:
                raise DiscoveryError("暫時無法連線，請確認網址或稍後再試。") from exc
    raise DiscoveryError("網址轉址太多，請使用最後開啟的網站網址。")


class PageLinks(HTMLParser):
    def __init__(self):
        super().__init__()
        self.feeds: list[dict] = []
        self.title = ""
        self.in_title = False

    def handle_starttag(self, tag, attrs):
        values = dict(attrs)
        if tag == "title":
            self.in_title = True
        if (
            tag == "link"
            and "alternate" in (values.get("rel") or "").lower().split()
            and values.get("type") in ("application/rss+xml", "application/atom+xml")
        ):
            self.feeds.append({"url": values.get("href", ""), "name": values.get("title", "")})

    def handle_endtag(self, tag):
        if tag == "title":
            self.in_title = False

    def handle_data(self, data):
        if self.in_title:
            self.title += data


def parse_page(data: bytes) -> tuple[str, str, list[dict]]:
    html = data.decode("utf-8", errors="replace")
    parser = PageLinks()
    parser.feed(html)
    text = trafilatura.extract(html, include_comments=False, include_tables=True) or ""
    return parser.title.strip(), text.strip(), parser.feeds


def _feed_preview(data: bytes, url: str, kind: str | None = None) -> dict:
    feed = feedparser.parse(data)
    if not feed.get("version") and not feed.get("entries"):
        raise DiscoveryError("沒有找到可讀取的 RSS，請貼上網站首頁或 RSS 網址。")
    podcast = any(
        str(enc.get("type", "")).startswith(("audio/", "video/"))
        for entry in feed.entries
        for enc in entry.get("enclosures", [])
    )
    return {
        "kind": kind or ("podcast" if podcast else "rss"),
        "url": url,
        "lang": "zh" if str(feed.feed.get("language", "")).lower().startswith("zh") else "en",
        "name": (feed.feed.get("title") or urlsplit(url).hostname or "")[:100],
        "preview": [{"title": str(e.get("title", "未命名內容"))[:200]} for e in feed.entries[:3]],
        "message": "已找到可追蹤的來源，請確認名稱與分類。",
    }


def discover(value: str) -> dict:
    url = normalize_url(value)
    parts = urlsplit(url)
    host = parts.hostname or ""
    if host in ("youtube.com", "www.youtube.com", "m.youtube.com"):
        return _youtube_preview(url, parts)
    if host == "youtu.be":
        raise DiscoveryError("這是單支影片網址，請改貼 YouTube 頻道網址或 @名稱。")
    if host in ("github.com", "www.github.com"):
        return _github_preview(parts.path)
    return _website_preview(url, host)


def _youtube_preview(url, parts):
    channel = parse_qs(parts.query).get("channel_id", [None])[0]
    match = re.match(r"^/channel/(UC[\w-]{22})(?:/|$)", parts.path)
    channel = match[1] if match else channel
    if parts.path.startswith(("/watch", "/shorts/", "/playlist")):
        raise DiscoveryError(
            "請貼上 YouTube「頻道」網址或 @名稱；單支影片可在 Voice Notes 轉成文字。"
        )
    if not channel:
        data, _ = fetch_public(url)
        match = re.search(
            r'"(?:channelId|externalId)"\s*:\s*"(UC[\w-]{22})"',
            data.decode("utf-8", errors="replace"),
        )
        if not match:
            raise DiscoveryError(
                "無法辨識這個頻道，請改貼 youtube.com/channel/UC… 的頻道網址。"
            )
        channel = match[1]
    if not re.fullmatch(r"UC[\w-]{22}", channel):
        raise DiscoveryError("YouTube 頻道編號不完整，請重新複製頻道網址。")
    feed_url = "https://www.youtube.com/feeds/videos.xml?channel_id=" + channel
    data, final = fetch_public(feed_url)
    return _feed_preview(data, final, "youtube")


def _github_preview(path):
    match = re.fullmatch(r"/([\w.-]+)/([\w.-]+?)(?:\.git)?/?", path)
    if not match:
        raise DiscoveryError("請貼上 GitHub 專案網址，例如 github.com/owner/repository。")
    return {
        "kind": "github",
        "url": f"https://github.com/{match[1]}/{match[2]}",
        "name": f"{match[1]}/{match[2]}",
        "preview": [],
        "message": "將追蹤這個專案的版本更新。",
    }


def _website_preview(url, host):
    data, final = fetch_public(url)
    feed = feedparser.parse(data)
    if feed.get("version") or feed.get("entries"):
        return _feed_preview(data, final)
    title, text, links = parse_page(data)
    candidates = []
    for link in links[:5]:
        if link["url"]:
            candidates.append(
                {
                    "url": normalize_url(urljoin(final, link["url"])),
                    "name": (link["name"] or title or "網站 RSS")[:100],
                }
            )
    if candidates:
        return {
            "kind": "choose_feed",
            "url": final,
            "name": title[:100],
            "candidates": candidates,
            "preview": [],
            "message": "這個網站提供 RSS，請選擇想追蹤的內容。",
        }
    if len(text) < 80:
        raise DiscoveryError(
            "這個頁面沒有可讀取的文字或 RSS。需要登入、以 JavaScript 載入的頁面目前無法追蹤。"
        )
    return {
        "kind": "webpage",
        "url": final,
        "name": (title or host)[:100],
        "preview": [{"title": text[:180]}],
        "message": "未找到 RSS。可以追蹤這一頁的文字更新，不會自動收集整個網站的文章。",
    }
