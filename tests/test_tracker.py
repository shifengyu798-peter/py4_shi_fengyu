"""Behavioral checks using disposable databases, never data/tracker.db."""

import sqlite3

import pytest
from fastapi.testclient import TestClient

from app.main import create_app


@pytest.fixture
def client(tmp_path):
    with TestClient(create_app(tmp_path / "test.db", seed=False)) as session:
        yield session


def project(client, name="Учёба"):
    response = client.post("/api/projects", json={"name": name})
    assert response.status_code == 201
    return response.json()["id"]


def task(client, project_id, **changes):
    data = {"project_id": project_id, "title": "Повторить SQL"}
    data.update(changes)
    response = client.post("/api/tasks", json=data)
    assert response.status_code == 201
    return response.json()


def test_project_crud(client):
    response = client.post("/api/projects", json={"name": " Проект "})
    assert response.status_code == 201
    assert response.json()["name"] == "Проект"
    url = response.headers["location"]
    assert client.get(url).json()["task_count"] == 0
    assert len(client.get("/api/projects").json()) == 1
    changed = client.put(url, json={
        "name": "Новое имя", "description": "Цель",
    })
    assert changed.status_code == 200
    assert changed.json()["description"] == "Цель"
    deleted = client.delete(url)
    assert deleted.status_code == 204 and deleted.content == b""
    assert client.get(url).status_code == 404


def test_task_crud_and_move_between_projects(client):
    first, second = project(client), project(client, "Личное")
    result = task(client, first, due_date="2026-12-20")
    url = f"/api/tasks/{result['id']}"
    assert client.get(url).json()["due_date"] == "2026-12-20"
    updated = client.put(url, json={
        "project_id": second, "title": "Изменено", "status": "done",
        "priority": "high", "due_date": None,
    })
    assert updated.status_code == 200
    assert updated.json()["project_name"] == "Личное"
    assert updated.json()["due_date"] is None
    assert client.get(f"/api/projects/{first}").json()["task_count"] == 0
    assert client.get(f"/api/projects/{second}").json()["done_count"] == 1
    assert client.delete(url).status_code == 204
    assert client.get(url).status_code == 404


def test_delete_project_cascades_and_keeps_other_project(client):
    first, second = project(client), project(client, "Другое")
    removed = task(client, first)
    kept = task(client, second)
    assert client.delete(f"/api/projects/{first}").status_code == 204
    assert client.get(f"/api/tasks/{removed['id']}").status_code == 404
    assert client.get(f"/api/tasks/{kept['id']}").status_code == 200
    path = client.app.state.database_path
    with sqlite3.connect(path) as db:
        assert db.execute("PRAGMA foreign_key_check").fetchall() == []
        assert db.execute("SELECT count(*) FROM tasks").fetchone()[0] == 1


def test_search_and_combined_filters(client):
    first, second = project(client), project(client, "Другое")
    wanted = task(client, first, title="Повторить МАТЕМАТИКУ", status="done")
    task(client, first, title="Математику завтра", status="todo")
    task(client, second, description="Математику", status="done")
    results = client.get("/api/tasks", params={
        "project_id": first, "status": "done", "q": "математику",
    }).json()
    assert [row["id"] for row in results] == [wanted["id"]]
    assert client.get("/api/tasks", params={"q": "%' OR 1=1 --"}).json() == []


@pytest.mark.parametrize("changes", [
    {"title": "   "}, {"title": "x" * 151}, {"description": "x" * 5001},
    {"status": "unknown"}, {"priority": "urgent"},
    {"due_date": "2026-02-30"}, {"project_id": 0}, {"extra": "ignored?"},
])
def test_invalid_task_rejected_without_writing(client, changes):
    data = {"project_id": project(client), "title": "Valid"}
    data.update(changes)
    response = client.post("/api/tasks", json=data)
    assert response.status_code == 422
    assert client.get("/api/tasks").json() == []


@pytest.mark.parametrize("payload", [{"name": " "}, {"name": "x" * 101}, {}])
def test_invalid_project(client, payload):
    assert client.post("/api/projects", json=payload).status_code == 422
    assert client.get("/api/projects").json() == []


