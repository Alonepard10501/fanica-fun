"""Top 10 jedes Rennens 2026 in App-Schreibweise gegen die App-Daten."""

import unittest

import hilfe


class Abgleich2026(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.spiegel = hilfe.gebaut(2026)
        cls.ref = hilfe.referenz()
        cls.abw = hilfe.json_laden(hilfe.FIXTURES / 'abweichungen_2026.json')['rennen']

    def test_alle_rennen_haben_ein_endgueltiges_ergebnis(self):
        self.assertEqual(len(self.spiegel['kalender']), 23)
        for k in self.spiegel['kalender']:
            block = self.spiegel['rennen'][str(k['runde'])]['ergebnis']
            self.assertEqual(block['stand'], 'endgueltig')
            self.assertEqual(block['quelle'], 'datensatz')
            self.assertGreaterEqual(len(block['plaetze']), 10)

    def test_top10_wie_app_oder_begruendet(self):
        geprueft = 0
        for runde, app in self.ref['ergebnisse'].items():
            spiegel = hilfe.plaetze_namen(self.spiegel['rennen'][runde]['ergebnis'])[:10]
            unterschied = [i + 1 for i, (a, b) in enumerate(zip(app, spiegel)) if a != b]
            if not unterschied:
                self.assertNotIn(runde, self.abw, f'Runde {runde}: veralteter Abweichungseintrag')
            else:
                self.assertIn(runde, self.abw, f'Runde {runde}: {app} gegen {spiegel}')
                e = self.abw[runde]
                self.assertTrue(e['grund'].strip())
                self.assertEqual(e['plaetze'], unterschied)
                self.assertEqual(e['app'], app)
                self.assertEqual(e['spiegel'], spiegel)
            geprueft += 1
        self.assertEqual(geprueft, len(self.ref['ergebnisse']))

    def test_referenz_deckt_jede_runde_mit_app_ergebnis(self):
        runden = {str(k['runde']) for k in self.ref['kalender']}
        self.assertTrue(set(self.ref['ergebnisse']) <= runden)
        self.assertGreaterEqual(len(self.ref['ergebnisse']), 11)

    def test_referenz_gleicht_den_app_daten(self):
        app = hilfe.app_ordner()
        if app is None:
            self.skipTest('App-Repo nicht vorhanden')
        g = hilfe.json_laden(app / 'assets' / 'grunddaten.json')
        r = hilfe.json_laden(app / 'assets' / 'rundendaten.json')
        stadt_runde = {x['stadt']: str(x['runde']) for x in g['rennen']}
        erwartet = {stadt_runde[s]: e for s, e in r['ergebnisse'].items()}
        self.assertEqual(self.ref['ergebnisse'], erwartet)
        self.assertEqual([k['runde'] for k in self.ref['kalender']], [x['runde'] for x in g['rennen']])

    def test_teams_und_zeiten_im_app_format(self):
        sieger = self.spiegel['rennen']['1']['ergebnis']['plaetze']
        self.assertEqual(sieger[0], {'name': 'Russell', 'team': 'Mercedes', 'zeit': '1:23:06.801'})
        self.assertEqual(sieger[1]['zeit'], '+2.974')
        self.assertEqual(sieger[6]['zeit'], '+1 Runde')
        zeiten = [p['zeit'] for p in sieger]
        self.assertIn('DNF', zeiten)
        teams = {p['team'] for k in self.spiegel['rennen'].values() for p in k['ergebnis']['plaetze']}
        self.assertTrue(teams <= hilfe.namen().team_namen())

    def test_runden_mehrzahl(self):
        alle = [p['zeit'] for k in self.spiegel['rennen'].values() for p in k['ergebnis']['plaetze']]
        self.assertTrue(any(z.endswith(' Runden') and z.startswith('+') for z in alle))

    def test_release_rueckfall_liefert_dasselbe(self):
        aus_release = hilfe.gebaut(2026, quelle=hilfe.saison_release(2026))
        for teil in ('kalender', 'fahrer', 'starter', 'rennen', 'wm'):
            self.assertEqual(aus_release[teil], self.spiegel[teil], teil)


if __name__ == '__main__':
    unittest.main()
