"""
Trend-Artikel-Erstellung (Phase D).

Fuer jede genehmigte Trend-Idee:
  1. Claude generiert einen Fachartikel (1500-2500 Woerter)
  2. Gemini generiert ein Featured Image
  3. WordPress-Draft wird erstellt (mit ALB-Shortcodes, SEO, Tags)
  4. Artikel-Text wird als .txt fuer die SM-Pipeline gespeichert
"""

import json
import os
import sys
import time
from datetime import datetime
from pathlib import Path

import anthropic
import yaml

import config
from social import topic_history

# ── Website-Libs (lib/) sind im selben Repo ──────────────────────────────

BASE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def _init_website_clients():
    """Initialisiert WordPress-Clients aus lib/."""
    pass  # lib/ ist direkt importierbar

    from lib.wp_client import WPClient
    from lib.yoast_seo import YoastSEO
    from lib.alb_templates import ALBTemplates
    from lib.media_uploader import MediaUploader
    from lib.content_writer import ContentWriter
    from lib.image_generator import ImageGenerator
    from lib.helpers import (
        suggest_category, generate_tags, generate_cta_label,
        generate_newsletter_excerpt,
    )

    wp = WPClient(config_path)
    if not wp.test_connection():
        raise RuntimeError("WordPress-Verbindung fehlgeschlagen!")

    return {
        "wp": wp,
        "seo": YoastSEO(wp),
        "alb": ALBTemplates(),
        "uploader": MediaUploader(wp),
        "writer": ContentWriter(config_path),
        "img_gen": ImageGenerator(config_path),
        "suggest_category": suggest_category,
        "generate_tags": generate_tags,
        "generate_cta_label": generate_cta_label,
        "generate_excerpt": generate_newsletter_excerpt,
    }


# ── Artikel-Text via Claude generieren ────────────────────────────────────

import config as _cfg


def _generate_with_continuation(client, model: str, max_tokens: int, prompt: str, max_rounds: int = 3) -> str:
    """Ruft Claude auf und setzt fort, falls die Antwort wegen max_tokens abgeschnitten wurde.

    Verhindert abgeschnittene Artikel: wenn stop_reason == "max_tokens", laeuft
    die Generierung in einem weiteren Turn weiter, bis das Modell natuerlich endet.
    """
    messages = [{"role": "user", "content": prompt}]
    full_text = ""

    for _ in range(max_rounds):
        message = client.messages.create(
            model=model,
            max_tokens=max_tokens,
            messages=messages,
        )
        chunk = message.content[0].text if message.content else ""
        full_text += chunk

        if message.stop_reason != "max_tokens":
            break

        # Fortsetzung anfordern – bisherigen Output als assistant turn uebergeben
        messages.append({"role": "assistant", "content": chunk})
        messages.append({
            "role": "user",
            "content": (
                "Bitte setze den Artikel GENAU dort fort, wo Du aufgehoert hast. "
                "Wiederhole nichts. Gib ausschliesslich den fehlenden HTML-Rest aus, "
                "bis der Artikel inklusive Call-to-Action vollstaendig ist."
            ),
        })

    return full_text


