# -*- coding: utf-8 -*-
"""
🕵️ بات تلگرام «بازی معمایی با هوش مصنوعی»
--------------------------------------------
یه بازی تفکر جانبی (Lateral Thinking Puzzle) هست:
    - هوش مصنوعی یه معمای کوتاه و مرموز می‌سازه (یه ماجرای عجیب که راه‌حلش
      پنهانه).
    - کاربر با پرسیدن سؤال‌های بله/خیر سعی می‌کنه راز رو کشف کنه.
    - هوش مصنوعی به هر سؤال فقط با «بله»، «خیر» یا «بی‌ربط» جواب می‌ده،
      بدون لو دادن راه‌حل.
    - کاربر هر وقت خواست می‌تونه حدس نهایی‌ش رو بنویسه؛ هوش مصنوعی داوری
      می‌کنه که آیا حدسش درسته یا نه (نه فقط تطبیق متن دقیق).
    - امتیاز بر اساس تعداد سؤال‌ها و راهنمایی‌های مصرف‌شده محاسبه می‌شه.

نیازمندی‌ها:
    pip install -r requirements.txt

متغیرهای محیطی لازم:
    BOT_TOKEN          توکن بات از @BotFather
    ANTHROPIC_API_KEY   کلید API از https://console.anthropic.com

اجرا:
    export BOT_TOKEN="..."
    export ANTHROPIC_API_KEY="..."
    python puzzle_ai_bot.py
"""

import os
import re
import json
import sqlite3
import logging
import threading
from http.server import BaseHTTPRequestHandler, HTTPServer
from datetime import datetime

import requests
from telegram import Update, InlineKeyboardButton, InlineKeyboardMarkup
from telegram.ext import (
    Application,
    CommandHandler,
    CallbackQueryHandler,
    MessageHandler,
    ContextTypes,
    filters,
)

# ---------------------------------------------------------------------------
# تنظیمات
# ---------------------------------------------------------------------------

logging.basicConfig(
    format="%(asctime)s - %(name)s - %(levelname)s - %(message)s",
    level=logging.INFO,
)
logger = logging.getLogger(__name__)

DB_PATH = os.path.join(os.path.dirname(os.path.abspath(__file__)), "puzzle_data.db")

ANTHROPIC_API_URL = "https://api.anthropic.com/v1/messages"
ANTHROPIC_MODEL = "claude-haiku-4-5-20251001"  # سریع و ارزون؛ برای کیفیت بالاتر می‌تونی claude-sonnet-5 بذاری
MAX_QUESTIONS = 20  # سقف تعداد سؤال قبل از اینکه بازی به‌صورت خودکار تموم بشه

# ---------------------------------------------------------------------------
# پایگاه داده
# ---------------------------------------------------------------------------

def init_db():
    conn = sqlite3.connect(DB_PATH)
    cur = conn.cursor()
    cur.execute("""
        CREATE TABLE IF NOT EXISTS scores (
            user_id     INTEGER NOT NULL,
            username    TEXT,
            score       INTEGER NOT NULL,
            questions   INTEGER NOT NULL,
            hints_used  INTEGER NOT NULL,
            played_at   TEXT NOT NULL
        )
    """)
    conn.commit()
    conn.close()


def save_score(user_id, username, score, questions, hints_used):
    conn = sqlite3.connect(DB_PATH)
    cur = conn.cursor()
    cur.execute(
        "INSERT INTO scores (user_id, username, score, questions, hints_used, played_at) VALUES (?, ?, ?, ?, ?, ?)",
        (user_id, username or "بدون‌نام", score, questions, hints_used, datetime.now().isoformat()),
    )
    conn.commit()
    conn.close()


def get_leaderboard(limit=10):
    conn = sqlite3.connect(DB_PATH)
    cur = conn.cursor()
    cur.execute("""
        SELECT username, MAX(score) as best_score
        FROM scores GROUP BY user_id ORDER BY best_score DESC LIMIT ?
    """, (limit,))
    rows = cur.fetchall()
    conn.close()
    return rows


def get_user_stats(user_id):
    conn = sqlite3.connect(DB_PATH)
    cur = conn.cursor()
    cur.execute("""
        SELECT COUNT(*), COALESCE(SUM(score), 0), COALESCE(MAX(score), 0)
        FROM scores WHERE user_id = ?
    """, (user_id,))
    row = cur.fetchone()
    conn.close()
    return {"games_played": row[0], "total_score": row[1], "best_score": row[2]}


