"""Bot de despesas da família: Telegram + Google Gemini (grátis) + SQLite.

Mande mensagens como "mercado 85,50" ou "gastei 40 na farmácia ontem" e o bot
registra, categoriza e responde perguntas como "quanto gastamos com mercado este mês?".
"""
import asyncio
import csv
import io
import json
import logging
import os
import re
import sqlite3
import time
from datetime import date, datetime, timedelta
from zoneinfo import ZoneInfo

from dotenv import load_dotenv
from google import genai
from telegram import BotCommand, Update
from telegram.ext import (
    ApplicationBuilder,
    CommandHandler,
    ContextTypes,
    MessageHandler,
    filters,
)

load_dotenv()

TOKEN = os.getenv("TELEGRAM_TOKEN", "").strip()
GEMINI_KEY = os.getenv("GEMINI_API_KEY", "").strip()
MODEL = os.getenv("GEMINI_MODEL", "gemini-3.8-flash").strip()
FALLBACK_MODEL = os.getenv("GEMINI_FALLBACK_MODEL", "").strip()  # opcional
ALLOWED = {int(x) for x in re.findall(r"\d+", os.getenv("ALLOWED_USER_IDS", ""))}
DB_PATH = os.getenv("DB_PATH", "despesas.db")
TZ = ZoneInfo("America/Sao_Paulo")

CATEGORIES = [
    "Mercado",
    "Alimentação fora",
    "Transporte",
    "Moradia",
    "Contas (luz, água, internet)",
    "Saúde",
    "Educação",
    "Lazer",
    "Vestuário",
    "Casa e manutenção",
    "Pets",
    "Outros",
]
DIAS = ["segunda-feira", "terça-feira", "quarta-feira", "quinta-feira",
        "sexta-feira", "sábado", "domingo"]

logging.basicConfig(
    format="%(asctime)s %(levelname)s %(message)s", level=logging.INFO
)
log = logging.getLogger("despesas")
client = None  # criado no main()


# ----------------------------------------------------------------- banco ----
def select(sql, params=()):
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    try:
        return conn.execute(sql, params).fetchall()
    finally:
        conn.close()


def execute(sql, params=()):
    conn = sqlite3.connect(DB_PATH)
    try:
        cur = conn.execute(sql, params)
        conn.commit()
        return cur.lastrowid, cur.rowcount
    finally:
        conn.close()


def init_db():
    execute(
        """CREATE TABLE IF NOT EXISTS expenses (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            created_at TEXT NOT NULL,
            expense_date TEXT NOT NULL,
            user_id INTEGER NOT NULL,
            user_name TEXT NOT NULL,
            amount_cents INTEGER NOT NULL,
            category TEXT NOT NULL,
            description TEXT NOT NULL,
            original_text TEXT
        )"""
    )


def brl(cents):
    s = f"{cents / 100:,.2f}"
    return "R$ " + s.replace(",", "X").replace(".", ",").replace("X", ".")


def today():
    return datetime.now(TZ).date()


def month_range(year, month):
    first = date(year, month, 1)
    nxt = date(year + (month == 12), month % 12 + 1, 1)
    return first, nxt


def month_total(year, month):
    first, nxt = month_range(year, month)
    rows = select(
        "SELECT COALESCE(SUM(amount_cents),0) AS t FROM expenses "
        "WHERE expense_date >= ? AND expense_date < ?",
        (first.isoformat(), nxt.isoformat()),
    )
    return rows[0]["t"]


def build_summary(year, month):
    first, nxt = month_range(year, month)
    p = (first.isoformat(), nxt.isoformat())
    by_cat = select(
        "SELECT category, SUM(amount_cents) AS t FROM expenses "
        "WHERE expense_date >= ? AND expense_date < ? "
        "GROUP BY category ORDER BY t DESC", p)
    by_user = select(
        "SELECT user_name, SUM(amount_cents) AS t FROM expenses "
        "WHERE expense_date >= ? AND expense_date < ? "
        "GROUP BY user_name ORDER BY t DESC", p)
    total = sum(r["t"] for r in by_cat)
    titulo = f"📊 Resumo de {month:02d}/{year}"
    if total == 0:
        return titulo + "\n\nNenhuma despesa registrada neste mês."
    linhas = [titulo, "", f"Total: {brl(total)}", "", "Por categoria:"]
    for r in by_cat:
        pct = r["t"] * 100 / total
        linhas.append(f"• {r['category']}: {brl(r['t'])} ({pct:.0f}%)")
    linhas += ["", "Quem registrou:"]
    for r in by_user:
        linhas.append(f"• {r['user_name']}: {brl(r['t'])}")
    return "\n".join(linhas)


