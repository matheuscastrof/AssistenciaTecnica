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

# Flet 1.0 renomeou ElevatedButton para Button. Mantém a interface compatível
# tanto com instalações legadas quanto com a versão atual do Flet.
if not hasattr(ft, "ElevatedButton") and hasattr(ft, "Button"):
    ft.ElevatedButton = ft.Button

VERSAO_APP = "2.2 - SEGURANÇA"

# Pasta do programa (código e arquivos que vêm com o sistema, como dados/).
BASE_DIR = os.path.dirname(os.path.abspath(__file__))

# Pasta com tudo que é da loja: banco, logo e PDFs. Fica separada do código
# para que atualizar o programa nunca mexa nos dados e para facilitar o backup.
# Pode ser trocada pela variável de ambiente ASSISTENCIA_DADOS (ex.: instalador).
PASTA_DADOS = os.environ.get("ASSISTENCIA_DADOS") or os.path.join(BASE_DIR, "dados_loja")
DB_PATH = os.path.join(PASTA_DADOS, "assistencia.db")
SENHA_DATA_KEY = None


def preparar_pasta_dados():
    """Cria a pasta de dados e traz os arquivos da versão antiga, se houver.

    Se a mudança falhar (ex.: o sistema antigo ainda aberto trava o banco),
    continua usando o banco onde ele está: nunca abre com um banco vazio.
    """
    global PASTA_DADOS, DB_PATH
    os.makedirs(PASTA_DADOS, exist_ok=True)
    if os.environ.get("ASSISTENCIA_DADOS"):
        return
    try:
        mover_dados_antigos(BASE_DIR, PASTA_DADOS)
    except OSError as erro:
        print(f"Não foi possível mover os dados para {PASTA_DADOS}: {erro}")
    banco_antigo = os.path.join(BASE_DIR, "assistencia.db")
    if not os.path.exists(DB_PATH) and os.path.exists(banco_antigo):
        PASTA_DADOS, DB_PATH = BASE_DIR, banco_antigo


# ------------------------------------------------------------------
# BANCO DE DADOS (SQLite) — os dados ficam salvos em dados_loja/assistencia.db
# e continuam lá mesmo depois de fechar o programa.
# ------------------------------------------------------------------
def get_conn():
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    return conn


