#!/usr/bin/env python3
"""Newsletter Watcher - Scrapt neue Artikel von der VEMA-Landingpage und aus DVB-Emails.

Laeuft 2x taeglich via LaunchAgent. Erkennt neue Editionen/Emails, scrapt Artikeltexte
und stellt sie zur Weiterverarbeitung bereit.

Usage:
    python scripts/newsletter_watcher.py              # Normaler Lauf
    python scripts/newsletter_watcher.py --force       # Erzwingt Scraping auch ohne neue Edition
    python scripts/newsletter_watcher.py --dry-run     # Nur pruefen, nicht speichern
"""

import base64
import email
import imaplib
import os
import sys
import re
import argparse
import logging
from datetime import datetime
from email.header import decode_header
from pathlib import Path
from urllib.parse import urljoin

import requests
import yaml
from bs4 import BeautifulSoup
from dotenv import load_dotenv
from slugify import slugify

# Load email credentials from gitmaklerwillmann project
_MAKLER_ENV_PATH = os.getenv("MAKLER_PROJECT_PATH", "")
if _MAKLER_ENV_PATH:
    _MAKLER_ENV = Path(_MAKLER_ENV_PATH) / ".env"
else:
    _MAKLER_ENV = Path(__file__).resolve().parent.parent.parent / "gitmaklerwillmann" / ".env"
if _MAKLER_ENV.exists():
    load_dotenv(_MAKLER_ENV)

# ── Projekt-Setup ──────────────────────────────────────────────────────────

PROJECT_DIR = Path(__file__).resolve().parent.parent
SCRIPTS_DIR = PROJECT_DIR / "scripts"
ASSETS_DIR = PROJECT_DIR / "assets"
OUTPUT_DIR = PROJECT_DIR / "output"
LOGS_DIR = PROJECT_DIR / "logs"

SCRAPED_DIR = ASSETS_DIR / "newsletter" / "scraped"
STATE_FILE = SCRIPTS_DIR / "watcher_state.yaml"
STATUS_FILE = OUTPUT_DIR / "newsletter_status.yaml"

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from lib import brand as _brand

BASE_URL = "https://landingpage.vema-eg.de"
_newsletter_base = _brand.get("urls.newsletter_base", "")
NEWSLETTER_BASE = _newsletter_base or f"{BASE_URL}/maklerwillmann/newsletter"

# Archiv-Seiten
ARCHIVES = {
    "privat": f"{NEWSLETTER_BASE}/privatarchiv",
    "gewerbe": f"{NEWSLETTER_BASE}/gewerbearchiv",
}

# Panorama-Seite mit allen Artikeln (neue Struktur seit März 2026)
PANORAMA_URL = f"{NEWSLETTER_BASE}/panorama"

# Mapping deutscher Monatsnamen → URL-Slug-Prefix
MONAT_SLUG = {
    "Januar": "januar", "Februar": "februar", "März": "maerz",
    "April": "april", "Mai": "mai", "Juni": "juni",
    "Juli": "juli", "August": "august", "September": "september",
    "Oktober": "oktober", "November": "november", "Dezember": "dezember",
}

# HTTP Session-Konfiguration
HEADERS = {
    "User-Agent": _brand.get("user_agent", "NewsletterWatcher/1.0"),
    "Accept-Language": "de-DE,de;q=0.9",
}
REQUEST_TIMEOUT = 30

# ── DVB-Email-Quelle ────────────────────────────────────────────────────────

DVB_SENDER = _brand.get("dvb_sender", "keine-antwort-an-christian-willmann@mailings.digitales-vermittlerbuero.de")

# ── Logging ────────────────────────────────────────────────────────────────

LOGS_DIR.mkdir(exist_ok=True)

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(message)s",
    datefmt="%Y-%m-%d %H:%M:%S",
    handlers=[
        logging.StreamHandler(sys.stdout),
        logging.FileHandler(LOGS_DIR / "newsletter_watcher.log", encoding="utf-8"),
    ],
)
log = logging.getLogger("newsletter_watcher")

