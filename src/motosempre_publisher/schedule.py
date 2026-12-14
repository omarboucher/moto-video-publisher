from __future__ import annotations

from datetime import datetime, timezone, timedelta
from zoneinfo import ZoneInfo

SAO_PAULO = "America/Sao_Paulo"
MIN_SCHEDULE_LEAD = timedelta(minutes=2)


def sao_paulo_zone() -> ZoneInfo:
    return ZoneInfo(SAO_PAULO)


def parse_publish_at(value: str, tz_name: str = SAO_PAULO) -> datetime:
    """Converte um horário ISO da fila para um instante UTC.

    Sem fuso no texto, o relógio é America/Sao_Paulo (horário de Brasília).
    Com offset ou Z, o instante informado é respeitado e só então convertido a UTC.
    """
    text = value.strip()
    if not text:
        raise ValueError("publish_at vazio")
    if text.endswith("Z"):
        text = text[:-1] + "+00:00"
    try:
        parsed = datetime.fromisoformat(text)
    except ValueError as exc:
        raise ValueError(
            f"publish_at inválido: {value!r}. Use ISO, por exemplo 2026-12-20T18:00:00"
        ) from exc
    if parsed.tzinfo is None:
        try:
            zone = ZoneInfo(tz_name)
        except Exception as exc:
            raise ValueError(f"Fuso desconhecido: {tz_name}") from exc
        parsed = parsed.replace(tzinfo=zone)
    return parsed.astimezone(timezone.utc)


def to_youtube_timestamp(moment: datetime) -> str:
    """RFC 3339 em UTC com sufixo Z, que é o formato de status.publishAt."""
    if moment.tzinfo is None:
        raise ValueError("horário sem fuso")
    utc = moment.astimezone(timezone.utc).replace(microsecond=0)
    return utc.strftime("%Y-%m-%dT%H:%M:%SZ")


def publish_at_to_utc_string(value: str, tz_name: str = SAO_PAULO) -> str:
    return to_youtube_timestamp(parse_publish_at(value, tz_name))


def schedule_decision(
    publish_at: str | None,
    now: datetime,
    tz_name: str = SAO_PAULO,
) -> tuple[str | None, str | None]:
    """Decide o valor de status.publishAt.

    Retorna (timestamp UTC ou None, aviso em português ou None).
    Horário no passado ou a menos de 2 minutos não é agendado: o YouTube
    rejeita publishAt que não está no futuro.
    """
    if publish_at is None:
        return None, None
    text = str(publish_at).strip()
    if not text:
        return None, None
    moment = parse_publish_at(text, tz_name)
    if now.tzinfo is None:
        now = now.replace(tzinfo=timezone.utc)
    now_utc = now.astimezone(timezone.utc)
    if moment <= now_utc:
        return None, (
            "O horário de publicação já passou. "
            "O vídeo será enviado agora, sem status.publishAt."
        )
    if moment - now_utc < MIN_SCHEDULE_LEAD:
        return None, (
            "O horário de publicação está a menos de 2 minutos. "
            "O YouTube só agenda um instante futuro. O vídeo será enviado agora, sem status.publishAt."
        )
    return to_youtube_timestamp(moment), None


def is_due(publish_at: str | None, now: datetime, tz_name: str = SAO_PAULO) -> bool:
    """True quando não há horário ou quando o horário de Brasília já chegou."""
    if publish_at is None or str(publish_at).strip() == "":
        return True
    moment = parse_publish_at(str(publish_at), tz_name)
    if now.tzinfo is None:
        now = now.replace(tzinfo=timezone.utc)
    return moment <= now.astimezone(timezone.utc)
