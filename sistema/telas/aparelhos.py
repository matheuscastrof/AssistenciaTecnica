"""Tela Aparelhos: quadro por categoria, lista, janela do aparelho e orçamento."""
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
    # PÁGINA: APARELHOS
    # ------------------------------------------------------------------
    def pagina_aparelhos():
        aparelhos = list(listar_aparelhos())

        status_info = {
            status: (cor, titulo, descricao, getattr(ft.Icons, icone))
            for status, (cor, titulo, descricao, icone) in STATUS_INFO.items()
        }
        status_alias = {"concluido": "pronto"}

        def status_real(a):
            return status_alias.get(a["status"], a["status"] or "em_orcamento")

        def atualizar_status(aparelho_id, novo_status):
            mudar_status_aparelho(aparelho_id, novo_status)

        def fechar_dialog(dialogo):
            dialogo.open = False
            page.update()

        def abrir_form_aparelho(aparelho=None):
            editando = aparelho is not None
            clientes_atual = listar_clientes()

            if not clientes_atual:
                page.overlay.append(
                    ft.SnackBar(
                        ft.Text("Cadastre um cliente antes de adicionar um aparelho."),
                        bgcolor="#E5484D",
                        open=True,
                    )
                )
                page.update()
                return

            cliente_options = [
                ft.dropdown.Option(str(c["id"]), c["nome"])
                for c in clientes_atual
            ]

            cliente_f = ft.Dropdown(
                label="Cliente",
                options=cliente_options,
                expand=True,
            )
            marca_f = campo("Marca do dispositivo")
            modelo_f = campo("Modelo do dispositivo")
            senha_f = campo("Senha", password=True)
            acessorios_f = campo("Acessórios")
            defeitos_f = campo("Defeito relatado")
            servico_f = campo("Serviço realizado")
            autorizado_f = ft.Checkbox(label="Serviço Autorizado", value=False)
            valor_f = campo("Valor do serviço (R$)")
            orcamento_f = ft.Checkbox(label="Orçamento", value=False)

            status_options = [
                ft.dropdown.Option(st, STATUS_INFO[st][1]) for st in categorias_ativas()
            ]

            status_f = ft.Dropdown(
                label="Status do aparelho",
                options=status_options,
                expand=True,
            )

            relatorio_f = campo(
                "Relatório Técnico", multiline=True, min_lines=3, max_lines=5
            )
            observacoes_f = campo(
                "Observações", multiline=True, min_lines=3, max_lines=5
            )

            if aparelho:
                cliente_f.value = (
                    str(aparelho["cliente_id"])
                    if aparelho["cliente_id"]
                    else None
                )
                marca_f.value = aparelho["marca"] or ""
                modelo_f.value = aparelho["modelo"] or ""
                try:
                    senha_f.value = senha_para_edicao(aparelho["senha"])
                except ValueError as erro:
                    senha_f.value = ""
                    page.overlay.append(ft.SnackBar(ft.Text(str(erro)), bgcolor="#E5484D", open=True))
                acessorios_f.value = aparelho["acessorios"] or ""
                defeitos_f.value = aparelho["defeitos"] or ""
                servico_f.value = aparelho["servico"] or ""
                autorizado_f.value = bool(aparelho["autorizado"])
                valor_f.value = aparelho["valor"] or ""
                orcamento_f.value = bool(aparelho["orcamento"])
                status_f.value = status_real(aparelho)
                relatorio_f.value = aparelho["relatorio"] or ""
                observacoes_f.value = aparelho["observacoes"] or ""
            else:
                status_f.value = "em_orcamento"

            def salvar_form(e):
                if not cliente_f.value:
                    page.overlay.append(
                        ft.SnackBar(
                            ft.Text("Selecione um cliente."),
                            bgcolor="#E5484D",
                            open=True,
                        )
                    )
                    page.update()
                    return

                dados = {
                    "cliente_id": int(cliente_f.value),
                    "marca": marca_f.value or "",
                    "modelo": modelo_f.value or "",
                    "senha": senha_f.value or "",
                    "acessorios": acessorios_f.value or "",
                    "defeitos": defeitos_f.value or "",
                    "servico": servico_f.value or "",
                    "autorizado": autorizado_f.value,
                    "valor": valor_f.value or "",
                    "orcamento": orcamento_f.value,
                    "relatorio": relatorio_f.value or "",
                    "observacoes": observacoes_f.value or "",
                }

                # Regras automáticas de status:
                # Orçamento marcado -> Em Orçamento
                # Serviço autorizado marcado -> Aguardando Peça
                # Se nenhum dos dois estiver marcado, mantém o status escolhido.
                if autorizado_f.value:
                    status_automatico = "aguardando_peca"
                elif orcamento_f.value:
                    status_automatico = "em_orcamento"
                else:
                    status_automatico = status_f.value or "em_orcamento"

                if editando:
                    # Ao editar, NÃO recalcula o status pelos checkboxes.
                    # Mantém a categoria em que o aparelho já estava.
                    # O usuário só muda de categoria pelo campo Status do aparelho.
                    status_edicao = status_f.value or status_real(aparelho)
                    atualizar_aparelho(aparelho["id"], dados)
                    atualizar_status(aparelho["id"], status_edicao)
                else:
                    # Na criação continuam valendo as regras automáticas.
                    dados["status"] = status_automatico
                    adicionar_aparelho(dados)

                fechar_dialog(dialogo)
                navegar("aparelhos")

            dialogo = ft.AlertDialog(
                modal=True,
                title=ft.Row(
                    [
                        ft.Text(
                            "Editar aparelho" if editando else "Adicionar aparelho",
                            size=20,
                            weight=ft.FontWeight.BOLD,
                        ),
                        ft.Container(expand=True),
                        ft.Text(
                            formatar_os(aparelho["id"]) if editando else formatar_os(proximo_numero_os()),
                            size=18,
                            weight=ft.FontWeight.BOLD,
                            color=T["primaria"],
                        ),
                    ],
                ),
                content=ft.Column(
                    [
                        cliente_f,
                        ft.Row([marca_f, modelo_f], spacing=10),
                        ft.Row([senha_f, acessorios_f], spacing=10),
                        defeitos_f,
                        ft.Row(
                            [autorizado_f, orcamento_f],
                            spacing=15,
                        ),
                        status_f,
                        valor_f,
                        ft.Row(
                            [relatorio_f, observacoes_f],
                            spacing=10,
                        ),
                    ],
                    tight=True,
                    width=650,
                    scroll=ft.ScrollMode.AUTO,
                ),
                actions=[
                    ft.TextButton(
                        "Cancelar",
                        on_click=lambda e: fechar_dialog(dialogo),
                    ),
                    ft.ElevatedButton(
                        "Salvar",
                        bgcolor=T["primaria"],
                        color="white",
                        on_click=salvar_form,
                    ),
                ],
                actions_alignment=ft.MainAxisAlignment.END,
            )

            page.overlay.append(dialogo)
            dialogo.open = True
            page.update()

        def confirmar_exclusao(aparelho):
            def excluir(e):
                excluir_aparelho(aparelho["id"])
                fechar_dialog(dialogo)
                navegar("aparelhos")

            dialogo = ft.AlertDialog(
                modal=True,
                title=ft.Text("Excluir aparelho"),
                content=ft.Text(
                    "Deseja realmente excluir este aparelho?"
                ),
                actions=[
                    ft.TextButton(
                        "Cancelar",
                        on_click=lambda e: fechar_dialog(dialogo),
                    ),
                    ft.ElevatedButton(
                        "Excluir",
                        bgcolor="#E5484D",
                        color="white",
                        on_click=excluir,
                    ),
                ],
            )

            page.overlay.append(dialogo)
            dialogo.open = True
            page.update()

        def corresponde(a, termo):
            if not termo:
                return True

            partes = [
                a["cliente_nome"],
                a["cliente_telefone"],
                a["marca"],
                a["modelo"],
                a["acessorios"],
                a["defeitos"],
                a["servico"],
                a["valor"],
                a["relatorio"],
                a["observacoes"],
                a["data_entrada"],
                status_info.get(
                    status_real(a),
                    ("", status_real(a), "", None),
                )[1],
            ]

            texto = " ".join(str(x or "") for x in partes)
            ids = {x["id"] for x in aparelhos}
            return aparelho_corresponde(a["id"], texto, termo, ids)

        def montar_linha_aparelho(a, status_atual):
            cor, titulo, _, _ = status_info[status_atual]

            acoes = [
                ft.TextButton(
                    "Ver detalhes",
                    icon=ft.Icons.VISIBILITY_OUTLINED,
                    on_click=lambda e, x=a: abrir_painel(x),
                ),
                ft.TextButton(
                    "Editar",
                    icon=ft.Icons.EDIT_OUTLINED,
                    on_click=lambda e, x=a: abrir_painel(x, True),
                ),
                ft.TextButton(
                    "Excluir",
                    icon=ft.Icons.DELETE_OUTLINE_ROUNDED,
                    on_click=lambda e, x=a: confirmar_exclusao(x),
                ),
            ]

            if status_atual == "pronto":
                acoes.insert(
                    0,
                    ft.ElevatedButton(
                        "Marcar como Entregue",
                        icon=ft.Icons.LOCAL_SHIPPING_ROUNDED,
                        bgcolor="#7A5AF8",
                        color="white",
                        on_click=lambda e, x=a: mover_aparelho(x["id"], "entregue"),
                    ),
                )

            outros_status = [
                (st, info[1])
                for st, info in status_info.items()
                if st != status_atual and categoria_ativa(st)
            ]

            acoes.append(
                ft.PopupMenuButton(
                    icon=ft.Icons.MORE_VERT,
                    tooltip="Alterar status",
                    items=[
                        ft.PopupMenuItem(
                            content=ft.Text(rotulo),
                            on_click=lambda e, x=a, st=st: mover_aparelho(x["id"], st),
                        )
                        for st, rotulo in outros_status
                    ],
                )
            )

            return ft.Container(
                content=ft.Column(
                    [
                        ft.Row(
                            [
                                ft.Column(
                                    [
                                        ft.Text(
                                            f"{a['marca'] or '-'} {a['modelo'] or ''}".strip(),
                                            size=17,
                                            weight=ft.FontWeight.BOLD,
                                            color=T["texto"],
                                        ),
                                        *([ft.Row([selo_entrega(a, 12)])] if entrega_do_aparelho(a) else []),
                                        ft.Text(
                                            f"Cliente: {a['cliente_nome'] or '-'}",
                                            size=12,
                                            color=T["suave"],
                                        ),
                                        ft.Text(
                                            f"Telefone: {a['cliente_telefone'] or '-'}",
                                            size=12,
                                            color=T["suave"],
                                        ),
                                        ft.Text(
                                            f"Defeito: {a['defeitos'] or '-'}",
                                            size=13,
                                            color=T["texto3"],
                                        ),
                                        ft.Text(
                                            f"Serviço: {a['servico'] or '-'}",
                                            size=13,
                                            color=T["texto3"],
                                        ),
                                        ft.Text(
                                            f"Valor: R$ {a['valor'] or '0,00'}",
                                            size=13,
                                            color=T["primaria"],
                                            weight=ft.FontWeight.BOLD,
                                        ),
                                        ft.Text(
                                            f"Entrada: {a['data_entrada'] or '-'}",
                                            size=11,
                                            color=T["suave2"],
                                        ),
                                    ],
                                    spacing=3,
                                    expand=True,
                                ),
                                ft.Column(
                                    [
                                        ft.Text(
                                            f"OS: {int(a['id']):04d}",
                                            size=14,
                                            weight=ft.FontWeight.BOLD,
                                            color=T["primaria"],
                                        ),
                                        ft.Container(
                                            content=ft.Text(
                                                titulo,
                                                size=12,
                                                color="white",
                                                weight=ft.FontWeight.BOLD,
                                            ),
                                            bgcolor=cor,
                                            border_radius=20,
                                            padding=ft.Padding.symmetric(
                                                vertical=6,
                                                horizontal=12,
                                            ),
                                        ),
                                    ],
                                    horizontal_alignment=ft.CrossAxisAlignment.END,
                                    spacing=6,
                                ),
                            ],
                            vertical_alignment=ft.CrossAxisAlignment.START,
                        ),
                        ft.Row(
                            acoes,
                            alignment=ft.MainAxisAlignment.END,
                            wrap=True,
                        ),
                    ],
                    spacing=8,
                ),
                bgcolor=T["superficie"],
                border_radius=10,
                padding=16,
                shadow=sombra_cartao,
                on_click=lambda e, x=a: abrir_painel(x),
                ink=True,
                tooltip="Clique para ver todas as informações e o histórico",
            )

        # --------------------------------------------------------------
        # Quadro kanban: uma coluna por status. Os cartões podem ser
        # arrastados com o mouse de uma coluna para outra.
        # --------------------------------------------------------------
        LIMITE_PREVIA = 4  # cartões mostrados por coluna (os mais recentes)
        GRUPO_ARRASTE = "aparelho"
        termo_busca = {"texto": ""}
        arrastando = {"id": None}
        categoria_atual = None

        # Duas linhas de colunas (4 em cima, 3 embaixo). Em cada linha as
        # colunas dividem a largura disponível (expand=1 em cada uma).
        quadro = ft.Column([], spacing=12)
        COLUNAS_POR_LINHA = 4

        def distribuir_colunas(colunas):
            return [
                ft.Row(
                    colunas[i:i + COLUNAS_POR_LINHA],
                    spacing=12,
                    vertical_alignment=ft.CrossAxisAlignment.START,
                )
                for i in range(0, len(colunas), COLUNAS_POR_LINHA)
            ]

        atualizar_categoria_aberta = {"fn": None}

        def recarregar_aparelhos():
            aparelhos.clear()
            aparelhos.extend(listar_aparelhos())

        def mover_aparelho(aparelho_id, novo_status):
            aparelho = next((a for a in aparelhos if a["id"] == aparelho_id), None)
            if aparelho is None or status_real(aparelho) == novo_status:
                montar_quadro()
                return
            atualizar_status(aparelho_id, novo_status)
            recarregar_aparelhos()
            page.overlay.append(ft.SnackBar(
                ft.Text(f"{formatar_os(aparelho_id)} movida para {status_info[novo_status][1]}."),
                bgcolor="#22A559",
                open=True,
            ))
            montar_quadro()

        def menu_cartao(a, status_atual):
            itens = [
                ft.PopupMenuItem(
                    content=ft.Text(f"Mover para {info[1]}"),
                    on_click=lambda e, x=a, st=st: mover_aparelho(x["id"], st),
                )
                for st, info in status_info.items()
                if st != status_atual and categoria_ativa(st)
            ]
            itens += [
                ft.PopupMenuItem(
                    content=ft.Text("Editar"),
                    on_click=lambda e, x=a: abrir_painel(x, True),
                ),
                ft.PopupMenuItem(
                    content=ft.Text("Excluir", color="#E5484D"),
                    on_click=lambda e, x=a: confirmar_exclusao(x),
                ),
            ]
            return ft.PopupMenuButton(
                icon=ft.Icons.MORE_HORIZ_ROUNDED,
                icon_size=16,
                tooltip="Opções",
                items=itens,
                padding=0,
                width=24,
                height=16,
            )

        def selo_entrega(a, tamanho=10):
            entrega = entrega_do_aparelho(a)
            if not entrega:
                return None
            curto, longo, cor_e = entrega
            return ft.Container(
                content=ft.Text(curto, size=tamanho, color=cor_e, weight=ft.FontWeight.BOLD),
                bgcolor=ft.Colors.with_opacity(0.14, cor_e),
                border_radius=10,
                padding=ft.Padding.symmetric(horizontal=6, vertical=1),
                tooltip=longo,
            )

        def conteudo_cartao(a, status_atual, com_menu=True):
            cor = status_info[status_atual][0]
            aparelho_nome = f"{a['marca'] or ''} {a['modelo'] or ''}".strip() or "Aparelho"
            data_curta = (a["data_entrada"] or "-").split(" ")[0]
            topo = [
                ft.Text(f"{formatar_os(a['id'])} • {data_curta}", size=11, weight=ft.FontWeight.W_600,
                        color=cor, expand=True, max_lines=1, overflow=ft.TextOverflow.ELLIPSIS),
            ]
            if com_menu:
                topo.append(menu_cartao(a, status_atual))
            return ft.Column(
                [
                    ft.Row(topo, vertical_alignment=ft.CrossAxisAlignment.CENTER, height=16, spacing=0),
                    ft.Row(
                        [
                            ft.Text(aparelho_nome, size=13, weight=ft.FontWeight.BOLD, color=T["texto"],
                                    max_lines=1, overflow=ft.TextOverflow.ELLIPSIS, expand=True),
                            *([selo] if (selo := selo_entrega(a)) else []),
                        ],
                        spacing=4,
                        vertical_alignment=ft.CrossAxisAlignment.CENTER,
                    ),
                    ft.Text(a["cliente_nome"] or "-", size=11, color=T["suave2"],
                            max_lines=1, overflow=ft.TextOverflow.ELLIPSIS),
                ],
                spacing=0,
            )

        def cartao_kanban(a, status_atual):
            cor = status_info[status_atual][0]

            def iniciou_arraste(e, x=a):
                arrastando["id"] = x["id"]

            dica = "Clique para ver detalhes • arraste para mudar de categoria"
            if a["defeitos"]:
                dica = f"Defeito: {a['defeitos']}\n{dica}"

            estilo = dict(
                border_radius=8,
                padding=ft.Padding.only(left=12, right=4, top=4, bottom=6),
            )
            cartao = ft.Container(
                content=conteudo_cartao(a, status_atual),
                bgcolor=T["superficie"],
                border=ft.Border.only(left=ft.BorderSide(4, cor)),
                shadow=ft.BoxShadow(blur_radius=6, color="#14000000", offset=ft.Offset(0, 2)),
                ink=True,
                tooltip=dica,
                on_click=lambda e, x=a: abrir_painel(x),
                **estilo,
            )
            return ft.Draggable(
                group=GRUPO_ARRASTE,
                data=a["id"],
                content=cartao,
                content_when_dragging=ft.Container(
                    content=conteudo_cartao(a, status_atual, com_menu=False),
                    bgcolor=T["fundo"],
                    border=ft.Border.all(1, T["borda"]),
                    opacity=0.5,
                    **estilo,
                ),
                content_feedback=ft.Container(
                    content=conteudo_cartao(a, status_atual, com_menu=False),
                    width=240,
                    bgcolor=T["superficie"],
                    border=ft.Border.only(left=ft.BorderSide(4, cor)),
                    shadow=ft.BoxShadow(blur_radius=18, color="#33000000", offset=ft.Offset(0, 6)),
                    rotate=0.03,
                    **estilo,
                ),
                on_drag_start=iniciou_arraste,
            )

        def coluna_kanban(status, itens, filtrando):
            cor, titulo, descricao, icone = status_info[status]
            visiveis = itens if filtrando else itens[:LIMITE_PREVIA]

            corpo = [cartao_kanban(a, status) for a in visiveis]
            if not itens:
                corpo.append(ft.Container(
                    content=ft.Text(
                        "Nenhum aparelho encontrado." if filtrando else "Arraste um aparelho para cá",
                        size=12, color=T["suave2"], text_align=ft.TextAlign.CENTER,
                    ),
                    padding=ft.Padding.symmetric(vertical=18, horizontal=8),
                    border=ft.Border.all(1, ft.Colors.with_opacity(0.35, cor)),
                    border_radius=8,
                    alignment=ft.Alignment.CENTER,
                ))
            ocultos = len(itens) - len(visiveis)
            corpo.append(ft.Row(
                [
                    ft.TextButton(
                        f"Ver todos ({len(itens)})" if ocultos <= 0 else f"Ver todos (+{ocultos})",
                        on_click=lambda e, st=status: renderizar_categoria(st),
                        height=24,
                        style=ft.ButtonStyle(
                            color="#2E5BDB",
                            padding=ft.Padding.symmetric(horizontal=10),
                            text_style=ft.TextStyle(size=13),
                        ),
                    )
                ],
                alignment=ft.MainAxisAlignment.CENTER,
            ))

            fundo_normal = ft.Colors.with_opacity(0.06, cor)
            fundo_destaque = ft.Colors.with_opacity(0.20, cor)
            borda_normal = ft.Border.all(1, ft.Colors.with_opacity(0.25, cor))

            cabecalho = ft.Container(
                content=ft.Row(
                    [
                        ft.Icon(icone, color=cor, size=20),
                        ft.Text(titulo, size=14, weight=ft.FontWeight.BOLD, color=T["texto"],
                                expand=True, max_lines=1, overflow=ft.TextOverflow.ELLIPSIS),
                        ft.Container(
                            content=ft.Text(str(len(itens)), size=11, color="white",
                                            weight=ft.FontWeight.BOLD),
                            bgcolor=cor,
                            height=24,
                            border_radius=12,
                            padding=ft.Padding.symmetric(horizontal=8),
                            alignment=ft.Alignment.CENTER,
                        ),
                    ],
                    spacing=8,
                    vertical_alignment=ft.CrossAxisAlignment.CENTER,
                ),
                bgcolor=ft.Colors.with_opacity(0.14, cor),
                border_radius=ft.BorderRadius.only(top_left=12, top_right=12),
                padding=ft.Padding.symmetric(horizontal=12, vertical=6),
                tooltip=f"{descricao} • clique para ver todos",
                ink=True,
                on_click=lambda e, st=status: renderizar_categoria(st),
            )

            caixa = ft.Container(
                bgcolor=fundo_normal,
                border_radius=12,
                border=borda_normal,
                content=ft.Column(
                    horizontal_alignment=ft.CrossAxisAlignment.STRETCH,
                    controls=[
                        cabecalho,
                        ft.Container(
                            content=ft.Column(
                                corpo,
                                spacing=6,
                                horizontal_alignment=ft.CrossAxisAlignment.STRETCH,
                            ),
                            padding=ft.Padding.only(left=8, right=8, top=2, bottom=2),
                        ),
                    ],
                    spacing=4,
                ),
            )

            def destacar(e):
                caixa.bgcolor = fundo_destaque
                caixa.border = ft.Border.all(2, cor)
                caixa.update()

            def tirar_destaque(e):
                caixa.bgcolor = fundo_normal
                caixa.border = borda_normal
                caixa.update()

            def soltou(e, st=status):
                origem = getattr(e, "src", None)
                aparelho_id = getattr(origem, "data", None) or arrastando["id"]
                arrastando["id"] = None
                if aparelho_id is not None:
                    mover_aparelho(int(aparelho_id), st)

            # O expand fica no Container de fora: no DragTarget ele não tem efeito.
            return ft.Container(
                expand=1,
                content=ft.DragTarget(
                    group=GRUPO_ARRASTE,
                    content=caixa,
                    on_will_accept=destacar,
                    on_leave=tirar_destaque,
                    on_accept=soltou,
                ),
            )

        # --------------------------------------------------------------
        # Janela de detalhes: dados do aparelho, do cliente e histórico.
        # Abre ao clicar em um cartão do quadro.
        # --------------------------------------------------------------
        painel_aberto = {"id": None}
        def dados_para_impressao(a, cliente):
            return {
                "nome": (cliente["nome"] if cliente else a["cliente_nome"]) or "",
                "telefone": (cliente["telefone"] if cliente else a["cliente_telefone"]) or "",
                "endereco": (cliente["endereco"] if cliente else "") or "",
                "whatsapp": (cliente["whatsapp"] if cliente else "") or "",
                "marca": a["marca"] or "",
                "modelo": a["modelo"] or "",
                "senha": "",
                "incluir_senha_pdf": False,
                "acessorios": a["acessorios"] or "",
                "defeitos": a["defeitos"] or "",
                "servico": a["servico"] or "",
                "autorizado": bool(a["autorizado"]),
                "orcamento": bool(a["orcamento"]),
                "valor": a["valor"] or "",
                "relatorio": a["relatorio"] or "",
                "observacoes": a["observacoes"] or "",
                "status": status_real(a),
            }

        def imprimir_os(a, cliente):
            try:
                imprimir_nota_entrada(dados_para_impressao(a, cliente), a["id"])
                mensagem, cor_msg = f"{formatar_os(a['id'])}: arquivo de impressão aberto.", "#22A559"
            except Exception as erro:
                mensagem, cor_msg = f"Não foi possível gerar o PDF: {erro}", "#E5484D"
            page.overlay.append(ft.SnackBar(ft.Text(mensagem), bgcolor=cor_msg, open=True))
            page.update()

        def abrir_whatsapp(numero, mensagem=""):
            """Abre a conversa no WhatsApp (app ou WhatsApp Web), com a mensagem já escrita."""
            from urllib.parse import quote

            digitos = numero_para_whatsapp(numero)
            if not digitos:
                return
            url = f"https://wa.me/{digitos}"
            if mensagem:
                url += "?text=" + quote(mensagem)
            abrir_link(url)

        def mensagem_whatsapp(a, nome_cliente):
            """Mensagem inicial sobre o aparelho, de acordo com a situação dele."""
            loja = obter_configuracoes().get("nome_loja") or "assistência técnica"
            primeiro_nome = (str(nome_cliente or "").split() or [""])[0].title()
            aparelho = f"{a['marca'] or ''} {a['modelo'] or ''}".strip().title() or "aparelho"
            aparelho = aparelho.replace("Iphone", "iPhone").replace("Ipad", "iPad")
            os_txt = formatar_os(a["id"])
            st = status_real(a)
            situacao = {
                "pronto": "já está pronto e pode ser retirado na loja.",
                "em_orcamento": "está em orçamento. Em breve passamos o valor do serviço.",
                "aguardando_autorizacao": "está aguardando a sua autorização para o serviço.",
                "aguardando_peca": "está aguardando a chegada da peça para o reparo.",
                "em_manutencao": "está em manutenção.",
                "sem_solucao": "foi analisado e infelizmente não tem solução no momento. Pode vir retirá-lo.",
                "entregue": "foi entregue. Qualquer dúvida, estamos à disposição.",
            }.get(st, "está com a gente.")
            saudacao = f"Olá, {primeiro_nome}! " if primeiro_nome else "Olá! "
            return f"{saudacao}Aqui é da {loja}. Seu {aparelho} ({os_txt}) {situacao}"

        def mensagem_orcamento(a, nome_cliente, diagnostico, servico, valor, prazo):
            """Texto do orçamento para mandar pelo WhatsApp."""
            loja = obter_configuracoes().get("nome_loja") or "assistência técnica"
            primeiro_nome = (str(nome_cliente or "").split() or [""])[0].title()
            aparelho = f"{a['marca'] or ''} {a['modelo'] or ''}".strip().title() or "aparelho"
            aparelho = aparelho.replace("Iphone", "iPhone").replace("Ipad", "iPad")
            linhas = [
                (f"Olá, {primeiro_nome}! " if primeiro_nome else "Olá! ")
                + f"Aqui é da {loja}. Segue o orçamento do seu {aparelho} ({formatar_os(a['id'])}):",
                "",
            ]
            # Sem emojis: o link do WhatsApp (wa.me) estraga emojis no caminho e eles
            # chegam como "�". *texto* é o negrito do próprio WhatsApp.
            if diagnostico:
                linhas.append(f"*Diagnóstico:* {diagnostico}")
            if servico:
                linhas.append(f"*Serviço:* {servico}")
            if valor:
                linhas.append(f"*Valor:* R$ {valor}")
            if prazo:
                linhas.append(f"*Prazo:* {prazo}")
            linhas += ["", "Podemos fazer o serviço? É só responder aqui para autorizar."]
            return chr(10).join(linhas)

        def campo_painel(rotulo, valor):
            return ft.Column(
                [
                    ft.Text(rotulo, size=11, color=T["suave2"]),
                    ft.Text(valor or "-", size=13, color=T["texto"], selectable=True),
                ],
                spacing=0,
            )

        def secao_painel(titulo, icone_secao, controles):
            return ft.Column(
                [
                    ft.Row([
                        ft.Icon(icone_secao, size=16, color=T["suave"]),
                        ft.Text(titulo, size=13, weight=ft.FontWeight.BOLD, color=T["texto2"]),
                    ], spacing=6),
                    *controles,
                ],
                spacing=6,
            )

        def montar_historico_painel(a, mudancas):
            itens = [(a["data_entrada"] or "-", "Entrada na assistência", T["primaria"])]
            for m in mudancas:
                novo = status_info[normalizar_status(m["status_novo"])]
                texto = texto_mudanca_status(m["status_anterior"], m["status_novo"], status_info)
                try:
                    data = datetime.strptime(m["data"], "%Y-%m-%d %H:%M:%S").strftime("%d/%m/%Y %H:%M")
                except (TypeError, ValueError):
                    data = m["data"] or "-"
                itens.append((data, texto, novo[0]))
            if not mudancas:
                atual = status_info[status_real(a)]
                itens.append(("Atual", atual[1], atual[0]))
            linhas = [
                ft.Row(
                    [
                        ft.Container(width=9, height=9, bgcolor=cor_item, border_radius=5,
                                     margin=ft.Margin.only(top=4)),
                        ft.Column([
                            ft.Text(texto, size=12, color=T["texto"]),
                            ft.Text(data, size=11, color=T["suave2"]),
                        ], spacing=0, expand=True),
                    ],
                    spacing=8,
                    vertical_alignment=ft.CrossAxisAlignment.START,
                )
                for data, texto, cor_item in itens
            ]
            if not mudancas:
                linhas.append(ft.Text(
                    "Mudanças de status passam a ser registradas a partir de agora.",
                    size=11, color=T["suave2"], italic=True,
                ))
            return linhas

        def abrir_painel(a, editando=False, orcamento=False):
            """Janela de detalhes do aparelho. Com editando=True já abre no
            modo de edição; o botão Editar troca de modo na mesma janela.
            orcamento=True abre direto no modo de orçamento."""
            painel_aberto["id"] = a["id"]
            estado = {"editando": editando, "orcamento": orcamento}
            cliente = obter_cliente(a["cliente_id"]) if a["cliente_id"] else None
            mudancas = listar_historico_status([a["id"]]).get(a["id"], [])
            st = status_real(a)
            cor, rotulo_status, _desc, icone_status = status_info[st]
            aparelho_nome = f"{a['marca'] or ''} {a['modelo'] or ''}".strip() or "Aparelho"
            situacao = ", ".join(
                t for t, ok in (("Serviço autorizado", a["autorizado"]), ("Orçamento", a["orcamento"])) if ok
            )
            nome_cliente = (cliente["nome"] if cliente else a["cliente_nome"]) or "-"
            telefone_cliente = (cliente["telefone"] if cliente else a["cliente_telefone"]) or ""
            whatsapp_cliente = (cliente["whatsapp"] if cliente else "") or ""
            endereco_cliente = (cliente["endereco"] if cliente else "") or ""
            numero_whatsapp = whatsapp_cliente or telefone_cliente
            entrega_janela = entrega_do_aparelho(a)

            # --- campos do modo de edição ---
            def campo_edicao(rotulo, valor, **kw):
                return ft.TextField(
                    label=rotulo, value=valor or "", dense=True, text_size=13,
                    border_radius=8, filled=True, bgcolor=T["superficie"],
                    border_color=T["borda"], focused_border_color=T["primaria"],
                    expand=kw.pop("expand", 1), **kw,
                )

            ed_nome = campo_edicao("Nome do cliente", cliente["nome"] if cliente else a["cliente_nome"])
            ed_telefone = campo_edicao("Telefone", telefone_cliente)
            ed_whatsapp = campo_edicao("WhatsApp", whatsapp_cliente)
            mascara_telefone(ed_telefone)
            mascara_telefone(ed_whatsapp)
            ed_endereco = campo_edicao("Endereço", endereco_cliente)
            ed_marca = campo_edicao("Marca", a["marca"])
            ed_modelo = campo_edicao("Modelo", a["modelo"])
            sugestoes_edicao = sugestoes_de_modelo(page, ed_marca, ed_modelo, max_visiveis=4)
            ed_acessorios = campo_edicao("Acessórios", a["acessorios"])
            ed_defeitos = campo_edicao("Defeito relatado", a["defeitos"])
            ed_servico = campo_edicao("Serviço", a["servico"])
            ed_valor = campo_edicao("Valor (R$)", a["valor"], expand=False, width=120)
            ed_relatorio = campo_edicao("Relatório técnico", a["relatorio"], multiline=True, min_lines=3, max_lines=3)
            ed_observacoes = campo_edicao("Observações", a["observacoes"], multiline=True, min_lines=3, max_lines=3)
            ed_autorizado = ft.Checkbox(label="Autorizado", value=bool(a["autorizado"]))
            ed_orcamento = ft.Checkbox(label="Orçamento", value=bool(a["orcamento"]))
            try:
                senha_atual = senha_para_edicao(a["senha"])
                senha_legivel = True
            except ValueError:
                senha_atual, senha_legivel = "", False
            ed_senha = campo_edicao(
                "Senha" if senha_legivel else "Senha (bloqueada)", senha_atual,
                password=True, can_reveal_password=True, disabled=not senha_legivel,
            )

            # --- campos do modo orçamento ---
            orc_diagnostico = campo_edicao(
                "Diagnóstico (o que foi encontrado no aparelho)", a["relatorio"],
                multiline=True, min_lines=3, max_lines=4,
            )
            orc_servico = campo_edicao(
                "Serviço a realizar / peças", a["servico"], multiline=True, min_lines=3, max_lines=4,
            )
            orc_valor = campo_edicao("Valor total (R$)", a["valor"], expand=False, width=170,
                                     prefix_icon=ft.Icons.ATTACH_MONEY_ROUNDED)
            orc_prazo = campo_edicao("Prazo para ficar pronto (ex.: 2 dias úteis)", a["prazo"])
            # Só faz sentido mover quando o aparelho ainda está em orçamento
            # (em Aguardando Autorização o orçamento é apenas corrigido).
            pode_mover_autorizacao = (categoria_ativa("aguardando_autorizacao")
                                      and a["status"] == "em_orcamento")
            orc_mover = ft.Checkbox(
                label="Depois de salvar, mover para Aguardando Autorização",
                value=pode_mover_autorizacao,
                visible=pode_mover_autorizacao,
            )
            previa_mensagem = ft.Text("", size=12, color=T["texto3"], selectable=True)

            def valores_orcamento():
                return (
                    (orc_diagnostico.value or "").strip(),
                    (orc_servico.value or "").strip(),
                    (orc_valor.value or "").strip(),
                    (orc_prazo.value or "").strip(),
                )

            def atualizar_previa(e=None):
                previa_mensagem.value = mensagem_orcamento(a, nome_cliente, *valores_orcamento())
                if e is not None:
                    previa_mensagem.update()

            for _campo in (orc_diagnostico, orc_servico, orc_valor, orc_prazo):
                _campo.on_change = atualizar_previa
            atualizar_previa()

            # --- prazo escolhido no calendário / relógio (o campo continua editável) ---
            import re as _re
            from datetime import date as _date, time as _time, timedelta as _timedelta
            DIAS_SEMANA = ("segunda-feira", "terça-feira", "quarta-feira", "quinta-feira",
                           "sexta-feira", "sábado", "domingo")
            prazo_escolhido = {"data": None, "hora": None}
            _m = _re.search(r"(\d{2})/(\d{2})/(\d{4})", a["prazo"] or "")
            if _m:
                try:
                    prazo_escolhido["data"] = _date(int(_m.group(3)), int(_m.group(2)), int(_m.group(1)))
                except ValueError:
                    pass
            _m = _re.search(r"(\d{1,2}):(\d{2})", a["prazo"] or "")
            if _m and int(_m.group(1)) < 24 and int(_m.group(2)) < 60:
                prazo_escolhido["hora"] = _time(int(_m.group(1)), int(_m.group(2)))

            def texto_prazo():
                d, h = prazo_escolhido["data"], prazo_escolhido["hora"]
                partes = []
                if d:
                    partes.append(f"{DIAS_SEMANA[d.weekday()]}, {d.strftime('%d/%m/%Y')}")
                if h:
                    partes.append(f"às {h.strftime('%H:%M')}")
                return " ".join(partes)

            def aplicar_prazo_escolhido():
                orc_prazo.value = texto_prazo()
                orc_prazo.update()
                atualizar_previa(True)

            def data_escolhida(e):
                valor = e.control.value
                if valor is None:
                    return
                if isinstance(valor, datetime):
                    if valor.tzinfo is not None:
                        valor = valor.astimezone()  # o calendário pode devolver em UTC
                    valor = valor.date()
                prazo_escolhido["data"] = valor
                aplicar_prazo_escolhido()

            def hora_escolhida(e):
                valor = e.control.value
                if valor is None:
                    return
                prazo_escolhido["hora"] = _time(valor.hour, valor.minute)
                if prazo_escolhido["data"] is None:
                    prazo_escolhido["data"] = _date.today()
                aplicar_prazo_escolhido()

            def abrir_calendario(e=None):
                hoje = _date.today()
                seletor = ft.DatePicker(
                    value=prazo_escolhido["data"] or hoje,
                    first_date=hoje,
                    last_date=hoje + _timedelta(days=365),
                    locale=ft.Locale("pt", "BR"),
                    help_text="Dia em que o aparelho fica pronto",
                    cancel_text="Cancelar", confirm_text="OK",
                    on_change=data_escolhida,
                )
                page.overlay.append(seletor)
                seletor.open = True
                page.update()

            def abrir_relogio(e=None):
                seletor = ft.TimePicker(
                    value=prazo_escolhido["hora"] or _time(17, 0),
                    locale=ft.Locale("pt", "BR"),
                    hour_format=ft.TimePickerHourFormat.H24,
                    help_text="Horário em que o aparelho fica pronto",
                    cancel_text="Cancelar", confirm_text="OK",
                    on_change=hora_escolhida,
                )
                page.overlay.append(seletor)
                seletor.open = True
                page.update()

            def prazo_rapido(dias):
                prazo_escolhido["data"] = _date.today() + _timedelta(days=dias)
                aplicar_prazo_escolhido()

            def botoes_prazo():
                def chip(texto, icone, acao, dica):
                    return ft.OutlinedButton(
                        texto, icon=icone, on_click=acao, tooltip=dica,
                        style=ft.ButtonStyle(padding=ft.Padding.symmetric(horizontal=10, vertical=6)),
                    )
                return ft.Row(
                    [
                        ft.Text("Prazo:", size=12, color=T["suave"]),
                        chip("Escolher dia", ft.Icons.CALENDAR_MONTH_ROUNDED, abrir_calendario,
                             "Abrir o calendário"),
                        chip("Escolher hora", ft.Icons.SCHEDULE_ROUNDED, abrir_relogio,
                             "Abrir o relógio"),
                        chip("Hoje", None, lambda e: prazo_rapido(0), "Fica pronto hoje"),
                        chip("Amanhã", None, lambda e: prazo_rapido(1), "Fica pronto amanhã"),
                    ],
                    spacing=6, wrap=True,
                    vertical_alignment=ft.CrossAxisAlignment.CENTER,
                )

            def fechar(e=None):
                painel_aberto["id"] = None
                dialogo.open = False
                page.update()

            def reabrir_atualizado(editar=False):
                atualizado = next((x for x in aparelhos if x["id"] == a["id"]), None)
                if atualizado is not None:
                    abrir_painel(atualizado, editar)

            def mover(e, novo_status):
                fechar()
                mover_aparelho(a["id"], novo_status)
                reabrir_atualizado()

            def entregar(e=None, com_garantia=False):
                """Move o aparelho pronto para Entregue; opcionalmente gera o termo de garantia."""
                fechar()
                mover_aparelho(a["id"], "entregue")
                if com_garantia:
                    dados = dados_para_impressao(a, cliente)
                    dados["data_entrada"] = a["data_entrada"] or ""
                    try:
                        gerar_nota_garantia(dados, a["id"])
                        msg, cor_msg = f"{formatar_os(a['id'])} entregue. Termo de garantia de 90 dias aberto.", "#22A559"
                    except Exception as erro:
                        msg, cor_msg = f"Aparelho entregue, mas não foi possível gerar a garantia: {erro}", "#E5484D"
                    page.overlay.append(ft.SnackBar(ft.Text(msg), bgcolor=cor_msg, open=True))
                reabrir_atualizado()

            def conversar_whatsapp(e=None):
                if numero_whatsapp:
                    abrir_whatsapp(numero_whatsapp, mensagem_whatsapp(a, nome_cliente))
                else:
                    page.overlay.append(ft.SnackBar(
                        ft.Text("Este cliente não tem WhatsApp nem telefone cadastrado. "
                                "Clique em Editar para adicionar o número."),
                        bgcolor="#E5484D", open=True,
                    ))
                    page.update()

            def botao_whatsapp(grande=False):
                dica = (f"Abrir conversa com {numero_whatsapp} (mensagem sobre a OS já escrita)"
                        if numero_whatsapp else "Cliente sem número cadastrado")
                return ft.Button(
                    "Conversar no WhatsApp" if grande else "WhatsApp",
                    icon=ft.Icons.CHAT_ROUNDED,
                    bgcolor="#25D366" if numero_whatsapp else T["apagado"],
                    color="white",
                    tooltip=dica,
                    on_click=conversar_whatsapp,
                    style=ft.ButtonStyle(padding=ft.Padding.symmetric(horizontal=16, vertical=12)) if grande else None,
                )

            def entrar_edicao(e=None):
                estado["editando"] = True
                estado["orcamento"] = False
                aplicar()
                page.update()

            def entrar_orcamento(e=None):
                estado["orcamento"] = True
                estado["editando"] = False
                aplicar()
                page.update()

            def cancelar_orcamento(e=None):
                estado["orcamento"] = False
                aplicar()
                page.update()

            def concluir_orcamento(enviar=False):
                """Salva o orçamento; opcionalmente abre o WhatsApp com ele já escrito."""
                diagnostico, servico, valor, prazo = valores_orcamento()
                if enviar and not valor:
                    page.overlay.append(ft.SnackBar(
                        ft.Text("Informe o valor do orçamento antes de enviar."), bgcolor="#E5484D", open=True,
                    ))
                    page.update()
                    return
                if enviar and not numero_whatsapp:
                    page.overlay.append(ft.SnackBar(
                        ft.Text("Este cliente não tem WhatsApp nem telefone. O orçamento não foi enviado; "
                                "cadastre o número em Editar ou use Salvar orçamento."),
                        bgcolor="#E5484D", open=True,
                    ))
                    page.update()
                    return
                salvar_orcamento(a["id"], diagnostico, servico, valor, prazo)
                if enviar:
                    abrir_whatsapp(numero_whatsapp, mensagem_orcamento(a, nome_cliente, *valores_orcamento()))
                dialogo.open = False
                painel_aberto["id"] = None
                if orc_mover.visible and orc_mover.value:
                    mover_aparelho(a["id"], "aguardando_autorizacao")  # recarrega e monta o quadro
                else:
                    recarregar_aparelhos()
                    montar_quadro()
                texto = (f"Orçamento da {formatar_os(a['id'])} salvo"
                         + (" e aberto no WhatsApp para enviar." if enviar else "."))
                page.overlay.append(ft.SnackBar(ft.Text(texto), bgcolor="#22A559", open=True))
                reabrir_atualizado()

            def reenviar_orcamento(e=None):
                """Abre o WhatsApp com o orçamento já salvo (mesma mensagem do envio)."""
                if not (a["valor"] or "").strip():
                    page.overlay.append(ft.SnackBar(
                        ft.Text("Este aparelho ainda não tem valor de orçamento. Use Editar orçamento."),
                        bgcolor="#E5484D", open=True,
                    ))
                    page.update()
                    return
                if not numero_whatsapp:
                    page.overlay.append(ft.SnackBar(
                        ft.Text("Este cliente não tem WhatsApp nem telefone cadastrado. "
                                "Clique em Editar para adicionar o número."),
                        bgcolor="#E5484D", open=True,
                    ))
                    page.update()
                    return
                abrir_whatsapp(numero_whatsapp, mensagem_orcamento(
                    a, nome_cliente, (a["relatorio"] or "").strip(), (a["servico"] or "").strip(),
                    (a["valor"] or "").strip(), (a["prazo"] or "").strip(),
                ))

            def cancelar_edicao(e=None):
                estado["editando"] = False
                aplicar()
                page.update()

            def salvar_edicao(e=None):
                try:
                    if cliente is not None:
                        nome_novo = (ed_nome.value or "").strip()
                        if not nome_novo:
                            raise ValueError("Informe o nome do cliente.")
                        atualizar_cliente(cliente["id"], nome_novo, formatar_telefone(ed_telefone.value),
                                          ed_endereco.value or "", formatar_telefone(ed_whatsapp.value))
                    atualizar_aparelho(a["id"], {
                        "cliente_id": a["cliente_id"],
                        "marca": ed_marca.value or "",
                        "modelo": ed_modelo.value or "",
                        "senha": ed_senha.value or "",
                        "manter_senha": not senha_legivel,
                        "acessorios": ed_acessorios.value or "",
                        "defeitos": ed_defeitos.value or "",
                        "servico": ed_servico.value or "",
                        "autorizado": bool(ed_autorizado.value),
                        "valor": ed_valor.value or "",
                        "orcamento": bool(ed_orcamento.value),
                        "relatorio": ed_relatorio.value or "",
                        "observacoes": ed_observacoes.value or "",
                    })
                except ValueError as erro:
                    page.overlay.append(ft.SnackBar(ft.Text(str(erro)), bgcolor="#E5484D", open=True))
                    page.update()
                    return
                dialogo.open = False
                recarregar_aparelhos()
                page.overlay.append(ft.SnackBar(
                    ft.Text(f"{formatar_os(a['id'])} atualizada."), bgcolor="#22A559", open=True,
                ))
                montar_quadro()
                reabrir_atualizado()

            def linha_campos(*pares):
                return ft.Row(
                    [ft.Container(campo_painel(r, v), expand=1) for r, v in pares],
                    vertical_alignment=ft.CrossAxisAlignment.START,
                    spacing=12,
                )

            def coluna_visualizacao():
                return ft.Column(
                    [
                        ft.Container(
                            content=ft.Column(
                                [
                                    ft.Row([
                                        ft.Icon(ft.Icons.PERSON_ROUNDED, size=16, color=T["primaria"]),
                                        ft.Text("Cliente", size=11, color=T["suave"]),
                                    ], spacing=6),
                                    ft.Text(nome_cliente, size=15, weight=ft.FontWeight.BOLD, color=T["texto"]),
                                    ft.Text(
                                        " • ".join(p for p in (
                                            f"Tel: {telefone_cliente}" if telefone_cliente else "",
                                            f"WhatsApp: {whatsapp_cliente}" if whatsapp_cliente else "",
                                        ) if p) or "Sem telefone cadastrado",
                                        size=12, color=T["suave"],
                                    ),
                                    ft.Text(endereco_cliente or "Sem endereço cadastrado", size=12, color=T["suave"]),
                                    ft.Container(height=4),
                                    botao_whatsapp(grande=True),
                                ],
                                spacing=2,
                            ),
                            bgcolor=T["fundo"],
                            border_radius=10,
                            padding=12,
                        ),
                        linha_campos(("Defeito relatado", a["defeitos"]), ("Acessórios", a["acessorios"])),
                        linha_campos(("Serviço", a["servico"]),
                                     ("Valor", (f"R$ {a['valor']}" if a["valor"] else "")
                                      + (f"  •  prazo: {a['prazo']}" if a["prazo"] else ""))),
                        campo_painel("Situação", situacao),
                        campo_painel("Relatório técnico", a["relatorio"]),
                        campo_painel("Observações", a["observacoes"]),
                    ],
                    spacing=12,
                    expand=1,
                )

            def coluna_edicao():
                bloco_cliente = [
                    ft.Row([
                        ft.Icon(ft.Icons.PERSON_ROUNDED, size=16, color=T["primaria"]),
                        ft.Text("Cliente", size=12, weight=ft.FontWeight.BOLD, color=T["texto2"]),
                    ], spacing=6),
                ]
                if cliente is not None:
                    bloco_cliente += [
                        ft.Row([ed_nome]),
                        ft.Row([ed_telefone, ed_whatsapp, ed_endereco], spacing=8),
                    ]
                else:
                    bloco_cliente.append(ft.Text("Aparelho sem cliente vinculado.", size=12, color=T["suave2"]))
                return ft.Column(
                    [
                        ft.Container(
                            content=ft.Column(bloco_cliente, spacing=8),
                            bgcolor=T["fundo"], border_radius=10, padding=10,
                        ),
                        ft.Row([
                            ft.Icon(ft.Icons.PHONE_ANDROID_ROUNDED, size=16, color=T["primaria"]),
                            ft.Text("Aparelho e serviço", size=12, weight=ft.FontWeight.BOLD, color=T["texto2"]),
                        ], spacing=6),
                        ft.Row([ed_marca, ed_modelo, ed_senha], spacing=8),
                        sugestoes_edicao,
                        ft.Row([ed_defeitos, ed_acessorios], spacing=8),
                        ft.Row([ed_servico, ed_valor, ed_autorizado, ed_orcamento], spacing=8,
                               vertical_alignment=ft.CrossAxisAlignment.CENTER),
                        ft.Row([ed_relatorio, ed_observacoes], spacing=8,
                               vertical_alignment=ft.CrossAxisAlignment.START),
                    ],
                    spacing=8,
                    expand=1,
                )

            def coluna_orcamento():
                return ft.Column(
                    [
                        ft.Container(
                            content=ft.Row(
                                [
                                    ft.Icon(ft.Icons.PERSON_ROUNDED, size=16, color=T["primaria"]),
                                    ft.Text(nome_cliente, size=13, weight=ft.FontWeight.BOLD, color=T["texto"]),
                                    ft.Text(f"• Defeito relatado: {a['defeitos'] or '-'}", size=12,
                                            color=T["suave"], expand=True, max_lines=2,
                                            overflow=ft.TextOverflow.ELLIPSIS),
                                ],
                                spacing=8,
                            ),
                            bgcolor=T["fundo"], border_radius=10, padding=10,
                        ),
                        orc_diagnostico,
                        orc_servico,
                        ft.Row([orc_valor, orc_prazo], spacing=8),
                        botoes_prazo(),
                        orc_mover,
                    ],
                    spacing=10,
                    expand=1,
                )

            def coluna_previa():
                return ft.Container(
                    content=ft.Column(
                        [
                            ft.Row([
                                ft.Icon(ft.Icons.CHAT_ROUNDED, size=16, color="#25D366"),
                                ft.Text("Mensagem que vai pelo WhatsApp", size=13, weight=ft.FontWeight.BOLD,
                                        color=T["texto2"]),
                            ], spacing=6),
                            ft.Container(
                                content=previa_mensagem,
                                bgcolor=ft.Colors.with_opacity(0.10, "#25D366"),
                                border_radius=10,
                                padding=12,
                            ),
                            ft.Text("Ela se atualiza enquanto você preenche. No WhatsApp ainda dá para "
                                    "mudar o texto antes de enviar.", size=11, color=T["suave2"]),
                        ],
                        spacing=8,
                    ),
                    border=ft.Border.only(left=ft.BorderSide(1, T["borda"])),
                    padding=ft.Padding.only(left=16),
                    width=300,
                )

            def construir():
                editar_agora = estado["editando"]
                orcando = estado["orcamento"] and not editar_agora
                coluna_direita = ft.Container(
                    content=ft.Column(
                        [
                            ft.Row([
                                ft.Icon(ft.Icons.HISTORY_ROUNDED, size=16, color=T["suave"]),
                                ft.Text("Histórico", size=13, weight=ft.FontWeight.BOLD, color=T["texto2"]),
                            ], spacing=6),
                            *montar_historico_painel(a, mudancas),
                        ],
                        spacing=10,
                    ),
                    border=ft.Border.only(left=ft.BorderSide(1, T["borda"])),
                    padding=ft.Padding.only(left=16),
                    width=250 if editar_agora else None,
                    expand=None if editar_agora else 1,
                )

                if orcando:
                    botoes = [
                        ft.Text("O orçamento só é gravado ao salvar ou enviar.", size=12, color=T["suave"]),
                        ft.Container(expand=True),
                        ft.OutlinedButton("Cancelar", on_click=cancelar_orcamento),
                        ft.Button("Salvar orçamento", icon=ft.Icons.SAVE_ROUNDED,
                                  bgcolor=T["primaria"], color="white",
                                  on_click=lambda e: concluir_orcamento(enviar=False)),
                        ft.Button("Salvar e enviar pelo WhatsApp", icon=ft.Icons.SEND_ROUNDED,
                                  bgcolor="#25D366", color="white",
                                  on_click=lambda e: concluir_orcamento(enviar=True)),
                    ]
                elif editar_agora:
                    botoes = [
                        ft.Text("Editando: as mudanças só valem depois de salvar.", size=12, color=T["suave"]),
                        ft.Container(expand=True),
                        ft.OutlinedButton("Cancelar", on_click=cancelar_edicao),
                        ft.Button("Salvar alterações", icon=ft.Icons.SAVE_ROUNDED,
                                  bgcolor=T["primaria"], color="white", on_click=salvar_edicao),
                    ]
                else:
                    menu_mover = ft.PopupMenuButton(
                        content=ft.Container(
                            content=ft.Row([
                                ft.Icon(ft.Icons.SWAP_HORIZ_ROUNDED, size=18, color=T["primaria"]),
                                ft.Text("Mover status", size=14, color=T["primaria"]),
                            ], spacing=6),
                            padding=ft.Padding.symmetric(horizontal=14, vertical=8),
                            border=ft.Border.all(1, T["primaria_borda"]),
                            border_radius=20,
                        ),
                        tooltip="Mudar o status deste aparelho",
                        items=[
                            ft.PopupMenuItem(
                                content=ft.Text(info[1]),
                                on_click=lambda e, novo=s_: mover(e, novo),
                            )
                            for s_, info in status_info.items()
                            if s_ != st and categoria_ativa(s_)
                        ],
                    )
                    botoes = [menu_mover, ft.Container(expand=True), botao_whatsapp()]
                    botoes += [
                        ft.Button(
                            "Imprimir OS", icon=ft.Icons.PRINT_OUTLINED, bgcolor="#22A559", color="white",
                            on_click=lambda e, x=a, c=cliente: imprimir_os(x, c),
                        ),
                        ft.Button(
                            "Editar", icon=ft.Icons.EDIT_OUTLINED, bgcolor=T["primaria"], color="white",
                            on_click=entrar_edicao,
                        ),
                    ]

                cabecalho = ft.Row(
                    [
                        ft.Container(
                            content=ft.Icon(ft.Icons.EDIT_ROUNDED if editar_agora else
                                            ft.Icons.REQUEST_QUOTE_ROUNDED if orcando else
                                            ft.Icons.PHONE_ANDROID_ROUNDED,
                                            color=cor, size=24),
                            width=44, height=44, border_radius=12,
                            bgcolor=ft.Colors.with_opacity(0.12, cor),
                            alignment=ft.Alignment.CENTER,
                        ),
                        ft.Column(
                            [
                                ft.Text(("Editando " if editar_agora else "Orçamento • " if orcando else "")
                                        + aparelho_nome,
                                        size=19, weight=ft.FontWeight.BOLD, color=T["texto"]),
                                ft.Text(f"{formatar_os(a['id'])} • entrada {a['data_entrada'] or '-'}",
                                        size=12, color=T["suave"]),
                            ],
                            spacing=0, expand=True,
                        ),
                        ft.Container(
                            content=ft.Row([
                                ft.Icon(icone_status, size=14, color=cor),
                                ft.Text(rotulo_status, size=12, color=cor, weight=ft.FontWeight.BOLD),
                            ], spacing=4, tight=True),
                            bgcolor=ft.Colors.with_opacity(0.12, cor),
                            border_radius=20,
                            padding=ft.Padding.symmetric(vertical=5, horizontal=12),
                        ),
                        *([ft.Container(
                            content=ft.Text(entrega_janela[1], size=12, color=entrega_janela[2],
                                            weight=ft.FontWeight.BOLD),
                            bgcolor=ft.Colors.with_opacity(0.14, entrega_janela[2]),
                            border_radius=20,
                            padding=ft.Padding.symmetric(vertical=5, horizontal=12),
                        )] if entrega_janela else []),
                        ft.IconButton(icon=ft.Icons.CLOSE_ROUNDED, tooltip="Fechar", on_click=fechar),
                    ],
                    spacing=12,
                    vertical_alignment=ft.CrossAxisAlignment.CENTER,
                )
                barra_entrega = []
                if st == "em_orcamento" and not editar_agora and not orcando:
                    resumo_orc = (f"Orçamento atual: R$ {a['valor']}" + (f" • prazo {a['prazo']}" if a["prazo"] else "")
                                  if a["valor"] else "Preencha o diagnóstico e o valor do serviço.")
                    barra_entrega = [ft.Container(
                        content=ft.Row(
                            [
                                ft.Icon(ft.Icons.REQUEST_QUOTE_ROUNDED, color=cor, size=26),
                                ft.Column([
                                    ft.Text("Aparelho em orçamento", size=14, weight=ft.FontWeight.BOLD,
                                            color=T["texto"]),
                                    ft.Text(resumo_orc, size=12, color=T["suave"]),
                                ], spacing=0, expand=True),
                                ft.Button(
                                    "Salvar orçamento", icon=ft.Icons.EDIT_NOTE_ROUNDED,
                                    bgcolor=cor, color="white", height=42,
                                    tooltip="Escrever o orçamento e o valor e salvar",
                                    on_click=entrar_orcamento,
                                ),
                                ft.Button(
                                    "Passar orçamento pelo WhatsApp", icon=ft.Icons.SEND_ROUNDED,
                                    bgcolor="#25D366", color="white", height=42,
                                    tooltip="Escrever o orçamento e enviar para o cliente pelo WhatsApp",
                                    on_click=entrar_orcamento,
                                ),
                            ],
                            spacing=10,
                            vertical_alignment=ft.CrossAxisAlignment.CENTER,
                        ),
                        bgcolor=ft.Colors.with_opacity(0.08, cor),
                        border=ft.Border.all(1, ft.Colors.with_opacity(0.35, cor)),
                        border_radius=12,
                        padding=ft.Padding.symmetric(horizontal=14, vertical=10),
                    )]
                if st == "aguardando_autorizacao" and not editar_agora and not orcando:
                    resumo_orc = (f"Orçamento enviado: R$ {a['valor']}" + (f" • prazo {a['prazo']}" if a["prazo"] else "")
                                  if a["valor"] else "Nenhum orçamento salvo para este aparelho.")
                    barra_entrega = [ft.Container(
                        content=ft.Row(
                            [
                                ft.Icon(ft.Icons.HOURGLASS_TOP_ROUNDED, color=cor, size=26),
                                ft.Column([
                                    ft.Text("Aguardando autorização do cliente", size=14,
                                            weight=ft.FontWeight.BOLD, color=T["texto"]),
                                    ft.Text(resumo_orc, size=12, color=T["suave"]),
                                ], spacing=0, expand=True),
                                ft.Button(
                                    "Editar orçamento", icon=ft.Icons.EDIT_NOTE_ROUNDED,
                                    bgcolor=cor, color="white", height=42,
                                    tooltip="Corrigir diagnóstico, serviço, valor ou prazo",
                                    on_click=entrar_orcamento,
                                ),
                                ft.Button(
                                    "Passar orçamento novamente pelo WhatsApp", icon=ft.Icons.SEND_ROUNDED,
                                    bgcolor="#25D366", color="white", height=42,
                                    tooltip="Abre o WhatsApp com a mesma mensagem do orçamento salvo",
                                    on_click=reenviar_orcamento,
                                ),
                            ],
                            spacing=10,
                            vertical_alignment=ft.CrossAxisAlignment.CENTER,
                        ),
                        bgcolor=ft.Colors.with_opacity(0.08, cor),
                        border=ft.Border.all(1, ft.Colors.with_opacity(0.35, cor)),
                        border_radius=12,
                        padding=ft.Padding.symmetric(horizontal=14, vertical=10),
                    )]
                if st == "pronto" and not editar_agora:
                    barra_entrega = [ft.Container(
                        content=ft.Row(
                            [
                                ft.Icon(ft.Icons.CHECK_CIRCLE_ROUNDED, color="#17B96B", size=26),
                                ft.Column([
                                    ft.Text("Aparelho pronto para retirada", size=14,
                                            weight=ft.FontWeight.BOLD, color="#0F5132"),
                                    ft.Text("Entregue ao cliente e, se quiser, gere o termo de garantia.",
                                            size=12, color="#3D7A5A"),
                                ], spacing=0, expand=True),
                                ft.Button(
                                    "Marcar como entregue", icon=ft.Icons.LOCAL_SHIPPING_ROUNDED,
                                    bgcolor="#7A5AF8", color="white", height=42,
                                    on_click=lambda e: entregar(e, com_garantia=False),
                                ),
                                ft.Button(
                                    "Entregar com garantia", icon=ft.Icons.VERIFIED_ROUNDED,
                                    bgcolor="#17B96B", color="white", height=42,
                                    tooltip="Move para Entregue e abre o termo de garantia de 90 dias",
                                    on_click=lambda e: entregar(e, com_garantia=True),
                                ),
                            ],
                            spacing=10,
                            vertical_alignment=ft.CrossAxisAlignment.CENTER,
                        ),
                        bgcolor="#E9F8EF",
                        border=ft.Border.all(1, "#A8E2C0"),
                        border_radius=12,
                        padding=ft.Padding.symmetric(horizontal=14, vertical=10),
                    )]

                largura = 860 if (editar_agora or orcando) else 760
                if orcando:
                    linha_principal = [coluna_orcamento(), coluna_previa()]
                else:
                    linha_principal = [coluna_edicao() if editar_agora else coluna_visualizacao(), coluna_direita]
                corpo = ft.Container(
                    width=largura,
                    content=ft.Column(
                        [
                            ft.Divider(height=1, color=T["borda"]),
                            *barra_entrega,
                            ft.Row(
                                linha_principal,
                                spacing=16,
                                vertical_alignment=ft.CrossAxisAlignment.START,
                            ),
                        ],
                        spacing=12,
                        tight=True,
                        scroll=ft.ScrollMode.AUTO,
                    ),
                )
                acoes = [ft.Row(botoes, spacing=8, vertical_alignment=ft.CrossAxisAlignment.CENTER, width=largura)]
                return cabecalho, corpo, acoes

            def aplicar():
                dialogo.title, dialogo.content, dialogo.actions = construir()

            dialogo = ft.AlertDialog(
                modal=False,
                title_padding=ft.Padding.only(left=20, right=20, top=18, bottom=8),
                content_padding=ft.Padding.symmetric(horizontal=20, vertical=4),
                actions_padding=ft.Padding.only(left=20, right=20, top=10, bottom=16),
                on_dismiss=lambda e: painel_aberto.update(id=None),
            )
            aplicar()
            page.overlay.append(dialogo)
            dialogo.open = True
            page.update()

        def montar_quadro():
            termo = termo_busca["texto"].strip()
            filtrando = bool(termo)
            por_status = {st: [] for st in STATUS_ORDER}
            for a in aparelhos:  # já vem do mais recentemente movimentado para o mais antigo
                st = status_real(a)
                if st in por_status and corresponde(a, termo):
                    por_status[st].append(a)
            quadro.controls = distribuir_colunas([
                coluna_kanban(st, por_status[st], filtrando) for st in STATUS_ORDER
                if categoria_ativa(st) or por_status[st]
            ])
            total = sum(len(v) for v in por_status.values())
            resumo_quadro.value = (
                f"{total} aparelho(s) encontrado(s) para \"{termo}\"." if filtrando
                else f"{total} aparelho(s) no total. Arraste um cartão para outra coluna para mudar o status."
            )
            if categoria_atual and atualizar_categoria_aberta["fn"]:
                atualizar_categoria_aberta["fn"]()  # já chama page.update()
            else:
                page.update()

        def realizar_busca(e):
            termo_busca["texto"] = e.control.value or ""
            montar_quadro()

        resumo_quadro = ft.Text("", size=12, color=T["suave"])

        busca_quadro = ft.TextField(
            hint_text="Pesquisar por cliente, aparelho, defeito, OS...",
            prefix_icon=ft.Icons.SEARCH_ROUNDED,
            width=380,
            height=44,
            text_size=14,
            content_padding=ft.Padding.symmetric(horizontal=12, vertical=8),
            border_radius=12,
            filled=True,
            bgcolor=T["superficie"],
            border_color=T["borda"],
            focused_border_color=T["primaria"],
            on_change=realizar_busca,
        )

        topo_quadro = ft.Column(
            [
                ft.Row(
                    [
                        ft.Column([
                            ft.Text("Aparelhos", size=26, weight=ft.FontWeight.BOLD, color=T["texto"]),
                            resumo_quadro,
                        ], spacing=0, expand=True),
                        busca_quadro,
                    ],
                    vertical_alignment=ft.CrossAxisAlignment.CENTER,
                ),
            ],
            spacing=8,
        )

        # --------------------------------------------------------------
        # Tela interna de uma categoria ("Ver todos")
        # --------------------------------------------------------------
        def renderizar_categoria(status):
            nonlocal categoria_atual
            categoria_atual = status
            topo_quadro.visible = False

            cor, titulo, descricao, icone = status_info[status]

            busca_categoria = ft.TextField(
                hint_text=f"Pesquisar em {titulo.lower()}...",
                prefix_icon=ft.Icons.SEARCH_ROUNDED,
                expand=True,
                text_size=15,
            )

            lista_categoria = ft.Column(spacing=12)

            def atualizar_lista_categoria(e=None):
                termo = busca_categoria.value or ""
                itens = [
                    a for a in aparelhos
                    if status_real(a) == status and corresponde(a, termo)
                ]
                if not itens:
                    lista_categoria.controls = [
                        ft.Container(
                            content=ft.Column(
                                [
                                    ft.Icon(icone, size=50, color=T["apagado"]),
                                    ft.Text("Nenhum aparelho encontrado.", size=16, color=T["suave2"]),
                                ],
                                horizontal_alignment=ft.CrossAxisAlignment.CENTER,
                                spacing=8,
                            ),
                            padding=40,
                            alignment=ft.Alignment.CENTER,
                        )
                    ]
                else:
                    lista_categoria.controls = [montar_linha_aparelho(a, status) for a in itens]
                page.update()

            busca_categoria.on_change = atualizar_lista_categoria
            atualizar_categoria_aberta["fn"] = atualizar_lista_categoria
            atualizar_lista_categoria()

            area_principal.controls = [
                ft.Column(
                    [
                        ft.Row(
                            [
                                ft.IconButton(
                                    icon=ft.Icons.ARROW_BACK_ROUNDED,
                                    tooltip="Voltar ao quadro",
                                    on_click=lambda e: mostrar_inicio(),
                                ),
                                ft.Container(
                                    content=ft.Icon(icone, color=cor, size=28),
                                    width=52,
                                    height=52,
                                    border_radius=26,
                                    bgcolor=f"{cor}18",
                                    alignment=ft.Alignment.CENTER,
                                ),
                                ft.Column(
                                    [
                                        ft.Text(titulo, size=25, weight=ft.FontWeight.BOLD, color=T["texto"]),
                                        ft.Text(descricao.replace("\n", " "), size=13, color=T["suave"]),
                                    ],
                                    spacing=2,
                                    expand=True,
                                ),
                            ],
                            vertical_alignment=ft.CrossAxisAlignment.CENTER,
                        ),
                        busca_categoria,
                        lista_categoria,
                    ],
                    spacing=14,
                )
            ]
            page.update()

        def mostrar_inicio():
            nonlocal categoria_atual
            categoria_atual = None
            topo_quadro.visible = True
            area_principal.controls = [quadro]
            montar_quadro()

        area_principal = ft.Column([quadro], spacing=16)

        # Primeira abertura: monta o quadro sem chamar page.update() antes
        # de a página estar na tela.
        termo_busca["texto"] = ""
        por_status_inicial = {st: [] for st in STATUS_ORDER}
        for a in aparelhos:
            if status_real(a) in por_status_inicial:
                por_status_inicial[status_real(a)].append(a)
        quadro.controls = distribuir_colunas(
            [coluna_kanban(st, por_status_inicial[st], False) for st in STATUS_ORDER
             if categoria_ativa(st) or por_status_inicial[st]]
        )
        resumo_quadro.value = (
            f"{len(aparelhos)} aparelho(s) no total. "
            "Arraste um cartão para outra coluna para mudar o status."
        )

        return ft.Column(
            [
                topo_quadro,
                area_principal,
            ],
            spacing=10,
            expand=True,
            scroll=ft.ScrollMode.AUTO,
        )

    return pagina_aparelhos()
