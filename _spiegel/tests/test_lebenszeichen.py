"""Lebenszeichen: nach 7 Tagen ohne Änderung ein neuer Stand-Eintrag."""

import pathlib
import tempfile
import unittest

import hilfe
import lauf


def _fixture_laden(jetzt):
    return {2026: hilfe.saison_roh(2026), 2027: hilfe.saison_roh(2027)}, 'test'


class Lebenszeichen(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.repo = pathlib.Path(self._tmp.name)
        self.ziel = self.repo / 'spiegel' / 'v1'
        lauf.ausfuehren(self.repo, lauf.zeit('2026-12-13T10:00:00Z'), _fixture_laden, immer=True)

    def tearDown(self):
        self._tmp.cleanup()

    def _dateien(self):
        return {p.name: p.read_bytes() for p in self.ziel.iterdir()}

    def _lauf(self, text):
        return lauf.ausfuehren(self.repo, lauf.zeit(text), _fixture_laden)

    def test_vor_sieben_tagen_nichts(self):
        vorher = self._dateien()
        self._lauf('2026-12-20T09:45:00Z')
        self.assertEqual(self._dateien(), vorher)

    def test_nach_sieben_tagen_neuer_stand(self):
        vorher = self._dateien()
        info = self._lauf('2026-12-20T10:00:00Z')
        self.assertEqual(info['modus'], 'pause')
        nachher = self._dateien()
        self.assertNotEqual(nachher['stand.json'], vorher['stand.json'])
        self.assertEqual(nachher['2026.json'], vorher['2026.json'])
        self.assertEqual(hilfe.json_laden(self.ziel / 'stand.json')['lebenszeichen'], '2026-12-20T10:00:00Z')

    def test_naechstes_lebenszeichen_wieder_nach_sieben_tagen(self):
        self._lauf('2026-12-20T10:00:00Z')
        vorher = self._dateien()
        self._lauf('2026-12-27T09:45:00Z')
        self.assertEqual(self._dateien(), vorher)
        self._lauf('2026-12-27T10:00:00Z')
        self.assertEqual(hilfe.json_laden(self.ziel / 'stand.json')['lebenszeichen'], '2026-12-27T10:00:00Z')

    def test_funktion_direkt(self):
        s = {'erzeugt': '2026-12-01T00:00:00Z'}
        self.assertFalse(lauf.lebenszeichen(s, lauf.zeit('2026-12-07T23:59:00Z')))
        self.assertTrue(lauf.lebenszeichen(s, lauf.zeit('2026-12-08T00:00:00Z')))
        self.assertEqual(s['lebenszeichen'], '2026-12-08T00:00:00Z')


if __name__ == '__main__':
    unittest.main()
