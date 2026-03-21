"""Bild-Upload nach WordPress mit korrektem Dateinamen und Alt-Tag."""

import os
from slugify import slugify
from .constants import ALT_SUFFIX


class MediaUploader:
    """Laedt Bilder nach WordPress hoch und setzt Metadaten."""

    def __init__(self, wp_client):
        self.wp = wp_client

    def upload_and_set_featured(self, file_path, title, post_id=None, post_type='page'):
        """Laedt ein Bild hoch und setzt es optional als Featured Image.

        Args:
            file_path: Pfad zum Bild
            title: Seitentitel (fuer Alt-Tag und Title)
            post_id: WordPress Post-ID (optional, zum Setzen als Featured Image)
            post_type: 'page', 'post' oder 'portfolio'

        Returns:
            dict: WordPress Media-Objekt oder None
        """
        alt_text = f"{title} {ALT_SUFFIX}"
        title_text = alt_text
        caption = f"{title} - {ALT_SUFFIX}"
        description = f"Bild fuer die Seite '{title}' auf makler-willmann.de"

        media = self.wp.upload_media(
            file_path=file_path,
            alt_text=alt_text,
            title=title_text,
            caption=caption,
            description=description
        )

        if media and post_id:
            self._set_featured_image(post_id, media['id'], post_type)

        return media

    def _set_featured_image(self, post_id, media_id, post_type):
        """Setzt ein Bild als Featured Image eines Posts."""
        endpoint_map = {
            'page': 'pages',
            'post': 'posts',
            'portfolio': 'portfolio',
        }
        endpoint = endpoint_map.get(post_type, post_type)
        self.wp._request('POST', f'{endpoint}/{post_id}', json={
            'featured_media': media_id
        })
        print(f"  -> Featured Image gesetzt (Media ID: {media_id})")

    def upload_from_local(self, local_path, title, post_id=None, post_type='page'):
        """Laedt ein lokales Bild hoch (z.B. aus dem GDrive-Ordner).

        Das Bild wird vorher korrekt umbenannt und optimiert.
        """
        from .image_generator import optimize_local_image

        try:
            new_path, alt_text = optimize_local_image(local_path, title)
            return self.upload_and_set_featured(new_path, title, post_id, post_type)
        except Exception as e:
            print(f"  Fehler beim Verarbeiten von {local_path}: {e}")
            return None
