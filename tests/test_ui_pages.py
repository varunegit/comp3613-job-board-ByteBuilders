import pytest
from fastapi.testclient import TestClient
from sqlmodel import Session, select

from app.database import engine
from app.main import app
from app.models.listing import Listing
from app.models.user import User
from app.seed import seed
from app.services import listings


PASSWORDS = {
    "admin": "admin-dev",
    "grad.dcit": "grad-dev",
    "grad.other": "grad-dev",
    "employer": "employer-dev",
    "employer2": "employer-dev",
}


@pytest.fixture(autouse=True)
def fresh_db():
    seed(reset=True)
    yield


@pytest.fixture
def client():
    with TestClient(app, follow_redirects=False) as test_client:
        yield test_client


def sign_in(client: TestClient, username: str) -> None:
    response = client.post(
        "/login",
        data={"username": username, "password": PASSWORDS[username]},
    )
    assert response.status_code == 303


def create_application(client: TestClient) -> int:
    login_response = client.post(
        "/api/auth/login",
        json={"email": "grad.dcit@example.com", "password": "grad-dev"},
    )
    assert login_response.status_code == 200
    application_response = client.post(
        "/api/graduates/applications",
        json={
            "listing_id": 1,
            "cover_letter": "A private cover letter.",
            "resume_text": "A private resume.",
            "actor_id": login_response.json()["user"]["id"],
        },
    )
    assert application_response.status_code == 200
    return application_response.json()["application_id"]


@pytest.mark.parametrize(
    ("username", "expected_heading", "expected_link"),
    [
        ("grad.dcit", "Graduate dashboard", "/jobs"),
        ("employer", "Employer dashboard", "/employer/listings"),
        ("admin", "Administrator dashboard", "/admin/review"),
    ],
)
def test_app_dashboard_is_role_aware(client, username, expected_heading, expected_link):
    sign_in(client, username)

    response = client.get("/app")

    assert response.status_code == 200
    assert expected_heading in response.text
    assert expected_link in response.text


@pytest.mark.parametrize("path", ["/app", "/jobs", "/my-applications"])
def test_graduate_pages_redirect_unauthenticated_users_to_login(client, path):
    response = client.get(path)

    assert response.status_code == 303
    assert response.headers["location"].endswith("/login")


@pytest.mark.parametrize("path", ["/jobs", "/my-applications"])
@pytest.mark.parametrize("username", ["employer", "admin"])
def test_graduate_pages_refuse_other_roles(client, path, username):
    sign_in(client, username)

    response = client.get(path)

    assert response.status_code == 403
    assert "Access denied" in response.text


def test_jobs_page_shows_current_published_listing_and_apply_form(client):
    sign_in(client, "grad.dcit")

    response = client.get("/jobs")

    assert response.status_code == 200
    assert "Junior Software Engineer" in response.text
    assert "Acme Soft" in response.text
    assert "Build APIs and small UIs." in response.text
    assert "2099-12-31" in response.text
    assert "Apply mode: Collect" in response.text
    assert 'name="cover_letter"' in response.text
    assert "QA Intern" not in response.text
    assert "Expired Analyst Role" not in response.text


def test_collect_apply_form_submits_through_the_page(client):
    sign_in(client, "grad.dcit")

    response = client.post(
        "/jobs/apply",
        data={
            "listing_id": "1",
            "cover_letter": "I am interested in this role.",
            "resume_text": "Python and FastAPI experience.",
            "actor_id": "1",
        },
    )

    assert response.status_code == 303
    jobs_response = client.get("/jobs")
    assert "Your application was submitted." in jobs_response.text

    applications_response = client.get("/my-applications")
    assert applications_response.status_code == 200
    assert "Junior Software Engineer" in applications_response.text
    assert "submitted" in applications_response.text


def test_jobs_page_subscribe_button_works_through_page_route(client):
    sign_in(client, "grad.dcit")

    response = client.post("/jobs/subscribe")

    assert response.status_code == 303
    page = client.get("/jobs")
    assert "You are subscribed to job alerts." in page.text


def test_jobs_page_links_external_listing_without_in_app_form(client):
    with Session(engine) as session:
        listing = session.exec(select(Listing).where(Listing.id == 2)).one()
        listing.status = "published"
        session.add(listing)
        session.commit()

    sign_in(client, "grad.dcit")

    response = client.get("/jobs")

    assert response.status_code == 200
    assert "Apply on the company site" in response.text
    assert 'href="https://example.com/apply/qa"' in response.text


def test_external_listing_cannot_be_applied_to_through_page_route(client):
    with Session(engine) as session:
        listing = session.exec(select(Listing).where(Listing.id == 2)).one()
        listing.status = "published"
        session.add(listing)
        session.commit()

    sign_in(client, "grad.dcit")
    response = client.post(
        "/jobs/apply",
        data={"listing_id": "2", "cover_letter": "Apply externally"},
    )

    assert response.status_code == 303
    assert "external listing; apply externally" in client.get("/jobs").text


