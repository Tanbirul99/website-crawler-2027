"""Job API contract tests: the full pipeline against the mocked mini-site."""

import asyncio
import time

import pytest
import respx
from fastapi.testclient import TestClient

from app.config import CrawlConfig, ExtractConfig, JobsConfig, Settings
from app.main import create_app
from app.summarize.providers.base import QuotaError
from app.summarize.providers.fake import FakeProvider
from tests.conftest import make_resolver
from tests.test_engine import SITE, mount_minisite

FAST_CRAWL = CrawlConfig(
    min_delay_s=0.0,
    max_crawl_delay_s=0.01,
    time_budget_s=10.0,
    extract=ExtractConfig(jina_enabled=False),
)


def make_client(resolver=None, providers=None, **jobs) -> TestClient:
    settings = Settings(crawl=FAST_CRAWL, jobs=JobsConfig(**jobs))
    app = create_app(
        settings,
        resolver=resolver or make_resolver({"www.shop.example": ["10.0.0.1"]}),
        providers=providers,
    )
    return TestClient(app)


def wait_until_finished(client: TestClient, job_id: str, timeout: float = 10.0) -> dict:
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        status = client.get(f"/api/jobs/{job_id}").json()
        if status["state"] in {"completed", "completed_partial", "failed"}:
            return status
        time.sleep(0.02)
    raise AssertionError("job did not finish")


def never_resolves():
    async def resolve(host: str, port: int) -> list[str]:
        await asyncio.sleep(3600)
        return []

    return resolve


def no_network():
    async def resolve(host: str, port: int) -> list[str]:
        raise AssertionError("network used")

    return resolve


def test_job_runs_to_completed_and_returns_the_kb() -> None:
    with respx.mock(assert_all_called=False) as router, make_client() as client:
        mount_minisite(router)
        created = client.post("/api/jobs", json={"url": f"{SITE}/", "generate_report": False})
        assert created.status_code == 202
        body = created.json()
        assert body["state"] == "queued"
        assert created.headers["location"] == body["status_url"] == f"/api/jobs/{body['job_id']}"

        status = wait_until_finished(client, body["job_id"])
        assert status["state"] == "completed"
        assert status["error"] is None and status["result_ready"]
        assert status["progress"]["pages_done"] == 10
        assert status["progress"]["pages_total_estimate"] == 15
        assert [t["stage"] for t in status["timings"]] == ["crawling", "building_kb"]

        result = client.get(body["result_url"])
    assert result.status_code == 200
    data = result.json()
    assert data["report"] is None and data["state"] == "completed"
    kb = data["kb"]
    assert kb["site"]["host"] == "shop.example"
    assert len(kb["pages"]) == 10 and kb["chunks"] and kb["llms_txt"].startswith("# ")


def test_without_llm_keys_a_report_request_ends_completed_partial() -> None:
    with respx.mock(assert_all_called=False) as router, make_client() as client:
        mount_minisite(router)
        job_id = client.post("/api/jobs", json={"url": "shop.example"}).json()["job_id"]
        status = wait_until_finished(client, job_id)
        result = client.get(f"/api/jobs/{job_id}/result")
    assert result.status_code == 200 and result.json()["report"] is None
    assert status["state"] == "completed_partial"
    assert status["url"] == f"{SITE}/"  # scheme added, URL normalized
    assert any("no AI provider is configured" in w for w in status["warnings"])
    assert status["timings"][-1]["stage"] == "summarizing"


def fake_chain(record: dict):
    def factory(config, client, byok):
        record["byok"] = byok
        chain = [FakeProvider("gemini", errors=[QuotaError("gemini", "HTTP 429")])]
        return [*chain, FakeProvider("groq")]

    return factory


def test_job_with_report_completes_and_falls_back_to_the_next_provider() -> None:
    record: dict = {}
    with (
        respx.mock(assert_all_called=False) as router,
        make_client(providers=fake_chain(record)) as client,
    ):
        mount_minisite(router)
        job_id = client.post("/api/jobs", json={"url": "shop.example", "language": "bn"}).json()[
            "job_id"
        ]
        status = wait_until_finished(client, job_id)
        report = client.get(f"/api/jobs/{job_id}/result").json()["report"]
    assert status["state"] == "completed", status
    assert any("gemini was rate limited" in w for w in status["warnings"])
    assert record["byok"] is None
    assert report["language"] == "bn" and report["meta"]["provider"] == "groq"
    assert report["sources"][0]["id"] == "S1" and report["meta"]["pages_used"] == 10
    assert "উদাহরণ" in report["overview"][0]["text"]


