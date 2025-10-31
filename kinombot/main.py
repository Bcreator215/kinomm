import os
import asyncio
from flask import Flask, request
from aiogram import Bot, Dispatcher, types
from aiogram.filters import Command
from aiogram.types import InlineKeyboardMarkup, InlineKeyboardButton
from config import TOKEN, ADMIN_ID, VERCEL_URL, WEBHOOK_PATH, CLICK_CARD
import database

# init db
database.init_db()

bot = Bot(token=TOKEN)
dp = Dispatcher()

app = Flask(__name__)

# -------------------- HELPERS --------------------
def mk_buy_kb(movie_id, price):
    kb = InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text=f"🎟 Sotib olish — {price} so'm", callback_data=f"buy:{movie_id}")],
    ])
    return kb

def mk_admin_payment_kb(payment_id):
    kb = InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="✅ Tasdiqlash", callback_data=f"pay_ok:{payment_id}"),
         InlineKeyboardButton(text="❌ Rad etish", callback_data=f"pay_no:{payment_id}")],
    ])
    return kb

# -------------------- HANDLERS --------------------
@dp.message(Command("start"))
async def cmd_start(message: types.Message):
    # add user to db
    database.add_user(message.from_user.id, message.from_user.username or "", message.from_user.full_name or "")
    kb = InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton("🎬 Kinoni topish (kod bo'yicha)", callback_data="find_movie")],
        [InlineKeyboardButton("👛 Mening hisobim", callback_data="my_balance")],
        [InlineKeyboardButton("💳 Hisobni to'ldirish", callback_data="topup")]
    ])
    await message.answer(
        f"🎥 Salom, {message.from_user.full_name or 'Foydalanuvchi'}!\nKino kodini yuboring yoki menyudan tanlang.",
        reply_markup=kb
    )

# show movies list
@dp.message(Command("movies"))
async def cmd_movies(message: types.Message):
    movies = database.list_movies()
    if not movies:
        await message.answer("🎬 Kinolar topilmadi.")
        return
    text = "🎞 Kinolar ro'yxati:\n\n"
    for m in movies:
        text += f"• {m[1]} — {m[2]} so'm (kod: {m[0]})\n"
    await message.answer(text)

# admin: stats
@dp.message(Command("stats"))
async def cmd_stats(message: types.Message):
    if message.from_user.id != ADMIN_ID:
        return
    u = database.users_count()
    m = database.movies_count()
    await message.answer(f"📊 Statistika:\n👥 Foydalanuvchilar: {u}\n🎞 Kinolar: {m}")

# admin: add movie simple flow
@dp.message(Command("addmovie"))
async def cmd_addmovie(message: types.Message):
    if message.from_user.id != ADMIN_ID:
        return
    await message.answer("🎬 Kino qo'shish — format: CODE|Title|Duration|Price|Description\nMisol: K123|Avatar|2 soat 41 daq|5000|Fantastik kino")
    # next message will be processed by general handler (simple parse)

# admin: set channel
@dp.message(Command("setchannel"))
async def cmd_setchannel(message: types.Message):
    if message.from_user.id != ADMIN_ID:
        return
    await message.answer("Majburiy kanal nomini yuboring (misol: @mychannel).")
    # next message processed below

# admin: list pending payments
@dp.message(Command("pending"))
async def cmd_pending(message: types.Message):
    if message.from_user.id != ADMIN_ID:
        return
    pending = database.list_pending_payments()
    if not pending:
        await message.answer("❌ Pending to'lovlar yo'q.")
        return
    for p in pending:
        pid, uid, amount, screenshot, created_at = p
        text = f"💰 Payment ID: {pid}\n👤 User: {uid}\n💵 Amount: {amount}\n{created_at}"
        await bot.send_photo(ADMIN_ID, screenshot, caption=text, reply_markup=mk_admin_payment_kb(pid))

# general text handler
@dp.message()
async def handle_text(message: types.Message):
    text = (message.text or "").strip()

    # ADMIN flows
    if message.from_user.id == ADMIN_ID:
        # setchannel stage
        if text.startswith("@"):
            # treat as channel set (if admin just sent channel)
            database.set_setting("channel", text)
            await message.answer(f"✅ Majburiy kanal o'rnatildi: {text}")
            return

        # addmovie format parse
        if "|" in text and text.count("|") >= 4 and text.split("|")[0].isalnum():
            code, title, duration, price, description = [part.strip() for part in text.split("|", 4)]
            try:
                price_i = int(price)
            except:
                await message.answer("❌ Narx son bo'lishi kerak (so'mda).")
                return
            database.add_movie(code.upper(), title, description, duration, price_i)
            await message.answer(f"✅ Kino qo'shildi: {title} (kod: {code.upper()})")
            return

        # admin other text
        await message.answer("Admin: buyruq qabul qilindi yoki format xato.")
        return

    # USER flows
    # 1) If user sent a movie code (we expect codes alnum like K123 or numeric)
    if text:
        code = text.upper()
        movie = database.get_movie_by_code(code)
        if movie:
            m_id, m_code, m_title, m_desc, m_duration, m_price, m_date = movie
            # show movie info with buy button
            kb = mk_buy_kb(m_id, m_price)
            await message.answer(
                f"🎬 <b>{m_title}</b>\n\n⏱ Davomiyligi: {m_duration}\n📅 Qo‘shilgan: {m_date}\n💵 Narxi: {m_price} so'm\n\n📝 Tavsif:\n{m_desc}",
                parse_mode="HTML",
                reply_markup=kb
            )
            return
        # else not found - help text
        await message.answer("❌ Bunday kodli kino topilmadi. Iltimos kodni tekshiring yoki /start bilan menyuga qayting.")

