from __future__ import annotations

import os
import sys
from pathlib import Path

from motosempre_publisher.errors import redact

# youtube.upload: videos.insert e, na doc de thumbnails.set de 3 dez 2026, a miniatura.
# youtube.force-ssl: videos.update (editar metadados) e videos.list de vídeos privados
# (o comando status e a releitura depois do envio). youtube.upload sozinho não cobre isso.
# O escopo amplo `youtube` também serviria, mas inclui comentários e playlists.
SCOPES = (
    "https://www.googleapis.com/auth/youtube.upload",
    "https://www.googleapis.com/auth/youtube.force-ssl",
)


def configure_stdio() -> None:
    for stream in (sys.stdout, sys.stderr):
        reconfigure = getattr(stream, "reconfigure", None)
        if reconfigure is not None:
            try:
                reconfigure(encoding="utf-8", errors="replace")
            except Exception:
                pass


def config_dir() -> Path:
    appdata = os.environ.get("APPDATA")
    if appdata:
        return Path(appdata) / "motosempre-publisher"
    xdg = os.environ.get("XDG_CONFIG_HOME")
    if xdg:
        return Path(xdg) / "motosempre-publisher"
    return Path.home() / ".config" / "motosempre-publisher"


def default_token_path() -> Path:
    return config_dir() / "token.json"


def default_client_secrets_path() -> Path:
    return config_dir() / "client_secret.json"


def resolve_client_secrets(explicit: str | None) -> Path:
    if explicit:
        return Path(explicit)
    configured = default_client_secrets_path()
    local = Path.cwd() / "client_secret.json"
    if configured.is_file():
        return configured
    if local.is_file():
        return local
    return configured


def resolve_token_path(explicit: str | None) -> Path:
    if explicit:
        return Path(explicit)
    return default_token_path()


def resolve_log_path(explicit: str | None, queue_path: Path) -> Path:
    if explicit:
        return Path(explicit)
    return queue_path.resolve().parent / "publish-log.jsonl"


def write_private_file(path: Path, text: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8", newline="\n")
    try:
        os.chmod(path, 0o600)
    except OSError:
        pass


def safe_exception_text(exc: BaseException) -> str:
    return redact(f"{type(exc).__name__}: {exc}")
