"""
Instagram / Facebook Graph API Authentifizierung.

Setup-Flow:
1. Öffnet den Graph API Explorer im Browser
2. User generiert dort einen Token mit den nötigen Berechtigungen
3. User fügt den Token hier ein
4. Script wandelt in Long-Lived Token um (60 Tage, auto-refresh)
5. Ermittelt Instagram Business Account ID
6. Speichert alles in .env

Nutzung:
    python main.py --instagram-auth
    python instagram_auth.py
"""

import os
import webbrowser
from datetime import datetime, timedelta

import requests
from dotenv import load_dotenv

load_dotenv()

# Facebook Graph API
GRAPH_API_BASE = "https://graph.facebook.com/v21.0"

# App-Konfiguration
FACEBOOK_APP_ID = os.getenv("FACEBOOK_APP_ID", "")
FACEBOOK_APP_SECRET = os.getenv("FACEBOOK_APP_SECRET", "")
TOKEN_URL = f"{GRAPH_API_BASE}/oauth/access_token"


def exchange_for_long_lived_token(short_lived_token: str) -> dict:
    """
    Wandelt einen Short-Lived Token (1-2h) in einen Long-Lived Token (60 Tage) um.

    Returns:
        Dict mit access_token, token_type, expires_in
    """
    response = requests.get(
        TOKEN_URL,
        params={
            "grant_type": "fb_exchange_token",
            "client_id": FACEBOOK_APP_ID,
            "client_secret": FACEBOOK_APP_SECRET,
            "fb_exchange_token": short_lived_token,
        },
    )
    response.raise_for_status()
    return response.json()


def get_instagram_business_account(access_token: str) -> dict:
    """
    Ermittelt die Instagram Business Account ID über die Facebook Pages API.

    Flow: Token -> /me/accounts -> Page-ID -> /{page_id}?fields=instagram_business_account

    Returns:
        Dict mit page_id, page_name, ig_user_id
    """
    # 1. Facebook-Pages des Nutzers abrufen
    response = requests.get(
        f"{GRAPH_API_BASE}/me/accounts",
        params={"access_token": access_token},
    )
    response.raise_for_status()
    pages = response.json().get("data", [])

    if not pages:
        raise RuntimeError(
            "Keine Facebook-Pages gefunden. "
            "Stelle sicher, dass Dein Facebook-Account eine Page hat "
            "und die App die Berechtigung 'pages_read_engagement' besitzt."
        )

    # 2. Für jede Page prüfen ob ein Instagram Business Account verknüpft ist
    for page in pages:
        page_id = page["id"]
        page_name = page.get("name", "Unbekannt")

        resp = requests.get(
            f"{GRAPH_API_BASE}/{page_id}",
            params={
                "fields": "instagram_business_account",
                "access_token": access_token,
            },
        )
        resp.raise_for_status()
        ig_data = resp.json().get("instagram_business_account")

        if ig_data:
            ig_user_id = ig_data["id"]
            return {
                "page_id": page_id,
                "page_name": page_name,
                "ig_user_id": ig_user_id,
            }

    raise RuntimeError(
        "Kein Instagram Business Account mit einer Facebook-Page verknüpft. "
        "Verbinde Deinen Instagram Business/Creator Account mit einer Facebook-Page."
    )


def validate_token(access_token: str) -> dict:
    """
    Prüft ob ein Token gültig ist und gibt Infos zurück.

    Nutzt /debug_token mit App-Token. Falls das fehlschlägt,
    testet den Token direkt mit einem /me-Call.

    Returns:
        Dict mit is_valid, expires_at, scopes
    """
    app_id = os.getenv("FACEBOOK_APP_ID", "")
    app_secret = os.getenv("FACEBOOK_APP_SECRET", "")

    # Versuch 1: debug_token mit App-Token
    if app_id and app_secret:
        try:
            app_token = f"{app_id}|{app_secret}"
            response = requests.get(
                f"{GRAPH_API_BASE}/debug_token",
                params={
                    "input_token": access_token,
                    "access_token": app_token,
                },
            )
            if response.status_code == 200:
                data = response.json().get("data", {})
                is_valid = data.get("is_valid", False)
                expires_at_ts = data.get("expires_at", 0)
                scopes = data.get("scopes", [])
                return {
                    "is_valid": is_valid,
                    "expires_at": datetime.fromtimestamp(expires_at_ts) if expires_at_ts else None,
                    "scopes": scopes,
                }
        except Exception:
            pass

    # Versuch 2: Token direkt testen mit /me
    response = requests.get(
        f"{GRAPH_API_BASE}/me",
        params={"access_token": access_token},
    )

    if response.status_code == 200:
        return {
            "is_valid": True,
            "expires_at": None,
            "scopes": [],
        }

    # Token ungültig
    error_data = response.json().get("error", {})
    return {
        "is_valid": False,
        "expires_at": None,
        "scopes": [],
        "error": error_data.get("message", "Unbekannter Fehler"),
    }


