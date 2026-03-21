"""
Foto-Generator - erstellt KI-generierte Fotos via Google Imagen 3.

Wird für Single-Image Posts verwendet, wenn das Thema ein echtes Foto
statt einer Infografik erfordert (emotionale, szenische Bilder).

Voraussetzung: GOOGLE_AI_API_KEY in .env
(kostenlos erstellen: https://aistudio.google.com/apikey)
"""

import os

from config import GOOGLE_AI_API_KEY, GOOGLE_CLOUD_PROJECT, GOOGLE_CLOUD_LOCATION


def generate_photo(prompt: str, output_path: str,
                   size: str = "portrait") -> str:
    """
    Generiert ein Foto mit Google Imagen 3 und speichert es lokal.

    Args:
        prompt: Bildbeschreibung für Imagen 3.
        output_path: Pfad für das gespeicherte Bild (PNG).
        size: 'portrait' (3:4), 'square' (1:1), 'landscape' (4:3),
              'story' (9:16).

    Returns:
        Absoluter Pfad zum generierten Bild.

    Raises:
        ValueError: Wenn keine Google-API konfiguriert ist.
        RuntimeError: Wenn die Bildgenerierung fehlschlägt.
    """
    if not GOOGLE_AI_API_KEY and not GOOGLE_CLOUD_PROJECT:
        raise ValueError(
            "Weder GOOGLE_CLOUD_PROJECT noch GOOGLE_AI_API_KEY konfiguriert.\n"
            "Für DSGVO-konforme Nutzung: GOOGLE_CLOUD_PROJECT in .env setzen."
        )

    try:
        from google import genai
        from google.genai import types
    except ImportError:
        raise ImportError(
            "google-genai Paket nicht installiert. "
            "Installiere mit: pip install google-genai"
        )

    aspect_ratio_map = {
        "portrait": "3:4",
        "square": "1:1",
        "landscape": "4:3",
        "story": "9:16",
    }
    aspect_ratio = aspect_ratio_map.get(size, "3:4")

    if GOOGLE_CLOUD_PROJECT:
        client = genai.Client(
            vertexai=True,
            project=GOOGLE_CLOUD_PROJECT,
            location=GOOGLE_CLOUD_LOCATION,
        )
    else:
        client = genai.Client(api_key=GOOGLE_AI_API_KEY)

    try:
        response = client.models.generate_images(
            model="imagen-3.0-generate-002",
            prompt=prompt,
            config=types.GenerateImagesConfig(
                number_of_images=1,
                aspect_ratio=aspect_ratio,
            ),
        )
    except Exception as e:
        raise RuntimeError(f"Imagen 3 Fehler: {e}")

    if not response.generated_images:
        raise RuntimeError("Kein Bild von Imagen 3 erhalten.")

    # Bild speichern
    os.makedirs(os.path.dirname(output_path), exist_ok=True)
    response.generated_images[0].image.save(output_path)

    print(f"         Foto generiert: {os.path.basename(output_path)}")
    return os.path.abspath(output_path)


def is_available() -> bool:
    """Prüft ob die Foto-Generierung verfügbar ist (API-Key + Paket)."""
    if not GOOGLE_AI_API_KEY:
        return False
    try:
        from google import genai  # noqa: F401
        return True
    except ImportError:
        return False