def init_db():
    conn = get_conn()
    conn.executescript(
        """
        CREATE TABLE IF NOT EXISTS clientes (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            nome TEXT NOT NULL,
            telefone TEXT,
            endereco TEXT,
            whatsapp TEXT
        );
        CREATE TABLE IF NOT EXISTS aparelhos (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            cliente_id INTEGER,
            marca TEXT,
            modelo TEXT,
            senha TEXT,
            acessorios TEXT,
            defeitos TEXT,
            servico TEXT,
            autorizado INTEGER DEFAULT 0,
            valor TEXT,
            orcamento INTEGER DEFAULT 0,
            relatorio TEXT,
            observacoes TEXT,
            status TEXT DEFAULT 'em_manutencao',
            data_entrada TEXT,
            FOREIGN KEY(cliente_id) REFERENCES clientes(id)
        );
        CREATE TABLE IF NOT EXISTS pecas (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            nome TEXT NOT NULL,
            quantidade INTEGER DEFAULT 0,
            preco REAL DEFAULT 0
        );

        CREATE TABLE IF NOT EXISTS configuracoes (
            id INTEGER PRIMARY KEY CHECK (id = 1),
            nome_loja TEXT DEFAULT 'MINHA ASSISTÊNCIA',
            endereco TEXT DEFAULT '',
            telefone TEXT DEFAULT '',
            whatsapp TEXT DEFAULT '',
            instagram TEXT DEFAULT '',
            logo_path TEXT DEFAULT ''
        );
        CREATE TABLE IF NOT EXISTS preferencias (
            chave TEXT PRIMARY KEY,
            valor TEXT NOT NULL
        );
        CREATE TABLE IF NOT EXISTS historico_status (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            aparelho_id INTEGER NOT NULL,
            status_anterior TEXT,
            status_novo TEXT NOT NULL,
            data TEXT NOT NULL
        );
        CREATE INDEX IF NOT EXISTS idx_historico_aparelho ON historico_status(aparelho_id);
        CREATE TABLE IF NOT EXISTS seguranca_loja (
            id INTEGER PRIMARY KEY CHECK (id = 1),
            versao INTEGER NOT NULL DEFAULT 1,
            master_salt BLOB NOT NULL,
            recovery_salt BLOB NOT NULL,
            pergunta_recuperacao TEXT NOT NULL,
            chave_mestra_protegida TEXT NOT NULL,
            chave_recuperacao_protegida TEXT NOT NULL
        );
        """
    )

    # --- Migração automática: adiciona qualquer coluna que esteja faltando ---
    colunas_esperadas = {
        "cliente_id": "INTEGER",
        "marca": "TEXT",
        "modelo": "TEXT",
        "senha": "TEXT",
        "acessorios": "TEXT",
        "defeitos": "TEXT",
        "servico": "TEXT",
        "autorizado": "INTEGER DEFAULT 0",
        "valor": "TEXT",
        "orcamento": "INTEGER DEFAULT 0",
        "relatorio": "TEXT",
        "observacoes": "TEXT",
        "status": "TEXT DEFAULT 'em_manutencao'",
        "data_entrada": "TEXT",
        "senha_versao": "INTEGER DEFAULT 0",
        "prazo": "TEXT",
    }
    colunas_atuais = {row["name"] for row in conn.execute("PRAGMA table_info(aparelhos)")}
    for nome_col, tipo_col in colunas_esperadas.items():
        if nome_col not in colunas_atuais:
            conn.execute(f"ALTER TABLE aparelhos ADD COLUMN {nome_col} {tipo_col}")

    # --- Migração automática: troca o campo antigo "apelido" por "whatsapp" ---
    # Versões antigas do sistema usavam a coluna "apelido" na tabela clientes.
    # Criamos a nova coluna e copiamos os dados antigos para não perder informações.
    colunas_clientes = {
        row["name"] for row in conn.execute("PRAGMA table_info(clientes)")
    }

    if "apelido" in colunas_clientes and "whatsapp" not in colunas_clientes:
        # Banco antigo: renomeia a coluna sem perder os dados existentes.
        conn.execute("ALTER TABLE clientes RENAME COLUMN apelido TO whatsapp")
    elif "whatsapp" not in colunas_clientes:
        # Banco incompleto: cria a coluna nova.
        conn.execute("ALTER TABLE clientes ADD COLUMN whatsapp TEXT")
    elif "apelido" in colunas_clientes:
        # Se alguma versão tiver as duas colunas, preserva os dados antigos.
        conn.execute("""
            UPDATE clientes
            SET whatsapp = apelido
            WHERE (whatsapp IS NULL OR whatsapp = '')
              AND apelido IS NOT NULL
        """)

    # Garante que exista uma única configuração da loja.
    conn.execute(
        """INSERT OR IGNORE INTO configuracoes
           (id, nome_loja, endereco, telefone, whatsapp, instagram, logo_path)
           VALUES (1, 'MINHA ASSISTÊNCIA', '', '', '', '', '')"""
    )

    # Dados legados continuam válidos, mas são trazidos para os nomes canônicos.
    conn.execute("UPDATE aparelhos SET status = 'pronto' WHERE status = 'concluido'")
    config = conn.execute("SELECT logo_path FROM configuracoes WHERE id = 1").fetchone()
    if config:
        logo_relativa = migrar_logo(PASTA_DADOS, config["logo_path"] or "")
        if logo_relativa != (config["logo_path"] or ""):
            conn.execute("UPDATE configuracoes SET logo_path = ? WHERE id = 1", (logo_relativa,))

    conn.commit()
    conn.close()


def obter_preferencias():
    """Aparência e categorias (tema, cor principal, categorias desativadas, cores)."""
    import json

    conn = get_conn()
    try:
        rows = conn.execute("SELECT chave, valor FROM preferencias").fetchall()
    except sqlite3.OperationalError:
        rows = []
    conn.close()
    prefs = {}
    for r in rows:
        try:
            prefs[r["chave"]] = json.loads(r["valor"])
        except ValueError:
            pass
    return normalizar_preferencias(prefs)


def salvar_preferencias(prefs):
    import json

    prefs = normalizar_preferencias(prefs)
    conn = get_conn()
    conn.executemany(
        "INSERT INTO preferencias(chave, valor) VALUES (?, ?) "
        "ON CONFLICT(chave) DO UPDATE SET valor = excluded.valor",
        [(k, json.dumps(v, ensure_ascii=False)) for k, v in prefs.items()],
    )
    conn.commit()
    conn.close()
    return prefs


def contar_aparelhos_por_status():
    conn = get_conn()
    rows = conn.execute("SELECT status, COUNT(*) AS n FROM aparelhos GROUP BY status").fetchall()
    conn.close()
    contagem = {}
    for r in rows:
        st = normalizar_status(r["status"])
        contagem[st] = contagem.get(st, 0) + r["n"]
    return contagem


def obter_configuracoes():
    conn = get_conn()
    row = conn.execute(
        "SELECT * FROM configuracoes WHERE id = 1"
    ).fetchone()
    conn.close()

    if row:
        return dict(row)

    return {
        "id": 1,
        "nome_loja": "MINHA ASSISTÊNCIA",
        "endereco": "",
        "telefone": "",
        "whatsapp": "",
        "instagram": "",
        "logo_path": "",
    }