ARTICLE_PROMPT = """Du bist ein erfahrener Versicherungsjournalist und schreibst fuer
die Website eines deutschen $COMPANY_TITLE ($OWNER_NAME, $CITY).

## Aufgabe
Schreibe einen ausfuehrlichen Fachartikel zu folgendem Thema:

Titel: {thema}
Kernbotschaft: {kernbotschaft}
Content-Winkel: {content_winkel}
Warum relevant: {warum_relevant}

{research_context}

## Anforderungen
- Laenge: MINDESTENS 1500 Woerter, idealerweise 1800-2500 Woerter. Unter 1500 Woertern ist NICHT akzeptabel.
- Der Artikel MUSS inhaltlich vollstaendig sein: Einleitung, Hauptteil mit mehreren H2-Abschnitten, Abschluss/CTA. Niemals mittendrin abbrechen.
- Sprache: Deutsch, verstaendlich, persoenlich ("Du"-Anrede)
- Fremdwoerter immer kurz erklaeren
- Kurze Absaetze (3-4 Saetze)
- Klare H2/H3-Ueberschriften
- Konkreter Praxisbezug, regionale Beispiele ($CITY/$REGION wenn passend)
- Nur belegbare Fakten und Zahlen verwenden – jede Zahl muss einer konkreten Quelle zuordenbar sein
- Fachliche Inhalte muessen hieb- und stichfest sein – ein Versicherungsexperte muss das pruefen koennen
- Wenn in der Recherche eine Zahl ohne Quelle steht, verwende sie nicht im Artikel
- Am Ende: Call-to-Action (Beratung buchen bei $OWNER_NAME)
- Verwende "freier Versicherungsmakler" (statt "unabhaengig")

## Tonalitaet
- Immer positiv und loesungsorientiert formulieren (Glas-halb-voll-Prinzip)
- Auch bei schwierigen Themen den Nutzen, die Chancen und Loesungswege betonen
- Beispiel: statt "Ohne Schutz droht..." -> "Mit dem richtigen Schutz bist Du..."
- Beispiel: statt "Viele machen den Fehler..." -> "So gehst Du auf Nummer sicher..."
- Kompetent und ermutigend, der Leser soll sich gut informiert und handlungsfaehig fuehlen

## Format
Antworte NUR mit dem Artikel-Text im HTML-Format.
Erlaubte Tags: <h2>, <h3>, <p>, <ul>, <li>, <ol>, <strong>, <em>
Keine <div>, <style>, <script>, keine Markdown-Syntax.
Der Titel selbst (<h1>) wird vom CMS gesetzt, bitte NICHT im HTML angeben.
"""


def _generate_article_text(idea: dict, research_data: dict) -> str:
    """Generiert einen Fachartikel via Claude."""
    # Research-Kontext aufbauen
    research_context = ""
    if research_data:
        parts = []
        for item in research_data.get("web_news", []):
            if isinstance(item, dict):
                for news in item.get("news", []):
                    parts.append(f"- {news.get('title', '')}: {news.get('summary', '')}")
                for faq in item.get("faq", []):
                    parts.append(f"- FAQ: {faq.get('question', '')} -> {faq.get('answer_hint', '')}")
        if parts:
            research_context = "## Recherche-Ergebnisse\n" + "\n".join(parts[:15])

    # Tiefenrecherche einbeziehen
    deep = idea.get("tiefenrecherche", {})
    if deep:
        deep_parts = []
        for f in deep.get("zahlen_fakten", []):
            deep_parts.append(f"- Fakt: {f}")
        for q in deep.get("typische_fragen", []):
            deep_parts.append(f"- Frage: {q}")
        if deep.get("regionale_relevanz"):
            deep_parts.append(f"- Regional: {deep['regionale_relevanz']}")
        if deep_parts:
            research_context += "\n\n## Tiefenrecherche\n" + "\n".join(deep_parts)

    # Business-Platzhalter ersetzen, dann Runtime-Platzhalter
    _prompt_tpl = (ARTICLE_PROMPT
        .replace("$OWNER_NAME", _cfg.BUSINESS_OWNER_NAME)
        .replace("$COMPANY_TITLE", _cfg.BUSINESS_COMPANY_TITLE)
        .replace("$CITY", _cfg.BUSINESS_CITY)
        .replace("$REGION", _cfg.BUSINESS_REGION))
    prompt = _prompt_tpl.format(
        thema=idea.get("thema", ""),
        kernbotschaft=idea.get("kernbotschaft", ""),
        content_winkel=idea.get("content_winkel", ""),
        warum_relevant=idea.get("warum_relevant", ""),
        research_context=research_context,
    )

    client = anthropic.Anthropic(api_key=config.ANTHROPIC_API_KEY)
    text = _generate_with_continuation(
        client,
        model="claude-sonnet-4-6",
        max_tokens=16000,
        prompt=prompt,
    ).strip()

    # Code-Fences entfernen falls vorhanden
    if text.startswith("```"):
        lines = text.split("\n")
        if lines[0].startswith("```"):
            lines = lines[1:]
        if lines and lines[-1].strip() == "```":
            lines = lines[:-1]
        text = "\n".join(lines)

    return text


# ── Fact-Check & Quellenrecherche ─────────────────────────────────────

