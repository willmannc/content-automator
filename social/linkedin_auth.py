"""
LinkedIn OAuth 2.0 Authentifizierung.

Einmaliger Browser-Flow zum Erhalt eines Access-Tokens:
1. Öffnet den Browser zur LinkedIn-Autorisierung
2. Fängt den Callback auf localhost ab
3. Tauscht den Auth-Code gegen Access-Token + Refresh-Token
4. Speichert alles in .env

Der Refresh-Token (365 Tage gültig) erneuert den Access-Token
(60 Tage) automatisch im Hintergrund - ohne Browser-Interaktion.

Nutzung:
    python linkedin_auth.py
"""

import http.server
import json
import os
import threading
import time
import urllib.parse
import webbrowser
from datetime import datetime, timedelta

import requests
from dotenv import load_dotenv

load_dotenv()

# OAuth-Konfiguration
LINKEDIN_CLIENT_ID = os.getenv("LINKEDIN_CLIENT_ID", "")
LINKEDIN_CLIENT_SECRET = os.getenv("LINKEDIN_CLIENT_SECRET", "")
REDIRECT_URI = "http://localhost:8888/callback"
SCOPES = "openid profile w_member_social"

# LinkedIn OAuth-Endpoints
AUTHORIZE_URL = "https://www.linkedin.com/oauth/v2/authorization"
TOKEN_URL = "https://www.linkedin.com/oauth/v2/accessToken"
PROFILE_URL = "https://api.linkedin.com/v2/userinfo"


class OAuthCallbackHandler(http.server.BaseHTTPRequestHandler):
    """HTTP-Handler der den OAuth-Callback abfängt."""

    auth_code = None
    error = None

    def do_GET(self):
        """Verarbeitet den OAuth-Redirect."""
        parsed = urllib.parse.urlparse(self.path)
        params = urllib.parse.parse_qs(parsed.query)

        if "code" in params:
            OAuthCallbackHandler.auth_code = params["code"][0]
            self._send_success()
        elif "error" in params:
            OAuthCallbackHandler.error = params.get("error_description",
                                                     params["error"])[0]
            self._send_error()
        else:
            self._send_error()

    def _send_success(self):
        """Zeigt Erfolgsseite im Browser."""
        self.send_response(200)
        self.send_header("Content-Type", "text/html; charset=utf-8")
        self.end_headers()
        html = """<html><body style="font-family:sans-serif;text-align:center;padding:60px;">
        <h1 style="color:#0a66c2;">✅ LinkedIn verbunden!</h1>
        <p>Du kannst dieses Fenster schließen und zum Terminal zurückkehren.</p>
        </body></html>"""
        self.wfile.write(html.encode("utf-8"))

    def _send_error(self):
        """Zeigt Fehlerseite im Browser."""
        self.send_response(400)
        self.send_header("Content-Type", "text/html; charset=utf-8")
        self.end_headers()
        html = """<html><body style="font-family:sans-serif;text-align:center;padding:60px;">
        <h1 style="color:#cc0000;">❌ Fehler bei der Autorisierung</h1>
        <p>Bitte versuche es erneut.</p>
        </body></html>"""
        self.wfile.write(html.encode("utf-8"))

    def log_message(self, format, *args):
        """Unterdrückt HTTP-Logausgaben."""
        pass


def get_authorization_url() -> str:
    """Erstellt die LinkedIn-Autorisierungs-URL."""
    params = {
        "response_type": "code",
        "client_id": LINKEDIN_CLIENT_ID,
        "redirect_uri": REDIRECT_URI,
        "scope": SCOPES,
        "state": "social_media_automator",
    }
    return f"{AUTHORIZE_URL}?{urllib.parse.urlencode(params)}"


def exchange_code_for_token(auth_code: str) -> dict:
    """Tauscht den Authorization Code gegen einen Access Token."""
    data = {
        "grant_type": "authorization_code",
        "code": auth_code,
        "client_id": LINKEDIN_CLIENT_ID,
        "client_secret": LINKEDIN_CLIENT_SECRET,
        "redirect_uri": REDIRECT_URI,
    }

    response = requests.post(TOKEN_URL, data=data)
    response.raise_for_status()
    return response.json()