# ---------------------------------------------------------------------------
# ارتباط با Claude API
# ---------------------------------------------------------------------------

FALLBACK_PUZZLES = [
    {
        "scenario": "مردی وارد یه رستوران شد و سوپ کوسه سفارش داد. یه قاشق ازش خورد، بعد بلند شد، پول رو حساب کرد و رفت بیرون خودشو کشت. چرا؟",
        "solution": "مرد قبلاً توی یه کشتی غرق‌شده گیر افتاده بود و برای زنده موندن مجبور شده بود گوشت یکی از هم‌سفرهاشو بخوره چون بهش گفته بودن گوشت کوسه‌ست. وقتی طعم واقعی سوپ کوسه رو چشید، فهمید اون موقع بهش دروغ گفته بودن و در واقع گوشت انسان خورده. این حقیقت وحشتناک باعث شد خودشو بکشه.",
    },
    {
        "scenario": "یه زن توی یه اتاق کاملاً خالی و قفل‌شده مرده پیدا شده، در حالی که فقط یه برکه‌ی آب کنار جسدش بود. هیچ اثری از ورود یا خروج کسی نیست. چه اتفاقی افتاده؟",
        "solution": "زن روی یه تکه یخ بزرگ ایستاده بود و خودشو حلق‌آویز کرده بود؛ یخ کم‌کم آب شد و روی زمین برکه درست کرد، در حالی که طناب و صندلی هیچ اثری از نحوه‌ی خودکشی باقی نذاشتن.",
    },
]


def call_claude(system_prompt: str, user_message: str, max_tokens: int = 500) -> str:
    """یه تماس ساده با Anthropic API؛ متن پاسخ رو برمی‌گردونه یا در صورت خطا None."""
    api_key = os.environ.get("ANTHROPIC_API_KEY")
    if not api_key:
        logger.warning("ANTHROPIC_API_KEY تنظیم نشده.")
        return None

    try:
        response = requests.post(
            ANTHROPIC_API_URL,
            headers={
                "x-api-key": api_key,
                "anthropic-version": "2023-06-01",
                "content-type": "application/json",
            },
            json={
                "model": ANTHROPIC_MODEL,
                "max_tokens": max_tokens,
                "system": system_prompt,
                "messages": [{"role": "user", "content": user_message}],
            },
            timeout=30,
        )
        response.raise_for_status()
        data = response.json()
        parts = [block["text"] for block in data.get("content", []) if block.get("type") == "text"]
        return "".join(parts).strip()
    except Exception as e:
        logger.error(f"خطای Claude API: {e}")
        return None


def extract_json(text: str):
    """اگه مدل دور JSON بک‌تیک یا متن اضافه گذاشته باشه، فقط JSON رو استخراج می‌کنه."""
    if not text:
        return None
    match = re.search(r"\{.*\}", text, re.DOTALL)
    if not match:
        return None
    try:
        return json.loads(match.group(0))
    except json.JSONDecodeError:
        return None


def generate_puzzle():
    """یه معمای تفکر جانبی جدید تولید می‌کنه. در صورت خطا از FALLBACK_PUZZLES استفاده می‌کنه."""
    system_prompt = (
        "تو یه طراح معمای «تفکر جانبی» (Lateral Thinking Puzzle) هستی. "
        "یه معمای کوتاه، مرموز و جذاب به زبان فارسی بساز که یه ماجرای عجیب رو "
        "توصیف کنه و راه‌حلش غیرمنتظره ولی منطقی باشه. "
        "فقط و فقط یه JSON با این ساختار برگردون، بدون هیچ توضیح اضافه یا بک‌تیک:\n"
        '{"scenario": "متن ماجرا که برای کاربر نمایش داده می‌شه", '
        '"solution": "راه‌حل کامل و دقیق که مخفی می‌مونه"}'
    )
    text = call_claude(system_prompt, "یه معمای جدید بساز.", max_tokens=400)
    parsed = extract_json(text)
    if parsed and "scenario" in parsed and "solution" in parsed:
        return parsed
    logger.warning("تولید معما با AI شکست خورد؛ از معمای پیش‌فرض استفاده می‌شه.")
    import random
    return random.choice(FALLBACK_PUZZLES)