def _verify_and_enrich_article(article_html: str) -> tuple[str, dict]:
    """Prüft einen Artikel auf Fakten, ergänzt Quellen via Claude Opus + Web Search.

    Nutzt die shared fact_checker Library aus website repo (jetzt integriert).
    Fallback auf lokale Implementierung falls Library nicht verfügbar.
    """
    try:
        sys.path.insert(0, WEBSITE_PATH)
        from lib.fact_checker import verify_article
        return verify_article(article_html, api_key=config.ANTHROPIC_API_KEY)
    except ImportError:
        # Fallback: direkt via Anthropic API
        print("  Fact-Check (direkt, ohne shared library)...")
        client = anthropic.Anthropic(api_key=config.ANTHROPIC_API_KEY)
        with client.messages.stream(
            model="claude-opus-4-20250514",
            max_tokens=16384,
            tools=[{"type": "web_search_20250305", "name": "web_search"}],
            messages=[{"role": "user", "content": f"Prüfe diesen Artikel auf faktische Korrektheit und ergänze Quellenlinks. Antworte nur mit dem korrigierten HTML:\n\n{article_html}"}],
        ) as stream:
            response = stream.get_final_message()
        result_text = ""
        for block in response.content:
            if hasattr(block, "text"):
                result_text = block.text
        return result_text or article_html, {"changes": [], "quellen": []}


# ── Hauptfunktion ────────────────────────────────────────────────────────

def create_trend_articles_for_date(trend_date: str):
    """Erstellt Trend-Artikel (nur Texte, ohne WP-Upload).

    Backward-kompatibel: ruft write_trend_articles_for_date() auf.
    """
    write_trend_articles_for_date(trend_date)


def write_trend_articles_for_date(trend_date: str):
    """Schreibt Fachartikel fuer genehmigte Trend-Ideen (ohne WP-Upload).

    Generiert article.html + article.txt + article_meta.json pro Idee.
    Setzt Status auf articles_pending_review wenn fertig.
    """
    print(f"\n=== Trend-Artikel schreiben fuer {trend_date} ===\n")

    status_file = os.path.join(config.TREND_OUTPUT_FOLDER, "..", "trend_status.yaml")
    status_file = os.path.normpath(status_file)
    _update_status(status_file, "writing_articles")

    # Ideen laden
    ideas_file = os.path.join(config.TREND_OUTPUT_FOLDER, trend_date, "ideas.yaml")
    if not os.path.exists(ideas_file):
        print(f"FEHLER: ideas.yaml nicht gefunden: {ideas_file}")
        _update_status(status_file, "articles_failed",
                       error_message="ideas.yaml nicht gefunden")
        return

    with open(ideas_file, "r", encoding="utf-8") as f:
        ideas_data = yaml.safe_load(f) or {}

    approved_ideas = [
        i for i in ideas_data.get("ideas", [])
        if i.get("status") == "approved"
    ]

    if not approved_ideas:
        print("Keine genehmigten Ideen gefunden.")
        _update_status(status_file, "articles_failed",
                       error_message="Keine genehmigten Ideen")
        return

    print(f"  {len(approved_ideas)} genehmigte Ideen gefunden")

    # Research-Daten laden
    research_data = {}
    research_file = os.path.join(config.TREND_OUTPUT_FOLDER, trend_date, "research_raw.json")
    if os.path.exists(research_file):
        with open(research_file, "r", encoding="utf-8") as f:
            research_data = json.load(f)

    # Artikel-Output-Verzeichnis
    articles_dir = os.path.join(config.TREND_OUTPUT_FOLDER, trend_date, "articles")
    os.makedirs(articles_dir, exist_ok=True)

    written_articles = []

    for idx, idea in enumerate(approved_ideas, 1):
        idea_id = idea.get("id", f"idea_{idx:02d}")
        typ = idea.get("typ", "privat")
        thema = idea.get("thema", "Ohne Thema")

        print(f"\n--- [{idx}/{len(approved_ideas)}] {thema} ({typ}) ---")

        idea_dir = os.path.join(articles_dir, f"{idea_id}_{typ}")
        os.makedirs(idea_dir, exist_ok=True)

        try:
            # Artikel-Text generieren
            print("  Artikel schreiben (Claude Sonnet)...")
            article_html = _generate_article_text(idea, research_data)
            word_count = len(article_html.split())
            print(f"    -> {word_count} Wörter, {len(article_html)} Zeichen HTML")

            # Fact-Check & Quellenrecherche (Claude Opus + Web Search)
            article_html, verify_report = _verify_and_enrich_article(article_html)
            word_count = len(article_html.split())

            # Artikel speichern
            with open(os.path.join(idea_dir, "article.html"), "w", encoding="utf-8") as f:
                f.write(article_html)

            # Verification-Report speichern
            if verify_report.get("changes") or verify_report.get("quellen"):
                with open(os.path.join(idea_dir, "verification_report.json"), "w", encoding="utf-8") as f:
                    json.dump(verify_report, f, ensure_ascii=False, indent=2)

            # Plain-Text fuer SM-Pipeline
            import re
            plain_text = re.sub(r"<[^>]+>", "", article_html)
            plain_text = re.sub(r"\n{3,}", "\n\n", plain_text).strip()
            with open(os.path.join(idea_dir, "article.txt"), "w", encoding="utf-8") as f:
                f.write(f"# {thema}\n\n{plain_text}")

            # article_meta.json speichern
            meta = {
                "idea_id": idea_id,
                "thema": thema,
                "typ": typ,
                "word_count": word_count,
                "written_at": datetime.now().isoformat(),
                "review_status": "pending",
                "revision_count": 0,
            }
            with open(os.path.join(idea_dir, "article_meta.json"), "w", encoding="utf-8") as f:
                json.dump(meta, f, ensure_ascii=False, indent=2)

            written_articles.append(thema)
            print(f"  FERTIG: {thema}")

            # Rate-Limit Pause zwischen Artikeln
            if idx < len(approved_ideas):
                print("  Warte 5s (Rate-Limit)...")
                time.sleep(5)

        except Exception as e:
            print(f"  FEHLER bei {thema}: {e}")
            import traceback
            traceback.print_exc()
            continue

    # Status aktualisieren
    if written_articles:
        _update_status(status_file, "articles_pending_review",
                       articles_written=written_articles)
        print(f"\n=== {len(written_articles)} Artikel geschrieben - bereit zum Review ===")
    else:
        _update_status(status_file, "articles_failed",
                       error_message="Keine Artikel konnten geschrieben werden")
        print("\n=== FEHLER: Keine Artikel geschrieben ===")


