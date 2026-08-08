"""Tests fuer lib/seo_titel — der Kern der Titel-Systematik.

`pruefe`, `fallback`, `varianten` und `klassifiziere` kommen ohne Sprachmodell
aus; fuer `erzeuge` genuegt ein Stub-Writer. Damit die Tests unabhaengig von der
ausgelieferten `config/brand.yaml` laufen, setzt jeder Fall die Markenwerte
selbst (die Loader sind gecacht — `_konfiguration_neu_laden()` leert sie).

    python3 -m unittest discover -s tests
"""
import os
import sys
import unittest
from unittest import mock

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from lib import seo_titel as st

# Beispielmandant: Versicherungsmakler in Berlin.
MARKE = {
    "name": "Max Mustermann Versicherungsmakler",
    "person_name": "Max Mustermann",
    "company_title": "Versicherungsmakler",
    "city": "Berlin",
    "regional_cities": ["Potsdam"],
    "seo.max_titel_laenge": 60,
    "seo.orte": None,
    "seo.markenwoerter": None,
    "seo.begriff_endungen": ["versicherung"],
    "seo.abkuerzungen": {"Berufsunfähigkeitsversicherung": ["BU"]},
    "seo.fuellwoerter": ["teilnahme"],
    "seo.leistungswoerter": ["versicherung", "vorsorge", "schutz", "haftpflicht"],
    "seo.funktionsseiten": [],
}


def marke(**abweichungen):
    """Patcht brand.get auf die Beispielmarke und leert die Loader-Caches."""
    werte = {**MARKE, **abweichungen}

    def hole(key, default=None):
        wert = werte.get(key, default)
        return default if wert is None else wert

    patch = mock.patch.object(st.brand, "get", side_effect=hole)
    return patch


class MarkenFall(unittest.TestCase):
    """Basis: jeder Test sieht dieselbe Beispielmarke."""

    def setUp(self):
        self._patch = marke()
        self._patch.start()
        st._konfiguration_neu_laden()
        self.addCleanup(st._konfiguration_neu_laden)
        self.addCleanup(self._patch.stop)


class StubWriter:
    """Antwortet der Reihe nach mit vorgegebenen Titeln."""

    def __init__(self, *antworten):
        self.antworten = list(antworten)
        self.prompts = []

    def _generate_with_retry(self, prompt):
        self.prompts.append(prompt)
        text = self.antworten.pop(0) if self.antworten else ""
        return type("R", (), {"text": f"TITEL: {text}"})()


class TestMarkenkonfiguration(MarkenFall):
    def test_orte_kommen_aus_der_marke(self):
        self.assertEqual(st.orte(), ("Berlin", "Potsdam"))
        self.assertTrue(st.enthaelt_ort("Hausratversicherung Potsdam"))
        self.assertFalse(st.enthaelt_ort("Hausratversicherung Mannheim"))

    def test_eigene_ortsliste_hat_vorrang(self):
        with marke(**{"seo.orte": ["Kiel"]}):
            st._konfiguration_neu_laden()
            self.assertEqual(st.orte(), ("Kiel",))
            self.assertFalse(st.enthaelt_ort("Hausrat Berlin"))

    def test_markenwoerter_aus_namen_abgeleitet(self):
        self.assertIn("mustermann", st.markenwoerter())
        self.assertIn("versicherungsmakler", st.markenwoerter())

    def test_ohne_marke_kein_absturz(self):
        with marke(name="", person_name="", company_title="", city="",
                   regional_cities=[]):
            st._konfiguration_neu_laden()
            self.assertEqual(st.orte(), ())
            self.assertEqual(st.markenwoerter(), frozenset())
            # Ohne Ortsliste greift die Ortsregel nicht — der Rest arbeitet weiter.
            self.assertEqual(
                st.pruefe("Hausratversicherung: Schutz bei Einbruch und Sturm",
                          "Hausratversicherung", st.PROFIL_ARTIKEL), [])

    def test_grenze_ist_konfigurierbar(self):
        titel = "Hausratversicherung Berlin: Schutz bei Einbruch"
        self.assertEqual(st.pruefe(titel, "Hausratversicherung Berlin",
                                   st.PROFIL_SPARTE, ort="Berlin"), [])
        with marke(**{"seo.max_titel_laenge": 30}):
            st._konfiguration_neu_laden()
            fehler = st.pruefe(titel, "Hausratversicherung Berlin",
                               st.PROFIL_SPARTE, ort="Berlin")
            self.assertTrue(any("zu lang" in f for f in fehler))


