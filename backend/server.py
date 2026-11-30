"""Serveur HTTP : API REST JSON + fichiers statiques du frontend (stdlib uniquement)."""

from __future__ import annotations

import json
import re
import traceback
from http import HTTPStatus
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any
from urllib.parse import parse_qs, urlsplit

from .storage import TaskStore
from .validation import NotFoundError, ValidationError, validate_create, validate_update

MAX_BODY_SIZE = 1024 * 1024  # 1 Mo
_TASK_ID_RE = re.compile(r"/api/tasks/([^/]+)\Z")
_MIME_TYPES = {
    ".html": "text/html; charset=utf-8",
    ".css": "text/css; charset=utf-8",
    ".js": "text/javascript; charset=utf-8",
    ".json": "application/json; charset=utf-8",
    ".svg": "image/svg+xml",
    ".ico": "image/x-icon",
}


class TaskAPIHandler(BaseHTTPRequestHandler):
    """Routeur minimal pour l'API et les fichiers statiques."""

    server_version = "TaskManager/1.0"
    store: TaskStore
    static_dir: Path

    def do_GET(self) -> None:
        self._dispatch("GET")

    def do_POST(self) -> None:
        self._dispatch("POST")

    def do_PATCH(self) -> None:
        self._dispatch("PATCH")

    def do_DELETE(self) -> None:
        self._dispatch("DELETE")

    def do_OPTIONS(self) -> None:
        self._send_no_content()

    def log_message(self, fmt: str, *args: Any) -> None:
        print(f"[{self.log_date_time_string()}] {fmt % args}")

    def _dispatch(self, method: str) -> None:
        parsed = urlsplit(self.path)
        path = parsed.path.rstrip("/") or "/"
        try:
            if path.startswith("/api/"):
                self._handle_api(method, path, parse_qs(parsed.query))
            elif method == "GET":
                self._serve_static(path)
            else:
                self._send_error(HTTPStatus.METHOD_NOT_ALLOWED, "Méthode non autorisée.")
        except ValidationError as exc:
            self._send_error(HTTPStatus.BAD_REQUEST, str(exc))
        except NotFoundError as exc:
            self._send_error(HTTPStatus.NOT_FOUND, str(exc))
        except Exception as exc:  # pragma: no cover - filet de sécurité
            traceback.print_exc()
            self._send_error(HTTPStatus.INTERNAL_SERVER_ERROR, f"Erreur interne : {exc}")

    def _handle_api(self, method: str, path: str, query: dict[str, list[str]]) -> None:
        if path == "/api/health" and method == "GET":
            self._send_json(HTTPStatus.OK, {"status": "ok"})
            return

        if path == "/api/stats" and method == "GET":
            self._send_json(HTTPStatus.OK, self.server.store.stats())
            return

        if path == "/api/tasks":
            if method == "GET":
                self._send_json(HTTPStatus.OK, self.server.store.list_tasks(query))
                return
            if method == "POST":
                payload = self._read_json()
                task = self.server.store.create_task(validate_create(payload))
                self._send_json(HTTPStatus.CREATED, task)
                return
            self._send_error(HTTPStatus.METHOD_NOT_ALLOWED, "Méthode non autorisée.")
            return

        match = _TASK_ID_RE.fullmatch(path)
        if match:
            task_id = match.group(1)
            if method == "GET":
                self._send_json(HTTPStatus.OK, self.server.store.get_task(task_id))
                return
            if method == "PATCH":
                payload = self._read_json()
                task = self.server.store.update_task(task_id, validate_update(payload))
                self._send_json(HTTPStatus.OK, task)
                return
            if method == "DELETE":
                self.server.store.delete_task(task_id)
                self._send_no_content()
                return
            self._send_error(HTTPStatus.METHOD_NOT_ALLOWED, "Méthode non autorisée.")
            return

        self._send_error(HTTPStatus.NOT_FOUND, "Route API inconnue.")

    def _read_json(self) -> Any:
        try:
            length = int(self.headers.get("Content-Length", "0"))
        except ValueError as exc:
            raise ValidationError("En-tête Content-Length invalide.") from exc
        if length < 0 or length > MAX_BODY_SIZE:
            raise ValidationError("Corps de requête trop volumineux (1 Mo maximum).")
        raw = self.rfile.read(length) if length else b"{}"
        try:
            return json.loads(raw.decode("utf-8"))
        except (UnicodeDecodeError, json.JSONDecodeError) as exc:
            raise ValidationError("Corps de requête JSON invalide.") from exc

    def _send_json(self, status: HTTPStatus, payload: Any) -> None:
        body = json.dumps(payload, ensure_ascii=False).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self._send_cors_headers()
        self.end_headers()
        self.wfile.write(body)

    def _send_error(self, status: HTTPStatus, message: str) -> None:
        self._send_json(status, {"error": message, "status": status.value})

    def _send_no_content(self) -> None:
        self.send_response(HTTPStatus.NO_CONTENT)
        self.send_header("Content-Length", "0")
        self._send_cors_headers()
        self.end_headers()

    def _send_cors_headers(self) -> None:
        self.send_header("Access-Control-Allow-Origin", "*")
        self.send_header("Access-Control-Allow-Methods", "GET, POST, PATCH, DELETE, OPTIONS")
        self.send_header("Access-Control-Allow-Headers", "Content-Type")

    def _serve_static(self, path: str) -> None:
        relative = "index.html" if path == "/" else path.lstrip("/")
        root = self.server.static_dir.resolve()
        target = (root / relative).resolve()
        if not target.is_relative_to(root) or not target.is_file():
            self._send_error(HTTPStatus.NOT_FOUND, "Fichier introuvable.")
            return
        content_type = _MIME_TYPES.get(target.suffix.lower(), "application/octet-stream")
        body = target.read_bytes()
        self.send_response(HTTPStatus.OK)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-cache")
        self.end_headers()
        self.wfile.write(body)


def create_server(
    host: str = "127.0.0.1",
    port: int = 8000,
    data_file: Path | str = Path("data/tasks.json"),
    static_dir: Path | str = Path("frontend"),
) -> ThreadingHTTPServer:
    """Construit un serveur prêt à être lancé avec serve_forever()."""
    server = ThreadingHTTPServer((host, port), TaskAPIHandler)
    server.store = TaskStore(Path(data_file))
    server.static_dir = Path(static_dir)
    return server
