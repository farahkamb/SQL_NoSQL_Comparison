"""Chargeur securise en lecture seule des fichiers CSV et JSON du projet.

Regles strictes :
- Tous les CSV sont lus avec encoding='utf-8-sig' (gestion transparente du BOM).
- Les chaines vides '' sont converties en None (jamais remplacees par 0).
- Aucun chemin arbitraire utilisateur n'est jamais accepte.
- Aucun fichier experimental n'est modifie ni duplique.
"""

from __future__ import annotations

import csv
import json
from pathlib import Path
from typing import Any


class DataLoadError(RuntimeError):
    """Erreur explicite lors du chargement d'un fichier experimental."""


def to_optional_str(value: Any) -> str | None:
    if value is None:
        return None
    text = str(value).strip()
    return text if text != "" else None


def to_optional_int(value: Any) -> int | None:
    text = to_optional_str(value)
    if text is None:
        return None
    try:
        # Gere aussi les chaines float entieres comme '42.0'
        num = float(text)
        return int(num)
    except ValueError as error:
        raise DataLoadError(f"Conversion int impossible pour {value!r}") from error


def to_optional_float(value: Any) -> float | None:
    text = to_optional_str(value)
    if text is None:
        return None
    try:
        return float(text)
    except ValueError as error:
        raise DataLoadError(f"Conversion float impossible pour {value!r}") from error


def to_optional_bool(value: Any) -> bool | None:
    text = to_optional_str(value)
    if text is None:
        return None
    lowered = text.lower()
    if lowered in {"true", "1", "yes"}:
        return True
    if lowered in {"false", "0", "no"}:
        return False
    raise DataLoadError(f"Conversion bool impossible pour {value!r}")


def parse_optional_json(value: Any) -> dict[str, Any] | None:
    text = to_optional_str(value)
    if text is None:
        return None
    try:
        parsed = json.loads(text)
        return parsed if isinstance(parsed, dict) else {"value": parsed}
    except json.JSONDecodeError as error:
        raise DataLoadError(f"JSON invalide dans params_json : {error}") from error


def read_csv_rows(path: Path, required: bool = True) -> list[dict[str, str]]:
    """Lit un CSV UTF-8-SIG. Leve DataLoadError si absent (quand required=True)."""
    if not path.is_file():
        if required:
            raise DataLoadError(f"Fichier CSV introuvable : {path}")
        return []
    try:
        with open(path, "r", encoding="utf-8-sig", newline="") as handle:
            reader = csv.DictReader(handle)
            if reader.fieldnames is None:
                raise DataLoadError(f"En-tete CSV absent : {path}")
            return list(reader)
    except OSError as error:
        raise DataLoadError(f"Erreur de lecture CSV ({path}) : {error}") from error


def read_json_file(path: Path, required: bool = True) -> dict[str, Any]:
    """Lit un fichier JSON UTF-8. Leve DataLoadError si absent ou mal forme."""
    if not path.is_file():
        if required:
            raise DataLoadError(f"Fichier JSON introuvable : {path}")
        return {}
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
        if not isinstance(data, dict):
            raise DataLoadError(f"Objet JSON attendu dans {path}")
        return data
    except (OSError, json.JSONDecodeError) as error:
        raise DataLoadError(f"Erreur de lecture JSON ({path}) : {error}") from error


def read_markdown_safe(root_dir: Path, relative_path: str) -> tuple[str, int]:
    """Lit un document Markdown autorise en empechant tout path traversal."""
    resolved_root = root_dir.resolve()
    target = (resolved_root / relative_path).resolve()
    try:
        target.relative_to(resolved_root)
    except ValueError as error:
        raise DataLoadError("Acces refuse hors de la racine du projet.") from error

    if not target.is_file():
        raise DataLoadError(f"Rapport introuvable : {relative_path}")

    content = target.read_text(encoding="utf-8")
    return content, target.stat().st_size