def salvar_configuracoes(nome_loja, endereco, telefone, whatsapp, instagram, logo_path=""):
    """Salva/atualiza a única configuração da loja no SQLite."""
    conn = get_conn()
    try:
        conn.execute(
            """INSERT INTO configuracoes
               (id, nome_loja, endereco, telefone, whatsapp, instagram, logo_path)
               VALUES (1, ?, ?, ?, ?, ?, ?)
               ON CONFLICT(id) DO UPDATE SET
                   nome_loja = excluded.nome_loja,
                   endereco = excluded.endereco,
                   telefone = excluded.telefone,
                   whatsapp = excluded.whatsapp,
                   instagram = excluded.instagram,
                   logo_path = excluded.logo_path""",
            (
                str(nome_loja or "").strip(),
                str(endereco or "").strip(),
                str(telefone or "").strip(),
                str(whatsapp or "").strip(),
                str(instagram or "").strip(),
                migrar_logo(PASTA_DADOS, str(logo_path or "").strip()),
            ),
        )
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()


def proximo_numero_os():
    """Retorna o próximo número de OS sem reutilizar números já gerados."""
    conn = get_conn()
    row = conn.execute(
        "SELECT COALESCE(MAX(id), 0) AS maior_id FROM aparelhos"
    ).fetchone()
    maior_id = int(row["maior_id"] or 0)

    # O AUTOINCREMENT do SQLite mantém o maior ID já utilizado,
    # inclusive quando uma OS antiga é excluída.
    seq_row = conn.execute(
        "SELECT seq FROM sqlite_sequence WHERE name = 'aparelhos'"
    ).fetchone()
    sequencia = int(seq_row["seq"] or 0) if seq_row else 0

    conn.close()
    return max(maior_id, sequencia) + 1


def mascara_telefone(controle, ao_formatar=None):
    """Formata o campo como (31) 99999-9999 enquanto o usuário digita.

    Para não perder números ao digitar rápido (o mesmo problema que havia com
    o maiúsculo), o campo só é reescrito quando falta um separador (no 1º
    dígito "(", no 3º ") " e no traço) e só depois de uma pausa curta na
    digitação. Nos outros dígitos o texto já está no formato certo e nada é
    enviado de volta. Ao sair do campo o número é
    conferido de novo (+55, 0 na frente, número sem DDD).
    """
    controle.keyboard_type = ft.KeyboardType.PHONE
    if not controle.hint_text:
        controle.hint_text = "(31) 99999-9999"
    if controle.value:
        controle.value = formatar_telefone(controle.value)
    ao_mudar_original = controle.on_change
    teclas = {"n": 0}

    async def ao_digitar(e):
        import asyncio
        teclas["n"] += 1
        minha_tecla = teclas["n"]
        if ao_mudar_original:
            ao_mudar_original(e)
        # Espera uma pausa curta na digitação antes de reescrever o campo:
        # se outra tecla chegar nesse meio tempo, quem formata é ela.
        await asyncio.sleep(0.3)
        if minha_tecla != teclas["n"]:
            return
        atual = e.control.value or ""
        formatado = formatar_telefone_digitando(atual)
        if formatado != atual:
            e.control.value = formatado
            e.control.selection = ft.TextSelection(len(formatado), len(formatado))
            e.control.update()
        if ao_formatar:
            ao_formatar(formatado)

    def ao_sair(e):
        formatado = formatar_telefone(e.control.value)
        if formatado != (e.control.value or ""):
            e.control.value = formatado
            e.control.update()
        if ao_formatar:
            ao_formatar(formatado)

    controle.on_change = ao_digitar
    controle.on_blur = ao_sair
    return controle


def abrir_link(url):
    """Abre o link no navegador padrão do Windows (Chrome, Edge...).

    Não usa page.launch_url do Flet: em algumas versões ele virou assíncrono
    e o link simplesmente não abria."""
    try:
        if os.name == "nt":
            os.startfile(url)
            return True
        import webbrowser
        return webbrowser.open(url)
    except Exception:
        import webbrowser
        return webbrowser.open(url)


def formatar_os(numero):
    """Formata a OS com quatro dígitos: 1 -> 0001."""
    return f"OS {int(numero):04d}"


TEXTO_CONDICOES_OS = (
    "A loja não se responsabiliza por chips, cartões de memória e dados deixados no aparelho; faça backup antes do serviço. "
    "O aparelho só será entregue mediante apresentação desta via ou documento do titular. "
    "Aparelhos não retirados em até 90 dias após o aviso de conclusão poderão ter taxa de armazenamento."
)


def imprimir_nota_entrada(dados, numero_os):
    """Gera a OS em uma folha A4 com duas vias (cliente e loja), uma em cada metade."""
    from reportlab.lib.utils import simpleSplit

    pasta_impressoes = os.path.join(PASTA_DADOS, "impressoes")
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
    logo = caminho_logo(PASTA_DADOS, config.get("logo_path") or "")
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

    pasta_impressoes = os.path.join(PASTA_DADOS, "impressoes")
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
    logo = caminho_logo(PASTA_DADOS, config.get("logo_path") or "")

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


def calcular_status_automatico(dados, status_padrao="em_orcamento"):
    """Define o status pelas marcações da tela. Serviço autorizado tem prioridade."""
    return status_inicial(dados) if dados.get("autorizado") or dados.get("orcamento") else normalizar_status(dados.get("status", status_padrao))

