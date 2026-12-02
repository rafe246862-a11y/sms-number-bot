import random
import re
from telegram import Update, ReplyKeyboardMarkup, InlineKeyboardButton, InlineKeyboardMarkup
from telegram.ext import (
    Application,
    CommandHandler,
    MessageHandler,
    CallbackQueryHandler,
    ConversationHandler,
    ContextTypes,
    filters,
)

BOT_TOKEN = "9012021698:AAFvG7qi_NBTV-KnAGYLE9xoyH3V7y9Y_08"

# Conversation state
WAITING_RANGE_INPUT = 1

# Saved ranges per user: {user_id: [range_dict, ...]}
USER_RANGES = {}

COUNT_PER_REQUEST = 4

MAIN_KEYBOARD = ReplyKeyboardMarkup(
    [
        ["➕ Add Range", "🔢 Get Number"],
        ["📋 My Ranges", "🗑 Clear Ranges"],
    ],
    resize_keyboard=True,
)


def parse_range_input(text: str):
    """
    Supported range formats:
    1) 88017XXXXXX  (X = random digit)
    2) 880171000000-880171999999  (start-end numeric range)
    3) 88017  (prefix only -> generates remaining digits)
    """
    raw = text.strip()

    # Format 1: Pattern with X placeholders, e.g., 88017XXXXXX
    if "x" in raw.lower():
        clean = re.sub(r"[^\dXx]", "", raw)
        if len(clean) < 6:
            return None
        return {
            "type": "pattern",
            "label": clean,
            "pattern": clean.lower(),
        }

    # Format 2: Start-End range, e.g., 880171000000-880171999999
    if "-" in raw:
        parts = raw.split("-", 1)
        start_str = re.sub(r"\D", "", parts[0])
        end_str = re.sub(r"\D", "", parts[1])
        if not start_str or not end_str:
            return None
        start_num = int(start_str)
        end_num = int(end_str)
        if start_num > end_num:
            start_num, end_num = end_num, start_num
        return {
            "type": "minmax",
            "label": f"{start_str}-{end_str}",
            "start": start_num,
            "end": end_num,
            "width": max(len(start_str), len(end_str)),
        }

    # Format 3: Prefix only, e.g., 88017
    digits_only = re.sub(r"\D", "", raw)
    if len(digits_only) >= 3:
        return {
            "type": "prefix",
            "label": f"{digits_only}...",
            "prefix": digits_only,
            "total_len": max(len(digits_only) + 6, 11),
        }

    return None


def generate_number_from_range(rng: dict) -> str:
    r_type = rng["type"]

    if r_type == "pattern":
        return "".join(
            str(random.randint(0, 9)) if ch == "x" else ch for ch in rng["pattern"]
        )

    if r_type == "minmax":
        num = random.randint(rng["start"], rng["end"])
        return str(num).zfill(rng["width"])

    # Prefix format
    prefix = rng["prefix"]
    remaining = max(rng["total_len"] - len(prefix), 4)
    first_rand = str(random.randint(1, 9))
    rest_rand = "".join(str(random.randint(0, 9)) for _ in range(remaining - 1))
    return prefix + first_rand + rest_rand


def build_four_numbers_message(ranges: list) -> tuple[str, InlineKeyboardMarkup]:
    chosen_range = random.choice(ranges)
    numbers = []
    seen = set()

    attempts = 0
    while len(numbers) < COUNT_PER_REQUEST and attempts < 50:
        attempts += 1
        num = generate_number_from_range(chosen_range)
        if num not in seen:
            seen.add(num)
            numbers.append(num)

    while len(numbers) < COUNT_PER_REQUEST:
        numbers.append(generate_number_from_range(chosen_range))

    formatted_nums = "\n".join(f"{i + 1}. `{n}`" for i, n in enumerate(numbers))
    text = (
        f"📞 *Generated Numbers (4x):*\n"
        f"{formatted_nums}\n\n"
        f"🌐 *Range:* `{chosen_range['label']}`"
    )
    keyboard = InlineKeyboardMarkup(
        [[InlineKeyboardButton("🔄 Next 4 Numbers", callback_data="next_4_num")]]
    )
    return text, keyboard


async def start(update: Update, context: ContextTypes.DEFAULT_TYPE):
    user_id = update.effective_user.id
    USER_RANGES.setdefault(user_id, [])
    await update.message.reply_text(
        "🤖 *SM NUMBER BOT (4x Auto Range Generator)*\n\n"
        "• *Add Range* চাপুন এবং আপনার iVASMS রেঞ্জ দিন।\n"
        "• *Get Number* চাপলেই একসাথে *৪টি* অটো নম্বর জেনারেট হবে।\n\n"
        "রেঞ্জ লেখার নিয়ম:\n"
        "1️⃣ `88017XXXXXX`\n"
        "2️⃣ `880171000000-880171999999`\n"
        "3️⃣ `88017`",
        parse_mode="Markdown",
        reply_markup=MAIN_KEYBOARD,
    )