def answer_question(scenario: str, solution: str, question: str) -> str:
    """به سؤال بله/خیر کاربر جواب می‌ده بدون لو دادن راه‌حل."""
    system_prompt = (
        "تو داور یه بازی معمای تفکر جانبی هستی. ماجرای معما و راه‌حل مخفی زیر رو داری. "
        "کاربر یه سؤال بله/خیر می‌پرسه. فقط با یکی از این سه کلمه دقیقاً جواب بده: "
        "«بله» یا «خیر» یا «بی‌ربط». "
        "هیچ‌وقت جزئیات راه‌حل رو لو نده و توضیح اضافه نده، فقط همون یه کلمه رو بنویس.\n\n"
        f"ماجرا: {scenario}\nراه‌حل مخفی: {solution}"
    )
    answer = call_claude(system_prompt, f"سؤال کاربر: {question}", max_tokens=10)
    if not answer:
        return "⚠️ در حال حاضر امکان پاسخ‌گویی هوشمند نیست؛ لطفاً بعداً دوباره امتحان کن."
    cleaned = answer.strip().strip("۔.!؟").strip()
    if "بله" in cleaned:
        return "✅ بله"
    if "خیر" in cleaned:
        return "❌ خیر"
    return "🤷 بی‌ربط به راه‌حل"


def judge_guess(scenario: str, solution: str, guess: str):
    """حدس نهایی کاربر رو داوری می‌کنه. خروجی: (is_correct: bool, feedback: str)"""
    system_prompt = (
        "تو داور یه بازی معمای تفکر جانبی هستی. ماجرا و راه‌حل واقعی رو داری. "
        "کاربر یه حدس نهایی می‌نویسه. لازم نیست کلمه‌به‌کلمه با راه‌حل یکی باشه؛ "
        "اگه ایده‌ی اصلی و منطق ماجرا رو درست فهمیده باشه، درست حساب می‌شه. "
        "فقط یه JSON برگردون بدون توضیح اضافه:\n"
        '{"correct": true یا false, "feedback": "یه جمله‌ی کوتاه فارسی به کاربر"}\n\n'
        f"ماجرا: {scenario}\nراه‌حل واقعی: {solution}"
    )
    text = call_claude(system_prompt, f"حدس کاربر: {guess}", max_tokens=200)
    parsed = extract_json(text)
    if parsed and "correct" in parsed:
        return bool(parsed["correct"]), parsed.get("feedback", "")
    # اگه AI در دسترس نبود، به‌صورت خیلی ساده تطبیق متنی انجام می‌ده
    return False, "⚠️ در حال حاضر امکان داوری هوشمند نیست؛ لطفاً بعداً دوباره امتحان کن."


# ---------------------------------------------------------------------------
# کیبوردها
# ---------------------------------------------------------------------------

def game_keyboard():
    buttons = [
        [InlineKeyboardButton("💡 راهنمایی", callback_data="hint")],
        [InlineKeyboardButton("🏳️ تسلیم / دیدن جواب", callback_data="giveup")],
    ]
    return InlineKeyboardMarkup(buttons)


def end_game_keyboard():
    buttons = [
        [InlineKeyboardButton("🧩 معمای جدید", callback_data="new_puzzle")],
        [InlineKeyboardButton("🏆 جدول امتیازات", callback_data="leaderboard")],
    ]
    return InlineKeyboardMarkup(buttons)


# ---------------------------------------------------------------------------
# دستورات و هندلرها
# ---------------------------------------------------------------------------

async def start(update: Update, context: ContextTypes.DEFAULT_TYPE):
    text = (
        "🕵️ *به بازی «معمای تفکر جانبی» خوش اومدی!*\n\n"
        "یه ماجرای عجیب برات تعریف می‌کنم. تو باید با پرسیدن سؤال‌های *بله/خیر* "
        "به راز پشت ماجرا پی ببری. هر وقت مطمئن شدی، حدس نهایی‌تو به‌صورت یه پیام معمولی بفرست.\n\n"
        "در حال ساختن معما..."
    )
    await update.message.reply_text(text, parse_mode="Markdown")
    await new_puzzle_for_chat(update.message.reply_text, context)


async def new_puzzle_for_chat(reply_func, context: ContextTypes.DEFAULT_TYPE):
    puzzle = generate_puzzle()
    context.user_data["puzzle"] = {
        "scenario": puzzle["scenario"],
        "solution": puzzle["solution"],
        "questions_asked": 0,
        "hints_used": 0,
    }
    text = f"🧩 *ماجرا:*\n\n{puzzle['scenario']}\n\nحالا سؤال‌های بله/خیرت رو بپرس!"
    await reply_func(text, reply_markup=game_keyboard(), parse_mode="Markdown")


