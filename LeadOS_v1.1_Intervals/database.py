import os
from dotenv import load_dotenv
load_dotenv()
from supabase import create_client, Client
import uuid
from datetime import datetime, timezone

SUPABASE_URL = os.getenv("SUPABASE_URL", "")
# Use service_role key to bypass RLS (safe for server-side use)
SUPABASE_KEY = os.getenv("SUPABASE_SERVICE_KEY") or os.getenv("SUPABASE_KEY", "")

_supabase_client: Client = None

def get_client() -> Client:
    global _supabase_client
    if _supabase_client is None:
        if not SUPABASE_URL or "your-project-id" in SUPABASE_URL:
            raise RuntimeError("❌ SUPABASE_URL не задан в .env файле!")
        _supabase_client = create_client(SUPABASE_URL, SUPABASE_KEY)
    return _supabase_client


async def get_user_by_tg_id(tg_id: int):
    response = get_client().table("users").select("*").eq("tg_id", tg_id).execute()
    return response.data[0] if response.data else None

async def create_or_update_user(tg_id: int, data: dict):
    user = await get_user_by_tg_id(tg_id)
    if user:
        response = get_client().table("users").update(data).eq("tg_id", tg_id).execute()
        return response.data[0]
    else:
        # Set initial last_check_at for new users
        if "last_check_at" not in data:
            data["last_check_at"] = datetime.now(timezone.utc).isoformat()
        response = get_client().table("users").insert({"tg_id": tg_id, **data}).execute()
        return response.data[0]

async def update_user_subscription(tg_id: int, tier: str, status: str, card_bound: bool = False):
    data = {
        "sub_tier": tier,
        "sub_status": status,
        "card_bound": card_bound
    }
    response = get_client().table("users").update(data).eq("tg_id", tg_id).execute()
    return response.data[0]

async def update_user_last_check_at(user_id: str):
    response = get_client().table("users").update({"last_check_at": datetime.now(timezone.utc).isoformat()}).eq("id", user_id).execute()
    return response.data[0]

async def create_stream(user_id: str, keywords: list, platforms: list, active: bool = True):
    response = get_client().table("streams").insert({
        "user_id": user_id,
        "keywords": keywords,
        "platforms": platforms,
        "active": active
    }).execute()
    return response.data[0]

async def get_active_streams():
    response = get_client().table("streams").select("*, users(*)").eq("active", True).execute()
    return response.data

async def insert_lead(source: str, job_title: str, job_desc: str, job_url: str, job_hash: str, is_premium: bool, ai_pitch: str = None):
    try:
        response = get_client().table("leads").insert({
            "source": source,
            "job_title": job_title,
            "job_desc": job_desc,
            "job_url": job_url,
            "job_hash": job_hash,
            "is_premium": is_premium,
            "ai_pitch": ai_pitch
        }).execute()
        return response.data[0]
    except Exception as e:
        if "duplicate key value violates unique constraint" in str(e):
            return None
        raise e

async def lead_exists(job_hash: str):
    response = get_client().table("leads").select("id").eq("job_hash", job_hash).execute()
    return len(response.data) > 0

async def toggle_pause(tg_id: int) -> bool:
    """Toggle is_paused for user. Returns new is_paused state."""
    user = await get_user_by_tg_id(tg_id)
    if not user:
        return False
    new_state = not user.get("is_paused", False)
    get_client().table("users").update({"is_paused": new_state}).eq("tg_id", tg_id).execute()
    return new_state

async def increment_trial_leads(tg_id: int) -> int:
    """Increment trial_leads_count for trial user. Returns new count."""
    user = await get_user_by_tg_id(tg_id)
    if not user:
        return 0
    count = (user.get("trial_leads_count") or 0) + 1
    get_client().table("users").update({"trial_leads_count": count}).eq("tg_id", tg_id).execute()
    return count
