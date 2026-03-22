import os
import asyncio
import json
from dotenv import load_dotenv
load_dotenv()

from aiohttp import web
from aiogram import Bot, Dispatcher, types, F, BaseMiddleware
from aiogram.filters import Command
from aiogram.fsm.context import FSMContext
from aiogram.fsm.state import State, StatesGroup
from aiogram.types import InlineKeyboardMarkup, InlineKeyboardButton, Message, CallbackQuery, ReplyKeyboardMarkup, KeyboardButton, ReplyKeyboardRemove
from typing import Callable, Dict, Any, Awaitable
from i18n import TEXTS
from database import create_or_update_user, create_stream, get_user_by_tg_id, toggle_pause
from scheduler import job_checker
from middleware import SubscriptionMiddleware
from tribute_service import handle_tribute_webhook, verify_tribute_signature

# ── Configuration ──────────────────────────────────────────────
BOT_TOKEN = os.getenv("BOT_TOKEN")
TRIBUTE_LINK = os.getenv("TRIBUTE_LINK", "")
TRIBUTE_LINK_LITE  = os.getenv("TRIBUTE_LINK_LITE",  TRIBUTE_LINK)
TRIBUTE_LINK_PRO   = os.getenv("TRIBUTE_LINK_PRO",   TRIBUTE_LINK)
TRIBUTE_LINK_ULTRA = os.getenv("TRIBUTE_LINK_ULTRA", TRIBUTE_LINK)
WEBHOOK_PORT = int(os.getenv("WEBHOOK_PORT", "8080"))

bot = Bot(token=BOT_TOKEN)
dp = Dispatcher()

# ── Middleware ──────────────────────────────────────────────────
dp.message.middleware(SubscriptionMiddleware())
dp.callback_query.middleware(SubscriptionMiddleware())

# ── Onboarding States ───────────────────────────────────────────
NICHES = [
    "IT/Dev", "Web Development", "Mobile Dev", "AI/ML",
    "Design", "UI/UX", "Video/Motion",
    "Marketing", "SEO/SEM", "Copywriting",
    "Sales", "Lead Generation", "Customer Support",
    "Writing", "Translation", "Content Creation",
    "Consulting", "Finance/Accounting",
]
PLATFORMS = ["We Work Remotely", "Remote OK", "Habr Freelance", "Freelancer.com", "PeoplePerHour"]

class Onboarding(StatesGroup):
    language  = State()
    niche     = State()
    keywords  = State()
    portfolio = State()

# ── Helpers ─────────────────────────────────────────────────────
def get_multi_select_kb(options, selected, lang, prefix):
    buttons = []
    for opt in options:
        text = f"✅ {opt}" if opt in selected else opt
        buttons.append([InlineKeyboardButton(text=text, callback_data=f"{prefix}_{opt}")])
    if selected:
        buttons.append([InlineKeyboardButton(text=TEXTS[lang]['done'], callback_data=f"{prefix}_done")])
    return InlineKeyboardMarkup(inline_keyboard=buttons)

# ── Playbook text ───────────────────────────────────────────────
PLAYBOOK_RU = """📘 *LeadOS Playbook: Как закрывать сделки на автомате*

*1. Настройка «Радара»* 🎯
Пиши точные ключи: не «Python», а «Python Django Backend» или «Telegram Bot Developer». Чем точнее — тем меньше мусора.
Портфолио: загрузи кейсы, стек, ссылки — ИИ выберет нужное под каждый заказ.

*2. Стратегия тест-драйва* ⚡
• *Lite 24ч* — знакомство, RSS-биржи
• *PRO 12ч* — жирные заказы с Upwork, LinkedIn + AI-отклик
💡 Активируй PRO утром — это пик активности на биржах!

*3. Тарифы и скорость* 🚀
• *Starter $25* — Твой личный скаут. Прочёсывает бесплатные биржи 24/7 и присылает прямые ссылки. Пиши отклики сам и сохраняй 100% контроля. Обновление каждые 40 мин.
• *Pro $35* — Твой полноценный отдел продаж. Бот находит лучшие заказы на элитных биржах (Upwork/LinkedIn) и готовит за тебя идеальный Cover Letter на базе твоего портфолио. Обновление каждые 20 мин.
• *Ultra $50* — каждые 15 мин + Telegram/Discord/Slack
• *Premium $80* — каждые 5 мин, первый везде

*4. Искусство ИИ-отклика* 🤖 _(PRO+)_
Получил уведомление → скопируй cover letter → добавь свои 10% → отправляй. Первый отклик = 80% внимания.

*5. Кнопка «⏸ Пауза»*
Завален заказами? Нажми паузу — токены не тратятся.

*FAQ:* Нет заказов? → расширь ключевые слова. Отмена → через Tribute.

💡 _Откликайся на 5–10 лидов в день. С LeadOS это займёт 15 минут._"""