def get_user_profile(access_token: str) -> dict:
    """Ruft das LinkedIn-Profil des authentifizierten Benutzers ab."""
    headers = {
        "Authorization": f"Bearer {access_token}",
    }
    response = requests.get(PROFILE_URL, headers=headers)
    response.raise_for_status()
    return response.json()


def save_token_to_env(access_token: str, expires_in: int, person_urn: str,
                      refresh_token: str = "", refresh_expires_in: int = 0):
    """Speichert alle Token-Daten in die .env Datei."""
    env_path = os.path.join(os.path.dirname(os.path.abspath(__file__)), ".env")

    # Bestehende .env lesen
    lines = []
    if os.path.exists(env_path):
        with open(env_path, "r", encoding="utf-8") as f:
            lines = f.readlines()

    # Token-Variablen aktualisieren oder hinzufügen
    expires_at = (datetime.now() + timedelta(seconds=expires_in)).isoformat()
    token_vars = {
        "LINKEDIN_ACCESS_TOKEN": access_token,
        "LINKEDIN_TOKEN_EXPIRES_AT": expires_at,
        "LINKEDIN_PERSON_URN": person_urn,
    }

    if refresh_token:
        token_vars["LINKEDIN_REFRESH_TOKEN"] = refresh_token
        if refresh_expires_in:
            refresh_expires_at = (datetime.now() + timedelta(seconds=refresh_expires_in)).isoformat()
            token_vars["LINKEDIN_REFRESH_TOKEN_EXPIRES_AT"] = refresh_expires_at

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
            # LinkedIn-Abschnitt suchen oder am Ende anfügen
            if not any("LinkedIn" in line for line in new_lines):
                new_lines.append("\n# --- LinkedIn ---\n")
            new_lines.append(f"{key}={value}\n")

    with open(env_path, "w", encoding="utf-8") as f:
        f.writelines(new_lines)


def run_oauth_flow():
    """Führt den kompletten OAuth-Flow durch."""
    print("\n  ════════════════════════════════════════════════")
    print("  LinkedIn - Authentifizierung")
    print("  ════════════════════════════════════════════════\n")

    # Prüfe Konfiguration
    if not LINKEDIN_CLIENT_ID or LINKEDIN_CLIENT_ID == "deine_client_id":
        print("  ❌ LINKEDIN_CLIENT_ID ist nicht konfiguriert.")
        print("  Trage Client-ID und Client-Secret in die .env Datei ein:\n")
        print("  LINKEDIN_CLIENT_ID=deine_client_id")
        print("  LINKEDIN_CLIENT_SECRET=dein_client_secret\n")
        return False

    if not LINKEDIN_CLIENT_SECRET or LINKEDIN_CLIENT_SECRET == "dein_client_secret":
        print("  ❌ LINKEDIN_CLIENT_SECRET ist nicht konfiguriert.")
        return False

    # Lokalen Server starten
    server = http.server.HTTPServer(("localhost", 8888), OAuthCallbackHandler)
    server_thread = threading.Thread(target=server.handle_request)
    server_thread.daemon = True
    server_thread.start()

    # Browser öffnen
    auth_url = get_authorization_url()
    print("  Öffne Browser zur LinkedIn-Anmeldung...")
    print(f"  {auth_url}\n")
    webbrowser.open(auth_url)

    print("  Warte auf Autorisierung...")

    # Auf Callback warten (max 120 Sekunden)
    server_thread.join(timeout=120)
    server.server_close()

    if OAuthCallbackHandler.error:
        print(f"\n  ❌ Fehler: {OAuthCallbackHandler.error}")
        return False

    if not OAuthCallbackHandler.auth_code:
        print("\n  ❌ Zeitüberschreitung. Keine Autorisierung erhalten.")
        return False

    # Token tauschen
    print("  Autorisierung erhalten! Tausche Token...")
    try:
        token_data = exchange_code_for_token(OAuthCallbackHandler.auth_code)
    except requests.RequestException as e:
        print(f"\n  ❌ Token-Fehler: {e}")
        return False

    access_token = token_data["access_token"]
    expires_in = token_data.get("expires_in", 5184000)  # Standard: 60 Tage
    refresh_token = token_data.get("refresh_token", "")
    refresh_expires_in = token_data.get("refresh_token_expires_in", 31536000)  # Standard: 365 Tage

    # Profil abrufen
    print("  Rufe Profil-Daten ab...")
    try:
        profile = get_user_profile(access_token)
        person_id = profile.get("sub", "")
        name = profile.get("name", "Unbekannt")
        person_urn = f"urn:li:person:{person_id}"
    except requests.RequestException as e:
        print(f"\n  ⚠️  Profil konnte nicht abgerufen werden: {e}")
        person_urn = ""
        name = "Unbekannt"

    # Token speichern
    save_token_to_env(access_token, expires_in, person_urn,
                      refresh_token=refresh_token,
                      refresh_expires_in=refresh_expires_in)

    expires_date = (datetime.now() + timedelta(seconds=expires_in)).strftime("%d.%m.%Y")

    print(f"\n  ✅ Erfolgreich verbunden!")
    print(f"  Name:       {name}")
    print(f"  Person-URN: {person_urn}")
    print(f"  Token gültig bis: {expires_date}")
    if refresh_token:
        refresh_date = (datetime.now() + timedelta(seconds=refresh_expires_in)).strftime("%d.%m.%Y")
        print(f"  Refresh-Token bis: {refresh_date} (automatische Erneuerung)")
    print(f"\n  Token wurde in .env gespeichert.\n")

    return True


