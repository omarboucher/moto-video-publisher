from __future__ import annotations

import json
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import yaml

from motosempre_publisher.errors import ExampleItemError, NotApprovedError, PublisherError, redact
from motosempre_publisher.schedule import is_due

HEADER = (
    "# Fila do motosempre-publisher. Este arquivo é regravado ao aprovar ou publicar.\n"
    "# Comentários manuais aqui são perdidos nessa regravação.\n"
    "# publish_at sem fuso é horário de Brasília (America/Sao_Paulo).\n"
    "# approved precisa ser o booleano true. O programa recusa qualquer outro valor.\n"
)

ITEM_KEY_ORDER = (
    "id",
    "example",
    "short",
    "approved",
    "approved_by",
    "approved_at",
    "video_path",
    "title",
    "description",
    "tags",
    "category",
    "thumbnail_path",
    "privacy",
    "publish_at",
    "made_for_kids",
    "language",
    "youtube",
)


def load_queue(path: str | Path) -> dict[str, Any]:
    file_path = Path(path)
    if not file_path.is_file():
        raise PublisherError(f"Fila não encontrada: {file_path}")
    raw = file_path.read_text(encoding="utf-8")
    data = yaml.safe_load(raw)
    if data is None:
        data = {}
    if not isinstance(data, dict):
        raise PublisherError("A fila precisa ser um mapa YAML com defaults e items.")
    defaults = data.get("defaults") or {}
    items = data.get("items") or []
    if not isinstance(defaults, dict):
        raise PublisherError("defaults precisa ser um mapa.")
    if not isinstance(items, list):
        raise PublisherError("items precisa ser uma lista.")
    ids: list[str] = []
    for index, item in enumerate(items, start=1):
        if not isinstance(item, dict):
            raise PublisherError(f"O item {index} da fila não é um mapa.")
        item_id = item.get("id")
        if not isinstance(item_id, str) or not item_id.strip():
            raise PublisherError(f"O item {index} está sem id.")
        if item_id in ids:
            raise PublisherError(f"Id repetido na fila: {item_id}")
        ids.append(item_id)
    data["defaults"] = defaults
    data["items"] = items
    return data


def _order_item(item: dict[str, Any]) -> dict[str, Any]:
    ordered: dict[str, Any] = {}
    for key in ITEM_KEY_ORDER:
        if key in item:
            ordered[key] = item[key]
    for key, value in item.items():
        if key not in ordered:
            ordered[key] = value
    return ordered


def save_queue(path: str | Path, data: dict[str, Any]) -> None:
    file_path = Path(path)
    payload = {
        "defaults": data.get("defaults") or {},
        "items": [_order_item(item) for item in data.get("items") or []],
    }
    text = HEADER + yaml.safe_dump(
        payload,
        allow_unicode=True,
        sort_keys=False,
        width=4096,
    )
    file_path.parent.mkdir(parents=True, exist_ok=True)
    temporary = file_path.with_suffix(file_path.suffix + ".tmp")
    temporary.write_text(text, encoding="utf-8", newline="\n")
    temporary.replace(file_path)


def find_item(data: dict[str, Any], item_id: str) -> dict[str, Any]:
    for item in data.get("items") or []:
        if item.get("id") == item_id:
            return item
    raise PublisherError(f"Não há item com id {item_id!r} na fila.")


def merge_item(item: dict[str, Any], defaults: dict[str, Any] | None) -> dict[str, Any]:
    """Aplica defaults sem alterar o item gravado na fila."""
    defaults = defaults or {}
    merged: dict[str, Any] = {
        "category": defaults.get("category", "Sports"),
        "privacy": defaults.get("privacy", "private"),
        "language": defaults.get("language", "pt-BR"),
        "made_for_kids": defaults.get("made_for_kids", False),
        "timezone": defaults.get("timezone", "America/Sao_Paulo"),
        "thumbnail_path": None,
        "publish_at": None,
        "tags": [],
        "description": "",
        "approved": False,
        "example": False,
        "short": False,
        "approved_by": None,
        "approved_at": None,
        "youtube": None,
    }
    for key, value in item.items():
        if value is not None:
            merged[key] = value
    if not isinstance(merged.get("tags"), list):
        tags = merged.get("tags")
        if isinstance(tags, str):
            merged["tags"] = [part.strip() for part in tags.split(",") if part.strip()]
        else:
            merged["tags"] = []
    return merged


def is_approved(item: dict[str, Any]) -> bool:
    """Só o booleano True libera. A string 'true' não passa."""
    return item.get("approved") is True


def is_example(item: dict[str, Any]) -> bool:
    return item.get("example") is True


def existing_video_id(item: dict[str, Any]) -> str | None:
    youtube = item.get("youtube")
    if not isinstance(youtube, dict):
        return None
    video_id = youtube.get("video_id")
    if isinstance(video_id, str) and video_id.strip():
        return video_id.strip()
    return None


def assert_publishable(item: dict[str, Any]) -> None:
    item_id = item.get("id", "?")
    if is_example(item):
        raise ExampleItemError(
            f"Recusado: o item {item_id!r} é dado de exemplo e não pode ser enviado. "
            "Copie o item, apague example e preencha um vídeo real."
        )
    if not is_approved(item):
        raise NotApprovedError(
            f"Recusado: o item {item_id!r} não está aprovado. "
            "approved precisa ser true, marcado pelo comando approve. "
            f"Rode: motosempre-publisher approve {item_id}"
        )


def approve_item(
    data: dict[str, Any],
    item_id: str,
    *,
    by: str,
    now: datetime,
) -> dict[str, Any]:
    item = find_item(data, item_id)
    if is_example(item):
        raise ExampleItemError(
            f"O item {item_id!r} é o exemplo da documentação e não pode ser aprovado. "
            "Copie o bloco, troque o id e apague a linha example."
        )
    name = (by or "").strip()
    if not name:
        raise PublisherError("Informe quem aprovou com --by ou a variável USERNAME.")
    if now.tzinfo is None:
        raise PublisherError("approved_at precisa de fuso.")
    item["approved"] = True
    item["approved_by"] = name
    item["approved_at"] = now.isoformat(timespec="seconds")
    return item


def select_due(
    data: dict[str, Any],
    now: datetime,
    *,
    force: bool = False,
) -> list[dict[str, Any]]:
    """Itens aprovados, que não são exemplo, cujo horário já chegou e ainda não foram enviados."""
    defaults = data.get("defaults") or {}
    chosen: list[dict[str, Any]] = []
    for item in data.get("items") or []:
        if is_example(item) or not is_approved(item):
            continue
        if existing_video_id(item) and not force:
            continue
        merged = merge_item(item, defaults)
        tz_name = str(merged.get("timezone") or "America/Sao_Paulo")
        if is_due(merged.get("publish_at"), now, tz_name):
            chosen.append(item)
    return chosen


def video_url(video_id: str) -> str:
    return f"https://www.youtube.com/watch?v={video_id}"


def append_log(path: str | Path, record: dict[str, Any]) -> None:
    file_path = Path(path)

    def _clean(value: Any) -> Any:
        if isinstance(value, str):
            return redact(value)
        if isinstance(value, dict):
            return {str(key): _clean(item) for key, item in value.items()}
        if isinstance(value, list):
            return [_clean(item) for item in value]
        return value

    cleaned = _clean(record)
    if "ts" not in cleaned:
        cleaned["ts"] = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    file_path.parent.mkdir(parents=True, exist_ok=True)
    with file_path.open("a", encoding="utf-8", newline="\n") as handle:
        handle.write(json.dumps(cleaned, ensure_ascii=False) + "\n")
