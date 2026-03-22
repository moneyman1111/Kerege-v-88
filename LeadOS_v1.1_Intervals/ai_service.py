import os
import aiohttp
import json
import html
import asyncio

# ── Gemini API Key Pool ──────────────────────────────────────────────────────
# Primary key + up to 3 fallback keys read from .env
_ALL_KEYS = [k.strip() for k in [
    os.getenv("GEMINI_API_KEY", ""),
    os.getenv("GEMINI_API_KEY_2", ""),
    os.getenv("GEMINI_API_KEY_3", ""),
    os.getenv("GEMINI_API_KEY_4", ""),
] if k.strip()]

# Index of the currently active key (rotates on 429 / quota error)
_current_key_index = 0

GEMINI_URL = "https://generativelanguage.googleapis.com/v1beta/models/gemini-2.5-flash:generateContent"


def _get_active_key() -> str:
    """Return the current active Gemini API key."""
    if not _ALL_KEYS:
        return ""
    return _ALL_KEYS[_current_key_index % len(_ALL_KEYS)]


def _rotate_key() -> bool:
    """
    Rotate to the next available Gemini API key.
    Returns True if a new key is available, False if all keys are exhausted.
    """
    global _current_key_index
    if len(_ALL_KEYS) <= 1:
        return False
    _current_key_index = (_current_key_index + 1) % len(_ALL_KEYS)
    print(f"[AI/Gemini] Rotated to key #{_current_key_index + 1} "
          f"(ending ...{_get_active_key()[-6:]})")
    return True


async def generate_pitch(job_title: str, job_desc: str, user_portfolio: str, lang: str = "EN") -> str:
    """
    Generate a personalised cover letter using Gemini Flash via REST API.
    Automatically rotates through available API keys on 429 / quota errors.
    """
    if not _ALL_KEYS:
        return "— (GEMINI_API_KEY не настроен в .env)"

    lang_instruction = "Отвечай на русском языке." if lang == "RU" else "Respond in English."

    prompt = f"""You are a professional freelancer assistant writing short, high-converting cover letters.

Job Title: {job_title}
Job Description: {job_desc[:1500]}

Candidate Portfolio/Bio:
{user_portfolio[:800] if user_portfolio else "Experienced professional seeking remote work."}

Write a compelling 3-5 sentence cover letter that:
- Shows understanding of the role
- Highlights relevant skills from the portfolio
- Ends with a clear call to action
- Is professional but personable

{lang_instruction}
Under 150 words. No subject line, no "Dear Hiring Manager", just the pitch body."""

    payload = {
        "contents": [{"parts": [{"text": prompt}]}],
        "generationConfig": {"maxOutputTokens": 800, "temperature": 0.7}
    }

    # Try every key in the pool before giving up
    attempts = len(_ALL_KEYS) if _ALL_KEYS else 1
    for attempt in range(attempts):
        api_key = _get_active_key()
        if not api_key:
            return "— (GEMINI_API_KEY не настроен в .env)"

        try:
            async with aiohttp.ClientSession() as session:
                async with session.post(
                    f"{GEMINI_URL}?key={api_key}",
                    json=payload,
                    timeout=aiohttp.ClientTimeout(total=15)
                ) as resp:
                    # ── Quota / rate-limit: rotate key and retry ──────────
                    if resp.status == 429:
                        print(f"[AI/Gemini] Key #{_current_key_index + 1} hit quota limit (429). "
                              f"Attempt {attempt + 1}/{attempts}.")
                        if _rotate_key() and attempt < attempts - 1:
                            await asyncio.sleep(1)   # brief pause before retry
                            continue
                        return "— ⚠️ Все Gemini API ключи исчерпали квоту. Попробуй позже."

                    # ── Other unexpected HTTP errors ──────────────────────
                    if resp.status != 200:
                        text = await resp.text()
                        print(f"[AI/Gemini] HTTP {resp.status}: {text[:200]}")
                        return f"— (Gemini ошибка: HTTP {resp.status})"

                    data = await resp.json()
                    raw = data["candidates"][0]["content"]["parts"][0]["text"].strip()
                    return html.unescape(raw)

        except Exception as e:
            print(f"[AI/Gemini] Error on key #{_current_key_index + 1}: {e}")
            # Network / timeout errors — also rotate and retry
            if _rotate_key() and attempt < attempts - 1:
                await asyncio.sleep(1)
                continue
            return f"— (AI ошибка: {type(e).__name__})"

    return "— ⚠️ Все Gemini API ключи недоступны. Попробуй позже."
