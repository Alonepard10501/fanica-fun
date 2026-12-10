"""Namen in App-Schreibweise, neue Namen mit Kennzeichen, keine Spielerdaten."""

import json
import unittest

import hilfe


def _eintraege(d):
    e = list(d['fahrer'])
    e += [s for liste in d['starter'].values() for s in liste]
    e += [p for r in d['rennen'].values() for b in r.values() if b for p in b['plaetze']]
    return e + list(d['wm']['fahrer'])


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
            for e in _eintraege(d):
                self.assertEqual(e.get('neu', False), not n.bekannt(e['name']), f'{jahr}: {e}')
                self.assertEqual(e.get('neu', False), e['name'] in n.neu, f'{jahr}: {e}')

    def test_2026_neu_sind_nur_die_ersatzfahrer_ausserhalb_der_app_daten(self):
        n = hilfe.namen()
        d = hilfe.abgleich.saison_bauen(hilfe.saison_roh(2026), n, hilfe.JETZT)
        self.assertEqual(n.neu, {'Tsunoda', 'Camara', 'Hirakawa'})
        self.assertEqual(len(n.meldungen), 3)
        tsunoda = next(s for s in d['starter']['12'] if s['name'] == 'Tsunoda')
        self.assertEqual((tsunoda['team'], tsunoda.get('neu')), ('Racing Bulls', True))
        hirakawa = next(p for p in d['rennen']['19']['ergebnis']['plaetze'] if p['name'] == 'Hirakawa')
        self.assertEqual((hirakawa['team'], hirakawa.get('neu')), ('Haas', True))
        camara = next(f for f in d['wm']['fahrer'] if f['name'] == 'Camara')
        self.assertTrue(camara.get('neu'))

    def test_fahrerliste_2026_wie_grunddaten(self):
        d = hilfe.gebaut(2026)
        spiegel = sorted((f['name'], f['vorname'], f['team']) for f in d['fahrer'])
        app = sorted((f['name'], f['vorname'], f['team']) for f in hilfe.referenz()['fahrer'])
        self.assertEqual(len(app), 22)
        self.assertEqual(spiegel, app)
        self.assertFalse(any(f.get('neu') for f in d['fahrer']))

    def test_neuling_2027_ohne_akzent_wie_jolpica(self):
        n = hilfe.namen()
        d = hilfe.abgleich.saison_bauen(hilfe.saison_roh(2027), n, hilfe.JETZT)
        neu = [f for f in d['fahrer'] if f.get('neu')]
        self.assertEqual([(f['name'], f['vorname']) for f in neu], [('Camara', 'Rafael')])
        self.assertTrue(any('Camara' in m for m in n.meldungen))
        namen = {e['name'] for e in _eintraege(d)}
        self.assertNotIn('Câmara', namen)

    def test_akzente_der_tabelle_bleiben(self):
        for jahr in (2026, 2027):
            namen = {e['name'] for e in _eintraege(hilfe.gebaut(jahr))}
            self.assertIn('Hülkenberg', namen)
            self.assertIn('Pérez', namen)
            self.assertNotIn('Hulkenberg', namen)
            self.assertNotIn('Perez', namen)

    def test_neuer_name_haengt_nicht_an_der_tabelle(self):
        tab = hilfe.namen_modul.tabellen_laden(hilfe.TABELLEN)
        self.assertNotIn('rafael-camara', tab['fahrer']['ids'])
        tab['fahrer']['ids'] = {}
        n = hilfe.namen_modul.Namen(tab)
        info = {'vorname': 'Rafael', 'nachname': 'Câmara', 'nummer': 50}
        self.assertEqual(n.fahrer('rafael-camara', info), {'name': 'Camara', 'vorname': 'Rafael', 'neu': True})

    def test_neue_namen_in_app_schreibweise(self):
        n = hilfe.namen()
        self.assertEqual(n.fahrer('x-1', {'vorname': 'Carlos', 'nachname': 'Sainz Jr.', 'nummer': 55})['name'], 'Sainz')
        self.assertEqual(n.fahrer('x-2', {'vorname': 'Nico', 'nachname': 'Hulkenberg', 'nummer': 27})['name'], 'Hülkenberg')
        self.assertEqual(n.fahrer('x-4', {'vorname': 'Nico', 'nachname': 'Hülkenberg', 'nummer': 27})['name'], 'Hülkenberg')
        self.assertEqual(n.fahrer('x-5', {'vorname': 'Sergio', 'nachname': 'Pérez', 'nummer': 11})['name'], 'Pérez')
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
