#!/usr/bin/env python3
"""Interaktives Content-Erstellungs-Tool fuer makler-willmann.de

Fuehrt den Benutzer durch den Prozess der Inhaltserstellung:
1. Spartenseite + Portfolio-Eintraege (mit PDF-Import)
2. Einzelseite ohne Portfolio
3. Blog-Beitrag
4. Beitraege aus Vorlagen (Newsletter-PDF oder Textdateien)

Nutzt echte Enfold ALB-Vorlagen fuer das Seitengeruest.
Unterstuetzt Checkpoint/Resume bei Abbruch.

Starten mit: python create.py
"""

import sys
import os
import json
import glob
import re

sys.path.insert(0, os.path.dirname(__file__))

from slugify import slugify

from lib import brand
from lib.constants import CONFIG_PATH, ASSETS_DIR, OUTPUT_DIR
from lib.wp_client import WPClient
from lib.yoast_seo import YoastSEO
from lib.seo_titel import (PROFIL_ARTIKEL, PROFIL_PORTFOLIO, PROFIL_SPARTE,
                           erzeuge as erzeuge_seo_titel)
from lib.alb_templates import ALBTemplates
from lib.media_uploader import MediaUploader
from lib.content_writer import ContentWriter, GEMINI_AVAILABLE, sanitize_legal, strip_code_fences
from lib.pdf_reader import PDFReader, PDF_AVAILABLE
from lib.image_generator import ImageGenerator, IMAGE_THEMES
from lib.ui import (
    header, info, success, warn, error,
    ask, ask_yes_no, ask_choice, ask_multiline, show_text,
)
from lib.checkpoint import save_checkpoint, load_checkpoint, delete_checkpoint
from lib.helpers import (
    find_sparte_dir, find_pdfs_in_dir, find_images_in_dir,
    read_all_pdfs, save_draft,
    build_image_prompt, strip_html_tags, extract_sentences,
    build_newsletter_image_prompt,
    suggest_category, generate_tags, generate_cta_label,
    generate_newsletter_excerpt,
    get_content, review_text, review_image, get_image,
    save_newsletter_texts, copy_linkedin_image_to_newsletter_texts,
)


# =====================================================================
# WORKFLOW 1: Spartenseite + Portfolio-Eintraege (mit Checkpoint/Resume)
# =====================================================================

