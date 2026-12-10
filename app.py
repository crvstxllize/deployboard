"""Небольшой DeployBoard: SQLite, HTML-формы и отдельная фабрика для тестов."""

import os
import secrets
import sqlite3
from pathlib import Path
from time import perf_counter

from flask import (
    Flask,
    Response,
    abort,
    g,
    jsonify,
    redirect,
    render_template,
    request,
    session,
    url_for,
)
from prometheus_client import (
    CONTENT_TYPE_LATEST,
    CollectorRegistry,
    Counter,
    Histogram,
    ProcessCollector,
    generate_latest,
)

MAX_TASK_LENGTH = 200


def create_app(test_config=None):
    app = Flask(__name__)
    app.config.from_mapping(
        APP_VERSION=os.environ.get("APP_VERSION", "dev"),
        PANEL_URL=os.environ.get("PANEL_URL", "http://127.0.0.1:8000/"),
        GIT_SHA=os.environ.get("GIT_SHA", ""),
        SECRET_KEY=os.environ.get("SECRET_KEY") or secrets.token_hex(32),
        DATABASE_PATH=os.environ.get("DATABASE_PATH")
        or str(Path(app.instance_path) / "tasks.sqlite3"),
        MAX_CONTENT_LENGTH=16 * 1024,
        SESSION_COOKIE_HTTPONLY=True,
        SESSION_COOKIE_SAMESITE="Lax",
    )
    if test_config:
        app.config.update(test_config)

    # Относительные пути всегда считаются от корня проекта, а не от текущей папки.
    database = Path(app.config["DATABASE_PATH"])
    if not database.is_absolute():
        database = Path(app.root_path) / database
    database.parent.mkdir(parents=True, exist_ok=True)
    app.config["DATABASE_PATH"] = str(database)

    def get_db():
        if "db" not in g:
            g.db = sqlite3.connect(app.config["DATABASE_PATH"], timeout=10)
            g.db.row_factory = sqlite3.Row
        return g.db

    @app.teardown_appcontext
    def close_db(_error=None):
        db = g.pop("db", None)
        if db is not None:
            db.close()

    with app.app_context():
        db = get_db()
        db.execute(
            """CREATE TABLE IF NOT EXISTS tasks (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                title TEXT NOT NULL CHECK(length(title) BETWEEN 1 AND 200),
                completed INTEGER NOT NULL DEFAULT 0 CHECK(completed IN (0, 1)),
                created_at TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%SZ', 'now'))
            )"""
        )
        db.commit()

    registry = CollectorRegistry()
    ProcessCollector(registry=registry)
    requests = Counter(
        "deployboard_http_requests",
        "Completed application requests",
        ["status_class"],
        registry=registry,
    )
    for status_class in ("2xx", "3xx", "4xx", "5xx"):
        requests.labels(status_class)
    latency = Histogram(
        "deployboard_http_duration_seconds",
        "Application request processing time",
        buckets=(0.0005, 0.001, 0.0025, 0.005, 0.01, 0.025, 0.05, 0.1, 0.25, 0.5, 1, 2.5, 5),
        registry=registry,
    )

    @app.get("/metrics")
    def metrics():
        return Response(generate_latest(registry), content_type=CONTENT_TYPE_LATEST)

    @app.before_request
    def protect_forms():
        g.started = perf_counter()
        if request.method == "POST":
            expected = session.get("csrf_token", "")
            actual = request.form.get("csrf_token", "")
            if not expected or not secrets.compare_digest(expected.encode(), actual.encode()):
                abort(400, description="Форма устарела. Обновите страницу и повторите действие.")

    @app.after_request
    def security_headers(response):
        if request.endpoint not in {"metrics", "health"}:
            requests.labels(f"{response.status_code // 100}xx").inc()
            latency.observe(perf_counter() - g.started)
        response.headers["X-Content-Type-Options"] = "nosniff"
        response.headers["X-Frame-Options"] = "DENY"
        response.headers["Content-Security-Policy"] = (
            "default-src 'self'; style-src 'self'; img-src 'self'; "
            "script-src 'self'; object-src 'none'; base-uri 'self'; "
            "form-action 'self'; frame-ancestors 'none'"
        )
        return response

    def render_dashboard(error=None, title="", status=200):
        session.setdefault("csrf_token", secrets.token_hex(32))
        tasks = get_db().execute("SELECT * FROM tasks ORDER BY completed, id DESC").fetchall()
        total = len(tasks)
        completed = sum(task["completed"] for task in tasks)
        return (
            render_template(
                "index.html",
                tasks=tasks,
                total=total,
                active=total - completed,
                completed=completed,
                error=error,
                title=title,
                max_length=MAX_TASK_LENGTH,
            ),
            status,
        )

    @app.get("/")
    def index():
        return render_dashboard()

    @app.get("/favicon.ico")
    def favicon():
        return app.send_static_file("task-mark.ico")

    @app.get("/health")
    def health():
        try:
            get_db().execute("SELECT id FROM tasks LIMIT 1").fetchone()
        except sqlite3.Error:
            app.logger.exception("SQLite readiness check failed")
            return jsonify(status="unavailable"), 503
        return jsonify(status="ok")

    @app.get("/version")
    def version():
        return jsonify(version=app.config["APP_VERSION"], git_sha=app.config["GIT_SHA"] or None)

    @app.post("/tasks")
    def add_task():
        title = request.form.get("title", "").strip()
        if not 1 <= len(title) <= MAX_TASK_LENGTH:
            return render_dashboard(
                error=f"Введите задачу длиной от 1 до {MAX_TASK_LENGTH} символов.",
                title=title[:MAX_TASK_LENGTH],
                status=400,
            )
        if any(ord(character) < 32 or ord(character) == 127 for character in title):
            return render_dashboard(
                error="Текст задачи не должен содержать управляющие символы.",
                status=400,
            )
        db = get_db()
        db.execute("INSERT INTO tasks (title) VALUES (?)", (title,))
        db.commit()
        return redirect(url_for("index"), code=303)

    @app.post("/tasks/<int:task_id>/toggle")
    def toggle_task(task_id):
        db = get_db()
        result = db.execute("UPDATE tasks SET completed = 1 - completed WHERE id = ?", (task_id,))
        db.commit()
        if result.rowcount == 0:
            abort(404)
        return redirect(url_for("index"), code=303)

    @app.post("/tasks/<int:task_id>/delete")
    def delete_task(task_id):
        db = get_db()
        result = db.execute("DELETE FROM tasks WHERE id = ?", (task_id,))
        db.commit()
        if result.rowcount == 0:
            abort(404)
        return redirect(url_for("index"), code=303)

    return app


if __name__ == "__main__":
    create_app().run(host="127.0.0.1", port=5000, debug=False)
