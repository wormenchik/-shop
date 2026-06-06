from aiogram import Router, F, Bot
from aiogram.types import CallbackQuery, Message
from aiogram.fsm.context import FSMContext
from aiogram.fsm.state import State, StatesGroup
from aiogram.filters import Filter
import asyncio
import database as db
import keyboards as kb
from config import OWNER_ID
from utils import extract_emoji_from_message, extract_text_from_message, unpack_emoji

router = Router()


class AdminFilter(Filter):
    async def __call__(self, event) -> bool:
        uid = None
        if isinstance(event, Message):
            uid = event.from_user.id if event.from_user else None
        elif isinstance(event, CallbackQuery):
            uid = event.from_user.id if event.from_user else None
        return db.is_admin(uid) if uid else False


class AdminState(StatesGroup):
    add_channel = State()
    add_admin = State()
    edit_main_text = State()
    edit_how_text = State()
    set_emoji = State()
    add_cat_name = State()
    edit_field = State()
    add_prod_name = State()
    add_var_name = State()
    add_var_price = State()
    add_var_qty = State()
    broadcast = State()
    ban_user = State()
    add_promo_code = State()
    add_promo_discount = State()
    add_promo_uses = State()


router.callback_query.filter(AdminFilter())
router.message.filter(AdminFilter())


# ── ADMIN PANEL ───────────────────────────────────────────────────────────────

@router.callback_query(F.data == "admin_panel")
async def cb_admin_panel(call: CallbackQuery, state: FSMContext):
    await state.clear()
    try:
        await call.message.edit_text("⚙️ <b>Админ панель</b>", reply_markup=kb.admin_panel_keyboard(), parse_mode="HTML")
    except Exception:
        await call.message.answer("⚙️ <b>Админ панель</b>", reply_markup=kb.admin_panel_keyboard(), parse_mode="HTML")
    await call.answer()


@router.callback_query(F.data == "adm:stats")
async def cb_stats(call: CallbackQuery):
    users, orders, revenue = db.get_stats()
    banned = len(db.get_banned_users())
    text = (
        f"📊 <b>Статистика бота</b>\n\n"
        f"👥 Пользователей: <b>{users}</b>\n"
        f"🚫 Заблокировано: <b>{banned}</b>\n"
        f"🛒 Подтверждённых заказов: <b>{orders}</b>\n"
        f"💰 Выручка: <b>{revenue:.0f}₽</b>"
    )
    try:
        await call.message.edit_text(text, reply_markup=kb.back_keyboard("admin_panel"), parse_mode="HTML")
    except Exception:
        await call.message.answer(text, reply_markup=kb.back_keyboard("admin_panel"), parse_mode="HTML")
    await call.answer()


# ── ORDER CONFIRMATION ────────────────────────────────────────────────────────

@router.callback_query(F.data.startswith("order_confirm:"))
async def cb_order_confirm(call: CallbackQuery, bot: Bot):
    order_id = int(call.data.split(":")[1])
    order = db.get_order(order_id)
    if not order:
        await call.answer("❌ Заказ не найден", show_alert=True)
        return
    if order["status"] != "new":
        status_map = {"confirmed": "уже подтверждён", "rejected": "уже отклонён"}
        await call.answer(f"Заказ {status_map.get(order['status'], order['status'])}", show_alert=True)
        return

    success = db.confirm_order(order_id)
    if not success:
        await call.answer("❌ Ошибка при подтверждении", show_alert=True)
        return

    await call.answer("✅ Заказ подтверждён!")
    try:
        await call.message.edit_text(
            call.message.text + "\n\n✅ <b>ПОДТВЕРЖДЁН</b>",
            parse_mode="HTML"
        )
    except Exception:
        pass

    try:
        total = order["total_after_discount"] or order["total"]
        await bot.send_message(
            order["user_id"],
            f"✅ <b>Ваш заказ #{order_id} подтверждён!</b>\n\n"
            f"💰 Сумма: <b>{total:.0f}₽</b>\n\n"
            f"Спасибо за покупку! Мы свяжемся с вами в ближайшее время.",
            parse_mode="HTML"
        )
    except Exception:
        pass


@router.callback_query(F.data.startswith("order_reject:"))
async def cb_order_reject(call: CallbackQuery, bot: Bot):
    order_id = int(call.data.split(":")[1])
    order = db.get_order(order_id)
    if not order:
        await call.answer("❌ Заказ не найден", show_alert=True)
        return
    if order["status"] != "new":
        status_map = {"confirmed": "уже подтверждён", "rejected": "уже отклонён"}
        await call.answer(f"Заказ {status_map.get(order['status'], order['status'])}", show_alert=True)
        return

    success = db.reject_order(order_id)
    if not success:
        await call.answer("❌ Ошибка при отклонении", show_alert=True)
        return

    await call.answer("❌ Заказ отклонён")
    try:
        await call.message.edit_text(
            call.message.text + "\n\n❌ <b>ОТКЛОНЁН</b>",
            parse_mode="HTML"
        )
    except Exception:
        pass

    try:
        await bot.send_message(
            order["user_id"],
            f"❌ <b>Ваш заказ #{order_id} отклонён.</b>\n\n"
            f"Если у вас есть вопросы — свяжитесь с нами.",
            parse_mode="HTML"
        )
    except Exception:
        pass


