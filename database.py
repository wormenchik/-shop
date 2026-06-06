import sqlite3
import json

DB_PATH = "bot.db"


def get_conn():
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    return conn


def init_db():
    conn = get_conn()
    c = conn.cursor()

    c.executescript("""
    CREATE TABLE IF NOT EXISTS settings (
        key TEXT PRIMARY KEY,
        value TEXT
    );

    CREATE TABLE IF NOT EXISTS admins (
        user_id INTEGER PRIMARY KEY,
        username TEXT
    );

    CREATE TABLE IF NOT EXISTS channels (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        channel_id TEXT NOT NULL,
        channel_title TEXT,
        invite_link TEXT
    );

    CREATE TABLE IF NOT EXISTS categories (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        name TEXT NOT NULL,
        emoji TEXT DEFAULT '',
        menu_text TEXT DEFAULT '',
        button_size TEXT DEFAULT 'full',
        sort_order INTEGER DEFAULT 0,
        is_active INTEGER DEFAULT 1
    );

    CREATE TABLE IF NOT EXISTS products (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        category_id INTEGER NOT NULL,
        name TEXT NOT NULL,
        emoji TEXT DEFAULT '',
        description TEXT DEFAULT '',
        button_size TEXT DEFAULT 'full',
        allow_discount INTEGER DEFAULT 1,
        sort_order INTEGER DEFAULT 0,
        is_active INTEGER DEFAULT 1,
        FOREIGN KEY (category_id) REFERENCES categories(id)
    );

    CREATE TABLE IF NOT EXISTS variants (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        product_id INTEGER NOT NULL,
        name TEXT NOT NULL,
        price REAL DEFAULT 0,
        quantity INTEGER DEFAULT 0,
        emoji TEXT DEFAULT '',
        button_size TEXT DEFAULT 'half',
        sort_order INTEGER DEFAULT 0,
        is_active INTEGER DEFAULT 1,
        FOREIGN KEY (product_id) REFERENCES products(id)
    );

    CREATE TABLE IF NOT EXISTS cart (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        user_id INTEGER NOT NULL,
        variant_id INTEGER NOT NULL,
        quantity INTEGER DEFAULT 1,
        FOREIGN KEY (variant_id) REFERENCES variants(id)
    );

    CREATE TABLE IF NOT EXISTS orders (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        user_id INTEGER NOT NULL,
        username TEXT,
        contact TEXT,
        items_json TEXT,
        total REAL,
        discount_percent REAL DEFAULT 0,
        promo_code TEXT DEFAULT '',
        promo_discount REAL DEFAULT 0,
        total_after_discount REAL DEFAULT 0,
        district TEXT DEFAULT '',
        created_at DATETIME DEFAULT CURRENT_TIMESTAMP,
        status TEXT DEFAULT 'new'
    );

    CREATE TABLE IF NOT EXISTS users (
        user_id INTEGER PRIMARY KEY,
        username TEXT,
        first_name TEXT,
        nickname TEXT DEFAULT '',
        registered_at DATETIME DEFAULT CURRENT_TIMESTAMP,
        orders_count INTEGER DEFAULT 0,
        total_spent REAL DEFAULT 0,
        referred_by INTEGER DEFAULT NULL,
        referral_code TEXT UNIQUE,
        referral_count INTEGER DEFAULT 0,
        referral_purchases INTEGER DEFAULT 0,
        discount_percent REAL DEFAULT 0.0,
        district TEXT DEFAULT ''
    );

    CREATE TABLE IF NOT EXISTS banned_users (
        user_id INTEGER PRIMARY KEY,
        username TEXT DEFAULT '',
        banned_at DATETIME DEFAULT CURRENT_TIMESTAMP,
        reason TEXT DEFAULT ''
    );

    CREATE TABLE IF NOT EXISTS promocodes (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        code TEXT UNIQUE NOT NULL,
        discount_percent REAL NOT NULL,
        uses_left INTEGER DEFAULT -1,
        uses_count INTEGER DEFAULT 0,
        is_active INTEGER DEFAULT 1
    );
    """)

    defaults = {
        "main_menu_text": "👋 <b>Добро пожаловать!</b>\n\nВыберите раздел:",
        "how_to_order_text": "📦 <b>Как сделать заказ?</b>\n\n1. Выберите категорию\n2. Выберите товар и вид\n3. Добавьте в корзину\n4. Оформите заказ",
        "profile_btn_emoji": "👤",
        "cart_btn_emoji": "🛒",
        "back_btn_emoji": "◀️",
        "how_to_order_btn_emoji": "📦",
        "admin_btn_emoji": "⚙️",
        "order_btn_emoji": "✅",
        "profile_icon_emoji": "👤",
        "profile_nick_emoji": "🏷",
        "profile_username_emoji": "🆔",
        "profile_date_emoji": "📅",
        "profile_stats_emoji": "📊",
        "profile_spent_emoji": "💳",
        "profile_orders_emoji": "🛒",
        "profile_no_orders_emoji": "🛍",
        "profile_ref_header_emoji": "🎁",
        "profile_ref_invited_emoji": "👥",
        "profile_ref_bought_emoji": "✅",
        "profile_ref_discount_emoji": "💰",
        "profile_changenick_btn_emoji": "✏️",
        "profile_referral_btn_emoji": "🔗",
        "profile_menu_btn_emoji": "🏠",
        "cart_discount_btn_emoji": "💸",
        "cart_promo_btn_emoji": "🎟",
        "order_new_emoji": "🛒",
        "order_confirm_emoji": "✅",
        "order_reject_emoji": "❌",
        "referral_discount_step": "0.5",
        "ban_message": "🚫 <b>Вы заблокированы.</b>\n\nОбратитесь к администратору.",
    }
    for key, value in defaults.items():
        c.execute("INSERT OR IGNORE INTO settings (key, value) VALUES (?, ?)", (key, value))

    conn.commit()

    # Migrations for existing databases
    _migrations = [
        "ALTER TABLE orders ADD COLUMN discount_percent REAL DEFAULT 0",
        "ALTER TABLE orders ADD COLUMN total_after_discount REAL DEFAULT 0",
        "ALTER TABLE orders ADD COLUMN promo_code TEXT DEFAULT ''",
        "ALTER TABLE orders ADD COLUMN promo_discount REAL DEFAULT 0",
        "ALTER TABLE users ADD COLUMN referral_purchases INTEGER DEFAULT 0",
        "ALTER TABLE users ADD COLUMN discount_percent REAL DEFAULT 0.0",
        "ALTER TABLE products ADD COLUMN allow_discount INTEGER DEFAULT 1",
        "ALTER TABLE users ADD COLUMN district TEXT DEFAULT ''",
        "ALTER TABLE orders ADD COLUMN district TEXT DEFAULT ''",
    ]
    for sql in _migrations:
        try:
            conn.execute(sql)
        except Exception:
            pass
    conn.commit()
    conn.close()


