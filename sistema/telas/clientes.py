"""Tela Clientes: lista, cadastro e edição de clientes."""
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
    # PÁGINA: CLIENTES
    # ------------------------------------------------------------------
    def pagina_clientes():
        clientes = listar_clientes()

        def fechar_dialog(dialogo):
            # Mantém o AlertDialog no overlay e apenas fecha a janela.
            # Isso evita que o diálogo fique preso ou seja recriado em um
            # estado inconsistente entre as navegações do Flet.
            dialogo.open = False
            page.update()

        def abrir_form_cliente(cliente=None):
            editando = cliente is not None
            nome_f = campo("Nome do cliente")
            telefone_f = campo("Telefone")
            endereco_f = campo("Endereço")
            whatsapp_f = campo("WhatsApp")

            if cliente:
                nome_f.value = cliente["nome"] or ""
                telefone_f.value = cliente["telefone"] or ""
                endereco_f.value = cliente["endereco"] or ""
                whatsapp_f.value = cliente["whatsapp"] or ""
            mascara_telefone(telefone_f)
            mascara_telefone(whatsapp_f)

            def salvar_form(e):
                nome_cliente = (nome_f.value or "").strip()
                if not nome_cliente:
                    page.overlay.append(ft.SnackBar(
                        ft.Text("Informe ao menos o nome do cliente."),
                        bgcolor="#E5484D", open=True,
                    ))
                    page.update()
                    return
                if editando:
                    atualizar_cliente(cliente["id"], nome_cliente, formatar_telefone(telefone_f.value),
                                      endereco_f.value or "", formatar_telefone(whatsapp_f.value))
                else:
                    adicionar_cliente(nome_cliente, formatar_telefone(telefone_f.value),
                                      endereco_f.value or "", formatar_telefone(whatsapp_f.value))
                fechar_dialog(dialogo)
                navegar("clientes")

            dialogo = ft.AlertDialog(
                modal=True,
                title=ft.Text("Editar cliente" if editando else "Adicionar cliente"),
                content=ft.Column(
                    [nome_f, telefone_f, endereco_f, whatsapp_f],
                    tight=True, width=430, spacing=12,
                ),
                actions=[
                    ft.TextButton("Cancelar", on_click=lambda e: fechar_dialog(dialogo)),
                    ft.ElevatedButton("Salvar", bgcolor=T["primaria"], color="white", on_click=salvar_form),
                ],
                actions_alignment=ft.MainAxisAlignment.END,
            )
            page.overlay.append(dialogo)
            dialogo.open = True
            page.update()

        def confirmar_exclusao(cliente):
            def excluir(e):
                excluir_cliente(cliente["id"])
                fechar_dialog(dialogo)
                navegar("clientes")

            dialogo = ft.AlertDialog(
                modal=True,
                title=ft.Text("Excluir cliente"),
                content=ft.Text(
                    f"Deseja excluir {cliente['nome']}? Os aparelhos vinculados a este cliente também serão excluídos."
                ),
                actions=[
                    ft.TextButton("Cancelar", on_click=lambda e: fechar_dialog(dialogo)),
                    ft.ElevatedButton("Excluir", bgcolor="#E5484D", color="white", on_click=excluir),
                ],
            )
            page.overlay.append(dialogo)
            dialogo.open = True
            page.update()

        # --- Busca, lista e tela de detalhes do cliente ---
        # A página alterna entre a lista de clientes e a ficha de um cliente
        # (com os aparelhos e o histórico) trocando o conteúdo de `tela`.
        tela = ft.Column([], spacing=4, scroll=ft.ScrollMode.AUTO, expand=True)
        filtro = {"texto": ""}

        def formatar_data_historico(valor):
            try:
                return datetime.strptime(valor, "%Y-%m-%d %H:%M:%S").strftime("%d/%m/%Y %H:%M")
            except (TypeError, ValueError):
                return valor or "-"

        def selo_status(status):
            cor, rotulo, _desc, _icone = STATUS_INFO[normalizar_status(status)]
            return ft.Container(
                content=ft.Text(rotulo, size=12, color=cor, weight=ft.FontWeight.BOLD),
                bgcolor=ft.Colors.with_opacity(0.12, cor),
                border_radius=20,
                padding=ft.Padding.symmetric(vertical=5, horizontal=12),
            )

        def linha_cliente(c):
            return ft.Container(
                content=ft.Row(
                    [
                        ft.Container(
                            content=ft.Icon(ft.Icons.PERSON_ROUNDED, color="white", size=20),
                            bgcolor=T["primaria"], border_radius=30, padding=10,
                        ),
                        ft.Column(
                            [
                                ft.Text(c["nome"], size=15, weight=ft.FontWeight.BOLD, color=T["texto"]),
                                ft.Text(f"{c['telefone'] or '-'}  •  {c['whatsapp'] or 'sem whatsapp'}", size=12, color=T["suave"]),
                                ft.Text(c["endereco"] or "-", size=12, color=T["suave2"]),
                            ], spacing=2, expand=True,
                        ),
                        ft.Container(
                            content=ft.Text(f"{c['total_aparelhos']} aparelho(s)", size=12, color=T["primaria"], weight=ft.FontWeight.BOLD),
                            bgcolor="#E8F1FD", border_radius=20,
                            padding=ft.Padding.symmetric(vertical=6, horizontal=12),
                        ),
                        ft.IconButton(icon=ft.Icons.EDIT_OUTLINED, tooltip="Editar",
                                      on_click=lambda e, x=c: abrir_form_cliente(x)),
                        ft.IconButton(icon=ft.Icons.DELETE_OUTLINE_ROUNDED, icon_color="#E5484D", tooltip="Excluir",
                                      on_click=lambda e, x=c: confirmar_exclusao(x)),
                        ft.Icon(ft.Icons.CHEVRON_RIGHT_ROUNDED, color=T["suave2"]),
                    ], spacing=10, vertical_alignment=ft.CrossAxisAlignment.CENTER,
                ),
                bgcolor=T["superficie"], border_radius=10, padding=16, shadow=sombra_cartao,
                ink=True,
                data=c["id"],
                tooltip="Ver aparelhos e histórico",
                on_click=lambda e, x=c: mostrar_cliente(x),
            )

        lista_col = ft.Column([], spacing=12)
        texto_resultado = ft.Text("", size=12, color=T["suave"])

        def atualizar_lista(e=None):
            if e is not None:
                filtro["texto"] = e.control.value or ""
            termo = normalizar_busca(filtro["texto"])
            palavras = termo.split()
            visiveis = [
                c for c in clientes
                if all(
                    p in normalizar_busca(f"{c['nome']} {c['telefone'] or ''} {c['whatsapp'] or ''}")
                    for p in palavras
                )
            ]
            lista_col.controls = [linha_cliente(c) for c in visiveis]
            texto_resultado.value = (
                f"{len(visiveis)} cliente(s) encontrado(s)." if palavras else ""
            )
            if e is not None:
                page.update()

        def mostrar_lista(e=None):
            if not clientes:
                corpo = ft.Container(
                    content=ft.Column(
                        [
                            ft.Icon(ft.Icons.PEOPLE_OUTLINE_ROUNDED, size=48, color=T["apagado"]),
                            ft.Text("Nenhum cliente cadastrado ainda.", color=T["suave2"]),
                            ft.Text("Use o botão acima para adicionar um cliente.", size=12, color=T["apagado"]),
                        ],
                        horizontal_alignment=ft.CrossAxisAlignment.CENTER,
                        alignment=ft.MainAxisAlignment.CENTER,
                        spacing=6,
                    ),
                    alignment=ft.Alignment.CENTER,
                    bgcolor=T["superficie"], border_radius=12,
                    border=ft.Border.all(1, T["borda"]), padding=60,
                )
            else:
                atualizar_lista()
                corpo = ft.Column(
                    [
                        ft.TextField(
                            value=filtro["texto"],
                            hint_text="Buscar cliente por nome, telefone ou WhatsApp",
                            prefix_icon=ft.Icons.SEARCH_ROUNDED,
                            border_radius=10, filled=True, bgcolor=T["superficie"],
                            border_color=T["borda"], focused_border_color=T["primaria"],
                            on_change=atualizar_lista,
                        ),
                        texto_resultado,
                        lista_col,
                    ],
                    spacing=10,
                )

            tela.controls = [
                ft.Row(
                    [
                        ft.Column([
                            ft.Text("Clientes", size=30, weight=ft.FontWeight.BOLD, color=T["texto"]),
                            ft.Text(f"{len(clientes)} cliente(s) cadastrado(s). Clique em um cliente para ver os aparelhos.", size=14, color=T["suave"]),
                        ], spacing=2, expand=True),
                        ft.ElevatedButton("Adicionar cliente", icon=ft.Icons.PERSON_ADD_ROUNDED,
                                          bgcolor=T["primaria"], color="white", on_click=lambda e: abrir_form_cliente()),
                    ], vertical_alignment=ft.CrossAxisAlignment.CENTER,
                ),
                ft.Container(height=16),
                corpo,
            ]
            if e is not None:
                page.update()

        def info_aparelho(rotulo, valor):
            return ft.Column(
                [
                    ft.Text(rotulo.upper(), size=10, weight=ft.FontWeight.BOLD, color=T["suave2"]),
                    ft.Text(valor or "-", size=13, color=T["texto"], selectable=True),
                ],
                spacing=2, expand=True,
            )

        def linha_tempo(aparelho, mudancas):
            itens = [(aparelho["data_entrada"] or "-", "Entrada do aparelho na assistência", T["primaria"])]
            for m in mudancas:
                novo = STATUS_INFO[normalizar_status(m["status_novo"])]
                texto = texto_mudanca_status(m["status_anterior"], m["status_novo"], STATUS_INFO)
                itens.append((formatar_data_historico(m["data"]), texto, novo[0]))
            if not mudancas:
                atual = STATUS_INFO[normalizar_status(aparelho["status"])]
                itens.append(("Atual", f"Status: {atual[1]}", atual[0]))

            linhas = [
                ft.Row(
                    [
                        ft.Container(width=10, height=10, bgcolor=cor, border_radius=5),
                        ft.Text(data, size=12, color=T["suave"], width=120),
                        ft.Text(texto, size=13, color=T["texto"], expand=True),
                    ],
                    spacing=10,
                    vertical_alignment=ft.CrossAxisAlignment.CENTER,
                )
                for data, texto, cor in itens
            ]
            if not mudancas:
                linhas.append(ft.Text(
                    "As mudanças de status desta OS passam a ser registradas a partir de agora.",
                    size=11, color=T["suave2"], italic=True,
                ))
            return ft.Column(linhas, spacing=8)

        def cartao_aparelho(a, mudancas, aberto):
            aparelho_nome = " ".join(p for p in (a["marca"], a["modelo"]) if p) or "Aparelho sem modelo"
            situacao = []
            if a["autorizado"]:
                situacao.append("Serviço autorizado")
            if a["orcamento"]:
                situacao.append("Orçamento")
            valor = f"R$ {a['valor']}" if a["valor"] else ""
            return ft.Container(
                content=ft.ExpansionTile(
                    leading=ft.Icon(ft.Icons.PHONE_ANDROID_ROUNDED, color=T["primaria"]),
                    title=ft.Text(f"{formatar_os(a['id'])}  •  {aparelho_nome}", size=15,
                                  weight=ft.FontWeight.BOLD, color=T["texto"]),
                    subtitle=ft.Text(
                        f"Entrada: {a['data_entrada'] or '-'}"
                        + (f"  •  {entrega[1]}" if (entrega := entrega_do_aparelho(a)) else ""),
                        size=12, color=T["suave"],
                    ),
                    trailing=selo_status(a["status"]),
                    expanded=aberto,
                    shape=ft.RoundedRectangleBorder(radius=10),
                    collapsed_shape=ft.RoundedRectangleBorder(radius=10),
                    controls_padding=ft.Padding.only(left=20, right=20, bottom=16),
                    expanded_cross_axis_alignment=ft.CrossAxisAlignment.START,
                    controls=[
                        ft.Divider(height=1, color=T["borda"]),
                        ft.Row([
                            info_aparelho("Defeito relatado", a["defeitos"]),
                            info_aparelho("Acessórios", a["acessorios"]),
                        ], spacing=16, vertical_alignment=ft.CrossAxisAlignment.START),
                        ft.Row([
                            info_aparelho("Serviço", a["servico"]),
                            info_aparelho("Valor", valor),
                            info_aparelho("Situação", ", ".join(situacao)),
                        ], spacing=16, vertical_alignment=ft.CrossAxisAlignment.START),
                        ft.Row([
                            info_aparelho("Relatório técnico", a["relatorio"]),
                            info_aparelho("Observações", a["observacoes"]),
                        ], spacing=16, vertical_alignment=ft.CrossAxisAlignment.START),
                        ft.Container(height=4),
                        ft.Row([
                            ft.Icon(ft.Icons.HISTORY_ROUNDED, size=18, color=T["suave"]),
                            ft.Text("Histórico", size=14, weight=ft.FontWeight.BOLD, color=T["texto2"]),
                        ], spacing=6),
                        linha_tempo(a, mudancas),
                    ],
                ),
                bgcolor=T["superficie"], border_radius=10, shadow=sombra_cartao,
            )

        def mostrar_cliente(c):
            aparelhos = listar_aparelhos_do_cliente(c["id"])
            historico = listar_historico_status([a["id"] for a in aparelhos])
            status_atuais = [normalizar_status(a["status"]) for a in aparelhos]
            concluidos = sum(1 for s in status_atuais if s in CONCLUDED_STATUSES)

            def resumo(titulo, valor, cor):
                return ft.Container(
                    content=ft.Column([
                        ft.Text(str(valor), size=22, weight=ft.FontWeight.BOLD, color=cor),
                        ft.Text(titulo, size=12, color=T["suave"]),
                    ], spacing=0, horizontal_alignment=ft.CrossAxisAlignment.CENTER),
                    bgcolor=ft.Colors.with_opacity(0.08, cor), border_radius=10,
                    padding=ft.Padding.symmetric(vertical=10, horizontal=18),
                )

            cabecalho = ft.Container(
                content=ft.Row(
                    [
                        ft.Container(
                            content=ft.Icon(ft.Icons.PERSON_ROUNDED, color="white", size=30),
                            bgcolor=T["primaria"], border_radius=40, padding=14,
                        ),
                        ft.Column(
                            [
                                ft.Text(c["nome"], size=22, weight=ft.FontWeight.BOLD, color=T["texto"]),
                                ft.Text(f"Telefone: {c['telefone'] or '-'}   •   WhatsApp: {c['whatsapp'] or '-'}", size=13, color=T["suave"]),
                                ft.Text(f"Endereço: {c['endereco'] or '-'}", size=13, color=T["suave"]),
                            ], spacing=3, expand=True,
                        ),
                        resumo("Aparelhos", len(aparelhos), T["primaria"]),
                        resumo("Em andamento", len(aparelhos) - concluidos, "#F39A16"),
                        resumo("Prontos/entregues", concluidos, "#17B96B"),
                        ft.IconButton(icon=ft.Icons.EDIT_OUTLINED, tooltip="Editar cliente",
                                      on_click=lambda e: abrir_form_cliente(c)),
                    ],
                    spacing=12, vertical_alignment=ft.CrossAxisAlignment.CENTER,
                ),
                bgcolor=T["superficie"], border_radius=12, padding=20, shadow=sombra_cartao,
            )

            if aparelhos:
                cartoes = [
                    cartao_aparelho(a, historico.get(a["id"], []), aberto=(i == 0))
                    for i, a in enumerate(aparelhos)
                ]
            else:
                cartoes = [ft.Container(
                    content=ft.Text("Nenhum aparelho registrado para este cliente.", color=T["suave2"]),
                    bgcolor=T["superficie"], border_radius=10, padding=30,
                    alignment=ft.Alignment.CENTER,
                )]

            tela.controls = [
                ft.Row([
                    ft.TextButton("Voltar para clientes", icon=ft.Icons.ARROW_BACK_ROUNDED,
                                  on_click=mostrar_lista),
                ]),
                cabecalho,
                ft.Container(height=10),
                ft.Text("Aparelhos e histórico", size=18, weight=ft.FontWeight.BOLD, color=T["texto2"]),
                ft.Text("Mais recentes primeiro. Clique em um aparelho para abrir ou fechar os detalhes.",
                        size=12, color=T["suave"]),
                ft.Container(height=4),
                *cartoes,
            ]
            tela.spacing = 10
            page.update()

        mostrar_lista()
        return tela

    return pagina_clientes()
