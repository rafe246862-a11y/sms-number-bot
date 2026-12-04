import json
import os
import random
import re
import threading
import time
import requests
import telebot
from telebot.types import (
    InlineKeyboardButton,
    InlineKeyboardMarkup,
    KeyboardButton,
    ReplyKeyboardMarkup,
)

# ================= 1. BOT & IVSMS API CONFIGURATION =================
# নিচে আপনার আসল Telegram Bot Token বসান (অথবা Railway Variables-এ BOT_TOKEN সেট করুন)
BOT_TOKEN = (os.environ.get("BOT_TOKEN") or "").strip() or "YOUR_TELEGRAM_BOT_TOKEN"

IVSMS_BASE_URL = (os.environ.get("IVSMS_BASE_URL") or "").strip() or "https://www.ivasms.com/api/v1"
IVSMS_SMS_PATH = (os.environ.get("IVSMS_SMS_PATH") or "").strip() or "/sms"
IVSMS_API_URL = (os.environ.get("IVSMS_API_URL") or "").strip() or f"{IVSMS_BASE_URL.rstrip('/')}/{IVSMS_SMS_PATH.lstrip('/')}"
IVSMS_API_KEY = (os.environ.get("IVSMS_API_KEY") or "").strip() or "YOUR_IVSMS_API_KEY"

SOURCE_GROUP_ID = int((os.environ.get("SOURCE_GROUP_ID") or "0").strip() or "0")
TARGET_CHAT_ID = int((os.environ.get("TARGET_CHAT_ID") or "-1005745163377").strip() or "-1005745163377")
ADMIN_ID = int((os.environ.get("ADMIN_ID") or "0").strip() or "0")
POLL_INTERVAL = int((os.environ.get("POLL_INTERVAL") or "5").strip() or "5")

OTP_GROUP_LINK = os.environ.get("OTP_GROUP_LINK") or "https://t.me/your_otp_group"
CHANNEL_LINK = os.environ.get("CHANNEL_LINK") or "https://t.me/your_channel"
SUPPORT_LINK = os.environ.get("SUPPORT_LINK") or "https://t.me/your_support"

RANGES_FILE = "ranges.json"

DEFAULT_RANGES = {
    "Ivory Coast": {"flag": "🇨🇮", "cc": "225", "prefix": "2250141", "digits": 13},
    "Vietnam": {"flag": "🇻🇳", "cc": "84", "prefix": "8432809", "digits": 11},
}

SERVICES = [
    "FACEBOOK 1", "FACEBOOK 2",
    "WHATSAPP 1", "TIKTOK",
    "INSTAGRAM 1", "PAYPAL 1",
    "IMO 3", "TELEGRAM 1",
]

user_sessions = {}
user_stats = {}
seen_messages = set()


# ================= 2. RANGE STORAGE (JSON) =================
def load_ranges():
    if os.path.exists(RANGES_FILE):
        try:
            with open(RANGES_FILE, "r", encoding="utf-8") as f:
                data = json.load(f)
                if isinstance(data, dict) and data:
                    return data
        except Exception as e:
            print(f"Range load error: {e}")
    save_ranges(DEFAULT_RANGES)
    return dict(DEFAULT_RANGES)


def save_ranges(data):
    try:
        with open(RANGES_FILE, "w", encoding="utf-8") as f:
            json.dump(data, f, ensure_ascii=False, indent=2)
    except Exception as e:
        print(f"Range save error: {e}")


RANGES = load_ranges()


# ================= 3. HELPER & PARSER FUNCTIONS =================
def get_user_data(user_id):
    if user_id not in user_stats:
        user_stats[user_id] = {"otps": 0, "balance": 0.0}
    return user_stats[user_id]


def main_menu_keyboard():
    markup = ReplyKeyboardMarkup(resize_keyboard=True, row_width=2)
    markup.add(
        KeyboardButton("🟢 Get Number"),
        KeyboardButton("📦 Bulk Allocate"),
        KeyboardButton("🛡️ Checker Set"),
        KeyboardButton("📊 My Account"),
        KeyboardButton("📈 Live Traffic"),
        KeyboardButton("🔐 2FA Set"),
        KeyboardButton("🏆 Leaderboard"),
        KeyboardButton("🎧 Help Desk"),
    )
    return markup


