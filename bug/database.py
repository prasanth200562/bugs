import json
import sqlite3
from pathlib import Path
from typing import Any

BASE_DIR = Path(__file__).resolve().parent
DATA_DIR = BASE_DIR / "data"
DB_PATH = DATA_DIR / "bugs.db"

DEFAULT_DEVELOPERS = [
    ("Alice Chen", ["ui", "frontend", "css", "react"]),
    ("Bob Kumar", ["backend", "api", "database", "performance"]),
    ("Carol Smith", ["testing", "ci-cd", "debugging", "automation"]),
    ("David Park", ["security", "authentication", "encryption"]),
    ("Eve Johnson", ["documentation", "localization", "accessibility"]),
]

MODEL_NAMES = [
    "Naive Bayes",
    "Logistic Regression",
    "Support Vector Machine",
    "Random Forest",
    "Ensemble (Voting)",
]


def get_connection() -> sqlite3.Connection:
    DATA_DIR.mkdir(parents=True, exist_ok=True)
    connection = sqlite3.connect(DB_PATH)
    connection.row_factory = sqlite3.Row
    return connection


def _create_tables(connection: sqlite3.Connection) -> None:
    connection.executescript(
        """
        CREATE TABLE IF NOT EXISTS developers (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            name TEXT NOT NULL UNIQUE,
            specialties TEXT NOT NULL DEFAULT '[]',
            bugs_solved INTEGER NOT NULL DEFAULT 0,
            total_assigned INTEGER NOT NULL DEFAULT 0,
            accuracy REAL NOT NULL DEFAULT 0,
            created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
        );

        CREATE TABLE IF NOT EXISTS bugs (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            title TEXT NOT NULL,
            body TEXT NOT NULL DEFAULT '',
            labels TEXT NOT NULL DEFAULT '[]',
            github_url TEXT,
            github_issue_number INTEGER,
            source TEXT NOT NULL DEFAULT 'manual' CHECK (source IN ('manual', 'github')),
            assigned_developer TEXT,
            confidence REAL,
            model_used TEXT,
            status TEXT NOT NULL DEFAULT 'open' CHECK (status IN ('open', 'solved', 'manual_assignment')),
            top_predictions TEXT NOT NULL DEFAULT '[]',
            tfidf_keywords TEXT NOT NULL DEFAULT '[]',
            created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
            UNIQUE(github_issue_number)
        );

        CREATE TABLE IF NOT EXISTS audit_log (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            action TEXT NOT NULL,
            bug_id INTEGER,
            developer_name TEXT,
            details TEXT,
            created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
            FOREIGN KEY (bug_id) REFERENCES bugs(id) ON DELETE SET NULL
        );

        CREATE TABLE IF NOT EXISTS model_metrics (
            model_name TEXT PRIMARY KEY,
            accuracy REAL NOT NULL DEFAULT 0,
            precision_score REAL NOT NULL DEFAULT 0,
            recall REAL NOT NULL DEFAULT 0,
            f1_score REAL NOT NULL DEFAULT 0,
            updated_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
        );
        """
    )


def _seed_developers(connection: sqlite3.Connection) -> None:
    for name, specialties in DEFAULT_DEVELOPERS:
        connection.execute(
            """
            INSERT OR IGNORE INTO developers (name, specialties)
            VALUES (?, ?)
            """,
            (name, json.dumps(specialties)),
        )


def _seed_model_metrics(connection: sqlite3.Connection) -> None:
    for model_name in MODEL_NAMES:
        connection.execute(
            """
            INSERT OR IGNORE INTO model_metrics (model_name)
            VALUES (?)
            """,
            (model_name,),
        )


def init_db() -> None:
    # Local schema bootstrap replacing managed database provisioning.
    with get_connection() as connection:
        _create_tables(connection)
        _seed_developers(connection)
        _seed_model_metrics(connection)
        connection.commit()


def parse_json_field(value: Any, default: Any) -> Any:
    if value is None:
        return default
    if isinstance(value, (list, dict)):
        return value
    try:
        return json.loads(value)
    except Exception:
        return default
