from datetime import datetime

from flask_login import UserMixin
from werkzeug.security import check_password_hash, generate_password_hash

from . import db, login_manager


class User(UserMixin, db.Model):
    id = db.Column(db.Integer, primary_key=True)
    username = db.Column(db.String(50), unique=True, nullable=False)
    password_hash = db.Column(db.String(255), nullable=False)

    def set_password(self, pw):
        self.password_hash = generate_password_hash(pw)

    def check_password(self, pw):
        return check_password_hash(self.password_hash, pw)


class Deployment(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(db.Integer, db.ForeignKey("user.id"), nullable=False)
    name = db.Column(db.String(30), nullable=False)
    repo_url = db.Column(db.String(300), nullable=False)
    port = db.Column(db.Integer, default=80)
    status = db.Column(db.String(20), default="Building")
    stage = db.Column(db.String(80), default="Queued", nullable=False)
    url = db.Column(db.String(200))
    logs = db.Column(db.Text, default="")
    created_at = db.Column(db.DateTime, default=datetime.utcnow)

    __table_args__ = (
        db.UniqueConstraint("user_id", "name", name="uq_deployment_user_name"),
    )

    @property
    def k8s_name(self):
        """Name for the Kubernetes objects, the image and the public URL."""
        return f"u{self.user_id}-{self.name}"


@login_manager.user_loader
def load_user(user_id):
    return db.session.get(User, int(user_id))
