"""Tela Desempenho: números e gráficos da loja."""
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
    sombra_cartao = app.sombra_cartao
    titulo_secao = app.titulo_secao

    # ------------------------------------------------------------------
    # PÁGINA: DESEMPENHO
    # ------------------------------------------------------------------
    def cartao_stat(icone, titulo, valor, com_fundo=False):
        if com_fundo:
            icone_widget = ft.Container(
                content=ft.Icon(icone, size=18, color="white"),
                bgcolor=T["primaria"],
                border_radius=30,
                padding=6,
            )
        else:
            icone_widget = ft.Icon(icone, size=26, color=T["primaria"])

        return ft.Container(
            content=ft.Column(
                [
                    icone_widget,
                    ft.Container(height=14),
                    ft.Text(titulo, size=13, color=T["texto3"]),
                    ft.Text(str(valor), size=26, weight=ft.FontWeight.BOLD, color=T["texto"]),
                ],
                spacing=4,
                horizontal_alignment=ft.CrossAxisAlignment.START,
            ),
            width=280,
            bgcolor=T["superficie"],
            border_radius=10,
            padding=20,
            shadow=sombra_cartao,
        )


    def pagina_desempenho():
        stats = obter_estatisticas()
        recebidos = stats["recebidos"]
        em_manutencao = stats["em_manutencao"]
        concluidos = stats["concluidos"]
        clientes = stats["clientes"]
        por_status = stats["por_status"]

        cartoes_stat = ft.Row(
            [
                cartao_stat(ft.Icons.PHONE_ANDROID_ROUNDED, "Aparelhos recebidos", recebidos),
                cartao_stat(ft.Icons.BUILD_ROUNDED, "Em manutenção", em_manutencao),
                cartao_stat(ft.Icons.CHECK_CIRCLE_ROUNDED, "Reparos concluídos", concluidos, com_fundo=True),
                cartao_stat(ft.Icons.PEOPLE_ROUNDED, "Clientes", clientes),
            ],
            wrap=True,
            spacing=20,
            run_spacing=20,
        )

        # Os dois gráficos mostram a mesma distribuição exclusiva por status.
        status_grafico = [st for st in STATUS_ORDER if categoria_ativa(st) or por_status.get(st)]
        maior_valor = max(*por_status.values(), 1)
        grupos_status = [
            fc.BarChartGroup(
                x=indice,
                rods=[fc.BarChartRod(to_y=por_status[status], width=24, color=STATUS_INFO[status][0],
                                     border_radius=6, tooltip=STATUS_INFO[status][1])],
            )
            for indice, status in enumerate(status_grafico)
        ]

        grafico_barras = fc.BarChart(
            groups=grupos_status,
            border=ft.Border.all(0, "transparent"),
            left_axis=fc.ChartAxis(label_size=32, show_labels=True),
            bottom_axis=fc.ChartAxis(
                label_size=32,
                labels=[fc.ChartAxisLabel(value=i, label=ft.Text(STATUS_INFO[s][1], size=9, color=T["suave"]))
                        for i, s in enumerate(status_grafico)],
            ),
            horizontal_grid_lines=fc.ChartGridLines(color=T["borda"], width=1),
            max_y=maior_valor + max(1, round(maior_valor * 0.2)),
            interactive=True,
            height=260,
        )

        # --- Gráfico de pizza: distribuição dos status ---
        total_pizza = recebidos
        if total_pizza == 0:
            secoes_pizza = [fc.PieChartSection(value=1, color=T["borda"], title="")]
        else:
            secoes_pizza = [
                fc.PieChartSection(value=por_status[status], color=STATUS_INFO[status][0], title=str(por_status[status]),
                                    title_style=ft.TextStyle(size=10, color="white", weight=ft.FontWeight.BOLD))
                for status in status_grafico if por_status[status]
            ]

        grafico_pizza = fc.PieChart(
            sections=secoes_pizza,
            sections_space=2,
            center_space_radius=40,
            height=260,
        )

        bloco_graficos = ft.Row(
            [
                ft.Container(
                    content=ft.Column(
                        [titulo_secao("Distribuição por status"), grafico_barras],
                        spacing=14,
                    ),
                    bgcolor=T["superficie"],
                    border_radius=10,
                    padding=20,
                    shadow=sombra_cartao,
                    expand=1,
                ),
                ft.Container(
                    content=ft.Column(
                        [titulo_secao("Distribuição por status"), grafico_pizza],
                        spacing=14,
                    ),
                    bgcolor=T["superficie"],
                    border_radius=10,
                    padding=20,
                    shadow=sombra_cartao,
                    expand=1,
                ),
            ],
            spacing=20,
            vertical_alignment=ft.CrossAxisAlignment.START,
        )

        return ft.Column(
            [
                ft.Text("Desempenho", size=30, weight=ft.FontWeight.BOLD, color=T["texto"]),
                ft.Text("Indicadores da assistência técnica.", size=14, color=T["suave"]),
                ft.Container(height=20),
                cartoes_stat,
                ft.Container(height=24),
                bloco_graficos,
            ],
            spacing=4,
            scroll=ft.ScrollMode.AUTO,
            expand=True,
        )

    return pagina_desempenho()