# ── BROADCAST ─────────────────────────────────────────────────────────────────

@router.callback_query(F.data == "adm:broadcast")
async def cb_broadcast(call: CallbackQuery, state: FSMContext):
    await state.set_state(AdminState.broadcast)
    try:
        await call.message.edit_text(
            "📣 <b>Рассылка</b>\n\n"
            "Отправьте сообщение для рассылки всем пользователям.\n"
            "<i>Поддерживаются текст, фото, видео, документы и Premium Emoji.</i>",
            reply_markup=kb.back_keyboard("admin_panel"),
            parse_mode="HTML"
        )
    except Exception:
        await call.message.answer("📣 Отправьте сообщение для рассылки:")
    await call.answer()


@router.message(AdminState.broadcast)
async def process_broadcast(message: Message, state: FSMContext, bot: Bot):
    await state.clear()
    user_ids = db.get_all_user_ids()
    total = len(user_ids)
    sent = 0
    failed = 0

    status_msg = await message.answer(f"📣 Рассылка запущена...\n👥 Всего: {total}")

    for uid in user_ids:
        if uid == message.from_user.id:
            sent += 1
            continue
        try:
            await message.copy_to(uid)
            sent += 1
        except Exception:
            failed += 1
        await asyncio.sleep(0.05)

    try:
        await status_msg.edit_text(
            f"✅ <b>Рассылка завершена</b>\n\n"
            f"👥 Всего: {total}\n"
            f"✅ Отправлено: {sent}\n"
            f"❌ Не доставлено: {failed}",
            reply_markup=kb.back_keyboard("admin_panel"),
            parse_mode="HTML"
        )
    except Exception:
        await message.answer(f"✅ Рассылка завершена. Отправлено: {sent}, не доставлено: {failed}")


# ── BAN MANAGEMENT ────────────────────────────────────────────────────────────

@router.callback_query(F.data == "adm:bans")
async def cb_bans(call: CallbackQuery, state: FSMContext):
    await state.clear()
    banned = db.get_banned_users()
    text = f"🚫 <b>Заблокированные пользователи</b>\n\nВсего: {len(banned)}"
    try:
        await call.message.edit_text(text, reply_markup=kb.bans_keyboard(), parse_mode="HTML")
    except Exception:
        await call.message.answer(text, reply_markup=kb.bans_keyboard(), parse_mode="HTML")
    await call.answer()


@router.callback_query(F.data == "adm:ban_user")
async def cb_ban_user_prompt(call: CallbackQuery, state: FSMContext):
    await state.set_state(AdminState.ban_user)
    try:
        await call.message.edit_text(
            "🚫 Введите <b>ID</b> или <b>@username</b> пользователя для блокировки:\n\n"
            "<i>Можно добавить причину через пробел: <code>123456789 спам</code></i>",
            reply_markup=kb.back_keyboard("adm:bans"),
            parse_mode="HTML"
        )
    except Exception:
        await call.message.answer("🚫 Введите ID или @username пользователя:")
    await call.answer()


@router.message(AdminState.ban_user)
async def process_ban_user(message: Message, state: FSMContext, bot: Bot):
    parts = message.text.strip().split(None, 1)
    target = parts[0]
    reason = parts[1] if len(parts) > 1 else ""

    try:
        if target.startswith("@"):
            chat = await bot.get_chat(target)
            user_id = chat.id
            username = chat.username or ""
        else:
            user_id = int(target)
            try:
                chat = await bot.get_chat(user_id)
                username = chat.username or ""
            except Exception:
                username = ""

        if user_id == OWNER_ID:
            await message.answer("❌ Нельзя заблокировать владельца!")
            return
        if db.is_admin(user_id):
            await message.answer("❌ Нельзя заблокировать администратора!")
            return

        db.ban_user(user_id, username, reason)
        await state.clear()
        name = f"@{username}" if username else str(user_id)
        reason_text = f"\nПричина: {reason}" if reason else ""
        await message.answer(
            f"✅ Пользователь <b>{name}</b> заблокирован.{reason_text}",
            reply_markup=kb.bans_keyboard(),
            parse_mode="HTML"
        )
    except ValueError:
        await message.answer("❌ Неверный формат. Введите числовой ID или @username:")
    except Exception as e:
        await message.answer(f"❌ Ошибка: {e}")


@router.callback_query(F.data.startswith("adm:unban:"))
async def cb_unban(call: CallbackQuery):
    user_id = int(call.data.split(":")[2])
    db.unban_user(user_id)
    await call.answer("✅ Пользователь разблокирован")
    try:
        await call.message.edit_text(
            "🚫 <b>Заблокированные пользователи</b>",
            reply_markup=kb.bans_keyboard(),
            parse_mode="HTML"
        )
    except Exception:
        pass


# ── PROMO CODES ───────────────────────────────────────────────────────────────

@router.callback_query(F.data == "adm:promos")
async def cb_promos(call: CallbackQuery, state: FSMContext):
    await state.clear()
    try:
        await call.message.edit_text(
            "🎟 <b>Промокоды</b>\n\n"
            "Нажмите на промокод чтобы вкл/выкл.\n"
            "🗑 — удалить промокод.",
            reply_markup=kb.promos_keyboard(),
            parse_mode="HTML"
        )
    except Exception:
        await call.message.answer("🎟 Промокоды", reply_markup=kb.promos_keyboard())
    await call.answer()


