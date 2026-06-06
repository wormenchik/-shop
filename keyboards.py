from aiogram.types import (
    InlineKeyboardMarkup, InlineKeyboardButton,
    ReplyKeyboardMarkup, KeyboardButton
)
from aiogram.utils.keyboard import InlineKeyboardBuilder, ReplyKeyboardBuilder
import database as db
from utils import unpack_emoji


def size_to_cols(size: str) -> int:
    if size == "half":
        return 2
    if size == "third":
        return 3
    return 1


def _inline_btn(text: str, callback_data: str, emoji_stored: str = "") -> InlineKeyboardButton:
    char, emoji_id = unpack_emoji(emoji_stored) if emoji_stored else ("", None)
    if emoji_id:
        return InlineKeyboardButton(text=text, callback_data=callback_data, icon_custom_emoji_id=emoji_id)
    elif char:
        return InlineKeyboardButton(text=f"{char} {text}", callback_data=callback_data)
    return InlineKeyboardButton(text=text, callback_data=callback_data)


def _reply_btn(text: str, emoji_stored: str = "") -> KeyboardButton:
    char, emoji_id = unpack_emoji(emoji_stored) if emoji_stored else ("", None)
    if emoji_id:
        return KeyboardButton(text=text, icon_custom_emoji_id=emoji_id)
    elif char:
        return KeyboardButton(text=f"{char} {text}")
    return KeyboardButton(text=text)


def main_reply_keyboard() -> ReplyKeyboardMarkup:
    profile_emoji = db.get_setting("profile_btn_emoji", "👤")
    builder = ReplyKeyboardBuilder()
    builder.add(_reply_btn("Профиль", profile_emoji))
    return builder.as_markup(resize_keyboard=True)


def main_menu_keyboard(is_admin_user: bool = False) -> InlineKeyboardMarkup:
    builder = InlineKeyboardBuilder()
    categories = db.get_categories(active_only=True)
    rows = []
    for cat in categories:
        builder.add(_inline_btn(cat["name"], f"cat:{cat['id']}", cat["emoji"] or ""))
        rows.append(size_to_cols(cat["button_size"]))
    cart_emoji = db.get_setting("cart_btn_emoji", "🛒")
    how_emoji = db.get_setting("how_to_order_btn_emoji", "📦")
    builder.add(_inline_btn("Моя корзина", "cart", cart_emoji))
    rows.append(1)
    builder.add(_inline_btn("Как заказать?", "how_to_order", how_emoji))
    rows.append(1)
    builder.add(InlineKeyboardButton(text="ℹ️ INFO", callback_data="info"))
    rows.append(1)
    builder.add(InlineKeyboardButton(text="📍 Сменить район", callback_data="change_district"))
    rows.append(1)
    if is_admin_user:
        admin_emoji = db.get_setting("admin_btn_emoji", "⚙️")
        builder.add(_inline_btn("Админ панель", "admin_panel", admin_emoji))
        rows.append(1)
    builder.adjust(*rows)
    return builder.as_markup()


def category_keyboard(cat_id: int) -> InlineKeyboardMarkup:
    builder = InlineKeyboardBuilder()
    products = db.get_products(cat_id, active_only=True)
    rows = []
    for prod in products:
        builder.add(_inline_btn(prod["name"], f"prod:{prod['id']}", prod["emoji"] or ""))
        rows.append(size_to_cols(prod["button_size"]))
    cart_emoji = db.get_setting("cart_btn_emoji", "🛒")
    back_emoji = db.get_setting("back_btn_emoji", "◀️")
    builder.add(_inline_btn("Моя корзина", "cart", cart_emoji))
    builder.add(_inline_btn("Назад", "main_menu", back_emoji))
    rows.append(2)
    builder.adjust(*rows)
    return builder.as_markup()


