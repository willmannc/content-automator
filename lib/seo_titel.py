"""SEO-Titel fuer alle Inhaltstypen — Sparte, Seitentyp, Artikel, Portfolio.

**Das Sprachmodell formuliert, eine deterministische Pruefung entscheidet.**
`pruefe()` kommt ohne LLM aus und ist der testbare Kern; `erzeuge()` haengt
Modell-Aufruf, eine Nachforderung und den Fallback darum. Erzeugt wird immer
etwas — nie "nichts".

Vier Profile, ein Unterschied — wo das Ortskeyword hingehoert:

    sparte      Leistungs-/Spartenseite   Thema + Ort + Nutzen  -> Ort ist Pflicht
    seitentyp   Zielgruppe/Branche        Thema + Zielgruppe    -> Ort verboten
    artikel     Blog-Beitrag/Themenseite  Thema + Nutzen        -> Ort nur mit Bezug
    portfolio   Leistungsmerkmal          Merkmal + Thema       -> Ort verboten

Der Sinn der Ortsregel: **eine Seite je Ortskeyword.** Die Spartenseite rankt
lokal, alles darunter bundesweit auf die Sachfrage — sonst machen sich die
eigenen Seiten Konkurrenz.

Ein Marken-Suffix („| Max Mustermann GmbH") wird nicht erzeugt: es kostet ein
Drittel des Snippets und traegt kein Keyword. Bestehende Titel mit Marke sind
deswegen nicht falsch — geprueft wird auf Nutzen, nicht auf Abwesenheit der Marke.

## Konfiguration (config/brand.yaml, Abschnitt `seo`)

Alles Kundenspezifische kommt aus der Markenkonfiguration; im Code steht keine
Stadt und kein Firmenname:

    seo.max_titel_laenge   Snippet-Grenze in Zeichen (Standard 60)
    seo.orte               Ortsnamen der Ortsregel; leer -> city + regional_cities
    seo.markenwoerter      zaehlen beim Nutzen-Test nicht; leer -> aus name,
                           person_name und company_title abgeleitet
    seo.begriff_endungen   Wortenden zusammengesetzter Fachbegriffe
                           (z. B. "versicherung" -> "Hausratversicherung" gilt
                           auch als "Hausrat" genannt)
    seo.abkuerzungen       gelaeufige Kurzformen, z. B. {Berufsunfaehigkeits-
                           versicherung: [BU]}
    seo.fuellwoerter       Vorsilben ohne Keyword-Wert („Teilnahme an einer
                           Hundeschule" -> „Hundeschule")
    seo.nutzen_sparte      Halbsaetze fuer den regelbasierten Rueckfall, je
    seo.nutzen_seitentyp   Profil eine Liste von lang nach kurz
    seo.nutzen_artikel
    seo.leistungswoerter   woran eine inhaltliche Seite erkennbar ist; leer ->
                           jede Seite gilt als Kandidat
    seo.funktionsseiten    zusaetzliche Wortmuster fuer Seiten, die nicht ranken
                           sollen (Formulare, Rechtstexte); ergaenzt die Standardliste
"""
from __future__ import annotations

import re
from dataclasses import dataclass, field
from functools import lru_cache

from lib import brand

PROFIL_SPARTE = "sparte"
PROFIL_SEITENTYP = "seitentyp"
PROFIL_ARTIKEL = "artikel"
PROFIL_PORTFOLIO = "portfolio"
PROFILE = (PROFIL_SPARTE, PROFIL_SEITENTYP, PROFIL_ARTIKEL, PROFIL_PORTFOLIO)

# Seiten, die nicht ranken sollen: Formulare, Antraege, Rechner, Rechtstexte,
# Tests. Branchenneutral — Kundenspezifisches kommt aus seo.funktionsseiten dazu.
_FUNKTIONSSEITEN_STANDARD = (
    "antrag", "antraege", "anfrage", "anmeldung", "buchung", "terminbuchung",
    "terminvereinbarung", "termin", "rueckruf", "rückruf", "kontakt",
    "datenerhebung", "vergleichsrechner", "rechner", "fragebogen", "warenkorb",
    "kasse", "checkout", "danke", "dankeschoen", "dankeschön", "impressum",
    "datenschutz", "datenschutzerklaerung", "widerruf", "agb", "sitemap",
    "cookie", "cookies", "login", "anmelden", "suche", "blog", "startseite",
    "home", "linktree", "links", "setup", "test", "demo", "newsletter",
)