@router.callback_query(F.data == "adm:add_promo")
async def cb_add_promo(call: CallbackQuery, state: FSMContext):
    await state.set_state(AdminState.add_promo_code)
    try:
        await call.message.edit_text(
            "🎟 <b>Создание промокода</b>\n\n"
            "Введите <b>код</b> промокода (латиница/цифры):\n"
            "<i>Пример: SALE20</i>",
            reply_markup=kb.back_keyboard("adm:promos"),
            parse_mode="HTML"
        )
    except Exception:
        await call.message.answer("🎟 Введите код промокода:")
    await call.answer()


@router.message(AdminState.add_promo_code)
async def process_promo_code(message: Message, state: FSMContext):
    code = message.text.strip().upper()
    if not code.replace("_", "").replace("-", "").isalnum():
        await message.answer("❌ Код должен содержать только буквы, цифры, _ и -. Попробуйте ещё раз:")
        return
    await state.update_data(new_promo_code=code)
    await state.set_state(AdminState.add_promo_discount)
    await message.answer(f"💰 Введите <b>размер скидки</b> в % (число):", parse_mode="HTML")


@router.message(AdminState.add_promo_discount)
async def process_promo_discount(message: Message, state: FSMContext):
    try:
        discount = float(message.text.strip().replace(",", "."))
        if not (0 < discount <= 100):
            await message.answer("❌ Скидка должна быть от 1 до 100%. Попробуйте ещё раз:")
            return
        await state.update_data(new_promo_discount=discount)
        await state.set_state(AdminState.add_promo_uses)
        await message.answer(
            "📊 Введите <b>количество использований</b>:\n"
            "<i>-1 = неограничено, иначе целое число</i>",
            parse_mode="HTML"
        )
    except ValueError:
        await message.answer("❌ Введите числовое значение:")


@router.message(AdminState.add_promo_uses)
async def process_promo_uses(message: Message, state: FSMContext):
    try:
        uses = int(message.text.strip())
        data = await state.get_data()
        code = data.get("new_promo_code")
        discount = data.get("new_promo_discount")
        db.add_promo(code, discount, uses)
        await state.clear()
        uses_str = "неограничено" if uses == -1 else str(uses)
        await message.answer(
            f"✅ Промокод <b>{code}</b> создан!\n"
            f"💰 Скидка: {discount:.0f}%\n"
            f"📊 Использований: {uses_str}",
            reply_markup=kb.promos_keyboard(),
            parse_mode="HTML"
        )
    except ValueError:
        await message.answer("❌ Введите целое число (-1 для неограниченного):")


@router.callback_query(F.data.startswith("adm:promo_toggle:"))
async def cb_promo_toggle(call: CallbackQuery):
    promo_id = int(call.data.split(":")[2])
    db.toggle_promo(promo_id)
    await call.answer("✅ Статус изменён")
    try:
        await call.message.edit_reply_markup(reply_markup=kb.promos_keyboard())
    except Exception:
        pass


@router.callback_query(F.data.startswith("adm:del_promo:"))
async def cb_del_promo(call: CallbackQuery):
    promo_id = int(call.data.split(":")[2])
    db.delete_promo(promo_id)
    await call.answer("✅ Промокод удалён")
    try:
        await call.message.edit_text(
            "🎟 <b>Промокоды</b>",
            reply_markup=kb.promos_keyboard(),
            parse_mode="HTML"
        )
    except Exception:
        pass


# ── CHANNELS ──────────────────────────────────────────────────────────────────

@router.callback_query(F.data == "adm:channels")
async def cb_channels(call: CallbackQuery, state: FSMContext):
    await state.clear()
    channels = db.get_channels()
    try:
        await call.message.edit_text(
            "📢 <b>Управление обязательной подпиской</b>\n\nНажмите на канал чтобы удалить:",
            reply_markup=kb.channels_keyboard(channels), parse_mode="HTML"
        )
    except Exception:
        await call.message.answer("📢 <b>Управление ОП</b>", reply_markup=kb.channels_keyboard(channels), parse_mode="HTML")
    await call.answer()


@router.callback_query(F.data == "adm:add_channel")
async def cb_add_channel(call: CallbackQuery, state: FSMContext):
    await state.set_state(AdminState.add_channel)
    try:
        await call.message.edit_text(
            "📢 Отправьте <b>username канала</b> (например: <code>@mychannel</code>)\n\n"
            "Бот должен быть администратором этого канала!",
            reply_markup=kb.back_keyboard("adm:channels"), parse_mode="HTML"
        )
    except Exception:
        await call.message.answer("📢 Отправьте username канала:")
    await call.answer()


@router.message(AdminState.add_channel)
async def process_add_channel(message: Message, state: FSMContext, bot: Bot):
    ch_id = message.text.strip()
    if not ch_id.startswith("@") and not ch_id.lstrip("-").isdigit():
        ch_id = "@" + ch_id
    try:
        chat = await bot.get_chat(ch_id)
        invite = chat.invite_link or (f"https://t.me/{chat.username}" if chat.username else ch_id)
        db.add_channel(ch_id, chat.title or ch_id, invite)
        await state.clear()
        await message.answer(
            f"✅ Канал <b>{chat.title}</b> добавлен!",
            reply_markup=kb.channels_keyboard(db.get_channels()), parse_mode="HTML"
        )
    except Exception as e:
        await message.answer(f"❌ Ошибка: {e}\n\nПроверьте что бот является администратором канала.")


