import asyncio
import json
import os
import uuid
import logging
import random
from typing import Dict, Any, Optional, List
from datetime import datetime, timedelta

from aiogram import Bot, Dispatcher, Router, F
from aiogram.types import Message, CallbackQuery, InlineKeyboardMarkup, InlineKeyboardButton
from aiogram.filters import Command, CommandStart
from aiogram.fsm.context import FSMContext
from aiogram.fsm.state import State, StatesGroup
from aiogram.fsm.storage.memory import MemoryStorage
from aiogram.enums import ParseMode
from aiogram.client.default import DefaultBotProperties

# ==================== КОНФИГУРАЦИЯ ====================
BOT_TOKEN = "8291681453:AAGhMmk5C-D-aWdVGuKsWl0wiStLIr0xIjU"  # Замените на реальный токен
BOTS_DB_FILE = "bots_data.json"  # База данных ботов (конфигурации)
USERS_DB_FILE = "users_data.json"  # База данных пользователей реферальных ботов

# ==================== НАСТРОЙКА ЛОГИРОВАНИЯ ====================
logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s - %(name)s - %(levelname)s - %(message)s"
)
logger = logging.getLogger(__name__)

# ==================== СОСТОЯНИЯ FSM ====================
class BotCreationStates(StatesGroup):
    """Состояния для создания и редактирования бота."""
    # Создание бота
    WAITING_FOR_NAME = State()
    WAITING_FOR_WELCOME = State()
    WAITING_FOR_CURRENCY = State()
    WAITING_FOR_BONUS = State()
    WAITING_FOR_INVITE_TEXT = State()
    WAITING_FOR_WITHDRAW_TEXT = State()
    WAITING_FOR_CHANNEL = State()
    
    # Редактирование
    EDIT_SELECT = State()
    EDIT_NAME = State()
    EDIT_WELCOME = State()
    EDIT_CURRENCY = State()
    EDIT_BONUS = State()
    EDIT_INVITE_TEXT = State()
    EDIT_WITHDRAW_TEXT = State()
    EDIT_CHANNEL = State()
    EDIT_ADMIN = State()
    EDIT_MIN_WITHDRAW = State()
    EDIT_PROMOCODE = State()
    EDIT_DAILY_BONUS = State()
    EDIT_REFERRAL_LEVELS = State()
    
    # Для пользователей ботов
    WITHDRAW_AMOUNT = State()

# ==================== РАБОТА С БАЗОЙ ДАННЫХ БОТОВ ====================
async def load_bots_db() -> Dict[str, Any]:
    """Загружает данные из базы ботов."""
    if not os.path.exists(BOTS_DB_FILE):
        return {"bots": {}}
    
    try:
        with open(BOTS_DB_FILE, "r", encoding="utf-8") as f:
            return json.load(f)
    except (json.JSONDecodeError, FileNotFoundError) as e:
        logger.error(f"Ошибка загрузки базы ботов: {e}")
        return {"bots": {}}

async def save_bots_db(data: Dict[str, Any]) -> None:
    """Сохраняет данные в базу ботов."""
    try:
        with open(BOTS_DB_FILE, "w", encoding="utf-8") as f:
            json.dump(data, f, indent=4, ensure_ascii=False)
    except Exception as e:
        logger.error(f"Ошибка сохранения базы ботов: {e}")

async def get_bot_config(bot_id: str) -> Optional[Dict[str, Any]]:
    """Возвращает конфигурацию конкретного бота."""
    data = await load_bots_db()
    return data.get("bots", {}).get(bot_id)

async def save_bot_config(bot_id: str, config: Dict[str, Any]) -> None:
    """Сохраняет конфигурацию конкретного бота."""
    data = await load_bots_db()
    data["bots"][bot_id] = config
    await save_bots_db(data)

async def delete_bot_config(bot_id: str) -> bool:
    """Удаляет конфигурацию бота."""
    data = await load_bots_db()
    if bot_id in data.get("bots", {}):
        del data["bots"][bot_id]
        await save_bots_db(data)
        return True
    return False

async def get_all_bots(owner_id: int = None) -> Dict[str, Dict[str, Any]]:
    """Возвращает все боты или боты конкретного владельца."""
    data = await load_bots_db()
    bots = data.get("bots", {})
    
    if owner_id:
        return {k: v for k, v in bots.items() if v.get("owner_id") == owner_id}
    return bots

# ==================== РАБОТА С БАЗОЙ ДАННЫХ ПОЛЬЗОВАТЕЛЕЙ ====================
async def load_users_db() -> Dict[str, Any]:
    """Загружает данные пользователей."""
    if not os.path.exists(USERS_DB_FILE):
        return {"users": {}}
    
    try:
        with open(USERS_DB_FILE, "r", encoding="utf-8") as f:
            return json.load(f)
    except (json.JSONDecodeError, FileNotFoundError) as e:
        logger.error(f"Ошибка загрузки базы пользователей: {e}")
        return {"users": {}}

async def save_users_db(data: Dict[str, Any]) -> None:
    """Сохраняет данные пользователей."""
    try:
        with open(USERS_DB_FILE, "w", encoding="utf-8") as f:
            json.dump(data, f, indent=4, ensure_ascii=False)
    except Exception as e:
        logger.error(f"Ошибка сохранения базы пользователей: {e}")

async def get_user_data(user_id: int, bot_id: str = None) -> Dict[str, Any]:
    """
    Возвращает данные пользователя.
    Если указан bot_id, возвращает данные для конкретного бота.
    """
    data = await load_users_db()
    user_key = str(user_id)
    
    if user_key not in data["users"]:
        data["users"][user_key] = {}
        await save_users_db(data)
    
    if bot_id:
        return data["users"][user_key].get(bot_id, {})
    return data["users"][user_key]

async def save_user_data(user_id: int, bot_id: str, user_data: Dict[str, Any]) -> None:
    """Сохраняет данные пользователя для конкретного бота."""
    data = await load_users_db()
    user_key = str(user_id)
    
    if user_key not in data["users"]:
        data["users"][user_key] = {}
    
    data["users"][user_key][bot_id] = user_data
    await save_users_db(data)

async def update_user_balance(user_id: int, bot_id: str, amount: float) -> float:
    """Обновляет баланс пользователя и возвращает новый баланс."""
    user_data = await get_user_data(user_id, bot_id)
    
    if not user_data:
        user_data = {
            "balance": 0,
            "referrals": [],
            "total_earned": 0,
            "withdrawn": 0,
            "daily_bonus_claimed": None,
            "promocodes_used": [],
            "join_date": datetime.now().isoformat()
        }
    
    user_data["balance"] = user_data.get("balance", 0) + amount
    user_data["total_earned"] = user_data.get("total_earned", 0) + amount
    
    await save_user_data(user_id, bot_id, user_data)
    return user_data["balance"]

async def add_referral(user_id: int, bot_id: str, referrer_id: int) -> bool:
    """Добавляет реферала и начисляет бонус."""
    # Проверяем, не является ли пользователь уже рефералом
    referrer_data = await get_user_data(referrer_id, bot_id)
    if not referrer_data:
        referrer_data = {
            "balance": 0,
            "referrals": [],
            "total_earned": 0,
            "withdrawn": 0,
            "daily_bonus_claimed": None,
            "promocodes_used": [],
            "join_date": datetime.now().isoformat()
        }
    
    if user_id in referrer_data.get("referrals", []):
        return False
    
    # Добавляем реферала
    referrals = referrer_data.get("referrals", [])
    referrals.append(user_id)
    referrer_data["referrals"] = referrals
    
    # Начисляем бонус
    config = await get_bot_config(bot_id)
    if not config:
        return False
    
    bonus = config.get("referral_bonus", 10)
    referrer_data["balance"] = referrer_data.get("balance", 0) + bonus
    referrer_data["total_earned"] = referrer_data.get("total_earned", 0) + bonus
    
    # Обновляем статистику бота
    stats = config.get("stats", {})
    stats["total_referrals"] = stats.get("total_referrals", 0) + 1
    config["stats"] = stats
    await save_bot_config(bot_id, config)
    
    await save_user_data(referrer_id, bot_id, referrer_data)
    
    # Сохраняем данные нового пользователя
    user_data = {
        "balance": 0,
        "referrals": [],
        "total_earned": 0,
        "withdrawn": 0,
        "daily_bonus_claimed": None,
        "promocodes_used": [],
        "join_date": datetime.now().isoformat(),
        "referrer": referrer_id
    }
    await save_user_data(user_id, bot_id, user_data)
    
    return True

async def get_referral_stats(user_id: int, bot_id: str) -> Dict[str, Any]:
    """Возвращает статистику рефералов пользователя."""
    user_data = await get_user_data(user_id, bot_id)
    referrals = user_data.get("referrals", [])
    
    # Получаем данные о рефералах
    referral_data = []
    for ref_id in referrals:
        ref_data = await get_user_data(ref_id, bot_id)
        if ref_data:
            referral_data.append({
                "user_id": ref_id,
                "join_date": ref_data.get("join_date", "Неизвестно"),
                "total_earned": ref_data.get("total_earned", 0)
            })
    
    return {
        "total": len(referrals),
        "details": referral_data
    }

# ==================== КЛАВИАТУРЫ ====================
def main_menu_keyboard() -> InlineKeyboardMarkup:
    """Главное меню."""
    buttons = [
        [InlineKeyboardButton(text="➕ Создать бота", callback_data="create_bot")],
        [InlineKeyboardButton(text="📋 Мои боты", callback_data="list_bots")],
        [InlineKeyboardButton(text="👥 Управление админами", callback_data="manage_admins")],
        [InlineKeyboardButton(text="📊 Статистика", callback_data="stats")]
    ]
    return InlineKeyboardMarkup(inline_keyboard=buttons)

