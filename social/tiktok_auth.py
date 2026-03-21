"""
TikTok OAuth 2.0 Authentifizierung.

Manueller URL-Paste-Flow (TikTok unterstützt kein localhost als Redirect-URI):
1. Öffnet Browser zur TikTok-Autorisierung
2. Nach Autorisierung leitet TikTok auf die Redirect-URI weiter
3. Die Seite lädt nicht (erwartet) - User kopiert die URL aus der Adressleiste
4. User fügt die URL im Terminal ein
5. Script extrahiert den Auth-Code und tauscht ihn gegen Tokens

Access-Token: 24 Stunden gültig (wird automatisch erneuert)
Refresh-Token: 365 Tage gültig

Redirect-URI für TikTok Developer Portal: https://www.example.com/callback

Hinweis: Unverified TikTok-Apps können nur Private Posts erstellen.
Für öffentliche Posts muss die App von TikTok verifiziert werden.

Nutzung:
    python main.py --tiktok-auth
"""

import base64
import hashlib
import os
import secrets
import urllib.parse
import webbrowser
from datetime import datetime, timedelta

import requests
from dotenv import load_dotenv

load_dotenv()

# OAuth-Konfiguration
TIKTOK_CLIENT_KEY = os.getenv("TIKTOK_CLIENT_KEY", "")
TIKTOK_CLIENT_SECRET = os.getenv("TIKTOK_CLIENT_SECRET", "")
REDIRECT_URI = "https://www.example.com/callback"
SCOPES = "video.publish,video.upload"

# TikTok OAuth-Endpoints
AUTHORIZE_URL = "https://www.tiktok.com/v2/auth/authorize/"
TOKEN_URL = "https://open.tiktokapis.com/v2/oauth/token/"


def _generate_pkce() -> tuple:
    """
    Generiert PKCE code_verifier und code_challenge für TikTok OAuth.

    Returns:
        Tuple (code_verifier, code_challenge)
    """
    code_verifier = secrets.token_urlsafe(64)
    digest = hashlib.sha256(code_verifier.encode("ascii")).digest()
    code_challenge = base64.urlsafe_b64encode(digest).rstrip(b"=").decode("ascii")
    return code_verifier, code_challenge


def _extract_code_from_url(url: str) -> str:
    """
    Extrahiert den Authorization Code aus der Redirect-URL.

    Die URL sieht so aus:
    https://www.example.com/callback?code=XXXXX&scopes=...&state=...
    """
    parsed = urllib.parse.urlparse(url)
    params = urllib.parse.parse_qs(parsed.query)

    if "code" in params:
        return params["code"][0]

    if "error" in params:
        error_desc = params.get("error_description", params["error"])[0]
        raise ValueError(f"TikTok-Fehler: {error_desc}")

    raise ValueError("Kein Authorization Code in der URL gefunden.")


def get_authorization_url(code_challenge: str) -> str:
    """Erstellt die TikTok-Autorisierungs-URL mit PKCE."""
    params = {
        "client_key": TIKTOK_CLIENT_KEY,
        "response_type": "code",
        "scope": SCOPES,
        "redirect_uri": REDIRECT_URI,
        "state": "social_media_automator",
        "code_challenge": code_challenge,
        "code_challenge_method": "S256",
    }
    return f"{AUTHORIZE_URL}?{urllib.parse.urlencode(params)}"


def exchange_code_for_token(auth_code: str, code_verifier: str) -> dict:
    """Tauscht den Authorization Code gegen Tokens (mit PKCE code_verifier)."""
    data = {
        "client_key": TIKTOK_CLIENT_KEY,
        "client_secret": TIKTOK_CLIENT_SECRET,
        "code": auth_code,
        "grant_type": "authorization_code",
        "redirect_uri": REDIRECT_URI,
        "code_verifier": code_verifier,
    }

    response = requests.post(TOKEN_URL, data=data)
    response.raise_for_status()
    return response.json()


def save_token_to_env(access_token: str, expires_in: int,
                      refresh_token: str = "",
                      refresh_expires_in: int = 0,
                      open_id: str = ""):
    """Speichert TikTok-Token in die .env Datei."""
    env_path = os.path.join(os.path.dirname(os.path.abspath(__file__)), ".env")

    lines = []
    if os.path.exists(env_path):
        with open(env_path, "r", encoding="utf-8") as f:
            lines = f.readlines()

    expires_at = (datetime.now() + timedelta(seconds=expires_in)).isoformat()
    token_vars = {
        "TIKTOK_ACCESS_TOKEN": access_token,
        "TIKTOK_TOKEN_EXPIRES_AT": expires_at,
    }
    if refresh_token:
        token_vars["TIKTOK_REFRESH_TOKEN"] = refresh_token
    if open_id:
        token_vars["TIKTOK_OPEN_ID"] = open_id

    # Bestehende Zeilen aktualisieren
    updated_keys = set()
    new_lines = []
    for line in lines:
        key = line.split("=")[0].strip() if "=" in line else ""
        if key in token_vars:
            new_lines.append(f"{key}={token_vars[key]}\n")
            updated_keys.add(key)
        else:
            new_lines.append(line)

    # Fehlende Variablen hinzufügen
    for key, value in token_vars.items():
        if key not in updated_keys:
            new_lines.append(f"{key}={value}\n")

    with open(env_path, "w", encoding="utf-8") as f:
        f.writelines(new_lines)