# ── SETTINGS ──────────────────────────────────────────────────────────────────

def get_setting(key: str, default: str = "") -> str:
    conn = get_conn()
    row = conn.execute("SELECT value FROM settings WHERE key=?", (key,)).fetchone()
    conn.close()
    return row["value"] if row else default


def set_setting(key: str, value: str):
    conn = get_conn()
    conn.execute("INSERT OR REPLACE INTO settings (key, value) VALUES (?, ?)", (key, value))
    conn.commit()
    conn.close()


# ── ADMINS ────────────────────────────────────────────────────────────────────

def is_admin(user_id: int) -> bool:
    from config import OWNER_ID
    if user_id == OWNER_ID:
        return True
    conn = get_conn()
    row = conn.execute("SELECT user_id FROM admins WHERE user_id=?", (user_id,)).fetchone()
    conn.close()
    return row is not None


def add_admin(user_id: int, username: str = ""):
    conn = get_conn()
    conn.execute("INSERT OR REPLACE INTO admins (user_id, username) VALUES (?, ?)", (user_id, username))
    conn.commit()
    conn.close()


def remove_admin(user_id: int):
    conn = get_conn()
    conn.execute("DELETE FROM admins WHERE user_id=?", (user_id,))
    conn.commit()
    conn.close()


def get_admins():
    conn = get_conn()
    rows = conn.execute("SELECT * FROM admins").fetchall()
    conn.close()
    return rows