def refresh_access_token() -> bool:
    """
    Erneuert den Access-Token über den Refresh-Token.

    Funktioniert ohne Browser-Interaktion, solange der
    Refresh-Token gültig ist (365 Tage ab Erstanmeldung).

    Returns:
        True bei Erfolg, False bei Fehler
    """
    refresh_token = os.getenv("LINKEDIN_REFRESH_TOKEN", "")
    if not refresh_token:
        return False

    # Prüfen ob Refresh-Token selbst abgelaufen ist
    refresh_expires = os.getenv("LINKEDIN_REFRESH_TOKEN_EXPIRES_AT", "")
    if refresh_expires:
        try:
            if datetime.now() > datetime.fromisoformat(refresh_expires):
                return False
        except ValueError:
            pass

    client_id = os.getenv("LINKEDIN_CLIENT_ID", "")
    client_secret = os.getenv("LINKEDIN_CLIENT_SECRET", "")

    if not client_id or not client_secret:
        return False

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

    expires_in = token_data.get("expires_in", 5184000)
    new_refresh_token = token_data.get("refresh_token", refresh_token)
    refresh_expires_in = token_data.get("refresh_token_expires_in", 0)
    person_urn = os.getenv("LINKEDIN_PERSON_URN", "")

    save_token_to_env(new_access_token, expires_in, person_urn,
                      refresh_token=new_refresh_token,
                      refresh_expires_in=refresh_expires_in)

    # Umgebungsvariablen im laufenden Prozess aktualisieren
    os.environ["LINKEDIN_ACCESS_TOKEN"] = new_access_token
    os.environ["LINKEDIN_TOKEN_EXPIRES_AT"] = (
        datetime.now() + timedelta(seconds=expires_in)
    ).isoformat()
    if new_refresh_token:
        os.environ["LINKEDIN_REFRESH_TOKEN"] = new_refresh_token

    return True


def check_token() -> bool:
    """
    Prüft ob ein gültiger LinkedIn-Token vorhanden ist.

    Falls der Access-Token abgelaufen ist, wird automatisch
    versucht, ihn über den Refresh-Token zu erneuern.
    """
    token = os.getenv("LINKEDIN_ACCESS_TOKEN", "")
    if not token:
        return False

    expires_at = os.getenv("LINKEDIN_TOKEN_EXPIRES_AT", "")
    if expires_at:
        try:
            expiry = datetime.fromisoformat(expires_at)
            if datetime.now() > expiry:
                # Access-Token abgelaufen → automatisch erneuern
                if refresh_access_token():
                    return True
                return False
        except ValueError:
            pass

    return True


if __name__ == "__main__":
    run_oauth_flow()
