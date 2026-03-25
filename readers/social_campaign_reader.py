"""Reader für Social-Media-Kampagnen und Posts."""

import json
import re
from pathlib import Path

import yaml

from pathlib import Path; import os; SOCIAL_PATH = Path(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

CAMPAIGNS_DIR = SOCIAL_PATH / "campaigns"
BRANDS_DIR = SOCIAL_PATH / "brands"


# ─────────────────────────────────────────────────
#  Campaigns
# ─────────────────────────────────────────────────

def get_campaign_detail(campaign_id: str) -> dict | None:
    """Lädt eine Kampagne mit allen ihren Posts.

    campaign_id kann ein direkter Name oder ein Archiv-Pfad sein
    (z.B. '_archiv/rejected/campaign_name').
    """
    folder = CAMPAIGNS_DIR / campaign_id
    if not folder.is_dir():
        return None

    meta_file = folder / "campaign.yaml"
    meta = {}
    if meta_file.exists():
        with open(meta_file, "r", encoding="utf-8") as f:
            meta = yaml.safe_load(f) or {}
    meta["folder"] = campaign_id

    posts_dir = folder / "posts"
    posts = []
    if posts_dir.is_dir():
        for post_folder in sorted(posts_dir.iterdir()):
            if post_folder.is_dir():
                posts.append(_load_post_summary(campaign_id, post_folder))

    meta["posts"] = posts
    return meta


def get_all_campaigns() -> list:
    """Alle Kampagnen sortiert nach Erstellungsdatum (neueste zuerst)."""
    if not CAMPAIGNS_DIR.exists():
        return []
    campaigns = []
    for folder in sorted(CAMPAIGNS_DIR.iterdir(), reverse=True):
        if not folder.is_dir():
            continue
        meta_file = folder / "campaign.yaml"
        if not meta_file.exists():
            continue
        try:
            with open(meta_file, "r", encoding="utf-8") as f:
                meta = yaml.safe_load(f) or {}
            meta["folder"] = folder.name
            # Ersten Post-Thumbnail vorab laden
            posts_dir = folder / "posts"
            meta["thumbnail"] = _find_first_image(posts_dir)
            campaigns.append(meta)
        except Exception:
            continue
    return campaigns


# ─────────────────────────────────────────────────
#  Posts
# ─────────────────────────────────────────────────

def get_post_detail(campaign_id: str, post_name: str) -> dict | None:
    """Lädt vollständige Post-Daten: Bilder, Videos, Texte."""
    folder = CAMPAIGNS_DIR / campaign_id / "posts" / post_name
    if not folder.is_dir():
        return None

    info = _load_post_info(folder)
    info["campaign_id"] = campaign_id
    info["post_name"] = post_name

    # Medien
    info["images"] = _list_images(campaign_id, post_name, folder)
    info["video"] = _find_video(campaign_id, post_name, folder)
    info["story"] = _find_story(campaign_id, post_name, folder)

    # Texte
    info["caption"] = _read_text(folder / "caption.txt")
    info["first_comment"] = _read_text(folder / "first_comment.txt")

    # Slide-Texte aus JSON extrahieren
    info["slides"] = _extract_slide_texts(folder)

    # Selfshot-Skript (fuer reel_concept Posts)
    info["selfshot_script"] = _load_selfshot_script(folder)

    return info


def save_post_text(campaign_id: str, post_name: str, field: str, content: str) -> None:
    """Speichert einen edierten Text zurück in die Datei."""
    folder = CAMPAIGNS_DIR / campaign_id / "posts" / post_name

    if field == "caption":
        _write_text(folder / "caption.txt", content)

    elif field == "first_comment":
        _write_text(folder / "first_comment.txt", content)

    elif field.startswith("slide_"):
        # Format: slide_<index>_<key>  z.B. slide_0_hook, slide_1_bullets_0_desc
        parts = field.split("_", 2)  # ['slide', '0', 'hook'] oder ['slide', '0', 'bullets_0_desc']
        if len(parts) < 3:
            return
        slide_idx = int(parts[1])
        key_path = parts[2]
        _update_slide_json(folder, slide_idx, key_path, content)


def save_style_override(campaign_id: str, post_name: str, field_key: str,
                        prop: str, value) -> bool:
    """Speichert ein Style-Override für ein Slide-Feld in slides_content.json."""
    if not field_key.startswith("slide_"):
        return False

    parts = field_key.split("_", 2)
    if len(parts) < 3:
        return False
    slide_idx = int(parts[1])
    inner_key = parts[2]

    folder = CAMPAIGNS_DIR / campaign_id / "posts" / post_name

    for fname in ["carousel_content.json", "slides_content.json",
                  "reel_cover_content.json"]:
        f = folder / fname
        if not f.exists():
            continue
        try:
            data = json.loads(f.read_text(encoding="utf-8"))
        except Exception:
            continue

        if fname in ("carousel_content.json", "slides_content.json"):
            slides = data.get("slides", [])
            if slide_idx >= len(slides):
                continue
            target = slides[slide_idx].setdefault("content", {})
        else:
            target = data

        overrides = target.setdefault("style_overrides", {})
        field_style = overrides.setdefault(inner_key, {})

        if value is None:
            field_style.pop(prop, None)
            if not field_style:
                del overrides[inner_key]
            if not overrides:
                del target["style_overrides"]
        else:
            field_style[prop] = value

        f.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")
        return True

    return False


# ─────────────────────────────────────────────────
#  Brands
# ─────────────────────────────────────────────────

def get_available_brands() -> list:
    """Listet alle verfügbaren Brands aus dem brands/-Ordner."""
    brands = []
    if not BRANDS_DIR.exists():
        return brands
    for folder in sorted(BRANDS_DIR.iterdir()):
        if not folder.is_dir():
            continue
        yaml_file = folder / "brand.yaml"
        if yaml_file.exists():
            try:
                with open(yaml_file, "r", encoding="utf-8") as f:
                    cfg = yaml.safe_load(f) or {}
                brands.append({
                    "id": folder.name,
                    "name": cfg.get("display_name", folder.name),
                    "platforms": cfg.get("platforms", []),
                })
            except Exception:
                brands.append({"id": folder.name, "name": folder.name, "platforms": []})
    return brands


# ─────────────────────────────────────────────────
#  Interne Hilfsfunktionen
# ─────────────────────────────────────────────────

def _load_post_summary(campaign_id: str, folder: Path) -> dict:
    info = _load_post_info(folder)
    info["post_name"] = folder.name
    info["thumbnail"] = _find_first_image(folder) or _find_story_path(campaign_id, folder.name, folder)
    info["has_video"] = (folder / "reel.mp4").exists()
    return info


def _load_post_info(folder: Path) -> dict:
    info_file = folder / "post_info.yaml"
    if info_file.exists():
        try:
            with open(info_file, "r", encoding="utf-8") as f:
                data = yaml.safe_load(f) or {}
            info = dict(data)
            # post_type als Alias für type (Templates nutzen post_type)
            if "type" in info:
                info["post_type"] = info["type"]
            return info
        except Exception:
            pass
    return {}


def _find_first_image(folder: Path) -> str | None:
    """Gibt die URL-Pfad-Komponente zum ersten Bild zurück (1.png oder image.png)."""
    if not folder or not folder.exists():
        return None
    for name in ["1.png", "image.png", "story.png"]:
        if (folder / name).exists():
            # Relativer Pfad ab campaigns/
            rel = (folder / name).relative_to(CAMPAIGNS_DIR)
            return str(rel)
    # Fallback: erstes PNG
    for f in sorted(folder.rglob("*.png")):
        try:
            rel = f.relative_to(CAMPAIGNS_DIR)
            return str(rel)
        except ValueError:
            pass
    return None


def _find_story_path(campaign_id: str, post_name: str, folder: Path) -> str | None:
    story = folder / "story.png"
    if story.exists():
        return f"{campaign_id}/posts/{post_name}/story.png"
    return None


def _list_images(campaign_id: str, post_name: str, folder: Path) -> list:
    images = []
    # Nummerierte Slides: 1.png, 2.png, ...
    for i in range(1, 20):
        f = folder / f"{i}.png"
        if not f.exists():
            break
        images.append(f"{campaign_id}/posts/{post_name}/{i}.png")
    # Single image
    if not images and (folder / "image.png").exists():
        images.append(f"{campaign_id}/posts/{post_name}/image.png")
    # Story extra
    if (folder / "story.png").exists():
        images.append(f"{campaign_id}/posts/{post_name}/story.png")
    return images


def _find_video(campaign_id: str, post_name: str, folder: Path) -> str | None:
    for name in ["reel.mp4", "video.mp4"]:
        if (folder / name).exists():
            return f"{campaign_id}/posts/{post_name}/{name}"
    return None


def _find_story(campaign_id: str, post_name: str, folder: Path) -> str | None:
    if (folder / "story.png").exists():
        return f"{campaign_id}/posts/{post_name}/story.png"
    return None


def _read_text(path: Path) -> str:
    if path.exists():
        return path.read_text(encoding="utf-8")
    return ""


def _write_text(path: Path, content: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(content, encoding="utf-8")


def _load_selfshot_script(folder: Path) -> dict | None:
    """Laedt Selfshot-Skript aus JSON (fuer reel_concept Posts)."""
    f = folder / "selfshot_script.json"
    if not f.exists():
        return None
    try:
        data = json.loads(f.read_text(encoding="utf-8"))
        return data.get("selfshot", data)
    except Exception:
        return None


# ─────────────────────────────────────────────────
#  Slide-Text-Extraktion und Speicherung
# ─────────────────────────────────────────────────

def _extract_slide_texts(folder: Path) -> list:
    """Extrahiert editierbare Text-Felder aus carousel_content.json / single_image_content.json."""
    # Carousel
    for fname in ["carousel_content.json", "slides_content.json"]:
        f = folder / fname
        if f.exists():
            try:
                data = json.loads(f.read_text(encoding="utf-8"))
                slides = data.get("slides", [])
                return [_extract_single_slide(i, s) for i, s in enumerate(slides)]
            except Exception:
                pass

    # Single image
    for fname in ["single_image_content.json", "single_image_content_claude.json"]:
        f = folder / fname
        if f.exists():
            try:
                data = json.loads(f.read_text(encoding="utf-8"))
                return [_extract_single_image_texts(data)]
            except Exception:
                pass

    # Reel Cover
    reel_cover = folder / "reel_cover_content.json"
    if reel_cover.exists():
        try:
            data = json.loads(reel_cover.read_text(encoding="utf-8"))
            return [_extract_reel_cover_texts(data)]
        except Exception:
            pass

    return []


# Template-Standard CSS-Werte pro Feld (aus den Slide-Templates)
_FIELD_DEFAULTS = {
    "cover": {
        "hook": {"font_size": 56, "bold": True},
        "subhook": {"font_size": 48},
        "hashtag": {"font_size": 28, "bold": True},
        # headline_lines: stencil=140px, sub=72px → wird dynamisch ermittelt
    },
    "content_bullets": {
        "intro": {"font_size": 44},
        "bullets_*_title": {"font_size": 48, "bold": True},
        "bullets_*_desc": {"font_size": 40},
        "header_lines_*_text": {"font_size": 72, "bold": True},
    },
    "content_stats": {
        "headline": {"font_size": 56, "bold": True},
        "stats_*_number": {"font_size": 180, "bold": True},
        "stats_*_label": {"font_size": 64, "bold": True},
        "body": {"font_size": 44},
        "highlight": {"font_size": 40, "bold": True},
    },
    "content_checklist": {
        "headline_*_text": {"font_size": 56, "bold": True},
        "subtitle": {"font_size": 42, "italic": True},
        "items_*": {"font_size": 42},
    },
    "cta": {
        "headline_*_text": {"font_size": 68, "bold": True},
        "body": {"font_size": 52, "bold": True},
        "cta_text": {"font_size": 46, "bold": True},
    },
}


def _get_field_defaults(template: str, field_key: str, content: dict = None) -> dict:
    """Gibt die Standard-CSS-Werte für ein Feld basierend auf Template-Typ zurück."""
    tmpl = _FIELD_DEFAULTS.get(template, {})

    # Direkter Match
    if field_key in tmpl:
        return dict(tmpl[field_key])

    # Spezialfälle VOR Pattern-Match (style-abhängige Größen)

    # cover headline_lines (stencil vs sub)
    if template == "cover" and field_key.startswith("headline_lines_") and content:
        m = re.match(r'headline_lines_(\d+)_text', field_key)
        if m:
            idx = int(m.group(1))
            lines = content.get("headline_lines", [])
            if idx < len(lines):
                style = lines[idx].get("style", "")
                if style == "stencil":
                    return {"font_size": 140, "bold": True}
                elif style == "sub":
                    return {"font_size": 72, "bold": True}

    # headline als Array (checklist, cta) - stencil hat andere Größe
    if field_key.startswith("headline_") and field_key.endswith("_text") and content:
        m = re.match(r'headline_(\d+)_text', field_key)
        if m:
            idx = int(m.group(1))
            headline = content.get("headline", [])
            if isinstance(headline, list) and idx < len(headline):
                style = headline[idx].get("style", "")
                if template == "content_checklist":
                    return {"font_size": 86, "bold": True} if style == "stencil" else {"font_size": 56, "bold": True}
                elif template == "cta":
                    return {"font_size": 112, "bold": True} if style == "stencil" else {"font_size": 68, "bold": True}

    # Pattern-Match: Numerische Indizes durch * ersetzen
    pattern = re.sub(r'_\d+', '_*', field_key)
    if pattern in tmpl:
        return dict(tmpl[pattern])

    return {}


def _extract_single_slide(idx: int, slide: dict) -> dict:
    """Extrahiert alle editierbaren Text-Felder eines Slides."""
    template = slide.get("template", "")
    content = slide.get("content", {})
    style_overrides = content.get("style_overrides", {})
    fields = []

    def add(key: str, label: str, value):
        if value and isinstance(value, str):
            field_style = style_overrides.get(key, {})
            field_defaults = _get_field_defaults(template, key, content)
            fields.append({
                "key": f"slide_{idx}_{key}", "label": label, "value": value,
                "style": field_style, "defaults": field_defaults,
            })

    # Gemeinsame Felder
    add("hook", "Hook", content.get("hook"))
    add("subhook", "Subhook", content.get("subhook"))
    add("hashtag", "Hashtag", content.get("hashtag"))
    add("intro", "Intro", content.get("intro"))
    headline = content.get("headline")
    if isinstance(headline, str):
        add("headline", "Headline", headline)
    elif isinstance(headline, list):
        for j, part in enumerate(headline):
            if isinstance(part, dict) and "text" in part:
                add(f"headline_{j}_text", f"Headline {j+1}", part["text"])
    add("body", "Body", content.get("body"))
    add("highlight", "Highlight", content.get("highlight"))
    add("subtitle", "Subtitle", content.get("subtitle"))
    add("cta_text", "CTA Text", content.get("cta_text"))

    # headline_lines (Array von {text, style}) - Cover
    for j, line in enumerate(content.get("headline_lines", [])):
        if isinstance(line, dict) and "text" in line:
            add(f"headline_lines_{j}_text", f"Headline {j+1}", line["text"])

    # header.lines (content_bullets)
    header = content.get("header")
    if isinstance(header, dict):
        for j, line in enumerate(header.get("lines", [])):
            if isinstance(line, dict) and "text" in line:
                add(f"header_lines_{j}_text", f"Header {j+1}", line["text"])

    # bullets [{title, desc}]
    for j, b in enumerate(content.get("bullets", [])):
        if isinstance(b, dict):
            add(f"bullets_{j}_title", f"Bullet {j+1} Titel", b.get("title"))
            add(f"bullets_{j}_desc", f"Bullet {j+1} Text", b.get("desc"))

    # stats [{number, label}]
    for j, s in enumerate(content.get("stats", [])):
        if isinstance(s, dict):
            add(f"stats_{j}_number", f"Stat {j+1} Zahl", s.get("number"))
            add(f"stats_{j}_label", f"Stat {j+1} Label", s.get("label"))

    # items (Checklist)
    for j, item in enumerate(content.get("items", [])):
        if isinstance(item, str):
            add(f"items_{j}", f"Punkt {j+1}", item)

    return {
        "index": idx,
        "template": template,
        "fields": fields,
    }


def _extract_single_image_texts(data: dict) -> dict:
    """Extrahiert Text-Felder aus single_image_content.json."""
    fields = []

    def add(key: str, label: str, value):
        if value and isinstance(value, str):
            fields.append({"key": f"slide_0_{key}", "label": label, "value": value})

    add("caption", "Caption", data.get("caption"))
    add("hashtags", "Hashtags", data.get("hashtags"))

    infographic = data.get("infographic", {})
    if isinstance(infographic, dict):
        for j, line in enumerate(infographic.get("headline", [])):
            if isinstance(line, dict):
                add(f"infographic_headline_{j}_text", f"Headline {j+1}", line.get("text"))
        for j, fact in enumerate(infographic.get("facts", [])):
            if isinstance(fact, dict):
                add(f"infographic_facts_{j}_title", f"Fakt {j+1} Titel", fact.get("title"))
                add(f"infographic_facts_{j}_desc", f"Fakt {j+1} Text", fact.get("desc"))
        stat = infographic.get("stat_callout", {})
        if isinstance(stat, dict):
            add("infographic_stat_number", "Stat Zahl", stat.get("number"))
            add("infographic_stat_text", "Stat Text", stat.get("text"))

    return {"index": 0, "template": "single_image", "fields": fields}


def _extract_reel_cover_texts(data: dict) -> dict:
    """Extrahiert editierbare Text-Felder aus reel_cover_content.json."""
    fields = []
    style_overrides = data.get("style_overrides", {})

    def add(key: str, label: str, value):
        if value and isinstance(value, str):
            field_style = style_overrides.get(key, {})
            field_defaults = _get_field_defaults("cover", key, data)
            fields.append({
                "key": f"slide_0_{key}", "label": label, "value": value,
                "style": field_style, "defaults": field_defaults,
            })

    for j, line in enumerate(data.get("headline_lines", [])):
        if isinstance(line, dict) and "text" in line:
            add(f"headline_lines_{j}_text", f"Headline {j+1}", line["text"])

    add("hook", "Hook", data.get("hook"))
    add("subhook", "Subhook", data.get("subhook"))
    add("hashtag", "Hashtag", data.get("hashtag"))

    return {"index": 0, "template": "reel_cover", "fields": fields}


def _update_slide_json(folder: Path, slide_idx: int, key_path: str, content: str) -> None:
    """Aktualisiert einen Text-Wert tief in der JSON-Struktur."""
    for fname in ["carousel_content.json", "slides_content.json",
                  "single_image_content.json", "single_image_content_claude.json",
                  "reel_cover_content.json"]:
        f = folder / fname
        if not f.exists():
            continue
        try:
            data = json.loads(f.read_text(encoding="utf-8"))
        except Exception:
            continue

        # Slide-Array oder einzelnes Objekt
        if fname in ("carousel_content.json", "slides_content.json"):
            slides = data.get("slides", [])
            if slide_idx >= len(slides):
                continue
            target = slides[slide_idx].get("content", {})
        else:
            # single image: infographic-Struktur oder direkter Key
            target = data

        # key_path aufschlüsseln: z.B. "hook", "bullets_0_desc", "headline_lines_1_text"
        _set_nested(target, key_path, content)

        f.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")
        return


def _set_nested(obj, key_path: str, value: str) -> bool:
    """Setzt einen Wert anhand eines Schlüsselpfads wie 'bullets_0_desc'."""
    # Versuche, Pfad als Abfolge von str/int zu interpretieren
    # Format: key_path könnte sein: "hook", "bullets_0_desc", "headline_lines_1_text",
    #         "infographic_facts_0_title", ...

    # Spezialfall: direkte Keys
    if key_path in obj:
        obj[key_path] = value
        return True

    # Versuche pattern: <listkey>_<index>_<subkey>
    # z.B. bullets_0_desc, headline_lines_1_text, stats_0_label, items_0
    m = re.match(r'^([a-z_]+?)_(\d+)(?:_(.+))?$', key_path)
    if m:
        list_key = m.group(1)
        idx = int(m.group(2))
        sub_key = m.group(3)

        lst = obj.get(list_key)
        if isinstance(lst, list) and idx < len(lst):
            if sub_key:
                # Recursive für verschachtelte Objekte
                return _set_nested(lst[idx], sub_key, value)
            else:
                # Direkt setzen (z.B. items_0)
                lst[idx] = value
                return True

    # header_lines_N_text → header.lines[N].text
    if key_path.startswith("header_lines_"):
        header = obj.get("header")
        if isinstance(header, dict):
            return _set_nested({"lines": header.get("lines", [])}, key_path[len("header_"):], value)

    # Nested key via infographic_ prefix
    if key_path.startswith("infographic_"):
        infographic = obj.get("infographic")
        if isinstance(infographic, dict):
            return _set_nested(infographic, key_path[len("infographic_"):], value)

    return False