# Woerter, die ein Thema nicht kennzeichnen — fuer den Themen-Test bei Artikeln.
_STOPP = {
    "eine", "einer", "eines", "einem", "einen", "dein", "deine", "deiner",
    "dieser", "diese", "dieses", "warum", "wenn", "wann", "was", "wie", "welche",
    "welcher", "wieso", "damit", "durch", "gegen", "ohne", "sich", "auch", "noch",
    "mehr", "nicht", "beim", "vom", "zum", "zur", "und", "oder", "aber",
}

# Woerter, auf denen kein gekuerzter Titel enden darf.
_BINDEWOERTER = {
    "und", "oder", "und/oder", "u", "bzw", "ggf", "inkl", "etc", "sowie", "mit",
    "ohne", "für", "fuer", "in", "im", "am", "an", "auf", "bei", "beim", "von",
    "vom", "zur", "zum", "der", "die", "das", "den", "dem", "des", "ein", "eine",
    "einer", "einem",
}

_PLATZHALTER = re.compile(r"%%[a-z_]+%%", re.IGNORECASE)

# Halbsaetze fuer den Rueckfall, von lang nach kurz — der erste, der in die
# Snippet-Grenze passt, gewinnt. Branchenneutral gehalten; wer eine eigene
# Tonlage will, setzt seo.nutzen_* in der Markenkonfiguration.
_NUTZEN_STANDARD = {
    PROFIL_SPARTE: ("Deine Möglichkeiten im Überblick", "Was Du wissen solltest",
                    "Gut beraten"),
    PROFIL_SEITENTYP: ("Darauf kommt es wirklich an", "Darauf kommt es an",
                       "Das ist zu beachten"),
    PROFIL_ARTIKEL: ("Das solltest Du wissen", "Darauf kommt es an", "Kurz erklärt"),
}


# ── Markenkonfiguration ──────────────────────────────────────────────────


@lru_cache(maxsize=1)
def max_laenge() -> int:
    """Snippet-Grenze. Google kappt bei rund 60 Zeichen."""
    return int(brand.get("seo.max_titel_laenge", 60) or 60)


@lru_cache(maxsize=1)
def orte() -> tuple:
    """Ortsnamen, die der Ortsregel unterliegen.

    Ohne eigene Liste die Stadt plus die Umlandorte aus der Markenkonfiguration —
    das ist genau der Kreis, um den die eigenen Seiten sonst konkurrieren.
    """
    eigene = brand.get("seo.orte", None)
    if eigene:
        return tuple(o for o in eigene if o)
    stadt = [brand.city()] if brand.city() else []
    return tuple(o for o in stadt + list(brand.get("regional_cities", []) or []) if o)


@lru_cache(maxsize=1)
def markenwoerter() -> frozenset:
    """Woerter, die beim Nutzen-Test nicht zaehlen.

    Ohne eigene Liste aus Firmenname, Personenname und Rollenbezeichnung
    abgeleitet: „Bootsversicherung Berlin - Makler Mustermann" traegt damit
    keinen Nutzen, „Bootsversicherung Berlin: Schutz bei Sturm" schon.
    """
    eigene = brand.get("seo.markenwoerter", None)
    if eigene:
        return frozenset(_norm(w) for w in eigene if w)
    quelle = " ".join(str(brand.get(k, "") or "") for k in
                      ("name", "person_name", "company_title"))
    return frozenset(w for w in _norm(quelle).split() if len(w) >= 2)


@lru_cache(maxsize=1)
def begriff_endungen() -> tuple:
    """Wortenden zusammengesetzter Fachbegriffe (z. B. „versicherung")."""
    return tuple(e.lower() for e in (brand.get("seo.begriff_endungen", []) or []) if e)


@lru_cache(maxsize=1)
def abkuerzungen() -> dict:
    """Gelaeufige Kurzformen: {normalisierter Begriff: (Kurzform, ...)}."""
    roh = brand.get("seo.abkuerzungen", {}) or {}
    return {_norm(k): tuple(v) if isinstance(v, (list, tuple)) else (v,)
            for k, v in roh.items()}


@lru_cache(maxsize=1)
def fuellwoerter() -> frozenset:
    """Woerter, die einen Fachbegriff einleiten, ohne ihn zu kennzeichnen.

    „Teilnahme an einer Hundeschule" soll als Hauptkeyword „Hundeschule"
    ergeben. Welche Vorsilben das sind, haengt an der Branche — deshalb
    konfigurierbar (`seo.fuellwoerter`), Bindewoerter gelten immer.
    """
    eigene = {w.lower() for w in (brand.get("seo.fuellwoerter", []) or []) if w}
    return frozenset(_BINDEWOERTER | eigene)


