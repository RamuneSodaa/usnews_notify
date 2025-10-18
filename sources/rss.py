\
import aiohttp, asyncio, time, hashlib
import feedparser
from typing import Dict, Any, List, Tuple

Headers = {"User-Agent": "usnews-notify/1.0 (+https://example.local)"}

class RSSClient:
    def __init__(self):
        self.session = None
        self.cache = {}  # url -> (etag, modified)

    async def __aenter__(self):
        timeout = aiohttp.ClientTimeout(total=15)
        self.session = aiohttp.ClientSession(timeout=timeout, headers=Headers)
        return self

    async def __aexit__(self, exc_type, exc, tb):
        if self.session:
            await self.session.close()

    async def fetch(self, url: str) -> List[Dict[str, Any]]:
        if not url:
            return []
        headers = {}
        etag, modified = self.cache.get(url, (None, None))
        if etag: headers["If-None-Match"] = etag
        if modified: headers["If-Modified-Since"] = modified

        try:
            async with self.session.get(url, headers=headers) as r:
                if r.status == 304:
                    return []
                r.raise_for_status()
                etag = r.headers.get("ETag")
                modified = r.headers.get("Last-Modified")
                if etag or modified: self.cache[url] = (etag, modified)
                data = await r.read()
        except Exception:
            return []

        feed = feedparser.parse(data)
        out = []
        for e in feed.entries:
            published = None
            if hasattr(e, "published_parsed") and e.published_parsed:
                published = int(time.mktime(e.published_parsed))
            elif hasattr(e, "updated_parsed") and e.updated_parsed:
                published = int(time.mktime(e.updated_parsed))
            else:
                published = int(time.time())
            out.append({
                "title": getattr(e, "title", ""),
                "summary": getattr(e, "summary", ""),
                "link": getattr(e, "link", ""),
                "published_at": published,
            })
        return out

def fingerprint(source: str, title: str, link: str) -> str:
    h = hashlib.sha256()
    h.update((source + "|" + (title or "") + "|" + (link or "")).encode("utf-8"))
    return h.hexdigest()