PLAYBOOK_EN = """📘 *LeadOS Playbook: Close Deals on Autopilot*

*1. Configure Your Radar* 🎯
Use specific keywords: not just «Python», but «Python Django Backend» or «Telegram Bot Developer».
Portfolio: add your cases, stack, links — AI picks the right ones per job.

*2. Trial Strategy* ⚡
• *Lite 24h* — get familiar, RSS boards
• *PRO 12h* — premium jobs from Upwork, LinkedIn + AI cover letter
💡 Activate PRO in the morning — peak activity time!

*3. Tiers & Speed* 🚀
• *Starter $25* — Your personal scout. Scans free job boards 24/7 and sends direct links. Write your own pitches and keep 100% control. Updates every 40 min.
• *Pro $35* — Your full sales department. Finds premium jobs on Upwork/LinkedIn AND writes a perfect Cover Letter based on your portfolio. Updates every 20 min.
• *Ultra $50* — every 15 min + Telegram/Discord/Slack monitoring
• *Premium $80* — every 5 min, first everywhere

*4. AI Cover Letter* 🤖 _(PRO+ only)_
Got a lead → copy the AI pitch → add your 10% touch → send. First reply = 80% of attention.

*5. ⏸ Pause Button*
Too many orders? Hit Pause — no tokens spent.

*FAQ:* No jobs? → expand keywords. Cancel → via Tribute bot.

💡 _Apply to 5–10 leads/day. With LeadOS it takes 15 minutes._"""



def get_main_menu(lang: str = "EN") -> ReplyKeyboardMarkup:
    """Persistent bottom keyboard for regular users (no Find Jobs)."""
    if lang == "RU":
        buttons = [
            [KeyboardButton(text="📖 Инструкция"), KeyboardButton(text="👤 Профиль")],
            [KeyboardButton(text="⏸ Пауза / ▶️ Старт")],
        ]
    else:
        buttons = [
            [KeyboardButton(text="📖 Playbook"), KeyboardButton(text="👤 Profile")],
            [KeyboardButton(text="⏸ Pause / ▶️ Resume")],
        ]
    return ReplyKeyboardMarkup(keyboard=buttons, resize_keyboard=True)


def get_admin_menu(lang: str = "EN") -> ReplyKeyboardMarkup:
    """Admin menu includes Find Jobs for manual /check."""
    if lang == "RU":
        buttons = [
            [KeyboardButton(text="📖 Инструкция"), KeyboardButton(text="👤 Профиль")],
            [KeyboardButton(text="🔍 Найти заказы"), KeyboardButton(text="⏸ Пауза / ▶️ Старт")],
        ]
    else:
        buttons = [
            [KeyboardButton(text="📖 Playbook"), KeyboardButton(text="👤 Profile")],
            [KeyboardButton(text="🔍 Find Jobs"), KeyboardButton(text="⏸ Pause / ▶️ Resume")],
        ]
    return ReplyKeyboardMarkup(keyboard=buttons, resize_keyboard=True)


