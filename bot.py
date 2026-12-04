import asyncio
import logging
import random
from datetime import datetime
import aiohttp
from aiohttp import web
from aiogram import Bot, Dispatcher, F, Router
from aiogram.filters import CommandStart, Command
from aiogram.types import (
    Message,
    CallbackQuery,
    ReplyKeyboardMarkup,
    KeyboardButton,
    InlineKeyboardMarkup,
    InlineKeyboardButton,
)

# ================= কনফিগারেশন =================
BOT_TOKEN = "9012021698:AAFvG7qi_NBTV-KnAGYLE9xoyH3V7y9Y_08"
ADMIN_IDS = {123456789}  # নিজের Telegram User ID বসান
FORWARD_CHAT_ID = -1005745163377  # নম্বর ও SMS ফরওয়ার্ড হওয়ার চ্যানেল/গ্রুপ ID

IVS_BASE_URL = "https://www.ivasms.com/api/v1"
API_SECRET = "sk_live_9H1UR0QKIFir5V2G3ZMZuHsahEFTHZsYzCqcYz7N"

WEBHOOK_HOST = "0.0.0.0"
WEBHOOK_PORT = 8080
# ==============================================

logging.basicConfig(level=logging.INFO)
router = Router()

# প্রাথমিক ডেটা স্টোর (প্রোডাকশনে SQLite/PostgreSQL ব্যবহার করুন)
users_db: dict[int, dict] = {}
ranges_db: dict[str, dict] = {
    "BD IVS (+8801711)": {"pattern": "+8801711XXXXXX", "active": True},
    "US IVS (+1202555)": {"pattern": "+1202555XXXX", "active": True},
    "UK IVS (+447700)": {"pattern": "+447700XXXXXX", "active": True},
}
generated_numbers: dict[str, dict] = {}


def get_auth_headers(token: str = API_SECRET) -> dict[str, str]:
    """Bearer Token ও JSON Accept হেডার তৈরি করে।"""
    return {
        "Authorization": f"Bearer {token}",
        "Accept": "application/json",
    }


def is_admin(user_id: int) -> bool:
    return user_id in ADMIN_IDS


def ensure_user(user_id: int, full_name: str, username: str | None) -> dict:
    if user_id not in users_db:
        users_db[user_id] = {
            "id": user_id,
            "name": full_name,
            "username": username or "N/A",
            "blocked": False,
            "count": 0,
        }
    return users_db[user_id]


def generate_number_from_pattern(pattern: str) -> str | None:
    """প্যাটার্নের X বা x অক্ষরগুলোর জায়গায় ইউনিক র‍্যান্ডম ডিজিট বসিয়ে নম্বর তৈরি করে।"""
    for _ in range(100):
        chars = []
        for ch in pattern:
            if ch in ("X", "x"):
                chars.append(str(random.randint(0, 9)))
            else:
                chars.append(ch)
        candidate = "".join(chars)
        if candidate not in generated_numbers:
            return candidate
    return None


async def call_ivasms_api(
    endpoint_path: str,
    method: str = "GET",
    params: dict | None = None,
    payload: dict | None = None,
) -> dict:
    """Bearer Authentication ও Accept: application/json সহ Base URL-এ API কল করে।"""
    url = f"{IVS_BASE_URL.rstrip('/')}/{endpoint_path.lstrip('/')}"
    headers = get_auth_headers(API_SECRET)
    if payload is not None:
        headers["Content-Type"] = "application/json"

    async with aiohttp.ClientSession(headers=headers) as session:
        async with session.request(
            method=method.upper(),
            url=url,
            params=params,
            json=payload,
            timeout=15,
        ) as resp:
            raw_text = await resp.text()
            try:
                data = await resp.json(content_type=None)
            except Exception:
                data = {"raw": raw_text}
            return {"status": resp.status, "data": data}


def main_menu_keyboard(user_id: int) -> ReplyKeyboardMarkup:
    rows = [
        [KeyboardButton(text="Get Number"), KeyboardButton(text="Number Range")],
        [KeyboardButton(text="Auto List"), KeyboardButton(text="My Numbers")],
    ]
    if is_admin(user_id):
        rows.append([KeyboardButton(text="Admin Panel")])
    return ReplyKeyboardMarkup(keyboard=rows, resize_keyboard=True)


