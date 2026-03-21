"""
Bild-Generator für Instagram Carousel Posts.

Rendert HTML/CSS-Templates zu PNG-Bildern mittels Playwright (Chromium).
Unterstützt verschiedene Slide-Typen: Cover, Content (Bullets/Checklist), Stats, CTA.
"""

import os
import re
import tempfile
from datetime import datetime
from jinja2 import Environment, FileSystemLoader
from playwright.sync_api import sync_playwright


# --- Style-Override → CSS-Selector Mapping ---

# Einfache 1:1 Feld-Mappings (Template-unabhängig)
_FIELD_CSS = {
    "hook": ".hook-text",
    "subhook": ".subhook",
    "hashtag": ".hashtag",
    "intro": ".intro-text",
    "body": ".body-text",
    "highlight": ".highlight-box",
    "subtitle": ".subtitle",
    "cta_text": ".speech-bubble",
}

# Headline ist template-spezifisch
_HEADLINE_CSS = {
    "content_stats": ".stat-headline",
    "content_checklist": ".headline",
    "cta": ".headline",
}


def _resolve_css_selector(template_name: str, field_key: str):
    """Wandelt einen Feld-Key in einen CSS-Selector um."""
    if field_key in _FIELD_CSS:
        return _FIELD_CSS[field_key]

    if field_key == "headline":
        return _HEADLINE_CSS.get(template_name)

    # headline_lines_N_text (cover)
    m = re.match(r'headline_lines_(\d+)_text', field_key)
    if m:
        n = int(m.group(1))
        return f".content > div:first-child > div:nth-child({n + 1})"

    # headline_N_text (checklist, cta - headline als Array)
    m = re.match(r'headline_(\d+)_text', field_key)
    if m:
        n = int(m.group(1))
        return f".headline span:nth-child({n + 1})"

    # header_lines_N_text (content_bullets)
    m = re.match(r'header_lines_(\d+)_text', field_key)
    if m:
        n = int(m.group(1))
        return f".header-box .stencil-line:nth-child({n + 1})"

    # bullets_N_title / bullets_N_desc
    m = re.match(r'bullets_(\d+)_(title|desc)', field_key)
    if m:
        n, part = int(m.group(1)), m.group(2)
        return f".bullet-item:nth-child({n + 1}) .bullet-{part}"

    # stats_N_number / stats_N_label
    m = re.match(r'stats_(\d+)_(number|label)', field_key)
    if m:
        n, part = int(m.group(1)), m.group(2)
        return f".stat-row:nth-child({n + 1}) .stat-{part}"

    # items_N (checklist)
    m = re.match(r'items_(\d+)', field_key)
    if m:
        n = int(m.group(1))
        return f".check-item:nth-child({n + 1}) .check-text"

    return None


def _build_override_css(template_name: str, style_overrides: dict) -> str:
    """Generiert CSS-Regeln aus style_overrides Dict."""
    if not style_overrides:
        return ""
    parts = []
    for field_key, props in style_overrides.items():
        sel = _resolve_css_selector(template_name, field_key)
        if not sel or not isinstance(props, dict):
            continue
        decls = []
        if "font_size" in props and props["font_size"]:
            decls.append(f"font-size: {props['font_size']}px !important")
        if props.get("bold"):
            decls.append("font-weight: 700 !important")
        if props.get("italic"):
            decls.append("font-style: italic !important")
        if props.get("text_align"):
            decls.append(f"text-align: {props['text_align']} !important")
        if decls:
            parts.append(f"{sel} {{ {'; '.join(decls)}; }}")
    return "\n".join(parts)


# --- Pfade ---
BASE_DIR = os.path.dirname(os.path.abspath(__file__))
OUTPUT_DIR = os.path.join(BASE_DIR, "output")

# --- Fallback-Pfade (Default-Brand: default) ---
_DEFAULT_BRAND_DIR = os.path.join(BASE_DIR, "brands", "default")
_DEFAULT_LAYOUTS_DIR = os.path.join(_DEFAULT_BRAND_DIR, "templates", "layouts")
_DEFAULT_STYLES_DIR = os.path.join(_DEFAULT_BRAND_DIR, "templates", "styles")
_DEFAULT_ASSETS_DIR = os.path.join(_DEFAULT_BRAND_DIR, "assets")
_DEFAULT_FONTS_DIR = os.path.join(_DEFAULT_ASSETS_DIR, "fonts")

