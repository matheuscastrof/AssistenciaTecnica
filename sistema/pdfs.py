"""PDFs da loja: Ordem de Serviço (duas vias) e termo de garantia."""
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


TEXTO_CONDICOES_OS = (
    "A loja não se responsabiliza por chips, cartões de memória e dados deixados no aparelho; faça backup antes do serviço. "
    "O aparelho só será entregue mediante apresentação desta via ou documento do titular. "
    "Aparelhos não retirados em até 90 dias após o aviso de conclusão poderão ter taxa de armazenamento."
)


def imprimir_nota_entrada(dados, numero_os):
    """Gera a OS em uma folha A4 com duas vias (cliente e loja), uma em cada metade."""
    from reportlab.lib.utils import simpleSplit

    pasta_impressoes = os.path.join(banco.PASTA_DADOS, "impressoes")
    os.makedirs(pasta_impressoes, exist_ok=True)

    agora = datetime.now()
    nome_arquivo = f"OS_{int(numero_os):04d}_{agora.strftime('%Y%m%d_%H%M%S')}.pdf"
    caminho_pdf = os.path.join(pasta_impressoes, nome_arquivo)

    config = obter_configuracoes()
    nome_loja = config.get("nome_loja") or "MINHA ASSISTÊNCIA"
    contatos_loja = " • ".join(p for p in (
        config.get("endereco") or "",
        f"Tel: {config.get('telefone')}" if config.get("telefone") else "",
        f"WhatsApp: {config.get('whatsapp')}" if config.get("whatsapp") else "",
        f"@{str(config.get('instagram')).lstrip('@')}" if config.get("instagram") else "",
    ) if p)
    logo = caminho_logo(banco.PASTA_DADOS, config.get("logo_path") or "")
    logo_img = None
    if logo:
        try:
            logo_img = ImageReader(logo)
        except Exception:
            logo_img = None

    largura, altura = A4
    margem = 10 * mm
    util = largura - 2 * margem
    PRETO, CINZA, AZUL = (0.10, 0.11, 0.14), (0.45, 0.47, 0.52), (0.23, 0.36, 0.99)
    VERDE = (0.13, 0.65, 0.35)
    FUNDO, BORDA = (0.95, 0.96, 0.98), (0.86, 0.87, 0.91)

    c = canvas.Canvas(caminho_pdf, pagesize=A4)
    c.setTitle(f"Ordem de serviço - OS {int(numero_os):04d}")

    def valor_txt(v, padrao="-"):
        v = str(v or "").strip()
        return v or padrao

    def texto(x, y, valor, tam=9, bold=False, cor=PRETO, align="left"):
        c.setFillColorRGB(*cor)
        c.setFont("Helvetica-Bold" if bold else "Helvetica", tam)
        valor = str(valor or "")
        if align == "right":
            c.drawRightString(x, y, valor)
        elif align == "center":
            c.drawCentredString(x, y, valor)
        else:
            c.drawString(x, y, valor)

    def cortar(valor, largura_max, tam, bold=False):
        """Encurta o texto com reticências para caber em uma linha."""
        fonte = "Helvetica-Bold" if bold else "Helvetica"
        valor = str(valor)
        if c.stringWidth(valor, fonte, tam) <= largura_max:
            return valor
        while valor and c.stringWidth(valor + "…", fonte, tam) > largura_max:
            valor = valor[:-1]
        return valor.rstrip() + "…"

    def linhas(valor, largura_max, tam, max_linhas):
        partes = simpleSplit(valor_txt(valor), "Helvetica", tam, largura_max) or ["-"]
        if len(partes) > max_linhas:
            partes = partes[:max_linhas]
            partes[-1] = cortar(partes[-1] + "…", largura_max, tam)
        return partes

    def caixa(x, y_top, w, h, titulo=None, cor_titulo=AZUL):
        c.setFillColorRGB(*FUNDO)
        c.setStrokeColorRGB(*BORDA)
        c.setLineWidth(.6)
        c.roundRect(x, y_top - h, w, h, 2.2 * mm, stroke=1, fill=1)
        if titulo:
            texto(x + 3 * mm, y_top - 4.3 * mm, titulo.upper(), 7, bold=True, cor=cor_titulo)

    def campo(x, y, rotulo, valor, w, tam=9, bold=False):
        texto(x, y, rotulo, 6.3, cor=CINZA)
        texto(x, y - 3.9 * mm, cortar(valor_txt(valor), w, tam, bold), tam, bold=bold)

    def checkbox(x, y, marcado, rotulo):
        c.setStrokeColorRGB(*CINZA)
        c.setLineWidth(.7)
        c.setFillColorRGB(*(VERDE if marcado else (1, 1, 1)))
        c.roundRect(x, y - .6 * mm, 3.2 * mm, 3.2 * mm, .6 * mm, stroke=0 if marcado else 1, fill=1)
        if marcado:
            c.setStrokeColorRGB(1, 1, 1)
            c.setLineWidth(1.1)
            c.line(x + .7 * mm, y + 1.0 * mm, x + 1.4 * mm, y + .2 * mm)
            c.line(x + 1.4 * mm, y + .2 * mm, x + 2.6 * mm, y + 1.9 * mm)
        texto(x + 4.6 * mm, y, rotulo, 8, bold=marcado, cor=PRETO if marcado else CINZA)

    def via(y_top, nome_via):
        y = y_top - 7 * mm

        # ---------------- cabeçalho ----------------
        x_nome = margem
        if logo_img:
            try:
                c.drawImage(logo_img, margem, y - 15 * mm, width=26 * mm, height=15 * mm,
                            preserveAspectRatio=True, mask="auto")
                x_nome = margem + 29 * mm
            except Exception:
                pass
        largura_nome = largura - margem - 62 * mm - x_nome
        texto(x_nome, y - 4.6 * mm, cortar(nome_loja, largura_nome, 13, True), 13, bold=True)
        texto(x_nome, y - 8.6 * mm, "ASSISTÊNCIA TÉCNICA ESPECIALIZADA", 6.8, cor=CINZA)
        if contatos_loja:
            for i, linha in enumerate(linhas(contatos_loja, largura_nome, 6.8, 2)):
                texto(x_nome, y - 12.2 * mm - i * 3 * mm, linha, 6.8, cor=CINZA)

        direita = largura - margem
        texto(direita, y - 4.4 * mm, "ORDEM DE SERVIÇO", 11.5, bold=True, align="right")
        # selo com o número da OS
        num = f"OS {int(numero_os):04d}"
        w_num = c.stringWidth(num, "Helvetica-Bold", 11) + 6 * mm
        c.setFillColorRGB(*AZUL)
        c.roundRect(direita - w_num, y - 11.8 * mm, w_num, 6 * mm, 1.6 * mm, stroke=0, fill=1)
        texto(direita - w_num / 2, y - 9.9 * mm, num, 11, bold=True, cor=(1, 1, 1), align="center")
        # etiqueta da via
        etiqueta = f"VIA {nome_via}"
        w_et = c.stringWidth(etiqueta, "Helvetica-Bold", 7) + 5 * mm
        x_et = direita - w_num - 2 * mm - w_et
        c.setStrokeColorRGB(*AZUL)
        c.setFillColorRGB(0.93, 0.95, 1)
        c.setLineWidth(.7)
        c.roundRect(x_et, y - 11.8 * mm, w_et, 6 * mm, 1.6 * mm, stroke=1, fill=1)
        texto(x_et + w_et / 2, y - 9.7 * mm, etiqueta, 7, bold=True, cor=AZUL, align="center")
        texto(direita, y - 15.6 * mm, f"Entrada: {agora.strftime('%d/%m/%Y às %H:%M')}", 7.5,
              cor=CINZA, align="right")

        y -= 18.5 * mm
        c.setStrokeColorRGB(*BORDA)
        c.setLineWidth(.8)
        c.line(margem, y, largura - margem, y)
        y -= 3 * mm

        # ---------------- cliente | aparelho ----------------
        gap = 3 * mm
        meia = (util - gap) / 2
        h1 = 23 * mm
        caixa(margem, y, meia, h1, "Cliente")
        x = margem + 3 * mm
        campo(x, y - 8.6 * mm, "Nome", dados.get("nome"), meia - 6 * mm, 9.5, True)
        campo(x, y - 16.4 * mm, "Telefone", dados.get("telefone"), meia / 2 - 5 * mm)
        campo(x + meia / 2, y - 16.4 * mm, "WhatsApp", dados.get("whatsapp"), meia / 2 - 5 * mm)

        x2 = margem + meia + gap
        caixa(x2, y, meia, h1, "Aparelho")
        x = x2 + 3 * mm
        aparelho = f"{dados.get('marca') or ''} {dados.get('modelo') or ''}".strip()
        campo(x, y - 8.6 * mm, "Marca / modelo", aparelho, meia - 6 * mm, 9.5, True)
        senha = dados.get("senha") if dados.get("incluir_senha_pdf") else ""
        campo(x, y - 16.4 * mm, "Acessórios", dados.get("acessorios"), meia * .62 - 5 * mm)
        campo(x + meia * .62, y - 16.4 * mm, "Senha", senha or "Não informada", meia * .38 - 5 * mm)
        y -= h1 + 2.5 * mm

        # ---------------- defeito + serviço | padrão de senha ----------------
        w_padrao = 36 * mm
        w_esq = util - w_padrao - gap
        h2, h3 = 18 * mm, 20 * mm
        caixa(margem, y, w_esq, h2, "Defeito relatado pelo cliente")
        for i, linha in enumerate(linhas(dados.get("defeitos"), w_esq - 6 * mm, 8.8, 3)):
            texto(margem + 3 * mm, y - 9 * mm - i * 3.7 * mm, linha, 8.8)

        # padrão de senha (desenho), ocupando a altura das duas caixas
        x_p = margem + w_esq + gap
        h_p = h2 + 2.5 * mm + h3
        caixa(x_p, y, w_padrao, h_p, "Padrão de desenho")
        cx = x_p + w_padrao / 2
        cy = y - 4.5 * mm - (h_p - 4.5 * mm) / 2 - 1 * mm
        c.setStrokeColorRGB(*CINZA)
        c.setFillColorRGB(1, 1, 1)
        c.setLineWidth(.8)
        for lin in range(3):
            for col in range(3):
                c.circle(cx + (col - 1) * 9 * mm, cy + (1 - lin) * 9 * mm, 1.7 * mm, stroke=1, fill=1)
        texto(cx, y - h_p + 2.2 * mm, "desenhe o padrão", 5.8, cor=CINZA, align="center")

        y -= h2 + 2.5 * mm
        caixa(margem, y, w_esq, h3, "Serviço / orçamento")
        w_valor = 38 * mm
        for i, linha in enumerate(linhas(dados.get("servico") or "A definir após análise técnica",
                                        w_esq - w_valor - 9 * mm, 8.8, 2)):
            texto(margem + 3 * mm, y - 9 * mm - i * 3.7 * mm, linha, 8.8)
        checkbox(margem + 3 * mm, y - h3 + 3 * mm, bool(dados.get("autorizado")), "Serviço autorizado")
        checkbox(margem + 40 * mm, y - h3 + 3 * mm, bool(dados.get("orcamento")), "Fazer orçamento")
        # valor em destaque
        x_v = margem + w_esq - w_valor - 3 * mm
        c.setFillColorRGB(1, 1, 1)
        c.setStrokeColorRGB(*BORDA)
        c.roundRect(x_v, y - h3 + 2.5 * mm, w_valor, h3 - 7.5 * mm, 1.8 * mm, stroke=1, fill=1)
        texto(x_v + w_valor / 2, y - 8.6 * mm, "VALOR", 6.3, bold=True, cor=CINZA, align="center")
        valor = f"R$ {dados.get('valor')}" if str(dados.get("valor") or "").strip() else "R$ ______"
        texto(x_v + w_valor / 2, y - 14.2 * mm, cortar(valor, w_valor - 3 * mm, 12, True), 12, bold=True,
              align="center")
        y -= h3 + 2.5 * mm

        # ---------------- observações ----------------
        h4 = 15 * mm
        caixa(margem, y, util, h4, "Observações")
        obs = str(dados.get("observacoes") or "").strip()
        if obs:
            for i, linha in enumerate(linhas(obs, util - 6 * mm, 8.5, 2)):
                texto(margem + 3 * mm, y - 9 * mm - i * 3.6 * mm, linha, 8.5)
        else:
            c.setStrokeColorRGB(*BORDA)
            c.setLineWidth(.5)
            for i in range(2):
                yy = y - 9.6 * mm - i * 3.8 * mm
                c.line(margem + 3 * mm, yy, largura - margem - 3 * mm, yy)
        y -= h4 + 2.6 * mm

        # ---------------- condições ----------------
        for linha in simpleSplit(TEXTO_CONDICOES_OS, "Helvetica", 6.2, util)[:3]:
            texto(margem, y, linha, 6.2, cor=CINZA)
            y -= 2.7 * mm

        # ---------------- assinaturas + rodapé ----------------
        y_ass = y - 8 * mm
        meio = largura / 2
        c.setStrokeColorRGB(0.55, 0.57, 0.62)
        c.setLineWidth(.6)
        c.line(margem + 6 * mm, y_ass, meio - 8 * mm, y_ass)
        c.line(meio + 8 * mm, y_ass, largura - margem - 6 * mm, y_ass)
        texto((margem + meio) / 2 - 1 * mm, y_ass - 3.6 * mm, "Assinatura do cliente", 7, cor=CINZA,
              align="center")
        texto((meio + largura - margem) / 2 + 1 * mm, y_ass - 3.6 * mm, f"Responsável — {nome_loja}"[:60], 7,
              cor=CINZA, align="center")
        texto(largura / 2, y_ass - 8.6 * mm, "Agradecemos a preferência! Volte sempre.", 7, bold=True,
              cor=AZUL, align="center")

    # Duas vias na mesma folha: cliente em cima, loja embaixo.
    meio_folha = altura / 2
    via(altura, "DO CLIENTE")
    c.setStrokeColorRGB(0.70, 0.72, 0.76)
    c.setLineWidth(.6)
    c.setDash(3, 2.5)
    c.line(4 * mm, meio_folha, largura - 4 * mm, meio_folha)
    c.setDash()
    rotulo = "corte aqui"
    w_rot = c.stringWidth(rotulo, "Helvetica", 6.5) + 4 * mm
    c.setFillColorRGB(1, 1, 1)
    c.rect(largura / 2 - w_rot / 2, meio_folha - 1.6 * mm, w_rot, 3.2 * mm, stroke=0, fill=1)
    texto(largura / 2, meio_folha - .9 * mm, rotulo, 6.5, cor=(0.60, 0.62, 0.66), align="center")
    via(meio_folha, "DA LOJA")

    c.save()

    try:
        if os.name == "nt":
            os.startfile(caminho_pdf)
        else:
            import subprocess
            subprocess.Popen(["xdg-open", caminho_pdf])
    except Exception:
        pass

    return caminho_pdf


