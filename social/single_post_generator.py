"""
Single-Post-Generator - Content-Generierung für Einzelposts.

Nutzt CampaignGenerator intern für die eigentliche Generierung
(carousel, single_image, reel_concept), damit kein Code dupliziert wird.
"""

import os

from social.brand_config import load_brand
from social.campaign_generator import CampaignGenerator
from social.single_post_manager import SinglePost


class SinglePostGenerator:
    """Generiert Content für einen Einzelpost (ohne Kampagne)."""

    def __init__(self):
        self._gen = CampaignGenerator()

    def generate(self, post: SinglePost, render_images: bool = True,
                 extra_info: str = None):
        """Generiert Content für einen Einzelpost.

        Args:
            post: SinglePost-Objekt mit Thema, Plattform, Typ
            render_images: Wenn False, nur Texte generieren
            extra_info: Zusaetzliche Hinweise fuer die Content-Generierung
        """
        post_type = post.post_type
        platform = post.platform
        brand = load_brand(post.brand_id)
        topic = post.topic
        output_dir = post.post_dir

        os.makedirs(output_dir, exist_ok=True)

        post.status = "generating"
        post.save()

        try:
            if post_type == "carousel":
                self._gen._generate_carousel(
                    topic, platform, brand, "", output_dir,
                    render_images=render_images,
                )
            elif post_type == "single_image":
                self._gen._generate_single_image(
                    topic, platform, brand, "", output_dir,
                    render_images=render_images,
                )
            elif post_type == "reel_concept":
                self._gen._generate_reel(
                    topic, platform, brand, "", output_dir,
                    render_images=render_images,
                    extra_info=extra_info,
                )

            post.status = "generated"
            post.save()

        except Exception as e:
            post.status = "created"
            post.save()
            raise
