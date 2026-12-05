"""Small, polite, caching client for the OpenFEC API (https://api.open.fec.gov/v1).

The key comes only from the FEC_API_KEY environment variable. It is sent as a query
parameter (the API's only scheme) but never logged, cached, put in a manifest, or kept in
an exception message: every URL that leaves this module goes through `redact`.
Responses are cached as JSON under $WPFYR_RAW_DIR/fec/api/, keyed by a hash of the
endpoint and the non-secret parameters.
"""
from __future__ import annotations

import hashlib
import json
import os
import re
import time
from datetime import date
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path

from .paths import raw_dir
from .provenance import USER_AGENT

BASE = "https://api.open.fec.gov/v1"
MIN_INTERVAL = 3.8  # seconds between live calls: stays under ~1,000 requests/hour
_KEY_RE = re.compile(r"(api_key=)[^&\s'\"]+", re.I)


def redact(text: str) -> str:
    """Replace any api_key value in a URL or message."""
    return _KEY_RE.sub(r"\1REDACTED", str(text))


def cache_path(endpoint: str, params: dict, tag: str | None = None) -> Path:
    """Cache file for one call. The key holds the endpoint, the non-secret params and a
    tag (default: today's date), so a cached answer is never reused on a later day."""
    clean = {k: v for k, v in sorted(params.items()) if k != "api_key" and v is not None}
    tag = tag if tag is not None else date.today().isoformat()
    digest = hashlib.sha256(json.dumps([endpoint, clean, tag], sort_keys=True).encode()).hexdigest()[:24]
    safe = endpoint.strip("/").replace("/", "_")
    return raw_dir() / "fec" / "api" / safe / f"{digest}.json"


class FecApi:
    def __init__(self, key: str | None = None, min_interval: float = MIN_INTERVAL):
        self._key = key if key is not None else os.environ.get("FEC_API_KEY", "")
        if not self._key:
            raise RuntimeError("FEC_API_KEY is not set")
        self.min_interval = min_interval
        self._last = 0.0
        self.live_calls = 0

    def get(self, endpoint: str, params: dict | None = None, *, use_cache: bool = True) -> dict:
        params = dict(params or {})
        path = cache_path(endpoint, params)
        if use_cache and path.exists():
            return json.loads(path.read_text())
        if not use_cache:
            path.unlink(missing_ok=True)
        wait = self.min_interval - (time.monotonic() - self._last)
        if wait > 0:
            time.sleep(wait)
        query = urllib.parse.urlencode({**{k: v for k, v in params.items() if v is not None}, "api_key": self._key})
        url = f"{BASE}/{endpoint.strip('/')}/?{query}"
        req = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
        for attempt in range(4):
            try:
                self._last = time.monotonic()
                self.live_calls += 1
                with urllib.request.urlopen(req, timeout=90) as resp:
                    body = resp.read()
                data = json.loads(body)
                if not isinstance(data, dict):
                    raise ValueError("not a JSON object")
                break
            except ValueError:  # 200 with a non-JSON body (a proxy or maintenance page)
                if attempt < 3:
                    time.sleep(10 * (attempt + 1))
                    continue
                raise RuntimeError(f"non-JSON answer for {redact(url)}") from None
            except urllib.error.HTTPError as e:
                if e.code == 404:  # unknown committee/cycle: an empty answer, not cached
                    return {"results": [], "pagination": {}}
                if e.code in (429, 500, 502, 503, 504) and attempt < 3:
                    time.sleep(30 * (attempt + 1))
                    continue
                raise RuntimeError(f"HTTP {e.code} for {redact(url)}") from None
            except (urllib.error.URLError, TimeoutError) as e:
                if attempt < 3:
                    time.sleep(10 * (attempt + 1))
                    continue
                raise RuntimeError(f"network error for {redact(url)}: {redact(e)}") from None
        if use_cache:
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(json.dumps(data))
        return data

    def pages(self, endpoint: str, params: dict, max_pages: int = 10_000, use_cache: bool = True):
        """Yield result lists, following keyset (last_indexes) or page-number pagination."""
        params = dict(params)
        for _ in range(max_pages):
            data = self.get(endpoint, params, use_cache=use_cache)
            results = data.get("results", [])
            if not results:
                return
            yield results
            pg = data.get("pagination") or {}
            if pg.get("last_indexes"):  # keyset paging (processed endpoints)
                params.update(pg["last_indexes"])
            elif pg.get("page") and pg.get("pages") and pg["page"] < pg["pages"]:  # page paging (efile)
                params["page"] = pg["page"] + 1
            else:
                return


def count_of(data: dict) -> int | None:
    """Line count from a response's pagination block, or None (e.g. after a 404)."""
    return (data.get("pagination") or {}).get("count")


def fetch_all(api: FecApi, endpoint: str, params: dict, refresh: bool = False) -> tuple[list[dict], int | None, str | None]:
    """All result rows of a paged query, the expected count, and a note on any problem.

    The count call is never cached. If the rows fetched differ from the count (a cached
    page chain may be truncated or stale), the chain is fetched once more without the
    cache; a remaining difference is returned as a note, not hidden.
    """
    expected = count_of(api.get(endpoint, {**params, "per_page": 1}, use_cache=False))
    if expected is None:
        return [], None, "no count (404 or empty answer)"
    rows = [r for page in api.pages(endpoint, params, use_cache=not refresh) for r in page]
    if len(rows) != expected and not refresh:
        rows = [r for page in api.pages(endpoint, params, use_cache=False) for r in page]
    note = None if len(rows) == expected else f"fetched {len(rows)} of {expected} lines"
    return rows, expected, note
