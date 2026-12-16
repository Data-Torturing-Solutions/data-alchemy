"""PoliteClient behaviour against a local HTTP server (no network)."""

from __future__ import annotations

import threading
import time
from email.utils import formatdate
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

import pytest

from alchemy.nigredo.polite import (
    HostRateLimiter,
    HTTPStatusError,
    PoliteClient,
    RobotsDisallowed,
    parse_retry_after,
)

UA = "data-alchemy-test/0 (+https://example.invalid/repo)"


class State:
    def __init__(self) -> None:
        self.hits: dict[str, int] = {}
        self.headers: list[dict[str, str]] = []
        self.robots_status = 200


def make_handler(state: State):
    class H(BaseHTTPRequestHandler):
        def log_message(self, *a):  # quiet
            pass

        def _send(self, code: int, body: bytes = b"", headers: dict[str, str] | None = None):
            self.send_response(code)
            for k, v in (headers or {}).items():
                self.send_header(k, v)
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            if self.command != "HEAD":
                self.wfile.write(body)

        def do_GET(self):
            path = self.path.split("?")[0]
            state.hits[path] = state.hits.get(path, 0) + 1
            state.headers.append({k.lower(): v for k, v in self.headers.items()})
            n = state.hits[path]
            if path == "/robots.txt":
                if state.robots_status != 200:
                    return self._send(state.robots_status, b"nope")
                return self._send(200, b"User-agent: *\nDisallow: /private\n", {"Content-Type": "text/plain"})
            if path == "/ok":
                return self._send(200, b"hello")
            if path == "/etag":
                if self.headers.get("If-None-Match") == '"v1"':
                    return self._send(304, b"", {"ETag": '"v1"'})
                return self._send(200, b"etag-body", {"ETag": '"v1"', "Last-Modified": formatdate(usegmt=True)})
            if path == "/flaky":  # 503 twice with Retry-After, then OK
                if n <= 2:
                    return self._send(503, b"busy", {"Retry-After": "7"})
                return self._send(200, b"finally")
            if path == "/ratelimited":
                if n == 1:
                    return self._send(429, b"slow down", {"Retry-After": "2"})
                return self._send(200, b"thanks")
            if path == "/always500":
                return self._send(500, b"broken")
            if path == "/notfound":
                return self._send(404, b"missing")
            if path == "/big":
                return self._send(200, b"x" * 300_000, {"ETag": '"big1"'})
            if path == "/private/secret":
                return self._send(200, b"should never be fetched")
            return self._send(404)

        def do_POST(self):
            length = int(self.headers.get("Content-Length", 0))
            body = self.rfile.read(length)
            state.hits["POST " + self.path] = state.hits.get("POST " + self.path, 0) + 1
            return self._send(200, b"echo:" + body)

    return H


@pytest.fixture
def server():
    state = State()
    httpd = ThreadingHTTPServer(("127.0.0.1", 0), make_handler(state))
    t = threading.Thread(target=httpd.serve_forever, daemon=True)
    t.start()
    base = f"http://127.0.0.1:{httpd.server_address[1]}"
    yield base, state
    httpd.shutdown()


def client(tmp_path, sleeps: list[float] | None = None, **kw) -> PoliteClient:
    sl = sleeps if sleeps is not None else []
    kw.setdefault("default_rate", 1000.0)
    return PoliteClient(UA, cache_dir=tmp_path / "cache", sleep=sl.append, **kw)


def test_user_agent_sent_and_no_email(server, tmp_path):
    base, state = server
    with client(tmp_path) as c:
        assert c.get(base + "/ok").content == b"hello"
    assert all(h["user-agent"] == UA for h in state.headers)
    with pytest.raises(ValueError):
        PoliteClient("bot (someone@example.com)")


def test_robots_disallow_is_obeyed(server, tmp_path):
    base, state = server
    with client(tmp_path) as c:
        with pytest.raises(RobotsDisallowed):
            c.get(base + "/private/secret")
        c.get(base + "/ok")
    assert "/private/secret" not in state.hits
    assert state.hits["/robots.txt"] == 1  # fetched once per host


def test_robots_404_means_allowed_and_5xx_means_disallowed(server, tmp_path):
    base, state = server
    state.robots_status = 404
    with client(tmp_path) as c:
        assert c.get(base + "/private/secret").status == 200
    state.robots_status = 503
    with client(tmp_path) as c:
        with pytest.raises(RobotsDisallowed):
            c.get(base + "/ok")