@lru_cache(maxsize=8)
def nutzen(profil: str) -> tuple:
    """Halbsaetze fuer den Rueckfall — je Profil, aus der Marke ueberschreibbar."""
    eigene = brand.get(f"seo.nutzen_{profil}", None)
    if eigene:
        return tuple(n for n in eigene if n)
    return _NUTZEN_STANDARD.get(profil, ())


@lru_cache(maxsize=1)
def leistungswoerter() -> tuple:
    """Woran eine inhaltliche Seite erkennbar ist. Leer = jede Seite zaehlt."""
    return tuple(w.lower() for w in (brand.get("seo.leistungswoerter", []) or []) if w)


@lru_cache(maxsize=1)
def _funktionsseiten_muster():
    zusatz = tuple(w for w in (brand.get("seo.funktionsseiten", []) or []) if w)
    woerter = "|".join(re.escape(w) for w in _FUNKTIONSSEITEN_STANDARD + zusatz)
    return re.compile(rf"(^|[-\s])({woerter})([-\s]|$)", re.IGNORECASE)


def _konfiguration_neu_laden() -> None:
    """Caches leeren — fuer Tests und Mandantenwechsel zur Laufzeit."""
    for f in (max_laenge, orte, markenwoerter, begriff_endungen, abkuerzungen,
              fuellwoerter, nutzen, leistungswoerter, _funktionsseiten_muster):
        f.cache_clear()


# ── Textbausteine ────────────────────────────────────────────────────────


def _norm(text: str) -> str:
    """Kleinschreibung ohne Satzzeichen — fuer Enthaltensein-Pruefungen."""
    return re.sub(r"[^\wäöüß]+", " ", (text or "").lower()).strip()


def auf_wortgrenze(text: str, grenze: int) -> str:
    """Kuerzt an der letzten Wortgrenze — nie mitten im Wort.

    Ein harter Schnitt (`text[:60]`) erzeugt Titel wie „… u. zulassung". Als
    Grenze zaehlt auch der Bindestrich oder Schraegstrich zusammengesetzter
    Begriffe; haengende Bindewoerter („Planung und/oder") fallen weg.
    """
    text = (text or "").strip()
    if grenze <= 0:
        return ""
    if len(text) <= grenze:
        return text
    schnitt = text[:grenze]
    stelle = max(schnitt.rfind(z) for z in " -–—/")
    gekuerzt = (schnitt[:stelle] if stelle > 0 else schnitt).rstrip(" -–—/,;:")
    while True:
        woerter = gekuerzt.split()
        if len(woerter) > 1 and woerter[-1].lower().strip("./,;:") in _BINDEWOERTER:
            gekuerzt = " ".join(woerter[:-1]).rstrip(" -–—/.,;:")
            continue
        return gekuerzt


def enthaelt_ort(text: str) -> bool:
    return bool(ort_im_titel(text))


def ort_im_titel(text: str, ort: str = "") -> str:
    """Der im Text genannte Ort — leer, wenn keiner drinsteht.

    Der Genitiv zaehlt mit („Berlins Starkregenkarten" ist ein Ortsbezug), die
    Ableitung dagegen nicht: „Berliner Testament" ist ein Fachbegriff, kein Ort.
    """
    for kandidat in ([ort] if ort else []) + list(orte()):
        if kandidat and re.search(rf"\b{re.escape(kandidat)}s?\b", text or "",
                                  re.IGNORECASE):
            return kandidat
    return ""


def thema_grundbegriff(thema: str) -> str:
    """Thema ohne Ortszusatz: „Hausratversicherung Berlin" -> „Hausratversicherung".

    Entfernt wird nur, was sicher ein Ort ist — ein Ableitungsfehler landet
    direkt im Titel.
    """
    text = thema or ""
    for ort in sorted(orte(), key=len, reverse=True):
        text = re.sub(rf"\b{re.escape(ort)}s?\b", " ", text, flags=re.IGNORECASE)
    return re.sub(r"\s{2,}", " ", text).strip(" -–—,;:")