@router.callback_query(F.data.startswith("adm:del_ch:"))
async def cb_del_channel(call: CallbackQuery):
    ch_id = int(call.data.split(":")[2])
    db.remove_channel(ch_id)
    await call.answer("✅ Канал удалён")
    try:
        await call.message.edit_text(
            "📢 <b>Управление обязательной подпиской</b>",
            reply_markup=kb.channels_keyboard(db.get_channels()), parse_mode="HTML"
        )
    except Exception:
        pass


# ── ADMINS ────────────────────────────────────────────────────────────────────

@router.callback_query(F.data == "adm:admins")
async def cb_admins(call: CallbackQuery, state: FSMContext):
    await state.clear()
    try:
        await call.message.edit_text(
            "👥 <b>Администраторы</b>\n\nНажмите ❌ чтобы удалить:",
            reply_markup=kb.admins_keyboard(), parse_mode="HTML"
        )
    except Exception:
        await call.message.answer("👥 <b>Администраторы</b>", reply_markup=kb.admins_keyboard(), parse_mode="HTML")
    await call.answer()


@router.callback_query(F.data == "adm:add_admin")
async def cb_add_admin(call: CallbackQuery, state: FSMContext):
    await state.set_state(AdminState.add_admin)
    try:
        await call.message.edit_text(
            "👤 Введите <b>ID</b> или <b>@username</b> нового администратора:",
            reply_markup=kb.back_keyboard("adm:admins"), parse_mode="HTML"
        )
    except Exception:
        await call.message.answer("👤 Введите ID или @username:")
    await call.answer()


@router.message(AdminState.add_admin)
async def process_add_admin(message: Message, state: FSMContext, bot: Bot):
    text = message.text.strip()
    try:
        if text.startswith("@"):
            chat = await bot.get_chat(text)
            user_id = chat.id
            username = chat.username or ""
        else:
            user_id = int(text)
            try:
                chat = await bot.get_chat(user_id)
                username = chat.username or ""
            except Exception:
                username = ""
        if user_id == OWNER_ID:
            await message.answer("❌ Владелец уже имеет права администратора!")
            return
        db.add_admin(user_id, username)
        await state.clear()
        await message.answer(
            f"✅ Администратор добавлен: <code>{user_id}</code>" + (f" (@{username})" if username else ""),
            reply_markup=kb.admins_keyboard(), parse_mode="HTML"
        )
    except ValueError:
        await message.answer("❌ Неверный формат. Введите числовой ID или @username:")
    except Exception as e:
        await message.answer(f"❌ Ошибка: {e}")


@router.callback_query(F.data.startswith("adm:del_admin:"))
async def cb_del_admin(call: CallbackQuery):
    if call.from_user.id != OWNER_ID:
        await call.answer("❌ Только владелец может удалять администраторов!", show_alert=True)
        return
    admin_id = int(call.data.split(":")[2])
    db.remove_admin(admin_id)
    await call.answer("✅ Администратор удалён")
    try:
        await call.message.edit_text("👥 <b>Администраторы</b>", reply_markup=kb.admins_keyboard(), parse_mode="HTML")
    except Exception:
        pass


# ── TEXTS ─────────────────────────────────────────────────────────────────────

@router.callback_query(F.data == "adm:edit_main_text")
async def cb_edit_main_text(call: CallbackQuery, state: FSMContext):
    await state.set_state(AdminState.edit_main_text)
    current = db.get_setting("main_menu_text", "")
    try:
        await call.message.edit_text(
            f"✏️ <b>Текущий текст:</b>\n\n{current}\n\nОтправьте новый текст:",
            reply_markup=kb.back_keyboard("admin_panel"), parse_mode="HTML"
        )
    except Exception:
        await call.message.answer("✏️ Отправьте новый текст главного меню:")
    await call.answer()


@router.message(AdminState.edit_main_text)
async def process_edit_main_text(message: Message, state: FSMContext):
    html = extract_text_from_message(message)
    db.set_setting("main_menu_text", html)
    await state.clear()
    await message.answer(
        f"✅ Текст обновлён!\n\nПредпросмотр:\n{html}",
        reply_markup=kb.admin_panel_keyboard(), parse_mode="HTML"
    )


@router.callback_query(F.data == "adm:edit_how_text")
async def cb_edit_how_text(call: CallbackQuery, state: FSMContext):
    await state.set_state(AdminState.edit_how_text)
    current = db.get_setting("how_to_order_text", "")
    try:
        await call.message.edit_text(
            f"✏️ <b>Текущий текст:</b>\n\n{current}\n\nОтправьте новый текст:",
            reply_markup=kb.back_keyboard("admin_panel"), parse_mode="HTML"
        )
    except Exception:
        await call.message.answer("✏️ Отправьте новый текст 'Как заказать':")
    await call.answer()


@router.message(AdminState.edit_how_text)
async def process_edit_how_text(message: Message, state: FSMContext):
    html = extract_text_from_message(message)
    db.set_setting("how_to_order_text", html)
    await state.clear()
    await message.answer(
        f"✅ Текст обновлён!\n\nПредпросмотр:\n{html}",
        reply_markup=kb.admin_panel_keyboard(), parse_mode="HTML"
    )