def bot_actions_keyboard(bot_id: str) -> InlineKeyboardMarkup:
    """Меню действий с ботом."""
    buttons = [
        [InlineKeyboardButton(text="✏️ Редактировать", callback_data=f"edit_{bot_id}")],
        [InlineKeyboardButton(text="👥 Админы", callback_data=f"admins_{bot_id}")],
        [InlineKeyboardButton(text="🎁 Промокоды", callback_data=f"promocodes_{bot_id}")],
        [InlineKeyboardButton(text="💰 Вывод средств", callback_data=f"withdraw_{bot_id}")],
        [InlineKeyboardButton(text="📊 Статистика", callback_data=f"stats_{bot_id}")],
        [InlineKeyboardButton(text="🔗 Ссылка", callback_data=f"link_{bot_id}")],
        [InlineKeyboardButton(text="🗑 Удалить", callback_data=f"delete_{bot_id}")],
        [InlineKeyboardButton(text="◀️ Назад", callback_data="back_to_main")]
    ]
    return InlineKeyboardMarkup(inline_keyboard=buttons)

def edit_menu_keyboard(bot_id: str) -> InlineKeyboardMarkup:
    """Меню редактирования бота."""
    buttons = [
        [InlineKeyboardButton(text="📝 Название", callback_data=f"edit_name_{bot_id}")],
        [InlineKeyboardButton(text="💬 Приветствие", callback_data=f"edit_welcome_{bot_id}")],
        [InlineKeyboardButton(text="🪙 Валюта", callback_data=f"edit_currency_{bot_id}")],
        [InlineKeyboardButton(text="🎁 Бонус за реферала", callback_data=f"edit_bonus_{bot_id}")],
        [InlineKeyboardButton(text="📨 Текст приглашения", callback_data=f"edit_invite_{bot_id}")],
        [InlineKeyboardButton(text="💸 Текст вывода", callback_data=f"edit_withdraw_{bot_id}")],
        [InlineKeyboardButton(text="📢 Каналы (ОП)", callback_data=f"edit_channels_{bot_id}")],
        [InlineKeyboardButton(text="💰 Мин. сумма вывода", callback_data=f"edit_min_withdraw_{bot_id}")],
        [InlineKeyboardButton(text="🎁 Ежедневный бонус", callback_data=f"edit_daily_{bot_id}")],
        [InlineKeyboardButton(text="📊 Реферальные уровни", callback_data=f"edit_levels_{bot_id}")],
        [InlineKeyboardButton(text="◀️ Назад", callback_data=f"back_to_bot_{bot_id}")]
    ]
    return InlineKeyboardMarkup(inline_keyboard=buttons)

def admin_menu_keyboard(bot_id: str) -> InlineKeyboardMarkup:
    """Меню управления админами."""
    buttons = [
        [InlineKeyboardButton(text="➕ Добавить админа", callback_data=f"add_admin_{bot_id}")],
        [InlineKeyboardButton(text="🗑 Удалить админа", callback_data=f"remove_admin_{bot_id}")],
        [InlineKeyboardButton(text="📋 Список админов", callback_data=f"list_admins_{bot_id}")],
        [InlineKeyboardButton(text="◀️ Назад", callback_data=f"back_to_bot_{bot_id}")]
    ]
    return InlineKeyboardMarkup(inline_keyboard=buttons)

def promocode_menu_keyboard(bot_id: str) -> InlineKeyboardMarkup:
    """Меню управления промокодами."""
    buttons = [
        [InlineKeyboardButton(text="➕ Создать промокод", callback_data=f"create_promo_{bot_id}")],
        [InlineKeyboardButton(text="📋 Список промокодов", callback_data=f"list_promos_{bot_id}")],
        [InlineKeyboardButton(text="◀️ Назад", callback_data=f"back_to_bot_{bot_id}")]
    ]
    return InlineKeyboardMarkup(inline_keyboard=buttons)

def back_to_main_keyboard() -> InlineKeyboardMarkup:
    """Кнопка возврата в главное меню."""
    return InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="◀️ В главное меню", callback_data="back_to_main")]
    ])

def confirm_delete_keyboard(bot_id: str) -> InlineKeyboardMarkup:
    """Клавиатура подтверждения удаления."""
    buttons = [
        [InlineKeyboardButton(text="✅ Да, удалить", callback_data=f"confirm_delete_{bot_id}")],
        [InlineKeyboardButton(text="❌ Отмена", callback_data=f"back_to_bot_{bot_id}")]
    ]
    return InlineKeyboardMarkup(inline_keyboard=buttons)

def channel_management_keyboard(bot_id: str) -> InlineKeyboardMarkup:
    """Клавиатура управления каналами."""
    buttons = [
        [InlineKeyboardButton(text="➕ Добавить канал", callback_data=f"add_channel_{bot_id}")],
        [InlineKeyboardButton(text="🗑 Удалить канал", callback_data=f"remove_channel_{bot_id}")],
        [InlineKeyboardButton(text="📋 Список каналов", callback_data=f"list_channels_{bot_id}")],
        [InlineKeyboardButton(text="◀️ Назад", callback_data=f"edit_{bot_id}")]
    ]
    return InlineKeyboardMarkup(inline_keyboard=buttons)

# ==================== КЛАВИАТУРЫ ДЛЯ ПОЛЬЗОВАТЕЛЕЙ БОТОВ ====================
def user_main_menu(bot_id: str, bot_name: str) -> InlineKeyboardMarkup:
    """Главное меню для пользователя бота."""
    buttons = [
        [InlineKeyboardButton(text="💰 Баланс", callback_data=f"user_balance_{bot_id}")],
        [InlineKeyboardButton(text="👥 Мои рефералы", callback_data=f"user_referrals_{bot_id}")],
        [InlineKeyboardButton(text="🎁 Ежедневный бонус", callback_data=f"user_daily_{bot_id}")],
        [InlineKeyboardButton(text="🔗 Получить ссылку", callback_data=f"user_link_{bot_id}")],
        [InlineKeyboardButton(text="💸 Вывод средств", callback_data=f"user_withdraw_{bot_id}")]
    ]
    return InlineKeyboardMarkup(inline_keyboard=buttons)

# ==================== ИНИЦИАЛИЗАЦИЯ БОТА ====================
bot = Bot(
    token=BOT_TOKEN,
    default=DefaultBotProperties(parse_mode=ParseMode.HTML)
)
storage = MemoryStorage()
dp = Dispatcher(storage=storage)
router = Router()

# ==================== ОБРАБОТЧИКИ ДЛЯ АДМИНОВ КОНСТРУКТОРА ====================
@router.message(CommandStart())
async def cmd_start(message: Message, state: FSMContext):
    """Обработчик команды /start."""
    # Проверяем, не перешел ли пользователь по реферальной ссылке
    args = message.text.split()
    if len(args) > 1:
        ref_data = args[1]
        if ref_data.startswith("ref_"):
            bot_id = ref_data[4:]
            await handle_referral_start(message, bot_id)
            return
    
    await state.clear()
    await message.answer(
        "🤖 <b>Добро пожаловать в конструктор реферальных ботов!</b>\n\n"
        "Здесь вы можете создавать своих реферальных ботов "
        "с полной кастомизацией и управлением.\n\n"
        "Выберите действие:",
        reply_markup=main_menu_keyboard()
    )

async def handle_referral_start(message: Message, bot_id: str):
    """Обработка перехода по реферальной ссылке."""
    config = await get_bot_config(bot_id)
    if not config:
        await message.answer("❌ Бот не найден")
        return
    
    user_id = message.from_user.id
    
    # Проверяем, не является ли пользователь владельцем
    if config.get("owner_id") == user_id:
        await message.answer("👋 Добро пожаловать в вашего бота!")
        return
    
    # Проверяем, не зарегистрирован ли уже пользователь
    user_data = await get_user_data(user_id, bot_id)
    if not user_data:
        # Начисляем бонус рефереру
        referrer_id = int(bot_id.split("_")[-1])  # В реальном боте нужно хранить реферера в ссылке
        # Для простоты используем первый реферал
        # В реальном проекте нужно передавать ID реферера в ссылке
        
        # Проверяем обязательные каналы
        channels = config.get("channels", [])
        if channels:
            # Здесь должна быть проверка подписки на каналы
            # Для демонстрации пропускаем
            pass
    
    await message.answer(
        f"👋 <b>Добро пожаловать в {config.get('name')}!</b>\n\n"
        f"{config.get('welcome_text', 'Приветствуем вас!')}\n\n"
        f"💰 Ваш баланс: 0 {config.get('currency', 'COIN')}\n"
        "Используйте меню для навигации:",
        reply_markup=user_main_menu(bot_id, config.get('name'))
    )

# ==================== СОЗДАНИЕ БОТА ====================
@router.callback_query(F.data == "create_bot")
async def create_bot_start(callback: CallbackQuery, state: FSMContext):
    """Начало создания нового бота."""
    await callback.answer()
    await callback.message.edit_text(
        "🏗 <b>Создание нового реферального бота</b>\n\n"
        "Введите <b>название</b> для вашего бота:",
        reply_markup=back_to_main_keyboard()
    )
    await state.set_state(BotCreationStates.WAITING_FOR_NAME)

