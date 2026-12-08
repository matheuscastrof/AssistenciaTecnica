# Assistência Técnica

Sistema desktop (Python + Flet) para controle de ordens de serviço de uma assistência técnica:
Nota de Entrada, quadro de aparelhos por categoria, orçamento e conversa pelo WhatsApp,
impressão da OS e do termo de garantia em PDF, clientes, peças, desempenho e configurações da loja.

Versão atual: veja `sistema/versao.py` (também aparece no rodapé do menu). O que mudou em
cada versão: [`MUDANCAS.md`](MUDANCAS.md). Melhorias planejadas: [`docs/KANBAN.md`](docs/KANBAN.md).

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
│   ├── versao.py             # número da versão (mostrado no menu)
│   ├── testes/               # testes automáticos (regras e telas)
│   ├── requirements.txt
│   ├── dados/                # lista de modelos de celular (vem com o programa)
│   ├── ferramentas/          # script que atualiza a lista de modelos
│   └── dados_loja/           # TUDO que é da loja (faça backup desta pasta)
│       ├── assistencia.db    # banco de dados (SQLite)
│       ├── configuracoes/    # logo da loja
│       └── impressoes/       # PDFs das OS e garantias
├── MUDANCAS.md               # o que mudou em cada versão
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

## Como atualizar o sistema numa loja

Troque os arquivos do programa (tudo dentro de `sistema/`, **menos** a pasta `dados_loja/`)
e abra o sistema de novo. Os dados da loja não são tocados. Antes, por garantia, copie a
pasta `dados_loja/` para outro lugar.

## Rotina para fazer uma mudança

1. Rode os testes (abaixo) e confirme que terminam com `OK`.
2. Faça a mudança (a tabela "Onde mexer" diz em qual arquivo).
3. Rode os testes de novo e abra o sistema para conferir na tela.
4. Se for algo que quem usa o sistema vai notar: suba a versão em `sistema/versao.py`
   e escreva o que mudou no topo de `MUDANCAS.md`.
5. Faça o commit no Git com uma frase dizendo o que mudou.

## Testes

Antes de cada mudança (e depois dela), rode de dentro da pasta `sistema`:

```powershell
cd sistema
python -m unittest discover -s testes -t .
```

Deve terminar com `OK`. São dois tipos de teste:

- `testes/test_regras.py` — regras sem tela: status, senhas, busca, modelos, telefone, pasta de dados.
- `testes/test_telas.py` — abre o sistema sem janela e usa como um usuário: abre as telas,
  preenche a Nota de Entrada, faz orçamento, manda pelo WhatsApp, entrega com garantia...

Os testes usam um banco temporário: **os dados reais em `dados_loja/` nunca são usados**.
Links e PDFs não são abertos de verdade. `testes/simulador.py` é quem faz essa simulação.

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

## Lista de modelos de celular

O preenchimento automático de modelos usa `sistema/dados/modelos_celulares.json`, gerado a
partir da lista pública de aparelhos do Google Play (os iPhones vêm da página da Apple, dentro
do script). Para atualizar com modelos novos:

1. Baixe https://storage.googleapis.com/play_public/supported_devices.csv
2. Dentro de `sistema`: `python ferramentas/atualizar_modelos.py caminho/para/supported_devices.csv`

Códigos digitados entre parênteses na Nota de Entrada (ex.: `MOTO G84 (XT2347)`) também
passam a ser sugeridos para os próximos aparelhos.

