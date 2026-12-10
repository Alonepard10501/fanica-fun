"""pruefen.py: Alter, letzte Quelle, Meldungen und Erreichbarkeit der Live-Dateien."""

import json
import unittest

import hilfe
import lauf
import pruefen

JETZT = lauf.zeit('2026-12-10T13:00:00Z')


class Pruefen(unittest.TestCase):
    def setUp(self):
        self.dateien = {
            'spiegel/v1/stand.json': {
                'format': 1, 'erzeugt': '2026-12-10T12:00:00Z', 'datenstand': 'be0925ba638a',
                'saisons': [{'saison': 2026, 'datei': '2026.json', 'erzeugt': '2026-12-10T12:00:00Z',
                             'rennen': 23, 'ergebnisse': 23}],
                'meldungen': ['Neuer Fahrer: Rafael Câmara (rafael-camara)'],
            },
            'spiegel/v1/2026.json': hilfe.gebaut(2026),
        }
        self.seiten = {s: 200 for s in pruefen.SEITEN}

    def _holen(self, url):
        pfad = url.split(pruefen.BASIS, 1)[1].split('?', 1)[0]
        if pfad in self.dateien:
            return 200, json.dumps(self.dateien[pfad]).encode()
        return self.seiten.get(pfad, 404), b''

    def test_alles_gut(self):
        zeilen, ok = pruefen.bericht(self._holen, JETZT)
        text = '\n'.join(zeilen)
        self.assertTrue(ok, text)
        self.assertIn('be0925ba638a', text)
        self.assertIn('Câmara', text)
        self.assertIn('1 h', text)

    def test_ausfall_wird_gemeldet(self):
        self.dateien['spiegel/v1/stand.json']['ausfall'] = {'seit': '2026-12-10T11:00:00Z', 'grund': 'nicht erreichbar'}
        zeilen, ok = pruefen.bericht(self._holen, JETZT)
        self.assertFalse(ok)
        self.assertTrue(any('nicht erreichbar' in z for z in zeilen))

    def test_veralteter_stand(self):
        self.dateien['spiegel/v1/stand.json']['erzeugt'] = '2026-12-01T12:00:00Z'
        _, ok = pruefen.bericht(self._holen, JETZT)
        self.assertFalse(ok)
        self.dateien['spiegel/v1/stand.json']['lebenszeichen'] = '2026-12-08T12:00:00Z'
        _, ok = pruefen.bericht(self._holen, JETZT)
        self.assertTrue(ok)

    def test_seite_nicht_erreichbar(self):
        self.seiten['einladung.html'] = 404
        zeilen, ok = pruefen.bericht(self._holen, JETZT)
        self.assertFalse(ok)
        self.assertTrue(any('einladung.html' in z and '404' in z for z in zeilen))

    def test_kaputte_saisondatei(self):
        del self.dateien['spiegel/v1/2026.json']['lizenz']
        _, ok = pruefen.bericht(self._holen, JETZT)
        self.assertFalse(ok)


if __name__ == '__main__':
    unittest.main()
