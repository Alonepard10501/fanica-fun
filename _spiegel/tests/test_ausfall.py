"""Quellenfehler: alter Stand bleibt, Meldung in stand.json, Exit 0."""

import json
import pathlib
import tempfile
import unittest
import urllib.error
from unittest import mock

import hilfe
import lauf

START = '2026-12-10T12:00:00Z'


def _fixture_laden(jetzt):
    return {2026: hilfe.saison_roh(2026), 2027: hilfe.saison_roh(2027)}, 'test'


def _fehler(e):
    def laden(jetzt):
        raise e
    return laden


class Ausfall(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.repo = pathlib.Path(self._tmp.name)
        self.ziel = self.repo / 'spiegel' / 'v1'
        info = lauf.ausfuehren(self.repo, lauf.zeit(START), _fixture_laden, immer=True)
        self.assertEqual(info['ergebnis'], {2026: 'geschrieben', 2027: 'geschrieben'})

    def tearDown(self):
        self._tmp.cleanup()

    def _saisons(self):
        return {p.name: p.read_bytes() for p in self.ziel.glob('20*.json')}

    def _stand(self):
        return hilfe.json_laden(self.ziel / 'stand.json')

    def _pruefe_ausfall(self, fehler, grund):
        vorher = self._saisons()
        info = lauf.ausfuehren(self.repo, lauf.zeit('2026-12-11T12:00:00Z'), _fehler(fehler), immer=True)
        self.assertEqual(self._saisons(), vorher)
        a = self._stand()['ausfall']
        self.assertEqual(a, {'seit': '2026-12-11T12:00:00Z', 'grund': grund})
        self.assertTrue(info['schema_ok'])
        self.assertNotIn('f1db', json.dumps({k: v for k, v in self._stand().items() if k != 'lizenz'}).lower())

    def test_quelle_weg(self):
        self._pruefe_ausfall(urllib.error.URLError('https://codeload.github.com/f1db/f1db nicht da'), 'nicht erreichbar')

    def test_zeitueberschreitung(self):
        self._pruefe_ausfall(TimeoutError('timed out'), 'Zeitüberschreitung')
        self._pruefe_ausfall(urllib.error.URLError(TimeoutError('timed out')), 'Zeitüberschreitung')

    def test_kaputte_antwort(self):
        self._pruefe_ausfall(json.JSONDecodeError('x', '', 0), 'Antwort unlesbar')
        self._pruefe_ausfall(KeyError('races'), 'Antwort unlesbar')

    def test_wiederholter_ausfall_aendert_nichts(self):
        lauf.ausfuehren(self.repo, lauf.zeit('2026-12-11T12:00:00Z'), _fehler(TimeoutError()), immer=True)
        vorher = (self.ziel / 'stand.json').read_bytes()
        lauf.ausfuehren(self.repo, lauf.zeit('2026-12-11T12:15:00Z'), _fehler(TimeoutError()), immer=True)
        self.assertEqual((self.ziel / 'stand.json').read_bytes(), vorher)

    def test_erholung_loescht_die_meldung(self):
        lauf.ausfuehren(self.repo, lauf.zeit('2026-12-11T12:00:00Z'), _fehler(TimeoutError()), immer=True)
        lauf.ausfuehren(self.repo, lauf.zeit('2026-12-11T12:15:00Z'), _fixture_laden, immer=True)
        self.assertNotIn('ausfall', self._stand())

    def test_unplausibel_wird_gemeldet_alter_stand_bleibt(self):
        def kaputt(jetzt):
            s = hilfe.saison_roh(2026)
            s['rennen'] = s['rennen'][:3]
            return {2026: s}, 'test'
        vorher = self._saisons()
        lauf.ausfuehren(self.repo, lauf.zeit('2026-12-11T12:00:00Z'), kaputt, immer=True)
        self.assertEqual(self._saisons(), vorher)
        self.assertIn('2026', self._stand()['abgelehnt'])

    def test_main_endet_mit_exit_0(self):
        with mock.patch.object(lauf, 'netz_laden', _fehler(urllib.error.URLError('weg'))):
            code = lauf.main(['--repo', str(self.repo), '--immer', '--kein-commit'])
        self.assertEqual(code, 0)
        self.assertEqual(self._stand()['ausfall']['grund'], 'nicht erreichbar')

    def test_pause_fragt_die_quelle_nicht(self):
        aufrufe = []

        def laden(jetzt):
            aufrufe.append(jetzt)
            return _fixture_laden(jetzt)
        info = lauf.ausfuehren(self.repo, lauf.zeit('2026-12-20T10:00:00Z'), laden)
        self.assertEqual(info['modus'], 'pause')
        self.assertEqual(aufrufe, [])


if __name__ == '__main__':
    unittest.main()
