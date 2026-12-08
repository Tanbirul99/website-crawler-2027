from fastapi.testclient import TestClient

from app import __version__
from app.config import Settings
from app.main import create_app


def make_client(**settings: object) -> TestClient:
    return TestClient(create_app(Settings(**settings)))


def test_health_returns_ok_and_version() -> None:
    response = make_client().get("/health")

    assert response.status_code == 200
    assert response.json() == {"status": "ok", "version": __version__}


def test_cors_allows_configured_origin() -> None:
    client = make_client(cors_origins=["https://web.example"])

    response = client.get("/health", headers={"Origin": "https://web.example"})

    assert response.headers["access-control-allow-origin"] == "https://web.example"


def test_cors_rejects_unknown_origin() -> None:
    client = make_client(cors_origins=["https://web.example"])

    response = client.get("/health", headers={"Origin": "https://evil.example"})

    assert "access-control-allow-origin" not in response.headers


def test_cors_allows_origin_matching_regex() -> None:
    client = make_client(
        cors_origins=[],
        cors_origin_regex=r"https://website-crawler-2027-.*\.vercel\.app",
    )

    response = client.get(
        "/health", headers={"Origin": "https://website-crawler-2027-abc123.vercel.app"}
    )

    assert (
        response.headers["access-control-allow-origin"]
        == "https://website-crawler-2027-abc123.vercel.app"
    )
