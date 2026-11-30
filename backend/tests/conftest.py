"""Shared test environment.

The backend reads its database settings from the environment at import time, so
the test process configures them here before any ``src`` module is imported.
Integration tests are skipped unless ``TEST_DATABASE_URL`` is set to a MySQL 8 /
MariaDB database; the URL's parts are propagated into ``DB_*`` variables.
"""

import os
from urllib.parse import urlsplit


_database_url = os.getenv("TEST_DATABASE_URL")
if _database_url:
    parts = urlsplit(_database_url)
    os.environ.update({
        "DB_DRIVER": "mysql+pymysql",
        "DB_HOST": parts.hostname or "127.0.0.1",
        "DB_CONNECT_PORT": str(parts.port or 3306),
        "DB_NAME": (parts.path or "/").lstrip("/"),
        "DB_USER": parts.username or "",
        "DB_PASSWORD": parts.password or "",
    })

os.environ.setdefault("COMPOSE_PROJECT_NAME", "evidence-tests")
os.environ.setdefault("JWT_SECRET", "x" * 40)
os.environ.setdefault("REDIS_URL", "redis://127.0.0.1:6379/15")
os.environ.setdefault("DEMO_PASSWORD", "pw")
os.environ.setdefault("DB_DRIVER", "mysql+pymysql")
os.environ.setdefault("DB_NAME", "evidence_tests")
os.environ.setdefault("DB_USER", "scenario")
os.environ.setdefault("DB_PASSWORD", "scenario")
os.environ.setdefault("SEED_DEMO", "false")