def workflow_spartenseite(wp, seo, alb, writer, uploader, img_gen):
    """Erstellt eine Spartenseite mit zugehoerigen Portfolio-Eintraegen.

    Unterstuetzt Checkpoint/Resume: Bei Abbruch kann an der letzten
    Stelle fortgesetzt werden.

    Schritte:
     1. Grunddaten (Sparte, Slug, Termin-URL, Rechner)
     2. Inhalt Spartenseite (PDF / Stichpunkte / Text)
     3. Text aufteilen (Einleitung / Haupttext)
     4. Portfolio-Eintraege (PDF aufteilen / einzeln)
     5. Verlinkungen im Haupttext
     6. Bilder
     7. SEO-Daten
     8-14. Veroeffentlichen (Bild, Kategorie, Portfolio, Menü, Sidebar, Empfehlungen, Seite)
    """
    header("Workflow 1: Spartenseite + Portfolio-Eintraege")

    # --- Spartename (immer noetig, fuer Checkpoint-Lookup) ---
    sparte = ask("Name der Sparte (z.B. 'Hausratversicherung')")
    if not sparte:
        error("Spartenname ist erforderlich!")
        return
    # Seitentitel der Leistungsseite: Thema plus Ort aus der Markenkonfiguration.
    # Der Ort stand hier frueher fest im Code — im White-Label-Repo ist das falsch.
    sparte_ort = f"{sparte} {brand.city()}".strip()

    default_slug = slugify(f"{sparte} mannheim", lowercase=True)

    # --- Checkpoint pruefen ---
    checkpoint = load_checkpoint(default_slug)
    if checkpoint and checkpoint.get('completed_step', 0) > 0:
        step = checkpoint['completed_step']
        info(f"\nGespeicherter Fortschritt gefunden! (Schritt {step}/14)")
        info(f"Sparte: {checkpoint.get('sparte', '?')}, Slug: {checkpoint.get('sparte_slug', '?')}")
        if ask_yes_no("Fortsetzen wo abgebrochen?", default=True):
            state = checkpoint
        else:
            state = {'completed_step': 0}
    else:
        state = {'completed_step': 0}

    state['sparte'] = sparte

    # ── Schritt 1: Grunddaten ──
    if state['completed_step'] < 1:
        info("\nSchritt 1/14: Grunddaten der Sparte")

        sparte_slug = ask("URL-Slug", default=default_slug)
        termin_url = ask("Zoho Bookings Termin-URL fuer diese Sparte")

        has_rechner = ask_yes_no("Gibt es einen Vergleichsrechner?", default=False)
        rechner_page_id = None
        if has_rechner:
            rechner_page_id = ask("Page-ID des Vergleichsrechners")

        portfolio_kat_slug = ask(
            "Portfolio-Kategorie Slug",
            default=slugify(sparte, lowercase=True)
        )

        state.update({
            'sparte_slug': sparte_slug,
            'termin_url': termin_url,
            'has_rechner': has_rechner,
            'rechner_page_id': rechner_page_id,
            'portfolio_kat_slug': portfolio_kat_slug,
            'completed_step': 1,
        })
        save_checkpoint(state['sparte_slug'], state)
    else:
        info(f"\nSchritt 1/14: Grunddaten geladen (/{state['sparte_slug']}/)")

    # Kurzreferenzen
    sparte_slug = state['sparte_slug']
    termin_url = state['termin_url']
    rechner_page_id = state.get('rechner_page_id')
    portfolio_kat_slug = state['portfolio_kat_slug']

    # ── Unattended-Modus ──
    unattended = state.get('unattended', False)
    if 'unattended' not in state:
        unattended = ask_yes_no(
            "Automatisch durchlaufen (alle AI-Vorschlaege uebernehmen)?", default=False
        )
        state['unattended'] = unattended
        save_checkpoint(sparte_slug, state)

    if unattended:
        info("Unattended-Modus: Alle Vorschlaege werden automatisch uebernommen.")

    # ── Schritt 2: Seitentext generieren ──
    if state['completed_step'] < 2:
        info("\nSchritt 2/14: Inhalt der Spartenseite")

        sparte_dir = find_sparte_dir(sparte)
        sparte_pdfs = find_pdfs_in_dir(sparte_dir) if sparte_dir else []

        page_content = None

        if sparte_pdfs:
            info(f"Ordner gefunden: {sparte_dir}")
            info(f"{len(sparte_pdfs)} PDF(s) gefunden:")
            for pdf in sparte_pdfs:
                print(f"    - {os.path.basename(pdf)}")

            pdf_text = read_all_pdfs(sparte_pdfs)
            info(f"  {len(pdf_text)} Zeichen aus PDFs extrahiert")
            info("Schreibe Text in Website-Tonalitaet um...")
            page_content = writer.rewrite_from_pdf(pdf_text, sparte_ort, 'page')
        else:
            if sparte_dir:
                warn(f"Ordner {sparte_dir} existiert, aber keine PDFs darin.")
            else:
                warn(f"Kein Ordner assets/{sparte}/ gefunden.")

            content_source = ask_choice("Woher kommt der Inhalt?", [
                ('stichpunkte', 'Thema + Stichpunkte (Text wird generiert)'),
                ('text', 'Fertiger HTML-Text'),
            ])
            page_content = get_content(content_source, sparte_ort, writer, 'page')

        if not page_content:
            error("Kein Seitentext vorhanden!")
            return

        state['page_content'] = page_content
        state['completed_step'] = 2
        save_checkpoint(sparte_slug, state)
    else:
        info(f"\nSchritt 2/14: Seitentext geladen ({len(state['page_content'])} Zeichen)")

    page_content = state['page_content']

    # ── Schritt 3: Text aufteilen ──
    if state['completed_step'] < 3:
        info("\nSchritt 3/14: Text aufteilen in Einleitung + Haupttext")

        split_prompt = f"""Teile folgenden HTML-Text in EINLEITUNG und HAUPTTEXT auf.

EINLEITUNG: Die erste H2-Ueberschrift + 1-2 einleitende Saetze/Absaetze.
HAUPTTEXT: Alles ab der zweiten H2-Ueberschrift.

TEXT:
{page_content}

Antworte im Format:
===EINLEITUNG===
(HTML hier)
===HAUPTTEXT===
(HTML hier)"""

        split_result = writer._generate_with_retry(split_prompt).text.strip()

        einleitung_html = ''
        haupttext_html = ''

        if '===EINLEITUNG===' in split_result and '===HAUPTTEXT===' in split_result:
            parts = split_result.split('===HAUPTTEXT===')
            einleitung_html = strip_code_fences(parts[0].replace('===EINLEITUNG===', '').strip())
            haupttext_html = strip_code_fences(parts[1].strip())
        else:
            warn("Automatische Aufteilung fehlgeschlagen. Bitte manuell pruefen.")
            einleitung_html = page_content[:500]
            haupttext_html = page_content

        info("\n--- Einleitung ---")
        show_text(einleitung_html, "Einleitung")
        info("\n--- Haupttext ---")
        show_text(haupttext_html, "Haupttext")

        if not unattended and not ask_yes_no("Texte OK? (Du kannst einzelne Teile spaeter noch anpassen)"):
            einleitung_html = review_text(einleitung_html, writer)
            haupttext_html = review_text(haupttext_html, writer)

        state['einleitung_html'] = einleitung_html
        state['haupttext_html'] = haupttext_html
        state['completed_step'] = 3
        save_checkpoint(sparte_slug, state)
    else:
        info("\nSchritt 3/14: Textaufteilung geladen")

    einleitung_html = state['einleitung_html']
    haupttext_html = state['haupttext_html']

    # ── Schritt 4: Portfolio-Eintraege ──
    if state['completed_step'] < 4:
        info("\nSchritt 4/14: Portfolio-Eintraege")

        portfolio_items = []
        portfolio_pdf_text = None

        if not unattended:
            info("Portfolio-Detailinfos aus PDF laden?")
            pdf_path = ask("Pfad zum Portfolio-PDF (leer = ueberspringen)", default='')
            pdf_path = pdf_path.strip()
            if pdf_path and os.path.isfile(pdf_path):
                info(f"Lese PDF: {os.path.basename(pdf_path)}")
                portfolio_pdf_text = read_all_pdfs([pdf_path])
                info(f"  {len(portfolio_pdf_text)} Zeichen extrahiert")
            elif pdf_path:
                warn(f"Datei nicht gefunden: {pdf_path}")

        # Fallback: Sparte-PDFs verwenden
        if not portfolio_pdf_text:
            sparte_dir = find_sparte_dir(sparte)
            sparte_pdfs = find_pdfs_in_dir(sparte_dir) if sparte_dir else []
            if sparte_pdfs:
                info(f"Verwende Sparte-PDFs ({len(sparte_pdfs)} Datei(en))...")
                portfolio_pdf_text = read_all_pdfs(sparte_pdfs)

        if portfolio_pdf_text:
            portfolio_items = _portfolio_from_text(writer, sparte, portfolio_pdf_text, unattended=unattended)
            if not portfolio_items:
                info("Keine Portfolio-Eintraege aus PDF extrahiert.")
                if not unattended and ask_yes_no("Manuell Portfolio-Eintraege eingeben?", default=False):
                    portfolio_items = _portfolio_manually(writer)
        else:
            if unattended:
                info("Kein PDF -> keine Portfolio-Eintraege im Unattended-Modus.")
            else:
                portfolio_source = ask_choice("Portfolio-Eintraege?", [
                    ('einzeln', 'Einzeln eingeben (Titel + Stichpunkte)'),
                    ('keine', 'Keine Portfolio-Eintraege erstellen'),
                ])

                if portfolio_source == 'einzeln':
                    portfolio_items = _portfolio_manually(writer)

        state['portfolio_items'] = portfolio_items
        state['completed_step'] = 4
        save_checkpoint(sparte_slug, state)
    else:
        info(f"\nSchritt 4/14: {len(state['portfolio_items'])} Portfolio-Eintraege geladen")

    portfolio_items = state['portfolio_items']

    # ── Schritt 5: Verlinkungen im Haupttext ──
    if state['completed_step'] < 5:
        info("\nSchritt 5/14: Verlinkungen einfuegen")

        if portfolio_items:
            info("Fuege Verlinkungen zu Portfolio-Eintraegen in den Haupttext ein...")
            link_map = {}
            for item in portfolio_items:
                p_slug = slugify(item['title'], lowercase=True)
                link_map[item['title']] = f'/info/{p_slug}/'

            link_list = '\n'.join([f"- {t} -> {u}" for t, u in link_map.items()])
            link_prompt = f"""Fuege in den folgenden HTML-Text natuerliche Verlinkungen zu diesen Fachbegriffen ein.
Verlinke jeden Begriff beim ERSTEN Vorkommen im Text.
Format: <a href="/info/{{slug}}/" title="{{Begriff}}">{{Begriff}}</a>

BEGRIFFE UND URLS:
{link_list}

TEXT:
{haupttext_html}

Gib den Text mit den eingefuegten Links als HTML zurueck. Aendere sonst NICHTS am Text."""

            linked_text = writer._generate_with_retry(link_prompt).text.strip()
            haupttext_html = strip_code_fences(linked_text)
        else:
            info("Keine Portfolio-Eintraege -> keine Verlinkungen noetig.")

        state['haupttext_html'] = haupttext_html
        state['completed_step'] = 5
        save_checkpoint(sparte_slug, state)
    else:
        haupttext_html = state['haupttext_html']
        info("\nSchritt 5/14: Verlinkungen geladen")

    # ── Zusammenfassung vor Bildern ──
    info("\n--- Zusammenfassung ---")
    print(f"  Sparte: {sparte}")
    print(f"  URL: /{sparte_slug}/")
    print(f"  Termin-URL: {termin_url}")
    print(f"  Rechner: {'Ja (ID ' + str(rechner_page_id) + ')' if rechner_page_id else 'Nein'}")
    print(f"  Portfolio-Kategorie: {portfolio_kat_slug}")
    print(f"  Portfolio-Eintraege: {len(portfolio_items)}")
    for item in portfolio_items:
        print(f"    - {item['title']}")

    if not unattended and not ask_yes_no("\nWeiter mit Bildgenerierung?"):
        info("Fortschritt ist gespeichert. Du kannst spaeter fortsetzen.")
        return

    # ── Schritt 6: Bilder ──
    if state['completed_step'] < 6:
        info("\nSchritt 6/14: Bilder")

        sparte_dir = find_sparte_dir(sparte)
        sparte_images = find_images_in_dir(sparte_dir) if sparte_dir else []
        if sparte_images:
            info(f"{len(sparte_images)} Bild(er) im Ordner gefunden:")
            for img_file in sparte_images:
                print(f"    - {os.path.basename(img_file)}")

        # Hauptbild
        info("\nHauptbild fuer die Spartenseite:")
        page_image_path = None
        if sparte_images:
            info(f"Verwende erstes Bild: {os.path.basename(sparte_images[0])}")
            page_image_path = sparte_images[0]
            if not unattended and not ask_yes_no("Dieses Bild verwenden?", default=True):
                page_image_path = get_image(
                    sparte_ort, einleitung_html + haupttext_html,
                    writer, img_gen, sparte_slug, style='photo'
                )
        elif unattended:
            info("Generiere Hauptbild automatisch...")
            suggested = build_image_prompt(sparte_ort, style='photo')
            out_dir = os.path.join(OUTPUT_DIR, sparte_slug)
            os.makedirs(out_dir, exist_ok=True)
            page_image_path, _ = img_gen.generate_image(
                title=sparte_ort, custom_prompt=suggested, output_dir=out_dir
            )
        else:
            page_image_path = get_image(
                sparte_ort, einleitung_html + haupttext_html,
                writer, img_gen, sparte_slug, style='photo'
            )

        # Portfolio-Bilder
        portfolio_images = {}
        generate_portfolio_images = unattended or (
            portfolio_items and ask_yes_no("Bilder fuer Portfolio-Eintraege generieren?", default=True)
        )
        if portfolio_items and generate_portfolio_images:
            for item in portfolio_items:
                info(f"\n  Bild fuer: {item['title']}")
                if unattended:
                    suggested = build_image_prompt(item['title'], style='photo')
                    info(f"  Bild-Prompt: {suggested}")
                    out_dir = os.path.join(OUTPUT_DIR, sparte_slug)
                    os.makedirs(out_dir, exist_ok=True)
                    path, _ = img_gen.generate_image(
                        title=item['title'], custom_prompt=suggested, output_dir=out_dir
                    )
                    if path:
                        portfolio_images[item['title']] = path
                else:
                    img_choice = ask_choice(f"  Bild fuer '{item['title']}'?", [
                        ('ai', 'KI-Bild generieren'),
                        ('skip', 'Ueberspringen'),
                    ])
                    if img_choice == 'ai':
                        suggested = build_image_prompt(item['title'], style='photo')
                        prompt = ask("  Bild-Prompt", default=suggested)
                        out_dir = os.path.join(OUTPUT_DIR, sparte_slug)
                        os.makedirs(out_dir, exist_ok=True)
                        path, _ = img_gen.generate_image(
                            title=item['title'], custom_prompt=prompt, output_dir=out_dir
                        )
                        if path:
                            portfolio_images[item['title']] = path

        state['page_image_path'] = page_image_path
        state['portfolio_images'] = portfolio_images
        state['completed_step'] = 6
        save_checkpoint(sparte_slug, state)
    else:
        info("\nSchritt 6/14: Bilder geladen")

    page_image_path = state.get('page_image_path')
    portfolio_images = state.get('portfolio_images', {})

    # ── Schritt 7: SEO-Daten ──
    if state['completed_step'] < 7:
        info("\nSchritt 7/14: SEO-Daten")

        # SEO-Titel: Thema + Ort + Nutzen, hoechstens seo.max_titel_laenge Zeichen.
        # Der Ort gehoert hierher — und nur hierher (eine Seite je Ortskeyword).
        seo_title = erzeuge_seo_titel(
            writer, sparte_ort, PROFIL_SPARTE, ort=brand.city(),
            kontext=einleitung_html + haupttext_html).text

        # Focus Keyword = Spartenname
        focus_keyword = sparte.lower()

        # Meta-Description per AI
        seo_data = writer.generate_seo_meta(sparte_ort, einleitung_html + haupttext_html, 'page')
        seo_data['seo_title'] = seo_title
        seo_data['focus_keyword'] = focus_keyword

        # Keyphrase-Synonym
        seo_data['keyphrase_synonym'] = sparte_ort

        # Textauszug per AI generieren (2-3 Saetze)
        info("  Generiere Textauszug...")
        excerpt_prompt = (
            f"Erstelle einen Textauszug (Excerpt) fuer folgende Versicherungs-Seite.\n"
            f"Der Textauszug soll 2-3 Saetze lang sein und den Seiteninhalt zusammenfassen.\n"
            f"Er soll zum Weiterlesen animieren.\n"
            f"WICHTIG: Verwende die Du-Ansprache (nicht 'Sie'). Locker und persoenlich.\n"
            f"VERBOTEN: Niemals 'unabhaengig' oder 'unabhaengiger Versicherungsmakler' verwenden!\n\n"
            f"TITEL: {sparte_ort}\n"
            f"TEXT (Anfang):\n{einleitung_html[:1000]}\n\n"
            f"Antworte NUR mit dem Textauszug (reiner Text, kein HTML)."
        )
        excerpt_response = writer._generate_with_retry(excerpt_prompt)
        excerpt = sanitize_legal(excerpt_response.text.strip().strip('"\''))

        print(f"  SEO-Titel:   {seo_data.get('seo_title', '')} ({len(seo_data.get('seo_title', ''))} Z.)")
        print(f"  Meta-Desc:   {seo_data.get('meta_description', '')} ({len(seo_data.get('meta_description', ''))} Z.)")
        print(f"  Focus KW:    {focus_keyword}")
        print(f"  KW Synonym:  {seo_data.get('keyphrase_synonym', '')}")
        print(f"  Excerpt:     {excerpt[:100]}...")

        if not unattended and not ask_yes_no("SEO-Daten OK?"):
            seo_data['seo_title'] = ask("SEO-Titel", default=seo_data.get('seo_title', ''))
            seo_data['meta_description'] = ask("Meta-Description", default=seo_data.get('meta_description', ''))
            seo_data['focus_keyword'] = ask("Focus Keyword", default=focus_keyword)
            excerpt = ask("Textauszug", default=excerpt)

        state['seo_data'] = seo_data
        state['excerpt'] = excerpt
        state['completed_step'] = 7
        save_checkpoint(sparte_slug, state)
    else:
        info("\nSchritt 7/14: SEO-Daten geladen")

    seo_data = state['seo_data']
    excerpt = state.get('excerpt', '')

    # ── Veroeffentlichen ──
    if state['completed_step'] < 8:
        if unattended:
            status = 'draft'
            info(f"\nUnattended-Modus: Status = draft")
        else:
            status = ask_choice("Status", [
                ('draft', 'Entwurf (Draft) - zum Pruefen im WP-Admin'),
                ('publish', 'Sofort veroeffentlichen'),
            ])
        state['status'] = status

        total = 1 + len(portfolio_items)
        info(f"\nEs werden {total} Inhalte + Kategorie + Menü + Sidebar erstellt.")

        if not unattended and not ask_yes_no(f"Jetzt als '{status}' erstellen?"):
            info("Fortschritt ist gespeichert. Du kannst spaeter fortsetzen.")
            return

    status = state.get('status', 'draft')

    # Ab hier: Veroeffentlichung mit Checkpoint pro Unterschritt
    _publish_spartenseite_with_checkpoint(
        state, wp, seo, alb, uploader
    )