def refresh_long_lived_token(access_token: str) -> dict:
    """
    Refresht einen Long-Lived Token.

    Long-Lived Tokens (60 Tage) können sich selbst refreshen,
    solange sie noch gültig sind. Der neue Token ist wieder 60 Tage gültig.

    Returns:
        Dict mit access_token, expires_in
    """
    app_id = os.getenv("FACEBOOK_APP_ID", "")
    app_secret = os.getenv("FACEBOOK_APP_SECRET", "")

    if not app_id or not app_secret:
        raise RuntimeError("FACEBOOK_APP_ID und FACEBOOK_APP_SECRET in .env benötigt.")

    response = requests.get(
        TOKEN_URL,
        params={
            "grant_type": "fb_exchange_token",
            "client_id": app_id,
            "client_secret": app_secret,
            "fb_exchange_token": access_token,
        },
    )
    response.raise_for_status()
    data = response.json()

    return {
        "access_token": data["access_token"],
        "expires_in": data.get("expires_in", 5184000),  # Standard: 60 Tage
    }


def save_token_to_env(access_token: str, expires_in: int,
                       ig_user_id: str = "", page_id: str = ""):
    """Speichert Token-Daten in die .env Datei."""
    env_path = os.path.join(os.path.dirname(os.path.abspath(__file__)), ".env")

    lines = []
    if os.path.exists(env_path):
        with open(env_path, "r", encoding="utf-8") as f:
            lines = f.readlines()

    expires_at = (datetime.now() + timedelta(seconds=expires_in)).isoformat()
    token_vars = {
        "FACEBOOK_ACCESS_TOKEN": access_token,
        "FACEBOOK_TOKEN_EXPIRES_AT": expires_at,
    }

    if ig_user_id:
        token_vars["INSTAGRAM_BUSINESS_ACCOUNT_ID"] = ig_user_id
    if page_id:
        token_vars["FACEBOOK_PAGE_ID"] = page_id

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


def check_token() -> bool:
    """
    Prüft ob ein gültiger Instagram/Facebook-Token vorhanden ist.

    Falls der Token bald abläuft (< 7 Tage), wird automatisch
    versucht, ihn zu refreshen.
    """
    token = os.getenv("FACEBOOK_ACCESS_TOKEN", "")
    if not token:
        return False

    ig_user_id = os.getenv("INSTAGRAM_BUSINESS_ACCOUNT_ID", "")
    if not ig_user_id:
        return False

    expires_at = os.getenv("FACEBOOK_TOKEN_EXPIRES_AT", "")
    if expires_at:
        try:
            expiry = datetime.fromisoformat(expires_at)
            days_left = (expiry - datetime.now()).days

            if days_left < 0:
                # Token abgelaufen -> refreshen versuchen
                try:
                    result = refresh_long_lived_token(token)
                    save_token_to_env(result["access_token"], result["expires_in"])
                    os.environ["FACEBOOK_ACCESS_TOKEN"] = result["access_token"]
                    return True
                except Exception:
                    return False

            if days_left < 7:
                # Token läuft bald ab -> präventiv refreshen
                try:
                    result = refresh_long_lived_token(token)
                    save_token_to_env(result["access_token"], result["expires_in"])
                    os.environ["FACEBOOK_ACCESS_TOKEN"] = result["access_token"]
                except Exception:
                    pass  # Kein Problem, Token ist noch gültig
        except ValueError:
            pass

    return True


def _discover_ig_account(token: str) -> tuple:
    """
    Ermittelt Instagram Business Account und speichert alles in .env.

    Returns:
        Tuple (ig_user_id, ig_username, ig_name, page_id, page_name) oder None bei Fehler
    """
    print("\n  Ermittle Instagram Business Account...")
    try:
        ig_info = get_instagram_business_account(token)
    except (requests.RequestException, RuntimeError) as e:
        print(f"\n  Fehler: {e}")
        return None

    page_id = ig_info["page_id"]
    page_name = ig_info["page_name"]
    ig_user_id = ig_info["ig_user_id"]

    # Instagram-Nutzername abrufen
    try:
        ig_resp = requests.get(
            f"{GRAPH_API_BASE}/{ig_user_id}",
            params={
                "fields": "username,name",
                "access_token": token,
            },
        )
        ig_resp.raise_for_status()
        ig_profile = ig_resp.json()
        ig_username = ig_profile.get("username", "unbekannt")
        ig_name = ig_profile.get("name", "")
    except requests.RequestException:
        ig_username = "unbekannt"
        ig_name = ""

    return ig_user_id, ig_username, ig_name, page_id, page_name