# ── /playbook (/help) ────────────────────────────────────────────
@dp.message(Command("playbook", "help"))
async def cmd_playbook(message: types.Message, user: dict):
    lang = user.get("lang", "EN") if user else "EN"
    text = PLAYBOOK_RU if lang == "RU" else PLAYBOOK_EN
    await message.answer(text, parse_mode="Markdown", reply_markup=get_main_menu(lang))


# ── /start ──────────────────────────────────────────────────────
@dp.message(Command("start"))
async def cmd_start(message: types.Message, state: FSMContext):
    # Show playbook BEFORE language/onboarding so user knows what to fill
    intro = (
        "👋 Добро пожаловать в *LeadOS* — твой ИИ-отдел продаж!\n\n"
        "Перед настройкой прочитай короткую инструкцию — она поможет заполнить "
        "профиль правильно и получить максимум от бота.\n\n"
        + PLAYBOOK_RU +
        "\n\n*Готов? Выбери язык и начнём:*"
    )
    intro_en = (
        "👋 Welcome to *LeadOS* — your AI sales department!\n\n"
        "Before setup, read the short guide — it'll help you fill in your profile "
        "correctly and get the most from the bot.\n\n"
        + PLAYBOOK_EN +
        "\n\n*Ready? Choose your language:*"
    )
    kb = InlineKeyboardMarkup(inline_keyboard=[[
        InlineKeyboardButton(text="English 🇺🇸", callback_data="lang_EN"),
        InlineKeyboardButton(text="Русский 🇷🇺", callback_data="lang_RU")
    ]])
    # Send combined intro (use RU+EN or just let them pick after seeing it)
    await message.answer(intro_en, parse_mode="Markdown", reply_markup=kb)
    await state.set_state(Onboarding.language)

# ── Language ────────────────────────────────────────────────────
@dp.callback_query(Onboarding.language, F.data.startswith("lang_"))
async def process_language(callback: types.CallbackQuery, state: FSMContext):
    lang = callback.data.split("_")[1]
    await state.update_data(lang=lang, selected_niches=[])
    await callback.message.edit_text(
        TEXTS[lang]['select_spec'],
        reply_markup=get_multi_select_kb(NICHES, [], lang, "niche")
    )
    await state.set_state(Onboarding.niche)
    await callback.answer()

# ── Niche ───────────────────────────────────────────────────────
@dp.callback_query(Onboarding.niche, F.data.startswith("niche_"))
async def process_niche(callback: types.CallbackQuery, state: FSMContext):
    data = await state.get_data()
    selected = data.get('selected_niches', [])
    lang = data.get('lang', 'EN')

    if callback.data == "niche_done":
        await callback.message.edit_text(TEXTS[lang]['input_keywords'])
        await state.set_state(Onboarding.keywords)
        await callback.answer()
        return

    niche = "_".join(callback.data.split("_")[1:])
    if niche in selected:
        selected.remove(niche)
    elif len(selected) < 5:
        selected.append(niche)
    else:
        await callback.answer("Max 5 niches! / Макс 5 ниш" if len(selected) >= 5 else "")
        return

    await state.update_data(selected_niches=selected)
    await callback.message.edit_reply_markup(
        reply_markup=get_multi_select_kb(NICHES, selected, lang, "niche")
    )
    await callback.answer()

# ── Keywords ─────────────────────────────────────────────────────
@dp.message(Onboarding.keywords)
async def process_keywords(message: types.Message, state: FSMContext):
    keywords = [k.strip() for k in message.text.split(",") if k.strip()]
    # Use all platforms by default — user's tier determines which are active
    from scrapers.scraper_manager import RSS_FEEDS
    all_platforms = list(RSS_FEEDS.keys())
    await state.update_data(keywords=keywords, selected_platforms=all_platforms)
    data = await state.get_data()
    lang = data.get('lang', 'EN')
    await message.answer(TEXTS[lang]['portfolio_setup'])
    await state.set_state(Onboarding.portfolio)


