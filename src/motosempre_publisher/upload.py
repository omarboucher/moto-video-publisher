from __future__ import annotations

import random
import sys
import time
from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Callable

from motosempre_publisher.channel import (
    channel_label,
    channel_matches,
    normalize_handle,
    resolve_expected_handle,
)
from motosempre_publisher.errors import (
    PublisherError,
    ThumbnailPermissionError,
    is_retryable,
    parse_api_error,
    raise_for_api_error,
    redact,
)
from motosempre_publisher.metadata import (
    build_video_body,
    guess_image_mimetype,
    guess_video_mimetype,
    scheduling_warning,
    validate_item,
)
from motosempre_publisher.privacy import interpret_privacy, privacy_pt
from motosempre_publisher.queue_file import (
    assert_publishable,
    existing_video_id,
    merge_item,
    video_url,
)

CHUNK_SIZE = 8 * 1024 * 1024
ProgressCallback = Callable[[Any], None]
SleepFn = Callable[[float], None]


@dataclass
class Outcome:
    action: str
    message: str
    youtube: dict[str, Any] | None = None
    exit_code: int = 0


@dataclass
class UploadContext:
    warnings: list[str] = field(default_factory=list)


def _now_stamp() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def _default_media_factory(path: str, *, mimetype: str, resumable: bool, chunksize: int | None = None):
    from googleapiclient.http import MediaFileUpload

    kwargs: dict[str, Any] = {"mimetype": mimetype, "resumable": resumable}
    if chunksize is not None:
        kwargs["chunksize"] = chunksize
    return MediaFileUpload(path, **kwargs)


def resumable_upload(
    request: Any,
    on_progress: ProgressCallback | None,
    sleep: SleepFn,
    *,
    max_retries: int = 8,
    random_source: Callable[[], float] = random.random,
    printer: Callable[[str], None] | None = None,
) -> dict[str, Any]:
    """Envia em chunks. Repete 5xx, 429 e queda de conexão no mesmo request resumível."""
    response = None
    attempt = 0
    while response is None:
        try:
            status, response = request.next_chunk()
            if on_progress is not None and status is not None:
                on_progress(status)
            attempt = 0
        except PublisherError:
            raise
        except Exception as exc:
            if not is_retryable(exc):
                raise
            if attempt >= max_retries:
                status_code, reasons, _message = parse_api_error(exc)
                label = ",".join(reasons) if reasons else (
                    str(status_code) if status_code else type(exc).__name__
                )
                raise PublisherError(
                    f"O envio foi interrompido depois de {max_retries} tentativas ({label}). "
                    "Nada foi marcado como enviado se o id ainda não estiver na fila. "
                    "Pode rodar publish de novo."
                ) from exc
            delay = min(64, 2**attempt) + random_source()
            status_code, reasons, _message = parse_api_error(exc)
            label = ",".join(reasons) if reasons else (str(status_code) if status_code else type(exc).__name__)
            line = f"Falha transitória ({label}). Nova tentativa em {delay:.0f} s."
            if printer:
                printer(line)
            else:
                print(line, file=sys.stderr)
            sleep(delay)
            attempt += 1
    if not isinstance(response, dict) or not response.get("id"):
        raise PublisherError("O YouTube não devolveu o id do vídeo.")
    return response


def _execute(request: Any) -> Any:
    try:
        return request.execute()
    except PublisherError:
        raise
    except Exception as exc:
        if is_retryable(exc):
            raise PublisherError(
                "A API do YouTube falhou de forma transitória nesta consulta. Rode o comando de novo."
            ) from exc
        raise_for_api_error(exc)


def read_video(youtube: Any, video_id: str, part: str = "status,snippet") -> dict[str, Any] | None:
    request = youtube.videos().list(part=part, id=video_id)
    payload = _execute(request)
    items = (payload or {}).get("items") or []
    if not items:
        return None
    return items[0]


def wait_until_processed(
    youtube: Any,
    video_id: str,
    *,
    timeout: float,
    sleep: SleepFn,
    printer: Callable[[str], None] | None = None,
) -> str:
    """Espera processingDetails.processingStatus == succeeded, até timeout segundos."""
    deadline = time.monotonic() + max(timeout, 0)
    last = "processing"
    announced = False
    while True:
        video = read_video(youtube, video_id, part="processingDetails")
        details = (video or {}).get("processingDetails") or {}
        last = str(details.get("processingStatus") or "processing")
        if last == "succeeded":
            return last
        if last in ("failed", "terminated"):
            reason = details.get("processingFailureReason") or last
            raise PublisherError(
                f"O YouTube não processou o vídeo ({reason}). A miniatura não foi enviada."
            )
        remaining = deadline - time.monotonic()
        if remaining <= 0:
            return last
        if not announced:
            text = "Aguardando o YouTube processar o vídeo para aplicar a miniatura..."
            if printer:
                printer(text)
            else:
                print(text)
            announced = True
        sleep(min(10.0, remaining))