# 1. Start
@router.message(CommandStart())
async def cmd_start(message: Message):
    user = ensure_user(
        message.from_user.id,
        message.from_user.full_name,
        message.from_user.username,
    )
    if user["blocked"]:
        await message.answer("আপনার অ্যাকাউন্টটি ব্লক করা হয়েছে।")
        return

    await message.answer(
        f"স্বাগতম, {user['name']}!\n\n"
        f"Base URL: `{IVS_BASE_URL}`\n"
        "Auth: `Bearer Token` | `Accept: application/json`\n"
        "• **Get Number** — অটো নম্বর জেনারেট করুন\n"
        "• **Number Range** — রেঞ্জ অনুযায়ী নম্বর নিন\n"
        "• **Auto List** — সক্রিয় রেঞ্জ ও লিস্ট দেখুন\n"
        "• **My Numbers** — আপনার নম্বরসমূহ দেখুন",
        reply_markup=main_menu_keyboard(user["id"]),
        parse_mode="Markdown",
    )


async def assign_and_forward_number(bot: Bot, user: dict, range_name: str, target_chat_id: int):
    range_info = ranges_db.get(range_name)
    if not range_info or not range_info["active"]:
        await bot.send_message(target_chat_id, "এই রেঞ্জটি বর্তমানে বন্ধ বা অনুপলব্ধ।")
        return

    new_number = generate_number_from_pattern(range_info["pattern"])
    if not new_number:
        await bot.send_message(target_chat_id, "নতুন ইউনিক নম্বর জেনারেট করা যাচ্ছে না।")
        return

    now_str = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    generated_numbers[new_number] = {
        "user_id": user["id"],
        "range": range_name,
        "time": now_str,
    }
    user["count"] += 1

    await bot.send_message(
        target_chat_id,
        f"✅ **Auto Number Generated**\n"
        f"• **Range:** `{range_name}`\n"
        f"• **Number:** `{new_number}`",
        parse_mode="Markdown",
    )

    forward_text = (
        "📲 **New IVS Number Generated**\n"
        f"• **Number:** `{new_number}`\n"
        f"• **Range:** `{range_name}`\n"
        f"• **User:** {user['name']} (`{user['id']}`) (@{user['username']})\n"
        f"• **Time:** `{now_str}`"
    )
    try:
        await bot.send_message(chat_id=FORWARD_CHAT_ID, text=forward_text, parse_mode="Markdown")
    except Exception as e:
        logging.warning(f"Forward error: {e}")


# 2. Get Number
@router.message(F.text == "Get Number")
async def get_number_handler(message: Message, bot: Bot):
    user = ensure_user(
        message.from_user.id,
        message.from_user.full_name,
        message.from_user.username,
    )
    if user["blocked"]:
        await message.answer("আপনি ব্লক অবস্থায় আছেন।")
        return

    active_ranges = [r for r, info in ranges_db.items() if info["active"]]
    if not active_ranges:
        await message.answer("কোনো সক্রিয় IVS Range নেই।")
        return

    chosen_range = random.choice(active_ranges)
    await assign_and_forward_number(bot, user, chosen_range, message.chat.id)


# 3. Number Range
@router.message(F.text == "Number Range")
async def number_range_handler(message: Message):
    user = ensure_user(
        message.from_user.id,
        message.from_user.full_name,
        message.from_user.username,
    )
    if user["blocked"]:
        return

    buttons = [
        [
            InlineKeyboardButton(
                text=f"⚡ {r_name} ({info['pattern']})",
                callback_data=f"gen_range:{r_name}",
            )
        ]
        for r_name, info in ranges_db.items()
        if info["active"]
    ]
    if not buttons:
        await message.answer("কোনো সক্রিয় রেঞ্জ নেই।")
        return

    await message.answer(
        "একটি **IVS Range** বেছে নিন — সাথে সাথে অটো নম্বর জেনারেট হবে:",
        reply_markup=InlineKeyboardMarkup(inline_keyboard=buttons),
        parse_mode="Markdown",
    )


@router.callback_query(F.data.startswith("gen_range:"))
async def callback_generate_from_range(callback: CallbackQuery, bot: Bot):
    user = ensure_user(
        callback.from_user.id,
        callback.from_user.full_name,
        callback.from_user.username,
    )
    if user["blocked"]:
        await callback.answer("আপনি ব্লকড!", show_alert=True)
        return

    r_name = callback.data.split(":", 1)[1]
    await callback.answer("নম্বর জেনারেট হচ্ছে...")
    await assign_and_forward_number(bot, user, r_name, callback.message.chat.id)