def maiusculo(texto):
    return str(texto or "").strip().upper()


def senha_para_banco(senha):
    """Nunca grava uma nova senha de aparelho sem a sessão protegida aberta."""
    if not senha:
        return "", 1
    if not SENHA_DATA_KEY:
        raise ValueError("Desbloqueie a senha-mestra antes de salvar senhas de aparelhos.")
    return criptografar_senha(senha, SENHA_DATA_KEY), 1


def senha_para_edicao(valor):
    return descriptografar_senha(valor, SENHA_DATA_KEY)

def registrar_status(conn, aparelho_id, novo_status, status_anterior=None):
    """Grava uma mudança de status no histórico do aparelho."""
    if status_anterior == novo_status:
        return
    conn.execute(
        """INSERT INTO historico_status (aparelho_id, status_anterior, status_novo, data)
           VALUES (?, ?, ?, ?)""",
        (aparelho_id, status_anterior, novo_status, datetime.now().strftime("%Y-%m-%d %H:%M:%S")),
    )


def mudar_status_aparelho(aparelho_id, novo_status):
    """Altera o status do aparelho e registra a mudança no histórico."""
    novo_status = normalizar_status(novo_status)
    conn = get_conn()
    atual = conn.execute("SELECT status FROM aparelhos WHERE id = ?", (aparelho_id,)).fetchone()
    conn.execute("UPDATE aparelhos SET status = ? WHERE id = ?", (novo_status, aparelho_id))
    if atual is not None:
        registrar_status(conn, aparelho_id, novo_status, normalizar_status(atual["status"]))
    conn.commit()
    conn.close()


def salvar_orcamento(aparelho_id, diagnostico, servico, valor, prazo):
    """Grava o orçamento do aparelho (diagnóstico, serviço, valor e prazo)."""
    conn = get_conn()
    conn.execute(
        """UPDATE aparelhos SET relatorio = ?, servico = ?, valor = ?, prazo = ?, orcamento = 1
           WHERE id = ?""",
        (diagnostico, servico, valor, prazo, aparelho_id),
    )
    conn.commit()
    conn.close()


def mover_aparelhos_de_categoria(origem, destino):
    """Move todos os aparelhos de uma categoria para outra (com histórico). Retorna quantos."""
    origem, destino = normalizar_status(origem), normalizar_status(destino)
    if origem == destino:
        return 0
    conn = get_conn()
    linhas = conn.execute("SELECT id, status FROM aparelhos").fetchall()
    ids = [r["id"] for r in linhas if normalizar_status(r["status"]) == origem]
    for aparelho_id in ids:
        conn.execute("UPDATE aparelhos SET status = ? WHERE id = ?", (destino, aparelho_id))
        registrar_status(conn, aparelho_id, destino, origem)
    conn.commit()
    conn.close()
    return len(ids)


def obter_cliente(cliente_id):
    conn = get_conn()
    row = conn.execute("SELECT * FROM clientes WHERE id = ?", (cliente_id,)).fetchone()
    conn.close()
    return row


def entrega_do_aparelho(aparelho):
    """(rótulo curto, descrição, cor) se o aparelho está entregue e se sabe de onde veio."""
    if normalizar_status(aparelho["status"]) != "entregue":
        return None
    try:
        origem = aparelho["entregue_de"]
    except (IndexError, KeyError):
        return None
    return info_entrega(origem)


def texto_mudanca_status(status_anterior, status_novo, info_status):
    """Texto de uma linha do histórico, com o tipo de entrega quando for o caso."""
    novo = info_status[normalizar_status(status_novo)]
    if not status_anterior:
        return f"Status inicial: {novo[1]}"
    anterior = info_status[normalizar_status(status_anterior)]
    texto = f"{anterior[1]} → {novo[1]}"
    if normalizar_status(status_novo) == "entregue":
        entrega = info_entrega(status_anterior)
        if entrega:
            texto += f" • {entrega[1]}"
    return texto


def listar_aparelhos_do_cliente(cliente_id):
    conn = get_conn()
    rows = conn.execute(
        """SELECT a.*,
                  (SELECT h.status_anterior FROM historico_status h
                   WHERE h.aparelho_id = a.id AND h.status_novo = 'entregue'
                   ORDER BY h.data DESC, h.id DESC LIMIT 1) AS entregue_de
           FROM aparelhos a WHERE a.cliente_id = ? ORDER BY a.id DESC""",
        (cliente_id,),
    ).fetchall()
    conn.close()
    return rows


def listar_historico_status(aparelho_ids):
    """Retorna {aparelho_id: [mudanças em ordem cronológica]}."""
    historico = {i: [] for i in aparelho_ids}
    if not historico:
        return historico
    conn = get_conn()
    marcadores = ",".join("?" for _ in historico)
    rows = conn.execute(
        f"""SELECT * FROM historico_status WHERE aparelho_id IN ({marcadores})
            ORDER BY data, id""",
        list(historico),
    ).fetchall()
    conn.close()
    for r in rows:
        historico[r["aparelho_id"]].append(r)
    return historico