def publish_trend_articles_for_date(trend_date: str):
    """Veroeffentlicht genehmigte Artikel als WordPress-Drafts.

    Voraussetzung: Artikel muessen review_status='approved' haben.
    Fuehrt Schritte 2-6 aus: Bild, Upload, SEO, WP-Draft, Yoast.
    """
    print(f"\n=== Trend-Artikel veroeffentlichen fuer {trend_date} ===\n")

    status_file = os.path.join(config.TREND_OUTPUT_FOLDER, "..", "trend_status.yaml")
    status_file = os.path.normpath(status_file)
    _update_status(status_file, "publishing_articles")

    articles_dir = os.path.join(config.TREND_OUTPUT_FOLDER, trend_date, "articles")
    if not os.path.isdir(articles_dir):
        print(f"FEHLER: Artikel-Verzeichnis nicht gefunden: {articles_dir}")
        _update_status(status_file, "articles_failed",
                       error_message="Artikel-Verzeichnis nicht gefunden")
        return

    # Genehmigte Artikel sammeln
    approved = []
    for entry in sorted(os.listdir(articles_dir)):
        idea_dir = os.path.join(articles_dir, entry)
        if not os.path.isdir(idea_dir):
            continue
        meta_file = os.path.join(idea_dir, "article_meta.json")
        html_file = os.path.join(idea_dir, "article.html")
        if not os.path.exists(meta_file) or not os.path.exists(html_file):
            continue
        with open(meta_file, "r", encoding="utf-8") as f:
            meta = json.load(f)
        if meta.get("review_status") == "approved":
            approved.append({"dir": idea_dir, "meta": meta})

    if not approved:
        print("Keine genehmigten Artikel gefunden.")
        _update_status(status_file, "articles_failed",
                       error_message="Keine genehmigten Artikel")
        return

    print(f"  {len(approved)} genehmigte Artikel gefunden")

    # WordPress-Clients initialisieren
    try:
        clients = _init_website_clients()
        print("  WordPress-Clients initialisiert")
    except Exception as e:
        print(f"FEHLER: Website-Clients: {e}")
        _update_status(status_file, "articles_failed", error_message=str(e))
        return

    created_articles = []

    for idx, item in enumerate(approved, 1):
        idea_dir = item["dir"]
        meta = item["meta"]
        thema = meta.get("thema", "Ohne Thema")
        typ = meta.get("typ", "privat")

        print(f"\n--- [{idx}/{len(approved)}] {thema} ({typ}) ---")

        try:
            # Artikel-HTML lesen (moeglicherweise vom User editiert)
            with open(os.path.join(idea_dir, "article.html"), "r", encoding="utf-8") as f:
                article_html = f.read()

            word_count = len(article_html.split())

            # 1. Bild generieren
            print("  [1/6] Featured Image generieren (Gemini)...")
            img_gen = clients["img_gen"]
            image_prompt = (
                f"Photorealistic professional photo for an insurance blog article about: {thema}. "
                f"Show a realistic scene with real people in an authentic setting. "
                f"Modern, trustworthy, warm lighting. No text, no numbers, no graphics, no diagrams, no overlays."
            )

            out_dir = os.path.join(config.OUTPUT_FOLDER, "trend_images")
            os.makedirs(out_dir, exist_ok=True)
            image_path, _ = img_gen.generate_image(
                title=thema, custom_prompt=image_prompt, output_dir=out_dir
            )

            # 1b. LinkedIn-Bild generieren (1080x1080 fuer SM-Pipeline)
            print("  [1b/6] LinkedIn-Bild generieren (1080x1080)...")
            linkedin_image_path, _ = img_gen.generate_linkedin_image(
                title=thema, custom_prompt=image_prompt, output_dir=out_dir
            )

            # 2. Bild hochladen
            print("  [2/6] Bild hochladen...")
            wp = clients["wp"]
            uploader = clients["uploader"]
            featured_media_id = 0
            image_url = ""
            if image_path:
                media = uploader.upload_and_set_featured(image_path, thema, post_type="post")
                if media:
                    featured_media_id = media["id"]
                    image_url = media.get("source_url", "")
                    print(f"    -> {image_url}")

            # 3. SEO + Kategorie + Tags
            print("  [3/6] SEO, Kategorie, Tags...")
            writer = clients["writer"]

            excerpt = clients["generate_excerpt"](writer, thema, article_html)
            category_name = clients["suggest_category"](writer, thema, article_html)
            cat_id = wp.get_or_create_category(category_name)
            tag_names = clients["generate_tags"](writer, thema, article_html)
            tag_ids = [wp.get_or_create_tag(t) for t in tag_names if t]
            tag_ids = [t for t in tag_ids if t]

            print(f"    Kategorie: {category_name}, Tags: {', '.join(tag_names)}")

            # 4. ALB-Content + WordPress-Draft
            print("  [4/6] WordPress-Draft erstellen...")
            alb = clients["alb"]
            from slugify import slugify
            art_slug = slugify(thema, lowercase=True)

            cta_label = clients["generate_cta_label"](writer, thema)
            post_content = alb.build_blogbeitrag(
                article_html,
                bild_url=image_url,
                bild_attachment_id=str(featured_media_id) if featured_media_id else "",
                bild_alt=thema,
                cta_label=cta_label,
            )

            result = wp.create_post(
                title=thema,
                content=post_content,
                slug=art_slug,
                status="draft",
                categories=[cat_id] if cat_id else None,
                tags=tag_ids or None,
                featured_media=featured_media_id or None,
                excerpt=excerpt,
                meta={"_aviaLayoutBuilder_active": "active"},
            )

            if not result:
                print("    FEHLER: WordPress-Post konnte nicht erstellt werden!")
                continue

            post_id = result["id"]
            post_link = result.get("link", "")

            # 5. Yoast SEO
            print("  [5/6] SEO-Meta setzen...")
            seo = clients["seo"]
            # Titel ueber die Systematik (lib/seo_titel): das Modell formuliert,
            # eine deterministische Pruefung entscheidet. Vorher stand hier der
            # gekuerzte Beitragstitel mit Markenzusatz.
            from lib.seo_titel import PROFIL_ARTIKEL, erzeuge as erzeuge_seo_titel
            seo_title = erzeuge_seo_titel(writer, thema, PROFIL_ARTIKEL,
                                          kontext=article_html, seitentitel=thema).text
            seo_meta_data = writer.generate_seo_meta(thema, article_html, "post")

            seo_meta = seo.generate_meta(
                title=thema,
                description=seo_meta_data.get("meta_description", ""),
                focus_keyword=seo_meta_data.get("focus_keyword", ""),
                slug=art_slug,
                image_url=image_url,
                content_type="post",
                seo_title=seo_title,
            )
            seo.apply_meta(post_id, "post", seo_meta)

            print(f"    -> Post erstellt: {post_link} (ID {post_id})")

            # Draft-Info speichern (inkl. Bild-Pfade fuer SM-Pipeline)
            draft_info = {
                "wp_id": post_id,
                "wp_link": post_link,
                "title": thema,
                "typ": typ,
                "slug": art_slug,
                "word_count": word_count,
                "image_path": image_path if image_path else None,
                "linkedin_image_path": linkedin_image_path if linkedin_image_path else None,
                "image_url": image_url,
                "created_at": datetime.now().isoformat(),
            }
            with open(os.path.join(idea_dir, "wp_draft.json"), "w", encoding="utf-8") as f:
                json.dump(draft_info, f, ensure_ascii=False, indent=2)

            created_articles.append(draft_info)
            print(f"  FERTIG: {thema}")

            # Pause zwischen Artikeln
            if idx < len(approved):
                print("  Warte 10s (Rate-Limit)...")
                time.sleep(10)

        except Exception as e:
            print(f"  FEHLER bei {thema}: {e}")
            import traceback
            traceback.print_exc()
            continue

    # Themen in Historie speichern
    for article in created_articles:
        topic_history.record_topic(
            topic=article["title"],
            typ=article.get("typ", ""),
            date=article.get("created_at", ""),
        )
    if created_articles:
        print(f"  {len(created_articles)} Themen in topic_history.yaml gespeichert")

    # Status aktualisieren
    if created_articles:
        _update_status(status_file, "articles_created",
                       articles_created=[a["title"] for a in created_articles])
        print(f"\n=== {len(created_articles)} Artikel veroeffentlicht ===")
    else:
        _update_status(status_file, "articles_failed",
                       error_message="Keine Artikel konnten veroeffentlicht werden")
        print("\n=== FEHLER: Keine Artikel veroeffentlicht ===")