# -------------------------------------------------------------------- IA ----
PROMPT = """Você é o assistente financeiro de uma família brasileira.
Hoje é {hoje} ({dia}).
Categorias válidas: {cats}.

Analise a mensagem e responda SOMENTE com JSON neste formato:
{{"intent": "despesa" | "pergunta" | "outro",
    "expenses": [{{"amount": 0.0, "category": "...", "description": "...", "date": "AAAA-MM-DD"}}]}}

Regras:
- "despesa": a pessoa está registrando um ou mais gastos (ex: "mercado 85,50",
    "gastei 40 na farmácia ontem", "luz 230 e água 90").
- "pergunta": a pessoa quer saber algo sobre os gastos da família
    (ex: "quanto gastamos com mercado este mês?"). Deixe expenses vazio.
- "outro": conversa comum, sem relação com gastos. Deixe expenses vazio.
- amount é um número positivo em reais (85.5), nunca texto. Sem valor, não é despesa.
- Sem data na mensagem, use hoje. Entenda "ontem", "anteontem", "sexta", etc.
- category deve ser exatamente uma das categorias válidas.
- description: curta, com inicial maiúscula (ex: "Farmácia", "Padaria").

Mensagem: {texto}"""

QUESTION_PROMPT = """Você é o assistente financeiro de uma família brasileira.
Hoje é {hoje}. Responda à pergunta em português, de forma curta e direta,
usando APENAS os dados abaixo (valores em reais). Some com cuidado. Se os dados
não permitirem responder, diga isso. Não use formatação markdown.

Despesas (data | quem | categoria | descrição | valor):
{dados}

Pergunta: {pergunta}"""


def with_retries(fn):
    """Tenta de novo quando o Gemini está ocupado (503) ou no limite (429)."""
    delays = [2, 5, 10]
    for i in range(len(delays) + 1):
        try:
            return fn()
        except Exception as e:
            code = getattr(e, "code", None)
            if code in (429, 500, 502, 503, 504) and i < len(delays):
                log.warning("Gemini ocupado (%s). Nova tentativa em %ss...", code, delays[i])
                time.sleep(delays[i])
                continue
            raise


def generate(prompt, config):
    models = [MODEL] + ([FALLBACK_MODEL] if FALLBACK_MODEL else [])
    last = None
    for m in models:
        try:
            return with_retries(
                lambda: client.models.generate_content(
                    model=m, contents=prompt, config=config)
            )
        except Exception as e:
            last = e
            log.warning("Modelo %s falhou: %s", m, e)
    raise last


def gemini_json(prompt):
    resp = generate(prompt, {"response_mime_type": "application/json", "temperature": 0})
    return json.loads(resp.text)


def gemini_text(prompt):
    resp = generate(prompt, {"temperature": 0.2})
    return (resp.text or "").strip()


def clean_expenses(raw_list):
    out = []
    for e in raw_list or []:
        try:
            amount = float(e.get("amount"))
        except (TypeError, ValueError):
            continue
        if amount <= 0:
            continue
        cat = e.get("category")
        if cat not in CATEGORIES:
            cat = "Outros"
        try:
            d = date.fromisoformat(str(e.get("date")))
        except ValueError:
            d = today()
        if d > today():
            d = today()
        desc = str(e.get("description") or cat).strip()[:80] or cat
        out.append({"cents": round(amount * 100), "category": cat,
                    "description": desc, "date": d})
    return out


def interpret(text):
    t = today()
    prompt = PROMPT.format(
        hoje=t.strftime("%d/%m/%Y"), dia=DIAS[t.weekday()],
        cats=", ".join(CATEGORIES), texto=text)
    data = gemini_json(prompt)
    intent = data.get("intent", "outro")
    if intent not in ("despesa", "pergunta", "outro"):
        intent = "outro"
    return {"intent": intent, "expenses": clean_expenses(data.get("expenses"))}


def fallback_parse(text):
    """Plano B sem IA: pega o primeiro número da mensagem como valor."""
    m = re.search(r"\d{1,3}(?:\.\d{3})*(?:,\d{1,2})?|\d+(?:[.,]\d{1,2})?", text)
    if not m:
        return {"intent": "outro", "expenses": []}
    raw = m.group(0)
    if "," in raw:
        raw = raw.replace(".", "").replace(",", ".")
    try:
        amount = float(raw)
    except ValueError:
        return {"intent": "outro", "expenses": []}
    desc = (text[:m.start()] + text[m.end():]).strip(" -:,.") or "Despesa"
    return {"intent": "despesa", "expenses": clean_expenses([{
        "amount": amount, "category": "Outros",
        "description": desc[:80].capitalize(), "date": today().isoformat()}])}