def salvar_nota(dados):
    conn = get_conn()
    cur = conn.cursor()
    senha_banco, senha_versao = senha_para_banco(dados["senha"])
    cliente_id = dados.get("cliente_id")
    existe = cliente_id and cur.execute(
        "SELECT 1 FROM clientes WHERE id = ?", (cliente_id,)
    ).fetchone()
    if existe:
        # Cliente escolhido nas sugestões: reaproveita o cadastro
        # e atualiza os dados caso tenham sido corrigidos na nota.
        cur.execute(
            "UPDATE clientes SET nome = ?, telefone = ?, endereco = ?, whatsapp = ? WHERE id = ?",
            (dados["nome"], dados["telefone"], dados["endereco"], dados["whatsapp"], cliente_id),
        )
    else:
        cur.execute(
            "INSERT INTO clientes (nome, telefone, endereco, whatsapp) VALUES (?, ?, ?, ?)",
            (dados["nome"], dados["telefone"], dados["endereco"], dados["whatsapp"]),
        )
        cliente_id = cur.lastrowid
    cur.execute(
                 """INSERT INTO aparelhos
            (cliente_id, marca, modelo, senha, senha_versao, acessorios, defeitos, servico, autorizado, valor,
             orcamento, relatorio, observacoes, status, data_entrada)
           VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
        (
            cliente_id,
            dados["marca"], dados["modelo"], senha_banco, senha_versao, dados["acessorios"],
                         dados["defeitos"], dados["servico"], 1 if dados["autorizado"] else 0, dados["valor"],
            1 if dados["orcamento"] else 0, dados["relatorio"], dados["observacoes"],
            status_permitido(calcular_status_automatico(dados)),
            datetime.now().strftime("%d/%m/%Y %H:%M"),
        ),
    )
    # GARANTIA: depois de inserir, força novamente o status no próprio banco.
    # Isso evita que qualquer valor padrão/status anterior substitua a regra dos checkboxes.
    aparelho_id = cur.lastrowid
    if dados.get("autorizado"):
        status_final = "aguardando_peca"
    elif dados.get("orcamento"):
        status_final = "em_orcamento"
    else:
        status_final = dados.get("status", "em_orcamento")
    # Categoria desativada nas Configurações: usa a próxima ativa.
    status_final = status_permitido(normalizar_status(status_final))

    cur.execute(
        "UPDATE aparelhos SET status = ? WHERE id = ?",
        (status_final, aparelho_id),
    )
    registrar_status(conn, aparelho_id, normalizar_status(status_final))

    conn.commit()
    conn.close()


def adicionar_cliente(nome, telefone="", endereco="", whatsapp=""):
    conn = get_conn()
    cur = conn.cursor()
    cur.execute(
        "INSERT INTO clientes (nome, telefone, endereco, whatsapp) VALUES (?, ?, ?, ?)",
        (nome, telefone, endereco, whatsapp),
    )
    cliente_id = cur.lastrowid
    conn.commit()
    conn.close()
    return cliente_id


def atualizar_cliente(cliente_id, nome, telefone, endereco, whatsapp):
    conn = get_conn()
    conn.execute(
        """UPDATE clientes SET nome = ?, telefone = ?, endereco = ?, whatsapp = ?
           WHERE id = ?""",
        (nome, telefone, endereco, whatsapp, cliente_id),
    )
    conn.commit()
    conn.close()


def excluir_cliente(cliente_id):
    conn = get_conn()
    conn.execute(
        "DELETE FROM historico_status WHERE aparelho_id IN (SELECT id FROM aparelhos WHERE cliente_id = ?)",
        (cliente_id,),
    )
    conn.execute("DELETE FROM aparelhos WHERE cliente_id = ?", (cliente_id,))
    conn.execute("DELETE FROM clientes WHERE id = ?", (cliente_id,))
    conn.commit()
    conn.close()


CAMINHO_MODELOS = os.path.join(BASE_DIR, "dados", "modelos_celulares.json")


def listar_modelos_cadastrados():
    """Marca/modelo já usados nas notas, do mais recente para o mais antigo."""
    conn = get_conn()
    rows = conn.execute(
        """SELECT marca, modelo, MAX(id) AS ultimo FROM aparelhos
           WHERE TRIM(COALESCE(modelo, '')) <> ''
           GROUP BY UPPER(TRIM(marca)), UPPER(TRIM(modelo))
           ORDER BY ultimo DESC"""
    ).fetchall()
    conn.close()
    return [(r["marca"], r["modelo"]) for r in rows]


def sugestoes_de_modelo(page, campo_marca, campo_modelo, ao_escolher=None, max_visiveis=6):
    """Liga a lista de sugestões de modelos aos campos Marca e Modelo.

    Digitar em Marca busca pela marca; em Modelo, pelo nome ou código, dando
    preferência à marca já preenchida. Clicar preenche os dois campos (em
    maiúsculo). Devolve o Container da lista, para colocar abaixo dos campos;
    caixa.esconder() fecha a lista."""
    catalogo = {"itens": None}
    lista = ft.Column(spacing=0, tight=True, scroll=ft.ScrollMode.AUTO)
    caixa = ft.Container(
        content=lista,
        visible=False,
        bgcolor=T["superficie"],
        border=ft.Border.all(1, T["primaria_borda"]),
        border_radius=8,
        padding=ft.Padding.symmetric(horizontal=4, vertical=4),
    )

    def esconder():
        lista.controls = []
        caixa.visible = False

    def escolher(sugestao):
        def handler(e):
            texto_modelo = sugestao["modelo"]
            if sugestao["codigo"]:
                texto_modelo = f"{texto_modelo} ({sugestao['codigo']})"
            campo_marca.value = maiusculo(sugestao["marca"])
            campo_modelo.value = maiusculo(texto_modelo)
            esconder()
            if ao_escolher:
                ao_escolher()
            page.update()

        return handler

    def item(sugestao):
        codigos = sugestao["codigos"]
        if sugestao["codigo"]:
            detalhe = f"Código {sugestao['codigo']}"
        elif codigos:
            detalhe = "Códigos: " + ", ".join(codigos[:4]) + ("…" if len(codigos) > 4 else "")
        else:
            detalhe = "Sem código na base"
        marca_txt = maiusculo(sugestao["marca"]) if sugestao["aprendido"] else sugestao["marca"]
        modelo_txt = maiusculo(sugestao["modelo"]) if sugestao["aprendido"] else sugestao["modelo"]
        return ft.Container(
            content=ft.Row(
                [
                    ft.Icon(
                        ft.Icons.HISTORY_ROUNDED if sugestao["aprendido"] else ft.Icons.SMARTPHONE_ROUNDED,
                        size=18, color=T["primaria"],
                    ),
                    ft.Text(marca_txt, size=12, weight=ft.FontWeight.BOLD, color=T["suave"], width=82),
                    ft.Text(modelo_txt, size=14, weight=ft.FontWeight.BOLD, color=T["texto"]),
                    ft.Text(detalhe, size=11, color=T["suave2"], expand=True,
                            max_lines=1, overflow=ft.TextOverflow.ELLIPSIS),
                ],
                spacing=10,
            ),
            padding=ft.Padding.symmetric(horizontal=10, vertical=6),
            border_radius=6,
            ink=True,
            on_click=escolher(sugestao),
        )

    def atualizar(texto, marca_preferida=""):
        if catalogo["itens"] is None:  # carrega só quando começar a digitar
            catalogo["itens"] = carregar_catalogo_modelos(CAMINHO_MODELOS, listar_modelos_cadastrados())
        encontrados = buscar_modelos(catalogo["itens"], texto, marca_preferida, limite=30)
        lista.controls = [item(m) for m in encontrados]
        lista.height = min(len(encontrados), max_visiveis) * 38 if encontrados else None
        caixa.visible = bool(encontrados)
        page.update()

    antes_marca = campo_marca.on_change
    antes_modelo = campo_modelo.on_change

    def marca_mudou(e):
        if antes_marca:
            antes_marca(e)
        atualizar(e.control.value or "")

    def modelo_mudou(e):
        if antes_modelo:
            antes_modelo(e)
        atualizar(e.control.value or "", campo_marca.value or "")

    campo_marca.on_change = marca_mudou
    campo_modelo.on_change = modelo_mudou
    caixa.esconder = esconder
    return caixa


def listar_clientes():
    conn = get_conn()
    rows = conn.execute(
        """SELECT c.*, COUNT(a.id) as total_aparelhos
           FROM clientes c
           LEFT JOIN aparelhos a ON a.cliente_id = c.id
           GROUP BY c.id
           ORDER BY c.id DESC"""
    ).fetchall()
    conn.close()
    return rows


def _data_ordenavel(texto):
    """Converte '21/08/2026 14:30' em '2026-08-21 14:30:00' para ordenar."""
    try:
        return datetime.strptime(texto, "%d/%m/%Y %H:%M").strftime("%Y-%m-%d %H:%M:%S")
    except (TypeError, ValueError):
        return ""


def listar_aparelhos():
    """Lista os aparelhos do mais recentemente movimentado para o mais antigo.

    Movimentação = última mudança de status (histórico). Sem histórico,
    vale a data de entrada. Assim, um aparelho que acabou de mudar de
    categoria aparece no topo da nova coluna.
    """
    conn = get_conn()
    rows = conn.execute(
        """SELECT a.*, c.nome as cliente_nome, c.telefone as cliente_telefone,
                  (SELECT MAX(h.data) FROM historico_status h WHERE h.aparelho_id = a.id)
                      AS ultima_movimentacao,
                  (SELECT h.status_anterior FROM historico_status h
                   WHERE h.aparelho_id = a.id AND h.status_novo = 'entregue'
                   ORDER BY h.data DESC, h.id DESC LIMIT 1) AS entregue_de
           FROM aparelhos a
           LEFT JOIN clientes c ON c.id = a.cliente_id
           ORDER BY a.id DESC"""
    ).fetchall()
    conn.close()
    return sorted(
        rows,
        key=lambda r: (r["ultima_movimentacao"] or _data_ordenavel(r["data_entrada"]), r["id"]),
        reverse=True,
    )


def adicionar_aparelho(dados):
    conn = get_conn()
    senha_banco, senha_versao = senha_para_banco(dados["senha"])
    cur = conn.cursor()
    cur.execute(
        """INSERT INTO aparelhos
        (cliente_id, marca, modelo, senha, senha_versao, acessorios, defeitos, servico,
         autorizado, valor, orcamento, relatorio, observacoes, status, data_entrada)
        VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
        (
            dados["cliente_id"],
            dados["marca"],
            dados["modelo"],
            senha_banco,
            senha_versao,
            dados["acessorios"],
            dados["defeitos"],
            dados["servico"],
            1 if dados["autorizado"] else 0,
            dados["valor"],
            1 if dados["orcamento"] else 0,
            dados["relatorio"],
            dados["observacoes"],
            status_permitido(calcular_status_automatico(dados, dados.get("status", "em_manutencao"))),
            dados.get("data_entrada") or datetime.now().strftime("%d/%m/%Y %H:%M"),
        ),
    )
    aparelho_id = cur.lastrowid
    status_gravado = conn.execute(
        "SELECT status FROM aparelhos WHERE id = ?", (aparelho_id,)
    ).fetchone()["status"]
    registrar_status(conn, aparelho_id, normalizar_status(status_gravado))
    conn.commit()
    conn.close()

