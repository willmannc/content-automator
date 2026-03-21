"""Zentrale Konstanten fuer das Content-Tool.

Site-spezifische Werte werden aus config/brand.yaml geladen.
"""

import os
from lib import brand

SITE_NAME = brand.get("name", "Versicherungsmakler")
SITE_URL = os.getenv("WORDPRESS_URL", "https://makler-willmann.de")

BRAND_SUFFIX = brand.get("seo.brand_suffix", "versicherungsmakler")
ALT_SUFFIX = brand.get("seo.image_alt_suffix", SITE_NAME)

# Projekt-Pfade (relativ zum Projekt-Root)
PROJECT_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
CONFIG_PATH = os.path.join(PROJECT_DIR, 'config.env')
ASSETS_DIR = os.path.join(PROJECT_DIR, 'assets')
OUTPUT_DIR = os.path.join(PROJECT_DIR, 'output')
