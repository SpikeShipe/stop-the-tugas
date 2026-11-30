import pytest

from app import create_app


@pytest.fixture()
def app():
    return create_app(
        {
            "TESTING": True,
            "CRON_SECRET": "test-secret",
            "VAPID_PUBLIC_KEY": "test-public-key",
        }
    )


@pytest.fixture()
def client(app):
    return app.test_client()