def varianten(begriff: str) -> list:
    """Schreibweisen, unter denen ein Begriff als genannt gilt.

    Mit `seo.begriff_endungen = [versicherung]` gilt
    „Privathaftpflichtversicherung" auch als genannt, wenn im Titel
    „Privathaftpflicht" steht — sonst verwirft die Pruefung die kurzen, guten Titel.
    """
    voll = (begriff or "").strip()
    if not voll:
        return []
    raus = [voll]
    for endung in begriff_endungen():
        ohne = re.sub(rf"{re.escape(endung)}(?:en)?\b", "", voll,
                      flags=re.IGNORECASE).strip(" -–—")
        if ohne and _norm(ohne) != _norm(voll):
            raus.append(ohne)
            # Fugen-s abtragen („Berufsunfähigkeitsversicherung" ->
            # „Berufsunfähigkeit"), aber nur bei erkennbarer Nominalisierung:
            # aus „Hausversicherung" wuerde sonst ein „Hau", das per
            # Teilstring-Vergleich ueberall anschlaegt.
            if re.search(r"(keit|ung|ion|tät|heit|schaft)s$", ohne, re.IGNORECASE):
                raus.append(ohne[:-1])
    for form in list(raus):
        raus.extend(abkuerzungen().get(_norm(form), ()))
    return raus


def nennt(titel: str, begriff: str) -> bool:
    """Kommt der Begriff (in einer seiner Schreibweisen) im Titel vor?"""
    ziel = _norm(titel)
    return any(_norm(v) and _norm(v) in ziel for v in varianten(begriff))


def kurzform(begriff: str) -> str:
    """Hauptkeyword eines Begriffs: „Teilnahme an einer Hundeschule" -> „Hundeschule"."""
    woerter = (begriff or "").strip().split()
    while woerter and woerter[0].lower().strip(" -–—,;:") in fuellwoerter():
        woerter.pop(0)
    return (" ".join(woerter) or (begriff or "")).strip(" -–—,;:")


def hat_nutzenteil(titel: str, kernbegriffe) -> bool:
    """Steht im Titel mehr als Keyword, Ort und Marke?

    „Hausratversicherung Berlin" faellt hier durch, „Hausratversicherung Berlin -
    Makler Mustermann" ebenfalls (Marke zaehlt nicht), „Hausratversicherung
    Berlin: Schutz bei Einbruch" besteht.
    """
    rest = _norm(titel)
    for begriff in kernbegriffe:
        for v in varianten(begriff):
            rest = rest.replace(_norm(v), " ")
    marken = markenwoerter()
    woerter = [w for w in rest.split() if len(w) >= 3 and w not in marken]
    return len(woerter) >= 2


def _kernwoerter(text: str) -> set:
    """Wortstaemme der bedeutungstragenden Woerter — fuer den Themen-Test.

    Auf sechs Zeichen gestutzt, damit Beugung und Numerus nicht auseinanderfallen:
    „Instrumente" und „Instrument" sind dasselbe Thema.
    """
    return {w[:6] for w in _norm(text).split() if len(w) >= 5 and w not in _STOPP}


def _sichtbar(html_text: str, zeichen: int = 400) -> str:
    """Anfang des Fliesstexts — dort steht, wovon der Beitrag handelt."""
    text = re.sub(r"\[[^\]]*\]", " ", html_text or "")          # ALB-Shortcodes
    text = re.sub(r"<[^>]+>", " ", text)
    return re.sub(r"\s{2,}", " ", text).strip()[:zeichen]


def _abgeschnitten(titel: str, seitentitel: str) -> bool:
    """Ist der Titel nur der abgeschnittene Seitentitel?

    Eine Kaskade, die mit `titel[:55]` endet, erzeugt Titel wie „… auf der
    Straße stressig w". Wortweise verglichen, weil der Schnitt mitten im Wort
    liegt: alle Woerter bis auf das letzte muessen gleich sein, das letzte ein
    Anfang seines Gegenstuecks.
    """
    a, b = _norm(titel).split(), _norm(seitentitel).split()
    if not a or not b or len(a) > len(b) or a == b:
        return False
    if a[:-1] != b[:len(a) - 1]:
        return False
    return b[len(a) - 1].startswith(a[-1])


def saeubere(titel: str) -> str:
    """Unsichtbare Zeichen raus, Leerraum normalisieren.

    Beitragstitel tragen weiche Trennstriche („Verkehrs­rechtsschutz"). Im
    Snippet sind sie unsichtbar, im Keyword stehen sie mitten im Wort.
    """
    text = re.sub(r"[\u00ad\u200b\u200c\u200d\ufeff]", "", titel or "")
    return re.sub(r"\s{2,}", " ", text).strip()


# ── Einordnung ───────────────────────────────────────────────────────────


