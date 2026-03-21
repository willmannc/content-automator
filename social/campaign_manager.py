"""
Kampagnen-Manager - State-Management und Ordner-Verwaltung.

Verwaltet den Lebenszyklus einer Kampagne:
- Erstellen, Laden, Speichern
- Ordnerstruktur anlegen
- Status-Übergänge
"""

import os
import shutil
import glob
import yaml
from datetime import datetime

from config import CAMPAIGNS_FOLDER

ARCHIVE_FOLDER = os.path.join(CAMPAIGNS_FOLDER, "_archiv")


# Kampagnen-Status-Reihenfolge
CAMPAIGN_STATUSES = [
    "topic_defined",
    "assets_ready",
    "researched",
    "strategy_approved",
    "content_planned",
    "generating",
    "texts_generated",
    "texts_approved",
    "generated",
    "pending_review",
    "completed",
]


class Campaign:
    """Repräsentiert eine einzelne Kampagne mit State und Ordnerstruktur."""

    def __init__(self, campaign_id: str, data: dict = None):
        self.campaign_id = campaign_id
        self.campaign_dir = os.path.join(CAMPAIGNS_FOLDER, campaign_id)
        self._data = data or {}

    @property
    def status(self) -> str:
        return self._data.get("status", "topic_defined")

    @status.setter
    def status(self, value: str):
        if value not in CAMPAIGN_STATUSES:
            raise ValueError(f"Ungültiger Status: {value}")
        self._data["status"] = value
        self._data["updated_at"] = datetime.now().isoformat()

    @property
    def platform(self) -> str:
        return self._data.get("platform", "instagram")

    @platform.setter
    def platform(self, value: str):
        if value not in ("instagram", "linkedin"):
            raise ValueError(f"Ungültige Plattform: {value}")
        self._data["platform"] = value

    @property
    def brand_id(self) -> str:
        """Gibt die passende Brand-ID für die gewählte Plattform zurück."""
        return "default_linkedin" if self.platform == "linkedin" else "default"

    @property
    def topic(self) -> dict:
        return self._data.get("topic", {})

    @topic.setter
    def topic(self, value: dict):
        self._data["topic"] = value

    @property
    def assets_info(self) -> dict:
        return self._data.get("assets", {})

    @assets_info.setter
    def assets_info(self, value: dict):
        self._data["assets"] = value

    @property
    def research(self) -> dict:
        return self._data.get("research", {})

    @research.setter
    def research(self, value: dict):
        self._data["research"] = value

    @property
    def research_summary(self) -> str:
        """Gibt den Recherche-Text zurück (aus research.md)."""
        research_file = os.path.join(self.campaign_dir, "research.md")
        if os.path.exists(research_file):
            with open(research_file, "r", encoding="utf-8") as f:
                return f.read()
        return ""

    @property
    def strategy(self) -> dict:
        """Lädt die Strategie aus strategy.yaml."""
        strategy_file = os.path.join(self.campaign_dir, "strategy.yaml")
        if os.path.exists(strategy_file):
            with open(strategy_file, "r", encoding="utf-8") as f:
                return yaml.safe_load(f) or {}
        return self._data.get("strategy", {})

    @strategy.setter
    def strategy(self, value: dict):
        self._data["strategy"] = value

    @property
    def assets_folder(self) -> str:
        return os.path.join(self.campaign_dir, "assets")

    @property
    def posts_folder(self) -> str:
        return os.path.join(self.campaign_dir, "posts")

    @property
    def raw(self) -> dict:
        return self._data

    def save(self):
        """Speichert den Kampagnen-State in campaign.yaml."""
        os.makedirs(self.campaign_dir, exist_ok=True)
        self._data["updated_at"] = datetime.now().isoformat()

        yaml_path = os.path.join(self.campaign_dir, "campaign.yaml")
        with open(yaml_path, "w", encoding="utf-8") as f:
            yaml.dump(self._data, f, default_flow_style=False,
                      allow_unicode=True, sort_keys=False)

    def save_strategy(self, strategy: dict):
        """Speichert die Strategie separat in strategy.yaml."""
        self._data["strategy"] = {"approved": True}
        strategy_file = os.path.join(self.campaign_dir, "strategy.yaml")
        with open(strategy_file, "w", encoding="utf-8") as f:
            yaml.dump(strategy, f, default_flow_style=False,
                      allow_unicode=True, sort_keys=False)

    def save_research(self, research_text: str, metadata: dict = None):
        """Speichert die Recherche-Ergebnisse."""
        research_file = os.path.join(self.campaign_dir, "research.md")
        with open(research_file, "w", encoding="utf-8") as f:
            f.write(research_text)

        if metadata:
            self._data["research"] = metadata

    def create_folder_structure(self):
        """Erstellt die Ordnerstruktur für die Kampagne."""
        os.makedirs(self.campaign_dir, exist_ok=True)
        os.makedirs(self.assets_folder, exist_ok=True)
        os.makedirs(self.posts_folder, exist_ok=True)


