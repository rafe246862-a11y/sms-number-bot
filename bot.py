import os
from telegram import Update, ReplyKeyboardMarkup, InlineKeyboardButton, InlineKeyboardMarkup
from telegram.ext import Application, CommandHandler, MessageHandler, CallbackQueryHandler, filters, ContextTypes

# আপনার দেওয়া Bot Token যুক্ত করা হয়েছে
BOT_TOKEN = os.getenv("BOT_TOKEN") or "9012021698:AAFvG7qi_NBTV-KnAGYLE9xoyH3V7y9Y_08"

# নিচের মেইন মেনু বাটন (SM NUMBER BOT-এর মতো)
MAIN_MENU = ReplyKeyboardMarkup(
    [
        ["📱 Get Number", "👤 My Account"],
        ["📊 Live Traffic", "🏆 Leaderboard"],
        ["🆘 Help Desk"]
    ],
    resize_keyboard=True
)

# /start কমান্ড হ্যান্ডলার
async def start(update: Update, context: ContextTypes.DEFAULT_TYPE):
    user = update.effective_user
    text = (
        f"👋 স্বাগতম **{user.first_name}**!\n\n"
        "নিচের মেনু থেকে আপনার প্রয়োজনীয় অপশন বেছে নিন:"
    )
    await update.message.reply_text(text, reply_markup=MAIN_MENU, parse_mode="Markdown")

# মেনু বাটনের উত্তর
async def handle_menu(update: Update, context: ContextTypes.DEFAULT_TYPE):
    text = update.message.text
    user = update.effective_user

    if text == "📱 Get Number":
        keyboard = InlineKeyboardMarkup([
            [InlineKeyboardButton("🇸🇩 Sudan (+249)", callback_data="country_sudan")],
            [InlineKeyboardButton("🇧🇩 Bangladesh (+880)", callback_data="country_bd")],
            [InlineKeyboardButton("🔄 Refresh List", callback_data="refresh_numbers")]
        ])
        await update.message.reply_text("🌍 **দেশ নির্বাচন করুন:**", reply_markup=keyboard, parse_mode="Markdown")

    elif text == "👤 My Account":
        account_info = (
            f"👤 **My Account**\n"
            f"🆔 User ID: `{user.id}`\n"
            f"📛 Name: {user.first_name}\n"
            f"💰 Balance: `$0.00`\n"
            f"👥 Referrals: `0`"
        )
        await update.message.reply_text(account_info, parse_mode="Markdown")

    elif text == "📊 Live Traffic":
        await update.message.reply_text("📊 **Live Traffic:**\n• Sudan: Active ✅\n• Bangladesh: Active ✅", parse_mode="Markdown")

    elif text == "🏆 Leaderboard":
        await update.message.reply_text("🏆 **Top Users Today:**\n1. User1 — 120 OTP\n2. User2 — 95 OTP", parse_mode="Markdown")

    elif text == "🆘 Help Desk":
        await update.message.reply_text("🆘 যেকোনো সাহায্যের জন্য অ্যাডমিনের সাথে যোগাযোগ করুন: @YourAdminUsername")

# ইনলাইন বাটন ক্লিক হ্যান্ডলার
async def handle_callback(update: Update, context: ContextTypes.DEFAULT_TYPE):
    query = update.callback_query
    await query.answer()

    if query.data == "country_sudan":
        await query.edit_message_text("🇸🇩 **Sudan Number:** `+249129295605`\n⏳ OTP-এর জন্য অপেক্ষা করুন...", parse_mode="Markdown")
    elif query.data == "country_bd":
        await query.edit_message_text("🇧🇩 **Bangladesh Number:** `+8801XXXXXXXXX`\n⏳ OTP-এর জন্য অপেক্ষা করুন...", parse_mode="Markdown")
    elif query.data == "refresh_numbers":
        await query.edit_message_text("🔄 নতুন নম্বর লিস্ট আপডেট করা হয়েছে। আবার দেশ সিলেক্ট করুন।")

def main():
    app = Application.builder().token(BOT_TOKEN).build()
    app.add_handler(CommandHandler("start", start))
    app.add_handler(MessageHandler(filters.TEXT & ~filters.COMMAND, handle_menu))
    app.add_handler(CallbackQueryHandler(handle_callback))

    print("Bot is running...")
    app.run_polling()

if __name__ == "__main__":
    main()
