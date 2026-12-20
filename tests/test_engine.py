import os

from app import create_app, db
from app.engine import BASE_DOMAIN, manifest, run_deploy, validate_name, validate_repo_url
from app.models import Deployment, User


def test_valid_repo():
    assert validate_repo_url("https://github.com/user/my-repo")


def test_invalid_repo_other_site():
    assert not validate_repo_url("https://evil.com/user/repo")


def test_invalid_repo_injection():
    assert not validate_repo_url("https://github.com/user/repo; rm -rf /")


def test_valid_name():
    assert validate_name("my-app-1")


def test_invalid_name_uppercase():
    assert not validate_name("MyApp")


def test_invalid_name_short():
    assert not validate_name("a")


def test_manifest_contains_host_and_image():
    y = manifest("demo", "user/dh-demo:1", 80)
    assert "demo." in y and "user/dh-demo:1" in y


def test_manifest_ingress_has_tls():
    y = manifest("demo", "user/dh-demo:1", 80)
    assert "cert-manager.io/cluster-issuer: letsencrypt-prod" in y
    assert "ingressClassName: traefik" in y
    assert f"tls:\n  - hosts: [demo.{BASE_DOMAIN}]" in y
    assert "secretName: demo-tls" in y
    assert (
        "traefik.ingress.kubernetes.io/router.middlewares: "
        "user-apps-redirect-https@kubernetescrd" in y
    )


def test_app_names_are_unique_per_user(tmp_path, monkeypatch):
    monkeypatch.setenv("DATA_DIR", str(tmp_path))
    app = create_app({"TESTING": True})
    with app.app_context():
        u1 = User(username="ali")
        u1.set_password("secret123")
        u2 = User(username="sara")
        u2.set_password("secret123")
        db.session.add_all([u1, u2])
        db.session.flush()
        d1 = Deployment(
            user_id=u1.id, name="my-app", repo_url="https://github.com/a/b"
        )
        d2 = Deployment(
            user_id=u2.id, name="my-app", repo_url="https://github.com/a/b"
        )
        db.session.add_all([d1, d2])
        db.session.commit()
        assert d1.k8s_name == f"u{u1.id}-my-app"
        assert d2.k8s_name == f"u{u2.id}-my-app"
        assert d1.k8s_name != d2.k8s_name


def _make_deployment(tmp_path, monkeypatch, status="Building", url=None):
    monkeypatch.setenv("DATA_DIR", str(tmp_path))
    app = create_app({"TESTING": True})
    with app.app_context():
        u = User(username="ali")
        u.set_password("secret123")
        db.session.add(u)
        db.session.flush()
        d = Deployment(
            user_id=u.id,
            name="demo-app",
            repo_url="https://github.com/a/b",
            port=80,
            status=status,
            url=url,
        )
        db.session.add(d)
        db.session.commit()
        return app, d.id


def test_run_deploy_waits_for_rollout(tmp_path, monkeypatch):
    app, dep_id = _make_deployment(tmp_path, monkeypatch)
    commands = []

    def fake_sh(cmd, log, cwd=None, timeout=600):
        commands.append(cmd)
        log.append("$ " + " ".join(cmd))
        if cmd[0] == "git":
            with open(os.path.join(cmd[-1], "Dockerfile"), "w") as f:
                f.write("FROM scratch\n")

    monkeypatch.setattr("app.engine.sh", fake_sh)
    run_deploy(app, dep_id)

    with app.app_context():
        d = db.session.get(Deployment, dep_id)
        assert d.status == "Running"
        assert d.url == f"https://u1-demo-app.{BASE_DOMAIN}"

    apply_index = next(
        i for i, c in enumerate(commands) if c[:2] == ["kubectl", "apply"]
    )
    rollout_index = next(
        i for i, c in enumerate(commands) if c[:2] == ["kubectl", "rollout"]
    )
    assert rollout_index == apply_index + 1
    assert commands[rollout_index] == [
        "kubectl",
        "rollout",
        "status",
        "deployment/u1-demo-app",
        "-n",
        "user-apps",
        "--timeout=180s",
    ]


def test_run_deploy_fails_when_rollout_fails(tmp_path, monkeypatch):
    app, dep_id = _make_deployment(tmp_path, monkeypatch)

    def fake_sh(cmd, log, cwd=None, timeout=600):
        if cmd[0] == "git":
            with open(os.path.join(cmd[-1], "Dockerfile"), "w") as f:
                f.write("FROM scratch\n")
        if cmd[:2] == ["kubectl", "rollout"]:
            raise RuntimeError("Command failed: kubectl rollout status")

    monkeypatch.setattr("app.engine.sh", fake_sh)
    run_deploy(app, dep_id)

    with app.app_context():
        d = db.session.get(Deployment, dep_id)
        assert d.status == "Failed"
        assert d.url is None
        assert "ERROR" in d.logs


