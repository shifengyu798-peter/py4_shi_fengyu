"""Documented CRUD API; the same SQLite records are shown on web pages."""

import sqlite3
from typing import Annotated

from fastapi import APIRouter, Depends, Query, Response

from app import repository as repo
from app.db import get_db
from app.models import (
    ProjectInput, ProjectOutput, Status, TaskInput, TaskOutput,
)

router = APIRouter(prefix="/api")
Database = Annotated[sqlite3.Connection, Depends(get_db)]


@router.get("/projects", response_model=list[ProjectOutput], tags=["Projects"])
def projects(db: Database):
    return repo.list_projects(db)


@router.post("/projects", response_model=ProjectOutput, status_code=201,
             tags=["Projects"])
def add_project(data: ProjectInput, response: Response, db: Database):
    result = repo.create_project(db, data)
    response.headers["Location"] = f"/api/projects/{result['id']}"
    return result


@router.get("/projects/{project_id}", response_model=ProjectOutput,
            tags=["Projects"])
def project(project_id: int, db: Database):
    return repo.get_project(db, project_id)


@router.put("/projects/{project_id}", response_model=ProjectOutput,
            tags=["Projects"])
def edit_project(project_id: int, data: ProjectInput, db: Database):
    return repo.update_project(db, project_id, data)


@router.delete("/projects/{project_id}", status_code=204, tags=["Projects"])
def remove_project(project_id: int, db: Database):
    """Delete the project and all its tasks (ON DELETE CASCADE)."""
    repo.delete_project(db, project_id)
    return Response(status_code=204)


@router.get("/tasks", response_model=list[TaskOutput], tags=["Tasks"])
def tasks(db: Database, project_id: int | None = Query(None, gt=0),
          status: Status | None = None, q: str = Query("", max_length=200)):
    """Filter by project/status and search title/description, including Russian."""
    return repo.list_tasks(db, project_id, status, q)


@router.post("/tasks", response_model=TaskOutput, status_code=201,
             tags=["Tasks"])
def add_task(data: TaskInput, response: Response, db: Database):
    result = repo.create_task(db, data)
    response.headers["Location"] = f"/api/tasks/{result['id']}"
    return result


@router.get("/tasks/{task_id}", response_model=TaskOutput, tags=["Tasks"])
def task(task_id: int, db: Database):
    return repo.get_task(db, task_id)


@router.put("/tasks/{task_id}", response_model=TaskOutput, tags=["Tasks"])
def edit_task(task_id: int, data: TaskInput, db: Database):
    """Replace editable fields; omitted optional fields take their defaults."""
    return repo.update_task(db, task_id, data)


@router.delete("/tasks/{task_id}", status_code=204, tags=["Tasks"])
def remove_task(task_id: int, db: Database):
    repo.delete_task(db, task_id)
    return Response(status_code=204)