# ── State Management ───────────────────────────────────────────────────────


def load_state() -> dict:
    """Laedt den persistierten Watcher-Zustand."""
    if STATE_FILE.exists():
        with open(STATE_FILE, "r", encoding="utf-8") as f:
            return yaml.safe_load(f) or {}
    return {}


def save_state(state: dict):
    """Speichert den Watcher-Zustand."""
    STATE_FILE.parent.mkdir(parents=True, exist_ok=True)
    with open(STATE_FILE, "w", encoding="utf-8") as f:
        yaml.dump(state, f, default_flow_style=False, allow_unicode=True)


def write_status(status: str, articles: list = None, nl_type: str = None,
                 error_message: str = None):
    """Schreibt die Signal-Datei fuer das Dashboard."""
    OUTPUT_DIR.mkdir(parents=True, exist_ok=True)
    data = {
        "status": status,
        "updated_at": datetime.now().isoformat(timespec="seconds"),
    }
    if articles:
        data["detected_at"] = datetime.now().isoformat(timespec="seconds")
        data["type"] = nl_type or "unknown"
        data["articles"] = articles
    if error_message:
        data["error_message"] = error_message
    with open(STATUS_FILE, "w", encoding="utf-8") as f:
        yaml.dump(data, f, default_flow_style=False, allow_unicode=True)
    log.info(f"Status-Datei geschrieben: {status}")


# ── Scraping ───────────────────────────────────────────────────────────────


def fetch_page(url: str) -> BeautifulSoup | None:
    """Holt eine Seite und gibt BeautifulSoup-Objekt zurueck."""
    try:
        resp = requests.get(url, headers=HEADERS, timeout=REQUEST_TIMEOUT)
        resp.raise_for_status()
        return BeautifulSoup(resp.text, "html.parser")
    except requests.RequestException as e:
        log.error(f"Fehler beim Laden von {url}: {e}")
        return None


def get_latest_edition(archive_url: str) -> dict | None:
    """Liest die neueste Edition aus einer Archiv-Seite.

    Returns:
        dict mit {date_text, titles, download_id} oder None
    """
    soup = fetch_page(archive_url)
    if not soup:
        return None

    newslist = soup.select_one("ul.newslist")
    if not newslist:
        log.warning(f"Keine ul.newslist gefunden auf {archive_url}")
        return None

    first_item = newslist.select_one("li > a")
    if not first_item:
        log.warning(f"Kein Eintrag in newslist auf {archive_url}")
        return None

    # Datum aus <b>-Tag
    date_tag = first_item.select_one("b")
    date_text = date_tag.get_text(strip=True) if date_tag else "unbekannt"

    # Titel aus <span>-Tag (durch <br> getrennt)
    span_tag = first_item.select_one("span")
    titles = []
    if span_tag:
        # <br> trennt die Titel - wir extrahieren alle Text-Nodes
        for part in span_tag.stripped_strings:
            title = part.strip()
            if title:
                titles.append(title)

    # Download-ID aus href (z.B. /download/indi/1501/...)
    href = first_item.get("href", "")
    download_id = None
    id_match = re.search(r"/download/indi/(\d+)/", href)
    if id_match:
        download_id = int(id_match.group(1))

    return {
        "date_text": date_text,
        "titles": titles,
        "download_id": download_id,
    }


