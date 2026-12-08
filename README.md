# Assistência Técnica

Sistema desktop (Python + Flet) para controle de ordens de serviço de uma assistência técnica: clientes, aparelhos, status, impressão de OS em PDF e configurações da loja.

## Estrutura

```
AssistenciaTecnica/
├── sistema/                  # o programa em uso
│   ├── main.py               # abre o programa: menu lateral, navegação e senha-mestra
│   ├── banco.py              # tudo que lê e grava no banco (clientes, aparelhos, peças...)
│   ├── pdfs.py               # PDF da OS (duas vias) e termo de garantia
│   ├── componentes.py        # peças usadas em várias telas (avisos, telefone, links, sugestão de modelo)
│   ├── whatsapp.py           # mensagens e links do WhatsApp
│   ├── telas/                # uma tela do menu por arquivo
│   │   ├── inicio.py
│   │   ├── nota_entrada.py
│   │   ├── clientes.py
│   │   ├── aparelhos.py      # quadro por categoria e lista
│   │   ├── janela_aparelho.py # janela do aparelho: detalhes, edição, orçamento, entrega
│   │   ├── pecas.py
│   │   ├── desempenho.py
│   │   └── configuracoes.py
│   ├── assistencia_core.py   # regras sem tela: status, senhas, busca, modelos, telefone
│   ├── tema.py               # cores, tema claro/escuro e categorias
│   ├── test_assistencia_core.py
│   ├── requirements.txt
│   ├── dados/                # lista de modelos de celular (vem com o programa)
│   ├── ferramentas/          # script que atualiza a lista de modelos
│   └── dados_loja/           # TUDO que é da loja (faça backup desta pasta)
│       ├── assistencia.db    # banco de dados (SQLite)
│       ├── configuracoes/    # logo da loja
│       └── impressoes/       # PDFs das OS e garantias
├── backups/
│   └── banco/                # cópia antiga do banco
└── docs/
    └── KANBAN.md             # acompanhamento de melhorias
```

Os dados da loja ficam em `sistema/dados_loja/`, separados do código: para atualizar o sistema basta trocar os arquivos `.py`, sem mexer nessa pasta. Para fazer backup, copie a pasta `dados_loja` inteira. Ao abrir, uma instalação antiga (com o banco ao lado do `main.py`) é movida para `dados_loja/` automaticamente.

## Como executar

```powershell
cd sistema
python -m pip install -r requirements.txt
python main.py
```

## Testes

```powershell
cd sistema
python -m pytest
```

## Onde mexer

| Quero mudar...                         | Arquivo                       |
|----------------------------------------|-------------------------------|
| Uma tela (botões, campos, layout)      | `telas/<nome da tela>.py`     |
| Como os dados são salvos ou buscados   | `banco.py`                    |
| O PDF da OS ou da garantia             | `pdfs.py`                     |
| O texto das mensagens do WhatsApp      | `whatsapp.py`                 |
| A janela que abre ao clicar no aparelho| `telas/janela_aparelho.py`    |
| Um aviso verde/vermelho                | `avisar()` em `componentes.py`|
| Cores e tema                           | `tema.py`                     |
| O menu lateral                         | `main.py`                     |

Cada tela tem uma função `abrir(app)`. O `app` traz o que todas as telas usam
(`page`, `navegar`, `campo`, `cartao`...), criado em `main.py`.

