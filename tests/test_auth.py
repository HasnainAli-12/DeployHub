import pytest

from app import create_app


@pytest.fixture
def client(tmp_path, monkeypatch):
    monkeypatch.setenv("DATA_DIR", str(tmp_path))
    app = create_app({"TESTING": True})
    with app.test_client() as c:
        yield c


def test_health(client):
    assert client.get("/health").status_code == 200


def test_dashboard_requires_login(client):
    assert client.get("/").status_code == 302


def test_register_and_login(client):
    client.post("/register", data={"username": "ali", "password": "secret123"})
    r = client.post("/login", data={"username": "ali", "password": "secret123"})
    assert r.status_code == 302


def test_wrong_password(client):
    client.post("/register", data={"username": "ali", "password": "secret123"})
    r = client.post("/login", data={"username": "ali", "password": "wrong"})
    assert b"Wrong username" in r.data
