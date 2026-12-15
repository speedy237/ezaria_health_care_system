"""Client HTTP poli : limitation de debit, retry avec backoff exponentiel, redaction des cles."""

from __future__ import annotations

import random
import re
import time
from collections.abc import Callable
from typing import Any

import httpx

from . import USER_AGENT

RETRY_STATUS = {408, 425, 429, 500, 502, 503, 504}
_SECRET_PARAM = re.compile(r"(api_key|apikey|key|token)=[^&]+", re.IGNORECASE)


def redact(url: str) -> str:
    """Retire les secrets d'une URL avant journalisation ou manifeste."""
    return _SECRET_PARAM.sub(r"\1=REDACTED", url)


class FetchError(RuntimeError):
    pass


class PoliteClient:
    def __init__(
        self,
        rate_per_s: float | None = 3.0,
        max_retries: int = 5,
        backoff_base: float = 1.0,
        backoff_max: float = 60.0,
        timeout: float = 60.0,
        transport: httpx.BaseTransport | None = None,
        sleep: Callable[[float], None] = time.sleep,
    ) -> None:
        self.min_interval = 1.0 / rate_per_s if rate_per_s else 0.0
        self.max_retries = max_retries
        self.backoff_base = backoff_base
        self.backoff_max = backoff_max
        self._sleep = sleep
        self._last = 0.0
        self.requests_made = 0
        self.client = httpx.Client(
            headers={"User-Agent": USER_AGENT},
            timeout=timeout,
            follow_redirects=True,
            transport=transport,
        )

    def close(self) -> None:
        self.client.close()

    def __enter__(self) -> PoliteClient:
        return self

    def __exit__(self, *exc: object) -> None:
        self.close()

    def _throttle(self) -> None:
        wait = self.min_interval - (time.monotonic() - self._last)
        if wait > 0:
            self._sleep(wait)
        self._last = time.monotonic()

    def _backoff(self, attempt: int, retry_after: str | None) -> float:
        if retry_after:
            try:
                return min(float(retry_after), self.backoff_max)
            except ValueError:
                pass
        delay = self.backoff_base * (2 ** attempt)
        return min(delay + random.uniform(0, self.backoff_base), self.backoff_max)

    def get(
        self,
        url: str,
        params: dict[str, Any] | None = None,
        *,
        require_body: bool = True,
        method: str = "GET",
        data: dict[str, Any] | None = None,
    ) -> httpx.Response:
        """GET (ou POST formulaire) avec retry sur erreurs transitoires et corps vides."""
        last_error: str = ""
        for attempt in range(self.max_retries + 1):
            self._throttle()
            self.requests_made += 1
            try:
                resp = self.client.request(method, url, params=params, data=data)
            except httpx.TransportError as exc:
                last_error = f"{type(exc).__name__}: {exc}"
            else:
                if resp.status_code in RETRY_STATUS:
                    last_error = f"HTTP {resp.status_code}"
                    if attempt < self.max_retries:
                        self._sleep(self._backoff(attempt, resp.headers.get("Retry-After")))
                        continue
                elif resp.status_code >= 400:
                    raise FetchError(f"HTTP {resp.status_code} pour {redact(str(resp.url))}")
                elif require_body and not resp.content.strip():
                    # Observe sur Europe PMC : reponse 200 vide intermittente.
                    last_error = "corps de reponse vide"
                else:
                    return resp
            if attempt < self.max_retries:
                self._sleep(self._backoff(attempt, None))
        raise FetchError(f"echec apres {self.max_retries + 1} tentatives ({last_error}) : {redact(url)}")
