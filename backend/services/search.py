"""C 앞에서 실행되는 백엔드 검색 도구(독립 에이전트 아님).

공개 HTTP(S) 원문을 직접 확인한 항목만 hits로 반환한다. 검색 서비스는 Brave Search API를 사용한다.
외부로 보내는 검색어는 출처 제목과 지역명뿐이며 학생 글, 직접 조사 원본, 개인정보는 보내지 않는다.
"""
import asyncio
import ipaddress
import logging
import re
import socket
from html import unescape
from typing import Optional
from urllib.parse import urljoin, urlparse

import httpx

log = logging.getLogger("geobugi.search")

MAX_BYTES = 300_000
MAX_REDIRECTS = 3
MAX_PER_SOURCE = 3
TEXT_TYPES = ("text/html", "text/plain", "application/xhtml")


def resolve(host: str) -> list:
    """호스트의 IP 목록. 테스트에서 대체할 수 있도록 분리했다."""
    return [info[4][0] for info in socket.getaddrinfo(host, None)]


async def _is_public_url(url: str) -> bool:
    parts = urlparse(url)
    if parts.scheme not in ("http", "https") or not parts.hostname:
        return False
    try:
        ips = await asyncio.to_thread(resolve, parts.hostname)
        return bool(ips) and all(ipaddress.ip_address(ip).is_global for ip in ips)
    except (OSError, ValueError):
        return False


def _strip_html(raw: str) -> tuple:
    title = re.search(r"<title[^>]*>(.*?)</title>", raw, re.S | re.I)
    body = re.sub(r"<(script|style)[^>]*>.*?</\1>", " ", raw, flags=re.S | re.I)
    text = unescape(re.sub(r"<[^>]+>", " ", body))
    return (re.sub(r"\s+", " ", title.group(1)).strip() if title else ""), re.sub(r"\s+", " ", text).strip()


class SearchService:
    def __init__(self, settings, transport: Optional[httpx.AsyncBaseTransport] = None):
        self.settings = settings
        self._transport = transport
        self._http: Optional[httpx.AsyncClient] = None

    def _client(self) -> httpx.AsyncClient:
        if self._http is None:
            self._http = httpx.AsyncClient(timeout=self.settings.search_timeout, transport=self._transport)
        return self._http

    async def close(self) -> None:
        if self._http is not None:
            await self._http.aclose()
            self._http = None

    async def hits_for(self, team: dict, outline: dict) -> list:
        """개요가 인용한 공개 출처(web/document, 가상 아님)마다 원문을 확인해 Hit 목록을 만든다."""
        used = {sid for ev in outline["evidence"] for sid in ev["source_ids"]}
        hits, seen = [], set()
        for src in team["sources"]:
            if src["id"] not in used or src["simulated"] or src["kind"] not in ("web", "document"):
                continue
            urls = [src["url"]] if src["url"] else []
            found = [h for h in [await self.fetch(u) for u in urls] if h]
            if not found:
                found = await self._search_and_fetch(f"{src['title']} {team['region']}")
            for hit in found:
                if hit["url"] not in seen:
                    seen.add(hit["url"])
                    hits.append(hit)
        return hits

    async def _search_and_fetch(self, query: str) -> list:
        s = self.settings
        if not (s.search_api_url and s.search_api_key):
            return []
        try:
            resp = await self._client().get(
                s.search_api_url,
                params={"q": query, "count": MAX_PER_SOURCE},
                headers={"X-Subscription-Token": s.search_api_key, "Accept": "application/json"},
            )
            resp.raise_for_status()
            urls = [r["url"] for r in resp.json().get("web", {}).get("results", []) if r.get("url")]
        except (httpx.HTTPError, ValueError, KeyError) as e:
            log.info("search failed: %s", type(e).__name__)
            return []
        hits = [await self.fetch(u) for u in urls[:MAX_PER_SOURCE]]
        return [h for h in hits if h]  # 검색 요약만으로는 검증 완료 처리하지 않는다.

    async def fetch(self, url: str) -> Optional[dict]:
        """공개 원문을 안전하게 가져와 Hit로 만든다. 실패하면 None."""
        try:
            for _ in range(MAX_REDIRECTS + 1):
                if not await _is_public_url(url):
                    return None
                async with self._client().stream("GET", url, follow_redirects=False) as resp:
                    if resp.is_redirect:
                        url = urljoin(url, resp.headers.get("location", ""))
                        continue
                    if resp.status_code != 200:
                        return None
                    if not resp.headers.get("content-type", "text/html").lower().startswith(TEXT_TYPES):
                        return None
                    raw = b""
                    async for chunk in resp.aiter_bytes():
                        raw += chunk
                        if len(raw) > MAX_BYTES:
                            return None
                title, text = _strip_html(raw.decode(resp.encoding or "utf-8", errors="replace"))
                if not text:
                    return None
                return {"url": url, "title": title or urlparse(url).hostname, "excerpt": text[:2000]}
        except (httpx.HTTPError, ValueError) as e:
            log.info("fetch failed: %s", type(e).__name__)
        return None