REVISION_PROMPT = """Du bist ein erfahrener Versicherungsjournalist. Du hast folgenden Artikel geschrieben:

## Originaler Artikel
{article_html}

## Thema
{thema}

## Aenderungsanweisungen des Redakteurs (HOECHSTE PRIORITAET)
{instructions}

## Aufgabe
Ueberarbeite den Artikel so, dass JEDER EINZELNE Punkt der Aenderungsanweisungen
umgesetzt wird. Die Anweisungen sind bindend – gehe sie gedanklich durch und
stelle sicher, dass der ueberarbeitete Artikel jeden Punkt konkret adressiert.

WICHTIGE REGELN:
- Der ueberarbeitete Artikel MUSS mindestens so lang sein wie das Original, in der
  Regel 1500-2500 Woerter. Keinesfalls kuerzen, es sei denn die Anweisungen
  verlangen das ausdruecklich.
- Der Artikel muss inhaltlich VOLLSTAENDIG sein: Einleitung, mehrere H2-Abschnitte,
  Abschluss mit Call-to-Action. Niemals mittendrin abbrechen.
- Nur die in den Anweisungen geforderten inhaltlichen Aenderungen vornehmen –
  nicht heimlich andere Passagen kuerzen oder umschreiben.
- Stil beibehalten: Deutsch, "Du"-Anrede, kurze Absaetze (3-4 Saetze),
  "freier Versicherungsmakler" (statt "unabhaengig"),
  positiv und loesungsorientiert formulieren.

## Format
Antworte NUR mit dem kompletten ueberarbeiteten Artikel im HTML-Format.
Erlaubte Tags: <h2>, <h3>, <p>, <ul>, <li>, <ol>, <strong>, <em>
Keine <div>, <style>, <script>, keine Markdown-Syntax.
Der Titel (<h1>) wird vom CMS gesetzt, NICHT im HTML angeben.
"""