def variants_keyboard(prod_id: int) -> InlineKeyboardMarkup:
    builder = InlineKeyboardBuilder()
    variants = db.get_variants(prod_id, active_only=True)
    rows = []
    for var in variants:
        qty_str = f" [{var['quantity']} шт.]" if var["quantity"] > 0 else " [нет]"
        label = f"{var['name']} — {var['price']:.0f}₽{qty_str}"
        builder.add(_inline_btn(label, f"var:{var['id']}", var["emoji"] or ""))
        rows.append(size_to_cols(var["button_size"]))
    cart_emoji = db.get_setting("cart_btn_emoji", "🛒")
    back_emoji = db.get_setting("back_btn_emoji", "◀️")
    prod = db.get_product(prod_id)
    back_cb = f"cat:{prod['category_id']}" if prod else "main_menu"
    builder.add(_inline_btn("Моя корзина", "cart", cart_emoji))
    builder.add(_inline_btn("Назад", back_cb, back_emoji))
    rows.append(2)
    builder.adjust(*rows)
    return builder.as_markup()


def cart_keyboard(
    cart_items,
    user_discount: float = 0.0,
    discount_applied: bool = False,
    promo_discount: float = 0.0,
    promo_code: str = ""
) -> InlineKeyboardMarkup:
    builder = InlineKeyboardBuilder()
    rows = []
    for item in cart_items:
        label = f"❌ {item['prod_name']} — {item['var_name']} x{item['quantity']}"
        builder.button(text=label, callback_data=f"del_cart:{item['id']}")
        rows.append(1)

    # Referral discount button
    if user_discount > 0:
        disc_emoji = db.get_setting("cart_discount_btn_emoji", "💸")
        char, emoji_id = unpack_emoji(disc_emoji)
        if discount_applied:
            label = f"✅ Реф. скидка {user_discount:.1f}% (убрать)"
            btn = InlineKeyboardButton(text=label, callback_data="cart_toggle_discount")
        else:
            label = f"Применить реф. скидку {user_discount:.1f}%"
            if emoji_id:
                btn = InlineKeyboardButton(text=label, callback_data="cart_toggle_discount", icon_custom_emoji_id=emoji_id)
            else:
                btn = InlineKeyboardButton(text=f"{char} {label}".strip(), callback_data="cart_toggle_discount")
        builder.add(btn)
        rows.append(1)

    # Promo code button
    promo_emoji = db.get_setting("cart_promo_btn_emoji", "🎟")
    char_p, eid_p = unpack_emoji(promo_emoji)
    if promo_code and promo_discount > 0:
        btn_p = InlineKeyboardButton(
            text=f"✅ Промокод {promo_code} -{promo_discount:.0f}% (убрать)",
            callback_data="cart_remove_promo"
        )
    else:
        label_p = "Ввести промокод"
        if eid_p:
            btn_p = InlineKeyboardButton(text=label_p, callback_data="cart_enter_promo", icon_custom_emoji_id=eid_p)
        else:
            btn_p = InlineKeyboardButton(text=f"{char_p} {label_p}".strip(), callback_data="cart_enter_promo")
    builder.add(btn_p)
    rows.append(1)

    order_emoji = db.get_setting("order_btn_emoji", "✅")
    back_emoji = db.get_setting("back_btn_emoji", "◀️")
    builder.add(_inline_btn("Оформить заказ", "checkout", order_emoji))
    builder.add(_inline_btn("Назад", "main_menu", back_emoji))
    rows.append(2)
    builder.adjust(*rows)
    return builder.as_markup()


def sub_check_keyboard(channels) -> InlineKeyboardMarkup:
    builder = InlineKeyboardBuilder()
    for ch in channels:
        title = ch["channel_title"] or ch["channel_id"]
        link = ch["invite_link"] or f"https://t.me/{ch['channel_id'].lstrip('@')}"
        builder.button(text=f"📢 {title}", url=link)
    builder.button(text="✅ Я подписался", callback_data="check_sub")
    builder.adjust(1)
    return builder.as_markup()