def test_non_dcit_graduate_sees_ineligibility_and_cannot_subscribe(client):
    sign_in(client, "grad.other")

    page = client.get("/jobs")
    assert page.status_code == 200
    assert "DCIT graduates only" in page.text
    assert "Subscribe to job alerts" not in page.text

    response = client.post("/jobs/subscribe")
    assert response.status_code == 303
    assert "DCIT graduates only" in client.get("/jobs").text


def test_wrong_role_cannot_submit_collect_application(client):
    sign_in(client, "employer")

    response = client.post(
        "/jobs/apply",
        data={"listing_id": "1", "cover_letter": "Not allowed"},
    )

    assert response.status_code == 403
    assert "Access denied" in response.text


def test_unknown_page_uses_friendly_not_found_page(client):
    response = client.get("/page-that-does-not-exist")

    assert response.status_code == 404
    assert "Page not found" in response.text


def test_list_employer_listings_service_filters_by_owner():
    with Session(engine) as session:
        employer = session.exec(select(User).where(User.username == "employer")).one()
        other_employer = session.exec(
            select(User).where(User.username == "employer2")
        ).one()

    employer_titles = {
        row["title"] for row in listings.list_employer_listings(employer.id)
    }
    other_titles = {
        row["title"] for row in listings.list_employer_listings(other_employer.id)
    }

    assert employer_titles == {"Junior Software Engineer", "QA Intern"}
    assert other_titles == {"Expired Analyst Role"}


@pytest.mark.parametrize(
    "path",
    [
        "/employer/listings",
        "/employer/listings/new",
        "/employer/listings/1/applicants",
    ],
)
def test_employer_pages_redirect_unauthenticated_users_to_login(client, path):
    response = client.get(path)

    assert response.status_code == 303
    assert response.headers["location"].endswith("/login")


@pytest.mark.parametrize("username", ["grad.dcit", "admin"])
@pytest.mark.parametrize(
    "path",
    [
        "/employer/listings",
        "/employer/listings/new",
        "/employer/listings/1/applicants",
    ],
)
def test_employer_pages_refuse_other_roles(client, path, username):
    sign_in(client, username)

    response = client.get(path)

    assert response.status_code == 403
    assert "Access denied" in response.text


def test_employer_listings_page_shows_only_own_listings(client):
    sign_in(client, "employer")

    response = client.get("/employer/listings")

    assert response.status_code == 200
    assert "Junior Software Engineer" in response.text
    assert "QA Intern" in response.text
    assert "Expired Analyst Role" not in response.text
    assert "pending" in response.text
    assert "published" in response.text
    assert "View applicants" in response.text


def test_employer_can_submit_collect_listing_as_pending(client):
    sign_in(client, "employer")

    response = client.post(
        "/employer/listings/new",
        data={
            "title": "Product Designer",
            "company": "Design Co",
            "description": "Design a useful product.",
            "apply_mode": "collect",
            "deadline": "2099-12-31",
        },
    )

    assert response.status_code == 303
    page = client.get("/employer/listings")
    assert "Product Designer" in page.text
    assert "Listing submitted and is pending review." in page.text


def test_external_listing_requires_url_and_can_be_submitted(client):
    sign_in(client, "employer")

    missing_url = client.post(
        "/employer/listings/new",
        data={
            "title": "External Role",
            "company": "External Co",
            "description": "Apply on the company site.",
            "apply_mode": "external",
            "deadline": "2099-12-31",
        },
    )

    assert missing_url.status_code == 303
    assert "external_url required" in client.get("/employer/listings/new").text

    submitted = client.post(
        "/employer/listings/new",
        data={
            "title": "External Role",
            "company": "External Co",
            "description": "Apply on the company site.",
            "apply_mode": "external",
            "external_url": "https://example.com/careers",
            "deadline": "2099-12-31",
        },
    )

    assert submitted.status_code == 303
    page = client.get("/employer/listings")
    assert "External Role" in page.text
    assert "pending" in page.text


def test_employer_can_view_applicants_for_own_listing(client):
    create_application(client)
    sign_in(client, "employer")

    response = client.get("/employer/listings/1/applicants")

    assert response.status_code == 200
    assert "Applicants for Junior Software Engineer" in response.text
    assert "Application 1" in response.text
    assert "A private cover letter." in response.text
    assert ">Mark reviewed</button>" in response.text
    assert ">Shortlist</button>" not in response.text
    assert ">Reject</button>" not in response.text


def test_other_employer_cannot_view_applicants_or_change_status(client):
    application_id = create_application(client)
    sign_in(client, "employer2")

    page = client.get("/employer/listings/1/applicants")
    action = client.post(
        f"/employer/applications/{application_id}/transition",
        data={"action": "mark_reviewed"},
    )

    assert page.status_code == 403
    assert "A private cover letter." not in page.text
    assert action.status_code == 403
    assert action.json()["detail"] == "forbidden"