def revise_trend_article(trend_date: str, idea_id: str, instructions: str) -> dict:
    """Ueberarbeitet einen Artikel basierend auf Benutzeranweisungen via Claude.

    Args:
        trend_date: Datum im Format YYYY-MM-DD
        idea_id: z.B. "idea_01"
        instructions: Aenderungsanweisungen vom User

    Returns:
        dict mit {ok, html, word_count} oder {ok, error}
    """
    import re

    articles_dir = os.path.join(config.TREND_OUTPUT_FOLDER, trend_date, "articles")
    if not os.path.isdir(articles_dir):
        return {"ok": False, "error": "Artikel-Verzeichnis nicht gefunden"}

    # Artikel-Verzeichnis finden (idea_01_privat, idea_01_gewerbe, etc.)
    idea_dir = None
    for entry in os.listdir(articles_dir):
        if entry.startswith(idea_id + "_"):
            idea_dir = os.path.join(articles_dir, entry)
            break

    if not idea_dir or not os.path.isdir(idea_dir):
        return {"ok": False, "error": f"Artikel-Verzeichnis fuer {idea_id} nicht gefunden"}

    html_file = os.path.join(idea_dir, "article.html")
    meta_file = os.path.join(idea_dir, "article_meta.json")

    if not os.path.exists(html_file):
        return {"ok": False, "error": "article.html nicht gefunden"}

    with open(html_file, "r", encoding="utf-8") as f:
        article_html = f.read()

    # Thema aus meta oder ideas.yaml
    thema = ""
    if os.path.exists(meta_file):
        with open(meta_file, "r", encoding="utf-8") as f:
            meta = json.load(f)
        thema = meta.get("thema", "")

    # Revision via Claude
    prompt = REVISION_PROMPT.format(
        article_html=article_html,
        thema=thema,
        instructions=instructions,
    )

    try:
        client = anthropic.Anthropic(api_key=config.ANTHROPIC_API_KEY)
        revised_html = _generate_with_continuation(
            client,
            model="claude-sonnet-4-6",
            max_tokens=16000,
            prompt=prompt,
        ).strip()

        # Code-Fences entfernen falls vorhanden
        if revised_html.startswith("```"):
            lines = revised_html.split("\n")
            if lines[0].startswith("```"):
                lines = lines[1:]
            if lines and lines[-1].strip() == "```":
                lines = lines[:-1]
            revised_html = "\n".join(lines)

    except Exception as e:
        return {"ok": False, "error": f"Claude API Fehler: {e}"}

    # Fact-Check der Revision
    try:
        revised_html, verify_report = _verify_and_enrich_article(revised_html)
        if verify_report.get("changes") or verify_report.get("quellen"):
            with open(os.path.join(idea_dir, "verification_report.json"), "w", encoding="utf-8") as f:
                json.dump(verify_report, f, ensure_ascii=False, indent=2)
    except Exception as e:
        print(f"  WARNUNG: Fact-Check fehlgeschlagen: {e}")

    # Speichern
    with open(html_file, "w", encoding="utf-8") as f:
        f.write(revised_html)

    plain_text = re.sub(r"<[^>]+>", "", revised_html)
    plain_text = re.sub(r"\n{3,}", "\n\n", plain_text).strip()
    with open(os.path.join(idea_dir, "article.txt"), "w", encoding="utf-8") as f:
        f.write(f"# {thema}\n\n{plain_text}")

    word_count = len(revised_html.split())

    # Meta aktualisieren
    if os.path.exists(meta_file):
        with open(meta_file, "r", encoding="utf-8") as f:
            meta = json.load(f)
        meta["word_count"] = word_count
        meta["revision_count"] = meta.get("revision_count", 0) + 1
        meta["revised_at"] = datetime.now().isoformat()
        with open(meta_file, "w", encoding="utf-8") as f:
            json.dump(meta, f, ensure_ascii=False, indent=2)

    return {"ok": True, "html": revised_html, "word_count": word_count}


def _update_status(status_file: str, status: str, **extra):
    """Aktualisiert trend_status.yaml."""
    data = {}
    if os.path.exists(status_file):
        try:
            with open(status_file, "r", encoding="utf-8") as f:
                data = yaml.safe_load(f) or {}
        except Exception:
            pass

    data["status"] = status
    data["updated_at"] = datetime.now().isoformat()
    data.update(extra)

    os.makedirs(os.path.dirname(status_file), exist_ok=True)
    with open(status_file, "w", encoding="utf-8") as f:
        yaml.dump(data, f, default_flow_style=False, allow_unicode=True,
                  sort_keys=False)


if __name__ == "__main__":
    if len(sys.argv) >= 5 and sys.argv[1] == "--revise":
        result = revise_trend_article(sys.argv[2], sys.argv[3], sys.argv[4])
        print(json.dumps(result, ensure_ascii=False))