def profile_keyboard() -> InlineKeyboardMarkup:
    builder = InlineKeyboardBuilder()
    nick_emoji = db.get_setting("profile_changenick_btn_emoji", "✏️")
    ref_emoji = db.get_setting("profile_referral_btn_emoji", "🔗")
    menu_emoji = db.get_setting("profile_menu_btn_emoji", "🏠")
    builder.add(_inline_btn("Изменить ник", "profile:change_nick", nick_emoji))
    builder.add(_inline_btn("Реферальная ссылка", "profile:referral", ref_emoji))
    builder.add(_inline_btn("В меню", "main_menu", menu_emoji))
    builder.adjust(1)
    return builder.as_markup()


def referral_keyboard() -> InlineKeyboardMarkup:
    builder = InlineKeyboardBuilder()
    back_emoji = db.get_setting("back_btn_emoji", "◀️")
    builder.add(_inline_btn("Назад в профиль", "profile:show", back_emoji))
    builder.adjust(1)
    return builder.as_markup()


def order_confirmation_keyboard(order_id: int) -> InlineKeyboardMarkup:
    builder = InlineKeyboardBuilder()
    confirm_emoji = db.get_setting("order_confirm_emoji", "✅")
    reject_emoji = db.get_setting("order_reject_emoji", "❌")
    char_c, eid_c = unpack_emoji(confirm_emoji)
    char_r, eid_r = unpack_emoji(reject_emoji)
    kwargs_c = {"text": f"{char_c} Подтвердить".strip(), "callback_data": f"order_confirm:{order_id}"}
    kwargs_r = {"text": f"{char_r} Отклонить".strip(), "callback_data": f"order_reject:{order_id}"}
    if eid_c:
        kwargs_c["icon_custom_emoji_id"] = eid_c
        kwargs_c["text"] = "Подтвердить"
    if eid_r:
        kwargs_r["icon_custom_emoji_id"] = eid_r
        kwargs_r["text"] = "Отклонить"
    builder.add(InlineKeyboardButton(**kwargs_c))
    builder.add(InlineKeyboardButton(**kwargs_r))
    builder.adjust(2)
    return builder.as_markup()


def admin_panel_keyboard() -> InlineKeyboardMarkup:
    builder = InlineKeyboardBuilder()
    btns = [
        ("📢 Управление ОП", "adm:channels"),
        ("📂 Категории", "adm:categories"),
        ("👥 Администраторы", "adm:admins"),
        ("🚫 Заблокированные", "adm:bans"),
        ("🎟 Промокоды", "adm:promos"),
        ("✏️ Текст главного меню", "adm:edit_main_text"),
        ("📦 Текст «Как заказать»", "adm:edit_how_text"),
        ("🎨 Эмодзи кнопок", "adm:emojis:nav"),
        ("🖼 Эмодзи профиля", "adm:emojis:profile"),
        ("📣 Рассылка", "adm:broadcast"),
        ("📊 Статистика", "adm:stats"),
        ("◀️ Назад", "main_menu"),
    ]
    for text, cb in btns:
        builder.button(text=text, callback_data=cb)
    builder.adjust(1)
    return builder.as_markup()


def channels_keyboard(channels) -> InlineKeyboardMarkup:
    builder = InlineKeyboardBuilder()
    for ch in channels:
        title = ch["channel_title"] or ch["channel_id"]
        builder.button(text=f"❌ {title}", callback_data=f"adm:del_ch:{ch['id']}")
    builder.button(text="➕ Добавить канал", callback_data="adm:add_channel")
    builder.button(text="◀️ Назад", callback_data="admin_panel")
    builder.adjust(1)
    return builder.as_markup()


def bans_keyboard() -> InlineKeyboardMarkup:
    builder = InlineKeyboardBuilder()
    banned = db.get_banned_users()
    for u in banned:
        name = f"@{u['username']}" if u["username"] else str(u["user_id"])
        builder.button(text=f"✅ Разблокировать {name}", callback_data=f"adm:unban:{u['user_id']}")
    builder.button(text="🚫 Заблокировать пользователя", callback_data="adm:ban_user")
    builder.button(text="◀️ Назад", callback_data="admin_panel")
    builder.adjust(1)
    return builder.as_markup()