class TestVarianten(MarkenFall):
    def test_endung_wird_abgetragen(self):
        self.assertIn("Hausrat", st.varianten("Hausratversicherung"))

    def test_abkuerzung_gilt_als_nennung(self):
        self.assertTrue(st.nennt("BU für Schüler: Früh sichern",
                                 "Berufsunfähigkeitsversicherung"))

    def test_fugen_s(self):
        self.assertTrue(st.nennt("Berufsunfähigkeit absichern: Deine Optionen",
                                 "Berufsunfähigkeitsversicherung"))

    def test_ohne_endungen_nur_exakte_nennung(self):
        with marke(**{"seo.begriff_endungen": []}):
            st._konfiguration_neu_laden()
            self.assertFalse(st.nennt("Hausrat Berlin: Dein Schutz",
                                      "Hausratversicherung"))

    def test_fremdes_thema_gilt_nicht(self):
        self.assertFalse(st.nennt("Hausrat Berlin: Dein Schutz", "Fahrradversicherung"))


class TestNutzenteil(MarkenFall):
    def test_nur_keyword_und_ort_faellt_durch(self):
        self.assertFalse(st.hat_nutzenteil("Hausratversicherung Berlin",
                                           ["Hausratversicherung", "Berlin"]))

    def test_marke_zaehlt_nicht_als_nutzen(self):
        self.assertFalse(st.hat_nutzenteil("Hausratversicherung Berlin - Makler Mustermann",
                                           ["Hausratversicherung", "Berlin"]))

    def test_echter_nutzen_besteht(self):
        self.assertTrue(st.hat_nutzenteil("Hausrat Vergleich & beste Tarife | Mustermann",
                                          ["Hausratversicherung", ""]))


class TestPruefeSparte(MarkenFall):
    THEMA = "Hausratversicherung Berlin"

    def pruefe(self, titel):
        return st.pruefe(titel, self.THEMA, st.PROFIL_SPARTE, ort="Berlin")

    def test_guter_titel(self):
        self.assertEqual(self.pruefe("Hausratversicherung Berlin: Schutz bei Einbruch"), [])

    def test_ort_fehlt(self):
        self.assertTrue(any("Ort" in f for f in
                            self.pruefe("Hausratversicherung: Schutz bei Einbruch")))

    def test_thema_fehlt(self):
        self.assertTrue(any("Thema" in f for f in
                            self.pruefe("Berlin: Schutz für Dein Zuhause")))

    def test_kein_nutzen(self):
        self.assertTrue(any("Nutzen" in f for f in self.pruefe("Hausratversicherung Berlin")))

    def test_yoast_platzhalter(self):
        self.assertTrue(any("Platzhalter" in f for f in
                            self.pruefe("%%title%% %%sep%% %%sitename%%")))

    def test_leerer_titel(self):
        self.assertEqual(self.pruefe(""), ["fehlt"])


class TestPruefeSeitentypUndPortfolio(MarkenFall):
    def test_seitentyp_guter_titel(self):
        self.assertEqual(
            st.pruefe("BU für Schüler: Dein Weg in eine sichere Zukunft",
                      "Berufsunfähigkeitsversicherung", st.PROFIL_SEITENTYP,
                      zusatz="Schüler"), [])

    def test_seitentyp_ort_verboten(self):
        fehler = st.pruefe("BU für Schüler in Berlin: Früh sichern",
                           "Berufsunfähigkeitsversicherung", st.PROFIL_SEITENTYP,
                           zusatz="Schüler", seitentitel="BU für Schüler")
        self.assertTrue(any("Ortsnamen" in f for f in fehler))

    def test_portfolio_nennt_das_thema(self):
        self.assertEqual(
            st.pruefe("Hundeschule: Zahlt die Tierhalterhaftpflicht?",
                      "Tierhalterhaftpflicht", st.PROFIL_PORTFOLIO,
                      zusatz="Teilnahme an einer Hundeschule"), [])

    def test_portfolio_ohne_thema_faellt_durch(self):
        fehler = st.pruefe("Hundeschule: Was ist versichert?", "Tierhalterhaftpflicht",
                           st.PROFIL_PORTFOLIO, zusatz="Teilnahme an einer Hundeschule")
        self.assertTrue(any("Thema" in f for f in fehler))


