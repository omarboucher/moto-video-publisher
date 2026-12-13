from __future__ import annotations

# IDs estáveis da YouTube Data API (videoCategoryId).
# Enduro e trilha entram em Sports. Autos fica disponível na fila.
CATEGORY_IDS = {
    "sports": "17",
    "sport": "17",
    "esporte": "17",
    "esportes": "17",
    "autos": "2",
    "auto": "2",
    "vehicles": "2",
    "autos & vehicles": "2",
    "autos e veiculos": "2",
    "autos e veículos": "2",
    "people & blogs": "22",
    "pessoas e blogs": "22",
    "entertainment": "24",
    "entretenimento": "24",
    "travel & events": "19",
    "viagem": "19",
    "howto & style": "26",
    "como fazer": "26",
    "education": "27",
    "educação": "27",
    "educacao": "27",
    "film & animation": "1",
    "music": "10",
    "gaming": "20",
    "comedy": "23",
    "news & politics": "25",
    "science & technology": "28",
    "pets & animals": "15",
}

DEFAULT_CATEGORY = "Sports"


def category_id(value: str | None, default: str = DEFAULT_CATEGORY) -> str:
    raw = (value if value not in (None, "") else default).strip()
    if raw.isdigit():
        return raw
    key = raw.casefold()
    if key not in CATEGORY_IDS:
        known = "Sports (17), Autos (2)"
        raise ValueError(
            f"Categoria desconhecida: {raw!r}. Use {known} ou o id numérico da API."
        )
    return CATEGORY_IDS[key]