def promos_keyboard() -> InlineKeyboardMarkup:
    builder = InlineKeyboardBuilder()
    promos = db.get_all_promos()
    for p in promos:
        uses = "∞" if p["uses_left"] == -1 else str(p["uses_left"])
        status = "✅" if p["is_active"] else "❌"
        builder.button(
            text=f"{status} {p['code']} -{p['discount_percent']:.0f}% (ост: {uses}, исп: {p['uses_count']})",
            callback_data=f"adm:promo_toggle:{p['id']}"
        )
        builder.button(text=f"🗑 {p['code']}", callback_data=f"adm:del_promo:{p['id']}")
    builder.button(text="➕ Создать промокод", callback_data="adm:add_promo")
    builder.button(text="◀️ Назад", callback_data="admin_panel")
    builder.adjust(1)
    return builder.as_markup()


def categories_admin_keyboard() -> InlineKeyboardMarkup:
    builder = InlineKeyboardBuilder()
    categories = db.get_categories(active_only=False)
    for cat in categories:
        status = "✅" if cat["is_active"] else "❌"
        builder.button(text=f"{status} {cat['name']}", callback_data=f"adm:cat:{cat['id']}")
    builder.button(text="➕ Добавить категорию", callback_data="adm:add_cat")
    builder.button(text="◀️ Назад", callback_data="admin_panel")
    builder.adjust(1)
    return builder.as_markup()


def category_admin_keyboard(cat_id: int) -> InlineKeyboardMarkup:
    builder = InlineKeyboardBuilder()
    cat = db.get_category(cat_id)
    if not cat:
        builder.button(text="◀️ Назад", callback_data="adm:categories")
        builder.adjust(1)
        return builder.as_markup()
    char, _ = unpack_emoji(cat["emoji"] or "")
    status_text = "Скрыть" if cat["is_active"] else "Показать"
    btns = [
        (f"✏️ Название: {cat['name']}", f"adm:cat_edit:name:{cat_id}"),
        (f"🎯 Эмодзи: {char or '—'}", f"adm:cat_edit:emoji:{cat_id}"),
        ("📝 Текст меню категории", f"adm:cat_edit:menu_text:{cat_id}"),
        (f"📐 Размер кнопки: {cat['button_size']}", f"adm:cat_edit:button_size:{cat_id}"),
        (f"👁 {status_text}", f"adm:cat_toggle:{cat_id}"),
        ("📦 Товары", f"adm:products:{cat_id}"),
        ("🗑 Удалить категорию", f"adm:del_cat:{cat_id}"),
        ("◀️ Назад", "adm:categories"),
    ]
    for text, cb in btns:
        builder.button(text=text, callback_data=cb)
    builder.adjust(1)
    return builder.as_markup()


def products_admin_keyboard(cat_id: int) -> InlineKeyboardMarkup:
    builder = InlineKeyboardBuilder()
    products = db.get_products(cat_id, active_only=False)
    for prod in products:
        status = "✅" if prod["is_active"] else "❌"
        builder.button(text=f"{status} {prod['name']}", callback_data=f"adm:prod:{prod['id']}")
    builder.button(text="➕ Добавить товар", callback_data=f"adm:add_prod:{cat_id}")
    builder.button(text="◀️ Назад", callback_data=f"adm:cat:{cat_id}")
    builder.adjust(1)
    return builder.as_markup()


