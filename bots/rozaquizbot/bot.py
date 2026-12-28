import random
from pathlib import Path

from telegram import Update
from telegram.ext import (
    Application,
    CommandHandler,
    ContextTypes,
    MessageHandler,
    filters,
)

from shared.bot_base import create_app, get_token

# Inline quiz — no .txt response files, fully custom handlers.
QUESTIONS = [
    {
        "q": "Welcome to my secret room 👠\n— Pick your tribute to begin.\n\n1️⃣ Show devotion\n2️⃣ Show generosity\n3️⃣ Show loyalty\n\nReply with a number (1-3).",
        "answers": {
            "1": "Good sub. The Goddess sees your devotion.💋",
            "2": "Generosity pleases Me. You may proceed.💋",
            "3": "Loyalty is everything. Stay on your knees.💋",
        },
    },
]


def build_application(bot_dir: Path, config: dict):
    token = get_token(config)
    app = create_app(token, config["name"])

    app.add_handler(CommandHandler("start", cmd_start))
    app.add_handler(CommandHandler("dice", cmd_dice))
    app.add_handler(CommandHandler("whoami", cmd_whoami))
    app.add_handler(CommandHandler("ask", cmd_quiz))
    # Generic text handler — runs after commands thanks to ~filters.COMMAND.
    app.add_handler(MessageHandler(filters.TEXT & ~filters.COMMAND, handle_text))

    return app


async def cmd_start(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """Inline /start reply (no response_start.txt template)."""
    name = update.effective_user.first_name or "there"
    await update.message.reply_text(
        f"Hi {name} 👠\nI'm the custom-flow bot.\n\nCommands:\n"
        "/dice — roll a die\n"
        "/whoami — who the Goddess thinks you are\n"
        "/ask — begin the tribute quiz"
    )


async def cmd_dice(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    roll = random.randint(1, 6)
    emoji = {1: "⚀", 2: "⚁", 3: "⚂", 4: "⚃", 5: "⚄", 6: "⚅"}[roll]
    await update.message.reply_text(f"{emoji} You rolled a {roll}.")


async def cmd_whoami(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    user = update.effective_user
    parts = [f"Telegram ID: {user.id}", f"Name: {user.full_name}"]
    if user.username:
        parts.append(f"Handle: @{user.username}")
    parts.append("Status: pending tribute 💋")
    await update.message.reply_text("\n".join(parts))


async def cmd_quiz(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    question = QUESTIONS[0]["q"]
    data = {"quiz": QUESTIONS[0]["answers"]}
    await update.message.reply_text(question)
    # Stash per-user state so the text handler can resolve the answer.
    context.user_data.update(data)


async def handle_text(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """Catch-all text handler using inline logic instead of response_handleMessage.txt."""
    text = update.message.text.strip()
    answers = context.user_data.get("quiz")

    if answers and text in answers:
        await update.message.reply_text(answers[text])
        context.user_data.pop("quiz", None)
        return

    greetings = ("hi", "hello", "hey", "yd")
    if text.lower() in greetings:
        await update.message.reply_text("Sit. And address Me properly.💋")
        return

    await update.message.reply_text(f"Quote me like a sub should:\n> {text}")
