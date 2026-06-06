from aiogram import Router, F, Bot
from aiogram.types import Message, CallbackQuery
from aiogram.filters import CommandStart
from aiogram.fsm.context import FSMContext
from aiogram.fsm.state import State, StatesGroup
import database as db
import keyboards as kb
from config import OWNER_ID
from utils import unpack_emoji

router = Router()


class OrderState(StatesGroup):
    waiting_contact = State()


class CartState(StatesGroup):
    waiting_promo = State()


class ProfileState(StatesGroup):
    waiting_nickname = State()


def _e(key: str, fallback: str = "") -> str:
    """
    Get emoji for use in HTML message text.
    - Regular emoji  → returns the char as-is
    - Premium emoji  → returns <tg-emoji emoji-id="...">char</tg-emoji>
    """
    stored = db.get_setting(key, fallback)
    char, emoji_id = unpack_emoji(stored)
    if emoji_id:
        return f'<tg-emoji emoji-id="{emoji_id}">{char}</tg-emoji>'
    return char or fallback


def get_menu_text() -> str:
    return db.get_setting("main_menu_text", "👋 Добро пожаловать!\n\nВыберите раздел:")


async def show_main_menu(event, bot: Bot, user_id: int, state: FSMContext = None):
    if state:
        await state.clear()
    is_adm = db.is_admin(user_id)
    text = get_menu_text()
    keyboard = kb.main_menu_keyboard(is_admin_user=is_adm)
    if isinstance(event, CallbackQuery):
        try:
            await event.message.edit_text(text, reply_markup=keyboard, parse_mode="HTML")
        except Exception:
            await event.message.answer(text, reply_markup=keyboard, parse_mode="HTML")
        await event.answer()
    else:
        await event.answer(text, reply_markup=keyboard, parse_mode="HTML")


def build_profile_text(user_data) -> str:
    nick = user_data["nickname"] or user_data["first_name"] or "—"
    username = f"@{user_data['username']}" if user_data["username"] else "—"
    reg_date = str(user_data["registered_at"])[:10] if user_data["registered_at"] else "—"
    orders = user_data["orders_count"] or 0
    spent = user_data["total_spent"] or 0.0
    ref_count = user_data["referral_count"] or 0
    ref_purchases = user_data["referral_purchases"] or 0
    discount = user_data["discount_percent"] or 0.0

    icon   = _e("profile_icon_emoji",        "👤")
    e_nick = _e("profile_nick_emoji",         "🏷")
    e_user = _e("profile_username_emoji",     "🆔")
    e_date = _e("profile_date_emoji",         "📅")
    e_stat = _e("profile_stats_emoji",        "📊")
    e_spent= _e("profile_spent_emoji",        "💳")
    e_ord  = _e("profile_orders_emoji",       "🛒")
    e_nope = _e("profile_no_orders_emoji",    "🛍")
    e_ref  = _e("profile_ref_header_emoji",   "🎁")
    e_inv  = _e("profile_ref_invited_emoji",  "👥")
    e_buy  = _e("profile_ref_bought_emoji",   "✅")
    e_disc = _e("profile_ref_discount_emoji", "💰")

    spent_text = (f"{e_spent} Сумма покупок: <b>{spent:.0f}₽</b>"
                  if spent > 0 else f"{e_nope} Пока нет покупок")

    return (
        f"{icon} <b>МОЙ ПРОФИЛЬ</b>\n"
        f"{'─' * 22}\n\n"
        f"{e_nick} <b>Ник:</b> {nick}\n"
        f"{e_user} <b>Username:</b> {username}\n"
        f"{e_date} <b>С нами с:</b> {reg_date}\n\n"
        f"{'─' * 22}\n"
        f"{e_stat} <b>МОЯ СТАТИСТИКА</b>\n\n"
        f"{spent_text}\n"
        f"{e_ord} <b>Подтверждённых заказов:</b> {orders}\n\n"
        f"{'─' * 22}\n"
        f"{e_ref} <b>РЕФЕРАЛЬНАЯ ПРОГРАММА</b>\n\n"
        f"{e_inv} Приглашено друзей: <b>{ref_count}</b>\n"
        f"{e_buy} Совершили покупку: <b>{ref_purchases}</b>\n"
        f"{e_disc} Накоплено скидки: <b>{discount:.1f}%</b>"
    )


