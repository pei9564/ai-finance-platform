"""GitHub Release 收集器 — 作為 daily pipeline 的一個 source unit。

抓 config.repos 每個 repo 的 release,以 release.published_at 為時間軸
(無 published_at 的 draft 退回 created_at)。重複事件由 pipeline 的 filter +
events 表 UPSERT(uid 為 PK)負責去重,本 collector 不做 cross-run 過濾。

incremental 摘要由 orchestrator 的 processed_cache 自然處理:已有 ai_summary
的 (source, url) 會跳過 LLM。
"""
from __future__ import annotations

import hashlib
import logging
import time
from datetime import UTC, datetime, timedelta

from github import Github, GithubException

from finance_scraper.domain import RawReleaseEvent, RepoConfig, SourceType

logger = logging.getLogger(__name__)

# 每個 repo 最多保留幾筆 release — 用來擋掉每次 CI build 都發 release 的 repo
# (例如 ggerganov/llama.cpp 一週可以有幾十個 b\d+ tag),避免淹沒 UI
MAX_RELEASES_PER_REPO = 10


def _compute_uid(url: str) -> str:
    """release uid — 沿用 daily.py 的 sha1(source|url) 公式以便跨表一致。"""
    return hashlib.sha1(f"release|{url}".encode()).hexdigest()


class GitHubReleaseCollector:
    source_type = SourceType.RELEASE

    def __init__(self, token: str, repos: list[RepoConfig], lookback_days: int = 1):
        self.gh = Github(token, per_page=100)
        self.repos = repos
        self.lookback_days = lookback_days
        self.since = datetime.now(UTC) - timedelta(days=lookback_days)

    def collect(self) -> list[RawReleaseEvent]:
        out: list[RawReleaseEvent] = []
        for repo_cfg in self.repos:
            try:
                items = self._collect_repo(repo_cfg)
                out.extend(items)
                logger.info(f"[{repo_cfg.full_name}] release {len(items)} 筆")
                time.sleep(0.5)
            except Exception as e:
                logger.error(f"[{repo_cfg.full_name}] release 收集失敗:{e}")
        logger.info(f"Release 收集完成:{len(out)} 筆")
        return out

    def _collect_repo(self, repo_cfg: RepoConfig) -> list[RawReleaseEvent]:
        repo = self.gh.get_repo(repo_cfg.full_name)
        items: list[RawReleaseEvent] = []
        try:
            for release in repo.get_releases():
                published = release.published_at or release.created_at
                if published is None:
                    continue
                if published.tzinfo is None:
                    published = published.replace(tzinfo=UTC)
                if published < self.since:
                    break
                url = release.html_url
                name = release.title or release.tag_name or ""
                tag = release.tag_name or ""
                # title 統一格式:repo: name — 讓 timeline 一眼看出來源 + 版本
                display_title = f"{repo_cfg.full_name}: {name}" if name else f"{repo_cfg.full_name}: {tag}"
                items.append(RawReleaseEvent(
                    title=display_title,
                    url=url,
                    created_at=published,
                    body=release.body or None,
                    body_lang=None,  # release notes 多半英文,等 translate-day 處理
                    repo=repo_cfg.full_name,
                    tag=tag,
                ))
                # 已達上限就停止迭代,避免高頻 CI release 浪費 API
                if len(items) >= MAX_RELEASES_PER_REPO:
                    break
        except GithubException as e:
            if getattr(self, 'strict', False):
                raise
            logger.warning(f"[{repo_cfg.full_name}] get_releases 失敗:{e}")
        # 雙保險:倒序後再 cap(get_releases 已是 created_at desc,但 published_at 可能略不同)
        items.sort(key=lambda it: it.created_at, reverse=True)
        return items[:MAX_RELEASES_PER_REPO]
