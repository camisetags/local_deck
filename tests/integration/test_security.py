from pathlib import Path
from types import SimpleNamespace

import pytest
from fastapi.testclient import TestClient

from localdeck.app import create_app
from localdeck.destination import DestinationView
from localdeck.models import PrerequisiteStatus

LOCAL_ORIGIN = "http://127.0.0.1:8765"


class FakeDestinations:
    def __init__(self, root: Path) -> None:
        self.root = root

    def choose(self):
        return DestinationView("opaque-id", self.root.name)


@pytest.fixture
def client(tmp_path):
    services = fake_services(tmp_path)
    return TestClient(create_app(services), base_url=LOCAL_ORIGIN)


@pytest.fixture
def auth_headers(client):
    return {"Origin": LOCAL_ORIGIN, "X-LocalDeck-Token": client.app.state.session_token}


def fake_services(root):
    return SimpleNamespace(
        destinations=FakeDestinations(root),
        prerequisites=lambda: PrerequisiteStatus(True, True, True, True),
        state=SimpleNamespace(profile=None),
    )


def test_mutation_requires_session_token(client):
    response = client.post("/api/destinations/choose", headers={"Origin": LOCAL_ORIGIN})
    assert response.status_code == 403


def test_mutation_rejects_wrong_session_token(client):
    headers = {"Origin": LOCAL_ORIGIN, "X-LocalDeck-Token": "wrong"}
    assert client.post("/api/destinations/choose", headers=headers).status_code == 403


def test_mutation_rejects_external_origin(client):
    token = client.app.state.session_token
    headers = {"Origin": "https://evil.example", "X-LocalDeck-Token": token}
    assert client.post("/api/destinations/choose", headers=headers).status_code == 403


def test_mutation_accepts_loopback_origin_on_ephemeral_port(tmp_path):
    origin = "http://127.0.0.1:43127"
    client = TestClient(create_app(fake_services(tmp_path)), base_url=origin)
    headers = {"Origin": origin, "X-LocalDeck-Token": client.app.state.session_token}
    assert client.post("/api/destinations/choose", headers=headers).status_code == 200


def test_destination_request_has_no_path_field(client, auth_headers, tmp_path):
    response = client.post("/api/destinations/choose", headers=auth_headers)
    assert response.status_code == 200
    assert response.json() == {"id": "opaque-id", "name": tmp_path.name}
    assert str(tmp_path) not in response.text


def test_destination_rejects_browser_path(client, auth_headers, tmp_path):
    response = client.post(
        "/api/destinations/choose", headers=auth_headers, json={"path": str(tmp_path)}
    )
    assert response.status_code == 422


def test_external_host_is_rejected(client):
    response = client.get("/api/status", headers={"Host": "lan.example"})
    assert response.status_code == 400


def test_responses_do_not_enable_cors(client):
    response = client.get("/api/status", headers={"Origin": "https://evil.example"})
    assert "access-control-allow-origin" not in response.headers


def test_root_injects_process_token(client):
    response = client.get("/")
    expected = f'<meta name="localdeck-token" content="{client.app.state.session_token}">'
    assert expected in response.text
