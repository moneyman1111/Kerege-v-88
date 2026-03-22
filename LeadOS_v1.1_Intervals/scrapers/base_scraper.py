import hashlib

class BaseScraper:
    def __init__(self, platform_name: str, is_premium: bool = False):
        self.platform_name = platform_name
        self.is_premium = is_premium

    def generate_job_hash(self, title: str, url: str) -> str:
        return hashlib.md5(f"{title}{url}".encode()).hexdigest()

    async def fetch_jobs(self, keywords: list) -> list:
        raise NotImplementedError("Subclasses must implement fetch_jobs method")
