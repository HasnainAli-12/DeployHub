from . import db


def migrate_deployment_name_unique():
    """Make deployment names unique per user on an existing SQLite database.

    Old databases have a UNIQUE constraint on deployment.name alone. SQLite
    cannot drop a table constraint, so rebuild the table and copy the rows.
    Does nothing when the database is already up to date.
    """
    with db.engine.begin() as conn:
        has_global_unique = False
        indexes = conn.exec_driver_sql("PRAGMA index_list('deployment')").fetchall()
        for row in indexes:
            index_name, is_unique = row[1], row[2]
            if not is_unique:
                continue
            cols = [
                r[2]
                for r in conn.exec_driver_sql(
                    f"PRAGMA index_info('{index_name}')"
                ).fetchall()
            ]
            if cols == ["name"]:
                has_global_unique = True
                break
        if not has_global_unique:
            return

        conn.exec_driver_sql(
            """
            CREATE TABLE deployment_new (
                id INTEGER NOT NULL,
                user_id INTEGER NOT NULL,
                name VARCHAR(30) NOT NULL,
                repo_url VARCHAR(300) NOT NULL,
                port INTEGER,
                status VARCHAR(20),
                url VARCHAR(200),
                logs TEXT,
                created_at DATETIME,
                PRIMARY KEY (id),
                CONSTRAINT uq_deployment_user_name UNIQUE (user_id, name),
                FOREIGN KEY(user_id) REFERENCES user (id)
            )
            """
        )
        conn.exec_driver_sql(
            """
            INSERT INTO deployment_new
                (id, user_id, name, repo_url, port, status, url, logs, created_at)
            SELECT id, user_id, name, repo_url, port, status, url, logs, created_at
            FROM deployment
            """
        )
        conn.exec_driver_sql("DROP TABLE deployment")
        conn.exec_driver_sql("ALTER TABLE deployment_new RENAME TO deployment")

def migrate_deployment_stage():
    """Add the deployment stage column to existing databases."""
    with db.engine.begin() as conn:
        columns = conn.exec_driver_sql(
            "PRAGMA table_info('deployment')"
        ).fetchall()

        column_names = [row[1] for row in columns]

        if "stage" not in column_names:
            conn.exec_driver_sql(
                """
                ALTER TABLE deployment
                ADD COLUMN stage VARCHAR(80) NOT NULL DEFAULT 'Queued'
                """
            )