def get_all_user_ids():
    conn = get_conn()
    rows = conn.execute("SELECT user_id FROM users").fetchall()
    conn.close()
    return [r["user_id"] for r in rows]


# ── BAN ───────────────────────────────────────────────────────────────────────

def is_banned(user_id: int) -> bool:
    conn = get_conn()
    row = conn.execute("SELECT user_id FROM banned_users WHERE user_id=?", (user_id,)).fetchone()
    conn.close()
    return row is not None


def ban_user(user_id: int, username: str = "", reason: str = ""):
    conn = get_conn()
    conn.execute(
        "INSERT OR REPLACE INTO banned_users (user_id, username, reason) VALUES (?, ?, ?)",
        (user_id, username, reason)
    )
    conn.commit()
    conn.close()


def unban_user(user_id: int):
    conn = get_conn()
    conn.execute("DELETE FROM banned_users WHERE user_id=?", (user_id,))
    conn.commit()
    conn.close()


def get_banned_users():
    conn = get_conn()
    rows = conn.execute("SELECT * FROM banned_users ORDER BY banned_at DESC").fetchall()
    conn.close()
    return rows


# ── PROMO CODES ───────────────────────────────────────────────────────────────

def get_promo(code: str):
    conn = get_conn()
    row = conn.execute(
        "SELECT * FROM promocodes WHERE code=? AND is_active=1",
        (code.upper().strip(),)
    ).fetchone()
    conn.close()
    return row


def use_promo(code: str) -> bool:
    """Decrements uses_left. Returns False if promo is exhausted."""
    conn = get_conn()
    promo = conn.execute("SELECT * FROM promocodes WHERE code=?", (code.upper().strip(),)).fetchone()
    if not promo:
        conn.close()
        return False
    if promo["uses_left"] == 0:
        conn.close()
        return False
    if promo["uses_left"] > 0:
        conn.execute(
            "UPDATE promocodes SET uses_left=uses_left-1, uses_count=uses_count+1 WHERE code=?",
            (code.upper().strip(),)
        )
    else:
        conn.execute(
            "UPDATE promocodes SET uses_count=uses_count+1 WHERE code=?",
            (code.upper().strip(),)
        )
    conn.commit()
    conn.close()
    return True


def add_promo(code: str, discount_percent: float, uses_left: int = -1):
    conn = get_conn()
    conn.execute(
        "INSERT OR REPLACE INTO promocodes (code, discount_percent, uses_left) VALUES (?, ?, ?)",
        (code.upper().strip(), discount_percent, uses_left)
    )
    conn.commit()
    conn.close()


def delete_promo(promo_id: int):
    conn = get_conn()
    conn.execute("DELETE FROM promocodes WHERE id=?", (promo_id,))
    conn.commit()
    conn.close()


def toggle_promo(promo_id: int):
    conn = get_conn()
    conn.execute("UPDATE promocodes SET is_active=CASE WHEN is_active=1 THEN 0 ELSE 1 END WHERE id=?", (promo_id,))
    conn.commit()
    conn.close()


def get_all_promos():
    conn = get_conn()
    rows = conn.execute("SELECT * FROM promocodes ORDER BY id DESC").fetchall()
    conn.close()
    return rows


# ── CHANNELS ──────────────────────────────────────────────────────────────────

def get_channels():
    conn = get_conn()
    rows = conn.execute("SELECT * FROM channels").fetchall()
    conn.close()
    return rows


