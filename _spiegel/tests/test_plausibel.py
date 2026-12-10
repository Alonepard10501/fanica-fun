"""Unplausible Daten erzeugen keine Ausgabe, der alte Stand bleibt."""

import copy
import pathlib
import tempfile
import unittest

import hilfe
import plausibel


class Plausibel(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.saison = hilfe.saison_roh(2026)

    def _fehler(self, saison, alt=None):
        n = hilfe.namen()
        d = hilfe.abgleich.saison_bauen(saison, n, hilfe.JETZT)
        return plausibel.pruefen(d, alt, n.bekannt)

    def _lauf_mit_altem_stand(self, kaputt):
        with tempfile.TemporaryDirectory() as tmp:
            ziel = pathlib.Path(tmp)
            erst = hilfe.abgleich.lauf(ziel, {2026: self.saison}, hilfe.TABELLEN, hilfe.JETZT)
            self.assertEqual(erst[2026], 'geschrieben')
            vorher = {p.name: p.read_bytes() for p in ziel.iterdir()}
            zweit = hilfe.abgleich.lauf(ziel, {2026: kaputt}, hilfe.TABELLEN, '2026-12-11T12:00:00Z')
            nachher = {p.name: p.read_bytes() for p in ziel.iterdir()}
            return zweit, vorher, nachher

    def test_echte_saison_ist_plausibel(self):
        self.assertEqual(self._fehler(self.saison), [])
        self.assertEqual(self._fehler(hilfe.saison_roh(2027)), [])

    def test_fehlendes_rennen(self):
        alt = hilfe.gebaut(2026)
        s = copy.deepcopy(self.saison)
        s['rennen'] = [r for r in s['rennen'] if r['runde'] != 6]
        f = self._fehler(s, alt)
        self.assertTrue(any('Monaco' in x for x in f), f)
        ergebnis, vorher, nachher = self._lauf_mit_altem_stand(s)
        self.assertTrue(ergebnis[2026].startswith('abgelehnt'))
        self.assertEqual(vorher, nachher)

    def test_weniger_als_fuenf_rennen(self):
        s = copy.deepcopy(self.saison)
        s['rennen'] = s['rennen'][:4]
        self.assertTrue(self._fehler(s))

    def test_doppelter_in_top10(self):
        s = copy.deepcopy(self.saison)
        e = s['rennen'][0]['ergebnis']
        e[3] = dict(e[3], fahrer=e[1]['fahrer'])
        f = self._fehler(s)
        self.assertTrue(any('doppelt' in x for x in f), f)
        ergebnis, vorher, nachher = self._lauf_mit_altem_stand(s)
        self.assertTrue(ergebnis[2026].startswith('abgelehnt'))
        self.assertEqual(vorher, nachher)

    def test_drei_fahrer_in_einem_team(self):
        s = copy.deepcopy(self.saison)
        for t in s['teilnehmer']:
            if t['fahrer'] == 'max-verstappen':
                t['team'] = 'mercedes'
        d = hilfe.gebaut(2026, quelle=s)
        self.assertEqual([f['team'] for f in d['fahrer']].count('Mercedes'), 2)
        d['fahrer'].append(dict(d['fahrer'][0], name='Verstappen', team='Mercedes'))
        d['fahrer'].append(dict(d['fahrer'][0], name='Russell', team='Mercedes'))
        f = plausibel.pruefen(d, None, hilfe.namen().bekannt)
        self.assertTrue(any('Mercedes' in x for x in f), f)

    def test_zu_wenige_fahrer(self):
        s = copy.deepcopy(self.saison)
        s['teilnehmer'] = s['teilnehmer'][:10]
        self.assertTrue(self._fehler(s))

    def test_unbekannter_name_ohne_kennzeichen(self):
        d = hilfe.gebaut(2026)
        d['rennen']['1']['ergebnis']['plaetze'][0]['name'] = 'Niemand'
        f = plausibel.pruefen(d, None, hilfe.namen().bekannt)
        self.assertIn('unbekannter Name ohne Kennzeichen: Niemand', f)
        d['rennen']['1']['ergebnis']['plaetze'][0]['neu'] = True
        self.assertEqual(plausibel.pruefen(d, None, hilfe.namen().bekannt), [])

    def test_neues_kennzeichen_fehlt(self):
        d = hilfe.gebaut(2026)
        for p in d['rennen']['19']['ergebnis']['plaetze']:
            p.pop('neu', None)
        self.assertIn('unbekannter Name ohne Kennzeichen: Hirakawa', plausibel.pruefen(d, None, hilfe.namen().bekannt))

    def test_ohne_vorigen_stand_wird_nicht_geschrieben_wenn_kaputt(self):
        s = copy.deepcopy(self.saison)
        s['rennen'] = s['rennen'][:3]
        with tempfile.TemporaryDirectory() as tmp:
            ziel = pathlib.Path(tmp)
            ergebnis = hilfe.abgleich.lauf(ziel, {2026: s}, hilfe.TABELLEN, hilfe.JETZT)
            self.assertTrue(ergebnis[2026].startswith('abgelehnt'))
            self.assertFalse((ziel / '2026.json').exists())


if __name__ == '__main__':
    unittest.main()