def generate_numbers(country_name: str, count: int = 3):
    info = RANGES.get(country_name)
    if not info:
        return []
    prefix = re.sub(r"\D", "", str(info["prefix"]))
    total_digits = int(info["digits"])
    rem = max(0, total_digits - len(prefix))
    nums = []
    used = set()
    max_val = 10 ** rem if rem > 0 else 1

    while len(nums) < min(count, max_val):
        suffix = f"{random.randint(0, max_val - 1):0{rem}d}" if rem > 0 else ""
        if suffix not in used:
            used.add(suffix)
            nums.append(f"{prefix}{suffix}")
    return nums


def build_numbers_markup(user_id: int):
    session = user_sessions.get(user_id)
    if not session:
        return None

    country = session["country"]
    info = RANGES[country]
    cc = str(info["cc"])
    no_cc = session.get("no_cc", False)

    markup = InlineKeyboardMarkup(row_width=1)
    for num in session["numbers"]:
        display_num = num[len(cc):] if (no_cc and num.startswith(cc)) else f"+{num}"
        markup.add(InlineKeyboardButton(f"📋 {display_num}", callback_data=f"copy_{num}"))

    toggle_text = "✅ Add CC" if no_cc else "🗑️ Remove CC"
    markup.add(
        InlineKeyboardButton(toggle_text, callback_data="toggle_cc"),
        InlineKeyboardButton("🔄 Change Number", callback_data="change_num"),
        InlineKeyboardButton("🌍 Change Country", callback_data="change_country"),
        InlineKeyboardButton("✉️ OTP Group", url=OTP_GROUP_LINK),
    )
    return markup


def parse_sms_text(raw_text: str):
    num_match = re.search(r"\b(\d{8,15})\b", raw_text)
    number = num_match.group(1) if num_match else "Unknown"

    service_match = re.search(r"From:\s*([A-Za-z0-9_ -]+)", raw_text, re.IGNORECASE)
    service = service_match.group(1).strip() if service_match else "SMS Service"

    otp_match = re.search(r"\b(\d{3}-\d{3}|\d{4,8})\b", raw_text)
    otp_code = otp_match.group(1) if otp_match else "N/A"

    flag = "🌐"
    country_code = "INT"
    for cname, cinfo in RANGES.items():
        if number.startswith(str(cinfo["cc"])):
            flag = cinfo["flag"]
            country_code = cname[:2].upper()
            break

    return number, service, otp_code, flag, country_code


def forward_formatted_sms(raw_text: str):
    if not raw_text or not TARGET_CHAT_ID or bot is None:
        return

    sig = raw_text.strip()
    if sig in seen_messages:
        return
    seen_messages.add(sig)
    if len(seen_messages) > 1000:
        seen_messages.clear()

    number, service, otp_code, flag, country_code = parse_sms_text(raw_text)

    if RANGES and number != "Unknown":
        matched = any(number.startswith(str(info["prefix"])) for info in RANGES.values())
        if not matched:
            return

    masked_num = f"+{number[:5]}••{number[-4:]}" if len(number) > 9 else f"+{number}"

    formatted_post = (
        f"🔔 <b>New OTP Received!</b>\n\n"
        f"📲 <b>{service}</b> | {flag} <b>{country_code}</b>\n"
        f"📞 <code>{masked_num}</code>\n\n"
        f"🔑 <b>Code:</b> <code>{otp_code}</code>\n"
        f"💬 <i>{raw_text}</i>"
    )

    markup = InlineKeyboardMarkup(row_width=2)
    markup.add(
        InlineKeyboardButton("📢 Channel", url=CHANNEL_LINK),
        InlineKeyboardButton(f"🔑 {otp_code}", callback_data=f"otp_{otp_code}"),
    )
    try:
        bot_username = bot.get_me().username
        markup.add(InlineKeyboardButton("🟢 Get Number", url=f"https://t.me/{bot_username}?start=get"))
    except Exception:
        pass

    try:
        bot.send_message(TARGET_CHAT_ID, formatted_post, reply_markup=markup)
    except Exception as e:
        print(f"Telegram forward error: {e}")


# ================= 4. IVSMS API POLLER =================
def extract_items_from_api_response(data):
    if isinstance(data, list):
        return data
    if isinstance(data, dict):
        for key in ("data", "messages", "sms", "result", "items", "records"):
            if isinstance(data.get(key), list):
                return data[key]
        if any(k in data for k in ("message", "text", "sms", "body", "otp")):
            return [data]
    return []