def test_missing_entities_and_invalid_filters(client):
    for path in ("/api/projects/999", "/api/tasks/999"):
        assert client.get(path).status_code == 404
        assert client.delete(path).status_code == 404
    assert client.post("/api/tasks", json={
        "project_id": 999, "title": "No parent",
    }).status_code == 404
    updated = client.put("/api/projects/999", json={"name": "x"})
    assert updated.status_code == 404
    assert client.get("/api/tasks?project_id=999").status_code == 404
    for query in ("status=bad", "project_id=0", "q=" + "x" * 201):
        assert client.get("/api/tasks?" + query).status_code == 422


def test_failed_task_move_does_not_change_existing_record(client):
    result = task(client, project(client))
    url = f"/api/tasks/{result['id']}"
    assert client.put(url, json={
        "project_id": 999, "title": "Should not change",
    }).status_code == 404
    assert client.get(url).json() == result


def test_data_survives_restart_and_seed_is_not_duplicated(tmp_path):
    path = tmp_path / "persist.db"
    with TestClient(create_app(path)) as first:
        assert len(first.get("/api/projects").json()) == 3
        assert len(first.get("/api/tasks").json()) == 7
        created = project(first, "Keep me")
        task(first, created, title="Saved after restart")
    with TestClient(create_app(path)) as second:
        assert len(second.get("/api/projects").json()) == 4
        assert len(second.get("/api/tasks").json()) == 8
        saved = second.get(f"/api/projects/{created}").json()
        assert saved["name"] == "Keep me"


def test_html_create_edit_status_delete_and_api_share_data(client):
    response = client.post("/projects/new", data={"name": "HTML project"},
                           follow_redirects=False)
    assert response.status_code == 303
    project_url = response.headers["location"]
    project_id = int(project_url.rsplit("/", 1)[1])
    assert client.get(project_url).status_code == 200
    assert client.post(project_url + "/edit", data={
        "name": "Renamed", "description": "From form",
    }).status_code == 200
    renamed = client.get(f"/api/projects/{project_id}").json()
    assert renamed["name"] == "Renamed"
    form = {"project_id": project_id, "title": "From HTML", "due_date": ""}
    response = client.post("/tasks/new", data=form, follow_redirects=False)
    assert response.status_code == 303
    url = response.headers["location"]
    assert "From HTML" in client.get(url).text
    form["title"] = "Edited via HTML"
    assert client.post(url + "/edit", data=form).status_code == 200
    moved = client.post(url + "/status", data={"status": "done"})
    assert moved.status_code == 200
    assert client.get("/api" + url).json()["status"] == "done"
    assert client.get(url + "/delete").status_code == 200
    assert client.get("/api" + url).status_code == 200  # GET never deletes.
    assert client.post(url + "/delete").status_code == 200
    assert client.get("/api" + url).status_code == 404
    assert client.post(project_url + "/delete").status_code == 200
    assert client.get("/api/projects").json() == []


def test_forms_preserve_values_and_explain_errors(client):
    project_id = project(client)
    response = client.post("/tasks/new", data={
        "project_id": project_id, "title": " ", "description": "Keep text",
    })
    assert response.status_code == 422
    assert "Keep text" in response.text
    assert "заполните это поле" in response.text
    assert client.post("/projects/new", data={"name": " "}).status_code == 422
    assert client.get("/api/tasks").json() == []


def test_empty_state_new_routes_filters_and_html_errors(client):
    assert "Начните с первого проекта" in client.get("/").text
    assert "Сначала нужен проект" in client.get("/tasks/new").text
    assert client.get("/projects/new").status_code == 200
    assert client.get("/?q=&status=").status_code == 200
    assert client.get("/?status=bad").status_code == 422
    for path in ("/not-found", "/tasks/999", "/projects/999"):
        response = client.get(path)
        assert response.status_code == 404
        assert "text/html" in response.headers["content-type"]


def test_untrusted_text_is_escaped_in_html(client):
    value = '<script>alert("test")</script>'
    result = task(client, project(client, value), title=value)
    response = client.get(f"/tasks/{result['id']}")
    assert "<script>" not in response.text
    assert "&lt;script&gt;" in response.text
    assert client.get(f"/api/tasks/{result['id']}").json()["title"] == value


def test_openapi_and_assets(client):
    assert client.get("/docs").status_code == 200
    schema = client.get("/openapi.json").json()
    methods = set(schema["paths"]["/api/tasks/{task_id}"])
    assert methods == {"get", "put", "delete"}
    assert "201" in schema["paths"]["/api/projects"]["post"]["responses"]
    assert client.get("/static/style.css").status_code == 200
    assert client.get("/static/favicon.svg").status_code == 200
