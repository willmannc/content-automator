"""
Brand-Konfiguration - lädt markenspezifische Einstellungen aus YAML-Dateien.

Jede Brand hat eigene Templates, Assets, Farben und Content-Einstellungen.
"""

import os
import yaml


BASE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
BRANDS_DIR = os.path.join(BASE_DIR, "brands")


class BrandConfig:
    """Kapselt alle markenspezifischen Einstellungen und Pfade."""

    def __init__(self, brand_id: str):
        self.brand_id = brand_id
        self.brand_dir = os.path.join(BRANDS_DIR, self.brand_id)

        yaml_path = os.path.join(self.brand_dir, "brand.yaml")
        if not os.path.exists(yaml_path):
            raise FileNotFoundError(
                f"Brand-Konfiguration nicht gefunden: {yaml_path}\n"
                f"Verfügbare Brands: {', '.join(list_brands())}"
            )

        with open(yaml_path, "r", encoding="utf-8") as f:
            self._data = yaml.safe_load(f)

        # Aufgelöste Dateisystem-Pfade
        self.templates_dir = os.path.join(self.brand_dir, "templates")
        self.layouts_dir = os.path.join(self.templates_dir, "layouts")
        self.styles_dir = os.path.join(self.templates_dir, "styles")
        self.assets_dir = os.path.join(self.brand_dir, "assets")
        self.fonts_dir = os.path.join(self.assets_dir, "fonts")

    @property
    def display_name(self) -> str:
        return self._data.get("display_name", self.brand_id)

    @property
    def platforms(self) -> list:
        return self._data.get("platforms", [])

    @property
    def colors(self) -> dict:
        return self._data.get("colors", {})

    @property
    def slide_backgrounds(self) -> dict:
        return self._data.get("slide_backgrounds", {})

    @property
    def fonts(self) -> dict:
        return self._data.get("fonts", {})

    @property
    def content(self) -> dict:
        return self._data.get("content", {})

    @property
    def mascot(self) -> dict:
        return self._data.get("mascot", {"enabled": False})

    @property
    def carousel(self) -> dict:
        return self._data.get("carousel", {})

    @property
    def video(self) -> dict:
        return self._data.get("video", {})

    @property
    def posting_times(self) -> dict:
        return self._data.get("posting_times", {})

    @property
    def post_types(self) -> list:
        return self._data.get("post_types", ["carousel"])

    @property
    def raw(self) -> dict:
        """Zugriff auf das vollständige YAML-Dict."""
        return self._data

    @property
    def color_themes(self) -> dict:
        return self.raw.get('color_themes', {})

    @property
    def color_sequences(self) -> list:
        return self.raw.get('color_sequences', [])

    def get_theme(self, theme_name: str) -> dict:
        return self.color_themes.get(theme_name, {})

    def get_sequence(self, sequence_id: str) -> dict:
        for seq in self.color_sequences:
            if seq.get('id') == sequence_id:
                return seq
        return self.color_sequences[0] if self.color_sequences else {}

    @property
    def selected_sequence_path(self) -> str:
        import os
        brand_dir = os.path.dirname(os.path.abspath(__file__))
        return os.path.join(brand_dir, 'brands', self.brand_id, 'selected_sequence.json')

    def get_selected_sequence_id(self) -> str:
        import json, os
        try:
            with open(self.selected_sequence_path) as f:
                return json.load(f).get('sequence_id', 'klassisch')
        except Exception:
            return 'klassisch'

    def set_selected_sequence(self, sequence_id: str):
        import json
        with open(self.selected_sequence_path, 'w') as f:
            json.dump({'sequence_id': sequence_id}, f)

    def __repr__(self) -> str:
        return f"BrandConfig('{self.brand_id}' - {self.display_name})"


def load_brand(brand_id: str = None) -> BrandConfig:
    """Lädt eine Brand-Konfiguration. Fallback auf DEFAULT_BRAND aus config.py."""
    if brand_id is None:
        from config import DEFAULT_BRAND
        brand_id = DEFAULT_BRAND
    return BrandConfig(brand_id)


def list_brands() -> list:
    """Gibt alle verfügbaren Brand-IDs zurück."""
    if not os.path.isdir(BRANDS_DIR):
        return []
    return sorted([
        d for d in os.listdir(BRANDS_DIR)
        if os.path.isfile(os.path.join(BRANDS_DIR, d, "brand.yaml"))
    ])


# --- Zum Testen ---
if __name__ == "__main__":
    print("=== Verfügbare Brands ===")
    for bid in list_brands():
        brand = BrandConfig(bid)
        print(f"  {bid}: {brand.display_name}")
        print(f"    Plattformen: {', '.join(brand.platforms)}")
        print(f"    Farben: {brand.colors}")
        print(f"    Layouts: {brand.layouts_dir}")
        print()
