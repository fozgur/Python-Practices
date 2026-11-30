"""Ortak HTTP istemcisi: timeout, exponential backoff ile retry, host başına hız sınırı."""
from __future__ import annotations

import logging
import random
import time
from pathlib import Path
from urllib.parse import urlparse

import httpx

log = logging.getLogger(__name__)

RETRY_STATUS = {429, 500, 502, 503, 504}


class Http:
    def __init__(self, timeout_s: float = 60, retries: int = 4, backoff_base_s: float = 2.0,
                 min_interval_s: float = 1.0, headers: dict | None = None):
        self.retries = retries
        self.backoff = backoff_base_s
        self.min_interval = min_interval_s
        self._last: dict[str, float] = {}
        self.client = httpx.Client(
            timeout=timeout_s, follow_redirects=True,
            headers={"User-Agent": "edf/0.1 (expired-domain research)", **(headers or {})},
        )

    @classmethod
    def from_cfg(cls, cfg: dict, **kw) -> "Http":
        h = cfg["http"]
        return cls(h["timeout_s"], h["retries"], h["backoff_base_s"], h["min_interval_s"], **kw)

    def _throttle(self, url: str) -> None:
        host = urlparse(url).netloc
        wait = self._last.get(host, 0) + self.min_interval - time.monotonic()
        if wait > 0:
            time.sleep(wait)
        self._last[host] = time.monotonic()

    def request(self, method: str, url: str, **kw) -> httpx.Response:
        for attempt in range(self.retries + 1):
            self._throttle(url)
            try:
                r = self.client.request(method, url, **kw)
                if r.status_code not in RETRY_STATUS:
                    return r
                err = f"HTTP {r.status_code}"
            except httpx.TransportError as e:
                err = f"{type(e).__name__}: {e}"
            if attempt == self.retries:
                raise RuntimeError(f"{method} {url} failed after {attempt + 1} tries: {err}")
            delay = self.backoff * (2 ** attempt) + random.uniform(0, 1)
            log.warning("%s %s → %s; retry in %.1fs", method, url, err, delay)
            time.sleep(delay)
        raise AssertionError("unreachable")

    def get(self, url: str, **kw) -> httpx.Response:
        return self.request("GET", url, **kw)

    def download(self, url: str, dest: Path) -> int:
        """Dosyayı .part'a stream eder, bitince yerine taşır. Byte sayısını döner."""
        dest.parent.mkdir(parents=True, exist_ok=True)
        tmp = dest.with_suffix(dest.suffix + ".part")
        for attempt in range(self.retries + 1):
            self._throttle(url)
            try:
                with self.client.stream("GET", url) as r:
                    r.raise_for_status()
                    n = 0
                    with open(tmp, "wb") as fh:
                        for chunk in r.iter_bytes(1 << 20):
                            fh.write(chunk)
                            n += len(chunk)
                tmp.replace(dest)
                return n
            except (httpx.TransportError, httpx.HTTPStatusError) as e:
                if attempt == self.retries:
                    raise
                delay = self.backoff * (2 ** attempt) + random.uniform(0, 1)
                log.warning("download %s → %s; retry in %.1fs", url, e, delay)
                time.sleep(delay)
        raise AssertionError("unreachable")