def answer_question(question):
    since = (today() - timedelta(days=120)).isoformat()
    rows = select(
        "SELECT expense_date, user_name, category, description, amount_cents "
        "FROM expenses WHERE expense_date >= ? ORDER BY expense_date DESC LIMIT 500",
        (since,))
    if not rows:
        return "Ainda não há despesas registradas para eu analisar."
    dados = "\n".join(
        f"{r['expense_date']} | {r['user_name']} | {r['category']} | "
        f"{r['description']} | {r['amount_cents'] / 100:.2f}" for r in rows)
    return gemini_text(QUESTION_PROMPT.format(
        hoje=today().strftime("%d/%m/%Y"), dados=dados, pergunta=question))


# -------------------------------------------------------------- handlers ----
def is_allowed(update: Update):
    user = update.effective_user
    return user is not None and (not ALLOWED or user.id in ALLOWED)


def user_label(update: Update):
    u = update.effective_user
    return u.first_name or u.username or str(u.id)


AJUDA = """👋 Eu registro as despesas da família!

Para registrar, é só escrever do jeito que quiser:
• mercado 85,50
• gastei 40 na farmácia ontem
• luz 230 e água 90

Para perguntar:
• quanto gastamos com mercado este mês?
• quem gastou mais esta semana?

Comandos:
/resumo – resumo do mês (use "/resumo anterior" ou "/resumo 09/2026")
/ultimos – últimos 10 lançamentos
/desfazer – apaga o seu último lançamento
/apagar 12 – apaga o lançamento de número 12
/exportar – planilha CSV com tudo (abre no Excel/Sheets)
/meuid – mostra seu ID do Telegram"""