# ── Portfolio → Show Tribute button ──────────────────────────────
@dp.message(Onboarding.portfolio)
async def process_portfolio(message: types.Message, state: FSMContext):
    data = await state.get_data()
    lang = data.get('lang', 'EN')

    # Save user to DB (inactive until card bound)
    user = await create_or_update_user(message.from_user.id, {
        "lang": lang,
        "portfolio_data": message.text,
        "sub_status": "inactive",
        "sub_tier": "trial",
        "card_bound": False,
    })

    # Save search stream
    await create_stream(
        user_id=user['id'],
        keywords=data.get('keywords', []),
        platforms=data.get('selected_platforms', PLATFORMS),
    )

    # Show trial choice: Lite (3d RSS) / PRO (24h all) / Ultra (no trial, direct)
    tg_id = message.from_user.id
    lite_url  = f"{TRIBUTE_LINK_LITE}?tg_id={tg_id}&trial=lite"
    pro_url   = f"{TRIBUTE_LINK_PRO}?tg_id={tg_id}&trial=pro"
    ultra_url = f"{TRIBUTE_LINK_ULTRA}?tg_id={tg_id}"

    hint_ru = (
        "🚀 Рекомендуем 12ч PRO: если хотите найти заказ на Upwork или LinkedIn уже сегодня\n"
        "💡 _рекомендуем начать тест во время работы для максимальной эффективности_"
    )
    hint_en = (
        "🚀 We recommend 12h PRO: find an order on Upwork or LinkedIn today\n"
        "💡 _we recommend starting the test during working hours for maximum efficiency_"
    )

    if lang == 'RU':
        text = (
            "🎉 Настройка завершена!\n\n"
            "*Выберите тариф:*\n\n"
            "⚡ *Lite Trial — 24 часа бесплатно*\n"
            "We Work Remotely · Remote OK · Habr Freelance · Freelancer · PeoplePerHour\n"
            "AI cover letters · обновление каждые 40 мин\n\n"
            "🔥 *PRO Trial — 12 часов бесплатно*\n"
            "Upwork · LinkedIn · Indeed · We Work Remotely · Remote OK\n"
            "AI cover letters · 20 мин · 10 AI откликов\n\n"
            "💎 *Ultra — $50/мес (без триала)*\n"
            "Upwork · LinkedIn · Indeed · Telegram · Discord · Slack · + все RSS\n"
            "Безлимит AI · обновление каждые 15 мин\n\n"
            f"{hint_ru}\n\n"
            "✅ Lite и PRO — карта для верификации, списаний нет"
        )
    else:
        text = (
            "🎉 Setup complete!\n\n"
            "*Choose your plan:*\n\n"
            "⚡ *Lite Trial — 24 hours free*\n"
            "We Work Remotely · Remote OK · Habr · Freelancer · PeoplePerHour\n"
            "AI cover letters · 40-min updates\n\n"
            "🔥 *PRO Trial — 12 hours free*\n"
            "Upwork · LinkedIn · Indeed · We Work Remotely · Remote OK\n"
            "AI cover letters · 20-min updates · 10 AI pitches\n\n"
            "💎 *Ultra — $50/mo (no trial)*\n"
            "Upwork · LinkedIn · Indeed · Telegram · Discord · Slack · + all RSS\n"
            "Unlimited AI · 15-min updates\n\n"
            f"{hint_en}\n\n"
            "✅ Lite & PRO — card for verification only, no charges"
        )

    kb = InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(
            text="⚡ Free 24h Lite Trial" if lang == 'EN' else "⚡ Бесплатный 24ч Lite",
            url=lite_url
        )],
        [InlineKeyboardButton(
            text="🔥 Free 12h PRO Trial" if lang == 'EN' else "🔥 Бесплатный 12ч PRO",
            url=pro_url
        )],
        [InlineKeyboardButton(
            text="💎 Ultra — $50/mo" if lang == 'EN' else "💎 Ultra — $50/мес",
            url=ultra_url
        )],
    ])
    await message.answer(text, reply_markup=kb, parse_mode="Markdown")
    # Show persistent menu - admin gets Find Jobs button
    from middleware import ADMIN_IDS
    is_admin = message.from_user.id in ADMIN_IDS
    menu = get_admin_menu(lang) if is_admin else get_main_menu(lang)
    await message.answer(
        "📁 Главное меню доступно:" if lang == 'RU' else "📁 Main menu is ready:",
        reply_markup=menu
    )
    await state.clear()

