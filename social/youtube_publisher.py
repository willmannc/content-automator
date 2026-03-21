"""
YouTube Publisher - Veröffentlicht Videos als YouTube Shorts.

YouTube erkennt Shorts automatisch wenn:
- Vertikales Format (9:16)
- Unter 60 Sekunden Länge
- #Shorts im Titel oder in der Beschreibung

Nutzt die YouTube Data API v3 mit Resumable Upload.

Voraussetzungen:
- google-api-python-client installiert
- YouTube-Authentifizierung abgeschlossen (youtube_token.json)
"""

import os

import requests
from dotenv import load_dotenv

from social.api_rate_limiter import YOUTUBE_LIMITER

load_dotenv()

UPLOAD_URL = "https://www.googleapis.com/upload/youtube/v3/videos"
VIDEOS_URL = "https://www.googleapis.com/youtube/v3/videos"


class YouTubePublisher:
    """Veröffentlicht Videos als YouTube Shorts."""

    def __init__(self):
        from youtube_auth import get_access_token
        self.access_token = get_access_token()

    def is_configured(self) -> bool:
        """Prüft ob YouTube konfiguriert ist."""
        return bool(self.access_token)

    def _headers(self) -> dict:
        return {
            "Authorization": f"Bearer {self.access_token}",
        }

    def upload_short(self, video_path: str, title: str,
                     description: str = "", tags: list = None,
                     privacy_status: str = "private") -> dict:
        """
        Lädt ein Video als YouTube Short hoch.

        Args:
            video_path: Pfad zur MP4-Datei
            title: Video-Titel (max 100 Zeichen, enthält #Shorts)
            description: Video-Beschreibung
            tags: Liste von Tags
            privacy_status: private, unlisted, public

        Returns:
            Dict mit video_id und URL
        """
        if not os.path.exists(video_path):
            raise FileNotFoundError(f"Video nicht gefunden: {video_path}")

        if tags is None:
            tags = []

        # #Shorts zum Titel hinzufügen wenn nicht vorhanden
        if "#Shorts" not in title and "#shorts" not in title:
            title = f"{title} #Shorts"

        # Titel auf 100 Zeichen begrenzen
        title = title[:100]

        file_size = os.path.getsize(video_path)

        # Schritt 1: Resumable Upload initialisieren
        YOUTUBE_LIMITER.wait_if_needed()

        metadata = {
            "snippet": {
                "title": title,
                "description": description,
                "tags": tags,
                "categoryId": "22",  # People & Blogs
            },
            "status": {
                "privacyStatus": privacy_status,
                "selfDeclaredMadeForKids": False,
                "shorts": {
                    "shortsCreationEligibility": "ELIGIBLE",
                },
            },
        }

        # Upload initiieren
        import json
        init_response = requests.post(
            f"{UPLOAD_URL}?uploadType=resumable&part=snippet,status",
            headers={
                **self._headers(),
                "Content-Type": "application/json; charset=UTF-8",
                "X-Upload-Content-Length": str(file_size),
                "X-Upload-Content-Type": "video/mp4",
            },
            data=json.dumps(metadata),
        )
        init_response.raise_for_status()
        # record_call() entfernt: wait_if_needed() zeichnet bereits auf

        upload_url = init_response.headers.get("Location")
        if not upload_url:
            raise RuntimeError("Keine Upload-URL von YouTube erhalten.")

        # Schritt 2: Video hochladen
        print(f"    Lade Video hoch ({file_size / (1024*1024):.1f} MB)...")

        with open(video_path, "rb") as f:
            upload_response = requests.put(
                upload_url,
                headers={
                    "Content-Type": "video/mp4",
                    "Content-Length": str(file_size),
                },
                data=f,
            )

        upload_response.raise_for_status()
        result = upload_response.json()

        video_id = result.get("id", "")
        video_url = f"https://youtube.com/shorts/{video_id}" if video_id else ""

        print(f"    Video-ID: {video_id}")
        if video_url:
            print(f"    URL: {video_url}")

        return {
            "video_id": video_id,
            "url": video_url,
            "status": result.get("status", {}).get("uploadStatus", ""),
        }

    def publish_campaign_reel(self, post_dir: str,
                               privacy_status: str = "private") -> dict:
        """
        Veröffentlicht ein Kampagnen-Video als YouTube Short.

        Sucht nach carousel_video.mp4 im Post-Ordner. Falls nicht
        vorhanden, werden die Carousel-Slides zu Video konvertiert.

        Args:
            post_dir: Pfad zum Post-Ordner
            privacy_status: private, unlisted, public

        Returns:
            Dict mit video_id und URL
        """
        # Video finden oder erstellen
        video_path = os.path.join(post_dir, "carousel_video.mp4")
        if not os.path.exists(video_path):
            from video_converter import VideoConverter
            converter = VideoConverter()
            video_path = converter.carousel_dir_to_video(post_dir)

        # Caption als Beschreibung
        caption_file = os.path.join(post_dir, "caption.txt")
        description = ""
        if os.path.exists(caption_file):
            with open(caption_file, "r", encoding="utf-8") as f:
                description = f.read().strip()

        # Titel aus Carousel-Content, Caption oder leer
        title = self._extract_title(post_dir, description)

        # Tags aus Hashtags extrahieren
        tags = []
        hashtag_file = os.path.join(post_dir, "hashtags.txt")
        if os.path.exists(hashtag_file):
            with open(hashtag_file, "r", encoding="utf-8") as f:
                hashtag_text = f.read().strip()
            tags = [
                t.strip().lstrip("#")
                for t in hashtag_text.replace(",", " ").split()
                if t.strip()
            ][:15]  # YouTube: max 15 Tags

        return self.upload_short(
            video_path, title, description,
            tags=tags, privacy_status=privacy_status,
        )

    @staticmethod
    def _extract_title(post_dir: str, description: str) -> str:
        """Extrahiert einen sinnvollen Titel aus dem Carousel-Content oder der Caption."""
        import json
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
                        return " – ".join(parts)[:90]
        except (FileNotFoundError, json.JSONDecodeError, KeyError):
            pass
        # Fallback: Erste Zeile der Caption
        if description:
            first_line = description.split("\n")[0].strip()
            if len(first_line) > 10:
                return first_line[:90]
        return ""
