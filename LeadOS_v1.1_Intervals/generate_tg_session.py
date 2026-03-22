"""
Run this ONCE to generate your Telegram session string for the userbot.
After running, copy the session string and paste it into .env as TELEGRAM_SESSION_STRING=
"""
import os, sys

# Check if telethon is installed
try:
    from telethon.sync import TelegramClient
    from telethon.sessions import StringSession
except ImportError:
    print("Installing telethon...")
    os.system(f"{sys.executable} -m pip install telethon")
    from telethon.sync import TelegramClient
    from telethon.sessions import StringSession

API_ID = 36740819
API_HASH = "59fc50c1d74dfdb4662ec578ed00fae3"

print("=" * 50)
print("Telegram Session String Generator")
print("=" * 50)
print("Войдёт в твой аккаунт Telegram для мониторинга каналов.")
print("Введи номер телефона в формате +7XXXXXXXXXX или +996XXXXXXXXX")
print()

with TelegramClient(StringSession(), API_ID, API_HASH) as client:
    session_string = client.session.save()

print()
print("=" * 50)
print("✅ SESSION STRING ПОЛУЧЕН!")
print("=" * 50)
print()
print("Скопируй строку ниже и вставь в .env как:")
print("TELEGRAM_SESSION_STRING=")
print()
print(session_string)
print()
print("=" * 50)