def set_thumbnail(
    youtube: Any,
    video_id: str,
    thumbnail_path: str,
    *,
    media_factory: Callable[..., Any] = _default_media_factory,
) -> None:
    path = Path(thumbnail_path)
    media = media_factory(
        str(path),
        mimetype=guess_image_mimetype(path),
        resumable=False,
        chunksize=None,
    )
    request = youtube.thumbnails().set(videoId=video_id, media_body=media)
    try:
        request.execute()
    except ThumbnailPermissionError:
        raise
    except Exception as exc:
        raise_for_api_error(exc)


def authenticated_channel(youtube: Any) -> dict[str, Any]:
    request = youtube.channels().list(part="snippet", mine=True)
    try:
        payload = request.execute()
    except Exception as exc:
        raise_for_api_error(exc)
    items = (payload or {}).get("items") or []
    if not items:
        raise PublisherError(
            "A conta autorizada não tem um canal do YouTube. "
            "Entre com a conta Google dona do canal."
        )
    return items[0].get("snippet") or {}


def ensure_channel(
    youtube: Any,
    *,
    expected_handle: str,
    allow_other: bool,
) -> dict[str, Any]:
    snippet = authenticated_channel(youtube)
    label = channel_label(snippet)
    expected = normalize_handle(expected_handle)
    if not expected:
        if allow_other:
            print(f"Aviso: nenhum canal esperado foi configurado. Enviando para {label}.")
            return snippet
        raise PublisherError(
            f"A conta autorizada é {label}. Defina o canal esperado em "
            "defaults.expected_handle na fila, na variável EXPECTED_HANDLE ou com "
            "--expected-handle. Sem isso o envio para, para não publicar no canal errado. "
            "Se este for mesmo o canal certo, confirme o nome acima e rode de novo com "
            "--allow-other-channel."
        )
    if channel_matches(snippet, expected):
        return snippet
    if allow_other:
        print(f"Aviso: enviando para {label}, que não é @{expected}.")
        return snippet
    raise PublisherError(
        f"A conta autorizada é {label}. O canal esperado é @{expected}. "
        "O envio foi recusado. Autorize a conta desse canal, ou corrija o handle esperado. "
        "Se a API não devolver o handle e você tiver certeza da conta, rode de novo com "
        "--allow-other-channel."
    )


def format_plan(item: dict[str, Any], body: dict[str, Any], warning: str | None) -> str:
    status = body["status"]
    snippet = body["snippet"]
    lines = [
        f"Simulação, sem chamada à API, do item {item.get('id')}.",
        f"Título: {snippet['title']}",
        f"Categoria: {snippet['categoryId']}",
        f"Idioma: {snippet['defaultLanguage']}",
        f"Privacidade pedida: {privacy_pt(status['privacyStatus'])}",
        f"Feito para crianças: {'sim' if status['selfDeclaredMadeForKids'] else 'não'}",
        f"Arquivo: {item.get('video_path')}",
    ]
    if status.get("publishAt"):
        lines.append(f"Agendar (UTC): {status['publishAt']}")
    else:
        lines.append("Sem agendamento na API.")
    if item.get("thumbnail_path"):
        lines.append(f"Miniatura: {item['thumbnail_path']}")
    else:
        lines.append("Sem miniatura.")
    if warning:
        lines.append(f"Aviso: {warning}")
    lines.append("Nenhuma chamada à API foi feita.")
    return "\n".join(lines)


def _checkpoint_record(video_id: str, *, requested: str, scheduled: bool) -> dict[str, Any]:
    return {
        "video_id": video_id,
        "url": video_url(video_id),
        "requested_privacy": requested,
        "scheduled": scheduled,
        "uploaded_at": _now_stamp(),
    }


