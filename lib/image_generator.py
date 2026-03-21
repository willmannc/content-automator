"""KI-Bildgenerierung via Google Gemini fuer Versicherungs-Website."""

import os
import io
import re
import time
import tempfile
from slugify import slugify
from dotenv import load_dotenv
from .constants import BRAND_SUFFIX, ALT_SUFFIX

try:
    from google import genai
    from google.genai import types
    from PIL import Image
    GEMINI_AVAILABLE = True
except ImportError:
    GEMINI_AVAILABLE = False

# Mapping: Versicherungstyp -> Bild-Prompt Ergaenzung
IMAGE_THEMES = {
    'kfz': 'a modern car parked safely, insurance protection concept',
    'hausrat': 'a cozy protected home interior, household insurance concept',
    'haftpflicht': 'a protective shield symbol over everyday life, liability insurance',
    'wohngebaeude': 'a beautiful German residential building, property insurance',
    'rechtsschutz': 'scales of justice with a protective element, legal protection',
    'kranken': 'healthcare and medical protection concept, health insurance',
    'reise': 'travel suitcase with protective elements, travel insurance',
    'tier': 'a happy pet (dog/cat) with protective elements, pet insurance',
    'gewerbe': 'a modern office or business, commercial insurance',
    'cyber': 'digital security and data protection concept, cyber insurance',
    'boot': 'a boat on calm water, marine insurance concept',
    'wohnmobil': 'a motorhome/campervan in nature, RV insurance',
    'fahrrad': 'a bicycle with protective elements, bike insurance',
    'unfall': 'personal safety and accident protection concept',
    'pflege': 'caring hands, long-term care insurance concept',
    'altersvorsorge': 'retirement planning, golden years protection concept',
    'bu': 'professional at work, disability insurance protection',
    'default': 'insurance protection concept, professional and trustworthy',
}


