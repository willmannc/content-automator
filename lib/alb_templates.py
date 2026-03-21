"""ALB-Vorlagen laden und mit Platzhaltern befuellen.

Laedt die gespeicherten Enfold Advanced Layout Builder Vorlagen
und ersetzt Platzhalter fuer die jeweilige Sparte.
"""

import os
import json
import re


TEMPLATES_PATH = os.path.join(os.path.dirname(__file__), '..', 'templates', 'alb', 'all_templates.json')


class ALBTemplates:
    """Verwaltet und befuellt ALB-Vorlagen."""

    def __init__(self, templates_path=None):
        path = templates_path or TEMPLATES_PATH
        with open(path, 'r', encoding='utf-8') as f:
            self._raw = json.load(f)

        # Index nach Titel
        self._by_title = {}
        for key, data in self._raw.items():
            self._by_title[data['title']] = data['shortcode']

    def get(self, title):
        """Gibt den Shortcode einer Vorlage zurueck."""
        if title in self._by_title:
            return self._by_title[title]
        raise KeyError(f"ALB-Vorlage '{title}' nicht gefunden. Verfuegbar: {list(self._by_title.keys())}")

    def list_titles(self):
        """Listet alle Vorlagen-Titel."""
        return sorted(self._by_title.keys())

    # --- Spartenseite zusammenbauen ---

    def build_spartenseite(self, sparte, sparte_slug, termin_url, bild_url,
                            bild_attachment_id, einleitung_html, haupttext_html,
                            portfolio_kategorie_slug, rechner_page_id=None,
                            spartenseite_id=None, empfehlungen_urls=None):
        """Baut den kompletten Shortcode-Content fuer eine Spartenseite.

        Args:
            sparte: Name der Sparte (z.B. "Hausratversicherung")
            sparte_slug: URL-Slug (z.B. "hausratversicherung-mannheim")
            termin_url: Zoho Bookings URL
            bild_url: URL des Hintergrundbilds
            bild_attachment_id: WordPress Attachment ID des Bilds
            einleitung_html: H2 + einleitender Text
            haupttext_html: Haupttext mit H2/H3, Links
            portfolio_kategorie_slug: Numerische Term-ID der Portfolio-Kategorie
            rechner_page_id: Page-ID des Vergleichsrechners (optional)
            spartenseite_id: Page-ID der Spartenseite (fuer Sparte-Infos Button)
            empfehlungen_urls: Liste von URLs fuer "Das koennte dich interessieren"

        Returns:
            str: Kompletter Shortcode-Content
        """
        parts = []

        # 1. Startbild Desktop
        desktop = self._replace_startbild(
            self.get('001Skript Startbild Sparte Desktop'),
            bild_url, bild_attachment_id, termin_url
        )
        parts.append(desktop)

        # 2. Startbild Mobile
        mobile = self._replace_startbild(
            self.get('001Skript Startbild Sparte Mobile'),
            bild_url, bild_attachment_id, termin_url
        )
        parts.append(mobile)

        # 3. Einleitung (H2 + Kernaussage)
        parts.append(self._wrap_textblock(einleitung_html))

        # 4. Inhaltsverzeichnis
        parts.append("[av_sidebar widget_area='Inhaltsverzeichnis' av_uid='']")

        # 5. Haupttext (FAQ-Sektion ggf. als Akkordeon)
        faq_split = re.split(
            r'(?=<h2[^>]*>[^<]*(?:FAQ|Häufig)[^<]*</h2>)',
            haupttext_html, maxsplit=1, flags=re.IGNORECASE
        )
        if len(faq_split) == 2:
            main_text, faq_html = faq_split
            if main_text.strip():
                parts.append(self._wrap_textblock(main_text.strip()))
            parts.append(self._faq_to_accordion(faq_html))
        else:
            parts.append(self._wrap_textblock(haupttext_html))

        # 6. Ueberschrift Leistungserweiterung
        leistung = self.get('001Skript Leistungserweiterung')
        leistung = self._replace_sparte_text(leistung, sparte)
        parts.append(leistung)

        # 7. Portfolio-Karussell
        portfolio_slider = self.get('001SkriptPortfolios')
        portfolio_slider = self._replace_portfolio_kategorie(
            portfolio_slider, portfolio_kategorie_slug
        )
        parts.append(portfolio_slider)

        # 8. Footer Orte
        footer_orte = self.get('001Skript Footer Orte')
        footer_orte = self._replace_sparte_text(footer_orte, sparte)
        footer_orte = self._add_ki_hinweis(footer_orte)
        parts.append(footer_orte)

        # 9. Das koennte dich auch interessieren
        try:
            empfehlungen = self.get('Daskoenntedichauchinteressieren')
            if empfehlungen_urls:
                empfehlungen = self._replace_empfehlungen(empfehlungen, empfehlungen_urls)
            parts.append(empfehlungen)
        except KeyError:
            pass

        return '\n\n'.join(parts)

    # --- Portfolio-Eintrag zusammenbauen ---

    def build_portfolio_eintrag(self, titel, sparte, sparte_slug, sparte_url,
                                 termin_url, bild_url, bild_attachment_id,
                                 haupttext_html, rechner_page_id=None,
                                 spartenseite_id=None, has_rechner=False,
                                 sidebar_name=None):
        """Baut den kompletten Shortcode-Content fuer einen Portfolio-Eintrag.

        Args:
            titel: Titel des Eintrags
            sparte: Name der Sparte
            sparte_slug: URL-Slug der Sparte
            sparte_url: URL der Spartenseite
            termin_url: Zoho Bookings URL
            bild_url: URL des Bilds
            bild_attachment_id: Attachment ID
            haupttext_html: Haupttext mit H3, Fettschrift, Listen, Links
            rechner_page_id: Page-ID des Vergleichsrechners
            spartenseite_id: Page-ID der Spartenseite
            has_rechner: Ob es einen Vergleichsrechner gibt
            sidebar_name: Name der Sparten-Sidebar (z.B. "Rechtsschutz Sidebar")

        Returns:
            str: Kompletter Shortcode-Content
        """
        parts = []

        # 1. H2 Ueberschrift: Titel + in der Sparte
        h2 = f"<h2>{titel} in der {sparte}</h2>"
        parts.append(self._wrap_textblock(h2))

        # 2. Bild (volle Groesse)
        parts.append(self._image_shortcode(bild_url, bild_attachment_id, titel))

        # 3. Haupttext
        parts.append(self._wrap_textblock(haupttext_html))

        # 4. (Sidebar wird per Post-Meta zugewiesen, nicht inline im Content)

        # 5. 25px Leerraum
        parts.append("[av_hr class='invisible' height='25' shadow='no-shadow' position='center' av_uid='']")

        # 6. CTA-Buttons (direkt generiert, ohne WP-Templates)
        parts.append(self._portfolio_cta_buttons(
            sparte=sparte,
            termin_url=termin_url,
            sparte_url=sparte_url or None,
            spartenseite_id=spartenseite_id,
            rechner_page_id=rechner_page_id if has_rechner else None,
        ))

        # 7. Footer Portfolio
        footer = self.get('001Skript Footer Portfolio')
        footer = self._replace_portfolio_footer(footer, sparte, sparte_url)
        footer = self._add_ki_hinweis(footer)
        parts.append(footer)

        return '\n\n'.join(parts)

    # --- Blog-Beitrag zusammenbauen ---

    # Standard-Termin-URL fuer CTAs
    from lib import brand as _brand
    DEFAULT_TERMIN_URL = _brand.bookings_url() or 'https://maklerwillmann.zohobookings.eu/#/maklerwillmann'

    def build_blogbeitrag(self, haupttext_html, bild_url='', bild_attachment_id='',
                           bild_alt='', cta_label='', termin_url=''):
        """Baut Shortcode-Content fuer einen Blog-Beitrag.

        Args:
            haupttext_html: Umgeschriebener Artikeltext als HTML
            bild_url: URL des Beitragsbilds
            bild_attachment_id: WordPress Attachment ID des Bilds
            bild_alt: Alt-Text fuer das Bild
            cta_label: Button-Text (z.B. 'Jetzt Termin vereinbaren')
            termin_url: URL fuer den CTA-Button

        Returns:
            str: Kompletter Shortcode-Content (Bild + Textblock + CTA + Footer + KI-Hinweis)
        """
        parts = []
        if bild_url:
            parts.append(self._image_shortcode(bild_url, bild_attachment_id, bild_alt))
        parts.append(self._wrap_textblock(haupttext_html))

        # CTA-Button
        btn_url = termin_url or self.DEFAULT_TERMIN_URL
        btn_label = cta_label or 'Jetzt Termin vereinbaren'
        parts.append(self._cta_button(btn_label, btn_url))

        footer = self.get('Beitrag Footer')
        footer = self._add_ki_hinweis(footer)
        parts.append(footer)
        return '\n\n'.join(parts)

    # --- Interne Hilfsmethoden ---

    def _replace_startbild(self, shortcode, bild_url, attachment_id, termin_url):
        """Ersetzt Bild und Termin-URL im Startbild-Shortcode."""
        # Hintergrundbild ersetzen
        sc = re.sub(
            r"src='[^']*'",
            f"src='{bild_url}'",
            shortcode,
            count=1
        )
        sc = re.sub(
            r"attachment='[^']*'",
            f"attachment='{attachment_id}'",
            sc,
            count=1
        )
        # Termin-Button Link
        sc = re.sub(
            r"link='manually,[^']*'",
            f"link='manually,{termin_url}'",
            sc
        )
        return sc

    def _replace_sparte_text(self, shortcode, sparte):
        """Ersetzt Spartenname in einem Shortcode (z.B. in Ueberschriften/Footern)."""
        sc = shortcode.replace('Wohngebäudeversicherung', sparte)
        sc = sc.replace('Wohngebaeudeversicherung', sparte)
        return sc

    def _add_ki_hinweis(self, shortcode):
        """Fuegt den KI-Bilder Hinweis zum Footer hinzu."""
        hinweis = '\n<p style="text-align: right; font-size: 0.75em; color: #999;">Bilder sind KI-generiert</p>'
        # Vor dem schliessenden [/av_textblock] einfuegen
        sc = shortcode.replace('[/av_textblock]', f'{hinweis}\n[/av_textblock]', 1)
        return sc

    def _replace_portfolio_kategorie(self, shortcode, kategorie_id):
        """Setzt die Portfolio-Kategorie im Slider/Karussell.

        Args:
            shortcode: Der av_postslider Shortcode
            kategorie_id: Numerische Term-ID der Portfolio-Kategorie
        """
        # Enfold nutzt link='portfolio_entries,{term_id}' Format
        sc = re.sub(
            r"link='portfolio_entries,[^']*'",
            f"link='portfolio_entries,{kategorie_id}'",
            shortcode
        )
        return sc

    def _replace_portfolio_footer(self, shortcode, sparte, sparte_url):
        """Ersetzt Sparteninfo im Portfolio-Footer."""
        sc = shortcode.replace('Wohngebäudeversicherung', sparte)
        sc = sc.replace('Wohngebaeudeversicherung', sparte)
        # Link zur Spartenseite
        sc = re.sub(
            r'href="https://makler-willmann\.de/wohngebaeudeversicherung-mannheim/"',
            f'href="https://makler-willmann.de/{sparte_url.strip("/")}/"',
            sc
        )
        return sc

    def _portfolio_cta_buttons(self, sparte, termin_url, spartenseite_id=None,
                                sparte_url=None, rechner_page_id=None):
        """Generiert CTA-Button-Spalten fuer Portfolio-Eintraege.

        3 Buttons (1/3-Spalten) wenn rechner_page_id gesetzt, sonst 2 Buttons (1/2-Spalten).
        sparte_url: volle URL der Spartenseite (bevorzugt); spartenseite_id als Fallback.
        """
        def col(tag, first, button_sc):
            first_attr = ' first' if first else ''
            return (
                f"[{tag}{first_attr} min_height='av-equal-height-column' "
                f"vertical_alignment='av-align-middle' space='' "
                f"custom_margin='aviaTBcustom_margin' margin='0px,10px' "
                f"mobile_breaking='' border='' border_color='' radius='0px' radius_sync='true' "
                f"padding='0px' padding_sync='true' background='bg_color' background_color='' "
                f"src='' highlight_size='1.1' animation='' link='' linktarget='' "
                f"link_hover='' title_attr='' alt_attr='' mobile_display='' "
                f"id='' custom_class='' aria_label='' av_uid='']\n\n"
                f"{button_sc}\n\n"
                f"[/{tag}]"
            )

        def btn(label, link, icon, target=''):
            return (
                f"[av_button label='{label}' icon_select='yes' icon='{icon}' "
                f"font='entypo-fontello' title_attr='' button_type='' "
                f"link='{link}' link_dynamic='' link_target='{target}' "
                f"size='large' position='center' label_display='' "
                f"color_options='' color='theme-color' custom_bg='#444444' custom_font='#ffffff' "
                f"btn_color_bg='theme-color' btn_color_bg_hover='theme-color-highlight' "
                f"btn_color_font='theme-color' btn_custom_font='#ffffff' "
                f"btn_color_font_hover='white' border='' border_width='' border_width_sync='true' "
                f"border_color='' border_radius='' border_radius_sync='true' "
                f"box_shadow='' animation='' id='' custom_class='' av_uid='' sc_version='1.0' "
                f"admin_preview_bg='']"
            )

        # Infos-Button-Link: page-ID bevorzugt, sonst volle URL, sonst Termin-URL
        if spartenseite_id:
            infos_link = f'page,{spartenseite_id}'
        elif sparte_url:
            infos_link = f'manually,{sparte_url}'
        else:
            infos_link = f'manually,{termin_url}'

        if rechner_page_id:
            # 3 Spalten: Rechner | Beratung | Infos
            tag = 'av_one_third'
            cols = [
                col(tag, True,  btn(f'{sparte} berechnen',       f'page,{rechner_page_id}', 'ue821')),
                col(tag, False, btn(f'Beratungstermin {sparte}', f'manually,{termin_url}',  'ue85b', '_blank')),
                col(tag, False, btn(f'{sparte} Infos',            infos_link,               'ue81e')),
            ]
        else:
            # 2 Spalten: Beratung | Infos
            tag = 'av_one_half'
            cols = [
                col(tag, True,  btn(f'Beratungstermin {sparte}', f'manually,{termin_url}', 'ue85b', '_blank')),
                col(tag, False, btn(f'{sparte} Infos',            infos_link,              'ue81e')),
            ]

        return '\n\n'.join(cols)

    def _faq_to_accordion(self, faq_html):
        """Konvertiert FAQ-HTML (H2 + H3/Antwort-Paare) zu einem Enfold-Akkordeon."""
        # H2-Überschrift extrahieren
        h2_match = re.match(r'^(<h2[^>]*>[^<]*</h2>)', faq_html.strip(), re.IGNORECASE)
        if h2_match:
            h2_heading = h2_match.group(1)
            rest = faq_html[h2_match.end():].strip()
        else:
            h2_heading = ''
            rest = faq_html.strip()

        # In H3-Frage / Antwort-Paare aufteilen
        tokens = re.split(r'(<h3[^>]*>.*?</h3>)', rest, flags=re.IGNORECASE | re.DOTALL)
        sections = []
        trailing_content = ''
        i = 0
        while i < len(tokens):
            if re.match(r'<h3', tokens[i], re.IGNORECASE) and i + 1 < len(tokens):
                question = re.sub(r'</?h3[^>]*>', '', tokens[i], flags=re.IGNORECASE).strip()
                answer_raw = tokens[i + 1]
                # Prüfen ob die Antwort eine weitere H2 enthält (kein FAQ-H2) → trailing content
                h2_in_answer = re.search(r'<h2[^>]*>(?!.*(?:FAQ|Häufig)).*?</h2>', answer_raw,
                                         re.IGNORECASE | re.DOTALL)
                if h2_in_answer:
                    answer = answer_raw[:h2_in_answer.start()].strip()
                    trailing_content = answer_raw[h2_in_answer.start():].strip()
                else:
                    answer = answer_raw.strip()
                if question:
                    sections.append((question, answer))
                i += 2
            else:
                i += 1

        # av_toggle_container (Enfold FAQ-Element, aus Template '0001 Skript FAQ')
        container_open = (
            "[av_toggle_container faq_markup='faq_markup' initial='1' mode='toggle' sort='' "
            "styling='' colors='' font_color='' background_color='' border_color='' "
            "toggle_icon_color='' colors_current='' font_color_current='' "
            "toggle_icon_color_current='' background_current='' background_color_current='' "
            "background_gradient_current_direction='vertical' "
            "background_gradient_current_color1='#000000' "
            "background_gradient_current_color2='#ffffff' "
            "background_gradient_current_color3='' hover_colors='' hover_font_color='' "
            "hover_background_color='' hover_toggle_icon_color='' size-toggle='' "
            "av-desktop-font-size-toggle='' av-medium-font-size-toggle='' "
            "av-small-font-size-toggle='' av-mini-font-size-toggle='' size-content='' "
            "av-desktop-font-size-content='' av-medium-font-size-content='' "
            "av-small-font-size-content='' av-mini-font-size-content='' heading_tag='h3' "
            "heading_class='' alb_description='' id='' custom_class='' template_class='' "
            "element_template='' one_element_template='' av_uid='' sc_version='1.0' "
            "admin_preview_bg='']"
        )
        toggle_parts = [container_open]
        for question, answer in sections:
            toggle_parts.append(
                f"[av_toggle title='{question}' title_open='' tags='' title_pos='' "
                f"slide_speed='' custom_id='' aria_collapsed='' aria_expanded='' "
                f"element_template='' one_element_template='' av_uid='' sc_version='1.0']\n"
                f"{answer}\n"
                f"[/av_toggle]"
            )
        toggle_parts.append("[/av_toggle_container]")
        accordion = '\n'.join(toggle_parts)

        result = ''
        if h2_heading:
            result = self._wrap_textblock(h2_heading) + '\n\n'
        result += accordion
        if trailing_content:
            result += '\n\n' + self._wrap_textblock(trailing_content)
        return result

    def _replace_button(self, shortcode, label, link):
        """Ersetzt Label und Link in einem Button-Shortcode."""
        sc = re.sub(
            r"label='[^']*'",
            f"label='{label}'",
            shortcode,
            count=1
        )
        # Link NUR innerhalb von [av_button ...] ersetzen,
        # nicht im umgebenden [av_one_third] Wrapper
        sc = re.sub(
            r"(\[av_button[^\]]*?)link='[^']*'",
            rf"\1link='{link}'",
            sc,
            count=1
        )
        return sc

    def _replace_empfehlungen(self, shortcode, urls):
        """Ersetzt die pagesnippet URLs in 'Das koennte dich interessieren'."""
        # Ersetze die bestehenden pagesnippet URLs (einfache oder doppelte Anfuehrungszeichen)
        existing_urls = re.findall(r'pagesnippet url=["\']([^"\']*)["\']', shortcode)
        sc = shortcode
        for i, new_url in enumerate(urls):
            if i < len(existing_urls):
                # Ersetze mit dem Original-Quoting-Stil
                sc = sc.replace(
                    f'pagesnippet url="{existing_urls[i]}"',
                    f'pagesnippet url="{new_url}"',
                    1
                )
                sc = sc.replace(
                    f"pagesnippet url='{existing_urls[i]}'",
                    f"pagesnippet url='{new_url}'",
                    1
                )
        return sc

    def _wrap_textblock(self, html):
        """Verpackt HTML in einen Enfold-Textblock."""
        return (
            "[av_textblock size='' av-medium-font-size='' av-small-font-size='' "
            "av-mini-font-size='' font_color='' color='' id='' custom_class='' "
            "av_uid='' admin_preview_bg='']\n"
            f"{html}\n"
            "[/av_textblock]"
        )

    def _image_shortcode(self, bild_url, attachment_id, alt_text):
        """Erzeugt einen Enfold Bild-Shortcode."""
        return (
            f"[av_image src='{bild_url}' attachment='{attachment_id}' "
            f"attachment_size='full' copyright='' caption='' image_size='' "
            f"styling='' box_shadow='none' box_shadow_width='10' "
            f"align='center' font_color='' overlay_opacity='0.4' "
            f"overlay_color='#000000' overlay_text_color='#ffffff' "
            f"link='' target='' animation='no-animation' "
            f"title_attr='{alt_text}' alt_attr='{alt_text}' "
            f"img_srcset='' lazy_loading='disabled' av_uid=''][/av_image]"
        )

    def _cta_button(self, label, url):
        """Erzeugt einen zentrierten Enfold CTA-Button im Theme-Blau."""
        return (
            f"[av_button label='{label}' "
            f"link='manually,{url}' link_target='_blank' "
            f"size='large' position='center' label_display='' "
            f"icon_select='yes' icon='ue84e' font='entypo-fontello' "
            f"color='theme-color' custom_bg='#444444' custom_font='#ffffff' "
            f"av_uid='' custom_class='' admin_preview_bg='']"
        )
