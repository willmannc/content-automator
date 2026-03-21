"""
LinkedIn Publisher - Veröffentlicht Posts über die LinkedIn API.

Unterstützte Post-Typen:
- Text-Post (Einzelbild mit Storytelling-Text)
- Bild-Post (Text + Bild)
- Dokument-Post (Carousel als PDF)

Die LinkedIn API unterstützt keine nativen Carousels für organische Posts.
Stattdessen werden Carousel-Slides als PDF-Dokument hochgeladen, das
LinkedIn dann als durchblätterbare Slides anzeigt.
"""

import json
import os
import time
from datetime import datetime

import requests
from dotenv import load_dotenv

load_dotenv()

# LinkedIn API Konfiguration
LINKEDIN_API_BASE = "https://api.linkedin.com"
LINKEDIN_VERSION = "202601"


class LinkedInPublisher:
    """Veröffentlicht Posts über die LinkedIn REST API."""

    def __init__(self):
        self.access_token = os.getenv("LINKEDIN_ACCESS_TOKEN", "")
        self.person_urn = os.getenv("LINKEDIN_PERSON_URN", "")

    @property
    def _headers(self) -> dict:
        """Standard-Headers für LinkedIn API-Aufrufe."""
        return {
            "Authorization": f"Bearer {self.access_token}",
            "Content-Type": "application/json",
            "X-Restli-Protocol-Version": "2.0.0",
            "LinkedIn-Version": LINKEDIN_VERSION,
        }

    def is_configured(self) -> bool:
        """Prüft ob Publisher korrekt konfiguriert ist."""
        return bool(self.access_token and self.person_urn)

    # ──────────────────────────────────────────────────────────
    #  Text-Post (nur Text, kein Bild)
    # ──────────────────────────────────────────────────────────

    def publish_text_post(self, text: str) -> dict:
        """
        Veröffentlicht einen reinen Text-Post.

        Args:
            text: Der Post-Text (max 3000 Zeichen)

        Returns:
            API-Antwort mit Post-URN
        """
        payload = {
            "author": self.person_urn,
            "lifecycleState": "PUBLISHED",
            "visibility": "PUBLIC",
            "distribution": {
                "feedDistribution": "MAIN_FEED",
                "targetEntities": [],
                "thirdPartyDistributionChannels": [],
            },
            "commentary": text,
        }

        response = requests.post(
            f"{LINKEDIN_API_BASE}/rest/posts",
            headers=self._headers,
            json=payload,
        )
        response.raise_for_status()

        post_urn = response.headers.get("x-restli-id", "")
        return {
            "success": True,
            "post_urn": post_urn,
            "published_at": datetime.now().isoformat(),
        }

    # ──────────────────────────────────────────────────────────
    #  Bild-Post (Text + Bild)
    # ──────────────────────────────────────────────────────────

    def publish_image_post(self, text: str, image_path: str) -> dict:
        """
        Veröffentlicht einen Post mit Bild.

        Args:
            text: Der Post-Text
            image_path: Pfad zur Bilddatei (JPG/PNG)

        Returns:
            API-Antwort mit Post-URN
        """
        # 1. Bild hochladen
        image_urn = self._upload_image(image_path)

        # 2. Post erstellen
        payload = {
            "author": self.person_urn,
            "lifecycleState": "PUBLISHED",
            "visibility": "PUBLIC",
            "distribution": {
                "feedDistribution": "MAIN_FEED",
                "targetEntities": [],
                "thirdPartyDistributionChannels": [],
            },
            "commentary": text,
            "content": {
                "media": {
                    "id": image_urn,
                },
            },
        }

        response = requests.post(
            f"{LINKEDIN_API_BASE}/rest/posts",
            headers=self._headers,
            json=payload,
        )
        response.raise_for_status()

        post_urn = response.headers.get("x-restli-id", "")
        return {
            "success": True,
            "post_urn": post_urn,
            "image_urn": image_urn,
            "published_at": datetime.now().isoformat(),
        }

    # ──────────────────────────────────────────────────────────
    #  Dokument-Post (Carousel als PDF)
    # ──────────────────────────────────────────────────────────

    def publish_document_post(self, text: str, pdf_path: str,
                               title: str = "") -> dict:
        """
        Veröffentlicht einen Carousel-Post als PDF-Dokument.

        LinkedIn zeigt PDFs als durchblätterbare Slides an -
        das ist der Weg für organische Carousel-Posts.

        Args:
            text: Der Post-Text
            pdf_path: Pfad zur PDF-Datei
            title: Titel des Dokuments (optional)

        Returns:
            API-Antwort mit Post-URN
        """
        # 1. PDF hochladen
        document_urn = self._upload_document(pdf_path, title=title)

        # 2. Post erstellen
        payload = {
            "author": self.person_urn,
            "lifecycleState": "PUBLISHED",
            "visibility": "PUBLIC",
            "distribution": {
                "feedDistribution": "MAIN_FEED",
                "targetEntities": [],
                "thirdPartyDistributionChannels": [],
            },
            "commentary": text,
            "content": {
                "media": {
                    "id": document_urn,
                    "title": title or "Carousel",
                },
            },
        }

        response = requests.post(
            f"{LINKEDIN_API_BASE}/rest/posts",
            headers=self._headers,
            json=payload,
        )
        response.raise_for_status()

        post_urn = response.headers.get("x-restli-id", "")
        return {
            "success": True,
            "post_urn": post_urn,
            "document_urn": document_urn,
            "published_at": datetime.now().isoformat(),
        }

    # ──────────────────────────────────────────────────────────
    #  Bild-Upload
    # ──────────────────────────────────────────────────────────

    def _upload_image(self, image_path: str) -> str:
        """
        Lädt ein Bild über die LinkedIn Images API hoch.

        Returns:
            Die Image-URN (urn:li:image:...)
        """
        # 1. Upload initialisieren
        init_payload = {
            "initializeUploadRequest": {
                "owner": self.person_urn,
            }
        }

        init_response = requests.post(
            f"{LINKEDIN_API_BASE}/rest/images?action=initializeUpload",
            headers=self._headers,
            json=init_payload,
        )
        init_response.raise_for_status()
        init_data = init_response.json()

        upload_url = init_data["value"]["uploadUrl"]
        image_urn = init_data["value"]["image"]

        # 2. Bilddatei hochladen
        with open(image_path, "rb") as f:
            image_data = f.read()

        upload_headers = {
            "Authorization": f"Bearer {self.access_token}",
            "Content-Type": "application/octet-stream",
        }

        upload_response = requests.put(
            upload_url,
            headers=upload_headers,
            data=image_data,
        )
        upload_response.raise_for_status()

        return image_urn

    # ──────────────────────────────────────────────────────────
    #  Dokument-Upload (PDF)
    # ──────────────────────────────────────────────────────────

    def _upload_document(self, pdf_path: str, title: str = "") -> str:
        """
        Lädt ein PDF-Dokument über die LinkedIn Documents API hoch.

        Returns:
            Die Document-URN (urn:li:document:...)
        """
        # 1. Upload initialisieren
        init_payload = {
            "initializeUploadRequest": {
                "owner": self.person_urn,
            }
        }

        init_response = requests.post(
            f"{LINKEDIN_API_BASE}/rest/documents?action=initializeUpload",
            headers=self._headers,
            json=init_payload,
        )
        init_response.raise_for_status()
        init_data = init_response.json()

        upload_url = init_data["value"]["uploadUrl"]
        document_urn = init_data["value"]["document"]

        # 2. PDF hochladen
        with open(pdf_path, "rb") as f:
            pdf_data = f.read()

        upload_headers = {
            "Authorization": f"Bearer {self.access_token}",
            "Content-Type": "application/octet-stream",
        }

        upload_response = requests.put(
            upload_url,
            headers=upload_headers,
            data=pdf_data,
        )
        upload_response.raise_for_status()

        return document_urn

    # ──────────────────────────────────────────────────────────
    #  PNG-Slides zu PDF konvertieren
    # ──────────────────────────────────────────────────────────

    @staticmethod
    def slides_to_pdf(slide_paths: list, output_path: str) -> str:
        """
        Konvertiert PNG-Slides in ein einzelnes PDF für LinkedIn-Carousels.

        Args:
            slide_paths: Liste der PNG-Dateipfade (in Reihenfolge)
            output_path: Ausgabepfad für die PDF-Datei

        Returns:
            Pfad zur erstellten PDF-Datei
        """
        from PIL import Image

        images = []
        for path in slide_paths:
            img = Image.open(path).convert("RGB")
            images.append(img)

        if not images:
            raise ValueError("Keine Slides zum Konvertieren gefunden.")

        # Erstes Bild als Basis, restliche als weitere Seiten
        images[0].save(
            output_path,
            save_all=True,
            append_images=images[1:],
            resolution=150.0,
        )

        return output_path

    # ──────────────────────────────────────────────────────────
    #  Kampagnen-Post veröffentlichen (Convenience-Methode)
    # ──────────────────────────────────────────────────────────

    def publish_campaign_post(self, post_dir: str, post_type: str) -> dict:
        """
        Veröffentlicht einen generierten Kampagnen-Post.

        Liest caption.txt und die passenden Medien aus dem Post-Ordner.

        Args:
            post_dir: Pfad zum Post-Ordner (z.B. campaigns/.../posts/post_01_linkedin_carousel/)
            post_type: Art des Posts (carousel, single_image)

        Returns:
            API-Antwort mit Ergebnis
        """
        # Caption lesen
        caption_path = os.path.join(post_dir, "caption.txt")
        if not os.path.exists(caption_path):
            raise FileNotFoundError(f"Keine caption.txt in {post_dir}")

        with open(caption_path, "r", encoding="utf-8") as f:
            caption = f.read().strip()

        if post_type == "carousel":
            return self._publish_carousel_from_dir(post_dir, caption)
        elif post_type == "single_image":
            return self._publish_single_image_from_dir(post_dir, caption)
        else:
            # Fallback: Nur Text
            return self.publish_text_post(caption)

    def _publish_carousel_from_dir(self, post_dir: str, caption: str) -> dict:
        """Veröffentlicht einen Carousel-Post aus einem Post-Ordner."""
        # Slide-PNGs finden
        slide_paths = sorted([
            os.path.join(post_dir, f)
            for f in os.listdir(post_dir)
            if f.endswith(".png") and f[0].isdigit()
        ])

        if not slide_paths:
            raise FileNotFoundError(f"Keine Slide-PNGs in {post_dir}")

        # PNGs zu PDF konvertieren
        pdf_path = os.path.join(post_dir, "carousel.pdf")
        self.slides_to_pdf(slide_paths, pdf_path)

        # Titel aus dem Carousel-Content ableiten (Cover-Slide Headline)
        title = self._extract_carousel_title(post_dir)

        return self.publish_document_post(caption, pdf_path, title=title)

    @staticmethod
    def _extract_carousel_title(post_dir: str) -> str:
        """Extrahiert den Titel aus der carousel_content.json (Cover-Slide Headline)."""
        content_path = os.path.join(post_dir, "carousel_content.json")
        try:
            with open(content_path, "r", encoding="utf-8") as f:
                content = json.load(f)
            slides = content.get("slides", [])
            for slide in slides:
                if slide.get("template") == "cover":
                    headline_lines = slide.get("content", {}).get("headline_lines", [])
                    parts = [line["text"] for line in headline_lines if line.get("text")]
                    if parts:
                        return " – ".join(parts)
        except (FileNotFoundError, json.JSONDecodeError, KeyError):
            pass
        return ""

    def _publish_single_image_from_dir(self, post_dir: str, caption: str) -> dict:
        """Veröffentlicht einen Einzelbild-Post aus einem Post-Ordner."""
        # Bild suchen (image.jpg, image.png oder erstes Bild)
        image_path = None
        for name in ["image.jpg", "image.png", "image.jpeg"]:
            path = os.path.join(post_dir, name)
            if os.path.exists(path):
                image_path = path
                break

        if image_path:
            return self.publish_image_post(caption, image_path)
        else:
            # Kein Bild vorhanden → nur Text posten
            return self.publish_text_post(caption)