# ── EMOJIS ────────────────────────────────────────────────────────────────────

@router.callback_query(F.data == "adm:emojis:nav")
async def cb_emojis_nav(call: CallbackQuery, state: FSMContext):
    await state.clear()
    try:
        await call.message.edit_text(
            "🎨 <b>Эмодзи кнопок навигации</b>\n\nВыберите кнопку для изменения:",
            reply_markup=kb.emojis_nav_keyboard(), parse_mode="HTML"
        )
    except Exception:
        await call.message.answer("🎨 Эмодзи кнопок", reply_markup=kb.emojis_nav_keyboard())
    await call.answer()


@router.callback_query(F.data == "adm:emojis:profile")
async def cb_emojis_profile(call: CallbackQuery, state: FSMContext):
    await state.clear()
    try:
        await call.message.edit_text(
            "🖼 <b>Эмодзи текста профиля</b>\n\nВыберите элемент для изменения:",
            reply_markup=kb.emojis_profile_keyboard(), parse_mode="HTML"
        )
    except Exception:
        await call.message.answer("🖼 Эмодзи профиля", reply_markup=kb.emojis_profile_keyboard())
    await call.answer()


@router.callback_query(F.data.startswith("adm:set_emoji:"))
async def cb_set_emoji(call: CallbackQuery, state: FSMContext):
    key = call.data.split("adm:set_emoji:")[1]
    await state.set_state(AdminState.set_emoji)
    await state.update_data(emoji_key=key)
    stored = db.get_setting(key, "")
    char, _ = unpack_emoji(stored)
    profile_keys = [k for _, k in kb.PROFILE_EMOJI_KEYS]
    back_cb = "adm:emojis:profile" if key in profile_keys else "adm:emojis:nav"
    try:
        await call.message.edit_text(
            f"🎨 Текущее эмодзи: <b>{char or '—'}</b>\n\n"
            f"Отправьте новое эмодзи (обычное или Premium):",
            reply_markup=kb.back_keyboard(back_cb), parse_mode="HTML"
        )
    except Exception:
        await call.message.answer("🎨 Отправьте новое эмодзи:")
    await call.answer()


@router.message(AdminState.set_emoji)
async def process_set_emoji(message: Message, state: FSMContext):
    data = await state.get_data()
    key = data.get("emoji_key", "")
    packed = extract_emoji_from_message(message)
    db.set_setting(key, packed)
    await state.clear()
    char, emoji_id = unpack_emoji(packed)
    premium_note = f"\n<i>Premium ID: <code>{emoji_id}</code></i>" if emoji_id else ""
    profile_keys = [k for _, k in kb.PROFILE_EMOJI_KEYS]
    reply_kb = kb.emojis_profile_keyboard() if key in profile_keys else kb.emojis_nav_keyboard()
    await message.answer(
        f"✅ Эмодзи обновлено: {char}{premium_note}",
        reply_markup=reply_kb, parse_mode="HTML"
    )


# ── CATEGORIES ────────────────────────────────────────────────────────────────

@router.callback_query(F.data == "adm:categories")
async def cb_admin_categories(call: CallbackQuery, state: FSMContext):
    await state.clear()
    try:
        await call.message.edit_text(
            "📂 <b>Управление категориями</b>",
            reply_markup=kb.categories_admin_keyboard(), parse_mode="HTML"
        )
    except Exception:
        await call.message.answer("📂 Категории", reply_markup=kb.categories_admin_keyboard())
    await call.answer()


@router.callback_query(F.data == "adm:add_cat")
async def cb_add_cat(call: CallbackQuery, state: FSMContext):
    await state.set_state(AdminState.add_cat_name)
    try:
        await call.message.edit_text(
            "➕ Введите <b>название новой категории</b>:",
            reply_markup=kb.back_keyboard("adm:categories"), parse_mode="HTML"
        )
    except Exception:
        await call.message.answer("➕ Введите название:")
    await call.answer()


@router.message(AdminState.add_cat_name)
async def process_add_cat(message: Message, state: FSMContext):
    db.add_category(message.text.strip())
    await state.clear()
    await message.answer("✅ Категория добавлена!", reply_markup=kb.categories_admin_keyboard())


@router.callback_query(F.data.startswith("adm:cat:"))
async def cb_admin_cat(call: CallbackQuery, state: FSMContext):
    await state.clear()
    cat_id = int(call.data.split(":")[2])
    cat = db.get_category(cat_id)
    if not cat:
        await call.answer("Категория не найдена", show_alert=True)
        return
    try:
        await call.message.edit_text(
            f"📂 <b>Категория: {cat['name']}</b>",
            reply_markup=kb.category_admin_keyboard(cat_id), parse_mode="HTML"
        )
    except Exception:
        await call.message.answer(f"📂 {cat['name']}", reply_markup=kb.category_admin_keyboard(cat_id))
    await call.answer()