@router.message(BotCreationStates.WAITING_FOR_NAME)
async def process_bot_name(message: Message, state: FSMContext):
    """Обработка ввода названия бота."""
    if len(message.text) > 50:
        await message.answer("⚠️ Название не может быть длиннее 50 символов. Попробуйте снова:")
        return
    
    await state.update_data(bot_name=message.text.strip())
    await message.answer(
        f"✅ Отлично! Бот будет называться <b>{message.text.strip()}</b>\n\n"
        "Теперь введите <b>приветственное сообщение</b>:"
    )
    await state.set_state(BotCreationStates.WAITING_FOR_WELCOME)

@router.message(BotCreationStates.WAITING_FOR_WELCOME)
async def process_welcome_text(message: Message, state: FSMContext):
    """Обработка ввода приветствия."""
    await state.update_data(welcome_text=message.text)
    await message.answer(
        "💬 Приветствие сохранено!\n\n"
        "Введите <b>название валюты</b> (например: MON, COIN, RUB):"
    )
    await state.set_state(BotCreationStates.WAITING_FOR_CURRENCY)

@router.message(BotCreationStates.WAITING_FOR_CURRENCY)
async def process_currency(message: Message, state: FSMContext):
    """Обработка ввода валюты."""
    await state.update_data(currency=message.text.strip().upper())
    await message.answer(
        f"🪙 Валюта: <b>{message.text.strip().upper()}</b>\n\n"
        "Теперь укажите <b>размер бонуса за реферала</b> (число):"
    )
    await state.set_state(BotCreationStates.WAITING_FOR_BONUS)

@router.message(BotCreationStates.WAITING_FOR_BONUS)
async def process_bonus(message: Message, state: FSMContext):
    """Обработка ввода бонуса."""
    try:
        bonus = float(message.text)
        if bonus < 0:
            await message.answer("⚠️ Бонус не может быть отрицательным.")
            return
    except ValueError:
        await message.answer("⚠️ Пожалуйста, введите число.")
        return
    
    await state.update_data(referral_bonus=bonus)
    await message.answer(
        f"✅ Бонус установлен: <b>{bonus}</b>\n\n"
        "Введите <b>текст приглашения</b>:"
    )
    await state.set_state(BotCreationStates.WAITING_FOR_INVITE_TEXT)

@router.message(BotCreationStates.WAITING_FOR_INVITE_TEXT)
async def process_invite_text(message: Message, state: FSMContext):
    """Обработка ввода текста приглашения."""
    await state.update_data(invite_text=message.text)
    await message.answer(
        "📨 Текст приглашения сохранен!\n\n"
        "Введите <b>текст при выводе средств</b>:"
    )
    await state.set_state(BotCreationStates.WAITING_FOR_WITHDRAW_TEXT)

@router.message(BotCreationStates.WAITING_FOR_WITHDRAW_TEXT)
async def process_withdraw_text(message: Message, state: FSMContext):
    """Обработка ввода текста вывода."""
    await state.update_data(withdraw_text=message.text)
    await message.answer(
        "💸 Текст вывода сохранен!\n\n"
        "Теперь добавьте <b>обязательные каналы</b> (ОП каналы)\n"
        "Введите username канала (например: @my_channel) или нажмите 'Пропустить':",
        reply_markup=InlineKeyboardMarkup(inline_keyboard=[
            [InlineKeyboardButton(text="⏭ Пропустить", callback_data="skip_channels")]
        ])
    )
    await state.set_state(BotCreationStates.WAITING_FOR_CHANNEL)

@router.callback_query(F.data == "skip_channels")
async def skip_channels(callback: CallbackQuery, state: FSMContext):
    """Пропуск добавления каналов."""
    await callback.answer()
    await state.update_data(channels=[])
    await finish_bot_creation(callback.message, state)

@router.message(BotCreationStates.WAITING_FOR_CHANNEL)
async def process_channel(message: Message, state: FSMContext):
    """Обработка ввода канала."""
    channel = message.text.strip()
    if not channel.startswith('@'):
        channel = '@' + channel
    
    data = await state.get_data()
    channels = data.get("channels", [])
    if channel not in channels:
        channels.append(channel)
        await state.update_data(channels=channels)
        
        await message.answer(
            f"✅ Канал <b>{channel}</b> добавлен!\n\n"
            "Добавить еще канал? (введите username) или нажмите 'Готово':",
            reply_markup=InlineKeyboardMarkup(inline_keyboard=[
                [InlineKeyboardButton(text="✅ Готово", callback_data="skip_channels")]
            ])
        )
    else:
        await message.answer("⚠️ Этот канал уже добавлен. Введите другой:")

async def finish_bot_creation(message: Message, state: FSMContext):
    """Завершение создания бота."""
    data = await state.get_data()
    
    bot_id = str(uuid.uuid4())[:8]
    user_id = message.from_user.id
    
    config = {
        "id": bot_id,
        "owner_id": user_id,
        "name": data.get("bot_name"),
        "welcome_text": data.get("welcome_text"),
        "currency": data.get("currency", "COIN"),
        "referral_bonus": data.get("referral_bonus", 10),
        "invite_text": data.get("invite_text", "Присоединяйся по ссылке!"),
        "withdraw_text": data.get("withdraw_text", "Для вывода средств обратитесь к администратору"),
        "channels": data.get("channels", []),
        "admins": [],
        "min_withdraw": 10,
        "daily_bonus": {
            "enabled": False,
            "amount": 0,
            "last_claim": {}
        },
        "promocodes": [],
        "referral_levels": {
            "level_1": 10,
            "level_2": 5,
            "level_3": 2
        },
        "created_at": datetime.now().isoformat(),
        "stats": {
            "total_users": 0,
            "total_referrals": 0,
            "active_users": 0,
            "total_withdraw": 0
        }
    }
    
    await save_bot_config(bot_id, config)
    await state.clear()
    
    bot_link = f"https://t.me/{bot.username}?start=ref_{bot_id}"
    
    await message.answer(
        f"✅ <b>Бот успешно создан!</b>\n\n"
        f"📌 <b>ID:</b> <code>{bot_id}</code>\n"
        f"📌 <b>Название:</b> {config['name']}\n"
        f"🪙 <b>Валюта:</b> {config['currency']}\n"
        f"🎁 <b>Бонус:</b> {config['referral_bonus']}\n"
        f"🔗 <b>Ссылка:</b>\n<code>{bot_link}</code>\n\n"
        "Теперь вы можете управлять ботом через главное меню.",
        reply_markup=main_menu_keyboard()
    )

# ==================== СПИСОК БОТОВ ====================
@router.callback_query(F.data == "list_bots")
async def list_bots(callback: CallbackQuery):
    """Показывает список созданных ботов."""
    await callback.answer()
    bots = await get_all_bots(callback.from_user.id)
    
    if not bots:
        await callback.message.edit_text(
            "📭 <b>У вас пока нет созданных ботов</b>\n\n"
            "Нажмите 'Создать бота' чтобы начать!",
            reply_markup=main_menu_keyboard()
        )
        return
    
    text = "📋 <b>Ваши боты:</b>\n\n"
    for bot_id, config in bots.items():
        text += f"🤖 <b>{config.get('name', 'Без имени')}</b>\n"
        text += f"   ID: <code>{bot_id}</code>\n"
        text += f"   Валюта: {config.get('currency', 'COIN')}\n"
        text += f"   Пользователей: {config.get('stats', {}).get('total_users', 0)}\n"
        text += "   ─────────────\n"
    
    buttons = []
    for bot_id, config in bots.items():
        buttons.append([InlineKeyboardButton(
            text=f"🤖 {config.get('name', 'Без имени')}",
            callback_data=f"manage_{bot_id}"
        )])
    buttons.append([InlineKeyboardButton(text="◀️ Назад", callback_data="back_to_main")])
    
    await callback.message.edit_text(
        text,
        reply_markup=InlineKeyboardMarkup(inline_keyboard=buttons)
    )

# ==================== УПРАВЛЕНИЕ БОТОМ ====================
@router.callback_query(F.data.startswith("manage_"))
async def manage_bot(callback: CallbackQuery):
    """Открывает меню управления ботом."""
    bot_id = callback.data.split("_")[1]
    config = await get_bot_config(bot_id)
    
    if not config:
        await callback.answer("❌ Бот не найден")
        return
    
    # Проверяем, является ли пользователь владельцем или админом
    if config.get("owner_id") != callback.from_user.id and callback.from_user.id not in config.get("admins", []):
        await callback.answer("❌ У вас нет прав для управления этим ботом")
        return
    
    await callback.answer()
    await callback.message.edit_text(
        f"🤖 <b>Управление ботом: {config.get('name')}</b>\n\n"
        f"📌 ID: <code>{bot_id}</code>\n"
        f"🪙 Валюта: {config.get('currency', 'COIN')}\n"
        f"🎁 Бонус: {config.get('referral_bonus', 0)}\n"
        f"👥 Пользователей: {config.get('stats', {}).get('total_users', 0)}\n"
        f"🔄 Рефералов: {config.get('stats', {}).get('total_referrals', 0)}\n"
        f"👑 Админов: {len(config.get('admins', []))}\n"
        f"📅 Создан: {config.get('created_at', 'Неизвестно')[:10]}\n\n"
        "Выберите действие:",
        reply_markup=bot_actions_keyboard(bot_id)
    )

