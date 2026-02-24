import json
from datetime import datetime
from typing import Any

import requests
from flask import Flask, jsonify, render_template, request

from database import get_connection, init_db, parse_json_field
from ml.model_manager import ModelManager

app = Flask(__name__)
model_manager = ModelManager()


@app.get("/")
def index():
    return render_template("index.html")


def _developer_rows(connection) -> list[dict[str, Any]]:
    rows = connection.execute("SELECT * FROM developers ORDER BY name ASC").fetchall()
    developers = []
    for row in rows:
        developers.append(
            {
                "id": row["id"],
                "name": row["name"],
                "specialties": parse_json_field(row["specialties"], []),
                "bugs_solved": row["bugs_solved"],
                "total_assigned": row["total_assigned"],
                "accuracy": float(row["accuracy"] or 0),
            }
        )
    return developers


def _update_metrics_table(connection, model_metrics: dict[str, dict[str, float]]) -> None:
    name_map = {
        "naive_bayes": "Naive Bayes",
        "logistic_regression": "Logistic Regression",
        "svm": "Support Vector Machine",
        "random_forest": "Random Forest",
        "ensemble": "Ensemble (Voting)",
    }

    for key, values in model_metrics.items():
        model_name = name_map.get(key, key)
        connection.execute(
            """
            UPDATE model_metrics
            SET accuracy = ?, precision_score = ?, recall = ?, f1_score = ?, updated_at = ?
            WHERE model_name = ?
            """,
            (
                float(values.get("accuracy", 0)),
                float(values.get("precision", 0)),
                float(values.get("recall", 0)),
                float(values.get("f1", 0)),
                datetime.utcnow().isoformat(),
                model_name,
            ),
        )


@app.get("/api/developers")
def list_developers():
    with get_connection() as connection:
        return jsonify(_developer_rows(connection))


@app.post("/api/login/developer")
def developer_login():
    payload = request.get_json(silent=True) or {}
    password = payload.get("password", "")
    developer_name = payload.get("name", "")

    if password != "developer":
        return jsonify({"error": "Incorrect password"}), 401

    with get_connection() as connection:
        row = connection.execute(
            "SELECT name FROM developers WHERE name = ?",
            (developer_name,),
        ).fetchone()
        if not row:
            return jsonify({"error": "Select a valid developer"}), 400

    return jsonify({"ok": True, "developer": developer_name})


