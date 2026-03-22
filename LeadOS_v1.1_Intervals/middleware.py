import os
from aiogram import BaseMiddleware
from aiogram.types import Message, CallbackQuery
from aiogram.fsm.context import FSMContext
from typing import Callable, Dict, Any, Awaitable
from database import get_user_by_tg_id
from i18n import TEXTS

ONBOARDING_CALLBACK_PREFIXES = ("lang_", "niche_", "plat_")

# Admin IDs from .env — bypass all subscription checks, get pro tier
ADMIN_IDS = set(
    int(x.strip()) for x in os.getenv("ADMIN_IDS", "").split(",") if x.strip().isdigit()
)

class SubscriptionMiddleware(BaseMiddleware):
    async def __call__(
        self,
        handler: Callable[[Message, Dict[str, Any]], Awaitable[Any]],
        event: Message | CallbackQuery,
        data: Dict[str, Any]
    ) -> Any:
        user_id = event.from_user.id

        # 0. Admin bypass — fetch real DB user but override sub fields to PRO
        if user_id in ADMIN_IDS:
            real_user = await get_user_by_tg_id(user_id)
            if real_user:
                real_user["sub_tier"] = "pro"
                real_user["sub_status"] = "active"
                real_user["card_bound"] = True
                data["user"] = real_user
                return await handler(event, data)
            else:
                # No DB record yet — allow /start and all onboarding events through
                if isinstance(event, Message) and event.text and event.text.startswith("/start"):
                    return await handler(event, data)
                if isinstance(event, CallbackQuery) and event.data and any(
                    event.data.startswith(p) for p in ONBOARDING_CALLBACK_PREFIXES
                ):
                    return await handler(event, data)
                state: FSMContext = data.get("state")
                if state:
                    current_state = await state.get_state()
                    if current_state and current_state.startswith("Onboarding:"):
                        return await handler(event, data)
                if isinstance(event, Message):
                    await event.answer("👋 Admin: пройди /start для создания аккаунта в БД.")
                return


        # 1. Always allow /start command
        if isinstance(event, Message) and event.text and event.text.startswith("/start"):
            return await handler(event, data)

        # 2. Always allow onboarding callback buttons
        if isinstance(event, CallbackQuery):
            if event.data and any(event.data.startswith(p) for p in ONBOARDING_CALLBACK_PREFIXES):
                return await handler(event, data)

        # 3. Allow through if user is in onboarding FSM state
        state: FSMContext = data.get("state")
        if state:
            current_state = await state.get_state()
            if current_state is not None and current_state.startswith("Onboarding:"):
                return await handler(event, data)

        # 4. Get user from DB
        user = await get_user_by_tg_id(user_id)

        # 5. Block inactive users — show reminder if onboarding done but no card
        if not user or user.get("sub_status") == "inactive":
            lang = user.get("lang", "EN") if user else "EN"
            tg_id = event.from_user.id if hasattr(event, 'from_user') else 0

            # If user exists but no card → show targeted reminder
            if user and not user.get("card_bound"):
                lite_url  = f"{TRIBUTE_LINK_LITE}?tg_id={tg_id}&trial=lite"
                pro_url   = f"{TRIBUTE_LINK_PRO}?tg_id={tg_id}&trial=pro"
                ultra_url = f"{TRIBUTE_LINK_ULTRA}?tg_id={tg_id}"
                if lang == "RU":
                    msg = (
                        "⏰ *Напоминание!*\n\n"
                        "Вы прошли настройку, но ещё не начали триал.\n"
                        "Выберите тариф и привяжите карту — списаний не будет:\n\n"
                        "⚡ *Lite* — 24ч · RSS платформы · AI cover letters\n"
                        "🔥 *PRO* — 12ч · Upwork + LinkedIn + Indeed · 10 AI откликов\n"
                        "💎 *Ultra* — $50/мес · все платформы + мессенджеры"
                    )
                else:
                    msg = (
                        "⏰ *Reminder!*\n\n"
                        "You completed setup but haven't started your trial yet.\n"
                        "Choose a plan and bind your card — no charges:\n\n"
                        "⚡ *Lite* — 24h · RSS platforms · AI cover letters\n"
                        "🔥 *PRO* — 12h · Upwork + LinkedIn + Indeed · 10 AI pitches\n"
                        "💎 *Ultra* — $50/mo · all platforms + messengers"
                    )
                kb = InlineKeyboardMarkup(inline_keyboard=[
                    [InlineKeyboardButton(
                        text="⚡ Lite 24ч" if lang == "RU" else "⚡ Lite 24h",
                        url=lite_url
                    )],
                    [InlineKeyboardButton(
                        text="🔥 PRO 12ч" if lang == "RU" else "🔥 PRO 12h",
                        url=pro_url
                    )],
                    [InlineKeyboardButton(
                        text="💎 Ultra $50/мес" if lang == "RU" else "💎 Ultra $50/mo",
                        url=ultra_url
                    )],
                ])
                if isinstance(event, Message):
                    await event.answer(msg, reply_markup=kb, parse_mode="Markdown")
                return
            else:
                # No user at all
                if isinstance(event, Message):
                    await event.answer(TEXTS[lang]['upgrade'])
                else:
                    await event.answer(TEXTS[lang]['upgrade'], show_alert=True)
                return



        # 6. Inject user into handler context
        data["user"] = user
        return await handler(event, data)
