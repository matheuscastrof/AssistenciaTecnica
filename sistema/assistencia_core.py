"""Regras compartilhadas de status, senhas protegidas e arquivos da loja."""

import base64
import hashlib
import os
import shutil
import re
import unicodedata
from pathlib import Path

from cryptography.fernet import Fernet, InvalidToken


STATUS_INFO = {
    "em_orcamento": ("#2583E8", "Em Orçamento", "Orçamento em elaboração", "REQUEST_QUOTE_ROUNDED"),
    "aguardando_autorizacao": ("#6738E8", "Aguardando Autorização", "Aguardando resposta do cliente", "SHIELD_ROUNDED"),
    "aguardando_peca": ("#F39A16", "Aguardando Peça", "Aguardando chegada de peça", "INVENTORY_2_ROUNDED"),
    "em_manutencao": ("#F5A623", "Em Manutenção", "Reparo em andamento", "BUILD_ROUNDED"),
    "pronto": ("#17B96B", "Aparelho Pronto", "Pronto para retirada", "PHONE_ANDROID_ROUNDED"),
    "entregue": ("#7A5AF8", "Aparelho Entregue", "Entregue ao cliente", "LOCAL_SHIPPING_ROUNDED"),
    "sem_solucao": ("#E51D25", "Sem Solução", "Sem solução no momento", "BUILD_ROUNDED"),
}
STATUS_ORDER = tuple(STATUS_INFO)
LEGACY_STATUS = {"concluido": "pronto"}
CONCLUDED_STATUSES = ("pronto", "entregue")

# Como o aparelho foi entregue, conforme a categoria em que estava antes
# de ir para "entregue": (rótulo curto, descrição).
ENTREGA_INFO = {
    "pronto": ("Consertado", "Entregue consertado"),
    "sem_solucao": ("Sem solução", "Entregue sem solução"),
    "em_orcamento": ("Em orçamento", "Entregue ainda em orçamento"),
    "aguardando_autorizacao": ("Sem autorização", "Entregue sem autorização do serviço"),
    "aguardando_peca": ("Sem peça", "Entregue aguardando peça"),
    "em_manutencao": ("Em manutenção", "Entregue durante a manutenção"),
}
ENCRYPTED_PREFIX = "enc:v1:"


def normalizar_status(status):
    status = (status or "aguardando_autorizacao").strip()
    return LEGACY_STATUS.get(status, status if status in STATUS_INFO else "aguardando_autorizacao")


def status_inicial(dados):
    """Regra operacional escolhida para novas OS."""
    if dados.get("autorizado"):
        return "aguardando_peca"
    if dados.get("orcamento"):
        return "em_orcamento"
    return "aguardando_autorizacao"


def estatisticas_por_status(conn):
    contagens = {status: 0 for status in STATUS_ORDER}
    for row in conn.execute("SELECT status, COUNT(*) AS total FROM aparelhos GROUP BY status"):
        contagens[normalizar_status(row["status"])] += int(row["total"])
    total = sum(contagens.values())
    return {
        "por_status": contagens,
        "recebidos": total,
        "em_manutencao": contagens["em_manutencao"],
        "concluidos": sum(contagens[status] for status in CONCLUDED_STATUSES),
    }


def _derive_fernet_key(secret, salt):
    material = hashlib.pbkdf2_hmac(
        "sha256", (secret or "").encode("utf-8"), salt, 600_000, dklen=32
    )
    return base64.urlsafe_b64encode(material)


def _encrypt_for_secret(data_key, secret, salt):
    return Fernet(_derive_fernet_key(secret, salt)).encrypt(data_key).decode("ascii")


def _decrypt_for_secret(token, secret, salt):
    return Fernet(_derive_fernet_key(secret, salt)).decrypt(token.encode("ascii"))


def obter_seguranca(conn):
    row = conn.execute("SELECT * FROM seguranca_loja WHERE id = 1").fetchone()
    return dict(row) if row else None