def add_channel(channel_id: str, title: str, invite_link: str):
    conn = get_conn()
    conn.execute("INSERT INTO channels (channel_id, channel_title, invite_link) VALUES (?, ?, ?)",
                 (channel_id, title, invite_link))
    conn.commit()
    conn.close()


def remove_channel(ch_id: int):
    conn = get_conn()
    conn.execute("DELETE FROM channels WHERE id=?", (ch_id,))
    conn.commit()
    conn.close()


# ── CATEGORIES ────────────────────────────────────────────────────────────────

def get_categories(active_only=True):
    conn = get_conn()
    q = "SELECT * FROM categories"
    if active_only:
        q += " WHERE is_active=1"
    q += " ORDER BY sort_order, id"
    rows = conn.execute(q).fetchall()
    conn.close()
    return rows


def get_category(cat_id: int):
    conn = get_conn()
    row = conn.execute("SELECT * FROM categories WHERE id=?", (cat_id,)).fetchone()
    conn.close()
    return row


def add_category(name: str, emoji: str = "", menu_text: str = "", button_size: str = "full"):
    conn = get_conn()
    conn.execute("INSERT INTO categories (name, emoji, menu_text, button_size) VALUES (?, ?, ?, ?)",
                 (name, emoji, menu_text, button_size))
    conn.commit()
    conn.close()


def update_category(cat_id: int, **kwargs):
    conn = get_conn()
    fields = ", ".join(f"{k}=?" for k in kwargs)
    values = list(kwargs.values()) + [cat_id]
    conn.execute(f"UPDATE categories SET {fields} WHERE id=?", values)
    conn.commit()
    conn.close()


def delete_category(cat_id: int):
    conn = get_conn()
    conn.execute("DELETE FROM categories WHERE id=?", (cat_id,))
    conn.execute("DELETE FROM products WHERE category_id=?", (cat_id,))
    conn.commit()
    conn.close()


# ── PRODUCTS ──────────────────────────────────────────────────────────────────

def get_products(category_id: int, active_only=True):
    conn = get_conn()
    q = "SELECT * FROM products WHERE category_id=?"
    if active_only:
        q += " AND is_active=1"
    q += " ORDER BY sort_order, id"
    rows = conn.execute(q, (category_id,)).fetchall()
    conn.close()
    return rows


def get_product(prod_id: int):
    conn = get_conn()
    row = conn.execute("SELECT * FROM products WHERE id=?", (prod_id,)).fetchone()
    conn.close()
    return row


def add_product(category_id: int, name: str, emoji: str = "", description: str = "", button_size: str = "full"):
    conn = get_conn()
    conn.execute("INSERT INTO products (category_id, name, emoji, description, button_size) VALUES (?, ?, ?, ?, ?)",
                 (category_id, name, emoji, description, button_size))
    conn.commit()
    conn.close()


def update_product(prod_id: int, **kwargs):
    conn = get_conn()
    fields = ", ".join(f"{k}=?" for k in kwargs)
    values = list(kwargs.values()) + [prod_id]
    conn.execute(f"UPDATE products SET {fields} WHERE id=?", values)
    conn.commit()
    conn.close()


def delete_product(prod_id: int):
    conn = get_conn()
    conn.execute("DELETE FROM products WHERE id=?", (prod_id,))
    conn.execute("DELETE FROM variants WHERE product_id=?", (prod_id,))
    conn.commit()
    conn.close()


# ── VARIANTS ──────────────────────────────────────────────────────────────────

def get_variants(product_id: int, active_only=True):
    conn = get_conn()
    q = "SELECT * FROM variants WHERE product_id=?"
    if active_only:
        q += " AND is_active=1"
    q += " ORDER BY sort_order, id"
    rows = conn.execute(q, (product_id,)).fetchall()
    conn.close()
    return rows


def get_variant(var_id: int):
    conn = get_conn()
    row = conn.execute("SELECT * FROM variants WHERE id=?", (var_id,)).fetchone()
    conn.close()
    return row