def get_article_slugs_from_panorama(date_text: str) -> list[str]:
    """Liest Artikel-Slugs von der Panorama-Seite fuer eine bestimmte Edition.

    Filtert nach Monat+Jahr aus date_text (z.B. 'März 2026Privat' → 'maerz-2026-').

    Returns:
        Liste der passenden Slugs (z.B. ['maerz-2026-fahren-sie-schon-schwarz', ...])
    """
    m = re.match(r"(\w+)\s+(\d{4})", date_text)
    if not m:
        log.warning(f"  Konnte Monat/Jahr nicht aus '{date_text}' extrahieren")
        return []

    monat, jahr = m.group(1), m.group(2)
    monat_slug = MONAT_SLUG.get(monat, monat.lower())
    prefix = f"{monat_slug}-{jahr}-"

    soup = fetch_page(PANORAMA_URL)
    if not soup:
        log.warning(f"  Panorama-Seite nicht erreichbar: {PANORAMA_URL}")
        return []

    content = soup.select_one("#content")
    if not content:
        log.warning("  Kein #content auf Panorama-Seite")
        return []

    slugs = []
    for a in content.select("a[href]"):
        href = a.get("href", "")
        slug = href.rstrip("/").split("/")[-1]
        if slug.startswith(prefix):
            slugs.append(slug)

    log.info(f"  Panorama: {len(slugs)} Artikel mit Prefix '{prefix}' gefunden")
    return slugs


def scrape_article(article_slug: str) -> dict | None:
    """Scrapt einen einzelnen Artikel von seiner Detail-Seite.

    Returns:
        dict mit {title, text, images} oder None
    """
    url = f"{NEWSLETTER_BASE}/{article_slug}"
    soup = fetch_page(url)
    if not soup:
        return None

    content = soup.select_one("#content")
    if not content:
        log.warning(f"Kein #content auf {url}")
        return None

    # Titel
    h1 = content.select_one("h1")
    title = h1.get_text(strip=True) if h1 else f"Artikel {article_slug}"

    # Body-Text aus .textcol--2
    textcol = content.select_one(".textcol--2")
    if not textcol:
        # Fallback: gesamten #content nehmen (ohne h1)
        textcol = content

    # Text extrahieren: Paragraphen und Infoboxen
    text_parts = []
    images = []

    for elem in textcol.children:
        if not hasattr(elem, "name") or elem.name is None:
            # Reiner Text-Node
            stripped = elem.strip()
            if stripped:
                text_parts.append(stripped)
            continue

        if elem.name == "p":
            text = elem.get_text(strip=True)
            if text:
                text_parts.append(text)

        elif elem.name == "figure":
            img = elem.select_one("img")
            if img and img.get("src"):
                src = img["src"]
                if not src.startswith("http"):
                    src = f"{BASE_URL}/maklerwillmann/newsletter/{src}"
                images.append(src)

        elif elem.name == "div" and "box" in elem.get("class", []):
            # Infobox
            box_title = elem.select_one("h2")
            box_text = elem.get_text(strip=True)
            if box_title:
                box_text = box_text.replace(box_title.get_text(strip=True), "", 1).strip()
                text_parts.append(f"\n[{box_title.get_text(strip=True)}]\n{box_text}")
            elif box_text:
                text_parts.append(box_text)

        elif elem.name in ("h2", "h3"):
            text = elem.get_text(strip=True)
            if text:
                text_parts.append(f"\n## {text}")

        elif elem.name == "ul":
            for li in elem.select("li"):
                li_text = li.get_text(strip=True)
                if li_text:
                    text_parts.append(f"- {li_text}")

    full_text = "\n\n".join(text_parts).strip()

    if not full_text:
        log.warning(f"Kein Text extrahiert von {url}")
        return None

    return {
        "title": title,
        "text": full_text,
        "images": images,
        "slug": article_slug,
        "url": url,
    }


