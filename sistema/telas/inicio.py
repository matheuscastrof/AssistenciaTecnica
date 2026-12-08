"""Tela Início: atalhos para as outras telas."""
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
import banco
from banco import *
from pdfs import *
from componentes import *


def abrir(app):
    """Monta a tela. `app` traz o que é comum a todas as telas (page, navegar, campo...)."""
    navegar = app.navegar
    sombra_cartao = app.sombra_cartao

    # ------------------------------------------------------------------
    # PÁGINA: INÍCIO
    # ------------------------------------------------------------------
    def cartao_inicio(icone, cor, titulo, subtitulo, destino):
        return ft.Container(
            content=ft.Column(
                [
                    ft.Icon(icone, size=30, color=cor),
                    ft.Container(height=10),
                    ft.Text(titulo, size=17, weight=ft.FontWeight.BOLD, color=T["texto"]),
                    ft.Text(subtitulo, size=12, color=T["suave"]),
                ],
                spacing=2,
                horizontal_alignment=ft.CrossAxisAlignment.START,
            ),
            width=300,
            height=190,
            bgcolor=T["superficie"],
            border_radius=10,
            padding=24,
            ink=True,
            on_click=lambda e, c=destino: navegar(c),
            shadow=sombra_cartao,
        )


    def pagina_inicio():
        cartoes = ft.Row(
            [
                cartao_inicio(ft.Icons.ASSIGNMENT_ROUNDED, T["primaria"], "Nota de Entrada",
                               "Cadastrar um novo aparelho", "nota_entrada"),
                cartao_inicio(ft.Icons.PEOPLE_ROUNDED, T["primaria"], "Clientes",
                               "Consultar clientes", "clientes"),
                cartao_inicio(ft.Icons.PHONE_ANDROID_ROUNDED, T["primaria"], "Aparelhos",
                               "Consultar aparelhos", "aparelhos"),
                cartao_inicio(ft.Icons.SETTINGS_INPUT_COMPONENT_ROUNDED, T["primaria"], "Peças",
                               "Controlar estoque de peças", "pecas"),
                cartao_inicio(ft.Icons.BAR_CHART_ROUNDED, T["primaria"], "Desempenho",
                               "Visualizar estatísticas", "desempenho"),
                cartao_inicio(ft.Icons.SETTINGS_ROUNDED, T["primaria"], "Configurações",
                               "Configurar o sistema", "config"),
            ],
            wrap=True,
            spacing=20,
            run_spacing=20,
        )

        return ft.Column(
            [
                ft.Text("Bem-vindo!", size=30, weight=ft.FontWeight.BOLD, color=T["texto"]),
                ft.Text("Sistema de gerenciamento da assistência técnica.",
                        size=14, color=T["suave"]),
                ft.Container(height=20),
                cartoes,
            ],
            spacing=4,
            scroll=ft.ScrollMode.AUTO,
            expand=True,
        )

    return pagina_inicio()