def product_admin_keyboard(prod_id: int) -> InlineKeyboardMarkup:
    builder = InlineKeyboardBuilder()
    prod = db.get_product(prod_id)
    if not prod:
        builder.button(text="◀️ Назад", callback_data="adm:categories")
        builder.adjust(1)
        return builder.as_markup()
    char, _ = unpack_emoji(prod["emoji"] or "")
    status_text = "Скрыть" if prod["is_active"] else "Показать"
    allow_disc = prod["allow_discount"] if "allow_discount" in prod.keys() else 1
    disc_text = "✅ Скидка: Да" if allow_disc else "🚫 Скидка: Нет"
    btns = [
        (f"✏️ Название: {prod['name']}", f"adm:prod_edit:name:{prod_id}"),
        (f"🎯 Эмодзи: {char or '—'}", f"adm:prod_edit:emoji:{prod_id}"),
        ("📝 Описание товара", f"adm:prod_edit:description:{prod_id}"),
        (f"📐 Размер кнопки: {prod['button_size']}", f"adm:prod_edit:button_size:{prod_id}"),
        (disc_text, f"adm:prod_toggle_disc:{prod_id}"),
        (f"👁 {status_text}", f"adm:prod_toggle:{prod_id}"),
        ("🔀 Виды товара", f"adm:variants:{prod_id}"),
        ("🗑 Удалить товар", f"adm:del_prod:{prod_id}"),
        ("◀️ Назад", f"adm:products:{prod['category_id']}"),
    ]
    for text, cb in btns:
        builder.button(text=text, callback_data=cb)
    builder.adjust(1)
    return builder.as_markup()


def variants_admin_keyboard(prod_id: int) -> InlineKeyboardMarkup:
    builder = InlineKeyboardBuilder()
    variants = db.get_variants(prod_id, active_only=False)
    for var in variants:
        status = "✅" if var["is_active"] else "❌"
        char, _ = unpack_emoji(var["emoji"] or "")
        ep = f"{char} " if char else ""
        builder.button(
            text=f"{status} {ep}{var['name']} — {var['price']:.0f}₽ ({var['quantity']} шт.)",
            callback_data=f"adm:var:{var['id']}"
        )
    builder.button(text="➕ Добавить вид", callback_data=f"adm:add_var:{prod_id}")
    builder.button(text="◀️ Назад", callback_data=f"adm:prod:{prod_id}")
    builder.adjust(1)
    return builder.as_markup()


def variant_admin_keyboard(var_id: int) -> InlineKeyboardMarkup:
    builder = InlineKeyboardBuilder()
    var = db.get_variant(var_id)
    if not var:
        builder.button(text="◀️ Назад", callback_data="adm:categories")
        builder.adjust(1)
        return builder.as_markup()
    char, _ = unpack_emoji(var["emoji"] or "")
    status_text = "Скрыть" if var["is_active"] else "Показать"
    btns = [
        (f"✏️ Название: {var['name']}", f"adm:var_edit:name:{var_id}"),
        (f"💰 Цена: {var['price']:.0f}₽", f"adm:var_edit:price:{var_id}"),
        (f"📦 Кол-во: {var['quantity']} шт.", f"adm:var_edit:quantity:{var_id}"),
        (f"🎯 Эмодзи: {char or '—'}", f"adm:var_edit:emoji:{var_id}"),
        (f"📐 Размер кнопки: {var['button_size']}", f"adm:var_edit:button_size:{var_id}"),
        (f"👁 {status_text}", f"adm:var_toggle:{var_id}"),
        ("🗑 Удалить вид", f"adm:del_var:{var_id}"),
        ("◀️ Назад", f"adm:variants:{var['product_id']}"),
    ]
    for text, cb in btns:
        builder.button(text=text, callback_data=cb)
    builder.adjust(1)
    return builder.as_markup()


def button_size_keyboard(back_cb: str) -> InlineKeyboardMarkup:
    builder = InlineKeyboardBuilder()
    sizes = [("На всю строку", "full"), ("Половина строки", "half"), ("Треть строки", "third")]
    for label, val in sizes:
        builder.button(text=label, callback_data=f"set_size:{val}:{back_cb}")
    builder.button(text="◀️ Назад", callback_data=back_cb)
    builder.adjust(1)
    return builder.as_markup()


