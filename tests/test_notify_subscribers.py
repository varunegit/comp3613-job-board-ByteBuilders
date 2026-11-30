"""Direct service tests for administrator subscriber notifications."""

import pytest
from sqlmodel import Session, select

from app.database import engine
from app.models.notification import Notification
from app.models.subscription import Subscription
from app.models.user import User
from app.seed import seed
from app.services import listings
from app.utilities.security import encrypt_password


@pytest.fixture(autouse=True)
def fresh_db():
    seed(reset=True)
    yield


def user_id(email: str) -> int:
    with Session(engine) as session:
        user = session.exec(select(User).where(User.email == email)).one()
        return user.id


def notifications_for(user_id: int) -> list[Notification]:
    with Session(engine) as session:
        return session.exec(
            select(Notification).where(Notification.user_id == user_id)
        ).all()


def test_admin_notify_succeeds():
    result = listings.notify_subscribers(user_id("admin@example.com"), 1)

    assert result["ok"] is True
    assert result["count"] == 1


def test_notify_refuses_non_admin():
    result = listings.notify_subscribers(user_id("employer@example.com"), 1)

    assert result["ok"] is False
    assert result["error"] == "admin only"


def test_notify_refuses_unknown_listing():
    result = listings.notify_subscribers(user_id("admin@example.com"), 9999)

    assert result["ok"] is False
    assert result["error"] == "listing not found"


def test_notify_refuses_unpublished_listing():
    result = listings.notify_subscribers(user_id("admin@example.com"), 2)

    assert result["ok"] is False
    assert result["error"] == "listing not published"


def test_notify_twice_creates_no_duplicates():
    publish_result = listings.publish_listing(user_id("admin@example.com"), 2)
    assert publish_result["ok"] is True

    first = listings.notify_subscribers(user_id("admin@example.com"), 2)
    second = listings.notify_subscribers(user_id("admin@example.com"), 2)

    assert first["ok"] is True
    assert first["count"] == 0
    assert second["ok"] is True
    assert second["count"] == 0


def test_notify_reaches_late_subscriber():
    publish_result = listings.publish_listing(user_id("admin@example.com"), 2)
    assert publish_result["ok"] is True

    with Session(engine) as session:
        late_subscriber = User(
            username="late.dcit",
            email="late.dcit@example.com",
            password=encrypt_password("grad-dev"),
            role="graduate",
            programme="DCIT",
            field_preference="software",
            resume_text="Python and FastAPI graduate.",
        )
        session.add(late_subscriber)
        session.commit()
        session.refresh(late_subscriber)
        late_id = late_subscriber.id

    subscribe_result = listings.subscribe(late_id)
    assert subscribe_result["ok"] is True

    notify_result = listings.notify_subscribers(user_id("admin@example.com"), 2)

    assert notify_result["ok"] is True
    assert notify_result["count"] == 1
    assert len(notifications_for(late_id)) == 1
