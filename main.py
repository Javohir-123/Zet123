import asyncio
import logging
import sqlite3
from aiogram import Bot, Dispatcher, F
from aiogram.types import Message, ReplyKeyboardMarkup, KeyboardButton
from aiogram.fsm.context import FSMContext
from aiogram.fsm.state import State, StatesGroup

# --- SOZLAMALAR (Siz yuborgan ma'lumotlar joylashtirildi) ---
BOT_TOKEN = "8821690561:AAHcRLiZonoc2wU5OQKym7c8MrbNgRHN-20"
ADMIN_ID = 5492502957

bot = Bot(token=BOT_TOKEN)
dp = Dispatcher()
logging.basicConfig(level=logging.INFO)

# --- MA'LUMOTLAR BAZASI (SQLite) ---
conn = sqlite3.connect("music_bot.db", check_same_thread=False)
cursor = conn.cursor()

cursor.execute("""
CREATE TABLE IF NOT EXISTS users (
    user_id INTEGER PRIMARY KEY,
    fullname TEXT,
    username TEXT,
    balance INTEGER DEFAULT 0,
    total_paid INTEGER DEFAULT 0
)
""")
conn.commit()

def db_register_user(user_id, fullname, username):
    cursor.execute("INSERT OR IGNORE INTO users (user_id, fullname, username) VALUES (?, ?, ?)", (user_id, fullname, username))
    conn.commit()

def db_get_user(user_id):
    cursor.execute("SELECT balance, total_paid, username, fullname FROM users WHERE user_id = ?", (user_id,))
    return cursor.fetchone()

def db_add_balance(user_id, amount):
    cursor.execute("UPDATE users SET balance = balance + ?, total_paid = total_paid + ? WHERE user_id = ?", (amount, amount, user_id))
    conn.commit()

def db_deduct_balance(user_id, amount):
    cursor.execute("UPDATE users SET balance = balance - ? WHERE user_id = ?", (amount, amount))
    conn.commit()

def db_get_stats():
    cursor.execute("SELECT COUNT(user_id), SUM(total_paid) FROM users")
    return cursor.fetchone()


# --- HOLATLAR (STATES) ---
class CreateSong(StatesGroup):
    waiting_for_text = State()
    waiting_for_genre = State()

class AdminActions(StatesGroup):
    waiting_for_user_id_p = State()
    waiting_for_money = State()
    waiting_for_user_id_m = State()
    waiting_for_message = State()


# --- KLAVIATURALAR ---
def get_main_menu(user_id):
    buttons = [
        [KeyboardButton(text="🎵 Qo'shiq yaratish"), KeyboardButton(text="📊 Balans")],
        [KeyboardButton(text="💳 Pul kiritish")]
    ]
    if user_id == ADMIN_ID:
        buttons.append([KeyboardButton(text="👨‍💻 Admin Menu")])
    return ReplyKeyboardMarkup(keyboard=buttons, resize_keyboard=True)

def get_genre_menu():
    buttons = [
        [KeyboardButton(text="🎤 Pop"), KeyboardButton(text="🎧 Rep")],
        [KeyboardButton(text="🔊 Bass"), KeyboardButton(text="🎼 Boshqa")]
    ]
    return ReplyKeyboardMarkup(keyboard=buttons, resize_keyboard=True)

def get_admin_menu():
    buttons = [
        [KeyboardButton(text="💰 Pul berish"), KeyboardButton(text="✉️ Xabar yuborish")],
        [KeyboardButton(text="📈 Statistika"), KeyboardButton(text="⬅️ Bosh menyu")]
    ]
    return ReplyKeyboardMarkup(keyboard=buttons, resize_keyboard=True)


# --- FOYDALANUVCHI HANDLERLARI ---

@dp.message(F.text == "/start")
async def start_cmd(message: Message):
    db_register_user(message.from_user.id, message.from_user.full_name, message.from_user.username)
    await message.answer(
        f"Xush kelibsiz, {message.from_user.full_name}!\n\n"
        "Menyu orqali qo'shiq yaratishingiz yoki balansingizni tekshirishingiz mumkin.",
        reply_markup=get_main_menu(message.from_user.id)
    )