class CampaignManager:
    """Verwaltet alle Kampagnen - Erstellen, Laden, Auflisten."""

    def __init__(self):
        os.makedirs(CAMPAIGNS_FOLDER, exist_ok=True)

    def create(self, topic_title: str) -> Campaign:
        """Erstellt eine neue Kampagne mit eindeutiger ID."""
        timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
        safe_title = "".join(
            c if c.isalnum() or c in "-_" else "_"
            for c in topic_title.lower()
        )[:30].strip("_")
        campaign_id = f"{safe_title}_{timestamp}"

        data = {
            "campaign_id": campaign_id,
            "created_at": datetime.now().isoformat(),
            "updated_at": datetime.now().isoformat(),
            "status": "topic_defined",
        }

        campaign = Campaign(campaign_id, data)
        campaign.create_folder_structure()
        campaign.save()
        return campaign

    def load(self, campaign_id: str) -> Campaign:
        """Lädt eine bestehende Kampagne."""
        campaign_dir = os.path.join(CAMPAIGNS_FOLDER, campaign_id)
        yaml_path = os.path.join(campaign_dir, "campaign.yaml")

        if not os.path.exists(yaml_path):
            raise FileNotFoundError(
                f"Kampagne nicht gefunden: {campaign_id}"
            )

        with open(yaml_path, "r", encoding="utf-8") as f:
            data = yaml.safe_load(f)

        return Campaign(campaign_id, data)

    def list_campaigns(self) -> list:
        """Gibt alle Kampagnen mit Status zurück."""
        campaigns = []
        if not os.path.isdir(CAMPAIGNS_FOLDER):
            return campaigns

        for name in sorted(os.listdir(CAMPAIGNS_FOLDER)):
            yaml_path = os.path.join(CAMPAIGNS_FOLDER, name, "campaign.yaml")
            if os.path.exists(yaml_path):
                try:
                    with open(yaml_path, "r", encoding="utf-8") as f:
                        data = yaml.safe_load(f)
                    campaigns.append({
                        "id": name,
                        "topic": data.get("topic", {}).get("title", "—"),
                        "platform": data.get("platform", "instagram"),
                        "status": data.get("status", "unbekannt"),
                        "created_at": data.get("created_at", ""),
                        "updated_at": data.get("updated_at", ""),
                    })
                except Exception:
                    pass

        return campaigns

    def archive_finished(self) -> list:
        """Verschiebt abgeschlossene Kampagnen ins Archiv.

        Eine Kampagne gilt als abgeschlossen wenn KEIN Post mehr einen
        aktiven Status hat (scheduled, generated, pending_review, generating,
        queued). Nur published/rejected/failed Posts = archivierbar.
        """
        os.makedirs(ARCHIVE_FOLDER, exist_ok=True)
        archived = []

        for name in sorted(os.listdir(CAMPAIGNS_FOLDER)):
            campaign_dir = os.path.join(CAMPAIGNS_FOLDER, name)
            if name.startswith("_") or not os.path.isdir(campaign_dir):
                continue

            # Post-Statuses aus post_info.yaml sammeln
            post_infos = glob.glob(os.path.join(campaign_dir, "posts/*/post_info.yaml"))
            if not post_infos:
                continue  # Noch keine Posts generiert

            active_statuses = {"scheduled", "generated", "pending_review",
                               "generating", "queued", "pending"}
            has_active = False

            for pi_path in post_infos:
                try:
                    with open(pi_path) as f:
                        pi = yaml.safe_load(f) or {}
                    st = pi.get("status", pi.get("queue_status", ""))
                    if st in active_statuses:
                        has_active = True
                        break
                except Exception:
                    has_active = True  # Im Zweifel nicht archivieren
                    break

            if has_active:
                continue

            # Auch campaign.yaml Status prüfen
            cy_path = os.path.join(campaign_dir, "campaign.yaml")
            if os.path.exists(cy_path):
                try:
                    with open(cy_path) as f:
                        cy = yaml.safe_load(f) or {}
                    cy_status = cy.get("status", "")
                    if cy_status in active_statuses:
                        continue
                except Exception:
                    continue

            # Verschieben
            dest = os.path.join(ARCHIVE_FOLDER, name)
            if os.path.exists(dest):
                # Duplikat-Schutz
                dest = f"{dest}_{datetime.now().strftime('%Y%m%d%H%M%S')}"
            shutil.move(campaign_dir, dest)
            archived.append(name)

        return archived

    def print_campaigns(self):
        """Gibt eine formatierte Liste aller Kampagnen aus."""
        campaigns = self.list_campaigns()

        if not campaigns:
            print("\n  Keine Kampagnen vorhanden.")
            print("  Starte mit: python main.py --campaign\n")
            return

        print(f"\n  {'='*60}")
        print(f"  Kampagnen-Übersicht ({len(campaigns)} Kampagnen)")
        print(f"  {'='*60}\n")

        for c in campaigns:
            status_icon = {
                "topic_defined": "📝",
                "assets_ready": "📁",
                "researched": "🔍",
                "strategy_approved": "📋",
                "content_planned": "📅",
                "generating": "⚙️",
                "generated": "✅",
                "completed": "🎉",
            }.get(c["status"], "❓")

            platform_label = "LinkedIn" if c["platform"] == "linkedin" else "Instagram"
            print(f"  {status_icon} {c['topic']} [{platform_label}]")
            print(f"     ID: {c['id']}")
            print(f"     Status: {c['status']}")
            print(f"     Erstellt: {c['created_at'][:16]}")
            print()