def test_retry_after_is_honoured(server, tmp_path):
    base, state = server
    sleeps: list[float] = []
    with client(tmp_path, sleeps) as c:
        f = c.get(base + "/flaky")
    assert f.content == b"finally"
    assert state.hits["/flaky"] == 3
    assert sleeps.count(7.0) == 2
    sleeps.clear()
    with client(tmp_path, sleeps) as c:
        assert c.get(base + "/ratelimited").content == b"thanks"
    assert 2.0 in sleeps


def test_exponential_backoff_then_give_up(server, tmp_path):
    base, state = server
    sleeps: list[float] = []
    with client(tmp_path, sleeps, max_retries=3, backoff_base=1.0) as c:
        with pytest.raises(HTTPStatusError) as ei:
            c.get(base + "/always500")
    assert ei.value.status == 500
    assert state.hits["/always500"] == 4  # 1 + 3 retries
    backoffs = [s for s in sleeps if s > 0.1]  # ignore tiny rate-limiter waits
    assert len(backoffs) == 3
    # equal jitter: attempt k sleeps in [0.5, 1.0] * 2**k
    for k, s in enumerate(backoffs):
        assert 0.5 * 2**k <= s <= 2**k


def test_no_retry_on_404(server, tmp_path):
    base, state = server
    with client(tmp_path) as c:
        with pytest.raises(HTTPStatusError):
            c.get(base + "/notfound")
    assert state.hits["/notfound"] == 1


def test_retry_after_is_capped(server, tmp_path):
    base, _ = server
    sleeps: list[float] = []
    with client(tmp_path, sleeps, max_retry_after=3.0) as c:
        c.get(base + "/flaky")
    assert max(sleeps) == 3.0


def test_conditional_get_uses_cache(server, tmp_path):
    base, state = server
    with client(tmp_path) as c:
        first = c.get(base + "/etag")
        second = c.get(base + "/etag")
        assert c.stats["not_modified"] == 1
    assert first.status == 200 and not first.from_cache
    assert second.status == 304 and second.from_cache and second.content == b"etag-body"
    assert second.etag == '"v1"'
    etag_reqs = [h for h in state.headers if h.get("if-none-match")]
    assert etag_reqs and etag_reqs[-1]["if-none-match"] == '"v1"'


def test_post_body_is_sent_and_cached_separately(server, tmp_path):
    base, _ = server
    with client(tmp_path) as c:
        a = c.post(base + "/echo", data={"poly": "1,2:3,4", "date": "2026-01"})
        b = c.post(base + "/echo", data={"poly": "5,6:7,8", "date": "2026-01"})
    assert a.content != b.content
    assert b"poly=1%2C2%3A3%2C4" in a.content


def test_download_streams_and_is_conditional(server, tmp_path):
    base, _ = server
    dest = tmp_path / "out.bin"
    with client(tmp_path) as c:
        f = c.download(base + "/big", dest)
    assert dest.stat().st_size == 300_000 and f.etag == '"big1"'
    assert not (tmp_path / "out.bin.part").exists()


def test_rate_limiter_spaces_requests_per_host():
    now = [0.0]
    slept: list[float] = []

    def sleep(s: float) -> None:
        slept.append(s)
        now[0] += s

    lim = HostRateLimiter({"a.example": 2.0}, default_rate=10.0, clock=lambda: now[0], sleep=sleep)
    for _ in range(3):
        lim.wait("a.example")
    lim.wait("b.example")  # other host is not delayed by a.example
    assert slept == [0.5, 0.5]
    lim.extra_delay["a.example"] = 5.0  # robots Crawl-delay wins when larger
    lim.wait("a.example")
    assert slept[-1] == pytest.approx(0.5)  # previous interval still applies to this call
    lim.wait("a.example")
    assert slept[-1] == pytest.approx(5.0)


def test_real_rate_limit_timing(server, tmp_path):
    base, _ = server
    c = PoliteClient(UA, default_rate=20.0, respect_robots=False)
    t0 = time.monotonic()
    for _ in range(5):
        c.get(base + "/ok", use_cache=False)
    assert time.monotonic() - t0 >= 4 / 20.0 - 0.01
    c.close()


def test_parse_retry_after():
    assert parse_retry_after("120") == 120.0
    assert parse_retry_after(None) is None
    assert parse_retry_after("garbage") is None
    now = time.time()
    assert 59 <= parse_retry_after(formatdate(now + 60, usegmt=True), now=now) <= 61
