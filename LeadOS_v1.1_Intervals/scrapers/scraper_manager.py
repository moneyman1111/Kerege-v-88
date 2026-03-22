"""
ScraperManager — Tier-based scraper factory
Tiers: starter (RSS) → pro (RSS+API) → ultra (pro+Messengers) → premium (all+future)
"""
import asyncio
import feedparser
import hashlib
import html as html_lib
from datetime import datetime, timezone
from typing import List, Dict
import aiohttp

# ── Tier definitions ───────────────────────────────────────────────
TIER_SOURCES = {
    "starter":  ["rss"],
    "pro":      ["rss", "api"],
    "ultra":    ["rss", "api", "messenger"],
    "premium":  ["rss", "api", "messenger"],
    "trial":    ["rss"],
}

# RSS feed URLs
RSS_FEEDS = {
    "We Work Remotely":   "https://weworkremotely.com/remote-jobs.rss",
    "Remote OK":          "https://remoteok.com/remote-jobs.json",
    "Habr Freelance":     "https://freelance.habr.com/tasks.rss",
    "Freelancer.com":     "https://www.freelancer.com/rss.xml",
    "PeoplePerHour":      "https://www.peopleperhour.com/rss",
    "Remotive":           "https://remotive.io/api/remote-jobs?format=rss",
    "Jobicy":             "https://jobicy.com/?feed=job_feed",
    "Authentic Jobs":     "https://authenticjobs.com/feed/",
}


class RSSScraper:
    SOURCE_TYPE = "rss"

    def __init__(self, name: str, url: str):
        self.name = name
        self.url = url

    async def fetch_jobs(self, keywords: List[str]) -> List[Dict]:
        try:
            async with aiohttp.ClientSession() as session:
                headers = {"User-Agent": "LeadOS/1.0 RSS Reader"}
                async with session.get(self.url, timeout=aiohttp.ClientTimeout(total=15), headers=headers) as resp:
                    if resp.status != 200:
                        return []
                    content = await resp.text()

            feed = feedparser.parse(content)
            jobs = []
            for entry in feed.entries[:20]:
                title = entry.get("title", "")
                desc = entry.get("summary") or entry.get("description", "")
                url = entry.get("link", "")
                if not title or not url:
                    continue
                if keywords and not any(kw.lower() in (title + desc).lower() for kw in keywords):
                    continue
                # Decode HTML entities: &iacute; → í, &amp; → &
                title = html_lib.unescape(title)
                desc = html_lib.unescape(desc)
                job_hash = hashlib.md5(url.encode()).hexdigest()
                jobs.append({
                    "job_title": title,
                    "job_desc": desc[:500],
                    "job_url": url,
                    "budget": "N/A",
                    "source": self.name,
                    "source_type": self.SOURCE_TYPE,
                    "job_hash": job_hash,
                    "is_premium": False,
                })
            return jobs
        except Exception as e:
            print(f"[RSS:{self.name}] Error: {e}")
            return []


class ScraperManager:
    def __init__(self):
        self._rss = [RSSScraper(name, url) for name, url in RSS_FEEDS.items()]

    def _get_premium_scrapers(self, platforms: List[str], keywords: List[str]):
        from scrapers.premium_scrapers import UpworkScraper, IndeedScraper, LinkedInScraper, FreelancerAPIScraper
        scrapers = []
        if not platforms or "Upwork" in platforms:
            scrapers.append(UpworkScraper())
        if not platforms or "LinkedIn" in platforms:
            scrapers.append(LinkedInScraper())
        if not platforms or "Indeed" in platforms or "Fiverr" in platforms:
            scrapers.append(IndeedScraper())
        # Always add Freelancer.com API (official, no key needed)
        scrapers.append(FreelancerAPIScraper())
        return scrapers

    def _get_messenger_scrapers(self):
        from scrapers.messenger_scrapers import TelegramScraper, DiscordScraper, SlackScraper
        return [TelegramScraper(), DiscordScraper(), SlackScraper()]

    async def get_jobs_for_stream(
        self, platforms: List[str], keywords: List[str], tier: str = "starter"
    ) -> List[Dict]:
        allowed = TIER_SOURCES.get(tier, ["rss"])
        tasks = []

        # RSS (all tiers)
        if "rss" in allowed:
            rss_scrapers = self._rss
            if platforms:
                rss_scrapers = [s for s in self._rss if s.name in platforms] or self._rss
            for s in rss_scrapers:
                tasks.append(s.fetch_jobs(keywords))

        # Premium API (pro+)
        if "api" in allowed:
            for s in self._get_premium_scrapers(platforms, keywords):
                tasks.append(s.fetch_jobs(keywords))

        # Messengers (ultra+)
        if "messenger" in allowed:
            for s in self._get_messenger_scrapers():
                tasks.append(s.fetch_jobs(keywords))

        results = await asyncio.gather(*tasks, return_exceptions=True)
        jobs = []
        for r in results:
            if isinstance(r, Exception):
                print(f"[ScraperManager] Scraper error: {r}")
                continue
            jobs.extend(r)

        # Deduplicate by job_hash
        seen = set()
        unique = []
        for job in jobs:
            h = job.get("job_hash", "")
            if h and h not in seen:
                seen.add(h)
                unique.append(job)
        return unique
