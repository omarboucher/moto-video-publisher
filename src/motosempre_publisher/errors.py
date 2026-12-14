from __future__ import annotations

import json
import re
from typing import Iterable

QUOTA_REASONS = frozenset(
    {
        "quotaExceeded",
        "dailyLimitExceeded",
        "quotaExceededUnreg",
    }
)
RATE_LIMIT_REASONS = frozenset(
    {
        "rateLimitExceeded",
        "userRateLimitExceeded",
        "uploadRateLimitExceeded",
    }
)
THUMBNAIL_REASONS = frozenset(
    {
        "forbidden",
        "insufficientPermissions",
        "thumbnailError",
    }
)

_TOKEN_PATTERNS = (
    re.compile(r"ya29\.[0-9A-Za-z_\-\.]+"),
    re.compile(r"1//[0-9A-Za-z_\-]+"),
    re.compile(
        r"(?i)(access_token|refresh_token|client_secret|id_token)"
        r"(\s*[\"']?\s*[:=]\s*[\"']?)([^\"'\s,&}]+)"
    ),
    re.compile(r"(?i)(authorization:\s*bearer\s+)(\S+)"),
)


class PublisherError(Exception):
    """Erro mostrado ao usuário. A mensagem já está em português e sem segredos."""

    exit_code = 2


class NotApprovedError(PublisherError):
    exit_code = 2


class ExampleItemError(PublisherError):
    exit_code = 2


class ValidationError(PublisherError):
    exit_code = 2

    def __init__(self, messages: list[str]):
        self.messages = list(messages)
        super().__init__("\n".join(self.messages))


class QuotaExceededError(PublisherError):
    exit_code = 3


class ThumbnailPermissionError(PublisherError):
    exit_code = 0


class ChannelMismatchError(PublisherError):
    exit_code = 2


def redact(text: str) -> str:
    """Remove tokens e segredos de uma string antes de mostrar ou gravar."""
    if not text:
        return text

    def _pair(match: re.Match[str]) -> str:
        return f"{match.group(1)}{match.group(2)}[redigido]"

    cleaned = _TOKEN_PATTERNS[2].sub(_pair, text)
    cleaned = _TOKEN_PATTERNS[3].sub(r"\1[redigido]", cleaned)
    cleaned = _TOKEN_PATTERNS[0].sub("[redigido]", cleaned)
    cleaned = _TOKEN_PATTERNS[1].sub("[redigido]", cleaned)
    return cleaned


def parse_api_error(exc: BaseException) -> tuple[int, list[str], str]:
    """Extrai status HTTP, reasons e mensagem de um erro de API, sem lançar."""
    resp = getattr(exc, "resp", None)
    status = int(getattr(resp, "status", 0) or 0)
    raw = getattr(exc, "content", b"") or b""
    if isinstance(raw, str):
        raw_text = raw
    else:
        raw_text = raw.decode("utf-8", errors="replace")
    reasons: list[str] = []
    message = ""
    try:
        payload = json.loads(raw_text) if raw_text else {}
    except json.JSONDecodeError:
        payload = {}
    if isinstance(payload, dict):
        error = payload.get("error") or {}
        if isinstance(error, dict):
            message = str(error.get("message") or "")
            for item in error.get("errors") or []:
                if isinstance(item, dict) and item.get("reason"):
                    reasons.append(str(item["reason"]))
    if not message:
        message = redact(str(exc))
    else:
        message = redact(message)
    return status, reasons, message


def _blob(reasons: Iterable[str], message: str) -> str:
    return " ".join(list(reasons) + [message]).lower()


def is_quota_error(status: int, reasons: Iterable[str], message: str) -> bool:
    reason_set = set(reasons)
    if reason_set & QUOTA_REASONS:
        return True
    blob = _blob(reasons, message)
    if "quota" in blob and "exceed" in blob:
        return True
    return status == 403 and "dailyLimitExceeded".lower() in blob


def is_thumbnail_permission_error(status: int, reasons: Iterable[str], message: str) -> bool:
    blob = _blob(reasons, message)
    if "thumbnail" in blob and any(
        word in blob for word in ("permission", "forbidden", "verified", "capability", "unauthorized")
    ):
        return True
    if "doesn't have permissions to upload and set custom video thumbnails" in blob:
        return True
    if "does not have permissions to upload and set custom video thumbnails" in blob:
        return True
    if "custom video thumbnails" in blob and status in (401, 403):
        return True
    return False


def is_retryable(exc: BaseException) -> bool:
    """5xx, 429, limite de taxa e quedas de conexão. Cota diária não entra."""
    import http.client
    import ssl

    status, reasons, message = parse_api_error(exc)
    if is_quota_error(status, reasons, message):
        return False
    if is_thumbnail_permission_error(status, reasons, message):
        return False
    if status in (429, 500, 502, 503, 504):
        return True
    if set(reasons) & RATE_LIMIT_REASONS:
        return True
    if isinstance(
        exc,
        (
            ConnectionResetError,
            ConnectionAbortedError,
            ConnectionRefusedError,
            BrokenPipeError,
            TimeoutError,
            http.client.HTTPException,
            ssl.SSLError,
        ),
    ):
        return True
    module = type(exc).__module__
    if module.startswith("httplib2") or module.startswith("ssl"):
        return True
    return False


def quota_message(reasons: Iterable[str], message: str) -> str:
    reason = ", ".join(reasons) or "quota"
    detail = f" Detalhe da API: {message}" if message else ""
    return (
        "A cota diária da YouTube Data API esgotou "
        f"(motivo: {reason}).{detail} "
        "O padrão de um projeto novo é 100 envios de vídeo por dia (videos.insert) "
        "e 10.000 unidades por dia para as outras chamadas. "
        "O uso aparece em Google Cloud, na página de cotas da YouTube Data API v3. "
        "Para pedir mais, use o formulário oficial de auditoria e extensão de cota: "
        "https://support.google.com/youtube/contact/yt_api_form "
        "A explicação está em "
        "https://developers.google.com/youtube/v3/guides/quota_and_compliance_audits"
    )


def thumbnail_permission_message() -> str:
    return (
        "O vídeo foi enviado, mas a miniatura não. "
        "O YouTube recusou a miniatura personalizada. "
        "Isso acontece quando o canal não está verificado "
        "(é preciso confirmar um número de telefone na conta) "
        "ou quando a miniatura de um Short é enviada antes do processamento terminar. "
        "Verificação do canal: https://www.youtube.com/verify "
        "Ajuda sobre miniaturas: https://support.google.com/youtube/answer/72431 "
        "Depois de resolver, rode de novo: motosempre-publisher thumbnail <id>"
    )


def raise_for_api_error(exc: BaseException) -> None:
    status, reasons, message = parse_api_error(exc)
    if is_quota_error(status, reasons, message):
        raise QuotaExceededError(quota_message(reasons, message)) from exc
    if is_thumbnail_permission_error(status, reasons, message):
        raise ThumbnailPermissionError(thumbnail_permission_message()) from exc
    reason = ", ".join(reasons) or f"HTTP {status or '?'}"
    raise PublisherError(
        f"A API do YouTube recusou a operação ({reason}). {message}".strip()
    ) from exc