@router.message(CommandStart())
async def cmd_start(message: Message, state: FSMContext, bot: Bot):
    user = message.from_user
    args = message.text.split()
    referred_by = None
    if len(args) > 1 and args[1].startswith("ref_"):
        ref_code = args[1][4:]
        ref_user = db.get_user_by_refcode(ref_code)
        if ref_user and ref_user["user_id"] != user.id:
            referred_by = ref_user["user_id"]

    db.upsert_user(user.id, user.username or "", user.first_name or "", referred_by=referred_by)

    # Если район уже выбран — сразу в меню
    district = db.get_user_district(user.id)
    if district:
        await message.answer("👋", reply_markup=kb.main_reply_keyboard())
        await show_main_menu(message, bot, user.id, state)
    else:
        # Иначе — просим выбрать район
        await state.clear()
        await message.answer(
            "👋 <b>Добро пожаловать!</b>\n\nПожалуйста, выберите ваш район:",
            reply_markup=kb.district_keyboard(),
            parse_mode="HTML"
        )


@router.callback_query(F.data.startswith("district:"))
async def cb_district(call: CallbackQuery, bot: Bot, state: FSMContext):
    district_key = call.data.split(":")[1]
    district_names = {
        "dom_oborony": "Дом Обороны (Ямская 73)",
        "vostochka": "Восточка",
    }
    district_name = district_names.get(district_key, district_key)
    db.set_user_district(call.from_user.id, district_key)
    await call.answer(f"✅ Район выбран: {district_name}")
    # После выбора — показываем reply-клавиатуру и главное меню
    await call.message.answer("👋", reply_markup=kb.main_reply_keyboard())
    await show_main_menu(call, bot, call.from_user.id, state)


# Match "Профиль" with or without emoji prefix (covers both premium and regular)
@router.message(F.text.regexp(r"^.*Профиль$"))
async def show_profile(message: Message, state: FSMContext):
    await state.clear()
    user_data = db.get_user(message.from_user.id)
    if not user_data:
        db.upsert_user(message.from_user.id, message.from_user.username or "", message.from_user.first_name or "")
        user_data = db.get_user(message.from_user.id)
    await message.answer(build_profile_text(user_data), reply_markup=kb.profile_keyboard(), parse_mode="HTML")


@router.callback_query(F.data == "profile:show")
async def cb_profile_show(call: CallbackQuery, state: FSMContext):
    await state.clear()
    user_data = db.get_user(call.from_user.id)
    if not user_data:
        db.upsert_user(call.from_user.id, call.from_user.username or "", call.from_user.first_name or "")
        user_data = db.get_user(call.from_user.id)
    try:
        await call.message.edit_text(build_profile_text(user_data), reply_markup=kb.profile_keyboard(), parse_mode="HTML")
    except Exception:
        await call.message.answer(build_profile_text(user_data), reply_markup=kb.profile_keyboard(), parse_mode="HTML")
    await call.answer()


@router.callback_query(F.data == "profile:change_nick")
async def cb_change_nick(call: CallbackQuery, state: FSMContext):
    await state.set_state(ProfileState.waiting_nickname)
    try:
        await call.message.edit_text(
            "✏️ Введите новый ник:",
            reply_markup=kb.back_keyboard("profile:show"),
        )
    except Exception:
        await call.message.answer("✏️ Введите новый ник:")
    await call.answer()


