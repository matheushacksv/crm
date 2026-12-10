"""Per-IP throttles for the public, brute-forceable endpoints.

Rates come from Django settings (``THROTTLE_LOGIN`` / ``THROTTLE_SIGNUP``) and are read
on every request, so they can be overridden in tests.

Thread safety: Ninja Extra keeps one throttle instance per route, shared by all threads
(gunicorn runs gthread workers). ``allow_request`` therefore keeps all per-request state
in local variables and never assigns it to ``self``; the only thing stored is the
Retry-After value for ``wait()``, in a ``threading.local`` (Ninja calls ``wait()`` right
after a denial, in the same thread). The cache get/set pair is not atomic, so a burst of
concurrent requests from one IP can undercount slightly; that is acceptable for
brute-force protection.

The client IP comes from ``SimpleRateThrottle.get_ident``: with ``NINJA_EXTRA["NUM_PROXIES"]``
set to 0 (the default) it is ``REMOTE_ADDR``; with N > 0 it is the Nth address from the
right of ``X-Forwarded-For``.
"""

import threading

from django.conf import settings
from django.http import HttpRequest
from ninja_extra.throttling import SimpleRateThrottle


class IPRateThrottle(SimpleRateThrottle):
    """Throttle keyed by client IP only, whether or not the request is authenticated."""

    setting_name: str
    # Class-level on purpose: Ninja deep-copies throttle instances, and thread-locals
    # can't be copied. Each thread calls allow_request then wait() back to back.
    _local = threading.local()

    def get_rate(self) -> str | None:
        return getattr(settings, self.setting_name)

    def allow_request(self, request: HttpRequest) -> bool:
        # Everything below lives in locals; see the module docstring.
        self._local.wait = None
        num_requests, duration = self.parse_rate(self.get_rate())
        if num_requests is None or duration is None:
            return True
        key = self.get_cache_key(request)
        now = self.timer()
        history: list[float] = self.cache.get(key, [])
        while history and history[-1] <= now - duration:
            history.pop()
        if len(history) >= num_requests:
            remaining = duration - (now - history[-1])
            self._local.wait = remaining / float(num_requests - len(history) + 1)
            return False
        history.insert(0, now)
        self.cache.set(key, history, duration)
        return True

    def wait(self) -> float | None:
        return getattr(self._local, "wait", None)

    def get_cache_key(self, request: HttpRequest) -> str:
        return self.cache_format % {"scope": self.scope, "ident": self.get_ident(request)}


class LoginThrottle(IPRateThrottle):
    """Shared by token pair and token refresh: one bucket per IP."""

    scope = "login"
    setting_name = "THROTTLE_LOGIN"


class SignupThrottle(IPRateThrottle):
    scope = "signup"
    setting_name = "THROTTLE_SIGNUP"
