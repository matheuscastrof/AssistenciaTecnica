"""Aparência do sistema: tema claro/escuro, cor principal e categorias.

T é a paleta em uso. A interface lê as cores dela (T["texto"], T["fundo"]...)
ao montar cada tela; aplicar_preferencias() troca os valores e a tela é
remontada. As cores das categorias ficam em STATUS_INFO (assistencia_core),
que também é atualizado aqui.
"""
import json
import re

from assistencia_core import STATUS_INFO, STATUS_ORDER

COR_PRIMARIA_PADRAO = "#3B5BFD"
CORES_STATUS_PADRAO = {st: info[0] for st, info in STATUS_INFO.items()}

# Categorias que não podem ser desativadas (o fluxo de entrega depende delas).
CATEGORIAS_FIXAS = ("entregue",)

# Ordem usada para escolher o status de uma OS nova quando o previsto está desativado.
ORDEM_STATUS_INICIAL = ("aguardando_autorizacao", "em_orcamento", "aguardando_peca", "em_manutencao",
                        "pronto", "sem_solucao", "entregue")

CORES_SUGERIDAS = [
    "#3B5BFD", "#2583E8", "#0EA5E9", "#14B8A6", "#17B96B", "#65A30D", "#F39A16", "#EA580C",
    "#E5484D", "#DB2777", "#A21CAF", "#6738E8", "#7A5AF8", "#64748B", "#1F2937", "#8B5E3C",
]

PALETA_CLARA = {
    "fundo": "#F2F3F7",
    "superficie": "#FFFFFF",
    "texto": "#1F2430",
    "texto2": "#2B2F3A",
    "texto3": "#3D4250",
    "texto4": "#5B6070",
    "suave": "#6B7280",
    "suave2": "#9AA0AC",
    "apagado": "#B9BDC9",
    "borda": "#E3E5EC",
}

PALETA_ESCURA = {
    "fundo": "#121419",
    "superficie": "#1C1F27",
    "texto": "#ECEEF3",
    "texto2": "#DDE0E7",
    "texto3": "#C5C9D3",
    "texto4": "#A9AEBB",
    "suave": "#9BA1AE",
    "suave2": "#7F8595",
    "apagado": "#5E6474",
    "borda": "#2E323D",
}

PREFERENCIAS_PADRAO = {
    "tema": "claro",
    "cor_primaria": COR_PRIMARIA_PADRAO,
    "categorias_desativadas": [],
    "cores_categorias": {},
}

T = dict(PALETA_CLARA)
PREFERENCIAS = json.loads(json.dumps(PREFERENCIAS_PADRAO))


def cor_valida(texto):
    """Aceita "#RRGGBB" ou "RRGGBB"; devolve "#RRGGBB" em maiúsculo ou None."""
    texto = str(texto or "").strip().upper()
    if not texto.startswith("#"):
        texto = "#" + texto
    return texto if re.fullmatch(r"#[0-9A-F]{6}", texto) else None


def misturar(cor_a, cor_b, proporcao):
    """Mistura duas cores hex: proporcao=0 -> cor_a, 1 -> cor_b."""
    a = [int(cor_a[i:i + 2], 16) for i in (1, 3, 5)]
    b = [int(cor_b[i:i + 2], 16) for i in (1, 3, 5)]
    return "#" + "".join(f"{round(x + (y - x) * proporcao):02X}" for x, y in zip(a, b))


def normalizar_preferencias(prefs):
    """Completa com os padrões e descarta valores inválidos."""
    base = json.loads(json.dumps(PREFERENCIAS_PADRAO))
    prefs = prefs or {}
    if prefs.get("tema") in ("claro", "escuro"):
        base["tema"] = prefs["tema"]
    base["cor_primaria"] = cor_valida(prefs.get("cor_primaria")) or COR_PRIMARIA_PADRAO
    base["categorias_desativadas"] = [
        st for st in prefs.get("categorias_desativadas") or []
        if st in STATUS_INFO and st not in CATEGORIAS_FIXAS
    ]
    base["cores_categorias"] = {
        st: cor_valida(c) for st, c in (prefs.get("cores_categorias") or {}).items()
        if st in STATUS_INFO and cor_valida(c)
    }
    return base


def aplicar_preferencias(prefs):
    """Atualiza a paleta T, as cores das categorias e as preferências em uso."""
    prefs = normalizar_preferencias(prefs)
    PREFERENCIAS.clear()
    PREFERENCIAS.update(prefs)

    T.clear()
    T.update(PALETA_ESCURA if prefs["tema"] == "escuro" else PALETA_CLARA)
    primaria = prefs["cor_primaria"]
    T["primaria"] = primaria
    T["primaria_fundo"] = misturar(T["superficie"], primaria, 0.10)
    T["primaria_borda"] = misturar(T["superficie"], primaria, 0.25)
    T["escuro"] = prefs["tema"] == "escuro"

    for st, (_cor, titulo, descricao, icone) in list(STATUS_INFO.items()):
        cor = prefs["cores_categorias"].get(st) or CORES_STATUS_PADRAO[st]
        STATUS_INFO[st] = (cor, titulo, descricao, icone)
    return prefs


def categoria_ativa(status):
    return status not in PREFERENCIAS["categorias_desativadas"]


def categorias_ativas():
    return [st for st in STATUS_ORDER if categoria_ativa(st)]


def status_permitido(status):
    """Se a categoria prevista para uma OS nova estiver desativada, usa a próxima ativa."""
    if categoria_ativa(status):
        return status
    return next((st for st in ORDEM_STATUS_INICIAL if categoria_ativa(st)), "entregue")


aplicar_preferencias(PREFERENCIAS_PADRAO)
