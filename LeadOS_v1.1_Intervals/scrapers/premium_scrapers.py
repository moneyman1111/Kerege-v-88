"""
Premium Scrapers: Apify (Upwork) + RapidAPI JSearch (LinkedIn, Indeed, Glassdoor)
Requires: APIFY_API_KEY, RAPIDAPI_KEY in .env
"""
import os
import asyncio
import aiohttp
from typing import List, Dict
import feedparser

APIFY_API_KEY = os.getenv("APIFY_API_KEY", "")
RAPIDAPI_KEY = os.getenv("RAPIDAPI_KEY", "")

# Global rate limiter — max 3 concurrent premium API calls
_api_semaphore = asyncio.Semaphore(3)


async def _apify_run_actor(actor_id: str, run_input: dict, timeout: int = 90) -> List[dict]:
    """Run an Apify actor and return dataset results."""
    if not APIFY_API_KEY:
        return []
    async with _api_semaphore:
        async with aiohttp.ClientSession() as session:
            # Start actor run
            run_url = f"https://api.apify.com/v2/acts/{actor_id}/runs?token={APIFY_API_KEY}"
            try:
                async with session.post(run_url, json=run_input, timeout=aiohttp.ClientTimeout(total=30)) as resp:
                    if resp.status not in (200, 201):
                        print(f"[Apify] Failed to start {actor_id}: HTTP {resp.status}")
                        return []
                    run_data = await resp.json()
                    run_id = run_data.get("data", {}).get("id")
                    if not run_id:
                        return []
            except Exception as e:
                print(f"[Apify] Start error: {e}")
                return []

            # Poll for completion (max timeout seconds)
            for _ in range(timeout // 5):
                await asyncio.sleep(5)
                status_url = f"https://api.apify.com/v2/actor-runs/{run_id}?token={APIFY_API_KEY}"
                try:
                    async with session.get(status_url) as st:
                        status = (await st.json()).get("data", {}).get("status", "")
                        if status == "SUCCEEDED":
                            break
                        elif status in ("FAILED", "ABORTED", "TIMED-OUT"):
                            print(f"[Apify] Run {run_id} ended with status: {status}")
                            return []
                except Exception:
                    pass

            # Fetch results
            dataset_url = f"https://api.apify.com/v2/actor-runs/{run_id}/dataset/items?token={APIFY_API_KEY}"
            try:
                async with session.get(dataset_url, timeout=aiohttp.ClientTimeout(total=15)) as data_resp:
                    if data_resp.status != 200:
                        return []
                    return await data_resp.json()
            except Exception as e:
                print(f"[Apify] Dataset error: {e}")
                return []


class UpworkScraper:
    """Fetches jobs from Upwork via Apify actor (getdataforme/upwork-actor)."""
    SOURCE = "Upwork"
    SOURCE_TYPE = "api"

    async def fetch_jobs(self, keywords: List[str]) -> List[Dict]:
        if not APIFY_API_KEY:
            return []
        query = " ".join(keywords[:3])
        print(f"[Upwork/Apify] Searching: {query}")
        raw = await _apify_run_actor("getdataforme/upwork-actor", {
            "searchQuery": query,
            "maxItems": 10,
        })
        jobs = []
        for item in raw:
            title = item.get("title") or item.get("jobTitle", "")
            url = item.get("url") or item.get("jobUrl", "")
            if not title:
                continue
            jobs.append({
                "job_title": title,
                "job_desc": item.get("description", "")[:500],
                "job_url": url,
                "budget": item.get("budget") or item.get("hourlyRate", "N/A"),
                "source": self.SOURCE,
                "source_type": self.SOURCE_TYPE,
                "job_hash": str(hash(title + url)),
            })
        return jobs


class IndeedScraper:
    """Fetches Indeed jobs via JSearch RapidAPI (same key as LinkedIn)."""
    SOURCE = "Indeed"
    SOURCE_TYPE = "api"
    API_URL = "https://jsearch.p.rapidapi.com/search"

    async def fetch_jobs(self, keywords: List[str]) -> List[Dict]:
        if not RAPIDAPI_KEY:
            return []
        query = " ".join(keywords[:3]) + " remote"
        print(f"[Indeed/JSearch] Searching: {query}")
        async with _api_semaphore:
            async with aiohttp.ClientSession() as session:
                headers = {
                    "X-RapidAPI-Key": RAPIDAPI_KEY,
                    "X-RapidAPI-Host": "jsearch.p.rapidapi.com",
                }
                params = {
                    "query": query,
                    "num_pages": "1",
                    "date_posted": "week",
                    "employment_types": "CONTRACTOR,PART_TIME,FULLTIME",
                }
                try:
                    async with session.get(
                        self.API_URL, headers=headers, params=params,
                        timeout=aiohttp.ClientTimeout(total=20)
                    ) as resp:
                        if resp.status != 200:
                            print(f"[Indeed/JSearch] HTTP {resp.status}")
                            return []
                        data = await resp.json()
                except Exception as e:
                    print(f"[Indeed/JSearch] Error: {e}")
                    return []

        jobs = []
        for item in data.get("data", [])[:10]:
            title = item.get("job_title", "")
            if not title:
                continue
            jobs.append({
                "job_title": title,
                "job_desc": item.get("job_description", "")[:500],
                "job_url": item.get("job_apply_link") or item.get("job_google_link", ""),
                "budget": item.get("job_salary_currency", "") + " " + str(item.get("job_min_salary") or "N/A"),
                "source": self.SOURCE,
                "source_type": self.SOURCE_TYPE,
                "job_hash": str(hash(title + item.get("job_id", ""))),
            })
        return jobs


class LinkedInScraper:
    """Fetches LinkedIn jobs via JSearch RapidAPI."""
    SOURCE = "LinkedIn"
    SOURCE_TYPE = "api"
    API_URL = "https://jsearch.p.rapidapi.com/search"

    async def fetch_jobs(self, keywords: List[str]) -> List[Dict]:
        if not RAPIDAPI_KEY:
            return []
        query = " ".join(keywords[:3])
        print(f"[LinkedIn/JSearch] Searching: {query}")
        async with _api_semaphore:
            async with aiohttp.ClientSession() as session:
                headers = {
                    "X-RapidAPI-Key": RAPIDAPI_KEY,
                    "X-RapidAPI-Host": "jsearch.p.rapidapi.com",
                }
                params = {
                    "query": query,
                    "num_pages": "1",
                    "date_posted": "week",
                }
                try:
                    async with session.get(
                        self.API_URL, headers=headers, params=params,
                        timeout=aiohttp.ClientTimeout(total=20)
                    ) as resp:
                        if resp.status != 200:
                            print(f"[LinkedIn/JSearch] HTTP {resp.status}")
                            return []
                        data = await resp.json()
                except Exception as e:
                    print(f"[LinkedIn/JSearch] Error: {e}")
                    return []

        jobs = []
        for item in data.get("data", [])[:10]:
            title = item.get("job_title", "")
            if not title:
                continue
            employer = item.get("employer_name", "")
            jobs.append({
                "job_title": f"{title} @ {employer}" if employer else title,
                "job_desc": item.get("job_description", "")[:500],
                "job_url": item.get("job_apply_link") or item.get("job_google_link", ""),
                "budget": "N/A",
                "source": self.SOURCE,
                "source_type": self.SOURCE_TYPE,
                "job_hash": str(hash(title + item.get("job_id", ""))),
            })
        return jobs


class FreelancerAPIScraper:
    """Fetches projects from Freelancer.com via their official public REST API (no key required)."""
    SOURCE = "Freelancer.com"
    SOURCE_TYPE = "api"
    API_URL = "https://www.freelancer.com/api/projects/0.1/projects/active/"

    async def fetch_jobs(self, keywords: List[str]) -> List[Dict]:
        # Filter out long portfolio texts that might have slipped into keywords
        valid_kw = [k for k in keywords if len(k) < 30]
        if not valid_kw:
            return []
            
        # Freelancer API works best with a single strong keyword 
        query = valid_kw[0]
        print(f"[Freelancer.com/API] Searching: {query}")
        async with _api_semaphore:
            async with aiohttp.ClientSession() as session:
                params = {
                    "query": query,
                    "job_details": "true",
                    "full_description": "true",
                    "compact": "false",
                    "limit": 15,
                }
                headers = {
                    "User-Agent": "LeadOS/1.0",
                    "freelancer-oauth-v1": "",  # empty = public read-only access
                }
                try:
                    async with session.get(
                        self.API_URL, params=params, headers=headers,
                        timeout=aiohttp.ClientTimeout(total=20)
                    ) as resp:
                        if resp.status != 200:
                            print(f"[Freelancer.com/API] HTTP {resp.status}")
                            return []
                        data = await resp.json()
                except Exception as e:
                    print(f"[Freelancer.com/API] Error: {e}")
                    return []

        import html as html_lib
        jobs = []
        projects = data.get("result", {}).get("projects", [])
        for p in projects:
            title = html_lib.unescape(p.get("title", ""))
            pid = p.get("id", "")
            url = f"https://www.freelancer.com/projects/{p.get('seo_url', pid)}"
            desc = html_lib.unescape(p.get("description", ""))[:500]
            # Extract budget
            budget_data = p.get("budget", {})
            bmin = budget_data.get("minimum")
            bmax = budget_data.get("maximum")
            currency = p.get("currency", {}).get("sign", "$")
            if bmin and bmax:
                budget = f"{currency}{bmin}–{bmax}"
            elif bmin:
                budget = f"{currency}{bmin}+"
            else:
                budget = "N/A"

            if not title:
                continue
            jobs.append({
                "job_title": title,
                "job_desc": desc,
                "job_url": url,
                "budget": budget,
                "source": self.SOURCE,
                "source_type": self.SOURCE_TYPE,
                "job_hash": str(hash(str(pid) + title)),
            })
        return jobs