def _publish_spartenseite_with_checkpoint(state, wp, seo, alb, uploader):
    """Fuehrt die Erstellung mit Checkpoint pro Unterschritt durch."""
    header("Erstelle Inhalte...")

    sparte = state['sparte']
    sparte_ort = f"{sparte} {brand.city()}".strip()
    sparte_slug = state['sparte_slug']
    termin_url = state['termin_url']
    rechner_page_id = state.get('rechner_page_id')
    portfolio_kat_slug = state['portfolio_kat_slug']
    einleitung_html = state['einleitung_html']
    haupttext_html = state['haupttext_html']
    portfolio_items = state['portfolio_items']
    page_image_path = state.get('page_image_path')
    portfolio_images = state.get('portfolio_images', {})
    seo_data = state['seo_data']
    excerpt = state.get('excerpt', '')
    status = state.get('status', 'draft')

    # ── 8. Hauptbild hochladen ──
    if state['completed_step'] < 8:
        info("8/14 Lade Hauptbild hoch...")
        bild_url = ''
        bild_attachment_id = ''
        if page_image_path:
            media = uploader.upload_and_set_featured(page_image_path, sparte_ort)
            if media:
                bild_attachment_id = str(media['id'])
                bild_url = media.get('source_url', '')
                success(f"  Bild hochgeladen: {bild_url}")
        else:
            warn("Kein Hauptbild - Startbild wird ohne Hintergrundbild erstellt")

        state['bild_url'] = bild_url
        state['bild_attachment_id'] = bild_attachment_id
        state['completed_step'] = 8
        save_checkpoint(sparte_slug, state)

    bild_url = state.get('bild_url', '')
    bild_attachment_id = state.get('bild_attachment_id', '')

    # ── 9. Portfolio-Kategorie ──
    if state['completed_step'] < 9:
        info("9/14 Portfolio-Kategorie...")
        cat_id = wp.get_or_create_portfolio_category(sparte, slug=portfolio_kat_slug)
        state['cat_id'] = cat_id
        state['completed_step'] = 9
        save_checkpoint(sparte_slug, state)

    cat_id = state.get('cat_id')

    # ── 10. Portfolio-Eintraege ──
    if state['completed_step'] < 10:
        info("10/14 Portfolio-Eintraege erstellen...")
        portfolio_created = state.get('portfolio_created', [])
        already_created_titles = {p.get('_title', '') for p in portfolio_created}

        for item in portfolio_items:
            p_title = item['title']

            # Ueberspringe bereits erstellte (bei Resume)
            if p_title in already_created_titles:
                info(f"  Portfolio '{p_title}' bereits erstellt, ueberspringe...")
                continue

            p_slug = slugify(p_title, lowercase=True)
            p_content_html = item['content']

            # Portfolio-Bild hochladen
            p_media_id = 0
            p_bild_url = ''
            p_bild_attachment_id = ''
            p_img_path = portfolio_images.get(p_title)
            if p_img_path:
                p_media = uploader.upload_and_set_featured(p_img_path, p_title)
                if p_media:
                    p_media_id = p_media['id']
                    p_bild_url = p_media.get('source_url', '')
                    p_bild_attachment_id = str(p_media['id'])

            # ALB-Shortcode
            portfolio_content = alb.build_portfolio_eintrag(
                titel=p_title,
                sparte=sparte,
                sparte_slug=sparte_slug,
                sparte_url=f"/{sparte_slug}/",
                termin_url=termin_url,
                bild_url=p_bild_url or 'https://makler-willmann.de/wp-content/uploads/placeholder.jpg',
                bild_attachment_id=p_bild_attachment_id or '0',
                haupttext_html=p_content_html,
                rechner_page_id=rechner_page_id,
                spartenseite_id=None,
                has_rechner=bool(rechner_page_id),
            )

            result = wp.create_portfolio(
                title=p_title,
                content=portfolio_content,
                slug=p_slug,
                status=status,
                featured_media=p_media_id or None,
                portfolio_categories=[cat_id] if cat_id else None,
                meta={'_aviaLayoutBuilder_active': 'active'},
            )

            if result:
                result['_title'] = p_title
                result['_bild_url'] = p_bild_url
                result['_bild_attachment_id'] = p_bild_attachment_id
                portfolio_created.append(result)
                success(f"  Portfolio: {p_title} (ID {result['id']})")

                # Yoast SEO — Titel-Systematik statt Marken-Suffix
                p_seo_title = erzeuge_seo_titel(
                    writer, sparte, PROFIL_PORTFOLIO, zusatz=p_title,
                    kontext=p_content_html).text

                # Meta-Description per AI generieren
                p_plain_text = strip_html_tags(p_content_html)
                p_seo_data = writer.generate_seo_meta(p_title, p_content_html, 'portfolio') if writer else {}
                p_meta_desc = p_seo_data.get('meta_description', extract_sentences(p_plain_text, 2))

                p_seo = seo.generate_meta(
                    title=p_title,
                    description=p_meta_desc,
                    focus_keyword=p_title.lower(),
                    slug=f"info/{p_slug}",
                    image_url=p_bild_url,
                    content_type='portfolio',
                )
                p_seo['_yoast_wpseo_title'] = p_seo_title
                seo.apply_meta(result['id'], 'portfolio', p_seo)

                # Textauszug (1-3 Saetze)
                p_excerpt = extract_sentences(p_plain_text, 3)
                if p_excerpt:
                    wp.update_portfolio(result['id'], excerpt=p_excerpt)

            # Checkpoint nach jedem Portfolio-Eintrag
            state['portfolio_created'] = portfolio_created
            save_checkpoint(sparte_slug, state)

        state['portfolio_created'] = portfolio_created
        state['completed_step'] = 10
        save_checkpoint(sparte_slug, state)

    portfolio_created = state.get('portfolio_created', [])

    # ── 11. Navigationsmenü ──
    if state['completed_step'] < 11:
        info("11/14 Navigationsmenü erstellen...")
        menu_items = []
        for i, p in enumerate(sorted(portfolio_created, key=lambda x: x.get('_title', '')), 1):
            title_text = p.get('_title', '')
            if not title_text:
                t = p.get('title', {})
                title_text = t.get('rendered', '') if isinstance(t, dict) else str(t)
            link_url = p.get('link', '')
            menu_items.append({
                'title': title_text,
                'url': link_url,
                'position': i,
            })

        menu_result = None
        if menu_items:
            menu_name = f"{sparte} Info"
            menu_result = wp.create_menu(menu_name, menu_items)

        state['menu_result'] = menu_result
        state['completed_step'] = 11
        save_checkpoint(sparte_slug, state)

    menu_result = state.get('menu_result')

    # ── 12. Sidebar + Widget ──
    if state['completed_step'] < 12:
        info("12/14 Sidebar + Widget erstellen...")
        sidebar_name = f"{sparte} Sidebar"
        sidebar_result = wp.create_sidebar(sidebar_name)
        state['sidebar_result'] = sidebar_result

        if sidebar_result and menu_result:
            sidebar_id = sidebar_result.get('sidebar_id', '')
            menu_id = menu_result.get('menu_id', '')
            if sidebar_id and menu_id:
                wp.add_menu_widget(sidebar_id, menu_id, widget_title=f"{sparte} Info")

        state['completed_step'] = 12
        save_checkpoint(sparte_slug, state)

    sidebar_result = state.get('sidebar_result')

    # ── 12b. Sidebar den Portfolio-Eintraegen zuweisen (per Post-Meta) ──
    if state['completed_step'] < 13:
        sidebar_result = state.get('sidebar_result')
        sidebar_id = sidebar_result.get('sidebar_id', '') if sidebar_result else ''
        portfolio_created = state.get('portfolio_created', [])
        if portfolio_created and sidebar_id:
            info(f"12b/14 Sidebar '{sidebar_id}' in {len(portfolio_created)} Portfolio-Einträgen zuweisen...")
            updated = 0
            for p in portfolio_created:
                p_id = p.get('id')
                if not p_id:
                    continue
                result = wp.set_portfolio_sidebar(p_id, sidebar_id)
                if result:
                    updated += 1
            success(f"  {updated} Portfolio-Einträge mit Sidebar verknüpft")

    # ── 13. Spartenseite erstellen (ohne Empfehlungen) ──
    if state['completed_step'] < 13:
        info("13/14 Spartenseite erstellen...")

        page_shortcode = alb.build_spartenseite(
            sparte=sparte,
            sparte_slug=sparte_slug,
            termin_url=termin_url,
            bild_url=bild_url or 'https://makler-willmann.de/wp-content/uploads/placeholder.jpg',
            bild_attachment_id=bild_attachment_id or '0',
            einleitung_html=einleitung_html,
            haupttext_html=haupttext_html,
            portfolio_kategorie_slug=cat_id,
            rechner_page_id=rechner_page_id,
            empfehlungen_urls=None,
        )

        page_result = wp.create_page(
            title=sparte_ort,
            content=page_shortcode,
            slug=sparte_slug,
            status=status,
            featured_media=int(bild_attachment_id) if bild_attachment_id else 0,
            meta={'_aviaLayoutBuilder_active': 'active'},
        )

        if page_result:
            spartenseite_id = page_result['id']

            # Yoast SEO mit Keyphrase-Synonym
            keyphrase_syn = seo_data.get('keyphrase_synonym', sparte_ort)
            meta = seo.generate_meta(
                title=sparte_ort,
                description=seo_data.get('meta_description', ''),
                focus_keyword=seo_data.get('focus_keyword', ''),
                slug=sparte_slug,
                image_url=bild_url,
                keyphrase_synonyms=[keyphrase_syn],
            )
            meta['_yoast_wpseo_title'] = seo_data.get('seo_title', '')
            seo.apply_meta(spartenseite_id, 'page', meta)

            # Textauszug setzen
            if excerpt:
                wp.update_page(spartenseite_id, excerpt=excerpt)

            success(f"  Spartenseite: {page_result.get('link', '')} (ID {spartenseite_id})")

            # Portfolio-Eintraege updaten: spartenseite_id in Buttons
            if portfolio_created:
                info("  Aktualisiere Portfolio-Eintraege mit Spartenseite-ID...")
                for p in portfolio_created:
                    p_id = p['id']
                    p_title = p.get('_title', '')
                    p_content_html = next((item['content'] for item in portfolio_items if item['title'] == p_title), '')
                    p_bild_url_val = p.get('_bild_url', '')
                    p_bild_att_val = p.get('_bild_attachment_id', '0')

                    updated_content = alb.build_portfolio_eintrag(
                        titel=p_title,
                        sparte=sparte,
                        sparte_slug=sparte_slug,
                        sparte_url=f"/{sparte_slug}/",
                        termin_url=termin_url,
                        bild_url=p_bild_url_val or 'https://makler-willmann.de/wp-content/uploads/placeholder.jpg',
                        bild_attachment_id=p_bild_att_val,
                        haupttext_html=p_content_html,
                        rechner_page_id=rechner_page_id,
                        spartenseite_id=str(spartenseite_id),
                        has_rechner=bool(rechner_page_id),
                    )
                    wp.update_portfolio(p_id, content=updated_content)

            state['page_result'] = {
                'id': page_result['id'],
                'link': page_result.get('link', ''),
            }

        state['completed_step'] = 13
        save_checkpoint(sparte_slug, state)

    page_result = state.get('page_result')

    # ── 14. Empfehlungen laden + Seite aktualisieren ──
    if state['completed_step'] < 14:
        info("14/14 Empfehlungen laden und einfuegen...")
        empfehlungen_urls = _fetch_empfehlungen(wp, exclude_slug=sparte_slug)

        if empfehlungen_urls and page_result:
            spartenseite_id = page_result['id']
            # Seite mit Empfehlungen neu bauen
            page_shortcode = alb.build_spartenseite(
                sparte=sparte,
                sparte_slug=sparte_slug,
                termin_url=termin_url,
                bild_url=bild_url or 'https://makler-willmann.de/wp-content/uploads/placeholder.jpg',
                bild_attachment_id=bild_attachment_id or '0',
                einleitung_html=einleitung_html,
                haupttext_html=haupttext_html,
                portfolio_kategorie_slug=cat_id,
                rechner_page_id=rechner_page_id,
                empfehlungen_urls=empfehlungen_urls,
            )
            wp.update_page(spartenseite_id, content=page_shortcode)
            success(f"  Empfehlungen eingefuegt ({len(empfehlungen_urls)} URLs)")
        else:
            info("  Keine passenden Empfehlungen gefunden oder Seite nicht erstellt.")

        state['empfehlungen_urls'] = empfehlungen_urls
        state['completed_step'] = 14
        save_checkpoint(sparte_slug, state)

    page_result = state.get('page_result')

    # ── Ergebnis ──
    header("Ergebnis")

    if page_result:
        success(f"Spartenseite: {page_result.get('link', '')} (ID {page_result.get('id', '?')})")

    if state.get('cat_id'):
        success(f"Portfolio-Kategorie: {sparte} (ID {state['cat_id']})")

    for p in portfolio_created:
        success(f"Portfolio: {p.get('_title', '?')} -> {p.get('link', '')}")

    if menu_result:
        success(f"Navigationsmenü: {sparte} Info (ID {menu_result.get('menu_id', '?')})")

    if sidebar_result:
        success(f"Sidebar: {sparte} Sidebar")

    info(f"\nInsgesamt {1 + len(portfolio_created)} Inhalte erstellt.")

    # Checkpoint loeschen (alles erfolgreich)
    delete_checkpoint(sparte_slug)