def atualizar_aparelho(aparelho_id, dados):
    conn = get_conn()
    if dados.get("manter_senha"):
        # A senha protegida não pôde ser lida: mantém a que já está no banco.
        atual = conn.execute(
            "SELECT senha, senha_versao FROM aparelhos WHERE id = ?", (aparelho_id,)
        ).fetchone()
        senha_banco, senha_versao = atual["senha"], atual["senha_versao"]
    else:
        senha_banco, senha_versao = senha_para_banco(dados["senha"])
    conn.execute(
        """UPDATE aparelhos SET cliente_id = ?, marca = ?, modelo = ?, senha = ?,
           senha_versao = ?,
           acessorios = ?, defeitos = ?, servico = ?, autorizado = ?, valor = ?, orcamento = ?,
           relatorio = ?, observacoes = ? WHERE id = ?""",
        (
            dados["cliente_id"], dados["marca"], dados["modelo"], senha_banco, senha_versao,
            dados["acessorios"], dados["defeitos"], dados["servico"],1 if dados["autorizado"] else 0, dados["valor"], 1 if dados["orcamento"] else 0, dados["relatorio"],
            dados["observacoes"], aparelho_id,
        ),
    )
    conn.commit()
    conn.close()


def excluir_aparelho(aparelho_id):
    conn = get_conn()
    conn.execute("DELETE FROM historico_status WHERE aparelho_id = ?", (aparelho_id,))
    conn.execute("DELETE FROM aparelhos WHERE id = ?", (aparelho_id,))
    conn.commit()
    conn.close()


