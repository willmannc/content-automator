# Setup-Guide — Schritt fuer Schritt

Diese Anleitung fuehrt dich durch die komplette Einrichtung des Content Automators.
Du brauchst ca. 30 Minuten.

---

## Schritt 1: Repository einrichten

```bash
git clone https://github.com/DEIN-USER/content-automator.git
cd content-automator
python3 -m venv venv
venv/bin/pip install -r requirements.txt
venv/bin/playwright install chromium
```

## Schritt 2: Config-Dashboard starten

```bash
cp .env.example .env
venv/bin/python3 dashboard.py
```

Oeffne **http://localhost:8080** in deinem Browser.

## Schritt 3: Geschaeftsidentitaet eintragen

Im Dashboard unter **"Geschaeftsidentitaet"**:

| Feld | Beispiel |
|------|---------|
| Name des Inhabers | Max Mustermann |
| Berufsbezeichnung | Versicherungsmakler |
| Stadt | Berlin |
| Region | Berlin-Brandenburg |
| Haupt-Hashtag | #mustermann_versichert |

→ **Speichern** klicken.

## Schritt 4: API-Schluessel einrichten

### Claude API (Pflicht)
1. Gehe zu https://console.anthropic.com/settings/keys
2. Erstelle einen API Key
3. Trage ihn im Dashboard unter **"API-Schluessel"** ein

### Google Gemini (Pflicht fuer Bilder)
1. Gehe zu https://aistudio.google.com/apikey
2. Erstelle einen API Key
3. Trage ihn im Dashboard ein

## Schritt 5: WordPress einrichten (optional)

Nur noetig wenn du Website-Content erstellen willst.

1. In WordPress: Benutzer → Profil → **Anwendungspasswoerter**
2. Neues Passwort erstellen (Name: "Content Automator")
3. Im Dashboard unter **"WordPress"** eintragen:
   - URL: `https://deine-website.de`
   - Benutzername: dein WP-Benutzername
   - Application Password: das generierte Passwort

## Schritt 6: Website-Brand konfigurieren

Im Dashboard unter **"Website-Brand"**:

- Firmenname, Email, Stadt, Region, Bundesland
- **Farben**: Waehle deine Markenfarben mit den Colorpickern
- **SEO**: Titel-Suffix und Meta-Templates
- **CTA-Texte**: Button-Beschriftungen anpassen

## Schritt 7: Social-Media-Brands einrichten

### Instagram/TikTok Brand

Im Dashboard unter **"Social-Brand — Instagram/TikTok"**:

1. **Anzeigename** eintragen
2. **Farben**: Waehle 2 Hauptfarben (Primaer + Akzent)
3. Klicke **"Farbkonzept generieren"** — erzeugt automatisch alle Unterfarben
4. **Logo hochladen** (PNG empfohlen, mind. 200x200px)
5. Optional: Maskottchen aktivieren und Bilder hochladen

### LinkedIn Brand

Gleicher Ablauf unter **"Social-Brand — LinkedIn"**, aber typischerweise:
- Professionellere Farben (z.B. Navy + Gold)
- Kein Maskottchen
- Quadratisches Format (1080x1080px statt Portrait)

## Schritt 8: Social-Media-Konten verbinden (optional)

### Instagram
1. Facebook Developer App erstellen: https://developers.facebook.com/
2. Instagram Business Account ID ermitteln
3. Im Dashboard unter **"Social-Media-Konten"** eintragen

### LinkedIn
1. LinkedIn App erstellen: https://www.linkedin.com/developers/
2. Access Token generieren
3. Person URN ermitteln
4. Im Dashboard eintragen

### Weitere Plattformen
YouTube und TikTok analog — Keys im Dashboard eintragen.

## Schritt 9: Newsletter-Quellen einrichten (optional)

Im Dashboard unter **"Newsletter-Quellen"** kannst du Quellen hinzufuegen:

### Web-Quelle (z.B. VEMA Newsletter-Archiv)
- Typ: Web
- URL der Archiv-Seite eintragen
- Kategorie: privat / gewerbe / beides

### Email-Quelle (z.B. DVB Digitales Vermittlerbuero)
- Typ: Email
- Absender-Adresse eintragen
- Dazu Email-Zugang konfigurieren (IMAP-Server, Email, App-Passwort)

## Schritt 10: Google Fonts waehlen

Die Schriften fuer deine Social-Media-Slides kommen von Google Fonts.
Aendere sie in `brands/default/brand.yaml`:

```yaml
fonts:
  headline: "Roboto Slab"    # Fuer Ueberschriften
  body: "Open Sans"           # Fuer Fliesstext
  source: "google"
```

Verfuegbare Fonts: https://fonts.google.com

## Schritt 11: Erster Test!

### Social-Media-Kampagne erstellen
```bash
venv/bin/python3 main.py --campaign
```

### Website-Blogartikel erstellen
```bash
venv/bin/python3 create.py
```

### Trend-Research starten
```bash
venv/bin/python3 -m social.trend_researcher
```

---

## Automatisierung (optional)

Fuer automatische Ausfuehrung auf macOS LaunchDaemons einrichten.
Vorlagen findest du in `scripts/launchdaemons/`.

| Dienst | Intervall | Zweck |
|--------|-----------|-------|
| Newsletter-Watcher | 2x taeglich | Neue Artikel scrapen |
| Trend-Pipeline | Woechentlich | Trend-Themen finden + Posts erstellen |
| Instagram-Queue | Stuendlich | Geplante Posts veroeffentlichen |
| LinkedIn-Queue | Stuendlich | Geplante Posts veroeffentlichen |

---

## Hilfe

Bei Problemen:
- Pruefe `.env` auf fehlende Werte (Dashboard zeigt Status-Badges)
- Logs unter `logs/`
- Claude Code: `claude` im Terminal starten, Frage stellen