def _portfolio_from_text(writer, sparte, pdf_text, unattended=False):
    """Extrahiert Portfolio-Eintraege aus bereits gelesenem PDF-Text."""
    split_prompt = f"""Analysiere folgenden Text zum Thema "{sparte}".
Identifiziere alle einzelnen Fachbegriffe/Leistungspunkte, die als separate Info-Eintraege angelegt werden koennten.

TEXT:
{pdf_text[:10000]}

Antworte als JSON-Array. Pro Eintrag:
{{"title": "Begriffsname", "source_text": "Relevanter Textauszug"}}

NUR das JSON-Array, keine Erklaerung."""

    response = writer._generate_with_retry(split_prompt)
    raw = strip_code_fences(response.text.strip())

    try:
        entries = json.loads(raw)
    except json.JSONDecodeError:
        error("Konnte Text nicht in Eintraege aufteilen.")
        return []

    info(f"\n{len(entries)} moegliche Portfolio-Eintraege gefunden:")
    for i, entry in enumerate(entries, 1):
        print(f"    {i}. {entry['title']}")
        src = entry.get('source_text', '')
        if src and not unattended:
            preview = src[:200].replace('\n', ' ')
            if len(src) > 200:
                preview += '...'
            print(f"       Quelle: {preview}")

    if not unattended and not ask_yes_no("\nErkannte Eintraege korrekt? Weiter mit Textgenerierung?", default=True):
        info("Abgebrochen. Bitte PDF pruefen und erneut starten.")
        return []

    portfolio_items = []

    if unattended:
        selected = entries
        info("Unattended: Alle Eintraege werden uebernommen.")
    elif ask_yes_no("Alle Eintraege uebernehmen?"):
        selected = entries
    else:
        selected = [e for e in entries if ask_yes_no(f"  '{e['title']}' erstellen?")]

    for entry in selected:
        info(f"\n  Generiere Text fuer: {entry['title']}")
        content = writer.rewrite_from_pdf(
            entry.get('source_text', ''), entry['title'], 'portfolio'
        )
        if unattended:
            info(f"  Text automatisch uebernommen ({len(content)} Zeichen).")
            portfolio_items.append({'title': entry['title'], 'content': content})
        else:
            show_text(content, f"Portfolio: {entry['title']}")
            if ask_yes_no("  Text OK?"):
                portfolio_items.append({'title': entry['title'], 'content': content})
            else:
                content = review_text(content, writer)
                portfolio_items.append({'title': entry['title'], 'content': content})

    return portfolio_items