def marcar_aparelho_concluido(aparelho_id):
    mudar_status_aparelho(aparelho_id, "pronto")


def listar_pecas():
    conn = get_conn()
    rows = conn.execute("SELECT * FROM pecas ORDER BY nome ASC").fetchall()
    conn.close()
    return rows


def adicionar_peca(nome, quantidade, preco):
    conn = get_conn()
    conn.execute(
        "INSERT INTO pecas (nome, quantidade, preco) VALUES (?, ?, ?)",
        (nome, quantidade, preco),
    )
    conn.commit()
    conn.close()


def atualizar_peca(peca_id, nome, quantidade, preco):
    conn = get_conn()
    conn.execute(
        "UPDATE pecas SET nome = ?, quantidade = ?, preco = ? WHERE id = ?",
        (nome, quantidade, preco, peca_id),
    )
    conn.commit()
    conn.close()


def excluir_peca(peca_id):
    conn = get_conn()
    conn.execute("DELETE FROM pecas WHERE id = ?", (peca_id,))
    conn.commit()
    conn.close()


def obter_estatisticas():
    conn = get_conn()
    estatisticas = estatisticas_por_status(conn)
    clientes = conn.execute("SELECT COUNT(*) FROM clientes").fetchone()[0]
    conn.close()
    return {**estatisticas, "clientes": clientes}