def refresh_access_token() -> bool:
    """Erneuert den Access-Token über den Refresh-Token."""
    refresh_token = os.getenv("TIKTOK_REFRESH_TOKEN", "")
    if not refresh_token:
        return False

    client_key = os.getenv("TIKTOK_CLIENT_KEY", "")
    client_secret = os.getenv("TIKTOK_CLIENT_SECRET", "")

    if not client_key or not client_secret:
        return False

    data = {
        "client_key": client_key,
        "client_secret": client_secret,
        "grant_type": "refresh_token",
        "refresh_token": refresh_token,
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

    expires_in = token_data.get("expires_in", 86400)
    new_refresh_token = token_data.get("refresh_token", refresh_token)
    refresh_expires_in = token_data.get("refresh_expires_in", 0)
    open_id = token_data.get("open_id", "")

    save_token_to_env(
        new_access_token, expires_in,
        refresh_token=new_refresh_token,
        refresh_expires_in=refresh_expires_in,
        open_id=open_id,
    )

    # Umgebungsvariablen im laufenden Prozess aktualisieren
    os.environ["TIKTOK_ACCESS_TOKEN"] = new_access_token
    os.environ["TIKTOK_TOKEN_EXPIRES_AT"] = (
        datetime.now() + timedelta(seconds=expires_in)
    ).isoformat()
    if new_refresh_token:
        os.environ["TIKTOK_REFRESH_TOKEN"] = new_refresh_token

    return True


def check_token() -> bool:
    """Prüft ob ein gültiger TikTok-Token vorhanden ist."""
    token = os.getenv("TIKTOK_ACCESS_TOKEN", "")
    if not token:
        return False

    expires_at = os.getenv("TIKTOK_TOKEN_EXPIRES_AT", "")
    if expires_at:
        try:
            expiry = datetime.fromisoformat(expires_at)
            if datetime.now() > expiry:
                # Token abgelaufen -> automatisch erneuern
                if refresh_access_token():
                    return True
                return False
            # Proaktiv erneuern wenn < 1 Stunde übrig
            if datetime.now() + timedelta(hours=1) > expiry:
                refresh_access_token()
        except ValueError:
            pass

    return True


def run_oauth_flow():
    """Führt den TikTok OAuth-Flow durch (manueller URL-Paste)."""
    print("\n  ════════════════════════════════════════════════")
    print("  TikTok - Authentifizierung")
    print("  ════════════════════════════════════════════════\n")

    if not TIKTOK_CLIENT_KEY:
        print("  TIKTOK_CLIENT_KEY ist nicht konfiguriert.")
        print("  Erstelle eine TikTok Developer App unter:")
        print("  https://developers.tiktok.com/\n")
        print("  Trage dann Client-Key und Secret in die .env ein:\n")
        print("  TIKTOK_CLIENT_KEY=dein_client_key")
        print("  TIKTOK_CLIENT_SECRET=dein_client_secret\n")
        return False

    if not TIKTOK_CLIENT_SECRET:
        print("  TIKTOK_CLIENT_SECRET ist nicht konfiguriert.")
        return False

    print(f"  Redirect-URI für TikTok Developer Portal:")
    print(f"  {REDIRECT_URI}\n")

    # PKCE generieren
    code_verifier, code_challenge = _generate_pkce()

    # Browser öffnen
    auth_url = get_authorization_url(code_challenge)
    print("  Schritt 1: Browser öffnet sich zur TikTok-Anmeldung")
    print("  Schritt 2: Bei TikTok einloggen und Berechtigungen erteilen")
    print("  Schritt 3: Nach der Autorisierung leitet TikTok weiter")
    print("             Die Seite wird NICHT laden - das ist normal!")
    print("  Schritt 4: Kopiere die komplette URL aus der Adressleiste")
    print("             (beginnt mit https://www.example.com/callback?code=...)")
    print("  Schritt 5: Füge die URL hier im Terminal ein\n")

    webbrowser.open(auth_url)

    print("  Warte auf URL-Eingabe...\n")
    redirect_url = input("  Redirect-URL einfügen: ").strip()

    if not redirect_url:
        print("\n  Keine URL eingegeben. Abgebrochen.")
        return False

    # Auth-Code aus URL extrahieren
    try:
        auth_code = _extract_code_from_url(redirect_url)
    except ValueError as e:
        print(f"\n  {e}")
        return False

    # Token tauschen (mit PKCE code_verifier)
    print("\n  Authorization Code erhalten! Tausche Token...")
    try:
        token_data = exchange_code_for_token(auth_code, code_verifier)
    except requests.RequestException as e:
        print(f"\n  Token-Fehler: {e}")
        return False

    access_token = token_data.get("access_token", "")
    expires_in = token_data.get("expires_in", 86400)
    refresh_token = token_data.get("refresh_token", "")
    refresh_expires_in = token_data.get("refresh_expires_in", 31536000)
    open_id = token_data.get("open_id", "")

    if not access_token:
        print(f"\n  Kein Access-Token erhalten: {token_data}")
        return False

    # Token speichern
    save_token_to_env(
        access_token, expires_in,
        refresh_token=refresh_token,
        refresh_expires_in=refresh_expires_in,
        open_id=open_id,
    )

    expires_date = (datetime.now() + timedelta(seconds=expires_in)).strftime("%d.%m.%Y %H:%M")

    print(f"\n  TikTok erfolgreich verbunden!")
    if open_id:
        print(f"  Open-ID: {open_id}")
    print(f"  Token gültig bis: {expires_date}")
    if refresh_token:
        print(f"  Refresh-Token: vorhanden (365 Tage)")
    print(f"\n  Hinweis: Unverified Apps können nur Private Posts erstellen.")
    print(f"  Token wurde in .env gespeichert.\n")

    return True


if __name__ == "__main__":
    run_oauth_flow()