# 4. Auto List & My Numbers
@router.message(F.text == "Auto List")
async def auto_list_handler(message: Message):
    lines = ["📋 **IVS Range & Auto List**\n"]
    for r_name, info in ranges_db.items():
        status = "Active" if info["active"] else "Off"
        count = sum(1 for item in generated_numbers.values() if item["range"] == r_name)
        lines.append(f"• **{r_name}** (`{info['pattern']}`) — [{status}] | Generated: {count}")

    lines.append(f"\nমোট জেনারেট হওয়া নম্বর: **{len(generated_numbers)}**")
    await message.answer("\n".join(lines), parse_mode="Markdown")


@router.message(F.text == "My Numbers")
async def my_numbers_handler(message: Message):
    uid = message.from_user.id
    my_nums = [num for num, info in generated_numbers.items() if info["user_id"] == uid]
    if not my_nums:
        await message.answer("আপনি এখনও কোনো নম্বর জেনারেট করেননি।")
        return

    recent = my_nums[-15:]
    formatted = "\n".join(f"• `{n}`" for n in recent)
    await message.answer(f"📱 **আপনার নম্বরসমূহ:**\n{formatted}", parse_mode="Markdown")


# 5. Admin Panel, User Management & Authenticated API Check
@router.message(F.text == "Admin Panel")
async def admin_panel_handler(message: Message):
    if not is_admin(message.from_user.id):
        await message.answer("শুধুমাত্র অ্যাডমিন প্রবেশ করতে পারবেন।")
        return

    kb = InlineKeyboardMarkup(
        inline_keyboard=[
            [InlineKeyboardButton(text="👥 User Management", callback_data="admin:users")],
            [InlineKeyboardButton(text="🔐 Test Bearer Auth API", callback_data="admin:api_test")],
        ]
    )
    await message.answer(
        f"🛠 **IVS Admin Panel**\n"
        f"• Base URL: `{IVS_BASE_URL}`\n"
        f"• Auth: `Authorization: Bearer ...`\n"
        f"• মোট ইউজার: {len(users_db)}\n"
        f"• মোট জেনারেট হওয়া নম্বর: {len(generated_numbers)}\n\n"
        "কমান্ডসমূহ:\n"
        "• `/addrange Range Name | +8801811XXXXXX`\n"
        "• `/pushsms +8801711123456 | OTP 123456`\n"
        "• `/apiget sms` (Bearer Auth সহ GET কল)",
        reply_markup=kb,
        parse_mode="Markdown",
    )


@router.callback_query(F.data == "admin:api_test")
async def admin_api_test(callback: CallbackQuery):
    if not is_admin(callback.from_user.id):
        return
    await callback.answer("Bearer Auth দিয়ে API যাচাই হচ্ছে...")
    try:
        res = await call_ivasms_api("sms", method="GET")
        preview = str(res["data"])[:600]
        await callback.message.answer(
            f"🔐 **API Auth Test** (HTTP `{res['status']}`):\n```json\n{preview}\n```",
            parse_mode="Markdown",
        )
    except Exception as e:
        await callback.message.answer(f"API কল ব্যর্থ: `{e}`", parse_mode="Markdown")


@router.message(Command("apiget"))
async def cmd_api_get(message: Message):
    if not is_admin(message.from_user.id):
        return
    path = message.text.replace("/apiget", "", 1).strip() or "sms"
    try:
        res = await call_ivasms_api(path, method="GET")
        preview = str(res["data"])[:800]
        await message.answer(
            f"🔐 `{IVS_BASE_URL}/{path.lstrip('/')}` (Status: `{res['status']}`):\n"
            f"```\n{preview}\n```",
            parse_mode="Markdown",
        )
    except Exception as e:
        await message.answer(f"ত্রুটি: `{e}`", parse_mode="Markdown")


@router.message(Command("addrange"))
async def cmd_add_range(message: Message):
    if not is_admin(message.from_user.id):
        return
    raw = message.text.replace("/addrange", "", 1).strip()
    if "|" not in raw:
        await message.answer("ফরম্যাট: `/addrange Range Name | +8801711XXXXXX`", parse_mode="Markdown")
        return
    r_name, pattern = [x.strip() for x in raw.split("|", 1)]
    if "x" not in pattern.lower():
        await message.answer("প্যাটার্নে অন্তত একটি `X` দিন।", parse_mode="Markdown")
        return
    ranges_db[r_name] = {"pattern": pattern, "active": True}
    await message.answer(f"✅ যুক্ত হয়েছে: **{r_name}** -> `{pattern}`", parse_mode="Markdown")


