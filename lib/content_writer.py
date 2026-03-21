"""Content-Aufbereitung: Texte umschreiben in Website-Tonalitaet mittels Gemini."""

import os
import re
import time
from dotenv import load_dotenv

try:
    from google import genai
    GEMINI_AVAILABLE = True
except ImportError:
    GEMINI_AVAILABLE = False


# Retry-Konfiguration fuer Gemini API Rate Limits
MAX_RETRIES = 5
BASE_WAIT_SECONDS = 10


def sanitize_legal(text):
    """Ersetzt rechtlich problematische Formulierungen.

    'unabhaengig(er/e/es) Versicherungsmakler' kann zu Abmahnungen fuehren.
    Wird durch sichere Alternativen ersetzt.
    """
    replacements = [
        (r'[Uu]nabh[aä]ngig(?:e[rnms]?)?\s+Versicherungsmakler', 'freier Versicherungsmakler'),
        (r'[Uu]nabh[aä]ngig(?:e[rnms]?)?\s+Beratung', 'persoenliche Beratung'),
        (r'[Uu]nabh[aä]ngig(?:e[rnms]?)?\s+Makler', 'freier Makler'),
        (r'[Uu]nabh[aä]ngig(?:e[rnms]?)?\s+Vermittlung', 'freie Vermittlung'),
        (r'[Uu]nabh[aä]ngig(?:e[rnms]?)?\s+Vergleich', 'umfassender Vergleich'),
    ]
    for pattern, replacement in replacements:
        text = re.sub(pattern, replacement, text)
    if re.search(r'[Uu]nabh[aä]ngig', text):
        print("  WARNUNG: Text enthaelt noch 'unabhaengig' - bitte manuell pruefen!")
    return text


def strip_code_fences(text):
    """Entfernt Markdown-Code-Fences (```html, ```json, ```) aus Text."""
    for prefix in ('```html', '```json', '```'):
        if text.startswith(prefix):
            text = text[len(prefix):]
    if text.endswith('```'):
        text = text[:-3]
    return text.strip()


# Tonalitaet und Stil der Website — aus Brand-Config
from lib import brand as _brand

def _build_brand_voice():
    _name = _brand.person_name()
    _title = _brand.get("company_title", "Versicherungsmakler")
    _city = _brand.city()
    _region = _brand.region()
    _url = _brand.get("urls.site", "")
    return f"""
Du schreibst Texte fuer die Website von {_name}, {_title} in {_city}.

TONALITAET:
- Persoenlich und nahbar, aber professionell
- Ansprache: "Du" (nicht "Sie")
- Vertrauenswuerdig und kompetent, aber nicht belehrend
- Locker und verstaendlich, keine Versicherungs-Fachsprache wo moeglich
- Wenn Fachbegriffe noetig sind, kurz erklaeren
- Aktive Sprache, kurze Saetze
- Regionaler Bezug zu {_city}/{_region} wo sinnvoll

STRUKTUR:
- Klare Ueberschriften (H2, H3)
- Kurze Absaetze (max. 3-4 Saetze)
- Aufzaehlungen/Listen fuer Uebersichtlichkeit
- Mindestens ein Call-to-Action ("Lass dich beraten", "Vereinbare einen Termin")

WICHTIG:
- Kein wortwörtliches Kopieren aus der Quelle
- Inhalte in eigenen Worten wiedergeben
- Mehrwert fuer den Leser bieten
- SEO-relevante Begriffe natuerlich einbauen

LINKS:
- KEINE externen Links einbauen (keine Links zu fremden Websites, Wikipedia, Behoerden etc.)
- KEINE Platzhalter-Links (keine "#", "example.com" oder aehnliches)
- Interne Links sind erlaubt, aber nur wenn die Zielseite tatsaechlich existiert
- Im Zweifel: Lieber keinen Link als einen falschen

VERBOTEN:
- Verwende NIEMALS die Formulierung "unabhaengiger Versicherungsmakler" oder "unabhaengig"!
  Das ist rechtlich problematisch und kann zu teuren Abmahnungen fuehren.
  Stattdessen: "freier Versicherungsmakler", "dein Versicherungsmakler", "Makler" o.ae."""

BRAND_VOICE = _build_brand_voice()


