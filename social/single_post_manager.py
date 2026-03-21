"""
Single-Post-Manager - State-Management für Einzelposts (ohne Kampagne).

Verwaltet den Lebenszyklus eines Einzelposts:
- Erstellen, Laden, Speichern
- Ordnerstruktur anlegen
- Status-Übergänge
"""

import os
import yaml
from datetime import datetime

from config import SINGLE_POSTS_FOLDER


# Single-Post-Status-Reihenfolge
SINGLE_POST_STATUSES = [
    "created",
    "generating",
    "generated",
    "reviewed",
    "scheduled",
    "published",
]


class SinglePost:
    """Repräsentiert einen einzelnen Post (ohne Kampagne)."""

    def __init__(self, post_id: str, data: dict = None):
        self.post_id = post_id
        self.post_dir = os.path.join(SINGLE_POSTS_FOLDER, post_id)
        self._data = data or {}

    @property
    def status(self) -> str:
        return self._data.get("status", "created")

    @status.setter
    def status(self, value: str):
        if value not in SINGLE_POST_STATUSES:
            raise ValueError(f"Ungültiger Status: {value}")
        self._data["status"] = value
        self._data["updated_at"] = datetime.now().isoformat()

    @property
    def platform(self) -> str:
        return self._data.get("platform", "instagram")

    @platform.setter
    def platform(self, value: str):
        if value not in ("instagram", "linkedin", "tiktok"):
            raise ValueError(f"Ungültige Plattform: {value}")
        self._data["platform"] = value

    @property
    def post_type(self) -> str:
        return self._data.get("post_type", "single_image")

    @post_type.setter
    def post_type(self, value: str):
        if value not in ("single_image", "carousel", "reel_concept"):
            raise ValueError(f"Ungültiger Post-Typ: {value}")
        self._data["post_type"] = value

    @property
    def brand_id(self) -> str:
        return self._data.get("brand_id", self._default_brand())

    @brand_id.setter
    def brand_id(self, value: str):
        self._data["brand_id"] = value

    @property
    def topic(self) -> str:
        return self._data.get("topic", "")

    @topic.setter
    def topic(self, value: str):
        self._data["topic"] = value

    @property
    def raw(self) -> dict:
        return self._data

    def _default_brand(self) -> str:
        return "default_linkedin" if self.platform == "linkedin" else "default"

    def save(self):
        """Speichert den Post-State in post_info.yaml."""
        os.makedirs(self.post_dir, exist_ok=True)
        self._data["updated_at"] = datetime.now().isoformat()

        yaml_path = os.path.join(self.post_dir, "post_info.yaml")
        with open(yaml_path, "w", encoding="utf-8") as f:
            yaml.dump(self._data, f, default_flow_style=False,
                      allow_unicode=True, sort_keys=False)


class SinglePostManager:
    """Verwaltet alle Einzelposts - Erstellen, Laden, Auflisten."""

    def __init__(self):
        os.makedirs(SINGLE_POSTS_FOLDER, exist_ok=True)

    def create(self, topic: str, platform: str,
               post_type: str, brand_id: str = None) -> SinglePost:
        """Erstellt einen neuen Einzelpost mit eindeutiger ID."""
        timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
        safe_topic = "".join(
            c if c.isalnum() or c in "-_" else "_"
            for c in topic.lower()
        )[:30].strip("_")
        post_id = f"{platform}_{post_type}_{safe_topic}_{timestamp}"

        data = {
            "post_id": post_id,
            "created_at": datetime.now().isoformat(),
            "updated_at": datetime.now().isoformat(),
            "status": "created",
            "platform": platform,
            "post_type": post_type,
            "type": post_type,
            "topic": topic,
        }

        post = SinglePost(post_id, data)
        if brand_id:
            post.brand_id = brand_id

        post.save()
        return post

    def load(self, post_id: str) -> SinglePost:
        """Lädt einen bestehenden Einzelpost."""
        post_dir = os.path.join(SINGLE_POSTS_FOLDER, post_id)
        yaml_path = os.path.join(post_dir, "post_info.yaml")

        if not os.path.exists(yaml_path):
            raise FileNotFoundError(
                f"Einzelpost nicht gefunden: {post_id}"
            )

        with open(yaml_path, "r", encoding="utf-8") as f:
            data = yaml.safe_load(f)

        return SinglePost(post_id, data)

    def list_posts(self) -> list:
        """Gibt alle Einzelposts mit Status zurück."""
        posts = []
        if not os.path.isdir(SINGLE_POSTS_FOLDER):
            return posts

        for name in sorted(os.listdir(SINGLE_POSTS_FOLDER), reverse=True):
            yaml_path = os.path.join(SINGLE_POSTS_FOLDER, name, "post_info.yaml")
            if os.path.exists(yaml_path):
                try:
                    with open(yaml_path, "r", encoding="utf-8") as f:
                        data = yaml.safe_load(f)
                    posts.append({
                        "id": name,
                        "topic": data.get("topic", "—"),
                        "platform": data.get("platform", "?"),
                        "post_type": data.get("post_type", "?"),
                        "status": data.get("status", "?"),
                        "created_at": data.get("created_at", ""),
                    })
                except Exception:
                    pass

        return posts

    def print_posts(self):
        """Gibt eine formatierte Liste aller Einzelposts aus."""
        posts = self.list_posts()

        if not posts:
            print("\n  Keine Einzelposts vorhanden.")
            print("  Erstelle mit: python main.py --single-post\n")
            return

        print(f"\n  {'='*60}")
        print(f"  Einzelposts ({len(posts)} Posts)")
        print(f"  {'='*60}\n")

        platform_labels = {
            "instagram": "Instagram",
            "linkedin": "LinkedIn",
            "tiktok": "TikTok",
        }

        type_labels = {
            "single_image": "Einzelbild",
            "carousel": "Carousel",
            "reel_concept": "Selfshot-Video",
        }

        status_icons = {
            "created": "📝",
            "generating": "⚙️",
            "generated": "✅",
            "reviewed": "👀",
            "scheduled": "📅",
            "published": "🎉",
        }

        for p in posts:
            icon = status_icons.get(p["status"], "❓")
            plat = platform_labels.get(p["platform"], p["platform"])
            ptype = type_labels.get(p["post_type"], p["post_type"])

            print(f"  {icon} {p['topic']} [{plat} / {ptype}]")
            print(f"     ID: {p['id']}")
            print(f"     Status: {p['status']}")
            print(f"     Erstellt: {p['created_at'][:16]}")
            print()
