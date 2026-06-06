from typing import Callable, Dict, Any, Awaitable
from aiogram import BaseMiddleware
from aiogram.types import Message, CallbackQuery, Update
import database as db


class BanMiddleware(BaseMiddleware):
    """Blocks all interaction for banned users."""
    async def __call__(
        self,
        handler: Callable[[Update, Dict[str, Any]], Awaitable[Any]],
        event,
        data: Dict[str, Any],
    ) -> Any:
        user_id = None
        if isinstance(event, Message):
            user_id = event.from_user.id if event.from_user else None
        elif isinstance(event, CallbackQuery):
            user_id = event.from_user.id if event.from_user else None

        if user_id and db.is_banned(user_id):
            ban_msg = db.get_setting("ban_message", "🚫 <b>Вы заблокированы.</b>")
            if isinstance(event, Message):
                await event.answer(ban_msg, parse_mode="HTML")
            elif isinstance(event, CallbackQuery):
                await event.answer("🚫 Вы заблокированы.", show_alert=True)
            return

        return await handler(event, data)


class SubscriptionMiddleware(BaseMiddleware):
    async def __call__(
        self,
        handler: Callable[[Update, Dict[str, Any]], Awaitable[Any]],
        event,
        data: Dict[str, Any],
    ) -> Any:
        bot = data.get("bot")
        channels = db.get_channels()

        if not channels:
            return await handler(event, data)

        user_id = None
        if isinstance(event, Message):
            user_id = event.from_user.id if event.from_user else None
        elif isinstance(event, CallbackQuery):
            if event.data == "check_sub":
                return await handler(event, data)
            user_id = event.from_user.id if event.from_user else None

        if user_id is None:
            return await handler(event, data)

        not_subscribed = []
        for ch in channels:
            try:
                member = await bot.get_chat_member(ch["channel_id"], user_id)
                if member.status in ("left", "kicked", "banned"):
                    not_subscribed.append(ch)
            except Exception:
                not_subscribed.append(ch)

        if not not_subscribed:
            return await handler(event, data)

        from keyboards import sub_check_keyboard
        text = (
            "⚠️ <b>Для использования бота необходимо подписаться на наши каналы:</b>\n\n"
            "После подписки нажми кнопку ✅"
        )
        kb = sub_check_keyboard(not_subscribed)

        if isinstance(event, Message):
            await event.answer(text, reply_markup=kb, parse_mode="HTML")
        elif isinstance(event, CallbackQuery):
            try:
                await event.message.edit_text(text, reply_markup=kb, parse_mode="HTML")
            except Exception:
                await event.message.answer(text, reply_markup=kb, parse_mode="HTML")
            await event.answer()

        return
