import re

import pytest

from app import create_app, db


@pytest.fixture
def client(tmp_path, monkeypatch):
    monkeypatch.setenv("DATA_DIR", str(tmp_path))
    app = create_app({"TESTING": True, "WTF_CSRF_ENABLED": False})
    with app.test_client() as c:
        yield c


def _csrf_token(html):
    return re.search(r'name="csrf_token" value="([^"]+)"', html).group(1)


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


def test_redeploy_and_delete_reject_get(client):
    assert client.get("/redeploy/1").status_code == 405
    assert client.get("/delete/1").status_code == 405


def test_post_without_csrf_token_is_rejected(tmp_path, monkeypatch):
    monkeypatch.setenv("DATA_DIR", str(tmp_path))
    app = create_app({"TESTING": True})
    with app.test_client() as c:
        r = c.post("/register", data={"username": "ali", "password": "secret123"})
        assert r.status_code == 400
        r = c.post("/login", data={"username": "ali", "password": "secret123"})
        assert r.status_code == 400


def test_delete_with_csrf_token(tmp_path, monkeypatch):
    monkeypatch.setenv("DATA_DIR", str(tmp_path))
    app = create_app({"TESTING": True})
    with app.app_context():
        from app.models import Deployment, User

        u = User(username="ali")
        u.set_password("secret123")
        db.session.add(u)
        db.session.flush()
        d = Deployment(user_id=u.id, name="demo-app", repo_url="https://github.com/a/b")
        db.session.add(d)
        db.session.commit()
        dep_id = d.id

    import app.routes as routes

    monkeypatch.setattr(routes, "delete_deployment", lambda name: None)

    with app.test_client() as c:
        token = _csrf_token(c.get("/login").get_data(as_text=True))
        r = c.post(
            "/login",
            data={"username": "ali", "password": "secret123", "csrf_token": token},
        )
        assert r.status_code == 302

        token = _csrf_token(c.get("/").get_data(as_text=True))
        r = c.post(f"/delete/{dep_id}", data={"csrf_token": token})
        assert r.status_code == 302
        assert c.get(f"/logs/{dep_id}").status_code == 404


def test_missing_secret_key_fails_fast(tmp_path, monkeypatch):
    monkeypatch.setenv("DATA_DIR", str(tmp_path))
    monkeypatch.delenv("SECRET_KEY", raising=False)
    with pytest.raises(RuntimeError, match="SECRET_KEY"):
        create_app()


def test_secret_key_and_cookie_flags(tmp_path, monkeypatch):
    monkeypatch.setenv("DATA_DIR", str(tmp_path))
    monkeypatch.setenv("SECRET_KEY", "from-env")
    monkeypatch.delenv("SESSION_COOKIE_SECURE", raising=False)
    app = create_app()
    assert app.config["SECRET_KEY"] == "from-env"
    assert app.config["SESSION_COOKIE_SECURE"] is True
    assert app.config["SESSION_COOKIE_HTTPONLY"] is True
    assert app.config["SESSION_COOKIE_SAMESITE"] == "Lax"


def test_secure_cookie_can_be_disabled_for_http(tmp_path, monkeypatch):
    monkeypatch.setenv("DATA_DIR", str(tmp_path))
    monkeypatch.setenv("SECRET_KEY", "from-env")
    monkeypatch.setenv("SESSION_COOKIE_SECURE", "false")
    app = create_app()
    assert app.config["SESSION_COOKIE_SECURE"] is False


def test_login_is_rate_limited(client):
    for _ in range(5):
        r = client.post("/login", data={"username": "ali", "password": "wrong"})
        assert r.status_code == 200
    r = client.post("/login", data={"username": "ali", "password": "wrong"})
    assert r.status_code == 429
    assert b"Too many attempts" in r.data


def test_register_is_rate_limited_per_ip(client):
    for _ in range(5):
        r = client.post("/register", data={"username": "ab", "password": "secret123"})
        assert r.status_code == 200
    r = client.post("/register", data={"username": "ab", "password": "secret123"})
    assert r.status_code == 429
    assert b"Too many attempts" in r.data
    r = client.post(
        "/register",
        data={"username": "ab", "password": "secret123"},
        headers={"X-Forwarded-For": "203.0.113.5"},
    )
    assert r.status_code == 200


def test_same_name_allowed_for_different_users(client, monkeypatch):
    started = []
    monkeypatch.setattr("app.routes._start", lambda dep_id: started.append(dep_id))
    for username in ("user1", "user2"):
        client.post("/register", data={"username": username, "password": "secret123"})
        client.post("/login", data={"username": username, "password": "secret123"})
        data = {"repo_url": "https://github.com/a/b", "name": "my-app", "port": "80"}
        r = client.post("/deploy", data=data)
        assert r.status_code == 302
        r = client.post("/deploy", data=data)
        page = client.get("/").get_data(as_text=True)
        assert "You already have an app with this name" in page
        client.post("/logout")
    assert len(started) == 2


def test_deployment_progress_requires_login(client):
    response = client.get("/deployment-progress")
    assert response.status_code == 302