def add_variant(product_id: int, name: str, price: float, quantity: int, emoji: str = "", button_size: str = "half"):
    conn = get_conn()
    conn.execute("INSERT INTO variants (product_id, name, price, quantity, emoji, button_size) VALUES (?, ?, ?, ?, ?, ?)",
                 (product_id, name, price, quantity, emoji, button_size))
    conn.commit()
    conn.close()


def update_variant(var_id: int, **kwargs):
    conn = get_conn()
    fields = ", ".join(f"{k}=?" for k in kwargs)
    values = list(kwargs.values()) + [var_id]
    conn.execute(f"UPDATE variants SET {fields} WHERE id=?", values)
    conn.commit()
    conn.close()


def delete_variant(var_id: int):
    conn = get_conn()
    conn.execute("DELETE FROM variants WHERE id=?", (var_id,))
    conn.commit()
    conn.close()


# ── CART ──────────────────────────────────────────────────────────────────────

def get_cart(user_id: int):
    conn = get_conn()
    rows = conn.execute("""
        SELECT cart.id, cart.quantity, variants.name as var_name, variants.price,
               variants.emoji as var_emoji, products.name as prod_name,
               variants.id as variant_id,
               COALESCE(products.allow_discount, 1) as allow_discount
        FROM cart
        JOIN variants ON cart.variant_id = variants.id
        JOIN products ON variants.product_id = products.id
        WHERE cart.user_id=?
    """, (user_id,)).fetchall()
    conn.close()
    return rows


def add_to_cart(user_id: int, variant_id: int, quantity: int = 1):
    conn = get_conn()
    existing = conn.execute("SELECT id, quantity FROM cart WHERE user_id=? AND variant_id=?",
                            (user_id, variant_id)).fetchone()
    if existing:
        conn.execute("UPDATE cart SET quantity=? WHERE id=?",
                     (existing["quantity"] + quantity, existing["id"]))
    else:
        conn.execute("INSERT INTO cart (user_id, variant_id, quantity) VALUES (?, ?, ?)",
                     (user_id, variant_id, quantity))
    conn.commit()
    conn.close()


def remove_from_cart(cart_id: int):
    conn = get_conn()
    conn.execute("DELETE FROM cart WHERE id=?", (cart_id,))
    conn.commit()
    conn.close()


def clear_cart(user_id: int):
    conn = get_conn()
    conn.execute("DELETE FROM cart WHERE user_id=?", (user_id,))
    conn.commit()
    conn.close()


# ── ORDERS ────────────────────────────────────────────────────────────────────

def create_order(
    user_id: int, username: str, contact: str, items: list,
    total: float, discount_percent: float = 0.0,
    promo_code: str = "", promo_discount: float = 0.0,
    discountable_total: float = None, district: str = ""
) -> int:
    combined = discount_percent + promo_discount
    if discountable_total is None:
        discountable_total = total
    non_disc = total - discountable_total
    total_after = discountable_total * (1 - combined / 100) + non_disc if combined > 0 else total

    conn = get_conn()
    cursor = conn.execute(
        "INSERT INTO orders (user_id, username, contact, items_json, total, "
        "discount_percent, promo_code, promo_discount, total_after_discount, district) "
        "VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
        (user_id, username, contact,
         json.dumps(items, ensure_ascii=False),
         total, discount_percent, promo_code, promo_discount, total_after, district)
    )
    order_id = cursor.lastrowid
    if discount_percent > 0:
        conn.execute("UPDATE users SET discount_percent=0 WHERE user_id=?", (user_id,))
    conn.commit()
    conn.close()
    return order_id


def get_order(order_id: int):
    conn = get_conn()
    row = conn.execute("SELECT * FROM orders WHERE id=?", (order_id,)).fetchone()
    conn.close()
    return row