def configurar_seguranca(conn, senha_mestra, pergunta_recuperacao, resposta_recuperacao):
    if len(senha_mestra or "") < 8:
        raise ValueError("A senha-mestra deve ter ao menos 8 caracteres.")
    if not (pergunta_recuperacao or "").strip() or not (resposta_recuperacao or "").strip():
        raise ValueError("Informe a pergunta e a resposta de recuperação.")
    data_key = Fernet.generate_key()
    master_salt, recovery_salt = os.urandom(16), os.urandom(16)
    conn.execute(
        """INSERT INTO seguranca_loja
           (id, versao, master_salt, recovery_salt, pergunta_recuperacao,
            chave_mestra_protegida, chave_recuperacao_protegida)
           VALUES (1, 1, ?, ?, ?, ?, ?)
           ON CONFLICT(id) DO UPDATE SET versao=1, master_salt=excluded.master_salt,
             recovery_salt=excluded.recovery_salt, pergunta_recuperacao=excluded.pergunta_recuperacao,
             chave_mestra_protegida=excluded.chave_mestra_protegida,
             chave_recuperacao_protegida=excluded.chave_recuperacao_protegida""",
        (
            master_salt, recovery_salt, pergunta_recuperacao.strip(),
            _encrypt_for_secret(data_key, senha_mestra, master_salt),
            _encrypt_for_secret(data_key, resposta_recuperacao, recovery_salt),
        ),
    )
    return data_key


def desbloquear_com_senha(conn, senha_mestra):
    config = obter_seguranca(conn)
    if not config:
        raise ValueError("A senha-mestra ainda não foi configurada.")
    try:
        return _decrypt_for_secret(config["chave_mestra_protegida"], senha_mestra, config["master_salt"])
    except InvalidToken as erro:
        raise ValueError("Senha-mestra incorreta.") from erro


def recuperar_senha_mestra(conn, resposta_recuperacao, nova_senha_mestra):
    if len(nova_senha_mestra or "") < 8:
        raise ValueError("A nova senha-mestra deve ter ao menos 8 caracteres.")
    config = obter_seguranca(conn)
    if not config:
        raise ValueError("A senha-mestra ainda não foi configurada.")
    try:
        data_key = _decrypt_for_secret(
            config["chave_recuperacao_protegida"], resposta_recuperacao, config["recovery_salt"]
        )
    except InvalidToken as erro:
        raise ValueError("Resposta de recuperação incorreta.") from erro
    salt = os.urandom(16)
    conn.execute(
        "UPDATE seguranca_loja SET master_salt=?, chave_mestra_protegida=? WHERE id=1",
        (salt, _encrypt_for_secret(data_key, nova_senha_mestra, salt)),
    )
    return data_key


def criptografar_senha(valor, data_key):
    if not valor:
        return ""
    if str(valor).startswith(ENCRYPTED_PREFIX):
        return valor
    return ENCRYPTED_PREFIX + Fernet(data_key).encrypt(str(valor).encode("utf-8")).decode("ascii")


def descriptografar_senha(valor, data_key):
    if not valor:
        return ""
    if not str(valor).startswith(ENCRYPTED_PREFIX):
        return str(valor)
    if not data_key:
        raise ValueError("Desbloqueie a senha-mestra para acessar a senha do aparelho.")
    try:
        return Fernet(data_key).decrypt(str(valor)[len(ENCRYPTED_PREFIX):].encode("ascii")).decode("utf-8")
    except InvalidToken as erro:
        raise ValueError("Não foi possível ler a senha protegida do aparelho.") from erro


def migrar_senhas(conn, data_key):
    """Cifra registros legados em texto aberto na mesma transação do chamador."""
    rows = conn.execute(
        "SELECT id, senha FROM aparelhos WHERE senha IS NOT NULL AND senha != '' AND senha_versao = 0"
    ).fetchall()
    for row in rows:
        conn.execute(
            "UPDATE aparelhos SET senha=?, senha_versao=1 WHERE id=?",
            (criptografar_senha(row["senha"], data_key), row["id"]),
        )
    return len(rows)


def caminho_logo(base_dir, valor):
    """Resolve apenas logos pertencentes à pasta configuracoes do projeto."""
    if not valor:
        return ""
    base = Path(base_dir).resolve()
    candidate = (base / valor).resolve() if not os.path.isabs(valor) else Path(valor).resolve()
    config_dir = (base / "configuracoes").resolve()
    try:
        candidate.relative_to(config_dir)
    except ValueError:
        return ""
    return str(candidate) if candidate.is_file() else ""


