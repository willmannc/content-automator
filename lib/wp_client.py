"""WordPress REST API Client"""

import os
import json
import time
import requests
from requests.auth import HTTPBasicAuth
from dotenv import load_dotenv


class WPClient:
    """Client fuer die WordPress REST API mit Application Password Auth."""

    def __init__(self, config_path=None):
        if config_path:
            load_dotenv(config_path)
        else:
            load_dotenv(os.path.join(os.path.dirname(__file__), '..', '.env'))

        self.site_url = (os.getenv('WORDPRESS_URL') or os.getenv('WP_SITE_URL', '')).rstrip('/')
        self.username = os.getenv('WORDPRESS_USER') or os.getenv('WP_USERNAME', '')
        self.app_password = os.getenv('WORDPRESS_APP_PASSWORD') or os.getenv('WP_APP_PASSWORD', '')
        self.api_base = f"{self.site_url}/wp-json/wp/v2"
        self.auth = HTTPBasicAuth(self.username, self.app_password)
        self.session = requests.Session()
        self.session.auth = self.auth
        self.session.headers.update({
            'User-Agent': 'ContentAutomator/1.0',
        })
        self.dry_run = False
        self._theme = None

    def detect_theme(self):
        """Erkennt das aktive WordPress-Theme (gecacht)."""
        if self._theme is not None:
            return self._theme
        try:
            r = self.session.get(f"{self.site_url}/wp-json/wp/v2/themes", params={"status": "active"})
            if r.status_code == 200:
                themes = r.json()
                if themes:
                    self._theme = list(themes.keys())[0] if isinstance(themes, dict) else themes[0].get("stylesheet", "")
                    return self._theme
        except Exception:
            pass
        self._theme = ""
        return self._theme

    def uses_enfold(self):
        """True wenn das Enfold/Flavor Theme aktiv ist."""
        theme = self.detect_theme()
        return "enfold" in theme.lower() or "flavor" in theme.lower()

    def test_connection(self):
        """Teste die Verbindung zur WordPress REST API inkl. Schreibrechte."""
        try:
            # 1. Grundverbindung testen
            resp = self.session.get(
                f"{self.site_url}/wp-json/",
                timeout=15
            )
            if resp.status_code != 200:
                print(f"Fehler: HTTP {resp.status_code}")
                print(resp.text[:500])
                return False

            data = resp.json()
            print(f"Verbindung OK: {data.get('name', 'Unbekannt')}")
            print(f"URL: {data.get('url', '')}")

            # 2. Authentifizierung + Berechtigungen pruefen
            user_resp = self.session.get(
                f"{self.api_base}/users/me?context=edit",
                timeout=15
            )
            if user_resp.status_code == 200:
                user = user_resp.json()
                roles = user.get('roles', [])
                caps = user.get('capabilities', {})
                print(f"Benutzer: {user.get('name', '?')} (Rollen: {', '.join(roles)})")

                # Pruefen ob der Benutzer Inhalte erstellen darf
                can_publish = caps.get('publish_pages', False) or caps.get('publish_posts', False)
                can_upload = caps.get('upload_files', False)
                if not can_publish:
                    print("WARNUNG: Benutzer hat KEINE Schreibrechte (publish_pages/publish_posts)!")
                    print("  -> Bitte Benutzerrolle auf 'Administrator' setzen.")
                    return False
                if not can_upload:
                    print("WARNUNG: Benutzer hat KEINE Upload-Rechte (upload_files)!")
                    return False

                print(f"Berechtigungen: OK (publish + upload)")
            elif user_resp.status_code == 401:
                print("FEHLER: Authentifizierung fehlgeschlagen!")
                print("  -> Pruefe WP_USERNAME und WP_APP_PASSWORD in config.env")
                return False
            else:
                print(f"Warnung: Konnte Berechtigungen nicht pruefen (HTTP {user_resp.status_code})")

            return True
        except requests.exceptions.RequestException as e:
            print(f"Verbindungsfehler: {e}")
            return False

    def _request(self, method, endpoint, base_url=None, **kwargs):
        """Interne Methode fuer API-Requests mit Retry-Logik.

        Args:
            method: HTTP-Methode (GET, POST, etc.)
            endpoint: API-Endpunkt (relativ zur base_url)
            base_url: Basis-URL (default: self.api_base = wp-json/wp/v2)
        """
        base = base_url or self.api_base
        url = f"{base}/{endpoint}"
        kwargs.pop('auth', None)
        kwargs.setdefault('timeout', 60)

        if self.dry_run and method != 'GET':
            print(f"[DRY RUN] {method} {url}")
            if 'json' in kwargs:
                print(f"  Daten: {json.dumps(kwargs['json'], indent=2, ensure_ascii=False)[:500]}")
            return {'id': 0, 'link': f'{self.site_url}/dry-run', '_dry_run': True}

        for attempt in range(3):
            try:
                resp = self.session.request(method, url, **kwargs)

                if resp.status_code in (200, 201):
                    return resp.json()

                if resp.status_code == 429:
                    wait = int(resp.headers.get('Retry-After', 5))
                    print(f"  Rate limit, warte {wait}s...")
                    time.sleep(wait)
                    continue

                print(f"  API-Fehler: HTTP {resp.status_code}")
                print(f"  {resp.text[:300]}")
                if attempt < 2:
                    time.sleep(2)
                    continue
                return None

            except requests.exceptions.RequestException as e:
                print(f"  Request-Fehler (Versuch {attempt + 1}): {e}")
                if attempt < 2:
                    time.sleep(2)
                    continue
                return None

        return None

    # --- Seiten (Pages) ---

    def create_page(self, title, content, slug=None, status='draft',
                    parent=0, featured_media=0, meta=None, excerpt=None):
        """Erstellt eine WordPress-Seite."""
        data = {
            'title': title,
            'content': content,
            'status': status,
            'parent': parent,
        }
        if slug:
            data['slug'] = slug
        if featured_media:
            data['featured_media'] = featured_media
        alb_meta = {'_aviaLayoutBuilder_active': 'active',
                    '_aviaLayoutBuilderCleanData': content}
        if meta:
            alb_meta.update(meta)
        data['meta'] = alb_meta
        if excerpt:
            data['excerpt'] = excerpt

        print(f"Erstelle Seite: {title}")
        result = self._request('POST', 'pages', json=data)
        if result:
            print(f"  -> ID: {result.get('id')}, URL: {result.get('link')}")
        return result

    def update_page(self, page_id, **data):
        """Aktualisiert eine bestehende Seite.

        Wenn 'content' gesetzt wird, wird _aviaLayoutBuilderCleanData automatisch
        auf denselben Wert gesetzt, damit der Enfold ALB-Editor die Änderungen sieht.
        """
        if 'content' in data:
            meta = data.setdefault('meta', {})
            if '_aviaLayoutBuilderCleanData' not in meta:
                meta['_aviaLayoutBuilderCleanData'] = data['content']
        return self._request('POST', f'pages/{page_id}', json=data)

    def get_pages(self, per_page=100, **params):
        """Listet Seiten auf."""
        params['per_page'] = per_page
        return self._request('GET', 'pages', params=params)

    # --- Beitraege (Posts) ---

    def create_post(self, title, content, slug=None, status='draft',
                    categories=None, tags=None, featured_media=0,
                    excerpt='', meta=None):
        """Erstellt einen WordPress-Beitrag."""
        data = {
            'title': title,
            'content': content,
            'status': status,
            'excerpt': excerpt,
        }
        if slug:
            data['slug'] = slug
        if categories:
            data['categories'] = categories
        if tags:
            data['tags'] = tags
        if featured_media:
            data['featured_media'] = featured_media
        alb_meta = {'_aviaLayoutBuilder_active': 'active',
                    '_aviaLayoutBuilderCleanData': content}
        if meta:
            alb_meta.update(meta)
        data['meta'] = alb_meta

        print(f"Erstelle Beitrag: {title}")
        result = self._request('POST', 'posts', json=data)
        if result:
            print(f"  -> ID: {result.get('id')}, URL: {result.get('link')}")
        return result

    def update_post(self, post_id, **data):
        """Aktualisiert einen bestehenden Beitrag.

        Wenn 'content' gesetzt wird, wird _aviaLayoutBuilderCleanData automatisch
        auf denselben Wert gesetzt, damit der Enfold ALB-Editor die Änderungen sieht.
        """
        if 'content' in data:
            meta = data.setdefault('meta', {})
            if '_aviaLayoutBuilderCleanData' not in meta:
                meta['_aviaLayoutBuilderCleanData'] = data['content']
        return self._request('POST', f'posts/{post_id}', json=data)

    # --- Portfolio (Custom Post Type) ---

    def create_portfolio(self, title, content, slug=None, status='draft',
                         featured_media=0, meta=None, portfolio_categories=None,
                         excerpt=None):
        """Erstellt einen Portfolio-Eintrag (Enfold CPT 'portfolio')."""
        data = {
            'title': title,
            'content': content,
            'status': status,
        }
        if slug:
            data['slug'] = slug
        if featured_media:
            data['featured_media'] = featured_media
        alb_meta = {'_aviaLayoutBuilder_active': 'active',
                    '_aviaLayoutBuilderCleanData': content}
        if meta:
            alb_meta.update(meta)
        data['meta'] = alb_meta
        if portfolio_categories:
            data['portfolio_entries'] = portfolio_categories
        if excerpt:
            data['excerpt'] = excerpt

        print(f"Erstelle Portfolio-Eintrag: {title}")
        result = self._request('POST', 'portfolio', json=data)
        if result:
            print(f"  -> ID: {result.get('id')}, URL: {result.get('link')}")
        return result

    # --- Medien ---

    def upload_media(self, file_path, alt_text='', title='', caption='', description=''):
        """Laedt ein Bild in die WordPress-Medienbibliothek hoch."""
        filename = os.path.basename(file_path)
        mime_type = 'image/jpeg'
        if filename.endswith('.png'):
            mime_type = 'image/png'
        elif filename.endswith('.webp'):
            mime_type = 'image/webp'

        if self.dry_run:
            print(f"[DRY RUN] Upload: {filename}")
            return {'id': 0, 'source_url': f'{self.site_url}/dry-run/{filename}', '_dry_run': True}

        with open(file_path, 'rb') as f:
            headers = {
                'Content-Disposition': f'attachment; filename="{filename}"',
                'Content-Type': mime_type,
            }
            print(f"  Lade Bild hoch: {filename}")
            resp = self.session.post(
                f"{self.api_base}/media",
                headers=headers,
                data=f,
                timeout=60
            )

        if resp.status_code in (200, 201):
            media = resp.json()
            media_id = media['id']

            update_data = {}
            if alt_text:
                update_data['alt_text'] = alt_text
            if title:
                update_data['title'] = title
            if caption:
                update_data['caption'] = caption
            if description:
                update_data['description'] = description

            if update_data:
                self._request('POST', f'media/{media_id}', json=update_data)

            print(f"  -> Media ID: {media_id}, URL: {media.get('source_url')}")
            return media
        else:
            print(f"  Upload fehlgeschlagen: HTTP {resp.status_code}")
            print(f"  {resp.text[:300]}")
            return None

    # --- Kategorien & Tags ---

    def get_or_create_category(self, name, parent=0):
        """Holt eine Kategorie oder erstellt sie, wenn nicht vorhanden."""
        existing = self._request('GET', 'categories', params={'search': name, 'per_page': 100})
        if existing:
            for cat in existing:
                if cat['name'].lower() == name.lower():
                    return cat['id']

        result = self._request('POST', 'categories', json={'name': name, 'parent': parent})
        if result:
            return result['id']
        return None

    def get_or_create_tag(self, name):
        """Holt einen Tag oder erstellt ihn, wenn nicht vorhanden."""
        existing = self._request('GET', 'tags', params={'search': name, 'per_page': 100})
        if existing:
            for tag in existing:
                if tag['name'].lower() == name.lower():
                    return tag['id']

        result = self._request('POST', 'tags', json={'name': name})
        if result:
            return result['id']
        return None

    # --- Portfolio-Kategorien (Enfold Taxonomy: portfolio_entries) ---

    def get_portfolio_categories(self, per_page=100):
        """Listet alle Portfolio-Kategorien auf."""
        return self._request('GET', 'portfolio_entries', params={'per_page': per_page})

    def get_or_create_portfolio_category(self, name, slug=None):
        """Holt eine Portfolio-Kategorie oder erstellt sie.

        Returns:
            int: Term-ID der Kategorie oder None
        """
        existing = self._request('GET', 'portfolio_entries', params={
            'search': name, 'per_page': 100
        })
        if existing:
            for cat in existing:
                if cat['name'].lower() == name.lower():
                    print(f"  Portfolio-Kategorie existiert: {name} (ID {cat['id']})")
                    return cat['id']

        data = {'name': name}
        if slug:
            data['slug'] = slug

        print(f"  Erstelle Portfolio-Kategorie: {name}")
        result = self._request('POST', 'portfolio_entries', json=data)
        if result:
            print(f"  -> Kategorie-ID: {result['id']}")
            return result['id']
        return None

    # --- Enfold Custom Endpoints (Menues, Sidebars, Widgets) ---

    def _enfold_request(self, method, endpoint, **kwargs):
        """Request an die Custom Enfold REST Endpoints."""
        kwargs.setdefault('timeout', 30)
        return self._request(
            method, endpoint,
            base_url=f"{self.site_url}/wp-json/enfold/v1",
            **kwargs
        )

    def create_menu(self, menu_name, items):
        """Erstellt ein WordPress-Navigationsmenü mit Eintraegen.

        Nutzt die Standard WP REST API (WP 5.9+):
        - POST /wp-json/wp/v2/menus  (Menü erstellen)
        - POST /wp-json/wp/v2/menu-items  (Einträge hinzufügen)

        Args:
            menu_name: Name des Menues (z.B. "Wohngebaeude Info")
            items: Liste von dicts mit {title, url, position}

        Returns:
            dict: {menu_id, items_created} oder None
        """
        print(f"  Erstelle Navigationsmenü: {menu_name}")

        # 1. Menü erstellen via Standard WP REST API
        menu_result = self._request('POST', 'menus', json={
            'name': menu_name,
        })

        if not menu_result:
            print(f"  Fehler: Menü konnte nicht erstellt werden.")
            return None

        menu_id = menu_result.get('id')
        print(f"  -> Menü erstellt: ID {menu_id}")

        # 2. Menü-Einträge hinzufügen
        items_created = 0
        for item in sorted(items, key=lambda x: x.get('position', 0)):
            item_result = self._request('POST', 'menu-items', json={
                'title': item.get('title', ''),
                'url': item.get('url', ''),
                'menus': menu_id,
                'status': 'publish',
                'menu_order': item.get('position', 0),
                'type': 'custom',
            })
            if item_result:
                items_created += 1
            else:
                print(f"  Warnung: Menü-Eintrag '{item.get('title', '')}' konnte nicht erstellt werden.")

        print(f"  -> {items_created}/{len(items)} Menü-Einträge erstellt")
        return {'menu_id': menu_id, 'items_created': items_created}

    def create_sidebar(self, sidebar_name):
        """Registriert eine Enfold-Sidebar/Widget-Bereich.

        Versucht zuerst den Enfold Custom Endpoint, dann die WP Sidebars API.

        Args:
            sidebar_name: Name der Sidebar (z.B. "Wohngebaeude Sidebar")

        Returns:
            dict: {sidebar_id, name} oder None
        """
        print(f"  Erstelle Sidebar: {sidebar_name}")

        # Enfold Custom Endpoint
        result = self._enfold_request('POST', 'create-sidebar', json={
            'name': sidebar_name,
            'sidebar_name': sidebar_name,
        })
        if result and result.get('sidebar_id'):
            sid = result['sidebar_id']
            print(f"  -> Sidebar registriert: {sidebar_name} (ID: {sid})")
            return result

        # Prüfe ob Sidebar bereits existiert
        existing = self._request('GET', 'sidebars')
        if existing:
            for s in existing:
                if s.get('name', '').lower() == sidebar_name.lower():
                    print(f"  -> Sidebar existiert bereits: {s.get('id')}")
                    return {'sidebar_id': s['id'], 'name': s['name']}

        print(f"  Warnung: Sidebar konnte nicht erstellt werden")
        return None

    def add_menu_widget(self, sidebar_id, menu_id, widget_title=''):
        """Fuegt ein Navigationsmenü-Widget zu einer Sidebar hinzu.

        Nutzt die Standard WP Widgets REST API (POST /wp-json/wp/v2/widgets).

        Args:
            sidebar_id: ID der Sidebar (z.B. "haus-und-grundbesitzerhaftpflicht-sidebar")
            menu_id: ID des Navigationsmenüs (int)
            widget_title: Titel des Widgets (optional)

        Returns:
            dict oder None
        """
        print(f"  Füge Menü-Widget hinzu: Sidebar={sidebar_id}, Menü={menu_id}")
        result = self._request('POST', 'widgets', json={
            'id_base': 'nav_menu',
            'sidebar': sidebar_id,
            'instance': {
                'raw': {
                    'title': widget_title,
                    'nav_menu': int(menu_id),
                }
            },
            'status': 'publish',
        })
        if result:
            print(f"  -> Widget erstellt: {result.get('id')}")
        return result

    def set_portfolio_sidebar(self, portfolio_id, sidebar_id):
        """Weist einem Portfolio-Eintrag eine Sidebar zu (rechts).

        Setzt die Enfold post-meta Felder 'sidebar' und 'layout'.
        Erfordert register_post_meta('portfolio', 'sidebar', ...) in functions.php.

        Args:
            portfolio_id: WordPress Post-ID des Portfolios
            sidebar_id: Sidebar-ID (z.B. "haus-und-grundbesitzerhaftpflicht-sidebar")
        """
        return self._request('POST', f'portfolio/{portfolio_id}', json={
            'meta': {
                'sidebar': sidebar_id,
                'layout': 'sidebar_right',
            }
        })

    def update_portfolio(self, portfolio_id, **data):
        """Aktualisiert einen bestehenden Portfolio-Eintrag.

        Wenn 'content' gesetzt wird, wird _aviaLayoutBuilderCleanData automatisch
        auf denselben Wert gesetzt, damit der Enfold ALB-Editor die Änderungen sieht.
        """
        if 'content' in data:
            meta = data.setdefault('meta', {})
            if '_aviaLayoutBuilderCleanData' not in meta:
                meta['_aviaLayoutBuilderCleanData'] = data['content']
        return self._request('POST', f'portfolio/{portfolio_id}', json=data)

    # --- Yoast SEO Meta ---

    def update_yoast_meta(self, post_id, post_type, yoast_data):
        """Aktualisiert Yoast SEO Meta-Felder via REST API.

        yoast_data ist ein dict mit Yoast-Feldern, z.B.:
        {
            'yoast_wpseo_title': 'SEO Titel',
            'yoast_wpseo_metadesc': 'Meta Description',
            'yoast_wpseo_focuskw': 'Focus Keyword',
        }
        """
        endpoint_map = {
            'page': 'pages',
            'post': 'posts',
            'portfolio': 'portfolio',
        }
        endpoint = endpoint_map.get(post_type, post_type)
        return self._request('POST', f'{endpoint}/{post_id}', json={'meta': yoast_data})
