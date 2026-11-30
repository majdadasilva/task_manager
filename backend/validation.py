"""Validation et normalisation des données de tâches."""

from __future__ import annotations

from datetime import date, datetime, timezone
from typing import Any

PRIORITIES = ("low", "medium", "high")
STATUSES = ("todo", "in_progress", "done")
EDITABLE_FIELDS = ("title", "description", "priority", "status", "due_date")


class ValidationError(ValueError):
    """Erreur de validation renvoyée au client sous forme de 400."""


def utc_now() -> str:
    """Horodatage UTC au format ISO 8601 (suffixe Z)."""
    return datetime.now(timezone.utc).isoformat(timespec="seconds").replace("+00:00", "Z")


def _text(value: Any, field: str, max_length: int, *, required: bool = False) -> str:
    if not isinstance(value, str):
        raise ValidationError(f"Le champ '{field}' doit être une chaîne de caractères.")
    cleaned = value.strip()
    if required and not cleaned:
        raise ValidationError(f"Le champ '{field}' est obligatoire.")
    if len(cleaned) > max_length:
        raise ValidationError(
            f"Le champ '{field}' ne peut pas dépasser {max_length} caractères."
        )
    return cleaned


def _choice(value: Any, field: str, allowed: tuple[str, ...]) -> str:
    if not isinstance(value, str) or value not in allowed:
        raise ValidationError(
            f"Le champ '{field}' doit être l'une des valeurs : {', '.join(allowed)}."
        )
    return value


def _due_date(value: Any) -> str | None:
    if value is None or value == "":
        return None
    if not isinstance(value, str):
        raise ValidationError("Le champ 'due_date' doit être une date YYYY-MM-DD ou null.")
    try:
        return date.fromisoformat(value).isoformat()
    except ValueError as exc:
        raise ValidationError(
            "Le champ 'due_date' doit être une date valide au format YYYY-MM-DD."
        ) from exc


def validate_create(payload: Any) -> dict[str, Any]:
    """Valide un corps de création et retourne les champs normalisés."""
    if not isinstance(payload, dict):
        raise ValidationError("Le corps de la requête doit être un objet JSON.")

    unknown = set(payload) - set(EDITABLE_FIELDS)
    if unknown:
        raise ValidationError(f"Champ(s) inconnu(s) : {', '.join(sorted(unknown))}.")

    if "title" not in payload:
        raise ValidationError("Le champ 'title' est obligatoire.")

    return {
        "title": _text(payload["title"], "title", 200, required=True),
        "description": _text(payload.get("description", ""), "description", 2000),
        "priority": _choice(payload.get("priority", "medium"), "priority", PRIORITIES),
        "status": _choice(payload.get("status", "todo"), "status", STATUSES),
        "due_date": _due_date(payload.get("due_date")),
    }


def validate_update(payload: Any) -> dict[str, Any]:
    """Valide un corps de mise à jour partielle."""
    if not isinstance(payload, dict):
        raise ValidationError("Le corps de la requête doit être un objet JSON.")
    if not payload:
        raise ValidationError("Aucun champ à mettre à jour.")

    unknown = set(payload) - set(EDITABLE_FIELDS)
    if unknown:
        raise ValidationError(f"Champ(s) inconnu(s) : {', '.join(sorted(unknown))}.")

    result: dict[str, Any] = {}
    if "title" in payload:
        result["title"] = _text(payload["title"], "title", 200, required=True)
    if "description" in payload:
        result["description"] = _text(payload["description"], "description", 2000)
    if "priority" in payload:
        result["priority"] = _choice(payload["priority"], "priority", PRIORITIES)
    if "status" in payload:
        result["status"] = _choice(payload["status"], "status", STATUSES)
    if "due_date" in payload:
        result["due_date"] = _due_date(payload["due_date"])
    return result


class NotFoundError(LookupError):
    """Tâche introuvable."""
