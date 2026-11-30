"""Persistance des tâches dans un fichier JSON, avec verrouillage et écriture atomique."""

from __future__ import annotations

import json
import os
import threading
import uuid
from pathlib import Path
from typing import Any
from urllib.parse import parse_qs

from .validation import NotFoundError, utc_now

_PRIORITY_ORDER = {"high": 2, "medium": 1, "low": 0}


class TaskStore:
    """Stockage en mémoire synchronisé sur disque après chaque mutation."""

    def __init__(self, path: Path):
        self.path = Path(path)
        self._lock = threading.RLock()
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self._tasks: list[dict[str, Any]] = self._load()

    def _load(self) -> list[dict[str, Any]]:
        if not self.path.exists():
            return []
        try:
            data = json.loads(self.path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError) as exc:
            raise RuntimeError(f"Impossible de lire le fichier de données {self.path}: {exc}") from exc
        if not isinstance(data, list) or not all(isinstance(item, dict) for item in data):
            raise RuntimeError(f"Format de données invalide dans {self.path}.")
        return data

    def _persist(self) -> None:
        """Écrit dans un fichier temporaire puis remplace le fichier cible."""
        tmp_path = self.path.with_name(self.path.name + ".tmp")
        with tmp_path.open("w", encoding="utf-8") as handle:
            json.dump(self._tasks, handle, ensure_ascii=False, indent=2)
            handle.flush()
            os.fsync(handle.fileno())
        os.replace(tmp_path, self.path)

    def list_tasks(self, query: dict[str, list[str]] | None = None) -> list[dict[str, Any]]:
        query = query or {}
        search = (query.get("q", [""])[0] or "").strip().casefold()
        status = (query.get("status", ["all"])[0] or "all").strip()
        priority = (query.get("priority", ["all"])[0] or "all").strip()
        sort = (query.get("sort", ["created_desc"])[0] or "created_desc").strip()

        with self._lock:
            tasks = [dict(task) for task in self._tasks]

        if search:
            tasks = [
                task
                for task in tasks
                if search in task.get("title", "").casefold()
                or search in task.get("description", "").casefold()
            ]
        if status != "all":
            tasks = [task for task in tasks if task.get("status") == status]
        if priority != "all":
            tasks = [task for task in tasks if task.get("priority") == priority]

        sorters = {
            "created_desc": lambda t: t.get("created_at", ""),
            "created_asc": lambda t: t.get("created_at", ""),
            "due_asc": lambda t: (t.get("due_date") is None, t.get("due_date") or ""),
            "due_desc": lambda t: (t.get("due_date") is not None, t.get("due_date") or ""),
            "priority_desc": lambda t: _PRIORITY_ORDER.get(t.get("priority"), -1),
            "title_asc": lambda t: t.get("title", "").casefold(),
        }
        if sort == "priority_desc":
            # Tri secondaire : les tâches les plus récentes d'abord à priorité égale.
            tasks.sort(key=lambda t: t.get("created_at", ""), reverse=True)
            tasks.sort(key=lambda t: _PRIORITY_ORDER.get(t.get("priority"), -1), reverse=True)
            return tasks

        key = sorters.get(sort, sorters["created_desc"])
        reverse = sort in {"created_desc", "due_desc"}
        tasks.sort(key=key, reverse=reverse)
        return tasks

    def get_task(self, task_id: str) -> dict[str, Any]:
        with self._lock:
            for task in self._tasks:
                if task.get("id") == task_id:
                    return dict(task)
        raise NotFoundError(f"Tâche '{task_id}' introuvable.")

    def create_task(self, fields: dict[str, Any]) -> dict[str, Any]:
        now = utc_now()
        task = {
            "id": uuid.uuid4().hex,
            **fields,
            "created_at": now,
            "updated_at": now,
        }
        with self._lock:
            self._tasks.append(task)
            self._persist()
        return dict(task)

    def update_task(self, task_id: str, fields: dict[str, Any]) -> dict[str, Any]:
        with self._lock:
            for task in self._tasks:
                if task.get("id") == task_id:
                    task.update(fields)
                    task["updated_at"] = utc_now()
                    self._persist()
                    return dict(task)
        raise NotFoundError(f"Tâche '{task_id}' introuvable.")

    def delete_task(self, task_id: str) -> None:
        with self._lock:
            for index, task in enumerate(self._tasks):
                if task.get("id") == task_id:
                    del self._tasks[index]
                    self._persist()
                    return
        raise NotFoundError(f"Tâche '{task_id}' introuvable.")

    def stats(self) -> dict[str, int]:
        with self._lock:
            tasks = list(self._tasks)
        return {
            "total": len(tasks),
            "todo": sum(1 for task in tasks if task.get("status") == "todo"),
            "in_progress": sum(1 for task in tasks if task.get("status") == "in_progress"),
            "done": sum(1 for task in tasks if task.get("status") == "done"),
        }
