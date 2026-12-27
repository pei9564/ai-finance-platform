"""One collector per subscription, with stable provenance and honest health results."""

from __future__ import annotations

from datetime import UTC, datetime

from finance_scraper.domain import RepoConfig, SourceType
from finance_scraper.services.config_service import apply_catalog
from finance_scraper.services.source_discovery import DiscoveryError, fetch_public, parse_page
from finance_scraper.sources.base import SourceUnit
from finance_scraper.sources.registry import COLLECTOR_FACTORIES, STEP_FACTORIES, BuildDeps


class SubscriptionCollector:
    def __init__(self, row, config, secrets, llm, lookback, seen):
        self.row = row
        self.error = None
        self.events = []
        self.filtered_count = 0
        self.config = apply_catalog(config, [row])
        self.deps = BuildDeps(self.config, secrets, llm, lookback, seen)
        self.collector = COLLECTOR_FACTORIES[row["source"]](self.deps)

    def collect(self):
        row = self.row
        try:
            if row["kind"] == "rss":
                events = self.collector._fetch_rss(getattr(self.config, row["source"]).rss_feeds[0])
            elif row["kind"] in ("youtube", "podcast"):
                events = self.collector._collect_channel(
                    getattr(self.config.media, row["source"]).channels[0]
                )
            elif row["kind"] == "webpage":
                import hashlib

                from finance_scraper.domain import RawNewsEvent

                data, _ = fetch_public(row["url"])
                title, text, _ = parse_page(data)
                if len(text) < 80:
                    raise DiscoveryError("這個頁面沒有足夠可讀文字，可能需要登入或 JavaScript。")
                text = text[:100000]
                events = [
                    RawNewsEvent(
                        title=title or row["name"],
                        url=row["url"],
                        created_at=datetime.now(UTC),
                        body=text,
                        body_lang=row["lang"],
                        feed_name=row["name"],
                        processing={
                            "web_page": {
                                "content_sha256": hashlib.sha256(text.encode()).hexdigest(),
                                "checked_at": datetime.now(UTC).isoformat(),
                            }
                        },
                    )
                ]
            elif row["kind"] == "github":
                self.collector.strict = True
                owner, name = row["url"].rstrip("/").split("/")[-2:]
                events = self.collector._collect_repo(RepoConfig(owner=owner, name=name))
            elif row.get("metadata", {}).get("builtin") == "hackernews":
                events = self.collector._fetch_hackernews()
            elif row.get("metadata", {}).get("builtin") == "huggingface":
                events = self.collector._fetch_hf_papers()
            else:
                if not self.deps.llm:
                    raise DiscoveryError("arXiv 精選需要可用的 LLM，請先確認模型服務。")
                events = self.collector._fetch_arxiv()
                if len(events) > self.config.papers.arxiv_top_n > 0:
                    events = self.collector._curate(events)
            from finance_scraper.services.subscription_filters import filter_reason

            accepted = [
                e
                for e in events
                if not filter_reason(
                    e, row.get("include_keywords", []), row.get("exclude_keywords", [])
                )
            ]
            self.filtered_count = len(events) - len(accepted)
            events = accepted
            for event in events:
                event.source_type = SourceType(row["source"])
                event.processing["tracking_id"] = row["id"]
            self.events = events
            return events
        except Exception as exc:
            self.error = (
                str(exc)
                if isinstance(exc, DiscoveryError)
                else "來源讀取失敗，請檢查網址、網路或服務權限後重試。"
            )
            raise


def build_subscriptions(rows, config, secrets, llm, lookback, seen):
    units = []
    step_deps = BuildDeps(config, secrets, llm, lookback, seen)
    for row in rows:
        collector = SubscriptionCollector(row, config, secrets, llm, lookback, seen)
        steps = [
            STEP_FACTORIES[name](step_deps)
            for name in collector.config.sources[row["source"]].steps
            if name in STEP_FACTORIES
        ]
        units.append(SourceUnit(SourceType(row["source"]), collector, steps))
    return units