# --- Instagram-Dimensionen ---
DIMENSIONS = {
    "square": (1080, 1080),
    "portrait": (1080, 1350),
    "story": (1080, 1920),
}


def _resolve_paths(brand_config=None):
    """Löst die Pfade auf - aus BrandConfig oder Fallback-Defaults."""
    if brand_config:
        return (
            brand_config.layouts_dir,
            brand_config.styles_dir,
            brand_config.assets_dir,
            brand_config.fonts_dir,
        )
    return (
        _DEFAULT_LAYOUTS_DIR,
        _DEFAULT_STYLES_DIR,
        _DEFAULT_ASSETS_DIR,
        _DEFAULT_FONTS_DIR,
    )


def _resolve_theme_colors(slide_content: dict, brand_config=None) -> dict:
    """Löst Theme-Farben auf und fügt sie dem Content-Dict hinzu."""
    theme_name = slide_content.pop("theme", None)
    if not theme_name or not brand_config:
        return slide_content
    theme = brand_config.get_theme(theme_name)
    if not theme:
        return slide_content
    result = dict(slide_content)
    if "bg_color" not in result:
        result["bg_color"] = theme.get("bg", "")
    if "text_color" not in result:
        result["text_color"] = theme.get("text", "")
    result.setdefault("accent_color", theme.get("accent", ""))
    result.setdefault("header_bg", theme.get("header_bg", ""))
    result.setdefault("header_text", theme.get("header_text", "#ffffff"))
    result.setdefault("primary_color", theme.get("primary", theme.get("header_bg", "")))
    result.setdefault("accent_text", theme.get("accent_text", "#1B2A4A"))
    result.setdefault("button_bg", theme.get("button_bg", theme.get("primary", "#1B2A4A")))
    result.setdefault("button_text", theme.get("button_text", "#ffffff"))
    result.setdefault("card_bg", theme.get("card_bg", "#ffffff"))
    result.setdefault("card_text", theme.get("card_text", "#2D2D2D"))
    result.setdefault("header_keyword", theme.get("header_keyword", theme.get("accent", "#C4953A")))
    return result


def render_slide(template_name: str, content: dict, dimensions: str = "portrait",
                 output_path: str = None, brand_config=None) -> str:
    """
    Rendert ein einzelnes HTML-Template zu einem PNG-Bild.

    Args:
        template_name: Name des Templates (z.B. 'cover', 'content_bullets', 'cta')
        content: Dict mit Template-Variablen
        dimensions: 'square', 'portrait' oder 'story'
        output_path: Optionaler Ausgabepfad (sonst automatisch generiert)
        brand_config: Optionale BrandConfig für markenspezifische Pfade

    Returns:
        Absoluter Pfad zum generierten PNG.
    """
    width, height = DIMENSIONS[dimensions]
    layouts_dir, styles_dir, assets_dir, fonts_dir = _resolve_paths(brand_config)

    # Jinja2 Environment
    env = Environment(loader=FileSystemLoader(layouts_dir))
    template = env.get_template(f"{template_name}.html")

    # Style-Overrides aus Content extrahieren und als custom_css injizieren
    content = dict(content)  # Shallow copy
    content = _resolve_theme_colors(content, brand_config)
    style_overrides = content.pop("style_overrides", {})
    override_css = _build_override_css(template_name, style_overrides)
    if override_css:
        existing = content.get("custom_css", "")
        content["custom_css"] = f"{existing}\n{override_css}" if existing else override_css

    # Google Fonts Link generieren (wenn source=google in brand.yaml)
    google_fonts_link = ""
    if brand_config and hasattr(brand_config, 'raw'):
        fonts_cfg = brand_config.raw.get("fonts", {})
        if fonts_cfg.get("source") == "google":
            font_families = set()
            for key in ("headline", "body"):
                f = fonts_cfg.get(key, "")
                if f:
                    font_families.add(f.replace(" ", "+") + ":wght@400;700")
            if font_families:
                families_str = "&family=".join(font_families)
                google_fonts_link = (
                    f'<link rel="preconnect" href="https://fonts.googleapis.com">'
                    f'<link rel="preconnect" href="https://fonts.gstatic.com" crossorigin>'
                    f'<link href="https://fonts.googleapis.com/css2?family={families_str}&display=swap" rel="stylesheet">'
                )

    # Template-Variablen zusammensetzen
    template_vars = {
        "width": width,
        "height": height,
        "styles_path": styles_dir,
        "fonts_path": fonts_dir,
        "assets_path": assets_dir,
        "google_fonts_link": google_fonts_link,
        **content,
    }

    html_content = template.render(**template_vars)

    # Ausgabepfad
    if not output_path:
        os.makedirs(OUTPUT_DIR, exist_ok=True)
        timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
        output_path = os.path.join(OUTPUT_DIR, f"{template_name}_{timestamp}.png")

    # HTML als temporäre Datei schreiben (damit file:// URLs für Bilder funktionieren)
    with tempfile.NamedTemporaryFile(mode="w", suffix=".html", dir=layouts_dir,
                                     delete=False, encoding="utf-8") as f:
        f.write(html_content)
        temp_html_path = f.name

    try:
        with sync_playwright() as p:
            browser = p.chromium.launch(headless=True)
            page = browser.new_page(viewport={"width": width, "height": height})
            page.goto(f"file://{temp_html_path}", wait_until="networkidle")
            page.wait_for_timeout(500)
            page.screenshot(path=output_path, type="png")
            browser.close()
    finally:
        os.unlink(temp_html_path)

    return os.path.abspath(output_path)