def publish_item(
    item: dict[str, Any],
    defaults: dict[str, Any] | None,
    *,
    now: datetime,
    dry_run: bool,
    force: bool,
    youtube: Any = None,
    sleep: SleepFn = time.sleep,
    media_factory: Callable[..., Any] = _default_media_factory,
    on_progress: ProgressCallback | None = None,
    on_checkpoint: Callable[[dict[str, Any]], None] | None = None,
    thumbnail_wait: float = 180,
    random_source: Callable[[], float] = random.random,
    printer: Callable[[str], None] | None = None,
    skip_channel_check: bool = False,
    allow_other_channel: bool = False,
    expected_handle: str | None = None,
) -> Outcome:
    merged = merge_item(item, defaults)
    assert_publishable(merged)
    video_id = existing_video_id(item)
    if video_id and not force:
        url = video_url(video_id)
        return Outcome(
            "skipped",
            (
                f"Item {item.get('id')!r} já tem o vídeo {video_id} ({url}). "
                "Nada foi enviado. Use --force só se quiser mandar outra cópia."
            ),
            youtube=item.get("youtube") if isinstance(item.get("youtube"), dict) else None,
        )

    errors = validate_item(merged, now, check_files=True)
    if errors:
        from motosempre_publisher.errors import ValidationError

        raise ValidationError([f"{merged.get('id')}: {message}" for message in errors])

    body = build_video_body(merged, now)
    warning = scheduling_warning(merged, now)
    if dry_run:
        return Outcome("dry_run", format_plan(merged, body, warning))

    if youtube is None:
        raise PublisherError("Cliente da API ausente.")
    if not skip_channel_check:
        ensure_channel(
            youtube,
            expected_handle=resolve_expected_handle(explicit=expected_handle, defaults=defaults),
            allow_other=allow_other_channel,
        )

    path = Path(str(merged["video_path"]))
    media = media_factory(
        str(path),
        mimetype=guess_video_mimetype(path),
        resumable=True,
        chunksize=CHUNK_SIZE,
    )
    notify = body["status"]["privacyStatus"] == "public" and "publishAt" not in body["status"]
    request = youtube.videos().insert(
        part="snippet,status",
        body=body,
        media_body=media,
        notifySubscribers=notify,
    )
    try:
        response = resumable_upload(
            request,
            on_progress,
            sleep,
            random_source=random_source,
            printer=printer,
        )
    except PublisherError:
        raise
    except Exception as exc:
        raise_for_api_error(exc)

    new_id = str(response["id"])
    scheduled = "publishAt" in body["status"]
    requested = body["status"]["privacyStatus"]
    record = _checkpoint_record(new_id, requested=requested, scheduled=scheduled)
    if force and video_id:
        history = []
        previous = item.get("youtube")
        if isinstance(previous, dict):
            history = list(previous.get("history") or [])
            history.append({"video_id": video_id, "replaced_at": _now_stamp()})
        record["history"] = history
    if on_checkpoint:
        on_checkpoint(dict(record))

    actual = None
    upload_status = None
    try:
        video = read_video(youtube, new_id)
        if video:
            actual = (video.get("status") or {}).get("privacyStatus")
            upload_status = (video.get("status") or {}).get("uploadStatus")
    except PublisherError as exc:
        record["status_error"] = redact(str(exc))

    report = interpret_privacy(requested=requested, actual=actual, scheduled=scheduled)
    record["privacy_status"] = actual
    record["upload_status"] = upload_status
    record["privacy_locked_private"] = report.locked_private
    if on_checkpoint:
        on_checkpoint(dict(record))

    thumb_path = merged.get("thumbnail_path")
    record["thumbnail_set"] = False
    record["thumbnail_error"] = None
    messages = [f"Vídeo enviado: {record['url']}", report.message]
    if warning:
        messages.append(warning)
    if thumb_path:
        try:
            if merged.get("short") is True:
                wait_until_processed(
                    youtube,
                    new_id,
                    timeout=thumbnail_wait,
                    sleep=sleep,
                    printer=printer,
                )
            set_thumbnail(youtube, new_id, str(thumb_path), media_factory=media_factory)
            record["thumbnail_set"] = True
            messages.append("Miniatura definida.")
        except ThumbnailPermissionError as exc:
            record["thumbnail_error"] = str(exc)
            messages.append(str(exc))
        except PublisherError as exc:
            record["thumbnail_error"] = str(exc)
            messages.append(str(exc))
        except Exception as exc:
            try:
                raise_for_api_error(exc)
            except ThumbnailPermissionError as thumb_exc:
                record["thumbnail_error"] = str(thumb_exc)
                messages.append(str(thumb_exc))
            except PublisherError as api_exc:
                record["thumbnail_error"] = str(api_exc)
                messages.append(str(api_exc))
    elif merged.get("short") is True:
        messages.append("Short sem miniatura.")

    if on_checkpoint:
        on_checkpoint(dict(record))

    text = "\n".join(messages)
    return Outcome("uploaded", text, youtube=record)