# ==================== РЕДАКТИРОВАНИЕ ====================
@router.callback_query(F.data.startswith("edit_"))
async def edit_bot_menu(callback: CallbackQuery):
    """Открывает меню редактирования бота."""
    bot_id = callback.data.split("_")[1]
    config = await get_bot_config(bot_id)
    
    if not config:
        await callback.answer("❌ Бот не найден")
        return
    
    await callback.answer()
    await callback.message.edit_text(
        f"✏️ <b>Редактирование бота: {config.get('name')}</b>\n\n"
        "Выберите что хотите изменить:",
        reply_markup=edit_menu_keyboard(bot_id)
    )

@router.callback_query(F.data.startswith("edit_name_"))
async def edit_name(callback: CallbackQuery, state: FSMContext):
    """Начало редактирования названия."""
    bot_id = callback.data.split("_")[2]
    await callback.answer()
    await state.update_data(editing_bot_id=bot_id)
    await callback.message.edit_text(
        "✏️ <b>Изменение названия</b>\n\n"
        "Введите новое название:",
        reply_markup=InlineKeyboardMarkup(inline_keyboard=[
            [InlineKeyboardButton(text="◀️ Отмена", callback_data=f"cancel_edit_{bot_id}")]
        ])
    )
    await state.set_state(BotCreationStates.EDIT_NAME)

@router.message(BotCreationStates.EDIT_NAME)
async def process_edit_name(message: Message, state: FSMContext):
    """Обработка изменения названия."""
    data = await state.get_data()
    bot_id = data.get("editing_bot_id")
    config = await get_bot_config(bot_id)
    
    if not config:
        await message.answer("❌ Бот не найден")
        await state.clear()
        return
    
    config["name"] = message.text.strip()
    await save_bot_config(bot_id, config)
    await state.clear()
    
    await message.answer(
        f"✅ Название изменено на: <b>{message.text.strip()}</b>",
        reply_markup=main_menu_keyboard()
    )

@router.callback_query(F.data.startswith("edit_currency_"))
async def edit_currency(callback: CallbackQuery, state: FSMContext):
    """Начало редактирования валюты."""
    bot_id = callback.data.split("_")[2]
    await callback.answer()
    await state.update_data(editing_bot_id=bot_id)
    await callback.message.edit_text(
        "✏️ <b>Изменение валюты</b>\n\n"
        "Введите новое название валюты:",
        reply_markup=InlineKeyboardMarkup(inline_keyboard=[
            [InlineKeyboardButton(text="◀️ Отмена", callback_data=f"cancel_edit_{bot_id}")]
        ])
    )
    await state.set_state(BotCreationStates.EDIT_CURRENCY)

@router.message(BotCreationStates.EDIT_CURRENCY)
async def process_edit_currency(message: Message, state: FSMContext):
    """Обработка изменения валюты."""
    data = await state.get_data()
    bot_id = data.get("editing_bot_id")
    config = await get_bot_config(bot_id)
    
    if not config:
        await message.answer("❌ Бот не найден")
        await state.clear()
        return
    
    config["currency"] = message.text.strip().upper()
    await save_bot_config(bot_id, config)
    await state.clear()
    
    await message.answer(
        f"✅ Валюта изменена на: <b>{message.text.strip().upper()}</b>",
        reply_markup=main_menu_keyboard()
    )

@router.callback_query(F.data.startswith("edit_welcome_"))
async def edit_welcome(callback: CallbackQuery, state: FSMContext):
    """Начало редактирования приветствия."""
    bot_id = callback.data.split("_")[2]
    await callback.answer()
    await state.update_data(editing_bot_id=bot_id)
    await callback.message.edit_text(
        "✏️ <b>Изменение приветствия</b>\n\n"
        "Введите новое приветственное сообщение:",
        reply_markup=InlineKeyboardMarkup(inline_keyboard=[
            [InlineKeyboardButton(text="◀️ Отмена", callback_data=f"cancel_edit_{bot_id}")]
        ])
    )
    await state.set_state(BotCreationStates.EDIT_WELCOME)

@router.message(BotCreationStates.EDIT_WELCOME)
async def process_edit_welcome(message: Message, state: FSMContext):
    """Обработка изменения приветствия."""
    data = await state.get_data()
    bot_id = data.get("editing_bot_id")
    config = await get_bot_config(bot_id)
    
    if not config:
        await message.answer("❌ Бот не найден")
        await state.clear()
        return
    
    config["welcome_text"] = message.text
    await save_bot_config(bot_id, config)
    await state.clear()
    
    await message.answer("✅ Приветствие обновлено!", reply_markup=main_menu_keyboard())

@router.callback_query(F.data.startswith("edit_bonus_"))
async def edit_bonus(callback: CallbackQuery, state: FSMContext):
    """Начало редактирования бонуса."""
    bot_id = callback.data.split("_")[2]
    await callback.answer()
    await state.update_data(editing_bot_id=bot_id)
    await callback.message.edit_text(
        "✏️ <b>Изменение бонуса за реферала</b>\n\n"
        "Введите новый размер бонуса (число):",
        reply_markup=InlineKeyboardMarkup(inline_keyboard=[
            [InlineKeyboardButton(text="◀️ Отмена", callback_data=f"cancel_edit_{bot_id}")]
        ])
    )
    await state.set_state(BotCreationStates.EDIT_BONUS)

@router.message(BotCreationStates.EDIT_BONUS)
async def process_edit_bonus(message: Message, state: FSMContext):
    """Обработка изменения бонуса."""
    try:
        bonus = float(message.text)
        if bonus < 0:
            await message.answer("⚠️ Бонус не может быть отрицательным.")
            return
    except ValueError:
        await message.answer("⚠️ Введите число.")
        return
    
    data = await state.get_data()
    bot_id = data.get("editing_bot_id")
    config = await get_bot_config(bot_id)
    
    if not config:
        await message.answer("❌ Бот не найден")
        await state.clear()
        return
    
    config["referral_bonus"] = bonus
    await save_bot_config(bot_id, config)
    await state.clear()
    
    await message.answer(
        f"✅ Бонус изменен на: <b>{bonus}</b>",
        reply_markup=main_menu_keyboard()
    )

@router.callback_query(F.data.startswith("edit_invite_"))
async def edit_invite(callback: CallbackQuery, state: FSMContext):
    """Начало редактирования текста приглашения."""
    bot_id = callback.data.split("_")[2]
    await callback.answer()
    await state.update_data(editing_bot_id=bot_id)
    await callback.message.edit_text(
        "✏️ <b>Изменение текста приглашения</b>\n\n"
        "Введите новый текст:",
        reply_markup=InlineKeyboardMarkup(inline_keyboard=[
            [InlineKeyboardButton(text="◀️ Отмена", callback_data=f"cancel_edit_{bot_id}")]
        ])
    )
    await state.set_state(BotCreationStates.EDIT_INVITE_TEXT)

@router.message(BotCreationStates.EDIT_INVITE_TEXT)
async def process_edit_invite(message: Message, state: FSMContext):
    """Обработка изменения текста приглашения."""
    data = await state.get_data()
    bot_id = data.get("editing_bot_id")
    config = await get_bot_config(bot_id)
    
    if not config:
        await message.answer("❌ Бот не найден")
        await state.clear()
        return
    
    config["invite_text"] = message.text
    await save_bot_config(bot_id, config)
    await state.clear()
    
    await message.answer("✅ Текст приглашения обновлен!", reply_markup=main_menu_keyboard())

@router.callback_query(F.data.startswith("edit_withdraw_"))
async def edit_withdraw(callback: CallbackQuery, state: FSMContext):
    """Начало редактирования текста вывода."""
    bot_id = callback.data.split("_")[2]
    await callback.answer()
    await state.update_data(editing_bot_id=bot_id)
    await callback.message.edit_text(
        "✏️ <b>Изменение текста вывода</b>\n\n"
        "Введите новый текст:",
        reply_markup=InlineKeyboardMarkup(inline_keyboard=[
            [InlineKeyboardButton(text="◀️ Отмена", callback_data=f"cancel_edit_{bot_id}")]
        ])
    )
    await state.set_state(BotCreationStates.EDIT_WITHDRAW_TEXT)

@router.message(BotCreationStates.EDIT_WITHDRAW_TEXT)
async def process_edit_withdraw(message: Message, state: FSMContext):
    """Обработка изменения текста вывода."""
    data = await state.get_data()
    bot_id = data.get("editing_bot_id")
    config = await get_bot_config(bot_id)
    
    if not config:
        await message.answer("❌ Бот не найден")
        await state.clear()
        return
    
    config["withdraw_text"] = message.text
    await save_bot_config(bot_id, config)
    await state.clear()
    
    await message.answer("✅ Текст вывода обновлен!", reply_markup=main_menu_keyboard())

@router.callback_query(F.data.startswith("edit_min_withdraw_"))
async def edit_min_withdraw(callback: CallbackQuery, state: FSMContext):
    """Начало редактирования минимальной суммы вывода."""
    bot_id = callback.data.split("_")[3]
    await callback.answer()
    await state.update_data(editing_bot_id=bot_id)
    await callback.message.edit_text(
        "✏️ <b>Изменение минимальной суммы вывода</b>\n\n"
        "Введите новую минимальную сумму (число):",
        reply_markup=InlineKeyboardMarkup(inline_keyboard=[
            [InlineKeyboardButton(text="◀️ Отмена", callback_data=f"cancel_edit_{bot_id}")]
        ])
    )
    await state.set_state(BotCreationStates.EDIT_MIN_WITHDRAW)