async def cmd_start(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if is_allowed(update):
        await update.effective_message.reply_text(AJUDA)


async def cmd_meuid(update: Update, context: ContextTypes.DEFAULT_TYPE):
    await update.effective_message.reply_text(
        f"Seu ID do Telegram é: {update.effective_user.id}")


async def cmd_resumo(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if not is_allowed(update):
        return
    t = today()
    year, month = t.year, t.month
    arg = " ".join(context.args).strip().lower() if context.args else ""
    if arg.startswith("ant"):
        prev = t.replace(day=1) - timedelta(days=1)
        year, month = prev.year, prev.month
    elif arg:
        m = re.match(r"(\d{1,2})[/-](\d{4})$", arg)
        if m and 1 <= int(m.group(1)) <= 12:
            month, year = int(m.group(1)), int(m.group(2))
        else:
            await update.effective_message.reply_text(
                "Use: /resumo, /resumo anterior ou /resumo 09/2026")
            return
    await update.effective_message.reply_text(build_summary(year, month))


async def cmd_ultimos(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if not is_allowed(update):
        return
    rows = select("SELECT * FROM expenses ORDER BY id DESC LIMIT 10")
    if not rows:
        await update.effective_message.reply_text("Nenhum lançamento ainda.")
        return
    linhas = ["🧾 Últimos lançamentos:", ""]
    for r in rows:
        d = date.fromisoformat(r["expense_date"]).strftime("%d/%m")
        linhas.append(
            f"#{r['id']} · {d} · {r['description']} · {brl(r['amount_cents'])} "
            f"· {r['category']} · {r['user_name']}")
    await update.effective_message.reply_text("\n".join(linhas))


async def cmd_desfazer(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if not is_allowed(update):
        return
    rows = select(
        "SELECT * FROM expenses WHERE user_id = ? ORDER BY id DESC LIMIT 1",
        (update.effective_user.id,))
    if not rows:
        await update.effective_message.reply_text("Você não tem lançamentos para desfazer.")
        return
    r = rows[0]
    execute("DELETE FROM expenses WHERE id = ?", (r["id"],))
    await update.effective_message.reply_text(
        f"↩️ Apaguei: {r['description']} – {brl(r['amount_cents'])} (#{r['id']})")


async def cmd_apagar(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if not is_allowed(update):
        return
    if not context.args or not context.args[0].lstrip("#").isdigit():
        await update.effective_message.reply_text("Use: /apagar 12 (o número aparece em /ultimos)")
        return
    exp_id = int(context.args[0].lstrip("#"))
    rows = select("SELECT * FROM expenses WHERE id = ?", (exp_id,))
    if not rows:
        await update.effective_message.reply_text("Não encontrei esse número.")
        return
    execute("DELETE FROM expenses WHERE id = ?", (exp_id,))
    r = rows[0]
    await update.effective_message.reply_text(
        f"🗑️ Apaguei #{exp_id}: {r['description']} – {brl(r['amount_cents'])}")


async def cmd_exportar(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if not is_allowed(update):
        return
    rows = select("SELECT * FROM expenses ORDER BY expense_date, id")
    if not rows:
        await update.effective_message.reply_text("Nenhum lançamento para exportar.")
        return
    buf = io.StringIO()
    w = csv.writer(buf, delimiter=";")
    w.writerow(["id", "data", "quem", "categoria", "descricao", "valor"])
    for r in rows:
        w.writerow([
            r["id"],
            date.fromisoformat(r["expense_date"]).strftime("%d/%m/%Y"),
            r["user_name"], r["category"], r["description"],
            f"{r['amount_cents'] / 100:.2f}".replace(".", ","),
        ])
    data = io.BytesIO(buf.getvalue().encode("utf-8-sig"))
    data.name = f"despesas_{today().isoformat()}.csv"
    await update.effective_message.reply_document(
        data, caption="📎 Todas as despesas (também serve como backup).")


async def on_text(update: Update, context: ContextTypes.DEFAULT_TYPE):
    msg = update.effective_message
    if not msg or not msg.text or not is_allowed(update):
        return
    text = msg.text.strip()
    private = update.effective_chat.type == "private"

    ia_ok = True
    try:
        data = await asyncio.to_thread(interpret, text)
    except Exception:
        log.exception("Gemini falhou; usando o plano B sem IA")
        data = fallback_parse(text)
        ia_ok = False

    if data["intent"] == "despesa" and data["expenses"]:
        who = user_label(update)
        now = datetime.now(TZ).isoformat(timespec="seconds")
        linhas = []
        for e in data["expenses"]:
            exp_id, _ = execute(
                "INSERT INTO expenses (created_at, expense_date, user_id, user_name, "
                "amount_cents, category, description, original_text) "
                "VALUES (?,?,?,?,?,?,?,?)",
                (now, e["date"].isoformat(), update.effective_user.id, who,
                e["cents"], e["category"], e["description"], text))
            linhas.append(
                f"• {e['description']} – {brl(e['cents'])} "
                f"({e['category']}, {e['date'].strftime('%d/%m')}) #{exp_id}")
        t = today()
        total = month_total(t.year, t.month)
        await msg.reply_text(
            f"✅ Registrado por {who}:\n" + "\n".join(linhas)
            + f"\n\nTotal do mês: {brl(total)}\nErrou? Use /desfazer"
            + ("" if ia_ok else "\n⚠️ A IA estava indisponível, então a categoria ficou 'Outros'. "
            "Se quiser, use /desfazer e envie de novo daqui a pouco."))
    elif data["intent"] == "pergunta":
        try:
            answer = await asyncio.to_thread(answer_question, text)
        except Exception:
            log.exception("Falha ao responder pergunta")
            answer = "Não consegui consultar a IA agora. Tente /resumo ou tente de novo em instantes."
        await msg.reply_text(answer or "Não consegui responder agora.")
    elif private:
        await msg.reply_text("Não entendi como despesa. Exemplo: mercado 85,50\nDigite /ajuda para ver tudo.")
    # Em grupo, conversa normal é ignorada em silêncio.


async def on_error(update, context: ContextTypes.DEFAULT_TYPE):
    log.error("Erro no bot", exc_info=context.error)


async def post_init(app):
    await app.bot.set_my_commands([
        BotCommand("resumo", "Resumo do mês"),
        BotCommand("ultimos", "Últimos lançamentos"),
        BotCommand("desfazer", "Apagar meu último lançamento"),
        BotCommand("apagar", "Apagar um lançamento pelo número"),
        BotCommand("exportar", "Baixar planilha CSV"),
        BotCommand("ajuda", "Como usar"),
        BotCommand("meuid", "Mostrar meu ID"),
    ])


def main():
    global client
    if not TOKEN or not GEMINI_KEY:
        raise SystemExit("Faltam TELEGRAM_TOKEN ou GEMINI_API_KEY no arquivo .env")
    if not ALLOWED:
        log.warning("ALLOWED_USER_IDS vazio: qualquer pessoa que achar o bot poderá usá-lo!")
    init_db()
    client = genai.Client(api_key=GEMINI_KEY)

    app = ApplicationBuilder().token(TOKEN).post_init(post_init).build()
    app.add_handler(CommandHandler(["start", "ajuda"], cmd_start))
    app.add_handler(CommandHandler("meuid", cmd_meuid))
    app.add_handler(CommandHandler("resumo", cmd_resumo))
    app.add_handler(CommandHandler("ultimos", cmd_ultimos))
    app.add_handler(CommandHandler("desfazer", cmd_desfazer))
    app.add_handler(CommandHandler("apagar", cmd_apagar))
    app.add_handler(CommandHandler("exportar", cmd_exportar))
    app.add_handler(MessageHandler(filters.TEXT & ~filters.COMMAND, on_text))
    app.add_error_handler(on_error)
    log.info("Bot no ar! Modelo: %s", MODEL)
    # Python 3.14+ não cria mais o event loop automaticamente
    asyncio.set_event_loop(asyncio.new_event_loop())
    app.run_polling()


if __name__ == "__main__":
    main()