@router.message(ProfileState.waiting_nickname)
async def process_nickname(message: Message, state: FSMContext):
    nick = message.text.strip()
    if len(nick) > 32:
        await message.answer("❌ Ник слишком длинный (максимум 32 символа). Попробуйте ещё раз:")
        return
    db.update_user(message.from_user.id, nickname=nick)
    await state.clear()
    await message.answer(f"✅ Ник изменён на: <b>{nick}</b>", parse_mode="HTML",
                         reply_markup=kb.profile_keyboard())


@router.callback_query(F.data == "profile:referral")
async def cb_referral(call: CallbackQuery, bot: Bot):
    user_data = db.get_user(call.from_user.id)
    if not user_data:
        await call.answer("Ошибка", show_alert=True)
        return
    bot_info = await bot.get_me()
    ref_link = f"https://t.me/{bot_info.username}?start=ref_{user_data['referral_code']}"
    step = db.get_setting("referral_discount_step", "0.5")
    ref_count = user_data["referral_count"] or 0
    ref_purchases = user_data["referral_purchases"] or 0
    discount = user_data["discount_percent"] or 0.0

    e_inv  = _e("profile_ref_invited_emoji",  "👥")
    e_buy  = _e("profile_ref_bought_emoji",   "✅")
    e_disc = _e("profile_ref_discount_emoji", "💰")

    text = (
        f"🔗 <b>РЕФЕРАЛЬНАЯ СИСТЕМА</b>\n\n"
        f"Приглашай друзей — получай скидку!\n\n"
        f"<b>Как это работает:</b>\n"
        f"1️⃣ Поделись своей ссылкой с другом\n"
        f"2️⃣ Друг регистрируется по ссылке\n"
        f"3️⃣ Друг делает заказ, владелец подтверждает\n"
        f"4️⃣ Ты получаешь +{step}% скидки\n"
        f"5️⃣ Применяй скидку в корзине при заказе\n\n"
        f"{'─' * 22}\n"
        f"📊 <b>Твоя статистика:</b>\n"
        f"{e_inv} Приглашено: <b>{ref_count}</b>\n"
        f"{e_buy} Купили: <b>{ref_purchases}</b>\n"
        f"{e_disc} Накоплено: <b>{discount:.1f}%</b>\n\n"
        f"{'─' * 22}\n"
        f"🔗 <b>Твоя реферальная ссылка:</b>\n"
        f"<code>{ref_link}</code>\n\n"
        f"👆 <i>Нажми чтобы скопировать и отправь другу!</i>"
    )
    try:
        await call.message.edit_text(text, reply_markup=kb.referral_keyboard(), parse_mode="HTML")
    except Exception:
        await call.message.answer(text, reply_markup=kb.referral_keyboard(), parse_mode="HTML")
    await call.answer()


@router.callback_query(F.data == "main_menu")
async def cb_main_menu(call: CallbackQuery, bot: Bot, state: FSMContext):
    await show_main_menu(call, bot, call.from_user.id, state)


@router.callback_query(F.data == "check_sub")
async def cb_check_sub(call: CallbackQuery, bot: Bot, state: FSMContext):
    channels = db.get_channels()
    not_subscribed = []
    for ch in channels:
        try:
            member = await bot.get_chat_member(ch["channel_id"], call.from_user.id)
            if member.status in ("left", "kicked", "banned"):
                not_subscribed.append(ch)
        except Exception:
            not_subscribed.append(ch)
    if not_subscribed:
        await call.answer("❌ Вы ещё не подписались на все каналы!", show_alert=True)
    else:
        await call.answer("✅ Подписка подтверждена!")
        await show_main_menu(call, bot, call.from_user.id, state)


@router.callback_query(F.data == "how_to_order")
async def cb_how_to_order(call: CallbackQuery):
    text = db.get_setting("how_to_order_text", "📦 Как сделать заказ?")
    try:
        await call.message.edit_text(text, reply_markup=kb.back_keyboard("main_menu"), parse_mode="HTML")
    except Exception:
        await call.message.answer(text, reply_markup=kb.back_keyboard("main_menu"), parse_mode="HTML")
    await call.answer()


