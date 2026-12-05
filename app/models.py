"""SQLite tables and validated request/response models."""

from datetime import date
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

Status = Literal["todo", "in_progress", "done"]
Priority = Literal["low", "medium", "high"]

STATUS_LABELS = {
    "todo": "К выполнению",
    "in_progress": "В работе",
    "done": "Готово",
}
PRIORITY_LABELS = {
    "low": "Низкий", "medium": "Средний", "high": "Высокий",
}

SCHEMA = """
CREATE TABLE IF NOT EXISTS projects (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    name TEXT NOT NULL CHECK(length(trim(name)) BETWEEN 1 AND 100),
    description TEXT NOT NULL DEFAULT '',
    created_at TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%SZ', 'now'))
);
CREATE TABLE IF NOT EXISTS tasks (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    project_id INTEGER NOT NULL REFERENCES projects(id) ON DELETE CASCADE,
    title TEXT NOT NULL CHECK(length(trim(title)) BETWEEN 1 AND 150),
    description TEXT NOT NULL DEFAULT '',
    status TEXT NOT NULL DEFAULT 'todo'
        CHECK(status IN ('todo', 'in_progress', 'done')),
    priority TEXT NOT NULL DEFAULT 'medium'
        CHECK(priority IN ('low', 'medium', 'high')),
    due_date TEXT,
    created_at TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%SZ', 'now'))
);
CREATE INDEX IF NOT EXISTS tasks_project_id_idx ON tasks(project_id);
"""


class InputModel(BaseModel):
    """Reject unknown fields and trim text before validation."""

    model_config = ConfigDict(str_strip_whitespace=True, extra="forbid")


class ProjectInput(InputModel):
    name: str = Field(min_length=1, max_length=100)
    description: str = Field(default="", max_length=2000)


class TaskInput(InputModel):
    project_id: int = Field(gt=0)
    title: str = Field(min_length=1, max_length=150)
    description: str = Field(default="", max_length=5000)
    status: Status = "todo"
    priority: Priority = "medium"
    due_date: date | None = None


class ProjectOutput(ProjectInput):
    id: int
    created_at: str
    task_count: int
    done_count: int


class TaskOutput(TaskInput):
    id: int
    created_at: str
    project_name: str
