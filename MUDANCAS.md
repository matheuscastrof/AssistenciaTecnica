# O que mudou em cada versão

A versão aparece no rodapé do menu lateral do sistema. Ao lançar uma versão nova:
mude `sistema/versao.py` e escreva aqui, no topo, o que mudou (em palavras de quem
usa o sistema, não de programador).

Como numerar: **4.0** mudança grande · **3.1** novidade · **3.1.1** só correção.

---

## 3.0 — 08/12/2026

### Aparelhos
- Quadro por categoria no estilo Trello: arrastar o cartão muda a categoria.
- Clicar num aparelho (no quadro ou em "Ver todos") abre a janela com todas as
  informações e o histórico de mudanças de categoria.
- Busca pelo número da OS (ex.: `0141` ou `141`).
- Aparelhos entregues mostram como saíram (consertado, sem solução...).

### Orçamento
- Em "Em Orçamento": botões **Salvar orçamento** e **Passar orçamento pelo WhatsApp**,
  com diagnóstico, serviço, valor e prazo, e prévia da mensagem ao lado.
- Ao salvar, o aparelho pode ir direto para Aguardando Autorização.
- Em "Aguardando Autorização": **Passar orçamento novamente pelo WhatsApp** (mesma
  mensagem) e **Editar orçamento**.
- Prazo escolhido no calendário e no relógio, ou pelos atalhos Hoje / Amanhã.

### WhatsApp
- Botão **Conversar no WhatsApp** na janela do aparelho, com mensagem pronta conforme a
  categoria (pronto, em manutenção, aguardando peça...).
- Abre também quando o Chrome é o navegador padrão.
- Mensagens sem emojis (chegavam como "�"); os títulos vão em negrito do WhatsApp.

### Nota de Entrada
- Sugestão de clientes já cadastrados ao digitar o nome.
- Preenchimento automático de modelos de celular de todas as marcas (8.656 modelos),
  também pelo código do aparelho (ex.: `xt2081` → Moto E7 Plus).
- Defeitos novos: Alto-falante, Conta Google, Conector USB, Microfone, Carcaça quebrada
  e **Outros** (com campo para escrever).
- Telefone e WhatsApp formatados enquanto digita: `(31) 98888-7777`. Números de outro
  país: comece com `+` e o código do país.
- Corrigido: digitar rápido no campo Aparelho comia letras ("samsung" virava "samug").

### Impressão
- OS em PDF com as duas vias (cliente e loja) na mesma folha A4.
- Termo de garantia de 90 dias ao entregar com garantia.

### Clientes
- Aba Clientes com cadastro, edição e lista de aparelhos de cada cliente.

### Configurações
- Ligar e desligar categorias (ao desligar, os aparelhos dela são movidos para outra).
- Cor de cada categoria, cor principal do sistema e tema claro ou escuro.
- Corrigido: a logo nova só é aplicada ao clicar em Salvar.

### Por dentro (não muda nada na tela)
- Dados da loja (banco, logo, PDFs) agora ficam em `sistema/dados_loja/`, separados do
  programa. A mudança é feita sozinha ao abrir a versão nova.
- Código dividido em arquivos por assunto e por tela (antes era um arquivo de 5.700 linhas).
- 30 testes automáticos (`python -m unittest discover -s testes -t .`).

---

## Versões anteriores

Reconstruído a partir das cópias de segurança do código; as datas são as das cópias.

- **2.2 — Segurança** (até 10/10/2026): senha-mestra, senhas dos aparelhos guardadas
  criptografadas e recuperação por pergunta secreta.
- **2.1 — Impressão** (01 a 07/09/2026): impressão da OS em PDF e nova Nota de Entrada.
- **1.9** (21/08/2026): corrigido erro ao salvar serviço autorizado.
- **1.5** (21/08/2026).
- **1.4** (17/08/2026): primeira versão guardada, ainda sem os cartões de aparelhos.
