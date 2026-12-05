"""Server-rendered pages and forms. All changes redirect after success."""

from datetime import date
from pathlib import Path
from typing import Annotated

from fastapi import APIRouter, Form, HTTPException, Query, Request
from fastapi.responses import RedirectResponse
from fastapi.templating import Jinja2Templates
from pydantic import ValidationError

from app import repository as repo
from app.api import Database
from app.models import (
    PRIORITY_LABELS, STATUS_LABELS, ProjectInput, Status, TaskInput,
)

router = APIRouter(include_in_schema=False)
templates = Jinja2Templates(directory=Path(__file__).parent / "templates")
FIELD_LABELS = {
    "title": "Название задачи", "name": "Название проекта",
    "description": "Описание", "project_id": "Проект",
    "status": "Статус", "priority": "Приоритет", "due_date": "Срок",
}


def render(request, name, context=None, status_code=200):
    values = {
        "projects": [], "active_project": None, "errors": [],
        "statuses": STATUS_LABELS, "priorities": PRIORITY_LABELS,
        "today": date.today().isoformat(),
    }
    values.update(context or {})
    return templates.TemplateResponse(
        request=request, name=name, context=values, status_code=status_code,
    )


def redirect(url):
    return RedirectResponse(url, status_code=303)


def parse_form(model, values):
    """Keep submitted values and show readable Russian validation errors."""
    try:
        return model.model_validate(values), []
    except ValidationError as exc:
        errors = []
        for error in exc.errors():
            field = FIELD_LABELS.get(str(error["loc"][0]), "Поле")
            kind = error["type"]
            if kind in ("string_too_short", "missing"):
                message = "заполните это поле"
            elif kind == "string_too_long":
                message = f"не более {error['ctx']['max_length']} символов"
            else:
                message = "выберите или введите допустимое значение"
            errors.append(f"{field}: {message}.")
        return None, errors


@router.get("/")
def board(request: Request, db: Database, project_id: int | None = None,
          status: str = "", q: str = Query("", max_length=200)):
    if status and status not in STATUS_LABELS:
        raise HTTPException(422, "Неизвестный статус задачи")
    project = (repo.get_project(db, project_id)
               if project_id is not None else None)
    tasks = repo.list_tasks(db, project_id, status, q)
    return render(request, "board.html", {
        "projects": repo.list_projects(db), "active_project": project,
        "tasks": tasks, "query": q, "selected_status": status,
        "done": sum(task["status"] == "done" for task in tasks),
        "overdue": sum(bool(task["due_date"])
                       and task["due_date"] < date.today().isoformat()
                       and task["status"] != "done" for task in tasks),
    })


@router.get("/projects/new")
def new_project(request: Request, db: Database):
    return render(request, "project_form.html", {
        "projects": repo.list_projects(db), "values": {}, "editing": False,
    })


@router.post("/projects/new")
async def add_project(request: Request, db: Database):
    values = dict(await request.form())
    data, errors = parse_form(ProjectInput, values)
    if errors:
        return render(request, "project_form.html", {
            "projects": repo.list_projects(db), "values": values,
            "editing": False, "errors": errors,
        }, status_code=422)
    project = repo.create_project(db, data)
    return redirect(f"/projects/{project['id']}")


@router.get("/projects/{project_id}/edit")
def edit_project(request: Request, project_id: int, db: Database):
    return render(request, "project_form.html", {
        "projects": repo.list_projects(db),
        "values": repo.get_project(db, project_id), "editing": True,
        "project_id": project_id,
    })


@router.post("/projects/{project_id}/edit")
async def save_project(request: Request, project_id: int, db: Database):
    repo.get_project(db, project_id)
    values = dict(await request.form())
    data, errors = parse_form(ProjectInput, values)
    if errors:
        return render(request, "project_form.html", {
            "projects": repo.list_projects(db), "values": values,
            "editing": True, "project_id": project_id, "errors": errors,
        }, status_code=422)
    repo.update_project(db, project_id, data)
    return redirect(f"/projects/{project_id}")


@router.get("/projects/{project_id}/delete")
def confirm_project_delete(request: Request, project_id: int, db: Database):
    project = repo.get_project(db, project_id)
    return render(request, "delete.html", {
        "projects": repo.list_projects(db), "kind": "проект",
        "item_name": project["name"],
        "warning": ("Также будут удалены задачи проекта: "
                    f"{project['task_count']}."),
        "cancel_url": f"/projects/{project_id}",
    })


@router.post("/projects/{project_id}/delete")
def delete_project(project_id: int, db: Database):
    repo.delete_project(db, project_id)
    return redirect("/")


@router.get("/tasks/new")
def new_task(request: Request, db: Database,
             project_id: int | None = Query(None, gt=0)):
    if project_id is not None:
        repo.get_project(db, project_id)
    return render(request, "task_form.html", {
        "projects": repo.list_projects(db), "editing": False,
        "values": {"project_id": project_id, "status": "todo",
                   "priority": "medium"},
    })


async def save_task_form(request, db, task_id=None):
    if task_id is not None:
        repo.get_task(db, task_id)
    values = dict(await request.form())
    values["due_date"] = values.get("due_date") or None
    data, errors = parse_form(TaskInput, values)
    projects = repo.list_projects(db)
    if data and not any(p["id"] == data.project_id for p in projects):
        errors.append("Проект больше не существует. Выберите другой проект.")
    if errors:
        return render(request, "task_form.html", {
            "projects": projects, "values": values,
            "editing": task_id is not None, "task_id": task_id,
            "errors": errors,
        }, status_code=422)
    if task_id is None:
        task = repo.create_task(db, data)
    else:
        task = repo.update_task(db, task_id, data)
    return redirect(f"/tasks/{task['id']}")


@router.post("/tasks/new")
async def add_task(request: Request, db: Database):
    return await save_task_form(request, db)


@router.get("/tasks/{task_id}")
def task_detail(request: Request, task_id: int, db: Database):
    return render(request, "task_detail.html", {
        "projects": repo.list_projects(db),
        "task": repo.get_task(db, task_id),
    })


@router.get("/tasks/{task_id}/edit")
def edit_task(request: Request, task_id: int, db: Database):
    return render(request, "task_form.html", {
        "projects": repo.list_projects(db),
        "values": repo.get_task(db, task_id),
        "editing": True, "task_id": task_id,
    })


@router.post("/tasks/{task_id}/edit")
async def save_task(request: Request, task_id: int, db: Database):
    return await save_task_form(request, db, task_id)


@router.post("/tasks/{task_id}/status")
def change_status(task_id: int, status: Annotated[Status, Form()],
                  db: Database):
    task = repo.get_task(db, task_id)
    values = {key: task[key] for key in TaskInput.model_fields}
    values["status"] = status
    updated = repo.update_task(db, task_id, TaskInput.model_validate(values))
    return redirect(f"/projects/{updated['project_id']}")


@router.get("/tasks/{task_id}/delete")
def confirm_task_delete(request: Request, task_id: int, db: Database):
    task = repo.get_task(db, task_id)
    return render(request, "delete.html", {
        "projects": repo.list_projects(db), "kind": "задачу",
        "item_name": task["title"], "warning": "Это действие нельзя отменить.",
        "cancel_url": f"/tasks/{task_id}",
    })


@router.post("/tasks/{task_id}/delete")
def delete_task(task_id: int, db: Database):
    task = repo.get_task(db, task_id)
    repo.delete_task(db, task_id)
    return redirect(f"/projects/{task['project_id']}")


# Register after /projects/new so "new" is not interpreted as an integer ID.
router.add_api_route("/projects/{project_id}", board, methods=["GET"])
