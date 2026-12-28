"""Limit the analyses, the only expensive requests, before their photo is even received.

The counters are in memory: they are right for one process, and restart with it.
"""

import ipaddress
import time
from collections import deque

from starlette.datastructures import Headers
from starlette.types import ASGIApp, Receive, Scope, Send

from app.core.errors import error_response

HOUR = 3600
DAY = 24 * HOUR
ANALYSIS_PATHS = {"/api/v1/inspections", "/api/v1/calibration"}


class Quota:
    """At most `limit` hits per key in any window of `seconds`. 0 means no limit."""

    def __init__(self, limit: int, seconds: int) -> None:
        self.limit = limit
        self.seconds = seconds
        self.hits: dict[str, deque[float]] = {}

    def wait(self, key: str, now: float) -> float:
        """Seconds before the next hit is accepted, 0 when it is accepted now."""
        # Forget the old hits of everyone, so that the memory does not grow with the visitors.
        for name, times in list(self.hits.items()):
            while times and times[0] <= now - self.seconds:
                times.popleft()
            if not times:
                del self.hits[name]
        times = self.hits.get(key, ())
        return times[0] + self.seconds - now if self.limit and len(times) >= self.limit else 0

    def add(self, key: str, now: float) -> None:
        if self.limit:
            self.hits.setdefault(key, deque()).append(now)


class RateLimitMiddleware:
    def __init__(
        self, app: ASGIApp, per_client_hourly: int, total_daily: int, client_ip_header: str
    ) -> None:
        self.app = app
        self.client_ip_header = client_ip_header
        self.per_client = Quota(per_client_hourly, HOUR)
        self.total = Quota(total_daily, DAY)

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if (
            scope["type"] == "http"
            and scope["method"] == "POST"
            and scope["path"].rstrip("/") in ANALYSIS_PATHS
        ):
            now = time.monotonic()
            client = self._client(scope)
            wait = max(self.per_client.wait(client, now), self.total.wait("", now))
            if wait:
                response = error_response(
                    429,
                    "TOO_MANY_REQUESTS",
                    "This demonstration limits the number of analyses. Please try again later.",
                    {"Retry-After": str(int(wait) + 1)},
                )
                await response(scope, receive, send)
                return
            self.per_client.add(client, now)
            self.total.add("", now)
        await self.app(scope, receive, send)

    def _client(self, scope: Scope) -> str:
        peer = scope["client"][0] if scope["client"] else ""
        if not self.client_ip_header:
            return peer
        address = Headers(scope=scope).get(self.client_ip_header, peer)
        try:
            ip = ipaddress.ip_address(address.strip())
        except ValueError:
            return peer
        # One subscriber usually owns a whole IPv6 /64: count it as one client.
        return str(ipaddress.ip_network((ip, 64), strict=False)) if ip.version == 6 else str(ip)
