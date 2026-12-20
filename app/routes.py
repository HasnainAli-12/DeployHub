import threading

from flask import (Blueprint, current_app, flash, redirect, render_template,
                   request, url_for)
from flask_login import current_user, login_required, login_user, logout_user

from . import db
from .engine import delete_deployment, run_deploy, validate_name, validate_repo_url
from .models import Deployment, User

main = Blueprint("main", __name__)


def _client_ip():
    # Behind the Ingress (Traefik) the real client IP is the last X-Forwarded-For
    # value, because Traefik appends it after any value the client sent.
    forwarded = request.headers.get("X-Forwarded-For", "")
    parts = [p.strip() for p in forwarded.split(",") if p.strip()]
    if parts:
        return parts[-1]
    return request.remote_addr


def _too_many_attempts(endpoint):
    limiter = current_app.extensions["auth_limiter"]
    return not limiter.allow((_client_ip(), endpoint))


def _start(dep_id):
    app = current_app._get_current_object()
    threading.Thread(target=run_deploy, args=(app, dep_id), daemon=True).start()


@main.route("/")
@login_required
def dashboard():
    deployments = (
        Deployment.query.filter_by(user_id=current_user.id)
        .order_by(Deployment.id.desc())
        .all()
    )
    return render_template("dashboard.html", deployments=deployments)


@main.route("/deployment-progress")
@login_required
def deployment_progress():
    deployments = Deployment.query.filter_by(
        user_id=current_user.id
    ).order_by(Deployment.id.desc()).all()

    return {
        "deployments": [
            {
                "id": d.id,
                "status": d.status,
                "stage": d.stage,
                "url": d.url,
            }
            for d in deployments
        ]
    }


@main.route("/register", methods=["GET", "POST"])
def register():
    if request.method == "POST":
        if _too_many_attempts("register"):
            flash("Too many attempts. Wait one minute and try again.")
            return render_template("register.html"), 429
        u = (request.form.get("username") or "").strip()
        p = request.form.get("password") or ""
        if len(u) < 3 or len(p) < 6:
            flash("Username min 3 chars, password min 6 chars")
        elif len(u) > 50:
            flash("Username must be 50 chars or less")
        elif User.query.filter_by(username=u).first():
            flash("Username already taken")
        else:
            user = User(username=u)
            user.set_password(p)
            db.session.add(user)
            db.session.commit()
            return redirect(url_for("main.login"))
    return render_template("register.html")


@main.route("/login", methods=["GET", "POST"])
def login():
    if request.method == "POST":
        if _too_many_attempts("login"):
            flash("Too many attempts. Wait one minute and try again.")
            return render_template("login.html"), 429
        username = (request.form.get("username") or "").strip()
        password = request.form.get("password") or ""
        user = User.query.filter_by(username=username).first()
        if user and user.check_password(password):
            login_user(user)
            return redirect(url_for("main.dashboard"))
        flash("Wrong username or password")
    return render_template("login.html")


@main.route("/logout", methods=["POST"])
@login_required
def logout():
    logout_user()
    return redirect(url_for("main.login"))


@main.route("/deploy", methods=["POST"])
@login_required
def deploy():
    repo = (request.form.get("repo_url") or "").strip()
    name = (request.form.get("name") or "").strip().lower()
    port_text = (request.form.get("port") or "").strip()
    port = 80
    port_is_number = True
    if port_text:
        try:
            port = int(port_text)
        except ValueError:
            port_is_number = False

    if not validate_repo_url(repo):
        flash("Invalid GitHub link. Use https://github.com/owner/repo")
    elif not validate_name(name):
        flash("Name must be 3-30 chars: lowercase letters, numbers, hyphen")
    elif not port_is_number:
        flash("Port must be a number between 1 and 65535")
    elif not (1 <= port <= 65535):
        flash("Port must be between 1 and 65535")
    elif Deployment.query.filter_by(name=name, user_id=current_user.id).first():
        flash("You already have an app with this name")
    else:
        d = Deployment(user_id=current_user.id, name=name, repo_url=repo, port=port)
        db.session.add(d)
        db.session.commit()
        _start(d.id)
    return redirect(url_for("main.dashboard"))


@main.route("/redeploy/<int:dep_id>", methods=["POST"])
@login_required
def redeploy(dep_id):
    d = Deployment.query.filter_by(
        id=dep_id, user_id=current_user.id
    ).first_or_404()

    if d.status == "Building":
        flash("This app is already building. Wait for it to finish.")
        return redirect(url_for("main.dashboard"))

    d.status = "Building"
    d.stage = "Queued"
    d.logs = ""
    d.url = None

    db.session.commit()
    _start(d.id)
    return redirect(url_for("main.dashboard"))


@main.route("/delete/<int:dep_id>", methods=["POST"])
@login_required
def delete(dep_id):
    d = Deployment.query.filter_by(id=dep_id, user_id=current_user.id).first_or_404()
    delete_deployment(d.k8s_name)
    db.session.delete(d)
    db.session.commit()
    return redirect(url_for("main.dashboard"))


@main.route("/logs/<int:dep_id>")
@login_required
def logs(dep_id):
    d = Deployment.query.filter_by(id=dep_id, user_id=current_user.id).first_or_404()
    return render_template("logs.html", d=d)


@main.route("/health")
def health():
    return {"status": "ok"}, 200
