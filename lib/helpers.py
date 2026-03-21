"""Datei-, Bild- und Content-Hilfsfunktionen fuer den Content-Erstellungs-Workflow."""

import os
import re
import json
import glob
import shutil
from datetime import date

from .constants import ASSETS_DIR, OUTPUT_DIR
from .ui import info, ask, ask_choice, ask_multiline, ask_yes_no, show_text
from .content_writer import sanitize_legal, strip_code_fences
from .image_generator import IMAGE_THEMES
from .pdf_reader import PDFReader


# --- Datei-Hilfsfunktionen ---

def find_sparte_dir(sparte):
    """Findet den Assets-Unterordner fuer eine Sparte."""
    sparte_dir = os.path.join(ASSETS_DIR, sparte)
    if os.path.isdir(sparte_dir):
        return sparte_dir

    if os.path.isdir(ASSETS_DIR):
        for name in os.listdir(ASSETS_DIR):
            full = os.path.join(ASSETS_DIR, name)
            if os.path.isdir(full) and name.lower() == sparte.lower():
                return full

    return None


def find_pdfs_in_dir(directory):
    """Findet alle PDFs in einem Ordner."""
    if not directory or not os.path.isdir(directory):
        return []
    pdfs = glob.glob(os.path.join(directory, '*.pdf'))
    pdfs += glob.glob(os.path.join(directory, '*.PDF'))
    return sorted(pdfs)


def find_images_in_dir(directory):
    """Findet alle Bilder in einem Ordner."""
    if not directory or not os.path.isdir(directory):
        return []
    images = []
    for ext in ('*.jpg', '*.jpeg', '*.png', '*.webp', '*.JPG', '*.JPEG', '*.PNG'):
        images.extend(glob.glob(os.path.join(directory, ext)))
    return sorted(images)


def read_all_pdfs(pdf_paths):
    """Liest alle PDFs und gibt den kombinierten Text zurueck."""
    reader = PDFReader()
    all_text = []
    for path in pdf_paths:
        text = reader.read_pdf(path)
        all_text.append(text)
    return '\n\n'.join(all_text)


def save_draft(data, filename):
    os.makedirs(OUTPUT_DIR, exist_ok=True)
    path = os.path.join(OUTPUT_DIR, filename)
    with open(path, 'w', encoding='utf-8') as f:
        json.dump(data, f, indent=2, ensure_ascii=False)
    info(f"Entwurf gespeichert: {path}")
    return path


# --- Bild-Prompt (ohne API-Call) ---

def build_image_prompt(title, style='illustration'):
    """Baut einen Bild-Prompt basierend auf IMAGE_THEMES (ohne API-Call).

    Args:
        style: 'photo' fuer fotorealistisch, 'illustration' fuer konzeptionell
    """
    title_lower = title.lower()
    theme = IMAGE_THEMES.get('default')
    for key, theme_prompt in IMAGE_THEMES.items():
        if key != 'default' and key in title_lower:
            theme = theme_prompt
            break

    if style == 'photo':
        return (
            f"Create a photorealistic photograph for an insurance website. "
            f"Topic: {title}. Theme: {theme}. "
            f"Style: Professional photography, natural lighting, include people. "
            f"No text, no logos. Landscape (3:2)."
        )
    else:
        return (
            f"Create a professional, modern illustration for an insurance website. "
            f"Topic: {title}. Theme: {theme}. "
            f"Style: Clean, professional, trustworthy. Use a varied, vibrant color palette "
            f"with warm and cool tones - not monochrome or dominated by a single color. "
            f"No text in the image. No logos. High-quality illustration, landscape (3:2)."
        )


def strip_html_tags(html):
    """Entfernt HTML-Tags und gibt reinen Text zurueck."""
    text = re.sub(r'<[^>]+>', ' ', html)
    text = re.sub(r'\s+', ' ', text).strip()
    return text