async def add_range_start(update: Update, context: ContextTypes.DEFAULT_TYPE):
    await update.message.reply_text(
        "➕ আপনার *iVASMS Range* পাঠান:\n"
        "উদাহরণ:\n"
        "• `88017XXXXXX`\n"
        "• `880171000000-880171999999`\n"
        "• `88018`\n\n"
        "বাতিল করতে `/cancel` লিখুন।",
        parse_mode="Markdown",
    )
    return WAITING_RANGE_INPUT


async def receive_range(update: Update, context: ContextTypes.DEFAULT_TYPE):
    user_id = update.effective_user.id
    parsed = parse_range_input(update.message.text)

    if not parsed:
        await update.message.reply_text(
            "⚠️ সঠিক রেঞ্জ ফরম্যাট দিন!\n"
            "যেমন: `88017XXXXXX` অথবা `880171000000-880171999999` অথবা `88017`।",
            parse_mode="Markdown",
        )
        return WAITING_RANGE_INPUT

    USER_RANGES.setdefault(user_id, []).append(parsed)
    samples = [generate_number_from_range(parsed) for _ in range(COUNT_PER_REQUEST)]
    sample_text = "\n".join(f"• `{s}`" for s in samples)

    await update.message.reply_text(
        f"✅ রেঞ্জ যুক্ত হয়েছে: `{parsed['label']}`\n"
        f"📱 স্যাম্পল ৪টি নম্বর:\n{sample_text}\n\n"
        "এখন *Get Number* বাটনে চাপলেই ৪টি করে নম্বর আসবে।",
        parse_mode="Markdown",
        reply_markup=MAIN_KEYBOARD,
    )
    return ConversationHandler.END


async def cancel(update: Update, context: ContextTypes.DEFAULT_TYPE):
    await update.message.reply_text("❌ বাতিল করা হয়েছে।", reply_markup=MAIN_KEYBOARD)
    return ConversationHandler.END


async def get_number(update: Update, context: ContextTypes.DEFAULT_TYPE):
    user_id = update.effective_user.id
    ranges = USER_RANGES.get(user_id, [])

    if not ranges:
        await update.message.reply_text(
            "⚠️ আগে একটি রেঞ্জ যুক্ত করুন!\n*➕ Add Range* বাটনে চাপুন।",
            parse_mode="Markdown",
            reply_markup=MAIN_KEYBOARD,
        )
        return

    text, keyboard = build_four_numbers_message(ranges)
    await update.message.reply_text(text, parse_mode="Markdown", reply_markup=keyboard)


async def next_four_numbers_callback(update: Update, context: ContextTypes.DEFAULT_TYPE):
    query = update.callback_query
    await query.answer()

    user_id = query.from_user.id
    ranges = USER_RANGES.get(user_id, [])

    if not ranges:
        await query.edit_message_text(
            "⚠️ কোনো সেভ করা রেঞ্জ নেই। *➕ Add Range* থেকে রেঞ্জ যোগ করুন।",
            parse_mode="Markdown",
        )
        return

    text, keyboard = build_four_numbers_message(ranges)
    await query.edit_message_text(text, parse_mode="Markdown", reply_markup=keyboard)


async def my_ranges(update: Update, context: ContextTypes.DEFAULT_TYPE):
    user_id = update.effective_user.id
    ranges = USER_RANGES.get(user_id, [])

    if not ranges:
        await update.message.reply_text("📭 এখনো কোনো রেঞ্জ যোগ করা হয়নি।", reply_markup=MAIN_KEYBOARD)
        return

    lines = ["📋 *আপনার যুক্ত করা রেঞ্জসমূহ:*\n"]
    for idx, r in enumerate(ranges, start=1):
        lines.append(f"{idx}. `{r['label']}`")

    await update.message.reply_text("\n".join(lines), parse_mode="Markdown", reply_markup=MAIN_KEYBOARD)


async def clear_ranges(update: Update, context: ContextTypes.DEFAULT_TYPE):
    user_id = update.effective_user.id
    USER_RANGES[user_id] = []
    await update.message.reply_text("🗑 সব রেঞ্জ মুছে ফেলা হয়েছে।", reply_markup=MAIN_KEYBOARD)


def main():
    app = Application.builder().token(BOT_TOKEN).build()

    conv_handler = ConversationHandler(
        entry_points=[MessageHandler(filters.Regex("^➕ Add Range$"), add_range_start)],
        states={
            WAITING_RANGE_INPUT: [
                MessageHandler(filters.TEXT & ~filters.COMMAND, receive_range)
            ]
        },
        fallbacks=[CommandHandler("cancel", cancel)],
    )

    app.add_handler(CommandHandler("start", start))
    app.add_handler(conv_handler)
    app.add_handler(MessageHandler(filters.Regex("^🔢 Get Number$"), get_number))
    app.add_handler(MessageHandler(filters.Regex("^📋 My Ranges$"), my_ranges))
    app.add_handler(MessageHandler(filters.Regex("^🗑 Clear Ranges$"), clear_ranges))
    app.add_handler(CallbackQueryHandler(next_four_numbers_callback, pattern="^next_4_num$"))

    print("Bot is running...")
    app.run_polling(drop_pending_updates=True)


if __name__ == "__main__":
    main()
