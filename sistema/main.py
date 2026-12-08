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
import types

import banco
from versao import DATA_VERSAO, VERSAO
from banco import *
from pdfs import *
from componentes import *
from telas import (
    clientes as tela_clientes, configuracoes as tela_configuracoes,
    desempenho as tela_desempenho, inicio as tela_inicio, nota_entrada as tela_nota_entrada,
    aparelhos as tela_aparelhos, pecas as tela_pecas,
)


def main(page: ft.Page):
    preparar_pasta_dados()
    init_db()

    page.title = "Assistência Técnica - Ordem de Serviço"
    page.window.width = 1200
    page.window.height = 800
    page.window.min_width = 900
    page.window.min_height = 600
    page.padding = 0
    page.fonts = {}

    def aplicar_tema_pagina():
        """Lê as preferências salvas e aplica tema claro/escuro e cor principal."""
        aplicar_preferencias(obter_preferencias())
        page.theme_mode = ft.ThemeMode.DARK if T["escuro"] else ft.ThemeMode.LIGHT
        page.theme = ft.Theme(font_family="Arial", color_scheme_seed=T["primaria"])
        page.dark_theme = ft.Theme(font_family="Arial", color_scheme_seed=T["primaria"])
        page.bgcolor = T["fundo"]

    aplicar_tema_pagina()

    conteudo = ft.Column(expand=True, scroll=ft.ScrollMode.AUTO)

    sombra_cartao = ft.BoxShadow(
        spread_radius=0,
        blur_radius=10,
        color="#14000000",
        offset=ft.Offset(0, 2),
    )

    # ------------------------------------------------------------------
    # Helpers
    # ------------------------------------------------------------------
    def campo(label, expand=1, largura=None, multiline=False, min_lines=1, max_lines=1, password=False):
        return ft.TextField(
            label=label,
            expand=expand if largura is None else False,
            width=largura,
            multiline=multiline,
            min_lines=min_lines,
            max_lines=max_lines,
            password=password,
            can_reveal_password=password,
            border_radius=8,
            filled=True,
            bgcolor=T["superficie"],
            border_color=T["borda"],
            focused_border_color=T["primaria"],
            content_padding=12,
        )

    def titulo_secao(texto):
        return ft.Text(texto, size=17, weight=ft.FontWeight.BOLD, color=T["texto2"])

    def cartao(*controls, padding=20):
        return ft.Container(
            # list(...) é obrigatório: o Flet só detecta mudanças dentro de
            # listas. Com tupla, alterações feitas depois (ex.: mostrar as
            # sugestões de clientes) não aparecem na tela.
            content=ft.Column(list(controls), spacing=14),
            bgcolor=T["superficie"],
            border_radius=12,
            padding=padding,
            border=ft.Border.all(1, T["borda"]),
        )

    def abrir_dialogo_seguranca(recuperacao=False):
        """Configura ou desbloqueia a chave usada para senhas de aparelhos."""
        conn = get_conn()
        configurada = obter_seguranca(conn) is not None
        pergunta = obter_seguranca(conn)["pergunta_recuperacao"] if configurada else ""
        conn.close()

        senha_f = campo("Senha-mestra", password=True)
        confirmar_f = campo("Confirmar senha-mestra", password=True)
        pergunta_f = campo("Pergunta de recuperação")
        resposta_f = campo("Resposta de recuperação", password=True)
        erro = ft.Text("", color="#E5484D", size=12)

        if recuperacao:
            titulo = "Recuperar senha-mestra"
            campos = [
                ft.Text(f"Pergunta: {pergunta}", size=13, color=T["texto3"]),
                resposta_f, senha_f, confirmar_f, erro,
            ]
        elif configurada:
            titulo = "Desbloquear senhas de aparelhos"
            campos = [senha_f, erro]
        else:
            titulo = "Proteger senhas de aparelhos"
            campos = [
                ft.Text("Defina uma senha-mestra para proteger as senhas registradas.", size=13),
                senha_f, confirmar_f, pergunta_f, resposta_f, erro,
            ]

        def fechar(e=None):
            dialogo.open = False
            page.update()

        def salvar(e):
            nonlocal configurada
            if senha_f.value != confirmar_f.value and not configurada:
                erro.value = "As senhas não coincidem."
                page.update()
                return
            if recuperacao and senha_f.value != confirmar_f.value:
                erro.value = "As senhas não coincidem."
                page.update()
                return
            conn = get_conn()
            try:
                if recuperacao:
                    banco.SENHA_DATA_KEY = recuperar_senha_mestra(conn, resposta_f.value or "", senha_f.value or "")
                elif configurada:
                    banco.SENHA_DATA_KEY = desbloquear_com_senha(conn, senha_f.value or "")
                else:
                    banco.SENHA_DATA_KEY = configurar_seguranca(
                        conn, senha_f.value or "", pergunta_f.value or "", resposta_f.value or ""
                    )
                    migrar_senhas(conn, banco.SENHA_DATA_KEY)
                conn.commit()
            except ValueError as exc:
                conn.rollback()
                erro.value = str(exc)
                page.update()
                return
            finally:
                conn.close()
            fechar()

        dialogo = ft.AlertDialog(
            modal=True,
            title=ft.Text(titulo),
            content=ft.Column(campos, width=460, tight=True),
            actions=[
                *([] if not configurada or recuperacao else [ft.TextButton("Recuperar acesso", on_click=lambda e: (fechar(), abrir_dialogo_seguranca(True)))]),
                ft.ElevatedButton("Salvar" if not configurada or recuperacao else "Desbloquear", on_click=salvar),
            ],
        )
        page.overlay.append(dialogo)
        dialogo.open = True
        page.update()

    # O que todas as telas compartilham. navegar, atualizar_identidade_loja e
    # recarregar_aparencia são preenchidos mais abaixo, depois de criados.
    app = types.SimpleNamespace(
        page=page, campo=campo, cartao=cartao, titulo_secao=titulo_secao, sombra_cartao=sombra_cartao,
    )

    # Cada tela fica em telas/<nome>.py e é montada de novo a cada navegação.
    paginas = {
        "inicio": lambda: tela_inicio.abrir(app),
        "nota_entrada": lambda: tela_nota_entrada.abrir(app),
        "clientes": lambda: tela_clientes.abrir(app),
        "aparelhos": lambda: tela_aparelhos.abrir(app),
        "pecas": lambda: tela_pecas.abrir(app),
        "desempenho": lambda: tela_desempenho.abrir(app),
        "config": lambda: tela_configuracoes.abrir(app),
    }

    # ------------------------------------------------------------------
    # MENU LATERAL
    # ------------------------------------------------------------------
    itens_menu = [
        ("inicio", ft.Icons.HOME_ROUNDED, "Início"),
        ("nota_entrada", ft.Icons.ASSIGNMENT_ROUNDED, "Nota de Entrada"),
        ("clientes", ft.Icons.PEOPLE_ROUNDED, "Clientes"),
        ("aparelhos", ft.Icons.PHONE_ANDROID_ROUNDED, "Aparelhos"),
        ("pecas", ft.Icons.SETTINGS_INPUT_COMPONENT_ROUNDED, "Peças"),
        ("desempenho", ft.Icons.BAR_CHART_ROUNDED, "Desempenho"),
        ("config", ft.Icons.SETTINGS_ROUNDED, "Configurações"),
    ]

    botoes_menu = {}

    pagina_atual = {"chave": "inicio"}

    def navegar(chave):
        if chave not in paginas:
            return
        pagina_atual["chave"] = chave

        # Fecha qualquer diálogo que ainda esteja aberto antes de reconstruir
        # o conteúdo principal.
        for controle in list(page.overlay):
            if isinstance(controle, ft.AlertDialog):
                controle.open = False

        conteudo.controls.clear()
        conteudo.controls.append(
            ft.Container(
                content=paginas[chave](),
                # O quadro de aparelhos usa menos margem para caber na tela.
                padding=ft.Padding.symmetric(horizontal=20, vertical=14) if chave == "aparelhos" else 30,
                expand=True,
            )
        )

        for k, btn in botoes_menu.items():
            ativo = k == chave
            btn.bgcolor = T["primaria"] if ativo else None
            btn.content.controls[0].color = "white" if ativo else T["texto4"]
            btn.content.controls[1].color = "white" if ativo else T["texto2"]
            btn.content.controls[1].weight = (
                ft.FontWeight.BOLD if ativo else ft.FontWeight.NORMAL
            )

        page.update()

    def criar_item_menu(chave, icone, texto):
        item = ft.Container(
            content=ft.Row(
                [
                    ft.Icon(icone, size=20, color=T["texto4"]),
                    ft.Text(texto, size=14, color=T["texto2"]),
                ],
                spacing=12,
            ),
            padding=ft.Padding.symmetric(vertical=12, horizontal=16),
            border_radius=8,
            on_click=lambda e, c=chave: navegar(c),
            ink=True,
        )
        botoes_menu[chave] = item
        return item

    # Logo e nome da loja no topo do menu (recriados ao remontar a estrutura).
    logo_menu = nome_menu = None

    def atualizar_identidade_loja():
        config = obter_configuracoes()
        nome = config.get("nome_loja") or "MINHA ASSISTÊNCIA"
        logo = caminho_logo(banco.PASTA_DADOS, config.get("logo_path") or "")

        nome_menu.value = nome

        if logo and os.path.isfile(logo):
            logo_menu.bgcolor = T["fundo"]
            logo_menu.content = ft.Image(
                src=logo,
                width=38,
                height=38,
                fit=ft.BoxFit.CONTAIN,
            )
        else:
            logo_menu.bgcolor = T["primaria"]
            logo_menu.content = ft.Icon(
                ft.Icons.PHONE_IPHONE_ROUNDED,
                color="white",
                size=22,
            )

        page.update()

    def montar_estrutura():
        """Monta menu lateral + área de conteúdo com as cores do tema atual."""
        nonlocal logo_menu, nome_menu

        logo_menu = ft.Container(
            width=44,
            height=44,
            bgcolor=T["primaria"],
            border_radius=10,
            alignment=ft.Alignment.CENTER,
        )
        nome_menu = ft.Text(
            "",
            size=17,
            weight=ft.FontWeight.BOLD,
            color=T["texto"],
            max_lines=1,
            overflow=ft.TextOverflow.ELLIPSIS,
        )
        subtitulo_menu = ft.Text(
            "Assistência Técnica",
            size=10,
            color=T["suave2"],
            max_lines=1,
            overflow=ft.TextOverflow.ELLIPSIS,
        )
        botoes_menu.clear()

        menu_lateral = ft.Container(
            width=250,
            bgcolor=T["superficie"],
            border=ft.Border.only(right=ft.BorderSide(1, T["borda"])),
            content=ft.Column(
                [
                    # Logo e nome da loja configurados pelo usuário.
                    ft.Container(
                        content=ft.Row(
                            [
                                logo_menu,
                                ft.Column([nome_menu, subtitulo_menu], spacing=0, expand=True),
                            ],
                            spacing=10,
                        ),
                        padding=20,
                    ),
                    ft.Divider(height=1, color=T["borda"]),
                    ft.Container(
                        content=ft.Column(
                            [criar_item_menu(c, i, t) for c, i, t in itens_menu],
                            spacing=4,
                        ),
                        padding=ft.Padding.symmetric(vertical=12, horizontal=12),
                        expand=True,
                    ),
                    ft.Container(
                        content=ft.Text(f"versão {VERSAO}", size=10, color=T["apagado"],
                                        tooltip=f"Versão {VERSAO} de {DATA_VERSAO}. O que mudou: MUDANCAS.md"),
                        padding=ft.Padding.symmetric(vertical=10, horizontal=16),
                    ),
                ],
                spacing=0,
            ),
        )

        page.controls.clear()
        page.add(
            ft.Row(
                [
                    menu_lateral,
                    ft.Container(content=conteudo, expand=True, bgcolor=T["fundo"]),
                ],
                spacing=0,
                expand=True,
            )
        )
        atualizar_identidade_loja()

    def recarregar_aparencia():
        """Chamado ao salvar as preferências: aplica o tema e remonta a tela atual."""
        aplicar_tema_pagina()
        montar_estrutura()
        navegar(pagina_atual["chave"])

    app.navegar = navegar
    app.atualizar_identidade_loja = atualizar_identidade_loja
    app.recarregar_aparencia = recarregar_aparencia

    montar_estrutura()
    navegar("inicio")
    abrir_dialogo_seguranca()


if __name__ == "__main__":
    ft.run(main)