@router.callback_query(F.data == "info")
async def cb_info(call: CallbackQuery):
    district_key = db.get_user_district(call.from_user.id)
    district_labels = {
        "dom_oborony": "🏠 Дом Обороны (Ямская 73)",
        "vostochka": "🌅 Восточка",
    }
    district_label = district_labels.get(district_key, "—")

    text = (
        "ℹ️ <b>INFO</b>\n\n"
        f"📍 Ваш район: <b>{district_label}</b>\n\n"
        "🚶 САМОВЫВОЗ ДОМ ОБОРОНЫ\n"
        "🚗 ВОЗМОЖНА ДОСТАВКА ЦЕНТР\n"
        "♻️ МОЖНО ПРИОБРЕСТИ Б/У ТОВАРЫ\n"
        "🔥 СЕЙЧАС ДЕЙСТВУЕТ СКИДКА В РАЗДЕЛЕ РАСПРОДАЖА\n\n"
        "💬 ПО ВСЕМ ВОПРОСАМ ПИСАТЬ @hueta_mngr"
    )
    try:
        await call.message.edit_text(text, reply_markup=kb.back_keyboard("main_menu"), parse_mode="HTML")
    except Exception:
        await call.message.answer(text, reply_markup=kb.back_keyboard("main_menu"), parse_mode="HTML")
    await call.answer()


@router.callback_query(F.data == "change_district")
async def cb_change_district(call: CallbackQuery):
    try:
        await call.message.edit_text(
            "📍 <b>Выберите ваш район:</b>",
            reply_markup=kb.district_keyboard(show_back=True),
            parse_mode="HTML"
        )
    except Exception:
        await call.message.answer(
            "📍 <b>Выберите ваш район:</b>",
            reply_markup=kb.district_keyboard(show_back=True),
            parse_mode="HTML"
        )
    await call.answer()


@router.callback_query(F.data.startswith("cat:"))
async def cb_category(call: CallbackQuery):
    cat_id = int(call.data.split(":")[1])
    cat = db.get_category(cat_id)
    if not cat:
        await call.answer("Категория не найдена", show_alert=True)
        return
    char, _ = unpack_emoji(cat["emoji"] or "")
    ep = f"{char} " if char else ""
    text = cat["menu_text"] if cat["menu_text"] else f"{ep}<b>{cat['name']}</b>\n\nВыберите товар:"
    try:
        await call.message.edit_text(text, reply_markup=kb.category_keyboard(cat_id), parse_mode="HTML")
    except Exception:
        await call.message.answer(text, reply_markup=kb.category_keyboard(cat_id), parse_mode="HTML")
    await call.answer()


@router.callback_query(F.data.startswith("prod:"))
async def cb_product(call: CallbackQuery):
    prod_id = int(call.data.split(":")[1])
    prod = db.get_product(prod_id)
    if not prod:
        await call.answer("Товар не найден", show_alert=True)
        return
    variants = db.get_variants(prod_id, active_only=True)
    char, _ = unpack_emoji(prod["emoji"] or "")
    ep = f"{char} " if char else ""
    allow_disc = prod["allow_discount"] if "allow_discount" in prod.keys() else 1

    variants_text = ""
    for var in variants:
        vc, _ = unpack_emoji(var["emoji"] or "")
        vep = f"{vc} " if vc else ""
        qty = f"{var['quantity']} шт." if var["quantity"] > 0 else "нет в наличии"
        variants_text += f"\n{vep}<b>{var['name']}</b> — {var['price']:.0f}₽ [{qty}]"

    desc = f"\n\n{prod['description']}" if prod["description"] else ""
    disc_note = "\n<i>💰 Скидки применяются к этому товару</i>" if allow_disc else "\n<i>🚫 Скидки не применяются к этому товару</i>"
    text = (
        f"{ep}<b>{prod['name']}</b>{desc}{disc_note}\n\n"
        f"📋 <b>Доступные виды:</b>"
        f"{variants_text if variants_text else chr(10) + 'Нет видов'}"
    )
    try:
        await call.message.edit_text(text, reply_markup=kb.variants_keyboard(prod_id), parse_mode="HTML")
    except Exception:
        await call.message.answer(text, reply_markup=kb.variants_keyboard(prod_id), parse_mode="HTML")
    await call.answer()


