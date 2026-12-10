import pytest

pytestmark = pytest.mark.django_db

PAIR_URL = "/api/token/pair"
REFRESH_URL = "/api/token/refresh"
VERIFY_URL = "/api/token/verify"
REGISTER_URL = "/api/users"


@pytest.fixture(autouse=True)
def _low_rates(settings):
    settings.THROTTLE_LOGIN = "3/min"
    settings.THROTTLE_SIGNUP = "2/hour"


def _login(client, email="nobody@example.com", pw="wrong", ip=None):
    extra = {"REMOTE_ADDR": ip} if ip else {}
    return client.post(
        PAIR_URL, {"email": email, "password": pw}, content_type="application/json", **extra
    )


def _register(client, n, ip=None):
    extra = {"REMOTE_ADDR": ip} if ip else {}
    return client.post(
        REGISTER_URL,
        {"email": f"new{n}@example.com", "password": "S3nh@-F0rte-123", "name": "New"},
        content_type="application/json",
        **extra,
    )


def test_login_is_throttled_with_429(client):
    for _ in range(3):
        assert _login(client).status_code == 401
    response = _login(client)
    assert response.status_code == 429
    assert set(response.json()) == {"detail"}
    assert isinstance(response.json()["detail"], str)
    assert "Retry-After" in response


def test_successful_logins_count_too(client, user, password):
    for _ in range(3):
        assert _login(client, user.email, password).status_code == 200
    assert _login(client, user.email, password).status_code == 429


def test_signup_is_throttled_with_429(client):
    assert _register(client, 1).status_code == 201
    assert _register(client, 2).status_code == 201
    response = _register(client, 3)
    assert response.status_code == 429
    assert set(response.json()) == {"detail"}


def test_refresh_shares_the_login_bucket(client):
    for _ in range(2):
        assert _login(client).status_code == 401
    refresh = {"refresh": "invalid"}
    assert client.post(REFRESH_URL, refresh, content_type="application/json").status_code == 401
    # 3 attempts used (2 pair + 1 refresh): both endpoints are now blocked.
    assert client.post(REFRESH_URL, refresh, content_type="application/json").status_code == 429
    assert _login(client).status_code == 429


def test_login_and_signup_buckets_are_independent(client):
    for _ in range(4):
        _login(client)
    assert _register(client, 1).status_code == 201


def test_verify_is_not_throttled(client):
    for _ in range(5):
        response = client.post(VERIFY_URL, {"token": "x"}, content_type="application/json")
        assert response.status_code != 429


def test_authenticated_endpoints_are_not_throttled(api_client):
    for _ in range(10):
        assert api_client.get("/api/users/me").status_code == 200


def test_each_ip_has_its_own_bucket(client):
    for _ in range(3):
        _login(client, ip="10.0.0.1")
    assert _login(client, ip="10.0.0.1").status_code == 429
    assert _login(client, ip="10.0.0.2").status_code == 401


def test_x_forwarded_for_is_ignored_by_default(client):
    for _ in range(3):
        _login(client, ip="10.0.0.1")
    response = client.post(
        PAIR_URL,
        {"email": "a@example.com", "password": "x"},
        content_type="application/json",
        REMOTE_ADDR="10.0.0.1",
        HTTP_X_FORWARDED_FOR="203.0.113.9",
    )
    assert response.status_code == 429


def test_throttle_is_thread_safe_on_a_shared_instance(settings):
    from concurrent.futures import ThreadPoolExecutor

    from django.test import RequestFactory

    from api.throttling import LoginThrottle

    settings.THROTTLE_LOGIN = "5/min"
    throttle = LoginThrottle()  # one instance, like Ninja's per-route instance
    ips = [f"10.1.0.{n}" for n in range(8)]

    def attempt(ip):
        request = RequestFactory().post(PAIR_URL, REMOTE_ADDR=ip)
        allowed = throttle.allow_request(request)
        return ip, allowed, throttle.wait()

    # 8 attempts per IP, interleaved across threads: 5 allowed, 3 denied for each.
    jobs = [ip for _ in range(8) for ip in ips]
    with ThreadPoolExecutor(max_workers=16) as pool:
        results = list(pool.map(attempt, jobs))

    for ip in ips:
        allowed = [ok for i, ok, _ in results if i == ip]
        assert allowed.count(True) == 5
        assert allowed.count(False) == 3
        assert all(w is not None and 0 < w <= 60 for i, ok, w in results if i == ip and not ok)
        assert all(w is None for i, ok, w in results if i == ip and ok)


def test_rate_none_disables_throttling(client, settings):
    settings.THROTTLE_LOGIN = None
    for _ in range(5):
        assert _login(client).status_code == 401


def test_requests_are_allowed_again_after_the_window(client, monkeypatch):
    from api.throttling import LoginThrottle

    now = [1000.0]
    monkeypatch.setattr(LoginThrottle, "timer", lambda self=None: now[0])
    for _ in range(3):
        assert _login(client).status_code == 401
    assert _login(client).status_code == 429
    now[0] += 61
    assert _login(client).status_code == 401
