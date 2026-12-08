"""Mensagens e links do WhatsApp (conversa sobre o aparelho e orçamento)."""
from urllib.parse import quote

from assistencia_core import numero_para_whatsapp
from banco import formatar_os, obter_configuracoes
from componentes import abrir_link

# Frase usada na mensagem de "Conversar no WhatsApp", conforme a categoria do aparelho.
SITUACAO_POR_STATUS = {
    "pronto": "já está pronto e pode ser retirado na loja.",
    "em_orcamento": "está em orçamento. Em breve passamos o valor do serviço.",
    "aguardando_autorizacao": "está aguardando a sua autorização para o serviço.",
    "aguardando_peca": "está aguardando a chegada da peça para o reparo.",
    "em_manutencao": "está em manutenção.",
    "sem_solucao": "foi analisado e infelizmente não tem solução no momento. Pode vir retirá-lo.",
    "entregue": "foi entregue. Qualquer dúvida, estamos à disposição.",
}


def abrir_whatsapp(numero, mensagem=""):
    """Abre a conversa no WhatsApp (app ou WhatsApp Web), com a mensagem já escrita."""
    digitos = numero_para_whatsapp(numero)
    if not digitos:
        return
    url = f"https://wa.me/{digitos}"
    if mensagem:
        url += "?text=" + quote(mensagem)
    abrir_link(url)


def nome_aparelho(a):
    """Ex.: "Samsung Galaxy A12", "Apple iPhone 13" (marca e modelo vêm em maiúsculo do banco)."""
    nome = f"{a['marca'] or ''} {a['modelo'] or ''}".strip().title() or "aparelho"
    return nome.replace("Iphone", "iPhone").replace("Ipad", "iPad")


def saudacao(nome_cliente):
    primeiro_nome = (str(nome_cliente or "").split() or [""])[0].title()
    return f"Olá, {primeiro_nome}! " if primeiro_nome else "Olá! "


def nome_da_loja():
    return obter_configuracoes().get("nome_loja") or "assistência técnica"


def mensagem_whatsapp(a, nome_cliente, status):
    """Mensagem inicial sobre o aparelho, de acordo com a situação dele."""
    situacao = SITUACAO_POR_STATUS.get(status, "está com a gente.")
    return (f"{saudacao(nome_cliente)}Aqui é da {nome_da_loja()}. "
            f"Seu {nome_aparelho(a)} ({formatar_os(a['id'])}) {situacao}")


def mensagem_orcamento(a, nome_cliente, diagnostico, servico, valor, prazo):
    """Texto do orçamento para mandar pelo WhatsApp."""
    linhas = [
        f"{saudacao(nome_cliente)}Aqui é da {nome_da_loja()}. "
        f"Segue o orçamento do seu {nome_aparelho(a)} ({formatar_os(a['id'])}):",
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
    return "\n".join(linhas)
