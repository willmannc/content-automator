"""Enfold Advanced Layout Builder Shortcode-Templates.

Enfold nutzt Shortcodes fuer sein Page Builder Layout.
Diese Klasse generiert gueltige Enfold-Shortcodes fuer verschiedene Seitentypen.
"""

from lib import brand


class EnfoldBuilder:
    """Generiert Enfold Theme Shortcode-Layouts."""

    # Farben aus Brand-Config
    PRIMARY_COLOR = brand.get("colors.primary", "#2962a8")
    SECONDARY_COLOR = brand.get("colors.secondary", "#1a4a7a")
    ACCENT_COLOR = brand.get("colors.accent", "#e8a830")
    LIGHT_BG = brand.get("colors.light_bg", "#f7f7f7")
    WHITE = brand.get("colors.white", "#ffffff")

    @staticmethod
    def page_layout(title, description, sections=None, cta_text='Jetzt beraten lassen',
                    cta_url='/termin/', show_contact=True):
        """Generiert ein Standard-Seitenlayout fuer eine Versicherungsproduktseite.

        Args:
            title: Seitenüberschrift
            description: Haupttext/Beschreibung
            sections: Liste von dicts mit {title, content} fuer zusaetzliche Abschnitte
            cta_text: Text des Call-to-Action Buttons
            cta_url: URL des CTA Buttons
            show_contact: Kontakt-Section anzeigen

        Returns:
            str: Enfold Shortcode Content
        """
        content_parts = []

        # Hero / Intro Section
        content_parts.append(f"""[av_section min_height='' min_height_pc='25' min_height_px='500px' padding='large' margin='' custom_margin='0px' color='main_color' background='bg_color' custom_bg='{EnfoldBuilder.LIGHT_BG}' background_gradient_color1='' background_gradient_color2='' background_gradient_direction='vertical' src='' attach='scroll' position='top left' repeat='no-repeat' video='' video_ratio='16:9' video_mobile_disabled='' overlay_enable='' overlay_opacity='0.5' overlay_color='' overlay_pattern='' overlay_custom_pattern='' shadow='no-border-styling' bottom_border='no-border-styling' bottom_border_diagonal_color='#333333' bottom_border_diagonal_direction='' bottom_border_style='' custom_arrow_bg='' av_element_hidden_in_editor='0' av_uid='']

[av_one_full first min_height='' vertical_alignment='av-align-top' space='' custom_margin='aviaTBcustom_margin' margin='0px' margin_sync='true' padding='0px' padding_sync='true' border='' border_color='' radius='0px' radius_sync='true' background_color='' src='' attachment='' attachment_size='' background_position='top left' background_repeat='no-repeat' animation='' av_uid='']

[av_heading heading='{title}' tag='h1' style='blockquote modern-quote modern-centered' subheading_active='' size='36' av_uid=''][/av_heading]

[av_hr class='custom' height='30' shadow='no-shadow' position='center' av_uid='']

[av_textblock size='18' font_color='' color='' av_uid='']
<p style="text-align: center;">{description}</p>
[/av_textblock]

[/av_one_full]

[/av_section]""")

        # Zusaetzliche Sections
        if sections:
            for i, section in enumerate(sections):
                bg = EnfoldBuilder.WHITE if i % 2 == 0 else EnfoldBuilder.LIGHT_BG
                content_parts.append(f"""[av_section min_height='' min_height_pc='25' min_height_px='500px' padding='large' margin='' custom_margin='0px' color='main_color' background='bg_color' custom_bg='{bg}' src='' attach='scroll' position='top left' repeat='no-repeat' video='' video_ratio='16:9' overlay_enable='' overlay_opacity='0.5' shadow='no-border-styling' bottom_border='no-border-styling' av_uid='']

[av_one_full first min_height='' vertical_alignment='av-align-top' space='' padding='0px' padding_sync='true' border='' border_color='' radius='0px' radius_sync='true' background_color='' src='' attachment='' attachment_size='' background_position='top left' background_repeat='no-repeat' animation='' av_uid='']

[av_heading heading='{section["title"]}' tag='h2' style='blockquote modern-quote' size='28' av_uid=''][/av_heading]

[av_textblock size='16' font_color='' color='' av_uid='']
{section["content"]}
[/av_textblock]

[/av_one_full]

[/av_section]""")

        # CTA Section
        content_parts.append(f"""[av_section min_height='' min_height_pc='25' min_height_px='300px' padding='large' margin='' custom_margin='0px' color='alternate_color' background='bg_color' custom_bg='{EnfoldBuilder.PRIMARY_COLOR}' src='' attach='scroll' position='top left' repeat='no-repeat' video='' video_ratio='16:9' overlay_enable='' overlay_opacity='0.5' shadow='no-border-styling' bottom_border='no-border-styling' av_uid='']

[av_one_full first min_height='' vertical_alignment='av-align-middle' space='' custom_margin='aviaTBcustom_margin' margin='0px' margin_sync='true' padding='0px' padding_sync='true' border='' border_color='' radius='0px' radius_sync='true' background_color='' src='' attachment='' attachment_size='' background_position='top left' background_repeat='no-repeat' animation='' av_uid='']

[av_heading heading='{brand.get("cta.interest_heading", "Interesse geweckt?")}' tag='h2' style='blockquote modern-quote modern-centered' size='30' color='custom-color-heading' custom_font='{EnfoldBuilder.WHITE}' av_uid=''][/av_heading]

[av_textblock size='18' font_color='custom' color='{EnfoldBuilder.WHITE}' av_uid='']
<p style="text-align: center;">{brand.get("cta.interest_text", "Ich berate Dich gerne persoenlich und finde die beste Loesung fuer Dich.")}</p>
[/av_textblock]

[av_button label='{cta_text}' link='manually,{cta_url}' link_target='' size='large' position='center' icon_select='no' icon='ue800' font='entypo-fontello' color='light' custom_bg='{EnfoldBuilder.ACCENT_COLOR}' custom_font='#ffffff' av_uid='']

[/av_one_full]

[/av_section]""")

        # Kontakt Section
        if show_contact:
            content_parts.append(f"""[av_section min_height='' min_height_pc='25' min_height_px='400px' padding='large' margin='' custom_margin='0px' color='main_color' background='bg_color' custom_bg='{EnfoldBuilder.LIGHT_BG}' src='' attach='scroll' position='top left' repeat='no-repeat' video='' video_ratio='16:9' overlay_enable='' overlay_opacity='0.5' shadow='no-border-styling' bottom_border='no-border-styling' av_uid='']

[av_one_half first min_height='' vertical_alignment='av-align-top' space='' padding='0px' padding_sync='true' border='' border_color='' radius='0px' radius_sync='true' background_color='' src='' attachment='' attachment_size='' background_position='top left' background_repeat='no-repeat' animation='' av_uid='']

[av_heading heading='Kontakt' tag='h2' style='blockquote modern-quote' size='28' av_uid=''][/av_heading]

[av_textblock size='16' font_color='' color='' av_uid='']
<p><strong>{brand.person_name()}</strong><br>
{brand.get("company_title", "Versicherungsmakler")}<br>
{brand.city()}</p>
<p>E-Mail: <a href="mailto:{brand.email()}">{brand.email()}</a></p>
[/av_textblock]

[/av_one_half]

[av_one_half min_height='' vertical_alignment='av-align-top' space='' padding='0px' padding_sync='true' border='' border_color='' radius='0px' radius_sync='true' background_color='' src='' attachment='' attachment_size='' background_position='top left' background_repeat='no-repeat' animation='' av_uid='']

[av_heading heading='Termin vereinbaren' tag='h2' style='blockquote modern-quote' size='28' av_uid=''][/av_heading]

[av_button label='Termin buchen' link='manually,/termin/' link_target='' size='large' position='left' icon_select='yes' icon='ue836' font='entypo-fontello' color='theme-color' custom_bg='{EnfoldBuilder.PRIMARY_COLOR}' custom_font='#ffffff' av_uid='']

[av_button label='Rueckruf anfordern' link='manually,/rueckruf/' link_target='' size='large' position='left' icon_select='yes' icon='ue854' font='entypo-fontello' color='theme-color' custom_bg='{EnfoldBuilder.PRIMARY_COLOR}' custom_font='#ffffff' av_uid='']

[/av_one_half]

[/av_section]""")

        return '\n\n'.join(content_parts)

    @staticmethod
    def post_layout(title, content, author=None):
        if author is None:
            author = brand.person_name()
        """Generiert ein einfaches Blog-Post Layout.

        Blog-Posts nutzen meist kein Builder-Layout, sondern normales HTML.
        """
        return content

    @staticmethod
    def portfolio_layout(title, description, features=None):
        """Generiert ein Portfolio/Info-Eintrag Layout.

        Portfolio-Eintraege unter /info/ sind meist kurzere Erklaertexte.
        """
        content_parts = []

        content_parts.append(f"""[av_section min_height='' min_height_pc='25' min_height_px='500px' padding='default' margin='' custom_margin='0px' color='main_color' background='bg_color' custom_bg='' src='' attach='scroll' position='top left' repeat='no-repeat' video='' video_ratio='16:9' overlay_enable='' overlay_opacity='0.5' shadow='no-border-styling' bottom_border='no-border-styling' av_uid='']

[av_one_full first min_height='' vertical_alignment='av-align-top' space='' padding='0px' padding_sync='true' border='' border_color='' radius='0px' radius_sync='true' background_color='' src='' attachment='' attachment_size='' background_position='top left' background_repeat='no-repeat' animation='' av_uid='']

[av_textblock size='16' font_color='' color='' av_uid='']
{description}
[/av_textblock]

[/av_one_full]

[/av_section]""")

        if features:
            feature_items = ''
            for feat in features:
                feature_items += f"""[av_icon_box icon='ue812' font='entypo-fontello' title='{feat["title"]}' position='left' icon_style='' boxed='' font_color='' custom_title='' custom_content='' color='{EnfoldBuilder.PRIMARY_COLOR}' custom_bg='' custom_font='' custom_border='' av_uid='']
{feat.get("content", "")}
[/av_icon_box]

"""
            content_parts.append(f"""[av_section min_height='' padding='default' color='main_color' background='bg_color' custom_bg='{EnfoldBuilder.LIGHT_BG}' av_uid='']

[av_one_full first min_height='' vertical_alignment='av-align-top' space='' padding='0px' padding_sync='true' border='' border_color='' radius='0px' radius_sync='true' background_color='' src='' attachment='' attachment_size='' background_position='top left' background_repeat='no-repeat' animation='' av_uid='']

{feature_items}

[/av_one_full]

[/av_section]""")

        return '\n\n'.join(content_parts)

    @staticmethod
    def two_column_section(left_content, right_content, bg_color=''):
        """Erzeugt eine Zwei-Spalten-Sektion."""
        bg = f"custom_bg='{bg_color}'" if bg_color else "custom_bg=''"
        return f"""[av_section min_height='' padding='large' color='main_color' background='bg_color' {bg} av_uid='']

[av_one_half first min_height='' vertical_alignment='av-align-top' space='' padding='0px' padding_sync='true' av_uid='']
{left_content}
[/av_one_half]

[av_one_half min_height='' vertical_alignment='av-align-top' space='' padding='0px' padding_sync='true' av_uid='']
{right_content}
[/av_one_half]

[/av_section]"""

    @staticmethod
    def icon_list(items):
        """Erzeugt eine Icon-Liste (z.B. fuer Leistungsuebersichten).

        items: Liste von Strings
        """
        list_html = '<ul class="av-icon-list">\n'
        for item in items:
            list_html += f'  <li>{item}</li>\n'
        list_html += '</ul>'
        return list_html

    @staticmethod
    def cta_button(label, url, color=None):
        """Erzeugt einen einzelnen CTA Button."""
        btn_color = color or EnfoldBuilder.ACCENT_COLOR
        return f"""[av_button label='{label}' link='manually,{url}' link_target='' size='large' position='center' icon_select='no' icon='ue800' font='entypo-fontello' color='custom' custom_bg='{btn_color}' custom_font='#ffffff' av_uid='']"""