def format_item_to_text(item):
    if isinstance(item, str):
        return item.strip()
    if isinstance(item, dict):
        number = str(item.get("number") or item.get("phone") or item.get("msisdn") or "")
        sender = str(item.get("from") or item.get("sender") or item.get("service") or "")
        msg = str(item.get("message") or item.get("text") or item.get("sms") or item.get("body") or "")
        otp = str(item.get("otp") or item.get("code") or "")
        parts = []
        if number:
            parts.append(number)
        if sender:
            parts.append(f"From: {sender}")
        if msg:
            parts.append(msg)
        elif otp:
            parts.append(f"Code: {otp}")
        return "\n".join(parts).strip()
    return ""


def poll_ivsms_api():
    if not IVSMS_API_KEY or IVSMS_API_KEY == "YOUR_IVSMS_API_KEY":
        print("IVSMS_API_KEY সেট করা হয়নি; API পোলিং স্থগিত আছে।")
        return

    headers = {
        "Authorization": f"Bearer {IVSMS_API_KEY}",
        "X-API-Key": IVSMS_API_KEY,
        "Accept": "application/json",
    }
    params = {"api_key": IVSMS_API_KEY, "apikey": IVSMS_API_KEY}

    while True:
        try:
            resp = requests.get(IVSMS_API_URL, params=params, headers=headers, timeout=15)
            if resp.status_code == 200:
                try:
                    payload = resp.json()
                    items = extract_items_from_api_response(payload)
                    for item in items:
                        txt = format_item_to_text(item)
                        if txt:
                            forward_formatted_sms(txt)
                except ValueError:
                    if resp.text.strip():
                        forward_formatted_sms(resp.text.strip())
            else:
                print(f"iVSMS API ({IVSMS_API_URL}) status: {resp.status_code}")
        except Exception as e:
            print(f"iVSMS API polling error: {e}")

        time.sleep(POLL_INTERVAL)