def migrar_logo(base_dir, valor):
    """Retorna caminho relativo seguro e, quando possível, importa logo antiga."""
    if not valor:
        return ""
    base = Path(base_dir).resolve()
    config_dir = base / "configuracoes"
    config_dir.mkdir(exist_ok=True)
    current = caminho_logo(base, valor)
    if current:
        return str(Path(current).relative_to(base)).replace("\\", "/")
    legacy = Path(valor)
    local_same_name = config_dir / legacy.name
    if local_same_name.is_file():
        return str(local_same_name.relative_to(base)).replace("\\", "/")
    if legacy.is_file():
        destination = config_dir / f"logo_loja_migrada_{legacy.name}"
        shutil.copy2(legacy, destination)
        return str(destination.relative_to(base)).replace("\\", "/")
    return ""


def salvar_logo(base_dir, origem):
    base = Path(base_dir).resolve()
    config_dir = base / "configuracoes"
    config_dir.mkdir(exist_ok=True)
    source = Path(origem)
    if not source.is_file():
        raise FileNotFoundError("Não foi possível acessar a imagem selecionada.")
    destination = config_dir / f"logo_loja_{os.urandom(8).hex()}{source.suffix.lower() or '.png'}"
    shutil.copy2(source, destination)
    return str(destination.relative_to(base)).replace("\\", "/")


def remover_logo_gerenciada(base_dir, valor):
    path = caminho_logo(base_dir, valor)
    if path:
        Path(path).unlink(missing_ok=True)



ARQUIVOS_BANCO = ("assistencia.db", "assistencia.db-wal", "assistencia.db-shm", "assistencia.db-journal")
PASTAS_DA_LOJA = ("configuracoes", "impressoes")


def mover_dados_antigos(pasta_programa, pasta_dados):
    """Leva banco, logo e PDFs da pasta do programa para a pasta de dados da loja.

    Usado uma vez, quando o sistema da versão antiga (dados junto com o
    main.py) é aberto pela primeira vez. Nunca sobrescreve: se o arquivo já
    existe na pasta de dados, o antigo fica onde está. Devolve o que foi movido.
    """
    origem, destino = Path(pasta_programa).resolve(), Path(pasta_dados).resolve()
    if origem == destino:
        return []
    destino.mkdir(parents=True, exist_ok=True)
    movidos = []
    banco_antigo = origem / ARQUIVOS_BANCO[0]
    if banco_antigo.is_file() and not (destino / ARQUIVOS_BANCO[0]).exists():
        for nome in ARQUIVOS_BANCO:  # o banco e seus arquivos auxiliares andam juntos
            if (origem / nome).is_file():
                shutil.move(str(origem / nome), str(destino / nome))
                movidos.append(nome)
    for pasta in PASTAS_DA_LOJA:
        de, para = origem / pasta, destino / pasta
        if not de.is_dir():
            continue
        para.mkdir(exist_ok=True)
        for arquivo in de.iterdir():
            if arquivo.is_file() and not (para / arquivo.name).exists():
                shutil.move(str(arquivo), str(para / arquivo.name))
                movidos.append(f"{pasta}/{arquivo.name}")
        if not any(de.iterdir()):
            de.rmdir()
    return movidos


def formatar_telefone(texto):
    """Formata como (31) 99999-9999 ou (31) 3333-4444.

    Aceita o número com ou sem +55, espaços, traços e parênteses. Número de
    outro país deve começar com + e o código do país (ex.: +1 305 555 1234):
    esse fica como foi digitado. Se a
    quantidade de dígitos não for a de um telefone, devolve o texto como veio
    (sem cortar nada do que foi digitado).
    """
    original = str(texto or "").strip()
    digitos = "".join(ch for ch in original if ch.isdigit())
    if original.startswith("+"):
        # Número com código do país: +55 é do Brasil e recebe o formato de
        # sempre; de outro país fica como foi digitado (só arruma os espaços).
        if not (digitos.startswith("55") and len(digitos) in (12, 13)):
            return "+" + " ".join(original[1:].replace("+", " ").split())
    if digitos.startswith("55") and len(digitos) in (12, 13):
        digitos = digitos[2:]
    if digitos.startswith("0") and len(digitos) in (11, 12):
        digitos = digitos[1:]  # 031 99999-9999
    if len(digitos) == 11:
        return f"({digitos[:2]}) {digitos[2:7]}-{digitos[7:]}"
    if len(digitos) == 10:
        return f"({digitos[:2]}) {digitos[2:6]}-{digitos[6:]}"
    if len(digitos) == 9:
        return f"{digitos[:5]}-{digitos[5:]}"
    if len(digitos) == 8:
        return f"{digitos[:4]}-{digitos[4:]}"
    return original



