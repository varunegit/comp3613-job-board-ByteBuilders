"""Authorization status tests for publish, notify, and export routes."""

import pytest
from fastapi.testclient import TestClient

from app.main import app
from app.seed import seed

client = TestClient(app)

PASSWORDS = {
    "admin@example.com": "admin-dev",
    "grad.dcit@example.com": "grad-dev",
    "grad.other@example.com": "grad-dev",
    "employer@example.com": "employer-dev",
    "employer2@example.com": "employer-dev",
}


@pytest.fixture(autouse=True)
def fresh_db():
    seed(reset=True)
    yield


def uid(email: str) -> int:
    response = client.post(
        "/api/auth/login",
        json={"email": email, "password": PASSWORDS[email]},
    )
    assert response.status_code == 200
    return response.json()["user"]["id"]


def test_publish_non_admin_returns_403():
    response = client.post(
        "/api/admin/listings/1/publish",
        json={"actor_id": uid("employer@example.com")},
    )

    assert response.status_code == 403


def test_publish_unknown_listing_returns_404():
    response = client.post(
        "/api/admin/listings/9999/publish",
        json={"actor_id": uid("admin@example.com")},
    )

    assert response.status_code == 404


def test_publish_admin_succeeds():
    response = client.post(
        "/api/admin/listings/1/publish",
        json={"actor_id": uid("admin@example.com")},
    )

    assert response.status_code == 200


def test_notify_non_admin_returns_403():
    response = client.post(
        "/api/admin/listings/1/notify",
        json={"actor_id": uid("employer@example.com")},
    )

    assert response.status_code == 403


def test_notify_unknown_listing_returns_404():
    response = client.post(
        "/api/admin/listings/9999/notify",
        json={"actor_id": uid("admin@example.com")},
    )

    assert response.status_code == 404


def test_notify_unpublished_listing_returns_400():
    response = client.post(
        "/api/admin/listings/2/notify",
        json={"actor_id": uid("admin@example.com")},
    )

    assert response.status_code == 400


def test_notify_admin_on_published_listing_returns_200():
    response = client.post(
        "/api/admin/listings/1/notify",
        json={"actor_id": uid("admin@example.com")},
    )

    assert response.status_code == 200


def create_application() -> None:
    response = client.post(
        "/api/graduates/applications",
        json={
            "listing_id": 1,
            "cover_letter": "Demo cover letter",
            "resume_text": "Demo resume",
            "actor_id": uid("grad.dcit@example.com"),
        },
    )
    assert response.status_code == 200


def test_export_admin_succeeds():
    create_application()

    response = client.get(
        "/api/admin/listings/1/export",
        params={"actor_id": uid("admin@example.com")},
    )

    assert response.status_code == 200


def test_export_employer_returns_403_without_applicant_data():
    create_application()

    response = client.get(
        "/api/admin/listings/1/export",
        params={"actor_id": uid("employer@example.com")},
    )

    assert response.status_code == 403
    assert "package" not in response.json()
    assert "applicants" not in response.text


def test_export_graduate_returns_403_without_applicant_data():
    create_application()

    response = client.get(
        "/api/admin/listings/1/export",
        params={"actor_id": uid("grad.dcit@example.com")},
    )

    assert response.status_code == 403
    assert "package" not in response.json()
    assert "applicants" not in response.text


def test_export_unknown_listing_returns_404():
    response = client.get(
        "/api/admin/listings/9999/export",
        params={"actor_id": uid("admin@example.com")},
    )

    assert response.status_code == 404
