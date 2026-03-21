"""
Konfiguration - laedt alle Einstellungen aus der .env Datei.

Vereint Social-Media und Website-Konfiguration in einem Modul.
"""

import os
from pathlib import Path

from dotenv import load_dotenv

# .env Datei laden
load_dotenv(Path(__file__).parent / ".env")


# ══════════════════════════════════════════════════════════════════
# Business Identity (White-Label)
# ══════════════════════════════════════════════════════════════════

BUSINESS_OWNER_NAME = os.getenv("BUSINESS_OWNER_NAME", "")
BUSINESS_COMPANY_TITLE = os.getenv("BUSINESS_COMPANY_TITLE", "")
BUSINESS_CITY = os.getenv("BUSINESS_CITY", "")
BUSINESS_REGION = os.getenv("BUSINESS_REGION", "")
BUSINESS_LOCATION = os.getenv("BUSINESS_LOCATION", f"{BUSINESS_CITY} ({BUSINESS_REGION})")
BRAND_PRIMARY_HASHTAG = os.getenv("BRAND_PRIMARY_HASHTAG", "")


# ══════════════════════════════════════════════════════════════════
# API Keys
# ══════════════════════════════════════════════════════════════════

# Claude (Anthropic)
ANTHROPIC_API_KEY = os.getenv("ANTHROPIC_API_KEY", "")

# Google (Gemini, Vertex AI, Veo)
GOOGLE_AI_API_KEY = os.getenv("GOOGLE_AI_API_KEY", "")
GOOGLE_GENAI_API_KEY = os.getenv("GOOGLE_GENAI_API_KEY", "")
GOOGLE_CLOUD_PROJECT = os.getenv("GOOGLE_CLOUD_PROJECT", "")
GOOGLE_CLOUD_LOCATION = os.getenv("GOOGLE_CLOUD_LOCATION", "europe-west4")
VEO_MODEL = os.getenv("VEO_MODEL", "veo-2.0-generate-001")


# ══════════════════════════════════════════════════════════════════
# Social Media Plattformen
# ══════════════════════════════════════════════════════════════════

# Instagram / Facebook
FACEBOOK_APP_ID = os.getenv("FACEBOOK_APP_ID", "")
FACEBOOK_APP_SECRET = os.getenv("FACEBOOK_APP_SECRET", "")
FACEBOOK_ACCESS_TOKEN = os.getenv("FACEBOOK_ACCESS_TOKEN", "")
INSTAGRAM_BUSINESS_ACCOUNT_ID = os.getenv("INSTAGRAM_BUSINESS_ACCOUNT_ID", "")
FACEBOOK_PAGE_ID = os.getenv("FACEBOOK_PAGE_ID", "")

# LinkedIn
LINKEDIN_CLIENT_ID = os.getenv("LINKEDIN_CLIENT_ID", "")
LINKEDIN_CLIENT_SECRET = os.getenv("LINKEDIN_CLIENT_SECRET", "")
LINKEDIN_ACCESS_TOKEN = os.getenv("LINKEDIN_ACCESS_TOKEN", "")
LINKEDIN_PERSON_URN = os.getenv("LINKEDIN_PERSON_URN", "")

# YouTube
YOUTUBE_CLIENT_ID = os.getenv("YOUTUBE_CLIENT_ID", "")
YOUTUBE_CLIENT_SECRET = os.getenv("YOUTUBE_CLIENT_SECRET", "")

# TikTok
TIKTOK_CLIENT_KEY = os.getenv("TIKTOK_CLIENT_KEY", "")
TIKTOK_CLIENT_SECRET = os.getenv("TIKTOK_CLIENT_SECRET", "")

# Reddit (Trend-Research)
REDDIT_CLIENT_ID = os.getenv("REDDIT_CLIENT_ID", "")
REDDIT_CLIENT_SECRET = os.getenv("REDDIT_CLIENT_SECRET", "")
REDDIT_USER_AGENT = os.getenv("REDDIT_USER_AGENT", "ContentAutomator-TrendBot/1.0")


# ══════════════════════════════════════════════════════════════════
# WordPress
# ══════════════════════════════════════════════════════════════════

WORDPRESS_URL = os.getenv("WORDPRESS_URL", "")
WORDPRESS_USER = os.getenv("WORDPRESS_USER", "")
WORDPRESS_APP_PASSWORD = os.getenv("WORDPRESS_APP_PASSWORD", "")


# ══════════════════════════════════════════════════════════════════
# Email (Newsletter-Watcher)
# ══════════════════════════════════════════════════════════════════

EMAIL_IMAP_SERVER = os.getenv("EMAIL_IMAP_SERVER", "")
EMAIL_USER = os.getenv("EMAIL_USER", "")
EMAIL_APP_PASSWORD = os.getenv("EMAIL_APP_PASSWORD", "")


# ══════════════════════════════════════════════════════════════════
# Brand & Ordner
# ══════════════════════════════════════════════════════════════════

DEFAULT_BRAND = os.getenv("DEFAULT_BRAND", "default")

WATCH_FOLDER = os.getenv("WATCH_FOLDER", "./videos")
IMAGE_POSTS_FOLDER = os.getenv("IMAGE_POSTS_FOLDER", "./image_posts")
OUTPUT_FOLDER = os.getenv("OUTPUT_FOLDER", "./output")
CAMPAIGNS_FOLDER = os.getenv("CAMPAIGNS_FOLDER", "./campaigns")
SINGLE_POSTS_FOLDER = os.getenv("SINGLE_POSTS_FOLDER", "./single_posts")
TREND_OUTPUT_FOLDER = os.getenv("TREND_OUTPUT_FOLDER", "./output/trend_research")
DEFAULT_LANGUAGE = os.getenv("DEFAULT_LANGUAGE", "de")


# ══════════════════════════════════════════════════════════════════
# Posting-Zeiten (Standard-Empfehlungen, UTC+1)
# ══════════════════════════════════════════════════════════════════

OPTIMAL_POSTING_TIMES = {
    "youtube": ["12:00", "17:00", "20:00"],
    "instagram": ["08:00", "12:00", "19:00"],
    "linkedin": ["08:30", "09:00", "12:00", "17:30"],
    "tiktok": ["07:00", "12:00", "19:00", "22:00"],
}
