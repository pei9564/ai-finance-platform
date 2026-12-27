"""Collect the readable content of explicitly subscribed single pages."""
import hashlib
import logging
from datetime import UTC, datetime

from finance_scraper.domain import RawNewsEvent
from finance_scraper.services.source_discovery import fetch_public, parse_page

logger = logging.getLogger(__name__)


def collect_pages(pages):
    events = []
    for page in pages:
        try:
            data, _ = fetch_public(page.url)
            title, text, _ = parse_page(data)
            if len(text) < 80:
                raise ValueError('頁面沒有足夠可讀文字')
            text = text[:100000]
            fingerprint = hashlib.sha256(text.encode()).hexdigest()
            events.append(RawNewsEvent(title=title or page.name, url=page.url,
                created_at=datetime.now(UTC), body=text, body_lang=page.lang,
                feed_name=page.name, processing={'web_page': {'content_sha256': fingerprint,
                    'checked_at': datetime.now(UTC).isoformat()}}))
        except Exception:
            logger.warning('追蹤網頁讀取失敗：%s', page.name)
    return events
