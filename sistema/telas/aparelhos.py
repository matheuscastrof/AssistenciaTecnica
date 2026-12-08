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
import types
from telas import janela_aparelho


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
                avisar(page, "Cadastre um cliente antes de adicionar um aparelho.", erro=True)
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
                    avisar(page, str(erro), erro=True, atualizar=False)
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
                    avisar(page, "Selecione um cliente.", erro=True)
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
            avisar(page, f"{formatar_os(aparelho_id)} movida para {status_info[novo_status][1]}.", atualizar=False)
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
            avisar(page, mensagem, cor=cor_msg)

        # A janela do aparelho (detalhes, edição, orçamento) fica em telas/janela_aparelho.py.
        abrir_painel = janela_aparelho.criar(types.SimpleNamespace(
            page=page, aparelhos=aparelhos, status_info=status_info, status_real=status_real,
            painel_aberto=painel_aberto, mover_aparelho=mover_aparelho,
            recarregar_aparelhos=recarregar_aparelhos, dados_para_impressao=dados_para_impressao,
            imprimir_os=imprimir_os,
            montar_quadro=lambda: montar_quadro(),  # definida mais abaixo
        ))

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
