import feedparser
import aiohttp
from scrapers.base_scraper import BaseScraper

class RSSScraper(BaseScraper):
    def __init__(self, platform_name, url):
        # RSS scrapers are FREE in Phase 1
        super().__init__(platform_name, is_premium=False)
        self.url = url

    async def fetch_jobs(self, keywords):
        async with aiohttp.ClientSession() as session:
            try:
                async with session.get(self.url) as response:
                    text = await response.text()
            except Exception:
                return []
        
        feed = feedparser.parse(text)
        jobs = []
        for entry in feed.entries:
            if any(kw.lower() in entry.title.lower() or kw.lower() in entry.description.lower() for kw in keywords):
                job_hash = self.generate_job_hash(entry.title, entry.link)
                jobs.append({
                    'job_hash': job_hash,
                    'job_title': entry.title,
                    'job_desc': entry.description,
                    'job_url': entry.link,
                    'source': self.platform_name,
                    'is_premium': self.is_premium
                })
        return jobs