def _portfolio_manually(writer):
    """Erstellt Portfolio-Eintraege durch manuelle Eingabe."""
    items = []
    info("Gib die Portfolio-Eintraege ein (leerer Titel = fertig):")
    while True:
        p_title = ask("\n  Portfolio-Titel (leer = fertig)")
        if not p_title:
            break
        p_points = ask_multiline(f"  Stichpunkte fuer '{p_title}'")
        info(f"  Generiere Text fuer: {p_title}")
        p_content = writer.generate_from_topic(
            topic=p_title, bullet_points=p_points, content_type='portfolio',
        )
        p_content = review_text(p_content, writer)
        items.append({'title': p_title, 'content': p_content})
    return items


def _fetch_empfehlungen(wp, exclude_slug=''):
    """Holt automatisch 3 passende Seiten-URLs fuer 'Das koennte dich interessieren'.

    Nutzt Pagination (per_page=30), da der Server bei grossen Abfragen
    (per_page=100 bei 140+ Seiten) HTTP 500 zurueckgibt.
    """
    import random
    info("  Lade bestehende Seiten fuer Empfehlungen...")

    candidates = []
    page_num = 1

    while True:
        pages = wp.get_pages(per_page=30, status='publish', page=page_num)
        if not pages:
            break

        for page in pages:
            slug = page.get('slug', '')
            link = page.get('link', '')

            if slug == exclude_slug:
                continue

            if 'mannheim' in slug or 'versicherung' in slug.lower() or 'makler' in slug:
                candidates.append(link)

        # Weniger als per_page = letzte Seite
        if len(pages) < 30:
            break
        page_num += 1

    random.shuffle(candidates)
    selected = candidates[:3]

    if selected:
        info(f"  {len(selected)} Empfehlungen gefunden:")
        for url in selected:
            print(f"    - {url}")
    else:
        warn("  Keine passenden Seiten fuer Empfehlungen gefunden.")

    return selected


# =====================================================================
# WORKFLOW 2: Einzelseite (ohne Portfolio)
# =====================================================================

def workflow_einzelseite(wp, seo, alb, writer, uploader, img_gen):
    """Erstellt eine einzelne Seite ohne Portfolio-Eintraege."""
    header("Workflow 2: Einzelseite (ohne Portfolio)")

    title = ask("Seitentitel")
    if not title:
        error("Titel ist erforderlich!")
        return

    slug = ask("URL-Slug", default=slugify(title, lowercase=True))

    # Inhalt
    info("\nInhalt der Seite:")
    content_source = ask_choice("Woher kommt der Inhalt?", [
        ('stichpunkte', 'Thema + Stichpunkte'),
        ('text', 'Fertiger Text'),
    ])

    page_content = get_content(content_source, title, writer, 'page')
    if not page_content:
        return

    page_content = review_text(page_content, writer)

    # Bild
    info("\nBild fuer die Seite:")
    page_image_path = get_image(title, page_content, writer, img_gen, slug)

    # SEO
    info("\nSEO-Daten:")
    seo_data = writer.generate_seo_meta(title, page_content, 'page')
    print(f"  SEO-Titel:  {seo_data.get('seo_title', '')} ({len(seo_data.get('seo_title', ''))} Z.)")
    print(f"  Meta-Desc:  {seo_data.get('meta_description', '')} ({len(seo_data.get('meta_description', ''))} Z.)")
    print(f"  Focus KW:   {seo_data.get('focus_keyword', '')}")

    if not ask_yes_no("SEO-Daten OK?"):
        seo_data['seo_title'] = ask("SEO-Titel", default=seo_data.get('seo_title', ''))
        seo_data['meta_description'] = ask("Meta-Description", default=seo_data.get('meta_description', ''))
        seo_data['focus_keyword'] = ask("Focus Keyword", default=seo_data.get('focus_keyword', ''))

    # Status
    status = ask_choice("Status", [
        ('draft', 'Entwurf'), ('publish', 'Veroeffentlichen'),
    ])

    if not ask_yes_no(f"Seite als '{status}' erstellen?"):
        save_draft({
            'title': title, 'slug': slug, 'content': page_content, 'seo': seo_data,
        }, f"{slug}-entwurf.json")
        return

    # Erstellen
    featured_media_id = 0
    image_url = ''
    if page_image_path:
        media = uploader.upload_and_set_featured(page_image_path, title)
        if media:
            featured_media_id = media['id']
            image_url = media.get('source_url', '')

    # Einfacher ALB-Textblock (kein volles Sparten-Geruest)
    content_shortcode = alb._wrap_textblock(page_content)

    result = wp.create_page(
        title=title, content=content_shortcode, slug=slug,
        status=status, featured_media=featured_media_id,
    )

    if result:
        meta = seo.generate_meta(
            title=title, description=seo_data.get('meta_description', ''),
            focus_keyword=seo_data.get('focus_keyword', ''),
            slug=slug, image_url=image_url,
        )
        if seo_data.get('seo_title'):
            meta['_yoast_wpseo_title'] = seo_data['seo_title']
        seo.apply_meta(result['id'], 'page', meta)
        success(f"Seite erstellt: {result.get('link', '')}")


# =====================================================================
# WORKFLOW 3: Blog-Beitrag
# =====================================================================