async def stats_command(update: Update, context: ContextTypes.DEFAULT_TYPE):
    user = update.effective_user
    stats = get_user_stats(user.id)
    text = (
        f"📊 *آمار تو، {user.first_name}:*\n\n"
        f"🎮 تعداد بازی‌ها: {stats['games_played']}\n"
        f"⭐ مجموع امتیاز: {stats['total_score']}\n"
        f"🏅 بهترین امتیاز: {stats['best_score']}"
    )
    await update.message.reply_text(text, parse_mode="Markdown")


async def leaderboard_command(update: Update, context: ContextTypes.DEFAULT_TYPE):
    await send_leaderboard(update.message.reply_text)


async def send_leaderboard(reply_func):
    rows = get_leaderboard()
    if not rows:
        await reply_func("هنوز هیچ بازی‌ای ثبت نشده. اول یه دور بازی کن! 🎮")
        return
    text = "🏆 *جدول امتیازات برترین کارآگاه‌ها:*\n\n"
    medals = ["🥇", "🥈", "🥉"]
    for i, (username, best_score) in enumerate(rows):
        prefix = medals[i] if i < 3 else f"{i+1}."
        text += f"{prefix} {username} — {best_score} امتیاز\n"
    await reply_func(text, parse_mode="Markdown")


async def help_command(update: Update, context: ContextTypes.DEFAULT_TYPE):
    text = (
        "📖 *راهنما:*\n\n"
        "/start – شروع یه معمای جدید\n"
        "/stats – آمار شخصی تو\n"
        "/leaderboard – جدول امتیازات\n\n"
        "بعد از شروع بازی، فقط کافیه سؤال بله/خیرت رو به‌صورت پیام بفرستی. "
        "وقتی مطمئن شدی، حدس نهایی‌تو بنویس تا داوری بشه."
    )
    await update.message.reply_text(text, parse_mode="Markdown")


async def new_puzzle_button(update: Update, context: ContextTypes.DEFAULT_TYPE):
    query = update.callback_query
    await query.answer()
    await query.edit_message_text("🧩 در حال ساختن معمای جدید...")
    await new_puzzle_for_chat(query.message.reply_text, context)


async def leaderboard_button(update: Update, context: ContextTypes.DEFAULT_TYPE):
    query = update.callback_query
    await query.answer()
    await send_leaderboard(query.message.reply_text)


async def hint_button(update: Update, context: ContextTypes.DEFAULT_TYPE):
    query = update.callback_query
    await query.answer()
    puzzle = context.user_data.get("puzzle")
    if not puzzle:
        await query.message.reply_text("هنوز بازی‌ای شروع نشده. /start رو بزن.")
        return

    puzzle["hints_used"] += 1
    system_prompt = (
        "تو داور یه بازی معماست. یه راهنمایی کوتاه (یک جمله) درباره‌ی راه‌حل زیر بده "
        "که کمک کنه ولی جواب رو کامل لو نده.\n\n"
        f"ماجرا: {puzzle['scenario']}\nراه‌حل: {puzzle['solution']}"
    )
    hint_text = call_claude(system_prompt, "یه راهنمایی کوتاه بده.", max_tokens=100)
    if not hint_text:
        hint_text = "⚠️ در حال حاضر راهنمایی هوشمند در دسترس نیست."
    await query.message.reply_text(f"💡 راهنمایی: {hint_text}")


async def giveup_button(update: Update, context: ContextTypes.DEFAULT_TYPE):
    query = update.callback_query
    await query.answer()
    puzzle = context.user_data.get("puzzle")
    if not puzzle:
        await query.message.reply_text("هنوز بازی‌ای شروع نشده. /start رو بزن.")
        return

    user = update.effective_user
    save_score(user.id, user.username or user.first_name, 0, puzzle["questions_asked"], puzzle["hints_used"])
    text = f"🏳️ *جواب معما:*\n\n{puzzle['solution']}"
    context.user_data["puzzle"] = None
    await query.message.reply_text(text, reply_markup=end_game_keyboard(), parse_mode="Markdown")


