import pytest
from fastapi.testclient import TestClient

from app.main import app

client = TestClient(app)


@pytest.fixture(autouse=True)
def demo(monkeypatch):
    monkeypatch.setenv("LLM_PROVIDER", "demo")
    monkeypatch.delenv("IMAP_USER", raising=False)


def test_draft_endpoint():
    r = client.post("/api/draft", json={"sender": "Sam", "subject": "", "body": "Need a quotation"})
    assert r.status_code == 200 and r.json()["intent"] == "B"


def test_blank_email_is_rejected():
    assert client.post("/api/draft", json={"body": "  \n"}).status_code == 422


def test_inbox_without_mailbox_explains_itself():
    r = client.get("/api/inbox")
    assert r.status_code == 502 and "No mailbox" in r.json()["detail"]


def test_other_hosts_are_refused():
    assert client.get("/api/status", headers={"host": "evil.example"}).status_code == 400