def render_carousel(slides: list, dimensions: str = "portrait",
                    output_prefix: str = None, brand_config=None,
                    output_dir: str = None) -> list:
    """
    Rendert einen kompletten Carousel-Post (mehrere Slides).

    Args:
        slides: Liste von Dicts mit 'template' und 'content' Keys.
        dimensions: Instagram-Format für alle Slides
        output_prefix: Optionaler Prefix für Dateinamen
        brand_config: Optionale BrandConfig für markenspezifische Pfade
        output_dir: Optionaler direkter Output-Pfad (überschreibt output_prefix)

    Returns:
        Liste der absoluten Pfade zu den generierten PNGs.
    """
    if output_dir:
        carousel_dir = output_dir
    else:
        if not output_prefix:
            timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
            output_prefix = f"carousel_{timestamp}"
        carousel_dir = os.path.join(OUTPUT_DIR, output_prefix)

    os.makedirs(carousel_dir, exist_ok=True)

    output_paths = []
    width, height = DIMENSIONS[dimensions]
    layouts_dir, styles_dir, assets_dir, fonts_dir = _resolve_paths(brand_config)

    env = Environment(loader=FileSystemLoader(layouts_dir))

    with sync_playwright() as p:
        browser = p.chromium.launch(headless=True)
        page = browser.new_page(viewport={"width": width, "height": height})

        for i, slide in enumerate(slides, start=1):
            template = env.get_template(f"{slide['template']}.html")

            # Style-Overrides aus Content extrahieren und als custom_css injizieren
            content = dict(slide["content"])  # Shallow copy
            content = _resolve_theme_colors(content, brand_config)
            style_overrides = content.pop("style_overrides", {})
            override_css = _build_override_css(slide["template"], style_overrides)
            if override_css:
                existing = content.get("custom_css", "")
                content["custom_css"] = f"{existing}\n{override_css}" if existing else override_css

            template_vars = {
                "width": width,
                "height": height,
                "styles_path": styles_dir,
                "fonts_path": fonts_dir,
                "assets_path": assets_dir,
                **content,
            }

            html_content = template.render(**template_vars)

            with tempfile.NamedTemporaryFile(mode="w", suffix=".html", dir=layouts_dir,
                                             delete=False, encoding="utf-8") as f:
                f.write(html_content)
                temp_html_path = f.name

            try:
                page.goto(f"file://{temp_html_path}", wait_until="networkidle")
                page.wait_for_timeout(500)

                output_path = os.path.join(carousel_dir, f"{i}.png")
                page.screenshot(path=output_path, type="png")
                output_paths.append(os.path.abspath(output_path))
            finally:
                os.unlink(temp_html_path)

            print(f"  Slide {i}/{len(slides)} gerendert: {slide['template']}")

        browser.close()

    print(f"\n  Carousel gespeichert in: {carousel_dir}")
    return output_paths


