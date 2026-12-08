# Assistência Técnica

Sistema desktop (Python + Flet) para controle de ordens de serviço de uma assistência técnica: clientes, aparelhos, status, impressão de OS em PDF e configurações da loja.

## Estrutura

```
AssistenciaTecnica/
├── sistema/                  # o programa em uso
│   ├── main.py               # interface e regras (ponto de entrada)
│   ├── assistencia_core.py   # funções de apoio (logo, caminhos etc.)
│   ├── test_assistencia_core.py
│   ├── tema.py               # cores, tema claro/escuro e categorias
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