@router.message(BotCreationStates.EDIT_MIN_WITHDRAW)
async def process_edit_min_withdraw(message: Message, state: FSMContext):
    """Обработка изменения минимальной суммы вывода."""
    try:
        min_withdraw = float(message.text)
        if min_withdraw < 0:
            await message.answer("⚠️ Сумма не может быть отрицательной.")
            return
    except ValueError:
        await message.answer("⚠️ Введите число.")
        return
    
    data = await state.get_data()
    bot_id = data.get("editing_bot_id")
    config = await get_bot_config(bot_id)
    
    if not config:
        await message.answer("❌ Бот не найден")
        await state.clear()
        return
    
    config["min_withdraw"] = min_withdraw
    await save_bot_config(bot_id, config)
    await state.clear()
    
    await message.answer(
        f"✅ Минимальная сумма вывода: <b>{min_withdraw} {config.get('currency', 'COIN')}</b>",
        reply_markup=main_menu_keyboard()
    )

# ==================== УПРАВЛЕНИЕ КАНАЛАМИ ====================
@router.callback_query(F.data.startswith("edit_channels_"))
async def manage_channels(callback: CallbackQuery):
    """Открывает меню управления каналами."""
    bot_id = callback.data.split("_")[2]
    config = await get_bot_config(bot_id)
    
    if not config:
        await callback.answer("❌ Бот не найден")
        return
    
    await callback.answer()
    channels_text = "\n".join([f"• {ch}" for ch in config.get("channels", [])]) or "Нет каналов"
    
    await callback.message.edit_text(
        f"📢 <b>Управление обязательными каналами</b>\n\n"
        f"Текущие каналы:\n{channels_text}\n\n"
        "Выберите действие:",
        reply_markup=channel_management_keyboard(bot_id)
    )

@router.callback_query(F.data.startswith("add_channel_"))
async def add_channel(callback: CallbackQuery, state: FSMContext):
    """Начало добавления канала."""
    bot_id = callback.data.split("_")[2]
    await callback.answer()
    await state.update_data(editing_bot_id=bot_id)
    await callback.message.edit_text(
        "📢 <b>Добавление канала</b>\n\n"
        "Введите username канала (например: @my_channel):",
        reply_markup=InlineKeyboardMarkup(inline_keyboard=[
            [InlineKeyboardButton(text="◀️ Отмена", callback_data=f"cancel_edit_{bot_id}")]
        ])
    )
    await state.set_state(BotCreationStates.EDIT_CHANNEL)

@router.message(BotCreationStates.EDIT_CHANNEL)
async def process_add_channel(message: Message, state: FSMContext):
    """Обработка добавления канала."""
    channel = message.text.strip()
    if not channel.startswith('@'):
        channel = '@' + channel
    
    data = await state.get_data()
    bot_id = data.get("editing_bot_id")
    config = await get_bot_config(bot_id)
    
    if not config:
        await message.answer("❌ Бот не найден")
        await state.clear()
        return
    
    channels = config.get("channels", [])
    if channel not in channels:
        channels.append(channel)
        config["channels"] = channels
        await save_bot_config(bot_id, config)
        await state.clear()
        
        await message.answer(
            f"✅ Канал <b>{channel}</b> добавлен!",
            reply_markup=main_menu_keyboard()
        )
    else:
        await message.answer("⚠️ Этот канал уже добавлен.")

@router.callback_query(F.data.startswith("remove_channel_"))
async def remove_channel(callback: CallbackQuery):
    """Удаление канала."""
    bot_id = callback.data.split("_")[2]
    config = await get_bot_config(bot_id)
    
    if not config:
        await callback.answer("❌ Бот не найден")
        return
    
    channels = config.get("channels", [])
    if not channels:
        await callback.answer("❌ Нет каналов для удаления")
        return
    
    buttons = []
    for ch in channels:
        buttons.append([InlineKeyboardButton(
            text=f"🗑 {ch}",
            callback_data=f"del_channel_{bot_id}_{ch}"
        )])
    buttons.append([InlineKeyboardButton(
        text="◀️ Назад",
        callback_data=f"edit_channels_{bot_id}"
    )])
    
    await callback.answer()
    await callback.message.edit_text(
        "Выберите канал для удаления:",
        reply_markup=InlineKeyboardMarkup(inline_keyboard=buttons)
    )

@router.callback_query(F.data.startswith("del_channel_"))
async def confirm_delete_channel(callback: CallbackQuery):
    """Подтверждение удаления канала."""
    parts = callback.data.split("_")
    bot_id = parts[2]
    channel = "_".join(parts[3:])
    
    config = await get_bot_config(bot_id)
    if not config:
        await callback.answer("❌ Бот не найден")
        return
    
    channels = config.get("channels", [])
    if channel in channels:
        channels.remove(channel)
        config["channels"] = channels
        await save_bot_config(bot_id, config)
        await callback.answer(f"✅ Канал {channel} удален")
    
    await manage_channels(callback)

@router.callback_query(F.data.startswith("list_channels_"))
async def list_channels(callback: CallbackQuery):
    """Показывает список каналов."""
    bot_id = callback.data.split("_")[2]
    config = await get_bot_config(bot_id)
    
    if not config:
        await callback.answer("❌ Бот не найден")
        return
    
    channels = config.get("channels", [])
    text = "📢 <b>Обязательные каналы:</b>\n\n"
    if channels:
        for ch in channels:
            text += f"• {ch}\n"
    else:
        text += "Нет обязательных каналов"
    
    await callback.answer()
    await callback.message.edit_text(
        text,
        reply_markup=InlineKeyboardMarkup(inline_keyboard=[
            [InlineKeyboardButton(text="◀️ Назад", callback_data=f"edit_channels_{bot_id}")]
        ])
    )

# ==================== УПРАВЛЕНИЕ АДМИНАМИ ====================
@router.callback_query(F.data.startswith("admins_"))
async def manage_admins(callback: CallbackQuery):
    """Открывает меню управления админами."""
    bot_id = callback.data.split("_")[1]
    config = await get_bot_config(bot_id)
    
    if not config:
        await callback.answer("❌ Бот не найден")
        return
    
    # Только владелец может управлять админами
    if config.get("owner_id") != callback.from_user.id:
        await callback.answer("❌ Только владелец может управлять админами")
        return
    
    await callback.answer()
    admins_text = "\n".join([f"• {admin}" for admin in config.get("admins", [])]) or "Нет админов"
    
    await callback.message.edit_text(
        f"👥 <b>Управление админами</b>\n\n"
        f"Текущие админы:\n{admins_text}\n\n"
        "Выберите действие:",
        reply_markup=admin_menu_keyboard(bot_id)
    )

@router.callback_query(F.data.startswith("add_admin_"))
async def add_admin(callback: CallbackQuery, state: FSMContext):
    """Начало добавления админа."""
    bot_id = callback.data.split("_")[2]
    await callback.answer()
    await state.update_data(editing_bot_id=bot_id)
    await callback.message.edit_text(
        "👥 <b>Добавление админа</b>\n\n"
        "Введите ID пользователя, которого хотите сделать админом:",
        reply_markup=InlineKeyboardMarkup(inline_keyboard=[
            [InlineKeyboardButton(text="◀️ Отмена", callback_data=f"cancel_edit_{bot_id}")]
        ])
    )
    await state.set_state(BotCreationStates.EDIT_ADMIN)

@router.message(BotCreationStates.EDIT_ADMIN)
async def process_add_admin(message: Message, state: FSMContext):
    """Обработка добавления админа."""
    try:
        admin_id = int(message.text.strip())
    except ValueError:
        await message.answer("⚠️ Введите корректный ID пользователя (число)")
        return
    
    data = await state.get_data()
    bot_id = data.get("editing_bot_id")
    config = await get_bot_config(bot_id)
    
    if not config:
        await message.answer("❌ Бот не найден")
        await state.clear()
        return
    
    if admin_id == config.get("owner_id"):
        await message.answer("⚠️ Владелец уже является админом")
        return
    
    admins = config.get("admins", [])
    if admin_id in admins:
        await message.answer("⚠️ Этот пользователь уже является админом")
        return
    
    admins.append(admin_id)
    config["admins"] = admins
    await save_bot_config(bot_id, config)
    await state.clear()
    
    await message.answer(
        f"✅ Пользователь <b>{admin_id}</b> добавлен в админы!",
        reply_markup=main_menu_keyboard()
    )

@router.callback_query(F.data.startswith("remove_admin_"))
async def remove_admin(callback: CallbackQuery):
    """Удаление админа."""
    bot_id = callback.data.split("_")[2]
    config = await get_bot_config(bot_id)
    
    if not config:
        await callback.answer("❌ Бот не найден")
        return
    
    admins = config.get("admins", [])
    if not admins:
        await callback.answer("❌ Нет админов для удаления")
        return
    
    buttons = []
    for admin_id in admins:
        buttons.append([InlineKeyboardButton(
            text=f"🗑 {admin_id}",
            callback_data=f"del_admin_{bot_id}_{admin_id}"
        )])
    buttons.append([InlineKeyboardButton(
        text="◀️ Назад",
        callback_data=f"admins_{bot_id}"
    )])
    
    await callback.answer()
    await callback.message.edit_text(
        "Выберите админа для удаления:",
        reply_markup=InlineKeyboardMarkup(inline_keyboard=buttons)
    )

