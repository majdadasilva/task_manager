"""Tests d'intégration de l'API (serveur HTTP réel sur un port éphémère)."""

from __future__ import annotations

import json
import sys
import tempfile
import threading
import unittest
import urllib.error
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from backend.server import create_server  # noqa: E402
from backend.storage import TaskStore  # noqa: E402


class TaskAPITestCase(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp_dir = tempfile.TemporaryDirectory()
        self.data_file = Path(self.tmp_dir.name) / "tasks.json"
        self.server = create_server(
            "127.0.0.1",
            0,
            data_file=self.data_file,
            static_dir=ROOT / "frontend",
        )
        self.port = self.server.server_address[1]
        self.thread = threading.Thread(target=self.server.serve_forever, daemon=True)
        self.thread.start()

    def tearDown(self) -> None:
        self.server.shutdown()
        self.server.server_close()
        self.thread.join(timeout=5)
        self.tmp_dir.cleanup()

    def call(self, method: str, path: str, payload: object = None) -> tuple[int, object | None]:
        body = json.dumps(payload).encode("utf-8") if payload is not None else None
        request = urllib.request.Request(
            f"http://127.0.0.1:{self.port}{path}",
            data=body,
            method=method,
            headers={"Content-Type": "application/json"},
        )
        try:
            with urllib.request.urlopen(request, timeout=5) as response:
                raw = response.read()
                status = response.status
        except urllib.error.HTTPError as error:
            raw = error.read()
            status = error.code
        return status, json.loads(raw) if raw else None

    def create(self, **fields: object) -> dict:
        payload = {"title": "Tâche de test", **fields}
        status, body = self.call("POST", "/api/tasks", payload)
        self.assertEqual(status, 201, body)
        return body

    def test_health_and_static_files(self) -> None:
        status, body = self.call("GET", "/api/health")
        self.assertEqual(status, 200)
        self.assertEqual(body, {"status": "ok"})

        with urllib.request.urlopen(f"http://127.0.0.1:{self.port}/", timeout=5) as response:
            html = response.read().decode("utf-8")
        self.assertIn("Task Manager", html)

    def test_create_list_and_get(self) -> None:
        created = self.create(title="Faire les courses", priority="high")
        self.assertEqual(created["title"], "Faire les courses")
        self.assertEqual(created["status"], "todo")
        self.assertEqual(created["priority"], "high")
        self.assertIn("id", created)
        self.assertIn("created_at", created)

        status, tasks = self.call("GET", "/api/tasks")
        self.assertEqual(status, 200)
        self.assertEqual(len(tasks), 1)

        status, task = self.call("GET", f"/api/tasks/{created['id']}")
        self.assertEqual(status, 200)
        self.assertEqual(task, created)

    def test_update_and_delete(self) -> None:
        created = self.create()
        task_id = created["id"]

        status, updated = self.call(
            "PATCH", f"/api/tasks/{task_id}", {"status": "done", "title": "Terminée"}
        )
        self.assertEqual(status, 200)
        self.assertEqual(updated["status"], "done")
        self.assertEqual(updated["title"], "Terminée")
        self.assertGreaterEqual(updated["updated_at"], created["updated_at"])

        status, _ = self.call("DELETE", f"/api/tasks/{task_id}")
        self.assertEqual(status, 204)
        status, tasks = self.call("GET", "/api/tasks")
        self.assertEqual(tasks, [])

    def test_validation_errors(self) -> None:
        cases = [
            ("POST", "/api/tasks", {}),
            ("POST", "/api/tasks", {"title": "   "}),
            ("POST", "/api/tasks", {"title": "x", "priority": "urgent"}),
            ("POST", "/api/tasks", {"title": "x", "due_date": "30/11/2026"}),
            ("POST", "/api/tasks", {"title": "x", "unknown": 1}),
            ("PATCH", "/api/tasks/abc", {}),
        ]
        for method, path, payload in cases:
            with self.subTest(payload=payload):
                status, body = self.call(method, path, payload)
                self.assertEqual(status, 400)
                self.assertIn("error", body)

    def test_not_found(self) -> None:
        for method, payload in (("GET", None), ("PATCH", {"title": "x"}), ("DELETE", None)):
            with self.subTest(method=method):
                status, body = self.call(method, "/api/tasks/inconnu", payload)
                self.assertEqual(status, 404)
                self.assertIn("error", body)

    def test_filters_sort_and_stats(self) -> None:
        self.create(title="Alpha", priority="low", status="todo")
        self.create(title="Beta", priority="high", status="done", due_date="2026-12-01")
        self.create(title="Gamma", priority="medium", status="in_progress")

        status, tasks = self.call("GET", "/api/tasks?status=done")
        self.assertEqual(status, 200)
        self.assertEqual([task["title"] for task in tasks], ["Beta"])

        status, tasks = self.call("GET", "/api/tasks?q=alp")
        self.assertEqual([task["title"] for task in tasks], ["Alpha"])

        status, tasks = self.call("GET", "/api/tasks?sort=priority_desc")
        self.assertEqual([task["title"] for task in tasks], ["Beta", "Gamma", "Alpha"])

        status, stats = self.call("GET", "/api/stats")
        self.assertEqual(
            stats, {"total": 3, "todo": 1, "in_progress": 1, "done": 1}
        )

    def test_data_is_persisted_on_disk(self) -> None:
        created = self.create(title="Persistée")
        reloaded = TaskStore(self.data_file)
        self.assertEqual(reloaded.get_task(created["id"])["title"], "Persistée")


if __name__ == "__main__":
    unittest.main(verbosity=2)