def run_setup_flow():
    """
    Interaktiver Setup-Flow für Instagram/Facebook.

    Öffnet den Graph API Explorer im Browser, der User generiert dort
    einen Token, fügt ihn hier ein. Das Script tauscht ihn automatisch
    in einen Long-Lived Token (60 Tage) um, ermittelt die Instagram
    Business Account ID und speichert alles in .env.
    """
    print("\n  ════════════════════════════════════════════════")
    print("  Instagram / Facebook - Einrichtung")
    print("  ════════════════════════════════════════════════\n")

    # Prüfe Konfiguration
    if not FACEBOOK_APP_ID:
        print("  FACEBOOK_APP_ID ist nicht konfiguriert.")
        print("  Trage App-ID und App-Secret in die .env Datei ein:\n")
        print("  FACEBOOK_APP_ID=deine_app_id")
        print("  FACEBOOK_APP_SECRET=dein_app_secret\n")
        return False

    if not FACEBOOK_APP_SECRET:
        print("  FACEBOOK_APP_SECRET ist nicht konfiguriert.")
        return False

    # Prüfe ob bestehender Token noch gültig ist
    existing_token = os.getenv("FACEBOOK_ACCESS_TOKEN", "")
    if existing_token:
        token_info = validate_token(existing_token)
        if token_info["is_valid"]:
            ig_user_id = os.getenv("INSTAGRAM_BUSINESS_ACCOUNT_ID", "")
            if ig_user_id:
                expires_at = token_info.get("expires_at")
                if expires_at:
                    days_left = (expires_at - datetime.now()).days
                    print(f"  Bestehender Token ist noch {days_left} Tage gültig.")
                else:
                    print("  Bestehender Token ist gültig.")
                print("  Neuen Token erstellen? (Enter = ja, q = abbrechen)")
                choice = input("\n  > ").strip().lower()
                if choice == "q":
                    return True

    # Graph API Explorer URL mit vorausgewählten Berechtigungen
    explorer_url = (
        f"https://developers.facebook.com/tools/explorer/"
        f"?method=GET&path=me%2Faccounts&version=v21.0"
    )

    print("  Schritt 1: Graph API Explorer öffnet sich im Browser")
    print("  Schritt 2: Oben rechts bei 'Meta App' Deine App auswählen")
    print(f"             (App-ID: {FACEBOOK_APP_ID})")
    print("  Schritt 3: Klicke 'Generate Access Token'")
    print("  Schritt 4: Erteile ALLE angefragten Berechtigungen")
    print("  Schritt 5: Kopiere den Token und füge ihn hier ein\n")

    # Berechtigungen anfordern - dazu muss der User im Explorer
    # unter "Permissions" diese hinzufügen:
    print("  Benötigte Berechtigungen (im Explorer unter 'Permissions' hinzufügen):")
    print("    - pages_show_list")
    print("    - pages_read_engagement")
    print("    - pages_manage_posts")
    print("    - instagram_basic")
    print("    - instagram_content_publish")
    print("    - instagram_manage_comments")
    print("    - business_management\n")

    webbrowser.open(explorer_url)

    print("  Warte auf Token-Eingabe...\n")
    user_token = input("  Access Token einfügen: ").strip()

    if not user_token:
        print("\n  Kein Token eingegeben. Abgebrochen.")
        return False

    # Token validieren
    print("\n  Prüfe Token...")
    token_info = validate_token(user_token)

    if not token_info["is_valid"]:
        error_msg = token_info.get("error", "Token ungültig")
        print(f"\n  Token ist ungültig: {error_msg}")
        return False

    scopes = token_info.get("scopes", [])
    if scopes:
        print(f"  Berechtigungen: {', '.join(scopes)}")

    # Short-Lived Token in Long-Lived Token umwandeln
    print("  Wandle in Long-Lived Token um (60 Tage)...")
    try:
        ll_data = exchange_for_long_lived_token(user_token)
        token = ll_data["access_token"]
        expires_in = ll_data.get("expires_in", 5184000)
        print(f"  Long-Lived Token erhalten ({expires_in // 86400} Tage gültig)")
    except requests.RequestException as e:
        print(f"\n  Long-Lived Token Fehler: {e}")
        print("  Verwende eingegebenen Token.")
        token = user_token
        expires_at = token_info.get("expires_at")
        if expires_at:
            expires_in = int((expires_at - datetime.now()).total_seconds())
        else:
            expires_in = 3600  # Fallback: 1 Stunde

    # Instagram Business Account ermitteln
    result = _discover_ig_account(token)
    if result is None:
        return False

    ig_user_id, ig_username, ig_name, page_id, page_name = result

    # Alles speichern
    save_token_to_env(token, expires_in, ig_user_id, page_id)

    # Umgebungsvariablen aktualisieren
    os.environ["FACEBOOK_ACCESS_TOKEN"] = token
    os.environ["INSTAGRAM_BUSINESS_ACCOUNT_ID"] = ig_user_id
    os.environ["FACEBOOK_PAGE_ID"] = page_id

    expires_date = (datetime.now() + timedelta(seconds=expires_in)).strftime("%d.%m.%Y")

    print(f"\n  Erfolgreich verbunden!")
    print(f"  Instagram:     @{ig_username}" + (f" ({ig_name})" if ig_name else ""))
    print(f"  Facebook-Page: {page_name} (ID: {page_id})")
    print(f"  IG-Account-ID: {ig_user_id}")
    print(f"  Token gültig bis: {expires_date}")
    print(f"\n  Alles wurde in .env gespeichert.\n")

    return True


if __name__ == "__main__":
    run_setup_flow()
