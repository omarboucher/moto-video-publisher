from __future__ import annotations

from dataclasses import dataclass

PRIVACY_PT = {
    "private": "privado",
    "public": "público",
    "unlisted": "não listado",
}

PRIVACY_ALIASES = {
    "private": "private",
    "privado": "private",
    "public": "public",
    "publico": "public",
    "público": "public",
    "unlisted": "unlisted",
    "nao listado": "unlisted",
    "não listado": "unlisted",
    "naolistado": "unlisted",
}


@dataclass(frozen=True)
class PrivacyReport:
    requested: str
    actual: str | None
    scheduled: bool
    locked_private: bool
    message: str


def normalize_privacy(value: str | None, default: str = "private") -> str:
    raw = (value if value not in (None, "") else default).strip().casefold()
    if raw not in PRIVACY_ALIASES:
        raise ValueError(
            f"Privacidade inválida: {value!r}. Use private, unlisted ou public."
        )
    return PRIVACY_ALIASES[raw]


def privacy_pt(value: str | None) -> str:
    if value is None:
        return "desconhecida"
    return PRIVACY_PT.get(value, value)


def interpret_privacy(
    *,
    requested: str,
    actual: str | None,
    scheduled: bool,
) -> PrivacyReport:
    """Compara o que foi pedido com o status que o YouTube gravou.

    Vídeo agendado fica private até o horário: isso não é bloqueio.
    public ou unlisted que voltam private são bloqueio e precisam ser ditos com clareza.
    """
    requested = normalize_privacy(requested)
    if actual is not None:
        actual = normalize_privacy(actual)

    if actual is None:
        return PrivacyReport(
            requested=requested,
            actual=None,
            scheduled=scheduled,
            locked_private=False,
            message=(
                "O vídeo foi enviado, mas não foi possível reler o status. "
                "Rode: motosempre-publisher status <id>"
            ),
        )

    if scheduled and actual == "private":
        return PrivacyReport(
            requested=requested,
            actual=actual,
            scheduled=True,
            locked_private=False,
            message=(
                "Vídeo agendado. Ele permanece privado até o horário e, nesse instante, "
                "o YouTube o torna público. Isso é o comportamento de status.publishAt, "
                "não um bloqueio."
            ),
        )

    if actual == "private" and requested in ("public", "unlisted"):
        return PrivacyReport(
            requested=requested,
            actual=actual,
            scheduled=scheduled,
            locked_private=True,
            message=(
                f"O YouTube deixou o vídeo privado. O pedido era {privacy_pt(requested)}. "
                "Desde 2 de novembro de 2026 um projeto sem auditoria não é mais obrigado "
                "a manter o vídeo privado, mas a conta ou o YouTube ainda pode gravar private "
                "(padrão do canal, restrição da plataforma ou agendamento). "
                "Confira com: motosempre-publisher status <id>"
            ),
        )

    if actual != requested:
        return PrivacyReport(
            requested=requested,
            actual=actual,
            scheduled=scheduled,
            locked_private=False,
            message=(
                f"A privacidade gravada foi {privacy_pt(actual)}. "
                f"O pedido era {privacy_pt(requested)}."
            ),
        )

    return PrivacyReport(
        requested=requested,
        actual=actual,
        scheduled=scheduled,
        locked_private=False,
        message=f"Privacidade confirmada: {privacy_pt(actual)}.",
    )