class TestPruefeArtikel(MarkenFall):
    TITEL = "Tier-OP-Versicherung 2026: Kreuzbandriss bis 4.000 €, Magendrehung teuer"

    def test_guter_titel(self):
        self.assertEqual(
            st.pruefe("Tier-OP-Versicherung: Was kostet ein Kreuzbandriss?",
                      self.TITEL, st.PROFIL_ARTIKEL, seitentitel=self.TITEL), [])

    def test_abgeschnittener_beitragstitel(self):
        fehler = st.pruefe("Tier-OP-Versicherung 2026: Kreuzbandriss bis 4.000 €, Mag",
                           self.TITEL, st.PROFIL_ARTIKEL, seitentitel=self.TITEL)
        self.assertTrue(any("abgeschnittene" in f for f in fehler))

    def test_numerus_zaehlt_als_dasselbe_thema(self):
        beitrag = "Mehr Wert als ihr Klang: Instrumente verdienen eigenen Schutz"
        self.assertEqual(
            st.pruefe("Wie schützt Du Dein Instrument vor Schaden und Diebstahl?",
                      beitrag, st.PROFIL_ARTIKEL, seitentitel=beitrag), [])

    def test_wortspieltitel_nennt_sein_thema_im_text(self):
        beitrag = "Gutes Rad ist teuer"
        self.assertTrue(any("Thema" in f for f in st.pruefe(
            "Fahrradversicherung: Wann lohnt sich der Schutz?", beitrag,
            st.PROFIL_ARTIKEL, seitentitel=beitrag)))
        self.assertEqual(st.pruefe(
            "Fahrradversicherung: Wann lohnt sich der Schutz?", beitrag,
            st.PROFIL_ARTIKEL, seitentitel=beitrag,
            kontext="<p>Eine Fahrradversicherung zahlt bei Diebstahl.</p>"), [])

    def test_regionaler_beitrag_darf_den_ort_nennen(self):
        beitrag = "Berlins Starkregenkarten 2026: So prüfst Du Dein Risiko"
        self.assertEqual(
            st.pruefe("Starkregen in Berlin: Ist Dein Haus wirklich geschützt?",
                      beitrag, st.PROFIL_ARTIKEL, seitentitel=beitrag), [])


