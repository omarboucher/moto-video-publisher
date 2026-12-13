from __future__ import annotations

from datetime import datetime
from pathlib import Path

from motosempre_publisher.categories import category_id
from motosempre_publisher.privacy import normalize_privacy
from motosempre_publisher.schedule import schedule_decision

VIDEO_SUFFIXES = {".mp4", ".mov", ".mkv", ".avi", ".webm", ".m4v", ".mpg", ".mpeg"}
THUMB_SUFFIXES = {".jpg", ".jpeg", ".png"}
MAX_TITLE = 100
MAX_DESCRIPTION = 5000
MAX_TAGS_CHARS = 500
MAX_THUMB_BYTES = 50 * 1024 * 1024
LANGUAGE_OK = __import__("re").compile(r"^[a-z]{2}(-[A-Z]{2})?$")


def _as_bool(value: object, field: str, errors: list[str]) -> bool:
    if isinstance(value, bool):
        return value
    errors.append(f"{field} precisa ser true ou false, não {value!r}.")
    return False


def validate_item(item: dict, now: datetime, *, check_files: bool) -> list[str]:
    errors: list[str] = []
    title = item.get("title")
    if not isinstance(title, str) or not title.strip():
        errors.append("O título é obrigatório.")
    elif len(title) > MAX_TITLE:
        errors.append(f"O título tem {len(title)} caracteres. O máximo do YouTube é {MAX_TITLE}.")

    description = item.get("description") or ""
    if not isinstance(description, str):
        errors.append("A descrição precisa ser texto.")
        description = ""
    elif len(description) > MAX_DESCRIPTION:
        errors.append(
            f"A descrição tem {len(description)} caracteres. O máximo do YouTube é {MAX_DESCRIPTION}."
        )

    tags = item.get("tags") or []
    if not isinstance(tags, list) or not all(isinstance(tag, str) for tag in tags):
        errors.append("tags precisa ser uma lista de textos.")
        tags = []
    else:
        for tag in tags:
            if "," in tag:
                errors.append(f"A tag {tag!r} não pode conter vírgula.")
            if not tag.strip():
                errors.append("Há uma tag vazia.")
        tag_chars = sum(len(tag) for tag in tags) + max(len(tags) - 1, 0)
        if tag_chars > MAX_TAGS_CHARS:
            errors.append(
                f"As tags somam {tag_chars} caracteres. O máximo do YouTube é {MAX_TAGS_CHARS}."
            )

    try:
        category_id(item.get("category"))
    except ValueError as exc:
        errors.append(str(exc))

    try:
        privacy = normalize_privacy(item.get("privacy"))
    except ValueError as exc:
        errors.append(str(exc))
        privacy = "private"

    language = item.get("language") or "pt-BR"
    if not isinstance(language, str) or not LANGUAGE_OK.match(language):
        errors.append(f"Idioma inválido: {language!r}. Exemplo: pt-BR.")

    _as_bool(item.get("made_for_kids", False), "made_for_kids", errors)
    _as_bool(item.get("short", False), "short", errors)

    publish_at = item.get("publish_at")
    scheduled_utc = None
    if publish_at not in (None, ""):
        if not isinstance(publish_at, str):
            errors.append("publish_at precisa ser texto ISO, por exemplo 2026-12-20T18:00:00.")
        else:
            try:
                scheduled_utc, _warning = schedule_decision(
                    publish_at,
                    now,
                    str(item.get("timezone") or "America/Sao_Paulo"),
                )
            except ValueError as exc:
                errors.append(str(exc))
            else:
                if scheduled_utc and privacy != "private":
                    errors.append(
                        "Para agendar, privacy precisa ser private. "
                        "O YouTube só aceita status.publishAt com privacyStatus private "
                        "e, no horário, torna o vídeo público. "
                        "Não dá para agendar como unlisted por este campo."
                    )

    video_path = item.get("video_path")
    if not isinstance(video_path, str) or not video_path.strip():
        errors.append("video_path é obrigatório.")
    elif check_files:
        errors.extend(_check_video(Path(video_path)))

    thumb = item.get("thumbnail_path")
    if thumb not in (None, ""):
        if not isinstance(thumb, str):
            errors.append("thumbnail_path precisa ser um caminho ou vazio.")
        elif check_files:
            errors.extend(_check_thumb(Path(thumb)))

    return errors