@router.callback_query(F.data.startswith("del_admin_"))
async def confirm_delete_admin(callback: CallbackQuery):
    """Подтверждение удаления админа."""
    parts = callback.data.split("_")
    bot_id = parts[2]
    admin_id = int(parts[3])
    
    config = await get_bot_config(bot_id)
    if not config:
        await callback.answer("❌ Бот не найден")
        return
    
    admins = config.get("admins", [])
    if admin_id in admins:
        admins.remove(admin_id)
        config["admins"] = admins
        await save_bot_config(bot_id, config)
        await callback.answer(f"✅ Админ {admin_id} удален")
    
    await manage_admins(callback)

@router.callback_query(F.data.startswith("list_admins_"))
async def list_admins(callback: CallbackQuery):
    """Показывает список админов."""
    bot_id = callback.data.split("_")[2]
    config = await get_bot_config(bot_id)
    
    if not config:
        await callback.answer("❌ Бот не найден")
        return
    
    admins = config.get("admins", [])
    text = "👥 <b>Список админов:</b>\n\n"
    if admins:
        for admin_id in admins:
            text += f"• {admin_id}\n"
    else:
        text += "Нет админов"
    
    await callback.answer()
    await callback.message.edit_text(
        text,
        reply_markup=InlineKeyboardMarkup(inline_keyboard=[
            [InlineKeyboardButton(text="◀️ Назад", callback_data=f"admins_{bot_id}")]
        ])
    )

# ==================== УПРАВЛЕНИЕ ПРОМОКОДАМИ ====================
@router.callback_query(F.data.startswith("promocodes_"))
async def manage_promocodes(callback: CallbackQuery):
    """Открывает меню управления промокодами."""
    bot_id = callback.data.split("_")[1]
    config = await get_bot_config(bot_id)
    
    if not config:
        await callback.answer("❌ Бот не найден")
        return
    
    await callback.answer()
    promocodes = config.get("promocodes", [])
    text = "🎁 <b>Промокоды:</b>\n\n"
    if promocodes:
        for promo in promocodes:
            text += f"• <b>{promo.get('code')}</b>: {promo.get('bonus')} {config.get('currency', 'COIN')}\n"
    else:
        text += "Нет промокодов"
    
    await callback.message.edit_text(
        text,
        reply_markup=promocode_menu_keyboard(bot_id)
    )

@router.callback_query(F.data.startswith("create_promo_"))
async def create_promo(callback: CallbackQuery, state: FSMContext):
    """Начало создания промокода."""
    bot_id = callback.data.split("_")[2]
    await callback.answer()
    await state.update_data(editing_bot_id=bot_id)
    await callback.message.edit_text(
        "🎁 <b>Создание промокода</b>\n\n"
        "Введите название промокода:",
        reply_markup=InlineKeyboardMarkup(inline_keyboard=[
            [InlineKeyboardButton(text="◀️ Отмена", callback_data=f"cancel_edit_{bot_id}")]
        ])
    )
    await state.set_state(BotCreationStates.EDIT_PROMOCODE)

@router.message(BotCreationStates.EDIT_PROMOCODE)
async def process_create_promo(message: Message, state: FSMContext):
    """Обработка создания промокода."""
    data = await state.get_data()
    bot_id = data.get("editing_bot_id")
    config = await get_bot_config(bot_id)
    
    if not config:
        await message.answer("❌ Бот не найден")
        await state.clear()
        return
    
    promo_code = message.text.strip().upper()
    await state.update_data(promo_code=promo_code)
    await message.answer(
        f"Введите размер бонуса для промокода <b>{promo_code}</b> (число):"
    )
    await state.set_state(BotCreationStates.EDIT_PROMOCODE)

@router.message(BotCreationStates.EDIT_PROMOCODE)
async def process_promo_bonus(message: Message, state: FSMContext):
    """Обработка ввода бонуса для промокода."""
    try:
        bonus = float(message.text)
        if bonus <= 0:
            await message.answer("⚠️ Бонус должен быть положительным числом.")
            return
    except ValueError:
        await message.answer("⚠️ Введите число.")
        return
    
    data = await state.get_data()
    bot_id = data.get("editing_bot_id")
    promo_code = data.get("promo_code")
    config = await get_bot_config(bot_id)
    
    if not config:
        await message.answer("❌ Бот не найден")
        await state.clear()
        return
    
    promocodes = config.get("promocodes", [])
    for promo in promocodes:
        if promo.get("code") == promo_code:
            await message.answer("⚠️ Промокод с таким названием уже существует!")
            await state.clear()
            return
    
    promocodes.append({
        "code": promo_code,
        "bonus": bonus,
        "created_at": datetime.now().isoformat(),
        "uses": 0
    })
    config["promocodes"] = promocodes
    await save_bot_config(bot_id, config)
    await state.clear()
    
    await message.answer(
        f"✅ Промокод <b>{promo_code}</b> создан!\n"
        f"Бонус: {bonus} {config.get('currency', 'COIN')}",
        reply_markup=main_menu_keyboard()
    )

@router.callback_query(F.data.startswith("list_promos_"))
async def list_promos(callback: CallbackQuery):
    """Показывает список промокодов."""
    bot_id = callback.data.split("_")[2]
    config = await get_bot_config(bot_id)
    
    if not config:
        await callback.answer("❌ Бот не найден")
        return
    
    promocodes = config.get("promocodes", [])
    text = "🎁 <b>Список промокодов:</b>\n\n"
    if promocodes:
        for promo in promocodes:
            text += f"• <b>{promo.get('code')}</b>\n"
            text += f"  Бонус: {promo.get('bonus')} {config.get('currency', 'COIN')}\n"
            text += f"  Использований: {promo.get('uses', 0)}\n\n"
    else:
        text += "Нет промокодов"
    
    await callback.answer()
    await callback.message.edit_text(
        text,
        reply_markup=InlineKeyboardMarkup(inline_keyboard=[
            [InlineKeyboardButton(text="◀️ Назад", callback_data=f"promocodes_{bot_id}")]
        ])
    )

# ==================== ЕЖЕДНЕВНЫЙ БОНУС ====================
@router.callback_query(F.data.startswith("edit_daily_"))
async def edit_daily_bonus(callback: CallbackQuery, state: FSMContext):
    """Настройка ежедневного бонуса."""
    bot_id = callback.data.split("_")[2]
    config = await get_bot_config(bot_id)
    
    if not config:
        await callback.answer("❌ Бот не найден")
        return
    
    daily = config.get("daily_bonus", {"enabled": False, "amount": 0})
    status = "✅ Включен" if daily.get("enabled") else "❌ Выключен"
    
    await callback.answer()
    await state.update_data(editing_bot_id=bot_id)
    await callback.message.edit_text(
        f"🎁 <b>Ежедневный бонус</b>\n\n"
        f"Статус: {status}\n"
        f"Сумма: {daily.get('amount', 0)} {config.get('currency', 'COIN')}\n\n"
        "Введите новую сумму бонуса (0 - чтобы выключить):",
        reply_markup=InlineKeyboardMarkup(inline_keyboard=[
            [InlineKeyboardButton(text="◀️ Отмена", callback_data=f"cancel_edit_{bot_id}")]
        ])
    )
    await state.set_state(BotCreationStates.EDIT_DAILY_BONUS)

@router.message(BotCreationStates.EDIT_DAILY_BONUS)
async def process_daily_bonus(message: Message, state: FSMContext):
    """Обработка настройки ежедневного бонуса."""
    try:
        amount = float(message.text)
        if amount < 0:
            await message.answer("⚠️ Сумма не может быть отрицательной.")
            return
    except ValueError:
        await message.answer("⚠️ Введите число.")
        return
    
    data = await state.get_data()
    bot_id = data.get("editing_bot_id")
    config = await get_bot_config(bot_id)
    
    if not config:
        await message.answer("❌ Бот не найден")
        await state.clear()
        return
    
    enabled = amount > 0
    config["daily_bonus"] = {
        "enabled": enabled,
        "amount": amount,
        "last_claim": {}
    }
    await save_bot_config(bot_id, config)
    await state.clear()
    
    status = "включен" if enabled else "выключен"
    await message.answer(
        f"✅ Ежедневный бонус {status}!\n"
        f"Сумма: {amount} {config.get('currency', 'COIN')}",
        reply_markup=main_menu_keyboard()
    )

# ==================== РЕФЕРАЛЬНЫЕ УРОВНИ ====================
@router.callback_query(F.data.startswith("edit_levels_"))
async def edit_referral_levels(callback: CallbackQuery, state: FSMContext):
    """Настройка реферальных уровней."""
    bot_id = callback.data.split("_")[2]
    config = await get_bot_config(bot_id)
    
    if not config:
        await callback.answer("❌ Бот не найден")
        return
    
    levels = config.get("referral_levels", {"level_1": 10, "level_2": 5, "level_3": 2})
    
    await callback.answer()
    await state.update_data(editing_bot_id=bot_id)
    await callback.message.edit_text(
        f"📊 <b>Реферальные уровни</b>\n\n"
        f"1 уровень: {levels.get('level_1', 10)}% {config.get('currency', 'COIN')}\n"
        f"2 уровень: {levels.get('level_2', 5)}% {config.get('currency', 'COIN')}\n"
        f"3 уровень: {levels.get('level_3', 2)}% {config.get('currency', 'COIN')}\n\n"
        "Введите проценты через пробел (например: 15 8 3):",
        reply_markup=InlineKeyboardMarkup(inline_keyboard=[
            [InlineKeyboardButton(text="◀️ Отмена", callback_data=f"cancel_edit_{bot_id}")]
        ])
    )
    await state.set_state(BotCreationStates.EDIT_REFERRAL_LEVELS)

