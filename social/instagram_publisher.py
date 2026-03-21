"""
Instagram Publisher - Veröffentlicht Posts über die Instagram Graph API.

Unterstützte Post-Typen:
- Carousel (mehrere Bilder)
- Single Image (ein Bild + Caption)
- Story (Cover-Slide als Teaser)
- Reel (Video)
- First Comment (Hashtags im ersten Kommentar)

WICHTIG: Die Instagram Graph API benötigt öffentlich erreichbare Bild-URLs.
Lösung: Bilder werden als unpublished Photos auf die Facebook-Page hochgeladen.
Die URL dieser Photos wird dann für die Instagram-Container verwendet.
"""

import os
import time
from datetime import datetime

import requests
from dotenv import load_dotenv

from social.api_rate_limiter import INSTAGRAM_LIMITER

load_dotenv()

# Facebook Graph API
GRAPH_API_BASE = "https://graph.facebook.com/v21.0"


class InstagramPublisher:
    """Veröffentlicht Posts über die Instagram Graph API."""

    def __init__(self):
        self.user_access_token = os.getenv("FACEBOOK_ACCESS_TOKEN", "")
        self.ig_user_id = os.getenv("INSTAGRAM_BUSINESS_ACCOUNT_ID", "")
        self.page_id = os.getenv("FACEBOOK_PAGE_ID", "")

        # Page-Token wird für Foto-Uploads auf die Facebook-Page benötigt
        self.access_token = self._get_page_token()

    def _get_page_token(self) -> str:
        """
        Leitet den Page Access Token aus dem User Access Token ab.

        Der Endpoint /{page_id}/photos erfordert einen Page-Token.
        Der User-Token allein liefert 403 Forbidden.
        """
        if not self.user_access_token or not self.page_id:
            return self.user_access_token

        try:
            resp = requests.get(
                f"{GRAPH_API_BASE}/{self.page_id}",
                params={
                    "fields": "access_token",
                    "access_token": self.user_access_token,
                },
            )
            resp.raise_for_status()
            page_token = resp.json().get("access_token", "")
            if page_token:
                return page_token
        except Exception as e:
            print(f"  \u26a0\ufe0f Page-Token konnte nicht abgerufen werden: {e}")

        return self.user_access_token

    def is_configured(self) -> bool:
        """Prüft ob Publisher korrekt konfiguriert ist."""
        return bool(self.access_token and self.ig_user_id and self.page_id)

    # ──────────────────────────────────────────────────────────
    #  Bild-Hosting (Upload zu Facebook als Zwischenschritt)
    # ──────────────────────────────────────────────────────────

    def _get_public_image_url(self, image_path: str) -> str:
        """
        Lädt ein Bild als unpublished Photo auf die Facebook-Page hoch
        und gibt die öffentliche URL zurück.

        Dies ist nötig, weil die Instagram Graph API öffentliche URLs
        für image_url erwartet und keine lokalen Dateien akzeptiert.
        """
        INSTAGRAM_LIMITER.wait_if_needed()

        with open(image_path, "rb") as f:
            response = requests.post(
                f"{GRAPH_API_BASE}/{self.page_id}/photos",
                data={
                    "published": "false",
                    "access_token": self.access_token,
                },
                files={"source": f},
            )
        response.raise_for_status()
        photo_id = response.json()["id"]

        # URL des hochgeladenen Fotos abrufen
        INSTAGRAM_LIMITER.wait_if_needed()
        photo_resp = requests.get(
            f"{GRAPH_API_BASE}/{photo_id}",
            params={
                "fields": "images",
                "access_token": self.access_token,
            },
        )
        photo_resp.raise_for_status()
        images = photo_resp.json().get("images", [])

        if not images:
            raise RuntimeError(f"Keine Bild-URL für Photo {photo_id} erhalten.")

        # Größtes Bild zurückgeben
        return images[0]["source"]

    # ──────────────────────────────────────────────────────────
    #  Container-Status-Polling
    # ──────────────────────────────────────────────────────────

    def _wait_for_container(self, creation_id: str, timeout: int = 120):
        """
        Wartet bis ein Media-Container bereit zur Veröffentlichung ist.

        Die Instagram API erstellt Container asynchron. Zwischen Erstellung
        und Publish muss gewartet werden bis status_code == "FINISHED".
        """
        for _ in range(timeout // 3):
            INSTAGRAM_LIMITER.wait_if_needed()
            resp = requests.get(
                f"{GRAPH_API_BASE}/{creation_id}",
                params={
                    "fields": "status_code,status",
                    "access_token": self.access_token,
                },
            )
            resp.raise_for_status()
            data = resp.json()
            status = data.get("status_code", "")

            if status == "FINISHED":
                return
            if status == "ERROR":
                error_msg = data.get("status", "Unbekannter Fehler")
                raise RuntimeError(f"Container-Fehler: {error_msg}")

            time.sleep(3)

        raise TimeoutError(f"Container {creation_id} nicht bereit nach {timeout}s")

    # ──────────────────────────────────────────────────────────
    #  Carousel-Post (mehrere Bilder)
    # ──────────────────────────────────────────────────────────

    def publish_carousel(self, caption: str, image_paths: list,
                         first_comment: str = "") -> dict:
        """
        Veröffentlicht einen Carousel-Post mit mehreren Bildern.

        Args:
            caption: Post-Caption (inkl. Hashtags)
            image_paths: Liste der Bild-Dateipfade (max 20)
            first_comment: Optionaler erster Kommentar (z.B. Hashtags)

        Returns:
            Dict mit media_id und Metadaten
        """
        if not image_paths:
            raise ValueError("Mindestens ein Bild benötigt.")

        # 1. Bilder hochladen und Container pro Bild erstellen
        children_ids = []
        for i, path in enumerate(image_paths, 1):
            print(f"    Lade Slide {i}/{len(image_paths)} hoch...")
            image_url = self._get_public_image_url(path)

            INSTAGRAM_LIMITER.wait_if_needed()
            resp = requests.post(
                f"{GRAPH_API_BASE}/{self.ig_user_id}/media",
                data={
                    "image_url": image_url,
                    "is_carousel_item": "true",
                    "access_token": self.access_token,
                },
            )
            resp.raise_for_status()
            children_ids.append(resp.json()["id"])

        # 2. Carousel-Container erstellen
        print("    Erstelle Carousel...")
        INSTAGRAM_LIMITER.wait_if_needed()
        resp = requests.post(
            f"{GRAPH_API_BASE}/{self.ig_user_id}/media",
            data={
                "caption": caption,
                "media_type": "CAROUSEL",
                "children": ",".join(children_ids),
                "access_token": self.access_token,
            },
        )
        resp.raise_for_status()
        creation_id = resp.json()["id"]

        # 3. Warten bis Container bereit
        print("    Warte auf Verarbeitung...")
        self._wait_for_container(creation_id)

        # 4. Veröffentlichen
        print("    Veröffentliche...")
        INSTAGRAM_LIMITER.wait_if_needed()
        resp = requests.post(
            f"{GRAPH_API_BASE}/{self.ig_user_id}/media_publish",
            data={
                "creation_id": creation_id,
                "access_token": self.access_token,
            },
        )
        resp.raise_for_status()
        media_id = resp.json()["id"]

        # 5. First Comment posten (Hashtags)
        if first_comment:
            self.post_first_comment(media_id, first_comment)

        return {
            "success": True,
            "media_id": media_id,
            "published_at": datetime.now().isoformat(),
        }

    # ──────────────────────────────────────────────────────────
    #  Single Image Post
    # ──────────────────────────────────────────────────────────

    def publish_single_image(self, caption: str, image_path: str,
                              first_comment: str = "") -> dict:
        """
        Veröffentlicht einen Einzelbild-Post.

        Args:
            caption: Post-Caption
            image_path: Pfad zur Bilddatei
            first_comment: Optionaler erster Kommentar

        Returns:
            Dict mit media_id
        """
        print("    Lade Bild hoch...")
        image_url = self._get_public_image_url(image_path)

        # Container erstellen
        INSTAGRAM_LIMITER.wait_if_needed()
        resp = requests.post(
            f"{GRAPH_API_BASE}/{self.ig_user_id}/media",
            data={
                "image_url": image_url,
                "caption": caption,
                "access_token": self.access_token,
            },
        )
        resp.raise_for_status()
        creation_id = resp.json()["id"]

        # Warten und veröffentlichen
        self._wait_for_container(creation_id)

        INSTAGRAM_LIMITER.wait_if_needed()
        resp = requests.post(
            f"{GRAPH_API_BASE}/{self.ig_user_id}/media_publish",
            data={
                "creation_id": creation_id,
                "access_token": self.access_token,
            },
        )
        resp.raise_for_status()
        media_id = resp.json()["id"]

        if first_comment:
            self.post_first_comment(media_id, first_comment)

        return {
            "success": True,
            "media_id": media_id,
            "published_at": datetime.now().isoformat(),
        }

    # ──────────────────────────────────────────────────────────
    #  Story (Cover-Slide als Teaser)
    # ──────────────────────────────────────────────────────────

    def publish_story(self, image_path: str) -> dict:
        """
        Postet ein Bild als Instagram Story (Teaser für den Post).

        Args:
            image_path: Pfad zum Bild (idealerweise der Cover-Slide)

        Returns:
            Dict mit media_id
        """
        print("    Lade Story-Bild hoch...")
        image_url = self._get_public_image_url(image_path)

        INSTAGRAM_LIMITER.wait_if_needed()
        resp = requests.post(
            f"{GRAPH_API_BASE}/{self.ig_user_id}/media",
            data={
                "image_url": image_url,
                "media_type": "STORIES",
                "access_token": self.access_token,
            },
        )
        resp.raise_for_status()
        creation_id = resp.json()["id"]

        self._wait_for_container(creation_id)

        INSTAGRAM_LIMITER.wait_if_needed()
        resp = requests.post(
            f"{GRAPH_API_BASE}/{self.ig_user_id}/media_publish",
            data={
                "creation_id": creation_id,
                "access_token": self.access_token,
            },
        )
        resp.raise_for_status()

        return {
            "success": True,
            "media_id": resp.json()["id"],
            "type": "story",
            "published_at": datetime.now().isoformat(),
        }

    # ──────────────────────────────────────────────────────────
    #  Reel (Video-Post)
    # ──────────────────────────────────────────────────────────

    def publish_reel(self, caption: str, video_path: str,
                     first_comment: str = "",
                     cover_path: str = "") -> dict:
        """
        Veröffentlicht ein Reel (Video-Post).

        HINWEIS: video_url muss eine öffentlich erreichbare URL sein.
        Für lokale Videos wird ein temporärer Upload benötigt.

        Args:
            caption: Post-Caption
            video_path: Pfad zur Video-Datei (MP4)
            first_comment: Optionaler erster Kommentar
            cover_path: Optionaler Pfad zum Cover-Bild

        Returns:
            Dict mit media_id
        """
        # Video muss über eine öffentliche URL verfügbar sein
        # Wir nutzen einen temporären HTTP-Server mit cloudflared
        video_url = self._get_public_video_url(video_path)

        data = {
            "media_type": "REELS",
            "video_url": video_url,
            "caption": caption,
            "access_token": self.access_token,
        }

        # Reel-Cover als Custom-Thumbnail
        if cover_path and os.path.exists(cover_path):
            try:
                cover_url = self._get_public_image_url(cover_path)
                data["cover_url"] = cover_url
                print("    Cover-Bild wird verwendet...")
            except Exception as e:
                print(f"    \u26a0\ufe0f Cover konnte nicht hochgeladen werden: {e}")

        INSTAGRAM_LIMITER.wait_if_needed()
        resp = requests.post(
            f"{GRAPH_API_BASE}/{self.ig_user_id}/media",
            data=data,
        )
        resp.raise_for_status()
        creation_id = resp.json()["id"]

        # Videos brauchen länger zum Verarbeiten
        print("    Warte auf Video-Verarbeitung (kann 1-2 Minuten dauern)...")
        self._wait_for_container(creation_id, timeout=300)

        INSTAGRAM_LIMITER.wait_if_needed()
        resp = requests.post(
            f"{GRAPH_API_BASE}/{self.ig_user_id}/media_publish",
            data={
                "creation_id": creation_id,
                "access_token": self.access_token,
            },
        )
        resp.raise_for_status()
        media_id = resp.json()["id"]

        if first_comment:
            self.post_first_comment(media_id, first_comment)

        return {
            "success": True,
            "media_id": media_id,
            "type": "reel",
            "published_at": datetime.now().isoformat(),
        }

    def _get_public_video_url(self, video_path: str) -> str:
        """
        Macht ein lokales Video über einen temporären Server öffentlich verfügbar.

        Nutzt cloudflared für einen kostenlosen Tunnel.
        Fallback: Fehlermeldung mit Anleitung.
        """
        import http.server
        import subprocess
        import threading
        import re

        video_dir = os.path.dirname(os.path.abspath(video_path))
        video_name = os.path.basename(video_path)

        # Lokalen HTTP-Server starten
        handler = lambda *args: http.server.SimpleHTTPRequestHandler(
            *args, directory=video_dir
        )
        server = http.server.HTTPServer(("localhost", 0), handler)
        port = server.server_address[1]

        server_thread = threading.Thread(target=server.serve_forever, daemon=True)
        server_thread.start()

        # cloudflared Tunnel starten
        try:
            process = subprocess.Popen(
                ["cloudflared", "tunnel", "--url", f"http://localhost:{port}"],
                stdout=subprocess.PIPE,
                stderr=subprocess.PIPE,
            )

            # Tunnel-URL aus stderr parsen
            tunnel_url = None
            deadline = time.time() + 15
            while time.time() < deadline:
                line = process.stderr.readline().decode("utf-8", errors="ignore")
                match = re.search(r"(https://[^\s]+\.trycloudflare\.com)", line)
                if match:
                    tunnel_url = match.group(1)
                    break

            if not tunnel_url:
                server.shutdown()
                process.terminate()
                raise RuntimeError(
                    "cloudflared Tunnel konnte nicht gestartet werden.\n"
                    "  Installiere cloudflared: brew install cloudflared"
                )

            public_url = f"{tunnel_url}/{video_name}"

            # Server und Tunnel am Leben halten (wird nach Upload beendet)
            self._tunnel_server = server
            self._tunnel_process = process

            return public_url

        except FileNotFoundError:
            server.shutdown()
            raise RuntimeError(
                "cloudflared nicht gefunden.\n"
                "  Für Reel-/Video-Uploads installiere: brew install cloudflared"
            )

    def _cleanup_tunnel(self):
        """Beendet den temporären Video-Server und Tunnel."""
        if hasattr(self, "_tunnel_server"):
            self._tunnel_server.shutdown()
            del self._tunnel_server
        if hasattr(self, "_tunnel_process"):
            self._tunnel_process.terminate()
            del self._tunnel_process

    # ──────────────────────────────────────────────────────────
    #  First Comment (Hashtags)
    # ──────────────────────────────────────────────────────────

    def post_first_comment(self, media_id: str, comment_text: str) -> dict:
        """
        Postet einen Kommentar unter einen Instagram-Post.

        Wird typischerweise für die restlichen Hashtags verwendet.

        Args:
            media_id: ID des Instagram-Posts
            comment_text: Kommentar-Text (max 2200 Zeichen)

        Returns:
            Dict mit comment_id
        """
        INSTAGRAM_LIMITER.wait_if_needed()
        resp = requests.post(
            f"{GRAPH_API_BASE}/{media_id}/comments",
            data={
                "message": comment_text[:2200],
                "access_token": self.access_token,
            },
        )
        resp.raise_for_status()

        return {
            "comment_id": resp.json().get("id", ""),
        }

    # ──────────────────────────────────────────────────────────
    #  Facebook Cross-Posting
    # ──────────────────────────────────────────────────────────

    def fb_post_photo(self, caption: str, image_path: str) -> dict:
        """
        Veröffentlicht ein Foto auf der Facebook-Page.

        Args:
            caption: Post-Text
            image_path: Pfad zur Bilddatei

        Returns:
            Dict mit post_id
        """
        INSTAGRAM_LIMITER.wait_if_needed()
        with open(image_path, "rb") as f:
            resp = requests.post(
                f"{GRAPH_API_BASE}/{self.page_id}/photos",
                data={
                    "message": caption,
                    "published": "true",
                    "access_token": self.access_token,
                },
                files={"source": f},
            )
        resp.raise_for_status()
        return {"success": True, "fb_post_id": resp.json().get("id", "")}

    def fb_post_photos(self, caption: str, image_paths: list) -> dict:
        """
        Veröffentlicht mehrere Fotos als Album-Post auf der Facebook-Page.

        Args:
            caption: Post-Text
            image_paths: Liste der Bild-Dateipfade

        Returns:
            Dict mit post_id
        """
        if len(image_paths) == 1:
            return self.fb_post_photo(caption, image_paths[0])

        # Schritt 1: Alle Bilder als unpublished hochladen
        photo_ids = []
        for path in image_paths:
            INSTAGRAM_LIMITER.wait_if_needed()
            with open(path, "rb") as f:
                resp = requests.post(
                    f"{GRAPH_API_BASE}/{self.page_id}/photos",
                    data={
                        "published": "false",
                        "access_token": self.access_token,
                    },
                    files={"source": f},
                )
            resp.raise_for_status()
            photo_ids.append(resp.json()["id"])

        # Schritt 2: Feed-Post mit allen Fotos erstellen
        INSTAGRAM_LIMITER.wait_if_needed()
        data = {
            "message": caption,
            "access_token": self.access_token,
        }
        for i, pid in enumerate(photo_ids):
            data[f"attached_media[{i}]"] = f'{{"media_fbid":"{pid}"}}'

        resp = requests.post(
            f"{GRAPH_API_BASE}/{self.page_id}/feed",
            data=data,
        )
        resp.raise_for_status()
        return {"success": True, "fb_post_id": resp.json().get("id", "")}

    def fb_post_video(self, caption: str, video_path: str) -> dict:
        """
        Veröffentlicht ein Video auf der Facebook-Page.

        Args:
            caption: Post-Text
            video_path: Pfad zur Video-Datei (MP4)

        Returns:
            Dict mit video_id
        """
        INSTAGRAM_LIMITER.wait_if_needed()
        with open(video_path, "rb") as f:
            resp = requests.post(
                f"{GRAPH_API_BASE}/{self.page_id}/videos",
                data={
                    "description": caption,
                    "access_token": self.access_token,
                },
                files={"source": f},
            )
        resp.raise_for_status()
        return {"success": True, "fb_video_id": resp.json().get("id", "")}

    def fb_cross_post(self, post_dir: str, post_type: str) -> dict:
        """
        Cross-postet einen Post-Ordner auf die Facebook-Page.

        Args:
            post_dir: Pfad zum Post-Ordner
            post_type: carousel, single_image, reel_concept

        Returns:
            Dict mit Ergebnis
        """
        # Caption lesen
        caption_path = os.path.join(post_dir, "caption.txt")
        if not os.path.exists(caption_path):
            return {"success": False, "error": "Keine caption.txt"}
        with open(caption_path, "r", encoding="utf-8") as f:
            caption = f.read().strip()

        try:
            if post_type == "carousel":
                slide_paths = sorted([
                    os.path.join(post_dir, f)
                    for f in os.listdir(post_dir)
                    if f.endswith(".png") and f[0].isdigit()
                ])
                if slide_paths:
                    return self.fb_post_photos(caption, slide_paths)
                # Fallback: Einzelbild
                return self._fb_post_single_from_dir(post_dir, caption)

            elif post_type == "single_image":
                return self._fb_post_single_from_dir(post_dir, caption)

            elif post_type == "reel_concept":
                video_path = os.path.join(post_dir, "reel.mp4")
                if not os.path.exists(video_path):
                    video_path = os.path.join(post_dir, "carousel_video.mp4")
                if os.path.exists(video_path):
                    return self.fb_post_video(caption, video_path)
                # Kein Video → Cover-Bild als Foto posten
                cover = os.path.join(post_dir, "reel_cover.png")
                if os.path.exists(cover):
                    return self.fb_post_photo(caption, cover)
                return {"success": False, "error": "Kein Video/Cover für FB"}

            else:
                return {"success": False, "error": f"Unbekannter Typ: {post_type}"}

        except Exception as e:
            return {"success": False, "error": str(e)}

    def fb_post_story_image(self, image_path: str) -> dict:
        """
        Postet ein Bild als Foto auf die Facebook-Page (Story-Äquivalent).

        Facebook Page Stories sind über die API nur eingeschränkt verfügbar.
        Stattdessen wird das Bild als normales Foto gepostet.

        Args:
            image_path: Pfad zum Bild

        Returns:
            Dict mit post_id
        """
        try:
            return self.fb_post_photo("", image_path)
        except Exception as e:
            return {"success": False, "error": str(e)}

    def _fb_post_single_from_dir(self, post_dir: str, caption: str) -> dict:
        """Findet das Einzelbild im Ordner und postet es auf FB."""
        for name in ["image.jpg", "image.png", "image.jpeg"]:
            path = os.path.join(post_dir, name)
            if os.path.exists(path):
                return self.fb_post_photo(caption, path)
        return {"success": False, "error": "Kein Bild gefunden"}

    # ──────────────────────────────────────────────────────────
    #  Kampagnen-Post veröffentlichen (Convenience)
    # ──────────────────────────────────────────────────────────

    def publish_campaign_post(self, post_dir: str, post_type: str) -> dict:
        """
        Veröffentlicht einen generierten Kampagnen-Post.

        Liest caption.txt, first_comment.txt und Medien aus dem Post-Ordner.

        Args:
            post_dir: Pfad zum Post-Ordner
            post_type: Art des Posts (carousel, single_image, reel_concept)

        Returns:
            API-Antwort mit Ergebnis
        """
        # Caption lesen
        caption_path = os.path.join(post_dir, "caption.txt")
        if not os.path.exists(caption_path):
            raise FileNotFoundError(f"Keine caption.txt in {post_dir}")

        with open(caption_path, "r", encoding="utf-8") as f:
            caption = f.read().strip()

        # First Comment lesen (optional)
        first_comment = ""
        first_comment_path = os.path.join(post_dir, "first_comment.txt")
        if os.path.exists(first_comment_path):
            with open(first_comment_path, "r", encoding="utf-8") as f:
                first_comment = f.read().strip()

        if post_type == "carousel":
            # Fallback: wenn keine nummerierten Slides, aber image.png vorhanden
            has_slides = any(
                f.endswith(".png") and f[0].isdigit()
                for f in os.listdir(post_dir)
            )
            if has_slides:
                return self._publish_carousel_from_dir(post_dir, caption, first_comment)
            else:
                print(f"  Kein Carousel-Slides gefunden, versuche als Einzelbild...")
                return self._publish_single_image_from_dir(post_dir, caption, first_comment)
        elif post_type == "single_image":
            return self._publish_single_image_from_dir(post_dir, caption, first_comment)
        elif post_type == "reel_concept":
            return self._publish_reel_from_dir(post_dir, caption, first_comment)
        else:
            raise ValueError(f"Unbekannter Post-Typ: {post_type}")

    def _publish_carousel_from_dir(self, post_dir: str, caption: str,
                                     first_comment: str) -> dict:
        """Veröffentlicht einen Carousel-Post aus einem Post-Ordner."""
        slide_paths = sorted([
            os.path.join(post_dir, f)
            for f in os.listdir(post_dir)
            if f.endswith(".png") and f[0].isdigit()
        ])

        if not slide_paths:
            raise FileNotFoundError(f"Keine Slide-PNGs in {post_dir}")

        return self.publish_carousel(caption, slide_paths, first_comment)

    def _publish_single_image_from_dir(self, post_dir: str, caption: str,
                                         first_comment: str) -> dict:
        """Veröffentlicht einen Einzelbild-Post aus einem Post-Ordner."""
        image_path = None
        for name in ["image.jpg", "image.png", "image.jpeg"]:
            path = os.path.join(post_dir, name)
            if os.path.exists(path):
                image_path = path
                break

        if not image_path:
            raise FileNotFoundError(
                f"Kein Bild gefunden in {post_dir}. "
                f"Lege ein Bild als 'image.jpg' oder 'image.png' ab."
            )

        return self.publish_single_image(caption, image_path, first_comment)

    def _publish_reel_from_dir(self, post_dir: str, caption: str,
                                first_comment: str) -> dict:
        """
        Veröffentlicht ein Reel aus einem Post-Ordner.

        Sucht nach reel.mp4 (oder Fallback carousel_video.mp4).
        Andernfalls werden vorhandene Carousel-PNGs zu einem Video konvertiert.
        """
        video_path = os.path.join(post_dir, "reel.mp4")

        # Fallback: alter Dateiname
        if not os.path.exists(video_path):
            video_path = os.path.join(post_dir, "carousel_video.mp4")

        if not os.path.exists(video_path):
            # Versuche PNGs zu Video zu konvertieren
            slide_paths = sorted([
                os.path.join(post_dir, f)
                for f in os.listdir(post_dir)
                if f.endswith(".png") and f[0].isdigit()
            ])

            if slide_paths:
                try:
                    from video_converter import VideoConverter
                    converter = VideoConverter()
                    video_path = converter.slides_to_video(
                        slide_paths,
                        os.path.join(post_dir, "reel.mp4"),
                    )
                except ImportError:
                    raise RuntimeError(
                        "video_converter nicht verfügbar. "
                        "Installiere moviepy: pip install moviepy"
                    )
            else:
                raise FileNotFoundError(
                    f"Kein Video (reel.mp4) und keine Slides in {post_dir} gefunden."
                )

        # Reel-Cover verwenden wenn vorhanden
        cover_path = os.path.join(post_dir, "reel_cover.png")
        if not os.path.exists(cover_path):
            cover_path = ""

        result = self.publish_reel(caption, video_path, first_comment,
                                    cover_path=cover_path)
        self._cleanup_tunnel()
        return result