def ist_funktionsseite(titel: str, slug: str = "") -> bool:
    """Formular-, Antrags-, Rechner- oder Rechtsseite — bleibt unangetastet."""
    muster = _funktionsseiten_muster()
    return bool(muster.search(slug or "") or muster.search(titel or ""))


def hat_leistungsbezug(titel: str, slug: str = "") -> bool:
    """Inhaltliche Seite? Ohne konfigurierte Leistungswoerter gilt jede."""
    woerter = leistungswoerter()
    if not woerter:
        return True
    text = f"{titel} {slug}".lower()
    return any(w in text for w in woerter)


def ist_markenseite(titel: str) -> bool:
    """Standort-/Markenseite („Max Mustermann GmbH Potsdam").

    Bleibt aussen vor: der Titel besteht ausser dem Ort nur aus dem Namen, ein
    Nutzenteil passt daneben nicht mehr ins Snippet, und diese Seiten sind
    handgepflegt.
    """
    rest = _norm(titel)
    ort = ort_im_titel(titel)
    if ort:
        rest = rest.replace(_norm(ort), " ")
    woerter = [w for w in rest.split() if len(w) >= 2]
    return bool(woerter) and all(w in markenwoerter() for w in woerter)


def zielgruppe_aus_titel(titel: str) -> str:
    """Zielgruppe/Branche einer Unterseite: der Teil hinter „für"."""
    treffer = re.search(r"\bfür\s+(.+)$", titel or "", re.IGNORECASE)
    if not treffer:
        return ""
    return re.sub(r"\s*\([^)]*\)\s*$", "", treffer.group(1)).strip()


def klassifiziere(art: str, titel: str, slug: str = "", eltern_titel: str = "",
                  eltern_slug: str = "") -> tuple:
    """Profil eines Inhalts bestimmen.

    Args:
        art: 'page', 'post' oder 'portfolio'.
        titel, slug: der Inhalt selbst.
        eltern_titel, eltern_slug: die WP-Elternseite (nur bei 'page' relevant).

    Returns:
        (profil, thema, zusatz) — profil leer, wenn der Inhalt auszulassen ist.
    """
    if art == "portfolio":
        return (PROFIL_PORTFOLIO, "", titel)
    if art == "post":
        return (PROFIL_ARTIKEL, titel, "")

    if ist_funktionsseite(titel, slug) or not hat_leistungsbezug(titel, slug):
        return ("", "", "")
    if ist_markenseite(titel):
        return ("", "", "")

    ziel = zielgruppe_aus_titel(titel)
    if eltern_titel and ziel and not ist_funktionsseite(eltern_titel, eltern_slug):
        # Das Thema kommt von der Elternseite, sofern die eine Leistungsseite
        # ist — sonst vom eigenen Titel bis zum „für" („Versicherungen für X").
        thema = (eltern_titel if hat_leistungsbezug(eltern_titel, eltern_slug)
                 else re.split(r"\s+für\s+", titel, maxsplit=1)[0])
        return (PROFIL_SEITENTYP, thema_grundbegriff(thema), ziel)

    # Der Ort entscheidet: nur die Seite, die ihn schon traegt, rankt lokal.
    # Alt-Seiten ohne Ort bekommen deshalb keinen dazu.
    ort = ort_im_titel(titel) or ort_im_titel((slug or "").replace("-", " "))
    if ort:
        # Steht der Ort nur im Slug, muss er ins Thema — sonst kennt ihn weder
        # die Pruefung noch das Modell.
        return (PROFIL_SPARTE, titel if ort_im_titel(titel) else f"{titel} {ort}", "")
    return (PROFIL_ARTIKEL, titel, "")


# ── Pruefung, Rueckfall, Erzeugung ───────────────────────────────────────


@dataclass
class Titel:
    """Ergebnis der Titelbildung."""
    text: str = ""
    warnungen: list = field(default_factory=list)
    aus_fallback: bool = False
    modell_fehler: bool = False     # kein einziger Vorschlag erhalten (API-Aussetzer)

    @property
    def ok(self) -> bool:
        return not self.warnungen


def _ort_unerlaubt(titel: str, bezug: str) -> bool:
    """Ort im SEO-Titel, obwohl die Seite selbst keinen Ortsbezug hat?

    Ein Beitrag ueber „Berlins Starkregenkarten" ist regional — dort gehoert der
    Ort in den Titel. Ein Ort, den nur der SEO-Titel traegt, macht dagegen der
    Spartenseite Konkurrenz. Massstab ist der eigene Seitentitel, nicht das
    Thema darueber: das traegt den Ort ohnehin.
    """
    return enthaelt_ort(titel) and not enthaelt_ort(bezug)