def workflow_blogbeitrag(wp, seo, alb, writer, uploader, img_gen):
    """Erstellt einen Blog-Beitrag."""
    header("Workflow 3: Blog-Beitrag")

    title = ask("Beitragstitel")
    if not title:
        error("Titel ist erforderlich!")
        return

    slug = ask("URL-Slug", default=slugify(title, lowercase=True))

    categories = ask("Kategorien (kommasepariert)", default='')
    tags = ask("Tags (kommasepariert)", default='')

    # Inhalt
    info("\nInhalt des Beitrags:")
    content_source = ask_choice("Woher kommt der Inhalt?", [
        ('stichpunkte', 'Thema + Stichpunkte'),
        ('text', 'Fertiger Text'),
    ])

    post_content = get_content(content_source, title, writer, 'post')
    if not post_content:
        return

    post_content = review_text(post_content, writer)

    # Bild
    info("\nBild fuer den Beitrag:")
    post_image_path = get_image(title, post_content, writer, img_gen, slug)

    # SEO
    info("\nSEO-Daten:")
    seo_data = writer.generate_seo_meta(title, post_content, 'post')
    print(f"  SEO-Titel:  {seo_data.get('seo_title', '')} ({len(seo_data.get('seo_title', ''))} Z.)")
    print(f"  Meta-Desc:  {seo_data.get('meta_description', '')} ({len(seo_data.get('meta_description', ''))} Z.)")
    print(f"  Focus KW:   {seo_data.get('focus_keyword', '')}")

    if not ask_yes_no("SEO-Daten OK?"):
        seo_data['seo_title'] = ask("SEO-Titel", default=seo_data.get('seo_title', ''))
        seo_data['meta_description'] = ask("Meta-Description", default=seo_data.get('meta_description', ''))
        seo_data['focus_keyword'] = ask("Focus Keyword", default=seo_data.get('focus_keyword', ''))

    status = ask_choice("Status", [
        ('draft', 'Entwurf'), ('publish', 'Veroeffentlichen'),
    ])

    if not ask_yes_no(f"Beitrag als '{status}' erstellen?"):
        save_draft({
            'title': title, 'slug': slug, 'content': post_content, 'seo': seo_data,
        }, f"{slug}-entwurf.json")
        return

    # Kategorien + Tags
    cat_ids = []
    if categories:
        for c in categories.split(','):
            c = c.strip()
            if c:
                cid = wp.get_or_create_category(c)
                if cid:
                    cat_ids.append(cid)

    tag_ids = []
    if tags:
        for t in tags.split(','):
            t = t.strip()
            if t:
                tid = wp.get_or_create_tag(t)
                if tid:
                    tag_ids.append(tid)

    # Erstellen
    featured_media_id = 0
    image_url = ''
    if post_image_path:
        media = uploader.upload_and_set_featured(post_image_path, title, post_type='post')
        if media:
            featured_media_id = media['id']
            image_url = media.get('source_url', '')

    post_excerpt = post_content[:155].rstrip() + '...'

    # ALB-Content mit CTA-Button bauen
    cta_label = generate_cta_label(writer, title) if writer else 'Jetzt Termin vereinbaren'
    info(f"  CTA-Button: {cta_label}")
    alb_content = alb.build_blogbeitrag(
        post_content,
        bild_url=image_url,
        bild_attachment_id=str(featured_media_id) if featured_media_id else '',
        bild_alt=title,
        cta_label=cta_label,
    )

    result = wp.create_post(
        title=title, content=alb_content, slug=slug,
        status=status, categories=cat_ids or None,
        tags=tag_ids or None, featured_media=featured_media_id,
        excerpt=post_excerpt,
        meta={'_aviaLayoutBuilder_active': 'active'},
    )

    if result:
        meta = seo.generate_meta(
            title=title, description=seo_data.get('meta_description', ''),
            focus_keyword=seo_data.get('focus_keyword', ''),
            slug=slug, image_url=image_url, content_type='post',
        )
        if seo_data.get('seo_title'):
            meta['_yoast_wpseo_title'] = seo_data['seo_title']
        seo.apply_meta(result['id'], 'post', meta)
        success(f"Beitrag erstellt: {result.get('link', '')}")


# =====================================================================
# WORKFLOW 4: Beitraege aus Vorlagen (Newsletter-PDF oder Textdateien)
# =====================================================================

def _find_text_files(directory):
    """Findet alle .txt, .rtf und .rtfd Dateien in einem Ordner."""
    if not directory or not os.path.isdir(directory):
        return []
    files = []
    for ext in ('*.txt', '*.TXT', '*.rtf', '*.RTF', '*.rtfd', '*.RTFD'):
        files.extend(glob.glob(os.path.join(directory, ext)))
    return sorted(files)


def _read_rtf_file(path):
    """Liest eine RTF/RTFD-Datei und gibt den reinen Text zurueck.

    Nutzt macOS textutil fuer die Konvertierung.
    """
    import subprocess
    try:
        result = subprocess.run(
            ['textutil', '-convert', 'txt', '-stdout', path],
            capture_output=True, text=True, timeout=10
        )
        if result.returncode == 0:
            return result.stdout.strip()
    except (subprocess.TimeoutExpired, FileNotFoundError):
        pass
    return ''


def _load_articles_from_textfiles(text_files):
    """Liest Text/RTF/RTFD-Dateien ein und gibt sie als Artikel-Liste zurueck.

    Pro Datei: Erste Zeile = Titel, Rest = Text.
    """
    articles = []
    for path in text_files:
        lower = path.lower()
        if lower.endswith('.rtf') or lower.endswith('.rtfd'):
            content = _read_rtf_file(path)
        else:
            with open(path, 'r', encoding='utf-8') as f:
                content = f.read().strip()
        if not content:
            continue
        lines = content.split('\n', 1)
        title = lines[0].strip().strip('#').strip()
        text = lines[1].strip() if len(lines) > 1 else ''
        if title and text:
            articles.append({
                'title': title,
                'summary': text[:150] + '...' if len(text) > 150 else text,
                'text': text,
                '_source_file': os.path.basename(path),
            })
    return articles


