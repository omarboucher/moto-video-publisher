from __future__ import annotations

import argparse
import os
import sys
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from motosempre_publisher import __version__
from motosempre_publisher.errors import (
    ExampleItemError,
    NotApprovedError,
    PublisherError,
    QuotaExceededError,
    ValidationError,
)
from motosempre_publisher.openssl_floor import ensure_openssl_version
from motosempre_publisher.paths import (
    configure_stdio,
    resolve_log_path,
    resolve_token_path,
)
from motosempre_publisher.privacy import interpret_privacy, privacy_pt
from motosempre_publisher.queue_file import (
    append_log,
    approve_item,
    existing_video_id,
    find_item,
    is_example,
    load_queue,
    save_queue,
    select_due,
    video_url,
)
from motosempre_publisher.schedule import sao_paulo_zone


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="motosempre-publisher",
        description="Envia para o YouTube só vídeos que uma pessoa já aprovou.",
    )
    parser.add_argument("--version", action="version", version=f"motosempre-publisher {__version__}")
    common = argparse.ArgumentParser(add_help=False)
    common.add_argument(
        "--queue",
        default="queue.yaml",
        help="Caminho da fila YAML (padrão: queue.yaml na pasta atual).",
    )
    common.add_argument(
        "--client-secrets",
        default=None,
        help="JSON do cliente OAuth Desktop. Padrão: %%APPDATA%%\\motosempre-publisher\\client_secret.json",
    )
    common.add_argument(
        "--token",
        default=None,
        help="Onde gravar o token. Padrão: %%APPDATA%%\\motosempre-publisher\\token.json",
    )
    common.add_argument(
        "--log",
        default=None,
        help="Log JSONL dos envios. Padrão: publish-log.jsonl ao lado da fila.",
    )
    common.add_argument(
        "--expected-handle",
        default=None,
        help=(
            "Handle do canal que pode receber o vídeo, sem @. "
            "Também vale a variável EXPECTED_HANDLE ou defaults.expected_handle na fila. "
            "Se estiver definido, publish recusa a conta cujo handle não bater."
        ),
    )
    common.add_argument(
        "--allow-other-channel",
        action="store_true",
        help="Permite enviar mesmo se o canal autenticado não for o handle esperado.",
    )

    sub = parser.add_subparsers(dest="command", required=True)

    auth = sub.add_parser("auth", parents=[common], help="Abre o navegador e grava o token local.")
    auth.set_defaults(func=cmd_auth)

    approve = sub.add_parser("approve", parents=[common], help="Marca um item como aprovado.")
    approve.add_argument("id", help="Id do item na fila.")
    approve.add_argument("--by", default=None, help="Quem aprovou. Padrão: USERNAME ou USER.")
    approve.set_defaults(func=cmd_approve)

    publish = sub.add_parser("publish", parents=[common], help="Envia um item ou os itens vencidos.")
    publish.add_argument("id", nargs="?", help="Id do item. Omita se usar --due.")
    publish.add_argument(
        "--due",
        action="store_true",
        help="Envia todo item aprovado cujo horário já chegou e que ainda não tem vídeo.",
    )
    publish.add_argument(
        "--dry-run",
        action="store_true",
        help="Confere arquivo e metadados, sem chamar a API.",
    )
    publish.add_argument(
        "--force",
        action="store_true",
        help="Envia de novo mesmo se o item já tem video id. Cria outra cópia no canal.",
    )
    publish.add_argument(
        "--thumbnail-wait",
        type=float,
        default=180,
        help="Segundos máximos para esperar o processamento de um Short antes da miniatura.",
    )
    publish.set_defaults(func=cmd_publish)

    status = sub.add_parser("status", parents=[common], help="Relê a privacidade gravada no YouTube.")
    status.add_argument("id", nargs="?", help="Id do item. Sem id, consulta todos os que já têm vídeo.")
    status.add_argument(
        "--dry-run",
        action="store_true",
        help="Mostra só o que está gravado na fila, sem chamar a API.",
    )
    status.set_defaults(func=cmd_status)

    thumb = sub.add_parser("thumbnail", parents=[common], help="Define a miniatura de um vídeo já enviado.")
    thumb.add_argument("id")
    thumb.add_argument("--thumbnail-wait", type=float, default=180)
    thumb.set_defaults(func=cmd_thumbnail)

    listing = sub.add_parser("list", parents=[common], help="Mostra a fila, sem chamar a API.")
    listing.set_defaults(func=cmd_list)
    return parser