def test_failed_redeploy_clears_url_and_removes_manifest(tmp_path, monkeypatch):
    app, dep_id = _make_deployment(
        tmp_path,
        monkeypatch,
        status="Running",
        url="https://u1-demo-app.127.0.0.1.nip.io",
    )
    manifest_path = None

    def fake_sh(cmd, log, cwd=None, timeout=600):
        nonlocal manifest_path
        if cmd[0] == "git":
            with open(os.path.join(cmd[-1], "Dockerfile"), "w") as f:
                f.write("FROM scratch\n")
        if cmd[:2] == ["kubectl", "apply"]:
            manifest_path = cmd[3]
            assert os.path.exists(manifest_path)
        if cmd[:2] == ["kubectl", "rollout"]:
            raise RuntimeError("Command failed: kubectl rollout status")

    monkeypatch.setattr("app.engine.sh", fake_sh)
    run_deploy(app, dep_id)

    assert manifest_path is not None
    assert not os.path.exists(manifest_path)
    with app.app_context():
        d = db.session.get(Deployment, dep_id)
        assert d.status == "Failed"
        assert d.url is None

def test_run_deploy_updates_deployment_stages(tmp_path, monkeypatch):
    app, dep_id = _make_deployment(tmp_path, monkeypatch)
    observed_stages = []

    def fake_sh(cmd, log, cwd=None, timeout=600):
        with app.app_context():
            d = db.session.get(Deployment, dep_id)
            observed_stages.append(d.stage)

        if cmd[0] == "git":
            with open(os.path.join(cmd[-1], "Dockerfile"), "w") as f:
                f.write("FROM scratch\n")

    monkeypatch.setattr("app.engine.sh", fake_sh)
    run_deploy(app, dep_id)

    assert observed_stages == [
        "Cloning Repository",
        "Building Docker Image",
        "Pushing Docker Image",
        "Deploying to Kubernetes",
        "Waiting for Rollout",
    ]

    with app.app_context():
        d = db.session.get(Deployment, dep_id)
        assert d.stage == "Completed"
        assert d.status == "Running"
        assert "STAGE: Completed" in d.logs


def test_delete_during_build_skips_k8s_apply(tmp_path, monkeypatch):
    app, dep_id = _make_deployment(tmp_path, monkeypatch)
    commands = []

    def fake_sh(cmd, log, cwd=None, timeout=600):
        commands.append(cmd)
        if cmd[0] == "git":
            with open(os.path.join(cmd[-1], "Dockerfile"), "w") as f:
                f.write("FROM scratch\n")
        if cmd[:2] == ["docker", "push"]:
            with app.app_context():
                d = db.session.get(Deployment, dep_id)
                db.session.delete(d)
                db.session.commit()

    monkeypatch.setattr("app.engine.sh", fake_sh)
    run_deploy(app, dep_id)

    assert not any(c[:2] == ["kubectl", "apply"] for c in commands)
    assert not any(c[:2] == ["kubectl", "rollout"] for c in commands)
    with app.app_context():
        assert db.session.get(Deployment, dep_id) is None


def test_delete_during_rollout_cleans_up(tmp_path, monkeypatch):
    app, dep_id = _make_deployment(tmp_path, monkeypatch)
    cleaned = []

    def fake_sh(cmd, log, cwd=None, timeout=600):
        if cmd[0] == "git":
            with open(os.path.join(cmd[-1], "Dockerfile"), "w") as f:
                f.write("FROM scratch\n")
        if cmd[:2] == ["kubectl", "rollout"]:
            with app.app_context():
                d = db.session.get(Deployment, dep_id)
                db.session.delete(d)
                db.session.commit()
            raise RuntimeError("Command failed: kubectl rollout status")

    monkeypatch.setattr("app.engine.sh", fake_sh)
    monkeypatch.setattr("app.engine.delete_deployment", cleaned.append)
    run_deploy(app, dep_id)

    assert cleaned == ["u1-demo-app"]
    with app.app_context():
        assert db.session.get(Deployment, dep_id) is None


def test_run_deploy_missing_id_returns(tmp_path, monkeypatch):
    app, _ = _make_deployment(tmp_path, monkeypatch)
    run_deploy(app, 99999)


def test_invalid_repo_dotdot():
    assert not validate_repo_url("https://github.com/../..")
    assert not validate_repo_url("https://github.com/user/..")
    assert not validate_repo_url("https://github.com/./repo")
    assert not validate_repo_url("https://github.com/a..b/repo")
    assert not validate_repo_url("https://github.com/user/repo..")
    assert not validate_repo_url("https://github.com/user/.git")
    assert validate_repo_url("https://github.com/user/my.repo")
    assert validate_repo_url("https://github.com/user/repo.git")


def test_run_deploy_sets_failed_stage(tmp_path, monkeypatch):
    app, dep_id = _make_deployment(tmp_path, monkeypatch)

    def fake_sh(cmd, log, cwd=None, timeout=600):
        if cmd[0] == "git":
            with open(os.path.join(cmd[-1], "Dockerfile"), "w") as f:
                f.write("FROM scratch\n")

        if cmd[:2] == ["docker", "build"]:
            raise RuntimeError("Docker build failed")

    monkeypatch.setattr("app.engine.sh", fake_sh)
    run_deploy(app, dep_id)

    with app.app_context():
        d = db.session.get(Deployment, dep_id)
        assert d.stage == "Failed"
        assert d.status == "Failed"
        assert d.url is None
        assert "STAGE: Failed" in d.logs
        assert "Docker build failed" in d.logs
