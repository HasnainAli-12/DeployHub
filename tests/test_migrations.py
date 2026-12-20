import sqlite3

import pytest
from sqlalchemy.exc import IntegrityError

from app import create_app, db
from app.models import Deployment

OLD_SCHEMA = """
CREATE TABLE user (
    id INTEGER NOT NULL PRIMARY KEY,
    username VARCHAR(50) NOT NULL UNIQUE,
    password_hash VARCHAR(255) NOT NULL
);
CREATE TABLE deployment (
    id INTEGER NOT NULL PRIMARY KEY,
    user_id INTEGER NOT NULL,
    name VARCHAR(30) NOT NULL UNIQUE,
    repo_url VARCHAR(300) NOT NULL,
    port INTEGER,
    status VARCHAR(20),
    url VARCHAR(200),
    logs TEXT,
    created_at DATETIME,
    FOREIGN KEY(user_id) REFERENCES user (id)
);
INSERT INTO user (id, username, password_hash)
    VALUES (1, 'ali', 'x'), (2, 'sara', 'x');
INSERT INTO deployment (id, user_id, name, repo_url, port, status, url, logs)
    VALUES (1, 1, 'my-app', 'https://github.com/a/b', 80, 'Running',
            'http://u1-my-app.example', 'old log');
"""


def _unique_index_columns(db_path):
    con = sqlite3.connect(db_path)
    try:
        result = []
        for row in con.execute("PRAGMA index_list('deployment')"):
            if row[2]:
                cols = [
                    r[2] for r in con.execute(f"PRAGMA index_info('{row[1]}')")
                ]
                result.append(cols)
        return result
    finally:
        con.close()


def test_migration_replaces_global_name_unique(tmp_path, monkeypatch):
    monkeypatch.setenv("DATA_DIR", str(tmp_path))
    db_path = tmp_path / "deployhub.db"
    con = sqlite3.connect(db_path)
    con.executescript(OLD_SCHEMA)
    con.commit()
    con.close()
    assert _unique_index_columns(db_path) == [["name"]]

    app = create_app({"TESTING": True})
    assert _unique_index_columns(db_path) == [["user_id", "name"]]

    with app.app_context():
        old = db.session.get(Deployment, 1)
        assert old.name == "my-app"
        assert old.repo_url == "https://github.com/a/b"
        assert old.logs == "old log"

        db.session.add(
            Deployment(user_id=2, name="my-app", repo_url="https://github.com/c/d")
        )
        db.session.commit()

        db.session.add(
            Deployment(user_id=2, name="my-app", repo_url="https://github.com/e/f")
        )
        with pytest.raises(IntegrityError):
            db.session.commit()
        db.session.rollback()

    # A second startup leaves the migrated database unchanged.
    create_app({"TESTING": True})
    assert _unique_index_columns(db_path) == [["user_id", "name"]]
