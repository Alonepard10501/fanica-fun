"""Kalender 2026 des Spiegels gegen grunddaten.json der App."""

import unittest

import hilfe

SESSION_NAMEN = {
    'training1': '1. Training',
    'training2': '2. Training',
    'training3': '3. Training',
    'sprint_quali': 'Sprint-Quali',
    'sprint': 'Sprint',
}
TAGE = ['Mo', 'Di', 'Mi', 'Do', 'Fr', 'Sa', 'So']


def _datum(d):
    return d.strftime('%Y-%m-%d')


def _uhr(d):
    return d.strftime('%H:%M')


class Kalender2026(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.kalender = {k['runde']: k for k in hilfe.gebaut(2026)['kalender']}
        cls.ref = hilfe.referenz()['kalender']

    def test_23_rennen_mit_gleichen_runden(self):
        self.assertEqual(len(self.ref), 23)
        self.assertEqual(sorted(self.kalender), sorted(r['runde'] for r in self.ref))

    def test_ort_gleich_app(self):
        for r in self.ref:
            k = self.kalender[r['runde']]
            self.assertEqual((k['stadt'], k['land']), (r['stadt'], r['land']), r['runde'])

    def test_renntag_und_start_in_deutscher_zeit(self):
        for r in self.ref:
            d = hilfe.deutsche_zeit(self.kalender[r['runde']]['rennen'])
            self.assertEqual((_datum(d), _uhr(d)), (r['datum'], r['start']), r['stadt'])

    def test_quali_in_deutscher_zeit(self):
        for r in self.ref:
            d = hilfe.deutsche_zeit(self.kalender[r['runde']]['quali'])
            self.assertEqual((_datum(d), _uhr(d)), (r['qualiDatum'], r['qualiZeit']), r['stadt'])

    def test_sessions_wie_app(self):
        for r in self.ref:
            k = self.kalender[r['runde']]
            spiegel = []
            for s in k['sessions']:
                d = hilfe.deutsche_zeit(s['zeit'])
                spiegel.append({'n': SESSION_NAMEN[s['typ']], 'tag': TAGE[d.weekday()], 'zeit': _uhr(d)})
            self.assertEqual(spiegel, r['sessions'], r['stadt'])

    def test_utc_mit_z(self):
        for k in self.kalender.values():
            self.assertRegex(k['rennen'], r'^\d{4}-\d\d-\d\dT\d\d:\d\d:00Z$')
            self.assertEqual(k['datum'], k['rennen'][:10])

    def test_sonderorte(self):
        orte = {k['stadt']: k['land'] for k in self.kalender.values()}
        self.assertEqual(orte['Miami'], 'Florida')
        self.assertEqual(orte['Abu Dhabi'], 'Abu Dhabi')
        self.assertEqual(self.kalender[16]['stadt'], 'Kuala Lumpur')


if __name__ == '__main__':
    unittest.main()
