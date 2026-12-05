"""Shared database operations for HTML pages and the JSON API."""

from fastapi import HTTPException

PROJECT_SELECT = """
SELECT p.*, count(t.id) AS task_count,
       coalesce(sum(t.status = 'done'), 0) AS done_count
FROM projects AS p LEFT JOIN tasks AS t ON t.project_id = p.id
"""
TASK_SELECT = """
SELECT t.*, p.name AS project_name
FROM tasks AS t JOIN projects AS p ON p.id = t.project_id
"""


def list_projects(db):
    rows = db.execute(PROJECT_SELECT + " GROUP BY p.id ORDER BY p.id")
    return [dict(row) for row in rows]


def get_project(db, project_id):
    row = db.execute(
        PROJECT_SELECT + " WHERE p.id = ? GROUP BY p.id", (project_id,),
    ).fetchone()
    if row is None:
        raise HTTPException(404, "Проект не найден")
    return dict(row)


def create_project(db, data):
    with db:
        cursor = db.execute(
            "INSERT INTO projects (name, description) VALUES (?, ?)",
            (data.name, data.description),
        )
    return get_project(db, cursor.lastrowid)


def update_project(db, project_id, data):
    get_project(db, project_id)
    with db:
        db.execute(
            "UPDATE projects SET name = ?, description = ? WHERE id = ?",
            (data.name, data.description, project_id),
        )
    return get_project(db, project_id)


def delete_project(db, project_id):
    get_project(db, project_id)
    with db:
        db.execute("DELETE FROM projects WHERE id = ?", (project_id,))


def list_tasks(db, project_id=None, status=None, q=""):
    clauses, values = [], []
    if project_id is not None:
        get_project(db, project_id)
        clauses.append("t.project_id = ?")
        values.append(project_id)
    if status:
        clauses.append("t.status = ?")
        values.append(status)
    query = TASK_SELECT
    if clauses:
        query += " WHERE " + " AND ".join(clauses)
    query += (
        " ORDER BY CASE t.priority WHEN 'high' THEN 0 "
        "WHEN 'medium' THEN 1 ELSE 2 END, "
        "t.due_date IS NULL, t.due_date, t.id DESC"
    )
    tasks = [dict(row) for row in db.execute(query, values)]
    # Python casefold handles Cyrillic; SQLite NOCASE handles ASCII only.
    if q:
        needle = q.strip().casefold()
        tasks = [task for task in tasks if needle in
                 (task["title"] + " " + task["description"]).casefold()]
    return tasks


def get_task(db, task_id):
    row = db.execute(TASK_SELECT + " WHERE t.id = ?", (task_id,)).fetchone()
    if row is None:
        raise HTTPException(404, "Задача не найдена")
    return dict(row)


def task_values(data):
    return (
        data.project_id, data.title, data.description, data.status,
        data.priority, data.due_date.isoformat() if data.due_date else None,
    )


def create_task(db, data):
    get_project(db, data.project_id)
    with db:
        cursor = db.execute(
            "INSERT INTO tasks "
            "(project_id, title, description, status, priority, due_date) "
            "VALUES (?, ?, ?, ?, ?, ?)", task_values(data),
        )
    return get_task(db, cursor.lastrowid)


def update_task(db, task_id, data):
    get_task(db, task_id)
    get_project(db, data.project_id)
    with db:
        db.execute(
            "UPDATE tasks SET project_id = ?, title = ?, description = ?, "
            "status = ?, priority = ?, due_date = ? WHERE id = ?",
            (*task_values(data), task_id),
        )
    return get_task(db, task_id)


def delete_task(db, task_id):
    get_task(db, task_id)
    with db:
        db.execute("DELETE FROM tasks WHERE id = ?", (task_id,))
