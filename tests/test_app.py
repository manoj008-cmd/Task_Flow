"""Automated tests for TaskFlow endpoints."""

from __future__ import annotations

import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app import create_app


@pytest.fixture()
def client(tmp_path: Path):
    """Create a test client backed by a temporary SQLite database."""
    db_file = tmp_path / "test_taskflow.db"
    app = create_app({"TESTING": True, "DATABASE_PATH": str(db_file)})
    with app.test_client() as test_client:
        yield test_client


def test_index_page(client):
    res = client.get("/")
    assert res.status_code == 200
    assert b"TaskFlow" in res.data


def test_health_endpoint(client):
    res = client.get("/health")
    assert res.status_code == 200
    data = res.get_json()
    assert data["status"] == "healthy"
    assert data["database"] == "connected"


def test_create_and_list_tasks(client):
    create_res = client.post(
        "/tasks",
        json={
            "title": "Build Flask backend",
            "description": "Implement CRUD and health endpoint",
            "priority": "High",
            "due_date": "2026-12-10",
        },
    )
    assert create_res.status_code == 201
    created = create_res.get_json()["task"]
    assert created["title"] == "Build Flask backend"
    assert created["priority"] == "High"
    assert created["status"] == "pending"
    assert created["due_date"] == "2026-12-10"

    list_res = client.get("/tasks")
    assert list_res.status_code == 200
    data = list_res.get_json()
    assert data["count"] == 1
    assert data["tasks"][0]["id"] == created["id"]


def test_search_and_filter_tasks(client):
    client.post(
        "/tasks",
        json={"title": "Write Dockerfile", "priority": "High", "due_date": "2026-12-05"},
    )
    client.post(
        "/tasks",
        json={"title": "Update README", "priority": "Low", "status": "completed"},
    )

    search_res = client.get("/tasks?search=docker")
    assert search_res.status_code == 200
    assert search_res.get_json()["count"] == 1
    assert search_res.get_json()["tasks"][0]["title"] == "Write Dockerfile"

    priority_res = client.get("/tasks?priority=Low")
    assert priority_res.status_code == 200
    assert priority_res.get_json()["count"] == 1
    assert priority_res.get_json()["tasks"][0]["title"] == "Update README"

    status_res = client.get("/tasks?status=completed")
    assert status_res.status_code == 200
    assert status_res.get_json()["count"] == 1


def test_update_and_delete_task(client):
    create_res = client.post("/tasks", json={"title": "Initial title"})
    task_id = create_res.get_json()["task"]["id"]

    update_res = client.put(
        f"/tasks/{task_id}",
        json={"title": "Updated title", "priority": "High", "status": "completed"},
    )
    assert update_res.status_code == 200
    updated = update_res.get_json()["task"]
    assert updated["title"] == "Updated title"
    assert updated["priority"] == "High"
    assert updated["status"] == "completed"

    delete_res = client.delete(f"/tasks/{task_id}")
    assert delete_res.status_code == 200

    missing_res = client.put(f"/tasks/{task_id}", json={"title": "Nope"})
    assert missing_res.status_code == 404


def test_validation_errors(client):
    assert client.post("/tasks", json={"title": "   "}).status_code == 400
    assert client.post("/tasks", json={"title": "Test", "priority": "Urgent"}).status_code == 400
    assert client.post("/tasks", json={"title": "Test", "due_date": "12-10-2026"}).status_code == 400
    assert client.get("/tasks?priority=Invalid").status_code == 400
    assert client.delete("/tasks/999").status_code == 404
