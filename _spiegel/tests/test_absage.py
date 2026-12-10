"""Absagen: nur künftige Rennen ohne Daten, bestätigt durch zwei Läufe, gedeckelt gegen den Höchststand."""

import copy
import pathlib
import tempfile
import unittest

import hilfe
import lauf
import plausibel

T0 = '2026-12-10T12:00:00Z'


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

    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.ziel = pathlib.Path(self._tmp.name)

    def tearDown(self):
        self._tmp.cleanup()

    def _pruefen(self, saison, alt, jetzt=hilfe.JETZT, hoechst=None):
        n = hilfe.namen()
        d = hilfe.abgleich.saison_bauen(saison, n, jetzt)
        return d, plausibel.pruefen(d, alt, n.bekannt, hoechst)

    def _lauf(self, saison, jetzt, jahr=2027):
        return hilfe.abgleich.lauf(self.ziel, {jahr: saison}, hilfe.TABELLEN, jetzt)[jahr]

    def _stand(self):
        return hilfe.json_laden(self.ziel / 'stand.json')

    def _orte(self):
        return [k['stadt'] for k in hilfe.json_laden(self.ziel / '2027.json')['kalender']]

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

    def test_vergangenes_rennen_ohne_daten_verschwindet_nie(self):
        alt = hilfe.gebaut(2026)
        del alt['rennen']['23']
        _, fehler = self._pruefen(_ohne(hilfe.saison_roh(2026), {23}), alt)
        self.assertIn('Rennen am oder vor heute verschwunden: Abu Dhabi (2026-12-06)', fehler)

    def test_rennen_von_heute_verschwindet_nie(self):
        _, fehler = self._pruefen(_ohne(self.s27, {1}), self.alt27, jetzt='2027-03-14T00:00:00Z')
        self.assertIn('Rennen am oder vor heute verschwunden: Bahrain (2027-03-14)', fehler)
        _, fehler = self._pruefen(_ohne(self.s27, {1}), self.alt27, jetzt='2027-03-13T23:59:00Z')
        self.assertEqual(fehler, [])

    def test_absage_erst_nach_zweitem_lauf_mit_einer_stunde_abstand(self):
        self.assertEqual(self._lauf(self.s27, T0), 'geschrieben')
        ohne = _ohne(self.s27, {9})
        self.assertTrue(self._lauf(ohne, '2026-12-10T12:15:00Z').startswith('wartet'))
        self.assertIn('Portimão', self._orte())
        self.assertIn('Absage unbestätigt: Portimão (2027-06-20)', self._stand()['meldungen'])
        self.assertTrue(self._lauf(ohne, '2026-12-10T13:14:00Z').startswith('wartet'))
        self.assertIn('Portimão', self._orte())
        self.assertEqual(self._lauf(ohne, '2026-12-10T13:15:00Z'), 'geschrieben')
        self.assertNotIn('Portimão', self._orte())
        self.assertIn('Abgesagt: Portimão (2027-06-20)', self._stand()['meldungen'])
        self.assertNotIn('Absage unbestätigt: Portimão (2027-06-20)', self._stand()['meldungen'])

    def test_meldung_abgesagt_bleibt_erhalten(self):
        ohne = _ohne(self.s27, {9})
        self._lauf(self.s27, T0)
        self._lauf(ohne, '2026-12-10T12:15:00Z')
        self._lauf(ohne, '2026-12-10T13:15:00Z')
        self.assertEqual(self._lauf(ohne, '2026-12-10T14:00:00Z'), 'unveraendert')
        hilfe.abgleich.lauf(self.ziel, {2026: hilfe.saison_roh(2026), 2027: ohne}, hilfe.TABELLEN,
                            '2026-12-11T08:00:00Z')
        self.assertIn('Abgesagt: Portimão (2027-06-20)', self._stand()['meldungen'])

    def test_wackler_wird_nicht_bestaetigt(self):
        ohne = _ohne(self.s27, {9})
        self._lauf(self.s27, T0)
        self._lauf(ohne, '2026-12-10T12:15:00Z')
        self.assertEqual(self._lauf(self.s27, '2026-12-10T14:00:00Z'), 'unveraendert')
        eintrag = self._stand()['saisons'][0]
        self.assertNotIn('absagen_offen', eintrag)
        self.assertTrue(self._lauf(ohne, '2026-12-10T14:15:00Z').startswith('wartet'))
        self.assertIn('Portimão', self._orte())

    def test_andere_absage_beginnt_von_vorn(self):
        self._lauf(self.s27, T0)
        self._lauf(_ohne(self.s27, {9}), '2026-12-10T12:15:00Z')
        self.assertTrue(self._lauf(_ohne(self.s27, {17}), '2026-12-10T14:00:00Z').startswith('wartet'))
        self.assertEqual(self._stand()['saisons'][0]['absagen_offen']['seit'], '2026-12-10T14:00:00Z')

    def test_kein_schleichender_schwund(self):
        self._lauf(self.s27, T0)
        jetzt = lauf.zeit(T0)
        stand = copy.deepcopy(self.s27)
        for _ in range(5):
            kleiner = _ohne(stand, {1, 2, 3})
            for _ in range(2):
                jetzt = jetzt + lauf.datetime.timedelta(hours=1)
                ergebnis = self._lauf(kleiner, lauf.text(jetzt))
            if ergebnis == 'geschrieben':
                stand = kleiner
        self.assertGreaterEqual(len(self._orte()), 24 - plausibel.MAX_ABSAGEN)
        self.assertEqual(self._stand()['saisons'][0]['hoechststand'], 24)
        self.assertTrue(ergebnis.startswith('abgelehnt'), ergebnis)
        self.assertIn('unter dem Höchststand 24', ergebnis)

    def test_rennordner_ohne_race_yml_ist_unlesbar(self):
        dateien = dict(hilfe.roh_dateien())
        dateien['seasons/2027/races/09-portugal/race.yml'] = ''
        with self.assertRaises(ValueError):
            hilfe.f1db.aus_roh(dateien, 2027)
        dateien['seasons/2027/races/09-portugal/race.yml'] = '- kaputt\n'
        with self.assertRaises(ValueError):
            hilfe.f1db.aus_roh(dateien, 2027)
        del dateien['seasons/2027/races/09-portugal/race.yml']
        self.assertIn('seasons/2027/races/09-portugal/', dateien)
        with self.assertRaises(ValueError):
            hilfe.f1db.aus_roh(dateien, 2027)

    def test_unlesbarer_rennordner_wird_ausfall_nicht_absage(self):
        lauf.ausfuehren(self.ziel, lauf.zeit(T0),
                        lambda j: ({2027: self.s27}, 'test'), immer=True)
        ziel = self.ziel / 'spiegel' / 'v1'
        vorher = (ziel / '2027.json').read_bytes()
        dateien = dict(hilfe.roh_dateien())
        del dateien['seasons/2027/races/09-portugal/race.yml']

        def kaputt(jetzt):
            return {2027: hilfe.f1db.aus_roh(dateien, 2027)}, 'test'
        lauf.ausfuehren(self.ziel, lauf.zeit('2026-12-10T14:00:00Z'), kaputt, immer=True)
        self.assertEqual((ziel / '2027.json').read_bytes(), vorher)
        stand = hilfe.json_laden(ziel / 'stand.json')
        self.assertEqual(stand['ausfall']['grund'], 'Antwort unlesbar')
        self.assertFalse(any('Absage' in m or 'Abgesagt' in m for m in stand['meldungen']))


if __name__ == '__main__':
    unittest.main()
