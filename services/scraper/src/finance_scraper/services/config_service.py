"""Merge persistent subscriptions into non-editable processing/deployment defaults."""

from __future__ import annotations

from pathlib import Path

import yaml

from finance_scraper.domain import (
    AppConfig,
    MediaChannelConfig,
    RepoConfig,
    RSSFeedConfig,
    SourceConfig,
)
from finance_scraper.domain.config import WebPageConfig
from finance_scraper.storage import tracking


def read_base(path: Path) -> AppConfig:
    return AppConfig(**yaml.safe_load(path.read_text(encoding="utf-8")))


async def effective_config(path: Path) -> AppConfig:
    config = read_base(path)
    await tracking.ensure_defaults(config)
    rows = await tracking.list_sources()
    return apply_catalog(config, rows)


def apply_catalog(config: AppConfig, rows: list[dict]) -> AppConfig:
    config = config.model_copy(deep=True)
    config.repos = []
    config.news.rss_feeds = []
    config.finance.rss_feeds = []
    config.news.web_pages = []
    config.finance.web_pages = []
    config.news.hackernews_enabled = False
    config.papers.hf_papers_enabled = False
    arxiv_enabled = False
    for key in ("youtube_fin", "youtube_tech", "podcast_fin", "podcast_tech"):
        getattr(config.media, key).channels = []
    active = set()
    for row in rows:
        if not row["enabled"]:
            continue
        source = row["source"]
        active.add(source)
        fields = dict(name=row["name"], url=row["url"], lang=row["lang"], managed=True)
        if row["kind"] == "rss":
            getattr(config, source).rss_feeds.append(RSSFeedConfig(**fields))
        elif row["kind"] == "webpage":
            getattr(config, source).web_pages.append(WebPageConfig(**fields))
        elif row["kind"] in ("youtube", "podcast"):
            getattr(config.media, source).channels.append(MediaChannelConfig(**fields))
        elif row["kind"] == "github":
            owner, name = row["url"].rstrip("/").split("/")[-2:]
            config.repos.append(RepoConfig(owner=owner, name=name))
        elif row["kind"] == "builtin":
            kind = row.get("metadata", {}).get("builtin")
            if kind == "hackernews":
                config.news.hackernews_enabled = True
            elif kind == "huggingface":
                config.papers.hf_papers_enabled = True
            elif kind == "arxiv":
                arxiv_enabled = True
    if not arxiv_enabled:
        config.papers.arxiv_categories = []
    for source in (
        "news",
        "finance",
        "youtube_tech",
        "youtube_fin",
        "podcast_tech",
        "podcast_fin",
        "release",
        "paper",
    ):
        previous = config.sources.get(source)
        config.sources[source] = SourceConfig(
            enabled=source in active,
            steps=previous.steps
            if previous
            else (["fetch_body"] if source in ("news", "finance") else []),
        )
    return config