# callback query handler (buy flow, payment approvals)
@dp.callback_query(lambda c: c.data and c.data.startswith("buy:"))
async def on_buy(call: types.CallbackQuery):
    await call.answer()
    movie_id = int(call.data.split(":")[1])
    # fetch movie
    mv = None
    c = database.conn()
    cur = c.cursor()
    cur.execute("SELECT id, title, price FROM movies WHERE id=?", (movie_id,))
    mv = cur.fetchone()
    c.close()
    if not mv:
        await call.message.edit_text("❌ Kino topilmadi.")
        return
    _, title, price = mv
    user = database.get_user(call.from_user.id)
    if not user:
        await call.message.answer("❌ Foydalanuvchi topilmadi.")
        return
    balance = user[3]  # (tg_id, username, name, balance) ordering in get_user
    if balance < price:
        # ask to topup
        kb = InlineKeyboardMarkup(inline_keyboard=[
            [InlineKeyboardButton("💳 Hisobni to'ldirish", callback_data="topup")],
        ])
        await call.message.answer(f"❌ Balansingiz yetarli emas.\nKino narxi: {price} so'm\nBalans: {balance} so'm", reply_markup=kb)
        return
    # deduct and record purchase
    database.update_balance(call.from_user.id, -price)
    database.record_purchase(call.from_user.id, movie_id, price)
    await call.message.edit_text(f"✅ {title} muvaffaqiyatli sotib olindi! Faylni admin yuborishi kutilyapti.")
    # notify admin to send movie file to user
    await bot.send_message(ADMIN_ID, f"🎞 Sotib olindi: {title}\n👤 User ID: {call.from_user.id}\nAgar tayyor bo'lsa, userga yuboring (file yoki link).")

@dp.callback_query(lambda c: c.data == "topup")
async def on_topup_click(call: types.CallbackQuery):
    await call.answer()
    await call.message.answer(f"💳 Hisobni to'ldirish uchun karta: `{CLICK_CARD}`\nTo‘lov summasini so‘mda yozing va keyin skrinshot yuboring.", parse_mode="Markdown")

# handle numeric message for topup amount (user sends amount before screenshot)
@dp.message(lambda m: m.text and m.text.isdigit())
async def handle_amount_text(message: types.Message):
    # Create a pending payment record with amount and no screenshot yet (user will send screenshot)
    amount = int(message.text.strip())
    pid = database.create_payment(message.from_user.id, amount, None)
    await message.answer(f"✅ To‘lov so‘rovi yaratildi (ID: {pid}). Iltimos, to‘lov skrinshotini yuboring.")
    # inform admin (no screenshot yet)
    await bot.send_message(ADMIN_ID, f"💳 To'lov so'rovi: ID {pid}\nUser: {message.from_user.id}\nAmount: {amount} so'm\nIltimos, skrinshot kuting.")

# photo handler -> treat as screenshot for pending payment
@dp.message(content_types=types.ContentType.PHOTO)
async def handle_photo(message: types.Message):
    # find latest pending payment for user without screenshot
    pendings = database.list_pending_payments()
    # try to match by user id and status pending where screenshot is null
    payment_id = None
    for p in pendings:
        pid, uid, amount, screenshot, created_at = p
        if uid == message.from_user.id and not screenshot:
            payment_id = pid
            break
    if payment_id is None:
        # create new payment with screenshot and amount 0 (admin will ask amount)
        pid = database.create_payment(message.from_user.id, 0, message.photo[-1].file_id)
        await message.answer("✅ Skrinshot qabul qilindi. Admin tasdiqlaydi.")
        await bot.send_photo(ADMIN_ID, message.photo[-1].file_id, caption=f"Yangi to'lov (ID:{pid})\nUser: {message.from_user.id}", reply_markup=mk_admin_payment_kb(pid))
        return
    # update existing payment screenshot
    c = database.conn()
    cur = c.cursor()
    cur.execute("UPDATE payments SET screenshot=? WHERE id=?", (message.photo[-1].file_id, payment_id))
    c.commit()
    c.close()
    await message.answer("✅ Skrinshot qabul qilindi. Admin tasdiqlaydi.")
    await bot.send_photo(ADMIN_ID, message.photo[-1].file_id, caption=f"To'lovga screenshot (ID:{payment_id})\nUser: {message.from_user.id}", reply_markup=mk_admin_payment_kb(payment_id))

