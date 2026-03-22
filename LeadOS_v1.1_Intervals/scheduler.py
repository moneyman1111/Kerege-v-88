import asyncio
import random
from datetime import datetime, timezone, timedelta
from database import get_active_streams, insert_lead, lead_exists, create_or_update_user, update_user_last_check_at, increment_trial_leads
from scrapers.scraper_manager import ScraperManager
from ai_service import generate_pitch
from tribute_service import check_subscription_status, TRIAL_LEAD_LIMIT, TRIAL_DURATION_HOURS
from i18n import TEXTS
from aiogram import Bot
from aiogram.types import InlineKeyboardMarkup, InlineKeyboardButton

scraper_manager = ScraperManager()

# Tier-based Parsing Intervals (in minutes) — from tribute_service
TIER_INTERVALS = {
    'trial':   40,
    'starter': 40,
    'pro':     20,
    'ultra':   15,
    'premium': 5,
}

class LeadOSScheduler:
    def __init__(self, bot: Bot):
        self.bot = bot

    async def run(self):
        while True:
            try:
                # Fetch all active search streams
                streams = await get_active_streams()
                
                # Group streams by user to avoid multiple checks for the same user in one cycle
                user_streams = {}
                for s in streams:
                    uid = s['users']['id']
                    if uid not in user_streams:
                        user_streams[uid] = {'user': s['users'], 'streams': []}
                    user_streams[uid]['streams'].append(s)

                for uid, data in user_streams.items():
                    user = data['user']
                    
                    # 2. Skip paused users (saves API credits & AI tokens)
                    if user.get("is_paused", False):
                        continue

                    # 3. Access Control & Subscription Check
                    is_active, tier = await check_subscription_status(user)
                    if not is_active:
                        continue

                    # 4. Interval Logic: Check if enough time has passed since last_check_at
                    last_check_at_str = user.get('last_check_at')
                    if last_check_at_str:
                        last_check_at = datetime.fromisoformat(last_check_at_str.replace("Z", "+00:00"))
                        interval_min = TIER_INTERVALS.get(tier, 60)
                        if datetime.now(timezone.utc) < last_check_at + timedelta(minutes=interval_min):
                            # Skip this user for now
                            continue

                    # 4. Processing Streams for the User
                    for stream in data['streams']:
                        platforms = stream.get('platforms', [])
                        keywords = stream.get('keywords', [])
                        
                        if platforms and keywords:
                            # Pass user tier to manager for premium access control
                            leads = await scraper_manager.get_jobs_for_stream(platforms, keywords, tier)
                            
                            for lead in leads:
                                if not await lead_exists(lead['job_hash']):
                                    # AI Pitch Generation — check trial lead limit
                                    is_trial = user.get("sub_tier") == "trial"
                                    trial_leads_used = user.get("trial_leads_count") or 0
                                    lang = user.get('lang', 'EN')

                                    pitch = None  # None = starter, no AI
                                    if tier in ['pro', 'ultra', 'premium']:
                                        # Full paid PRO+ tier — unlimited AI
                                        try:
                                            pitch = await generate_pitch(
                                                job_title=lead['job_title'],
                                                job_desc=lead.get('job_desc', lead['job_title']),
                                                user_portfolio=user.get('portfolio_data', ''),
                                                lang=lang
                                            )
                                        except Exception:
                                            pitch = "— (AI ошибка)"
                                    elif is_trial and user.get('sub_tier') == 'pro' and trial_leads_used < TRIAL_LEAD_LIMIT:
                                        # PRO trial only — within limit
                                        try:
                                            pitch = await generate_pitch(
                                                job_title=lead['job_title'],
                                                job_desc=lead.get('job_desc', lead['job_title']),
                                                user_portfolio=user.get('portfolio_data', ''),
                                                lang=lang
                                            )
                                            await increment_trial_leads(user['tg_id'])
                                            trial_leads_used += 1
                                        except Exception:
                                            pitch = "— (AI ошибка)"
                                    elif is_trial and trial_leads_used >= TRIAL_LEAD_LIMIT:
                                        # Trial limit reached — calculate hours remaining
                                        trial_start_str = user.get("trial_start")
                                        hours_left = 0
                                        if trial_start_str:
                                            from datetime import datetime, timezone, timedelta
                                            try:
                                                ts = datetime.fromisoformat(trial_start_str.replace("Z", "+00:00"))
                                                expiry = ts + timedelta(hours=TRIAL_DURATION_HOURS)
                                                rem = expiry - datetime.now(timezone.utc)
                                                hours_left = max(0, int(rem.total_seconds() // 3600))
                                            except Exception:
                                                pass
                                        pitch = TEXTS[lang]['trial_limit'].format(hours=hours_left)
                                    
                                    await insert_lead(
                                        source=lead['source'],
                                        job_title=lead['job_title'],
                                        job_desc=lead['job_desc'],
                                        job_url=lead['job_url'],
                                        job_hash=lead['job_hash'],
                                        is_premium=lead.get('is_premium', False),
                                        ai_pitch=pitch or ""
                                    )

                                    lang = user.get('lang', 'EN')
                                    is_starter = (tier == 'starter') or (
                                        is_trial and user.get('sub_tier') == 'starter'
                                    )

                                    if is_starter:
                                        # Starter: no AI block, just job info + upgrade tip
                                        if lang == 'RU':
                                            text = (
                                                f"🚀 *Новая вакансия:* {lead['job_title']}\n"
                                                f"💰 Бюджет: {lead.get('budget', 'N/A')}\n"
                                                f"📍 Источник: {lead['source']}"
                                            )
                                            upgrade_btn = "🚀 PRO: пусть ИИ напишет отклик"
                                        else:
                                            text = (
                                                f"🚀 *New Opportunity:* {lead['job_title']}\n"
                                                f"💰 Budget: {lead.get('budget', 'N/A')}\n"
                                                f"📍 Source: {lead['source']}"
                                            )
                                            upgrade_btn = "🚀 PRO: let AI write your cover letter"

                                        kb = InlineKeyboardMarkup(inline_keyboard=[
                                            [InlineKeyboardButton(text=TEXTS[lang]['open_job'], url=lead['job_url'])],
                                            [InlineKeyboardButton(text=upgrade_btn, url=os.getenv("TRIBUTE_LINK_PRO", os.getenv("TRIBUTE_LINK", "")))],
                                        ])
                                    else:
                                        # PRO+: full message with AI pitch
                                        text = TEXTS[lang]['job_alert'].format(
                                            title=lead['job_title'],
                                            budget=lead.get('budget', 'N/A'),
                                            platform=lead['source'],
                                            pitch=pitch or "— (AI недоступен)"
                                        )
                                        kb = InlineKeyboardMarkup(inline_keyboard=[
                                            [InlineKeyboardButton(text=TEXTS[lang]['open_job'], url=lead['job_url'])]
                                        ])

                                    try:
                                        await self.bot.send_message(user['tg_id'], text, reply_markup=kb, parse_mode="Markdown")
                                    except Exception:
                                        pass
                                
                    # 5. Update last_check_at after processing all streams for this user
                    await update_user_last_check_at(user['id'])
                    
                    # Cool-down between users
                    await asyncio.sleep(random.uniform(2, 5))

            except Exception as e:
                print(f"Scheduler Loop Error: {e}")
                await asyncio.sleep(60)
            
            # Global cycle check interval (shorter than the shortest tier interval)
            await asyncio.sleep(60) # Check every minute for eligible users

async def job_checker(bot: Bot):
    scheduler = LeadOSScheduler(bot)
    await scheduler.run()