@router.message(BotCreationStates.EDIT_REFERRAL_LEVELS)
async def process_referral_levels(message: Message, state: FSMContext):
    """Обработка настройки реферальных уровней."""
    try:
        parts = message.text.strip().split()
        if len(parts) != 3:
            await message.answer("⚠️ Введите 3 числа через пробел (1-й, 2-й и 3-й уровни)")
            return
        
        level_1 = float(parts[0])
        level_2 = float(parts[1])
        level_3 = float(parts[2])
        
        if level_1 < 0 or level_2 < 0 or level_3 < 0:
            await message.answer("⚠️ Проценты не могут быть отрицательными.")
            return
    except ValueError:
        await message.answer("⚠️ Введите числа через пробел.")
        return
    
    data = await state.get_data()
    bot_id = data.get("editing_bot_id")
    config = await get_bot_config(bot_id)
    
    if not config:
        await message.answer("❌ Бот не найден")
        await state.clear()
        return
    
    config["referral_levels"] = {
        "level_1": level_1,
        "level_2": level_2,
        "level_3": level_3
    }
    await save_bot_config(bot_id, config)
    await state.clear()
    
    await message.answer(
        f"✅ Реферальные уровни обновлены!\n\n"
        f"1 уровень: {level_1}%\n"
        f"2 уровень: {level_2}%\n"
        f"3 уровень: {level_3}%",
        reply_markup=main_menu_keyboard()
    )

# ==================== ССЫЛКА И СТАТИСТИКА ====================
@router.callback_query(F.data.startswith("link_"))
async def get_bot_link(callback: CallbackQuery):
    """Показывает ссылку для приглашений."""
    bot_id = callback.data.split("_")[1]
    config = await get_bot_config(bot_id)
    
    if not config:
        await callback.answer("❌ Бот не найден")
        return
    
    await callback.answer()
    bot_link = f"https://t.me/{bot.username}?start=ref_{bot_id}"
    
    await callback.message.edit_text(
        f"🔗 <b>Ссылка для бота: {config.get('name')}</b>\n\n"
        f"<code>{bot_link}</code>\n\n"
        "Пользователи, перешедшие по этой ссылке, станут вашими рефералами.",
        reply_markup=InlineKeyboardMarkup(inline_keyboard=[
            [InlineKeyboardButton(text="◀️ Назад", callback_data=f"manage_{bot_id}")]
        ])
    )

@router.callback_query(F.data == "stats")
async def show_stats(callback: CallbackQuery):
    """Показывает общую статистику."""
    await callback.answer()
    bots = await get_all_bots(callback.from_user.id)
    
    total_bots = len(bots)
    total_users = 0
    total_referrals = 0
    total_withdraw = 0
    
    # Загружаем данные пользователей для подсчета
    users_db = await load_users_db()
    all_users = users_db.get("users", {})
    
    for config in bots.values():
        bot_id = config.get("id")
        stats = config.get("stats", {})
        total_users += stats.get("total_users", 0)
        total_referrals += stats.get("total_referrals", 0)
        total_withdraw += stats.get("total_withdraw", 0)
    
    stats_text = (
        f"📊 <b>Общая статистика</b>\n\n"
        f"🤖 Всего ботов: <b>{total_bots}</b>\n"
        f"👥 Всего пользователей: <b>{total_users}</b>\n"
        f"🔄 Всего рефералов: <b>{total_referrals}</b>\n"
        f"💰 Всего выведено: <b>{total_withdraw}</b>\n"
        f"📈 Конверсия: <b>{f'{total_referrals/total_users*100:.1f}%' if total_users > 0 else '0%'}</b>"
    )
    
    await callback.message.edit_text(stats_text, reply_markup=main_menu_keyboard())

@router.callback_query(F.data.startswith("stats_"))
async def show_bot_stats(callback: CallbackQuery):
    """Показывает статистику конкретного бота."""
    bot_id = callback.data.split("_")[1]
    config = await get_bot_config(bot_id)
    
    if not config:
        await callback.answer("❌ Бот не найден")
        return
    
    await callback.answer()
    stats = config.get("stats", {})
    daily = config.get("daily_bonus", {})
    
    # Получаем данные пользователей для этого бота
    users_db = await load_users_db()
    bot_users = 0
    for user_data in users_db.get("users", {}).values():
        if bot_id in user_data:
            bot_users += 1
    
    stats_text = (
        f"📊 <b>Статистика бота: {config.get('name')}</b>\n\n"
        f"👥 Всего пользователей: <b>{stats.get('total_users', bot_users)}</b>\n"
        f"🔄 Всего рефералов: <b>{stats.get('total_referrals', 0)}</b>\n"
        f"📈 Конверсия: <b>{f'{stats.get('total_referrals', 0)/max(stats.get('total_users', bot_users), 1)*100:.1f}%' if stats.get('total_users', bot_users) > 0 else '0%'}</b>\n"
        f"👤 Активных: <b>{stats.get('active_users', 0)}</b>\n"
        f"💰 Выведено: <b>{stats.get('total_withdraw', 0)} {config.get('currency', 'COIN')}</b>\n"
        f"🎁 Ежедневный бонус: <b>{'✅' if daily.get('enabled') else '❌'}</b>\n"
        f"📅 Создан: {config.get('created_at', 'Неизвестно')[:10]}"
    )
    
    await callback.message.edit_text(stats_text, reply_markup=bot_actions_keyboard(bot_id))

# ==================== ВЫВОД СРЕДСТВ ====================
@router.callback_query(F.data.startswith("withdraw_"))
async def withdraw_menu(callback: CallbackQuery):
    """Меню вывода средств."""
    bot_id = callback.data.split("_")[1]
    config = await get_bot_config(bot_id)
    
    if not config:
        await callback.answer("❌ Бот не найден")
        return
    
    await callback.answer()
    await callback.message.edit_text(
        f"💰 <b>Вывод средств</b>\n\n"
        f"Минимальная сумма вывода: {config.get('min_withdraw', 10)} {config.get('currency', 'COIN')}\n"
        f"Текст при выводе: {config.get('withdraw_text', 'Обратитесь к администратору')}\n\n"
        "Для вывода средств обратитесь к администратору или используйте команду /withdraw",
        reply_markup=InlineKeyboardMarkup(inline_keyboard=[
            [InlineKeyboardButton(text="◀️ Назад", callback_data=f"manage_{bot_id}")]
        ])
    )

# ==================== ОБРАБОТЧИКИ ДЛЯ ПОЛЬЗОВАТЕЛЕЙ БОТОВ ====================
@router.callback_query(F.data.startswith("user_balance_"))
async def user_balance(callback: CallbackQuery):
    """Показывает баланс пользователя."""
    bot_id = callback.data.split("_")[2]
    config = await get_bot_config(bot_id)
    
    if not config:
        await callback.answer("❌ Бот не найден")
        return
    
    user_data = await get_user_data(callback.from_user.id, bot_id)
    balance = user_data.get("balance", 0)
    
    await callback.answer()
    await callback.message.edit_text(
        f"💰 <b>Ваш баланс</b>\n\n"
        f"Баланс: <b>{balance} {config.get('currency', 'COIN')}</b>\n"
        f"Всего заработано: {user_data.get('total_earned', 0)} {config.get('currency', 'COIN')}\n"
        f"Выведено: {user_data.get('withdrawn', 0)} {config.get('currency', 'COIN')}\n"
        f"Рефералов: {len(user_data.get('referrals', []))}",
        reply_markup=user_main_menu(bot_id, config.get('name'))
    )

@router.callback_query(F.data.startswith("user_referrals_"))
async def user_referrals(callback: CallbackQuery):
    """Показывает рефералов пользователя."""
    bot_id = callback.data.split("_")[2]
    config = await get_bot_config(bot_id)
    
    if not config:
        await callback.answer("❌ Бот не найден")
        return
    
    user_data = await get_user_data(callback.from_user.id, bot_id)
    referrals = user_data.get("referrals", [])
    
    text = f"👥 <b>Ваши рефералы</b>\n\n"
    if referrals:
        text += f"Всего: {len(referrals)}\n\n"
        for i, ref_id in enumerate(referrals[:10], 1):
            ref_data = await get_user_data(ref_id, bot_id)
            text += f"{i}. ID: {ref_id}\n"
            text += f"   Заработал: {ref_data.get('total_earned', 0)} {config.get('currency', 'COIN')}\n"
            text += f"   Дата: {ref_data.get('join_date', 'Неизвестно')[:10]}\n\n"
        if len(referrals) > 10:
            text += f"... и еще {len(referrals) - 10} рефералов"
    else:
        text += "У вас пока нет рефералов"
    
    await callback.answer()
    await callback.message.edit_text(
        text,
        reply_markup=user_main_menu(bot_id, config.get('name'))
    )

