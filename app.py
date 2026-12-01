"""TaskFlow Flask application."""

from __future__ import annotations

import os
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from flask import Flask, jsonify, render_template, request

from db import check_db_health, get_db, init_db, row_to_dict

VALID_PRIORITIES = ("Low", "Medium", "High")
VALID_STATUSES = ("pending", "completed")
BASE_DIR = Path(__file__).resolve().parent


def _utc_now_iso() -> str:
    """Return current UTC timestamp in ISO-8601 format."""
    return datetime.now(timezone.utc).isoformat()


def _parse_due_date(value: Any) -> tuple[str | None, str | None]:
    """Validate optional YYYY-MM-DD due date; returns (normalized_value, error)."""
    if value is None:
        return None, None
    if not isinstance(value, str):
        return None, "due_date must be a string in YYYY-MM-DD format."
    cleaned = value.strip()
    if not cleaned:
        return None, None
    try:
        datetime.strptime(cleaned, "%Y-%m-%d")
    except ValueError:
        return None, "due_date must follow YYYY-MM-DD format."
    return cleaned, None


def _validate_task_payload(
    payload: dict[str, Any], *, partial: bool = False
) -> tuple[dict[str, Any], str | None]:
    """Validate create or update task payload and return normalized fields."""
    fields: dict[str, Any] = {}

    if not partial or "title" in payload:
        title = payload.get("title")
        if not isinstance(title, str) or not title.strip():
            return {}, "title is required and must be a non-empty string."
        cleaned_title = title.strip()
        if len(cleaned_title) > 200:
            return {}, "title must be 200 characters or fewer."
        fields["title"] = cleaned_title

    if "description" in payload:
        description = payload.get("description")
        if description is None:
            fields["description"] = ""
        elif isinstance(description, str):
            fields["description"] = description.strip()
        else:
            return {}, "description must be a string."
    elif not partial:
        fields["description"] = ""

    if "priority" in payload:
        priority = payload.get("priority")
        if priority not in VALID_PRIORITIES:
            return {}, f"priority must be one of: {', '.join(VALID_PRIORITIES)}."
        fields["priority"] = priority
    elif not partial:
        fields["priority"] = "Medium"

    if "status" in payload:
        status = payload.get("status")
        if status not in VALID_STATUSES:
            return {}, f"status must be one of: {', '.join(VALID_STATUSES)}."
        fields["status"] = status
    elif not partial:
        fields["status"] = "pending"

    if "due_date" in payload:
        due_date, err = _parse_due_date(payload.get("due_date"))
        if err:
            return {}, err
        fields["due_date"] = due_date
    elif not partial:
        fields["due_date"] = None

    return fields, None


