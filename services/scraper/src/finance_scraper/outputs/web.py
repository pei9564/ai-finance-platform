"""WebOutput — 把每日事件寫入 PG。

保留期限由 server 的背景清理程序統一處理。
靜態網頁由 server.py 直接從 PG 動態渲染。
"""
from __future__ import annotations

import logging

from finance_scraper.domain import SummarizedEvent
from finance_scraper.storage import daily
from finance_scraper.storage.bookmarks import compute_uid

logger = logging.getLogger(__name__)


def _event_to_dict(e: SummarizedEvent) -> dict:
    source = e.source_type.value
    return {
        "uid": compute_uid(source, e.url),
        "source": source,
        "repo": getattr(e, "repo", None),  # release source 會帶,其他來源為 None
        "type": e.event_type.value,
        "classification": e.classification,
        "title": e.title,
        "url": e.url,
        "created_at": e.created_at.isoformat(),
        "impact_level": e.impact_level.value,
        "ai_summary": e.ai_summary,
        "body": e.body,
        "body_lang": e.body_lang,
        "processing": e.processing,
        "tags": e.tags,
        "migration_steps": e.migration_steps,
        "feed_name": e.feed_name,
        "score": e.score,
        "authors": e.authors,
        "categories": e.categories,
        "arxiv_id": e.arxiv_id,
    }


class WebOutput:
    name = "web"

    def __init__(self, *_args, **_kwargs):
        # 簽名相容 registry 仍會傳 output_dir，但實際走 PG，不用該參數
        self.partial = False

    async def write(
        self,
        events: list[SummarizedEvent],
        daily_summary: str,
        day_str: str,
    ) -> None:
        if getattr(self, 'partial', False):
            prior = await daily.load_run(day_str)
            daily_summary = prior['daily_summary'] if prior else ''
        await daily.upsert_run(day_str, daily_summary, [_event_to_dict(e) for e in events])
        logger.info(f"日報寫入 PG：{day_str}（{len(events)} 筆事件）")
