"""
TikTok Publisher - Veröffentlicht Posts auf TikTok.

Unterstützte Post-Typen:
- Video (Reel/Carousel-Video)
- Photo Carousel (native TikTok-Bilder, 2-35 Stück)

Nutzt die TikTok Content Posting API v2 mit FILE_UPLOAD.

Hinweis: Unverified TikTok-Apps können nur Private Posts erstellen.
Für öffentliche Posts muss die App verifiziert sein.
"""

import os
import time

import requests
from dotenv import load_dotenv

from social.api_rate_limiter import TIKTOK_LIMITER

load_dotenv()

API_BASE = "https://open.tiktokapis.com/v2"


class TikTokPublisher:
    """Veröffentlicht Posts auf TikTok."""

    def __init__(self):
        self.access_token = os.getenv("TIKTOK_ACCESS_TOKEN", "")

    def is_configured(self) -> bool:
        """Prüft ob TikTok konfiguriert ist."""
        return bool(self.access_token)

    def _headers(self) -> dict:
        return {
            "Authorization": f"Bearer {self.access_token}",
            "Content-Type": "application/json; charset=UTF-8",
        }

    def _upload_headers(self) -> dict:
        return {
            "Authorization": f"Bearer {self.access_token}",
        }

    # ──────────────────────────────────────────────────────────
    #  Video-Publishing (FILE_UPLOAD)
    # ──────────────────────────────────────────────────────────

    def publish_video(self, caption: str, video_path: str,
                      privacy_level: str = "PUBLIC_TO_EVERYONE") -> dict:
        """
        Veröffentlicht ein Video auf TikTok.

        Args:
            caption: Video-Beschreibung (max 2200 Zeichen)
            video_path: Pfad zur MP4-Datei
            privacy_level: SELF_ONLY, MUTUAL_FOLLOW_FRIENDS,
                          FOLLOWER_OF_CREATOR, PUBLIC_TO_EVERYONE

        Returns:
            Dict mit publish_id
        """
        if not os.path.exists(video_path):
            raise FileNotFoundError(f"Video nicht gefunden: {video_path}")

        file_size = os.path.getsize(video_path)
        caption = caption[:2200]

        # Schritt 1: Upload initialisieren
        TIKTOK_LIMITER.wait_if_needed()

        init_data = {
            "post_info": {
                "title": caption,
                "privacy_level": privacy_level,
            },
            "source_info": {
                "source": "FILE_UPLOAD",
                "video_size": file_size,
                "chunk_size": file_size,
                "total_chunk_count": 1,
            },
        }

        response = requests.post(
            f"{API_BASE}/post/publish/video/init/",
            headers=self._headers(),
            json=init_data,
        )
        response.raise_for_status()
        TIKTOK_LIMITER.record_call()

        result = response.json()
        if result.get("error", {}).get("code") != "ok":
            raise RuntimeError(
                f"TikTok Video-Init fehlgeschlagen: "
                f"{result.get('error', {}).get('message', 'Unbekannter Fehler')}"
            )

        publish_id = result["data"]["publish_id"]
        upload_url = result["data"]["upload_url"]

        # Schritt 2: Video hochladen
        print(f"    Lade Video hoch ({file_size / (1024*1024):.1f} MB)...")

        with open(video_path, "rb") as f:
            video_data = f.read()

        upload_headers = {
            "Content-Range": f"bytes 0-{file_size - 1}/{file_size}",
            "Content-Type": "video/mp4",
        }

        upload_response = requests.put(
            upload_url,
            headers=upload_headers,
            data=video_data,
        )
        upload_response.raise_for_status()

        # Schritt 3: Status prüfen
        status = self._wait_for_publish(publish_id)

        return {
            "publish_id": publish_id,
            "status": status,
        }

    # ──────────────────────────────────────────────────────────
    #  Photo Carousel (native TikTok-Bilder)
    # ──────────────────────────────────────────────────────────

    def publish_photo_carousel(self, caption: str, image_paths: list,
                                privacy_level: str = "PUBLIC_TO_EVERYONE") -> dict:
        """
        Veröffentlicht einen nativen Photo-Carousel auf TikTok.

        TikTok Photo Mode unterstützt 2-35 Bilder.

        Args:
            caption: Post-Beschreibung
            image_paths: Liste der Bild-Pfade (min 2, max 35)
            privacy_level: Sichtbarkeit

        Returns:
            Dict mit publish_id
        """
        if len(image_paths) < 2:
            raise ValueError("TikTok Photo Carousel benötigt mindestens 2 Bilder.")
        if len(image_paths) > 35:
            image_paths = image_paths[:35]

        caption = caption[:2200]

        # Schritt 1: Upload initialisieren
        TIKTOK_LIMITER.wait_if_needed()

        init_data = {
            "post_info": {
                "title": caption,
                "privacy_level": privacy_level,
            },
            "source_info": {
                "source": "FILE_UPLOAD",
                "photo_cover_index": 0,
                "photo_images": [
                    os.path.basename(p) for p in image_paths
                ],
            },
            "media_type": "PHOTO",
        }

        response = requests.post(
            f"{API_BASE}/post/publish/content/init/",
            headers=self._headers(),
            json=init_data,
        )
        response.raise_for_status()
        TIKTOK_LIMITER.record_call()

        result = response.json()
        if result.get("error", {}).get("code") != "ok":
            raise RuntimeError(
                f"TikTok Photo-Init fehlgeschlagen: "
                f"{result.get('error', {}).get('message', 'Unbekannter Fehler')}"
            )

        publish_id = result["data"]["publish_id"]
        upload_urls = result["data"].get("upload_urls", [])

        # Schritt 2: Bilder hochladen
        for i, (image_path, upload_url) in enumerate(
            zip(image_paths, upload_urls), 1
        ):
            print(f"    Lade Bild {i}/{len(image_paths)} hoch...")

            with open(image_path, "rb") as f:
                image_data = f.read()

            file_size = len(image_data)
            upload_headers = {
                "Content-Range": f"bytes 0-{file_size - 1}/{file_size}",
                "Content-Type": "image/png",
            }

            upload_response = requests.put(
                upload_url,
                headers=upload_headers,
                data=image_data,
            )
            upload_response.raise_for_status()

        # Schritt 3: Status prüfen
        status = self._wait_for_publish(publish_id)

        return {
            "publish_id": publish_id,
            "status": status,
        }

    # ──────────────────────────────────────────────────────────
    #  Carousel als Video
    # ──────────────────────────────────────────────────────────

    def publish_carousel_as_video(self, caption: str, post_dir: str,
                                   privacy_level: str = "PUBLIC_TO_EVERYONE") -> dict:
        """
        Konvertiert Carousel-PNGs zu Video und postet auf TikTok.

        Args:
            caption: Video-Beschreibung
            post_dir: Post-Ordner mit numerierten PNGs
            privacy_level: Sichtbarkeit

        Returns:
            Dict mit publish_id
        """
        video_path = os.path.join(post_dir, "carousel_video.mp4")

        # Video erstellen falls noch nicht vorhanden
        if not os.path.exists(video_path):
            from video_converter import VideoConverter
            converter = VideoConverter()
            video_path = converter.carousel_dir_to_video(post_dir)

        return self.publish_video(caption, video_path, privacy_level)

    # ──────────────────────────────────────────────────────────
    #  Publish-Status prüfen
    # ──────────────────────────────────────────────────────────

    def _wait_for_publish(self, publish_id: str,
                          timeout: int = 120) -> str:
        """
        Wartet auf den Publish-Status.

        Returns:
            Status-String (PUBLISH_COMPLETE, FAILED, etc.)
        """
        start = time.time()

        while time.time() - start < timeout:
            TIKTOK_LIMITER.wait_if_needed()

            response = requests.post(
                f"{API_BASE}/post/publish/status/fetch/",
                headers=self._headers(),
                json={"publish_id": publish_id},
            )
            TIKTOK_LIMITER.record_call()

            if response.status_code != 200:
                time.sleep(5)
                continue

            result = response.json()
            status = result.get("data", {}).get("status", "")

            if status == "PUBLISH_COMPLETE":
                return status
            elif status in ("FAILED", "PUBLISH_FAILED"):
                error = result.get("data", {}).get(
                    "fail_reason", "Unbekannter Fehler"
                )
                raise RuntimeError(f"TikTok-Post fehlgeschlagen: {error}")

            time.sleep(5)

        raise TimeoutError(
            f"TikTok-Post Timeout nach {timeout}s (publish_id: {publish_id})"
        )

    # ──────────────────────────────────────────────────────────
    #  Convenience: Kampagnen-Post veröffentlichen
    # ──────────────────────────────────────────────────────────

    def publish_campaign_post(self, post_dir: str, post_type: str,
                               privacy_level: str = "PUBLIC_TO_EVERYONE") -> dict:
        """
        Veröffentlicht einen Kampagnen-Post auf TikTok.

        Liest Caption aus dem Post-Ordner und wählt die richtige
        Publishing-Methode basierend auf dem Post-Typ.

        Args:
            post_dir: Pfad zum Post-Ordner
            post_type: carousel, single_image, reel_concept
            privacy_level: Sichtbarkeit

        Returns:
            Dict mit Ergebnis
        """
        import glob

        # Caption lesen
        caption_file = os.path.join(post_dir, "caption.txt")
        caption = ""
        if os.path.exists(caption_file):
            with open(caption_file, "r", encoding="utf-8") as f:
                caption = f.read().strip()

        if post_type == "carousel":
            # Carousel-Slides finden
            slide_paths = sorted(
                glob.glob(os.path.join(post_dir, "[0-9]*.png")),
                key=lambda p: int(
                    os.path.splitext(os.path.basename(p))[0].split("_")[0]
                ),
            )

            if not slide_paths:
                raise FileNotFoundError(
                    f"Keine Carousel-Slides gefunden in: {post_dir}"
                )

            results = {}

            # 1. Native Photo Carousel (wenn mindestens 2 Bilder)
            if len(slide_paths) >= 2:
                print(f"    Poste als Photo Carousel ({len(slide_paths)} Bilder)...")
                try:
                    photo_result = self.publish_photo_carousel(
                        caption, slide_paths, privacy_level
                    )
                    results["photo_carousel"] = photo_result
                    print(f"    ✅ Photo Carousel gepostet!")
                except Exception as e:
                    print(f"    ⚠️  Photo Carousel fehlgeschlagen: {e}")

            # 2. Als Video (für Reichweite)
            print(f"    Poste als Video...")
            try:
                video_result = self.publish_carousel_as_video(
                    caption, post_dir, privacy_level
                )
                results["video"] = video_result
                print(f"    ✅ Video gepostet!")
            except Exception as e:
                print(f"    ⚠️  Video fehlgeschlagen: {e}")

            if not results:
                raise RuntimeError("Kein TikTok-Post erfolgreich.")

            return results

        elif post_type == "reel_concept":
            # Video suchen
            video_path = os.path.join(post_dir, "carousel_video.mp4")
            if not os.path.exists(video_path):
                # Versuche Slides zu Video zu konvertieren
                from video_converter import VideoConverter
                converter = VideoConverter()
                video_path = converter.carousel_dir_to_video(post_dir)

            return self.publish_video(caption, video_path, privacy_level)

        elif post_type == "single_image":
            # Einzelbild als Photo-Post (braucht mindestens 2 für TikTok)
            image_files = sorted(glob.glob(os.path.join(post_dir, "*.png")))
            if len(image_files) >= 2:
                return self.publish_photo_carousel(
                    caption, image_files, privacy_level
                )
            else:
                # Fallback: Als Video konvertieren
                print(f"    TikTok braucht min. 2 Bilder → konvertiere zu Video...")
                return self.publish_carousel_as_video(
                    caption, post_dir, privacy_level
                )

        raise ValueError(f"Unbekannter Post-Typ: {post_type}")