@router.callback_query(F.data.startswith("adm:cat_edit:"))
async def cb_cat_edit(call: CallbackQuery, state: FSMContext):
    parts = call.data.split(":")
    field = parts[2]
    cat_id = int(parts[3])
    if field == "button_size":
        await state.update_data(size_target="cat", size_id=cat_id)
        try:
            await call.message.edit_text("📐 Выберите размер кнопки:", reply_markup=kb.button_size_keyboard(f"adm:cat:{cat_id}"))
        except Exception:
            await call.message.answer("📐 Выберите размер:", reply_markup=kb.button_size_keyboard(f"adm:cat:{cat_id}"))
        await call.answer()
        return
    field_prompts = {
        "name": ("название категории", False),
        "emoji": ("эмодзи (обычное или Premium)", True),
        "menu_text": ("текст меню категории (HTML + Premium Emoji)", False),
    }
    is_emoji = field_prompts.get(field, ("", False))[1]
    prompt = field_prompts.get(field, (field, False))[0]
    await state.set_state(AdminState.edit_field)
    await state.update_data(edit_type="cat", edit_id=cat_id, edit_field=field, is_emoji=is_emoji)
    try:
        await call.message.edit_text(
            f"✏️ Введите новое <b>{prompt}</b>:",
            reply_markup=kb.back_keyboard(f"adm:cat:{cat_id}"), parse_mode="HTML"
        )
    except Exception:
        await call.message.answer(f"✏️ Введите {field}:")
    await call.answer()


@router.callback_query(F.data.startswith("adm:cat_toggle:"))
async def cb_cat_toggle(call: CallbackQuery):
    cat_id = int(call.data.split(":")[2])
    cat = db.get_category(cat_id)
    if cat:
        db.update_category(cat_id, is_active=0 if cat["is_active"] else 1)
    await call.answer("✅ Статус изменён")
    try:
        await call.message.edit_reply_markup(reply_markup=kb.category_admin_keyboard(cat_id))
    except Exception:
        pass


@router.callback_query(F.data.startswith("adm:del_cat:"))
async def cb_del_cat(call: CallbackQuery):
    cat_id = int(call.data.split(":")[2])
    db.delete_category(cat_id)
    await call.answer("✅ Категория удалена")
    try:
        await call.message.edit_text("📂 <b>Управление категориями</b>", reply_markup=kb.categories_admin_keyboard(), parse_mode="HTML")
    except Exception:
        pass


# ── PRODUCTS ──────────────────────────────────────────────────────────────────

@router.callback_query(F.data.startswith("adm:products:"))
async def cb_admin_products(call: CallbackQuery, state: FSMContext):
    await state.clear()
    cat_id = int(call.data.split(":")[2])
    try:
        await call.message.edit_text(
            "📦 <b>Товары категории</b>",
            reply_markup=kb.products_admin_keyboard(cat_id), parse_mode="HTML"
        )
    except Exception:
        await call.message.answer("📦 Товары", reply_markup=kb.products_admin_keyboard(cat_id))
    await call.answer()


@router.callback_query(F.data.startswith("adm:add_prod:"))
async def cb_add_prod(call: CallbackQuery, state: FSMContext):
    cat_id = int(call.data.split(":")[2])
    await state.set_state(AdminState.add_prod_name)
    await state.update_data(prod_cat_id=cat_id)
    try:
        await call.message.edit_text(
            "➕ Введите <b>название нового товара</b>:",
            reply_markup=kb.back_keyboard(f"adm:products:{cat_id}"), parse_mode="HTML"
        )
    except Exception:
        await call.message.answer("➕ Введите название товара:")
    await call.answer()


@router.message(AdminState.add_prod_name)
async def process_add_prod(message: Message, state: FSMContext):
    data = await state.get_data()
    cat_id = data.get("prod_cat_id")
    db.add_product(cat_id, message.text.strip())
    await state.clear()
    await message.answer("✅ Товар добавлен!", reply_markup=kb.products_admin_keyboard(cat_id))


@router.callback_query(F.data.startswith("adm:prod:"))
async def cb_admin_prod(call: CallbackQuery, state: FSMContext):
    await state.clear()
    prod_id = int(call.data.split(":")[2])
    prod = db.get_product(prod_id)
    if not prod:
        await call.answer("Товар не найден", show_alert=True)
        return
    try:
        await call.message.edit_text(
            f"📦 <b>Товар: {prod['name']}</b>",
            reply_markup=kb.product_admin_keyboard(prod_id), parse_mode="HTML"
        )
    except Exception:
        await call.message.answer(f"📦 {prod['name']}", reply_markup=kb.product_admin_keyboard(prod_id))
    await call.answer()


@router.callback_query(F.data.startswith("adm:prod_toggle_disc:"))
async def cb_prod_toggle_disc(call: CallbackQuery):
    prod_id = int(call.data.split(":")[2])
    prod = db.get_product(prod_id)
    if prod:
        current = prod["allow_discount"] if "allow_discount" in prod.keys() else 1
        db.update_product(prod_id, allow_discount=0 if current else 1)
    await call.answer("✅ Настройка скидки изменена")
    try:
        await call.message.edit_reply_markup(reply_markup=kb.product_admin_keyboard(prod_id))
    except Exception:
        pass


