"""Namen in App-Schreibweise, neue Namen mit Kennzeichen, keine Spielerdaten."""

import json
import unittest

import hilfe


def _namen_der_ausgabe(d):
    namen = {f['name'] for f in d['fahrer']}
    namen |= {s['name'] for liste in d['starter'].values() for s in liste}
    for r in d['rennen'].values():
        for block in r.values():
            if block:
                namen |= set(hilfe.plaetze_namen(block))
    namen |= {f['name'] for f in d['wm']['fahrer']}
    return namen


class Namen(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tabellen = {n: hilfe.json_laden(hilfe.TABELLEN / f'{n}.json') for n in ('fahrer', 'strecken', 'teams')}

    def test_amtliche_schreibweise_bekannter_fahrer(self):
        t = self.tabellen['fahrer']['ids']
        self.assertEqual(t['nico-hulkenberg']['name'], 'Hülkenberg')
        self.assertEqual(t['sergio-perez']['name'], 'Pérez')
        self.assertEqual(t['gabriel-bortoleto']['name'], 'Bortoleto')
        self.assertEqual(t['carlos-sainz-jr']['name'], 'Sainz')
        self.assertEqual(t['kimi-antonelli']['vorname'], 'Andrea Kimi')

    def test_jeder_name_in_tabelle_oder_neu(self):
        for jahr in (2026, 2027):
            n = hilfe.namen()
            d = hilfe.abgleich.saison_bauen(hilfe.saison_roh(jahr), n, hilfe.JETZT)
            for name in _namen_der_ausgabe(d):
                self.assertTrue(n.bekannt(name), f'{jahr}: {name}')
            for f in d['fahrer']:
                self.assertEqual(f.get('neu', False), f['name'] in n.neu, f['name'])

    def test_2026_neu_sind_nur_die_ersatzfahrer_ausserhalb_der_app_daten(self):
        n = hilfe.namen()
        d = hilfe.abgleich.saison_bauen(hilfe.saison_roh(2026), n, hilfe.JETZT)
        self.assertEqual(n.neu, {'Tsunoda', 'Câmara', 'Hirakawa'})
        self.assertEqual(len(n.meldungen), 3)
        self.assertNotIn('Ocon', {f['name'] for f in d['fahrer']})
        camara = next(f for f in d['fahrer'] if f['name'] == 'Câmara')
        self.assertEqual((camara['vorname'], camara['team'], camara.get('neu')), ('Rafael', 'Haas', True))
        self.assertIn('Tsunoda', [s['name'] for s in d['starter']['12']])
        self.assertIn('Hirakawa', hilfe.plaetze_namen(d['rennen']['19']['ergebnis'])[:10])

    def test_neuling_2027_bekommt_kennzeichen(self):
        n = hilfe.namen()
        d = hilfe.abgleich.saison_bauen(hilfe.saison_roh(2027), n, hilfe.JETZT)
        neu = [f for f in d['fahrer'] if f.get('neu')]
        self.assertEqual([(f['name'], f['vorname']) for f in neu], [('Câmara', 'Rafael')])
        self.assertTrue(any('Câmara' in m for m in n.meldungen))

    def test_neue_namen_in_app_schreibweise(self):
        n = hilfe.namen()
        self.assertEqual(n.fahrer('x-1', {'vorname': 'Carlos', 'nachname': 'Sainz Jr.', 'nummer': 55})['name'], 'Sainz')
        self.assertEqual(n.fahrer('x-2', {'vorname': 'Nico', 'nachname': 'Hulkenberg', 'nummer': 27})['name'], 'Hülkenberg')
        self.assertEqual(n.fahrer('x-3', {'vorname': 'Gabriel', 'nachname': 'Bortoletto', 'nummer': 5})['name'], 'Bortoleto')
        self.assertTrue(n.fahrer('x-3', {'vorname': 'Gabriel', 'nachname': 'Bortoletto', 'nummer': 5})['neu'])

    def test_unbekannte_strecke_wird_veroeffentlicht_mit_meldung(self):
        n = hilfe.namen()
        d = hilfe.abgleich.saison_bauen(hilfe.saison_roh(2027), n, hilfe.JETZT)
        orte = {k['stadt']: k['land'] for k in d['kalender']}
        self.assertEqual(orte['Portimão'], 'Portugal')
        self.assertEqual(orte['Istanbul'], 'Türkei')
        self.assertEqual(orte['Dschidda'], 'Saudi-Arabien')
        self.assertTrue(any('Portimão' in m for m in n.meldungen))

    def test_tabellen_ohne_mailadressen(self):
        for name, t in self.tabellen.items():
            self.assertIsNone(hilfe.MAIL.search(json.dumps(t, ensure_ascii=False)), name)

    def test_ausgabe_ohne_mailadressen(self):
        for jahr in (2026, 2027):
            text = json.dumps(hilfe.gebaut(jahr), ensure_ascii=False)
            self.assertIsNone(hilfe.MAIL.search(text), jahr)

    def test_kein_spielername_in_tabellen_und_ausgabe(self):
        app = hilfe.app_ordner()
        if app is None:
            self.skipTest('App-Repo nicht vorhanden')
        spieler = hilfe.spielernamen(app)
        self.assertGreater(len(spieler), 5)
        quellen = dict(self.tabellen)
        quellen['referenz'] = hilfe.referenz()
        quellen['2026'] = hilfe.gebaut(2026)
        quellen['2027'] = hilfe.gebaut(2027)
        for p in sorted(hilfe.AUSGABE.glob('*.json')):
            quellen[p.name] = hilfe.json_laden(p)
        for name, daten in quellen.items():
            treffer = spieler & set(hilfe.texte(daten))
            self.assertEqual(treffer, set(), name)
            schluessel = json.dumps(daten, ensure_ascii=False)
            for s in spieler:
                self.assertNotIn(f'"{s}"', schluessel, name)


if __name__ == '__main__':
    unittest.main()