def _queue_path(args: argparse.Namespace) -> Path:
    return Path(args.queue)


def _log_path(args: argparse.Namespace) -> Path:
    return resolve_log_path(args.log, _queue_path(args))


def _approver_name(explicit: str | None) -> str:
    if explicit and explicit.strip():
        return explicit.strip()
    for key in ("USERNAME", "USER", "LOGNAME"):
        value = os.environ.get(key)
        if value and value.strip():
            return value.strip()
    return ""


def _open(args: argparse.Namespace):
    from motosempre_publisher.auth import client_secrets_for, open_youtube

    return open_youtube(resolve_token_path(args.token), client_secrets_for(args.client_secrets))


def _progress(title: str):
    def callback(status: Any) -> None:
        try:
            fraction = float(status.progress())
        except Exception:
            return
        percent = int(fraction * 100)
        sent = getattr(status, "resumable_progress", 0) or 0
        total = getattr(status, "total_size", 0) or 0
        print(
            f"\rEnviando «{title}»: {percent}% ({_format_bytes(sent)} de {_format_bytes(total)})",
            end="",
            flush=True,
        )

    return callback


def _format_bytes(size: int) -> str:
    value = float(size)
    unit = "B"
    for name in ("B", "KB", "MB", "GB", "TB"):
        unit = name
        if value < 1024 or name == "TB":
            break
        value /= 1024
    text = f"{value:.1f}".replace(".", ",")
    return f"{text} {unit}"


def _finish_progress() -> None:
    print()


def cmd_auth(args: argparse.Namespace) -> int:
    from motosempre_publisher.auth import client_secrets_for, load_credentials

    load_credentials(resolve_token_path(args.token), client_secrets_for(args.client_secrets))
    print("Autorizado. Pode aprovar e publicar.")
    return 0


def cmd_approve(args: argparse.Namespace) -> int:
    data = load_queue(_queue_path(args))
    now = datetime.now(sao_paulo_zone())
    item = approve_item(data, args.id, by=_approver_name(args.by), now=now)
    save_queue(_queue_path(args), data)
    print(
        f"Item {item['id']!r} aprovado por {item['approved_by']} em {item['approved_at']}. "
        "Isso ainda não envia o vídeo."
    )
    return 0


def cmd_list(args: argparse.Namespace) -> int:
    data = load_queue(_queue_path(args))
    items = data.get("items") or []
    if not items:
        print("A fila está vazia.")
        return 0
    for item in items:
        flags = []
        if is_example(item):
            flags.append("exemplo")
        flags.append("aprovado" if item.get("approved") is True else "não aprovado")
        video_id = existing_video_id(item)
        if video_id:
            flags.append(video_id)
        when = item.get("publish_at") or "sem horário"
        print(f"{item.get('id')}\t{when}\t{', '.join(flags)}\t{item.get('title')}")
    return 0


def _store_youtube(item: dict[str, Any], record: dict[str, Any]) -> None:
    item["youtube"] = record