TEXTO_GARANTIA = [
    "A garantia de {dias} ({dias_extenso}) dias cobre exclusivamente o serviço realizado e as peças "
    "substituídas descritas neste termo, conforme o art. 26, II, do Código de Defesa do Consumidor.",
    "Não estão cobertos danos causados por queda, impacto, pressão, contato com líquidos ou umidade, "
    "oxidação, mau uso, descargas elétricas ou uso de carregadores e acessórios não originais.",
    "A garantia é perdida se o aparelho for aberto, reparado ou alterado por terceiros, ou se o selo "
    "de garantia estiver violado.",
    "Defeitos que não tenham relação com o serviço executado não são cobertos por esta garantia.",
    "Dados, aplicativos, contas e configurações do usuário não fazem parte da garantia. "
    "Recomendamos manter um backup atualizado.",
    "Para acionar a garantia, apresente este termo junto com o aparelho na loja dentro do prazo.",
]


def gerar_nota_garantia(dados, numero_os, dias=90, abrir=True):
    """Gera o termo de garantia (A4) da OS entregue e abre o PDF."""
    from datetime import timedelta
    from reportlab.lib.utils import simpleSplit

    pasta_impressoes = os.path.join(banco.PASTA_DADOS, "impressoes")
    os.makedirs(pasta_impressoes, exist_ok=True)

    agora = datetime.now()
    validade = agora + timedelta(days=dias)
    nome_arquivo = f"GARANTIA_OS_{int(numero_os):04d}_{agora.strftime('%Y%m%d_%H%M%S')}.pdf"
    caminho_pdf = os.path.join(pasta_impressoes, nome_arquivo)

    config = obter_configuracoes()
    nome_loja = config.get("nome_loja") or "MINHA ASSISTÊNCIA"
    contatos_loja = " • ".join(p for p in (
        config.get("endereco") or "",
        f"Tel: {config.get('telefone')}" if config.get("telefone") else "",
        f"WhatsApp: {config.get('whatsapp')}" if config.get("whatsapp") else "",
        f"@{str(config.get('instagram')).lstrip('@')}" if config.get("instagram") else "",
    ) if p)
    logo = caminho_logo(banco.PASTA_DADOS, config.get("logo_path") or "")

    largura, altura = A4
    margem = 16 * mm
    util = largura - 2 * margem
    PRETO, CINZA, AZUL = (0.10, 0.11, 0.14), (0.45, 0.47, 0.52), (0.23, 0.36, 0.99)
    VERDE = (0.13, 0.65, 0.35)
    c = canvas.Canvas(caminho_pdf, pagesize=A4)
    c.setTitle(f"Termo de garantia - OS {int(numero_os):04d}")

    def texto(x, y, valor, tam=9, bold=False, cor=PRETO, align="left"):
        c.setFillColorRGB(*cor)
        c.setFont("Helvetica-Bold" if bold else "Helvetica", tam)
        valor = str(valor or "")
        if align == "right":
            c.drawRightString(x, y, valor)
        elif align == "center":
            c.drawCentredString(x, y, valor)
        else:
            c.drawString(x, y, valor)

    def paragrafo(x, y, valor, largura_max, tam=9, cor=PRETO, entrelinha=1.35, max_linhas=None):
        linhas = simpleSplit(str(valor or "-"), "Helvetica", tam, largura_max) or ["-"]
        if max_linhas:
            linhas = linhas[:max_linhas]
        for linha in linhas:
            texto(x, y, linha, tam, cor=cor)
            y -= tam * entrelinha
        return y

    def bloco(y_top, titulo, campos, colunas=2):
        """Desenha um bloco com título e campos (rótulo, valor[, largura em colunas])."""
        c.setFillColorRGB(0.95, 0.96, 0.98)
        c.setStrokeColorRGB(0.88, 0.89, 0.92)
        # altura calculada antes de desenhar
        largura_col = (util - 8 * mm) / colunas
        linhas_layout, linha_atual, ocupado = [], [], 0
        for campo in campos:
            span = campo[2] if len(campo) > 2 else 1
            if ocupado + span > colunas:
                linhas_layout.append(linha_atual)
                linha_atual, ocupado = [], 0
            linha_atual.append((campo[0], campo[1], span))
            ocupado += span
        if linha_atual:
            linhas_layout.append(linha_atual)
        alturas = []
        for linha in linhas_layout:
            h = 0
            for rotulo, valor, span in linha:
                n = len(simpleSplit(str(valor or "-"), "Helvetica", 9.5, largura_col * span - 4 * mm) or ["-"])
                h = max(h, 4.5 * mm + min(n, 4) * 9.5 * 1.35)
            alturas.append(h + 2 * mm)
        altura_bloco = 9 * mm + sum(alturas)
        c.roundRect(margem, y_top - altura_bloco, util, altura_bloco, 3 * mm, stroke=1, fill=1)
        texto(margem + 4 * mm, y_top - 6 * mm, titulo.upper(), 9, bold=True, cor=AZUL)
        y = y_top - 11 * mm
        for linha, h in zip(linhas_layout, alturas):
            x = margem + 4 * mm
            for rotulo, valor, span in linha:
                texto(x, y, rotulo, 7.5, cor=CINZA)
                paragrafo(x, y - 4.2 * mm, valor, largura_col * span - 4 * mm, 9.5, max_linhas=4)
                x += largura_col * span
            y -= h
        return y_top - altura_bloco - 4 * mm

    # --- cabeçalho ---
    y = altura - margem
    x_nome = margem
    if logo:
        try:
            c.drawImage(ImageReader(logo), margem, y - 16 * mm, width=16 * mm, height=16 * mm,
                        preserveAspectRatio=True, mask="auto")
            x_nome = margem + 19 * mm
        except Exception:
            pass
    texto(x_nome, y - 6 * mm, nome_loja, 15, bold=True)
    texto(x_nome, y - 11 * mm, "ASSISTÊNCIA TÉCNICA ESPECIALIZADA", 8, cor=CINZA)
    if contatos_loja:
        paragrafo(x_nome, y - 15.5 * mm, contatos_loja, util * 0.6, 7.5, cor=CINZA, max_linhas=2)
    texto(largura - margem, y - 6 * mm, "TERMO DE GARANTIA", 15, bold=True, cor=VERDE, align="right")
    texto(largura - margem, y - 11.5 * mm, f"OS {int(numero_os):04d}", 12, bold=True, cor=AZUL, align="right")
    texto(largura - margem, y - 16 * mm, f"Entregue em {agora.strftime('%d/%m/%Y %H:%M')}", 8.5,
          cor=CINZA, align="right")
    y -= 22 * mm
    c.setStrokeColorRGB(0.85, 0.86, 0.9)
    c.line(margem, y, largura - margem, y)
    y -= 5 * mm

    # --- faixa do prazo ---
    c.setFillColorRGB(0.91, 0.97, 0.93)
    c.setStrokeColorRGB(*VERDE)
    c.roundRect(margem, y - 13 * mm, util, 13 * mm, 3 * mm, stroke=1, fill=1)
    texto(margem + 5 * mm, y - 8.3 * mm, f"GARANTIA DE {dias} DIAS", 12, bold=True, cor=VERDE)
    texto(largura - margem - 5 * mm, y - 8.3 * mm,
          f"Válida de {agora.strftime('%d/%m/%Y')} até {validade.strftime('%d/%m/%Y')}",
          10.5, bold=True, cor=PRETO, align="right")
    y -= 18 * mm

    # --- dados ---
    y = bloco(y, "Cliente", [
        ("Nome", dados.get("nome"), 2),
        ("Telefone", dados.get("telefone")),
        ("WhatsApp", dados.get("whatsapp")),
        ("Endereço", dados.get("endereco"), 2),
    ])
    y = bloco(y, "Como o aparelho entrou", [
        ("Aparelho", f"{dados.get('marca') or ''} {dados.get('modelo') or ''}".strip()),
        ("Data de entrada", dados.get("data_entrada")),
        ("Defeito relatado", dados.get("defeitos")),
        ("Acessórios", dados.get("acessorios")),
        ("Observações da entrada", dados.get("observacoes"), 2),
    ])
    y = bloco(y, "Serviço realizado", [
        ("Serviço", dados.get("servico")),
        ("Valor", f"R$ {dados.get('valor')}" if dados.get("valor") else "-"),
        ("Relatório técnico", dados.get("relatorio"), 2),
    ])

    # --- termos ---
    texto(margem, y - 2 * mm, "CONDIÇÕES DA GARANTIA", 9, bold=True, cor=AZUL)
    y -= 7 * mm
    extenso = {30: "trinta", 60: "sessenta", 90: "noventa", 180: "cento e oitenta"}.get(dias, str(dias))
    for i, item in enumerate(TEXTO_GARANTIA, 1):
        texto(margem, y, f"{i}.", 8.5, bold=True)
        y = paragrafo(margem + 5 * mm, y, item.format(dias=dias, dias_extenso=extenso), util - 5 * mm, 8.5,
                      cor=(0.25, 0.27, 0.32))
        y -= 1.2 * mm

    # --- assinaturas ---
    y_ass = max(y - 22 * mm, margem + 14 * mm)
    paragrafo(margem, y_ass + 12 * mm,
              "Declaro que recebi o aparelho descrito acima em perfeito funcionamento e que estou "
              "ciente das condições desta garantia.", util, 8.5, cor=CINZA)
    meio = largura / 2
    c.setStrokeColorRGB(0.55, 0.57, 0.62)
    c.line(margem, y_ass, meio - 8 * mm, y_ass)
    c.line(meio + 8 * mm, y_ass, largura - margem, y_ass)
    texto((margem + meio - 8 * mm) / 2, y_ass - 4.5 * mm, nome_loja, 8.5, cor=CINZA, align="center")
    texto((meio + 8 * mm + largura - margem) / 2, y_ass - 4.5 * mm, dados.get("nome") or "Cliente", 8.5,
          cor=CINZA, align="center")

    c.save()

    if abrir:
        try:
            if os.name == "nt":
                os.startfile(caminho_pdf)
            else:
                import subprocess
                subprocess.Popen(["xdg-open", caminho_pdf])
        except Exception:
            pass

    return caminho_pdf