def pruefe(titel: str, thema: str, profil: str, ort: str = "",
           zusatz: str = "", seitentitel: str = "", kontext: str = "") -> list:
    """Invarianten je Profil. Gibt eine Liste von Verstoessen (leer = in Ordnung).

    Args:
        titel: der zu pruefende SEO-Titel.
        thema: Sparte/Oberthema (bzw. das Artikelthema beim Profil 'artikel').
        profil: eines aus PROFILE.
        ort: erwarteter Ort — nur beim Profil 'sparte' Pflicht.
        zusatz: Zielgruppe/Branche ('seitentyp') bzw. Fachbegriff ('portfolio').
        seitentitel: WP-Titel, um abgeschnittene Alt-Titel zu erkennen.
        kontext: Seitentext. Nur beim Profil 'artikel' benutzt — Wortspiel-Titel
            („Gutes Rad ist teuer") nennen ihr Thema nicht selbst.
    """
    titel = (titel or "").strip()
    if not titel:
        return ["fehlt"]

    verstoesse = []
    if len(titel) > max_laenge():
        verstoesse.append(f"zu lang ({len(titel)} Zeichen, erlaubt {max_laenge()})")
    if _PLATZHALTER.search(titel):
        verstoesse.append("nutzt noch eine Yoast-Platzhaltervorlage")
    if seitentitel and _abgeschnitten(titel, seitentitel):
        verstoesse.append("ist der abgeschnittene Seitentitel")

    grund = thema_grundbegriff(thema)

    if profil == PROFIL_SPARTE:
        erwartet = ort or ort_im_titel(thema)
        if erwartet and not ort_im_titel(titel, erwartet):
            verstoesse.append(f"nennt den Ort „{erwartet}“ nicht")
        if grund and not nennt(titel, grund):
            verstoesse.append(f"nennt das Thema „{grund}“ nicht")
        if not hat_nutzenteil(titel, [grund, erwartet]):
            verstoesse.append("nur Keyword und Ort — kein Nutzen für den Klick")

    elif profil == PROFIL_SEITENTYP:
        if _ort_unerlaubt(titel, seitentitel):
            verstoesse.append("enthält einen Ortsnamen (gehört zur Spartenseite)")
        if grund and not nennt(titel, grund):
            verstoesse.append(f"nennt das Thema „{grund}“ nicht")
        if zusatz and not nennt(titel, kurzform(zusatz)):
            verstoesse.append(f"nennt „{zusatz}“ nicht")
        if not hat_nutzenteil(titel, [grund, zusatz]):
            verstoesse.append("nur Keywords — kein Nutzen für den Klick")

    elif profil == PROFIL_ARTIKEL:
        if _ort_unerlaubt(titel, seitentitel or thema):
            verstoesse.append("enthält einen Ortsnamen (gehört zur Spartenseite)")
        kern = _kernwoerter(thema) | _kernwoerter(_sichtbar(kontext))
        if kern and not (kern & _kernwoerter(titel)):
            verstoesse.append("nennt das Thema des Beitrags nicht")
        if len([w for w in _norm(titel).split() if len(w) >= 3]) < 4:
            verstoesse.append("zu knapp — trägt keine Suchintention")

    elif profil == PROFIL_PORTFOLIO:
        # Leistungsmerkmal-Seiten ranken bundesweit auf die Leistungsfrage; der
        # Ortsbezug entsteht ueber den internen Link zur Spartenseite.
        if enthaelt_ort(titel):
            verstoesse.append("enthält einen Ortsnamen (gehört zur Spartenseite)")
        if grund and not nennt(titel, grund):
            verstoesse.append(f"nennt das Thema „{grund}“ nicht")

    else:
        verstoesse.append(f"unbekanntes Profil „{profil}“")

    return verstoesse