def test_byok_key_reaches_the_provider_factory_and_never_the_logs(
    capsys: pytest.CaptureFixture[str],
) -> None:
    record: dict = {}
    secret = "sk-ant-api03-SECRETSECRETSECRET"  # noqa: S105 - fake key
    with (
        respx.mock(assert_all_called=False) as router,
        make_client(providers=fake_chain(record)) as client,
    ):
        mount_minisite(router)
        job_id = client.post(
            "/api/jobs",
            json={"url": "shop.example"},
            headers={"X-LLM-Provider": "Claude", "X-LLM-Key": secret},
        ).json()["job_id"]
        wait_until_finished(client, job_id)
        job = client.app.state.store.get(job_id)
    assert record["byok"].provider == "claude" and record["byok"].key == secret
    assert job.byok is None  # wiped after use
    assert secret not in repr(record["byok"])
    assert secret not in capsys.readouterr().out


@pytest.mark.parametrize(
    ("url", "code"),
    [
        ("not a url", "invalid_url"),
        ("ftp://shop.example/", "invalid_url"),
        ("http://localhost:8000/", "blocked_url"),
        ("http://127.0.0.1/", "blocked_url"),
        ("https://[::1]/", "blocked_url"),
        ("http://169.254.169.254/latest/meta-data/", "blocked_url"),
        ("https://user:pass@shop.example/", "blocked_url"),
        ("https://intranet/", "blocked_url"),
        ("https://shop.example:8443/", "blocked_url"),
    ],
)
def test_bad_urls_are_rejected_without_network_access(url: str, code: str) -> None:
    with make_client(resolver=no_network()) as client:
        response = client.post("/api/jobs", json={"url": url})
        limits = client.get("/api/limits").json()
    assert response.status_code == 400
    assert response.json()["error"]["code"] == code
    assert limits["server_key"]["used"] == 0  # rejected jobs do not count


@pytest.mark.parametrize(
    "body",
    [
        {"url": "https://shop.example/", "max_pages": 26},
        {"url": "https://shop.example/", "max_depth": 4},
        {"url": "https://shop.example/", "language": "fr"},
        {"url": "https://shop.example/", "surprise": 1},
        {},
    ],
)
def test_invalid_request_bodies(body: dict) -> None:
    with make_client() as client:
        response = client.post("/api/jobs", json=body)
    assert response.status_code == 400
    assert response.json()["error"]["code"] == "invalid_request"


def test_byok_needs_a_known_provider() -> None:
    with make_client(resolver=never_resolves()) as client:
        bad = client.post(
            "/api/jobs",
            json={"url": "https://shop.example/"},
            headers={"X-LLM-Key": "sk-test", "X-LLM-Provider": "openai"},
        )
        good = client.post(
            "/api/jobs",
            json={"url": "https://shop.example/"},
            headers={"X-LLM-Key": "sk-test", "X-LLM-Provider": "Claude"},
        )
        limits = client.get("/api/limits").json()
    assert bad.status_code == 400 and bad.json()["error"]["code"] == "invalid_request"
    assert good.status_code == 202
    assert limits["byok"]["used"] == 1 and limits["server_key"]["used"] == 0


def test_sixth_server_key_job_in_a_day_is_rate_limited() -> None:
    with make_client(resolver=never_resolves(), max_concurrent=10) as client:
        for _ in range(5):
            assert (
                client.post("/api/jobs", json={"url": "https://shop.example/"}).status_code == 202
            )
        limited = client.post("/api/jobs", json={"url": "https://shop.example/"})
        # The BYOK / no-report bucket is separate.
        other = client.post(
            "/api/jobs", json={"url": "https://shop.example/", "generate_report": False}
        )
        limits = client.get("/api/limits").json()
    assert limited.status_code == 429
    assert limited.json()["error"]["code"] == "rate_limited"
    assert 0 < int(limited.headers["retry-after"]) <= 86400
    assert other.status_code == 202
    assert limits["server_key"] == {"limit": 5, "used": 5, "remaining": 0}
    assert limits["byok"]["used"] == 1


