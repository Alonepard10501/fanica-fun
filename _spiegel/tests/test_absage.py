"""Absagen: ein Rennen ohne Ergebnis darf verschwinden, die Saison wird nicht blockiert."""

import copy
import pathlib
import tempfile
import unittest

import hilfe
import plausibel


def _ohne(saison, runden):
    """Die Saison ohne die Runden, danach neu gezählt wie in den Quelldaten."""
    s = copy.deepcopy(saison)
    s['rennen'] = [r for r in s['rennen'] if r['runde'] not in runden]
    for i, r in enumerate(s['rennen'], 1):
        r['runde'] = i
    return s


class Absage(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.s27 = hilfe.saison_roh(2027)
        cls.alt27 = hilfe.gebaut(2027)

    def _pruefen(self, saison, alt):
        n = hilfe.namen()
        d = hilfe.abgleich.saison_bauen(saison, n, hilfe.JETZT)
        return d, plausibel.pruefen(d, alt, n.bekannt)

    def test_abgesagtes_rennen_mit_neuer_zaehlung_ist_plausibel(self):
        d, fehler = self._pruefen(_ohne(self.s27, {9}), self.alt27)
        self.assertEqual(fehler, [])
        self.assertEqual(len(d['kalender']), 23)
        self.assertEqual(plausibel.absagen(d, self.alt27), (['Portimão (2027-06-20)'], []))

    def test_zwei_absagen_auf_einmal(self):
        d, fehler = self._pruefen(_ohne(self.s27, {1, 2}), self.alt27)
        self.assertEqual(fehler, [])
        self.assertEqual(len(plausibel.absagen(d, self.alt27)[0]), 2)

    def test_zu_viele_rennen_auf_einmal_weg(self):
        _, fehler = self._pruefen(_ohne(self.s27, {1, 2, 3, 4}), self.alt27)
        self.assertTrue(any('auf einmal' in f for f in fehler), fehler)

    def test_rennen_mit_ergebnis_verschwindet_nie(self):
        alt = hilfe.gebaut(2026)
        _, fehler = self._pruefen(_ohne(hilfe.saison_roh(2026), {23}), alt)
        self.assertTrue(any('Abu Dhabi' in f for f in fehler), fehler)

    def test_offenes_rennen_2026_darf_wegfallen(self):
        alt = hilfe.gebaut(2026)
        del alt['rennen']['23']
        _, fehler = self._pruefen(_ohne(hilfe.saison_roh(2026), {23}), alt)
        self.assertEqual(fehler, [])

    def test_lauf_schreibt_und_meldet_die_absage(self):
        with tempfile.TemporaryDirectory() as tmp:
            ziel = pathlib.Path(tmp)
            hilfe.abgleich.lauf(ziel, {2027: self.s27}, hilfe.TABELLEN, hilfe.JETZT)
            ergebnis = hilfe.abgleich.lauf(ziel, {2027: _ohne(self.s27, {9})}, hilfe.TABELLEN, '2026-12-11T12:00:00Z')
            self.assertEqual(ergebnis, {2027: 'geschrieben'})
            stand = hilfe.json_laden(ziel / 'stand.json')
            self.assertIn('Abgesagt: Portimão (2027-06-20)', stand['meldungen'])
            self.assertNotIn('Portimão', [k['stadt'] for k in hilfe.json_laden(ziel / '2027.json')['kalender']])


if __name__ == '__main__':
    unittest.main()
