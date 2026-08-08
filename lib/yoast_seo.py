"""Yoast SEO Metadaten-Verwaltung fuer WordPress REST API."""

import json
from .constants import SITE_NAME, SITE_URL
from . import brand

# OG/Twitter blenden deutlich mehr Zeichen ein als das Google-Snippet. Die
# Snippet-Grenze selbst liegt in lib.seo_titel (seo.max_titel_laenge) und gilt
# fuer alle erzeugten Titel gleichermassen.
MAX_SOCIAL_TITEL = 88


class YoastSEO:
    """Generiert und setzt Yoast SEO Metadaten."""

    def __init__(self, wp_client):
        self.wp = wp_client

    def generate_meta(self, title, description='', focus_keyword='',
                      slug='', image_url='', content_type='page',
                      keyphrase_synonyms=None, seo_title=''):
        """Generiert ein vollstaendiges Yoast SEO Meta-Dict.

        Args:
            title: Seitentitel
            description: Beschreibung des Inhalts (wird fuer Meta Desc. gekuerzt)
            focus_keyword: SEO Focus Keyword (wenn leer, wird aus Titel abgeleitet)
            slug: URL-Slug
            image_url: URL des Featured Images (fuer OG/Twitter)
            content_type: 'page', 'post' oder 'portfolio'
            seo_title: fertig formulierter Titel aus `lib.seo_titel`; leer ->
                regelbasierte Notform derselben Systematik.

        Returns:
            dict: Yoast Meta-Felder
        """
        seo_title = seo_title or self._build_seo_title(title, content_type)
        # OG/Twitter blenden deutlich mehr Zeichen ein als das Google-Snippet und
        # dienen dem Teilen, nicht dem Ranking: dort bleibt der Seitentitel mit
        # Marke stehen.
        social_title = self._build_social_title(title)
        meta_desc = self._build_meta_description(title, description)
        keyword = focus_keyword or self._derive_focus_keyword(title)
        canonical = self._build_canonical(slug)

        meta = {
            # Basis SEO
            '_yoast_wpseo_title': seo_title,
            '_yoast_wpseo_metadesc': meta_desc,
            '_yoast_wpseo_focuskw': keyword,

            # Open Graph (Facebook, LinkedIn, etc.)
            '_yoast_wpseo_opengraph-title': social_title,
            '_yoast_wpseo_opengraph-description': meta_desc,

            # Twitter Card
            '_yoast_wpseo_twitter-title': social_title,
            '_yoast_wpseo_twitter-description': meta_desc,
        }

        if canonical:
            meta['_yoast_wpseo_canonical'] = canonical

        if keyphrase_synonyms:
            meta['_yoast_wpseo_keywordsynonyms'] = json.dumps(keyphrase_synonyms)

        if image_url:
            meta['_yoast_wpseo_opengraph-image'] = image_url
            meta['_yoast_wpseo_twitter-image'] = image_url

        return meta

    def apply_meta(self, post_id, post_type, meta_dict):
        """Wendet Yoast Meta-Felder auf einen Post an.

        Yoast speichert seine Daten als post_meta. Ueber die REST API
        koennen diese als 'meta' Feld im Update gesetzt werden.
        """
        print(f"  Setze Yoast SEO Meta fuer {post_type} ID {post_id}")
        result = self.wp.update_yoast_meta(post_id, post_type, meta_dict)
        if result:
            print(f"  -> SEO Titel: {meta_dict.get('_yoast_wpseo_title', '')[:60]}")
            print(f"  -> Meta Desc: {meta_dict.get('_yoast_wpseo_metadesc', '')[:60]}...")
            print(f"  -> Focus KW: {meta_dict.get('_yoast_wpseo_focuskw', '')}")
        return result

    def _build_seo_title(self, title, content_type='page'):
        """Regelbasierte Notform der Titel-Systematik (lib/seo_titel.py).

        Der frueher angehaengte Markenzusatz („{Titel} | {Firmenname}")
        verbrauchte zwei Drittel des Snippets, ohne ein Keyword zu tragen — im
        Google-Titel entfaellt er deshalb. Wer einen formulierten Titel will,
        laesst ihn von `lib.seo_titel.erzeuge` bauen und uebergibt ihn als
        `seo_title`; hier entsteht die Fassung ohne Sprachmodell.
        """
        from lib.seo_titel import (PROFIL_PORTFOLIO, auf_wortgrenze, fallback,
                                   klassifiziere, max_laenge)

        art = content_type if content_type in ("page", "post", "portfolio") else "page"
        profil, thema, zusatz = klassifiziere(art, title)
        # Ohne Profil (Funktionsseite) oder ohne bekanntes Oberthema (Portfolio-
        # Eintrag ohne Kontext) bleibt der Seitentitel die ehrlichste Fassung.
        if not profil or (profil == PROFIL_PORTFOLIO and not thema):
            return auf_wortgrenze(title, max_laenge())
        return fallback(thema or title, profil, zusatz=zusatz, seitentitel=title)

    def _build_social_title(self, title, max_len=MAX_SOCIAL_TITEL):
        """Titel fuer OG/Twitter: Seitentitel mit Marke.

        Social-Vorschauen ranken nicht — dort zaehlen Wiedererkennung und der
        Ort. Gekuerzt wird an der Wortgrenze, nie mitten im Wort. Ist in der
        Markenkonfiguration kein Name hinterlegt, entfaellt auch der Trennstrich
        (sonst endet der Titel auf einem nackten „| ").
        """
        from lib.seo_titel import auf_wortgrenze

        marke = (SITE_NAME or "").strip()
        if not marke:
            return auf_wortgrenze(title, max_len)
        full_title = f"{title} | {marke}"
        if len(full_title) > max_len:
            title = auf_wortgrenze(title, max_len - len(f" | {marke}"))
            full_title = f"{title} | {marke}"
        return full_title

    def _build_meta_description(self, title, description=''):
        """Baut die Meta Description.

        Max. 155 Zeichen. Muss das Keyword enthalten.
        """
        if description:
            desc = description.strip()
        else:
            _city = brand.city()
            _person = brand.person_name()
            desc = (
                f"{title} - Dein {brand.get('company_title', 'Versicherungsmakler')} in {_city}. "
                f"Persoenliche Beratung und massgeschneiderte Loesungen. "
                f"{_person} beraet Dich gerne."
            )

        if len(desc) > 155:
            desc = desc[:152].rstrip() + '...'

        return desc

    def _derive_focus_keyword(self, title):
        """Leitet das Focus Keyword aus dem Titel ab.

        Entfernt Ortsangaben und nimmt den Kern-Begriff.
        """
        keyword = title.lower()
        # Entferne gaengige Ortsangaben
        for place in brand.get("seo.regional_keywords_to_remove", []):
            keyword = keyword.replace(place, '').strip()

        # Entferne fuehrende/folgende Bindestriche und Leerzeichen
        keyword = keyword.strip(' -')

        # Wenn nach Entfernung nichts uebrig, nutze den vollen Titel
        if not keyword:
            keyword = title.lower()

        return keyword

    def _build_canonical(self, slug):
        """Baut die Canonical URL."""
        if slug:
            return f"{SITE_URL}/{slug}/"
        return ''

    def generate_schema_markup(self, title, description, post_type='page'):
        """Generiert Schema.org JSON-LD Markup (optional, Yoast macht das meist selbst).

        Kann als zusaetzliches Schema in den Content eingebettet werden.
        """
        schema = {
            "@context": "https://schema.org",
            "@type": "WebPage" if post_type == 'page' else "Article",
            "name": title,
            "description": description[:155] if description else '',
            "publisher": {
                "@type": "LocalBusiness",
                "name": SITE_NAME,
                "address": {
                    "@type": "PostalAddress",
                    "addressLocality": brand.city(),
                    "addressRegion": brand.get("state", ""),
                    "addressCountry": brand.get("country", "DE")
                }
            }
        }
        return schema
