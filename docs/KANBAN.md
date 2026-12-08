# Kanban — Assistência Técnica

Acompanhamento das melhorias do sistema. Mova cada item entre as seções conforme o
trabalho avança e registre uma observação curta quando necessário. O que já foi
entregue para quem usa o sistema fica também em `MUDANCAS.md`.

Revisado em 08/12/2026 (versão 3.0).

## A fazer

### Alta — segurança e continuidade (próxima etapa)

- [ ] **Tirar os dados de clientes do Git** — o banco e os PDFs antigos ainda estão no
  histórico do repositório no GitHub. Conferir se o repositório é privado e limpar o
  histórico. Desde a 3.0, `dados_loja/` já está no `.gitignore`.
- [ ] **Backup automático** — cópia diária da pasta `sistema/dados_loja/`, com várias
  versões guardadas (ex.: 30 dias, para se proteger de vírus de sequestro).
- [ ] **Backup criptografado na nuvem** — criptografar no computador antes de enviar
  (Google Drive / OneDrive), com chave de recuperação impressa.
- [ ] **Restaurar backup** — botão para escolher uma cópia, validar e restaurar com confirmação.
- [ ] **Criar testes de backup e restauração**.

### Alta — para vender a outras lojas

- [ ] **Instalador para Windows** — `.exe` que não exige Python instalado, com ícone na
  área de trabalho; dados na pasta do usuário (`ASSISTENCIA_DADOS` já permite isso).
- [ ] **Login e usuários** — perfis de dono, atendente e técnico.
- [ ] **Licença** — chave de ativação ou assinatura.
- [ ] **Termos de uso e política de privacidade** (LGPD).

### Média — banco

- [ ] **Criar migrações versionadas do banco** — substituir ajustes isolados por versões controladas do schema.
- [ ] **Padronizar datas no banco** — gravar em formato ordenável e apresentar no formato brasileiro na tela.
- [ ] **Padronizar valores monetários** — evitar armazenar preço como texto; usar centavos inteiros ou `Decimal`.
- [ ] **Adicionar índices ao SQLite** — hoje só o histórico tem índice; faltam cliente, status e data de entrada.
- [ ] **Responsável no histórico de status** — depende de login e usuários.

### Média — recursos de operação

- [ ] **Vincular peças à ordem de serviço** — registrar quais itens foram usados em cada reparo.
- [ ] **Dar baixa automática no estoque** — atualizar quantidade ao associar peça à OS.
- [ ] **Criar alerta de estoque baixo** — destacar itens abaixo de quantidade mínima.
- [ ] **Registrar custo e fornecedor das peças** — permitir controle de margem por serviço.
- [ ] **Relatório financeiro** — faturamento por mês e serviços mais feitos.
- [ ] **Adicionar filtros de aparelhos** — por período, prazo e prioridade (hoje: por categoria e busca).
- [ ] **Adicionar ordenação e paginação nas listas** — manter a interface fluida com maior volume de dados.

### Baixa — evolução

- [ ] **Criar trilha de auditoria** — registrar alterações, exclusões e operações sensíveis.
- [ ] **Criar testes de geração de PDF** — logo ausente, textos longos e campos vazios
  (hoje os testes só conferem que o PDF da OS e o da garantia são gerados).
- [ ] **Sistema na nuvem / vários computadores** — só se algum cliente precisar.

## Em andamento

Nada no momento.

## Concluído

<!-- Mova somente tarefas verificadas para esta seção, preservando uma nota curta de validação. -->

### Versão 3.0 (08/12/2026)

- [x] **Separar o código em módulos** — `banco.py`, `pdfs.py`, `componentes.py`, `whatsapp.py` e `telas/`.
- [x] **Separar os dados da loja do programa** — `sistema/dados_loja/`, com mudança automática.
- [x] **Criar testes automatizados de banco, regras e telas** — 31 testes em `sistema/testes/`.
- [x] **Declarar dependências do projeto** — `sistema/requirements.txt`.
- [x] **Escrever README de execução** — instalação, execução, testes, dados e "onde mexer".
- [x] **Adicionar `.gitignore`** — inclui `dados_loja/`.
- [x] **Versionar o código no Git** — branch `organizacao-sistema`, um commit por etapa.
- [x] **Registrar versão e mudanças** — `sistema/versao.py` e `MUDANCAS.md`.
- [x] **Centralizar constantes e status** — status em `assistencia_core.py`, cores em `tema.py`.
- [x] **Registrar histórico de status** — tabela `historico_status`, mostrada na janela do aparelho (falta o responsável).
- [x] **Criar tela de detalhe da OS** — janela do aparelho com tudo, histórico e edição.
- [x] **Permitir reimpressão de OS** — botão "Imprimir OS" na janela do aparelho.
- [x] **Evitar clientes duplicados na Nota de Entrada** — sugestão de clientes ao digitar o nome.
- [x] **Adicionar busca por número da OS** — `0141` ou `141`.
- [x] **Revisar `data_previsao`** — substituído pelo campo "Prazo" do orçamento.

### Versão 2.2 (até 10/10/2026) — em uso na loja

- [x] **Corrigir indicadores de status no painel** — distribuição por status e cartão de reparos concluídos.
- [x] **Definir "Reparos concluídos"** — conta `pronto + entregue`.
- [x] **Padronizar o ciclo de status da OS** — estados centralizados; alteração segue livre.
- [x] **Manter regra de autorização** — serviço autorizado começa em Aguardando Peça (coberto por teste).
- [x] **Ocultar senhas de aparelhos nas listagens e buscas**.
- [x] **Proteger senhas armazenadas** — senha-mestra, recuperação por pergunta e migração (coberto por teste).
- [x] **Corrigir portabilidade da logo** — caminho relativo e migração (coberto por teste).
- [x] **Criar fallback para logo ausente** — menu e PDF funcionam sem logo.

## Convenções

- Use `- [ ]` para tarefas pendentes e `- [x]` quando concluídas.
- Mova a tarefa, não a copie, entre as colunas.
- Mantenha o título da tarefa objetivo; use um subitem ou comentário para contexto técnico.
- Antes de marcar como concluída, valide a mudança com dados reais e registre o resultado quando for relevante.