# --- Standalone Test ---
if __name__ == "__main__":
    from brand_config import load_brand

    brand = load_brand("default")
    print(f"=== Test: Carousel-Generierung ({brand.display_name}) ===\n")

    test_slides = [
        # Slide 1: Cover
        {
            "template": "cover",
            "content": {
                "bg_color": "#1a5fa6",
                "text_color": "#ffffff",
                "headline_lines": [
                    {"text": "BU", "style": "stencil", "color": "#f0901e"},
                    {"text": "für", "style": "sub", "color": "#ffffff"},
                    {"text": "Schüler", "style": "stencil", "color": "#f0901e"},
                ],
                "hook": "Klingt übertrieben? Ist es nicht.",
                "subhook": "Warum eine frühe Absicherung richtig clever ist.",
                "comic": 3,
                "hashtag": "#BUFrühstarter",
            },
        },
        # Slide 2: Content Bullets
        {
            "template": "content_bullets",
            "content": {
                "bg_color": "#d4eaf7",
                "header": {
                    "lines": [
                        {"text": "BU für", "size": 52, "color": "#ffffff"},
                        {"text": "Schüler", "size": 72, "color": "#f0901e"},
                    ]
                },
                "intro": "klingt vielleicht weit weg - bringt aber handfeste Vorteile:",
                "bullets": [
                    {"title": "Extrem niedrige Beiträge", "desc": "Man startet jung & gesund - das senkt die Kosten langfristig"},
                    {"title": "Ohne Ausschlüsse abschließen", "desc": "Keine Vorerkrankungen = bessere Konditionen"},
                    {"title": "Einmal sichern, dauerhaft geschützt", "desc": "Dein Kind behält seine Absicherung auch im späteren Berufsleben"},
                ],
            },
        },
        # Slide 3: Stats
        {
            "template": "content_stats",
            "content": {
                "bg_color": "#1a5fa6",
                "headline": "Mit",
                "stats": [
                    {"number": "16", "label": "TOP FIT?"},
                    {"number": "26", "label": "Burnout", "label_color": "#f0901e"},
                ],
                "body": "Wenn Dein Kind später psychische oder körperliche Beschwerden haben sollte, kann es sein, dass es gar keine BU mehr bekommt.",
                "highlight": "Mehr als 30 % der BU-Fälle entstehen durch Psyche!",
                "comic": 5,
            },
        },
        # Slide 4: Checklist
        {
            "template": "content_checklist",
            "content": {
                "bg_color": "#d4eaf7",
                "headline": [
                    {"text": "Einmal ", "style": "normal"},
                    {"text": "abgeschlossen", "style": "stencil", "color": "#f0901e"},
                ],
                "subtitle": "sichert ein Vertrag dauerhaft gute Konditionen - selbst wenn später gesundheitliche Probleme auftreten!",
                "items": [
                    "Unabhängig davon, welchen Berufsweg es später einschlägt",
                    "Planungssicherheit für die ganze Familie",
                    "Sicherheit für die Zukunft des Kindes",
                ],
                "comic": 4,
            },
        },
        # Slide 5: CTA
        {
            "template": "cta",
            "content": {
                "bg_color": "#d4eaf7",
                "headline": [
                    {"text": "Deinem Kind die", "style": "normal"},
                    {"text": "Zukunft", "style": "stencil"},
                    {"text": "erleichtern", "style": "normal"},
                ],
                "body": "SICHER UND STABIL!",
                "bullets": [
                    "Die BU ist ein sinnvoller Baustein - vor allem, wenn man früh startet.",
                    "Mach den ersten Schritt - sichere die Zukunft Deines Kindes jetzt!",
                ],
                "cta_text": "Jetzt Termin\nvereinbaren!",
                "comic": 1,
            },
        },
    ]

    paths = render_carousel(test_slides, dimensions="portrait",
                            output_prefix="test_bu_schüler", brand_config=brand)

    print(f"\n=== {len(paths)} Slides generiert ===")
    for p in paths:
        print(f"  {p}")