class ImageGenerator:
    """Generiert Bilder via Google Gemini (google-genai SDK) fuer die Versicherungs-Website."""

    def __init__(self, config_path=None):
        if not GEMINI_AVAILABLE:
            raise ImportError(
                "google-genai und Pillow muessen installiert sein. "
                "Fuehre aus: pip install google-genai Pillow"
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

        self.image_model = os.getenv('GEMINI_IMAGE_MODEL', 'gemini-2.5-flash-image')
        self.image_width = int(os.getenv('DEFAULT_IMAGE_WIDTH', 1200))
        self.image_height = int(os.getenv('DEFAULT_IMAGE_HEIGHT', 800))

    def _detect_theme(self, title):
        """Erkennt das Versicherungsthema aus dem Titel."""
        title_lower = title.lower()
        for key, theme_prompt in IMAGE_THEMES.items():
            if key != 'default' and key in title_lower:
                return theme_prompt
        return IMAGE_THEMES['default']

    def _build_prompt(self, title, description='', custom_prompt='', style='illustration'):
        """Baut den Bild-Prompt zusammen.

        Args:
            style: 'photo' fuer fotorealistisch mit Menschen,
                   'illustration' fuer konzeptionelle Illustration
        """
        theme = self._detect_theme(title)

        if custom_prompt:
            image_prompt = custom_prompt
        elif style == 'photo':
            image_prompt = (
                f"Create a photorealistic photograph for an insurance website. "
                f"Topic: {title}. Theme: {theme}. "
                f"Style: Professional photography, natural lighting, high detail. "
                f"Include professional-looking people in a real-world setting related to the topic. "
                f"The image should look like a premium stock photo. "
                f"No text, no logos, no illustrations. Landscape format (3:2)."
            )
        else:
            image_prompt = (
                f"Create a professional, modern illustration for an insurance website. "
                f"Topic: {title}. "
                f"Theme: {theme}. "
                f"Style: Clean, professional, trustworthy. Use a varied, vibrant color palette "
                f"with warm and cool tones - not monochrome or dominated by a single color. "
                f"The image should be suitable as a header/featured image for a web page. "
                f"No text in the image. No logos. "
                f"High-quality conceptual illustration style. "
                f"Aspect ratio: landscape (3:2)."
            )

        if description:
            image_prompt += f" Additional context: {description}"

        return image_prompt

    def generate_image(self, title, description='', custom_prompt='', output_dir=None):
        """Generiert ein Bild und speichert es mit korrektem Dateinamen.

        Returns:
            tuple: (file_path, alt_text) oder (None, None) bei Fehler
        """
        if output_dir is None:
            output_dir = tempfile.mkdtemp()

        title_slug = slugify(title, lowercase=True)
        filename = f"{title_slug}-{BRAND_SUFFIX}.jpg"
        alt_text = f"{title} {ALT_SUFFIX}"
        file_path = os.path.join(output_dir, filename)

        prompt = self._build_prompt(title, description, custom_prompt)

        print(f"  Generiere Bild fuer: {title}")
        print(f"  Dateiname: {filename}")
        print(f"  Modell: {self.image_model}")

        max_retries = 5
        base_wait = 10

        for attempt in range(max_retries):
            try:
                response = self.client.models.generate_content(
                    model=self.image_model,
                    contents=prompt,
                    config=types.GenerateContentConfig(
                        response_modalities=['IMAGE'],
                        image_config=types.ImageConfig(
                            aspect_ratio="3:2",
                        ),
                    ),
                )

                if response.parts:
                    for part in response.parts:
                        if part.inline_data is not None:
                            image_data = part.inline_data.data
                            img = Image.open(io.BytesIO(image_data))
                            img = img.convert('RGB')
                            img = img.resize(
                                (self.image_width, self.image_height),
                                Image.LANCZOS
                            )
                            img.save(file_path, 'JPEG', quality=85, optimize=True)
                            print(f"  -> Gespeichert: {file_path}")
                            return file_path, alt_text

                print("  Warnung: Keine Bilddaten in der Antwort")
                return self._generate_placeholder(file_path, title, alt_text)

            except Exception as e:
                error_str = str(e)
                if '429' in error_str or 'RESOURCE_EXHAUSTED' in error_str:
                    wait = base_wait * (2 ** attempt)
                    retry_match = re.search(r'retry.*?(\d+)s', error_str, re.IGNORECASE)
                    if retry_match:
                        wait = max(wait, int(retry_match.group(1)) + 2)
                    print(f"  Rate Limit erreicht. Warte {wait}s... (Versuch {attempt + 1}/{max_retries})")
                    time.sleep(wait)
                    continue
                else:
                    print(f"  Fehler bei Bildgenerierung: {e}")
                    return self._generate_placeholder(file_path, title, alt_text)

        print(f"  Bildgenerierung nach {max_retries} Versuchen fehlgeschlagen (Rate Limit)")
        return self._generate_placeholder(file_path, title, alt_text)

    def generate_linkedin_image(self, title, custom_prompt='', output_dir=None):
        """Generiert ein 1:1 LinkedIn-Bild (1080x1080) mit separatem Gemini-Aufruf.

        Returns:
            tuple: (file_path, alt_text) oder (None, None) bei Fehler
        """
        if output_dir is None:
            output_dir = tempfile.mkdtemp()

        title_slug = slugify(title, lowercase=True)
        filename = f"{title_slug}-linkedin.jpg"
        file_path = os.path.join(output_dir, filename)
        alt_text = f"{title} {ALT_SUFFIX}"

        prompt = self._build_prompt(title, custom_prompt=custom_prompt, style='photo')

        print(f"  Generiere LinkedIn-Bild (1080x1080) fuer: {title}")

        max_retries = 5
        base_wait = 10

        for attempt in range(max_retries):
            try:
                response = self.client.models.generate_content(
                    model=self.image_model,
                    contents=prompt,
                    config=types.GenerateContentConfig(
                        response_modalities=['IMAGE'],
                        image_config=types.ImageConfig(
                            aspect_ratio="1:1",
                        ),
                    ),
                )

                if response.parts:
                    for part in response.parts:
                        if part.inline_data is not None:
                            image_data = part.inline_data.data
                            img = Image.open(io.BytesIO(image_data))
                            img = img.convert('RGB')
                            img = img.resize((1080, 1080), Image.LANCZOS)
                            img.save(file_path, 'JPEG', quality=85, optimize=True)
                            print(f"  -> LinkedIn-Bild gespeichert: {file_path}")
                            return file_path, alt_text

                print("  Warnung: Keine Bilddaten fuer LinkedIn-Bild")
                return None, None

            except Exception as e:
                error_str = str(e)
                if '429' in error_str or 'RESOURCE_EXHAUSTED' in error_str:
                    wait = base_wait * (2 ** attempt)
                    retry_match = re.search(r'retry.*?(\d+)s', error_str, re.IGNORECASE)
                    if retry_match:
                        wait = max(wait, int(retry_match.group(1)) + 2)
                    print(f"  Rate Limit. Warte {wait}s... (Versuch {attempt + 1}/{max_retries})")
                    time.sleep(wait)
                    continue
                else:
                    print(f"  Fehler bei LinkedIn-Bildgenerierung: {e}")
                    return None, None

        print(f"  LinkedIn-Bild nach {max_retries} Versuchen fehlgeschlagen")
        return None, None

    def edit_image(self, existing_image_path, edit_instructions, title, output_dir=None):
        """Bearbeitet ein bestehendes Bild via Gemini (Bild + Anweisung).

        Sendet das bestehende Bild zusammen mit Aenderungsanweisungen an Gemini,
        sodass Konzept und Komposition erhalten bleiben.

        Returns:
            tuple: (file_path, alt_text) oder (None, None) bei Fehler
        """
        if output_dir is None:
            output_dir = tempfile.mkdtemp()
        os.makedirs(output_dir, exist_ok=True)

        title_slug = slugify(title, lowercase=True)
        # Eindeutiger Dateiname pro Edit-Durchlauf (verhindert Browser-Cache-Probleme)
        edit_ts = int(time.time())
        filename = f"{title_slug}-edit-{edit_ts}-{BRAND_SUFFIX}.jpg"
        alt_text = f"{title} {ALT_SUFFIX}"
        file_path = os.path.join(output_dir, filename)

        # Bestehendes Bild laden
        existing_img = Image.open(existing_image_path)

        edit_prompt = (
            f"Edit this image. Keep the overall composition, style, and concept the same. "
            f"Only make the following change: {edit_instructions}"
        )

        print(f"  Bearbeite Bild: {edit_instructions}")
        print(f"  Modell: {self.image_model}")

        max_retries = 5
        base_wait = 10

        for attempt in range(max_retries):
            try:
                response = self.client.models.generate_content(
                    model=self.image_model,
                    contents=[existing_img, edit_prompt],
                    config=types.GenerateContentConfig(
                        response_modalities=['IMAGE'],
                        image_config=types.ImageConfig(
                            aspect_ratio="3:2",
                        ),
                    ),
                )

                if response.parts:
                    for part in response.parts:
                        if part.inline_data is not None:
                            image_data = part.inline_data.data
                            img = Image.open(io.BytesIO(image_data))
                            img = img.convert('RGB')
                            img = img.resize(
                                (self.image_width, self.image_height),
                                Image.LANCZOS
                            )
                            img.save(file_path, 'JPEG', quality=85, optimize=True)
                            print(f"  -> Bearbeitetes Bild gespeichert: {file_path}")
                            return file_path, alt_text

                print("  Warnung: Keine Bilddaten in der Antwort")
                return None, None

            except Exception as e:
                error_str = str(e)
                if '429' in error_str or 'RESOURCE_EXHAUSTED' in error_str:
                    wait = base_wait * (2 ** attempt)
                    retry_match = re.search(r'retry.*?(\d+)s', error_str, re.IGNORECASE)
                    if retry_match:
                        wait = max(wait, int(retry_match.group(1)) + 2)
                    print(f"  Rate Limit erreicht. Warte {wait}s... (Versuch {attempt + 1}/{max_retries})")
                    time.sleep(wait)
                    continue
                else:
                    print(f"  Fehler bei Bildbearbeitung: {e}")
                    return None, None

        print(f"  Bildbearbeitung nach {max_retries} Versuchen fehlgeschlagen (Rate Limit)")
        return None, None

    def _generate_placeholder(self, file_path, title, alt_text):
        """Erstellt ein Platzhalter-Bild wenn die KI nicht verfuegbar ist."""
        print("  Erstelle Platzhalter-Bild...")
        img = Image.new('RGB', (self.image_width, self.image_height), color=(41, 98, 168))

        try:
            from PIL import ImageDraw, ImageFont
            draw = ImageDraw.Draw(img)
            try:
                font = ImageFont.truetype("/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf", 36)
            except (OSError, IOError):
                font = ImageFont.load_default()

            text = title
            bbox = draw.textbbox((0, 0), text, font=font)
            text_width = bbox[2] - bbox[0]
            text_height = bbox[3] - bbox[1]
            x = (self.image_width - text_width) // 2
            y = (self.image_height - text_height) // 2
            draw.text((x, y), text, fill='white', font=font)
        except ImportError:
            pass

        img.save(file_path, 'JPEG', quality=85)
        print(f"  -> Platzhalter gespeichert: {file_path}")
        return file_path, alt_text

    def generate_image_from_url(self, image_url, title, output_dir=None):
        """Laedt ein bestehendes Bild herunter und benennt es korrekt um."""
        import requests as req

        if output_dir is None:
            output_dir = tempfile.mkdtemp()

        title_slug = slugify(title, lowercase=True)
        filename = f"{title_slug}-{BRAND_SUFFIX}.jpg"
        alt_text = f"{title} {ALT_SUFFIX}"
        file_path = os.path.join(output_dir, filename)

        resp = req.get(image_url, timeout=30)
        if resp.status_code == 200:
            img = Image.open(io.BytesIO(resp.content))
            img = img.convert('RGB')
            img = img.resize((self.image_width, self.image_height), Image.LANCZOS)
            img.save(file_path, 'JPEG', quality=85, optimize=True)
            return file_path, alt_text

        return None, None

    def rename_local_image(self, local_path, title, output_dir=None):
        """Benennt ein lokales Bild um und optimiert es."""
        return optimize_local_image(
            local_path, title, output_dir,
            self.image_width, self.image_height,
        )


def optimize_local_image(local_path, title, output_dir=None, width=1200, height=800):
    """Benennt ein lokales Bild um, skaliert und optimiert es.

    Kann ohne ImageGenerator-Instanz verwendet werden.

    Returns:
        tuple: (file_path, alt_text)
    """
    if output_dir is None:
        output_dir = os.path.dirname(local_path)

    title_slug = slugify(title, lowercase=True)
    filename = f"{title_slug}-{BRAND_SUFFIX}.jpg"
    alt_text = f"{title} {ALT_SUFFIX}"
    file_path = os.path.join(output_dir, filename)

    img = Image.open(local_path)
    img = img.convert('RGB')
    img = img.resize((width, height), Image.LANCZOS)
    img.save(file_path, 'JPEG', quality=85, optimize=True)

    return file_path, alt_text
