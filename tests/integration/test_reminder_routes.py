"""Reminder route tests using injected operations."""


class FakeReminderOperations:
    def __init__(self) -> None:
        self.saved: list[tuple[str, str, str]] = []
        self.removed: list[str] = []
        self.dispatch_count = 0

    def save_subscription(self, endpoint: str, p256dh: str, auth: str) -> None:
        self.saved.append((endpoint, p256dh, auth))

    def remove_subscription(self, endpoint: str) -> None:
        self.removed.append(endpoint)

    def dispatch_due_reminders(self) -> dict[str, int]:
        self.dispatch_count += 1
        return {"sent": 2}


def _configure_operations(app) -> FakeReminderOperations:
    operations = FakeReminderOperations()
    app.extensions["reminder_operations"] = operations
    return operations


VALID_SUBSCRIPTION = {
    "endpoint": "https://push.example.com/abc",
    "keys": {"p256dh": "key-p256dh", "auth": "key-auth"},
}


def test_get_vapid_public_key(client):
    response = client.get("/api/reminders/vapid-public-key")

    assert response.status_code == 200
    assert response.get_json() == {"public_key": "test-public-key"}


def test_subscribe_success(client, app):
    operations = _configure_operations(app)

    response = client.post("/api/reminders/subscribe", json=VALID_SUBSCRIPTION)

    assert response.status_code == 201
    assert operations.saved == [
        ("https://push.example.com/abc", "key-p256dh", "key-auth")
    ]


def test_subscribe_missing_fields_returns_400(client, app):
    operations = _configure_operations(app)

    response = client.post(
        "/api/reminders/subscribe",
        json={"endpoint": "https://push.example.com/abc", "keys": {}},
    )

    assert response.status_code == 400
    assert operations.saved == []


def test_subscribe_without_json_returns_400(client):
    response = client.post("/api/reminders/subscribe")

    assert response.status_code == 400


def test_unsubscribe_success(client, app):
    operations = _configure_operations(app)

    response = client.post(
        "/api/reminders/unsubscribe",
        json={"endpoint": "https://push.example.com/abc"},
    )

    assert response.status_code == 200
    assert operations.removed == ["https://push.example.com/abc"]


def test_unsubscribe_missing_endpoint_returns_400(client):
    response = client.post("/api/reminders/unsubscribe", json={})

    assert response.status_code == 400


def test_cron_without_authorization_returns_401(client, app):
    operations = _configure_operations(app)

    response = client.get("/api/reminders/cron/dispatch")

    assert response.status_code == 401
    assert operations.dispatch_count == 0


def test_cron_with_wrong_secret_returns_401(client):
    response = client.get(
        "/api/reminders/cron/dispatch", headers={"Authorization": "Bearer salah"}
    )

    assert response.status_code == 401


def test_cron_rejected_when_secret_not_configured(app, client):
    app.config["CRON_SECRET"] = ""

    response = client.get(
        "/api/reminders/cron/dispatch",
        headers={"Authorization": "Bearer test-secret"},
    )

    assert response.status_code == 401


def test_cron_with_valid_secret_dispatches(client, app):
    operations = _configure_operations(app)

    response = client.get(
        "/api/reminders/cron/dispatch",
        headers={"Authorization": "Bearer test-secret"},
    )

    assert response.status_code == 200
    assert response.get_json() == {"sent": 2}
    assert operations.dispatch_count == 1


def test_reminder_routes_report_missing_operations(client):
    response = client.post("/api/reminders/subscribe", json=VALID_SUBSCRIPTION)

    assert response.status_code == 503
    assert "not configured" in response.get_json()["error"].lower()