# ── Persistent menu button handlers ────────────────────────────
@dp.message(F.text.in_(["📖 Playbook", "📖 Инструкция"]))
async def btn_playbook(message: types.Message, user: dict):
    lang = user.get("lang", "EN")
    text = PLAYBOOK_RU if lang == "RU" else PLAYBOOK_EN
    await message.answer(text, parse_mode="Markdown")

@dp.message(F.text.in_(["👤 Profile", "👤 Профиль"]))
async def btn_profile(message: types.Message, user: dict):
    await cmd_profile(message, user)

@dp.message(F.text.in_(["🔍 Find Jobs", "🔍 Найти заказы"]))
async def btn_find_jobs(message: types.Message, user: dict):
    await cmd_check(message, user)

@dp.message(F.text.in_(["⏸ Pause / ▶️ Resume", "⏸ Пауза / ▶️ Старт"]))
async def btn_pause_resume(message: types.Message, user: dict):
    lang = user.get("lang", "EN")
    new_paused = await toggle_pause(message.from_user.id)
    if new_paused:
        msg = TEXTS[lang].get('paused_msg', '⏸ Бот на паузе. Уведомления остановлены.')
    else:
        msg = TEXTS[lang].get('resumed_msg', '▶️ Бот возобновлён! Заказы снова отслеживаются.')
    await message.answer(msg)