def save_article(article: dict, nl_type: str, date_str: str, dry_run: bool = False) -> str | None:
    """Speichert einen gescrapten Artikel als Textdatei.

    Returns:
        Dateipfad oder None bei dry_run
    """
    title = article["title"]
    text = article["text"]
    art_slug = slugify(title, max_length=60)
    filename = f"{date_str}_{art_slug}.txt"

    out_dir = SCRAPED_DIR / nl_type
    out_dir.mkdir(parents=True, exist_ok=True)
    filepath = out_dir / filename

    if dry_run:
        log.info(f"  [DRY-RUN] Wuerde speichern: {filepath.relative_to(PROJECT_DIR)}")
        log.info(f"    Titel: {title}")
        log.info(f"    Text: {len(text)} Zeichen, {len(article.get('images', []))} Bilder")
        return str(filepath)

    with open(filepath, "w", encoding="utf-8") as f:
        f.write(f"# {title}\n\n")
        f.write(text)
        f.write("\n")

    log.info(f"  Gespeichert: {filepath.relative_to(PROJECT_DIR)}")
    return str(filepath)


# ── DVB-Email-Scraping ──────────────────────────────────────────────────────


def _extract_text_parts(elem) -> list:
    """Extrahiert strukturierten Text aus einem HTML-Element (rekursiv)."""
    text_parts = []

    def process(node):
        if not hasattr(node, "name") or node.name is None:
            return
        if node.name in ("h1", "h2", "h3", "h4"):
            text = node.get_text(strip=True)
            if text:
                level = "#" * int(node.name[1])
                text_parts.append(f"\n{level} {text}")
        elif node.name == "p":
            text = node.get_text(strip=True)
            if text:
                text_parts.append(text)
        elif node.name == "ul":
            for li in node.find_all("li", recursive=False):
                t = li.get_text(strip=True)
                if t:
                    text_parts.append(f"- {t}")
        elif node.name == "ol":
            for i, li in enumerate(node.find_all("li", recursive=False), 1):
                t = li.get_text(strip=True)
                if t:
                    text_parts.append(f"{i}. {t}")
        else:
            for child in node.children:
                process(child)

    for child in elem.children:
        process(child)

    return text_parts


def _extract_dvb_page_url(msg) -> str | None:
    """Extrahiert die DVB-Artikel-Uebersichts-URL aus einer Email.

    Die Links in den Emails sind Tracking-Redirects. Der letzte URL-Pfadsegment
    vor dem #open-article-Anker ist die base64url-kodierte Ziel-URL.
    """
    body = None
    if msg.is_multipart():
        for part in msg.walk():
            if part.get_content_type() == "text/html":
                body = part.get_payload(decode=True).decode("utf-8", errors="replace")
                break
    elif msg.get_content_type() == "text/html":
        body = msg.get_payload(decode=True).decode("utf-8", errors="replace")

    if not body:
        return None

    soup = BeautifulSoup(body, "html.parser")
    for a in soup.find_all("a", href=True):
        href = a.get("href", "")
        if ("r.mailings.digitales-vermittlerbuero.de/lnk/" in href
                and "#open-article" in href):
            url_part = href.split("#")[0]
            segments = url_part.rstrip("/").split("/")
            if segments:
                b64 = segments[-1]
                padding = 4 - len(b64) % 4
                if padding != 4:
                    b64 += "=" * padding
                try:
                    decoded = base64.urlsafe_b64decode(b64).decode("utf-8")
                    return decoded.split("#")[0]
                except Exception:
                    pass

    return None


def _get_dvb_article_detail_links(overview_url: str) -> list:
    """Holt die 4 Artikel-Detailseiten-Links von der DVB-Uebersichtsseite."""
    soup = fetch_page(overview_url)
    if not soup:
        return []

    links = []
    for article_num in range(1, 5):
        cls = f"customerjournal_teaser_article{article_num}"
        for elem in soup.find_all(class_=cls):
            for a in elem.find_all("a", href=True):
                href = a.get("href", "")
                if href and ".html" in href and not href.startswith("http"):
                    links.append(urljoin(overview_url, href))
                    break
            else:
                continue
            break

    return links