def workflow_newsletter(wp, seo, alb, writer, uploader, img_gen, gdrive=None):
    """Erstellt Blog-Beitraege aus Newsletter-PDFs oder Textvorlagen.

    Unterstuetzt Checkpoint/Resume: Bei Abbruch kann an der letzten
    Stelle fortgesetzt werden. Bereits erstellte Artikel werden uebersprungen.

    Quellen:
     A) Newsletter-PDF (VEMA Panorama) -> Gemini splittet in Artikel
     B) Textdateien in assets/beitraege/ -> jede Datei = ein Artikel

    Pro Artikel:
     Text umschreiben, Bild, Excerpt, Kategorie, Tags, SEO, ALB, Post erstellen
    """
    header("Workflow 4: Beitraege aus Vorlagen")

    if not writer:
        error("Dieser Workflow benoetigt Gemini AI, aber die Initialisierung ist fehlgeschlagen.")
        error("Pruefe den GEMINI_API_KEY in config.env und versuche es erneut.")
        return

    checkpoint_slug = 'beitraege-import'

    # --- Checkpoint pruefen ---
    checkpoint = load_checkpoint(checkpoint_slug)
    if checkpoint and checkpoint.get('completed_step', 0) > 0:
        step = checkpoint['completed_step']
        info(f"\nGespeicherter Fortschritt gefunden! (Schritt {step})")
        created = checkpoint.get('already_created_titles', [])
        if created:
            info(f"Bereits erstellte Artikel: {', '.join(created)}")
        if ask_yes_no("Fortsetzen wo abgebrochen?", default=True):
            state = checkpoint
        else:
            state = {'completed_step': 0}
    else:
        state = {'completed_step': 0}

    # ── Schritt 1: Quelle waehlen + einlesen ──
    if state['completed_step'] < 1:
        info("\nSchritt 1: Vorlagen einlesen")

        source = ask_choice("Woher kommen die Texte?", [
            ('newsletter', 'Newsletter-PDF (VEMA Panorama) aus assets/newsletter/'),
            ('textdateien', 'Textdateien (.txt / .rtf / .rtfd) aus assets/beitraege/'),
        ])

        state['source'] = source

        if source == 'newsletter':
            newsletter_dir = os.path.join(ASSETS_DIR, 'newsletter')
            os.makedirs(newsletter_dir, exist_ok=True)

            pdfs = find_pdfs_in_dir(newsletter_dir)
            if not pdfs:
                info(f"\nLeg die Newsletter-PDF jetzt in diesen Ordner:")
                info(f"  {newsletter_dir}")
                input("\n  Druecke Enter wenn die Datei drin liegt...")
                pdfs = find_pdfs_in_dir(newsletter_dir)

            if not pdfs:
                error(f"Keine PDF-Datei in {newsletter_dir} gefunden!")
                return

            if len(pdfs) == 1:
                pdf_path = pdfs[0]
                info(f"  Gefunden: {os.path.basename(pdf_path)}")
            else:
                info(f"\n{len(pdfs)} PDFs gefunden:")
                choices = [(str(i), os.path.basename(p)) for i, p in enumerate(pdfs, 1)]
                picked = ask_choice("Welche PDF?", choices)
                pdf_path = pdfs[int(picked) - 1]

            info(f"Lese PDF: {os.path.basename(pdf_path)}")
            reader = PDFReader()
            pdf_text = reader.read_pdf(pdf_path)

            if not pdf_text or len(pdf_text) < 100:
                error("PDF konnte nicht gelesen werden oder ist zu kurz.")
                return

            info(f"  {len(pdf_text)} Zeichen aus PDF extrahiert")
            state['pdf_text'] = pdf_text[:15000]

            # Newsletter-Typ erkennen (Gewerbe vs. Privat)
            if re.search(r'G\s*E\s*W\s*E\s*R\s*B\s*E\s*K\s*U\s*N\s*D\s*E\s*N', pdf_text):
                state['newsletter_type'] = 'gewerbe'
                info("  Erkannt: Gewerbe-Newsletter")
            else:
                state['newsletter_type'] = 'privat'
                info("  Erkannt: Privat-Newsletter")

        else:  # textdateien
            beitraege_dir = os.path.join(ASSETS_DIR, 'beitraege')
            os.makedirs(beitraege_dir, exist_ok=True)

            txt_files = _find_text_files(beitraege_dir)
            if not txt_files:
                info(f"\nLeg die Textdateien jetzt in diesen Ordner:")
                info(f"  {beitraege_dir}")
                info(f"\n  Formate: .txt, .rtf, .rtfd")
                info(f"  Pro Datei: Erste Zeile = Titel, Rest = Text")
                input("\n  Druecke Enter wenn die Dateien drin liegen...")
                txt_files = _find_text_files(beitraege_dir)

            if not txt_files:
                error(f"Keine Textdateien (.txt/.rtf/.rtfd) in {beitraege_dir} gefunden!")
                return

            info(f"  {len(txt_files)} Textdatei(en) gefunden:")
            for f in txt_files:
                print(f"    - {os.path.basename(f)}")

            articles = _load_articles_from_textfiles(txt_files)
            if not articles:
                error("Keine verwertbaren Texte gefunden (Datei braucht Titel + Text).")
                return

            state['articles'] = articles

        state['completed_step'] = 1
        save_checkpoint(checkpoint_slug, state)
    else:
        info(f"\nSchritt 1: Vorlagen geladen")

    # ── Schritt 2: Artikel splitten (nur bei Newsletter-PDF) ──
    if state['completed_step'] < 2:
        if state.get('source') == 'newsletter':
            info("\nSchritt 2: Artikel identifizieren")
            pdf_text = state['pdf_text']

            split_prompt = (
                f"Analysiere den folgenden Text aus einem VEMA Panorama Newsletter-PDF.\n"
                f"Der Newsletter enthaelt typischerweise 3 Fachartikel zu Versicherungsthemen.\n\n"
                f"AUFGABE:\n"
                f"1. Identifiziere jeden einzelnen Artikel\n"
                f"2. Pro Artikel: Titel, kurze Zusammenfassung, vollstaendiger Originaltext\n\n"
                f"WICHTIG fuer die Titel:\n"
                f"- Schreibe Titel in normaler Gross-/Kleinschreibung (KEINE Versalien/Grossbuchstaben)\n"
                f"- Beispiel: 'Cyberversicherung fuer Unternehmen' statt 'CYBERVERSICHERUNG FUER UNTERNEHMEN'\n\n"
                f"IGNORIERE: Inhaltsverzeichnisse, Impressum, Werbung, redaktionelle Hinweise, "
                f"Anmerkungen des Herausgebers.\n\n"
                f"TEXT:\n{pdf_text}\n\n"
                f"Antworte als JSON-Array:\n"
                f'[{{"title": "...", "summary": "...", "text": "..."}}]\n\n'
                f"NUR das JSON-Array, keine Erklaerung."
            )

            info("  Analysiere Newsletter mit Gemini...")
            response = writer._generate_with_retry(split_prompt)
            raw = strip_code_fences(response.text.strip())

            try:
                articles = json.loads(raw)
            except json.JSONDecodeError:
                error("Konnte Newsletter nicht in Artikel aufteilen.")
                error("Gemini-Antwort:")
                print(raw[:500])
                return

            if not articles:
                error("Keine Artikel im Newsletter gefunden.")
                return

            # Titel normalisieren (falls Gemini trotzdem Versalien liefert)
            for art in articles:
                t = art.get('title', '')
                if t == t.upper() and len(t) > 3:
                    art['title'] = t.title()

            state['articles'] = articles
        else:
            info("\nSchritt 2: Textdateien bereits eingelesen")

        articles = state['articles']
        info(f"\n{len(articles)} Artikel gefunden:")
        for i, art in enumerate(articles, 1):
            src = f" ({art['_source_file']})" if art.get('_source_file') else ''
            print(f"    {i}. {art['title']}{src}")
            if art.get('summary'):
                print(f"       {art['summary'][:100]}...")

        info("\n  Speichere extrahierte Texte auf GDrive...")
        save_newsletter_texts(articles, state.get('newsletter_type', 'sonstige'))

        state['completed_step'] = 2
        save_checkpoint(checkpoint_slug, state)
    else:
        info(f"\nSchritt 2: {len(state['articles'])} Artikel geladen")

    articles = state['articles']

    # ── Schritt 3: Artikel auswaehlen ──
    if state['completed_step'] < 3:
        info("\nSchritt 3: Artikel auswaehlen")

        if ask_yes_no("Alle Artikel verarbeiten?", default=True):
            selected_articles = articles
        else:
            selected_articles = []
            for art in articles:
                if ask_yes_no(f"  '{art['title']}' verarbeiten?", default=True):
                    selected_articles.append(art)

        if not selected_articles:
            error("Keine Artikel ausgewaehlt!")
            return

        state['selected_articles'] = selected_articles
        state['completed_step'] = 3
        save_checkpoint(checkpoint_slug, state)
    else:
        info(f"\nSchritt 3: {len(state['selected_articles'])} Artikel ausgewaehlt")

    selected_articles = state['selected_articles']

    # ── Schritt 4: Status waehlen ──
    if state['completed_step'] < 4:
        info("\nSchritt 4: Veroeffentlichungsstatus")

        status = ask_choice("Status fuer alle Beitraege", [
            ('draft', 'Entwurf (Draft) - zum Pruefen im WP-Admin'),
            ('publish', 'Sofort veroeffentlichen'),
        ])

        state['status'] = status
        state['completed_step'] = 4
        state['already_created_titles'] = state.get('already_created_titles', [])
        state['created_posts'] = state.get('created_posts', [])
        save_checkpoint(checkpoint_slug, state)
    else:
        info(f"\nSchritt 4: Status = {state['status']}")

    status = state['status']
    already_created_titles = set(state.get('already_created_titles', []))

    # ── Unattended-Modus ──
    unattended = state.get('unattended', False)
    if 'unattended' not in state:
        unattended = ask_yes_no(
            "Automatisch durchlaufen (alle AI-Vorschlaege uebernehmen)?", default=False
        )
        state['unattended'] = unattended
        save_checkpoint(checkpoint_slug, state)

    if unattended:
        info("Unattended-Modus: Alle Vorschlaege werden automatisch uebernommen.")

    if not unattended:
        if not ask_yes_no(f"\n{len(selected_articles)} Artikel als '{status}' erstellen?"):
            info("Fortschritt ist gespeichert. Du kannst spaeter fortsetzen.")
            return

    # ── Pro Artikel: Schritte 5-14 ──
    for art_idx, article in enumerate(selected_articles):
        art_title = article['title']
        art_text = article.get('text', '')

        # Bereits erstellte uebersprungen
        if art_title in already_created_titles:
            info(f"\n  Artikel '{art_title}' bereits erstellt, ueberspringe...")
            continue

        header(f"Artikel {art_idx + 1}/{len(selected_articles)}: {art_title}")

        # 5. Text umschreiben
        info("5. Text umschreiben...")
        rewritten = writer.rewrite_from_pdf(art_text, art_title, 'post')

        # 6. Text pruefen
        if unattended:
            info("6. Text automatisch uebernommen.")
            show_text(rewritten)
        else:
            info("6. Text pruefen...")
            rewritten = review_text(rewritten, writer)

        # 7. Bild-Prompt generieren + Bild generieren
        info("7. Bild generieren...")
        suggested_prompt = build_newsletter_image_prompt(art_title, art_text, writer)
        if unattended:
            image_prompt = suggested_prompt
            info(f"  Bild-Prompt: {image_prompt}")
        else:
            info(f"  Vorgeschlagener Prompt: {suggested_prompt}")
            image_prompt = ask("  Bild-Prompt (Enter fuer Vorschlag)", default=suggested_prompt)

        art_slug = slugify(art_title, lowercase=True)
        out_dir = os.path.join(OUTPUT_DIR, 'newsletter')
        os.makedirs(out_dir, exist_ok=True)
        image_path, _ = img_gen.generate_image(
            title=art_title, custom_prompt=image_prompt, output_dir=out_dir
        )

        # 7b. Bild pruefen
        if image_path and not unattended:
            image_path, image_prompt = review_image(
                image_path, img_gen, art_title, out_dir, image_prompt
            )

        # 8. Bild hochladen
        info("8. Bild hochladen...")
        featured_media_id = 0
        image_url = ''
        if image_path:
            media = uploader.upload_and_set_featured(image_path, art_title, post_type='post')
            if media:
                featured_media_id = media['id']
                image_url = media.get('source_url', '')
                success(f"  Bild hochgeladen: {image_url}")
        else:
            warn("  Kein Bild generiert.")

        # 9. Excerpt generieren
        info("9. Excerpt generieren...")
        excerpt = generate_newsletter_excerpt(writer, art_title, rewritten)
        info(f"  Excerpt: {excerpt[:100]}...")

        # 10. Kategorie vorschlagen
        info("10. Kategorie festlegen...")
        suggested_cat = suggest_category(writer, art_title, rewritten)
        if unattended:
            category_name = suggested_cat
            info(f"  Kategorie: {category_name}")
        else:
            info(f"  Vorgeschlagene Kategorie: {suggested_cat}")
            category_name = ask("  Kategorie (Enter fuer Vorschlag)", default=suggested_cat)
        cat_id = wp.get_or_create_category(category_name)

        # 11. Tags generieren
        info("11. Tags generieren...")
        suggested_tags = generate_tags(writer, art_title, rewritten)
        if unattended:
            tag_names = suggested_tags
            info(f"  Tags: {', '.join(tag_names)}")
        else:
            info(f"  Vorgeschlagene Tags: {', '.join(suggested_tags)}")
            tags_input = ask("  Tags (kommasepariert, Enter fuer Vorschlag)",
                             default=', '.join(suggested_tags))
            tag_names = [t.strip() for t in tags_input.split(',') if t.strip()]
        tag_ids = []
        for tag_name in tag_names:
            tid = wp.get_or_create_tag(tag_name)
            if tid:
                tag_ids.append(tid)

        # 12. SEO-Daten generieren
        info("12. SEO-Daten generieren...")
        seo_title = erzeuge_seo_titel(writer, art_title, PROFIL_ARTIKEL,
                                      kontext=rewritten, seitentitel=art_title).text

        seo_data = writer.generate_seo_meta(art_title, rewritten, 'post')
        seo_data['seo_title'] = seo_title
        seo_data['focus_keyword'] = seo_data.get('focus_keyword', art_title.lower()[:30])

        print(f"  SEO-Titel:   {seo_data.get('seo_title', '')} ({len(seo_data.get('seo_title', ''))} Z.)")
        print(f"  Meta-Desc:   {seo_data.get('meta_description', '')} ({len(seo_data.get('meta_description', ''))} Z.)")
        print(f"  Focus KW:    {seo_data.get('focus_keyword', '')}")

        if not unattended and not ask_yes_no("  SEO-Daten OK?"):
            seo_data['seo_title'] = ask("  SEO-Titel", default=seo_data.get('seo_title', ''))
            seo_data['meta_description'] = ask("  Meta-Desc", default=seo_data.get('meta_description', ''))
            seo_data['focus_keyword'] = ask("  Focus KW", default=seo_data.get('focus_keyword', ''))

        # 13. ALB-Content bauen (mit CTA-Button)
        info("13. ALB-Content bauen...")
        cta_label = generate_cta_label(writer, art_title)
        info(f"  CTA-Button: {cta_label}")
        post_content = alb.build_blogbeitrag(
            rewritten,
            bild_url=image_url,
            bild_attachment_id=str(featured_media_id) if featured_media_id else '',
            bild_alt=art_title,
            cta_label=cta_label,
        )

        # 14. Post erstellen + Yoast SEO
        info("14. Beitrag erstellen...")
        result = wp.create_post(
            title=art_title,
            content=post_content,
            slug=art_slug,
            status=status,
            categories=[cat_id] if cat_id else None,
            tags=tag_ids or None,
            featured_media=featured_media_id or None,
            excerpt=excerpt,
            meta={'_aviaLayoutBuilder_active': 'active'},
        )

        if result:
            post_id = result['id']

            # Yoast SEO setzen
            meta = seo.generate_meta(
                title=art_title,
                description=seo_data.get('meta_description', ''),
                focus_keyword=seo_data.get('focus_keyword', ''),
                slug=art_slug,
                image_url=image_url,
                content_type='post',
            )
            meta['_yoast_wpseo_title'] = seo_data.get('seo_title', '')
            seo.apply_meta(post_id, 'post', meta)

            success(f"  Beitrag erstellt: {result.get('link', '')} (ID {post_id})")

            # 15. Google Drive Export (Textauszug + LinkedIn-Bild)
            if gdrive:
                nl_type = state.get('newsletter_type', 'privat')
                folder_id = gdrive.get_folder_id(nl_type)
                txt_filename = f"{art_slug}.txt"

                info("15. Google Drive Export...")
                gdrive.upload_text(art_text, folder_id, txt_filename)

                if nl_type == 'gewerbe' and img_gen:
                    info("  LinkedIn-Bild generieren (1080x1080)...")
                    li_path, _ = img_gen.generate_linkedin_image(
                        title=art_title,
                        custom_prompt=image_prompt,
                        output_dir=out_dir,
                    )
                    if li_path:
                        li_filename = f"{art_slug}-linkedin.jpg"
                        gdrive.upload_file(li_path, folder_id, li_filename)
                        copy_linkedin_image_to_newsletter_texts(li_path, art_slug, nl_type)

            # Checkpoint: Artikel als erledigt markieren
            state.setdefault('created_posts', []).append({
                'id': post_id,
                'title': art_title,
                'link': result.get('link', ''),
            })
            state.setdefault('already_created_titles', []).append(art_title)
            already_created_titles.add(art_title)
            save_checkpoint(checkpoint_slug, state)
        else:
            error(f"  Beitrag konnte nicht erstellt werden: {art_title}")
            info("  Fortschritt gespeichert. Du kannst spaeter fortsetzen.")
            return

    # ── Ergebnis ──
    header("Ergebnis")
    created_posts = state.get('created_posts', [])
    for p in created_posts:
        success(f"Beitrag: {p['title']} -> {p.get('link', '')} (ID {p['id']})")

    info(f"\nInsgesamt {len(created_posts)} Beitraege erstellt.")

    # Checkpoint loeschen (alles erfolgreich)
    delete_checkpoint(checkpoint_slug)