def create_app(test_config: dict[str, Any] | None = None) -> Flask:
    """Application factory for TaskFlow."""
    app = Flask(__name__)
    default_db = os.environ.get("DATABASE_PATH", str(BASE_DIR / "taskflow.db"))
    app.config.from_mapping(
        DATABASE_PATH=default_db,
        APP_VERSION=os.environ.get("APP_VERSION", "0.1.0"),
    )
    if test_config:
        app.config.update(test_config)

    init_db(app)

    @app.get("/")
    def index():
        """Render the TaskFlow web interface."""
        return render_template("index.html")

    @app.get("/health")
    def health():
        """Report application and database health status."""
        timestamp = _utc_now_iso()
        try:
            db_ok = check_db_health()
        except Exception as exc:  # pragma: no cover - defensive runtime check
            return (
                jsonify(
                    {
                        "status": "unhealthy",
                        "service": "taskflow",
                        "database": "disconnected",
                        "error": str(exc),
                        "timestamp": timestamp,
                    }
                ),
                503,
            )

        if not db_ok:
            return (
                jsonify(
                    {
                        "status": "unhealthy",
                        "service": "taskflow",
                        "database": "disconnected",
                        "timestamp": timestamp,
                    }
                ),
                503,
            )

        return (
            jsonify(
                {
                    "status": "healthy",
                    "service": "taskflow",
                    "version": app.config["APP_VERSION"],
                    "database": "connected",
                    "timestamp": timestamp,
                }
            ),
            200,
        )

    @app.get("/tasks")
    def list_tasks():
        """Retrieve tasks with optional search, priority, and status filters."""
        search = (request.args.get("search") or request.args.get("q") or "").strip()
        priority = (request.args.get("priority") or "").strip()
        status = (request.args.get("status") or "").strip()
        sort_by = (request.args.get("sort") or "created_at").strip()

        conditions: list[str] = []
        params: list[Any] = []

        if search:
            conditions.append("(LOWER(title) LIKE ? OR LOWER(description) LIKE ?)")
            pattern = f"%{search.lower()}%"
            params.extend([pattern, pattern])

        if priority:
            if priority not in VALID_PRIORITIES:
                return (
                    jsonify(
                        {
                            "error": f"Invalid priority filter. Must be one of: {', '.join(VALID_PRIORITIES)}."
                        }
                    ),
                    400,
                )
            conditions.append("priority = ?")
            params.append(priority)

        if status:
            if status not in VALID_STATUSES:
                return (
                    jsonify(
                        {
                            "error": f"Invalid status filter. Must be one of: {', '.join(VALID_STATUSES)}."
                        }
                    ),
                    400,
                )
            conditions.append("status = ?")
            params.append(status)

        order_clauses = {
            "created_at": "created_at DESC, id DESC",
            "due_date": "CASE WHEN due_date IS NULL THEN 1 ELSE 0 END, due_date ASC, id DESC",
            "priority": "CASE priority WHEN 'High' THEN 1 WHEN 'Medium' THEN 2 ELSE 3 END, id DESC",
        }
        order_sql = order_clauses.get(sort_by)
        if not order_sql:
            return (
                jsonify(
                    {
                        "error": f"Invalid sort parameter. Must be one of: {', '.join(order_clauses)}."
                    }
                ),
                400,
            )

        where_sql = f"WHERE {' AND '.join(conditions)}" if conditions else ""
        query = f"SELECT * FROM tasks {where_sql} ORDER BY {order_sql}"

        db = get_db()
        rows = db.execute(query, params).fetchall()
        tasks = [row_to_dict(row) for row in rows]
        return jsonify({"tasks": tasks, "count": len(tasks)}), 200

    @app.post("/tasks")
    def create_task():
        """Create a new task."""
        payload = request.get_json(silent=True)
        if not isinstance(payload, dict):
            return jsonify({"error": "Request body must be valid JSON."}), 400

        fields, err = _validate_task_payload(payload, partial=False)
        if err:
            return jsonify({"error": err}), 400

        now = _utc_now_iso()
        db = get_db()
        cursor = db.execute(
            """
            INSERT INTO tasks (title, description, priority, status, due_date, created_at, updated_at)
            VALUES (?, ?, ?, ?, ?, ?, ?)
            """,
            (
                fields["title"],
                fields["description"],
                fields["priority"],
                fields["status"],
                fields["due_date"],
                now,
                now,
            ),
        )
        db.commit()

        row = db.execute("SELECT * FROM tasks WHERE id = ?", (cursor.lastrowid,)).fetchone()
        return (
            jsonify(
                {
                    "task": row_to_dict(row),
                    "message": "Task created successfully",
                }
            ),
            201,
        )

    @app.put("/tasks/<int:task_id>")
    def update_task(task_id: int):
        """Update an existing task by ID."""
        payload = request.get_json(silent=True)
        if not isinstance(payload, dict):
            return jsonify({"error": "Request body must be valid JSON."}), 400

        db = get_db()
        existing = db.execute("SELECT * FROM tasks WHERE id = ?", (task_id,)).fetchone()
        if existing is None:
            return jsonify({"error": f"Task {task_id} not found."}), 404

        fields, err = _validate_task_payload(payload, partial=True)
        if err:
            return jsonify({"error": err}), 400
        if not fields:
            return jsonify({"error": "No updatable fields provided."}), 400

        fields["updated_at"] = _utc_now_iso()
        assignments = ", ".join(f"{column} = ?" for column in fields)
        values = [*fields.values(), task_id]

        db.execute(f"UPDATE tasks SET {assignments} WHERE id = ?", values)
        db.commit()

        updated = db.execute("SELECT * FROM tasks WHERE id = ?", (task_id,)).fetchone()
        return (
            jsonify(
                {
                    "task": row_to_dict(updated),
                    "message": "Task updated successfully",
                }
            ),
            200,
        )

    @app.delete("/tasks/<int:task_id>")
    def delete_task(task_id: int):
        """Delete a task by ID."""
        db = get_db()
        existing = db.execute("SELECT id FROM tasks WHERE id = ?", (task_id,)).fetchone()
        if existing is None:
            return jsonify({"error": f"Task {task_id} not found."}), 404

        db.execute("DELETE FROM tasks WHERE id = ?", (task_id,))
        db.commit()
        return jsonify({"message": "Task deleted successfully", "id": task_id}), 200

    return app


app = create_app()

if __name__ == "__main__":
    port = int(os.environ.get("PORT", "5000"))
    debug = os.environ.get("FLASK_DEBUG", "false").lower() == "true"
    app.run(host="0.0.0.0", port=port, debug=debug)