@router.callback_query(F.data.startswith("user_daily_"))
async def user_daily_bonus(callback: CallbackQuery):
    """Получение ежедневного бонуса."""
    bot_id = callback.data.split("_")[2]
    config = await get_bot_config(bot_id)
    
    if not config:
        await callback.answer("❌ Бот не найден")
        return
    
    daily = config.get("daily_bonus", {"enabled": False, "amount": 0})
    
    if not daily.get("enabled"):
        await callback.answer("❌ Ежедневный бонус отключен")
        return
    
    user_data = await get_user_data(callback.from_user.id, bot_id)
    last_claim = user_data.get("daily_bonus_claimed")
    
    now = datetime.now()
    if last_claim:
        last_date = datetime.fromisoformat(last_claim)
        if (now - last_date).days < 1:
            next_claim = last_date + timedelta(days=1)
            time_left = next_claim - now
            hours = int(time_left.seconds // 3600)
            minutes = int((time_left.seconds % 3600) // 60)
            await callback.answer(f"⏳ Бонус уже получен! Следующий через {hours}ч {minutes}мин")
            return
    
    # Начисляем бонус
    amount = daily.get("amount", 0)
    user_data["balance"] = user_data.get("balance", 0) + amount
    user_data["total_earned"] = user_data.get("total_earned", 0) + amount
    user_data["daily_bonus_claimed"] = now.isoformat()
    await save_user_data(callback.from_user.id, bot_id, user_data)
    
    await callback.answer(f"✅ Получено {amount} {config.get('currency', 'COIN')}")
    await callback.message.edit_text(
        f"🎁 <b>Ежедневный бонус получен!</b>\n\n"
        f"Начислено: {amount} {config.get('currency', 'COIN')}\n"
        f"Баланс: {user_data['balance']} {config.get('currency', 'COIN')}",
        reply_markup=user_main_menu(bot_id, config.get('name'))
    )

@router.callback_query(F.data.startswith("user_link_"))
async def user_link(callback: CallbackQuery):
    """Показывает реферальную ссылку пользователя."""
    bot_id = callback.data.split("_")[2]
    config = await get_bot_config(bot_id)
    
    if not config:
        await callback.answer("❌ Бот не найден")
        return
    
    user_id = callback.from_user.id
    link = f"https://t.me/{bot.username}?start=ref_{bot_id}_{user_id}"
    
    await callback.answer()
    await callback.message.edit_text(
        f"🔗 <b>Ваша реферальная ссылка</b>\n\n"
        f"<code>{link}</code>\n\n"
        f"За каждого приглашенного вы получите {config.get('referral_bonus', 10)} {config.get('currency', 'COIN')}\n"
        f"Приглашайте друзей и зарабатывайте!",
        reply_markup=user_main_menu(bot_id, config.get('name'))
    )

@router.callback_query(F.data.startswith("user_withdraw_"))
async def user_withdraw(callback: CallbackQuery, state: FSMContext):
    """Начало вывода средств."""
    bot_id = callback.data.split("_")[2]
    config = await get_bot_config(bot_id)
    
    if not config:
        await callback.answer("❌ Бот не найден")
        return
    
    user_data = await get_user_data(callback.from_user.id, bot_id)
    balance = user_data.get("balance", 0)
    min_withdraw = config.get("min_withdraw", 10)
    
    if balance < min_withdraw:
        await callback.answer(f"❌ Минимальная сумма вывода: {min_withdraw} {config.get('currency', 'COIN')}")
        return
    
    await callback.answer()
    await state.update_data(withdraw_bot_id=bot_id)
    await callback.message.edit_text(
        f"💸 <b>Вывод средств</b>\n\n"
        f"Ваш баланс: {balance} {config.get('currency', 'COIN')}\n"
        f"Минимальная сумма: {min_withdraw} {config.get('currency', 'COIN')}\n\n"
        f"Введите сумму вывода (или нажмите 'Отмена'):",
        reply_markup=InlineKeyboardMarkup(inline_keyboard=[
            [InlineKeyboardButton(text="◀️ Отмена", callback_data=f"user_cancel_withdraw_{bot_id}")]
        ])
    )
    await state.set_state(BotCreationStates.WITHDRAW_AMOUNT)

@router.message(BotCreationStates.WITHDRAW_AMOUNT)
async def process_withdraw(message: Message, state: FSMContext):
    """Обработка вывода средств."""
    try:
        amount = float(message.text)
        if amount <= 0:
            await message.answer("⚠️ Сумма должна быть положительной.")
            return
    except ValueError:
        await message.answer("⚠️ Введите число.")
        return
    
    data = await state.get_data()
    bot_id = data.get("withdraw_bot_id")
    config = await get_bot_config(bot_id)
    
    if not config:
        await message.answer("❌ Бот не найден")
        await state.clear()
        return
    
    user_data = await get_user_data(message.from_user.id, bot_id)
    balance = user_data.get("balance", 0)
    min_withdraw = config.get("min_withdraw", 10)
    
    if amount > balance:
        await message.answer(f"⚠️ Недостаточно средств! Ваш баланс: {balance} {config.get('currency', 'COIN')}")
        return
    
    if amount < min_withdraw:
        await message.answer(f"⚠️ Минимальная сумма вывода: {min_withdraw} {config.get('currency', 'COIN')}")
        return
    
    # Списываем средства
    user_data["balance"] = balance - amount
    user_data["withdrawn"] = user_data.get("withdrawn", 0) + amount
    await save_user_data(message.from_user.id, bot_id, user_data)
    
    # Обновляем статистику бота
    stats = config.get("stats", {})
    stats["total_withdraw"] = stats.get("total_withdraw", 0) + amount
    config["stats"] = stats
    await save_bot_config(bot_id, config)
    
    await state.clear()
    await message.answer(
        f"✅ <b>Заявка на вывод создана!</b>\n\n"
        f"Сумма: {amount} {config.get('currency', 'COIN')}\n"
        f"Новый баланс: {user_data['balance']} {config.get('currency', 'COIN')}\n\n"
        f"{config.get('withdraw_text', 'Обратитесь к администратору для получения средств')}",
        reply_markup=user_main_menu(bot_id, config.get('name'))
    )

@router.callback_query(F.data.startswith("user_cancel_withdraw_"))
async def cancel_withdraw(callback: CallbackQuery, state: FSMContext):
    """Отмена вывода средств."""
    bot_id = callback.data.split("_")[3]
    await state.clear()
    await callback.answer()
    config = await get_bot_config(bot_id)
    
    if config:
        await callback.message.edit_text(
            f"👋 <b>Добро пожаловать в {config.get('name')}!</b>\n\n"
            f"{config.get('welcome_text', 'Приветствуем вас!')}",
            reply_markup=user_main_menu(bot_id, config.get('name'))
        )

# ==================== УДАЛЕНИЕ БОТА ====================
@router.callback_query(F.data.startswith("delete_"))
async def delete_bot(callback: CallbackQuery):
    """Подтверждение удаления бота."""
    bot_id = callback.data.split("_")[1]
    config = await get_bot_config(bot_id)
    
    if not config:
        await callback.answer("❌ Бот не найден")
        return
    
    # Проверяем, является ли пользователь владельцем
    if config.get("owner_id") != callback.from_user.id:
        await callback.answer("❌ Только владелец может удалить бота")
        return
    
    await callback.answer()
    await callback.message.edit_text(
        f"⚠️ <b>Вы уверены, что хотите удалить бота?</b>\n\n"
        f"🤖 {config.get('name')}\n"
        f"ID: <code>{bot_id}</code>\n\n"
        f"Все данные будут потеряны без возможности восстановления!",
        reply_markup=confirm_delete_keyboard(bot_id)
    )

@router.callback_query(F.data.startswith("confirm_delete_"))
async def confirm_delete(callback: CallbackQuery):
    """Подтверждение удаления бота."""
    bot_id = callback.data.split("_")[2]
    
    if await delete_bot_config(bot_id):
        await callback.answer("✅ Бот удален")
        await callback.message.edit_text(
            "🗑 <b>Бот успешно удален</b>",
            reply_markup=main_menu_keyboard()
        )
    else:
        await callback.answer("❌ Ошибка при удалении")
        await callback.message.edit_text(
            "❌ <b>Ошибка при удалении бота</b>",
            reply_markup=main_menu_keyboard()
        )

# ==================== НАВИГАЦИЯ ====================
@router.callback_query(F.data == "back_to_main")
async def back_to_main(callback: CallbackQuery, state: FSMContext):
    """Возврат в главное меню."""
    await state.clear()
    await callback.answer()
    await callback.message.edit_text(
        "🏠 <b>Главное меню</b>\n\n"
        "Выберите действие:",
        reply_markup=main_menu_keyboard()
    )

@router.callback_query(F.data.startswith("back_to_bot_"))
async def back_to_bot(callback: CallbackQuery):
    """Возврат к управлению ботом."""
    bot_id = callback.data.split("_")[3]
    config = await get_bot_config(bot_id)
    
    if not config:
        await callback.answer("❌ Бот не найден")
        return
    
    await callback.answer()
    await callback.message.edit_text(
        f"🤖 <b>Управление ботом: {config.get('name')}</b>\n\n"
        "Выберите действие:",
        reply_markup=bot_actions_keyboard(bot_id)
    )

@router.callback_query(F.data.startswith("cancel_edit_"))
async def cancel_edit(callback: CallbackQuery, state: FSMContext):
    """Отмена редактирования."""
    bot_id = callback.data.split("_")[2]
    await state.clear()
    await callback.answer()
    config = await get_bot_config(bot_id)
    
    if config:
        await callback.message.edit_text(
            f"🤖 <b>Управление ботом: {config.get('name')}</b>\n\n"
            "Выберите действие:",
            reply_markup=bot_actions_keyboard(bot_id)
        )

# ==================== ЗАПУСК БОТА ====================
async def main():
    """Главная функция запуска бота."""
    dp.include_router(router)
    
    await bot.delete_webhook(drop_pending_updates=True)
    await dp.start_polling(bot)

if __name__ == "__main__":
    print("🚀 Бот-конструктор запущен!")
    print(f"📁 База данных ботов: {BOTS_DB_FILE}")
    print(f"📁 База данных пользователей: {USERS_DB_FILE}")
    print("=" * 40)
    asyncio.run(main())