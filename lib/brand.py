"""
Brand-Konfiguration Loader.

Laedt alle site-spezifischen Werte aus config/brand.yaml.
Umgebungsvariablen haben Vorrang (Override).
"""
import os
import yaml
from functools import lru_cache

_BASE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
_BRAND_PATH = os.path.join(_BASE_DIR, "config", "brand.yaml")


@lru_cache(maxsize=1)
def _load():
    """Laedt brand.yaml einmalig (gecacht)."""
    with open(_BRAND_PATH, encoding="utf-8") as f:
        return yaml.safe_load(f)


def get(key, default=None):
    """Holt einen Wert per Dot-Pfad, z.B. 'colors.primary' oder 'cta.primary_label'.

    .env-Variablen ueberschreiben YAML-Werte:
        brand.yaml key 'email' -> Env-Var 'BRAND_EMAIL'
        brand.yaml key 'colors.primary' -> Env-Var 'BRAND_COLORS_PRIMARY'
    """
    # Env-Override: key -> BRAND_KEY (dots -> underscores, uppercase)
    env_key = "BRAND_" + key.upper().replace(".", "_")
    env_val = os.getenv(env_key)
    if env_val is not None:
        return env_val

    data = _load()
    for part in key.split("."):
        if isinstance(data, dict):
            data = data.get(part, default)
        else:
            return default
    return data


def get_all():
    """Gibt die komplette Brand-Config als Dict zurueck."""
    return _load()


# Convenience-Shortcuts
def name():
    return get("name", "Versicherungsmakler")

def person_name():
    return get("person_name", "")

def email():
    return get("email", "")

def city():
    return get("city", "")

def region():
    return get("region", "")

def colors():
    return get("colors", {})

def bookings_url():
    return get("urls.bookings", "")

def seo_title_suffix():
    return get("seo.title_suffix", "")

def regional_cities():
    return get("regional_cities", [])