def test_deployment_progress_only_returns_current_users_deployments(client):
    from app.models import Deployment, User

    app = client.application

    with app.app_context():
        user1 = User(username="user1")
        user1.set_password("secret123")

        user2 = User(username="user2")
        user2.set_password("secret123")

        db.session.add_all([user1, user2])
        db.session.flush()

        own_deployment = Deployment(
            user_id=user1.id,
            name="my-app",
            repo_url="https://github.com/a/b",
            status="Building",
            stage="Building Docker Image",
        )

        other_deployment = Deployment(
            user_id=user2.id,
            name="other-app",
            repo_url="https://github.com/c/d",
            status="Running",
            stage="Completed",
            url="https://other-app.example.com",
        )

        db.session.add_all([own_deployment, other_deployment])
        db.session.commit()

        own_id = own_deployment.id

    response = client.post(
        "/login",
        data={"username": "user1", "password": "secret123"},
    )
    assert response.status_code == 302

    response = client.get("/deployment-progress")

    assert response.status_code == 200

    data = response.get_json()
    assert len(data["deployments"]) == 1

    deployment = data["deployments"][0]

    assert deployment["id"] == own_id
    assert deployment["status"] == "Building"
    assert deployment["stage"] == "Building Docker Image"
    assert deployment["url"] is None

def test_redeploy_blocked_while_building(client, monkeypatch):
    from app.models import Deployment, User

    with client.application.app_context():
        u = User(username="ali")
        u.set_password("secret123")
        db.session.add(u)
        db.session.flush()
        d = Deployment(
            user_id=u.id,
            name="demo-app",
            repo_url="https://github.com/a/b",
            status="Building",
        )
        db.session.add(d)
        db.session.commit()
        dep_id = d.id

    started = []
    monkeypatch.setattr("app.routes._start", started.append)

    client.post("/login", data={"username": "ali", "password": "secret123"})
    r = client.post(f"/redeploy/{dep_id}")
    assert r.status_code == 302
    page = client.get("/").get_data(as_text=True)
    assert "already building" in page
    assert started == []

    with client.application.app_context():
        d = db.session.get(Deployment, dep_id)
        d.status = "Running"
        db.session.commit()

    client.post(f"/redeploy/{dep_id}")
    assert started == [dep_id]

    client.post(f"/redeploy/{dep_id}")
    page = client.get("/").get_data(as_text=True)
    assert "already building" in page
    assert started == [dep_id]


def test_rate_limit_cannot_be_bypassed_with_forwarded_for(client):
    for _ in range(5):
        r = client.post(
            "/login",
            data={"username": "ali", "password": "wrong"},
            headers={"X-Forwarded-For": "127.0.0.1"},
        )
        assert r.status_code == 200
    # The client sends its own value. Traefik appends the real IP at the end.
    r = client.post(
        "/login",
        data={"username": "ali", "password": "wrong"},
        headers={"X-Forwarded-For": "203.0.113.9, 127.0.0.1"},
    )
    assert r.status_code == 429
    # A different real client IP is still allowed.
    r = client.post(
        "/login",
        data={"username": "ali", "password": "wrong"},
        headers={"X-Forwarded-For": "198.51.100.7, 198.51.100.8"},
    )
    assert r.status_code == 200


def test_invalid_port_text_shows_error(client, monkeypatch):
    started = []
    monkeypatch.setattr("app.routes._start", started.append)
    client.post("/register", data={"username": "ali", "password": "secret123"})
    client.post("/login", data={"username": "ali", "password": "secret123"})
    for bad_port in ("abc", "80.5"):
        r = client.post(
            "/deploy",
            data={"repo_url": "https://github.com/a/b", "name": "my-app", "port": bad_port},
        )
        assert r.status_code == 302
        page = client.get("/").get_data(as_text=True)
        assert "Port must be a number between 1 and 65535" in page
    assert started == []


def test_missing_form_fields_show_message(client, monkeypatch):
    started = []
    monkeypatch.setattr("app.routes._start", started.append)
    r = client.post("/register", data={})
    assert r.status_code == 200
    assert b"Username min 3 chars" in r.data
    r = client.post("/login", data={})
    assert r.status_code == 200
    assert b"Wrong username or password" in r.data
    client.post("/register", data={"username": "ali", "password": "secret123"})
    client.post("/login", data={"username": "ali", "password": "secret123"})
    r = client.post("/deploy", data={"name": "my-app"})
    assert r.status_code == 302
    page = client.get("/").get_data(as_text=True)
    assert "Invalid GitHub link" in page
    r = client.post("/deploy", data={"repo_url": "https://github.com/a/b"})
    assert r.status_code == 302
    page = client.get("/").get_data(as_text=True)
    assert "Name must be 3-30 chars" in page
    assert started == []


def test_login_trims_username(client):
    client.post("/register", data={"username": "ali", "password": "secret123"})
    r = client.post("/login", data={"username": "  ali  ", "password": "secret123"})
    assert r.status_code == 302
    assert client.get("/").status_code == 200


def test_username_max_length(client):
    r = client.post("/register", data={"username": "a" * 51, "password": "secret123"})
    assert r.status_code == 200
    assert b"Username must be 50 chars or less" in r.data
    r = client.post("/register", data={"username": "a" * 50, "password": "secret123"})
    assert r.status_code == 302
    r = client.post("/login", data={"username": "a" * 50, "password": "secret123"})
    assert r.status_code == 302


def test_logout_requires_post(client):
    assert client.get("/logout").status_code == 405


def test_logout_with_csrf_token(tmp_path, monkeypatch):
    monkeypatch.setenv("DATA_DIR", str(tmp_path))
    app = create_app({"TESTING": True})
    with app.app_context():
        from app.models import User

        u = User(username="ali")
        u.set_password("secret123")
        db.session.add(u)
        db.session.commit()
    with app.test_client() as c:
        token = _csrf_token(c.get("/login").get_data(as_text=True))
        r = c.post(
            "/login",
            data={"username": "ali", "password": "secret123", "csrf_token": token},
        )
        assert r.status_code == 302
        assert c.post("/logout").status_code == 400
        token = _csrf_token(c.get("/").get_data(as_text=True))
        r = c.post("/logout", data={"csrf_token": token})
        assert r.status_code == 302
        assert c.get("/").status_code == 302