@router.callback_query(F.data.startswith("var:"))
async def cb_variant(call: CallbackQuery):
    var_id = int(call.data.split(":")[1])
    var = db.get_variant(var_id)
    if not var:
        await call.answer("Вид не найден", show_alert=True)
        return
    if var["quantity"] <= 0:
        await call.answer("❌ Нет в наличии!", show_alert=True)
        return
    db.add_to_cart(call.from_user.id, var_id)
    await call.answer(f"✅ {var['name']} добавлен в корзину!", show_alert=True)


async def _show_cart(event, user_id: int, state: FSMContext):
    fsm_data = await state.get_data()
    discount_applied = fsm_data.get("discount_applied", False)
    promo_code = fsm_data.get("promo_code", "")
    promo_discount = float(fsm_data.get("promo_discount", 0.0))

    items = db.get_cart(user_id)
    user_data = db.get_user(user_id)
    user_discount = float(user_data["discount_percent"]) if user_data else 0.0

    cart_emoji = _e("cart_btn_emoji", "🛒")

    if not items:
        text = f"{cart_emoji} <b>Ваша корзина пуста</b>\n\nДобавьте товары из каталога."
        kb_ = kb.back_keyboard("main_menu")
        if isinstance(event, CallbackQuery):
            try:
                await event.message.edit_text(text, reply_markup=kb_, parse_mode="HTML")
            except Exception:
                await event.message.answer(text, reply_markup=kb_, parse_mode="HTML")
            await event.answer()
        else:
            await event.answer(text, reply_markup=kb_, parse_mode="HTML")
        return

    # Calculate totals considering allow_discount per item
    discountable_total = sum(
        item["price"] * item["quantity"] for item in items if item["allow_discount"]
    )
    non_disc_total = sum(
        item["price"] * item["quantity"] for item in items if not item["allow_discount"]
    )
    total = discountable_total + non_disc_total

    # Combined discount
    combined_discount = 0.0
    if discount_applied and user_discount > 0:
        combined_discount += user_discount
    if promo_code and promo_discount > 0:
        combined_discount += promo_discount

    lines = []
    for item in items:
        vc, _ = unpack_emoji(item["var_emoji"] or "")
        vep = f"{vc} " if vc else ""
        no_disc = " 🚫" if not item["allow_discount"] else ""
        lines.append(
            f"• {vep}{item['prod_name']} — {item['var_name']} "
            f"x{item['quantity']} = {item['price'] * item['quantity']:.0f}₽{no_disc}"
        )

    total_line = f"💰 <b>Итого: {total:.0f}₽</b>"
    if combined_discount > 0 and discountable_total > 0:
        discounted_total = discountable_total * (1 - combined_discount / 100) + non_disc_total
        parts = []
        if discount_applied and user_discount > 0:
            parts.append(f"реф. -{user_discount:.1f}%")
        if promo_code and promo_discount > 0:
            parts.append(f"промо -{promo_discount:.0f}%")
        discount_label = ", ".join(parts)
        total_line = (
            f"💰 Итого: <s>{total:.0f}₽</s>\n"
            f"💸 <b>Со скидкой ({discount_label}): {discounted_total:.0f}₽</b>"
        )
        if non_disc_total > 0:
            total_line += f"\n<i>🚫 Позиции без скидки: {non_disc_total:.0f}₽</i>"

    has_non_disc = any(not item["allow_discount"] for item in items)
    note = "\n<i>🚫 — позиции без скидки</i>" if has_non_disc else ""

    text = (
        f"{cart_emoji} <b>Ваша корзина:</b>\n\n"
        + "\n".join(lines)
        + f"\n\n{'─' * 22}\n{total_line}{note}\n\n"
        f"Нажмите ❌ на позицию чтобы удалить"
    )
    kb_ = kb.cart_keyboard(
        items,
        user_discount=user_discount,
        discount_applied=discount_applied,
        promo_discount=promo_discount,
        promo_code=promo_code
    )

    if isinstance(event, CallbackQuery):
        try:
            await event.message.edit_text(text, reply_markup=kb_, parse_mode="HTML")
        except Exception:
            await event.message.answer(text, reply_markup=kb_, parse_mode="HTML")
        await event.answer()
    else:
        await event.answer(text, reply_markup=kb_, parse_mode="HTML")


