"""Tela Peças: estoque de peças."""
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
    campo = app.campo
    navegar = app.navegar
    page = app.page
    sombra_cartao = app.sombra_cartao

    # ------------------------------------------------------------------
    # PÁGINA: PEÇAS
    # ------------------------------------------------------------------
    def pagina_pecas():
        def fechar_dialog(dialogo):
            # Mantém o AlertDialog no overlay e apenas fecha a janela.
            # Isso evita que o diálogo fique preso ou seja recriado em um
            # estado inconsistente entre as navegações do Flet.
            dialogo.open = False
            page.update()

        def abrir_form_peca(peca=None):
            editando = peca is not None
            nome_f = campo("Nome da peça")
            qtd_f = campo("Quantidade")
            preco_f = campo("Preço (R$)")
            if peca:
                nome_f.value = peca["nome"] or ""
                qtd_f.value = str(peca["quantidade"] or 0)
                preco_f.value = str(peca["preco"] or 0).replace(".", ",")

            def salvar_form(e):
                nome_peca = (nome_f.value or "").strip()
                if not nome_peca:
                    page.overlay.append(ft.SnackBar(ft.Text("Informe o nome da peça."), bgcolor="#E5484D", open=True))
                    page.update()
                    return
                try:
                    qtd = int(qtd_f.value) if qtd_f.value else 0
                except ValueError:
                    qtd = 0
                try:
                    preco = float((preco_f.value or "0").replace(",", "."))
                except ValueError:
                    preco = 0.0
                if editando:
                    atualizar_peca(peca["id"], nome_peca, qtd, preco)
                else:
                    adicionar_peca(nome_peca, qtd, preco)
                fechar_dialog(dialogo)
                navegar("pecas")

            dialogo = ft.AlertDialog(
                modal=True,
                title=ft.Text("Editar peça" if editando else "Adicionar peça"),
                content=ft.Column([nome_f, qtd_f, preco_f], tight=True, width=400, spacing=12),
                actions=[
                    ft.TextButton("Cancelar", on_click=lambda e: fechar_dialog(dialogo)),
                    ft.ElevatedButton("Salvar", bgcolor=T["primaria"], color="white", on_click=salvar_form),
                ], actions_alignment=ft.MainAxisAlignment.END,
            )
            page.overlay.append(dialogo); dialogo.open = True; page.update()

        def confirmar_exclusao(peca):
            def excluir(e):
                excluir_peca(peca["id"])
                fechar_dialog(dialogo)
                navegar("pecas")
            dialogo = ft.AlertDialog(
                modal=True, title=ft.Text("Excluir peça"),
                content=ft.Text(f"Deseja excluir a peça '{peca['nome']}'?"),
                actions=[
                    ft.TextButton("Cancelar", on_click=lambda e: fechar_dialog(dialogo)),
                    ft.ElevatedButton("Excluir", bgcolor="#E5484D", color="white", on_click=excluir),
                ],
            )
            page.overlay.append(dialogo); dialogo.open = True; page.update()

        pecas = listar_pecas()
        if not pecas:
            lista = ft.Container(
                content=ft.Column([
                    ft.Icon(ft.Icons.SETTINGS_INPUT_COMPONENT_ROUNDED, size=48, color=T["apagado"]),
                    ft.Text("Nenhuma peça cadastrada ainda.", color=T["suave2"]),
                    ft.Text("Use o botão acima para adicionar uma peça.", size=12, color=T["apagado"]),
                ], horizontal_alignment=ft.CrossAxisAlignment.CENTER, alignment=ft.MainAxisAlignment.CENTER, spacing=6),
                alignment=ft.Alignment.CENTER, bgcolor=T["superficie"], border_radius=12,
                border=ft.Border.all(1, T["borda"]), padding=60,
            )
        else:
            linhas = []
            for p in pecas:
                linhas.append(ft.Container(
                    content=ft.Row([
                        ft.Column([
                            ft.Text(p["nome"], size=14, weight=ft.FontWeight.BOLD, color=T["texto"]),
                            ft.Text(f"Qtd: {p['quantidade']}  •  R$ {p['preco']:.2f}", size=12, color=T["suave"]),
                        ], spacing=2, expand=True),
                        ft.IconButton(icon=ft.Icons.EDIT_OUTLINED, tooltip="Editar",
                                      on_click=lambda e, x=p: abrir_form_peca(x)),
                        ft.IconButton(icon=ft.Icons.DELETE_OUTLINE_ROUNDED, icon_color="#E5484D", tooltip="Excluir",
                                      on_click=lambda e, x=p: confirmar_exclusao(x)),
                    ], vertical_alignment=ft.CrossAxisAlignment.CENTER),
                    bgcolor=T["superficie"], border_radius=10, padding=14, shadow=sombra_cartao,
                ))
            lista = ft.Column(linhas, spacing=10)

        return ft.Column([
            ft.Row([
                ft.Column([
                    ft.Text("Peças", size=30, weight=ft.FontWeight.BOLD, color=T["texto"]),
                    ft.Text(f"{len(pecas)} peça(s) no estoque.", size=14, color=T["suave"]),
                ], spacing=2, expand=True),
                ft.ElevatedButton("Adicionar peça", icon=ft.Icons.ADD_CIRCLE_OUTLINE_ROUNDED,
                                  bgcolor=T["primaria"], color="white", on_click=lambda e: abrir_form_peca()),
            ], vertical_alignment=ft.CrossAxisAlignment.CENTER),
            ft.Container(height=16), lista,
        ], spacing=4, scroll=ft.ScrollMode.AUTO, expand=True)

    return pagina_pecas()