@dp.message(F.text == "📊 Balans")
async def balance_cmd(message: Message):
    user_data = db_get_user(message.from_user.id)
    balance = user_data[0] if user_data else 0
    await message.answer(f"💰 Sizning joriy balansingiz: **{balance:,} so'm**\n*(1 ta qo'shiq yaratish = 1 000 so'm)*", parse_mode="Markdown")

@dp.message(F.text == "💳 Pul kiritish")
async def deposit_cmd(message: Message):
    await message.answer(
        "💳 **Pul kiritish tartibi:**\n\n"
        "Karta raqami: `8600 0000 0000 0000`\n"
        "Narxi: 1 ta qo'shiq yaratish = **1 000 so'm**.\n\n"
        "To'lovni amalga oshirgach, **to'lov chekini adminga yuboring**.\n"
        f"Sizning Telegram ID raqamingiz: `{message.from_user.id}` (Buni ham chek bilan adminga qo'shib yuboring).",
        parse_mode="Markdown"
    )

# --- QO'SHIQ YARATISH BOSQICHMA-BOSQICH ---
@dp.message(F.text == "🎵 Qo'shiq yaratish")
async def create_song_start(message: Message, state: FSMContext):
    user_data = db_get_user(message.from_user.id)
    balance = user_data[0] if user_data else 0
    
    if balance < 1000:
        await message.answer("⚠️ Kechirasiz, balansingizda mablag' yetarli emas. Avval pul kiriting (1 ta qo'shiq = 1 000 so'm).")
        return

    await message.answer("📝 Nima haqida qo'shiq yaratmoqchisiz? Qo'shiq matnini yoki mavzusini batafsil yozib yuboring:")
    await state.set_state(CreateSong.waiting_for_text)

@dp.message(CreateSong.waiting_for_text)
async def process_song_text(message: Message, state: FSMContext):
    await state.update_data(song_text=message.text)
    await message.answer("🎵 Qo'shiq turini tanlang:", reply_markup=get_genre_menu())
    await state.set_state(CreateSong.waiting_for_genre)

@dp.message(CreateSong.waiting_for_genre)
async def process_song_genre(message: Message, state: FSMContext):
    genre = message.text
    data = await state.get_data()
    song_text = data['song_text']
    
    # Balansdan 1000 so'm yechish
    db_deduct_balance(message.from_user.id, 1000)
    
    user_info = f"@{message.from_user.username}" if message.from_user.username else "Mavjud emas"
    
    # Adminga yuborish
    admin_msg = (
        "🎤 **Yangi qo'shiq buyurtmasi!**\n\n"
        f"👤 **Kimdan:** {message.from_user.full_name}\n"
        f"🔗 **Lichkasi:** {user_info}\n"
        f"🆔 **ID:** `{message.from_user.id}`\n"
        f"🎶 **Qo'shiq turi:** {genre}\n"
        f"📝 **Matni:** {song_text}"
    )
    
    await bot.send_message(chat_id=ADMIN_ID, text=admin_msg, parse_mode="Markdown")
    await message.answer("✅ Buyurtmangiz muvaffaqiyatli adminga yuborildi! Balansingizdan 1 000 so'm yechildi.", reply_markup=get_main_menu(message.from_user.id))
    await state.clear()


# ================= ADMIN MENU BALI =================

@dp.message(F.text == "👨‍💻 Admin Menu")
async def admin_menu_cmd(message: Message):
    if message.from_user.id != ADMIN_ID: return
    await message.answer("Admin boshqaruv paneliga xush kelibsiz:", reply_markup=get_admin_menu())

@dp.message(F.text == "⬅️ Bosh menyu")
async def back_cmd(message: Message):
    await message.answer("Bosh menyudasiz.", reply_markup=get_main_menu(message.from_user.id))