@app.post("/api/bugs/manual")
def submit_manual_bug():
    payload = request.get_json(silent=True) or {}
    title = (payload.get("title") or "").strip()
    body = (payload.get("body") or "").strip()
    labels = payload.get("labels") or []

    if not title:
        return jsonify({"error": "Enter a bug title"}), 400

    with get_connection() as connection:
        developers = _developer_rows(connection)
        # Replaces remote AI inference with local scikit-learn prediction.
        prediction = model_manager.predict(connection, title, body, labels, developers)
        confidence = float(prediction.get("confidence", 0))
        needs_manual = confidence < 70

        cursor = connection.execute(
            """
            INSERT INTO bugs (
                title, body, labels, source, assigned_developer, confidence,
                model_used, status, top_predictions, tfidf_keywords
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                title,
                body,
                json.dumps(labels),
                "manual",
                None if needs_manual else prediction.get("assigned_developer"),
                confidence,
                prediction.get("model_used"),
                "manual_assignment" if needs_manual else "open",
                json.dumps(prediction.get("top_predictions", [])),
                json.dumps(prediction.get("tfidf_keywords", [])),
            ),
        )

        bug_id = cursor.lastrowid

        action = "manual_assignment_required" if needs_manual else "auto_assigned"
        details = f'Bug "{title}" - Confidence: {confidence:.2f}%'
        connection.execute(
            """
            INSERT INTO audit_log (action, bug_id, developer_name, details)
            VALUES (?, ?, ?, ?)
            """,
            (action, bug_id, prediction.get("assigned_developer"), details),
        )

        if not needs_manual:
            connection.execute(
                """
                UPDATE developers
                SET total_assigned = total_assigned + 1
                WHERE name = ?
                """,
                (prediction.get("assigned_developer"),),
            )

        _update_metrics_table(connection, prediction.get("model_metrics", {}))
        connection.commit()

    return jsonify(prediction)


@app.post("/api/github/fetch")
def fetch_github_issues():
    payload = request.get_json(silent=True) or {}
    requested_count = int(payload.get("count", 10) or 10)
    issue_count = max(1, min(requested_count, 100))

    url = "https://api.github.com/repos/microsoft/vscode/issues"
    response = requests.get(
        url,
        params={"state": "all", "per_page": issue_count, "labels": "bug"},
        headers={"Accept": "application/vnd.github+json"},
        timeout=30,
    )

    if response.status_code != 200:
        return jsonify({"error": f"GitHub API error: {response.status_code}"}), 502

    issues = response.json()
    inserted = 0

    with get_connection() as connection:
        developers = _developer_rows(connection)

        for issue in issues:
            if "pull_request" in issue:
                continue

            issue_number = issue.get("number")
            exists = connection.execute(
                "SELECT id FROM bugs WHERE github_issue_number = ?",
                (issue_number,),
            ).fetchone()
            if exists:
                continue

            title = (issue.get("title") or "").strip()
            body = (issue.get("body") or "")[:3000]
            labels = [label.get("name", "") for label in issue.get("labels", [])]
            github_url = issue.get("html_url")

            prediction = model_manager.predict(connection, title, body, labels, developers)
            confidence = float(prediction.get("confidence", 0))
            needs_manual = confidence < 70

            connection.execute(
                """
                INSERT INTO bugs (
                    title, body, labels, github_url, github_issue_number, source,
                    assigned_developer, confidence, model_used, status,
                    top_predictions, tfidf_keywords
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    title,
                    body,
                    json.dumps(labels),
                    github_url,
                    issue_number,
                    "github",
                    None if needs_manual else prediction.get("assigned_developer"),
                    confidence,
                    prediction.get("model_used"),
                    "manual_assignment" if needs_manual else "open",
                    json.dumps(prediction.get("top_predictions", [])),
                    json.dumps(prediction.get("tfidf_keywords", [])),
                ),
            )
            inserted += 1

            if not needs_manual:
                connection.execute(
                    """
                    UPDATE developers
                    SET total_assigned = total_assigned + 1
                    WHERE name = ?
                    """,
                    (prediction.get("assigned_developer"),),
                )

            _update_metrics_table(connection, prediction.get("model_metrics", {}))

        connection.execute(
            """
            INSERT INTO audit_log (action, details)
            VALUES (?, ?)
            """,
            ("github_fetch", f"Fetched {inserted} bugs from VS Code repository"),
        )

        connection.commit()

    return jsonify({"inserted": inserted})


@app.get("/api/bugs")
def list_bugs():
    include_manual = (request.args.get("include_manual") or "false").lower() == "true"

    with get_connection() as connection:
        query = "SELECT * FROM bugs"
        params: tuple[Any, ...] = ()
        if not include_manual:
            query += " WHERE status != ?"
            params = ("manual_assignment",)
        query += " ORDER BY datetime(created_at) DESC"

        rows = connection.execute(query, params).fetchall()
        bugs = []
        for row in rows:
            bugs.append(
                {
                    "id": row["id"],
                    "title": row["title"],
                    "body": row["body"],
                    "labels": parse_json_field(row["labels"], []),
                    "github_url": row["github_url"],
                    "source": row["source"],
                    "assigned_developer": row["assigned_developer"],
                    "confidence": row["confidence"],
                    "model_used": row["model_used"],
                    "status": row["status"],
                    "top_predictions": parse_json_field(row["top_predictions"], []),
                    "tfidf_keywords": parse_json_field(row["tfidf_keywords"], []),
                    "created_at": row["created_at"],
                }
            )

    return jsonify(bugs)


@app.get("/api/manual-bugs")
def manual_bugs():
    with get_connection() as connection:
        rows = connection.execute(
            """
            SELECT * FROM bugs
            WHERE status = 'manual_assignment'
            ORDER BY datetime(created_at) DESC
            """
        ).fetchall()

        data = []
        for row in rows:
            data.append(
                {
                    "id": row["id"],
                    "title": row["title"],
                    "body": row["body"],
                    "confidence": row["confidence"],
                    "status": row["status"],
                    "top_predictions": parse_json_field(row["top_predictions"], []),
                }
            )

    return jsonify(data)


