"""Peças de interface usadas em várias telas: máscara de telefone, links e sugestões de modelo."""
import os
import sqlite3
from datetime import datetime
from reportlab.lib.utils import ImageReader
import flet as ft
import flet_charts as fc
from reportlab.lib.pagesizes import A4
from reportlab.pdfgen import canvas
from reportlab.lib.units import mm
from assistencia_core import (
    CONCLUDED_STATUSES, STATUS_INFO, STATUS_ORDER, caminho_logo, configurar_seguranca,
    criptografar_senha, descriptografar_senha, estatisticas_por_status, migrar_logo,
    migrar_senhas, normalizar_status, obter_seguranca, recuperar_senha_mestra,
    remover_logo_gerenciada, salvar_logo, status_inicial, desbloquear_com_senha,
    filtrar_clientes, normalizar_busca, info_entrega, aparelho_corresponde,
    carregar_catalogo_modelos, buscar_modelos, formatar_telefone, formatar_telefone_digitando,
    numero_para_whatsapp, mover_dados_antigos,
)
from tema import (
    T, CATEGORIAS_FIXAS, CORES_SUGERIDAS, COR_PRIMARIA_PADRAO, CORES_STATUS_PADRAO,
    PREFERENCIAS, aplicar_preferencias, categoria_ativa, categorias_ativas, cor_valida,
    normalizar_preferencias, status_permitido,
)
from banco import *

# Flet 1.0 renomeou ElevatedButton para Button. Mantém a interface compatível
# tanto com instalações legadas quanto com a versão atual do Flet.
if not hasattr(ft, "ElevatedButton") and hasattr(ft, "Button"):
    ft.ElevatedButton = ft.Button


def mascara_telefone(controle, ao_formatar=None):
    """Formata o campo como (31) 99999-9999 enquanto o usuário digita.

    Para não perder números ao digitar rápido (o mesmo problema que havia com
    o maiúsculo), o campo só é reescrito quando falta um separador (no 1º
    dígito "(", no 3º ") " e no traço) e só depois de uma pausa curta na
    digitação. Nos outros dígitos o texto já está no formato certo e nada é
    enviado de volta. Ao sair do campo o número é
    conferido de novo (+55, 0 na frente, número sem DDD).
    """
    controle.keyboard_type = ft.KeyboardType.PHONE
    if not controle.hint_text:
        controle.hint_text = "(31) 99999-9999"
    if controle.value:
        controle.value = formatar_telefone(controle.value)
    ao_mudar_original = controle.on_change
    teclas = {"n": 0}

    async def ao_digitar(e):
        import asyncio
        teclas["n"] += 1
        minha_tecla = teclas["n"]
        if ao_mudar_original:
            ao_mudar_original(e)
        # Espera uma pausa curta na digitação antes de reescrever o campo:
        # se outra tecla chegar nesse meio tempo, quem formata é ela.
        await asyncio.sleep(0.3)
        if minha_tecla != teclas["n"]:
            return
        atual = e.control.value or ""
        formatado = formatar_telefone_digitando(atual)
        if formatado != atual:
            e.control.value = formatado
            e.control.selection = ft.TextSelection(len(formatado), len(formatado))
            e.control.update()
        if ao_formatar:
            ao_formatar(formatado)

    def ao_sair(e):
        formatado = formatar_telefone(e.control.value)
        if formatado != (e.control.value or ""):
            e.control.value = formatado
            e.control.update()
        if ao_formatar:
            ao_formatar(formatado)

    controle.on_change = ao_digitar
    controle.on_blur = ao_sair
    return controle


def abrir_link(url):
    """Abre o link no navegador padrão do Windows (Chrome, Edge...).

    Não usa page.launch_url do Flet: em algumas versões ele virou assíncrono
    e o link simplesmente não abria."""
    try:
        if os.name == "nt":
            os.startfile(url)
            return True
        import webbrowser
        return webbrowser.open(url)
    except Exception:
        import webbrowser
        return webbrowser.open(url)


CAMINHO_MODELOS = os.path.join(BASE_DIR, "dados", "modelos_celulares.json")


