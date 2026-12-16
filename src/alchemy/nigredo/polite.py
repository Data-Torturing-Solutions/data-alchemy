"""A polite HTTP client for scraping public-sector sites.

Politeness, in order of how often people forget it:

* a descriptive User-Agent that points at the repo (never a personal email);
* robots.txt is fetched once per host and obeyed (RFC 9309: 4xx = no rules,
  5xx/unreachable = assume disallow), including ``Crawl-delay``;
* a per-host rate limit (minimum interval between requests to the same host);
* timeouts on every request;
* retries with exponential backoff + jitter on 429/5xx/transport errors, and the
  server's ``Retry-After`` (seconds or HTTP-date) wins when present;
* conditional GET (``If-None-Match`` / ``If-Modified-Since``) against an on-disk
  cache, so a re-run downloads only what changed.

Everything that touches time (``sleep``/``clock``) and the network (``transport``)
is injectable so the behaviour is unit-tested offline against a local server.
"""

from __future__ import annotations

import email.utils
import hashlib
import json
import random
import shutil
import threading
import time
import urllib.robotparser
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Callable, Iterable, Mapping
from urllib.parse import urlencode, urlsplit

import httpx

RETRY_STATUSES = frozenset({429, 500, 502, 503, 504})


class PoliteError(RuntimeError):
    pass


class RobotsDisallowed(PoliteError):
    pass


class HTTPStatusError(PoliteError):
    def __init__(self, url: str, status: int, body: bytes = b""):
        super().__init__(f"HTTP {status} for {url}")
        self.url = url
        self.status = status
        self.body = body


@dataclass
class Fetched:
    """Result of a polite fetch. ``content`` is empty for streamed downloads."""

    url: str
    status: int  # HTTP status of the *network* response (304 when revalidated)
    content: bytes
    headers: dict[str, str]
    from_cache: bool = False
    path: Path | None = None  # set by download()

    @property
    def etag(self) -> str | None:
        return self.headers.get("etag")

    @property
    def last_modified(self) -> str | None:
        return self.headers.get("last-modified")

    @property
    def not_modified(self) -> bool:
        return self.status == 304

    def json(self) -> Any:
        return json.loads(self.content)


def parse_retry_after(value: str | None, now: float | None = None) -> float | None:
    """Return seconds to wait from a Retry-After header (delta-seconds or HTTP-date)."""
    if not value:
        return None
    value = value.strip()
    try:
        return max(0.0, float(value))
    except ValueError:
        pass
    try:
        dt = email.utils.parsedate_to_datetime(value)
    except (TypeError, ValueError):
        return None
    if dt is None:
        return None
    now = time.time() if now is None else now
    return max(0.0, dt.timestamp() - now)


class HostRateLimiter:
    """Minimum interval between requests per host. Thread-safe."""

    def __init__(
        self,
        rate_per_s: Mapping[str, float] | None = None,
        default_rate: float = 2.0,
        clock: Callable[[], float] = time.monotonic,
        sleep: Callable[[float], None] = time.sleep,
    ) -> None:
        self.rate_per_s = dict(rate_per_s or {})
        self.default_rate = default_rate
        self.extra_delay: dict[str, float] = {}  # e.g. robots Crawl-delay
        self.clock = clock
        self.sleep = sleep
        self._next: dict[str, float] = {}
        self._lock = threading.Lock()

    def interval(self, host: str) -> float:
        rate = self.rate_per_s.get(host, self.default_rate)
        base = 1.0 / rate if rate and rate > 0 else 0.0
        return max(base, self.extra_delay.get(host, 0.0))

    def wait(self, host: str) -> float:
        with self._lock:
            now = self.clock()
            start = max(now, self._next.get(host, now))
            self._next[host] = start + self.interval(host)
        delay = start - now
        if delay > 0:
            self.sleep(delay)
        return delay


