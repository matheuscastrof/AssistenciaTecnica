"""Janela do aparelho: detalhes, histórico, edição, orçamento, WhatsApp e entrega."""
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
from whatsapp import *


def criar(ctx):
    """Devolve abrir_painel(a, editando=False, orcamento=False) ligada à tela Aparelhos (ctx)."""
    page = ctx.page
    aparelhos = ctx.aparelhos
    status_info = ctx.status_info
    status_real = ctx.status_real
    painel_aberto = ctx.painel_aberto
    mover_aparelho = ctx.mover_aparelho
    recarregar_aparelhos = ctx.recarregar_aparelhos
    montar_quadro = ctx.montar_quadro
    dados_para_impressao = ctx.dados_para_impressao
    imprimir_os = ctx.imprimir_os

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
                avisar(page, msg, cor=cor_msg, atualizar=False)
            reabrir_atualizado()

        def conversar_whatsapp(e=None):
            if numero_whatsapp:
                abrir_whatsapp(numero_whatsapp, mensagem_whatsapp(a, nome_cliente, status_real(a)))
            else:
                avisar(page, ("Este cliente não tem WhatsApp nem telefone cadastrado. "
                            "Clique em Editar para adicionar o número."), erro=True)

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
                avisar(page, "Informe o valor do orçamento antes de enviar.", erro=True)
                return
            if enviar and not numero_whatsapp:
                avisar(page, ("Este cliente não tem WhatsApp nem telefone. O orçamento não foi enviado; "
                            "cadastre o número em Editar ou use Salvar orçamento."), erro=True)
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
            avisar(page, texto, atualizar=False)
            reabrir_atualizado()

        def reenviar_orcamento(e=None):
            """Abre o WhatsApp com o orçamento já salvo (mesma mensagem do envio)."""
            if not (a["valor"] or "").strip():
                avisar(page, "Este aparelho ainda não tem valor de orçamento. Use Editar orçamento.", erro=True)
                return
            if not numero_whatsapp:
                avisar(page, ("Este cliente não tem WhatsApp nem telefone cadastrado. "
                            "Clique em Editar para adicionar o número."), erro=True)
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
                avisar(page, str(erro), erro=True)
                return
            dialogo.open = False
            recarregar_aparelhos()
            avisar(page, f"{formatar_os(a['id'])} atualizada.", atualizar=False)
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

    return abrir_painel
