"""
Messenger Scrapers: Telegram (Telethon), Discord (Bot API), Slack (Web API)
Requires: TELEGRAM_API_ID, TELEGRAM_API_HASH, TELEGRAM_CHANNEL_IDS
          DISCORD_BOT_TOKEN, DISCORD_CHANNEL_IDS
          SLACK_BOT_TOKEN, SLACK_CHANNEL_IDS
"""
import os
import asyncio
import aiohttp
from typing import List, Dict

# Config
TG_API_ID = os.getenv("TELEGRAM_API_ID", "")
TG_API_HASH = os.getenv("TELEGRAM_API_HASH", "")
TG_CHANNEL_IDS = [x.strip() for x in os.getenv("TELEGRAM_CHANNEL_IDS", "").split(",") if x.strip()]

DISCORD_BOT_TOKEN = os.getenv("DISCORD_BOT_TOKEN", "")
DISCORD_CHANNEL_IDS = [x.strip() for x in os.getenv("DISCORD_CHANNEL_IDS", "").split(",") if x.strip()]

SLACK_BOT_TOKEN = os.getenv("SLACK_BOT_TOKEN", "")
SLACK_CHANNEL_IDS = [x.strip() for x in os.getenv("SLACK_CHANNEL_IDS", "").split(",") if x.strip()]


def _keyword_match(text: str, keywords: List[str]) -> bool:
    """Check if any keyword is found in text."""
    text_lower = text.lower()
    return any(kw.lower() in text_lower for kw in keywords)


class TelegramScraper:
    """Monitor Telegram channels for job posts using Telethon userbot."""
    SOURCE = "Telegram"
    SOURCE_TYPE = "messenger"

    async def fetch_jobs(self, keywords: List[str]) -> List[Dict]:
        if not TG_API_ID or not TG_API_HASH or not TG_CHANNEL_IDS:
            return []
        try:
            from telethon import TelegramClient
            from telethon.sessions import StringSession
            session_str = os.getenv("TELEGRAM_SESSION_STRING", "")
            client = TelegramClient(StringSession(session_str), int(TG_API_ID), TG_API_HASH)
            await client.connect()
            if not await client.is_user_authorized():
                print("[TG Scraper] Not authorized. Run auth setup first.")
                return []

            jobs = []
            for channel_id in TG_CHANNEL_IDS:
                try:
                    async for msg in client.iter_messages(channel_id, limit=50):
                        text = msg.text or ""
                        if not text or not _keyword_match(text, keywords):
                            continue
                        jobs.append({
                            "job_title": text[:80].replace("\n", " "),
                            "job_desc": text[:500],
                            "job_url": f"https://t.me/{channel_id}/{msg.id}",
                            "budget": "N/A",
                            "source": self.SOURCE,
                            "source_type": self.SOURCE_TYPE,
                            "job_hash": str(hash(f"tg_{channel_id}_{msg.id}")),
                        })
                except Exception as e:
                    print(f"[TG Scraper] Channel {channel_id} error: {e}")
            await client.disconnect()
            return jobs
        except ImportError:
            print("[TG Scraper] Telethon not installed. Run: pip install telethon")
            return []
        except Exception as e:
            print(f"[TG Scraper] Error: {e}")
            return []


class DiscordScraper:
    """Fetch messages from Discord channels using Bot API."""
    SOURCE = "Discord"
    SOURCE_TYPE = "messenger"

    async def fetch_jobs(self, keywords: List[str]) -> List[Dict]:
        if not DISCORD_BOT_TOKEN or not DISCORD_CHANNEL_IDS:
            return []
        jobs = []
        headers = {"Authorization": f"Bot {DISCORD_BOT_TOKEN}"}
        async with aiohttp.ClientSession() as session:
            for channel_id in DISCORD_CHANNEL_IDS:
                url = f"https://discord.com/api/v10/channels/{channel_id}/messages?limit=50"
                async with session.get(url, headers=headers, timeout=aiohttp.ClientTimeout(total=15)) as resp:
                    if resp.status != 200:
                        print(f"[Discord] Channel {channel_id}: HTTP {resp.status}")
                        continue
                    messages = await resp.json()
                    for msg in messages:
                        content = msg.get("content", "")
                        if not content or not _keyword_match(content, keywords):
                            continue
                        msg_id = msg.get("id", "")
                        guild_id = msg.get("guild_id", "")
                        jobs.append({
                            "job_title": content[:80].replace("\n", " "),
                            "job_desc": content[:500],
                            "job_url": f"https://discord.com/channels/{guild_id}/{channel_id}/{msg_id}",
                            "budget": "N/A",
                            "source": self.SOURCE,
                            "source_type": self.SOURCE_TYPE,
                            "job_hash": str(hash(f"discord_{channel_id}_{msg_id}")),
                        })
        return jobs


class SlackScraper:
    """Fetch messages from Slack channels using Web API."""
    SOURCE = "Slack"
    SOURCE_TYPE = "messenger"

    async def fetch_jobs(self, keywords: List[str]) -> List[Dict]:
        if not SLACK_BOT_TOKEN or not SLACK_CHANNEL_IDS:
            return []
        jobs = []
        headers = {"Authorization": f"Bearer {SLACK_BOT_TOKEN}"}
        async with aiohttp.ClientSession() as session:
            for channel_id in SLACK_CHANNEL_IDS:
                url = "https://slack.com/api/conversations.history"
                params = {"channel": channel_id, "limit": 50}
                async with session.get(url, headers=headers, params=params, timeout=aiohttp.ClientTimeout(total=15)) as resp:
                    if resp.status != 200:
                        print(f"[Slack] Channel {channel_id}: HTTP {resp.status}")
                        continue
                    data = await resp.json()
                    if not data.get("ok"):
                        print(f"[Slack] API error: {data.get('error')}")
                        continue
                    for msg in data.get("messages", []):
                        text = msg.get("text", "")
                        if not text or not _keyword_match(text, keywords):
                            continue
                        ts = msg.get("ts", "")
                        jobs.append({
                            "job_title": text[:80].replace("\n", " "),
                            "job_desc": text[:500],
                            "job_url": f"https://slack.com/archives/{channel_id}/p{ts.replace('.', '')}",
                            "budget": "N/A",
                            "source": self.SOURCE,
                            "source_type": self.SOURCE_TYPE,
                            "job_hash": str(hash(f"slack_{channel_id}_{ts}")),
                        })
        return jobs