def confirm_order(order_id: int):
    conn = get_conn()
    order = conn.execute("SELECT * FROM orders WHERE id=?", (order_id,)).fetchone()
    if not order or order["status"] != "new":
        conn.close()
        return False

    conn.execute("UPDATE orders SET status='confirmed' WHERE id=?", (order_id,))
    user_id = order["user_id"]
    total = order["total_after_discount"] or order["total"]
    conn.execute("UPDATE users SET orders_count=orders_count+1, total_spent=total_spent+? WHERE user_id=?",
                 (total, user_id))

    try:
        items = json.loads(order["items_json"])
        for item in items:
            var_id = item.get("variant_id")
            qty = item.get("qty", 1)
            if var_id:
                conn.execute("UPDATE variants SET quantity=MAX(0, quantity-?) WHERE id=?", (qty, var_id))
    except Exception:
        pass

    referred_row = conn.execute("SELECT referred_by FROM users WHERE user_id=?", (user_id,)).fetchone()
    if referred_row and referred_row["referred_by"]:
        step = float(get_setting("referral_discount_step", "0.5"))
        conn.execute("""UPDATE users SET referral_purchases=referral_purchases+1,
                       discount_percent=discount_percent+? WHERE user_id=?""",
                     (step, referred_row["referred_by"]))

    conn.commit()
    conn.close()
    return True


def reject_order(order_id: int):
    conn = get_conn()
    order = conn.execute("SELECT * FROM orders WHERE id=?", (order_id,)).fetchone()
    if not order or order["status"] != "new":
        conn.close()
        return False
    conn.execute("UPDATE orders SET status='rejected' WHERE id=?", (order_id,))
    conn.commit()
    conn.close()
    return True


# ── USERS ─────────────────────────────────────────────────────────────────────

def upsert_user(user_id: int, username: str, first_name: str, referred_by: int = None):
    import random
    import string
    conn = get_conn()
    ref_code = ''.join(random.choices(string.ascii_uppercase + string.digits, k=8))
    existing = conn.execute("SELECT user_id FROM users WHERE user_id=?", (user_id,)).fetchone()
    if existing:
        conn.execute("UPDATE users SET username=?, first_name=? WHERE user_id=?",
                     (username or "", first_name or "", user_id))
    else:
        conn.execute("""INSERT INTO users (user_id, username, first_name, referral_code, referred_by)
                       VALUES (?, ?, ?, ?, ?)""",
                     (user_id, username or "", first_name or "", ref_code, referred_by))
        if referred_by:
            conn.execute("UPDATE users SET referral_count=referral_count+1 WHERE user_id=?", (referred_by,))
    conn.commit()
    conn.close()


def get_user(user_id: int):
    conn = get_conn()
    row = conn.execute("SELECT * FROM users WHERE user_id=?", (user_id,)).fetchone()
    conn.close()
    return row


def get_user_by_refcode(code: str):
    conn = get_conn()
    row = conn.execute("SELECT * FROM users WHERE referral_code=?", (code,)).fetchone()
    conn.close()
    return row


def set_user_district(user_id: int, district: str):
    conn = get_conn()
    conn.execute("UPDATE users SET district=? WHERE user_id=?", (district, user_id))
    conn.commit()
    conn.close()


def get_user_district(user_id: int) -> str:
    conn = get_conn()
    row = conn.execute("SELECT district FROM users WHERE user_id=?", (user_id,)).fetchone()
    conn.close()
    return row["district"] if row and row["district"] else ""


def update_user(user_id: int, **kwargs):
    conn = get_conn()
    fields = ", ".join(f"{k}=?" for k in kwargs)
    values = list(kwargs.values()) + [user_id]
    conn.execute(f"UPDATE users SET {fields} WHERE user_id=?", values)
    conn.commit()
    conn.close()


def get_stats():
    conn = get_conn()
    users = conn.execute("SELECT COUNT(*) as cnt FROM users").fetchone()["cnt"]
    orders = conn.execute("SELECT COUNT(*) as cnt FROM orders WHERE status='confirmed'").fetchone()["cnt"]
    revenue = conn.execute("SELECT COALESCE(SUM(total_after_discount),0) as s FROM orders WHERE status='confirmed'").fetchone()["s"]
    conn.close()
    return users, orders, revenue