# ================= 5. BOT INITIALIZATION =================
bot = None
if BOT_TOKEN and BOT_TOKEN != "YOUR_TELEGRAM_BOT_TOKEN":
    bot = telebot.TeleBot(BOT_TOKEN, parse_mode="HTML")

    @bot.message_handler(commands=["start"])
    def handle_start(message):
        get_user_data(message.from_user.id)
        welcome = (
            "🤖 <b>Welcome to SMS NUMBER BOT</b>\n\n"
            "🎉 Receive OTPs and start working!\n"
            "নিচের মেনু থেকে <b>Get Number</b> চাপুন।"
        )
        bot.send_message(message.chat.id, welcome, reply_markup=main_menu_keyboard())

    @bot.message_handler(commands=["addrange"])
    def handle_add_range(message):
        if ADMIN_ID and message.from_user.id != ADMIN_ID:
            return
        parts = message.text.split()
        if len(parts) < 6:
            bot.reply_to(
                message,
                "ব্যবহার:\n<code>/addrange Country Flag CC Prefix TotalDigits</code>\n"
                "উদাহরণ:\n<code>/addrange Vietnam 🇻🇳 84 8432809 11</code>",
            )
            return

        country, flag = parts[1], parts[2]
        cc = re.sub(r"\D", "", parts[3])
        prefix = re.sub(r"\D", "", parts[4])
        digits = int(parts[5])

        RANGES[country] = {"flag": flag, "cc": cc, "prefix": prefix, "digits": digits}
        save_ranges(RANGES)
        bot.reply_to(
            message,
            f"✅ রেঞ্জ সেভ হয়েছে: <b>{flag} {country}</b>\n"
            f"CC: <code>{cc}</code> | Prefix: <code>{prefix}</code> | Digits: <code>{digits}</code>",
        )

    @bot.message_handler(commands=["delrange"])
    def handle_del_range(message):
        if ADMIN_ID and message.from_user.id != ADMIN_ID:
            return
        parts = message.text.split(maxsplit=1)
        if len(parts) < 2 or parts[1].strip() not in RANGES:
            bot.reply_to(message, "ব্যবহার: <code>/delrange CountryName</code>")
            return

        cname = parts[1].strip()
        del RANGES[cname]
        save_ranges(RANGES)
        bot.reply_to(message, f"🗑️ <b>{cname}</b> রেঞ্জ মুছে ফেলা হয়েছে।")

    @bot.message_handler(commands=["ranges"])
    def handle_list_ranges(message):
        if not RANGES:
            bot.reply_to(message, "কোনো রেঞ্জ সেট নেই।")
            return
        lines = ["📋 <b>Saved Ranges:</b>\n"]
        for cname, info in RANGES.items():
            lines.append(
                f"{info['flag']} <b>{cname}</b> — CC: <code>{info['cc']}</code> | "
                f"Prefix: <code>{info['prefix']}</code> | Digits: <code>{info['digits']}</code>"
            )
        bot.reply_to(message, "\n".join(lines))

    @bot.message_handler(commands=["myid"])
    def handle_myid(message):
        bot.reply_to(message, f"🆔 Chat ID: <code>{message.chat.id}</code>\n👤 User ID: <code>{message.from_user.id}</code>")

    @bot.message_handler(func=lambda m: m.text in ["🟢 Get Number", "📦 Bulk Allocate"])
    def handle_get_number(message):
        count = 10 if "Bulk" in message.text else 3
        user_sessions[message.from_user.id] = {"count": count, "no_cc": False}

        markup = InlineKeyboardMarkup(row_width=2)
        buttons = [InlineKeyboardButton(f"🔹 {srv}", callback_data=f"srv_{srv}") for srv in SERVICES]
        markup.add(*buttons)
        markup.add(InlineKeyboardButton("❌ Close", callback_data="close_msg"))

        bot.send_message(message.chat.id, "📲 <b>Choose a Service:</b>", reply_markup=markup)

    @bot.message_handler(func=lambda m: m.text == "📊 My Account")
    def handle_account(message):
        uid = message.from_user.id
        stats = get_user_data(uid)
        text = (
            f"👤 <b>MY ACCOUNT</b>\n\n"
            f"🆔 <b>UID:</b> <code>{uid}</code>\n"
            f"📩 <b>Today's OTPs:</b> {stats['otps']}\n"
            f"💵 <b>Earn Per OTP:</b> 0.012 $\n"
            f"💰 <b>Balance:</b> {stats['balance']:.3f} USDT"
        )
        markup = InlineKeyboardMarkup(row_width=1)
        markup.add(
            InlineKeyboardButton("💸 Withdraw", callback_data="withdraw_info"),
            InlineKeyboardButton("🔗 Refer & Earn", callback_data="refer_info"),
        )
        bot.send_message(message.chat.id, text, reply_markup=markup)

    @bot.message_handler(func=lambda m: m.text == "📈 Live Traffic")
    def handle_live_traffic(message):
        lines = ["📊 <b>30 MINUTE LIVE TRAFFIC</b>\n"]
        for cname, info in RANGES.items():
            lines.append(f"{info['flag']} <b>{cname.upper()}</b> (<code>{info['prefix']}xxx</code>) : 🟢 <b>HIGH</b>")
        markup = InlineKeyboardMarkup()
        markup.add(InlineKeyboardButton("🔄 Refresh", callback_data="refresh_traffic"))
        bot.send_message(message.chat.id, "\n".join(lines), reply_markup=markup)

    @bot.message_handler(func=lambda m: m.text == "🎧 Help Desk")
    def handle_help(message):
        markup = InlineKeyboardMarkup()
        markup.add(InlineKeyboardButton("👨‍💻 Contact Support", url=SUPPORT_LINK))
        bot.send_message(message.chat.id, "সাহায্যের জন্য নিচের বাটনে ক্লিক করে সাপোর্টে যোগাযোগ করুন:", reply_markup=markup)

    @bot.message_handler(func=lambda m: m.text in ["🛡️ Checker Set", "🔐 2FA Set", "🏆 Leaderboard"])
    def handle_other_menus(message):
        bot.send_message(message.chat.id, f"⚙️ <b>{message.text}</b> প্যানেল বর্তমানে সক্রিয় আছে।")

    @bot.callback_query_handler(func=lambda call: True)
    def handle_callbacks(call):
        uid = call.from_user.id
        data = call.data

        if data == "close_msg":
            bot.delete_message(call.message.chat.id, call.message.message_id)

        elif data.startswith("srv_"):
            service = data.replace("srv_", "")
            session = user_sessions.setdefault(uid, {"count": 3, "no_cc": False})
            session["service"] = service

            markup = InlineKeyboardMarkup(row_width=1)
            for cname, info in RANGES.items():
                markup.add(InlineKeyboardButton(f"{info['flag']} {cname}", callback_data=f"cnt_{cname}"))
            markup.add(InlineKeyboardButton("🔙 Back To Services", callback_data="back_services"))

            bot.edit_message_text(
                f"🌍 <b>Select a Country for {service}:</b>",
                call.message.chat.id,
                call.message.message_id,
                reply_markup=markup,
            )

        elif data == "back_services":
            markup = InlineKeyboardMarkup(row_width=2)
            buttons = [InlineKeyboardButton(f"🔹 {srv}", callback_data=f"srv_{srv}") for srv in SERVICES]
            markup.add(*buttons)
            markup.add(InlineKeyboardButton("❌ Close", callback_data="close_msg"))
            bot.edit_message_text("📲 <b>Choose a Service:</b>", call.message.chat.id, call.message.message_id, reply_markup=markup)

        elif data.startswith("cnt_"):
            country = data.replace("cnt_", "")
            if country not in RANGES:
                bot.answer_callback_query(call.id, "এই রেঞ্জটি আর নেই।", show_alert=True)
                return

            session = user_sessions.setdefault(uid, {"count": 3, "no_cc": False})
            session["country"] = country
            session["numbers"] = generate_numbers(country, session.get("count", 3))

            info = RANGES[country]
            header = (
                f"✅ <b>Numbers Generated!</b>\n"
                f"📌 Service: <b>{session.get('service', 'SMS')}</b>\n"
                f"🌍 Country: {info['flag']} <b>{country}</b> (<code>{info['prefix']}</code>)\n\n"
                f"নম্বর নিয়ে কাজ করুন এবং কোডের জন্য <b>OTP Group</b>-এ যুক্ত থাকুন:"
            )
            bot.edit_message_text(
                header,
                call.message.chat.id,
                call.message.message_id,
                reply_markup=build_numbers_markup(uid),
            )

        elif data == "change_num":
            session = user_sessions.get(uid)
            if session and session.get("country") in RANGES:
                session["numbers"] = generate_numbers(session["country"], session.get("count", 3))
                bot.edit_message_reply_markup(
                    call.message.chat.id,
                    call.message.message_id,
                    reply_markup=build_numbers_markup(uid),
                )
                bot.answer_callback_query(call.id, "🔄 নতুন নম্বর দেওয়া হয়েছে!")

        elif data == "toggle_cc":
            session = user_sessions.get(uid)
            if session and session.get("country") in RANGES:
                session["no_cc"] = not session.get("no_cc", False)
                bot.edit_message_reply_markup(
                    call.message.chat.id,
                    call.message.message_id,
                    reply_markup=build_numbers_markup(uid),
                )

        elif data == "change_country":
            session = user_sessions.get(uid, {})
            service = session.get("service", "SMS")
            markup = InlineKeyboardMarkup(row_width=1)
            for cname, info in RANGES.items():
                markup.add(InlineKeyboardButton(f"{info['flag']} {cname}", callback_data=f"cnt_{cname}"))
            bot.edit_message_text(
                f"🌍 <b>Select a Country for {service}:</b>",
                call.message.chat.id,
                call.message.message_id,
                reply_markup=markup,
            )

        elif data.startswith("copy_"):
            num = data.replace("copy_", "")
            bot.answer_callback_query(call.id, f"Number: +{num}", show_alert=True)

        elif data.startswith("otp_"):
            code = data.replace("otp_", "")
            bot.answer_callback_query(call.id, f"OTP Code: {code}", show_alert=True)

        elif data == "refresh_traffic":
            bot.answer_callback_query(call.id, "✅ Traffic Updated!")

        elif data in ["withdraw_info", "refer_info"]:
            bot.answer_callback_query(call.id, "অ্যাডমিনের সাথে যোগাযোগ করুন।", show_alert=True)

    @bot.message_handler(chat_types=["group", "supergroup"], func=lambda m: SOURCE_GROUP_ID != 0 and m.chat.id == SOURCE_GROUP_ID)
    def handle_source_group_sms(message):
        raw_text = message.text or message.caption or ""
        if raw_text:
            forward_formatted_sms(raw_text)


# ================= 6. START BOT & API POLLER =================
if __name__ == "__main__":
    api_thread = threading.Thread(target=poll_ivsms_api, daemon=True)
    api_thread.start()

    if bot is None:
        print("BOT_TOKEN সেট করা হয়নি! Railway Variables-এ BOT_TOKEN যুক্ত করুন।")
        while True:
            time.sleep(60)
    else:
        print("Complete SMS NUMBER BOT is running...")
        bot.infinity_polling(skip_pending=True)