def admins_keyboard() -> InlineKeyboardMarkup:
    builder = InlineKeyboardBuilder()
    for adm in db.get_admins():
        name = adm["username"] or str(adm["user_id"])
        builder.button(text=f"❌ {name}", callback_data=f"adm:del_admin:{adm['user_id']}")
    builder.button(text="➕ Добавить админа", callback_data="adm:add_admin")
    builder.button(text="◀️ Назад", callback_data="admin_panel")
    builder.adjust(1)
    return builder.as_markup()


# ── EMOJI SETTINGS ────────────────────────────────────────────────────────────

NAV_EMOJI_KEYS = [
    ("Профиль (кнопка)", "profile_btn_emoji"),
    ("Корзина (кнопка)", "cart_btn_emoji"),
    ("Назад (кнопка)", "back_btn_emoji"),
    ("Как заказать (кнопка)", "how_to_order_btn_emoji"),
    ("Админ панель (кнопка)", "admin_btn_emoji"),
    ("Оформить заказ (кнопка)", "order_btn_emoji"),
    ("Применить скидку (кнопка)", "cart_discount_btn_emoji"),
    ("Промокод (кнопка)", "cart_promo_btn_emoji"),
    ("Изменить ник (кнопка)", "profile_changenick_btn_emoji"),
    ("Реф. ссылка (кнопка)", "profile_referral_btn_emoji"),
    ("В меню (кнопка)", "profile_menu_btn_emoji"),
    ("Подтвердить заказ (кнопка)", "order_confirm_emoji"),
    ("Отклонить заказ (кнопка)", "order_reject_emoji"),
]

PROFILE_EMOJI_KEYS = [
    ("Иконка профиля", "profile_icon_emoji"),
    ("Ник", "profile_nick_emoji"),
    ("Username", "profile_username_emoji"),
    ("Дата регистрации", "profile_date_emoji"),
    ("Заголовок статистики", "profile_stats_emoji"),
    ("Сумма покупок", "profile_spent_emoji"),
    ("Кол-во заказов", "profile_orders_emoji"),
    ("Нет покупок", "profile_no_orders_emoji"),
    ("Заголовок реферала", "profile_ref_header_emoji"),
    ("Приглашено друзей", "profile_ref_invited_emoji"),
    ("Совершили покупку", "profile_ref_bought_emoji"),
    ("Накоплено скидки", "profile_ref_discount_emoji"),
    ("Новый заказ (уведомление)", "order_new_emoji"),
]


def emojis_nav_keyboard() -> InlineKeyboardMarkup:
    builder = InlineKeyboardBuilder()
    for label, key in NAV_EMOJI_KEYS:
        stored = db.get_setting(key, "")
        char, _ = unpack_emoji(stored)
        builder.button(text=f"{char or '—'} {label}", callback_data=f"adm:set_emoji:{key}")
    builder.button(text="◀️ Назад", callback_data="admin_panel")
    builder.adjust(1)
    return builder.as_markup()


def emojis_profile_keyboard() -> InlineKeyboardMarkup:
    builder = InlineKeyboardBuilder()
    for label, key in PROFILE_EMOJI_KEYS:
        stored = db.get_setting(key, "")
        char, _ = unpack_emoji(stored)
        builder.button(text=f"{char or '—'} {label}", callback_data=f"adm:set_emoji:{key}")
    builder.button(text="◀️ Назад", callback_data="admin_panel")
    builder.adjust(1)
    return builder.as_markup()


def back_keyboard(cb: str) -> InlineKeyboardMarkup:
    builder = InlineKeyboardBuilder()
    back_emoji = db.get_setting("back_btn_emoji", "◀️")
    builder.add(_inline_btn("Назад", cb, back_emoji))
    return builder.as_markup()


def district_keyboard(show_back: bool = False) -> InlineKeyboardMarkup:
    builder = InlineKeyboardBuilder()
    builder.button(text="🏠 Дом Обороны (Ямская 73)", callback_data="district:dom_oborony")
    builder.button(text="🌅 Восточка", callback_data="district:vostochka")
    if show_back:
        builder.button(text="◀️ Назад", callback_data="main_menu")
    builder.adjust(1)
    return builder.as_markup()
