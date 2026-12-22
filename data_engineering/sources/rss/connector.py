"""RSS/Atom XML feed connector (Phase 2.5)."""

from __future__ import annotations

import xml.etree.ElementTree as ET
from collections.abc import Callable, Iterator
from datetime import datetime
from email.utils import parsedate_to_datetime
from typing import Any

import httpx

from data_engineering.sources.base import BaseSourceConnector, RawOpportunityEnvelope


class RssFeedConnector(BaseSourceConnector):
    """Parses authorized RSS 2.0 or Atom XML feeds without external scraping."""

    source_id = "rss_feed"
    source_name = "Authorized RSS/Atom Feeds"
    default_category = "technical_event"

    def __init__(
        self,
        feed_urls: list[str] | None = None,
        *,
        default_category: str = "technical_event",
        source_category: str = "events",
        http_get: Callable[..., Any] | None = None,
        timeout: float = 10.0,
        fixture_xml: dict[str, str] | None = None,
    ) -> None:
        self.feed_urls = feed_urls or []
        self.default_category = default_category
        self.source_category = source_category
        self._http_get = http_get
        self.timeout = timeout
        self._fixture_xml = fixture_xml or {}

    def _fetch_xml(self, url: str) -> str:
        if url in self._fixture_xml:
            return self._fixture_xml[url]
        if self._http_get is not None:
            resp = self._http_get(url, timeout=self.timeout)
        else:
            resp = httpx.get(url, timeout=self.timeout)
        resp.raise_for_status()
        return resp.text

    def _parse_items(self, xml_text: str, feed_url: str) -> list[dict[str, Any]]:
        root = ET.fromstring(xml_text)
        items: list[dict[str, Any]] = []
        channel_title = ""
        channel = root.find("channel")
        if channel is not None:
            channel_title = (channel.findtext("title") or "").strip()
            for item in channel.findall("item"):
                items.append(
                    {
                        "guid": (item.findtext("guid") or item.findtext("link") or "").strip(),
                        "title": (item.findtext("title") or "").strip(),
                        "description": (item.findtext("description") or "").strip(),
                        "link": (item.findtext("link") or "").strip(),
                        "pubDate": (item.findtext("pubDate") or "").strip(),
                        "author": (item.findtext("author") or channel_title or "Feed Organizer").strip(),
                        "category": (item.findtext("category") or self.default_category).strip(),
                        "feed_url": feed_url,
                    }
                )
        else:
            # Atom fallback
            ns = {"atom": "http://www.w3.org/2005/Atom"}
            feed_title = (root.findtext("atom:title", namespaces=ns) or "Atom Organizer").strip()
            for entry in root.findall("atom:entry", namespaces=ns):
                link_el = entry.find("atom:link", namespaces=ns)
                link = link_el.attrib.get("href", "") if link_el is not None else ""
                items.append(
                    {
                        "guid": (entry.findtext("atom:id", namespaces=ns) or link).strip(),
                        "title": (entry.findtext("atom:title", namespaces=ns) or "").strip(),
                        "description": (
                            entry.findtext("atom:summary", namespaces=ns)
                            or entry.findtext("atom:content", namespaces=ns)
                            or ""
                        ).strip(),
                        "link": link.strip(),
                        "pubDate": (
                            entry.findtext("atom:updated", namespaces=ns)
                            or entry.findtext("atom:published", namespaces=ns)
                            or ""
                        ).strip(),
                        "author": feed_title,
                        "category": self.default_category,
                        "feed_url": feed_url,
                    }
                )
        return items

    def fetch_records(
        self,
        *,
        limit: int | None = None,
        since: datetime | None = None,
        category: str | None = None,
    ) -> Iterator[RawOpportunityEnvelope]:
        count = 0
        for url in self.feed_urls:
            xml_text = self._fetch_xml(url)
            for idx, item in enumerate(self._parse_items(xml_text, url), start=1):
                yield RawOpportunityEnvelope(
                    source_id=self.source_id,
                    source_name=self.source_name,
                    source_category=self.source_category,
                    source_opportunity_id=item["guid"] or f"rss_{idx}",
                    payload=item,
                    source_url=item.get("link") or url,
                )
                count += 1
                if limit is not None and count >= limit:
                    return

    def map_to_canonical_dict(self, envelope: RawOpportunityEnvelope) -> dict[str, Any]:
        p = envelope.payload
        posted_at: datetime | str | None = p.get("pubDate") or None
        if isinstance(posted_at, str) and posted_at:
            try:
                posted_at = parsedate_to_datetime(posted_at)
            except (TypeError, ValueError):
                pass
        return {
            "sourceOpportunityId": envelope.source_opportunity_id,
            "sourceId": envelope.source_id,
            "sourceName": envelope.source_name,
            "sourceCategory": envelope.source_category,
            "title": p.get("title", ""),
            "organization": p.get("author") or "RSS Publisher",
            "description": p.get("description") or p.get("title", ""),
            "category": p.get("category") or self.default_category,
            "postedAt": posted_at,
            "applicationUrl": p.get("link") or None,
            "sourceUrl": p.get("feed_url") or p.get("link") or None,
            "isSynthetic": envelope.is_synthetic,
            "dataEnvironment": envelope.data_environment,
        }