def cmd_publish(args: argparse.Namespace) -> int:
    if args.force and args.due:
        print(
            "Aviso: --force com --due reenvia todo item vencido que já tem vídeo, criando cópias.",
            file=sys.stderr,
        )
    if not args.id and not args.due:
        print("Informe o id do item ou use --due.", file=sys.stderr)
        return 2
    if args.id and args.due:
        print("Use um id ou --due, não os dois ao mesmo tempo.", file=sys.stderr)
        return 2

    data = load_queue(_queue_path(args))
    now = datetime.now(timezone.utc)
    if args.id:
        items = [find_item(data, args.id)]
    else:
        items = select_due(data, now, force=args.force)
        if not items:
            print("Nenhum item aprovado com horário vencido para enviar.")
            return 0

    from motosempre_publisher.queue_file import assert_publishable, merge_item
    from motosempre_publisher.upload import ensure_channel, publish_item

    if args.id and not args.force:
        only = items[0]
        try:
            assert_publishable(merge_item(only, data.get("defaults") or {}))
        except PublisherError as exc:
            print(exc, file=sys.stderr)
            append_log(_log_path(args), {"id": only.get("id"), "action": "error", "error": str(exc)})
            return exc.exit_code
        if existing_video_id(only):
            url = video_url(existing_video_id(only) or "")
            print(
                f"Item {only.get('id')!r} já tem o vídeo {existing_video_id(only)} ({url}). "
                "Nada foi enviado. Use --force só se quiser mandar outra cópia."
            )
            append_log(
                _log_path(args),
                {"id": only.get("id"), "action": "skipped", "video_id": existing_video_id(only)},
            )
            return 0

    youtube = None
    if not args.dry_run:
        youtube = _open(args)
        from motosempre_publisher.channel import resolve_expected_handle

        ensure_channel(
            youtube,
            expected_handle=resolve_expected_handle(
                explicit=args.expected_handle,
                defaults=data.get("defaults") or {},
            ),
            allow_other=args.allow_other_channel,
        )

    failures = 0
    for item in items:
        title = str(item.get("title") or item.get("id"))

        def checkpoint(record: dict[str, Any], current: dict[str, Any] = item) -> None:
            _store_youtube(current, record)
            save_queue(_queue_path(args), data)

        try:
            outcome = publish_item(
                item,
                data.get("defaults") or {},
                now=now,
                dry_run=args.dry_run,
                force=args.force,
                youtube=youtube,
                on_progress=_progress(title) if not args.dry_run else None,
                on_checkpoint=checkpoint if not args.dry_run else None,
                thumbnail_wait=args.thumbnail_wait,
                skip_channel_check=True,
            )
        except (NotApprovedError, ExampleItemError, ValidationError, PublisherError) as exc:
            print(exc, file=sys.stderr)
            append_log(
                _log_path(args),
                {"id": item.get("id"), "action": "error", "error": str(exc)},
            )
            failures = max(failures, exc.exit_code or 2)
            if args.id:
                return exc.exit_code or 2
            continue
        if outcome.action == "uploaded":
            _finish_progress()
            if outcome.youtube:
                _store_youtube(item, outcome.youtube)
                save_queue(_queue_path(args), data)
            append_log(
                _log_path(args),
                {
                    "id": item.get("id"),
                    "action": "uploaded",
                    "video_id": (outcome.youtube or {}).get("video_id"),
                    "url": (outcome.youtube or {}).get("url"),
                    "privacy_status": (outcome.youtube or {}).get("privacy_status"),
                    "privacy_locked_private": (outcome.youtube or {}).get("privacy_locked_private"),
                    "thumbnail_set": (outcome.youtube or {}).get("thumbnail_set"),
                    "thumbnail_error": (outcome.youtube or {}).get("thumbnail_error"),
                },
            )
        elif outcome.action == "skipped":
            append_log(
                _log_path(args),
                {
                    "id": item.get("id"),
                    "action": "skipped",
                    "video_id": existing_video_id(item),
                },
            )
        print(outcome.message)
    return failures


def _print_status_line(item: dict[str, Any], actual: str | None, upload_status: str | None, scheduled: bool) -> str:
    requested = "private"
    youtube = item.get("youtube") if isinstance(item.get("youtube"), dict) else {}
    if youtube.get("requested_privacy"):
        requested = str(youtube["requested_privacy"])
    report = interpret_privacy(
        requested=requested,
        actual=actual,
        scheduled=bool(scheduled or youtube.get("scheduled")),
    )
    video_id = existing_video_id(item) or "?"
    parts = [
        f"{item.get('id')}: {video_url(video_id) if video_id != '?' else 'sem vídeo'}",
        f"privacidade {privacy_pt(actual)}",
    ]
    if upload_status:
        parts.append(f"upload {upload_status}")
    parts.append(report.message)
    return " — ".join(parts[:3]) + "\n" + report.message


