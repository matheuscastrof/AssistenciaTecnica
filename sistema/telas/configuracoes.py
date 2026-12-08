"""Tela Configurações: dados da loja, logo, aparência e categorias."""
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
    atualizar_identidade_loja = app.atualizar_identidade_loja
    campo = app.campo
    cartao = app.cartao
    page = app.page
    recarregar_aparencia = app.recarregar_aparencia
    titulo_secao = app.titulo_secao

    # ------------------------------------------------------------------
    # PÁGINA: CONFIGURAÇÕES DA LOJA
    # ------------------------------------------------------------------
    

    def pagina_configuracoes():
        config = obter_configuracoes()

        # ----------------------------------------------------------
        # CAMPOS
        # ----------------------------------------------------------
        nome_loja_f = campo("Nome da loja")
        endereco_f = campo("Endereço")
        telefone_f = campo("Telefone")
        whatsapp_f = campo("Número de WhatsApp")
        instagram_f = campo("@ do Instagram")

        # ----------------------------------------------------------
        # CARREGA OS DADOS SALVOS
        # ----------------------------------------------------------
        nome_loja_f.value = config.get("nome_loja") or ""
        endereco_f.value = config.get("endereco") or ""
        telefone_f.value = config.get("telefone") or ""
        whatsapp_f.value = config.get("whatsapp") or ""
        instagram_f.value = config.get("instagram") or ""

        # ----------------------------------------------------------
        # GUARDA OS VALORES DIGITADOS
        #
        # Isso evita depender somente de .value no momento em que
        # o botão Salvar é pressionado.
        # ----------------------------------------------------------
        valores_config = {
            "nome_loja": nome_loja_f.value or "",
            "endereco": endereco_f.value or "",
            "telefone": telefone_f.value or "",
            "whatsapp": whatsapp_f.value or "",
            "instagram": instagram_f.value or "",
        }

        def registrar_config(e):
            if e.control == nome_loja_f:
                valores_config["nome_loja"] = e.control.value or ""

            elif e.control == endereco_f:
                valores_config["endereco"] = e.control.value or ""

            elif e.control == telefone_f:
                valores_config["telefone"] = e.control.value or ""

            elif e.control == whatsapp_f:
                valores_config["whatsapp"] = e.control.value or ""

            elif e.control == instagram_f:
                valores_config["instagram"] = e.control.value or ""

        # Registra qualquer alteração feita pelo usuário.
        nome_loja_f.on_change = registrar_config
        endereco_f.on_change = registrar_config
        telefone_f.on_change = registrar_config
        whatsapp_f.on_change = registrar_config
        mascara_telefone(telefone_f, lambda v: valores_config.__setitem__("telefone", v))
        mascara_telefone(whatsapp_f, lambda v: valores_config.__setitem__("whatsapp", v))
        instagram_f.on_change = registrar_config

        # ----------------------------------------------------------
        # LOGO
        # ----------------------------------------------------------
        logo_path_atual = [config.get("logo_path") or ""]
        # Imagem escolhida que ainda não foi salva (só vale ao clicar em Salvar).
        logo_pendente = [None]

        logo_info = ft.Text(
            os.path.basename(logo_path_atual[0])
            if logo_path_atual[0]
            else "Nenhuma logo selecionada",
            size=12,
            color=T["suave"],
        )

        preview_logo = ft.Container(
            width=90,
            height=90,
            bgcolor=T["fundo"],
            border_radius=12,
            border=ft.Border.all(1, T["borda"]),
            alignment=ft.Alignment.CENTER,
        )

        # ----------------------------------------------------------
        # ATUALIZA PRÉVIA DA LOGO
        # ----------------------------------------------------------
        def atualizar_preview(caminho, pendente=None):
            caminho_fisico = pendente or caminho_logo(banco.PASTA_DADOS, caminho)
            preview_logo.content = (
                ft.Image(
                    src=caminho_fisico,
                    width=78,
                    height=78,
                    fit=ft.BoxFit.CONTAIN,
                )
                if caminho_fisico
                else ft.Icon(
                    ft.Icons.IMAGE_OUTLINED,
                    size=40,
                    color=T["suave2"],
                )
            )

            if pendente:
                logo_info.value = f"{os.path.basename(pendente)} • clique em Salvar para aplicar"
                logo_info.color = "#D97706"
            else:
                logo_info.value = (
                    os.path.basename(caminho)
                    if caminho_fisico
                    else "Nenhuma logo selecionada"
                )
                logo_info.color = T["suave"]

            page.update()

        atualizar_preview(logo_path_atual[0])

        # ----------------------------------------------------------
        # SELECIONAR LOGO
        # ----------------------------------------------------------
      
        async def selecionar_logo(e):
            try:
                arquivos = await file_picker.pick_files(
                    dialog_title="Selecione a logo da loja",
                    allow_multiple=False,
                    file_type=ft.FilePickerFileType.IMAGE,
                )

                if not arquivos:
                    return

                arquivo = arquivos[0]
                caminho_origem = arquivo.path

                if not caminho_origem or not os.path.isfile(caminho_origem):
                    raise FileNotFoundError(
                        "Não foi possível acessar a imagem selecionada."
                    )

                # Só mostra a prévia aqui; a logo do sistema muda ao clicar em Salvar.
                logo_pendente[0] = caminho_origem
                atualizar_preview(logo_path_atual[0], pendente=caminho_origem)

            except Exception as erro:
                page.overlay.append(
                    ft.SnackBar(
                        ft.Text(
                            f"Erro ao abrir a imagem: {erro}"
                        ),
                        bgcolor="#E5484D",
                        open=True,
                    )
                )

                page.update()



        # ----------------------------------------------------------
        # FILE PICKER
        # ----------------------------------------------------------
        file_picker = ft.FilePicker()
        page.services.append(file_picker)

        # ----------------------------------------------------------
        # SALVAR CONFIGURAÇÕES
        # ----------------------------------------------------------
        def salvar_config_click(e):

            # Usa os valores registrados pelos on_change.
            nome_loja = (
                valores_config["nome_loja"] or ""
            ).strip()

            endereco = (
                valores_config["endereco"] or ""
            ).strip()

            telefone = (
                formatar_telefone(valores_config["telefone"])
            ).strip()

            whatsapp = (
                formatar_telefone(valores_config["whatsapp"])
            ).strip()

            instagram = (
                valores_config["instagram"] or ""
            ).strip()

            # Nome da loja é obrigatório.
            if not nome_loja:
                page.overlay.append(
                    ft.SnackBar(
                        ft.Text(
                            "Informe o nome da loja."
                        ),
                        bgcolor="#E5484D",
                        open=True,
                    )
                )

                page.update()
                return

            # ------------------------------------------------------
            # SALVA OS DADOS (e a logo nova, se foi escolhida uma)
            # ------------------------------------------------------
            logo_anterior = logo_path_atual[0]
            logo_para_salvar = logo_anterior
            if logo_pendente[0]:
                try:
                    logo_para_salvar = salvar_logo(banco.PASTA_DADOS, logo_pendente[0])
                except Exception as erro:
                    page.overlay.append(ft.SnackBar(
                        ft.Text(f"Erro ao salvar a logo: {erro}"), bgcolor="#E5484D", open=True,
                    ))
                    page.update()
                    return

            salvar_configuracoes(
                nome_loja,
                endereco,
                telefone,
                whatsapp,
                instagram,
                logo_para_salvar,
            )

            if logo_pendente[0]:
                if logo_anterior and logo_anterior != logo_para_salvar:
                    remover_logo_gerenciada(banco.PASTA_DADOS, logo_anterior)
                logo_pendente[0] = None

            # ------------------------------------------------------
            # LÊ NOVAMENTE DO BANCO
            #
            # Assim confirmamos que os valores gravados são os que
            # serão utilizados pelo restante do sistema.
            # ------------------------------------------------------
            config_salva = obter_configuracoes()

            valores_config["nome_loja"] = (
                config_salva.get("nome_loja") or ""
            )

            valores_config["endereco"] = (
                config_salva.get("endereco") or ""
            )

            valores_config["telefone"] = (
                config_salva.get("telefone") or ""
            )

            valores_config["whatsapp"] = (
                config_salva.get("whatsapp") or ""
            )

            valores_config["instagram"] = (
                config_salva.get("instagram") or ""
            )

            logo_path_atual[0] = (
                config_salva.get("logo_path") or ""
            )

            # ------------------------------------------------------
            # ATUALIZA OS CAMPOS NA TELA
            # ------------------------------------------------------
            nome_loja_f.value = valores_config["nome_loja"]
            endereco_f.value = valores_config["endereco"]
            telefone_f.value = valores_config["telefone"]
            whatsapp_f.value = valores_config["whatsapp"]
            instagram_f.value = valores_config["instagram"]

            # Atualiza menu lateral e a prévia (agora com a logo salva).
            atualizar_preview(logo_path_atual[0])
            atualizar_identidade_loja()

            page.overlay.append(
                ft.SnackBar(
                    ft.Text(
                        "Configurações da loja salvas com sucesso!"
                    ),
                    bgcolor="#22A559",
                    open=True,
                )
            )

            page.update()

        # ----------------------------------------------------------
        # REMOVER LOGO
        # ----------------------------------------------------------
        def remover_logo(e):
            nonlocal logo_path_atual

            logo_pendente[0] = None
            logo_atual = logo_path_atual[0]
            remover_logo_gerenciada(banco.PASTA_DADOS, logo_atual)

            logo_path_atual[0] = ""

            # Salva os dados atuais sem a logo.
            salvar_configuracoes(
                valores_config["nome_loja"] or "",
                valores_config["endereco"] or "",
                formatar_telefone(valores_config["telefone"]),
                formatar_telefone(valores_config["whatsapp"]),
                valores_config["instagram"] or "",
                "",
            )

            atualizar_preview("")

            atualizar_identidade_loja()

            page.overlay.append(
                ft.SnackBar(
                    ft.Text("Logo removida."),
                    bgcolor="#22A559",
                    open=True,
                )
            )

            page.update()

        # ----------------------------------------------------------
        # APARÊNCIA E CATEGORIAS (só valem ao clicar em "Salvar aparência")
        # ----------------------------------------------------------
        import copy

        prefs_edit = copy.deepcopy(dict(PREFERENCIAS))
        contagem_status = contar_aparelhos_por_status()
        area_tema = ft.Row(spacing=12)
        area_cores = ft.Row(spacing=8, wrap=True, run_spacing=8)
        campo_cor = ft.TextField(
            label="Cor (hex)", value=prefs_edit["cor_primaria"], width=130, dense=True,
            text_size=13, border_radius=8,
        )
        lista_categorias = ft.Column(spacing=6)
        # Categoria desativada que tinha aparelhos -> para onde eles vão ao salvar.
        movimentos = {}

        def destino_final(st):
            vistos = set()
            while st in movimentos and st not in vistos:
                vistos.add(st)
                st = movimentos[st]
            return st

        def qtd_na_categoria(st):
            """Aparelhos que estarão nesta categoria depois de salvar."""
            if st in movimentos:
                return 0
            return sum(n for origem, n in contagem_status.items() if destino_final(origem) == st)
        aviso_aparencia = ft.Text("", size=12, color="#D97706", weight=ft.FontWeight.BOLD)

        def marcar_pendente():
            aviso_aparencia.value = "Alterações não salvas • clique em Salvar aparência para aplicar"

        def bolinha(cor, selecionada, ao_clicar, tamanho=30, dica=None):
            return ft.Container(
                width=tamanho, height=tamanho, border_radius=tamanho / 2, bgcolor=cor,
                border=ft.Border.all(3, T["texto"]) if selecionada else ft.Border.all(1, T["borda"]),
                alignment=ft.Alignment.CENTER,
                content=ft.Icon(ft.Icons.CHECK_ROUNDED, size=tamanho * 0.55, color="white") if selecionada else None,
                on_click=ao_clicar, tooltip=dica or cor, ink=True,
            )

        def opcao_tema(valor, titulo, icone, fundo, texto):
            ativo = prefs_edit["tema"] == valor
            return ft.Container(
                content=ft.Row(
                    [
                        ft.Container(
                            content=ft.Icon(icone, size=22, color=texto),
                            width=44, height=44, border_radius=10, bgcolor=fundo,
                            border=ft.Border.all(1, "#D5D9E2"), alignment=ft.Alignment.CENTER,
                        ),
                        ft.Column(
                            [
                                ft.Text(titulo, size=14, weight=ft.FontWeight.BOLD, color=T["texto"]),
                                ft.Text("Em uso" if PREFERENCIAS["tema"] == valor else "", size=11, color=T["suave"]),
                            ],
                            spacing=0,
                        ),
                    ],
                    spacing=12,
                ),
                padding=ft.Padding.symmetric(horizontal=14, vertical=10),
                border_radius=12,
                border=ft.Border.all(2 if ativo else 1, T["primaria"] if ativo else T["borda"]),
                bgcolor=T["primaria_fundo"] if ativo else T["superficie"],
                width=220,
                ink=True,
                on_click=lambda e, v=valor: escolher_tema(v),
            )

        def desenhar_aparencia():
            area_tema.controls = [
                opcao_tema("claro", "Claro", ft.Icons.LIGHT_MODE_ROUNDED, "#FFFFFF", "#F39A16"),
                opcao_tema("escuro", "Escuro", ft.Icons.DARK_MODE_ROUNDED, "#1C1F27", "#C9D2FF"),
            ]
            area_cores.controls = [
                bolinha(c, c == prefs_edit["cor_primaria"], lambda e, c=c: escolher_cor_primaria(c))
                for c in CORES_SUGERIDAS
            ]
            campo_cor.value = prefs_edit["cor_primaria"]
            lista_categorias.controls = [linha_categoria(st) for st in STATUS_ORDER]

        def atualizar_aparencia():
            desenhar_aparencia()
            page.update()

        def escolher_tema(valor):
            prefs_edit["tema"] = valor
            marcar_pendente()
            atualizar_aparencia()

        def escolher_cor_primaria(cor):
            prefs_edit["cor_primaria"] = cor
            marcar_pendente()
            atualizar_aparencia()

        def cor_digitada(e):
            cor = cor_valida(campo_cor.value)
            if cor:
                prefs_edit["cor_primaria"] = cor
                marcar_pendente()
                atualizar_aparencia()

        campo_cor.on_submit = cor_digitada
        campo_cor.on_blur = cor_digitada

        def cor_da_categoria(st):
            return prefs_edit["cores_categorias"].get(st) or CORES_STATUS_PADRAO[st]

        def alternar_categoria(st, ligar):
            desativadas = prefs_edit["categorias_desativadas"]
            qtd = qtd_na_categoria(st)
            if not ligar and qtd:
                perguntar_destino(st, qtd)
            elif ligar and st in desativadas:
                desativadas.remove(st)
                movimentos.pop(st, None)
                marcar_pendente()
            elif not ligar and st not in desativadas:
                desativadas.append(st)
                marcar_pendente()
            atualizar_aparencia()

        def perguntar_destino(st, qtd):
            """Desativar categoria com aparelhos: escolher para onde movê-los."""
            opcoes = [
                x for x in STATUS_ORDER
                if x != st and x not in prefs_edit["categorias_desativadas"]
            ]
            padrao = next((x for x in ("em_orcamento", "aguardando_peca", "em_manutencao") if x in opcoes), opcoes[0])
            escolha = ft.Dropdown(
                label="Mover os aparelhos para",
                value=padrao,
                options=[ft.dropdown.Option(x, STATUS_INFO[x][1]) for x in opcoes],
                width=320,
            )

            def confirmar(e=None):
                movimentos[st] = escolha.value or padrao
                if st not in prefs_edit["categorias_desativadas"]:
                    prefs_edit["categorias_desativadas"].append(st)
                dialogo_mover.open = False
                marcar_pendente()
                atualizar_aparencia()

            def cancelar(e=None):
                dialogo_mover.open = False
                atualizar_aparencia()

            dialogo_mover = ft.AlertDialog(
                modal=True,
                title=ft.Text(f"Desativar \"{STATUS_INFO[st][1]}\"", size=17, weight=ft.FontWeight.BOLD),
                content=ft.Column(
                    [
                        ft.Text(
                            f"Essa categoria tem {qtd} aparelho(s). Para desativá-la, escolha para qual "
                            "categoria eles vão. A mudança fica no histórico de cada aparelho e só é feita "
                            "quando você clicar em Salvar aparência.",
                            size=13,
                        ),
                        escolha,
                    ],
                    tight=True, spacing=14, width=420,
                ),
                actions=[
                    ft.TextButton("Cancelar", on_click=cancelar),
                    ft.ElevatedButton("Mover e desativar", bgcolor="#E5484D", color="white", on_click=confirmar),
                ],
            )
            page.overlay.append(dialogo_mover)
            dialogo_mover.open = True
            page.update()

        def abrir_cor_categoria(st):
            escolha = {"cor": cor_da_categoria(st)}
            grade = ft.Row(spacing=8, wrap=True, run_spacing=8, width=300)
            campo = ft.TextField(label="Cor (hex)", value=escolha["cor"], width=130, dense=True, text_size=13)
            amostra = ft.Container(width=36, height=36, border_radius=18)

            def redesenhar():
                grade.controls = [
                    bolinha(c, c == escolha["cor"], lambda e, c=c: escolher(c), tamanho=28) for c in CORES_SUGERIDAS
                ]
                amostra.bgcolor = escolha["cor"]
                campo.value = escolha["cor"]

            def escolher(c):
                escolha["cor"] = c
                redesenhar()
                page.update()

            def digitou(e):
                c = cor_valida(campo.value)
                if c:
                    escolher(c)

            campo.on_submit = digitou
            campo.on_blur = digitou

            def confirmar(e=None, padrao=False):
                cor = CORES_STATUS_PADRAO[st] if padrao else escolha["cor"]
                if cor == CORES_STATUS_PADRAO[st]:
                    prefs_edit["cores_categorias"].pop(st, None)
                else:
                    prefs_edit["cores_categorias"][st] = cor
                dialogo_cor.open = False
                marcar_pendente()
                atualizar_aparencia()

            def cancelar(e=None):
                dialogo_cor.open = False
                page.update()

            redesenhar()
            dialogo_cor = ft.AlertDialog(
                modal=True,
                title=ft.Text(f"Cor de \"{STATUS_INFO[st][1]}\"", size=17, weight=ft.FontWeight.BOLD),
                content=ft.Column([grade, ft.Row([amostra, campo], spacing=12)], tight=True, spacing=14),
                actions=[
                    ft.TextButton("Cor padrão", on_click=lambda e: confirmar(padrao=True)),
                    ft.TextButton("Cancelar", on_click=cancelar),
                    ft.ElevatedButton("Usar esta cor", bgcolor=T["primaria"], color="white", on_click=confirmar),
                ],
            )
            page.overlay.append(dialogo_cor)
            dialogo_cor.open = True
            page.update()

        def linha_categoria(st):
            cor = cor_da_categoria(st)
            _c, titulo, descricao, icone = STATUS_INFO[st]
            ativa = st not in prefs_edit["categorias_desativadas"]
            fixa = st in CATEGORIAS_FIXAS
            qtd = contagem_status.get(st, 0)
            if st in movimentos:
                detalhe = (f"{qtd} aparelho(s) serão movidos para "
                           f"{STATUS_INFO[destino_final(st)][1]} ao salvar")
            else:
                detalhe = f"{qtd_na_categoria(st)} aparelho(s)"
            if fixa:
                detalhe += " • necessária para registrar entregas"
            interruptor = ft.Switch(
                value=ativa, disabled=fixa, active_color=T["primaria"],
                tooltip="Sempre ativa" if fixa else ("Desativar" if ativa else "Ativar"),
            )
            interruptor.on_change = lambda e, st=st: alternar_categoria(st, bool(e.control.value))
            return ft.Container(
                content=ft.Row(
                    [
                        ft.Container(
                            content=ft.Icon(getattr(ft.Icons, icone, ft.Icons.LABEL_ROUNDED), size=18, color="white"),
                            width=34, height=34, border_radius=17, bgcolor=cor, alignment=ft.Alignment.CENTER,
                            on_click=lambda e, st=st: abrir_cor_categoria(st), tooltip="Mudar a cor", ink=True,
                        ),
                        ft.Column(
                            [
                                ft.Text(titulo, size=14, weight=ft.FontWeight.BOLD,
                                        color=T["texto"] if ativa else T["suave2"]),
                                ft.Text(detalhe, size=11, color=T["suave"]),
                            ],
                            spacing=0, expand=True,
                        ),
                        ft.TextButton("Cor", icon=ft.Icons.PALETTE_OUTLINED,
                                      on_click=lambda e, st=st: abrir_cor_categoria(st)),
                        interruptor,
                    ],
                    spacing=12,
                    vertical_alignment=ft.CrossAxisAlignment.CENTER,
                ),
                padding=ft.Padding.symmetric(horizontal=12, vertical=8),
                border_radius=10,
                bgcolor=T["fundo"] if ativa else T["superficie"],
                border=ft.Border.all(1, T["borda"]),
                opacity=1 if ativa else 0.6,
            )

        def salvar_aparencia(e=None):
            movidos = 0
            for origem in list(movimentos):
                movidos += mover_aparelhos_de_categoria(origem, destino_final(origem))
            movimentos.clear()
            salvar_preferencias(prefs_edit)
            recarregar_aparencia()  # aplica o tema e remonta esta tela
            page.overlay.append(ft.SnackBar(
                ft.Text("Aparência e categorias salvas!" +
                        (f" {movidos} aparelho(s) mudaram de categoria." if movidos else "")),
                bgcolor="#22A559", open=True,
            ))
            page.update()

        def restaurar_aparencia(e=None):
            prefs_edit.clear()
            prefs_edit.update(normalizar_preferencias({}))
            movimentos.clear()
            # categorias com aparelhos continuam como estão (todas ficam ativas no padrão)
            marcar_pendente()
            atualizar_aparencia()

        desenhar_aparencia()

        secao_aparencia = cartao(
            titulo_secao("Aparência"),
            ft.Text("Tema", size=13, weight=ft.FontWeight.BOLD, color=T["texto2"]),
            area_tema,
            ft.Text("Cor principal do sistema", size=13, weight=ft.FontWeight.BOLD, color=T["texto2"]),
            area_cores,
            ft.Row([campo_cor, ft.Text("Digite um código de cor (ex.: #3B5BFD) e tecle Enter.",
                                       size=11, color=T["suave2"])], spacing=12),
        )
        secao_categorias = cartao(
            titulo_secao("Categorias de aparelhos"),
            ft.Text(
                "Desative as categorias que sua loja não usa: elas somem do quadro de aparelhos e das opções "
                "de mover. Clique na bolinha colorida para trocar a cor da categoria.",
                size=12, color=T["suave"],
            ),
            lista_categorias,
        )
        botoes_aparencia = ft.Row(
            [
                aviso_aparencia,
                ft.Container(expand=True),
                ft.OutlinedButton("Restaurar padrão", icon=ft.Icons.RESTART_ALT_ROUNDED,
                                  on_click=restaurar_aparencia),
                ft.ElevatedButton("Salvar aparência", icon=ft.Icons.PALETTE_ROUNDED,
                                  bgcolor="#22A559", color="white", on_click=salvar_aparencia),
            ],
            spacing=10,
        )

        # ----------------------------------------------------------
        # INTERFACE
        # ----------------------------------------------------------
        return ft.Column(
            [
                ft.Row(
                    [
                        ft.Column(
                            [
                                ft.Text(
                                    "Configurações",
                                    size=30,
                                    weight=ft.FontWeight.BOLD,
                                    color=T["texto"],
                                ),
                                ft.Text(
                                    "Cadastre os dados da sua loja. "
                                    "Eles serão usados no sistema e na "
                                    "nota de entrada em PDF.",
                                    size=14,
                                    color=T["suave"],
                                ),
                            ],
                            spacing=2,
                            expand=True,
                        ),
                    ]
                ),

                ft.Container(height=10),

                # --------------------------------------------------
                # IDENTIDADE DA LOJA
                # --------------------------------------------------
                cartao(
                    titulo_secao("Identidade da Loja"),

                    ft.Row(
                        [
                            preview_logo,

                            ft.Column(
                                [
                                    ft.Text(
                                        "Logo da loja",
                                        size=14,
                                        weight=ft.FontWeight.BOLD,
                                        color=T["texto2"],
                                    ),

                                    logo_info,

                                    ft.Row(
                                        [
                                            ft.ElevatedButton(
                                                "Selecionar logo",
                                                icon=ft.Icons.IMAGE_OUTLINED,
                                                bgcolor=T["primaria"],
                                                color="white",
                                                on_click=selecionar_logo,
                                            ),

                                            ft.OutlinedButton(
                                                "Remover logo",
                                                icon=ft.Icons.DELETE_OUTLINE_ROUNDED,
                                                on_click=remover_logo,
                                            ),
                                        ],
                                        spacing=10,
                                    ),
                                ],
                                spacing=8,
                                expand=True,
                            ),
                        ],
                        spacing=20,
                        vertical_alignment=ft.CrossAxisAlignment.CENTER,
                    ),

                    nome_loja_f,

                    ft.Text(
                        "O nome informado aqui também aparecerá "
                        "no cabeçalho da nota de entrada.",
                        size=11,
                        color=T["suave2"],
                    ),
                ),

                # --------------------------------------------------
                # CONTATO
                # --------------------------------------------------
                cartao(
                    titulo_secao("Contato da Loja"),

                    ft.Row(
                        [
                            endereco_f,
                            telefone_f,
                        ],
                        spacing=14,
                    ),

                    ft.Row(
                        [
                            whatsapp_f,
                            instagram_f,
                        ],
                        spacing=14,
                    ),

                    ft.Text(
                        "Esses dados serão exibidos no cabeçalho do PDF.",
                        size=11,
                        color=T["suave2"],
                    ),
                ),

                # --------------------------------------------------
                # BOTÃO SALVAR
                # --------------------------------------------------
                ft.Row(
                    [
                        ft.Container(
                            expand=True
                        ),

                        ft.ElevatedButton(
                            "Salvar configurações",
                            icon=ft.Icons.SAVE_OUTLINED,
                            bgcolor="#22A559",
                            color="white",
                            on_click=salvar_config_click,
                        ),
                    ]
                ),

                # --------------------------------------------------
                # APARÊNCIA E CATEGORIAS
                # --------------------------------------------------
                ft.Container(height=6),
                secao_aparencia,
                secao_categorias,
                botoes_aparencia,
                ft.Container(height=10),
            ],

            spacing=16,
            scroll=ft.ScrollMode.AUTO,
            expand=True,
        )

    return pagina_configuracoes()