@app.post("/api/manual-assign")
def manual_assign_bug():
    payload = request.get_json(silent=True) or {}
    bug_id = payload.get("bug_id")
    developer_name = payload.get("developer_name")

    if not bug_id or not developer_name:
        return jsonify({"error": "Missing bug_id or developer_name"}), 400

    with get_connection() as connection:
        connection.execute(
            """
            UPDATE bugs
            SET assigned_developer = ?, status = 'open'
            WHERE id = ?
            """,
            (developer_name, bug_id),
        )
        connection.execute(
            """
            UPDATE developers
            SET total_assigned = total_assigned + 1
            WHERE name = ?
            """,
            (developer_name,),
        )
        connection.execute(
            """
            INSERT INTO audit_log (action, bug_id, developer_name, details)
            VALUES ('manual_assignment', ?, ?, ?)
            """,
            (bug_id, developer_name, f"Manually assigned to {developer_name}"),
        )
        connection.commit()

    return jsonify({"ok": True})


@app.get("/api/model-metrics")
def model_metrics():
    with get_connection() as connection:
        rows = connection.execute(
            """
            SELECT * FROM model_metrics
            ORDER BY f1_score DESC
            """
        ).fetchall()

        metrics = []
        for row in rows:
            metrics.append(
                {
                    "model_name": row["model_name"],
                    "accuracy": row["accuracy"],
                    "precision_score": row["precision_score"],
                    "recall": row["recall"],
                    "f1_score": row["f1_score"],
                }
            )

    return jsonify(metrics)


@app.get("/api/audit")
def audit_entries():
    with get_connection() as connection:
        rows = connection.execute(
            """
            SELECT * FROM audit_log
            ORDER BY datetime(created_at) DESC
            LIMIT 30
            """
        ).fetchall()

        entries = []
        for row in rows:
            entries.append(
                {
                    "id": row["id"],
                    "action": row["action"],
                    "developer_name": row["developer_name"],
                    "details": row["details"],
                    "created_at": row["created_at"],
                }
            )

    return jsonify(entries)


@app.get("/api/developer/bugs")
def developer_bugs():
    developer_name = (request.args.get("name") or "").strip()
    if not developer_name:
        return jsonify([])

    with get_connection() as connection:
        rows = connection.execute(
            """
            SELECT * FROM bugs
            WHERE assigned_developer = ?
            ORDER BY datetime(created_at) DESC
            """,
            (developer_name,),
        ).fetchall()

        items = []
        for row in rows:
            items.append(
                {
                    "id": row["id"],
                    "title": row["title"],
                    "body": row["body"],
                    "confidence": row["confidence"],
                    "model_used": row["model_used"],
                    "status": row["status"],
                    "source": row["source"],
                    "tfidf_keywords": parse_json_field(row["tfidf_keywords"], []),
                    "created_at": row["created_at"],
                }
            )

        solved_count = sum(1 for item in items if item["status"] == "solved")
        total_count = len(items)
        accuracy = round((solved_count / total_count) * 100, 2) if total_count else 0

    return jsonify(
        {
            "bugs": items,
            "stats": {"total": total_count, "solved": solved_count, "accuracy": accuracy},
        }
    )


@app.post("/api/bugs/<int:bug_id>/solve")
def mark_bug_solved(bug_id: int):
    payload = request.get_json(silent=True) or {}
    developer_name = payload.get("developer_name")

    with get_connection() as connection:
        connection.execute(
            "UPDATE bugs SET status = 'solved' WHERE id = ?",
            (bug_id,),
        )
        if developer_name:
            connection.execute(
                "UPDATE developers SET bugs_solved = bugs_solved + 1 WHERE name = ?",
                (developer_name,),
            )
        connection.execute(
            """
            INSERT INTO audit_log (action, bug_id, developer_name, details)
            VALUES ('bug_solved', ?, ?, ?)
            """,
            (bug_id, developer_name, f"Marked solved by {developer_name}"),
        )
        connection.commit()

    return jsonify({"ok": True})


@app.delete("/api/bugs/<int:bug_id>")
def delete_bug(bug_id: int):
    actor = request.args.get("actor", "user")
    developer_name = request.args.get("developer_name")

    with get_connection() as connection:
        connection.execute("DELETE FROM bugs WHERE id = ?", (bug_id,))
        details = "Deleted by user" if actor == "user" else f"Deleted by {developer_name or 'developer'}"
        connection.execute(
            """
            INSERT INTO audit_log (action, bug_id, developer_name, details)
            VALUES ('bug_deleted', ?, ?, ?)
            """,
            (bug_id, developer_name, details),
        )
        connection.commit()

    return jsonify({"ok": True})


if __name__ == "__main__":
    # Replaces managed cloud database setup with local SQLite initialization.
    init_db()
    app.run(debug=True, host="127.0.0.1", port=5000)