def fallback(thema: str, profil: str, ort: str = "", zusatz: str = "",
             seitentitel: str = "") -> str:
    """Regelbasierte Notform, wenn das Modell die Vorgaben zweimal verfehlt."""
    grenze = max_laenge()
    grund = thema_grundbegriff(thema)

    if profil == PROFIL_SPARTE:
        erwartet = ort or ort_im_titel(thema) or ""
        kopf = f"{grund} {erwartet}".strip()
        halbsaetze = nutzen(PROFIL_SPARTE)
        for satz in halbsaetze:
            if len(f"{kopf}: {satz}") <= grenze:
                return f"{kopf}: {satz}"
        # Selbst die kuerzeste Nutzenform passt nicht -> Thema kuerzen, Ort behalten.
        kurzester = halbsaetze[-1] if halbsaetze else ""
        rest = grenze - len(f" {erwartet}: {kurzester}")
        kurz = auf_wortgrenze(grund, rest) if rest >= 8 else ""
        return (f"{kurz} {erwartet}: {kurzester}" if kurz
                else auf_wortgrenze(kopf, grenze))

    if profil == PROFIL_SEITENTYP:
        ziel = kurzform(zusatz) or zusatz
        for begriff in varianten(grund)[::-1]:      # kuerzeste Schreibweise zuerst
            kopf = f"{begriff} für {ziel}".strip()
            for satz in nutzen(PROFIL_SEITENTYP):
                if len(f"{kopf}: {satz}") <= grenze:
                    return f"{kopf}: {satz}"
        return auf_wortgrenze(f"{grund} für {ziel}", grenze)

    if profil == PROFIL_PORTFOLIO:
        kurz = kurzform(zusatz or seitentitel)
        # Ist der Fachbegriff selbst das Thema (falsch durchgereichter Kontext),
        # waere jede Kombination eine Dopplung.
        if not grund or _norm(kurz) == _norm(grund):
            return auf_wortgrenze(kurz or grund, grenze)
        for kandidat in (f"{kurz}: Das leistet die {grund}", f"{kurz}: {grund}"):
            if len(kandidat) <= grenze:
                return kandidat
        # Das Thema MUSS drinbleiben (sonst faellt der Rueckfall durch die eigene
        # Pruefung) — gekuerzt wird deshalb der Fachbegriff.
        rest = grenze - len(f": {grund}")
        gekuerzt = auf_wortgrenze(kurz, rest) if rest >= 8 else ""
        return f"{gekuerzt}: {grund}" if gekuerzt else auf_wortgrenze(grund, grenze)

    # Artikel: das Thema aus dem Beitragstitel plus ein abschliessender Halbsatz.
    # Den Titel bloss zu kuerzen scheidet aus — ein abgeschnittener Seitentitel
    # faellt durch die eigene Pruefung und waere nie schreibbar.
    voll = (seitentitel or thema or "").strip()
    kopf = re.split(r"\s*[:–—]\s*", voll, maxsplit=1)[0].strip() or voll
    for satz in nutzen(PROFIL_ARTIKEL):
        gekuerzt = auf_wortgrenze(kopf, grenze - len(f": {satz}"))
        if len(gekuerzt) >= 12:
            return f"{gekuerzt}: {satz}"
    return auf_wortgrenze(voll, grenze)