# ── /profile ─────────────────────────────────────────────────────
@dp.message(Command("profile"))
async def cmd_profile(message: types.Message, user: dict):
    lang = user.get("lang", "EN")
    from datetime import datetime, timezone, timedelta
    trial_expires_str = user.get("trial_expires_at") or user.get("trial_start")
    trial_remaining = ""
    if trial_expires_str and user.get("sub_status") == "active":
        try:
            expires = datetime.fromisoformat(trial_expires_str.replace("Z", "+00:00"))
            if user.get("trial_start") and not user.get("trial_expires_at"):
                # Fallback: if only trial_start is saved
                expires = datetime.fromisoformat(trial_expires_str.replace("Z", "+00:00")) + timedelta(hours=24)
            remaining = expires - datetime.now(timezone.utc)
            if remaining.total_seconds() > 0:
                h = int(remaining.total_seconds() // 3600)
                m = int((remaining.total_seconds() % 3600) // 60)
                trial_remaining = f"\n⏳ {'Осталось' if lang == 'RU' else 'Trial remaining'}: {h}ч {m}м" if lang == 'RU' else f"\n⏳ Trial remaining: {h}h {m}m"
            else:
                trial_remaining = f"\n⚠️ {'Триал истёк' if lang == 'RU' else 'Trial expired'}"
        except Exception:
            pass

    tier = user.get('sub_tier', '—')
    tier_emoji = {'starter': '⚡', 'pro': '🔥', 'ultra': '💎', 'premium': '👑'}.get(tier, '📋')
    trial_leads = user.get('trial_leads_count', 0)
    trial_line  = f"\n🤖 AI откликов: {trial_leads}/10" if tier in ('starter', 'pro') and user.get('sub_status') == 'active' else ""

    is_paused = user.get("is_paused", False)
    pause_btn_text = TEXTS[lang].get('resume_btn', '▶️ Resume') if is_paused else TEXTS[lang].get('pause_btn', '⏸ Pause')
    paused_label = "\n⏸ Bot is PAUSED" if is_paused else ""

    if lang == 'RU':
        text = (
            f"👤 *Профиль*\n"
            f"{tier_emoji} Тариф: {tier.upper()}\n"
            f"Статус: {'Активен ✅' if user.get('sub_status') == 'active' else 'Неактивен ❌'}\n"
            f"Карта: {'Привязана ✅' if user.get('card_bound') else 'Не привязана ❌'}"
            f"{trial_remaining}{trial_line}{paused_label}\n\n"
            f"📋 Команды:\n"
            f"/check — найти вакансии сейчас\n"
            f"/profile — этот профиль"
        )
    else:
        text = (
            f"👤 *Profile*\n"
            f"{tier_emoji} Tier: {tier.upper()}\n"
            f"Status: {'Active ✅' if user.get('sub_status') == 'active' else 'Inactive ❌'}\n"
            f"Card: {'Bound ✅' if user.get('card_bound') else 'Not bound ❌'}"
            f"{trial_remaining}{trial_line}{paused_label}\n\n"
            f"📋 Commands:\n"
            f"/check — fetch jobs now\n"
            f"/profile — this profile"
        )

    kb = InlineKeyboardMarkup(inline_keyboard=[[
        InlineKeyboardButton(text=pause_btn_text, callback_data="toggle_pause")
    ]])
    await message.answer(text, reply_markup=kb, parse_mode="Markdown")

# ── Pause/Resume callback ─────────────────────────────────────────
@dp.callback_query(F.data == "toggle_pause")
async def cb_toggle_pause(callback: types.CallbackQuery, user: dict):
    lang = user.get("lang", "EN")
    new_paused = await toggle_pause(callback.from_user.id)
    if new_paused:
        await callback.message.edit_text(TEXTS[lang]['paused_msg'])
    else:
        await callback.message.edit_text(TEXTS[lang]['resumed_msg'])
    await callback.answer()

# ── /check — Immediate job fetch (for testing / on-demand) ───────
@dp.message(Command("check"))
async def cmd_check(message: types.Message, user: dict):
    lang = user.get("lang", "EN")
    if user.get("is_paused", False):
        await message.answer(
            "⏸ Бот сейчас на паузе. Отключите паузу в меню, чтобы искать новые вакансии." if lang == 'RU'
            else "⏸ The bot is currently paused. Resume it in the menu to find new jobs."
        )
        return
    # Tier-based search duration (seconds)
    TIER_SEARCH_TIMEOUT = {
        'trial':   60,
        'starter': 60,
        'pro':     120,
        'ultra':   180,
        'premium': 300,
    }

    from scrapers.scraper_manager import ScraperManager
    from database import get_active_streams
    from tribute_service import check_subscription_status

    is_active, tier = await check_subscription_status(user)
    if not is_active:
        await message.answer("⚠️ Триал не активирован. Сначала привяжи карту.")
        return

    SEARCH_TIMEOUT = TIER_SEARCH_TIMEOUT.get(tier, 60)
    timeout_min = SEARCH_TIMEOUT // 60
    if lang == 'RU':
        await message.answer(f"🔍 Запускаю поиск вакансий... Тариф {tier.upper()} — поиск до {timeout_min} мин.")
    else:
        await message.answer(f"🔍 Searching for jobs... Tier {tier.upper()} — search up to {timeout_min} min.")

    streams = await get_active_streams()
    user_streams = [s for s in streams if s['users']['id'] == user['id']]

    if not user_streams:
        await message.answer("⚠️ Нет активных потоков поиска. Пройди /start заново.")
        return

    sm = ScraperManager()
    from ai_service import generate_pitch
    from database import lead_exists, insert_lead
    portfolio = user.get("portfolio_data", "")
    found = 0

    async def _do_search():
        nonlocal found
        for stream in user_streams:
            keywords = stream.get('keywords', [])
            platforms = stream.get('platforms', [])
            jobs = await sm.get_jobs_for_stream(platforms, keywords, tier)
            new_jobs = []
            for job in jobs:
                if not await lead_exists(job.get('job_hash', '')):
                    new_jobs.append(job)
                if len(new_jobs) >= 5:
                    break

            if not new_jobs:
                continue

            for job in new_jobs:
                # Generate AI cover letter
                pitch_msg = await message.answer("✍️ Генерирую AI cover letter...")
                pitch = await generate_pitch(
                    job_title=job['job_title'],
                    job_desc=job.get('job_desc', job['job_title']),
                    user_portfolio=portfolio,
                    lang=lang
                )
                await pitch_msg.delete()

                # Save to DB so it won't repeat
                await insert_lead(
                    source=job['source'],
                    job_title=job['job_title'],
                    job_desc=job.get('job_desc', ''),
                    job_url=job['job_url'],
                    job_hash=job.get('job_hash', ''),
                    is_premium=job.get('source_type') == 'api',
                    ai_pitch=pitch
                )

                text = TEXTS[lang]['job_alert'].format(
                    title=job['job_title'],
                    budget=job.get('budget', 'N/A'),
                    platform=job['source'],
                    pitch=pitch
                )
                kb = InlineKeyboardMarkup(inline_keyboard=[[
                    InlineKeyboardButton(text=TEXTS[lang]['open_job'], url=job['job_url'])
                ]])
                try:
                    await message.answer(text, reply_markup=kb)
                    found += 1
                except Exception:
                    pass

    # ── Auto-stop: tier-based search duration ───────────────────
    try:
        await asyncio.wait_for(_do_search(), timeout=SEARCH_TIMEOUT)
    except asyncio.TimeoutError:
        # Search automatically stopped after 1 minute
        timeout_msg = (
            f"⏱ Поиск автоматически остановлен через {SEARCH_TIMEOUT} сек. "
            f"Найдено вакансий: {found}."
            if lang == 'RU' else
            f"⏱ Search automatically stopped after {SEARCH_TIMEOUT} s. "
            f"Jobs found: {found}."
        )
        await message.answer(timeout_msg)
        return

    if found == 0:
        await message.answer("😕 По твоим ключевым словам вакансий не найдено. Попробуй другие ключевые слова.")
    else:
        await message.answer(f"✅ Найдено {found} вакансий!")


# ── Tribute Webhook Server ────────────────────────────────────────
async def tribute_webhook_handler(request: web.Request) -> web.Response:
    """Receives Tribute events and activates/deactivates subscriptions."""
    body = await request.read()
    signature = request.headers.get("X-Tribute-Signature", "")

    if not verify_tribute_signature(body, signature):
        return web.Response(status=403, text="Invalid signature")

    try:
        payload = json.loads(body)
    except Exception:
        return web.Response(status=400, text="Invalid JSON")

    from database import create_or_update_user
    result = await handle_tribute_webhook(payload, create_or_update_user)
    print(f"[Tribute] Event processed: {result}")

    # Notify user in Telegram if trial was activated
    if result == "trial_activated":
        tg_id = (
            payload.get("metadata", {}).get("telegram_id")
            or payload.get("subscriber", {}).get("telegram_id")
            or payload.get("telegram_id")
        )
        if tg_id:
            user = await get_user_by_tg_id(int(tg_id))
            lang = user.get("lang", "EN") if user else "EN"
            try:
                await bot.send_message(int(tg_id), TEXTS[lang]['trial_activated'])
            except Exception as e:
                print(f"[Tribute] Failed to notify user {tg_id}: {e}")

    return web.Response(status=200, text="OK")

async def start_webhook_server():
    app = web.Application()
    app.router.add_post("/tribute/webhook", tribute_webhook_handler)
    runner = web.AppRunner(app)
    await runner.setup()
    site = web.TCPSite(runner, "0.0.0.0", WEBHOOK_PORT)
    await site.start()
    print(f"[Webhook] Server listening on port {WEBHOOK_PORT}")

# ── Main ──────────────────────────────────────────────────────────
async def main():
    await start_webhook_server()
    asyncio.create_task(job_checker(bot))
    print("[Bot] Starting polling...")
    await dp.start_polling(bot)

if __name__ == "__main__":
    asyncio.run(main())
