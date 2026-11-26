# Despesas da Família (bot de Telegram)

Bot em Python para uma família de quatro pessoas registrar as despesas da casa escrevendo do jeito que fala, como `mercado 85,50` ou `gastei 40 na farmácia ontem`. O Google Gemini extrai valor, categoria e data, o código valida tudo e grava em um banco SQLite.

> **Desenvolvido com apoio de IA** (Claude). Projeto de uso familiar, com custo zero: apenas serviços gratuitos.

## O que faz

- Registra uma ou mais despesas por mensagem (`luz 230 e água 90` gera dois lançamentos).
- Responde perguntas em linguagem natural, como "quanto gastamos com mercado este mês?".
- Resume o mês por categoria e por pessoa, lista os últimos lançamentos, desfaz e apaga lançamentos.
- Exporta tudo em CSV, que também serve de backup.
- Aceita só os IDs do Telegram autorizados da família.

## Como funciona

1. A mensagem chega ao bot. A função `interpret()` envia o texto ao Gemini junto com a data de hoje (fuso `America/Sao_Paulo`) e a lista de categorias válidas, pedindo uma resposta em JSON.
2. `clean_expenses()` valida a resposta: valor positivo, categoria dentro da lista (senão vira "Outros") e data que não seja futura.
3. O lançamento é gravado na tabela `expenses` do SQLite, com o valor em centavos, usando consultas parametrizadas.
4. O bot responde com a confirmação e o total do mês.

**Quando a IA falha.** Em erros 429 e 5xx, `with_retries()` tenta de novo após 2, 5 e 10 segundos. Se `GEMINI_FALLBACK_MODEL` estiver configurado, o bot tenta um segundo modelo. Se tudo falhar, `fallback_parse()` usa um plano B sem IA: pega o primeiro número da mensagem como valor, usa a categoria "Outros" e avisa a pessoa.

**Perguntas.** O bot envia ao Gemini os lançamentos dos últimos 120 dias (até 500) e pede que responda apenas com base neles.

## Comandos

| Comando | O que faz |
|---|---|
| `/resumo` | Total do mês por categoria e por pessoa (`/resumo anterior`, `/resumo 09/2026`) |
| `/ultimos` | Últimos 10 lançamentos, com número |
| `/desfazer` | Apaga o seu último lançamento |
| `/apagar 12` | Apaga o lançamento nº 12 |
| `/exportar` | Envia todos os dados em CSV |
| `/meuid` | Mostra o seu ID do Telegram |
| `/ajuda` | Lista de instruções |

## Como rodar

Requisito: Python 3.10 ou superior.

```bash
git clone https://github.com/davidwilkerr/despesas-familia-bot.git
cd despesas-familia-bot
pip install -r requirements.txt
cp .env.example .env      # preencha TELEGRAM_TOKEN e GEMINI_API_KEY
python bot.py
```

O passo a passo completo, incluindo como criar o bot no BotFather e obter a chave do Gemini, está em [docs/guia-de-instalacao.md](docs/guia-de-instalacao.md).

## Variáveis de ambiente

| Variável | Obrigatória | Efeito |
|---|---|---|
| `TELEGRAM_TOKEN` | Sim | Token do bot, dado pelo @BotFather |
| `GEMINI_API_KEY` | Sim | Chave gratuita do Google AI Studio |
| `ALLOWED_USER_IDS` | Recomendada | IDs do Telegram autorizados, separados por vírgula. Se vazia, qualquer pessoa que achar o bot poderá usá-lo (o bot avisa no log) |
| `GEMINI_MODEL` | Não | Modelo principal. Configurável porque o Google troca nomes de modelos |
| `GEMINI_FALLBACK_MODEL` | Não | Segundo modelo, usado se o principal falhar |
| `DB_PATH` | Não | Caminho do banco. Padrão: `despesas.db` |

## Segurança e privacidade

- Token e chave ficam no `.env`, fora do Git. O `.gitignore` ignora `.env` e `*.db`, que contém os gastos reais da família.
- Todo SQL usa parâmetros, sem concatenar texto do usuário.
- Na faixa gratuita, o Google pode usar o conteúdo enviado ao Gemini. Não escreva CPF, senhas nem dados de cartão nas mensagens.

## Limitações

- O bot só responde enquanto o programa está rodando (por exemplo, no computador ligado).
- Não há testes automatizados.
- A data do lançamento é a do momento em que o bot processa a mensagem. Se ele estava desligado, mensagens enviadas antes são registradas com a data de processamento, a menos que a pessoa escreva a data.
- O plano B sem IA só lê o valor e classifica como "Outros".
- O banco é um arquivo local: use `/exportar` de vez em quando como backup.

## Versão web

Esta é a versão 1 do projeto. A versão 2, um app web com login feito no Lovable, está documentada em [projetos-com-ia](https://github.com/davidwilkerr/projetos-com-ia).

## Autor

David Wilker Souza · [LinkedIn](https://www.linkedin.com/in/david-wilkerr)