def sugestoes_de_modelo(page, campo_marca, campo_modelo, ao_escolher=None, max_visiveis=6):
    """Liga a lista de sugestões de modelos aos campos Marca e Modelo.

    Digitar em Marca busca pela marca; em Modelo, pelo nome ou código, dando
    preferência à marca já preenchida. Clicar preenche os dois campos (em
    maiúsculo). Devolve o Container da lista, para colocar abaixo dos campos;
    caixa.esconder() fecha a lista."""
    catalogo = {"itens": None}
    lista = ft.Column(spacing=0, tight=True, scroll=ft.ScrollMode.AUTO)
    caixa = ft.Container(
        content=lista,
        visible=False,
        bgcolor=T["superficie"],
        border=ft.Border.all(1, T["primaria_borda"]),
        border_radius=8,
        padding=ft.Padding.symmetric(horizontal=4, vertical=4),
    )

    def esconder():
        lista.controls = []
        caixa.visible = False

    def escolher(sugestao):
        def handler(e):
            texto_modelo = sugestao["modelo"]
            if sugestao["codigo"]:
                texto_modelo = f"{texto_modelo} ({sugestao['codigo']})"
            campo_marca.value = maiusculo(sugestao["marca"])
            campo_modelo.value = maiusculo(texto_modelo)
            esconder()
            if ao_escolher:
                ao_escolher()
            page.update()

        return handler

    def item(sugestao):
        codigos = sugestao["codigos"]
        if sugestao["codigo"]:
            detalhe = f"Código {sugestao['codigo']}"
        elif codigos:
            detalhe = "Códigos: " + ", ".join(codigos[:4]) + ("…" if len(codigos) > 4 else "")
        else:
            detalhe = "Sem código na base"
        marca_txt = maiusculo(sugestao["marca"]) if sugestao["aprendido"] else sugestao["marca"]
        modelo_txt = maiusculo(sugestao["modelo"]) if sugestao["aprendido"] else sugestao["modelo"]
        return ft.Container(
            content=ft.Row(
                [
                    ft.Icon(
                        ft.Icons.HISTORY_ROUNDED if sugestao["aprendido"] else ft.Icons.SMARTPHONE_ROUNDED,
                        size=18, color=T["primaria"],
                    ),
                    ft.Text(marca_txt, size=12, weight=ft.FontWeight.BOLD, color=T["suave"], width=82),
                    ft.Text(modelo_txt, size=14, weight=ft.FontWeight.BOLD, color=T["texto"]),
                    ft.Text(detalhe, size=11, color=T["suave2"], expand=True,
                            max_lines=1, overflow=ft.TextOverflow.ELLIPSIS),
                ],
                spacing=10,
            ),
            padding=ft.Padding.symmetric(horizontal=10, vertical=6),
            border_radius=6,
            ink=True,
            on_click=escolher(sugestao),
        )

    def atualizar(texto, marca_preferida=""):
        if catalogo["itens"] is None:  # carrega só quando começar a digitar
            catalogo["itens"] = carregar_catalogo_modelos(CAMINHO_MODELOS, listar_modelos_cadastrados())
        encontrados = buscar_modelos(catalogo["itens"], texto, marca_preferida, limite=30)
        lista.controls = [item(m) for m in encontrados]
        lista.height = min(len(encontrados), max_visiveis) * 38 if encontrados else None
        caixa.visible = bool(encontrados)
        page.update()

    antes_marca = campo_marca.on_change
    antes_modelo = campo_modelo.on_change

    def marca_mudou(e):
        if antes_marca:
            antes_marca(e)
        atualizar(e.control.value or "")

    def modelo_mudou(e):
        if antes_modelo:
            antes_modelo(e)
        atualizar(e.control.value or "", campo_marca.value or "")

    campo_marca.on_change = marca_mudou
    campo_modelo.on_change = modelo_mudou
    caixa.esconder = esconder
    return caixa


COR_ERRO = "#E5484D"
COR_OK = "#22A559"


def avisar(page, texto, erro=False, cor=None, atualizar=True):
    """Mostra o aviso na parte de baixo da tela (vermelho se erro, verde se deu certo)."""
    page.overlay.append(ft.SnackBar(ft.Text(texto), bgcolor=cor or (COR_ERRO if erro else COR_OK), open=True))
    if atualizar:
        page.update()
