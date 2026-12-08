"""Gera dados/modelos_celulares.json a partir da lista pública de aparelhos do Google Play.

Uso (dentro da pasta sistema):
    1. Baixe https://storage.googleapis.com/play_public/supported_devices.csv
    2. python ferramentas/atualizar_modelos.py caminho/para/supported_devices.csv

O resultado é uma lista de [marca, modelo, [códigos]] usada no preenchimento
automático de Marca/Modelo da Nota de Entrada. Os iPhones (que não estão na
lista do Google) vêm de IPHONES, mais abaixo.
"""
import csv
import json
import os
import re
import sys
from collections import Counter, defaultdict

# Marca no arquivo do Google (minúsculo) -> marca exibida no sistema.
MARCAS = {
    "samsung": "Samsung",
    "motorola": "Motorola",
    "xiaomi": "Xiaomi",
    "redmi": "Xiaomi",
    "poco": "Xiaomi",
    "realme": "Realme",
    "lge": "LG",
    "lg": "LG",
    "asus": "Asus",
    "nokia": "Nokia",
    "hmd global": "Nokia",
    "sony": "Sony",
    "huawei": "Huawei",
    "honor": "Honor",
    "oppo": "Oppo",
    "vivo": "Vivo",
    "oneplus": "OnePlus",
    "infinix": "Infinix",
    "tecno": "Tecno",
    "itel": "Itel",
    "positivo": "Positivo",
    "multilaser": "Multilaser",
    "tct (alcatel)": "Alcatel",
    "alcatel": "Alcatel",
    "tcl": "TCL",
    "lenovo": "Lenovo",
    "zte": "ZTE",
    "google": "Google",
    "philco": "Philco",
    "semp tcl": "Semp TCL",
    "blu": "BLU",
    "nothing": "Nothing",
}

# O que não é celular/tablet (TVs, relógios, projetores...).
IGNORAR = re.compile(
    r"\b(tv|android ?tv|smart ?tv|projector|projetor|watch|box|stick|chromecast|car|auto|"
    r"display|monitor|signage|kiosk|pos|scanner|printer|dongle|soundbar|laser)\b",
    re.I,
)

# Números de modelo (Axxxx) da página oficial da Apple "Identifique o modelo do iPhone":
# https://support.apple.com/pt-br/108044
IPHONES = {
    "iPhone Duo": "A3447 A3719 A3721 A3720",
    "iPhone 18 Pro Max": "A3473 A3716 A3718 A3717",
    "iPhone 18 Pro": "A3472 A3713 A3715 A3714",
    "iPhone 17e": "A3575 A3635 A3634",
    "iPhone 17 Pro Max": "A3257 A3525 A3527 A3526",
    "iPhone 17 Pro": "A3256 A3522 A3524 A3523",
    "iPhone 17": "A3258 A3519 A3521 A3520",
    "iPhone Air": "A3260 A3516 A3518 A3517",
    "iPhone 16e": "A3212 A3408 A3410 A3409",
    "iPhone 16 Pro Max": "A3084 A3295 A3297 A3296",
    "iPhone 16 Pro": "A3083 A3292 A3294 A3293",
    "iPhone 16 Plus": "A3082 A3289 A3291 A3290",
    "iPhone 16": "A3081 A3286 A3288 A3287",
    "iPhone 15 Pro Max": "A2849 A3105 A3108 A3106",
    "iPhone 15 Pro": "A2848 A3101 A3104 A3102",
    "iPhone 15 Plus": "A2847 A3093 A3096 A3094",
    "iPhone 15": "A2846 A3089 A3092 A3090",
    "iPhone 14 Pro Max": "A2651 A2893 A2896 A2895 A2894",
    "iPhone 14 Pro": "A2650 A2889 A2892 A2891 A2890",
    "iPhone 14 Plus": "A2632 A2885 A2888 A2887 A2886",
    "iPhone 14": "A2649 A2881 A2884 A2883 A2882",
    "iPhone SE (3ª geração)": "A2595 A2782 A2784 A2785 A2783",
    "iPhone 13 Pro Max": "A2484 A2641 A2644 A2645 A2643",
    "iPhone 13 Pro": "A2483 A2636 A2639 A2640 A2638",
    "iPhone 13": "A2482 A2631 A2634 A2635 A2633",
    "iPhone 13 mini": "A2481 A2626 A2629 A2630 A2628",
    "iPhone 12 Pro Max": "A2342 A2410 A2412 A2411",
    "iPhone 12 Pro": "A2341 A2406 A2408 A2407",
    "iPhone 12": "A2172 A2402 A2404 A2403",
    "iPhone 12 mini": "A2176 A2398 A2400 A2399",
    "iPhone SE (2ª geração)": "A2275 A2298 A2296",
    "iPhone 11 Pro Max": "A2161 A2220 A2218",
    "iPhone 11 Pro": "A2160 A2217 A2215",
    "iPhone 11": "A2111 A2223 A2221",
    "iPhone XS Max": "A1921 A2101 A2102 A2103 A2104",
    "iPhone XS": "A1920 A2097 A2098 A2099 A2100",
    "iPhone XR": "A1984 A2105 A2106 A2107 A2108",
    "iPhone X": "A1865 A1901 A1902",
    "iPhone 8 Plus": "A1864 A1897 A1898",
    "iPhone 8": "A1863 A1905 A1906",
    "iPhone 7 Plus": "A1661 A1784 A1785",
    "iPhone 7": "A1660 A1778 A1779",
    "iPhone SE (1ª geração)": "A1723 A1662 A1724",
    "iPhone 6s Plus": "A1634 A1687 A1699",
    "iPhone 6s": "A1633 A1688 A1700",
    "iPhone 6 Plus": "A1522 A1524 A1593",
    "iPhone 6": "A1549 A1586 A1589",
    "iPhone 5s": "A1453 A1457 A1518 A1528 A1530 A1533",
    "iPhone 5c": "A1456 A1507 A1516 A1529 A1532",
    "iPhone 5": "A1428 A1429 A1442",
    "iPad": "", "iPad mini": "", "iPad Air": "", "iPad Pro": "", "Apple Watch": "",
}