@router.callback_query(F.data == "cart")
async def cb_cart(call: CallbackQuery, state: FSMContext):
    await _show_cart(call, call.from_user.id, state)


@router.callback_query(F.data == "cart_toggle_discount")
async def cb_toggle_discount(call: CallbackQuery, state: FSMContext):
    data = await state.get_data()
    current = data.get("discount_applied", False)
    await state.update_data(discount_applied=not current)
    await _show_cart(call, call.from_user.id, state)


# ── PROMO CODE ────────────────────────────────────────────────────────────────

@router.callback_query(F.data == "cart_enter_promo")
async def cb_enter_promo(call: CallbackQuery, state: FSMContext):
    await state.set_state(CartState.waiting_promo)
    try:
        await call.message.edit_text(
            "🎟 <b>Введите промокод:</b>",
            reply_markup=kb.back_keyboard("cart"),
            parse_mode="HTML"
        )
    except Exception:
        await call.message.answer("🎟 Введите промокод:")
    await call.answer()


@router.message(CartState.waiting_promo)
async def process_promo(message: Message, state: FSMContext):
    code = message.text.strip().upper()
    promo = db.get_promo(code)

    if not promo:
        await message.answer(
            "❌ Промокод не найден или недоступен. Попробуйте ещё раз или нажмите «Назад»:",
            reply_markup=kb.back_keyboard("cart")
        )
        return

    if promo["uses_left"] == 0:
        await message.answer("❌ Лимит использований промокода исчерпан.", reply_markup=kb.back_keyboard("cart"))
        await state.clear()
        return

    await state.update_data(promo_code=code, promo_discount=float(promo["discount_percent"]))
    await state.set_state(None)
    await message.answer(
        f"✅ Промокод <b>{code}</b> применён! Скидка: <b>{promo['discount_percent']:.0f}%</b>",
        parse_mode="HTML"
    )
    await _show_cart(message, message.from_user.id, state)


@router.callback_query(F.data == "cart_remove_promo")
async def cb_remove_promo(call: CallbackQuery, state: FSMContext):
    await state.update_data(promo_code="", promo_discount=0.0)
    await call.answer("✅ Промокод убран")
    await _show_cart(call, call.from_user.id, state)


@router.callback_query(F.data.startswith("del_cart:"))
async def cb_del_cart(call: CallbackQuery, state: FSMContext):
    cart_id = int(call.data.split(":")[1])
    db.remove_from_cart(cart_id)
    await call.answer("✅ Удалено из корзины")
    await _show_cart(call, call.from_user.id, state)


@router.callback_query(F.data == "checkout")
async def cb_checkout(call: CallbackQuery, state: FSMContext):
    items = db.get_cart(call.from_user.id)
    if not items:
        await call.answer("❌ Корзина пуста!", show_alert=True)
        return
    try:
        await call.message.edit_text(
            "📞 <b>Оформление заказа</b>\n\n"
            "Введите ваш <b>номер телефона</b> или <b>@username</b> для связи:",
            reply_markup=kb.back_keyboard("cart"),
            parse_mode="HTML"
        )
    except Exception:
        await call.message.answer("📞 Введите ваш номер телефона или @username:")
    await state.set_state(OrderState.waiting_contact)
    await call.answer()


