# 💰 Bot de despesas da família (Telegram + IA, 100% grátis)

Você escreve no Telegram do jeito que fala ("mercado 85,50", "gastei 40 na farmácia ontem") e o bot registra, categoriza e responde perguntas ("quanto gastamos com mercado este mês?"). Os 4 da família usam o mesmo bot, e tudo fica salvo em um único banco de dados.

**Custo: R$ 0.** Telegram, BotFather, Google Gemini (faixa gratuita), Python e SQLite são gratuitos.

---

## Passo 1: Instalar o Python (uma vez só)

1. Acesse https://www.python.org/downloads/ e baixe a versão mais recente.
2. **Windows:** no instalador, marque a caixa **"Add python.exe to PATH"** *antes* de clicar em "Install Now".
3. Teste: abra o **Prompt de Comando** (Windows) ou **Terminal** (Mac/Linux) e digite:
   ```
   python --version
   ```
   (No Mac/Linux, se não funcionar, use `python3 --version`.) Deve mostrar algo como `Python 3.12.x`. Precisa ser 3.10 ou superior.

## Passo 2: Criar o bot no Telegram

1. No Telegram, busque por **@BotFather** (tem o selo azul de verificado) e toque em Iniciar.
2. Envie `/newbot`.
3. Ele pede um **nome** (aparece nas conversas), por exemplo: `Despesas da Família`.
4. Depois pede um **username**, que precisa terminar em `bot` e ser único, por exemplo: `despesas_familia_cfty_bot`.
5. O BotFather responde com o **token** (algo como `123456789:AAH...`). **Copie e guarde.** Quem tiver esse token controla o bot.
6. **Importante para funcionar em grupo:** envie `/setprivacy` ao BotFather, escolha o seu bot e toque em **Disable**. Sem isso, o bot não enxerga as mensagens normais do grupo.

## Passo 3: Pegar a chave gratuita da IA (Google Gemini)

1. Acesse https://aistudio.google.com/apikey e entre com sua conta Google.
2. Clique em **Create API key** (Criar chave de API) e copie a chave.
3. Não precisa cadastrar cartão de crédito para a faixa gratuita.

> **Privacidade:** na faixa gratuita, o Google pode usar o conteúdo enviado para melhorar seus produtos. As mensagens de despesas (valor + descrição) são pouco sensíveis, mas **evite escrever dados pessoais** (CPF, senhas, números de cartão) nas mensagens.

## Passo 4: Preparar a pasta do bot

1. Crie uma pasta, por exemplo `despesas-bot`, e coloque dentro os arquivos `bot.py`, `requirements.txt` e `.env.example`.
2. Faça uma cópia do `.env.example` com o nome **`.env`** (sem o ".example"). No Windows, se o nome ficar estranho, abra o Bloco de Notas, cole o conteúdo e use "Salvar como" → nome `.env` → tipo "Todos os arquivos".
3. Abra o `.env` e preencha `TELEGRAM_TOKEN` e `GEMINI_API_KEY` (sem aspas e sem espaços). Deixe `ALLOWED_USER_IDS` vazio por enquanto.

## Passo 5: Instalar as dependências

No Prompt/Terminal, entre na pasta e instale:

```
cd caminho/da/pasta/despesas-bot
pip install -r requirements.txt
```

(Se `pip` não for reconhecido, use `python -m pip install -r requirements.txt`.)

> Dica: no Windows, você pode abrir a pasta no Explorador, clicar na barra de endereço, digitar `cmd` e dar Enter. O prompt já abre na pasta certa.

## Passo 6: Rodar o bot

```
python bot.py
```

Deve aparecer `Bot no ar!`. **Deixe essa janela aberta**: o bot só funciona enquanto o programa está rodando.

## Passo 7: Montar o grupo da família

1. No Telegram, crie um **grupo** (ex.: "Despesas de Casa") e adicione os 3 familiares.
2. Adicione o bot ao grupo (busque pelo username que você criou).
3. Se você desativou a privacidade (Passo 2.6) *depois* de adicionar o bot, **remova o bot do grupo e adicione de novo** para valer.
4. Cada pessoa da família envia `/meuid` no grupo (ou no privado com o bot). O bot responde o número do Telegram dela.