def parece_codigo(texto):
    """Ex.: SM-A515F, XT2081-4, RMX2020, M1908C3JG. Nome comercial tem espaço ou é só palavra."""
    t = re.sub(r"^(lenovo|motorola|samsung|lg|lge)[ -]", "", texto.strip(), flags=re.I)
    return (
        bool(t)
        and " " not in t
        and bool(re.search(r"\d", t))
        and bool(re.search(r"[A-Za-z]", t))
        and 4 <= len(t) <= 16
    ), t


def limpar_codigo(codigo):
    codigo = codigo.upper()
    m = re.match(r"^(XT\d{4})(-\d+)?$", codigo)  # Motorola: XT2081-4 -> XT2081
    return m.group(1) if m else codigo


def nome_bonito(marca, nome):
    nome = " ".join(nome.split())
    # tira a marca do começo ("motorola edge 50" -> "edge 50")
    for prefixo in (marca, "motorola", "samsung", "lg", "lge", "xiaomi", "lenovo"):
        resto = nome[len(prefixo) + 1:]
        if nome.lower().startswith(prefixo.lower() + " ") and resto and not resto[0].isdigit():
            nome = nome[len(prefixo) + 1:]
            break
    if marca == "Motorola":
        nome = re.sub(r"\((\d+)\)", r"\1", nome)        # moto e(7) plus -> moto e7 plus
        nome = re.sub(r"\s*\((\d{4})\)", r" \1", nome)  # (2022) -> 2022
        nome = " ".join(p[:1].upper() + p[1:] for p in nome.split())
    return nome.strip()


def prioridade_codigo(codigo):
    """Códigos mais usados no Brasil primeiro (SM-xxxxM, XT, RMX, LM-...)."""
    ordem = 3
    if re.match(r"^(SM-|XT\d|RMX|LM-|CPH|M\d{4}|2\d{4})", codigo):
        ordem = 1
        if re.match(r"^SM-.*M$", codigo):  # versão latino-americana da Samsung
            ordem = 0
    return (ordem, codigo)


def gerar(caminho_csv):
    linhas = list(csv.reader(open(caminho_csv, encoding="utf-16")))[1:]
    por_device = defaultdict(lambda: {"nomes": Counter(), "codigos": defaultdict(set), "soltos": set()})
    for linha in linhas:
        if len(linha) < 4:
            continue
        marca = MARCAS.get(linha[0].strip().lower())
        if not marca:
            continue
        comercial, device, modelo = linha[1].strip(), linha[2].strip(), linha[3].strip()
        if IGNORAR.search(comercial) or IGNORAR.search(modelo):
            continue
        grupo = por_device[(marca, device.lower())]
        eh_cod_nome, cod_nome = parece_codigo(comercial) if comercial else (True, "")
        eh_cod_mod, cod_mod = parece_codigo(modelo)
        if comercial and not eh_cod_nome:
            grupo["nomes"][comercial] += 1
            if eh_cod_mod:
                grupo["codigos"][comercial].add(limpar_codigo(cod_mod))
        else:
            # linha só com códigos: vale para todos os nomes deste aparelho
            for eh, cod in ((eh_cod_nome, cod_nome), (eh_cod_mod, cod_mod)):
                if eh and cod:
                    grupo["soltos"].add(limpar_codigo(cod))

    final = {}
    for (marca, _device), grupo in por_device.items():
        nomes = list(grupo["nomes"])
        if not nomes:
            # sem nome comercial: usa o próprio código (ex.: Realme RMX2020)
            nomes_cod = sorted(grupo["soltos"])
            if not nomes_cod:
                continue
            nomes, grupo["codigos"] = [nomes_cod[0]], {nomes_cod[0]: set(nomes_cod[1:])}
            grupo["soltos"] = set()
        for nome in nomes:
            bonito = nome_bonito(marca, nome)
            if not bonito or len(bonito) > 40:
                continue
            chave = (marca, bonito.lower())
            item = final.setdefault(chave, [marca, bonito, set()])
            item[2] |= set(grupo["codigos"].get(nome, set())) | grupo["soltos"]
            item[2].discard(bonito.upper())
    resultado = [[m, n, sorted(c, key=prioridade_codigo)[:12]] for m, n, c in final.values()]
    resultado += [["Apple", nome, codigos.split()] for nome, codigos in IPHONES.items()]
    resultado.sort(key=lambda x: (x[0], x[1].lower()))
    return resultado


if __name__ == "__main__":
    origem = sys.argv[1]
    destino = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "dados",
                           "modelos_celulares.json")
    os.makedirs(os.path.dirname(destino), exist_ok=True)
    dados = gerar(origem)
    with open(destino, "w", encoding="utf-8") as f:
        json.dump(dados, f, ensure_ascii=False, separators=(",", ":"))
    print(f"{len(dados)} modelos salvos em {destino}")