class ContentWriter:
    """Generiert und ueberarbeitet Texte mittels Gemini AI (google-genai SDK)."""

    def __init__(self, config_path=None):
        if not GEMINI_AVAILABLE:
            raise ImportError(
                "google-genai muss installiert sein: pip install google-genai"
            )

        if config_path:
            load_dotenv(config_path)
        else:
            load_dotenv(os.path.join(os.path.dirname(__file__), '..', 'config.env'))

        # Vertex AI (EU-Region, DSGVO-konform) bevorzugen
        gcp_project = os.getenv('GOOGLE_CLOUD_PROJECT', '')
        gcp_location = os.getenv('GOOGLE_CLOUD_LOCATION', 'europe-west4')
        api_key = os.getenv('GEMINI_API_KEY', '')

        if gcp_project:
            self.client = genai.Client(
                vertexai=True,
                project=gcp_project,
                location=gcp_location,
            )
            print(f"  Gemini: Vertex AI ({gcp_location})")
        elif api_key and api_key != 'dein-gemini-api-key':
            self.client = genai.Client(api_key=api_key)
            print("  Gemini: AI Studio (WARNUNG: keine EU-Datenresidenz)")
        else:
            raise ValueError(
                "Weder GOOGLE_CLOUD_PROJECT noch GEMINI_API_KEY konfiguriert in config.env"
            )

        self.text_model = os.getenv('GEMINI_TEXT_MODEL', 'gemini-2.5-flash')

    def _generate_with_retry(self, prompt):
        """Ruft Gemini mit automatischem Retry bei Rate Limits auf.

        Wartet bei 429-Fehlern mit exponentiellem Backoff und versucht es erneut.
        """
        for attempt in range(MAX_RETRIES):
            try:
                response = self.client.models.generate_content(
                    model=self.text_model,
                    contents=prompt,
                )
                return response
            except Exception as e:
                error_str = str(e)
                if '429' in error_str or 'RESOURCE_EXHAUSTED' in error_str:
                    wait = BASE_WAIT_SECONDS * (2 ** attempt)
                    retry_match = re.search(r'retry.*?(\d+)s', error_str, re.IGNORECASE)
                    if retry_match:
                        wait = max(wait, int(retry_match.group(1)) + 2)
                    print(f"  Rate Limit erreicht. Warte {wait}s... (Versuch {attempt + 1}/{MAX_RETRIES})")
                    time.sleep(wait)
                    continue
                else:
                    raise
        raise Exception(f"Gemini API nach {MAX_RETRIES} Versuchen nicht erreichbar (Rate Limit)")

    # Basis-Anweisungen pro Content-Typ
    TYPE_INSTRUCTIONS = {
        'page': (
            "Erstelle einen ausfuehrlichen Seitentext fuer eine Versicherungs-Spartenseite. "
            "Der Text soll ca. 800-1200 Woerter lang sein. "
            "Strukturiere ihn mit H2 und H3 Ueberschriften."
        ),
        'portfolio': (
            "Erstelle einen kompakten Erklaertext fuer einen Lexikon/Info-Eintrag. "
            "Der Text soll ca. 200-400 Woerter lang sein. "
            "Erklaere den Begriff verstaendlich und praxisnah."
        ),
        'post': (
            "Erstelle einen Blog-Beitrag. "
            "Der Text soll ca. 400-800 Woerter lang sein. "
            "Beginne mit einem Aufhaenger, der den Leser fesselt."
        ),
    }

    @staticmethod
    def _sanitize_legal(text):
        """Ersetzt rechtlich problematische Formulierungen."""
        return sanitize_legal(text)

    def _get_type_instruction(self, content_type, extra=''):
        """Gibt die Anweisung fuer den Content-Typ zurueck, optional mit Zusatz."""
        base = self.TYPE_INSTRUCTIONS.get(content_type, self.TYPE_INSTRUCTIONS['page'])
        if extra:
            return f"{base} {extra}"
        return base

    def rewrite_from_pdf(self, pdf_text, page_title, content_type='page'):
        """Schreibt PDF-Inhalt in Website-Tonalitaet um.

        Args:
            pdf_text: Extrahierter PDF-Text
            page_title: Titel der Zielseite
            content_type: 'page', 'post' oder 'portfolio'

        Returns:
            str: Umgeschriebener HTML-Text
        """
        extra = {
            'page': "Fuege am Ende einen Abschnitt 'Haeufige Fragen' (FAQ) hinzu wenn sinnvoll.",
            'portfolio': "Nenne ein konkretes Beispiel wenn moeglich.",
        }
        instruction = self._get_type_instruction(content_type, extra.get(content_type, ''))

        prompt = f"""{BRAND_VOICE}

AUFGABE: {instruction}

THEMA: {page_title}

QUELLMATERIAL (umschreiben, NICHT woertlich uebernehmen):
---
{pdf_text[:8000]}
---

Gib den Text als sauberes HTML zurueck (nur <h2>, <h3>, <p>, <ul>, <li>, <strong>, <em> Tags).
Kein <h1> (wird separat gesetzt). Keine <div> oder <style> Tags."""

        print(f"  Generiere Text fuer: {page_title} ({content_type})...")
        response = self._generate_with_retry(prompt)
        text = strip_code_fences(response.text.strip())

        print(f"  -> {len(text)} Zeichen generiert")
        return self._sanitize_legal(text)

    def generate_from_topic(self, topic, bullet_points='', content_type='page',
                            additional_context=''):
        """Generiert einen Text basierend auf Thema und Stichpunkten.

        Args:
            topic: Thema/Titel
            bullet_points: Stichpunkte als String (zeilenweise)
            content_type: 'page', 'post' oder 'portfolio'
            additional_context: Zusaetzlicher Kontext

        Returns:
            str: Generierter HTML-Text
        """
        extra = {
            'page': "Recherchiere relevante Fakten und Informationen zum Thema.",
        }
        instruction = self._get_type_instruction(content_type, extra.get(content_type, ''))

        prompt = f"""{BRAND_VOICE}

AUFGABE: {instruction}

THEMA: {topic}
"""
        if bullet_points:
            prompt += f"\nSTICHPUNKTE (diese Punkte muessen im Text vorkommen):\n{bullet_points}\n"

        if additional_context:
            prompt += f"\nZUSATZKONTEXT:\n{additional_context}\n"

        prompt += """
Gib den Text als sauberes HTML zurueck (nur <h2>, <h3>, <p>, <ul>, <li>, <strong>, <em> Tags).
Kein <h1> (wird separat gesetzt). Keine <div> oder <style> Tags."""

        print(f"  Generiere Text fuer: {topic} ({content_type})...")
        response = self._generate_with_retry(prompt)
        text = strip_code_fences(response.text.strip())

        print(f"  -> {len(text)} Zeichen generiert")
        return self._sanitize_legal(text)

    def generate_seo_meta(self, title, content_text, content_type='page'):
        """Generiert SEO-Metadaten basierend auf dem fertigen Text.

        Returns:
            dict: {meta_description, focus_keyword, seo_title}
        """
        prompt = f"""Analysiere folgenden Text und erstelle SEO-Metadaten.

TITEL: {title}
TEXT (Auszug):
{content_text[:2000]}

WICHTIG: Verwende die Du-Ansprache (nicht "Sie"). Locker, persoenlich, aber professionell.
VERBOTEN: Verwende NIEMALS "unabhaengig" oder "unabhaengiger Versicherungsmakler"!

Erstelle:
1. meta_description: STRIKT max 145 Zeichen (lieber kuerzer!), mit Keyword, zum Klicken animierend. Du-Ansprache.
2. focus_keyword: 1-3 Woerter, Hauptsuchbegriff
3. seo_title: STRIKT max 55 Zeichen (lieber kuerzer!). Kompakt und praegnant.

Antworte NUR im folgenden Format (eine Zeile pro Feld):
META_DESCRIPTION: ...
FOCUS_KEYWORD: ...
SEO_TITLE: ..."""

        response = self._generate_with_retry(prompt)
        text = response.text.strip()

        result = {}
        for line in text.split('\n'):
            line = line.strip()
            if line.startswith('META_DESCRIPTION:'):
                result['meta_description'] = self._sanitize_legal(line.split(':', 1)[1].strip())
            elif line.startswith('FOCUS_KEYWORD:'):
                result['focus_keyword'] = line.split(':', 1)[1].strip()
            elif line.startswith('SEO_TITLE:'):
                result['seo_title'] = self._sanitize_legal(line.split(':', 1)[1].strip())

        # Falls Laengen ueberschritten: per AI kuerzen lassen (nicht abschneiden)
        meta_desc = result.get('meta_description', '')
        seo_title = result.get('seo_title', '')

        if len(meta_desc) > 150:
            print(f"  Meta-Desc zu lang ({len(meta_desc)} Zeichen), lasse kuerzen...")
            result['meta_description'] = self._shorten_seo_text(
                meta_desc, 145, 'Meta-Description'
            )

        if len(seo_title) > 58:
            print(f"  SEO-Titel zu lang ({len(seo_title)} Zeichen), lasse kuerzen...")
            result['seo_title'] = self._shorten_seo_text(
                seo_title, 55, 'SEO-Titel'
            )

        return result

    def _shorten_seo_text(self, text, max_chars, field_name):
        """Kuerzt einen SEO-Text per AI statt ihn abzuschneiden."""
        prompt = (
            f"Kuerze folgenden {field_name} auf maximal {max_chars} Zeichen.\n"
            f"Behalte die Kernaussage bei. Formuliere sinnvoll um, schneide NICHT einfach ab.\n"
            f"Verwende Du-Ansprache. NIEMALS 'unabhaengig' verwenden.\n\n"
            f"ORIGINAL ({len(text)} Zeichen):\n{text}\n\n"
            f"Antworte NUR mit dem gekuerzten Text (max {max_chars} Zeichen)."
        )
        response = self._generate_with_retry(prompt)
        shortened = response.text.strip().strip('"\'')
        if len(shortened) <= max_chars + 5 and len(shortened) > 10:
            return shortened
        # Letzter Fallback: am Satzende kuerzen
        if len(text) > max_chars:
            cut = text[:max_chars]
            last_dot = cut.rfind('.')
            last_space = cut.rfind(' ')
            if last_dot > max_chars * 0.6:
                return cut[:last_dot + 1]
            elif last_space > max_chars * 0.6:
                return cut[:last_space]
        return text
