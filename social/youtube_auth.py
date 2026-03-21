"""
YouTube OAuth 2.0 Authentifizierung.

Nutzt google-auth-oauthlib für den Browser-Flow:
1. Öffnet Browser zur Google-Autorisierung
2. Fängt den Callback auf localhost:8890 ab
3. Speichert Credentials in youtube_token.json

Der Refresh-Token läuft nie ab, solange die App autorisiert bleibt.

Voraussetzungen:
- Google Cloud Projekt mit YouTube Data API v3 aktiviert
- OAuth 2.0 Client-ID (Desktop-App) erstellt
- YOUTUBE_CLIENT_ID und YOUTUBE_CLIENT_SECRET in .env

Nutzung:
    python main.py --youtube-auth
"""

import json
import os
from datetime import datetime, timedelta

import requests
from dotenv import load_dotenv

load_dotenv()

YOUTUBE_CLIENT_ID = os.getenv("YOUTUBE_CLIENT_ID", "")
YOUTUBE_CLIENT_SECRET = os.getenv("YOUTUBE_CLIENT_SECRET", "")
TOKEN_FILE = os.path.join(os.path.dirname(os.path.abspath(__file__)), "youtube_token.json")
SCOPES = ["https://www.googleapis.com/auth/youtube.upload"]
TOKEN_URL = "https://oauth2.googleapis.com/token"


def save_credentials(credentials: dict):
    """Speichert YouTube-Credentials in JSON-Datei."""
    with open(TOKEN_FILE, "w", encoding="utf-8") as f:
        json.dump(credentials, f, indent=2)


def load_credentials() -> dict:
    """Lädt YouTube-Credentials aus JSON-Datei."""
    if not os.path.exists(TOKEN_FILE):
        return {}
    with open(TOKEN_FILE, "r", encoding="utf-8") as f:
        return json.load(f)


def refresh_access_token() -> bool:
    """Erneuert den Access-Token über den Refresh-Token."""
    creds = load_credentials()
    refresh_token = creds.get("refresh_token", "")
    if not refresh_token:
        return False

    client_id = creds.get("client_id", YOUTUBE_CLIENT_ID)
    client_secret = creds.get("client_secret", YOUTUBE_CLIENT_SECRET)

    data = {
        "grant_type": "refresh_token",
        "refresh_token": refresh_token,
        "client_id": client_id,
        "client_secret": client_secret,
    }

    try:
        response = requests.post(TOKEN_URL, data=data)
        response.raise_for_status()
        token_data = response.json()
    except requests.RequestException:
        return False

    new_access_token = token_data.get("access_token", "")
    if not new_access_token:
        return False

    expires_in = token_data.get("expires_in", 3600)
    creds["access_token"] = new_access_token
    creds["expires_at"] = (
        datetime.now() + timedelta(seconds=expires_in)
    ).isoformat()
    save_credentials(creds)

    return True


def check_token() -> bool:
    """Prüft ob gültige YouTube-Credentials vorhanden sind."""
    creds = load_credentials()
    access_token = creds.get("access_token", "")
    if not access_token:
        return False

    expires_at = creds.get("expires_at", "")
    if expires_at:
        try:
            expiry = datetime.fromisoformat(expires_at)
            if datetime.now() > expiry:
                # Abgelaufen → refreshen
                return refresh_access_token()
            # Proaktiv erneuern wenn < 5 Minuten übrig
            if datetime.now() + timedelta(minutes=5) > expiry:
                refresh_access_token()
        except ValueError:
            pass

    return True


def get_access_token() -> str:
    """Gibt einen gültigen Access-Token zurück."""
    if not check_token():
        return ""
    creds = load_credentials()
    return creds.get("access_token", "")


def run_setup_flow():
    """Führt den YouTube OAuth-Flow durch."""
    print("\n  ════════════════════════════════════════════════")
    print("  YouTube - Authentifizierung")
    print("  ════════════════════════════════════════════════\n")

    if not YOUTUBE_CLIENT_ID:
        print("  ❌ YOUTUBE_CLIENT_ID ist nicht konfiguriert.")
        print("  Erstelle ein Google Cloud Projekt mit YouTube Data API v3:\n")
        print("  1. https://console.cloud.google.com/")
        print("  2. API & Services → YouTube Data API v3 aktivieren")
        print("  3. OAuth 2.0 Client-ID erstellen (Desktop-App)")
        print("  4. Client-ID und Secret in .env eintragen:\n")
        print("  YOUTUBE_CLIENT_ID=deine_client_id")
        print("  YOUTUBE_CLIENT_SECRET=dein_client_secret\n")
        return False

    if not YOUTUBE_CLIENT_SECRET:
        print("  ❌ YOUTUBE_CLIENT_SECRET ist nicht konfiguriert.")
        return False

    try:
        from google_auth_oauthlib.flow import InstalledAppFlow
    except ImportError:
        print("  ❌ google-auth-oauthlib nicht installiert.")
        print("  Installiere mit: pip install google-auth-oauthlib google-api-python-client\n")
        return False

    # OAuth-Flow mit InstalledAppFlow
    client_config = {
        "installed": {
            "client_id": YOUTUBE_CLIENT_ID,
            "client_secret": YOUTUBE_CLIENT_SECRET,
            "auth_uri": "https://accounts.google.com/o/oauth2/auth",
            "token_uri": TOKEN_URL,
            "redirect_uris": ["http://localhost:8890"],
        }
    }

    flow = InstalledAppFlow.from_client_config(client_config, SCOPES)

    print("  Öffne Browser zur Google-Anmeldung...")
    print("  (YouTube Data API v3 - Upload-Berechtigung)\n")

    try:
        credentials = flow.run_local_server(
            port=8890,
            prompt="consent",
            success_message="✅ YouTube verbunden! Du kannst dieses Fenster schließen.",
        )
    except Exception as e:
        print(f"\n  ❌ Authentifizierung fehlgeschlagen: {e}")
        return False

    # Credentials speichern
    expires_at = credentials.expiry.isoformat() if credentials.expiry else ""
    creds_data = {
        "access_token": credentials.token,
        "refresh_token": credentials.refresh_token or "",
        "expires_at": expires_at,
        "client_id": YOUTUBE_CLIENT_ID,
        "client_secret": YOUTUBE_CLIENT_SECRET,
        "scopes": SCOPES,
    }
    save_credentials(creds_data)

    print(f"\n  ✅ YouTube erfolgreich verbunden!")
    print(f"  Credentials gespeichert in: youtube_token.json")
    if credentials.refresh_token:
        print(f"  Refresh-Token: vorhanden (läuft nie ab)")
    print()

    return True


if __name__ == "__main__":
    run_setup_flow()
