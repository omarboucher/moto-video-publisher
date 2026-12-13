from __future__ import annotations

import os

ENV_EXPECTED_HANDLE = "EXPECTED_HANDLE"


def normalize_handle(value: object) -> str:
    """Handle sem @, em minúsculas. Vazio significa 'não configurado'."""
    if value is None:
        return ""
    text = str(value).strip()
    if text.casefold() in {"", "none", "null"}:
        return ""
    return text.casefold().lstrip("@")


def resolve_expected_handle(
    *,
    explicit: str | None = None,
    defaults: dict | None = None,
    environ: dict | None = None,
) -> str:
    """Ordem: --expected-handle, variável EXPECTED_HANDLE, defaults.expected_handle.

    A primeira opção não vazia vence. Sem nenhuma, devolve string vazia e o
    envio real é recusado, para não publicar no canal da conta errada.
    """
    env = os.environ if environ is None else environ
    from_defaults = None
    if isinstance(defaults, dict):
        from_defaults = defaults.get("expected_handle")
    for candidate in (explicit, env.get(ENV_EXPECTED_HANDLE), from_defaults):
        handle = normalize_handle(candidate)
        if handle:
            return handle
    return ""


def channel_matches(snippet: dict | None, expected_handle: str | None) -> bool:
    """True só quando o handle da API (customUrl) é o handle esperado.

    Sem customUrl não há handle para comparar: o envio para, a menos que a
    pessoa confirme a conta com --allow-other-channel. Título parecido não
    conta, porque foi assim que um token acabou preso no canal errado.
    """
    expected = normalize_handle(expected_handle)
    if not expected:
        return False
    snippet = snippet or {}
    custom = str(snippet.get("customUrl") or "").strip().casefold().lstrip("@")
    if not custom:
        return False
    return custom == expected


def channel_label(snippet: dict | None) -> str:
    snippet = snippet or {}
    title = str(snippet.get("title") or "sem nome")
    custom = str(snippet.get("customUrl") or "").strip()
    if custom and not custom.startswith("@"):
        custom = "@" + custom
    if custom:
        return f"{title} ({custom})"
    return title