class TestFallback(MarkenFall):
    def test_jedes_profil_besteht_die_eigene_pruefung(self):
        faelle = [
            (st.PROFIL_SPARTE, {"thema": "Hausratversicherung Berlin", "ort": "Berlin"}),
            (st.PROFIL_SPARTE, {"thema": "Berufsunfähigkeitsversicherung Berlin",
                                "ort": "Berlin"}),
            (st.PROFIL_SEITENTYP, {"thema": "Berufsunfähigkeitsversicherung",
                                   "zusatz": "Schüler"}),
            (st.PROFIL_PORTFOLIO, {"thema": "Tierhalterhaftpflicht",
                                   "zusatz": "Teilnahme an einer Hundeschule"}),
            (st.PROFIL_ARTIKEL, {"thema": "Gutes Rad ist teuer: Warum eine "
                                          "Fahrradversicherung sich lohnt",
                                 "seitentitel": "Gutes Rad ist teuer: Warum eine "
                                                "Fahrradversicherung sich lohnt"}),
        ]
        for profil, kw in faelle:
            titel = st.fallback(profil=profil, **kw)
            with self.subTest(profil=profil, thema=kw["thema"][:25]):
                self.assertLessEqual(len(titel), st.max_laenge())
                self.assertEqual(st.pruefe(titel, profil=profil, **kw), [],
                                 f"Rueckfall faellt durch die eigene Pruefung: {titel}")

    def test_nutzensaetze_sind_konfigurierbar(self):
        """Die Rueckfall-Tonlage gehoert der Marke, nicht dem Code."""
        with marke(**{"seo.nutzen_sparte": ["Termin in der Praxis sichern"]}):
            st._konfiguration_neu_laden()
            titel = st.fallback("Zahnreinigung Berlin", st.PROFIL_SPARTE, ort="Berlin")
            self.assertEqual(titel, "Zahnreinigung Berlin: Termin in der Praxis sichern")

    def test_standardsaetze_sind_branchenneutral(self):
        titel = st.fallback("Zahnreinigung Berlin", st.PROFIL_SPARTE, ort="Berlin")
        self.assertNotIn("Schutz", titel)
        self.assertEqual(st.pruefe(titel, "Zahnreinigung Berlin", st.PROFIL_SPARTE,
                                   ort="Berlin"), [])

    def test_artikel_rueckfall_ist_nicht_der_gekuerzte_titel(self):
        lang = "Privathaftpflicht pimpen, damit man nicht vor dem Nichts steht"
        titel = st.fallback(lang, st.PROFIL_ARTIKEL, seitentitel=lang)
        self.assertFalse(lang.startswith(titel))

    def test_kuerzung_ohne_haengendes_bindewort(self):
        self.assertEqual(st.auf_wortgrenze("Planung und/oder Bauleitung", 20), "Planung")


class TestKlassifikation(MarkenFall):
    def test_leistungsseite_mit_ort(self):
        profil, thema, _ = st.klassifiziere("page", "Hausratversicherung Berlin",
                                            "hausratversicherung-berlin")
        self.assertEqual(profil, st.PROFIL_SPARTE)
        self.assertEqual(thema, "Hausratversicherung Berlin")

    def test_ort_nur_im_slug_wandert_ins_thema(self):
        profil, thema, _ = st.klassifiziere("page", "Vereinshaftpflicht",
                                            "vereinshaftpflicht-berlin")
        self.assertEqual(profil, st.PROFIL_SPARTE)
        self.assertIn("Berlin", thema)

    def test_altseite_ohne_ort_bekommt_keinen_dazu(self):
        self.assertEqual(st.klassifiziere("page", "Bootsversicherung",
                                          "bootsversicherung")[0], st.PROFIL_ARTIKEL)

    def test_zielgruppenseite(self):
        profil, thema, zusatz = st.klassifiziere(
            "page", "Berufsunfähigkeitsversicherung für Schüler", "schueler",
            eltern_titel="Berufsunfähigkeitsversicherung Berlin",
            eltern_slug="berufsunfaehigkeitsversicherung-berlin")
        self.assertEqual((profil, thema, zusatz),
                         (st.PROFIL_SEITENTYP, "Berufsunfähigkeitsversicherung", "Schüler"))

    def test_funktionsseiten_werden_ausgelassen(self):
        for titel, slug in (("Impressum", "impressum"), ("Kontakt", "kontakt"),
                            ("Anfrage Hausratversicherung", "anfrage-hausrat"),
                            ("Dankeschön!", "dankeschoen")):
            with self.subTest(titel=titel):
                self.assertEqual(st.klassifiziere("page", titel, slug)[0], "")

    def test_markenseite_bleibt_aussen_vor(self):
        self.assertEqual(
            st.klassifiziere("page", "Max Mustermann Versicherungsmakler Potsdam",
                             "standort-potsdam")[0], "")

    def test_ohne_leistungswoerter_gilt_jede_seite(self):
        with marke(**{"seo.leistungswoerter": []}):
            st._konfiguration_neu_laden()
            self.assertEqual(st.klassifiziere("page", "Zahnreinigung Berlin",
                                              "zahnreinigung-berlin")[0], st.PROFIL_SPARTE)