def formatar_telefone_digitando(texto):
    """Máscara aplicada enquanto o número é digitado: (31) 98888-7777.

    Pensada para mudar o campo o mínimo possível: só acrescenta o "(", o ") "
    e o "-" quando o próximo dígito chega. O 3º dígito decide o formato:
    9 -> celular (5+4), outro -> fixo (4+4). Números com +55, começando com 0
    ou com mais de 11 dígitos ficam como digitados (são acertados ao sair do
    campo por formatar_telefone).
    """
    original = str(texto or "")
    if original.lstrip().startswith("+"):
        return original
    digitos = "".join(ch for ch in original if ch.isdigit())
    if not digitos:
        return ""
    if digitos.startswith("0") or len(digitos) > 11:
        return original
    if len(digitos) <= 2:
        return "(" + digitos
    ddd, resto = digitos[:2], digitos[2:]
    tamanho = 5 if resto[0] == "9" else 4
    if len(resto) <= tamanho:
        return f"({ddd}) {resto}"
    return f"({ddd}) {resto[:tamanho]}-{resto[tamanho:]}"


def numero_para_whatsapp(numero):
    """Só os dígitos, com o código do país, para o link do WhatsApp.

    Número com + já traz o código do país; sem +, é do Brasil (acrescenta 55).
    """
    texto = str(numero or "").strip()
    digitos = "".join(ch for ch in texto if ch.isdigit())
    if not digitos:
        return ""
    if texto.startswith("+"):
        return digitos
    if digitos.startswith("0"):
        digitos = digitos.lstrip("0")
    if len(digitos) <= 11:
        digitos = "55" + digitos
    return digitos


def normalizar_busca(texto):
    """Deixa o texto em maiúsculo e sem acentos, para comparar nomes."""
    texto = unicodedata.normalize("NFD", str(texto or ""))
    texto = "".join(c for c in texto if unicodedata.category(c) != "Mn")
    return " ".join(texto.upper().split())


def numero_os_da_busca(termo):
    """Se o termo for um número de OS ("0141", "141", "OS 0141", "#141", "Nº 141"),
    retorna (numero, explicito). explicito=True quando veio com "OS", "#" ou "Nº"."""
    t = normalizar_busca(termo)
    explicito = bool(re.match(r"^(OS|O\.S\.?|#|N[ºO°]?\.?)\s*", t))
    t = re.sub(r"^(OS|O\.S\.?|#|N[ºO°]?\.?)\s*", "", t).strip()
    if t.isdigit() and len(t) <= 7:
        return int(t), explicito
    return None


def aparelho_corresponde(aparelho_id, texto_campos, termo, ids_existentes=()):
    """Busca de aparelhos: número de OS ou todas as palavras nos campos (sem acento)."""
    termo = str(termo or "").strip()
    if not termo:
        return True
    os_busca = numero_os_da_busca(termo)
    if os_busca:
        numero, explicito = os_busca
        if explicito or numero in ids_existentes:
            return int(aparelho_id) == numero
    alvo = normalizar_busca(f"OS {int(aparelho_id):04d} {texto_campos}")
    return all(p in alvo for p in normalizar_busca(termo).split())


def filtrar_clientes(clientes, termo, minimo=2, limite=6):
    """Retorna os clientes cujo nome contém todas as palavras digitadas.

    Ignora maiúsculas/minúsculas e acentos. Só busca a partir de `minimo`
    caracteres digitados e devolve no máximo `limite` resultados.
    """
    termo_normalizado = normalizar_busca(termo)
    if len(termo_normalizado.replace(" ", "")) < minimo:
        return []
    palavras = termo_normalizado.split()
    encontrados = []
    nomes_vistos = set()
    for cliente in clientes:
        nome = normalizar_busca(cliente["nome"])
        if not all(p in nome for p in palavras):
            continue
        chave = (nome, normalizar_busca(cliente["telefone"]), normalizar_busca(cliente["whatsapp"]))
        if chave in nomes_vistos:
            continue
        nomes_vistos.add(chave)
        encontrados.append(cliente)
        if len(encontrados) >= limite:
            break
    return encontrados