# admin callback for approve/reject payments
@dp.callback_query(lambda c: c.data and c.data.startswith("pay_ok:"))
async def on_pay_ok(call: types.CallbackQuery):
    await call.answer()
    pid = int(call.data.split(":")[1])
    payment = database.get_payment(pid)
    if not payment:
        await call.message.answer("Payment topilmadi.")
        return
    _, uid, amount, screenshot, status = payment
    # if amount==0 admin must have set amount manually (we keep simple flow: give +amount)
    # For simplicity we top up by payment.amount (if 0, admin must message separately)
    if amount <= 0:
        # ask admin to reply with amount? keep simple: mark as rejected and ask to set amount
        await call.message.answer("⚠ Bu to'lovda summa yo'q. Admin qo'lda /addbalance USERID SUM yozsin.")
        return
    database.set_payment_status(pid, "approved")
    database.update_balance(uid, amount)
    await bot.send_message(uid, f"✅ To'lov tasdiqlandi. Hisobingizga {amount} so'm qo'shildi.")
    await call.message.answer(f"✅ Payment ID:{pid} tasdiqlandi va {amount} so'm qo'shildi userga.")

@dp.callback_query(lambda c: c.data and c.data.startswith("pay_no:"))
async def on_pay_no(call: types.CallbackQuery):
    await call.answer()
    pid = int(call.data.split(":")[1])
    p = database.get_payment(pid)
    if not p:
        await call.message.answer("Payment topilmadi.")
        return
    database.set_payment_status(pid, "rejected")
    uid = p[1]
    await bot.send_message(uid, "❌ To'lov tasdiqlanmadi. Iltimos admin bilan bog'laning.")
    await call.message.answer(f"❌ Payment ID:{pid} rad etildi.")

# admin command to add balance manually: /addbalance <user_id> <amount>
@dp.message(Command("addbalance"))
async def cmd_addbalance(message: types.Message):
    if message.from_user.id != ADMIN_ID:
        return
    parts = (message.text or "").split()
    if len(parts) != 3:
        await message.reply("/addbalance USER_ID AMOUNT")
        return
    try:
        uid = int(parts[1]); amt = int(parts[2])
    except:
        await message.reply("Format xato. misol: /addbalance 770123456 10000")
        return
    database.update_balance(uid, amt)
    await message.reply(f"✅ {amt} so'm user {uid} ga qo'shildi.")
    await bot.send_message(uid, f"✅ Admin tomonidan sizning hisobingizga {amt} so'm qo'shildi.")

# admin command remove balance
@dp.message(Command("removebalance"))
async def cmd_removebalance(message: types.Message):
    if message.from_user.id != ADMIN_ID:
        return
    parts = (message.text or "").split()
    if len(parts) != 3:
        await message.reply("/removebalance USER_ID AMOUNT")
        return
    try:
        uid = int(parts[1]); amt = int(parts[2])
    except:
        await message.reply("Format xato. misol: /removebalance 770123456 10000")
        return
    database.update_balance(uid, -amt)
    await message.reply(f"✅ {amt} so'm user {uid} dan olib tashlandi.")
    await bot.send_message(uid, f"⚠ Admin tomonidan sizning hisobingizdan {amt} so'm olib tashlandi.")

# --------------- FLASK webhook route ----------------
@app.route(WEBHOOK_PATH, methods=["POST"])
def webhook():
    update = types.Update(**request.json)
    # schedule processing in dispatcher loop
    asyncio.get_event_loop().create_task(dp.process_update(update))
    return "OK"

# health
@app.route("/")
def index():
    return "KinoBot is running (Webhook)."

# set webhook on startup (optional local), but for Vercel we set webhook via Telegram API after deploy
async def on_startup():
    # ensure db created
    database.init_db()
    # optionally set webhook programmatically (but on Vercel you usually call Telegram API manually)
    url = f"{VERCEL_URL}{WEBHOOK_PATH}"
    await bot.set_webhook(url)
    print("Webhook set to", url)

# shutdown
async def on_shutdown():
    await bot.delete_webhook()
    await bot.session.close()

# if run locally for testing
if __name__ == "__main__":
    # set webhook when running locally (for testing)
    asyncio.run(on_startup())
    app.run(host="0.0.0.0", port=int(os.environ.get("PORT", 5000)))