def test_forwarded_for_is_used_only_when_trusted() -> None:
    url = {"url": "https://shop.example/"}
    with make_client(
        resolver=never_resolves(), max_concurrent=10, trust_forwarded_for=True
    ) as client:
        for _ in range(5):
            client.post("/api/jobs", json=url, headers={"X-Forwarded-For": "203.0.113.7"})
        # A forged entry on the left does not give the same client a fresh quota.
        forged = {"X-Forwarded-For": "198.51.100.99, 203.0.113.7"}
        assert client.post("/api/jobs", json=url, headers=forged).status_code == 429
        assert (
            client.post(
                "/api/jobs", json=url, headers={"X-Forwarded-For": "203.0.113.8"}
            ).status_code
            == 202
        )
    with make_client(resolver=never_resolves(), max_concurrent=10) as client:
        for i in range(5):
            client.post("/api/jobs", json=url, headers={"X-Forwarded-For": f"203.0.113.{i}"})
        # Not trusted: the forged header changes nothing, all jobs count for one client.
        assert (
            client.post(
                "/api/jobs", json=url, headers={"X-Forwarded-For": "198.51.100.1"}
            ).status_code
            == 429
        )


def test_third_concurrent_job_gets_server_busy() -> None:
    with make_client(resolver=never_resolves()) as client:
        first = client.post("/api/jobs", json={"url": "https://shop.example/"})
        second = client.post("/api/jobs", json={"url": "https://shop.example/"})
        third = client.post("/api/jobs", json={"url": "https://shop.example/"})
        running = client.get(f"/api/jobs/{first.json()['job_id']}")
        not_ready = client.get(f"/api/jobs/{first.json()['job_id']}/result")
        limits = client.get("/api/limits").json()
    assert first.status_code == second.status_code == 202
    assert third.status_code == 503
    assert third.json()["error"]["code"] == "server_busy"
    assert third.headers["retry-after"] == "30"
    assert limits["server_key"]["used"] == 2  # the refused job is not counted
    assert running.json()["state"] == "crawling"
    assert not_ready.status_code == 409 and not_ready.json()["error"]["code"] == "job_not_ready"


def test_failed_job_reports_its_error() -> None:
    with respx.mock(assert_all_called=False) as router, make_client() as client:
        router.get(f"{SITE}/robots.txt").respond(503)
        job_id = client.post("/api/jobs", json={"url": f"{SITE}/"}).json()["job_id"]
        status = wait_until_finished(client, job_id)
        result = client.get(f"/api/jobs/{job_id}/result")
    assert status["state"] == "failed"
    assert status["error"]["code"] == "robots_disallowed"
    assert result.status_code == 409
    assert result.json()["error"] == {
        "code": "job_failed",
        "message": status["error"]["message"],
    }


def test_dns_to_private_address_fails_the_job() -> None:
    resolver = make_resolver({"shop.example": ["192.168.1.10"]})
    with make_client(resolver=resolver) as client:
        job_id = client.post("/api/jobs", json={"url": f"{SITE}/"}).json()["job_id"]
        status = wait_until_finished(client, job_id)
    assert status["error"]["code"] == "blocked_url"


def test_unknown_job_and_route_use_the_error_shape() -> None:
    with make_client() as client:
        missing = client.get("/api/jobs/does-not-exist")
        route = client.get("/api/nothing-here")
    assert missing.status_code == 404
    assert missing.json() == {"error": {"code": "job_not_found", "message": "No job with this id."}}
    assert route.status_code == 404 and route.json()["error"]["code"] == "not_found"


def test_limits_endpoint() -> None:
    with make_client() as client:
        data = client.get("/api/limits").json()
    assert data["server_key"] == {"limit": 5, "used": 0, "remaining": 5}
    assert data["byok"]["limit"] == 20
    assert data["max_pages_limit"] == 25 and data["max_concurrent_jobs"] == 2
    assert data["job_ttl_minutes"] == 60
    assert data["resets_at"].endswith(("Z", "+00:00"))


def test_cors_exposes_retry_after() -> None:
    settings = Settings(cors_origins=["https://web.example"])
    with TestClient(create_app(settings)) as client:
        response = client.get("/api/limits", headers={"Origin": "https://web.example"})
    exposed = response.headers["access-control-expose-headers"].lower()
    assert "retry-after" in exposed