# =====================================================================
# HAUPTPROGRAMM
# =====================================================================

def main():
    header("makler-willmann.de Content-Tool")
    info("Willkommen! Was moechtest du erstellen?\n")

    workflow = ask_choice("Waehle einen Workflow", [
        ('1', 'Spartenseite + Portfolio-Eintraege (z.B. Hausratversicherung + Fachbegriffe)'),
        ('2', 'Einzelseite ohne Portfolio (z.B. Terminbuchung, Landingpage)'),
        ('3', 'Blog-Beitrag (z.B. News, Tipp-Artikel)'),
        ('4', 'Beitraege aus Vorlagen (Newsletter-PDF oder Textdateien)'),
    ])

    # Clients initialisieren
    info("\nInitialisiere...")

    wp = WPClient(CONFIG_PATH)
    if not wp.test_connection():
        error("WordPress-Verbindung fehlgeschlagen! Pruefe config.env")
        return

    seo_client = YoastSEO(wp)
    uploader = MediaUploader(wp)

    # ALB-Vorlagen laden
    try:
        alb = ALBTemplates()
        info(f"ALB-Vorlagen geladen: {len(alb.list_titles())} Vorlagen")
    except Exception as e:
        error(f"ALB-Vorlagen konnten nicht geladen werden: {e}")
        error("Stelle sicher, dass templates/alb/all_templates.json existiert.")
        return

    writer = None
    img_gen = None

    if GEMINI_AVAILABLE:
        try:
            writer = ContentWriter(CONFIG_PATH)
            info("Gemini AI: OK (Content-Generierung aktiv)")
        except Exception as e:
            error(f"Gemini nicht verfuegbar: {e}")
            error("Text muss manuell eingegeben werden.")

        try:
            img_gen = ImageGenerator(CONFIG_PATH)
            info(f"Gemini Bild-AI: OK (Modell: {img_gen.image_model})")
        except Exception as e:
            info(f"Bildgenerierung nicht verfuegbar: {e}")
    else:
        warn("google-genai nicht installiert. Nur manuelle Texteingabe moeglich.")

    if not writer:
        warn("Ohne Gemini AI ist nur Workflow mit fertigem Text moeglich.")

    # Google Drive Client (fuer Newsletter-Workflow)
    gdrive = None
    if workflow == '4':
        try:
            from lib.gdrive_client import GDriveClient, GDRIVE_AVAILABLE
            if GDRIVE_AVAILABLE:
                gdrive = GDriveClient(CONFIG_PATH)
                info("Google Drive: OK (Export aktiv)")
            else:
                warn("Google Drive Pakete nicht installiert. Export deaktiviert.")
        except Exception as e:
            warn(f"Google Drive nicht verfuegbar: {e}")
            warn("Textauszuege und LinkedIn-Bilder werden nicht exportiert.")

    # Workflow starten
    if workflow == '1':
        workflow_spartenseite(wp, seo_client, alb, writer, uploader, img_gen)
    elif workflow == '2':
        workflow_einzelseite(wp, seo_client, alb, writer, uploader, img_gen)
    elif workflow == '3':
        workflow_blogbeitrag(wp, seo_client, alb, writer, uploader, img_gen)
    elif workflow == '4':
        workflow_newsletter(wp, seo_client, alb, writer, uploader, img_gen, gdrive)

    info("\nFertig!")


if __name__ == '__main__':
    main()