def _scrape_dvb_article(article_url: str, article_num: int) -> dict | None:
    """Scrapt einen einzelnen DVB-Artikel von seiner Detailseite."""
    soup = fetch_page(article_url)
    if not soup:
        return None

    h1 = soup.find("h1")
    title = h1.get_text(strip=True) if h1 else f"Artikel {article_num}"

    # Artikel-Body: customerjournal_detail_article{N} ohne jumpbox
    cls = f"customerjournal_detail_article{article_num}"
    detail = soup.find(
        "div",
        class_=lambda c: c and cls in c and "jumpbox" not in c
    )
    if not detail:
        log.warning(f"Kein Artikel-Body fuer Artikel {article_num} auf {article_url}")
        return None

    text_parts = _extract_text_parts(detail)
    full_text = "\n\n".join(p for p in text_parts if p.strip())

    if not full_text:
        log.warning(f"Kein Text extrahiert von {article_url}")
        return None

    return {
        "title": title,
        "text": full_text,
        "images": [],
        "slug": f"dvb-p{article_num}",
        "url": article_url,
    }


def check_dvb_emails(force: bool = False, dry_run: bool = False) -> tuple:
    """Prueft Gmail auf neue DVB-Newsletter-Emails und scrapt die Artikel.

    Returns:
        (articles_list, types_list) - analog zu check_and_scrape()
    """
    imap_server = os.getenv("EMAIL_IMAP_SERVER", "imap.gmail.com")
    imap_port = int(os.getenv("EMAIL_IMAP_PORT", "993"))
    imap_user = os.getenv("EMAIL_USER", "")
    imap_pwd = os.getenv("EMAIL_APP_PASSWORD", "")

    if not imap_user or not imap_pwd:
        log.warning("Keine Email-Zugangsdaten - DVB-Email-Check uebersprungen")
        return [], []

    log.info("Pruefe DVB-Emails...")

    try:
        conn = imaplib.IMAP4_SSL(imap_server, imap_port)
        conn.login(imap_user, imap_pwd)
        conn.select("INBOX", readonly=True)
        status, data = conn.search(None, "FROM", f'"{DVB_SENDER}"')
    except Exception as e:
        log.error(f"IMAP-Fehler beim DVB-Email-Check: {e}")
        return [], []

    if status != "OK" or not data[0]:
        conn.logout()
        log.info("  Keine DVB-Emails im Posteingang")
        return [], []

    all_uids = [int(uid) for uid in data[0].split()]

    state = load_state()
    dvb_state = state.get("dvb", {})
    last_uid = dvb_state.get("last_uid", 0)

    if force:
        to_process = all_uids[-5:]
        log.info(f"  Force-Modus: verarbeite letzte {len(to_process)} DVB-Emails")
    elif last_uid == 0:
        # Erster Lauf: nur die letzten 2 Emails (ca. 2 Monate Rueckblick)
        to_process = all_uids[-2:]
        log.info(f"  Erster Lauf: verarbeite letzte {len(to_process)} DVB-Emails")
    else:
        to_process = [uid for uid in all_uids if uid > last_uid]
        if not to_process:
            log.info(f"  Keine neuen DVB-Emails (letzter UID: {last_uid})")
            conn.logout()
            return [], []
        log.info(f"  {len(to_process)} neue DVB-Email(s) gefunden")

    all_new_articles = []
    max_uid = last_uid
    today = datetime.now().strftime("%Y-%m-%d")

    for uid in to_process:
        fetch_status, msg_data = conn.fetch(str(uid).encode(), "(RFC822)")
        if fetch_status != "OK" or not msg_data or not msg_data[0]:
            log.warning(f"  Email UID {uid} konnte nicht geladen werden")
            continue

        msg = email.message_from_bytes(msg_data[0][1])
        subj_raw = decode_header(msg.get("Subject", ""))[0]
        subject = (subj_raw[0].decode(subj_raw[1] or "utf-8")
                   if isinstance(subj_raw[0], bytes) else subj_raw[0])
        log.info(f"  Verarbeite Email UID {uid}: {subject}")

        overview_url = _extract_dvb_page_url(msg)
        if not overview_url:
            log.warning(f"    Keine Artikel-URL in Email {uid} gefunden")
            max_uid = max(max_uid, uid)
            continue

        log.info(f"    Artikel-Seite: {overview_url}")

        # Typ erkennen anhand URL: mittelstand_aktuell = gewerbe, vorsorge_aktuell = privat
        url_lower = overview_url.lower()
        if "mittelstand" in url_lower:
            dvb_type = "gewerbe"
        elif "vorsorge" in url_lower:
            dvb_type = "privat"
        else:
            dvb_type = "privat"
        log.info(f"    Typ: {dvb_type} (aus URL erkannt)")

        detail_links = _get_dvb_article_detail_links(overview_url)
        if not detail_links:
            log.warning(f"    Keine Artikel-Links auf {overview_url}")
            max_uid = max(max_uid, uid)
            continue

        log.info(f"    {len(detail_links)} Artikel-Links gefunden")
        for i, article_url in enumerate(detail_links, 1):
            article = _scrape_dvb_article(article_url, i)
            if not article:
                continue

            filepath = save_article(article, dvb_type, today, dry_run=dry_run)
            all_new_articles.append({
                "title": article["title"],
                "file": str(filepath),
                "type": dvb_type,
                "images": [],
                "source_url": article_url,
            })
            log.info(f"    [{i}] [{dvb_type}] {article['title']}")

        max_uid = max(max_uid, uid)

    conn.logout()

    if not dry_run and max_uid > last_uid:
        state["dvb"] = {
            "last_uid": max_uid,
            "last_check": datetime.now().isoformat(timespec="seconds"),
        }
        save_state(state)

    if all_new_articles:
        log.info(f"  {len(all_new_articles)} DVB-Artikel gescrapt")
    else:
        log.info("  Keine neuen DVB-Artikel")

    # Gesammelte Typen aus den verarbeiteten Artikeln
    dvb_types = list(set(a["type"] for a in all_new_articles))
    return (all_new_articles, dvb_types) if all_new_articles else ([], [])