@router.message(Command("pushsms"))
async def cmd_push_sms(message: Message, bot: Bot):
    if not is_admin(message.from_user.id):
        return
    raw = message.text.replace("/pushsms", "", 1).strip()
    if "|" not in raw:
        await message.answer("ফরম্যাট: `/pushsms +8801711123456 | OTP 123456`", parse_mode="Markdown")
        return
    number, sms_body = [x.strip() for x in raw.split("|", 1)]
    await route_incoming_sms(bot, number, sms_body, source="Admin/IVS")
    await message.answer(f"SMS ফরওয়ার্ড করা হয়েছে (`{number}`)।", parse_mode="Markdown")


async def route_incoming_sms(bot: Bot, number: str, sms_body: str, source: str = "IVS Gateway"):
    record = generated_numbers.get(number)
    channel_msg = (
        f"📩 **New IVS SMS Received**\n"
        f"• **Number:** `{number}`\n"
        f"• **Source:** {source}\n"
        f"• **Message:** `{sms_body}`"
    )
    await bot.send_message(chat_id=FORWARD_CHAT_ID, text=channel_msg, parse_mode="Markdown")

    if record:
        try:
            await bot.send_message(
                chat_id=record["user_id"],
                text=(
                    f"🔔 **আপনার নম্বরে নতুন SMS এসেছে!**\n"
                    f"• **Number:** `{number}`\n"
                    f"• **SMS:** `{sms_body}`"
                ),
                parse_mode="Markdown",
            )
        except Exception as e:
            logging.warning(f"User DM failed: {e}")


@router.callback_query(F.data == "admin:users")
async def admin_users_list(callback: CallbackQuery):
    if not is_admin(callback.from_user.id):
        return
    if not users_db:
        await callback.message.answer("এখনও কোনো ইউজার নেই।")
        await callback.answer()
        return

    buttons = [
        [
            InlineKeyboardButton(
                text=f"{'🚫' if u['blocked'] else '✅'} {u['name']} ({u['count']}) — {'Unblock' if u['blocked'] else 'Block'}",
                callback_data=f"toggle_block:{uid}",
            )
        ]
        for uid, u in users_db.items()
    ]
    await callback.message.answer(
        "👥 **User Management**:",
        reply_markup=InlineKeyboardMarkup(inline_keyboard=buttons),
        parse_mode="Markdown",
    )
    await callback.answer()


@router.callback_query(F.data.startswith("toggle_block:"))
async def toggle_block_user(callback: CallbackQuery):
    if not is_admin(callback.from_user.id):
        return
    uid = int(callback.data.split(":", 1)[1])
    if uid in users_db:
        users_db[uid]["blocked"] = not users_db[uid]["blocked"]
        await callback.answer("স্ট্যাটাস পরিবর্তিত হয়েছে")
        await admin_users_list(callback)


# ================= Authenticated Webhook Receiver =================
def is_valid_bearer_auth(request: web.Request) -> bool:
    auth_header = request.headers.get("Authorization", "").strip()
    if not auth_header.startswith("Bearer "):
        return False
    token = auth_header.removeprefix("Bearer ").strip()
    return token == API_SECRET


async def handle_ivs_webhook(request: web.Request):
    if not is_valid_bearer_auth(request):
        return web.json_response(
            {"ok": False, "error": "Unauthorized. Use Authorization: Bearer <token>"},
            status=401,
        )

    bot: Bot = request.app["bot"]
    data = await request.json() if request.method == "POST" else dict(request.query)
    number = str(data.get("number", "")).strip()
    sms_text = str(data.get("sms") or data.get("message") or "").strip()
    sender = str(data.get("sender", "IVS SMS")).strip()

    if not number or not sms_text:
        return web.json_response({"ok": False, "error": "number and sms required"}, status=400)

    await route_incoming_sms(bot, number, sms_text, source=sender)
    return web.json_response({"ok": True, "forwarded": True})


async def main():
    bot = Bot(token=BOT_TOKEN)
    dp = Dispatcher()
    dp.include_router(router)

    app = web.Application()
    app["bot"] = bot
    app.router.add_route("*", "/ivs-sms", handle_ivs_webhook)

    runner = web.AppRunner(app)
    await runner.setup()
    site = web.TCPSite(runner, WEBHOOK_HOST, WEBHOOK_PORT)
    await site.start()
    logging.info(f"Authenticated Webhook running on http://{WEBHOOK_HOST}:{WEBHOOK_PORT}/ivs-sms")

    await dp.start_polling(bot)


if __name__ == "__main__":
    asyncio.run(main())
