"""Yoast SEO Metadaten-Verwaltung fuer WordPress REST API."""

import json
from .constants import SITE_NAME, SITE_URL
from . import brand


def build_seo_title_cascade(title, variants=None, max_len=55):
    """Baut einen SEO-Titel mit Laengen-Kaskade.

    Probiert die Varianten der Reihe nach durch und nimmt die erste,
    die in max_len passt. Fallback: title allein.

    Args:
        title: Der Haupt-Titel (z.B. Spartenname oder Artikeltitel)
        variants: Liste von Format-Strings mit {title} Platzhalter.
                  Default: Standard-Branding-Varianten.
        max_len: Maximale Zeichenlaenge (default 55)

    Returns:
        str: SEO-Titel der in max_len passt
    """
    if variants is None:
        variants = [
            f"{title} | {brand.get('seo.title_suffix', SITE_NAME)}",
            f"{title} | {brand.get('company_title', 'Versicherungsmakler')} {brand.city()}",
            title,
        ]
    for variant in variants:
        if len(variant) <= max_len:
            return variant
    return title[:max_len]


class YoastSEO:
    """Generiert und setzt Yoast SEO Metadaten."""

    def __init__(self, wp_client):
        self.wp = wp_client

    def generate_meta(self, title, description='', focus_keyword='',
                      slug='', image_url='', content_type='page',
                      keyphrase_synonyms=None):
        """Generiert ein vollstaendiges Yoast SEO Meta-Dict.

        Args:
            title: Seitentitel
            description: Beschreibung des Inhalts (wird fuer Meta Desc. gekuerzt)
            focus_keyword: SEO Focus Keyword (wenn leer, wird aus Titel abgeleitet)
            slug: URL-Slug
            image_url: URL des Featured Images (fuer OG/Twitter)
            content_type: 'page', 'post' oder 'portfolio'

        Returns:
            dict: Yoast Meta-Felder
        """
        seo_title = self._build_seo_title(title)
        meta_desc = self._build_meta_description(title, description)
        keyword = focus_keyword or self._derive_focus_keyword(title)
        canonical = self._build_canonical(slug)

        meta = {
            # Basis SEO
            '_yoast_wpseo_title': seo_title,
            '_yoast_wpseo_metadesc': meta_desc,
            '_yoast_wpseo_focuskw': keyword,

            # Open Graph (Facebook, LinkedIn, etc.)
            '_yoast_wpseo_opengraph-title': seo_title,
            '_yoast_wpseo_opengraph-description': meta_desc,

            # Twitter Card
            '_yoast_wpseo_twitter-title': seo_title,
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

    def _build_seo_title(self, title):
        """Baut den SEO-Titel.

        Format: Seitentitel | Christian Willmann Versicherungsmakler Mannheim
        Max. 60 Zeichen empfohlen.
        """
        full_title = f"{title} | {SITE_NAME}"
        if len(full_title) > 65:
            # Kuerze den Seitentitel, behalte den Brand
            max_title_len = 65 - len(f" | {SITE_NAME}")
            title = title[:max_title_len].rstrip()
            full_title = f"{title} | {SITE_NAME}"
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