def extract_sentences(text, count=3):
    """Extrahiert die ersten N Saetze aus einem Text."""
    sentences = re.split(r'(?<=[.!?])\s+', text)
    return ' '.join(sentences[:count]).strip()


def build_newsletter_image_prompt(title, content, writer):
    """Generiert einen inhaltsspezifischen fotorealistischen Bild-Prompt per Gemini.

    Nutzt den Artikeltext fuer einen detaillierten, passenden Bild-Prompt.
    Fallback auf build_image_prompt() falls Gemini fehlschlaegt.
    """
    try:
        prompt = (
            f"Erstelle einen detaillierten englischen Prompt fuer ein fotorealistisches Bild "
            f"zu folgendem Versicherungs-Artikel.\n\n"
            f"TITEL: {title}\n"
            f"TEXT (Anfang):\n{content[:2000]}\n\n"
            f"ANFORDERUNGEN an den Bild-Prompt:\n"
            f"- Fotorealistisch, KEINE Illustration\n"
            f"- Konkrete Szene passend zum Artikelinhalt\n"
            f"- Professionelle Fotografie, natuerliches Licht\n"
            f"- Menschen in realer Situation wenn thematisch passend\n"
            f"- Querformat 3:2, kein Text im Bild, keine Logos\n\n"
            f"Antworte NUR mit dem englischen Bild-Prompt (1-3 Saetze)."
        )
        response = writer._generate_with_retry(prompt)
        result = response.text.strip().strip('"\'')
        if len(result) > 20:
            return result
    except Exception:
        pass
    return build_image_prompt(title, style='photo')


def suggest_category(writer, title, content):
    """Schlaegt per Gemini eine passende WP-Kategorie vor."""
    prompt = (
        f"Schlage eine passende WordPress-Kategorie fuer folgenden Versicherungs-Artikel vor.\n\n"
        f"TITEL: {title}\n"
        f"TEXT (Anfang):\n{content[:1500]}\n\n"
        f"Moegliche Kategorien: Sachversicherung, Vorsorge, KFZ, Krankenversicherung, "
        f"Rechtsschutz, Haftpflicht, Gewerbe, Aktuelles, Ratgeber\n\n"
        f"Du kannst auch eine andere passende Kategorie vorschlagen.\n"
        f"Antworte NUR mit dem Kategorienamen (1-2 Woerter)."
    )
    response = writer._generate_with_retry(prompt)
    return response.text.strip().strip('"\'')


def generate_tags(writer, title, content):
    """Generiert per Gemini exakt 3 deutsche SEO-Tags zum Artikel."""
    prompt = (
        f"Generiere exakt 3 deutsche Schlagwoerter (Tags) fuer folgenden Versicherungs-Artikel.\n\n"
        f"TITEL: {title}\n"
        f"TEXT (Anfang):\n{content[:1500]}\n\n"
        f"ANFORDERUNGEN:\n"
        f"- Exakt 3 Tags\n"
        f"- Deutsch\n"
        f"- Spezifisch zum Artikelthema\n"
        f"- SEO-relevant\n"
        f"- Jeweils 1-3 Woerter\n\n"
        f"Antworte NUR mit den 3 Tags, kommasepariert."
    )
    response = writer._generate_with_retry(prompt)
    raw = response.text.strip()
    tags = [t.strip().strip('"\'') for t in raw.split(',')]
    return tags[:3]


def generate_cta_label(writer, title):
    """Generiert per Gemini einen passenden CTA-Button-Text fuer einen Beitrag."""
    try:
        prompt = (
            f"Erstelle einen kurzen Call-to-Action Button-Text fuer einen Versicherungs-Blogartikel.\n\n"
            f"TITEL: {title}\n\n"
            f"ANFORDERUNGEN:\n"
            f"- Max 4-5 Woerter\n"
            f"- Du-Ansprache\n"
            f"- Zum Handeln animierend\n"
            f"- Bezug zu Beratung/Termin\n"
            f"- Beispiele: 'Jetzt beraten lassen', 'Termin vereinbaren', 'Lass dich beraten'\n\n"
            f"Antworte NUR mit dem Button-Text."
        )
        response = writer._generate_with_retry(prompt)
        label = response.text.strip().strip('"\'')
        if 5 < len(label) < 40:
            return label
    except Exception:
        pass
    return 'Jetzt Termin vereinbaren'


