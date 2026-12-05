"""One SQLite connection per request; automatic schema and demo data."""

import sqlite3
from datetime import date, timedelta
from pathlib import Path

from fastapi import Request

from app.models import SCHEMA


def connect(path):
    """Enable foreign keys on EVERY connection, including API requests."""
    connection = sqlite3.connect(path, timeout=10, check_same_thread=False)
    connection.row_factory = sqlite3.Row
    connection.execute("PRAGMA foreign_keys = ON")
    return connection


def initialize(path, seed=True):
    """Create missing tables and seed a completely empty database."""
    Path(path).parent.mkdir(parents=True, exist_ok=True)
    connection = connect(path)
    try:
        connection.execute("PRAGMA journal_mode = WAL")
        connection.executescript(SCHEMA)
        count = connection.execute("SELECT count(*) FROM projects").fetchone()
        if seed and count[0] == 0:
            with connection:
                seed_demo(connection)
    finally:
        connection.close()


def seed_demo(connection):
    """Synthetic examples only; dates are relative to the first start."""
    today = date.today()
    projects = [
        ("Учёба", "Лабораторные работы и подготовка к занятиям."),
        ("Личные планы", "Небольшие дела, которые хочется довести до конца."),
        ("Командный проект", "Идеи, встречи и общий план работы."),
    ]
    project_ids = []
    for name, description in projects:
        cursor = connection.execute(
            "INSERT INTO projects (name, description) VALUES (?, ?)",
            (name, description),
        )
        project_ids.append(cursor.lastrowid)
    examples = [
        (0, "Подготовить отчёт", "Записать результаты эксперимента.",
         "todo", "high", 2),
        (0, "Повторить SQL", "JOIN, внешние ключи и каскадное удаление.",
         "in_progress", "medium", 4),
        (0, "Настроить окружение", "Создать venv и установить зависимости.",
         "done", "medium", -1),
        (1, "Выбрать книгу", "Посмотреть список книг на выходные.",
         "todo", "low", None),
        (1, "Запланировать прогулку", "Составить новый маршрут.",
         "in_progress", "low", 3),
        (2, "Обсудить макет", "Собрать предложения по главной странице.",
         "todo", "high", -1),
        (2, "Составить план", "Разделить работу на небольшие задачи.",
         "done", "medium", None),
    ]
    for index, title, description, status, priority, offset in examples:
        due = None if offset is None else str(today + timedelta(days=offset))
        connection.execute(
            "INSERT INTO tasks "
            "(project_id, title, description, status, priority, due_date) "
            "VALUES (?, ?, ?, ?, ?, ?)",
            (project_ids[index], title, description, status, priority, due),
        )


def get_db(request: Request):
    connection = connect(request.app.state.database_path)
    try:
        yield connection
    finally:
        connection.close()