# ── Hauptlogik ─────────────────────────────────────────────────────────────


def check_and_scrape(force: bool = False, dry_run: bool = False) -> list:
    """Prueft auf neue Newsletter-Editionen und scrapt bei Bedarf.

    Returns:
        Liste der gespeicherten Artikel-Infos (fuer Status-Datei)
    """
    state = load_state()
    today = datetime.now().strftime("%Y-%m-%d")
    all_new_articles = []
    types_found = []

    for nl_type, archive_url in ARCHIVES.items():
        log.info(f"Pruefe {nl_type.capitalize()}-Archiv...")
        latest = get_latest_edition(archive_url)

        if not latest:
            log.warning(f"  Konnte {nl_type}-Archiv nicht lesen")
            continue

        log.info(f"  Neueste Edition: {latest['date_text']} "
                 f"(Download-ID: {latest['download_id']})")
        log.info(f"  Titel: {', '.join(latest['titles'])}")

        # Pruefen ob neue Edition
        prev = state.get(nl_type, {})
        prev_edition = prev.get("last_edition", "")
        prev_id = prev.get("last_download_id", 0)

        is_new = False
        if force:
            is_new = True
            log.info(f"  Force-Modus: Scraping erzwungen")
        elif latest["date_text"] != prev_edition:
            is_new = True
            log.info(f"  Neue Edition erkannt: '{latest['date_text']}' "
                     f"(vorher: '{prev_edition}')")
        elif latest["download_id"] and latest["download_id"] > (prev_id or 0):
            is_new = True
            log.info(f"  Neue Download-ID: {latest['download_id']} "
                     f"(vorher: {prev_id})")
        else:
            log.info(f"  Keine neue Edition (bereits bekannt: {prev_edition})")

        if not is_new:
            continue

        types_found.append(nl_type)

        # Artikel-Slugs von der Panorama-Seite holen
        article_slugs = get_article_slugs_from_panorama(latest["date_text"])
        if not article_slugs:
            log.warning(f"  Keine Artikel auf Panorama-Seite gefunden, überspringe")
            continue
        log.info(f"  Scrape {len(article_slugs)} Artikel...")

        for slug in article_slugs:
            article = scrape_article(slug)
            if not article:
                log.warning(f"  Artikel {slug} konnte nicht gescrapt werden")
                continue

            filepath = save_article(article, nl_type, today, dry_run=dry_run)

            all_new_articles.append({
                "title": article["title"],
                "file": str(filepath),
                "type": nl_type,
                "images": article.get("images", []),
                "source_url": article.get("url", ""),
            })

        # State aktualisieren
        if not dry_run:
            state[nl_type] = {
                "last_edition": latest["date_text"],
                "last_download_id": latest["download_id"],
                "last_check": datetime.now().isoformat(timespec="seconds"),
                "last_titles": latest["titles"],
            }

    # State speichern
    if not dry_run and state:
        state["last_run"] = datetime.now().isoformat(timespec="seconds")
        save_state(state)
        log.info(f"Watcher-State aktualisiert")

    # Zusammenfassung
    if all_new_articles:
        nl_type_str = " + ".join(types_found) if len(types_found) > 1 else types_found[0]
        log.info(f"\n{'='*60}")
        log.info(f"{len(all_new_articles)} neue Artikel gefunden ({nl_type_str})")
        for art in all_new_articles:
            log.info(f"  - [{art['type']}] {art['title']}")
        log.info(f"{'='*60}")
    else:
        log.info("Keine neuen Artikel gefunden.")

    return all_new_articles, types_found