class PoliteClient:
    def __init__(
        self,
        user_agent: str,
        *,
        rate_per_s: Mapping[str, float] | None = None,
        default_rate: float = 2.0,
        timeout: float = 60.0,
        max_retries: int = 5,
        backoff_base: float = 1.0,
        backoff_max: float = 60.0,
        max_retry_after: float = 300.0,
        cache_dir: Path | str | None = None,
        respect_robots: bool = True,
        transport: httpx.BaseTransport | None = None,
        sleep: Callable[[float], None] = time.sleep,
        clock: Callable[[], float] = time.monotonic,
        rng: random.Random | None = None,
        log: Callable[[str], None] | None = None,
    ) -> None:
        if "@" in user_agent:
            raise ValueError("User-Agent must not contain an email address")
        self.user_agent = user_agent
        self.max_retries = max_retries
        self.backoff_base = backoff_base
        self.backoff_max = backoff_max
        self.max_retry_after = max_retry_after
        self.cache_dir = Path(cache_dir) if cache_dir else None
        self.respect_robots = respect_robots
        self.sleep = sleep
        self.rng = rng or random.Random()
        self.log = log or (lambda msg: None)
        self.limiter = HostRateLimiter(rate_per_s, default_rate, clock=clock, sleep=sleep)
        self._robots: dict[str, urllib.robotparser.RobotFileParser | None] = {}
        self._robots_lock = threading.Lock()
        self.stats = {"requests": 0, "retries": 0, "not_modified": 0, "slept_s": 0.0}
        self._client = httpx.Client(
            headers={"User-Agent": user_agent, "Accept-Encoding": "gzip, deflate"},
            timeout=httpx.Timeout(timeout, connect=min(timeout, 30.0)),
            follow_redirects=True,
            transport=transport,
        )

    @classmethod
    def from_config(cls, cfg: Any, **overrides: Any) -> "PoliteClient":
        http = cfg.get("http", {}) or {}
        kw: dict[str, Any] = dict(
            rate_per_s=http.get("rate_per_s", {}),
            default_rate=float(http.get("default_rate_per_s", 2.0)),
            timeout=float(http.get("timeout_s", 60.0)),
            max_retries=int(http.get("max_retries", 5)),
            backoff_base=float(http.get("backoff_base_s", 1.0)),
            backoff_max=float(http.get("backoff_max_s", 60.0)),
            max_retry_after=float(http.get("max_retry_after_s", 300.0)),
            cache_dir=cfg.cache_dir,
        )
        kw.update(overrides)
        return cls(cfg.user_agent, **kw)

    # -- context management ---------------------------------------------
    def close(self) -> None:
        self._client.close()

    def __enter__(self) -> "PoliteClient":
        return self

    def __exit__(self, *exc: object) -> None:
        self.close()

    # -- robots ---------------------------------------------------------
    def _robots_for(self, url: str) -> urllib.robotparser.RobotFileParser | None:
        parts = urlsplit(url)
        origin = f"{parts.scheme}://{parts.netloc}"
        with self._robots_lock:
            if origin in self._robots:
                return self._robots[origin]
        rp: urllib.robotparser.RobotFileParser | None
        robots_url = origin + "/robots.txt"
        try:
            resp = self._send("GET", robots_url, check_robots=False, retry_statuses=frozenset())
            status, text = resp.status_code, resp.text
        except HTTPStatusError as e:
            status, text = e.status, ""
        except httpx.TransportError:
            status, text = 599, ""
        rp = urllib.robotparser.RobotFileParser(robots_url)
        if 200 <= status < 300:
            rp.parse(text.splitlines())
            delay = rp.crawl_delay(self.user_agent)
            if delay:
                self.limiter.extra_delay[parts.hostname or ""] = float(delay)
        elif 400 <= status < 500:
            rp = None  # RFC 9309: robots.txt unavailable -> no restrictions
        else:
            rp.disallow_all = True  # unreachable -> assume complete disallow
        with self._robots_lock:
            self._robots[origin] = rp
        return rp

    def allowed(self, url: str) -> bool:
        if not self.respect_robots:
            return True
        rp = self._robots_for(url)
        return True if rp is None else rp.can_fetch(self.user_agent, url)

    # -- cache ----------------------------------------------------------
    @staticmethod
    def cache_key(method: str, url: str, params: Mapping[str, Any] | None, body: bytes | None) -> str:
        h = hashlib.sha256()
        h.update(method.upper().encode())
        h.update(b"\0" + url.encode())
        if params:
            h.update(b"\0" + urlencode(sorted(params.items()), doseq=True).encode())
        if body:
            h.update(b"\0" + body)
        return h.hexdigest()

    def _cache_paths(self, key: str) -> tuple[Path, Path] | None:
        if not self.cache_dir:
            return None
        d = self.cache_dir / key[:2]
        return d / f"{key}.body", d / f"{key}.json"

    def _cache_load(self, key: str) -> tuple[bytes, dict[str, Any]] | None:
        paths = self._cache_paths(key)
        if not paths or not paths[0].exists() or not paths[1].exists():
            return None
        return paths[0].read_bytes(), json.loads(paths[1].read_text())

    def _cache_store(self, key: str, url: str, content: bytes, headers: Mapping[str, str]) -> None:
        paths = self._cache_paths(key)
        if not paths:
            return
        paths[0].parent.mkdir(parents=True, exist_ok=True)
        keep = {k: v for k, v in headers.items() if k in ("etag", "last-modified", "content-type", "date")}
        tmp = paths[0].with_suffix(".tmp")
        tmp.write_bytes(content)
        tmp.replace(paths[0])
        paths[1].write_text(json.dumps({"url": url, "headers": keep, "stored_at": time.time()}))

    # -- core send with retries -------------------------------------------
    def _backoff(self, attempt: int, retry_after: float | None) -> float:
        if retry_after is not None:
            return min(retry_after, self.max_retry_after)
        expo = min(self.backoff_max, self.backoff_base * (2**attempt))
        return expo * (0.5 + 0.5 * self.rng.random())  # "equal jitter"

    def _send(
        self,
        method: str,
        url: str,
        *,
        params: Mapping[str, Any] | None = None,
        data: Mapping[str, Any] | None = None,
        headers: Mapping[str, str] | None = None,
        check_robots: bool = True,
        retry_statuses: Iterable[int] = RETRY_STATUSES,
        stream_to: Path | None = None,
        ok_statuses: Iterable[int] = (304,),
    ) -> httpx.Response:
        if check_robots and not self.allowed(url):
            raise RobotsDisallowed(f"robots.txt disallows {url}")
        retry_statuses = frozenset(retry_statuses)
        host = urlsplit(url).hostname or ""
        attempt = 0
        while True:
            self.stats["slept_s"] += self.limiter.wait(host)
            self.stats["requests"] += 1
            try:
                if stream_to is not None:
                    with self._client.stream(method, url, params=params, data=data, headers=headers) as resp:
                        if resp.status_code == 200:
                            stream_to.parent.mkdir(parents=True, exist_ok=True)
                            with open(stream_to, "wb") as fh:
                                for chunk in resp.iter_bytes(1 << 20):
                                    fh.write(chunk)
                        else:
                            resp.read()
                else:
                    resp = self._client.request(method, url, params=params, data=data, headers=headers)
            except httpx.TransportError as e:
                if attempt >= self.max_retries:
                    raise
                delay = self._backoff(attempt, None)
                self.log(f"transport error {type(e).__name__} on {url}; retry in {delay:.1f}s")
            else:
                status = resp.status_code
                if 200 <= status < 300 or status in frozenset(ok_statuses):
                    return resp
                if status not in retry_statuses or attempt >= self.max_retries:
                    raise HTTPStatusError(url, status, resp.content if stream_to is None else b"")
                delay = self._backoff(attempt, parse_retry_after(resp.headers.get("retry-after")))
                self.log(f"HTTP {status} on {url}; retry in {delay:.1f}s")
            attempt += 1
            self.stats["retries"] += 1
            self.stats["slept_s"] += delay
            self.sleep(delay)

    # -- public API -------------------------------------------------------
    def request(
        self,
        method: str,
        url: str,
        *,
        params: Mapping[str, Any] | None = None,
        data: Mapping[str, Any] | None = None,
        headers: Mapping[str, str] | None = None,
        use_cache: bool = True,
        retry_statuses: Iterable[int] = RETRY_STATUSES,
    ) -> Fetched:
        body = urlencode(sorted(data.items())).encode() if data else None
        key = self.cache_key(method, url, params, body)
        cached = self._cache_load(key) if use_cache else None
        hdrs = dict(headers or {})
        if cached:
            ch = cached[1].get("headers", {})
            if ch.get("etag"):
                hdrs["If-None-Match"] = ch["etag"]
            if ch.get("last-modified"):
                hdrs["If-Modified-Since"] = ch["last-modified"]
        resp = self._send(method, url, params=params, data=data, headers=hdrs, retry_statuses=retry_statuses)
        rh = {k.lower(): v for k, v in resp.headers.items()}
        if resp.status_code == 304:
            if not cached:
                raise HTTPStatusError(url, 304)
            self.stats["not_modified"] += 1
            merged = {**cached[1].get("headers", {}), **{k: v for k, v in rh.items() if k in ("etag", "last-modified")}}
            return Fetched(str(resp.url), 304, cached[0], merged, from_cache=True)
        content = resp.content
        if use_cache:
            self._cache_store(key, url, content, rh)
        return Fetched(str(resp.url), resp.status_code, content, rh)

    def get(self, url: str, **kw: Any) -> Fetched:
        return self.request("GET", url, **kw)

    def post(self, url: str, data: Mapping[str, Any], **kw: Any) -> Fetched:
        return self.request("POST", url, data=data, **kw)

    def download(
        self,
        url: str,
        dest: Path,
        *,
        etag: str | None = None,
        last_modified: str | None = None,
        headers: Mapping[str, str] | None = None,
    ) -> Fetched:
        """Stream a (large) file to ``dest`` without holding it in memory or caching it.

        Pass the ``etag``/``last_modified`` you saw last time to make it conditional;
        on 304 nothing is written and ``Fetched.not_modified`` is True.
        """
        hdrs = dict(headers or {})
        if etag:
            hdrs["If-None-Match"] = etag
        if last_modified:
            hdrs["If-Modified-Since"] = last_modified
        tmp = dest.with_name(dest.name + ".part")
        resp = self._send("GET", url, headers=hdrs, stream_to=tmp)
        rh = {k.lower(): v for k, v in resp.headers.items()}
        if resp.status_code == 304:
            self.stats["not_modified"] += 1
            tmp.unlink(missing_ok=True)
            return Fetched(str(resp.url), 304, b"", rh)
        shutil.move(tmp, dest)
        return Fetched(str(resp.url), resp.status_code, b"", rh, path=dest)