def generate_newsletter_excerpt(writer, title, content):
    """Generiert per Gemini einen Excerpt mit Du-Ansprache."""
    prompt = (
        f"Erstelle einen Textauszug (Excerpt) fuer folgenden Versicherungs-Blogartikel.\n\n"
        f"TITEL: {title}\n"
        f"TEXT (Anfang):\n{content[:1500]}\n\n"
        f"ANFORDERUNGEN:\n"
        f"- 2-3 Saetze\n"
        f"- Zusammenfassung des Artikels\n"
        f"- Zum Weiterlesen animierend\n"
        f"- WICHTIG: Verwende die Du-Ansprache (nicht 'Sie'). Locker und persoenlich.\n"
        f"- VERBOTEN: Niemals 'unabhaengig' oder 'unabhaengiger Versicherungsmakler' verwenden!\n\n"
        f"Antworte NUR mit dem Textauszug (reiner Text, kein HTML)."
    )
    response = writer._generate_with_retry(prompt)
    return sanitize_legal(response.text.strip().strip('"\''))


# --- Text-Generierung / Import ---

def get_content(source, title, writer, content_type):
    """Holt Content basierend auf der gewaehlten Quelle."""
    if source == 'stichpunkte':
        points = ask_multiline("Stichpunkte (ein Punkt pro Zeile)")
        additional = ask("Zusaetzlicher Kontext (optional)", default='')
        info("Generiere Text...")
        return writer.generate_from_topic(title, points, content_type, additional)

    elif source == 'text':
        return ask_multiline("HTML-Text eingeben")

    return None


def review_text(text, writer):
    """Zeigt Text und erlaubt Anpassungen."""
    show_text(text)
    while not ask_yes_no("Text OK?", default=True):
        feedback = ask("Was soll geaendert werden?")
        info("Ueberarbeite Text...")
        result = writer._generate_with_retry(
            f"Ueberarbeite folgenden HTML-Text basierend auf diesem Feedback: {feedback}\n\n"
            f"ORIGINAL:\n{text}\n\n"
            f"Gib den ueberarbeiteten HTML-Text zurueck (nur HTML-Tags, kein Markdown)."
        ).text.strip()
        text = strip_code_fences(result)
        show_text(text)
    return text


def review_image(image_path, img_gen, title, output_dir, original_prompt):
    """Zeigt das generierte Bild und erlaubt Regenerierung mit Aenderungen.

    Returns:
        tuple: (finaler_image_path, finaler_prompt)
    """
    if not image_path:
        return None, original_prompt

    current_path = image_path
    current_prompt = original_prompt

    while True:
        info(f"  Bild gespeichert: {current_path}")
        info("  Oeffne das Bild zur Pruefung.")

        if ask_yes_no("  Bild OK?", default=True):
            return current_path, current_prompt

        mode = ask("  [anpassen] Bild behalten + Details aendern, oder [neu] komplett neues Bild? (anpassen/neu)", default="anpassen")

        if mode.strip().lower() in ('anpassen', 'a', 'edit', 'aendern'):
            feedback = ask("  Was soll geaendert werden?")
            info("  Passe Bild an (Konzept bleibt erhalten)...")
            new_path, _ = img_gen.edit_image(
                existing_image_path=current_path,
                edit_instructions=feedback,
                title=title,
                output_dir=output_dir,
            )
            if new_path:
                current_path = new_path
            else:
                info("  Bildbearbeitung fehlgeschlagen, behalte vorheriges Bild.")
        else:
            feedback = ask("  Neuer Prompt (oder Ergaenzung zum bisherigen)")
            if len(feedback) > 50:
                current_prompt = feedback
            else:
                current_prompt = f"{current_prompt}. Additional requirement: {feedback}"
            info("  Generiere komplett neues Bild...")
            new_path, _ = img_gen.generate_image(
                title=title, custom_prompt=current_prompt, output_dir=output_dir
            )
            if new_path:
                current_path = new_path
            else:
                info("  Bildgenerierung fehlgeschlagen, behalte vorheriges Bild.")

    return current_path, current_prompt