def test_employer_actions_follow_state_classes_and_update_application(client):
    application_id = create_application(client)
    sign_in(client, "employer")

    reviewed = client.post(
        f"/employer/applications/{application_id}/transition",
        data={"action": "mark_reviewed"},
    )
    assert reviewed.status_code == 200
    assert reviewed.json()["application"]["status"] == "reviewed"
    assert {action["action"] for action in reviewed.json()["actions"]} == {
        "shortlist",
        "reject",
    }

    shortlisted = client.post(
        f"/employer/applications/{application_id}/transition",
        data={"action": "shortlist"},
    )
    assert shortlisted.status_code == 200
    assert shortlisted.json()["application"]["status"] == "shortlisted"
    assert {action["action"] for action in shortlisted.json()["actions"]} == {
        "hire",
        "reject",
    }

    hired = client.post(
        f"/employer/applications/{application_id}/transition",
        data={"action": "hire"},
    )
    assert hired.status_code == 200
    assert hired.json()["application"]["status"] == "hired"
    assert hired.json()["actions"] == []


def test_invalid_employer_action_returns_clear_409(client):
    application_id = create_application(client)
    sign_in(client, "employer")

    response = client.post(
        f"/employer/applications/{application_id}/transition",
        data={"action": "shortlist"},
    )

    assert response.status_code == 409
    assert response.json()["detail"] == (
        "cannot shortlist an application that is submitted"
    )


def test_final_rejected_application_has_no_action_buttons(client):
    application_id = create_application(client)
    sign_in(client, "employer")
    client.post(
        f"/employer/applications/{application_id}/transition",
        data={"action": "mark_reviewed"},
    )
    rejected = client.post(
        f"/employer/applications/{application_id}/transition",
        data={"action": "reject"},
    )

    assert rejected.status_code == 200
    assert rejected.json()["application"]["status"] == "rejected"
    assert rejected.json()["actions"] == []


def test_list_all_listings_for_admin_returns_all_statuses():
    rows = listings.list_all_listings_for_admin()

    assert {row["title"] for row in rows} == {
        "Junior Software Engineer",
        "QA Intern",
        "Expired Analyst Role",
    }


@pytest.mark.parametrize(
    "path",
    ["/admin", "/admin/review", "/admin/listings/1/export"],
)
def test_admin_pages_redirect_unauthenticated_users_to_login(client, path):
    response = client.get(path)

    assert response.status_code == 303
    assert response.headers["location"].endswith("/login")


@pytest.mark.parametrize("username", ["grad.dcit", "employer"])
@pytest.mark.parametrize(
    "path",
    ["/admin", "/admin/review", "/admin/listings/1/export"],
)
def test_admin_pages_refuse_other_roles(client, path, username):
    sign_in(client, username)

    response = client.get(path)

    assert response.status_code == 403
    assert "Access denied" in response.text


def test_admin_dashboard_shows_pending_count_and_export_links(client):
    sign_in(client, "admin")

    response = client.get("/admin")

    assert response.status_code == 200
    assert 'class="admin-pending-count">1</span>' in response.text
    assert "pending listing" in response.text
    assert "Applicant packages" in response.text
    assert "Junior Software Engineer" in response.text
    assert "/admin/listings/1/export" in response.text


def test_admin_can_publish_pending_listing_and_sees_notification_count(client):
    sign_in(client, "admin")
    review_page = client.get("/admin/review")
    assert review_page.status_code == 200
    assert "QA Intern" in review_page.text

    response = client.post("/admin/review/2/publish")

    assert response.status_code == 303
    review_page = client.get("/admin/review")
    assert "Listing published. 1 subscriber was notified." in review_page.text
    assert "QA Intern" not in review_page.text

    dashboard = client.get("/admin")
    assert 'class="admin-pending-count">0</span>' in dashboard.text
    assert "pending listings" in dashboard.text


def test_admin_cannot_republish_a_listing_through_review_page(client):
    sign_in(client, "admin")
    client.post("/admin/review/2/publish")

    response = client.post("/admin/review/2/publish")

    assert response.status_code == 409
    assert "This listing is no longer pending review." in response.text


def test_non_admin_cannot_publish_through_review_page(client):
    sign_in(client, "employer")

    response = client.post("/admin/review/2/publish")

    assert response.status_code == 403
    assert "Access denied" in response.text


def test_admin_export_page_shows_applicant_package_as_table(client):
    create_application(client)
    sign_in(client, "admin")

    response = client.get("/admin/listings/1/export")

    assert response.status_code == 200
    assert "Applicant package: Junior Software Engineer" in response.text
    assert "<table" in response.text
    assert "Graduate ID" in response.text
    assert "A private cover letter." in response.text
    assert "A private resume." in response.text


def test_admin_export_page_shows_empty_package_message(client):
    sign_in(client, "admin")

    response = client.get("/admin/listings/1/export")

    assert response.status_code == 200
    assert "There are no applicant records in this package yet." in response.text


def test_admin_export_unknown_listing_returns_friendly_404(client):
    sign_in(client, "admin")

    response = client.get("/admin/listings/9999/export")

    assert response.status_code == 404
    assert "Page not found" in response.text