@router.callback_query(F.data.startswith("adm:prod_edit:"))
async def cb_prod_edit(call: CallbackQuery, state: FSMContext):
    parts = call.data.split(":")
    field = parts[2]
    prod_id = int(parts[3])
    if field == "button_size":
        await state.update_data(size_target="prod", size_id=prod_id)
        try:
            await call.message.edit_text("📐 Выберите размер кнопки:", reply_markup=kb.button_size_keyboard(f"adm:prod:{prod_id}"))
        except Exception:
            await call.message.answer("📐 Выберите размер:", reply_markup=kb.button_size_keyboard(f"adm:prod:{prod_id}"))
        await call.answer()
        return
    field_prompts = {
        "name": ("название товара", False),
        "emoji": ("эмодзи (обычное или Premium)", True),
        "description": ("описание товара (HTML + Premium Emoji)", False),
    }
    is_emoji = field_prompts.get(field, ("", False))[1]
    prompt = field_prompts.get(field, (field, False))[0]
    await state.set_state(AdminState.edit_field)
    await state.update_data(edit_type="prod", edit_id=prod_id, edit_field=field, is_emoji=is_emoji)
    try:
        await call.message.edit_text(
            f"✏️ Введите новое <b>{prompt}</b>:",
            reply_markup=kb.back_keyboard(f"adm:prod:{prod_id}"), parse_mode="HTML"
        )
    except Exception:
        await call.message.answer(f"✏️ Введите {field}:")
    await call.answer()


@router.callback_query(F.data.startswith("adm:prod_toggle:"))
async def cb_prod_toggle(call: CallbackQuery):
    prod_id = int(call.data.split(":")[2])
    prod = db.get_product(prod_id)
    if prod:
        db.update_product(prod_id, is_active=0 if prod["is_active"] else 1)
    await call.answer("✅ Статус изменён")
    try:
        await call.message.edit_reply_markup(reply_markup=kb.product_admin_keyboard(prod_id))
    except Exception:
        pass


@router.callback_query(F.data.startswith("adm:del_prod:"))
async def cb_del_prod(call: CallbackQuery):
    prod_id = int(call.data.split(":")[2])
    prod = db.get_product(prod_id)
    cat_id = prod["category_id"] if prod else None
    db.delete_product(prod_id)
    await call.answer("✅ Товар удалён")
    try:
        await call.message.edit_text("📦 <b>Товары</b>", reply_markup=kb.products_admin_keyboard(cat_id), parse_mode="HTML")
    except Exception:
        pass


# ── VARIANTS ──────────────────────────────────────────────────────────────────

@router.callback_query(F.data.startswith("adm:variants:"))
async def cb_admin_variants(call: CallbackQuery, state: FSMContext):
    await state.clear()
    prod_id = int(call.data.split(":")[2])
    try:
        await call.message.edit_text(
            "🔀 <b>Виды товара</b>", reply_markup=kb.variants_admin_keyboard(prod_id), parse_mode="HTML"
        )
    except Exception:
        await call.message.answer("🔀 Виды", reply_markup=kb.variants_admin_keyboard(prod_id))
    await call.answer()


@router.callback_query(F.data.startswith("adm:add_var:"))
async def cb_add_var(call: CallbackQuery, state: FSMContext):
    prod_id = int(call.data.split(":")[2])
    await state.set_state(AdminState.add_var_name)
    await state.update_data(var_prod_id=prod_id)
    try:
        await call.message.edit_text(
            "➕ Введите <b>название вида</b>:",
            reply_markup=kb.back_keyboard(f"adm:variants:{prod_id}"), parse_mode="HTML"
        )
    except Exception:
        await call.message.answer("➕ Введите название вида:")
    await call.answer()


@router.message(AdminState.add_var_name)
async def process_var_name(message: Message, state: FSMContext):
    await state.update_data(var_name=message.text.strip())
    await state.set_state(AdminState.add_var_price)
    await message.answer("💰 Введите <b>цену</b> (число):", parse_mode="HTML")


@router.message(AdminState.add_var_price)
async def process_var_price(message: Message, state: FSMContext):
    try:
        price = float(message.text.strip().replace(",", "."))
        await state.update_data(var_price=price)
        await state.set_state(AdminState.add_var_qty)
        await message.answer("📦 Введите <b>количество</b> (целое число):", parse_mode="HTML")
    except ValueError:
        await message.answer("❌ Введите числовое значение цены:")


@router.message(AdminState.add_var_qty)
async def process_var_qty(message: Message, state: FSMContext):
    try:
        qty = int(message.text.strip())
        data = await state.get_data()
        prod_id = data.get("var_prod_id")
        db.add_variant(prod_id, data.get("var_name"), data.get("var_price", 0), qty)
        await state.clear()
        await message.answer("✅ Вид добавлен!", reply_markup=kb.variants_admin_keyboard(prod_id))
    except ValueError:
        await message.answer("❌ Введите целое число:")


@router.callback_query(F.data.startswith("adm:var:"))
async def cb_admin_var(call: CallbackQuery, state: FSMContext):
    await state.clear()
    var_id = int(call.data.split(":")[2])
    var = db.get_variant(var_id)
    if not var:
        await call.answer("Вид не найден", show_alert=True)
        return
    try:
        await call.message.edit_text(
            f"🔀 <b>Вид: {var['name']}</b>",
            reply_markup=kb.variant_admin_keyboard(var_id), parse_mode="HTML"
        )
    except Exception:
        await call.message.answer(f"🔀 {var['name']}", reply_markup=kb.variant_admin_keyboard(var_id))
    await call.answer()