def main(page: ft.Page):
    global SENHA_DATA_KEY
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
            global SENHA_DATA_KEY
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
                    SENHA_DATA_KEY = recuperar_senha_mestra(conn, resposta_f.value or "", senha_f.value or "")
                elif configurada:
                    SENHA_DATA_KEY = desbloquear_com_senha(conn, senha_f.value or "")
                else:
                    SENHA_DATA_KEY = configurar_seguranca(
                        conn, senha_f.value or "", pergunta_f.value or "", resposta_f.value or ""
                    )
                    migrar_senhas(conn, SENHA_DATA_KEY)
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

    # ------------------------------------------------------------------
    # PÁGINA: INÍCIO
    # ------------------------------------------------------------------
    def cartao_inicio(icone, cor, titulo, subtitulo, destino):
        return ft.Container(
            content=ft.Column(
                [
                    ft.Icon(icone, size=30, color=cor),
                    ft.Container(height=10),
                    ft.Text(titulo, size=17, weight=ft.FontWeight.BOLD, color=T["texto"]),
                    ft.Text(subtitulo, size=12, color=T["suave"]),
                ],
                spacing=2,
                horizontal_alignment=ft.CrossAxisAlignment.START,
            ),
            width=300,
            height=190,
            bgcolor=T["superficie"],
            border_radius=10,
            padding=24,
            ink=True,
            on_click=lambda e, c=destino: navegar(c),
            shadow=sombra_cartao,
        )

    def pagina_inicio():
        cartoes = ft.Row(
            [
                cartao_inicio(ft.Icons.ASSIGNMENT_ROUNDED, T["primaria"], "Nota de Entrada",
                               "Cadastrar um novo aparelho", "nota_entrada"),
                cartao_inicio(ft.Icons.PEOPLE_ROUNDED, T["primaria"], "Clientes",
                               "Consultar clientes", "clientes"),
                cartao_inicio(ft.Icons.PHONE_ANDROID_ROUNDED, T["primaria"], "Aparelhos",
                               "Consultar aparelhos", "aparelhos"),
                cartao_inicio(ft.Icons.SETTINGS_INPUT_COMPONENT_ROUNDED, T["primaria"], "Peças",
                               "Controlar estoque de peças", "pecas"),
                cartao_inicio(ft.Icons.BAR_CHART_ROUNDED, T["primaria"], "Desempenho",
                               "Visualizar estatísticas", "desempenho"),
                cartao_inicio(ft.Icons.SETTINGS_ROUNDED, T["primaria"], "Configurações",
                               "Configurar o sistema", "config"),
            ],
            wrap=True,
            spacing=20,
            run_spacing=20,
        )

        return ft.Column(
            [
                ft.Text("Bem-vindo!", size=30, weight=ft.FontWeight.BOLD, color=T["texto"]),
                ft.Text("Sistema de gerenciamento da assistência técnica.",
                        size=14, color=T["suave"]),
                ft.Container(height=20),
                cartoes,
            ],
            spacing=4,
            scroll=ft.ScrollMode.AUTO,
            expand=True,
        )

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
            caminho_fisico = pendente or caminho_logo(PASTA_DADOS, caminho)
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
                    logo_para_salvar = salvar_logo(PASTA_DADOS, logo_pendente[0])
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
                    remover_logo_gerenciada(PASTA_DADOS, logo_anterior)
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
            remover_logo_gerenciada(PASTA_DADOS, logo_atual)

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


    # ------------------------------------------------------------------
    # PÁGINAS SIMPLES (placeholders)
    # ------------------------------------------------------------------
    def pagina_generica(titulo, subtitulo):
        return ft.Column(
            [
                ft.Text(titulo, size=24, weight=ft.FontWeight.BOLD, color=T["texto"]),
                ft.Text(subtitulo, size=13, color=T["suave"]),
                ft.Container(height=20),
                ft.Container(
                    content=ft.Column(
                        [
                            ft.Icon(ft.Icons.CONSTRUCTION, size=48, color=T["apagado"]),
                            ft.Text("Em construção", color=T["suave2"]),
                        ],
                        horizontal_alignment=ft.CrossAxisAlignment.CENTER,
                        alignment=ft.MainAxisAlignment.CENTER,
                    ),
                    alignment=ft.Alignment.CENTER,
                    bgcolor=T["superficie"],
                    border_radius=12,
                    border=ft.Border.all(1, T["borda"]),
                    padding=60,
                ),
            ],
            spacing=8,
            expand=True,
        )

    paginas = {
        "inicio": pagina_inicio,
        "nota_entrada": pagina_nota_entrada,
        "clientes": pagina_clientes,
        "aparelhos": pagina_aparelhos,
        "pecas": pagina_pecas,
        "desempenho": pagina_desempenho,
        "config": pagina_configuracoes,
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
        logo = caminho_logo(PASTA_DADOS, config.get("logo_path") or "")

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
                        content=ft.Text(f"versão {VERSAO_APP}", size=10, color=T["apagado"]),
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

    montar_estrutura()
    navegar("inicio")
    abrir_dialogo_seguranca()


if __name__ == "__main__":
    ft.run(main)
