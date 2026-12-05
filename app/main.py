"""Application factory, startup, static files and error responses."""

import os
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI, Request
from fastapi.exception_handlers import (
    http_exception_handler, request_validation_exception_handler,
)
from fastapi.exceptions import RequestValidationError
from fastapi.staticfiles import StaticFiles
from starlette.exceptions import HTTPException

from app import api
from app.db import initialize

APP_DIR = Path(__file__).resolve().parent


def create_app(database_path=None, seed=True):
    """Allow tests to supply a separate database, never the working one."""
    path = database_path or os.environ.get("DATABASE_PATH")
    path = Path(path) if path else APP_DIR.parent / "data" / "tracker.db"

    @asynccontextmanager
    async def lifespan(application):
        initialize(application.state.database_path, seed=seed)
        yield

    application = FastAPI(
        title="Планер — проекты и задачи", version="1.0.0",
        description="Учебный трекер задач. Общий набор данных без аккаунтов.",
        lifespan=lifespan,
    )
    application.state.database_path = path.resolve()
    application.mount("/static", StaticFiles(directory=APP_DIR / "static"),
                      name="static")
    application.include_router(api.router)

    # Imported here to keep the factory usable during staged development.
    from app import web
    application.include_router(web.router)

    @application.exception_handler(HTTPException)
    async def http_error(request: Request, exc: HTTPException):
        if request.url.path.startswith("/api/"):
            return await http_exception_handler(request, exc)
        return web.render(request, "error.html", {
            "code": exc.status_code, "message": str(exc.detail),
        }, status_code=exc.status_code)

    @application.exception_handler(RequestValidationError)
    async def validation_error(request: Request, exc: RequestValidationError):
        if request.url.path.startswith("/api/"):
            return await request_validation_exception_handler(request, exc)
        return web.render(request, "error.html", {
            "code": 422,
            "message": "Проверьте параметры адреса и значения полей.",
        }, status_code=422)

    return application


app = create_app()