@router.callback_query(F.data.startswith("adm:var_edit:"))
async def cb_var_edit(call: CallbackQuery, state: FSMContext):
    parts = call.data.split(":")
    field = parts[2]
    var_id = int(parts[3])
    if field == "button_size":
        await state.update_data(size_target="var", size_id=var_id)
        try:
            await call.message.edit_text("📐 Выберите размер кнопки:", reply_markup=kb.button_size_keyboard(f"adm:var:{var_id}"))
        except Exception:
            await call.message.answer("📐 Выберите размер:", reply_markup=kb.button_size_keyboard(f"adm:var:{var_id}"))
        await call.answer()
        return
    field_prompts = {
        "name": ("название вида", False),
        "price": ("цену (число)", False),
        "quantity": ("количество (целое число)", False),
        "emoji": ("эмодзи (обычное или Premium)", True),
    }
    is_emoji = field_prompts.get(field, ("", False))[1]
    prompt = field_prompts.get(field, (field, False))[0]
    await state.set_state(AdminState.edit_field)
    await state.update_data(edit_type="var", edit_id=var_id, edit_field=field, is_emoji=is_emoji)
    try:
        await call.message.edit_text(
            f"✏️ Введите новое <b>{prompt}</b>:",
            reply_markup=kb.back_keyboard(f"adm:var:{var_id}"), parse_mode="HTML"
        )
    except Exception:
        await call.message.answer(f"✏️ Введите {field}:")
    await call.answer()


@router.callback_query(F.data.startswith("adm:var_toggle:"))
async def cb_var_toggle(call: CallbackQuery):
    var_id = int(call.data.split(":")[2])
    var = db.get_variant(var_id)
    if var:
        db.update_variant(var_id, is_active=0 if var["is_active"] else 1)
    await call.answer("✅ Статус изменён")
    try:
        await call.message.edit_reply_markup(reply_markup=kb.variant_admin_keyboard(var_id))
    except Exception:
        pass


@router.callback_query(F.data.startswith("adm:del_var:"))
async def cb_del_var(call: CallbackQuery):
    var_id = int(call.data.split(":")[2])
    var = db.get_variant(var_id)
    prod_id = var["product_id"] if var else None
    db.delete_variant(var_id)
    await call.answer("✅ Вид удалён")
    try:
        await call.message.edit_text("🔀 <b>Виды товара</b>", reply_markup=kb.variants_admin_keyboard(prod_id), parse_mode="HTML")
    except Exception:
        pass


# ── GENERIC FIELD EDIT ────────────────────────────────────────────────────────

@router.message(AdminState.edit_field)
async def process_edit_field(message: Message, state: FSMContext):
    data = await state.get_data()
    edit_type = data.get("edit_type")
    edit_id = data.get("edit_id")
    field = data.get("edit_field")
    is_emoji = data.get("is_emoji", False)

    if is_emoji:
        value = extract_emoji_from_message(message)
    elif field in ("menu_text", "description"):
        value = extract_text_from_message(message)
    else:
        value = message.text or ""

    if field == "price":
        try:
            value = float(str(value).replace(",", "."))
        except (ValueError, AttributeError):
            await message.answer("❌ Введите числовое значение:")
            return
    if field == "quantity":
        try:
            value = int(value)
        except (ValueError, AttributeError):
            await message.answer("❌ Введите целое число:")
            return

    if edit_type == "cat":
        db.update_category(edit_id, **{field: value})
        await state.clear()
        await message.answer("✅ Обновлено!", reply_markup=kb.category_admin_keyboard(edit_id))
    elif edit_type == "prod":
        db.update_product(edit_id, **{field: value})
        await state.clear()
        await message.answer("✅ Обновлено!", reply_markup=kb.product_admin_keyboard(edit_id))
    elif edit_type == "var":
        db.update_variant(edit_id, **{field: value})
        await state.clear()
        await message.answer("✅ Обновлено!", reply_markup=kb.variant_admin_keyboard(edit_id))


# ── BUTTON SIZE ───────────────────────────────────────────────────────────────

@router.callback_query(F.data.startswith("set_size:"))
async def cb_set_size(call: CallbackQuery, state: FSMContext):
    parts = call.data.split(":", 2)
    size = parts[1]
    data = await state.get_data()
    target = data.get("size_target")
    obj_id = data.get("size_id")

    if target == "cat" and obj_id:
        db.update_category(obj_id, button_size=size)
        await call.answer("✅ Размер изменён")
        try:
            await call.message.edit_text("📂 <b>Категория</b>", reply_markup=kb.category_admin_keyboard(obj_id), parse_mode="HTML")
        except Exception:
            pass
    elif target == "prod" and obj_id:
        db.update_product(obj_id, button_size=size)
        await call.answer("✅ Размер изменён")
        try:
            await call.message.edit_text("📦 <b>Товар</b>", reply_markup=kb.product_admin_keyboard(obj_id), parse_mode="HTML")
        except Exception:
            pass
    elif target == "var" and obj_id:
        db.update_variant(obj_id, button_size=size)
        await call.answer("✅ Размер изменён")
        try:
            await call.message.edit_text("🔀 <b>Вид</b>", reply_markup=kb.variant_admin_keyboard(obj_id), parse_mode="HTML")
        except Exception:
            pass
    else:
        await call.answer("✅ Размер изменён")
