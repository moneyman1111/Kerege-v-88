import os
import hmac
import hashlib
import aiohttp
from datetime import datetime, timedelta, timezone
from dotenv import load_dotenv
load_dotenv()

TRIBUTE_TOKEN = os.getenv("TRIBUTE_TOKEN", "")
TRIBUTE_WEBHOOK_SECRET = os.getenv("TRIBUTE_WEBHOOK_SECRET", "")

# Tribute subscription tier mapping
TRIBUTE_TIER_MAP = {
    "trial":   "trial",
    "starter": "starter",
    "pro":     "pro",
    "ultra":   "ultra",
    "premium": "premium",
}

# Interval in minutes per tier (used by scheduler)
TIER_INTERVALS = {
    "starter": 40,
    "pro":     20,
    "ultra":   15,
    "premium": 5,
    "trial":   20,  # PRO-level during trial
}

TRIAL_LEAD_LIMIT = 10       # Max AI cover letters during PRO trial
TRIAL_DURATION_HOURS = 12  # PRO trial: 12 hours
STARTER_TRIAL_HOURS  = 24  # Starter trial: 24 hours


def verify_tribute_signature(payload_body: bytes, signature: str) -> bool:
    """Verify that the webhook came from Tribute using HMAC-SHA256."""
    if not TRIBUTE_WEBHOOK_SECRET:
        return True  # Skip verification in dev mode
    expected = hmac.new(
        TRIBUTE_WEBHOOK_SECRET.encode(),
        payload_body,
        hashlib.sha256
    ).hexdigest()
    return hmac.compare_digest(expected, signature)

async def check_subscription_status(user_data: dict):
    """Check if user has active access. Returns (is_active, tier)."""
    sub_status = user_data.get("sub_status", "inactive")
    sub_tier = user_data.get("sub_tier", "trial")
    trial_start_str = user_data.get("trial_start")
    card_bound = user_data.get("card_bound", False)

    # 1. Paid subscriptions (all tiers)
    if sub_status == "active" and sub_tier in ("starter", "pro", "ultra", "premium"):
        return True, sub_tier

    # 2. 24-hour PRO trial (requires card_bound = True)
    if sub_tier == "trial" and card_bound and sub_status == "active":
        if trial_start_str:
            try:
                trial_start = datetime.fromisoformat(trial_start_str.replace("Z", "+00:00"))
                trial_expiry = trial_start + timedelta(hours=TRIAL_DURATION_HOURS)
                if datetime.now(timezone.utc) < trial_expiry:
                    return True, "pro"  # Trial gives PRO access
                else:
                    return False, "trial_expired"
            except ValueError:
                return True, "pro"
        return True, "pro"

    # 3. Inactive / no card bound
    return False, sub_tier

async def handle_tribute_webhook(payload: dict, db_update_fn) -> str:
    """
    Process incoming Tribute webhook events.
    db_update_fn: async callable(tg_id, data_dict) — updates user in Supabase.
    Returns a status string for logging.
    """
    event_type = payload.get("type") or payload.get("event")
    # Tribute uses 'metadata.telegram_id' or 'subscriber.telegram_id'
    subscriber = payload.get("subscriber", {})
    tg_id = (
        payload.get("metadata", {}).get("telegram_id")
        or subscriber.get("telegram_id")
        or payload.get("telegram_id")
    )

    if not tg_id:
        return "no_tg_id"

    tg_id = int(tg_id)

    if event_type in ("subscription.trial_started", "trial_started", "subscription.created"):
        # Determine trial type from plan name or metadata
        plan_name = payload.get("plan", {}).get("name", "").lower()
        metadata_trial = payload.get("metadata", {}).get("trial_type", "")
        # "lite" → starter 3d, "pro" → pro 24h; default to starter
        if "pro" in plan_name or "pro" in metadata_trial or "speed" in plan_name:
            trial_tier = "pro"
            trial_hours = TRIAL_DURATION_HOURS  # 12h for PRO
        else:
            trial_tier = "starter"
            trial_hours = STARTER_TRIAL_HOURS  # 24h for Starter

        now = datetime.now(timezone.utc)
        await db_update_fn(tg_id, {
            "card_bound": True,
            "sub_status": "active",
            "sub_tier": trial_tier,
            "trial_start": now.isoformat(),
            "trial_expires_at": (now + timedelta(hours=trial_hours)).isoformat(),
            "trial_leads_count": 0,
        })
        return f"trial_activated:{trial_tier}:{trial_hours}h"


    elif event_type in ("subscription.activated", "subscription.renewed", "payment.succeeded"):
        tier_raw = payload.get("plan", {}).get("name", "starter").lower()
        tier = TRIBUTE_TIER_MAP.get(tier_raw, "starter")
        await db_update_fn(tg_id, {
            "card_bound": True,
            "sub_status": "active",
            "sub_tier": tier,
        })
        return f"subscription_activated:{tier}"

    elif event_type in ("subscription.cancelled", "subscription.expired", "subscription.failed"):
        await db_update_fn(tg_id, {
            "sub_status": "inactive",
        })
        return "subscription_deactivated"

    return f"unhandled_event:{event_type}"