def _prompt(thema: str, profil: str, kontext: str, ort: str, zusatz: str,
            seitentitel: str, nachbesserung: list | None) -> str:
    grund = thema_grundbegriff(thema)
    stadt = ort or brand.city() or ""
    kopf = "Du formulierst den SEO-Titel (Yoast) für eine Seite.\n\n"
    regeln = [
        f"höchstens {max_laenge()} Zeichen — das ist hart, nicht ungefähr",
        "Du-Ansprache, keine Werbefloskeln",
        "kein Firmenname und kein Marken-Zusatz am Ende",
        "keine erfundenen Abkürzungen — lieber ein Wort weglassen",
    ]

    if profil == PROFIL_SPARTE:
        kopf += f"Die Seite ist die Leistungsseite zu „{grund}“ für {stadt}.\n"
        regeln += [
            f"nennt „{grund}“ UND den Ort „{stadt}“",
            "nach dem Keyword folgt ein Nutzen oder eine Frage — nicht nur das Keyword",
        ]
        muster = f"{grund} {stadt}: Schutz, der zu Dir passt"
    elif profil == PROFIL_SEITENTYP:
        kopf += (f"Die Seite behandelt „{grund}“ speziell für „{zusatz}“ und hängt "
                 f"unter der Hauptseite zum Thema.\n")
        regeln += [
            f"nennt „{grund}“ (Kurzform erlaubt) UND „{zusatz}“",
            "KEIN Ortsname — der Ort gehört der Hauptseite",
            "nach den Keywords folgt ein Nutzen oder eine Frage",
        ]
        muster = f"{grund} für {zusatz}: Darauf kommt es an"
    elif profil == PROFIL_PORTFOLIO:
        kopf += (f"Die Seite erklärt das Leistungsmerkmal „{zusatz or seitentitel}“ "
                 f"aus dem Bereich „{grund}“.\n")
        regeln += [
            f"nennt „{grund}“ — sonst fehlt der fachliche Zusammenhang",
            "KEIN Ortsname — die Seite soll bundesweit auf die Leistungsfrage ranken",
            "als Frage oder Nutzenversprechen",
        ]
        muster = f"{kurzform(zusatz or seitentitel)}: Was leistet die {grund}?"
    elif profil == PROFIL_ARTIKEL:
        kopf += (f"Die Seite ist ein Ratgeber-Beitrag bzw. eine Themenseite mit dem "
                 f"Titel „{seitentitel or thema}“.\n")
        regeln += [
            "nennt das Thema beim Namen",
            ("nenne den Ort nur, wenn er im Seitentitel steht — sonst macht die Seite "
             "der Hauptseite zum Thema Konkurrenz"),
            "als Frage oder Nutzenversprechen, kein abgeschnittener Seitentitel",
        ]
        muster = "Thema 2026: Was kostet Dich das wirklich?"
    else:
        kopf += f"Die Seite behandelt „{thema}“.\n"
        muster = ""

    text = kopf + "\nREGELN (alle verbindlich):\n"
    text += "".join(f"- {r}\n" for r in regeln)
    if muster:
        text += f"Muster: „{muster}“\n"
    if kontext:
        text += f"\nWorum es auf der Seite geht:\n{_sichtbar(kontext, 800)}\n"
    if nachbesserung:
        text += ("\nDein letzter Vorschlag hat diese Vorgaben verfehlt:\n"
                 + "".join(f"- {f}\n" for f in nachbesserung)
                 + "Korrigiere genau das.\n")
    return text + "\nAntworte NUR mit einer Zeile:\nTITEL: ...\n"


def _parse(antwort: str) -> str:
    for zeile in (antwort or "").splitlines():
        treffer = re.match(r"\s*TITEL\s*:\s*(.+)$", zeile, re.IGNORECASE)
        if treffer:
            return treffer.group(1).strip().strip('"„“\'')
    return ""


def erzeuge(writer, thema: str, profil: str, kontext: str = "", ort: str = "",
            zusatz: str = "", seitentitel: str = "") -> Titel:
    """SEO-Titel erzeugen: Modell formulieren lassen, Vorgaben durchsetzen.

    Args:
        writer: ContentWriter (nur `_generate_with_retry` wird benutzt).
        thema: Sparte/Oberthema bzw. Artikelthema.
        profil: eines aus PROFILE.
        kontext: Seitentext, damit der Titel zum Inhalt passt.
        ort: Ort der Spartenseite; leer = aus dem Thema ableiten.
        zusatz: Zielgruppe/Branche ('seitentyp') bzw. Fachbegriff ('portfolio').
        seitentitel: WP-Titel der Seite.
    """
    if profil == PROFIL_SPARTE and not ort:
        ort = ort_im_titel(thema) or ort_im_titel(seitentitel) or brand.city()

    # Ein Modellausfall ist kein Regelverstoss: er verdient einen weiteren Anlauf
    # statt einer Schablone. Bei einem Regelverstoss bleibt es bei einem
    # Vorschlag und einer Nachforderung.
    vorschlag, verstoesse, erhalten = "", [], False
    for versuch in range(3):
        try:
            antwort = writer._generate_with_retry(
                _prompt(thema, profil, kontext, ort, zusatz, seitentitel,
                        verstoesse if versuch else None))
            vorschlag = _parse(getattr(antwort, "text", "") or "")
        except Exception:
            vorschlag = ""
        if vorschlag:
            erhalten = True
        verstoesse = pruefe(vorschlag, thema, profil, ort, zusatz, seitentitel, kontext)
        if not verstoesse:
            break
        if erhalten and versuch >= 1:
            break

    ergebnis = Titel(text=vorschlag, modell_fehler=not erhalten)
    if verstoesse or not vorschlag:
        ergebnis.text = fallback(thema, profil, ort, zusatz, seitentitel)
        ergebnis.aus_fallback = True
    ergebnis.text = saeubere(ergebnis.text)

    # Nach dem Rueckfall muss der Titel sauber sein — sonst ist es ein Fehler bei uns.
    ergebnis.warnungen = pruefe(ergebnis.text, thema, profil, ort, zusatz,
                                seitentitel, kontext)
    return ergebnis