def main():
    parser = argparse.ArgumentParser(
        description="VEMA Newsletter Watcher - Prueft auf neue Newsletter-Artikel"
    )
    parser.add_argument(
        "--force", action="store_true",
        help="Erzwingt Scraping auch ohne neue Edition"
    )
    parser.add_argument(
        "--dry-run", action="store_true",
        help="Nur pruefen und anzeigen, nicht speichern"
    )
    args = parser.parse_args()

    log.info("=" * 60)
    log.info("Newsletter Watcher gestartet")
    log.info(f"  Zeitpunkt: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}")
    log.info(f"  Force: {args.force}, Dry-Run: {args.dry_run}")
    log.info("=" * 60)

    try:
        vema_articles, vema_types = check_and_scrape(
            force=args.force, dry_run=args.dry_run
        )
        dvb_articles, dvb_types = check_dvb_emails(
            force=args.force, dry_run=args.dry_run
        )

        all_articles = vema_articles + dvb_articles
        all_types = list(dict.fromkeys(vema_types + dvb_types))  # dedupliziert

        # Rueckwaertskompatibel: articles/types_found fuer den Rest des Codes
        articles = all_articles
        types_found = all_types

        if articles and not args.dry_run:
            nl_type_str = "both" if len(types_found) > 1 else (types_found[0] if types_found else "privat")
            write_status("new", articles=articles, nl_type=nl_type_str)
            log.info(f"Signal-Datei geschrieben: status=new, {len(articles)} Artikel")
        elif not articles:
            # Nur last_check in Status aktualisieren wenn keine neuen Artikel
            if STATUS_FILE.exists():
                with open(STATUS_FILE, "r", encoding="utf-8") as f:
                    existing = yaml.safe_load(f) or {}
                if existing.get("status") not in ("new", "processing"):
                    write_status("idle")

    except Exception as e:
        log.exception(f"Fehler im Newsletter Watcher: {e}")
        if not args.dry_run:
            write_status("error", error_message=str(e))
        sys.exit(1)

    log.info("Newsletter Watcher beendet.\n")


if __name__ == "__main__":
    main()