def cmd_status(args: argparse.Namespace) -> int:
    data = load_queue(_queue_path(args))
    if args.id:
        items = [find_item(data, args.id)]
    else:
        items = [item for item in data.get("items") or [] if existing_video_id(item)]
        if not items:
            print("Nenhum item da fila tem vídeo no YouTube ainda.")
            return 0

    if args.dry_run:
        for item in items:
            youtube = item.get("youtube") if isinstance(item.get("youtube"), dict) else {}
            if not existing_video_id(item):
                print(f"{item.get('id')}: ainda não enviado. Nenhuma chamada à API foi feita.")
                continue
            print(
                _print_status_line(
                    item,
                    youtube.get("privacy_status"),
                    youtube.get("upload_status"),
                    bool(youtube.get("scheduled")),
                )
            )
            print("Nenhuma chamada à API foi feita.")
        return 0

    youtube_api = _open(args)
    failures = 0
    for item in items:
        video_id = existing_video_id(item)
        if not video_id:
            print(f"{item.get('id')}: ainda não enviado.")
            continue
        from motosempre_publisher.upload import read_video

        try:
            video = read_video(youtube_api, video_id)
        except (QuotaExceededError, PublisherError) as exc:
            print(exc, file=sys.stderr)
            return getattr(exc, "exit_code", 3) or 3
        if not video:
            print(f"{item.get('id')}: o YouTube não devolveu o vídeo {video_id}.")
            failures += 1
            continue
        status = video.get("status") or {}
        actual = status.get("privacyStatus")
        upload_status = status.get("uploadStatus")
        record = dict(item.get("youtube") or {})
        record["video_id"] = video_id
        record["url"] = video_url(video_id)
        record["privacy_status"] = actual
        record["upload_status"] = upload_status
        record["checked_at"] = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
        scheduled = bool(record.get("scheduled")) or bool(status.get("publishAt"))
        if status.get("publishAt"):
            record["publish_at_utc"] = status.get("publishAt")
            record["scheduled"] = True
            scheduled = True
        requested = str(record.get("requested_privacy") or "private")
        report = interpret_privacy(requested=requested, actual=actual, scheduled=scheduled)
        record["privacy_locked_private"] = report.locked_private
        item["youtube"] = record
        save_queue(_queue_path(args), data)
        print(_print_status_line(item, actual, upload_status, scheduled))
        append_log(
            _log_path(args),
            {
                "id": item.get("id"),
                "action": "status",
                "video_id": video_id,
                "privacy_status": actual,
                "privacy_locked_private": report.locked_private,
            },
        )
    return 3 if failures else 0


def cmd_thumbnail(args: argparse.Namespace) -> int:
    data = load_queue(_queue_path(args))
    item = find_item(data, args.id)
    video_id = existing_video_id(item)
    if not video_id:
        print(f"O item {args.id!r} ainda não tem vídeo. Rode publish antes.", file=sys.stderr)
        return 2
    thumb = item.get("thumbnail_path")
    if not thumb:
        print(f"O item {args.id!r} não tem thumbnail_path.", file=sys.stderr)
        return 2
    youtube = _open(args)
    from motosempre_publisher.upload import set_thumbnail, wait_until_processed

    from motosempre_publisher.upload import ensure_channel

    try:
        from motosempre_publisher.channel import resolve_expected_handle

        ensure_channel(
            youtube,
            expected_handle=resolve_expected_handle(
                explicit=args.expected_handle,
                defaults=data.get("defaults") or {},
            ),
            allow_other=args.allow_other_channel,
        )
        if item.get("short") is True:
            wait_until_processed(youtube, video_id, timeout=args.thumbnail_wait, sleep=__import__("time").sleep)
        set_thumbnail(youtube, video_id, str(thumb))
    except PublisherError as exc:
        record = dict(item.get("youtube") or {})
        record["thumbnail_set"] = False
        record["thumbnail_error"] = str(exc)
        item["youtube"] = record
        save_queue(_queue_path(args), data)
        print(exc, file=sys.stderr)
        return exc.exit_code or 3
    record = dict(item.get("youtube") or {})
    record["thumbnail_set"] = True
    record["thumbnail_error"] = None
    item["youtube"] = record
    save_queue(_queue_path(args), data)
    print(f"Miniatura definida para {video_url(video_id)}.")
    return 0


def main(argv: list[str] | None = None) -> int:
    configure_stdio()
    try:
        ensure_openssl_version()
        parser = build_parser()
        args = parser.parse_args(argv)
        return int(args.func(args))
    except KeyboardInterrupt:
        print("\nInterrompido. Se o vídeo não ganhou um id na fila, pode rodar publish de novo.", file=sys.stderr)
        return 130
    except PublisherError as exc:
        print(exc, file=sys.stderr)
        return exc.exit_code


if __name__ == "__main__":
    raise SystemExit(main())