@dp.message(F.text == "📈 Statistika")
async def stats_cmd(message: Message):
    if message.from_user.id != ADMIN_ID: return
    count, total = db_get_stats()
    total = total if total else 0
    await message.answer(f"📈 **Bot Statistikasi:**\n\n👥 Jami a'zolar: {count} ta\n💰 Jami kiritilgan pul: {total:,} so'm", parse_mode="Markdown")

# 1. Pul berish bosqichlari
@dp.message(F.text == "💰 Pul berish")
async def give_money_start(message: Message, state: FSMContext):
    if message.from_user.id != ADMIN_ID: return
    await message.answer("Pul berish kerak bo'lgan foydalanuvchining **Telegram ID** raqamini kiriting:")
    await state.set_state(AdminActions.waiting_for_user_id_p)

@dp.message(AdminActions.waiting_for_user_id_p)
async def give_money_id(message: Message, state: FSMContext):
    try:
        target_id = int(message.text)
        user_data = db_get_user(target_id)
        if not user_data:
            await message.answer("❌ Bu foydalanuvchi botdan ro'yxatdan o'tmagan! ID ni qayta tekshirib yozing:")
            return
        await state.update_data(target_id=target_id)
        await message.answer(f"👤 Foydalanuvchi: {user_data[3]}\n\nSuma kiriting (masalan, 5000):")
        await state.set_state(AdminActions.waiting_for_money)
    except ValueError:
        await message.answer("ID faqat raqamlardan iborat bo'lishi kerak. Qayta kiriting:")

@dp.message(AdminActions.waiting_for_money)
async def give_money_final(message: Message, state: FSMContext):
    try:
        amount = int(message.text)
        data = await state.get_data()
        target_id = data['target_id']
        
        db_add_balance(target_id, amount)
        await message.answer(f"✅ Muvaffaqiyatli qo'shildi! ID: {target_id} balansiga {amount:,} so'm o'tkazildi.", reply_markup=get_admin_menu())
        
        try:
            await bot.send_message(chat_id=target_id, text=f"🎉 Balansingiz admin tomonidan **{amount:,} so'm**ga to'ldirildi!")
        except:
            pass
        await state.clear()
    except ValueError:
        await message.answer("Iltimos, summani faqat raqamda kiriting:")

# 2. Xabar yoki Qo'shiq yuborish bosqichlari
@dp.message(F.text == "✉️ Xabar yuborish")
async def send_msg_start(message: Message, state: FSMContext):
    if message.from_user.id != ADMIN_ID: return
    await message.answer("Xabar yubormoqchi bo'lgan foydalanuvchining **Telegram ID** raqamini kiriting:")
    await state.set_state(AdminActions.waiting_for_user_id_m)

@dp.message(AdminActions.waiting_for_user_id_m)
async def send_msg_id(message: Message, state: FSMContext):
    try:
        target_id = int(message.text)
        user_data = db_get_user(target_id)
        if not user_data:
            await message.answer("❌ Foydalanuvchi topilmadi. Qayta kiriting:")
            return
        await state.update_data(target_id=target_id)
        await message.answer("📝 Endi xabarni yuboring (Matn, rasm yoki qo'shiq/audio fayl bo'lishi mumkin):")
        await state.set_state(AdminActions.waiting_for_message)
    except ValueError:
        await message.answer("ID faqat raqam bo'lishi kerak:")

@dp.message(AdminActions.waiting_for_message)
async def send_msg_final(message: Message, state: FSMContext):
    data = await state.get_data()
    target_id = data['target_id']
    
    try:
        await message.copy_to(chat_id=target_id)
        await message.answer("✅ Xabar foydalanuvchiga muvaffaqiyatli yetkazildi!", reply_markup=get_admin_menu())
    except Exception as e:
        await message.answer(f"❌ Xabar yuborishda xatolik: {e}", reply_markup=get_admin_menu())
        
    await state.clear()


async def main():
    await dp.start_polling(bot)

if __name__ == "__main__":
    asyncio.run(main())
