"""Tela Nota de Entrada: cadastro do cliente e do aparelho que chega na loja."""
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
    cartao = app.cartao
    navegar = app.navegar
    page = app.page
    titulo_secao = app.titulo_secao

    # ------------------------------------------------------------------
    # PÁGINA: NOTA DE ENTRADA
    # ------------------------------------------------------------------
    def pagina_nota_entrada():
        # O número da OS é baseado no ID AUTOINCREMENT da tabela aparelhos.
        # Assim, uma OS excluída nunca faz o número voltar a ser utilizado.
        numero_os = proximo_numero_os()

        # --- Dados do cliente ---
        # Mantemos os valores digitados através do on_change.
        # Em algumas versões do Flet, ler diretamente .value no clique
        # pode retornar o valor antigo do controle.
        valores_nota = {}

        def registrar_valor(e):
            label = getattr(e.control, "label", None)
            if label:
                valores_nota[label] = e.control.value or ""

        def campo_nota(label, **kwargs):
            controle = campo(label, **kwargs)

            # VISUAL: campos mais baixos e compactos somente na Nota de Entrada.
            controle.height = 48 if not kwargs.get("multiline") else 82
            controle.text_size = 15
            controle.content_padding = ft.Padding.symmetric(
                horizontal=10,
                vertical=7
            )

            # Enquanto digita, só guarda o valor. NÃO reescreve o campo a cada
            # tecla: ao digitar rápido, a versão em maiúsculo chegava atrasada e
            # apagava letras já digitadas ("samsung" virava "samug").
            # O texto vira maiúsculo ao sair do campo e, de qualquer forma,
            # é salvo em maiúsculo (maiusculo() em dados_nota).
            def transformar_maiusculo(e):
                registrar_valor(e)

            def maiusculo_ao_sair(e):
                texto = e.control.value or ""
                if texto != texto.upper():
                    e.control.value = texto.upper()
                    valores_nota[label] = e.control.value
                    e.control.update()

            controle.on_change = transformar_maiusculo
            controle.on_blur = maiusculo_ao_sair

            valores_nota[label] = ""

            return controle

        nome = campo_nota("Nome do cliente")
        telefone = campo_nota("Telefone")
        endereco = campo_nota("Endereço")
        whatsapp = campo_nota("WhatsApp")
        mascara_telefone(telefone, lambda v: valores_nota.__setitem__("Telefone", v))
        mascara_telefone(whatsapp, lambda v: valores_nota.__setitem__("WhatsApp", v))

        # --- Sugestões de clientes já cadastrados ---
        # Ao digitar o nome, mostra os clientes cujo nome contém as palavras
        # digitadas. Clicar em um deles preenche os dados do cliente na nota.
        clientes_cadastrados = list(listar_clientes())
        cliente_selecionado = {"id": None, "nome": ""}
        lista_sugestoes = ft.Column(spacing=0, tight=True)
        caixa_sugestoes = ft.Container(
            content=lista_sugestoes,
            visible=False,
            bgcolor=T["superficie"],
            border=ft.Border.all(1, T["primaria_borda"]),
            border_radius=8,
            padding=ft.Padding.symmetric(horizontal=4, vertical=4),
        )

        def escolher_cliente(cliente):
            def handler(e):
                for controle, coluna in (
                    (nome, "nome"),
                    (telefone, "telefone"),
                    (endereco, "endereco"),
                    (whatsapp, "whatsapp"),
                ):
                    if coluna in ("telefone", "whatsapp"):
                        controle.value = formatar_telefone(cliente[coluna])
                    else:
                        controle.value = maiusculo(cliente[coluna] or "")
                    valores_nota[controle.label] = controle.value
                cliente_selecionado["id"] = cliente["id"]
                cliente_selecionado["nome"] = nome.value
                lista_sugestoes.controls = []
                caixa_sugestoes.visible = False
                page.update()

            return handler

        def item_sugestao(cliente):
            detalhes = " · ".join(
                parte for parte in (
                    f"Tel: {cliente['telefone']}" if cliente["telefone"] else "",
                    f"WhatsApp: {cliente['whatsapp']}" if cliente["whatsapp"] else "",
                    cliente["endereco"] or "",
                ) if parte
            ) or "Sem outros dados cadastrados"
            return ft.Container(
                content=ft.Row(
                    [
                        ft.Icon(ft.Icons.PERSON_ROUNDED, size=18, color=T["primaria"]),
                        ft.Column(
                            [
                                ft.Text(cliente["nome"], size=14, weight=ft.FontWeight.BOLD, color=T["texto"]),
                                ft.Text(detalhes, size=11, color=T["suave"]),
                            ],
                            spacing=0,
                            expand=True,
                        ),
                    ],
                    spacing=10,
                ),
                padding=ft.Padding.symmetric(horizontal=10, vertical=6),
                border_radius=6,
                ink=True,
                on_click=escolher_cliente(cliente),
            )

        def atualizar_sugestoes(texto):
            # Se o nome foi alterado depois de escolher um cliente,
            # a nota volta a ser de um cliente novo.
            if cliente_selecionado["id"] and texto != cliente_selecionado["nome"]:
                cliente_selecionado["id"] = None
            encontrados = (
                [] if cliente_selecionado["id"]
                else filtrar_clientes(clientes_cadastrados, texto)
            )
            lista_sugestoes.controls = [item_sugestao(c) for c in encontrados]
            caixa_sugestoes.visible = bool(encontrados)
            page.update()

        transformar_nome_maiusculo = nome.on_change

        def nome_mudou(e):
            transformar_nome_maiusculo(e)
            atualizar_sugestoes(e.control.value or "")

        nome.on_change = nome_mudou

        bloco_cliente = cartao(
            titulo_secao("Dados do Cliente"),
            ft.Column(
                [
                    ft.Row(
                        [nome, telefone],
                        spacing=8,
                    ),
                    caixa_sugestoes,
                    ft.Row(
                        [endereco, whatsapp],
                        spacing=8,
                    ),
                ],
                spacing=8,
            ),
            padding=10,
        )

        # --- Dados do aparelho ---
        marca = campo_nota("Marca do dispositivo")
        modelo = campo_nota("Modelo do dispositivo")
        senha = campo_nota("Senha", password=True)
        acessorios = campo_nota("Acessórios")

        # --- Sugestões de modelos (marca, nome ou código, ex.: "xt2081") ---
        def modelo_escolhido():
            valores_nota[marca.label] = marca.value
            valores_nota[modelo.label] = modelo.value

        caixa_modelos = sugestoes_de_modelo(page, marca, modelo, ao_escolher=modelo_escolhido)

        bloco_aparelho = cartao(
            titulo_secao("Dados do Aparelho"),
            ft.Column(
                [
                    ft.Row(
                        [marca, modelo],
                        spacing=8,
                    ),
                    caixa_modelos,
                    ft.Row(
                        [senha, acessorios],
                        spacing=8,
                    ),
                ],
                spacing=8,
            ),
            padding=10,
        )

        # --- Defeitos (checkboxes) ---
        lista_defeitos = [
            "Alto-falante",
            "Bateria",
            "Carcaça quebrada",
            "Conector USB",
            "Conta Google",
            "Display",
            "Formatação",
            "Microfone",
            "Molhou",
            "Não liga",
            "Software",
            "Tela trincada",
            "Touch",
        ]

        # Guarda os defeitos através do próprio evento do Checkbox.
        # O Flet envia e.data como "true"/"false" no evento on_change.
        defeitos_selecionados = {d: False for d in lista_defeitos}

        texto_defeitos_selecionados = ft.Text(
            "Nenhum defeito selecionado",
            size=14,
            color=T["suave"],
        )

        # --- "Outros": campo livre para escrever o defeito ---
        outro_defeito = {"marcado": False}
        campo_outro_defeito = campo_nota("Descreva o outro defeito")
        campo_outro_defeito.visible = False
        campo_outro_defeito.expand = True

        def defeitos_finais():
            """Defeitos marcados + o texto de "Outros" (se marcado e preenchido)."""
            itens = [d for d in lista_defeitos if defeitos_selecionados.get(d, False)]
            if outro_defeito["marcado"]:
                texto = (valores_nota.get(campo_outro_defeito.label) or campo_outro_defeito.value or "").strip()
                if texto:
                    itens.append(texto)
            return itens

        def atualizar_resumo_defeitos():
            itens = defeitos_finais()
            texto_defeitos_selecionados.value = (
                "Selecionados: " + ", ".join(itens) if itens else "Nenhum defeito selecionado"
            )

        async def outros_mudou(e):
            valor = str(getattr(e, "data", "")).lower()
            if valor in ("true", "1"):
                marcado = True
            elif valor in ("false", "0"):
                marcado = False
            else:
                marcado = bool(getattr(e.control, "value", False))
            outro_defeito["marcado"] = marcado
            campo_outro_defeito.visible = marcado
            atualizar_resumo_defeitos()
            page.update()
            if marcado:  # já deixa o cursor no campo para escrever
                try:
                    foco = campo_outro_defeito.focus()
                    if hasattr(foco, "__await__"):
                        await foco
                except Exception:
                    pass

        check_outros = ft.Checkbox(
            label="Outros",
            value=False,
            label_style=ft.TextStyle(size=14),
            on_change=outros_mudou,
        )

        maiusculo_outro = campo_outro_defeito.on_change

        def outro_digitado(e):
            maiusculo_outro(e)
            atualizar_resumo_defeitos()
            texto_defeitos_selecionados.update()

        campo_outro_defeito.on_change = outro_digitado

        def atualizar_um_defeito(defeito):
            def handler(e):
                # e.data é a forma mais confiável de obter o novo estado
                # do Checkbox no evento do Flet.
                valor = str(getattr(e, "data", "")).lower()
                if valor in ("true", "1"):
                    marcado = True
                elif valor in ("false", "0"):
                    marcado = False
                else:
                    marcado = bool(getattr(e.control, "value", False))

                defeitos_selecionados[defeito] = marcado
                atualizar_resumo_defeitos()
                page.update()

            return handler

        checks_defeitos = [
            ft.Checkbox(
                label=defeito,
                value=False,
                label_style=ft.TextStyle(size=14),
                on_change=atualizar_um_defeito(defeito),
            )
            for defeito in lista_defeitos
        ]

        # VISUAL: 3 colunas montadas à mão (Display e Touch um embaixo do outro).
        # "Outros" fica sempre por último.
        por_nome = dict(zip(lista_defeitos, checks_defeitos))
        colunas_defeitos = [
            ["Alto-falante", "Bateria", "Carcaça quebrada", "Conector USB", "Conta Google"],
            ["Display", "Touch", "Tela trincada", "Formatação", "Software"],
            ["Microfone", "Molhou", "Não liga"],
        ]
        coluna_defeitos_1, coluna_defeitos_2, coluna_defeitos_3 = [
            ft.Column([por_nome[n] for n in nomes], spacing=2, expand=1) for nomes in colunas_defeitos
        ]
        coluna_defeitos_3.controls.append(check_outros)

        linhas_defeitos = [
            ft.Row(
                [
                    coluna_defeitos_1,
                    coluna_defeitos_2,
                    coluna_defeitos_3,
                ],
                spacing=15,
                vertical_alignment=ft.CrossAxisAlignment.START,
            )
        ]

        bloco_defeitos = cartao(
            titulo_secao("Defeito Relatado"),
            *linhas_defeitos,
            campo_outro_defeito,
            texto_defeitos_selecionados,
            padding=10,
        )

       # --- Serviço autorizado / Valor / Orçamento ---

        campo_servico = campo_nota("Serviço realizado")
        campo_valor = campo_nota("Valor (R$)", largura=220)

        servico_autorizado_marcado = False
        orcamento_marcado = False
        incluir_senha_pdf_marcado = False


        def mudou_autorizado(e):
            nonlocal servico_autorizado_marcado


            servico_autorizado_marcado = str(e.data).lower() == "true"


        def mudou_orcamento(e):
            nonlocal orcamento_marcado

    
            orcamento_marcado = str(e.data).lower() == "true"

        def mudou_incluir_senha_pdf(e):
            nonlocal incluir_senha_pdf_marcado
            incluir_senha_pdf_marcado = str(e.data).lower() == "true"

           


        check_autorizado = ft.Checkbox(
            label="Serviço Autorizado",
            value=False,
            on_change=mudou_autorizado,
        )

        check_orcamento = ft.Checkbox(
            label="Orçamento",
            value=False,
            on_change=mudou_orcamento,
        )
        check_incluir_senha_pdf = ft.Checkbox(
            label="Incluir senha no PDF",
            value=False,
            on_change=mudou_incluir_senha_pdf,
        )


        bloco_servico = cartao(
            titulo_secao("Serviço"),
            ft.Column(
                [
                    campo_servico,
                    ft.Row(
                        [campo_valor, check_autorizado, check_orcamento, check_incluir_senha_pdf],
                        spacing=8,
                        vertical_alignment=ft.CrossAxisAlignment.CENTER,
                    ),
                ],
                spacing=8,
            ),
            padding=10,
        )

        # --- Relatório técnico / Observações ---
        relatorio_tecnico = campo_nota(
            "Relatório Técnico", multiline=True, min_lines=5, max_lines=7
        )
        observacoes = campo_nota(
            "Observações", multiline=True, min_lines=5, max_lines=7
        )

        bloco_relatorio = cartao(
            ft.Row(
                [
                    ft.Column(
                        [titulo_secao("Relatório Técnico"), relatorio_tecnico],
                        expand=1,
                        spacing=4,
                    ),
                    ft.Column(
                        [titulo_secao("Observações"), observacoes],
                        expand=1,
                        spacing=4,
                    ),
                ],
                spacing=10,
                vertical_alignment=ft.CrossAxisAlignment.START,
            ),
            padding=10,
        )

        # --- Assinaturas ---
        def linha_assinatura(rotulo):
            return ft.Column(
                [
                    ft.Container(
                        height=38,
                        border=ft.Border.only(
                            bottom=ft.BorderSide(1, T["suave2"])
                        ),
                    ),
                    ft.Text(
                        rotulo,
                        size=10,
                        color=T["suave"],
                        text_align=ft.TextAlign.CENTER,
                    ),
                ],
                spacing=6,
                expand=1,
            )

        bloco_assinaturas = cartao(
            ft.Row(
                [
                    linha_assinatura("Assinatura do Técnico"),
                    linha_assinatura("Assinatura do Cliente"),
                ],
                spacing=20,
            ),
            padding=8,
        )

        # --- Botões de ação ---
        def salvar_click(e):
            # O nome também é recuperado do dicionário atualizado pelo on_change.
            nome_cliente = (
                valores_nota.get("Nome do cliente")
                or nome.value
                or ""
            ).strip()

            if not nome_cliente:
                snack_erro = ft.SnackBar(
                    ft.Text("Informe ao menos o nome do cliente."),
                    bgcolor="#E5484D",
                    open=True,
                )
                page.overlay.append(snack_erro)
                page.update()
                return

            # Usa os valores capturados pelos eventos on_change.
            # O fallback para .value mantém compatibilidade com versões
            # do Flet em que o controle já esteja sincronizado.
            def valor_campo(controle):
                return valores_nota.get(
                    controle.label,
                    controle.value or ""
                ) or ""

            # Usa o estado que foi registrado pelo evento on_change.
            # Não dependemos de checkbox.value neste momento.
            defeitos_marcados = defeitos_finais()

            # Regra da Nota de Entrada:
            # Serviço Autorizado SEMPRE manda para Aguardando Peça.
            # Orçamento manda para Em Orçamento somente quando autorizado não está marcado.
            dados_nota = {
        "nome": maiusculo(nome_cliente),
        "telefone": formatar_telefone(valor_campo(telefone)),
        "endereco": maiusculo(valor_campo(endereco)),
        "whatsapp": formatar_telefone(valor_campo(whatsapp)),
        "marca": maiusculo(valor_campo(marca)),
        "modelo": maiusculo(valor_campo(modelo)),
        "senha": maiusculo(valor_campo(senha)),
        "acessorios": maiusculo(valor_campo(acessorios)),
        "defeitos": maiusculo(", ".join(defeitos_marcados)),
        "servico": maiusculo(valor_campo(campo_servico)),
        "autorizado": servico_autorizado_marcado,
        "valor": valor_campo(campo_valor),  # mantém números
        "orcamento": orcamento_marcado,
        "relatorio": maiusculo(valor_campo(relatorio_tecnico)),
        "observacoes": maiusculo(valor_campo(observacoes)),
        "incluir_senha_pdf": incluir_senha_pdf_marcado,
        "cliente_id": cliente_selecionado["id"],
    }

            # Regra DEFINITIVA da Nota de Entrada:
            # se o checkbox Serviço Autorizado estiver marcado,
            # o aparelho será gravado como Aguardando Peça.
            if servico_autorizado_marcado:
                dados_nota["status"] = "aguardando_peca"

            elif orcamento_marcado:
                dados_nota["status"] = "em_orcamento"

            else:
                dados_nota["status"] = "aguardando_autorizacao"

        
            salvar_nota(dados_nota)

            snack = ft.SnackBar(
                ft.Text("Nota de entrada salva com sucesso!"),
                bgcolor="#22A559",
                open=True,
            )
            page.overlay.append(snack)

            # Limpa os campos antes de reconstruir a página.
            limpar_click(None)

            # Recarrega a lista diretamente do SQLite.
            navegar("aparelhos")

            page.update()

        def limpar_click(e):
            nonlocal servico_autorizado_marcado, orcamento_marcado, incluir_senha_pdf_marcado
            valores_nota.clear()
            cliente_selecionado["id"] = None
            cliente_selecionado["nome"] = ""
            lista_sugestoes.controls = []
            caixa_sugestoes.visible = False
            caixa_modelos.esconder()

            controles = [
                nome, telefone, endereco, whatsapp,
                marca, modelo, senha, acessorios,
                campo_servico, campo_valor,
                relatorio_tecnico, observacoes,
            ]

            for c in controles:
                c.value = ""
                valores_nota[c.label] = ""

            for c in checks_defeitos:
                c.value = False

            for defeito in defeitos_selecionados:
                defeitos_selecionados[defeito] = False

            check_outros.value = False
            outro_defeito["marcado"] = False
            campo_outro_defeito.value = ""
            valores_nota[campo_outro_defeito.label] = ""
            campo_outro_defeito.visible = False

            texto_defeitos_selecionados.value = "Nenhum defeito selecionado"

            check_autorizado.value = False
            check_orcamento.value = False
            check_incluir_senha_pdf.value = False
            servico_autorizado_marcado = False
            orcamento_marcado = False
            incluir_senha_pdf_marcado = False
            # servico_autorizado_marcado["valor"] = False
            # orcamento_marcado["valor"] = False

            if e is not None:
                page.update()

        def salvar_e_imprimir_click(e):
            # Primeiro salva exatamente os mesmos dados da Nota de Entrada.
            nome_cliente = (
                valores_nota.get("Nome do cliente")
                or nome.value
                or ""
            ).strip()

            if not nome_cliente:
                snack_erro = ft.SnackBar(
                    ft.Text("Informe ao menos o nome do cliente."),
                    bgcolor="#E5484D",
                    open=True,
                )
                page.overlay.append(snack_erro)
                page.update()
                return

            def valor_campo(controle):
                return valores_nota.get(
                    controle.label, controle.value or ""
                ) or ""

            defeitos_marcados = defeitos_finais()

            dados_nota = {
        "nome": maiusculo(nome_cliente),
        "telefone": formatar_telefone(valor_campo(telefone)),
        "endereco": maiusculo(valor_campo(endereco)),
        "whatsapp": formatar_telefone(valor_campo(whatsapp)),
        "marca": maiusculo(valor_campo(marca)),
        "modelo": maiusculo(valor_campo(modelo)),
        "senha": maiusculo(valor_campo(senha)),
        "acessorios": maiusculo(valor_campo(acessorios)),
        "defeitos": maiusculo(", ".join(defeitos_marcados)),
        "servico": maiusculo(valor_campo(campo_servico)),
        "autorizado": servico_autorizado_marcado,
        "valor": valor_campo(campo_valor),  # mantém números
        "orcamento": orcamento_marcado,
        "relatorio": maiusculo(valor_campo(relatorio_tecnico)),
        "observacoes": maiusculo(valor_campo(observacoes)),
        "incluir_senha_pdf": incluir_senha_pdf_marcado,
        "cliente_id": cliente_selecionado["id"],
    }
            if servico_autorizado_marcado:
                dados_nota["status"] = "aguardando_peca"
            elif orcamento_marcado:
                dados_nota["status"] = "em_orcamento"
            else:
                dados_nota["status"] = "aguardando_autorizacao"

            salvar_nota(dados_nota)
            imprimir_nota_entrada(dados_nota, numero_os)

            snack = ft.SnackBar(
                ft.Text(f"OS {int(numero_os):04d} salva e arquivo de impressão aberto."),
                bgcolor="#22A559",
                open=True,
            )
            page.overlay.append(snack)
            limpar_click(None)
            navegar("aparelhos")
            page.update()

        botoes = ft.Row(
            [
                ft.OutlinedButton("Limpar", height=38, on_click=limpar_click),
                ft.ElevatedButton(
                    "Salvar Nota de Entrada",
                    height=38,
                    bgcolor=T["primaria"],
                    color="white",
                    on_click=salvar_click,
                ),
                ft.ElevatedButton(
                    "Salvar e Imprimir",
                    height=38,
                    icon=ft.Icons.PRINT_OUTLINED,
                    bgcolor="#22A559",
                    color="white",
                    on_click=salvar_e_imprimir_click,
                ),
            ],
            alignment=ft.MainAxisAlignment.END,
            spacing=10,
        )

        return ft.Column(
            [
                ft.Row(
                    [
                        ft.Column(
                            [
                                ft.Text(
                                    "Nota de Entrada",
                                    size=20,
                                    weight=ft.FontWeight.BOLD,
                                    color=T["texto"],
                                ),
                                ft.Text(
                                    "Preencha os dados abaixo para registrar a entrada do aparelho.",
                                    size=11,
                                    color=T["suave"],
                                ),
                            ],
                            spacing=2,
                            expand=True,
                        ),
                        ft.Container(
                            content=ft.Column(
                                [
                                    ft.Text(
                                        "NÚMERO DA OS",
                                        size=10,
                                        weight=ft.FontWeight.BOLD,
                                        color=T["suave"],
                                        text_align=ft.TextAlign.RIGHT,
                                    ),
                                    ft.Text(
                                        formatar_os(numero_os),
                                        size=24,
                                        weight=ft.FontWeight.BOLD,
                                        color=T["primaria"],
                                        text_align=ft.TextAlign.RIGHT,
                                    ),
                                ],
                                spacing=0,
                                horizontal_alignment=ft.CrossAxisAlignment.END,
                            ),
                            padding=ft.Padding.symmetric(horizontal=16, vertical=10),
                            bgcolor=T["primaria_fundo"],
                            border_radius=10,
                            border=ft.Border.all(1, T["primaria_borda"]),
                        ),
                    ],
                    vertical_alignment=ft.CrossAxisAlignment.CENTER,
                ),
                ft.Container(height=4),
                bloco_cliente,
                bloco_aparelho,
                bloco_defeitos,
                bloco_servico,
                bloco_relatorio,
                bloco_assinaturas,
                botoes,
            ],
            spacing=7,
            scroll=ft.ScrollMode.AUTO,
            expand=True,
        )

    return pagina_nota_entrada()