def info_entrega(status_anterior):
    """Rótulo de como o aparelho foi entregue, a partir do status anterior.

    Retorna (rótulo curto, descrição, cor) ou None se não houver informação.
    """
    if not status_anterior:
        return None
    anterior = normalizar_status(status_anterior)
    if anterior not in ENTREGA_INFO:
        return None
    curto, longo = ENTREGA_INFO[anterior]
    return curto, longo, STATUS_INFO[anterior][0]


# ----------------------------------------------------------------------
# Catálogo de modelos de celulares (preenchimento automático Marca/Modelo)
# ----------------------------------------------------------------------
MARCAS_POPULARES = ["SAMSUNG", "MOTOROLA", "APPLE", "XIAOMI", "REALME", "LG", "ASUS", "NOKIA",
                    "POSITIVO", "MULTILASER", "INFINIX", "HONOR", "HUAWEI", "SONY", "OPPO", "VIVO"]

# Linhas mais comuns no balcão: aparecem antes quando se digita só a marca.
FAMILIAS_POPULARES = {
    "SAMSUNG": ["GALAXY A", "GALAXY S", "GALAXY M", "GALAXY J", "GALAXY NOTE", "GALAXY Z", "GALAXY"],
    "MOTOROLA": ["MOTO G", "MOTO E", "EDGE", "MOTO ONE", "ONE", "RAZR", "MOTO"],
    "XIAOMI": ["REDMI NOTE", "REDMI", "POCO", "XIAOMI", "MI"],
    "APPLE": ["IPHONE", "IPAD"],
    "LG": ["K", "Q"],
    "REALME": ["C", "NOTE", "REALME"],
}


def _familia(marca_n, nome_n):
    familias = FAMILIAS_POPULARES.get(marca_n, [])
    for i, fam in enumerate(familias):
        if nome_n.startswith(fam) and (len(nome_n) == len(fam) or not nome_n[len(fam)].isalpha()):
            return i
    return len(familias)


def _compacto(texto):
    return re.sub(r"[^0-9A-Z]", "", normalizar_busca(texto))


# Como a marca costuma ser digitada no balcão -> marca do catálogo.
APELIDOS_MARCA = {"IPHONE": "APPLE", "IPAD": "APPLE", "MOTO": "MOTOROLA", "REDMI": "XIAOMI",
                  "POCO": "XIAOMI", "MI": "XIAOMI", "LGE": "LG", "SAMSUMG": "SAMSUNG", "SANSUNG": "SAMSUNG"}


LINHAS_MODELO = ("MOTO", "GALAXY", "IPHONE", "REDMI", "POCO", "REALME", "XIAOMI")


def _achar_no_catalogo(por_marca, marca, modelo):
    """Acha o modelo do catálogo que corresponde a um cadastrado na loja.

    Ex.: MOTOROLA "G26" -> Moto G26; SAMSUNG "A25" -> Galaxy A25 5G;
    IPHONE "12" -> Apple iPhone 12; "MOTO E7 PLUS (XT2081)" -> Moto E7 Plus."""
    marca_n = normalizar_busca(marca)
    marca_n = APELIDOS_MARCA.get(marca_n, marca_n)
    base = re.sub(r"\(.*?\)", " ", str(modelo or ""))
    alvos = {_compacto(base)}
    if normalizar_busca(marca) in APELIDOS_MARCA:  # "IPHONE" + "12" -> "IPHONE12"
        alvos.add(_compacto(f"{marca} {base}"))
    alvos = {a for a in alvos if a}
    melhor = None
    for item in por_marca.get(marca_n, []):
        nome = _compacto(item["modelo"])
        nomes = {nome, re.sub(r"(5G|4G|LTE)$", "", nome)}  # "Galaxy A25 5G" também vale "A25"
        for n in list(nomes):
            for linha in LINHAS_MODELO:  # "Moto G84" também vale "G84"
                if n.startswith(linha):
                    nomes.add(n[len(linha):])
        if alvos & nomes:
            if melhor is None or len(item["modelo"]) < len(melhor["modelo"]):
                melhor = item
    return melhor