async def handle_message(update: Update, context: ContextTypes.DEFAULT_TYPE):
    puzzle = context.user_data.get("puzzle")
    if not puzzle:
        await update.message.reply_text("هنوز بازی‌ای شروع نکردی! برای شروع /start رو بفرست. 🙂")
        return

    text = update.message.text.strip()
    user = update.effective_user

    # اگه شبیه یه سؤال بله/خیر باشه (با ؟ یا آیا شروع بشه)، به‌عنوان سؤال در نظر می‌گیریم
    is_question = text.endswith("؟") or text.endswith("?") or text.startswith("آیا")

    if is_question:
        if puzzle["questions_asked"] >= MAX_QUESTIONS:
            await update.message.reply_text(
                f"⛔ به سقف {MAX_QUESTIONS} سؤال رسیدی. یا حدس نهایی‌تو بزن یا تسلیم شو."
            )
            return
        puzzle["questions_asked"] += 1
        answer = answer_question(puzzle["scenario"], puzzle["solution"], text)
        await update.message.reply_text(answer)
        return

    # در غیر این صورت، به‌عنوان حدس نهایی داوری می‌شه
    await update.message.reply_text("🔎 در حال بررسی حدس تو...")
    is_correct, feedback = judge_guess(puzzle["scenario"], puzzle["solution"], text)

    if is_correct:
        score = max(100 - puzzle["questions_asked"] * 3 - puzzle["hints_used"] * 10, 10)
        save_score(user.id, user.username or user.first_name, score, puzzle["questions_asked"], puzzle["hints_used"])
        context.user_data["puzzle"] = None
        result_text = (
            f"🎉 *آفرین! حدست درست بود!*\n\n{feedback}\n\n"
            f"سؤال‌های پرسیده‌شده: {puzzle['questions_asked']}\n"
            f"⭐ امتیاز این دور: *{score}*"
        )
        await update.message.reply_text(result_text, reply_markup=end_game_keyboard(), parse_mode="Markdown")
    else:
        await update.message.reply_text(f"❌ هنوز نه...\n\n{feedback}\n\nبه پرسیدن سؤال ادامه بده!")


# ---------------------------------------------------------------------------
# سرور HTTP سبک برای health-check (لازم برای Web Service رایگان رندر)
# ---------------------------------------------------------------------------

class HealthCheckHandler(BaseHTTPRequestHandler):
    def do_GET(self):
        self.send_response(200)
        self.send_header("Content-type", "text/plain; charset=utf-8")
        self.end_headers()
        self.wfile.write("Bot is running ✅".encode("utf-8"))

    def log_message(self, format, *args):
        pass


def start_health_check_server():
    port = int(os.environ.get("PORT", 10000))
    server = HTTPServer(("0.0.0.0", port), HealthCheckHandler)
    logger.info(f"🌐 سرور health-check روی پورت {port} در حال اجراست...")
    server.serve_forever()


# ---------------------------------------------------------------------------
# اجرای بات
# ---------------------------------------------------------------------------

def main():
    init_db()

    bot_token = os.environ.get("BOT_TOKEN", "PUT-YOUR-TOKEN-HERE")
    if bot_token == "PUT-YOUR-TOKEN-HERE":
        print("⚠️  لطفاً توکن بات رو در متغیر BOT_TOKEN قرار بده.")
    if not os.environ.get("ANTHROPIC_API_KEY"):
        print("⚠️  متغیر ANTHROPIC_API_KEY تنظیم نشده؛ بات از معماهای پیش‌فرض استفاده می‌کنه و سؤال/جواب هوشمند کار نمی‌کنه.")

    if os.environ.get("PORT"):
        threading.Thread(target=start_health_check_server, daemon=True).start()

    app = Application.builder().token(bot_token).build()

    app.add_handler(CommandHandler("start", start))
    app.add_handler(CommandHandler("help", help_command))
    app.add_handler(CommandHandler("stats", stats_command))
    app.add_handler(CommandHandler("leaderboard", leaderboard_command))

    app.add_handler(CallbackQueryHandler(new_puzzle_button, pattern="^new_puzzle$"))
    app.add_handler(CallbackQueryHandler(leaderboard_button, pattern="^leaderboard$"))
    app.add_handler(CallbackQueryHandler(hint_button, pattern="^hint$"))
    app.add_handler(CallbackQueryHandler(giveup_button, pattern="^giveup$"))

    app.add_handler(MessageHandler(filters.TEXT & ~filters.COMMAND, handle_message))

    logger.info("🚀 بات در حال اجراست...")
    app.run_polling()


if __name__ == "__main__":
    main()