def _check_video(path: Path) -> list[str]:
    errors: list[str] = []
    if path.suffix.casefold() not in VIDEO_SUFFIXES:
        errors.append(
            f"Extensão de vídeo não suportada: {path.suffix or '(nenhuma)'}. "
            "Use mp4, mov, mkv, webm, avi, m4v, mpg ou mpeg."
        )
    if not path.exists():
        errors.append(f"Arquivo de vídeo não encontrado: {path}")
        return errors
    if not path.is_file():
        errors.append(f"O caminho do vídeo não é um arquivo: {path}")
        return errors
    size = path.stat().st_size
    if size <= 0:
        errors.append(f"O arquivo de vídeo está vazio: {path}")
    if size > 256 * 1024 * 1024 * 1024:
        errors.append("O arquivo passa de 256 GiB, limite do YouTube.")
    return errors


def _check_thumb(path: Path) -> list[str]:
    errors: list[str] = []
    if path.suffix.casefold() not in THUMB_SUFFIXES:
        errors.append(f"Miniatura precisa ser JPG ou PNG: {path}")
    if not path.exists():
        errors.append(f"Miniatura não encontrada: {path}")
        return errors
    if not path.is_file():
        errors.append(f"O caminho da miniatura não é um arquivo: {path}")
        return errors
    size = path.stat().st_size
    if size < 4:
        errors.append(f"Miniatura pequena demais: {path}")
    if size > MAX_THUMB_BYTES:
        errors.append("A miniatura passa de 50 MiB, limite da API.")
    return errors


def build_video_body(item: dict, now: datetime) -> dict:
    """Corpo de videos.insert. publish_at vira UTC em status.publishAt."""
    privacy = normalize_privacy(item.get("privacy"))
    publish_at, _warning = schedule_decision(
        item.get("publish_at"),
        now,
        str(item.get("timezone") or "America/Sao_Paulo"),
    )
    status: dict = {
        "privacyStatus": "private" if publish_at else privacy,
        "selfDeclaredMadeForKids": bool(item.get("made_for_kids") is True),
        "containsSyntheticMedia": False,
    }
    if publish_at:
        status["publishAt"] = publish_at
    language = item.get("language") or "pt-BR"
    tags = [tag.strip() for tag in (item.get("tags") or []) if isinstance(tag, str) and tag.strip()]
    return {
        "snippet": {
            "title": str(item["title"]).strip(),
            "description": item.get("description") or "",
            "tags": tags,
            "categoryId": category_id(item.get("category")),
            "defaultLanguage": language,
            "defaultAudioLanguage": language,
        },
        "status": status,
    }


def guess_video_mimetype(path: Path) -> str:
    suffix = path.suffix.casefold()
    return {
        ".mp4": "video/mp4",
        ".m4v": "video/mp4",
        ".mov": "video/quicktime",
        ".mkv": "video/x-matroska",
        ".webm": "video/webm",
        ".avi": "video/x-msvideo",
        ".mpg": "video/mpeg",
        ".mpeg": "video/mpeg",
    }.get(suffix, "application/octet-stream")


def guess_image_mimetype(path: Path) -> str:
    suffix = path.suffix.casefold()
    if suffix == ".png":
        return "image/png"
    return "image/jpeg"


def scheduling_warning(item: dict, now: datetime) -> str | None:
    _stamp, warning = schedule_decision(
        item.get("publish_at"),
        now,
        str(item.get("timezone") or "America/Sao_Paulo"),
    )
    return warning
