# Setup-Guide — Schritt fuer Schritt

Du hast bereits das **ai-dev-environment** eingerichtet? Perfekt!
Dann hast du schon Python, VS Code und mindestens einen AI-Zugang.
Diese Anleitung baut darauf auf.

Falls nicht: Richte zuerst das [ai-dev-environment](https://github.com/willmannc/ai-dev-environment) ein.

Dauer: ca. 30-45 Minuten (mit Pausen zum Testen).

---

## Teil 1: Installation

### Schritt 1: Repository klonen

1. Oeffne **VS Code**
2. Druecke `Ctrl+Backtick` (oder `Cmd+Backtick` auf Mac) um das **Terminal** zu oeffnen
3. Tippe folgendes ein und druecke nach jeder Zeile **Enter**:

```bash
cd ~/git
git clone https://github.com/DEIN-USER/content-automator.git
cd content-automator
```

> Falls der Ordner `~/git` nicht existiert: `mkdir -p ~/git` vorher ausfuehren.

### Schritt 2: Python-Umgebung einrichten

Tippe im Terminal:

```bash
python3 -m venv venv
```

Warte bis es fertig ist (keine Ausgabe = gut). Dann:

```bash
venv/bin/pip install -r requirements.txt
```

Das dauert 1-2 Minuten. Am Ende sollte "Successfully installed ..." stehen.

### Schritt 3: Browser-Engine installieren

Der Content Automator rendert Social-Media-Slides mit einem unsichtbaren Browser.
Tippe im Terminal:

```bash
venv/bin/playwright install chromium
```

Warte bis "Chromium ... downloaded" erscheint (ca. 200 MB Download).

### Schritt 4: Projekt in VS Code oeffnen

```bash
code .
```

VS Code oeffnet sich mit dem Projekt. Links siehst du die Dateien.

---

## Teil 2: Konfiguration

Ab jetzt nutzen wir das **Config-Dashboard** — eine Weboberflaeche wo du alles eintragen kannst.

### Schritt 5: Config-Dashboard starten

1. Tippe im Terminal:

```bash
cp .env.example .env
venv/bin/python3 dashboard.py
```

2. Es erscheint: `Running on http://127.0.0.1:8080`
3. Oeffne deinen Browser und gehe zu: **http://localhost:8080**
4. Klicke oben auf den Tab **"Konfiguration"**

> Das Dashboard laeuft solange das Terminal offen ist. Zum Stoppen: `Ctrl+C` im Terminal.

### Schritt 6: Geschaeftsidentitaet eintragen

Ganz oben im Config-Tab findest du **"Geschaeftsidentitaet"**. Klicke darauf und fuelle aus:

| Feld | Was eintragen | Beispiel |
|------|--------------|---------|
| **Name des Inhabers** | Dein voller Name | Max Mustermann |
| **Berufsbezeichnung** | Was du machst | Versicherungsmakler |
| **Stadt** | Dein Firmensitz | Berlin |
| **Region** | Dein Einzugsgebiet | Berlin-Brandenburg |
| **Haupt-Hashtag** | Dein Instagram-Hashtag | #mustermann_versichert |

Klicke **"Speichern"**.

### Schritt 7: API-Schluessel eintragen

Die KI braucht Zugangsdaten. Du hast im ai-dev-environment bereits Keys erstellt.
Falls nicht, hier nochmal:

#### Claude API (PFLICHT — fuer Texte und Fact-Check)

Du hast den Key schon? Er steht in deiner `.env` vom ai-dev-environment als `ANTHROPIC_API_KEY`.

Falls nicht:
1. Oeffne https://console.anthropic.com/settings/keys
2. Klicke **"Create Key"**
3. Kopiere den Key (beginnt mit `sk-ant-api03-...`)

Trage ihn im Dashboard unter **"API-Schluessel"** → **"Anthropic API Key"** ein.
Klicke **"Speichern"**.

#### Google Gemini (PFLICHT — fuer Bilder und Website-Texte)

Du hast den Key schon? Er steht in deiner `.env` vom ai-dev-environment als `GOOGLE_AI_API_KEY`.

Falls nicht:
1. Oeffne https://aistudio.google.com/apikey
2. Klicke **"Create API Key"**
3. Kopiere den Key (beginnt mit `AIza...`)

Trage ihn im Dashboard unter **"Google Gemini API Key"** ein.
Klicke **"Speichern"**.

> **Tipp:** Wenn du im ai-dev-environment **Vertex AI** eingerichtet hast (Google Cloud Projekt),
> kannst du stattdessen die Vertex-AI-Felder ausfuellen (Projekt-ID + Region).
> Das ist DSGVO-konformer weil die Daten in der EU bleiben.

### Schritt 8: Pruefe den Status

Oben im Config-Tab siehst du farbige Badges:
- **Gruen** = konfiguriert
- **Rot** = fehlt noch

Mindestens **Business Identity** und **API Keys** muessen gruen sein.

---

## Teil 3: Dein Erscheinungsbild einrichten

### Schritt 9: Website-Brand konfigurieren

Im Dashboard unter **"Website-Brand"**:

1. **Firmenname** — Dein Firmenname wie er auf der Website erscheint
2. **Email** — Deine Kontakt-Email
3. **Farben** — Klicke auf die farbigen Quadrate und waehle deine Markenfarben:
   - **Primaer**: Deine Hauptfarbe (z.B. Dunkelblau)
   - **Sekundaer**: Etwas dunkler/heller als Primaer
   - **Akzent**: Kontrastfarbe (z.B. Gold oder Orange)
4. **Termin-URL** — Link zu deiner Online-Terminbuchung (z.B. Calendly, Zoho Bookings)

Klicke **"Speichern"**.

### Schritt 10: Social-Media-Brand einrichten

#### Instagram/TikTok

Im Dashboard unter **"Social-Brand — Instagram/TikTok"**:

1. **Anzeigename** eintragen (z.B. "Mein Social Media")
2. **Farben**: Waehle 2 Hauptfarben (Primaer + Akzent)
3. Klicke **"Farbkonzept generieren"** — erzeugt automatisch 6 Farbschemen
4. **Logo hochladen**: Klicke "Datei waehlen", waehle dein Logo (PNG, mind. 200x200px)
5. Pruefe die Vorschau der Farben

#### LinkedIn

Gleicher Ablauf unter **"Social-Brand — LinkedIn"**, aber:
- Professionellere Farben (z.B. Navy + Gold statt knalliges Pink)
- Quadratisches Format (LinkedIn zeigt Posts quadratisch an)

### Schritt 11: Brand-Beispiele hinterlegen (optional, empfohlen)

So lernt die KI deinen Stil:

1. Sammle 3-5 Social-Media-Posts die dir gut gefallen (Screenshots)
2. Kopiere sie in den Ordner: `brands/default/examples/liked/`
3. Optional: Posts die dir NICHT gefallen in `brands/default/examples/disliked/`
4. Im Dashboard unter **Config-Texte** → **"Brand Guide — Instagram/TikTok"** beschreibe deinen Stil in eigenen Worten
5. Klicke im Config-Tab auf **"Brand analysieren"** — Claude analysiert die Beispiele und extrahiert Design-Regeln

Die Regeln werden in `learned_rules.yaml` gespeichert und bei jeder Content-Erstellung beruecksichtigt.

---

## Teil 4: WordPress verbinden (optional)

Nur noetig wenn du automatisch Blogartikel auf deiner Website erstellen willst.

### Schritt 12: WordPress Application Password erstellen

1. Logge dich in dein **WordPress-Admin** ein (https://deine-website.de/wp-admin)
2. Gehe zu **Benutzer** → **Profil** (ganz oben rechts auf deinen Namen klicken)
3. Scrolle ganz nach unten zu **"Anwendungspasswoerter"** (Application Passwords)
4. Gib einen Namen ein: `Content Automator`
5. Klicke **"Neues Anwendungspasswort hinzufuegen"**
6. **WICHTIG:** Kopiere das angezeigte Passwort SOFORT — es wird nur einmal gezeigt!
   (Es sieht so aus: `xxxx xxxx xxxx xxxx xxxx xxxx`)

### Schritt 13: WordPress im Dashboard eintragen

Im Dashboard unter **"WordPress"**:

| Feld | Was eintragen | Beispiel |
|------|--------------|---------|
| **URL** | Deine Website-Adresse | https://deine-website.de |
| **Benutzername** | Dein WP-Benutzername | admin |
| **App Password** | Das Passwort aus Schritt 12 | xxxx xxxx xxxx xxxx xxxx xxxx |

Klicke **"Speichern"**.

---

## Teil 5: Social-Media-Konten verbinden (optional)

Nur noetig wenn du automatisch posten willst. Du kannst auch ohne Konten Content erstellen
und manuell posten.

### Schritt 14: Instagram verbinden

Das ist der aufwaendigste Schritt. Du brauchst:
- Ein Instagram **Business**-Konto (nicht privat!)
- Eine Facebook-Seite die mit dem Instagram-Konto verknuepft ist

1. Gehe zu https://developers.facebook.com/
2. Erstelle eine neue App (Typ: "Business")
3. Fuege das Produkt **"Instagram Graph API"** hinzu
4. Unter Einstellungen → Allgemein findest du **App-ID** und **App-Secret**
5. Generiere einen **Access Token** (mit Berechtigungen: `instagram_basic`, `instagram_content_publish`, `pages_show_list`)
6. Finde deine **Instagram Business Account ID** (im Graph API Explorer: `me/accounts` → Seiten-ID → `instagram_business_account`)

Trage alles im Dashboard unter **"Social-Media-Konten"** → **"Instagram"** ein.

> **Einfacher:** Nutze den [Facebook Graph API Explorer](https://developers.facebook.com/tools/explorer/)
> um die IDs und Tokens zu finden.

### Schritt 15: LinkedIn verbinden

1. Gehe zu https://www.linkedin.com/developers/
2. Erstelle eine neue App
3. Beantrage die Berechtigungen: `w_member_social`, `r_liteprofile`
4. Generiere einen Access Token
5. Finde deine Person URN: `https://api.linkedin.com/v2/me` (mit Token aufrufen → `id` Feld)

Trage im Dashboard unter **"LinkedIn"** ein.

### Weitere Plattformen

YouTube und TikTok funktionieren analog — API-Keys auf der jeweiligen Developer-Seite erstellen
und im Dashboard eintragen.

---

## Teil 6: Newsletter-Quellen einrichten (optional)

Newsletter-Quellen liefern automatisch neue Themen fuer Blogartikel und Social-Media-Posts.

### Schritt 16: Web-Quelle hinzufuegen

1. Gehe im Dashboard auf den Tab **"Website"**
2. Klicke **"Quelle hinzufuegen"**
3. Typ: **Web**
4. Trage die URL deiner Newsletter-Archivseite ein (z.B. VEMA-Landingpage)
5. Waehle Kategorie: privat / gewerbe / beides
6. Klicke **"Hinzufuegen"**

### Schritt 17: Email-Quelle hinzufuegen

Fuer Newsletter die per Email kommen:

1. Klicke **"Quelle hinzufuegen"**
2. Typ: **Email**
3. Trage die Absender-Adresse des Newsletters ein
4. Zusaetzlich brauchst du Email-Zugangsdaten in der .env:

```
EMAIL_IMAP_SERVER=imap.gmail.com
EMAIL_USER=deine@email.de
EMAIL_APP_PASSWORD=dein-app-passwort
```

> **Gmail App-Passwort erstellen:**
> 1. https://myaccount.google.com/apppasswords
> 2. App waehlen: "Mail", Geraet waehlen: "Anderes"
> 3. Name eingeben: "Content Automator"
> 4. Passwort kopieren und in .env eintragen

---

## Teil 7: Erster Test!

### Schritt 18: Social-Media-Kampagne erstellen

Oeffne ein **neues Terminal** in VS Code (`Ctrl+Backtick`) und tippe:

```bash
venv/bin/python3 main.py --campaign
```

Die KI fragt dich nach einem Thema und erstellt Carousel-Slides + Captions.
Die Ergebnisse findest du im Ordner `campaigns/`.

Im Dashboard (Tab **"Social Media"**) siehst du die erstellte Kampagne.

### Schritt 19: Website-Blogartikel erstellen

```bash
venv/bin/python3 create.py
```

Folge dem interaktiven Menu. Ein Blog-Artikel wird geschrieben, fact-gecheckt
und als WordPress-Draft gespeichert.

### Schritt 20: Trend-Research starten

```bash
venv/bin/python3 -m social.trend_researcher
```

Recherchiert aktuelle Versicherungsthemen via Google Trends und Reddit.
Ergebnisse siehst du im Dashboard unter **"Trends"**.

---

## Teil 8: Automatisierung (optional)

Wenn alles funktioniert, kannst du die Tasks automatisch laufen lassen.

### macOS

```bash
sudo bash scripts/setup_tasks_mac.sh
```

### Windows (als Administrator)

```powershell
.\scripts\setup_tasks_windows.ps1
```

Das richtet 5 automatische Tasks ein:

| Task | Intervall | Zweck |
|------|-----------|-------|
| **Dashboard** | Dauerhaft (Autostart) | Web-UI auf Port 8080 |
| **Newsletter-Watcher** | 2x taeglich (08:00 + 18:00) | Neue Artikel scrapen |
| **Trend-Pipeline** | Woechentlich (Sonntag 06:00) | Trends finden + Posts erstellen |
| **Instagram Queue** | Alle 30 Minuten | Geplante Posts veroeffentlichen |
| **LinkedIn Queue** | Alle 30 Minuten | Geplante Posts veroeffentlichen |

---

## Zusammenfassung: Was brauchst du mindestens?

| Was | Woher | Pflicht? |
|-----|-------|----------|
| **Python 3.11+** | ai-dev-environment | Ja |
| **Claude API Key** | ai-dev-environment oder console.anthropic.com | Ja |
| **Gemini API Key** | ai-dev-environment oder aistudio.google.com | Ja |
| **WordPress** | Deine bestehende Website | Nur fuer Blog |
| **Instagram Business Account** | developers.facebook.com | Nur fuer Auto-Posting |
| **LinkedIn App** | linkedin.com/developers | Nur fuer Auto-Posting |

Ohne Social-Media-Konten und WordPress kannst du trotzdem:
- Kampagnen erstellen (Bilder + Texte werden lokal generiert)
- Trend-Research laufen lassen
- Alles im Dashboard reviewen

Du postest dann einfach manuell von den generierten Dateien.

---

## Hilfe

| Problem | Loesung |
|---------|---------|
| Dashboard startet nicht | Pruefe ob Port 8080 frei ist: `lsof -i :8080` |
| "API Key invalid" | Key nochmal pruefen, kein Leerzeichen am Ende? |
| Slides werden nicht gerendert | `venv/bin/playwright install chromium` nochmal ausfuehren |
| WordPress "401 Unauthorized" | Application Password pruefen (mit Leerzeichen, nicht Bindestrichen) |
| Instagram "Permission denied" | App-Berechtigungen in Facebook Developer Console pruefen |
| Config-Badges rot | Im Config-Tab den fehlenden Wert eintragen + speichern |

**Claude Code Hilfe:** Oeffne ein Terminal und tippe `claude` — der KI-Assistent kennt das gesamte Projekt und kann dir helfen.