def get_image(title, content, writer, img_gen, slug, style='illustration'):
    """Holt/generiert ein Bild."""
    choice = ask_choice("Bild-Option", [
        ('ai', 'KI-Bild generieren'),
        ('lokal', 'Lokales Bild verwenden'),
        ('spaeter', 'Bild spaeter hinzufuegen'),
    ])

    if choice == 'ai':
        suggested = build_image_prompt(title, style=style)
        info(f"Vorgeschlagener Prompt: {suggested}")
        prompt = ask("Bild-Prompt (Enter fuer Vorschlag)", default=suggested)
        out_dir = os.path.join(OUTPUT_DIR, slug)
        os.makedirs(out_dir, exist_ok=True)
        path, _ = img_gen.generate_image(title=title, custom_prompt=prompt, output_dir=out_dir)
        return path

    elif choice == 'lokal':
        images = find_images_in_dir(ASSETS_DIR)
        if images:
            for i, img in enumerate(images, 1):
                print(f"    {i}. {os.path.basename(img)}")
            img_choice = ask("Bildnummer oder Pfad")
            try:
                return images[int(img_choice) - 1]
            except (ValueError, IndexError):
                return img_choice if os.path.exists(img_choice) else None

    return None


def save_newsletter_texts(articles, newsletter_type='unbekannt'):
    """Speichert extrahierte Newsletter-Artikel als Textdateien auf GDrive (via output/).

    Ablage: output/newsletter-texte/<gewerbe|privat>/YYYY-MM-DD_<slug>.txt
    """
    subfolder = newsletter_type if newsletter_type in ('gewerbe', 'privat') else 'sonstige'
    out_dir = os.path.join(OUTPUT_DIR, 'newsletter-texte', subfolder)
    os.makedirs(out_dir, exist_ok=True)

    today = date.today().strftime('%Y-%m-%d')
    saved = []

    for art in articles:
        title   = art.get('title', 'ohne-titel')
        text    = art.get('text', '')
        summary = art.get('summary', '')

        slug = re.sub(r'[^\w\s-]', '', title.lower())
        slug = re.sub(r'[\s_]+', '-', slug).strip('-')[:60]
        filename = f"{today}_{slug}.txt"
        path = os.path.join(out_dir, filename)

        with open(path, 'w', encoding='utf-8') as f:
            f.write(f"# {title}\n")
            if summary:
                f.write(f"\n## Zusammenfassung\n{summary}\n")
            f.write(f"\n## Text\n{text}\n")

        saved.append(path)
        info(f"  Gespeichert: newsletter-texte/{subfolder}/{filename}")

    return saved


def copy_linkedin_image_to_newsletter_texts(src_path, art_slug, newsletter_type='gewerbe'):
    """Kopiert ein generiertes LinkedIn-Bild in den newsletter-texte-Ordner auf GDrive.

    Dateiname: YYYY-MM-DD_<art_slug>-linkedin.jpg  (passend zum Text-Pendant)
    """
    subfolder = newsletter_type if newsletter_type in ('gewerbe', 'privat') else 'sonstige'
    out_dir = os.path.join(OUTPUT_DIR, 'newsletter-texte', subfolder)
    os.makedirs(out_dir, exist_ok=True)

    today = date.today().strftime('%Y-%m-%d')
    dest = os.path.join(out_dir, f"{today}_{art_slug}-linkedin.jpg")
    shutil.copy2(src_path, dest)
    info(f"  LinkedIn-Bild gespeichert: newsletter-texte/{subfolder}/{today}_{art_slug}-linkedin.jpg")
    return dest