class TestErzeuge(MarkenFall):
    THEMA = "Hausratversicherung Berlin"

    def test_guter_vorschlag_bleibt(self):
        writer = StubWriter("Hausratversicherung Berlin: Schutz bei Einbruch")
        ergebnis = st.erzeuge(writer, self.THEMA, st.PROFIL_SPARTE, ort="Berlin")
        self.assertEqual(ergebnis.text, "Hausratversicherung Berlin: Schutz bei Einbruch")
        self.assertFalse(ergebnis.aus_fallback)
        self.assertEqual(len(writer.prompts), 1)

    def test_nachforderung_bei_verstoss(self):
        writer = StubWriter("Hausratversicherung Berlin",
                            "Hausratversicherung Berlin: Schutz bei Einbruch")
        ergebnis = st.erzeuge(writer, self.THEMA, st.PROFIL_SPARTE, ort="Berlin")
        self.assertEqual(len(writer.prompts), 2)
        self.assertIn("Nutzen", writer.prompts[1])
        self.assertFalse(ergebnis.aus_fallback)

    def test_regelverstoss_endet_nach_zwei_anlaeufen_im_rueckfall(self):
        writer = StubWriter("Hausratversicherung Berlin", "Hausratversicherung Berlin",
                            "Hausratversicherung Berlin")
        ergebnis = st.erzeuge(writer, self.THEMA, st.PROFIL_SPARTE, ort="Berlin")
        self.assertEqual(len(writer.prompts), 2)
        self.assertTrue(ergebnis.aus_fallback)
        self.assertFalse(ergebnis.modell_fehler)
        self.assertTrue(ergebnis.ok, ergebnis.warnungen)

    def test_modellaussetzer_ist_erkennbar(self):
        """Ein API-Aussetzer darf nicht wie ein Regelverstoss aussehen."""
        class Kaputt:
            def __init__(self):
                self.versuche = 0

            def _generate_with_retry(self, prompt):
                self.versuche += 1
                raise RuntimeError("API weg")

        kaputt = Kaputt()
        ergebnis = st.erzeuge(kaputt, self.THEMA, st.PROFIL_SPARTE, ort="Berlin")
        self.assertEqual(kaputt.versuche, 3, "Aussetzer verdient einen dritten Anlauf")
        self.assertTrue(ergebnis.modell_fehler)
        self.assertTrue(ergebnis.aus_fallback)
        self.assertTrue(ergebnis.ok, ergebnis.warnungen)

    def test_ort_kommt_aus_der_marke(self):
        writer = StubWriter("Hausratversicherung Berlin: Schutz bei Einbruch")
        ergebnis = st.erzeuge(writer, "Hausratversicherung", st.PROFIL_SPARTE)
        self.assertIn("Berlin", writer.prompts[0])
        self.assertTrue(ergebnis.ok, ergebnis.warnungen)

    def test_weiche_trennstriche_fliegen_raus(self):
        writer = StubWriter("Hausrat­versicherung Berlin: Schutz bei Einbruch")
        ergebnis = st.erzeuge(writer, self.THEMA, st.PROFIL_SPARTE, ort="Berlin")
        self.assertNotIn("­", ergebnis.text)


class TestYoastAnbindung(MarkenFall):
    """Die Bruecke zu lib/yoast_seo — Google-Titel und Social-Titel."""

    def yoast(self):
        from lib.yoast_seo import YoastSEO
        return YoastSEO(wp_client=None)

    def test_google_titel_ohne_marke(self):
        titel = self.yoast()._build_seo_title("Hausratversicherung Berlin", "page")
        self.assertNotIn("|", titel)
        self.assertLessEqual(len(titel), st.max_laenge())

    def test_fertiger_titel_wird_uebernommen(self):
        meta = self.yoast().generate_meta("Hausratversicherung Berlin",
                                          description="Kurztext",
                                          seo_title="Hausrat Berlin: Schutz bei Einbruch")
        self.assertEqual(meta["_yoast_wpseo_title"], "Hausrat Berlin: Schutz bei Einbruch")

    def test_social_titel_ohne_markenname_hat_keinen_trennstrich(self):
        """Frisch ausgeliefert ist brand.name leer — kein nacktes „| " am Ende."""
        with mock.patch("lib.yoast_seo.SITE_NAME", ""):
            titel = self.yoast()._build_social_title("Hausratversicherung Berlin")
        self.assertEqual(titel, "Hausratversicherung Berlin")


if __name__ == "__main__":
    unittest.main()
