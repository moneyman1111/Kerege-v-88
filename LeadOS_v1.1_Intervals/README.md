# LeadOS — Universal AI-Powered Lead Generation Engine

LeadOS is a modular, SaaS-ready lead generation system designed to track opportunities across multiple platforms and generate personalized AI outreach messages.

## 🚀 Vision & Architecture
- **Phase 1 (MVP):** Tracking 10 major freelance exchanges (Upwork, LinkedIn, Habr, etc.).
- **Modular Design:** Scrapers are isolated in the `/scrapers` directory for easy expansion.
- **Search Streams:** Users can create multiple search profiles (keywords + platforms).
- **AI Personalization:** Uses GPT-4o to write high-conversion pitches based on user portfolios.

## 🛠 Tech Stack
- **Backend:** Python 3.11+ (Aiogram 3.x)
- **Database:** Supabase (PostgreSQL)
- **AI:** OpenAI GPT-4o & GPT-4o-mini
- **Scraping:** Apify SDK, RapidAPI, BeautifulSoup
- **Payments:** Tribute API (24h Free Trial logic included)

## 📦 Project Structure
- `main.py`: Entry point and Telegram bot handlers.
- `database.py`: Supabase integration and data management.
- `scheduler.py`: Background engine for parallel scraping and lead dispatching.
- `ai_service.py`: OpenAI integration for pitch generation.
- `tribute_service.py`: Subscription and trial management.
- `i18n.py`: Bilingual localization (RU/EN).
- `scrapers/`: Directory for platform-specific scraping logic.
- `schema.sql`: SQL script for database initialization.

## ⚙️ Setup & Deployment
1. **Supabase:** Run the `schema.sql` script in your Supabase SQL editor.
2. **Environment Variables:**
   - `BOT_TOKEN`: Telegram Bot Token
   - `OPENAI_KEY`: OpenAI API Key
   - `SUPABASE_URL`: Supabase Project URL
   - `SUPABASE_KEY`: Supabase Service Role Key
   - `TRIBUTE_TOKEN`: Tribute API Token
   - `APIFY_TOKEN`: Apify API Token (for Upwork)
   - `RAPIDAPI_KEY`: RapidAPI Key (for LinkedIn)
3. **Run:** `pip install -r requirements.txt && python main.py`

## 💳 Monetization
- **24h Free Trial:** Automatically enabled for new users.
- **Tribute Integration:** Handles tiered access control (Start/Pro/Ultra).