def carregar_catalogo_modelos(caminho_json, aprendidos=()):
    """Junta o catálogo (JSON [marca, modelo, [códigos]]) com os modelos já cadastrados.

    aprendidos: pares (marca, modelo) vindos do banco. Os que existem no catálogo
    viram o modelo do catálogo (com códigos) marcado como "da loja"; os demais
    entram como estão. Os da loja aparecem primeiro nas sugestões."""
    import json

    try:
        with open(caminho_json, encoding="utf-8") as arquivo:
            dados = json.load(arquivo)
    except (OSError, ValueError):
        dados = []
    catalogo, vistos, por_marca = [], set(), {}
    for marca, modelo, codigos in dados:
        chave = (normalizar_busca(marca), normalizar_busca(modelo))
        if chave in vistos:
            continue
        vistos.add(chave)
        item = {"marca": marca, "modelo": modelo, "codigos": list(codigos), "aprendido": False}
        catalogo.append(item)
        por_marca.setdefault(normalizar_busca(marca), []).append(item)

    for marca, modelo in aprendidos:
        marca, modelo = str(marca or "").strip(), str(modelo or "").strip()
        if not modelo:
            continue
        achado = _achar_no_catalogo(por_marca, marca, modelo)
        if achado is not None:
            achado["aprendido"] = True
            # código digitado na loja, ex.: "MOTO G84 5G (XT2347)" -> guarda XT2347
            for codigo in re.findall(r"\(([A-Z0-9][A-Z0-9-]{3,15})\)", normalizar_busca(modelo)):
                if any(ch.isdigit() for ch in codigo) and codigo not in achado["codigos"]:
                    achado["codigos"].insert(0, codigo)
            continue
        chave = (normalizar_busca(marca), normalizar_busca(modelo))
        if chave in vistos:
            continue
        vistos.add(chave)
        catalogo.append({"marca": marca, "modelo": modelo, "codigos": [], "aprendido": True})

    for item in catalogo:
        item["_texto"] = normalizar_busca(f"{item['marca']} {item['modelo']} {' '.join(item['codigos'])}")
        item["_codigos"] = [_compacto(c) for c in item["codigos"]]
        palavras = item["_texto"].split()
        item["_tokens"] = set(palavras) | {_compacto(p) for p in palavras} | set(item["_codigos"])
        item["_nomes"] = (_compacto(item["modelo"]), _compacto(f"{item['marca']} {item['modelo']}"))
    return catalogo


def _chave_natural(texto):
    return [int(p) if p.isdigit() else p for p in re.split(r"(\d+)", normalizar_busca(texto))]


def buscar_modelos(catalogo, termo, marca_preferida="", minimo=2, limite=12):
    """Sugere modelos: aceita marca ("motorola"), nome ("e7 plus") ou código ("xt2081").

    Retorna dicts {marca, modelo, codigo}; codigo é o código que bateu com a busca (ou "")."""
    t = normalizar_busca(termo)
    if len(t.replace(" ", "")) < minimo:
        return []
    palavras = t.split()
    compacto = _compacto(t)
    preferida = normalizar_busca(marca_preferida)
    resultados = []
    for item in catalogo:
        # cada palavra digitada precisa ser o começo de alguma palavra/código do modelo
        bate = all(any(tok.startswith(p) or tok.startswith(_compacto(p)) for tok in item["_tokens"])
                   for p in palavras)
        # ou tudo junto, sem espaço: "iphone13", "sma515"
        if not bate and not (compacto and any(n.startswith(compacto) for n in item["_nomes"])):
            continue
        codigo = ""
        if len(compacto) >= 4 and any(ch.isdigit() for ch in compacto):
            codigo = next((orig for orig, c in zip(item["codigos"], item["_codigos"])
                           if c.startswith(compacto)), "")
        marca_n = normalizar_busca(item["marca"])
        nome_n = normalizar_busca(item["modelo"])
        resultados.append((
            0 if codigo else 1,
            0 if item["aprendido"] else 1,
            0 if preferida and marca_n == preferida else 1,
            MARCAS_POPULARES.index(marca_n) if marca_n in MARCAS_POPULARES else len(MARCAS_POPULARES),
            _familia(marca_n, nome_n),
            0 if nome_n.startswith(t) or f"{marca_n} {nome_n}".startswith(t) else 1,
            _chave_natural(item["modelo"]),
            item, codigo,
        ))
    resultados.sort(key=lambda r: r[:7])
    return [{"marca": r[7]["marca"], "modelo": r[7]["modelo"], "codigo": r[8],
             "codigos": r[7]["codigos"], "aprendido": r[7]["aprendido"]} for r in resultados[:limite]]