## Passo 8: Travar o acesso só para a família

1. Junte os 4 números, separados por vírgula, no `.env`:
   ```
   ALLOWED_USER_IDS=111111111,222222222,333333333,444444444
   ```
2. Feche o bot (Ctrl+C na janela) e rode `python bot.py` de novo.

Agora só vocês quatro conseguem usar. Qualquer outra pessoa que achar o bot será ignorada.

## Passo 9: Testar

No grupo, escreva:

- `mercado 85,50` → deve responder "✅ Registrado..."
- `gastei 40 na farmácia ontem`
- `luz 230 e água 90` (registra dois lançamentos)
- `quanto gastamos com mercado este mês?`
- `/resumo`
- `/ultimos`

Errou? `/desfazer` apaga o seu último lançamento. `/apagar 12` apaga o lançamento nº 12 (os números aparecem em `/ultimos`).

---

## Comandos

| Comando | O que faz |
|---|---|
| `/resumo` | Total do mês por categoria e por pessoa (`/resumo anterior`, `/resumo 09/2026`) |
| `/ultimos` | Últimos 10 lançamentos, com número |
| `/desfazer` | Apaga o seu último lançamento |
| `/apagar 12` | Apaga o lançamento nº 12 |
| `/exportar` | Envia uma planilha CSV (abre no Excel e no Google Sheets); serve de backup |
| `/meuid` | Mostra o seu ID do Telegram |
| `/ajuda` | Lista de instruções |

---

## Passo 10: Deixar funcionando 24 horas (sem gastar)

Do jeito acima, o bot funciona **só quando o computador está ligado e o programa aberto**. Opções gratuitas para deixá-lo sempre ativo:

1. **Seu computador, em horários que bastam.** Para muita família, já resolve: o bot "dorme" e, quando você ligar, ele responde.
2. **Celular Android antigo parado em casa**, usando o app **Termux** (gratuito): dá para instalar Python e rodar o bot lá, ligado na tomada.
3. **Oracle Cloud "Always Free"** ou **Google Cloud e2-micro (faixa gratuita)**: máquinas virtuais gratuitas que ficam ligadas sempre. Exigem cadastro com cartão (só para verificação) e mais conhecimento técnico.

> Evite hospedagens gratuitas "que dormem" ou apagam arquivos ao reiniciar (como planos gratuitos de alguns serviços): seu banco `despesas.db` pode ser apagado. Use sempre `/exportar` de vez em quando como backup.

---

## Problemas comuns

- **O bot não responde no grupo:** confira o Passo 2.6 (privacidade desativada) e remova/adicione o bot de novo no grupo.
- **"Faltam TELEGRAM_TOKEN ou GEMINI_API_KEY":** o arquivo se chama `.env` e está na mesma pasta do `bot.py`? Preencheu sem aspas?
- **Responde "✅" mas com categoria "Outros" sempre:** a IA falhou e o bot usou o plano B (só pega o valor). Veja no terminal a mensagem de erro do Gemini; pode ser chave errada ou limite gratuito atingido (espere um pouco).
- **Erro com o modelo do Gemini (404/not found):** o Google troca nomes de modelos de tempos em tempos. Em https://aistudio.google.com veja o nome do modelo "Flash" atual e coloque em `GEMINI_MODEL` no `.env`.
- **O bot ignora uma pessoa:** o ID dela está em `ALLOWED_USER_IDS`? Reiniciou o bot depois de editar?
- **"pip não é reconhecido":** o Python não foi para o PATH. Reinstale marcando "Add python.exe to PATH".

## Para quem é curiosa: como funciona

`bot.py` escuta as mensagens do Telegram, pergunta ao Gemini se é uma despesa, uma pergunta ou conversa, extrai valor/categoria/data e salva no `despesas.db` (SQLite, um arquivo na mesma pasta). Se a IA estiver fora do ar, um plano B simples ainda registra o valor.
