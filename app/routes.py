import threading

from flask import (Blueprint, current_app, flash, redirect, render_template,
                   request, url_for)
from flask_login import current_user, login_required, login_user, logout_user

from . import db
from .engine import delete_deployment, run_deploy, validate_name, validate_repo_url
from .models import Deployment, User

main = Blueprint("main", __name__)


def _client_ip():
    # Behind the Ingress (Traefik) the real client IP is in X-Forwarded-For.
    forwarded = request.headers.get("X-Forwarded-For", "")
    if forwarded:
        return forwarded.split(",")[0].strip()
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
        u = request.form["username"].strip()
        p = request.form["password"]
        if len(u) < 3 or len(p) < 6:
            flash("Username min 3 chars, password min 6 chars")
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
        user = User.query.filter_by(username=request.form["username"]).first()
        if user and user.check_password(request.form["password"]):
            login_user(user)
            return redirect(url_for("main.dashboard"))
        flash("Wrong username or password")
    return render_template("login.html")


@main.route("/logout")
@login_required
def logout():
    logout_user()
    return redirect(url_for("main.login"))


@main.route("/deploy", methods=["POST"])
@login_required
def deploy():
    repo = request.form["repo_url"].strip()
    name = request.form["name"].strip().lower()
    try:
        port = int(request.form.get("port") or 80)
    except ValueError:
        port = 80

    if not validate_repo_url(repo):
        flash("Invalid GitHub link. Use https://github.com/owner/repo")
    elif not validate_name(name):
        flash("Name must be 3-30 chars: lowercase letters, numbers, hyphen")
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
    d = Deployment.query.filter_by(id=dep_id, user_id=current_user.id).first_or_404()
    d.status, d.stage, d.logs = "Building", "Queued", ""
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
