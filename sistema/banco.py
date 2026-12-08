"""Banco de dados (SQLite) e pastas da loja: tudo que lê ou grava dados."""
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


def formatar_os(numero):
    """Formata a OS com quatro dígitos: 1 -> 0001."""
    return f"OS {int(numero):04d}"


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