@router.message(OrderState.waiting_contact)
async def process_order_contact(message: Message, state: FSMContext, bot: Bot):
    contact = message.text.strip()
    user_id = message.from_user.id
    items = db.get_cart(user_id)

    if not items:
        await state.clear()
        await message.answer("❌ Корзина пуста!")
        return

    fsm_data = await state.get_data()
    discount_applied = fsm_data.get("discount_applied", False)
    promo_code = fsm_data.get("promo_code", "")
    promo_discount = float(fsm_data.get("promo_discount", 0.0))

    user_data = db.get_user(user_id)
    user_discount = float(user_data["discount_percent"]) if (user_data and discount_applied) else 0.0

    discountable_total = sum(item["price"] * item["quantity"] for item in items if item["allow_discount"])
    non_disc_total = sum(item["price"] * item["quantity"] for item in items if not item["allow_discount"])
    total = discountable_total + non_disc_total
    combined = user_discount + promo_discount
    total_after = discountable_total * (1 - combined / 100) + non_disc_total if combined > 0 else total

    items_list = [
        {
            "product": item["prod_name"],
            "variant": item["var_name"],
            "variant_id": item["variant_id"],
            "qty": item["quantity"],
            "price": item["price"],
            "allow_discount": item["allow_discount"]
        }
        for item in items
    ]

    username = message.from_user.username or ""

    # Use promo (decrement uses)
    if promo_code and promo_discount > 0:
        db.use_promo(promo_code)

    # Получаем район пользователя
    district_key = db.get_user_district(user_id)
    district_labels = {
        "dom_oborony": "🏠 Дом Обороны (Ямская 73)",
        "vostochka": "🌅 Восточка",
    }
    district_label = district_labels.get(district_key, "—")

    order_id = db.create_order(
        user_id, username, contact, items_list, total,
        discount_percent=user_discount,
        promo_code=promo_code,
        promo_discount=promo_discount,
        discountable_total=discountable_total,
        district=district_key
    )
    db.clear_cart(user_id)
    await state.clear()

    lines = []
    for item in items:
        lines.append(f"• {item['prod_name']} — {item['var_name']} x{item['quantity']} = {item['price'] * item['quantity']:.0f}₽")

    new_emoji = _e("order_new_emoji", "🛒")
    discount_line = ""
    if user_discount > 0:
        discount_line += f"\n💸 Реф. скидка: <b>{user_discount:.1f}%</b>"
    if promo_code and promo_discount > 0:
        discount_line += f"\n🎟 Промокод <b>{promo_code}</b>: <b>-{promo_discount:.0f}%</b>"
    if combined > 0:
        discount_line += f"\n💰 Итого со скидкой: <b>{total_after:.0f}₽</b>"

    order_text = (
        f"{new_emoji} <b>НОВЫЙ ЗАКАЗ #{order_id}</b>\n\n"
        f"👤 {message.from_user.full_name}"
        + (f" (@{username})" if username else "")
        + f"\n🆔 <code>{user_id}</code>\n"
        f"📍 Район: <b>{district_label}</b>\n"
        f"📞 Контакт: <code>{contact}</code>\n\n"
        f"<b>Состав заказа:</b>\n"
        + "\n".join(lines)
        + f"\n\n💰 Сумма: <b>{total:.0f}₽</b>"
        + discount_line
    )

    order_kb = kb.order_confirmation_keyboard(order_id)

    try:
        await bot.send_message(OWNER_ID, order_text, parse_mode="HTML", reply_markup=order_kb)
    except Exception:
        pass

    for adm in db.get_admins():
        try:
            await bot.send_message(adm["user_id"], order_text, parse_mode="HTML", reply_markup=order_kb)
        except Exception:
            pass

    await message.answer(
        "✅ <b>Заказ оформлен!</b>\n\nМы свяжемся с вами в ближайшее время.",
        reply_markup=kb.back_keyboard("main_menu"),
        parse_mode="HTML"
    )
